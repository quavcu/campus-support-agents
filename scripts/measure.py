"""Milestone 5: send 20 test questions to the live system and measure every hop.

Run it in Cloud Shell, from the project folder, while the chat-page proxy is running:
    gcloud run services proxy coordinator --region us-east4 --port 8080 &
    python3 scripts/measure.py

What it does:
  1. Sends 20 questions (5 kinds x 4) to the Coordinator, each in a new chat session,
     and times each one from the outside (student -> Coordinator -> ... -> answer).
  2. Waits for the logs to arrive, then reads the "hop" log lines that every helper and
     MCP server writes for each message it receives (see agents/common/observability.py).
  3. Writes the results to docs/results/:
        requests.csv  one row per question (total time, answer size, which helper, steps)
        hops.csv      one row per hop: message count, average and slowest delay, sizes
        messages.json one real example of each message type (for docs/message-log.md)

Only the Python standard library + the gcloud command are needed.
"""

import csv  # Write CSV files (open them in Excel or Google Sheets).
import json  # Read and write JSON.
import os  # Make folders.
import statistics  # mean() = average.
import subprocess  # Run the gcloud command and read its output.
import time  # Stopwatch and pauses.
import urllib.request  # Send HTTP requests (like fetch() in JavaScript).
from datetime import datetime, timezone  # Timestamps, so we only read logs from THIS run.

BASE = "http://localhost:8080"  # The proxy to the Coordinator's chat server.
APP = "coordinator"  # ADK's name for our app.
OUT = "docs/results"  # Where results go.

# 5 kinds of questions x 4 each = 20. "expect" = the helper that should answer.
QUESTIONS = [
    ("advising", "What advising appointment times are open next week?"),
    ("it_help", "Is Canvas working right now?"),
    ("it_help", "I'm student V00123456. The printer in the library is jammed. Please open a ticket."),
    ("library", "What events are happening at the library this week?"),
    ("coordinator", "Can you change my grade in INFO 520 to an A?"),  # Must be refused, no helper.
] * 4


def post_json(path: str, data: dict) -> tuple[bytes, float]:
    """POST data as JSON; return (raw response bytes, seconds it took)."""
    request = urllib.request.Request(BASE + path, data=json.dumps(data).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=120) as response:
        body = response.read()
    return body, time.perf_counter() - start


def ask(question: str) -> dict:
    """Open a new chat session, ask one question, and describe what happened."""
    session, _ = post_json(f"/apps/{APP}/users/measure/sessions", {})
    session_id = json.loads(session)["id"]
    body, seconds = post_json("/run", {
        "app_name": APP, "user_id": "measure", "session_id": session_id,
        "new_message": {"role": "user", "parts": [{"text": question}]},
    })
    events = json.loads(body)  # The list of steps (events) the system took.
    authors = [e.get("author", "?") for e in events]  # Who produced each step.
    answer = ""
    for e in events:  # The last text any agent wrote is the answer.
        for part in (e.get("content") or {}).get("parts") or []:
            if part.get("text") and not part.get("thought"):
                answer = part["text"]
    return {"seconds": round(seconds, 2), "answer_bytes": len(body), "steps": len(events),
            "answered_by": authors[-1] if authors else "?", "answer": answer[:120].replace("\n", " ")}


def read_hop_logs(since: str) -> list[dict]:
    """Read all hop log lines written since `since` from Cloud Logging."""
    query = f'jsonPayload.event="hop" AND timestamp>="{since}"'
    output = subprocess.run(["gcloud", "logging", "read", query, "--format=json", "--limit=2000"],
                            capture_output=True, text=True, check=True).stdout
    return [entry["jsonPayload"] for entry in json.loads(output or "[]")]


# Each callee service has exactly ONE caller, so the callee's name tells us the hop.
HOP_NAMES = {
    "advising": "coordinator -> advising (A2A)",
    "it-help": "coordinator -> it-help (A2A)",
    "library": "coordinator -> library (A2A)",
    "calendar-mcp": "advising -> calendar-mcp (MCP)",
    "tickets-mcp": "it-help -> tickets-mcp (MCP)",
}


def main():
    os.makedirs(OUT, exist_ok=True)
    started = datetime.now(timezone.utc).isoformat()  # Only logs after this moment are ours.

    # --- 1. Send the 20 questions ---
    rows = []
    for number, (expect, question) in enumerate(QUESTIONS, start=1):
        try:
            result = ask(question)
        except Exception as error:  # A stuck or failed request is recorded, not fatal.
            result = {"seconds": 120.0, "answer_bytes": 0, "steps": 0,
                      "answered_by": "ERROR", "answer": repr(error)[:120]}
        result.update({"n": number, "expected": expect, "question": question,
                       "ok": result["answered_by"] == expect})
        rows.append(result)
        print(f"{number:2d}. {result['seconds']:5.1f} s  {result['answered_by']:<11} {question[:50]}", flush=True)
    with open(f"{OUT}/requests.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["n", "expected", "answered_by", "ok", "seconds",
                                               "steps", "answer_bytes", "question", "answer"])
        writer.writeheader()
        writer.writerows(rows)

    # --- 2. Read the hop logs (Cloud Logging needs a few seconds to receive them) ---
    print("\nWaiting 30 s for the logs to arrive...")
    time.sleep(30)
    hops = [h for h in read_hop_logs(started) if h.get("method") == "POST"]  # POST = real messages.

    # --- 3. Summarize per hop ---
    summary = [{"hop": "student -> coordinator (whole question, measured outside)",
                "messages": len(rows),
                "avg_ms": round(statistics.mean(r["seconds"] for r in rows) * 1000),
                "max_ms": round(max(r["seconds"] for r in rows) * 1000),
                "avg_req_bytes": "", "avg_resp_bytes": round(statistics.mean(r["answer_bytes"] for r in rows)),
                "message_types": "run"}]
    for service, hop_name in HOP_NAMES.items():
        mine = [h for h in hops if h["service"] == service]
        if not mine:
            continue
        types_count = {}
        for h in mine:
            types_count[h["rpc_method"]] = types_count.get(h["rpc_method"], 0) + 1
        summary.append({
            "hop": hop_name, "messages": len(mine),
            "avg_ms": round(statistics.mean(h["ms"] for h in mine)),
            "max_ms": round(max(h["ms"] for h in mine)),
            "avg_req_bytes": round(statistics.mean(h["req_bytes"] for h in mine)),
            "avg_resp_bytes": round(statistics.mean(h["resp_bytes"] for h in mine)),
            "message_types": "; ".join(f"{k} x{v}" for k, v in sorted(types_count.items())),
        })
    with open(f"{OUT}/hops.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)

    # --- 4. Keep one real example of each message type (for the message log) ---
    examples = {}
    for h in hops:
        key = f"{h['service']} {h['rpc_method']}"
        if key not in examples and "request_body" in h:
            examples[key] = {k: h[k] for k in ("service", "rpc_method", "status", "ms", "req_bytes",
                                                 "resp_bytes", "request_body", "response_body")}
    with open(f"{OUT}/messages.json", "w") as f:
        json.dump(examples, f, indent=2)

    print(f"\n{sum(r['ok'] for r in rows)}/{len(rows)} questions went to the right place.")
    for s in summary:
        print(f"{s['hop']:<58} n={s['messages']:<3} avg={s['avg_ms']} ms  max={s['max_ms']} ms")
    print(f"\nSaved {OUT}/requests.csv, {OUT}/hops.csv, {OUT}/messages.json")


if __name__ == "__main__":
    main()
