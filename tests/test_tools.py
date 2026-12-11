"""Tests for src/tools.py: mock system checks (L4) and their argument validation."""

import json

import pytest

from src.prompts import build_system_prompt
from src.tools import DEVICES, PRINTERS, TOOL_FUNCTIONS, TOOL_SCHEMAS, run_tool


# --- Each check finds the fault planted in the synthetic data ---------------

def test_network_check_finds_dns_failure():
    result = run_tool("check_network", {"device_id": "LAP-0142"})
    assert result["ok"]
    assert "DNS lookups are failing" in result["result"]["findings"]


def test_disk_check_computes_free_percent():
    result = run_tool("check_disk_space", {"device_id": "LAP-0277"})["result"]
    assert result["free_pct"] == 3.1  # 8 / 256 GB
    assert result["findings"] == ["Disk almost full: only 3.1% free"]


def test_service_check_finds_stopped_outlook():
    result = run_tool("check_service_status", {"device_id": "DESK-0031", "service": "outlook"})
    assert result["result"]["status"] == "stopped"


def test_system_check_finds_pending_restart():
    findings = run_tool("check_system_resources", {"device_id": "LAP-0503"})["result"]["findings"]
    assert "A restart is pending to finish installing updates" in findings
    assert "Not restarted for 41 days" in findings


def test_printer_check_finds_paper_jam_and_queue():
    findings = run_tool("check_printer", {"printer_id": "PRN-0102"})["result"]["findings"]
    assert findings == ["Printer reports an error: paper jam", "6 jobs are waiting in the queue"]


def test_healthy_device_has_no_findings():
    """The agent must be able to say 'no problem found' instead of inventing one."""
    assert run_tool("check_network", {"device_id": "DESK-0045"})["result"]["findings"] == []


def test_device_with_two_faults_reports_both():
    assert run_tool("check_network", {"device_id": "LAP-0724"})["result"]["findings"]
    assert run_tool("check_disk_space", {"device_id": "LAP-0724"})["result"]["findings"]


# --- Input normalisation -------------------------------------------------------

def test_lowercase_and_spaces_in_ids_are_accepted():
    result = run_tool("check_network", {"device_id": "  lap-0142 "})
    assert result["result"]["device_id"] == "LAP-0142"


def test_service_name_is_case_insensitive():
    result = run_tool("check_service_status", {"device_id": "DESK-0031", "service": "Outlook"})
    assert result["ok"]


# --- Validation: bad arguments are refused, never crash ------------------------

@pytest.mark.parametrize("tool, args, expected_error", [
    ("check_network", {}, "Missing required argument 'device_id'"),
    ("check_network", {"device_id": 142}, "must be text"),
    ("check_network", {"device_id": "LAP-0142xyz"}, "not a valid device ID"),
    ("check_network", {"device_id": "PRN-0101"}, "not a valid device ID"),
    ("check_network", {"device_id": "LAP-9999"}, "was not found"),
    ("check_printer", {"printer_id": "LAP-0142"}, "not a valid printer ID"),
    ("check_service_status", {"device_id": "LAP-0142", "service": "teams"}, "Unknown service"),
    ("reboot_device", {"device_id": "LAP-0142"}, "Unknown tool"),
])
def test_invalid_arguments_are_refused(tool, args, expected_error):
    result = run_tool(tool, args)
    assert result["ok"] is False
    assert expected_error in result["error"]


def test_arguments_must_be_a_dict():
    assert run_tool("check_network", '{"device_id": "LAP-0142"}')["ok"] is False


def test_unknown_device_error_does_not_list_valid_ids():
    """So the LLM asks the user instead of picking some other device."""
    error = run_tool("check_network", {"device_id": "LAP-9999"})["error"]
    assert "LAP-0142" not in error


def test_unexpected_bug_returns_generic_error(monkeypatch):
    def broken_tool(args):
        raise KeyError("bug")
    monkeypatch.setitem(TOOL_FUNCTIONS, "check_network", broken_tool)
    result = run_tool("check_network", {"device_id": "LAP-0142"})
    assert result == {"ok": False, "error": "Tool 'check_network' failed unexpectedly."}


# --- Safety and consistency ----------------------------------------------------

def test_changing_a_result_does_not_change_shared_data():
    result = run_tool("check_system_resources", {"device_id": "LAP-0142"})["result"]
    result["cpu_pct"] = 999
    assert DEVICES["LAP-0277"]["system"]["cpu_pct"] == 18  # shares the same healthy dict


def test_every_schema_has_a_matching_function():
    schema_names = {schema["function"]["name"] for schema in TOOL_SCHEMAS}
    assert schema_names == set(TOOL_FUNCTIONS)


def test_prompts_schemas_and_errors_do_not_leak_mock_ids():
    """Real mock device/printer IDs must not appear in prompts, schemas, or validation errors."""
    exposed = [
        build_system_prompt(),
        json.dumps(TOOL_SCHEMAS),
        run_tool("check_network", {})["error"],
        run_tool("check_network", {"device_id": "bad"})["error"],
        run_tool("check_printer", {})["error"],
        run_tool("check_printer", {"printer_id": "bad"})["error"],
    ]
    combined = "\n".join(exposed)
    for mock_id in [*DEVICES, *PRINTERS]:
        assert mock_id not in combined
