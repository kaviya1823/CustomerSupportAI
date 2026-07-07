from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

class ChatRequest(BaseModel):
    session_id: Optional[str] = Field(None, description="Optional UUID session ID. If not provided, a new one will be generated.")
    text: str = Field(..., description="The user's text message.")

class ChatResponse(BaseModel):
    session_id: str
    user_message: str
    agent_response: str
    audio_url: Optional[str] = None
    status: str
    ticket_id: Optional[str] = None
    voice_mode: bool

class AdminLoginRequest(BaseModel):
    username: str
    password: str

class AdminLoginResponse(BaseModel):
    success: bool
    token: Optional[str] = None
    message: Optional[str] = None

class TicketReplyRequest(BaseModel):
    reply: str = Field(..., description="The response content from the support agent.")

class TicketStatusRequest(BaseModel):
    status: str = Field(..., description="The updated ticket status ('Pending', 'In Progress', 'Resolved', 'Closed').")

class TicketAssignRequest(BaseModel):
    assigned_agent: str = Field(..., description="The support agent username assigned to this ticket.")

class FeedbackRequest(BaseModel):
    resolved: bool = Field(..., description="Whether the issue was successfully resolved (True/False).")
    rating: int = Field(..., ge=1, le=5, description="Customer satisfaction rating between 1 and 5 stars.")
    comments: Optional[str] = Field(None, description="Optional feedback text comments.")

class GenericResponse(BaseModel):
    success: bool
    message: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
