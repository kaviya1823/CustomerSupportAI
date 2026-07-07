import json
from typing import Dict, Any, List, Optional
from database.connection import get_db_connection
from config.settings import logger

def load_session_state(session_id: str) -> Optional[Dict[str, Any]]:
    """
    Loads conversation metadata and message history from the SQLite database.
    Returns None if the session does not exist.
    """
    logger.info(f"Loading session memory for ID: {session_id}")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT * FROM sessions WHERE session_id = ?",
            (session_id,)
        )
        row = cursor.fetchone()
        if not row:
            logger.info(f"No existing session memory found for ID: {session_id}")
            return None
            
        # Parse JSON columns safely
        try:
            history = json.loads(row["conversation_history"])
        except Exception:
            history = []
            
        try:
            asked_questions = json.loads(row["follow_up_questions_asked"])
        except Exception:
            asked_questions = []

        session_data = {
            "session_id": row["session_id"],
            "conversation_history": history,
            "current_issue": row["current_issue"],
            "detected_category": row["detected_category"],
            "troubleshooting_stage": row["troubleshooting_stage"],
            "follow_up_questions_asked": asked_questions,
            "voice_mode": bool(row["is_voice"]),
            "session_status": row["escalation_status"],
            "ticket_id": row["ticket_id"]
        }
        logger.info(f"Successfully loaded session '{session_id}' in state: {session_data['session_status']}")
        return session_data
    except Exception as e:
        logger.error(f"Error loading session state for {session_id}: {str(e)}", exc_info=True)
        return None
    finally:
        conn.close()

def save_session_state(session_id: str, state_data: Dict[str, Any]):
    """
    Saves or updates the session state in the SQLite database.
    Ensures all metadata and history are stored.
    """
    logger.info(f"Saving session memory for ID: {session_id}")
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Extract values with fallbacks
    history = json.dumps(state_data.get("conversation_history", []))
    current_issue = state_data.get("current_issue", None)
    detected_category = state_data.get("detected_category", None)
    troubleshooting_stage = state_data.get("troubleshooting_stage", None)
    asked_questions = json.dumps(state_data.get("follow_up_questions_asked", []))
    is_voice = 1 if state_data.get("voice_mode", False) else 0
    session_status = state_data.get("session_status", "Active")
    ticket_id = state_data.get("ticket_id", None)

    try:
        cursor.execute(
            """
            INSERT INTO sessions (
                session_id, conversation_history, current_issue, detected_category,
                troubleshooting_stage, follow_up_questions_asked, is_voice,
                escalation_status, ticket_id, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(session_id) DO UPDATE SET
                conversation_history = excluded.conversation_history,
                current_issue = excluded.current_issue,
                detected_category = excluded.detected_category,
                troubleshooting_stage = excluded.troubleshooting_stage,
                follow_up_questions_asked = excluded.follow_up_questions_asked,
                is_voice = excluded.is_voice,
                escalation_status = excluded.escalation_status,
                ticket_id = excluded.ticket_id,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                session_id, history, current_issue, detected_category,
                troubleshooting_stage, asked_questions, is_voice,
                session_status, ticket_id
            )
        )
        conn.commit()
        logger.info(f"Successfully saved session memory for ID: {session_id}")
    except Exception as e:
        logger.error(f"Error saving session state for {session_id}: {str(e)}", exc_info=True)
    finally:
        conn.close()

def update_session_status(session_id: str, status: str):
    """Updates only the session status (lifecycle) in the database."""
    logger.info(f"Updating session status for {session_id} to '{status}'")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE sessions SET escalation_status = ?, updated_at = CURRENT_TIMESTAMP WHERE session_id = ?",
            (status, session_id)
        )
        conn.commit()
    except Exception as e:
        logger.error(f"Error updating session status for {session_id}: {str(e)}", exc_info=True)
    finally:
        conn.close()

def add_message_to_history(session_id: str, role: str, content: str):
    """
    Appends a single message directly to the session history in SQLite.
    Useful for human support replies or direct app injections outside the graph.
    """
    session = load_session_state(session_id)
    if session:
        history = session.get("conversation_history", [])
        history.append({"role": role, "content": content})
        session["conversation_history"] = history
        save_session_state(session_id, session)
        logger.info(f"Appended message ({role}) to session {session_id} history.")
    else:
        logger.warning(f"Could not append message to session {session_id}: Session not found.")
