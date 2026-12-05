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
| **MCP** | "Model Context Protocol", a standard way for an agent to call a tool, like our calendar, ticket, and knowledge-base servers. |
| **MCP server** | A small program that offers tools. Our agents connect to it over HTTP. |
| **Streamable HTTP** | How agents and MCP servers talk: normal web requests (POST) to a URL like `http://127.0.0.1:8001/mcp`. |
| **Safety checker** | Blocks anything about money, grades, or health. Agents never act on those. |

## Data

All student data in this project is **fake** test data. No real student information is used.

## Status

**Milestone 2 done: one agent + one tool.** The Coordinator agent books fake advising appointments through the Calendar MCP server, on your own computer.

## Folder layout

```
campus-support-agents/
├── agents/
│   └── coordinator/        # Coordinator agent (ADK). Later: advising/, it/, library/ next to it.
│       ├── __init__.py
│       └── agent.py
├── mcp_servers/
│   └── calendar/           # Calendar MCP server (fake data). Later: tickets/, kb/ next to it.
│       └── server.py
├── scripts/
│   └── check_calendar_server.py   # Tests the Calendar server with no AI and no API key.
├── .env.example            # Template for your secret settings. Copy to .env.
└── requirements.txt        # Python libraries to install.
```

## How one request flows (milestone 2)

1. You type a message in the ADK chat page, like "Book me with Dr. Chen, my ID is S1001".
2. The **Coordinator agent** sends your message plus the list of tools to **Gemini** (the AI model).
3. Gemini answers: "call `list_slots` with advisor = Dr. Chen".
4. ADK sends that call as an HTTP POST to the **Calendar MCP server** at `http://127.0.0.1:8001/mcp`.
5. The server replies with open slots as JSON. ADK gives them back to Gemini.
6. Gemini asks to call `book_slot`. Steps 4 and 5 repeat.
7. Gemini writes a friendly confirmation, and you see it in the chat.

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

### 5. Start the Calendar MCP server (Terminal 1)

```powershell
cd $HOME\Documents\campus-support-agents
.\.venv\Scripts\Activate.ps1
python mcp_servers\calendar\server.py
```

You'll see `Calendar MCP server running at http://127.0.0.1:8001/mcp`. **Leave this window open.**

### 6. (Optional) Check the server without AI (Terminal 2)

Open a **second** PowerShell window:

```powershell
cd $HOME\Documents\campus-support-agents
.\.venv\Scripts\Activate.ps1
python scripts\check_calendar_server.py
```

You should see the 2 tools, the open slots on Dec 9, a successful booking, and a second booking that fails because the slot is taken. This needs no API key.

### 7. Chat with the Coordinator agent (Terminal 2)

```powershell
adk web agents
```

Open <http://127.0.0.1:8000> in your browser. Pick **coordinator** in the top-left menu and try:

- `What advising slots are open on 2026-12-08?`
- `Book slot A1 for student S1001`
- `Can you change my grade?` (it should refuse)

Click a message in the left **Events** panel to see each tool call and its JSON. That's a good view for the demo.

Prefer the terminal? Use `adk run agents\coordinator` instead (type `exit` to quit).

### 8. Stop everything

Press **Ctrl+C** in each window. Restarting the Calendar server resets all bookings, since the fake data lives only in memory.

### Common problems

| Problem | Fix |
|---------|-----|
| `python` is not recognized | Reinstall Python and check "Add python.exe to PATH". Close and reopen PowerShell. |
| `adk` is not recognized | Your venv is off. Run `.\.venv\Scripts\Activate.ps1`. |
| Agent says it can't reach the calendar / connection error | Terminal 1 (the Calendar server) must be running. |
| `API key not valid` or 400/403 errors | Check the key in `.env` has no spaces or quotes around it. |
| `429` / quota error | Free tier limit reached. Wait a minute and try again. |

## Team

- Quang
- Partner (to be added)
