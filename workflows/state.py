from typing import List, Optional, TypedDict

class SupportState(TypedDict):
    """Shared state definition across all nodes in the LangGraph workflow."""
    session_id: str
    user_input: str
    conversation_history: List[dict]  # List of message dicts: [{"role": "user"|"assistant", "content": "..."}]
    current_issue: Optional[str]
    detected_category: Optional[str]
    intent: Optional[str]
    confidence: float
    follow_up_question: Optional[str]
    follow_up_questions_asked: List[str]
    troubleshooting_steps: Optional[str]
    sentiment: str  # Positive, Neutral, Frustrated, Angry
    priority: str   # Low, Medium, High
    escalation_required: bool
    escalation_reason: Optional[str]
    resolved: bool
    ticket_id: Optional[str]
    voice_mode: bool
    session_status: str  # Active, Waiting for User, Escalated, Resolved, Closed
