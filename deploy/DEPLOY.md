# Deploy to Google Cloud Run (beginner steps)

This puts all 6 parts of the system on **Cloud Run** (Google's service that runs containers and gives each one an HTTPS address). You run one script. It takes about 10 minutes the first time.

## What gets built

| Cloud Run service | What it is | Who may call it | Its service account |
|---|---|---|---|
| `coordinator` | Front desk + chat page | You (through a proxy) | `sa-coordinator` |
| `advising` | Helper agent (A2A) | Only `sa-coordinator` | `sa-advising` |
| `it-help` | Helper agent (A2A) | Only `sa-coordinator` | `sa-it-help` |
| `library` | Helper agent (A2A) | Only `sa-coordinator` | `sa-library` |
| `calendar-mcp` | Calendar tool server (MCP) | Only `sa-advising` | `sa-calendar-mcp` |
| `tickets-mcp` | Tickets tool server (MCP) | Only `sa-it-help` | `sa-tickets-mcp` |

**Words to know**

- **Service account**: a "robot user" for one service. Each of ours has only the permissions it needs (**least access**).
- **Cloud Run Invoker** (`roles/run.invoker`): permission to call one Cloud Run service. We give it out one service at a time, as in the table.
- **Agent Platform User** (`roles/aiplatform.user`): permission to call Gemini in our project. Only the 4 agents get it. The MCP servers get nothing.
- **ID token**: a short-lived signed note from Google that says "I am `sa-coordinator`". Our code adds it to every call between services (`agents/common/cloud_auth.py`). Cloud Run checks it before letting the request in.
- **HTTPS / TLS**: every Cloud Run address starts with `https://`. Google handles the encryption certificates for us.

**Gemini on Cloud Run** uses our project's billing through Gemini Enterprise Agent Platform (formerly Vertex AI), not the free API key. Your $10 budget cap on it still applies. Nothing in the cloud uses your `.env` file.

**Cost**: each service runs at most 1 copy and shuts down when idle, so it costs close to $0 when nobody uses it. Gemini calls are the main cost (a few cents for a demo).

## Steps

### 1. Get the code into Cloud Shell

**Cloud Shell** is a free Linux terminal in your browser. It's already signed in to your Google account and has `gcloud` installed. The script builds our container with **Cloud Build** (Google builds it on its own servers), because uploading from Cloud Shell with Docker was refused.

1. On GitHub, open the repo. Switch to the branch you want to deploy: `main`, or the PR branch `claude/project-thread-3w83u4` if the PR isn't merged yet.
2. Click the green **Code** button, then **Download ZIP**.
3. Open <https://console.cloud.google.com/?project=campus-support-agents>. Click the **Activate Cloud Shell** icon (`>_`) at the top right.
4. In the Cloud Shell window, click the **⋮** (More) menu, then **Upload**, and pick the ZIP file.
5. Unzip it and go into the folder (the folder name matches the ZIP name):
   ```bash
   unzip campus-support-agents-*.zip
   cd campus-support-agents-*/
   ```

### 2. Run the deploy script

```bash
bash deploy/deploy.sh
```

If Cloud Shell asks you to **Authorize**, click **Authorize**. Wait until you see `Done!`. If something fails, copy the last 20 lines of the output and send them to Claude.

### 3. Open the chat page

The Coordinator is private too, so you open it through a **proxy**, a small program that signs you in and forwards your browser to it:

```bash
gcloud run services proxy coordinator --region us-east4 --port 8080
```

If the first question answers with an error that mentions **403 Forbidden**, wait 1 to 2 minutes and ask again: new "who may call whom" permissions take a minute or two to reach every Google server.

Then click **Web Preview** (the eye icon at the top of Cloud Shell), then **Preview on port 8080**. The same chat page you used locally opens. Try the same questions. Press **Ctrl+C** in Cloud Shell to stop the proxy.

(On your own laptop with the Google Cloud CLI installed, the same command works, and you open <http://localhost:8080>.)

### 4. Prove the helpers are private (good for the demo)

```bash
curl -i https://advising-$(gcloud projects describe campus-support-agents --format='value(projectNumber)').us-east4.run.app/.well-known/agent-card.json
```

You get **403 Forbidden**, because you didn't send an ID token. Now send yours:

```bash
curl -H "Authorization: Bearer $(gcloud auth print-identity-token)" https://advising-$(gcloud projects describe campus-support-agents --format='value(projectNumber)').us-east4.run.app/.well-known/agent-card.json
```

Now you get the Agent Card. (Your account is the project owner, so it may call everything.)

### 5. See the logs

Console → **Cloud Run** → click a service → **Logs**. Every A2A and MCP request shows up as a line.

## Updating after a code change

Get the new code into Cloud Shell (step 1) and run `bash deploy/deploy.sh` again. It rebuilds and updates everything. The script prints the image version it deployed (like `5e94dfc`).

**Roll back** (go back to an older version) if a new one breaks: Console → **Cloud Run** → click a service → **Revisions** tab → pick an older revision → **Manage traffic** → send 100% to it.

## Demo day: keep everything warm

A **cold start** is the extra wait when a service was idle and Cloud Run must start it again. To skip it on demo day:

```bash
bash deploy/warm.sh on     # about 1 hour before the demo
bash deploy/warm.sh off    # right after the demo (it costs about $0.08 per hour while on)
```

## Notes

- Fake data lives in memory. When a service shuts down after being idle, its bookings and tickets reset. That's fine for a demo. On demo day, open the chat page a few minutes early so everything is warm.
- To turn it all off: Console → Cloud Run → select the 6 services → **Delete**.
