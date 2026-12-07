"""Calendar MCP server: a tiny "tool server" with fake advising appointments.

What it does:
  - Offers 2 tools to any AI agent that connects to it:
      1. list_slots  -> shows open appointment times
      2. book_slot   -> books one open time for a student
  - Talks over "streamable HTTP", which means agents reach it with normal
    web requests at http://127.0.0.1:8001/mcp (later: an HTTPS URL on Cloud Run).

All data is FAKE. On Cloud Run it lives in Firestore (survives restarts); on a laptop, in memory.

Run it with:  python mcp_servers/calendar/server.py
"""

import os  # Read settings (like the port number) from environment variables.
import re  # Regular expressions: check that a student ID looks like "S1001".

import sys  # sys.path = the folders Python searches when we "import" something.
from pathlib import Path  # Build file paths that work on Windows, Mac, and Linux.

import uvicorn  # The small web server program that runs our app.
from mcp.server.mcpserver import MCPServer  # The official MCP library's server class.

# Let this file import our shared helpers in agents/common (two folders up, then "agents").
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "agents"))
from common.observability import instrument_app, setup_tracing  # noqa: E402  Traces, hop logs, fault switches.
from common import fake_data  # noqa: E402  The fake starter data.
from common.datastore import Table  # noqa: E402  Firestore-or-memory storage.

# ---------------------------------------------------------------------------
# 1. Create the server
# ---------------------------------------------------------------------------

# Give the server a name. Agents see this name when they connect.
mcp = MCPServer(name="calendar")

# ---------------------------------------------------------------------------
# 2. Fake data (no real students, no real advisors)
# ---------------------------------------------------------------------------

# The slots table: Firestore collection "slots" on Cloud Run, or memory on a laptop.
# Starter data (all fake) is in agents/common/fake_data.py. See common/datastore.py for how storage works.
SLOTS = Table("slots", fake_data.SLOTS)
STUDENTS = Table("students", fake_data.STUDENTS)  # Used only to check that a student ID exists.

# ---------------------------------------------------------------------------
# 3. Tools
#    "@mcp.tool()" registers a normal Python function as an MCP tool.
#    The function's docstring and type hints become the tool's description,
#    which is what the AI model reads to decide when and how to call it.
# ---------------------------------------------------------------------------


@mcp.tool()
def list_slots(date: str = "", advisor: str = "") -> list[dict]:
    """List OPEN advising appointment slots.

    Args:
        date: Optional day in YYYY-MM-DD format. Empty means any day.
        advisor: Optional advisor name, like "Dr. Chen". Empty means any advisor.
    """
    open_slots = []  # Start with an empty result list.
    for slot_id, slot in SLOTS.all().items():  # Look at every slot one by one.
        if slot["booked_by"] is not None:  # Skip slots someone already booked.
            continue
        if date and slot["date"] != date:  # If a date was given, it must match.
            continue
        if advisor and advisor.lower() not in slot["advisor"].lower():  # Same for advisor (case-insensitive).
            continue
        # Copy only the public fields. We never show who booked a slot.
        open_slots.append({"slot_id": slot_id, "advisor": slot["advisor"], "date": slot["date"], "time": slot["time"]})
    # Sort by date, then time, so answers are in the same order every time (Firestore order can vary).
    open_slots.sort(key=lambda slot: (slot["date"], slot["time"]))
    return open_slots  # The MCP library turns this list into JSON for the agent.


@mcp.tool()
def book_slot(slot_id: str, student_id: str) -> dict:
    """Book one open advising slot for a student.

    Args:
        slot_id: The slot to book, like "A1" (get it from list_slots).
        student_id: The student's (fake) ID, like "S1001".
    """
    # Input check: never trust what a caller sends (an AI model can make up a strange value).
    student_id = student_id.strip().upper()  # Accept " s1001 " as "S1001".
    if not re.fullmatch(r"S\d{4}", student_id):  # fullmatch = the WHOLE text must be "S" + 4 digits.
        return {"ok": False, "message": "Student ID must be the letter S plus 4 digits."}
    if STUDENTS.get(student_id) is None:  # The ID looks right, but is it a real (fake) student?
        return {"ok": False, "message": "No student with that ID."}
    slot_id = slot_id.strip().upper()  # Accept "a1" or "A1".
    # claim = book it ONLY if still free, as one step (so two students can't get the same slot).
    result = SLOTS.claim(slot_id, "booked_by", student_id)
    if result == "missing":
        return {"ok": False, "message": f"No slot with ID {slot_id} exists."}
    if result == "taken":  # Already taken -> refuse politely.
        return {"ok": False, "message": f"Slot {slot_id} is already booked."}
    slot = SLOTS.get(slot_id)  # Read it back for the confirmation message.
    return {"ok": True, "message": f"Booked {slot['advisor']} on {slot['date']} at {slot['time']}.", "slot_id": slot_id}


# ---------------------------------------------------------------------------
# 4. The SAME lookup as a plain REST endpoint (stretch goal: compare REST vs MCP)
#    REST = "one URL per thing, use normal HTTP methods". No JSON-RPC wrapper,
#    no tool list: the caller must already know the URL and the query parameters.
#    Example: GET /api/slots?advisor=Chen
# ---------------------------------------------------------------------------

from starlette.requests import Request  # noqa: E402  The incoming HTTP request.
from starlette.responses import JSONResponse  # noqa: E402  Send a Python list back as JSON.


@mcp.custom_route("/api/slots", methods=["GET"])
async def rest_list_slots(request: Request) -> JSONResponse:
    """REST version of list_slots: same data, plain HTTP GET."""
    date = request.query_params.get("date", "")  # ?date=2026-12-08 (optional)
    advisor = request.query_params.get("advisor", "")  # ?advisor=Chen (optional)
    return JSONResponse(list_slots(date=date, advisor=advisor))  # Reuse the tool's own code.


# ---------------------------------------------------------------------------
# 5. Start the server (only when this file is run directly)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8001"))  # Cloud Run sets PORT; locally we default to 8001.
    host = os.environ.get("HOST", "127.0.0.1")  # 127.0.0.1 = only this computer. Cloud Run uses 0.0.0.0.
    print(f"Calendar MCP server running at http://{host}:{port}/mcp  (Ctrl+C to stop)")
    setup_tracing("calendar-mcp")  # Turn on Cloud Trace (only when TRACE_TO_CLOUD=1).
    # Build the MCP web app. stateless_http=True: every request stands alone,
    # so a server restart (common on Cloud Run) never breaks a connected agent.
    app = mcp.streamable_http_app(stateless_http=True, host=host)
    app = instrument_app(app, "calendar-mcp")  # Add the hop log (time + size of every message) and tracing.
    uvicorn.run(app, host=host, port=port)  # Start listening for agents.
