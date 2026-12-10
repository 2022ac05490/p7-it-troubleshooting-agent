"""Tests for src/orchestrator.py: the goal/action loop, tool routing and memory use.

The LLM is replaced by FakeLLM (conftest.py), which returns scripted replies.
"""

from openai import APIConnectionError
import httpx

from src.memory import get_context, get_recent_turns
from src.orchestrator import FALLBACK_REPLY, MAX_TOOL_ROUNDS, process_user_message
from tests.conftest import text_reply, tool_reply


def tool_results_sent_back(fake_llm, request_index):
    """The 'tool' messages the LLM received in a given request."""
    return [m for m in fake_llm.requests[request_index]["messages"] if m["role"] == "tool"]


# --- Plain conversation ----------------------------------------------------------

def test_plain_reply_is_returned_with_a_session_id(fake_llm):
    fake_llm.replies = [text_reply("Hello, what is the issue?")]
    response = process_user_message("hi")
    assert response.reply == "Hello, what is the issue?"
    assert response.session_id.startswith("S-")


def test_llm_is_offered_system_checks_and_memory_tools(fake_llm):
    fake_llm.replies = [text_reply("ok")]
    process_user_message("hi")
    names = {tool["function"]["name"] for tool in fake_llm.requests[0]["tools"]}
    assert {"check_network", "check_printer", "record_symptom", "record_attempted_fix"} <= names


def test_empty_llm_content_gives_fallback(fake_llm):
    fake_llm.replies = [text_reply(None)]
    assert process_user_message("hi").reply == FALLBACK_REPLY


# --- Tool loop (L4) -----------------------------------------------------------

def test_tool_call_result_is_sent_back_then_final_answer_returned(fake_llm):
    fake_llm.replies = [
        tool_reply(("check_network", {"device_id": "LAP-0142"})),
        text_reply("DNS is failing on LAP-0142."),
    ]
    response = process_user_message("LAP-0142 cannot reach Outlook")

    assert response.reply == "DNS is failing on LAP-0142."
    [tool_message] = tool_results_sent_back(fake_llm, 1)
    assert "DNS lookups are failing" in tool_message["content"]


def test_broken_json_arguments_do_not_crash(fake_llm):
    fake_llm.replies = [tool_reply(("check_network", "{not json")), text_reply("Please retry.")]
    assert process_user_message("LAP-0142 is slow").reply == "Please retry."
    [tool_message] = tool_results_sent_back(fake_llm, 1)
    assert "not valid JSON" in tool_message["content"]


def test_endless_tool_requests_stop_after_max_rounds(fake_llm):
    fake_llm.replies = [tool_reply(("check_network", {"device_id": "LAP-0142"}))] * MAX_TOOL_ROUNDS
    response = process_user_message("LAP-0142 is slow")
    assert "couldn't finish the diagnosis" in response.reply
    assert len(fake_llm.requests) == MAX_TOOL_ROUNDS


def test_llm_server_down_gives_fallback(fake_llm, monkeypatch):
    def server_down(**kwargs):
        raise APIConnectionError(request=httpx.Request("POST", "http://localhost"))
    monkeypatch.setattr(fake_llm.chat.completions, "create", server_down)
    assert process_user_message("hi").reply == FALLBACK_REPLY


# --- Memory (L5) ------------------------------------------------------------------

def test_same_session_id_is_reused(fake_llm):
    fake_llm.replies = [text_reply("one"), text_reply("two")]
    first = process_user_message("hi")
    second = process_user_message("again", first.session_id)
    assert second.session_id == first.session_id


def test_unknown_session_id_starts_a_new_session(fake_llm):
    fake_llm.replies = [text_reply("ok")]
    assert process_user_message("hi", "S-UNKNOWN").session_id != "S-UNKNOWN"


def test_both_turns_are_saved(fake_llm):
    fake_llm.replies = [text_reply("What is the device ID?")]
    session_id = process_user_message("My laptop is slow").session_id
    assert get_recent_turns(session_id) == [
        {"role": "user", "content": "My laptop is slow"},
        {"role": "assistant", "content": "What is the device ID?"},
    ]


def test_previous_turns_and_memory_are_sent_to_the_llm(fake_llm):
    fake_llm.replies = [text_reply("reply 1"), text_reply("reply 2")]
    session_id = process_user_message("My laptop LAP-0142 is slow").session_id
    process_user_message("Is the disk ok?", session_id)

    messages = fake_llm.requests[1]["messages"]
    assert "Session memory" in messages[0]["content"]  # memory summary in the system message
    assert [m["content"] for m in messages[1:]] == ["My laptop LAP-0142 is slow", "reply 1", "Is the disk ok?"]


def test_successful_check_is_remembered_but_failed_one_is_not(fake_llm):
    fake_llm.replies = [
        tool_reply(("check_network", {"device_id": "LAP-0142"}),
                   ("check_disk_space", {"device_id": "LAP-9999"})),
        text_reply("done"),
    ]
    context = get_context(process_user_message("check LAP-0142 and LAP-9999").session_id)
    assert "check_network on LAP-0142: DNS lookups are failing" in context
    assert "LAP-9999" not in context


def test_memory_tools_are_routed_and_stored(fake_llm):
    fake_llm.replies = [
        tool_reply(("record_symptom", {"description": "Outlook will not connect"}),
                   ("record_attempted_fix", {"description": "restarted the laptop"})),
        text_reply("Noted."),
    ]
    context = get_context(process_user_message("Outlook is down, I restarted").session_id)
    assert "- Outlook will not connect" in context
    assert "- restarted the laptop" in context
