"""Calendar MCP server: a tiny "tool server" with fake advising appointments.

What it does:
  - Offers 2 tools to any AI agent that connects to it:
      1. list_slots  -> shows open appointment times
      2. book_slot   -> books one open time for a student
  - Talks over "streamable HTTP", which means agents reach it with normal
    web requests at http://127.0.0.1:8001/mcp (later: an HTTPS URL on Cloud Run).

All data is FAKE and lives only in memory. Restarting the server resets it.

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

# ---------------------------------------------------------------------------
# 1. Create the server
# ---------------------------------------------------------------------------

# Give the server a name. Agents see this name when they connect.
mcp = MCPServer(name="calendar")

# ---------------------------------------------------------------------------
# 2. Fake data (no real students, no real advisors)
# ---------------------------------------------------------------------------

# A list of appointment "slots". Each slot is a dictionary (like a JS object).
# "booked_by" is None when the slot is free, or a fake student ID when taken.
SLOTS = [
    {"slot_id": "A1", "advisor": "Dr. Rivera", "date": "2026-12-08", "time": "10:00", "booked_by": None},
    {"slot_id": "A2", "advisor": "Dr. Rivera", "date": "2026-12-08", "time": "14:00", "booked_by": None},
    {"slot_id": "A3", "advisor": "Dr. Chen",   "date": "2026-12-09", "time": "09:30", "booked_by": "S0007"},
    {"slot_id": "A4", "advisor": "Dr. Chen",   "date": "2026-12-09", "time": "11:00", "booked_by": None},
    {"slot_id": "A5", "advisor": "Dr. Patel",  "date": "2026-12-10", "time": "13:00", "booked_by": None},
    {"slot_id": "A6", "advisor": "Dr. Patel",  "date": "2026-12-10", "time": "15:30", "booked_by": None},
    # More slots for the next two weeks, so the demo has choices (and some are already taken).
    {"slot_id": "A7",  "advisor": "Dr. Okafor", "date": "2026-12-08", "time": "09:00", "booked_by": "S1004"},
    {"slot_id": "A8",  "advisor": "Dr. Okafor", "date": "2026-12-08", "time": "11:30", "booked_by": None},
    {"slot_id": "A9",  "advisor": "Dr. Rivera", "date": "2026-12-09", "time": "15:00", "booked_by": None},
    {"slot_id": "A10", "advisor": "Dr. Nguyen", "date": "2026-12-09", "time": "16:00", "booked_by": None},
    {"slot_id": "A11", "advisor": "Dr. Chen",   "date": "2026-12-10", "time": "10:30", "booked_by": "S1012"},
    {"slot_id": "A12", "advisor": "Dr. Nguyen", "date": "2026-12-11", "time": "09:00", "booked_by": None},
    {"slot_id": "A13", "advisor": "Dr. Okafor", "date": "2026-12-11", "time": "13:30", "booked_by": None},
    {"slot_id": "A14", "advisor": "Dr. Patel",  "date": "2026-12-11", "time": "15:00", "booked_by": "S1020"},
    {"slot_id": "A15", "advisor": "Dr. Rivera", "date": "2026-12-14", "time": "10:00", "booked_by": None},
    {"slot_id": "A16", "advisor": "Dr. Chen",   "date": "2026-12-14", "time": "14:30", "booked_by": None},
    {"slot_id": "A17", "advisor": "Dr. Nguyen", "date": "2026-12-15", "time": "11:00", "booked_by": "S1007"},
    {"slot_id": "A18", "advisor": "Dr. Patel",  "date": "2026-12-15", "time": "13:00", "booked_by": None},
    {"slot_id": "A19", "advisor": "Dr. Okafor", "date": "2026-12-16", "time": "09:30", "booked_by": None},
    {"slot_id": "A20", "advisor": "Dr. Chen",   "date": "2026-12-16", "time": "16:00", "booked_by": None},
    {"slot_id": "A21", "advisor": "Dr. Rivera", "date": "2026-12-17", "time": "12:00", "booked_by": None},
    {"slot_id": "A22", "advisor": "Dr. Nguyen", "date": "2026-12-18", "time": "10:00", "booked_by": None},
]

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
    for slot in SLOTS:  # Look at every slot one by one.
        if slot["booked_by"] is not None:  # Skip slots someone already booked.
            continue
        if date and slot["date"] != date:  # If a date was given, it must match.
            continue
        if advisor and advisor.lower() not in slot["advisor"].lower():  # Same for advisor (case-insensitive).
            continue
        # Copy only the public fields. We never show who booked a slot.
        open_slots.append({k: slot[k] for k in ("slot_id", "advisor", "date", "time")})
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
    for slot in SLOTS:  # Find the slot with this ID.
        if slot["slot_id"] == slot_id.strip().upper():  # Accept "a1" or "A1".
            if slot["booked_by"] is not None:  # Already taken -> refuse politely.
                return {"ok": False, "message": f"Slot {slot_id} is already booked."}
            slot["booked_by"] = student_id  # Save the booking in memory.
            return {
                "ok": True,
                "message": f"Booked {slot['advisor']} on {slot['date']} at {slot['time']}.",
                "slot_id": slot["slot_id"],
            }
    # We looped through everything and found no match.
    return {"ok": False, "message": f"No slot with ID {slot_id} exists."}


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
