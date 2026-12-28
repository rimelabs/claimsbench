"""Any model behind a chat completions endpoint with tool calls: vLLM, SGLang, a router, or a hosted API.

Set OPENAI_BASE_URL and OPENAI_API_KEY, and name the model with --model. Needs `pip install openai`.
"""
import json

from . import Reply, ToolCall


class OpenAICompatibleAgent:
    def __init__(self, instructions, tools, model=None, effort=None):
        import openai

        if not model:
            raise ValueError("--model is needed for this agent")
        self.client, self.model = openai.OpenAI(max_retries=5), model
        self.extra = {"reasoning_effort": effort} if effort else {}
        self.tools = [{"type": "function", "function": t} for t in tools]
        self.messages = [{"role": "system", "content": instructions}]

    def reply(self, events):
        for e in events:
            if e["type"] == "tool_result":
                self.messages.append({"role": "tool", "tool_call_id": e["id"], "content": e["output"]})
            elif e["type"] == "note":
                self.messages.append({"role": "user", "content": f'[From the phone system: {e["text"]}]'})
            else:
                self.messages.append({"role": "user", "content": e["text"].strip() or "(silence)"})
        done = self.client.chat.completions.create(model=self.model, messages=self.messages, tools=self.tools, **self.extra)
        m = done.choices[0].message
        calls = m.tool_calls or []
        self.messages.append({"role": "assistant", "content": m.content or "",
                              **({"tool_calls": [{"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}} for c in calls]} if calls else {})})
        u = done.usage
        usage = {"input_tokens": u.prompt_tokens, "output_tokens": u.completion_tokens} if u else {}
        return Reply((m.content or "").strip(), [ToolCall(c.id, c.function.name, _arguments(c.function.arguments)) for c in calls], usage)


def _arguments(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return text  # not JSON: the form refuses it and the agent reads the error
