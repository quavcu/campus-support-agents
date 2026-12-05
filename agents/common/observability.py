"""Shared helper: lets us SEE what happens inside the system while it runs.

It gives every service three things:

1. Tracing (Cloud Trace). A "trace" is the full story of one student question:
   Coordinator -> helper agent -> MCP tool server -> Gemini, with how long each step took.
   Each step is a "span". We send spans to Cloud Trace, and we pass a small
   "traceparent" header along with every HTTP call, so the next service adds its spans
   to the SAME trace. That's how one trace can cross several Cloud Run services.

2. A "hop" log line (Cloud Logging) for every request a service RECEIVES:
   which service, which message type, status, time taken (ms), bytes in and bytes out.
   Anything a Cloud Run service prints as one line of JSON becomes a searchable log entry.
   scripts/measure.py reads these lines to compute delays and message sizes.

3. Fault switches, ONLY for the failure tests (scripts/failure_tests.py):
   FAULT_DELAY_SECONDS=40 -> this service waits 40 s before answering (a "slow agent").
   FAULT_DOWN=1           -> this service answers every request with 503 (a "dead tool").
   Normally neither is set, and they do nothing.

Everything here is switched on by environment variables that deploy/deploy.sh sets:
   TRACE_TO_CLOUD=1  -> send spans to Cloud Trace
   LOG_MESSAGES=1    -> also put the first part of each message's body into the hop log
                        (fake data only, so this is safe; it fills docs/message-log.md)
"""

import asyncio  # asyncio.sleep(): wait without blocking other requests.
import json  # Turn Python dicts into JSON text (and back).
import os  # Read environment variables.
import time  # time.perf_counter(): a precise stopwatch.

MAX_BODY_CHARS = 3000  # How much of a message body to keep in the log (enough for the message log).


def setup_tracing(service_name: str) -> None:
    """Send this service's spans to Cloud Trace, and add trace headers to outgoing HTTP calls.

    Does nothing unless TRACE_TO_CLOUD=1 (so it's off on your laptop).
    """
    if os.environ.get("TRACE_TO_CLOUD") != "1":
        return
    # Imports live inside the function so the libraries are only needed when tracing is on.
    from opentelemetry import trace  # OpenTelemetry (OTel) = the standard library for traces.
    from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter  # Sends spans to Cloud Trace.
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor  # Traces every httpx call.
    from opentelemetry.sdk.resources import Resource  # Labels our spans with the service name.
    from opentelemetry.sdk.trace import TracerProvider  # The object that collects spans.
    from opentelemetry.sdk.trace.export import BatchSpanProcessor  # Sends spans in batches (cheaper).

    provider = trace.get_tracer_provider()  # Is there already a span collector (ADK's chat page makes one)?
    if not isinstance(provider, TracerProvider):  # No real one yet: make ours and register it.
        provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
        trace.set_tracer_provider(provider)
    # Either way, add "also send every finished span to Cloud Trace".
    project = os.environ.get("GOOGLE_CLOUD_PROJECT")  # Which project's Cloud Trace to write to.
    provider.add_span_processor(BatchSpanProcessor(CloudTraceSpanExporter(project_id=project)))
    # Every httpx request (A2A calls, MCP calls, Gemini calls) now gets a span AND a
    # "traceparent" header, so the service it calls can join the same trace.
    HTTPXClientInstrumentor().instrument()


def _rpc_method(body: bytes) -> str:
    """Read the JSON-RPC "method" (the message type) from a request body, e.g. "tools/call".

    Both A2A and MCP send JSON-RPC messages: {"jsonrpc": "2.0", "method": ..., "params": ...}.
    """
    try:
        return str(json.loads(body).get("method", "-"))
    except (ValueError, AttributeError):  # Not JSON (e.g. a GET request, or a broken message).
        return "-" if not body else "not-json"


