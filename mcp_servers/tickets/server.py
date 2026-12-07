"""Tickets MCP server: a tiny IT help-desk ticket system with FAKE data.

Tools it offers to agents:
  1. create_ticket      -> open a new IT ticket
  2. get_ticket_status  -> look up a ticket by its ID

Same design as the Calendar server: streamable HTTP at http://127.0.0.1:8002/mcp.
All data is FAKE. On Cloud Run it lives in Firestore (survives restarts); on a laptop, in memory.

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
from common import fake_data  # noqa: E402  The fake starter data.
from common.datastore import Table  # noqa: E402  Firestore-or-memory storage.

mcp = MCPServer(name="tickets")  # Agents see this name when they connect.

# The tickets table: Firestore collection "tickets" on Cloud Run, or memory on a laptop.
# Starter tickets (T001-T010, all fake) are in agents/common/fake_data.py.
TICKETS = Table("tickets", fake_data.TICKETS)
STUDENTS = Table("students", fake_data.STUDENTS)  # Used only to check that a student ID exists.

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
    if STUDENTS.get(student_id) is None:  # The ID looks right, but is it a real (fake) student?
        return {"ok": False, "message": "No student with that ID."}
    problem = problem.strip()  # Remove extra spaces at the start and end.
    if not problem:
        return {"ok": False, "message": "Please describe the problem in one sentence."}
    if len(problem) > MAX_PROBLEM_CHARS:
        return {"ok": False, "message": f"Please keep the problem under {MAX_PROBLEM_CHARS} characters."}
    category = category.lower() if category.lower() in CATEGORIES else "other"  # Clean up the category.
    # Next ID = highest existing number + 1: T011, T012, ... (":03d" pads with zeros).
    # (Fine for one server copy; deploy.sh runs max 1 instance.)
    ticket_id = f"T{max(int(tid[1:]) for tid in TICKETS.all()) + 1:03d}"
    TICKETS.put(ticket_id, {  # Save the new ticket (Firestore or memory).
        "student_id": student_id,
        "category": category,
        "problem": problem,
        "status": "open",  # Every new ticket starts as "open".
    })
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
