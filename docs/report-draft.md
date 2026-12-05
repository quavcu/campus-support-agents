# Final report (draft): Multi-Agent Campus Support System on GCP

INFO 520 Data Communication, Fall 2026 · Team: Quang [[TBD: partner name]]
Repo: github.com/quavcu/campus-support-agents · Target length: 2 to 3 pages.

> Remaining `[[TBD]]` spots are team choices (names, who writes what, reflections).
> Numbers come from `docs/measurements.md`, `docs/failure-tests.md`, `docs/message-log.md`.
> Each section says who writes it, so both members write part of the report (a course rule).

---

## 1. The problem (writer: [[TBD]])

Students ask one question that touches several offices: *"Move my advising meeting, and my
laptop can't get on Wi-Fi."* One AI agent doing everything gets confused and needs access to
everything. We split the work across a team of small agents, each with one job and only the
access that job needs, and we studied the network traffic between them.

## 2. What we built (writer: [[TBD]])

- **Coordinator agent**: reads the question and hands it to the right helper. It refuses
  money, grades, and health questions.
- **Advising agent**: lists and books advising slots using the **Calendar MCP server**.
- **IT help agent**: checks system status and opens or looks up tickets using the **Tickets MCP server**.
- **Library and events agent**: searches books and lists campus events.
- **2 MCP servers** (Calendar, Tickets): small tool servers with fake data.

All agents are written in Python with **Google ADK** and use **Gemini** on **Vertex AI
(Gemini Enterprise Agent Platform)**. All data is fake. See `docs/architecture.md` for both diagrams.

## 3. How data moves (writer: [[TBD]])

1. The student types in the ADK chat page. The browser sends it over **HTTPS** to the Coordinator;
   the reply streams back with **SSE** (the server sends the answer in pieces as it's ready).
2. The Coordinator asks Gemini which helper fits, then sends the job to that helper with **A2A**.
   Before the first call it downloads the helper's **Agent Card** (a JSON "business card" at
   `/.well-known/agent-card.json`).
3. The helper asks Gemini what to do. If it needs a tool it calls the **MCP** server.
4. A2A and MCP are both **JSON-RPC 2.0 over HTTPS**: a JSON request with `method` and `params`,
   and a JSON reply with the same `id`.
5. The helper streams "working" updates, then the final answer, back to the Coordinator.

Real captured messages (fake student data) are in `docs/message-log.md`: an A2A `SendStreamingMessage` is about 1.6 KB, an MCP `tools/call` about 250 bytes.

## 4. Security and safety (writer: [[TBD]])

- **TLS everywhere**: every service has an `https://...run.app` address; Cloud Run handles certificates.
- **Private services**: all 6 services reject callers without a Google **ID token**. Outsiders
  can't call the helpers directly: a request with no token is rejected by Cloud Run with
  **401/403** before it reaches our code (seen in Cloud Logging as "The request was not authenticated").
- **One service account per service, least access**: the Coordinator may call only the 3 helpers;
  Advising may call only Calendar; IT help only Tickets. MCP servers can't call Gemini.
- **Safety rules**: the Coordinator refuses money, grades, and health requests; IT help never
  accepts passwords; the MCP servers never return other students' IDs (private data stays inside).
  These rules are in the agents' instructions; the grade question was refused 4 out of 4 times
  in our measurement run, without ever reaching a helper.

## 5. Measurements (writer: [[TBD]])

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
- Grade questions were fastest (about 2 s) because only the Coordinator ran.
- The test found a bug: one slow Library answer took 84 s because the timeout only fired on
  silence, and a streaming helper is never silent. We added a 40 s total limit per helper.

## 6. Failure tests (writer: [[TBD]])

We broke one part at a time on the live system (`scripts/failure_tests.py`), using two "fault
switches" every service has: a 60 s delay, or "answer everything with 503". **All 3 recovered.**

| Test | What we did | What the student saw | How it recovered |
|---|---|---|---|
| Slow agent | Library waits 60 s per message | After 45 s: "the library service isn't responding right now, try again in a minute" | Coordinator stops waiting after 40 s (`A2A_TIMEOUT_SECONDS`); normal answer once fixed |
| Dead tool | Tickets MCP server answers 503 | "Our ticketing system is currently down… contact the IT help desk" | `SafeMcpToolset` returns a clear "system down" error instead of silently dropping the tools; ticket T003 opened once fixed |
| Bad message | Sent broken JSON and unknown methods/tools straight to Advising (A2A) and Calendar (MCP) | Proper JSON-RPC errors (`-32700` parse error, `-32601` method not found, "Unknown tool") | Nothing crashed; the next normal question worked |

Before our fix, the dead-tool test showed a quiet failure: the IT agent said no ticket was needed
instead of saying the system was down. That's why the fix matters.

## 7. Why this architecture (writer: [[TBD]])

- **Cloud Run**: runs any container, gives HTTPS automatically, scales to zero (cheap), and its
  built-in identity check (ID token + Invoker role) gives us access control with no extra code.
- **One service per agent/tool**: each part has its own address, identity, logs, and permissions,
  so A2A and MCP traffic is real network traffic we can measure and secure.
- **ADK + Vertex AI**: Google's agent toolkit supports A2A and MCP directly, and Vertex AI keeps
  Gemini calls inside our project (budget caps, no personal API key).
- **Trade-offs**: more services = more hops and cold starts (first request after idle is slower),
  though our measurements show the hops cost milliseconds next to seconds of Gemini time;
  in-memory fake data resets on restart, so we keep `max-instances 1`.

## 8. What we learned and next steps (writers: both)

[[TBD: 3 to 5 sentences each.]] Possible next steps: a Knowledge Base MCP server for the library,
Pub/Sub for background jobs, a real database instead of in-memory data.

## 9. Use of AI and sources

- AI help: code and docs were drafted with Claude (Anthropic) and reviewed by the team. [[TBD: add other tools]]
- Sources: A2A spec (a2a-protocol.org), MCP spec (modelcontextprotocol.io), Google ADK docs
  (google.github.io/adk-docs), Cloud Run docs (cloud.google.com/run/docs). [[TBD: add any others]]
