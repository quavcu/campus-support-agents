"""Stretch goal: compare plain REST with MCP for the SAME calendar lookup, and capture
the raw bytes of one call so we can explain every header.

Runs fully on your own computer (no cloud, no Gemini, costs nothing):
    python3 scripts/compare_protocols.py

What it does:
  1. Starts the Calendar MCP server on port 8001 (it also has the REST endpoint /api/slots).
  2. Starts a tiny "recording" proxy on port 9001. Every request goes client -> proxy -> server,
     and the proxy counts and saves the exact bytes on the wire (headers + body).
     Locally there's no TLS, so we see the plain HTTP text. On Cloud Run the same bytes
     travel inside TLS (see docs/protocol-comparison.md).
  3. Sends each kind of request 50 times and measures time and size:
       rest      GET /api/slots                       (1 HTTP request)
       mcp_call  POST /mcp  tools/call list_slots     (1 HTTP request)
       mcp_full  initialize + initialized + tools/list + tools/call  (4 HTTP requests,
                 what a real MCP client like our agents does when it connects)
Saves docs/results/protocol-compare.csv and docs/results/wire-capture.txt.
"""

import asyncio  # Run the recording proxy.
import csv  # Write the results table.
import json  # Build JSON bodies.
import os  # Paths and environment.
import statistics  # Averages.
import subprocess  # Start the calendar server.
import sys  # Find the Python interpreter.
import threading  # Run the proxy next to our test code.
import time  # Stopwatch.
import urllib.request  # Send HTTP requests (standard library only).

SERVER_PORT, PROXY_PORT = 8001, 9001
BASE = f"http://127.0.0.1:{PROXY_PORT}"  # We always talk to the PROXY, which forwards to the server.
RUNS = 50  # How many times to repeat each kind of request.
OUT = "docs/results"

wire = []  # One entry per TCP connection: {"sent": bytes, "received": bytes}


# ---------------------------------------------------------------------------
# 1. The recording proxy: forwards bytes both ways and keeps a copy
# ---------------------------------------------------------------------------

async def handle(client_reader, client_writer):
    server_reader, server_writer = await asyncio.open_connection("127.0.0.1", SERVER_PORT)
    record = {"sent": b"", "received": b""}
    wire.append(record)

    async def pipe(reader, writer, key):
        while data := await reader.read(65536):  # Read whatever arrived...
            record[key] += data  # ...keep a copy...
            writer.write(data)  # ...and pass it on unchanged.
            await writer.drain()
        writer.close()

    await asyncio.gather(pipe(client_reader, server_writer, "sent"),
                         pipe(server_reader, client_writer, "received"))


def run_proxy():
    async def main():
        server = await asyncio.start_server(handle, "127.0.0.1", PROXY_PORT)
        async with server:
            await server.serve_forever()
    asyncio.run(main())


# ---------------------------------------------------------------------------
# 2. The requests we compare
# ---------------------------------------------------------------------------

MCP_HEADERS = {"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream"}  # MCP clients must accept both.


def http(method: str, path: str, body: dict | None = None, headers: dict | None = None) -> bytes:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data, headers or {}, method=method)
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.read()


def rpc(method: str, params: dict, id_: int | None = 1) -> dict:
    message = {"jsonrpc": "2.0", "method": method, "params": params}
    if id_ is not None:  # Notifications have no id (no reply expected).
        message["id"] = id_
    return message


def do_rest():
    http("GET", "/api/slots")


def do_mcp_call():
    http("POST", "/mcp", rpc("tools/call", {"name": "list_slots", "arguments": {}}), MCP_HEADERS)


def do_mcp_full():
    http("POST", "/mcp", rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                            "clientInfo": {"name": "compare", "version": "1"}}), MCP_HEADERS)
    http("POST", "/mcp", rpc("notifications/initialized", {}, id_=None), MCP_HEADERS)
    http("POST", "/mcp", rpc("tools/list", {}, 2), MCP_HEADERS)
    http("POST", "/mcp", rpc("tools/call", {"name": "list_slots", "arguments": {}}, 3), MCP_HEADERS)


def measure(name: str, action, http_requests: int) -> dict:
    times, sent, received = [], [], []
    for _ in range(RUNS):
        before = len(wire)
        start = time.perf_counter()
        action()
        times.append((time.perf_counter() - start) * 1000)
        time.sleep(0.02)  # Let the proxy finish recording.
        mine = wire[before:]
        sent.append(sum(len(r["sent"]) for r in mine))
        received.append(sum(len(r["received"]) for r in mine))
    return {"kind": name, "http_requests": http_requests, "runs": RUNS,
            "avg_ms": round(statistics.mean(times), 2), "max_ms": round(max(times), 2),
            "bytes_sent": round(statistics.mean(sent)), "bytes_received": round(statistics.mean(received))}


def main():
    os.makedirs(OUT, exist_ok=True)
    env = dict(os.environ, PORT=str(SERVER_PORT), HOST="127.0.0.1", TRACE_TO_CLOUD="0", LOG_MESSAGES="0")
    server = subprocess.Popen([sys.executable, "mcp_servers/calendar/server.py"], env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    threading.Thread(target=run_proxy, daemon=True).start()
    try:
        time.sleep(3)  # Give both a moment to start.
        for action in (do_rest, do_mcp_call, do_mcp_full):  # Warm up once (first call is slower).
            action()

        # Save one exact copy of each kind for the header walkthrough.
        wire.clear()
        do_rest()
        do_mcp_call()
        time.sleep(0.1)
        with open(f"{OUT}/wire-capture.txt", "w") as f:
            for title, record in zip(["REST: GET /api/slots", "MCP: POST /mcp tools/call"], wire[:2], strict=False):
                f.write(f"===== {title} =====\n--- sent by the client ---\n")
                f.write(record["sent"].decode(errors="replace") + "\n--- sent back by the server ---\n")
                f.write(record["received"].decode(errors="replace") + "\n\n")

        rows = [measure("REST GET /api/slots", do_rest, 1),
                measure("MCP tools/call (1 request)", do_mcp_call, 1),
                measure("MCP full session (initialize + tools/list + tools/call)", do_mcp_full, 4)]
        with open(f"{OUT}/protocol-compare.csv", "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        for r in rows:
            print(f"{r['kind']:<58} {r['avg_ms']:6.2f} ms  sent {r['bytes_sent']:5} B  got {r['bytes_received']:5} B")
        print(f"\nSaved {OUT}/protocol-compare.csv and {OUT}/wire-capture.txt")
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
