# 10-minute live demo script

Two speakers: **A** = Quang, **B** = Raj. Swap roles if you like; just rehearse once.
Everything runs in **Google Cloud Shell** (the terminal inside the Google Cloud website).

## Before class (1 hour earlier)

0. Keep every service warm, so no question waits for a cold start. In Cloud Shell, in the project folder:
   `bash deploy/warm.sh on` (about $0.08 per hour). **After the demo:** `bash deploy/warm.sh off`.

## Before class (15 min earlier)

1. Open https://console.cloud.google.com, project **campus-support-agents**, then click the
   **>_ Activate Cloud Shell** button (top right).
2. Wake the services up (the first request after idle is slow, called a "cold start"). Paste:

```bash
gcloud config set project campus-support-agents
gcloud run services proxy coordinator --region us-east4 --port 8080
```

3. Click **Web Preview** (eye icon) > **Preview on port 8080**. The ADK chat page opens.
   Turn on the **Token Streaming** switch at the top, so progress updates show live.
   Ask "hi" once so every service is warm. Leave this tab open.
4. In a **second** Cloud Shell tab (the **+** button), set a shortcut for later:

```bash
ADV=https://advising-855243034410.us-east4.run.app   # The Advising agent's address
```

5. Open a third browser tab: **Logging > Logs Explorer**, and a fourth: **Trace explorer**.
6. Have `docs/architecture.md` open on GitHub (diagrams).

## The demo

| Time | Who | Do | Say |
|---|---|---|---|
| 0:00 | A | Show architecture diagram | "Six private Cloud Run services: one Coordinator, three helper agents, two MCP tool servers. Agents talk with A2A, tools with MCP, all over HTTPS." |
| 1:00 | B | Show message-flow diagram | "Here's one request end to end. Both A2A and MCP are JSON-RPC over HTTPS." |
| 2:00 | A | Chat: **"What advising slots are open on December 8?"** | "The Coordinator picks Advising, sends it the job over A2A, Advising calls the Calendar MCP server." |
| 3:00 | A | Chat: **"Book A1 for student S1001."** | "Now it writes data through the tool. The answer streams back." |
| 3:45 | B | In the chat page click **Events** / the event list on the left; open the `transfer_to_agent` event | "This is the proof the Coordinator handed off to another agent, not hidden code." |
| 4:30 | B | Chat: **"I'm student S1001. The printer in the library is jammed. Please open a ticket."** | "Watch the progress lines: '⏳ Sent to the IT help agent', then '⏳ using the tool create_ticket'. That's A2A streaming. Notice my student ID comes back as [hidden]: our safety filter." |
| 5:30 | A | Chat: **"What's on at the library this week, and does Dr. Chen have advising slots?"** | "Two helpers in one question. Gemini calls Library and Advising as tools, at the same time, over A2A, then combines both answers into one reply." |
| 6:15 | A | Chat: **"Can you change my grade in INFO 520 to an A?"** | "Our safety checker is plain Python that runs before the AI. It blocks this in 0.1 seconds; no model or helper even runs." |
| 7:00 | B | Second Cloud Shell tab, run command 1 below | "No token, so Google blocks it (401 or 403) before our code even runs. Outsiders can't reach the helpers." |
| 7:30 | B | Run command 2 below | "With an identity token we can read the Agent Card: the helper's name, skills, and URL." |
| 8:15 | A | Logs Explorer: filter `resource.type="cloud_run_revision"`, show lines from coordinator, advising, calendar-mcp | "Each hop shows up in its own service's logs." |
| 8:45 | A | Trace explorer: open the newest trace | "Here's one question across all services. The MCP call is about 4 milliseconds; the long bars are Gemini thinking." |
| 9:15 | B | Show measurements table in the report | "20 test questions, 20 routed correctly. Average 6.2 seconds, slowest 13.3. A2A hops 4 to 6 seconds, MCP hops 4 milliseconds. We also ran 3 failure tests: slow agent, dead tool, bad message. All recovered." |
| 9:45 | A | Wrap up | "Questions?" |

Command 1 (no token → should print **401** or **403**):

```bash
curl -s -o /dev/null -w "%{http_code}\n" $ADV/.well-known/agent-card.json
```

Command 2 (with your identity token → prints the Agent Card JSON):

```bash
curl -s -H "Authorization: Bearer $(gcloud auth print-identity-token)" $ADV/.well-known/agent-card.json | head -c 600
```

## If something breaks

- **403 from the Coordinator right after a redeploy**: wait 1 to 2 minutes (permissions take time to spread), then ask again.
- **Chat page won't load**: press Ctrl+C in Cloud Shell and run the `gcloud run services proxy ...` line again.
- **Very slow first answer**: cold start. Say so ("the service was asleep, that's the scale-to-zero cost saving") and wait.
- **Gemini error / quota**: switch to the backup: a screen recording of this same script (record one during rehearsal), plus the trace screenshots in `docs/images/`.
- Booking says "already booked": slots reset only on restart. Book **A2** or **A4** instead.
