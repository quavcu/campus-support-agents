"""IT help agent: answers Wi-Fi, password, and system status questions.

Its tools are plain Python functions with FAKE data, for now.
Later milestone: a Tickets MCP server replaces create_ticket below.
"""

import os  # Read settings from environment variables (.env).

from google.adk.agents import Agent  # ADK's agent class.

# Fake status of campus IT systems.
SYSTEM_STATUS = {
    "wifi": "Working normally. Network name: CampusNet.",
    "email": "Working normally.",
    "canvas": "Slow right now. Engineers are fixing it, expected by 5 PM.",
    "printing": "Down in the main library. Use the student center printers.",
}

# Fake help-desk tickets, kept in memory only. Restarting resets them.
TICKETS = []


def check_system_status(system: str) -> dict:
    """Check if a campus IT system is working.

    Args:
        system: One of "wifi", "email", "canvas", "printing".
    """
    status = SYSTEM_STATUS.get(system.lower())  # Look the system up (lowercase so "WiFi" works too).
    if status is None:  # Not in our list.
        return {"system": system, "status": "Unknown system. Known: " + ", ".join(SYSTEM_STATUS)}
    return {"system": system, "status": status}  # ADK sends this dict back to the model as JSON.


def create_ticket(student_id: str, problem: str) -> dict:
    """Open an IT help-desk ticket for a problem the tools can't fix.

    Args:
        student_id: The student's (fake) ID, like "S1001".
        problem: A one-sentence description of the problem.
    """
    ticket_id = f"T{len(TICKETS) + 1:03d}"  # Make IDs like T001, T002, ...
    TICKETS.append({"ticket_id": ticket_id, "student_id": student_id, "problem": problem})  # Save it.
    return {"ticket_id": ticket_id, "message": "Ticket created. IT will email you within 1 business day."}


root_agent = Agent(
    name="it_help",  # Short ID used by the Coordinator.
    model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
    description="Answers campus IT questions (Wi-Fi, email, Canvas, printing) and opens help-desk tickets.",
    instruction=(
        "You are the campus IT help assistant. Be short and friendly.\n"
        "Use check_system_status to see if a system is down.\n"
        "For password resets, tell the student to go to the (fake) page reset.campus.example.\n"
        "If you can't solve it, ask for the student's ID and call create_ticket.\n"
        "Never ask for or accept a password."
    ),
    tools=[check_system_status, create_ticket],  # ADK turns these Python functions into tools.
)
