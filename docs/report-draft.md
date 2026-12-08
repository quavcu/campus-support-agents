# Final report: Multi-Agent Campus Support System on GCP

INFO 520 Data Communication, Fall 2026 · Team: Quang, Raj
Repo: github.com/quavcu/campus-support-agents · Target length: 2 to 3 pages.

> **Still to write (marked ✍️ below):** personal reflections (Quang and Raj, each in your own
> words), and the AI tools/sources list in section 11. Everything else is filled in from the repo.
> Numbers come from `docs/measurements.md`, `docs/failure-tests.md`, `docs/live-tests.md`,
> `docs/message-log.md` and `docs/results/`. Each section says who owns it: read it, and change
> any wording so you can explain it yourself in the Q&A.

---

## 1. The problem (writer: Quang)

Students ask one question that touches several offices: *"Move my advising meeting, and my
laptop can't get on Wi-Fi."* One AI agent doing everything gets confused and needs access to
everything. We split the work across a team of small agents, each with one job and only the
access that job needs, and we studied the network traffic between them.

## 2. What we built (writer: Quang)

- **Coordinator agent**: reads the question and lets Gemini decide which helper(s) should answer.
  A one-topic question is handed to one helper. A multi-part question ("my Wi-Fi drops, and what's
  on at the library?") is **fanned out**: the Coordinator asks several helpers and combines their
  answers into one reply. The choice is made by the AI model, not by keyword rules. A **safety
  checker** written in code blocks money, grades, and health actions and hides private data.
- **Advising agent**: lists and books advising slots using the **Calendar MCP server**.
- **IT help agent**: checks system status and opens or looks up tickets using the **Tickets MCP server**.
- **Library and events agent**: searches books and lists campus events.
- **2 MCP servers** (Calendar, Tickets): small tool servers the agents call.
- **Firestore database**: all fake data (students, advising slots and bookings, tickets, books,
  events) lives in Google's cloud document database (Native mode, us-east4). Only Calendar,
  Tickets and Library may read or write it. A booking uses a **transaction**, so two students can't
  grab the same slot. Data survives restarts; `scripts/seed_data.py` resets it to the starter data.

All agents are written in Python with **Google ADK** and use **Gemini** (`gemini-3.8-flash`) on
**Vertex AI (Gemini Enterprise Agent Platform)**. The 6 services run on **Cloud Run in us-east4**
(Northern Virginia). All data is fake (test student IDs look like `S1001`). See
`docs/architecture.md` for both diagrams.

## 3. How data moves (writer: Quang)

1. The student types in the ADK chat page. The browser sends it over **HTTPS** to the Coordinator;
   the reply streams back with **SSE** (the server sends the answer in pieces as it's ready).
2. The Coordinator asks Gemini which helper fits, then sends the job to that helper with **A2A**.
   For a multi-part question it calls `ask_advising`, `ask_it_help` and/or `ask_library` (each one
   an A2A call to a helper) and writes one combined answer.
   Before the first call it downloads the helper's **Agent Card** (a JSON "business card" at
   `/.well-known/agent-card.json`).
3. The helper asks Gemini what to do. If it needs a tool it calls the **MCP** server, which reads
   or writes Firestore and returns the result.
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
  Advising may call only Calendar; IT help only Tickets. MCP servers can't call Gemini. Only
  Calendar, Tickets and Library may use Firestore; the Coordinator can't touch the data at all.
- **Input checks**: the tool servers refuse unknown student IDs and bad ticket input, so the AI
  can't book for a made-up student.
- **Safety checker in code** (`agents/common/safety.py`), two rules the AI model can't skip:
  1. **Block money, grades, health actions.** Runs *before* any model (an ADK
     `before_agent_callback`). An action word aimed at a blocked topic ("change my grade",
     "refund my tuition", "send my medical records") gets a fixed refusal in **0.1 s**; no model
     or helper runs. Talking *about* a topic ("book advising about my grades") is still allowed.
  2. **Private data never leaves in an answer.** Every helper reply and the Coordinator's own
     words pass through a filter that replaces student IDs, emails, phone numbers and SSN-like
     numbers with `[hidden]`.
  Each time a rule fires it writes a log line (`jsonPayload.event="safety"`). Tests: offline unit
  tests in `tests/test_safety.py` (run automatically by GitHub Actions on every push) and
  **5 of 5** live tests passed (`docs/results/safety-tests.json`).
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

*Note:* this table was measured on 2026-12-05, before data moved to Firestore and before
multi-part fan-out. We did not re-measure the per-hop numbers after those changes.

**Speed re-test (2026-12-06, `docs/measurements.md`).** We turned on Cloud Run startup CPU boost
and compared Gemini "thinking" levels on the same 20 questions:

| Setting | Avg answer | Median | Slowest |
|---|---|---|---|
| low thinking (kept) | 12.6 s | 7.3 s | 30.4 s |
| default (medium) thinking | 15.7 s | 12.4 s | 35.9 s |

Both runs were slower than on 2026-12-05 with the same code, so Gemini's own speed changes from
hour to hour. The first question after a redeploy took **62 s** because every service had to start
(a **cold start**). On demo day we run `bash deploy/warm.sh on` so services are already awake.

**Two more timeout fixes (2026-12-06).** Some Gemini calls hung for 40 to 97 s on Google's side
(Vertex AI's own latency metric showed it; every call still returned 200, no rate limits). So
every Gemini call now has a **20 s limit and one retry** (`agents/common/model_settings.py`). And
ADK waited only 5 s to connect to an MCP server, shorter than a cold start, so a sleeping
Calendar server looked "down"; we raised that to **30 s**. After both fixes the 15-question live
test (`scripts/live_test.py`) passed **15 of 15**, with answers between about 2 and 29 s.

**Other live tests (2026-12-06):** `scripts/extra_tests.py` passed 15 of 15, including 20
students trying to book the same slot at once (exactly 1 wins, thanks to the Firestore
transaction), prompt injection, bad IDs, off-topic and very long questions.
`scripts/persist_test.py` showed a booking and a ticket still there after a restart.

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
- **Firestore**: serverless (nothing to run or patch), free at our size, and its transactions
  stop double bookings. Cloud Run services are stateless, so data kept in memory would vanish on
  every restart; Firestore keeps it.
- **us-east4**: one region close to Virginia, so every service-to-service hop stays inside one
  Google region and adds only milliseconds.
- **LLM routing (not keyword rules)**: Gemini picks the helper(s), so new wording and multi-part
  questions work without us writing rules. The safety checker is the one place we use fixed
  rules, because safety must not depend on the model.
- **Trade-offs**: more services = more hops and cold starts (first request after idle is slower),
  though our measurements show the hops cost milliseconds next to seconds of Gemini time.
  We keep `max-instances 1` per service to cap cost. AI routing is flexible but slower and less
  predictable than fixed rules, and Gemini's speed varies, so we added time limits everywhere.

## 8. What we learned and next steps (writer: Raj)

Team lessons (from the tests above):
- In a multi-agent system the network is cheap and the AI model is slow: MCP hops took about
  4 ms, a helper's answer 4 to 6 s or more.
- Every network call needs a **total** time limit. Three of our bugs were waits that were too
  long (streaming helper, hung Gemini call) or too short (5 s MCP connect vs. a cold start).
- Failures must be loud: an unreachable MCP server was silently dropped until we added
  `SafeMcpToolset`, and the agent then gave a wrong but confident answer.
- Safety rules belong in code, before the model runs, not only in the prompt.

Next steps: a Knowledge Base MCP server for the library, Pub/Sub for background jobs, and
keeping one copy of each service warm (min instances) instead of a manual warm-up script.

## 9. Personal reflections

> ✍️ **Each of you writes your own paragraph (3 to 5 sentences, your own words).** Ideas to answer:
> What part did you build or test, and what was hardest? What surprised you about how the agents
> talk over the network? What would you do differently next time? How does this connect to what
> you studied in INFO 520 (HTTPS, TLS, Layer 4, latency)?

**Quang:** ✍️ *[write here]*

**Raj:** ✍️ *[write here]*

## 10. Extra credit (writer: Quang)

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

## 11. Use of AI and sources

- AI help: code and docs were drafted with Claude (Anthropic) and reviewed by the team.
  ✍️ *[Add any other AI tools either of you used, and what for.]*
- Sources: A2A spec (a2a-protocol.org), MCP spec (modelcontextprotocol.io), Google ADK docs
  (google.github.io/adk-docs), Cloud Run docs (cloud.google.com/run/docs), Firestore docs
  (cloud.google.com/firestore/docs). ✍️ *[Add class readings or other sources you used.]*
