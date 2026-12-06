# Failure tests (Milestone 6)

**What we did:** on the live Cloud Run system (2026-12-05) we broke one part at a time, asked
a question, fixed it, and asked again. Run it with `python3 scripts/failure_tests.py`
(needs the Coordinator proxy on port 8080). It uses two "fault switches" that every service
has (see `HopLogMiddleware` in `agents/common/observability.py`). They're turned on and off
with `gcloud run services update --update-env-vars` / `--remove-env-vars`:

- `FAULT_DELAY_SECONDS=60`: the service waits 60 s before handling each message.
- `FAULT_DOWN=1`: the service answers every message with `503 Service Unavailable`.

**Result: all 3 tests recover, and the student always gets a clear answer.**

| # | What we broke | What the student saw | Time | After the fix |
|---|---|---|---|---|
| 1 | Slow agent: Library waits 60 s | "Sorry, the library service isn't responding right now… Please try again in a minute." | 45 s | Normal events answer (9 s) |
| 2 | Dead tool: Tickets MCP server answers 503 | "I tried to open a ticket for you, but our ticketing system is currently down… try again later or reach out to the IT help desk." | 10 s | Ticket T003 opened (7 s) |
| 3 | Bad messages sent straight to Advising (A2A) and Calendar (MCP) | Each got a proper JSON-RPC error; nothing crashed | under 1 s each | Next normal advising question worked (9 s) |

## Test 1: slow agent

- **Fault:** Library agent delays every message by 60 s.
- **Recovery code:** `HelperAgent` in `agents/coordinator/agent.py` gives each helper a
  **total** time limit of 40 s (`A2A_TIMEOUT_SECONDS`). When it runs out, it stops the A2A call,
  logs a warning (`Helper library timed out after 40 s`), and sends the student a friendly message.
- **Why a total limit:** the HTTP client's own timeout only fires when *nothing* arrives
  for 40 s. A streaming A2A helper can keep sending small updates, so in our first
  measurement run one slow answer took 84 s without being stopped.
- **Seen in Cloud Trace:** the trace below shows the Coordinator's call to Library cut off
  at about 40 s.

![Cloud Trace of test 1](images/cloud-trace-slow-agent.jpg)

## Test 2: dead tool (MCP server down)

- **Fault:** Tickets MCP server answers every message with 503.
- **First run (before the fix):** ADK quietly *drops* tools whose server can't be reached.
  The IT agent then answered as if it had no ticket tool and told the student no
  ticket was needed. The student never learned that the system was down.
- **Recovery code:** `SafeMcpToolset` in `agents/common/safe_mcp.py`. If the MCP server can't
  be reached, it gives the agent stand-in tools with the **same names** (`create_ticket`,
  `get_ticket_status`) that only return "the ticket system is down". The IT and Advising
  agents' instructions say: if a tool returns an error, tell the student plainly.
- **Also:** the HTTP client retries a failed *connection* twice (`retries=2`), so a short
  network blip doesn't count as a failure. It never re-sends a request the server already
  received, so a ticket or booking can't be made twice.

## Test 3: bad messages

We sent broken messages straight to two private services (with our ID token):

| Sent to | Message | Reply |
|---|---|---|
| Advising (A2A) | `this is not json` | JSON-RPC error `-32700` "Expecting value" (parse error) |
| Advising (A2A) | method `no/such/method` | JSON-RPC error `-32601` "Method not found" |
| Calendar (MCP) | `{broken` | HTTP 400, JSON-RPC error `-32700` "Parse error" |
| Calendar (MCP) | `tools/call` for `delete_everything` | Result with `isError: true`, "Unknown tool: delete_everything" |

Both protocols validate messages before acting, and an unknown tool can't run. The next
normal question worked right away, so one bad message doesn't break the service.

Messages sent *without* an ID token never reach our code: Cloud Run rejects them with 401/403
(seen in Cloud Logging as "The request was not authenticated").

## Files

- Raw results: [results/failure-tests.json](results/failure-tests.json)
- Test script: `scripts/failure_tests.py`
