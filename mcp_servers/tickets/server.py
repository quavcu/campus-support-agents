"""Tickets MCP server: a tiny IT help-desk ticket system with FAKE data.

Tools it offers to agents:
  1. create_ticket      -> open a new IT ticket
  2. get_ticket_status  -> look up a ticket by its ID

Same design as the Calendar server: streamable HTTP at http://127.0.0.1:8002/mcp.
Data lives only in memory. Restarting the server resets it.

Run it with:  python mcp_servers/tickets/server.py
"""

import os  # Read settings (port, host) from environment variables.

from mcp.server.mcpserver import MCPServer  # The official MCP library's server class.

mcp = MCPServer(name="tickets")  # Agents see this name when they connect.

# Fake tickets that already exist, so "check my ticket" works right away.
# A dictionary keyed by ticket ID (like a JS object used as a lookup table).
TICKETS = {
    "T001": {"student_id": "S0007", "category": "wifi", "problem": "Wi-Fi drops in dorm B.", "status": "resolved"},
    "T002": {"student_id": "S1001", "category": "email", "problem": "Can't log in to email.", "status": "in_progress"},
}

# The only categories we accept. Anything else becomes "other".
CATEGORIES = ["wifi", "email", "canvas", "printing", "password", "other"]


@mcp.tool()
def create_ticket(student_id: str, category: str, problem: str) -> dict:
    """Open a new IT help-desk ticket.

    Args:
        student_id: The student's (fake) ID, like "S1001".
        category: One of "wifi", "email", "canvas", "printing", "password", "other".
        problem: One sentence describing the problem. Never include a password.
    """
    category = category.lower() if category.lower() in CATEGORIES else "other"  # Clean up the category.
    ticket_id = f"T{len(TICKETS) + 1:03d}"  # Next ID: T003, T004, ... (":03d" pads with zeros).
    TICKETS[ticket_id] = {  # Save the new ticket in memory.
        "student_id": student_id,
        "category": category,
        "problem": problem,
        "status": "open",  # Every new ticket starts as "open".
    }
    return {"ticket_id": ticket_id, "status": "open", "message": "IT will email you within 1 business day."}


@mcp.tool()
def get_ticket_status(ticket_id: str) -> dict:
    """Look up an IT ticket's status by its ID.

    Args:
        ticket_id: The ticket ID, like "T002".
    """
    ticket = TICKETS.get(ticket_id.upper())  # .get() returns None if the ID isn't there.
    if ticket is None:
        return {"ticket_id": ticket_id, "found": False, "message": "No ticket with that ID."}
    # Return everything except the student ID (other students shouldn't see it).
    return {"ticket_id": ticket_id.upper(), "found": True, "category": ticket["category"],
            "problem": ticket["problem"], "status": ticket["status"]}


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8002"))  # Cloud Run sets PORT; locally we default to 8002.
    host = os.environ.get("HOST", "127.0.0.1")  # Cloud Run sets HOST=0.0.0.0 (see deploy script).
    print(f"Tickets MCP server running at http://{host}:{port}/mcp  (Ctrl+C to stop)")
    # stateless_http=True: every request stands alone, so a server restart never breaks a client.
    mcp.run(transport="streamable-http", host=host, port=port, stateless_http=True)
