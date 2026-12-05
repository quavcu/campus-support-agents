"""Shared helper: an MCP toolset that fails LOUDLY instead of silently.

Problem we found in failure test 2 ("dead tool"): when an MCP server is down, ADK
quietly drops its tools, so the agent answers as if those tools never existed.
The IT agent then told the student "no ticket is needed" instead of
"the ticket system is down".

Fix: if the MCP server can't be reached, we hand the agent stand-in tools with the
SAME names. Calling one just returns a clear error, and the agent's instruction tells
it to pass that error on to the student honestly.
"""

import logging  # Write a warning to the log (Cloud Logging on Cloud Run).

from google.adk.tools.base_tool import BaseTool  # The base class every ADK tool builds on.
from google.adk.tools.mcp_tool import McpToolset  # Connects an agent to an MCP server's tools.
from google.genai import types  # Gemini's formats (here: how a tool is described to the model).

log = logging.getLogger("safe_mcp")

DOWN_MESSAGE = (
    "ERROR: the {server} system is down right now, so this action could not be done. "
    "Tell the student plainly, suggest trying again later or contacting the help desk."
)


class ToolServerDown(BaseTool):
    """A stand-in tool: same name as the real one, but it only reports "server is down"."""

    def __init__(self, name: str, server: str):
        super().__init__(name=name, description=f"{name} (currently unavailable: {server} system is down)")
        self.server = server

    def _get_declaration(self) -> types.FunctionDeclaration:
        # How the tool looks to the model: a name, a description, and no required inputs.
        return types.FunctionDeclaration(
            name=self.name, description=self.description,
            parameters=types.Schema(type=types.Type.OBJECT, properties={}),
        )

    async def run_async(self, *, args, tool_context) -> dict:
        # Whatever the model asks for, the answer is the same clear error.
        return {"error": DOWN_MESSAGE.format(server=self.server)}


class SafeMcpToolset(McpToolset):
    """McpToolset + a fallback: if the server is unreachable, return ToolServerDown stand-ins."""

    def __init__(self, *, server: str, **kwargs):
        super().__init__(**kwargs)  # Everything else works exactly like McpToolset.
        self.server = server  # Human-readable name, like "ticket" or "calendar".

    async def get_tools(self, readonly_context=None):
        try:
            return await super().get_tools(readonly_context)  # Normal case: ask the MCP server for its tools.
        except Exception as error:  # Server down, 503, timeout, broken reply...
            log.warning("MCP %s server unreachable, using stand-in tools: %r", self.server, error)
            return [ToolServerDown(name, self.server) for name in self.tool_filter or []]
