from src.schemas import ChatResponse

def process_user_message(message: str) -> ChatResponse:
    """Process a user message and return a response."""

    """ TODO: Implement the logic to process the user message and return a response. """
    
    return ChatResponse(reply=f"You said: {message}")