import os
from openai import OpenAI, APIConnectionError, APIError

from src.schemas import ChatResponse
from src.prompts import build_system_prompt

def process_user_message(user_message: str) -> ChatResponse:
    """Process a user message and return a response."""

    base_url = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
    api_key = os.getenv("LLM_API_KEY", "ollama")
    model = os.getenv("LLM_MODEL", "qwen2.5:14b")
    client = OpenAI(base_url=base_url, api_key=api_key)

    system_prompt = build_system_prompt()
    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message},
    ]

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.1,
        )

        assistant_msg = response.choices[0].message
    except (APIConnectionError, APIError) as exc:
        return ChatResponse(reply="Sorry, I'm having trouble processing your request. Please try again later.")
    
    return ChatResponse(reply=assistant_msg.content)