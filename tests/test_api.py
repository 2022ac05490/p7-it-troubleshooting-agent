"""Tests for main.py and src/schemas.py: the HTTP endpoints the chat UI uses."""

import pytest
from fastapi.testclient import TestClient

from main import app
from tests.conftest import text_reply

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
