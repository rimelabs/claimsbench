"""The agent under test. An agent is a class with this shape:

    class MyAgent:
        def __init__(self, instructions, tools, model=None, effort=None): ...
        def reply(self, events) -> Reply

One object plays one call. `reply` gets everything that happened since its last reply, in order, and returns the next one. An event is

    {"type": "note", "text"}                      from the client, not from the caller (once, at the start: greet the caller)
    {"type": "caller", "text"}                    the caller's words
    {"type": "tool_result", "id", "name", "output"}   the result of one of the agent's tool calls

A voice agent turns the text of a "caller" event into speech, plays it to its model, and returns the words and the tool calls that came back.
"""
import importlib
import importlib.util
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: object  # a dict; anything else is refused by the form


@dataclass
class Reply:
    text: str = ""
    tool_calls: list = field(default_factory=list)
    usage: dict = field(default_factory=dict)  # optional: token counts, kept in calls.jsonl


BUILT_IN = {"claude": "claimsbench.agents.claude:ClaudeAgent", "openai": "claimsbench.agents.openai_compatible:OpenAICompatibleAgent"}


def load(name):
    """The agent class for "claude", "openai", "package.module:Class" or "path/to/file.py:Class"."""
    where, _, cls = BUILT_IN.get(name, name).rpartition(":")
    if not where:
        raise ValueError(f'unknown agent {name!r}: use {", ".join(BUILT_IN)} or path/to/file.py:ClassName')
    if where.endswith(".py"):
        spec = importlib.util.spec_from_file_location("user_agent", where)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    else:
        module = importlib.import_module(where)
    return getattr(module, cls)
