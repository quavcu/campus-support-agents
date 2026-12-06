"""Runs ONE helper agent as an A2A server, so other agents can send it tasks.

Usage (from the project folder):
    python agents/serve_a2a.py advising
    python agents/serve_a2a.py it_help
    python agents/serve_a2a.py library

The agent's Agent Card (its public "business card" in JSON) is then at:
    http://127.0.0.1:<port>/.well-known/agent-card.json
"""

import importlib  # Load a Python module by its name as text, like "advising.agent".
import os  # Read settings from environment variables.
import sys  # Read the command-line argument (which agent to run).
from urllib.parse import urlparse  # Split a URL into scheme, host, port.

from dotenv import load_dotenv  # Reads the .env file into environment variables.

load_dotenv()  # Do this FIRST, so the agent sees GOOGLE_API_KEY and other settings.

import uvicorn  # noqa: E402 (imported after load_dotenv on purpose). A small web server program that runs our app.
from google.adk.a2a.utils.agent_to_a2a import to_a2a  # noqa: E402 ADK helper: wraps an agent in an A2A web app.

from common.observability import instrument_app, setup_tracing  # noqa: E402 Our helper: traces, hop logs, fault switches.

# Which port each helper uses on your computer.
LOCAL_PORTS = {"advising": 8101, "it_help": 8102, "library": 8103}

name = sys.argv[1]  # The word after the script name, e.g. "advising".
service = name.replace("_", "-")  # Cloud Run service name, e.g. "it_help" -> "it-help".
setup_tracing(service)  # Turn on Cloud Trace (only when TRACE_TO_CLOUD=1). Do this before the agent loads.
root_agent = importlib.import_module(f"{name}.agent").root_agent  # Same as: from advising.agent import root_agent

HOST = os.environ.get("HOST", "127.0.0.1")  # Where to listen. Cloud Run uses 0.0.0.0 (all network cards).
PORT = int(os.environ.get("PORT", LOCAL_PORTS[name]))  # Cloud Run sets PORT (8080).

# The address OTHER agents should use, written into the Agent Card.
# Locally that's http://127.0.0.1:<port>. On Cloud Run the deploy script sets
# PUBLIC_URL to the service's https://...run.app address.
public = urlparse(os.environ.get("PUBLIC_URL", f"http://127.0.0.1:{PORT}"))

# to_a2a builds a web app that:
#   1. publishes the Agent Card at /.well-known/agent-card.json (built from the agent's
#      name, description, and tools), and
#   2. accepts A2A task requests (JSON over HTTP POST) and runs the agent on them.
app = to_a2a(
    root_agent,
    host=public.hostname,  # e.g. advising-123.us-east4.run.app
    port=public.port or (443 if public.scheme == "https" else 80),  # https URLs have no port written; it's 443.
    protocol=public.scheme,  # "http" locally, "https" on Cloud Run.
)
app = instrument_app(app, service)  # Add the hop log (time + size of every message) and tracing.

if __name__ == "__main__":  # Only when run directly (not when imported).
    print(f"{name} agent (A2A) listening on {HOST}:{PORT}, card says {public.geturl()}  (Ctrl+C to stop)")
    uvicorn.run(app, host=HOST, port=PORT)  # Start listening for requests.
