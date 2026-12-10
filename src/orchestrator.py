import json
import logging
import os

from openai import OpenAI, APIConnectionError, APIError

from src.schemas import ChatResponse
from src.prompts import build_system_prompt
from src.tools import TOOL_SCHEMAS, run_tool
from src.memory import create_session, session_exists, get_context, get_recent_turns, save_turn, save_check
from src.memory import MEMORY_TOOL_SCHEMAS, MEMORY_TOOL_FUNCTIONS, run_memory_tool

logger = logging.getLogger(__name__)

# Everything the LLM may call: system checks (L4) plus memory tools (L5).
ALL_TOOL_SCHEMAS = TOOL_SCHEMAS + MEMORY_TOOL_SCHEMAS

# Upper limit on LLM <-> tool round trips in one user turn, so a confused model
# that keeps requesting tools cannot loop forever.
MAX_TOOL_ROUNDS = 3

FALLBACK_REPLY = "Sorry, I'm having trouble processing your request. Please try again later."


def _create_client() -> tuple[OpenAI, str]:
    """Build the LLM client from environment settings; returns (client, model name)."""
    base_url = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
    api_key = os.getenv("LLM_API_KEY", "ollama")
    model = os.getenv("LLM_MODEL", "qwen2.5:7b")
    return OpenAI(base_url=base_url, api_key=api_key), model


def _parse_tool_arguments(raw_arguments: str) -> dict | None:
    """The API sends tool arguments as a JSON *string*; convert it to a dict.
    Returns None if the model produced invalid JSON."""
    try:
        return json.loads(raw_arguments or "{}")
    except json.JSONDecodeError:
        return None


def _remember_check(session_id: str, tool_name: str, result: dict) -> None:
    """Store a successful system check in session memory (failed calls are not stored)."""
    if not result["ok"]:
        return
    check = result["result"]
    # Device checks return device_id; the printer check returns printer_id.
    target_id = check.get("device_id") or check.get("printer_id")
    save_check(session_id, tool_name, target_id, check["findings"])


def _execute_tool_call(tool_call, session_id: str) -> dict:
    """Run one tool call requested by the LLM and return a 'tool' message for it."""
    name = tool_call.function.name
    args = _parse_tool_arguments(tool_call.function.arguments)

    if args is None:
        result = {"ok": False, "error": "Tool arguments were not valid JSON."}
    elif name in MEMORY_TOOL_FUNCTIONS:
        # Memory tools (L5) store a symptom or fix; validates arguments; never raises.
        result = run_memory_tool(session_id, name, args)
    else:
        # System checks (L4); unknown names are refused inside run_tool. Never raises.
        result = run_tool(name, args)
        _remember_check(session_id, name, result)  # only system checks have findings

    logger.info("Tool call %s(%s) -> %s", name, args, result)
    return {
        "role": "tool",
        "tool_call_id": tool_call.id,  # links this result to the LLM's request
        "content": json.dumps(result),
    }


def _assistant_message_with_tool_calls(message) -> dict:
    """Record the LLM's tool request in the history; the API needs it before the tool results."""
    return {
        "role": "assistant",
        "content": message.content or "",
        "tool_calls": [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.function.name, "arguments": call.function.arguments},
            }
            for call in message.tool_calls
        ],
    }


def _run_tool_loop(client: OpenAI, model: str, messages: list[dict], session_id: str) -> str:
    """Goal/action loop: ask the LLM; if it requests tools, run them and ask again,
    until it gives a plain-text answer or the round limit is reached."""
    for _ in range(MAX_TOOL_ROUNDS):
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=ALL_TOOL_SCHEMAS,
            temperature=0.1,
        )
        message = response.choices[0].message

        if not message.tool_calls:
            # content can be None or blank; never send an empty reply to the user.
            return message.content or FALLBACK_REPLY

        messages.append(_assistant_message_with_tool_calls(message))
        for tool_call in message.tool_calls:
            messages.append(_execute_tool_call(tool_call, session_id))

    logger.warning("Stopped after %d tool rounds without a final answer.", MAX_TOOL_ROUNDS)
    return "I couldn't finish the diagnosis automatically. Please describe the issue again or contact the IT service desk."


def _resume_or_create_session(session_id: str | None) -> str:
    """Reuse the given session if it is stored; otherwise start a new one.
    An unknown ID (e.g. after the database was deleted) starts fresh instead of failing."""
    if session_id and session_exists(session_id):
        return session_id
    return create_session()


def _build_messages(session_id: str, user_message: str) -> list[dict]:
    """Assemble what the LLM sees this turn (conversation state is READ here):
    system rules + session memory summary, then recent turns, then the new message."""
    # One system message: some local models handle several system messages poorly.
    system_content = build_system_prompt() + "\n\n" + get_context(session_id)
    return [
        {"role": "system", "content": system_content},
        *get_recent_turns(session_id),  # earlier user/assistant messages, oldest first
        {"role": "user", "content": user_message},
    ]


def process_user_message(user_message: str, session_id: str | None = None) -> ChatResponse:
    """Process a user message and return a response."""
    session_id = _resume_or_create_session(session_id)
    client, model = _create_client()
    # Built BEFORE saving this turn, so the new message is not included twice.
    messages = _build_messages(session_id, user_message)

    try:
        reply = _run_tool_loop(client, model, messages, session_id)
    except (APIConnectionError, APIError):
        logger.exception("LLM call failed")
        reply = FALLBACK_REPLY

    # Conversation state is UPDATED here, so the next turn can see this exchange.
    save_turn(session_id, "user", user_message)
    save_turn(session_id, "assistant", reply)

    return ChatResponse(reply=reply, session_id=session_id)
