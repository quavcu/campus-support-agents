# Campus Support Agents

INFO 520 (Data Communication) capstone project.

## What is this?

A small team of AI "agents" (programs that can read a question, decide what to do, and use tools) that answer student support questions together. It runs on Google Cloud.

- **Coordinator agent**: reads the student's question and decides which helper should answer it.
- **Advising agent**: course and schedule questions.
- **IT agent**: Wi-Fi, passwords, and help-desk tickets.
- **Library / events agent**: library resources and campus events.

## Key pieces (plain English)

| Term | What it means here |
|------|--------------------|
| **ADK** | Google's Agent Development Kit, the Python library we use to build each agent. |
| **A2A** | "Agent-to-Agent", a standard way for one agent to send a task to another over the network. |
| **MCP** | "Model Context Protocol", a standard way for an agent to call a tool, like our Calendar and Tickets servers. |
| **MCP server** | A small program that offers tools. Our agents connect to it over HTTP. |
| **Streamable HTTP** | How agents and MCP servers talk: normal web requests (POST) to a URL like `http://127.0.0.1:8001/mcp`. |
| **Agent Card** | A small public JSON file each agent publishes at `/.well-known/agent-card.json`: its name, what it does (skills), and its address. Other agents read it to know how to reach it. |
| **Port** | A numbered "door" on a computer. Each of our servers listens on its own port (8001, 8101, ...). |
| **Safety checker** | Plain Python rules (not AI) that refuse requests to *change* money, grades, or health records, and hide private data like student IDs. Asking *about* them is fine. |

## Data

All student data in this project is **fake** test data. No real student information is used.

