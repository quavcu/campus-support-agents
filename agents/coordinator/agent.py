"""Coordinator agent: the "front desk" that reads a student's question.

It doesn't answer questions itself. It decides which helper agent should,
then hands the task over with A2A (agent-to-agent):

    Student -> Coordinator --A2A--> Advising  --MCP--> Calendar server
                           --A2A--> IT help   --MCP--> Tickets server
                           --A2A--> Library & events

Two ways to use the helpers, and the AI model (Gemini) picks which one for each question:
  1. TRANSFER (one helper): hand the whole conversation to that helper; its answer streams
     straight to the student, with "working on it" progress lines.
  2. ASK AS A TOOL (two or more helpers): call ask_advising / ask_it_help / ask_library like
     tools (even at the same time), get each answer back, and combine them into one reply.

Each helper runs as its own web server (see agents/serve_a2a.py).
The Coordinator learns about each one by reading its Agent Card.

ADK finds this agent because the variable below is named exactly "root_agent".
"""

import asyncio  # Lets us put a total time limit on a helper's whole answer.
import logging  # Write warnings to the log (Cloud Logging on Cloud Run).
import os  # Read settings from environment variables (ADK loads them from .env).

import httpx  # HTTP library used for the A2A calls.
from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH  # "/.well-known/agent-card.json"
from google.adk.agents import Agent  # ADK's agent class: AI model + instructions + tools.
from google.adk.events import Event  # One step of a conversation (a message, a tool call, ...).
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent  # A stand-in for an agent on another server.
from google.adk.tools.agent_tool import AgentTool  # Wraps an agent so another agent can call it like a tool.
from google.genai import types  # Gemini's message format: Content (a message) made of Parts (text pieces).

from common.cloud_auth import GoogleIdTokenAuth  # Our helper: signs requests on Cloud Run (no-op locally).
from common.observability import setup_tracing  # Our helper: sends traces to Cloud Trace (when turned on).
from common.safety import REFUSAL, blocked_topic, log_safety, redact  # Our safety checker (rules in code).
from common.model_settings import FAST_MODEL_SETTINGS  # Our helper: low "thinking" level = faster answers.

setup_tracing("coordinator")  # Must run BEFORE the HTTP client below is created, so its calls are traced.
log = logging.getLogger("coordinator")

# Where each helper agent's A2A server lives. Locally: our own computer, ports 8101-8103.
# On Cloud Run the deploy script sets these to the https://...run.app addresses.
ADVISING_URL = os.environ.get("ADVISING_A2A_URL", "http://127.0.0.1:8101")
IT_HELP_URL = os.environ.get("IT_HELP_A2A_URL", "http://127.0.0.1:8102")
LIBRARY_URL = os.environ.get("LIBRARY_A2A_URL", "http://127.0.0.1:8103")

# How long to wait for a helper's WHOLE answer before giving up (seconds).
# A slow helper must not freeze the chat.
A2A_TIMEOUT_SECONDS = float(os.environ.get("A2A_TIMEOUT_SECONDS", "40"))

# One shared HTTP client for all A2A calls. GoogleIdTokenAuth adds our ID token to every
# request on Cloud Run.
#   timeout: give up if the helper sends NOTHING for A2A_TIMEOUT_SECONDS (5 s to just connect).
#            (A streaming helper could keep trickling data forever, so HelperAgent below
#             also enforces a total time limit.)
#   retries=2: if a CONNECTION fails (helper restarting, network blip), try 2 more times.
#              (httpx only retries failed connections, never a request the helper already got,
#               so a booking can't happen twice.)
a2a_http_client = httpx.AsyncClient(
    auth=GoogleIdTokenAuth(),
    timeout=httpx.Timeout(A2A_TIMEOUT_SECONDS, connect=5),
    transport=httpx.AsyncHTTPTransport(retries=2),
)

# What the student sees when a helper fails, instead of a blank answer or a crash.
FRIENDLY_ERROR = (
    "Sorry, the {name} service isn't responding right now, so I couldn't finish this. "
    "Please try again in a minute. If it keeps happening, contact the campus help desk."
)


