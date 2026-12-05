# Stretch goals: REST vs MCP vs A2A, and what's inside one message

## 1. The same calendar lookup three ways

We added a plain **REST** endpoint to the Calendar server (`GET /api/slots`, in
`mcp_servers/calendar/server.py`). It reuses the exact same `list_slots` code as the MCP tool.
Then `scripts/compare_protocols.py` called each version 50 times on one computer, through a
small "recording" proxy that counts every byte on the wire, headers included.
(The REST endpoint is in the code, but goes live on Cloud Run only at the next deploy, because the comparison ran locally to save cost.) Raw data: [results/protocol-compare.csv](results/protocol-compare.csv). A2A numbers come from
the live measurements in [measurements.md](measurements.md).

| Way to get the open slots | HTTP requests | Bytes sent | Bytes received | Avg time |
|---|---|---|---|---|
| REST `GET /api/slots` | 1 | 127 | 517 | 2.1 ms |
| MCP `tools/call list_slots` (1 request) | 1 | 322 | 1,406 | 3.9 ms |
| MCP as our agents use it (`initialize`, `notifications/initialized`, `tools/list`, `tools/call`) | 4 | 1,283 | 3,396 | 10.2 ms |
| A2A: ask the Advising agent (live, Cloud Run) | 1 (streamed reply) | about 1,600 | about 9,600 | about 6,100 ms |

The local numbers have no network or TLS in them. They only compare the protocols' own
overhead. The A2A time is mostly Gemini thinking, not the protocol.

### What the numbers mean

- **Size:** MCP's reply is about **2.7× bigger** than REST's for the same 5 slots. It wraps the
  data in JSON-RPC (`jsonrpc`, `id`, `result`), sends it **twice** (as text for the AI model
  and as `structuredContent` for programs), and uses the Server-Sent Events format
  (`event: message` / `data: ...`).
- **Speed:** all three are a few milliseconds. That doesn't matter next to a 4–6 s Gemini call.
- **Clarity, and why we still use MCP:**
  - **REST** is the simplest, but the caller must already know the URL, the parameters and what
    comes back. That's fine for a program written by a person.
  - **MCP** adds `tools/list`: the server *describes its own tools* (names, descriptions, input
    types). An AI agent can discover and use tools it was never programmed for. That's the point
    of the extra bytes. Any MCP client (ADK, Claude, others) can use our servers without
    custom code.
  - **A2A** is for agent ↔ agent, not agent ↔ tool. You send a *task in plain language* and
    get a streamed answer with task states (`submitted` → `working` → done). The receiver
    decides on its own how to solve it, which is why it's the biggest and slowest.

**Rule of thumb for the Q&A:** REST when a person writes both sides, MCP when an AI agent
needs to discover and call tools, A2A when one agent hands a whole job to another agent.

## 2. One MCP call, header by header

### Local capture (plain HTTP, before encryption)

From [results/wire-capture.txt](results/wire-capture.txt). On one computer there is no TLS,
so the recording proxy sees the exact text.

**Request (client → Calendar server):**

```http
POST /mcp HTTP/1.1
Content-Length: 102
Host: 127.0.0.1:9001
User-Agent: Python-urllib/3.13
Content-Type: application/json
Accept: application/json, text/event-stream
Connection: close

{"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "list_slots", "arguments": {}}, "id": 1}
```

