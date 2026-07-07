import json
import re
from datetime import datetime
from typing import List
from langchain_core.messages import SystemMessage, HumanMessage
from workflows.state import SupportState
from services.gemini_service import call_gemini
from database.connection import get_db_connection
from config.settings import logger


SUMMARY_SYSTEM_PROMPT = """
You are the Escalation Agent of a smartphone customer support system.
Generate a concise, objective summary (max 3 sentences) of the customer's issue based on the conversation history.
List the phone model (if mentioned), primary symptoms, and any troubleshooting steps tried.
"""

def get_next_ticket_id() -> str:
    """Reads the SQLite database to find the last ticket ID and increments it (starting at SUP-1001)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT ticket_id FROM tickets ORDER BY ticket_id DESC LIMIT 1")
        row = cursor.fetchone()
        if not row:
            return "SUP-1001"
            
        last_id = row["ticket_id"]
        # Match the numeric suffix of SUP-XXXX
        match = re.search(r"SUP-(\d+)", last_id)
        if match:
            num = int(match.group(1))
            return f"SUP-{num + 1}"
        else:
            return "SUP-1001"
    except Exception as e:
        logger.error(f"Error generating next ticket ID: {str(e)}", exc_info=True)
        return "SUP-1001"
    finally:
        conn.close()

def create_sqlite_ticket(ticket_id: str, session_id: str, summary: str, transcript: List[dict], 
                         category: str, priority: str, sentiment: str) -> bool:
    """Inserts an escalated ticket and its transcript snapshot into SQLite."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        transcript_json = json.dumps(transcript)
        cursor.execute(
            """
            INSERT INTO tickets (
                ticket_id, session_id, summary, transcript, category, priority, sentiment, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Pending', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """,
            (ticket_id, session_id, summary, transcript_json, category, priority, sentiment)
        )
        # Update the session with this ticket ID
        cursor.execute(
            "UPDATE sessions SET ticket_id = ?, escalation_status = 'Escalated', updated_at = CURRENT_TIMESTAMP WHERE session_id = ?",
            (ticket_id, session_id)
        )
        conn.commit()
        logger.info(f"Escalated ticket {ticket_id} created successfully in database.")
        return True
    except Exception as e:
        logger.error(f"Failed to save ticket {ticket_id} in database: {str(e)}", exc_info=True)
        return False
    finally:
        conn.close()

def escalation_agent(state: SupportState) -> SupportState:
    """
    Escalation Agent:
    - Generates a concise AI summary of the conversation.
    - Resolves the ticket ID sequentially.
    - Saves a snapshot of the transcript and ticket details in SQLite.
    - Updates session status to 'Escalated'.
    - Formulates an escalation message to notify the customer.
    """
    session_id = state.get("session_id")
    user_input = state.get("user_input", "")
    history = state.get("conversation_history", [])
    category = state.get("detected_category", "unknown")
    priority = state.get("priority", "Low")
    sentiment = state.get("sentiment", "Neutral")
    escalation_reason = state.get("escalation_reason", "Unresolved issue / direct request.")

    logger.info(f"[Escalation Agent] Triggering escalation for session {session_id}. Reason: {escalation_reason}")

    # Step 1: Generate AI Summary of conversation history
    messages = [
        SystemMessage(content=SUMMARY_SYSTEM_PROMPT),
        HumanMessage(content=f"Conversation History:\n{history}")
    ]
    
    gemini_prompt_str = f"System: {SUMMARY_SYSTEM_PROMPT}\nHuman: Conversation History:\n{history}"
    gemini_response_str = ""

    try:
        response = call_gemini(messages)
        summary = response.content.strip()
        gemini_response_str = summary
    except Exception as e:
        logger.error(f"[Escalation Agent] LLM Summary generation failed: {str(e)}")
        summary = f"Customer reported issues with {category}. Troubleshooting steps failed to resolve the problem."
        gemini_response_str = summary

    # Step 2: Generate Ticket ID and insert to SQLite
    ticket_id = get_next_ticket_id()
    logger.info(f"[Escalation Agent] Assigned Ticket ID: {ticket_id}")

    # Add escalation notice message to conversation before saving snapshot
    escalation_message = (
        f"I'm sorry we were unable to resolve your issue. I have escalated this request to our "
        f"human customer support team. Your ticket ID is **{ticket_id}**.\n\n"
        f"Our support agents will review the conversation history and reply shortly. "
        f"Please check back here to see updates."
    )
    
    # Snapshot the history, including the escalation message
    snapshot_history = list(history)
    # Check if last message is already escalation message to prevent duplicate
    if not snapshot_history or snapshot_history[-1].get("content") != escalation_message:
        snapshot_history.append({"role": "assistant", "content": escalation_message})

    # Prepend the escalation reason to the SQLite ticket summary
    full_summary = f"Escalation Reason: {escalation_reason}\n\nSummary:\n{summary}"

    # Save to SQLite
    db_success = create_sqlite_ticket(
        ticket_id=ticket_id,
        session_id=session_id,
        summary=full_summary,
        transcript=snapshot_history,
        category=category,
        priority=priority,
        sentiment=sentiment
    )

    if db_success:
        state["ticket_id"] = ticket_id
        state["session_status"] = "Escalated"
    else:
        logger.error("[Escalation Agent] SQLite database insert failed. Forcing status Escalated anyway.")
        state["session_status"] = "Escalated"

    # Save escalation message in active state
    state["conversation_history"] = snapshot_history
    
    # Explicit logging requirement
    logger.info(
        f"\n=========================================\n"
        f"SUPPORT INTERACTION LOG (ESCALATED)\n"
        f"-----------------------------------------\n"
        f"Session ID: {session_id}\n"
        f"User Message: {user_input}\n"
        f"Intent Class: {state.get('intent')}\n"
        f"Retrieved Documents: None\n"
        f"Gemini Prompt: {gemini_prompt_str[:400]}...\n"
        f"Gemini Response: {gemini_response_str}\n"
        f"Final Response: {escalation_message}\n"
        f"Conversation State: session_status={state.get('session_status')}, priority={priority}, sentiment={sentiment}\n"
        f"Routing Decision: Route to Escalation Agent (Human Fallback)\n"
        f"Escalation Reason: {escalation_reason}\n"
        f"Current Topic: {category}\n"
        f"Previous Topic: unknown\n"
        f"Context Memory (History): {snapshot_history}\n"
        f"========================================="
    )

    logger.info(f"[Escalation Agent] Escalation completed. Ticket: {ticket_id} | Status: {state['session_status']}")
    return state
