"""Tests for how the Coordinator is wired to its helpers. Run: python3 -m pytest tests

No AI and no network: we only build the agents and check their settings.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agents"))  # So "coordinator" can be imported.

from coordinator.agent import HelperAgent, root_agent  # noqa: E402

HELPERS = {"advising", "it_help", "library"}


def test_one_part_questions_can_transfer_to_each_helper():
    # sub_agents = the helpers the model can TRANSFER a single-topic question to.
    assert {agent.name for agent in root_agent.sub_agents} == HELPERS


def test_multi_part_questions_can_ask_several_helpers_as_tools():
    # tools = the same helpers wrapped as tools, so the model can call two or three in one turn.
    assert {tool.name for tool in root_agent.tools} == {f"ask_{name}" for name in HELPERS}
    for tool in root_agent.tools:
        assert isinstance(tool.agent, HelperAgent)  # Still a real A2A call, with timeouts and safety.


def test_instruction_tells_the_model_when_to_use_each_way():
    text = root_agent.instruction
    assert "ONE helper, transfer" in text
    assert "TWO OR MORE helpers" in text and "combine" in text


def test_tool_helpers_use_the_same_readable_name():
    tool_helper = next(t.agent for t in root_agent.tools if t.name == "ask_it_help")
    assert tool_helper._label() == "it help"  # Friendly error says "the it help service", not "ask it help".


def test_gemini_calls_have_time_limit_and_one_retry():
    from common.model_settings import FAST_MODEL_SETTINGS
    http = FAST_MODEL_SETTINGS.http_options
    assert http.timeout == 20_000  # 20 seconds, in milliseconds.
    assert http.retry_options.attempts == 2  # One normal try + one retry.
