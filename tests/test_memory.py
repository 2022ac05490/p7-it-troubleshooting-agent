"""Tests for src/memory.py: SQLite session memory and memory tools (L5).

Every test uses an empty temporary database (temp_db fixture in conftest.py).
"""

import sqlite3

import pytest

from src import memory
from src.memory import (
    MEMORY_TOOL_FUNCTIONS, MEMORY_TOOL_SCHEMAS, add_attempted_fix, add_symptom,
    create_session, get_context, get_recent_turns, run_memory_tool, save_check,
    save_turn, session_exists,
)


# --- Sessions -----------------------------------------------------------------

def test_new_session_exists():
    session_id = create_session()
    assert session_id.startswith("S-")
    assert session_exists(session_id)


def test_unknown_session_does_not_exist():
    assert not session_exists("S-UNKNOWN")


def test_memory_survives_a_new_connection():
    """Data is in the SQLite file, not in Python variables, so it survives a restart."""
    session_id = create_session()
    add_symptom(session_id, "Outlook will not connect")
    rows = sqlite3.connect(memory.DB_PATH).execute("SELECT description FROM symptoms").fetchall()
    assert rows == [("Outlook will not connect",)]


# --- Turns ----------------------------------------------------------------------

def test_recent_turns_are_the_newest_in_reading_order():
    session_id = create_session()
    for i in range(8):
        save_turn(session_id, "user" if i % 2 == 0 else "assistant", f"msg {i}")
    turns = get_recent_turns(session_id, limit=6)
    assert [t["content"] for t in turns] == ["msg 2", "msg 3", "msg 4", "msg 5", "msg 6", "msg 7"]
    assert turns[0] == {"role": "user", "content": "msg 2"}


def test_turn_role_must_be_user_or_assistant():
    with pytest.raises(ValueError):
        save_turn(create_session(), "tool", "x")


# --- Symptoms, fixes, checks and the context summary ---------------------------

def test_empty_context_says_none_recorded():
    context = get_context(create_session())
    assert "Devices/printers checked: none recorded yet" in context
    assert context.count("- none recorded yet") == 3


def test_context_lists_everything_stored():
    session_id = create_session()
    add_symptom(session_id, "Outlook will not connect")
    add_attempted_fix(session_id, "restarted the laptop")
    save_check(session_id, "check_network", "LAP-0142", ["DNS lookups are failing"])
    save_check(session_id, "check_disk_space", "LAP-0142", [])

    context = get_context(session_id)
    assert "Devices/printers checked: LAP-0142\n" in context  # listed once, not twice
    assert "- Outlook will not connect" in context
    assert "- restarted the laptop" in context
    assert "- check_network on LAP-0142: DNS lookups are failing" in context
    assert "- check_disk_space on LAP-0142: no problems found" in context


def test_duplicate_symptom_is_stored_once():
    session_id = create_session()
    add_symptom(session_id, "Outlook will not connect")
    add_symptom(session_id, "  Outlook   will not connect ")  # same after cleaning spaces
    assert get_context(session_id).count("Outlook will not connect") == 1


def test_sessions_are_isolated():
    first, second = create_session(), create_session()
    add_symptom(first, "Outlook will not connect")
    assert "Outlook" not in get_context(second)


def test_sql_injection_text_is_stored_as_plain_text():
    session_id = create_session()
    add_attempted_fix(session_id, "'); DROP TABLE symptoms; --")
    add_symptom(session_id, "still works")  # the symptoms table must still exist
    assert "DROP TABLE" in get_context(session_id)


def test_blank_symptom_is_rejected():
    with pytest.raises(ValueError):
        add_symptom(create_session(), "   ")


def test_writing_to_unknown_session_fails_loudly():
    with pytest.raises(sqlite3.IntegrityError):
        add_symptom("S-UNKNOWN", "x")


def test_context_of_unknown_session_is_rejected():
    with pytest.raises(ValueError):
        get_context("S-UNKNOWN")


# --- Memory tools -------------------------------------------------------------

def test_memory_tools_store_symptom_and_fix():
    session_id = create_session()
    assert run_memory_tool(session_id, "record_symptom", {"description": "VPN drops"})["ok"]
    assert run_memory_tool(session_id, "record_attempted_fix", {"description": "reinstalled VPN"})["ok"]
    context = get_context(session_id)
    assert "- VPN drops" in context
    assert "- reinstalled VPN" in context


@pytest.mark.parametrize("name, args, expected_error", [
    ("record_symptom", {"description": "   "}, "must be non-empty text"),
    ("record_symptom", {}, "must be non-empty text"),
    ("record_symptom", {"description": 42}, "must be non-empty text"),
    ("record_symptom", {"description": "x" * 201}, "at most 200 characters"),
    ("delete_memory", {"description": "x"}, "Unknown memory tool"),
    ("record_symptom", "not a dict", "must be a JSON object"),
])
def test_memory_tool_refuses_bad_input(name, args, expected_error):
    result = run_memory_tool(create_session(), name, args)
    assert result["ok"] is False
    assert expected_error in result["error"]


def test_memory_tool_with_unknown_session_does_not_raise():
    result = run_memory_tool("S-UNKNOWN", "record_symptom", {"description": "x"})
    assert result == {"ok": False, "error": "Memory tool 'record_symptom' failed unexpectedly."}


def test_every_memory_schema_has_a_matching_function():
    schema_names = {schema["function"]["name"] for schema in MEMORY_TOOL_SCHEMAS}
    assert schema_names == set(MEMORY_TOOL_FUNCTIONS)
