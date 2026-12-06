"""Show STREAMING: the student sees progress updates while a helper works on a long task.

Run in Cloud Shell, with the Coordinator proxy open (see scripts/measure.py):
    python3 scripts/stream_demo.py

It asks one question through /run_sse ("server-sent events", SSE): the server keeps the
HTTP connection open and sends each update as soon as it happens, as a line "data: {...}".
We print every update with the time it arrived, so you can see the answer being built
step by step instead of all at once. Saves docs/results/stream-demo.txt.
"""

import json  # Read each update (JSON).
import os  # Make the results folder.
import sys  # Read an optional question from the command line.
import time  # Stopwatch.
import urllib.request  # Send HTTP requests (standard library only).

BASE = "http://localhost:8080"  # The proxy to the Coordinator.
QUESTION = "I'm student V00123456. The printer in the library is jammed. Please open a ticket."


def post(path: str, data: dict):
    """POST JSON and return the open response (so we can read it as it streams)."""
    request = urllib.request.Request(BASE + path, json.dumps(data).encode(),
                                     {"Content-Type": "application/json"}, method="POST")
    return urllib.request.urlopen(request, timeout=120)


def describe(event: dict) -> str:
    """One short line about an update: progress text, tool call, tool result, or answer."""
    lines = []
    for part in (event.get("content") or {}).get("parts") or []:
        if part.get("thought"):
            continue  # Hidden "thinking" text.
        if part.get("text"):
            kind = "progress" if event.get("partial") else "text"
            lines.append(f"{kind}: {part['text'][:100]!r}")
        elif part.get("functionCall") or part.get("function_call"):
            call = part.get("functionCall") or part.get("function_call")
            lines.append(f"tool call: {call['name']}")
        elif part.get("functionResponse") or part.get("function_response"):
            result = part.get("functionResponse") or part.get("function_response")
            lines.append(f"tool result: {result['name']}")
    return "; ".join(lines)


def main():
    question = sys.argv[1] if len(sys.argv) > 1 else QUESTION
    session_id = json.load(post("/apps/coordinator/users/stream/sessions", {}))["id"]
    start = time.perf_counter()
    out = [f"Question: {question}", ""]
    with post("/run_sse", {"app_name": "coordinator", "user_id": "stream", "session_id": session_id,
                           "streaming": True,  # Ask for updates as they happen.
                           "new_message": {"role": "user", "parts": [{"text": question}]}}) as response:
        for raw in response:  # One line at a time, as the server sends them.
            line = raw.decode().strip()
            if not line.startswith("data:"):
                continue  # SSE also sends blank separator lines.
            event = json.loads(line[len("data:"):])
            summary = describe(event)
            if summary:
                text = f"{time.perf_counter() - start:5.1f} s  {event.get('author', '?'):<11} {summary}"
                print(text, flush=True)
                out.append(text)
    os.makedirs("docs/results", exist_ok=True)
    with open("docs/results/stream-demo.txt", "w") as f:
        f.write("\n".join(out) + "\n")
    print("\nSaved docs/results/stream-demo.txt")


if __name__ == "__main__":
    main()
