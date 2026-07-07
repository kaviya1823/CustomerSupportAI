import os
import uuid
import json
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Header
from fastapi.responses import JSONResponse
from config.settings import (
    ADMIN_USERNAME, ADMIN_PASSWORD, CONFIDENCE_THRESHOLD, SECURE_TOKEN, logger
)
from models.schemas import (
    ChatRequest, ChatResponse, AdminLoginRequest, AdminLoginResponse,
    TicketReplyRequest, TicketStatusRequest, TicketAssignRequest, FeedbackRequest, GenericResponse
)
from database.connection import get_db_connection
from services.speech import speech_to_text, text_to_speech
from services.gemini_service import test_gemini_connection
from services.knowledge_base import is_kb_ready
from services.memory import load_session_state, save_session_state, add_message_to_history, update_session_status
from workflows.support_graph import compiled_graph

router = APIRouter()


def verify_admin(authorization: Optional[str] = Header(None)) -> str:
    """Dependency to check authorization headers for admin endpoints."""
    if not authorization:
        logger.warning("Admin access rejected: Missing Authorization header.")
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    
    # Expected format: "Bearer <token>"
    parts = authorization.split(" ")
    if len(parts) != 2 or parts[0].lower() != "bearer":
        logger.warning("Admin access rejected: Invalid authorization header format.")
        raise HTTPException(status_code=401, detail="Invalid authorization header format")
        
    token = parts[1]
    if token != SECURE_TOKEN:
        logger.warning("Admin access rejected: Unauthorized token.")
        raise HTTPException(status_code=401, detail="Invalid admin session token")
        
    return ADMIN_USERNAME


