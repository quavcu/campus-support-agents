# Message log: real A2A and MCP messages

These are real messages captured on the live Cloud Run system on 2026-12-05 during
`scripts/measure.py` (fake student data only). Each service logs the start of every message
it receives and sends back (`LOG_MESSAGES=1`, see `agents/common/observability.py`).
Long parts are shortened with `…`.

Both protocols use **JSON-RPC 2.0**: every request is JSON with a `method` (what to do) and
`params` (the details), and every reply has the same `id` plus a `result` or an `error`.
Every hop goes over **HTTPS (TLS)** and carries a Google **ID token** that says which
service account is calling. Cloud Run rejects the call if that account isn't allowed.

## 1. Coordinator → IT help (A2A request)

The Coordinator decided this is an IT question and hands it over. 1,635 bytes.

```json
{"method": "SendStreamingMessage",
 "params": {"message": {
   "messageId": "99f83d37-…", "role": "ROLE_USER",
   "parts": [
     {"text": "I'm student S1001. The printer in the library is jammed. Please open a ticket.",
      "metadata": {"is_user_input": true}},
     {"text": "For context: below is a transcript of what another agent did, quoted between <<<BEGIN_QUOTED_AGENT_CONTENT>>> and <<<END_QUOTED_AGENT_CONTENT>>>. …"},
     {"text": "[coordinator] called tool `transfer_to_agent` with parameters: … {'agent_name': 'it_help'} …"},
     …]}}}
```

- `SendStreamingMessage`: "here's a task, stream your progress back to me".
- The parts include the student's question and a note about what the Coordinator did
  (it transferred the question), clearly marked as data, not instructions.

## 2. IT help → Tickets MCP (MCP `tools/list`)

The IT agent asks the tool server which tools it has. 227 bytes.

```json
{"jsonrpc": "2.0", "id": 24, "method": "tools/list",
 "params": {"_meta": {"traceparent": "00-6bb8e5e3104e8296aa7f4700224f6efc-0d0edd8ec5460d18-00"}}}
```

Reply (960 bytes): a list of tools with a description and an input schema for each:
`create_ticket(student_id, category, problem)` and `get_ticket_status(ticket_id)`.
The model reads these descriptions to decide what to call.

## 3. IT help → Tickets MCP (MCP `tools/call`)

Gemini chose `create_ticket` and filled in the arguments. 357 bytes.

```json
{"jsonrpc": "2.0", "id": 25, "method": "tools/call",
 "params": {"_meta": {"traceparent": "00-6bb8e5e3104e8296aa7f4700224f6efc-9cab177e8af13c7a-00"},
            "name": "create_ticket",
            "arguments": {"problem": "The printer in the library is jammed.",
                          "category": "printing", "student_id": "S1001"}}}
```

Reply, 234 bytes, sent as one Server-Sent Event (`event: message` / `data: …`):

```json
{"jsonrpc": "2.0", "id": 25,
 "result": {"content": [{"type": "text",
   "text": "{\"ticket_id\": \"T010\", \"status\": \"open\", \"message\": \"IT will email you within 1 business day.\"}"}],
  "isError": false}}
```

Note the **same trace ID** (`6bb8e5e3…`) in messages 2 and 3: that `traceparent` is how
Cloud Trace links the hops of one question into one trace.

## 4. Advising → Calendar MCP (MCP `tools/call`)

```json
{"jsonrpc": "2.0", "id": 17, "method": "tools/call",
 "params": {"name": "list_slots", "arguments": {}}}
```

Reply (1,180 bytes): five open slots, both as text and as `structuredContent`:

```json
{"result": [{"slot_id": "A1", "advisor": "Dr. Rivera", "date": "2026-12-08", "time": "10:00"},
            {"slot_id": "A2", "advisor": "Dr. Rivera", "date": "2026-12-08", "time": "14:00"},
            {"slot_id": "A4", "advisor": "Dr. Chen",   "date": "2026-12-09", "time": "11:00"}, …]}
```

## 5. Library → Coordinator (A2A streamed reply)

The reply to a `SendStreamingMessage` is a stream of events, one `data:` line each
(about 8 KB in total). Shortened:

```text
data: {"result": {"task": {"id": "59b7f608-…", "status": {"state": "TASK_STATE_SUBMITTED"}, "history": [ …the question… ]}}}
data: {"result": {"statusUpdate": {"status": {"state": "TASK_STATE_WORKING",
        "message": {"role": "ROLE_AGENT", "parts": [{"data": {"name": "list_events", "args": {}},
                                                    "metadata": {"adk_type": "function_call"}}]}}}}}
… (our log keeps only the first 3,000 characters; the rest of the stream carries
     the tool result, the answer text, and a final status update)
```

An A2A **task** moves through states: `SUBMITTED` → `WORKING` (tool calls, partial
results) → a final state such as `COMPLETED`. The Coordinator shows the student only the final answer
(`HelperAgent` hides the in-between "thought" copies).

## Message sizes at a glance

| Message | Protocol | Size |
|---|---|---|
| Hand-over request (Coordinator → helper) | A2A | about 1.6 KB |
| Streamed reply (helper → Coordinator) | A2A | 8 to 10 KB |
| `tools/list` request and reply | MCP | 227 B and 1 KB |
| `tools/call` request and reply | MCP | 260 to 360 B and 0.2 to 1.2 KB |
