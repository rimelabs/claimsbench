"""A template for your own agent. Copy it, fill in the two places marked HERE, and run

    python -m claimsbench play --agent examples/my_agent.py:MyAgent --set practice --limit 4 --out runs/my-agent

One object plays one call, so keep the state of the call in it. Calls run side by side in threads: do not share state between objects.
"""
from claimsbench.agents import Reply, ToolCall


class MyAgent:
    def __init__(self, instructions, tools, model=None, effort=None):
        # HERE 1: open a session of your system with these instructions and tools.
        # `tools` is a list of {"name", "description", "parameters"}; "parameters" is JSON Schema.
        # `model` and `effort` are what was given on the command line, or None.
        self.instructions, self.tools = instructions, tools

    def reply(self, events):
        for event in events:
            if event["type"] == "note":
                pass  # event["text"]: a note from the client, not words of the caller. It comes once, at the start: greet the caller.
            elif event["type"] == "caller":
                pass  # event["text"]: what the caller says. A voice agent turns it into speech and plays that to its model.
            elif event["type"] == "tool_result":
                pass  # event["id"], event["name"], event["output"]: the result of one of the tool calls you returned last time.

        # HERE 2: get the next reply of your system and return it:
        #   return Reply(text=..., tool_calls=[ToolCall(...), ...], usage={...})
        #   text        what the agent says to the caller outside of a tool call
        #   tool_calls  in the order they were made; give each its own id, and the arguments as a dict
        #   usage       optional token counts, such as {"input_tokens": 900, "output_tokens": 40}
        raise NotImplementedError("fill in the two places marked HERE")


# This is what a tool call looks like. The words in "say" are what the caller hears:
EXAMPLE = ToolCall(id="call_1", name="fill_in", arguments={"field": "device", "answer": "phone", "say": "A phone, thank you. Whose phone is it?"})