class HopLogMiddleware:
    """Wraps a web app. For each request it measures time and size, logs one JSON line,
    and applies the fault switches. ("Middleware" = code that sits between the web
    server and our app and sees every request going in and every response going out.)

    This is plain ASGI, the standard interface between Python web servers and web apps:
    the app is called with (scope, receive, send). scope describes the request,
    receive() gives us the request body in pieces, send() sends the response in pieces.
    """

    def __init__(self, app, service_name: str):
        self.app = app  # The real app (the A2A agent server or the MCP tool server).
        self.service = service_name  # e.g. "advising" or "calendar-mcp".
        self.log_bodies = os.environ.get("LOG_MESSAGES") == "1"

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":  # Startup/shutdown events: pass straight through.
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()  # Start the stopwatch.

        # Read the whole request body first (our messages are small), so we can measure and log it.
        body = b""
        more = True
        while more:
            message = await receive()
            body += message.get("body", b"")
            more = message.get("more_body", False)

        # --- Fault switches (failure tests only) ---
        if os.environ.get("FAULT_DOWN") == "1" and scope["path"] != "/.well-known/agent-card.json":
            await self._send_json(send, 503, {"error": f"{self.service} is down (failure test)"})
            self._log(scope, body, 503, len(body), 0, start, b"")
            return
        delay = float(os.environ.get("FAULT_DELAY_SECONDS", "0"))
        if delay and scope["method"] == "POST":
            await asyncio.sleep(delay)  # Pretend to be very slow.

        # Give the app the body we already read, as if it read it itself.
        sent_body = False

        async def replay_receive():
            nonlocal sent_body
            if not sent_body:
                sent_body = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()  # After the body: wait for "client disconnected" like normal.

        # Watch the response as it goes out, to count its bytes and keep its start.
        status = 0
        out_bytes = 0
        out_sample = b""

        async def counting_send(message):
            nonlocal status, out_bytes, out_sample
            if message["type"] == "http.response.start":
                status = message["status"]
            elif message["type"] == "http.response.body":
                chunk = message.get("body", b"")
                out_bytes += len(chunk)
                if len(out_sample) < MAX_BODY_CHARS:
                    out_sample += chunk[: MAX_BODY_CHARS - len(out_sample)]
            await send(message)

        try:
            await self.app(scope, replay_receive, counting_send)
        finally:  # Log even if the app crashed.
            self._log(scope, body, status or 500, len(body), out_bytes, start, out_sample)

    def _log(self, scope, body, status, in_bytes, out_bytes, start, out_sample):
        """Print one JSON line. Cloud Run turns it into a log entry with these fields."""
        entry = {
            "severity": "INFO" if status < 500 else "ERROR",  # Cloud Logging reads this key.
            "message": f"hop {self.service} {scope['method']} {scope['path']} -> {status}",
            "event": "hop",  # scripts/measure.py searches for this.
            "service": self.service,
            "method": scope["method"],
            "path": scope["path"],
            "rpc_method": _rpc_method(body),
            "status": status,
            "ms": round((time.perf_counter() - start) * 1000, 1),
            "req_bytes": in_bytes,
            "resp_bytes": out_bytes,
        }
        if self.log_bodies:
            entry["request_body"] = body[:MAX_BODY_CHARS].decode("utf-8", "replace")
            entry["response_body"] = out_sample.decode("utf-8", "replace")
        print(json.dumps(entry), flush=True)

    @staticmethod
    async def _send_json(send, status: int, data: dict):
        payload = json.dumps(data).encode()
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": payload})


def instrument_app(app, service_name: str):
    """Wrap a web app with the hop log (always) and with server-side tracing (if on).

    The tracing wrapper reads the incoming "traceparent" header, so this service's
    spans join the caller's trace.
    """
    app = HopLogMiddleware(app, service_name)
    if os.environ.get("TRACE_TO_CLOUD") == "1":
        from opentelemetry.instrumentation.asgi import OpenTelemetryMiddleware
        app = OpenTelemetryMiddleware(app)
    return app
