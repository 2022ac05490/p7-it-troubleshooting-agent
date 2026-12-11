"""Tests for main.py and src/schemas.py: the HTTP endpoints the chat UI uses."""

import asyncio
import json
import logging

import pytest
from fastapi.testclient import TestClient

from main import app, stream_logs
from src.log_stream import log_hub
from tests.conftest import text_reply, tool_reply

client = TestClient(app)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_ui_page_is_served():
    response = client.get("/")
    assert response.status_code == 200
    assert "<html" in response.text.lower()


def test_chat_returns_reply_and_session_id(fake_llm):
    fake_llm.replies = [text_reply("Which device?")]
    body = client.post("/chat", json={"message": "My laptop is slow"}).json()
    assert body["reply"] == "Which device?"
    assert body["session_id"].startswith("S-")


def test_chat_resumes_session_like_the_ui(fake_llm):
    """The UI sends back the session_id from the previous reply."""
    fake_llm.replies = [text_reply("one"), text_reply("two")]
    first = client.post("/chat", json={"message": "hi"}).json()
    second = client.post("/chat", json={"message": "again", "session_id": first["session_id"]}).json()
    assert second["session_id"] == first["session_id"]


@pytest.mark.parametrize("payload", [
    {"message": ""},
    {"message": "   "},
    {"message": "x" * 1001},
    {},
])
def test_invalid_messages_are_rejected(payload):
    assert client.post("/chat", json=payload).status_code == 422


def test_message_of_exactly_1000_characters_is_accepted(fake_llm):
    fake_llm.replies = [text_reply("ok")]
    assert client.post("/chat", json={"message": "x" * 1000}).status_code == 200


def test_create_and_list_sessions(fake_llm):
    created = client.post("/sessions")
    assert created.status_code == 201
    session_id = created.json()["session_id"]
    assert session_id.startswith("S-")

    fake_llm.replies = [text_reply("Checking your Wi-Fi.")]
    client.post("/chat", json={"message": "Wi-Fi is down", "session_id": session_id})

    listed = client.get("/sessions")
    assert listed.status_code == 200
    sessions = listed.json()["sessions"]
    assert len(sessions) == 1
    assert sessions[0]["session_id"] == session_id
    assert sessions[0]["preview"] == "Wi-Fi is down"


def test_get_session_turns(fake_llm):
    fake_llm.replies = [text_reply("Restart the router.")]
    chat_res = client.post("/chat", json={"message": "No internet"}).json()
    session_id = chat_res["session_id"]

    res = client.get(f"/sessions/{session_id}")
    assert res.status_code == 200
    body = res.json()
    assert body["session_id"] == session_id
    assert body["turns"] == [
        {"role": "user", "content": "No internet"},
        {"role": "assistant", "content": "Restart the router."},
    ]


def test_get_unknown_session_returns_404():
    assert client.get("/sessions/S-DOESNOTEXIST").status_code == 404


def test_src_logger_is_captured_in_memory():
    log_hub.clear()
    logging.getLogger("src.orchestrator").info("Tool call %s(%s) -> %s", "check_dns", {"host": "example.com"}, "ok")
    entries = log_hub.history()
    assert len(entries) >= 1
    last = entries[-1]
    assert last["level"] == "INFO"
    assert last["logger"] == "src.orchestrator"
    assert "Tool call check_dns" in last["message"]


def test_logs_stream_replays_buffered_logs():
    log_hub.clear()
    logging.getLogger("src.orchestrator").info("Tool call %s", "reboot_router")

    class FakeRequest:
        async def is_disconnected(self) -> bool:
            return True

    async def read_sse() -> tuple[str, list[str]]:
        response = await stream_logs(FakeRequest())
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk)
        return response.media_type, chunks

    media_type, chunks = asyncio.run(read_sse())
    assert media_type == "text/event-stream"
    assert len(chunks) == 1
    assert chunks[0].startswith("id: ")
    payload_line = next(line for line in chunks[0].splitlines() if line.startswith("data: "))
    payload = json.loads(payload_line.removeprefix("data: "))
    assert payload["logger"] == "src.orchestrator"
    assert payload["message"] == "Tool call reboot_router"


def test_logs_stream_flushes_initial_comment_when_empty():
    log_hub.clear()

    class FakeRequest:
        async def is_disconnected(self) -> bool:
            return True

    async def read_sse() -> tuple[str, dict[str, str], list[str]]:
        response = await stream_logs(FakeRequest())
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk)
        return response.media_type, dict(response.headers), chunks

    media_type, headers, chunks = asyncio.run(read_sse())
    assert media_type == "text/event-stream"
    assert "no-transform" in headers.get("cache-control", "")
    assert chunks == [": connected\n\n"]


def test_run_memory_tool_logs_to_stream_hub(fake_llm):
    log_hub.clear()
    fake_llm.replies = [
        tool_reply(("record_symptom", {"description": "Wi-Fi drops"})),
        text_reply("Noted."),
    ]
    response = client.post("/chat", json={"message": "My Wi-Fi keeps dropping"})
    assert response.status_code == 200
    entries = log_hub.history()
    assert any(
        entry["logger"] == "src.orchestrator" and "Tool call record_symptom" in entry["message"]
        for entry in entries
    )
