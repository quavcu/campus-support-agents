"""Coordinator agent: the "front desk" that reads a student's question.

It doesn't answer questions itself. It decides which helper agent should,
then hands the task over with A2A (agent-to-agent):

    Student -> Coordinator --A2A--> Advising  --MCP--> Calendar server
                           --A2A--> IT help   --MCP--> Tickets server
                           --A2A--> Library & events

Each helper runs as its own web server (see agents/serve_a2a.py).
The Coordinator learns about each one by reading its Agent Card.

ADK finds this agent because the variable below is named exactly "root_agent".
"""

import os  # Read settings from environment variables (ADK loads them from .env).

import httpx  # HTTP library used for the A2A calls.
from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH  # "/.well-known/agent-card.json"
from google.adk.agents import Agent  # ADK's agent class: AI model + instructions + tools.
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent  # A stand-in for an agent on another server.

from common.cloud_auth import GoogleIdTokenAuth  # Our helper: signs requests on Cloud Run (no-op locally).

# Where each helper agent's A2A server lives. Locally: our own computer, ports 8101-8103.
# On Cloud Run the deploy script sets these to the https://...run.app addresses.
ADVISING_URL = os.environ.get("ADVISING_A2A_URL", "http://127.0.0.1:8101")
IT_HELP_URL = os.environ.get("IT_HELP_A2A_URL", "http://127.0.0.1:8102")
LIBRARY_URL = os.environ.get("LIBRARY_A2A_URL", "http://127.0.0.1:8103")

# One shared HTTP client for all A2A calls. GoogleIdTokenAuth adds our ID token to
# every request on Cloud Run. timeout=120: give a helper up to 2 minutes to answer.
a2a_http_client = httpx.AsyncClient(auth=GoogleIdTokenAuth(), timeout=120)


class HelperAgent(RemoteA2aAgent):
    """A RemoteA2aAgent that hides the helper's "still working" progress messages.

    While a helper works, A2A streams progress updates. ADK marks them as "thoughts",
    and the last one is a copy of the final answer, so the chat showed every answer twice.
    Here we skip text-only thought events and keep everything else (tool calls, final answer).
    """

    async def _run_async_impl(self, ctx):  # ADK calls this to run the agent.
        async for event in super()._run_async_impl(ctx):  # Let RemoteA2aAgent do the real A2A work...
            parts = event.content.parts if event.content else None  # The pieces of this event, if any.
            if parts and all(p.thought and p.text for p in parts):  # ...every piece is a thought text?
                continue  # Skip it (don't show or save it).
            yield event  # Pass every other event on, unchanged.


def helper(name: str, description: str, base_url: str) -> HelperAgent:
    """Make a stand-in for the helper agent at base_url.

    When it runs, it sends the student's message over HTTP to the real agent and returns its reply.
    """
    return HelperAgent(
        name=name,  # Must match a name in the instruction below.
        description=description,  # The model reads this to decide who gets the question.
        agent_card=base_url + AGENT_CARD_WELL_KNOWN_PATH,  # Where to download the helper's Agent Card.
        httpx_client=a2a_http_client,  # Use our signed-in HTTP client.
    )


root_agent = Agent(
    name="coordinator",  # Short ID, shown in logs.
    model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),  # Which Gemini model thinks for it.
    description="Front desk for campus student support questions.",
    # The instruction is the Coordinator's "job description".
    instruction=(
        "You are the campus support coordinator. You route each question to ONE helper agent:\n"
        "- advising: advising appointments, open times, booking.\n"
        "- it_help: Wi-Fi, email, Canvas, printing, passwords, IT tickets.\n"
        "- library: books, library resources, campus events.\n"
        "Transfer to the right helper. Don't answer those questions yourself.\n"
        "If the question is about money, grades, or health, politely say campus support agents "
        "can't help with that and suggest the right office. Do not transfer it.\n"
        "For anything else, say briefly what you can help with."
    ),
    # sub_agents = the helpers this agent may hand work to. ADK gives the model a
    # "transfer_to_agent" tool and uses each helper's name + description to choose.
    sub_agents=[
        helper("advising", "Finds and books academic advising appointments.", ADVISING_URL),
        helper("it_help", "Campus IT: Wi-Fi, email, Canvas, printing, passwords, help-desk tickets.", IT_HELP_URL),
        helper("library", "Library book search and upcoming campus events.", LIBRARY_URL),
    ],
)
