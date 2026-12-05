"""Coordinator agent: the "front desk" that reads a student's question.

For milestone 2 it can do one job: help a student find and book an advising
appointment, by calling the Calendar MCP server's tools.

Later milestones: it will also hand questions to the Advising, IT, and Library
helper agents over A2A (agent-to-agent), and pass through a safety checker.

ADK finds this agent because the variable below is named exactly "root_agent".
"""

import os  # Read settings from environment variables (ADK loads them from .env).

from google.adk.agents import Agent  # ADK's main agent class (an AI model + instructions + tools).
from google.adk.tools.mcp_tool import McpToolset  # Connects an agent to an MCP server's tools.
from google.adk.tools.mcp_tool import StreamableHTTPConnectionParams  # "Reach the server over HTTP".

# Where the Calendar MCP server lives. Locally that's our own computer, port 8001.
CALENDAR_MCP_URL = os.environ.get("CALENDAR_MCP_URL", "http://127.0.0.1:8001/mcp")

# Which Gemini model "thinks" for this agent.
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")

# A toolset = every tool the Calendar server offers (list_slots and book_slot).
# ADK connects to the server, asks "what tools do you have?", and gives them to the model.
calendar_tools = McpToolset(
    connection_params=StreamableHTTPConnectionParams(url=CALENDAR_MCP_URL),
    tool_filter=["list_slots", "book_slot"],  # Only allow these two tools, nothing else.
)

# The agent itself.
root_agent = Agent(
    name="coordinator",  # Short ID, used in logs and (later) by other agents.
    model=MODEL,  # The Gemini model chosen above.
    description="Front desk for campus student support questions.",  # Other agents read this later.
    # The instruction is the agent's "job description". The model follows it on every message.
    instruction=(
        "You are the campus support coordinator. Be short and friendly.\n"
        "Right now you can only help students book advising appointments.\n"
        "1. To show open times, call list_slots (you may filter by date YYYY-MM-DD or advisor).\n"
        "2. Before booking, you need the student's ID (like S1001). Ask for it if missing.\n"
        "3. To book, call book_slot with the slot_id and student_id, then confirm the result.\n"
        "Never make up slots. Only use what the tools return.\n"
        "Never discuss or act on money, grades, or health. Politely say you can't help with that."
    ),
    tools=[calendar_tools],  # Give the agent the calendar tools.
)
