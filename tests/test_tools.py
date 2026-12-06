"""Tests for the input checks in our MCP tool servers. Run: python3 -m pytest tests

We call the tool functions directly, like normal Python functions (no server, no AI, no network).
"""

import importlib.util  # Load a Python file by its path (our server folders aren't packages).
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # The project folder.


def load(path: str):
    """Load the Python file at ROOT/path and return it as a module (like `import`, but by path)."""
    spec = importlib.util.spec_from_file_location(Path(path).parent.name + "_server", ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # Runs the file's top part. The server only starts under __main__.
    return module


tickets = load("mcp_servers/tickets/server.py")
calendar = load("mcp_servers/calendar/server.py")


# --- Tickets server ---

def test_create_ticket_works_with_good_input():
    result = tickets.create_ticket(" v00123456 ", "PRINTING", "The library printer is jammed.")
    assert result["ok"] is True
    assert tickets.TICKETS[result["ticket_id"]]["student_id"] == "V00123456"  # Cleaned up and saved.


def test_create_ticket_rejects_bad_student_id():
    assert tickets.create_ticket("1001", "wifi", "No Wi-Fi.")["ok"] is False
    assert tickets.create_ticket("S1001", "wifi", "No Wi-Fi.")["ok"] is False  # Old format: not VCU.
    assert tickets.create_ticket("V1234", "wifi", "No Wi-Fi.")["ok"] is False  # Too short.


def test_create_ticket_rejects_empty_or_huge_problem():
    assert tickets.create_ticket("V00123456", "wifi", "   ")["ok"] is False
    assert tickets.create_ticket("V00123456", "wifi", "x" * 501)["ok"] is False


def test_ticket_status_checks_id_format():
    assert tickets.get_ticket_status("t002")["found"] is True
    assert tickets.get_ticket_status("DROP TABLE")["found"] is False


# --- Calendar server ---

def test_book_slot_rejects_bad_student_id():
    assert calendar.book_slot("A2", "not-an-id")["ok"] is False
    assert calendar.book_slot("A2", "V00123456")["ok"] is True