| Line | Plain meaning |
|---|---|
| `POST /mcp HTTP/1.1` | "I'm sending you data (POST) for the address `/mcp`, using HTTP version 1.1." Every MCP message goes to this one address. The JSON body says what to do. |
| `Content-Length: 102` | "My body is exactly 102 bytes," so the server knows when the message ends. |
| `Host` | Which website or service I mean. One server can host many. Cloud Run uses this to find our service. |
| `User-Agent` | Which program sent this (here: Python's urllib). Only informational. |
| `Content-Type: application/json` | "My body is JSON." |
| `Accept: application/json, text/event-stream` | "I can read a plain JSON reply *or* a stream of events." MCP requires both. |
| `Connection: close` | "Close the connection after this reply" (urllib's default). |
| Body | JSON-RPC: `method` = what to do (`tools/call`), `params` = which tool and its arguments, `id` = a number the reply will repeat so the client can match them up. |

**Reply (Calendar server → client):**

```http
HTTP/1.1 200 OK
date: Sat, 05 Dec 2026 07:30:05 GMT
server: uvicorn
cache-control: no-cache, no-transform
content-type: text/event-stream
x-accel-buffering: no
Transfer-Encoding: chunked

event: message
data: {"jsonrpc":"2.0","id":1,"result":{"content":[...5 slots as text...],"isError":false,
       "structuredContent":{"result":[...the same 5 slots as data...]}}}
```

| Line | Plain meaning |
|---|---|
| `HTTP/1.1 200 OK` | "Success." (A 4xx code means the caller made a mistake, 5xx means the server failed. Our "dead tool" test forced 503.) |
| `date`, `server` | When the reply was made and which web server made it (uvicorn locally, "Google Frontend" on Cloud Run). |
| `cache-control: no-cache, no-transform` | "Don't save this reply for later, and don't change it on the way." Tool results must be fresh. |
| `content-type: text/event-stream` | The body is **Server-Sent Events**: lines starting with `event:` and `data:`. That lets a server send several updates on one connection. |
| `x-accel-buffering: no` | Tells proxies in the middle: pass each event on immediately, don't hold them back. |
| `Transfer-Encoding: chunked` | The size wasn't known in advance, so the body comes in pieces. Each piece starts with its length in hex (`49b` = 1,179 bytes). |
| `id: 1` in the body | Matches the request's `id`, so the client knows this answers request 1. |
| `isError: false` | The tool worked. For an unknown tool we got `isError: true` (failure test 3). |

### Live capture (HTTPS with TLS on Cloud Run)

From [results/live-tls-capture.txt](results/live-tls-capture.txt): the same kind of call from
Cloud Shell to the live `calendar-mcp` service with `curl -v` (the ID token is hidden).

**What happens before any HTTP is sent (the TLS handshake):**

1. **Client hello** (512 B): "Hi, I speak TLS 1.3. Here are the ciphers I support and my key-exchange share."
2. **Server hello** (122 B): "Let's use TLS 1.3 with `TLS_AES_256_GCM_SHA384`, key exchange `X25519`." From here on, everything is **encrypted**.
3. **Certificate** (5,266 B): the server proves its identity with a certificate for `*.us-east4.run.app`,
   issued by **Google Trust Services**. curl checks it against trusted authorities: "SSL certificate verify ok".
4. **Certificate verify** and **Finished** (both sides): proof that the server owns the certificate's
   private key, and that nobody changed the handshake.

| Term | Plain meaning |
|---|---|
| TLS 1.3 | The newest version of the lock that makes `https://` secure. |
| `TLS_AES_256_GCM_SHA384` | Data is scrambled with AES using a 256-bit key. GCM also detects tampering. |
| `X25519` | The math trick both sides use to agree on a secret key without ever sending it. |
| Certificate issuer | Who vouches for the server (like an ID card issued by a trusted office). |

**Then the same HTTP request travels inside the encrypted tunnel**, with one important extra
header:

| Header | Plain meaning |
|---|---|
| `Authorization: Bearer <ID token>` | A short-lived, Google-signed note saying "I am service account X". Cloud Run checks it *before* our code runs. A missing or wrong token gets 401/403 and never reaches the server. This is how only Advising may call Calendar. |
| `server: Google Frontend` | The reply passed through Google's front door, which handles TLS for every Cloud Run service. |

**Two layers of security on every hop:** TLS hides and protects the bytes on the network
(Layer 4–7). The ID token proves *who* is calling, and IAM decides if they're allowed.

## How to re-run

```bash
python3 scripts/compare_protocols.py   # local, free: REST vs MCP sizes, times, wire capture
```
