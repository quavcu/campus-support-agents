# Architecture and message flow

Two diagrams for the report and the demo. GitHub draws them automatically
(they are written in **Mermaid**, a text format that turns into pictures).

Words you'll see:
- **Agent**: an AI program (Gemini + instructions + tools).
- **A2A** (Agent-to-Agent): how one agent sends a job to another agent.
- **MCP** (Model Context Protocol): how an agent calls a tool server.
- **Cloud Run**: Google service that runs our code in containers and gives each one an HTTPS address.
- **Service account (SA)**: a "robot identity" for one service, used to prove who is calling.

---

## 1. Architecture diagram (what runs where)

```mermaid
flowchart LR
    classDef person fill:#FFFFFF,stroke:#000000,stroke-width:3px,color:#000000,font-weight:bold
    classDef agent fill:#C8F7C5,stroke:#0B5D1E,stroke-width:3px,color:#000000,font-weight:bold
    classDef tool fill:#FFE0B2,stroke:#B34700,stroke-width:3px,stroke-dasharray:6 4,color:#000000,font-weight:bold
    classDef google fill:#CFE2FF,stroke:#0B3D91,stroke-width:3px,color:#000000,font-weight:bold

    U["Student (browser)"]:::person
    P["gcloud proxy<br/>(Cloud Shell, signs you in)"]:::person

    subgraph GCP["Google Cloud project: campus-support-agents (region us-east4)"]
        direction LR
        CO["Coordinator<br/>Cloud Run · sa-coordinator<br/>ADK chat page + router"]:::agent
        AD["Advising agent<br/>Cloud Run · sa-advising"]:::agent
        IT["IT help agent<br/>Cloud Run · sa-it-help"]:::agent
        LI["Library & events agent<br/>Cloud Run · sa-library"]:::agent
        CAL["Calendar MCP server<br/>Cloud Run · sa-calendar-mcp"]:::tool
        TIX["Tickets MCP server<br/>Cloud Run · sa-tickets-mcp"]:::tool
        SAFE["Safety checker<br/>(Python rules inside Coordinator)"]:::google
        GEM["Gemini model<br/>Vertex AI (Agent Platform)"]:::google
        LOG["Cloud Logging + Trace"]:::google
        DB[("Firestore database<br/>students · slots · tickets<br/>books · events")]:::google
    end

    U -->|"HTTP (local)"| P
    P -->|"HTTPS + ID token"| CO
    CO ---|"checks every request + answer"| SAFE
    CO -->|"A2A over HTTPS"| AD
    CO -->|"A2A over HTTPS"| IT
    CO -->|"A2A over HTTPS"| LI
    AD -->|"MCP over HTTPS"| CAL
    IT -->|"MCP over HTTPS"| TIX
    CAL -->|"gRPC over TLS"| DB
    TIX -->|"gRPC over TLS"| DB
    LI -->|"gRPC over TLS"| DB
    CO -.->|"HTTPS"| GEM
    AD -.-> GEM
    IT -.-> GEM
    LI -.-> GEM
    CO -.->|"logs"| LOG
```

Key points to say out loud:
- **6 separate Cloud Run services**, one container image, each started with a different command.
- **All 6 are private** (`--no-allow-unauthenticated`). A request needs a Google **ID token**
  *and* the caller's SA must have the **Cloud Run Invoker** role on that one service.
- **Who may call whom** (set in `deploy/deploy.sh`, step 5):

| Caller | May call |
|---|---|
| sa-coordinator | advising, it-help, library |
| sa-advising | calendar-mcp |
| sa-it-help | tickets-mcp |
| sa-library, sa-calendar-mcp, sa-tickets-mcp | nobody |

