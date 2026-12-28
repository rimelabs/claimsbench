"""Claude as the agent, through the Messages API with real tools."""
from .. import llm
from . import Reply, ToolCall


class ClaudeAgent:
    def __init__(self, instructions, tools, model=None, effort=None):
        self.model = model or "claude-opus-5-5"
        self.effort = effort or "medium"
        self.system = [{"type": "text", "text": instructions, "cache_control": {"type": "ephemeral"}}]
        self.tools = [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools]
        self.messages = []

    def reply(self, events):
        blocks = []
        for e in events:
            if e["type"] == "tool_result":
                blocks.append({"type": "tool_result", "tool_use_id": e["id"], "content": e["output"]})
            elif e["type"] == "note":
                blocks.append({"type": "text", "text": f'[From the phone system: {e["text"]}]'})
            else:
                blocks.append({"type": "text", "text": e["text"].strip() or "(silence)"})
        self.messages.append({"role": "user", "content": blocks})
        message = llm.client().messages.create(
            model=self.model, max_tokens=8000, system=self.system, tools=self.tools, messages=self.messages,
            output_config={"effort": self.effort}, cache_control={"type": "ephemeral"})
        if message.stop_reason == "refusal":
            raise llm.Declined(f"{self.model} declined")
        # The whole reply goes back unchanged on the next turn, thinking blocks included.
        self.messages.append({"role": "assistant", "content": message.content or [{"type": "text", "text": "(no reply)"}]})
        text = " ".join(b.text.strip() for b in message.content if b.type == "text" and b.text.strip())
        calls = [ToolCall(b.id, b.name, b.input) for b in message.content if b.type == "tool_use"]
        return Reply(text, calls, llm.usage_of(message))