# =====================================================================
# 1. HEALTH CHECK ENDPOINT
# =====================================================================
@router.get("/health")
async def health_check():
    """
    Enhanced Health Check API.
    Tests connection to SQLite, FAISS status, and OpenRouter availability.
    """
    logger.info("Executing component health checks...")
    health_status = {
        "status": "healthy",
        "database": "disconnected",
        "faiss": "not_loaded",
        "gemini": "disconnected",
        "active_model": "None",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
    
    # 1. Check Database
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        cursor.fetchone()
        conn.close()
        health_status["database"] = "connected"
    except Exception as e:
        logger.error(f"Health Check: Database connection failed: {str(e)}")
        health_status["status"] = "unhealthy"
        health_status["database"] = "disconnected"

    # 2. Check FAISS
    if is_kb_ready():
        health_status["faiss"] = "loaded"
    else:
        logger.error("Health Check: FAISS knowledge base index is not ready.")
        health_status["status"] = "unhealthy"

    # 3. Check Gemini
    try:
        active_model = test_gemini_connection()
        health_status["gemini"] = "connected"
        health_status["active_model"] = active_model
    except Exception as e:
        logger.error(f"Health Check: Gemini ping failed: {str(e)}")
        health_status["status"] = "unhealthy"
        health_status["gemini"] = "disconnected"

    status_code = 200 if health_status["status"] == "healthy" else 503
    return JSONResponse(content=health_status, status_code=status_code)


# =====================================================================
# 2. ADMIN AUTHENTICATION
# =====================================================================
@router.post("/api/admin/login", response_model=AdminLoginResponse)
async def admin_login(req: AdminLoginRequest):
    """Validates admin credentials and issues a session token."""
    logger.info(f"Admin login attempt for username: {req.username}")
    if req.username == ADMIN_USERNAME and req.password == ADMIN_PASSWORD:
        logger.info("Admin login success.")
        return AdminLoginResponse(
            success=True,
            token=SECURE_TOKEN,
            message="Login successful"
        )
    else:
        logger.warning("Admin login failed: Invalid credentials.")
        return AdminLoginResponse(
            success=False,
            message="Invalid username or password"
        )


# =====================================================================
# 3. CUSTOMER CHAT & VOICE ENDPOINTS
# =====================================================================
@router.post("/api/chat", response_model=ChatResponse)
async def chat_message(req: ChatRequest):
    """Processes text chat input via LangGraph workflow and memory."""
    session_id = req.session_id
    if not session_id:
        session_id = str(uuid.uuid4())
        logger.info(f"Generated new session ID: {session_id}")

    logger.info(f"Received text chat for session: {session_id} | message: {req.text[:50]}...")
    
    # Load session state from SQLite
    session = load_session_state(session_id)
    if not session:
        # Initialize fresh state
        session = {
            "session_id": session_id,
            "conversation_history": [],
            "current_issue": None,
            "detected_category": None,
            "troubleshooting_stage": None,
            "follow_up_questions_asked": [],
            "voice_mode": False,
            "session_status": "Active",
            "ticket_id": None
        }

    # If the session is already Escalated or Closed, return warning and bypass graph
    if session["session_status"] in ["Escalated", "Closed", "Resolved"]:
        response_text = f"This session is currently in '{session['session_status']}' status. "
        if session["session_status"] == "Escalated":
            response_text += f"A human support agent has been notified. Ticket ID: {session['ticket_id']}."
        else:
            response_text += "Please start a new chat if you have another query."
            
        logger.info(f"Bypassing graph for session {session_id} due to status: {session['session_status']}")
        return ChatResponse(
            session_id=session_id,
            user_message=req.text,
            agent_response=response_text,
            status=session["session_status"],
            ticket_id=session["ticket_id"],
            voice_mode=session["voice_mode"]
        )

    # Set up initial input for LangGraph
    graph_input = {
        "session_id": session_id,
        "user_input": req.text,
        "conversation_history": session["conversation_history"],
        "current_issue": session["current_issue"],
        "detected_category": session["detected_category"],
        "intent": None,
        "confidence": 0.0,
        "follow_up_question": None,
        "follow_up_questions_asked": session["follow_up_questions_asked"],
        "troubleshooting_steps": session["troubleshooting_stage"],
        "sentiment": "Neutral",
        "priority": "Low",
        "escalation_required": False,
        "resolved": False,
        "ticket_id": session["ticket_id"],
        "voice_mode": session["voice_mode"],
        "session_status": session["session_status"]
    }

    # Invoke graph
    try:
        graph_output = compiled_graph.invoke(graph_input)
    except Exception as e:
        logger.error(f"LangGraph execution error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"AI Workflow failed: {str(e)}")

    # Extract final outputs
    final_history = graph_output.get("conversation_history", [])
    
    # Get last message from assistant
    agent_reply = "I'm sorry, I couldn't process your request."
    for msg in reversed(final_history):
        if msg.get("role") == "assistant":
            agent_reply = msg.get("content")
            break

    # Update session cache dictionary
    session["conversation_history"] = final_history
    session["current_issue"] = graph_output.get("current_issue") or req.text
    session["detected_category"] = graph_output.get("detected_category")
    session["troubleshooting_stage"] = graph_output.get("troubleshooting_steps")
    session["follow_up_questions_asked"] = graph_output.get("follow_up_questions_asked", [])
    session["session_status"] = graph_output.get("session_status", "Waiting for User")
    session["ticket_id"] = graph_output.get("ticket_id")

    # If the user has started with voice earlier in this session, trigger TTS response
    audio_url = None
    if session["voice_mode"]:
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        filename = f"{session_id}_{timestamp}.mp3"
        output_path = os.path.join("static", "audio", filename)
        try:
            text_to_speech(agent_reply, output_path)
            audio_url = f"/static/audio/{filename}"
        except Exception as e:
            logger.error(f"TTS generation failed: {str(e)}")

    # Save to SQLite
    save_session_state(session_id, session)

    return ChatResponse(
        session_id=session_id,
        user_message=req.text,
        agent_response=agent_reply,
        audio_url=audio_url,
        status=session["session_status"],
        ticket_id=session["ticket_id"],
        voice_mode=session["voice_mode"]
    )


@router.post("/api/chat/voice", response_model=ChatResponse)
async def voice_chat_message(
    session_id: Optional[str] = Form(None),
    file: UploadFile = File(...)
):
    """Processes uploaded voice message, transcribes it, runs LangGraph, and returns TTS audio."""
    if not session_id:
        session_id = str(uuid.uuid4())
        logger.info(f"Generated new session ID for voice chat: {session_id}")

    logger.info(f"Received voice upload for session: {session_id}")

    # Ensure static directories exist
    os.makedirs("static/audio", exist_ok=True)

    # Save uploaded file temporarily
    file_ext = os.path.splitext(file.filename)[1] or ".wav"
    temp_filename = f"upload_{session_id}_{int(datetime.utcnow().timestamp())}{file_ext}"
    temp_path = os.path.join("static", "audio", temp_filename)
    
    try:
        with open(temp_path, "wb") as buffer:
            buffer.write(await file.read())
        
        # Transcribe audio file to text
        user_text = speech_to_text(temp_path)
    except Exception as e:
        logger.error(f"STT processing failed: {str(e)}")
        # Delete temp file if exists
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise HTTPException(status_code=400, detail=f"Audio transcription failed: {str(e)}")
    finally:
        # Delete temporary upload file to save disk space
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass

    # Load session state from SQLite
    session = load_session_state(session_id)
    if not session:
        session = {
            "session_id": session_id,
            "conversation_history": [],
            "current_issue": None,
            "detected_category": None,
            "troubleshooting_stage": None,
            "follow_up_questions_asked": [],
            "voice_mode": True,  # Enable voice mode for this session
            "session_status": "Active",
            "ticket_id": None
        }
    else:
        session["voice_mode"] = True

    # If the session is already Escalated or Closed, return warning and bypass graph
    if session["session_status"] in ["Escalated", "Closed", "Resolved"]:
        response_text = f"This session is currently in '{session['session_status']}' status. "
        if session["session_status"] == "Escalated":
            response_text += f"A human support agent has been notified. Ticket ID: {session['ticket_id']}."
        else:
            response_text += "Please start a new chat if you have another query."

        # Generate audio response
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        filename = f"res_{session_id}_{timestamp}.mp3"
        output_path = os.path.join("static", "audio", filename)
        text_to_speech(response_text, output_path)

        return ChatResponse(
            session_id=session_id,
            user_message=user_text,
            agent_response=response_text,
            audio_url=f"/static/audio/{filename}",
            status=session["session_status"],
            ticket_id=session["ticket_id"],
            voice_mode=True
        )

    # Set up input and run workflow
    graph_input = {
        "session_id": session_id,
        "user_input": user_text,
        "conversation_history": session["conversation_history"],
        "current_issue": session["current_issue"],
        "detected_category": session["detected_category"],
        "intent": None,
        "confidence": 0.0,
        "follow_up_question": None,
        "follow_up_questions_asked": session["follow_up_questions_asked"],
        "troubleshooting_steps": session["troubleshooting_stage"],
        "sentiment": "Neutral",
        "priority": "Low",
        "escalation_required": False,
        "resolved": False,
        "ticket_id": session["ticket_id"],
        "voice_mode": True,
        "session_status": session["session_status"]
    }

    try:
        graph_output = compiled_graph.invoke(graph_input)
    except Exception as e:
        logger.error(f"LangGraph execution error on voice: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"AI Workflow failed: {str(e)}")

    final_history = graph_output.get("conversation_history", [])
    
    agent_reply = "I'm sorry, I couldn't process your request."
    for msg in reversed(final_history):
        if msg.get("role") == "assistant":
            agent_reply = msg.get("content")
            break

    # Save settings to memory
    session["conversation_history"] = final_history
    session["current_issue"] = graph_output.get("current_issue") or user_text
    session["detected_category"] = graph_output.get("detected_category")
    session["troubleshooting_stage"] = graph_output.get("troubleshooting_steps")
    session["follow_up_questions_asked"] = graph_output.get("follow_up_questions_asked", [])
    session["session_status"] = graph_output.get("session_status", "Waiting for User")
    session["ticket_id"] = graph_output.get("ticket_id")

    # Generate response TTS
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    filename = f"res_{session_id}_{timestamp}.mp3"
    output_path = os.path.join("static", "audio", filename)
    try:
        text_to_speech(agent_reply, output_path)
        audio_url = f"/static/audio/{filename}"
    except Exception as e:
        logger.error(f"TTS generation failed: {str(e)}")
        audio_url = None

    save_session_state(session_id, session)

    return ChatResponse(
        session_id=session_id,
        user_message=user_text,
        agent_response=agent_reply,
        audio_url=audio_url,
        status=session["session_status"],
        ticket_id=session["ticket_id"],
        voice_mode=True
    )


@router.get("/api/chat/history/{session_id}")
async def get_history(session_id: str):
    """Retrieves full conversation history thread for a specific session."""
    session = load_session_state(session_id)
    if not session:
        return {"session_id": session_id, "history": [], "status": "Closed", "ticket_id": None}
    
    return {
        "session_id": session_id,
        "history": session.get("conversation_history", []),
        "status": session.get("session_status"),
        "ticket_id": session.get("ticket_id")
    }


# =====================================================================
# 4. ADMIN & TICKETING API ROUTES (Protected)
# =====================================================================
@router.get("/api/tickets/all")
async def get_all_tickets(user: str = Depends(verify_admin)):
    """Retrieves all escalated support tickets for the admin dashboard queue."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM tickets ORDER BY created_at DESC")
        rows = cursor.fetchall()
        tickets = [dict(row) for row in rows]
        return tickets
    except Exception as e:
        logger.error(f"Failed to fetch tickets: {str(e)}")
        raise HTTPException(status_code=500, detail="Database fetch failed")
    finally:
        conn.close()


@router.get("/api/tickets/pending")
async def get_pending_tickets(user: str = Depends(verify_admin)):
    """Retrieves pending escalated tickets."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM tickets WHERE status = 'Pending' ORDER BY created_at DESC")
        rows = cursor.fetchall()
        tickets = [dict(row) for row in rows]
        return tickets
    except Exception as e:
        logger.error(f"Failed to fetch pending tickets: {str(e)}")
        raise HTTPException(status_code=500, detail="Database fetch failed")
    finally:
        conn.close()


@router.get("/api/tickets/{ticket_id}")
async def get_ticket_details(ticket_id: str, user: str = Depends(verify_admin)):
    """Retrieves complete details of an escalated ticket, including snapshot transcript."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Ticket not found")
            
        ticket = dict(row)
        # Parse transcript JSON
        try:
            ticket["transcript"] = json.loads(ticket["transcript"])
        except Exception:
            ticket["transcript"] = []
            
        return ticket
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch ticket {ticket_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Database fetch failed")
    finally:
        conn.close()


@router.post("/api/tickets/{ticket_id}/reply", response_model=GenericResponse)
async def ticket_reply(ticket_id: str, req: TicketReplyRequest, user: str = Depends(verify_admin)):
    """
    Submits a human support reply:
    - Appends the message to the active session history.
    - Synchronizes the reply into the ticket snapshot transcript.
    - Sets ticket status to 'In Progress' and session status to 'Waiting for User'.
    """
    logger.info(f"Agent {user} replying to ticket {ticket_id}")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Check if ticket exists
        cursor.execute("SELECT session_id, transcript FROM tickets WHERE ticket_id = ?", (ticket_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Ticket not found")
            
        session_id = row["session_id"]
        
        try:
            ticket_transcript = json.loads(row["transcript"])
        except Exception:
            ticket_transcript = []

        # 1. Update SQLite tickets transcript snapshot and status
        ticket_transcript.append({"role": "human_agent", "content": req.reply})
        updated_transcript_json = json.dumps(ticket_transcript)
        
        cursor.execute(
            """
            UPDATE tickets 
            SET transcript = ?, status = 'In Progress', updated_at = CURRENT_TIMESTAMP 
            WHERE ticket_id = ?
            """,
            (updated_transcript_json, ticket_id)
        )
        conn.commit()
        conn.close()

        # 2. Update active session status and history
        # We synchronize in memory so that the customer chat polls this update
        session = load_session_state(session_id)
        if session:
            # We insert the human agent response into the customer history timeline
            session["conversation_history"].append({"role": "assistant", "content": req.reply})
            session["session_status"] = "Waiting for User"
            save_session_state(session_id, session)

        logger.info(f"Successfully synchronized agent reply to ticket {ticket_id} and session {session_id}")
        return GenericResponse(success=True, message="Agent reply sent and synchronized successfully.")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to post agent reply to ticket {ticket_id}: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to post reply")
    finally:
        try:
            conn.close()
        except Exception:
            pass


@router.post("/api/tickets/{ticket_id}/assign", response_model=GenericResponse)
async def assign_ticket(ticket_id: str, req: TicketAssignRequest, user: str = Depends(verify_admin)):
    """Assigns the ticket to a support staff member."""
    logger.info(f"Assigning ticket {ticket_id} to agent {req.assigned_agent}")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE tickets SET assigned_agent = ?, status = 'In Progress', updated_at = CURRENT_TIMESTAMP WHERE ticket_id = ?",
            (req.assigned_agent, ticket_id)
        )
        conn.commit()
        return GenericResponse(success=True, message=f"Ticket assigned to {req.assigned_agent}")
    except Exception as e:
        logger.error(f"Failed to assign ticket {ticket_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Database update failed")
    finally:
        conn.close()


@router.post("/api/tickets/{ticket_id}/status", response_model=GenericResponse)
async def update_ticket_status(ticket_id: str, req: TicketStatusRequest, user: str = Depends(verify_admin)):
    """Updates a ticket's status ('Pending', 'In Progress', 'Resolved', 'Closed')."""
    logger.info(f"Updating status of ticket {ticket_id} to '{req.status}'")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE tickets SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE ticket_id = ?",
            (req.status, ticket_id)
        )
        # Find corresponding session and sync status lifecycle
        cursor.execute("SELECT session_id FROM tickets WHERE ticket_id = ?", (ticket_id,))
        row = cursor.fetchone()
        session_id = row["session_id"] if row else None
        
        conn.commit()
        conn.close()

        if session_id:
            # Map ticket status directly to session lifecycle status
            session = load_session_state(session_id)
            if session:
                session["session_status"] = req.status
                save_session_state(session_id, session)

        return GenericResponse(success=True, message=f"Ticket status updated to {req.status}")
    except Exception as e:
        logger.error(f"Failed to update status of ticket {ticket_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Database update failed")
    finally:
        try:
            conn.close()
        except Exception:
            pass


# =====================================================================
# 5. CUSTOMER FEEDBACK SURVEY ENDPOINT
# =====================================================================
@router.post("/api/tickets/{ticket_id}/feedback", response_model=GenericResponse)
async def submit_feedback(ticket_id: str, req: FeedbackRequest):
    """
    Submits customer satisfaction rating and resolution feedback for a ticket.
    Updates ticket status to Resolved (if resolved is True) and updates session status.
    """
    logger.info(f"Submitting customer feedback for ticket {ticket_id}. Resolved: {req.resolved} | Rating: {req.rating} Stars")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Check if ticket exists
        cursor.execute("SELECT session_id FROM tickets WHERE ticket_id = ?", (ticket_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Ticket not found")
        
        session_id = row["session_id"]
        resolved_int = 1 if req.resolved else 0

        # Save feedback entry
        cursor.execute(
            "INSERT INTO feedback (ticket_id, resolved, rating, comments, created_at) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
            (ticket_id, resolved_int, req.rating, req.comments)
        )

        # Update ticket status and session status to Resolved / Closed
        new_status = "Resolved" if req.resolved else "Closed"
        cursor.execute(
            "UPDATE tickets SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE ticket_id = ?",
            (new_status, ticket_id)
        )
        
        conn.commit()
        conn.close()

        # Update active session status
        session = load_session_state(session_id)
        if session:
            session["session_status"] = new_status
            save_session_state(session_id, session)

        logger.info(f"Feedback logged successfully for ticket {ticket_id}.")
        return GenericResponse(success=True, message="Feedback submitted successfully.")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to submit feedback for ticket {ticket_id}: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to log feedback")
    finally:
        try:
            conn.close()
        except Exception:
            pass


# =====================================================================
# 6. ANALYTICS API ROUTE (Protected)
# =====================================================================
@router.get("/api/analytics")
async def get_analytics(user: str = Depends(verify_admin)):
    """Computes support statistics, category trends, sentiments, and daily volumes."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # 1. Total session counts (active/historical)
        cursor.execute("SELECT COUNT(*) FROM sessions")
        total_sessions = cursor.fetchone()[0] or 0

        # 2. Ticket breakdown counts
        cursor.execute("SELECT COUNT(*) FROM tickets")
        total_tickets = cursor.fetchone()[0] or 0
        
        cursor.execute("SELECT COUNT(*) FROM tickets WHERE status = 'Pending'")
        pending_tickets = cursor.fetchone()[0] or 0
        
        cursor.execute("SELECT COUNT(*) FROM tickets WHERE status = 'In Progress'")
        inprogress_tickets = cursor.fetchone()[0] or 0
        
        cursor.execute("SELECT COUNT(*) FROM tickets WHERE status = 'Resolved'")
        resolved_tickets = cursor.fetchone()[0] or 0

        cursor.execute("SELECT COUNT(*) FROM tickets WHERE status = 'Closed'")
        closed_tickets = cursor.fetchone()[0] or 0

        cursor.execute("SELECT COUNT(*) FROM tickets WHERE priority = 'High'")
        high_priority_tickets = cursor.fetchone()[0] or 0

        # 3. Sentiment Distribution
        cursor.execute("SELECT sentiment, COUNT(*) as count FROM tickets GROUP BY sentiment")
        sentiment_rows = cursor.fetchall()
        sentiment_distribution = {row["sentiment"]: row["count"] for row in sentiment_rows}
        for sent in ["Positive", "Neutral", "Frustrated", "Angry"]:
            if sent not in sentiment_distribution:
                sentiment_distribution[sent] = 0

        # 4. Category distribution
        cursor.execute("SELECT category, COUNT(*) as count FROM tickets GROUP BY category")
        category_rows = cursor.fetchall()
        category_distribution = {row["category"]: row["count"] for row in category_rows}

        # Find most common category
        most_common_category = "None"
        if category_distribution:
            most_common_category = max(category_distribution, key=category_distribution.get)

        # 5. Average Resolution Time
        # (calculated as average difference in seconds for tickets marked 'Resolved')
        cursor.execute(
            """
            SELECT AVG(strftime('%s', updated_at) - strftime('%s', created_at)) 
            FROM tickets 
            WHERE status = 'Resolved'
            """
        )
        avg_res_time_seconds = cursor.fetchone()[0] or 0.0

        # 6. Customer ratings details from feedback
        cursor.execute("SELECT AVG(rating) FROM feedback")
        avg_rating = cursor.fetchone()[0] or 5.0

        cursor.execute("SELECT COUNT(*) FROM feedback WHERE resolved = 1")
        feedback_resolved = cursor.fetchone()[0] or 0

        # 7. AI Resolution Rate vs Escalation Rate
        # Sessions that were not escalated represent AI resolutions.
        escalated_count = total_tickets
        ai_resolved_count = max(0, total_sessions - escalated_count)
        
        ai_resolution_rate = (ai_resolved_count / total_sessions * 100) if total_sessions > 0 else 100.0
        escalation_rate = (escalated_count / total_sessions * 100) if total_sessions > 0 else 0.0

        # 8. Daily Ticket Volume (grouped by date)
        cursor.execute(
            """
            SELECT date(created_at) as ticket_date, COUNT(*) as count 
            FROM tickets 
            GROUP BY ticket_date 
            ORDER BY ticket_date ASC 
            LIMIT 15
            """
        )
        daily_rows = cursor.fetchall()
        daily_ticket_volume = {row["ticket_date"]: row["count"] for row in daily_rows}

        return {
            "total_sessions": total_sessions,
            "total_tickets": total_tickets,
            "pending_tickets": pending_tickets,
            "inprogress_tickets": inprogress_tickets,
            "resolved_tickets": resolved_tickets,
            "closed_tickets": closed_tickets,
            "high_priority_tickets": high_priority_tickets,
            "most_common_category": most_common_category,
            "ai_resolution_rate": round(ai_resolution_rate, 1),
            "escalation_rate": round(escalation_rate, 1),
            "average_resolution_time_seconds": int(avg_res_time_seconds),
            "average_customer_rating": round(avg_rating, 1),
            "sentiment_distribution": sentiment_distribution,
            "category_distribution": category_distribution,
            "daily_ticket_volume": daily_ticket_volume
        }
    except Exception as e:
        logger.error(f"Failed to compute analytics metrics: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to calculate metrics")
    finally:
        conn.close()
