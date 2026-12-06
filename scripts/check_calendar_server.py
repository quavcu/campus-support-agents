"""Quick check: talk to the Calendar MCP server directly, with NO AI model.

Use this to prove the tool server works before adding the agent.
It needs no API key.

Steps:
  1. In one terminal:   python mcp_servers/calendar/server.py
  2. In another:        python scripts/check_calendar_server.py
"""

import asyncio  # Python's way to run code that waits on the network (like JS async/await).
import os  # Read the server URL from an environment variable if set.

from mcp import Client  # Official MCP client: connects to an MCP server.

# Same default URL the agent uses.
URL = os.environ.get("CALENDAR_MCP_URL", "http://127.0.0.1:8001/mcp")


def show(label: str, result) -> None:
    """Print a tool result. Each result holds one or more text blocks of JSON."""
    texts = [block.text for block in result.content]  # Pull the text out of every block.
    print(f"\n{label}:\n" + "\n".join(texts))  # Print the label, then each block on its own line.


async def main() -> None:  # "async def" = like an async function in JS.
    async with Client(URL) as client:  # Open a connection; it closes itself at the end.
        tools = await client.list_tools()  # Ask: "what tools do you offer?"
        print("Tools offered:", [t.name for t in tools.tools])

        result = await client.call_tool("list_slots", {"date": "2026-12-09"})  # Open slots on Dec 9.
        show("Open slots on 2026-12-09", result)

        result = await client.call_tool("book_slot", {"slot_id": "A4", "student_id": "V00123456"})  # Book one.
        show("Booking A4 for V00123456", result)

        result = await client.call_tool("book_slot", {"slot_id": "A4", "student_id": "V00123457"})  # Try again.
        show("Booking A4 again for V00123457 (should fail)", result)


asyncio.run(main())  # Start the async function (like calling main() in JS).
