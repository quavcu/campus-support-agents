# Code review walkthrough (for presenting to the class)

Order to show the files, about 1 to 2 minutes each. Split them: **Quang** presents 1 to 6, **Raj** presents 7 to 12.
Each file has comments on almost every line, so you can read them aloud if you get stuck.

| # | File | What to point at | One-sentence explanation |
|---|---|---|---|
| 1 | `mcp_servers/calendar/server.py` | `@mcp.tool()` above `list_slots` | "This decorator turns a normal Python function into a tool any agent can call over MCP; the docstring tells the AI what it does." |
| 2 | same file, bottom | `mcp.streamable_http_app(stateless_http=True, ...)` and `uvicorn.run(app, ...)` | "This builds the MCP web app at `/mcp` and uvicorn serves it over HTTP; stateless means each request stands alone, so restarts don't break anything." |
| 3 | `agents/advising/agent.py` | `McpToolset(...)` and `header_provider=` | "This connects the agent to the Calendar server's tools and attaches our ID token to every call." |
| 4 | same file | `Agent(name=..., model=..., instruction=..., tools=[...])` | "An agent is just a model, instructions, and tools." |
| 5 | `agents/serve_a2a.py` | `to_a2a(root_agent, ...)` | "This wraps a helper agent in an A2A web server: it publishes the Agent Card and accepts jobs." |
| 6 | `agents/coordinator/agent.py` | `helper(...)`, `sub_agents=[...]` and `tools=[AgentTool(...)]` | "Each helper is a `RemoteA2aAgent`: a stand-in that forwards the job over A2A to the real agent's URL. `sub_agents` lets Gemini hand a one-topic question to one helper; `tools` lets it ask several helpers and combine the answers." |
| 7 | same file | `class HelperAgent` and `A2A_TIMEOUT_SECONDS` | "It hides the helper's duplicate progress messages, and gives each helper 40 seconds in total before telling the student to try again (failure test 1)." |
| 8 | `agents/common/cloud_auth.py` | `id_token_headers` and `GoogleIdTokenAuth` | "Gets a Google ID token for the target URL, caches it 50 minutes, and adds it as `Authorization: Bearer`." |
| 9 | `agents/common/safe_mcp.py` | `class SafeMcpToolset` | "If a tool server is down, the agent gets stand-in tools that say 'system down', so it tells the student honestly (failure test 2)." |
| 10 | `agents/common/observability.py` | `class HopLogMiddleware` | "Every service logs one line per message: protocol method, time, and bytes. That's where our measurement table comes from." |
| 11 | `agents/common/safety.py` + `block_unsafe_requests` / `hide_private_data` in `agents/coordinator/agent.py` | `before_agent_callback=` and `after_model_callback=` | "Safety rules in plain Python: block money/grades/health actions before any AI runs, and replace IDs, emails and phones with [hidden]. Tests: `python3 -m pytest tests`." |
| 12 | `agents/coordinator/agent.py` | `HelperAgent._progress` | "Turns A2A status updates into '⏳ working...' lines so the student sees progress live." |
| bonus | `mcp_servers/tickets/server.py` `create_ticket` | `re.fullmatch(STUDENT_ID_PATTERN, ...)` | "Tools check their inputs, because an AI model can send a made-up value. Tests: `tests/test_tools.py`." |
| bonus | `.github/workflows/tests.yml` | the steps list | "GitHub runs our lint check and 19 tests on every push; that's the green check on the PR." |
| bonus | `deploy/deploy.sh` step 5 | the `allow` lines | "This is the whole access-control list: who may call whom." |

## Python bits classmates may ask about (with JavaScript comparisons)

| Python | Means | JavaScript cousin |
|---|---|---|
| `[b for b in BOOKS if ...]` | list comprehension: build a filtered list | `BOOKS.filter(b => ...)` |
| `{"a": 1}` (dict) | key/value object | `{a: 1}` |
| `def f(x: str) -> dict:` | function with type hints (input text, returns a dict) | `function f(x) {}` |
| `@mcp.tool()` | decorator: wraps the function below it | a function that takes a function |
| `async for event in ...: yield event` | read a stream piece by piece and pass each on | `for await (const e of stream)` |
| `os.environ.get("X", "default")` | read a setting, with a fallback | `process.env.X ?? "default"` |
| `f"https://{host}"` | f-string | template literal `` `https://${host}` `` |

## Likely code questions

- **"Where is A2A in the code?"** Coordinator side: `RemoteA2aAgent` in `agents/coordinator/agent.py`. Helper side: `to_a2a` in `agents/serve_a2a.py`. ADK writes the JSON-RPC for us.
- **"Where is MCP?"** Server: `MCPServer` + `@mcp.tool()` in `mcp_servers/*/server.py`. Client: `McpToolset` in the advising and IT agents.
- **"How does the Coordinator know a helper's URL?"** Environment variables (`ADVISING_A2A_URL`, ...) set by `deploy/deploy.sh`; then it reads the Agent Card at that URL.
- **"Where's the safety rule?"** In code: `agents/common/safety.py`, hooked into the Coordinator with two callbacks (row 11). Backup layer: the agents' instructions. The MCP servers also never return other students' IDs.
- **"What did AI write?"** Be honest: drafted with Claude, reviewed and run by us. Each of you should be able to explain every row of the table above.

## Practice

Each person: explain all 12 rows out loud to the other, without notes, once before the presentation.
