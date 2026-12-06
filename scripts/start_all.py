"""Start every background server in ONE terminal window.

Starts:
  - Calendar MCP server        on port 8001
  - Tickets MCP server         on port 8002
  - Advising agent  (A2A)      on port 8101
  - IT help agent   (A2A)      on port 8102
  - Library agent   (A2A)      on port 8103

Run from the project folder:   python scripts/start_all.py
Press Ctrl+C once to stop them all.
"""

import subprocess  # Starts other programs (here: more Python programs).
import sys  # sys.executable = the path of the Python we're running (the one in .venv).
import time  # time.sleep() to pause.

# Each entry is the command we'd otherwise type in its own terminal.
COMMANDS = [
    [sys.executable, "mcp_servers/calendar/server.py"],
    [sys.executable, "mcp_servers/tickets/server.py"],
    [sys.executable, "agents/serve_a2a.py", "advising"],
    [sys.executable, "agents/serve_a2a.py", "it_help"],
    [sys.executable, "agents/serve_a2a.py", "library"],
]

processes = []  # We keep each running program here so we can stop it later.
for command in COMMANDS:
    print("Starting:", " ".join(command[1:]))  # Show what's starting (without the long python path).
    processes.append(subprocess.Popen(command))  # Popen starts it and returns right away.
    time.sleep(1)  # Small pause so the MCP servers are up before the helpers connect to it.

print("\nAll servers started. Now open a SECOND terminal and run:  adk web agents")
print("Press Ctrl+C here to stop everything.\n")

try:
    while True:  # Wait forever, checking every second...
        time.sleep(1)
        for p in processes:
            if p.poll() is not None:  # poll() is not None means that program has stopped (crashed).
                print(f"A server stopped unexpectedly (exit code {p.returncode}). Check the error above.")
                raise KeyboardInterrupt  # Jump to the cleanup below.
except KeyboardInterrupt:  # Ctrl+C lands here.
    print("\nStopping all servers...")
    for p in processes:
        p.terminate()  # Ask each program to stop.
    for p in processes:
        p.wait()  # Wait until each one has really stopped.
    print("Done.")
