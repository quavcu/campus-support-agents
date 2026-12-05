"""Coordinator agent: the "front desk" that reads a student's question.

It doesn't answer questions itself. It decides which helper agent should,
then hands the task over with A2A (agent-to-agent):

    Student -> Coordinator --A2A--> Advising  --MCP--> Calendar server
                           --A2A--> IT help
                           --A2A--> Library & events

Each helper runs as its own web server (see agents/<name>/server.py).
The Coordinator learns about each one by reading its Agent Card.

ADK finds this agent because the variable below is named exactly "root_agent".
"""

import os  # Read settings from environment variables (ADK loads them from .env).

from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH  # "/.well-known/agent-card.json"
from google.adk.agents import Agent  # ADK's agent class: AI model + instructions + tools.
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent  # A stand-in for an agent on another server.

# Where each helper agent's A2A server lives. Locally: our own computer, ports 8101-8103.
ADVISING_URL = os.environ.get("ADVISING_A2A_URL", "http://127.0.0.1:8101")
IT_HELP_URL = os.environ.get("IT_HELP_A2A_URL", "http://127.0.0.1:8102")
LIBRARY_URL = os.environ.get("LIBRARY_A2A_URL", "http://127.0.0.1:8103")

# A RemoteA2aAgent looks like a normal agent to ADK, but when it runs, it sends the
# student's message over HTTP to the real agent's server and returns its reply.
# agent_card = the URL of the helper's Agent Card (its name, skills, and address).
advising = RemoteA2aAgent(
    name="advising",
    description="Finds and books academic advising appointments.",
    agent_card=ADVISING_URL + AGENT_CARD_WELL_KNOWN_PATH,
)
it_help = RemoteA2aAgent(
    name="it_help",
    description="Campus IT: Wi-Fi, email, Canvas, printing, passwords, help-desk tickets.",
    agent_card=IT_HELP_URL + AGENT_CARD_WELL_KNOWN_PATH,
)
library = RemoteA2aAgent(
    name="library",
    description="Library book search and upcoming campus events.",
    agent_card=LIBRARY_URL + AGENT_CARD_WELL_KNOWN_PATH,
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
    sub_agents=[advising, it_help, library],
)