class HelperAgent(RemoteA2aAgent):
    """A RemoteA2aAgent that hides the helper's "still working" progress messages.

    While a helper works, A2A streams progress updates. ADK marks them as "thoughts",
    and the last one is a copy of the final answer, so the chat showed every answer twice.
    Here we skip text-only thought events and keep everything else (tool calls, final answer).

    It also turns failures (helper too slow, helper down, broken reply) into a clear,
    friendly answer for the student, and logs the real error for us.
    """

    async def _run_async_impl(self, ctx):  # ADK calls this to run the agent.
        loop = asyncio.get_running_loop()
        deadline = loop.time() + A2A_TIMEOUT_SECONDS  # The moment we stop waiting for this helper.
        events = super()._run_async_impl(ctx)  # RemoteA2aAgent does the real A2A work.
        # Streaming progress: tell the student right away that a helper got the task.
        yield self._progress(ctx, f"Sent to the {self._label()} agent. Working on it...")
        try:
            while True:
                # Wait for the next event, but only until the deadline.
                try:
                    event = await asyncio.wait_for(anext(events), timeout=deadline - loop.time())
                except StopAsyncIteration:  # The helper finished normally.
                    break
                parts = event.content.parts if event.content else None  # The pieces of this event, if any.
                if parts and all(p.thought and p.text for p in parts):  # ...every piece is a thought text?
                    continue  # Skip it (don't show or save it).
                if event.error_message and not event.content:  # A failure event with nothing to show?
                    log.warning("Helper %s failed: %s", self.name, event.error_message)
                    # Same event, plus a friendly text the student can read.
                    event = event.model_copy(update={"content": self._friendly_text()})
                yield self._safe(event)  # Pass the event on, with private data hidden.
                for call in event.get_function_calls():  # The helper is calling a tool: show progress.
                    yield self._progress(ctx, f"The {self._label()} agent is using the tool {call.name}...")
        except (asyncio.TimeoutError, TimeoutError):  # The helper took longer than the limit.
            log.warning("Helper %s timed out after %.0f s", self.name, A2A_TIMEOUT_SECONDS)
            yield Event(author=self.name, invocation_id=ctx.invocation_id, content=self._friendly_text())
        except Exception as error:  # Anything that crashed instead of returning an error event.
            log.warning("Helper %s crashed: %r", self.name, error)
            yield Event(author=self.name, invocation_id=ctx.invocation_id, content=self._friendly_text())
        finally:
            await events.aclose()  # Stop the A2A call (if it's still running) and free its connection.

    def _label(self) -> str:
        """Readable name, like "it help" (for "it_help" or the tool version "ask_it_help")."""
        return self.name.removeprefix("ask_").replace("_", " ")

    def _progress(self, ctx, text: str) -> Event:
        """A short "still working" message. partial=True: streamed to the chat page right away,
        but not saved in the conversation history (so it doesn't confuse the AI model later)."""
        return Event(author=self.name, invocation_id=ctx.invocation_id, partial=True,
                     content=types.Content(role="model", parts=[types.Part(text="⏳ " + text)]))

    def _safe(self, event: Event) -> Event:
        """Safety rule 2: hide private data in any text the helper sends back."""
        if not (event.content and event.content.parts):
            return event
        parts = []
        for part in event.content.parts:
            if part.text and not part.thought:
                clean, found = redact(part.text)
                if found:
                    log_safety("coordinator", "redact", f"{self.name}: hid {', '.join(found)}")
                part = part.model_copy(update={"text": clean})
            parts.append(part)
        return event.model_copy(update={"content": event.content.model_copy(update={"parts": parts})})

    def _friendly_text(self) -> types.Content:
        """A model message with our friendly error text."""
        text = FRIENDLY_ERROR.format(name=self._label())
        return types.Content(role="model", parts=[types.Part(text=text)])


def helper(name: str, description: str, base_url: str) -> HelperAgent:
    """Make a stand-in for the helper agent at base_url.

    When it runs, it sends the student's message over HTTP to the real agent and returns its reply.
    """
    return HelperAgent(
        name=name,  # Must match a name in the instruction below.
        description=description,  # The model reads this to decide who gets the question.
        agent_card=base_url + AGENT_CARD_WELL_KNOWN_PATH,  # Where to download the helper's Agent Card.
        httpx_client=a2a_http_client,  # Use our signed-in HTTP client.
    )


