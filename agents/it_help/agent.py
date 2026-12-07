"""IT help agent: answers Wi-Fi, email, Canvas, printing, and password questions.

Tools:
  - check_system_status: a plain Python function with FAKE status data.
  - create_ticket, get_ticket_status: from the Tickets MCP server.
"""

import os  # Read settings from environment variables (.env).

from google.adk.agents import Agent  # ADK's agent class.
from google.adk.tools.mcp_tool import StreamableHTTPConnectionParams  # "Reach the MCP server over HTTP".

from common.cloud_auth import id_token_headers  # Our helper: signs requests on Cloud Run (no-op locally).
from common.safe_mcp import SafeMcpToolset  # Our helper: McpToolset that reports a dead server clearly.
from common.model_settings import FAST_MODEL_SETTINGS  # Our helper: low "thinking" level = faster answers.

# Where the Tickets MCP server lives. Locally: our own computer, port 8002.
TICKETS_MCP_URL = os.environ.get("TICKETS_MCP_URL", "http://127.0.0.1:8002/mcp")

# Fake status of campus IT systems.
SYSTEM_STATUS = {
    "wifi": "Working normally. Network name: CampusNet.",
    "email": "Working normally.",
    "canvas": "Slow right now. Engineers are fixing it, expected by 5 PM.",
    "printing": "Down in the main library. Use the student center printers.",
}


def check_system_status(system: str) -> dict:
    """Check if a campus IT system is working.

    Args:
        system: One of "wifi", "email", "canvas", "printing".
    """
    status = SYSTEM_STATUS.get(system.lower())  # Look the system up (lowercase so "WiFi" works too).
    if status is None:  # Not in our list.
        return {"system": system, "status": "Unknown system. Known: " + ", ".join(SYSTEM_STATUS)}
    return {"system": system, "status": status}  # ADK sends this dict back to the model as JSON.


# The Tickets server's tools, limited to these two names.
ticket_tools = SafeMcpToolset(
    server="ticket",  # Name used in the "system is down" message if the server is unreachable.
    # timeout=30: wait up to 30 s for the tool server. ADK's default (5 s) is shorter than a
    # Cloud Run "cold start", so a sleeping server looked "down" on the first question.
    connection_params=StreamableHTTPConnectionParams(url=TICKETS_MCP_URL, timeout=30),
    tool_filter=["create_ticket", "get_ticket_status"],
    # Before each call, add our ID token so the private Tickets service on Cloud Run lets us in.
    header_provider=lambda context: id_token_headers(TICKETS_MCP_URL),
)

root_agent = Agent(
    name="it_help",  # Short ID used by the Coordinator.
    model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
    generate_content_config=FAST_MODEL_SETTINGS,  # Think less, answer faster (see common/model_settings.py).
    description="Answers campus IT questions (Wi-Fi, email, Canvas, printing, passwords) and manages help-desk tickets.",
    instruction=(
        "You are the campus IT help assistant. Be short and friendly.\n"
        "Use check_system_status to see if a system is down.\n"
        "For password resets, tell the student to go to the (fake) page reset.campus.example.\n"
        "If you can't solve it, ask for the student's ID and call create_ticket.\n"
        "If they ask about an existing ticket, call get_ticket_status with its ID (like T002).\n"
        "If the student asks for a ticket, always try create_ticket.\n"
        "If a tool returns an error, tell the student plainly that it didn't work and why.\n"
        "Never ask for or accept a password."
    ),
    tools=[check_system_status, ticket_tools],  # A Python function tool AND an MCP toolset, side by side.
)
