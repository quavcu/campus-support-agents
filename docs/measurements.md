# Measurements (Milestone 5)

**What we did:** sent 20 test questions to the live system on Cloud Run (us-east4) on
2026-12-05 with `python3 scripts/measure.py`, then read each service's "hop" log lines
from Cloud Logging. Raw data: [results/requests.csv](results/requests.csv) (one row per
question) and [results/hops.csv](results/hops.csv) (one row per hop).

The 20 questions were 5 kinds × 4: advising open times, Canvas status, open a printer
ticket, library events, and a grade-change request (must be refused).

**Result: 20 of 20 questions went to the right place.** The grade question was refused by
the Coordinator itself and never sent to a helper.

## Delay and size per hop

A **hop** is one jump of a message from one service to another.
**Delay** = time inside the receiving service, from the moment the request arrives until the
last byte of the reply leaves (measured by `HopLogMiddleware` in
`agents/common/observability.py`). The first row is measured from outside, so it is the
full wait a student feels.

| Hop | Protocol | Messages | Avg delay | Slowest | Avg request | Avg reply |
|---|---|---|---|---|---|---|
| Student → Coordinator (whole question) | HTTP `/run` | 20 | 6.2 s | 13.3 s | small | 26.8 KB |
| Coordinator → Advising | A2A | 4 | 6.1 s | 9.1 s | 1.6 KB | 9.6 KB |
| Coordinator → IT help | A2A | 8 | 4.5 s | 7.7 s | 1.6 KB | 8.1 KB |
| Coordinator → Library | A2A | 4 | 4.0 s | 4.7 s | 1.6 KB | 8.1 KB |
| Advising → Calendar MCP | MCP | 8 | 4 ms | 5 ms | 244 B | 1.2 KB |
| IT help → Tickets MCP | MCP | 12 | 4 ms | 7 ms | 270 B | 0.7 KB |

Message types seen (JSON-RPC `method`):
- A2A: `SendStreamingMessage` (one per question that was handed to a helper).
- MCP: `tools/list` (agent asks "what tools do you have?") and `tools/call` (agent runs a tool).
  Each question = 1 `tools/list` + 1 `tools/call`. IT help also did a `tools/list` for the
  4 Canvas questions, where it only needed its own status tool.

## Message count and total size (all 20 questions)

| Link | Messages | Total sent | Total received |
|---|---|---|---|
| Student → Coordinator (`/run`) | 20 | small (one question each) | 535 KB (the full list of steps for each question) |
| Coordinator ↔ helpers (A2A) | 16 | 25.7 KB | 135.2 KB |
| Helpers ↔ MCP tool servers (MCP) | 20 | 5.2 KB | 17.8 KB |

So 36 messages crossed between our services for 20 questions: 16 A2A hand-overs (4 grade
questions never left the Coordinator) and 20 MCP tool messages. Counts and sizes come from the
hop logs (`req_bytes`, `resp_bytes`), summed from [results/hops.csv](results/hops.csv)
(messages × average size).

## What the numbers mean

- **Almost all the time is Gemini thinking.** MCP tool calls take about 4 ms. An A2A hop takes
  4–6 s because the helper calls Gemini (often twice: once to pick a tool, once to write the answer).
  The Coordinator calls Gemini too, to pick the helper.
- **Grade questions are fastest (about 2 s)** because only the Coordinator runs.
- **A2A messages are bigger than MCP messages.** The A2A request carries the question plus
  context about what the Coordinator did (1.6 KB). The reply is a *stream* of status updates
  (submitted → working → completed), which is why it is 8–10 KB.
- **Network time between services is tiny** compared to model time: all services are in the
  same region (us-east4), and every hop is HTTPS with a Google ID token.

## A problem the first run found

In a first run (before the final code), one Library answer took **84 s**, and the
Coordinator kept waiting, so the student's request hit our 120 s test limit. The cause:
httpx's timeout only fires when *nothing* arrives for 30 s, but a streaming helper keeps
sending small updates. Fix: `HelperAgent` in `agents/coordinator/agent.py` now enforces a
**total** limit of 40 s per helper answer (`A2A_TIMEOUT_SECONDS`), then replies with a clear
"service isn't responding" message. Failure test 1 checks this.

## Where to see it live

- **Cloud Logging:** Logs Explorer, query `jsonPayload.event="hop"`. Each line shows service,
  message type, status, ms, and bytes in and out.
- **Cloud Trace:** Trace Explorer. Every service sends spans, and a `traceparent` header
  rides along on every A2A and MCP call, so one question shows up as one trace across services.
  (You can also see the same `traceparent` inside the MCP messages in
  [message-log.md](message-log.md).) Checked on 2026-12-05: spans from the Coordinator,
  helpers and MCP servers all show up (`invoke_agent it_help`, `a2a.server…`, `POST /mcp`).
  Note: Cloud Run marks many requests "don't record" (not sampled), so we set
  `OTEL_TRACES_SAMPLER=always_on` in `deploy/deploy.sh` to record every request.

![Cloud Trace explorer](images/cloud-trace-explorer.jpg)

## Cost

These 20 questions used about 60 Gemini calls on gemini-3.8-flash, which costs a few cents.
Cloud Run, Logging and Trace stayed inside the free tier.

## Speed tweaks and a re-test (2026-12-06)

We tried two free speed-ups: Cloud Run **startup CPU boost** (`--cpu-boost`) and a **low Gemini
"thinking" level** for all 4 agents (`agents/common/model_settings.py`). Then we sent the same 20
questions twice, once with `low` and once with Gemini's default (`medium`), switching with the
`THINKING_LEVEL` setting so the code stayed the same.

| Setting | Avg answer time* | Middle (median) answer | Slowest |
|---|---|---|---|
| low thinking | 12.6 s | 7.3 s | 30.4 s |
| default (medium) thinking | 15.7 s | 12.4 s | 35.9 s |

\* Questions that reach a helper (grade questions are refused in 0.1 s and left out): 16 per
run, except that the low run leaves out its first question (62 s), because it came right after a
redeploy and included cold starts.

- **Low thinking was faster**, so it stays the default.
- **Both were slower than our 2026-12-05 run** (helpers answered in 4 to 6 s then). The code
  path is the same, so the extra time is Gemini's own response time on that evening. AI model
  speed changes from hour to hour, which is worth saying in Q&A.
- **Cold starts are the biggest single delay:** the first question after a redeploy took 62 s
  while every service started. On demo day, `bash deploy/warm.sh on` keeps every service
  running so this never happens in front of the class.