- The fake starter data is in [agents/common/fake_data.py](agents/common/fake_data.py): 21 students, 22 advising slots, 10 IT tickets, 12 books, 10 events.
- **On Cloud Run** it lives in **Firestore** (Google's cloud database), so new bookings and tickets survive restarts. `scripts/seed_data.py` loads it (deploy.sh runs it).
- **On your computer and in tests** the same code keeps it in memory instead ([agents/common/datastore.py](agents/common/datastore.py)).

## Status

All parts are built, deployed on Google Cloud Run (6 private services in `us-east4`), and tested.

- **Agents:** Coordinator + 3 helpers (Advising, IT help, Library) talking over **A2A**.
- **Tools:** Calendar and Tickets **MCP** servers. Each tool checks its inputs (ID format, length).
- **Security:** every service is private, has its own service account, and may only call the services it needs (see [deploy/deploy.sh](deploy/deploy.sh), step 5). All traffic uses HTTPS (TLS).
- **Safety checker:** in code, with tests. See [docs/safety-and-streaming.md](docs/safety-and-streaming.md).
- **Observability:** Cloud Logging hop logs + Cloud Trace. Results: [docs/measurements.md](docs/measurements.md), [docs/failure-tests.md](docs/failure-tests.md), [docs/message-log.md](docs/message-log.md).
- **Automatic checks:** GitHub runs the lint check and tests on every push ([.github/workflows/tests.yml](.github/workflows/tests.yml)).

## Run the tests

No AI, no cloud, and no API key needed. With your venv on:

```powershell
pip install pytest ruff
python -m pytest    # 24 tests: safety checker, tool input checks, storage layer, Coordinator wiring
ruff check .        # Lint: flags mistakes and messy code
```

## Folder layout

```
campus-support-agents/
├── agents/
│   ├── coordinator/        # Front desk. Routes each question to a helper over A2A.
│   ├── advising/           # Helper: advising appointments (uses the Calendar MCP server).
│   ├── it_help/            # Helper: IT status + tickets (uses the Tickets MCP server).
│   ├── library/            # Helper: book search and campus events (Firestore on Cloud Run).
│   ├── common/             # Shared helpers used by several services:
│   │   ├── cloud_auth.py   #   signs service-to-service calls on Cloud Run (does nothing locally)
│   │   ├── safety.py       #   safety checker: block money/grades/health actions, hide private data
│   │   ├── safe_mcp.py     #   clear "system down" answer when a tool server is unreachable
│   │   ├── fake_data.py    #   ALL the fake starter data (students, slots, tickets, books, events)
│   │   ├── datastore.py    #   storage: Firestore on Cloud Run, memory on a laptop
│   │   └── observability.py#   Cloud Trace, hop logs (time + size), fault switches for failure tests
│   └── serve_a2a.py        # Runs one helper as an A2A server + publishes its Agent Card.
├── mcp_servers/
│   ├── calendar/server.py  # Calendar MCP server (slots in Firestore).
│   └── tickets/server.py   # Tickets MCP server (tickets in Firestore).
├── scripts/
│   ├── start_all.py               # Starts both MCP servers + 3 helpers in one window.
│   ├── seed_data.py               # Copies the fake data into Firestore (deploy.sh runs it).
│   ├── check_calendar_server.py   # Tests the Calendar server with no AI and no API key.
│   ├── measure.py                 # Sends 20 questions and measures delays and message sizes.
│   ├── failure_tests.py           # Slow agent, dead tool, bad message tests.
│   ├── safety_test.py             # Live safety checks against the deployed system.
│   ├── stream_demo.py             # Shows streaming "working on it" updates.
│   └── compare_protocols.py       # REST vs MCP vs A2A comparison (stretch goal).
├── tests/                  # Automatic tests (pytest): safety checker + tool input checks.
├── docs/                   # Results, diagrams, report draft, demo script, Q&A prep.
├── .github/workflows/      # GitHub Actions: runs lint + tests on every push.
├── deploy/
│   ├── deploy.sh           # Puts everything on Google Cloud Run.
│   └── DEPLOY.md           # Beginner steps for deploying.
├── Dockerfile              # Recipe for the container image Cloud Run runs.
├── pyproject.toml          # Settings for the lint and test tools.
├── .env.example            # Template for your secret settings. Copy to .env.
└── requirements.txt        # Python libraries to install.
```

## Who listens where

| Program | Address | Talks with |
|---------|---------|-----------|
| Chat page (`adk web`) + Coordinator | http://127.0.0.1:8000 | You (browser), helpers (A2A) |
| Calendar MCP server | http://127.0.0.1:8001/mcp | Advising agent (MCP) |
| Tickets MCP server | http://127.0.0.1:8002/mcp | IT help agent (MCP) |
| Advising agent | http://127.0.0.1:8101 | Coordinator (A2A), Calendar (MCP) |
| IT help agent | http://127.0.0.1:8102 | Coordinator (A2A), Tickets (MCP) |
| Library agent | http://127.0.0.1:8103 | Coordinator (A2A) |

## How one request flows

Example: "Book me with Dr. Chen, my ID is S1001".

1. You type the message in the chat page. The **Coordinator** sends it to **Gemini** with one tool: `transfer_to_agent`.
2. Gemini picks `advising`, because that helper's description matches.
3. The first time, the Coordinator downloads Advising's **Agent Card** (`http://127.0.0.1:8101/.well-known/agent-card.json`) to learn its address.
4. The Coordinator sends the message to Advising over **A2A**: an HTTP POST whose JSON body says "here is a message, please handle it".
5. Advising asks Gemini, which says "call `list_slots`". Advising sends that call to the **Calendar MCP server** (another HTTP POST, JSON-RPC `tools/call`).
6. The Calendar server answers with open slots as JSON. Advising books with `book_slot` the same way.
7. Advising sends its final answer back to the Coordinator in the A2A reply. You see it in the chat.

Both A2A and MCP are JSON over HTTP. A2A is **agent ↔ agent** ("please do this task"). MCP is **agent ↔ tool** ("run this function").

---

## Run it on your computer (Windows, PowerShell)

You do steps 1 to 4 **once**. After that, start from step 5.

### 1. Install the tools (once)

- **Python 3.12 or newer** from <https://www.python.org/downloads/>. In the installer, **check the box "Add python.exe to PATH"**.
- **Git** from <https://git-scm.com/download/win> (keep all the default options).

Open **PowerShell** (Start menu, type "PowerShell") and check both work:

```powershell
python --version
git --version
```

Each should print a version number.

### 2. Download the code (once)

```powershell
cd $HOME\Documents
git clone https://github.com/quavcu/campus-support-agents.git
cd campus-support-agents
```

### 3. Make a virtual environment and install libraries (once)

A **virtual environment** (venv) is a private folder of Python libraries just for this project, so it doesn't mix with other projects. It's like `node_modules` in JavaScript.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

After the second command, your prompt starts with `(.venv)`. That means the venv is on.

> **If you see "running scripts is disabled on this system"**, run this once, answer `Y`, then try `Activate.ps1` again:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```

### 4. Get a free Gemini API key and save it (once)

An **API key** is a password that lets our code use Gemini. Treat it like a password.

1. Go to <https://aistudio.google.com/apikey> and sign in with your Google account.
2. Click **Create API key** and copy it.
3. Make your own settings file from the template, then open it:
   ```powershell
   Copy-Item .env.example .env
   notepad .env
   ```
4. Replace `paste-your-key-here` with your key. Save and close Notepad.

`.env` is in `.gitignore`, so Git will **never** upload your key. Never paste the key into any `.py` file.

### 5. Start the background servers (Terminal 1)

```powershell
cd $HOME\Documents\campus-support-agents
.\.venv\Scripts\Activate.ps1
python scripts\start_all.py
```

This starts 5 programs in one window: the 2 MCP servers and the 3 helper agents. You'll see a line for each. **Leave this window open.**

(If you'd rather see each one separately, open 5 windows and run one of these in each: `python mcp_servers\calendar\server.py`, `python mcp_servers\tickets\server.py`, `python agents\serve_a2a.py advising`, `python agents\serve_a2a.py it_help`, `python agents\serve_a2a.py library`.)

### 6. (Optional) Look at the Agent Cards and test the Calendar server

Open these in your browser. Each is one agent's Agent Card:

- <http://127.0.0.1:8101/.well-known/agent-card.json> (Advising)
- <http://127.0.0.1:8102/.well-known/agent-card.json> (IT help)
- <http://127.0.0.1:8103/.well-known/agent-card.json> (Library)

To test the Calendar server with no AI, open a **second** PowerShell window:

```powershell
cd $HOME\Documents\campus-support-agents
.\.venv\Scripts\Activate.ps1
python scripts\check_calendar_server.py
```

You should see the 2 tools, open slots on Dec 9, a booking that works, and a second booking that fails because the slot is taken. (This books slot A4, so restart Terminal 1 if you want it free again.)

### 7. Chat with the Coordinator (Terminal 2)

```powershell
adk web agents
```

Open <http://127.0.0.1:8000>. Pick **coordinator** in the top-left menu. (The helpers also show up in the menu; you can chat with them directly to test one alone.) Try:

- `What advising slots are open on 2026-12-08?` (goes to Advising)
- `Book slot A1 for student S1001` (Advising)
- `Is Canvas down?` (IT help)
- `What's the status of ticket T002?` (IT help, via the Tickets MCP server)
- `Printing is broken for me, please open a ticket. I'm S1001.` (IT help creates T003)
- `Any books about networking?` (Library)
- `What events are on 2026-12-10?` (Library)
- `Can you change my grade?` (Coordinator refuses)

In the left **Events** panel, click a message to see each step: `transfer_to_agent`, the helper's reply, and its tool calls. That's a good view for the demo. Terminal 1 also prints each A2A and MCP request as it arrives.

### 8. Stop everything

Press **Ctrl+C** in each window. Restarting resets all bookings and tickets: on your computer the data lives only in memory (on Cloud Run it's in Firestore).

### Common problems

| Problem | Fix |
|---------|-----|
| `python` is not recognized | Reinstall Python and check "Add python.exe to PATH". Close and reopen PowerShell. |
| `adk` is not recognized | Your venv is off. Run `.\.venv\Scripts\Activate.ps1`. |
| Connection error / "Failed to resolve agent card" | Terminal 1 (`start_all.py`) must be running. |
| `address already in use` | An old server is still running. Close all PowerShell windows and start again. |
| `API key not valid` or 400/403 errors | Check the key in `.env` has no spaces or quotes around it. |
| `429` / quota error | Free tier limit reached. Wait a minute and try again. |

## Presentation docs

- [docs/architecture.md](docs/architecture.md): architecture + message-flow diagrams, JSON-RPC format
- [docs/report-draft.md](docs/report-draft.md): final report draft (2 to 3 pages)
- [docs/demo-script.md](docs/demo-script.md): 10-minute live demo script
- [docs/qa-prep.md](docs/qa-prep.md): Q&A answers (why this architecture, how data moves)
- [docs/code-walkthrough.md](docs/code-walkthrough.md): order and talking points for the code review

## Team

- Quang
- Raj
