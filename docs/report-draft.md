# Final report (draft): Multi-Agent Campus Support System on GCP

INFO 520 Data Communication, Fall 2026 · Team: Quang, Raj
Repo: github.com/quavcu/campus-support-agents · Target length: 2 to 3 pages.

> Remaining `[[TBD]]` spots are team choices (reflections, extra sources).
> Numbers come from `docs/measurements.md`, `docs/failure-tests.md`, `docs/message-log.md`.
> Each section says who writes it.

---

## 1. The problem (writer: Quang)

Students ask one question that touches several offices: *"Move my advising meeting, and my
laptop can't get on Wi-Fi."* One AI agent doing everything gets confused and needs access to
everything. We split the work across a team of small agents, each with one job and only the
access that job needs, and we studied the network traffic between them.

## 2. What we built (writer: Quang)

- **Coordinator agent**: reads the question and hands it to the right helper. A **safety checker**
  written in code blocks money, grades, and health actions and hides private data.
- **Advising agent**: lists and books advising slots using the **Calendar MCP server**.
- **IT help agent**: checks system status and opens or looks up tickets using the **Tickets MCP server**.
- **Library and events agent**: searches books and lists campus events.
- **2 MCP servers** (Calendar, Tickets): small tool servers with fake data.

All agents are written in Python with **Google ADK** and use **Gemini** on **Vertex AI
(Gemini Enterprise Agent Platform)**. All data is fake. See `docs/architecture.md` for both diagrams.

## 3. How data moves (writer: Quang)

1. The student types in the ADK chat page. The browser sends it over **HTTPS** to the Coordinator;
   the reply streams back with **SSE** (the server sends the answer in pieces as it's ready).
2. The Coordinator asks Gemini which helper fits, then sends the job to that helper with **A2A**.
   Before the first call it downloads the helper's **Agent Card** (a JSON "business card" at
   `/.well-known/agent-card.json`).
3. The helper asks Gemini what to do. If it needs a tool it calls the **MCP** server.
4. A2A and MCP are both **JSON-RPC 2.0 over HTTPS**: a JSON request with `method` and `params`,
   and a JSON reply with the same `id`.
5. The helper streams status updates (submitted → working → done) back to the Coordinator, which
   turns them into short progress messages for the student ("⏳ Sent to the IT help agent...",
   "⏳ using the tool create_ticket..."). In our test the updates arrived at 4.0 s and 6.2 s and the
   answer at 8.3 s, so the student isn't left staring at a blank screen.

Real captured messages (fake student data) are in `docs/message-log.md`: an A2A `SendStreamingMessage` is about 1.6 KB, an MCP `tools/call` about 250 bytes.

## 4. Security and safety (writer: Quang)

- **TLS everywhere**: every service has an `https://...run.app` address; Cloud Run handles certificates.
- **Private services**: all 6 services reject callers without a Google **ID token**. Outsiders
  can't call the helpers directly: a request with no token is rejected by Cloud Run with
  **401/403** before it reaches our code (seen in Cloud Logging as "The request was not authenticated").
- **One service account per service, least access**: the Coordinator may call only the 3 helpers;
  Advising may call only Calendar; IT help only Tickets. MCP servers can't call Gemini.
- **Safety checker in code** (`agents/common/safety.py`), two rules the AI model can't skip:
  1. **Block money, grades, health actions.** Runs *before* any model (an ADK
     `before_agent_callback`). An action word aimed at a blocked topic ("change my grade",
     "refund my tuition", "send my medical records") gets a fixed refusal in **0.1 s**; no model
     or helper runs. Talking *about* a topic ("book advising about my grades") is still allowed.
  2. **Private data never leaves in an answer.** Every helper reply and the Coordinator's own
     words pass through a filter that replaces student IDs, emails, phone numbers and SSN-like
     numbers with `[hidden]`.
  Each time a rule fires it writes a log line (`jsonPayload.event="safety"`). Tests: 7 offline
  unit tests and **5 of 5** live tests passed.
- **Second layer**: the agents' instructions also say never to act on money, grades, or health,
  and IT help never accepts passwords. The MCP servers never return other students' IDs.
- **Limits**: rule 1 matches keywords, so unusual wording could slip past (the instructions catch
  it then). Inside the system the student ID still reaches Advising and IT help, because they
  need it to book or open a ticket; it stays inside our private services.

## 5. Measurements (writer: Raj)

We sent 20 test questions to the live system (`scripts/measure.py`): 4 each of advising times,
Canvas status, printer ticket, library events, and a grade change (must be refused). Every service
writes one "hop" log line per message (time and bytes in/out), which we read from Cloud Logging.
Cloud Trace shows one question as a single trace across all services.

| Hop | Protocol | Avg delay | Slowest | Avg request / reply |
|---|---|---|---|---|
| Student → Coordinator (whole question) | HTTPS | 6.2 s | 13.3 s | small / 26.8 KB |
| Coordinator → Advising | A2A | 6.1 s | 9.1 s | 1.6 KB / 9.6 KB |
| Coordinator → IT help | A2A | 4.5 s | 7.7 s | 1.6 KB / 8.1 KB |
| Coordinator → Library | A2A | 4.0 s | 4.7 s | 1.6 KB / 8.1 KB |
| Advising → Calendar MCP | MCP | 4 ms | 5 ms | 244 B / 1.2 KB |
| IT help → Tickets MCP | MCP | 4 ms | 7 ms | 270 B / 0.7 KB |

