from workflows.state import SupportState
from config.settings import logger

def voice_agent(state: SupportState) -> SupportState:
    """
    Voice Agent (Entry Node):
    - Assesses if the session is running in voice mode.
    - Appends the user's input to the conversation history.
    - Logs the current turn for tracing.
    """
    session_id = state.get("session_id")
    user_input = state.get("user_input", "").strip()
    history = state.get("conversation_history", [])
    voice_mode = state.get("voice_mode", False)

    logger.info(f"[Voice Agent] Processing turn for session {session_id}. Voice Mode: {voice_mode}")

    # Append user message to history if it's not already the last message
    if user_input:
        # Check if the last message is already user_input to prevent double logging
        if not history or history[-1].get("role") != "user" or history[-1].get("content") != user_input:
            history.append({"role": "user", "content": user_input})

    # Update state
    state["conversation_history"] = history
    state["session_status"] = "Active"
    
    return state
