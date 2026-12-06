# Q&A prep sheet

Short answers both team members can give. Say the **bold** line first; add detail only if asked.

## Why this cloud architecture?

**Q: Why Cloud Run instead of one server or a VM?**
**Each agent and tool is its own small web service, and Cloud Run runs containers with HTTPS, identity checks, and logging built in.**
A VM would need us to set up TLS certificates, firewalls, and scaling by hand. Cloud Run scales to
zero when idle, so it costs almost nothing for a class project.

**Q: Why split into 6 services? Wouldn't one program be faster?**
**Yes, one program is faster, but then there is no network traffic to study or secure.**
Separate services give each part its own address, identity, permissions, and logs. That's the point
of a Data Communication project: real A2A and MCP messages crossing a real network. Cost: extra hops
and cold starts. But we measured it: an MCP hop takes about 4 ms, while Gemini takes seconds, so the extra hops barely matter.

**Q: Why Google ADK and Vertex AI?**
**ADK supports A2A and MCP out of the box, and Vertex AI runs Gemini inside our own project.**
So Gemini calls use our service accounts and our budget caps ($10), not a personal API key.

**Q: Why us-east4?**
**It's Northern Virginia, the closest Google region to Richmond, so lower delay for us.**

**Q: Why one container image for all services?**
**Simpler: build once, then each service runs it with a different start command** (see `deploy/deploy.sh`).

**Q: Why `max-instances 1`?**
**It caps cost, and our ticket numbering ("highest number + 1") assumes one copy.** Data itself is in
Firestore, so more copies would share it; a bigger system would make ticket IDs with a Firestore transaction or counter.

**Q: Where is the data stored, and why Firestore?**
**In Firestore, Google's serverless document database: collections `students`, `slots`, `tickets`, `books`, `events`.**
Why: no server to run (fits Cloud Run), free tier covers us, data survives restarts, and each service signs in with
its own service account (no passwords). Only calendar-mcp, tickets-mcp and library have the `datastore.user` role.
Booking uses a **transaction** (check "still free?" and book in one step), so two students can't get the same slot.
On a laptop and in tests, the same code uses memory instead (`DATA_SOURCE` not set).

## How does data move through the system?

**Q: Walk us through one request.**
**Browser → Coordinator (HTTPS) → Gemini picks a helper → helper (A2A) → Gemini picks a tool → MCP server → answers flow back the same way, streamed.**
See the message-flow diagram in `docs/architecture.md`.

**Q: What's the difference between A2A and MCP?**
**A2A is agent-to-agent: "please do this job." MCP is agent-to-tool: "run this one function."**
A2A sends a task and the other agent decides how to do it. MCP calls a fixed tool with fixed inputs.
Both use JSON-RPC 2.0 over HTTPS.

**Q: What is JSON-RPC?**
**A JSON message that says which function to run (`method`), its inputs (`params`), and an `id` so the reply can be matched.**
Example: `{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"list_slots"}}`.

**Q: What is an Agent Card?**
**A JSON "business card" each helper publishes at `/.well-known/agent-card.json`: name, description, skills, and URL.**
The Coordinator reads it before the first call so it knows where and how to send jobs.

**Q: How does streaming work?**
**The server keeps the HTTP connection open and sends pieces as they're ready (Server-Sent Events, SSE).**
Between agents, A2A streams task updates (submitted → working → done). `HelperAgent._progress`
(`agents/coordinator/agent.py`) turns them into progress lines for the student, like
"⏳ The IT help agent is using the tool create_ticket...". In our test they arrived at 4.0 s and
6.2 s, and the answer at 8.3 s (`docs/results/stream-demo.txt`).

**Q: How does the Coordinator choose a helper?**
**Gemini reads each helper's name and description and decides; no keyword rules.** For a one-topic question it calls ADK's built-in `transfer_to_agent` tool and the helper answers directly (with streaming progress). For a question that needs two or three helpers, it calls them as tools (`ask_advising`, `ask_it_help`, `ask_library`, ADK `AgentTool`), possibly at the same time, then combines their answers into one reply. Each of those calls is still an A2A message.

## Security

