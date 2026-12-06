"""Tickets MCP server: a tiny IT help-desk ticket system with FAKE data.

Tools it offers to agents:
  1. create_ticket      -> open a new IT ticket
  2. get_ticket_status  -> look up a ticket by its ID

Same design as the Calendar server: streamable HTTP at http://127.0.0.1:8002/mcp.
Data lives only in memory. Restarting the server resets it.

Run it with:  python mcp_servers/tickets/server.py
"""

import os  # Read settings (port, host) from environment variables.
import re  # Regular expressions: check that IDs look right, like "S1001" or "T002".
import sys  # sys.path = the folders Python searches when we "import" something.
from pathlib import Path  # Build file paths that work on Windows, Mac, and Linux.

import uvicorn  # The small web server program that runs our app.
from mcp.server.mcpserver import MCPServer  # The official MCP library's server class.

# Let this file import our shared helpers in agents/common (two folders up, then "agents").
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "agents"))
from common.observability import instrument_app, setup_tracing  # noqa: E402  Traces, hop logs, fault switches.

mcp = MCPServer(name="tickets")  # Agents see this name when they connect.

# Fake tickets that already exist, so "check my ticket" works right away.
# A dictionary keyed by ticket ID (like a JS object used as a lookup table).
TICKETS = {
    "T001": {"student_id": "S0007", "category": "wifi", "problem": "Wi-Fi drops in dorm B.", "status": "resolved"},
    "T002": {"student_id": "S1001", "category": "email", "problem": "Can't log in to email.", "status": "in_progress"},
    "T003": {"student_id": "S1003", "category": "canvas", "problem": "Canvas course page is blank.", "status": "open"},
    "T004": {"student_id": "S1005", "category": "printing", "problem": "Printer 2 is out of toner.", "status": "resolved"},
    "T005": {"student_id": "S1008", "category": "password", "problem": "Password reset link expired.", "status": "resolved"},
    "T006": {"student_id": "S1010", "category": "wifi", "problem": "New laptop cannot join Wi-Fi.", "status": "in_progress"},
    "T007": {"student_id": "S1012", "category": "email", "problem": "Emails from professors go to spam.", "status": "open"},
    "T008": {"student_id": "S1015", "category": "canvas", "problem": "Quiz timer froze in Canvas.", "status": "in_progress"},
    "T009": {"student_id": "S1018", "category": "other", "problem": "Lab computer 14 won't turn on.", "status": "open"},
    "T010": {"student_id": "S1020", "category": "printing", "problem": "Print credits missing after top-up.", "status": "open"},
}

# The only categories we accept. Anything else becomes "other".
CATEGORIES = ["wifi", "email", "canvas", "printing", "password", "other"]

# Input checks. Never trust what a caller sends, even another one of our own agents:
# an AI model can make up a strange value, so the tool checks before saving anything.
STUDENT_ID_PATTERN = r"S\d{4}"  # "S" + 4 digits, like S1001.
TICKET_ID_PATTERN = r"T\d{3}"  # "T" + 3 digits, like T002.
MAX_PROBLEM_CHARS = 500  # A one-sentence problem never needs more; stops huge messages filling memory.


@mcp.tool()
def create_ticket(student_id: str, category: str, problem: str) -> dict:
    """Open a new IT help-desk ticket.

    Args:
        student_id: The student's (fake) ID, like "S1001".
        category: One of "wifi", "email", "canvas", "printing", "password", "other".
        problem: One sentence describing the problem. Never include a password.
    """
    student_id = student_id.strip().upper()  # Accept " s1001 " as "S1001".
    if not re.fullmatch(STUDENT_ID_PATTERN, student_id):  # fullmatch = the WHOLE text must fit the pattern.
        return {"ok": False, "message": "Student ID must be the letter S plus 4 digits."}
    problem = problem.strip()  # Remove extra spaces at the start and end.
    if not problem:
        return {"ok": False, "message": "Please describe the problem in one sentence."}
    if len(problem) > MAX_PROBLEM_CHARS:
        return {"ok": False, "message": f"Please keep the problem under {MAX_PROBLEM_CHARS} characters."}
    category = category.lower() if category.lower() in CATEGORIES else "other"  # Clean up the category.
    ticket_id = f"T{len(TICKETS) + 1:03d}"  # Next ID: T003, T004, ... (":03d" pads with zeros).
    TICKETS[ticket_id] = {  # Save the new ticket in memory.
        "student_id": student_id,
        "category": category,
        "problem": problem,
        "status": "open",  # Every new ticket starts as "open".
    }
    return {"ok": True, "ticket_id": ticket_id, "status": "open", "message": "IT will email you within 1 business day."}


@mcp.tool()
def get_ticket_status(ticket_id: str) -> dict:
    """Look up an IT ticket's status by its ID.

    Args:
        ticket_id: The ticket ID, like "T002".
    """
    ticket_id = ticket_id.strip().upper()  # Accept " t002 " as "T002".
    if not re.fullmatch(TICKET_ID_PATTERN, ticket_id):
        return {"ticket_id": ticket_id, "found": False, "message": "Ticket ID must be the letter T plus 3 digits."}
    ticket = TICKETS.get(ticket_id)  # .get() returns None if the ID isn't there.
    if ticket is None:
        return {"ticket_id": ticket_id, "found": False, "message": "No ticket with that ID."}
    # Return everything except the student ID (other students shouldn't see it).
    return {"ticket_id": ticket_id, "found": True, "category": ticket["category"],
            "problem": ticket["problem"], "status": ticket["status"]}


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8002"))  # Cloud Run sets PORT; locally we default to 8002.
    host = os.environ.get("HOST", "127.0.0.1")  # Cloud Run sets HOST=0.0.0.0 (see deploy script).
    print(f"Tickets MCP server running at http://{host}:{port}/mcp  (Ctrl+C to stop)")
    setup_tracing("tickets-mcp")  # Turn on Cloud Trace (only when TRACE_TO_CLOUD=1).
    # Build the MCP web app. stateless_http=True: every request stands alone,
    # so a server restart (common on Cloud Run) never breaks a connected agent.
    app = mcp.streamable_http_app(stateless_http=True, host=host)
    app = instrument_app(app, "tickets-mcp")  # Add the hop log (time + size of every message) and tracing.
    uvicorn.run(app, host=host, port=port)  # Start listening for agents.
