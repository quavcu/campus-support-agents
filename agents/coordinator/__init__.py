# This file makes the "coordinator" folder a Python package so ADK can import it.
# The line below loads agent.py, which defines root_agent.
from . import agent  # noqa: F401  (looks unused, but ADK needs it to find root_agent)
