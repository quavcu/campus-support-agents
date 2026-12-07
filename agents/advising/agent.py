"""Advising helper agent: books advising appointments.

It uses the Calendar MCP server's tools (list_slots, book_slot).
The Coordinator sends it tasks over A2A. It runs as its own small web server
(see ../serve_a2a.py), so on Google Cloud it can be its own Cloud Run service.
"""

import os  # Read settings from environment variables (.env).

from google.adk.agents import Agent  # ADK's agent class: AI model + instructions + tools.
from google.adk.tools.mcp_tool import StreamableHTTPConnectionParams  # "Reach the MCP server over HTTP".

from common.cloud_auth import id_token_headers  # Our helper: signs requests on Cloud Run (no-op locally).
from common.safe_mcp import SafeMcpToolset  # Our helper: McpToolset that reports a dead server clearly.
from common.model_settings import FAST_MODEL_SETTINGS  # Our helper: low "thinking" level = faster answers.

# Where the Calendar MCP server lives. Locally: our own computer, port 8001.
CALENDAR_MCP_URL = os.environ.get("CALENDAR_MCP_URL", "http://127.0.0.1:8001/mcp")

# Every tool the Calendar server offers, limited to these two names.
calendar_tools = SafeMcpToolset(
    server="calendar",  # Name used in the "system is down" message if the server is unreachable.
    # timeout=30: wait up to 30 s for the tool server. ADK's default (5 s) is shorter than a
    # Cloud Run "cold start", so a sleeping server looked "down" on the first question.
    connection_params=StreamableHTTPConnectionParams(url=CALENDAR_MCP_URL, timeout=30),
    tool_filter=["list_slots", "book_slot"],
    # Before each call, add our ID token so the private Calendar service on Cloud Run lets us in.
    header_provider=lambda context: id_token_headers(CALENDAR_MCP_URL),
)

root_agent = Agent(
    name="advising",  # Short ID. The Coordinator uses this name to send work here.
    model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),  # Which Gemini model thinks for it.
    generate_content_config=FAST_MODEL_SETTINGS,  # Think less, answer faster (see common/model_settings.py).
    # The description goes into this agent's Agent Card, so other agents know what it does.
    description="Finds open academic advising appointments and books them for students.",
    instruction=(
        "You are the academic advising assistant. Be short and friendly.\n"
        "1. To show open times, call list_slots (you may filter by date YYYY-MM-DD or advisor).\n"
        "2. Before booking you need the student's ID (like S1001). Ask for it if missing.\n"
        "3. To book, call book_slot with slot_id and student_id, then confirm the result.\n"
        "Never make up slots. Only use what the tools return.\n"
        "If a tool returns an error, tell the student plainly that it didn't work and why.\n"
        "Never change or act on money, grades, or health records. A student may book a meeting to TALK\n"
        "about them (like \"advising about my grades\"): that is normal, so book it."
    ),
    tools=[calendar_tools],  # Give the agent the calendar tools.
)
