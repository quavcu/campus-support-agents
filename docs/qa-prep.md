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
**Our fake data lives in memory. Two copies would each have different data.** A real system would use a database.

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
A helper sends "working" status updates, then the final answer. We hide the duplicate updates in
`HelperAgent` (`agents/coordinator/agent.py`).

**Q: How does the Coordinator choose a helper?**
**Gemini reads each helper's name and description and calls a built-in `transfer_to_agent` tool.**

## Security

**Q: How is it secured?**
**Three layers: HTTPS on every link, every service private, and one robot identity per service with least access.**

**Q: What stops someone on the internet from calling the IT agent directly?**
**Cloud Run rejects any request without a valid Google ID token, and only sa-coordinator has the Invoker role on it.** Demo: `curl` without a token returns 401/403, and our code never even sees it.

**Q: What is an ID token?**
**A short-lived (1 hour) signed note from Google: "this request is from service account X, for URL Y."**
Our code gets it in `agents/common/cloud_auth.py` and puts it in the `Authorization: Bearer ...` header.

**Q: How do you stop private data leaving the system?**
**Agents refuse money, grades, and health; IT never accepts passwords; MCP tools never return other students' IDs.**
In our 20-question test the grade request was refused 4 of 4 times, without reaching any helper.

## Measurements and failures

**Q: Where does most of the delay come from?** **Gemini thinking.** Average question 6.2 s (slowest 13.3 s); an A2A hop 4 to 6 s; an MCP tool call about 4 ms. See `docs/measurements.md`.
**Q: What happens if a tool server is down?** **The agent tells the student plainly that the ticket system is down.** `SafeMcpToolset` (`agents/common/safe_mcp.py`) swaps in stand-in tools that return "system down". Without it, ADK silently dropped the tools and the agent said no ticket was needed.
**Q: What happens if a helper is slow?** **The Coordinator gives each helper 40 seconds in total, then tells the student to try again.** A normal timeout didn't work because a streaming helper keeps sending small updates, so it never goes silent (we saw one 84 s answer before the fix).
**Q: Bad message?** **Both protocols check messages first and answer with a standard JSON-RPC error** (`-32700` parse error, `-32601` method not found; an unknown MCP tool returns "Unknown tool"). Nothing crashes.

## Honest limits (good to admit if asked)

- Fake in-memory data, reset on restart.
- Library agent uses Python functions, not an MCP server (we have the required 2 MCP servers).
- The Coordinator hands off to one helper per turn; a two-part question may be answered one part at a time (check this in rehearsal).