**Q: How is it secured?**
**Three layers: HTTPS on every link, every service private, and one robot identity per service with least access.**

**Q: What stops someone on the internet from calling the IT agent directly?**
**Cloud Run rejects any request without a valid Google ID token, and only sa-coordinator has the Invoker role on it.** Demo: `curl` without a token returns 401/403, and our code never even sees it.

**Q: What is an ID token?**
**A short-lived (1 hour) signed note from Google: "this request is from service account X, for URL Y."**
Our code gets it in `agents/common/cloud_auth.py` and puts it in the `Authorization: Bearer ...` header.

**Q: How do you stop private data leaving the system?**
**A safety checker in code (`agents/common/safety.py`) with two rules the AI can't skip.**
Rule 1 runs before any model: an action word aimed at money/grades/health ("change my grade") gets a fixed refusal in 0.1 s. Just talking *about* them ("book advising about my grades") is allowed.
Rule 2 replaces student IDs, emails, phones and SSN-like numbers with `[hidden]` in every answer.
7 unit tests and 5 of 5 live tests passed. The agents' instructions are a second layer.

**Q: Why do it in code if the instructions already say it?**
**An AI model can make mistakes or be talked around; a Python `if` can't.** It's also faster and
cheaper: a blocked request never calls Gemini.

**Q: What is a callback?**
**A function ADK calls at a fixed moment**, like "before the agent runs" (`before_agent_callback`)
or "after the model answers" (`after_model_callback`). Like an event listener in JavaScript.

## Measurements and failures

**Q: Where does most of the delay come from?** **Gemini thinking.** Average question 6.2 s (slowest 13.3 s); an A2A hop 4 to 6 s; an MCP tool call about 4 ms. See `docs/measurements.md`.
**Q: What happens if a tool server is down?** **The agent tells the student plainly that the ticket system is down.** `SafeMcpToolset` (`agents/common/safe_mcp.py`) swaps in stand-in tools that return "system down". Without it, ADK silently dropped the tools and the agent said no ticket was needed.
**Q: What happens if a helper is slow?** **The Coordinator gives each helper 40 seconds in total, then tells the student to try again.** A normal timeout didn't work because a streaming helper keeps sending small updates, so it never goes silent (we saw one 84 s answer before the fix).
**Q: Bad message?** **Both protocols check messages first and answer with a standard JSON-RPC error** (`-32700` parse error, `-32601` method not found; an unknown MCP tool returns "Unknown tool"). Nothing crashes.

## Extra credit

**Q: Why use MCP or A2A instead of a plain REST API?**
**REST is smallest and fastest, but the caller must already know the URL and data format. MCP lets an AI agent discover tools by itself; A2A hands a whole job to another agent.**
We measured the same slot lookup: REST 517 bytes in 2.1 ms, one MCP call 1,406 bytes in 3.9 ms,
A2A about 9,600 bytes in about 6 s (mostly Gemini). The extra MCP bytes are JSON-RPC wrapping plus
the data sent twice (text for the model, structured data for programs). Milliseconds don't matter
next to seconds of Gemini time. See `docs/protocol-comparison.md`.

**Q: What's in the headers of one MCP call?**
**`POST /mcp`, `Content-Type: application/json`, `Accept: application/json, text/event-stream` (MCP needs both), and on Cloud Run `Authorization: Bearer <ID token>`.**
The body is JSON-RPC (`method`, `params`, `id`). On Cloud Run it's all inside **TLS 1.3**, with
Google's `*.us-east4.run.app` certificate checked by the client.

## Honest limits (good to admit if asked)

- Data is fake. Every deploy re-seeds the starter records (e.g. booked demo slots become free again).
- `datastore.user` is project-wide: IAM can't limit a service to one Firestore collection.
- Library agent uses Python functions, not an MCP server (we have the required 2 MCP servers).
- Safety rule 1 matches keywords, so unusual wording could slip past (the model's instructions are the backup).
- The student ID still travels inside the system to Advising and IT help (they need it); it's hidden only in answers to the student.
- The Coordinator hands off to one helper per turn; a two-part question may be answered one part at a time (check this in rehearsal).
