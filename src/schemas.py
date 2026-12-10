from pydantic import BaseModel, Field, field_validator

class ChatRequest(BaseModel):
    message: str = Field(..., description="User message text.")
    session_id: str | None = Field(None, description="Conversation session ID, if resuming.")

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        """Reject empty or whitespace-only user messages."""
        if not value or not value.strip():
            raise ValueError("message must not be empty or whitespace-only")
        return value
    
    @field_validator("message")
    @classmethod
    def message_must_not_be_too_long(cls, value: str) -> str:
        """Reject messages longer than 1000 characters."""
        if len(value) > 1000:
            raise ValueError("message must not be longer than 1000 characters")
        return value

class ChatResponse(BaseModel):
    reply: str = Field(..., description="Assistant's natural-language response.")
    session_id: str = Field(..., description="Session ID the UI must send with its next message.")