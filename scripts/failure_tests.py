"""Milestone 6: three failure tests on the live system, and how it recovers.

Run it in Cloud Shell, from the project folder, while the chat-page proxy is running:
    gcloud run services proxy coordinator --region us-east4 --port 8080 &
    python3 scripts/failure_tests.py

The tests (each one turns a fault ON, asks a question, turns the fault OFF, asks again):
  1. Slow agent : the Library agent waits 60 s before answering. The Coordinator only
                  waits 40 s (A2A_TIMEOUT_SECONDS), then gives the student a clear message.
  2. Dead tool  : the Tickets MCP server answers every request with "503 down".
                  The IT agent can't open a ticket; the student gets a clear message.
  3. Bad message: we send broken messages straight to the Advising agent (A2A) and the
                  Calendar server (MCP). They must reject them with a JSON-RPC error
                  and keep working for the next normal question.

Faults are switched with environment variables (see agents/common/observability.py).
Changing one makes Cloud Run start a new copy of the service, which takes ~20-40 s.
Results go to docs/results/failure-tests.json.
"""

import json  # Read and write JSON.
import os  # Make folders.
import subprocess  # Run gcloud commands.
import time  # Stopwatch.
import urllib.error  # HTTP errors (like 400 or 503) arrive as exceptions.
import urllib.request  # Send HTTP requests.

BASE = "http://localhost:8080"  # The proxy to the Coordinator.
REGION = "us-east4"
OUT = "docs/results"


def gcloud(*args: str) -> str:
    """Run a gcloud command and return what it printed."""
    return subprocess.run(["gcloud", *args], capture_output=True, text=True, check=True).stdout.strip()


def set_env(service: str, update: str | None = None, remove: str | None = None) -> None:
    """Turn a fault switch on (update="NAME=value") or off (remove="NAME") on one service."""
    flag = ["--update-env-vars", update] if update else ["--remove-env-vars", remove]
    print(f"   ...{'turning ON ' + update if update else 'turning OFF ' + remove} on {service}")
    gcloud("run", "services", "update", service, "--region", REGION, "--quiet", *flag)


def ask(question: str) -> dict:
    """Ask the Coordinator one question in a new session. Returns time and final answer."""
    def post(path, data):
        request = urllib.request.Request(BASE + path, json.dumps(data).encode(),
                                         {"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.loads(response.read())

    session_id = post("/apps/coordinator/users/failtest/sessions", {})["id"]
    start = time.perf_counter()
    events = post("/run", {"app_name": "coordinator", "user_id": "failtest", "session_id": session_id,
                           "new_message": {"role": "user", "parts": [{"text": question}]}})
    seconds = round(time.perf_counter() - start, 1)
    answer, errors = "", []
    for e in events:
        if e.get("errorMessage") or e.get("error_message"):
            errors.append((e.get("errorMessage") or e.get("error_message"))[:200])
        for part in (e.get("content") or {}).get("parts") or []:
            if part.get("text") and not part.get("thought"):
                answer = part["text"]
    print(f"   {seconds:5.1f} s  answer: {answer[:110]!r}")
    return {"question": question, "seconds": seconds, "answer": answer, "errors_seen": errors}


def send_raw(url: str, body: str) -> dict:
    """Send a raw (possibly broken) message straight to a private service, with our ID token."""
    token = gcloud("auth", "print-identity-token")  # Proves who we are (the project owner).
    request = urllib.request.Request(url, body.encode(), method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, reply = response.status, response.read().decode()
    except urllib.error.HTTPError as error:  # 4xx/5xx answers land here.
        status, reply = error.code, error.read().decode()
    print(f"   HTTP {status}: {reply[:110]!r}")
    return {"sent": body, "http_status": status, "reply": reply[:500]}


def main():
    os.makedirs(OUT, exist_ok=True)
    number = gcloud("projects", "describe", gcloud("config", "get-value", "project"),
                    "--format=value(projectNumber)")
    url = lambda service: f"https://{service}-{number}.{REGION}.run.app"  # noqa: E731
    results = {}

    print("TEST 1: slow agent (Library waits 60 s; Coordinator gives up after 40 s)")
    set_env("library", update="FAULT_DELAY_SECONDS=60")
    during = ask("What events are happening at the library this week?")
    set_env("library", remove="FAULT_DELAY_SECONDS")
    after = ask("What events are happening at the library this week?")
    results["1_slow_agent"] = {"fault": "library: FAULT_DELAY_SECONDS=60, timeout 40 s",
                               "during": during, "after_fix": after}

    print("TEST 2: dead tool (Tickets MCP server answers 503 to everything)")
    set_env("tickets-mcp", update="FAULT_DOWN=1")
    during = ask("I'm student V00123456. My Wi-Fi keeps dropping in my dorm. Please open a ticket.")
    set_env("tickets-mcp", remove="FAULT_DOWN")
    after = ask("I'm student V00123456. My Wi-Fi keeps dropping in my dorm. Please open a ticket.")
    results["2_dead_tool"] = {"fault": "tickets-mcp: FAULT_DOWN=1", "during": during, "after_fix": after}

    print("TEST 3: bad messages (sent straight to Advising A2A and Calendar MCP)")
    bad = {
        "a2a_not_json": send_raw(url("advising") + "/", "this is not json"),
        "a2a_unknown_method": send_raw(url("advising") + "/",
                                       '{"jsonrpc":"2.0","id":1,"method":"no/such/method","params":{}}'),
        "mcp_not_json": send_raw(url("calendar-mcp") + "/mcp", "{broken"),
        "mcp_unknown_tool": send_raw(url("calendar-mcp") + "/mcp",
                                     '{"jsonrpc":"2.0","id":2,"method":"tools/call",'
                                     '"params":{"name":"delete_everything","arguments":{}}}'),
    }
    after = ask("What advising appointment times are open next week?")
    results["3_bad_message"] = {"sent": bad, "after_fix": after}

    with open(f"{OUT}/failure-tests.json", "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved {OUT}/failure-tests.json")


if __name__ == "__main__":
    main()