- **Two ways to use helpers, chosen by Gemini:** *transfer* (one helper answers directly) for one-topic questions, or *ask as a tool* (`AgentTool`) for questions that need several helpers, whose answers the Coordinator combines.
- Only the 4 agents have the `aiplatform.user` role (may call Gemini).
- **Data lives in Firestore** (Google's cloud document database, Native mode, us-east4). Only the 3 services
  that keep data, **calendar-mcp, tickets-mcp and library**, have the `datastore.user` role (read/write
  records, not manage the database). The Coordinator, Advising and IT help agents never touch the database:
  they reach data only through tools. Storage code: `agents/common/datastore.py`. Fake starter data:
  `agents/common/fake_data.py`, copied in by `scripts/seed_data.py` on each deploy.
- Because data is in a database, **a booking or ticket survives a restart**, and all copies of a service see the same data.
- **Safety checker** (`agents/common/safety.py`): blocks money/grades/health actions before any AI runs and hides IDs, emails and phones in answers.
- Every arrow is **HTTPS (TLS)**: Cloud Run only serves `https://...run.app` addresses.

---

## 2. Message-flow diagram (one request, step by step)

Example question: *"Book me an advising slot on Dec 8. My ID is S1001."*

```mermaid
%%{init: {'theme':'base','themeVariables':{'fontSize':'16px','primaryColor':'#FFFFFF','primaryTextColor':'#000000','primaryBorderColor':'#000000','lineColor':'#000000','noteBkgColor':'#FFF59D','noteTextColor':'#000000'}}}%%
sequenceDiagram
    autonumber
    actor S as Student
    participant CO as Coordinator
    participant G as Gemini (Vertex AI)
    participant AD as Advising agent
    participant CAL as Calendar MCP

    S->>CO: HTTPS POST /run_sse (chat text)
    CO->>G: Which helper should answer?
    G-->>CO: transfer_to_agent("advising")
    Note over CO,AD: First time only: GET /.well-known/agent-card.json<br/>(Agent Card = helper's name, skills, URL)
    CO->>AD: A2A JSON-RPC: SendStreamingMessage (ID token attached)
    AD->>G: What should I do?
    G-->>AD: call list_slots(date="2026-12-08")
    AD->>CAL: MCP JSON-RPC: tools/call list_slots (ID token attached)
    CAL-->>AD: open slots A1, A2 (JSON)
    AD->>G: here are the slots
    G-->>AD: call book_slot("A1","S1001")
    AD->>CAL: MCP JSON-RPC: tools/call book_slot
    CAL-->>AD: {"ok": true, "message": "Booked Dr. Rivera..."}
    AD-->>CO: A2A stream: status "working" ... then final answer
    CO-->>S: SSE stream: "You're booked with Dr. Rivera, Dec 8, 10:00."
```

What each step carries:

| Hop | Protocol | Message format | Secured by |
|---|---|---|---|
| Student → Coordinator | HTTPS + SSE (Server-Sent Events = server keeps sending pieces of the answer) | JSON | Proxy adds Quang's ID token |
| Coordinator → helper | **A2A** over HTTPS | **JSON-RPC 2.0** | ID token for sa-coordinator |
| Helper → MCP server | **MCP** (streamable HTTP) over HTTPS | **JSON-RPC 2.0** | ID token for sa-advising / sa-it-help |
| Any agent → Gemini | HTTPS (Vertex AI API) | JSON | Agent's own SA (aiplatform.user) |

---

## 3. The JSON-RPC message format (one diagram, required by the brief)

**JSON-RPC 2.0** is a simple rule for "call a function on another computer" using JSON.
A2A and MCP both use it. Every request has the same 4 fields:

```mermaid
flowchart LR
    classDef box fill:#FFFFFF,stroke:#000000,stroke-width:3px,color:#000000,font-weight:bold
    REQ["Request<br/>jsonrpc: '2.0'<br/>id: 7<br/>method: 'tools/call'<br/>params: {name, arguments}"]:::box
    RES["Response<br/>jsonrpc: '2.0'<br/>id: 7 (same number)<br/>result: {...}<br/>or error: {code, message}"]:::box
    REQ -->|"HTTPS POST"| RES
```

Example MCP request (Advising → Calendar):

```json
{"jsonrpc": "2.0", "id": 7, "method": "tools/call",
 "params": {"name": "list_slots", "arguments": {"date": "2026-12-08"}}}
```

Example A2A request (Coordinator → Advising), shortened:

```json
{"jsonrpc": "2.0", "id": "c1", "method": "SendStreamingMessage",
 "params": {"message": {"role": "user", "messageId": "m1",
   "parts": [{"text": "Book an advising slot on Dec 8 for S1001"}]}}}
```

> The A2A method name is `SendStreamingMessage` in A2A 1.0 (older name: `message/stream`).
> Real captured messages from our live system: [message-log.md](message-log.md).