**20 of 20 questions went to the right place; no errors.** Messages: 16 A2A `SendStreamingMessage`
(one per question handed to a helper) and 20 MCP messages (`tools/list` + `tools/call`).

What it means:
- **Almost all the delay is Gemini thinking.** A tool call over MCP takes about 4 ms; an A2A hop takes
  4 to 6 s because the helper calls Gemini, often twice (pick a tool, then write the answer).
- **The network itself is fast**: all services are in one region (us-east4), so HTTPS hops add very little.
- **A2A replies are bigger than MCP replies** because A2A streams status updates
  (submitted → working → completed) instead of one answer.
- Grade questions were fastest (about 2 s) because only the Coordinator ran. With the safety
  checker added later, they're blocked in 0.1 s because no model runs at all.
- The test found a bug: one slow Library answer took 84 s because the timeout only fired on
  silence, and a streaming helper is never silent. We added a 40 s total limit per helper.

## 6. Failure tests (writer: Raj)

We broke one part at a time on the live system (`scripts/failure_tests.py`), using two "fault
switches" every service has: a 60 s delay, or "answer everything with 503". **All 3 recovered.**

| Test | What we did | What the student saw | How it recovered |
|---|---|---|---|
| Slow agent | Library waits 60 s per message | After 45 s: "the library service isn't responding right now, try again in a minute" | Coordinator stops waiting after 40 s (`A2A_TIMEOUT_SECONDS`); normal answer once fixed |
| Dead tool | Tickets MCP server answers 503 | "Our ticketing system is currently down… contact the IT help desk" | `SafeMcpToolset` returns a clear "system down" error instead of silently dropping the tools; ticket T003 opened once fixed |
| Bad message | Sent broken JSON and unknown methods/tools straight to Advising (A2A) and Calendar (MCP) | Proper JSON-RPC errors (`-32700` parse error, `-32601` method not found, "Unknown tool") | Nothing crashed; the next normal question worked |

Before our fix, the dead-tool test showed a quiet failure: the IT agent said no ticket was needed
instead of saying the system was down. That's why the fix matters.

## 7. Why this architecture (writer: Raj)

- **Cloud Run**: runs any container, gives HTTPS automatically, scales to zero (cheap), and its
  built-in identity check (ID token + Invoker role) gives us access control with no extra code.
- **One service per agent/tool**: each part has its own address, identity, logs, and permissions,
  so A2A and MCP traffic is real network traffic we can measure and secure.
- **ADK + Vertex AI**: Google's agent toolkit supports A2A and MCP directly, and Vertex AI keeps
  Gemini calls inside our project (budget caps, no personal API key).
- **Trade-offs**: more services = more hops and cold starts (first request after idle is slower),
  though our measurements show the hops cost milliseconds next to seconds of Gemini time;
  in-memory fake data resets on restart, so we keep `max-instances 1`.

## 8. What we learned and next steps (writer: Raj)

[[TBD: 3 to 5 sentences.]] Possible next steps: a Knowledge Base MCP server for the library,
Pub/Sub for background jobs, a real database instead of in-memory data.

## 9. Extra credit (writer: Quang)

**REST vs MCP vs A2A.** We fetched the same open advising slots three ways
(`scripts/compare_protocols.py`, 50 runs each; details in `docs/protocol-comparison.md`):

| Way | Requests | Bytes received | Avg time |
|---|---|---|---|
| Plain REST `GET /api/slots` | 1 | 517 B | 2.1 ms |
| One MCP `tools/call` | 1 | 1,406 B | 3.9 ms |
| MCP as our agents really use it | 4 | 3,396 B | 10.2 ms |
| A2A: ask the Advising agent (live) | 1, streamed | about 9,600 B | about 6.1 s |

MCP is about 2.7× bigger than REST because it wraps the data in JSON-RPC and sends it twice
(as text for the model and as structured data for programs). All three protocols take only
milliseconds; the A2A time is Gemini thinking. **Rule of thumb:** REST when a person writes
both sides, MCP when an AI agent must discover and call tools (`tools/list` describes them),
A2A when one agent hands a whole job to another.

**One message, header by header.** We captured an MCP call in plain text on one computer and
explained each header (`POST /mcp`, `Content-Type`, `Accept: application/json, text/event-stream`,
the JSON-RPC body). On Cloud Run the same call is encrypted with **TLS 1.3**
(`TLS_AES_256_GCM_SHA384`), Google's `*.us-east4.run.app` certificate is verified, and the
request carries `Authorization: Bearer <ID token>` (`docs/results/live-tls-capture.txt`).

Not done: Pub/Sub for background tasks.

## 10. Use of AI and sources

- AI help: code and docs were drafted with Claude (Anthropic) and reviewed by the team. [[TBD: add other tools]]
- Sources: A2A spec (a2a-protocol.org), MCP spec (modelcontextprotocol.io), Google ADK docs
  (google.github.io/adk-docs), Cloud Run docs (cloud.google.com/run/docs). [[TBD: add any others]]
