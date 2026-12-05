"""Runs the advising agent as an A2A server, so other agents can send it tasks.

Run from the project folder:  python -m agents.advising.server
Its Agent Card (a public "business card" in JSON) is then at:
  http://127.0.0.1:8101/.well-known/agent-card.json
"""

import os  # Read settings from environment variables.

from dotenv import load_dotenv  # Reads the .env file into environment variables.

load_dotenv()  # Do this FIRST, so agent.py below sees GOOGLE_API_KEY and the other settings.

import uvicorn  # A small web server program that runs our app.
from google.adk.a2a.utils.agent_to_a2a import to_a2a  # ADK helper: wraps an agent in an A2A web app.

from .agent import root_agent  # The agent defined in agent.py, in this same folder.

HOST = os.environ.get("HOST", "127.0.0.1")  # 127.0.0.1 = only this computer can connect (for now).
PORT = int(os.environ.get("PORT", "8101"))  # Cloud Run sets PORT later; locally we use 8101.

# to_a2a builds a web app that:
#   1. publishes the Agent Card at /.well-known/agent-card.json (built from the agent's name,
#      description, and tools), and
#   2. accepts A2A task requests (JSON-RPC over HTTP POST) and runs the agent on them.
app = to_a2a(root_agent, host=HOST, port=PORT)

if __name__ == "__main__":  # Only when run directly (not when imported).
    print(f"advising agent (A2A) running at http://{HOST}:{PORT}  (Ctrl+C to stop)")
    uvicorn.run(app, host=HOST, port=PORT)  # Start listening for requests.