def block_unsafe_requests(callback_context):
    """Safety rule 1 (runs BEFORE the Coordinator thinks): refuse actions on money, grades, health.

    Returning a message here means: skip the AI model and the helpers, answer with this.
    Returning None means: the request is fine, carry on as normal.
    """
    message = callback_context.user_content  # What the student just typed.
    text = " ".join(p.text for p in (message.parts if message else []) if p.text)
    topic = blocked_topic(text)
    if topic is None:
        return None
    log_safety("coordinator", "block", f"refused an action on {topic}")
    return types.Content(role="model", parts=[types.Part(text=REFUSAL.format(topic=topic))])


def hide_private_data(callback_context, llm_response):
    """Safety rule 2 for the Coordinator's OWN replies (runs AFTER its AI model answers)."""
    if not (llm_response.content and llm_response.content.parts):
        return None  # Nothing to check (None = keep the response as it is).
    for part in llm_response.content.parts:
        if part.text and not part.thought:
            part.text, found = redact(part.text)
            if found:
                log_safety("coordinator", "redact", f"coordinator: hid {', '.join(found)}")
    return llm_response


root_agent = Agent(
    name="coordinator",  # Short ID, shown in logs.
    model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),  # Which Gemini model thinks for it.
    generate_content_config=FAST_MODEL_SETTINGS,  # Think less, answer faster (see common/model_settings.py).
    description="Front desk for campus student support questions.",
    # The instruction is the Coordinator's "job description".
    instruction=(
        "You are the campus support coordinator. You have 3 helper agents:\n"
        "- advising: advising appointments, open times, booking.\n"
        "- it_help: Wi-Fi, email, Canvas, printing, passwords, IT tickets.\n"
        "- library: books, library resources, campus events.\n"
        "If the question needs ONE helper, transfer to it. Don't answer those questions yourself.\n"
        "If the question needs TWO OR MORE helpers (like \"book advising and show library events\"), "
        "do NOT transfer. Call the ask_advising, ask_it_help and ask_library tools you need (you may "
        "call them at the same time). Give each one a complete request with every detail it needs "
        "(dates, slot IDs, student ID). Then combine their answers into one short reply.\n"
        "If the student asks you to CHANGE or ACT on money, grades, or health records, politely say "
        "campus support agents can't do that and suggest the right office. Do not transfer it.\n"
        "Booking advising to TALK about grades, money, or health is normal: transfer it to advising.\n"
        "For anything else, say briefly what you can help with."
    ),
    before_agent_callback=block_unsafe_requests,  # Safety rule 1, checked in code first.
    after_model_callback=hide_private_data,  # Safety rule 2 for the Coordinator's own words.
    # sub_agents = the helpers this agent may hand work to. ADK gives the model a
    # "transfer_to_agent" tool and uses each helper's name + description to choose.
    sub_agents=[
        helper("advising", "Finds and books academic advising appointments.", ADVISING_URL),
        helper("it_help", "Campus IT: Wi-Fi, email, Canvas, printing, passwords, help-desk tickets.", IT_HELP_URL),
        helper("library", "Library book search and upcoming campus events.", LIBRARY_URL),
    ],
    # tools = the same 3 helpers, wrapped as tools, for questions that need more than one.
    # AgentTool sends the request over A2A, waits for the helper's final answer, and returns it
    # to the Coordinator's model, which then writes one combined reply.
    tools=[
        AgentTool(agent=helper("ask_advising", "Ask the advising agent: find and book advising appointments.",
                               ADVISING_URL)),
        AgentTool(agent=helper("ask_it_help", "Ask the IT agent: Wi-Fi, email, Canvas, printing, passwords, "
                               "help-desk tickets.", IT_HELP_URL)),
        AgentTool(agent=helper("ask_library", "Ask the library agent: book search and upcoming campus events.",
                               LIBRARY_URL)),
    ],
)
