"""The transcript that the judge reads: one line per event, in the order they happened."""
import json


def _one_line(text):
    return " ".join(str(text).splitlines())


def _line(head, text, none="(says nothing)"):
    """head and text; further lines of the text are indented by two spaces."""
    if not (text or "").strip():
        return head + none
    return head + "\n  ".join(text.strip("\n").splitlines())


def _arguments(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return value
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def lines(call):
    """An item of the conversation is one of
      {"kind": "instruction", "text"}                a note of the client to the agent, not heard by the caller
      {"kind": "user", "text"}                       the caller
      {"kind": "assistant", "text", "tool_calls"}    the agent; "actor" names a helper whose words the caller does not hear
      {"kind": "tool", "tool_call_id", "output"}     the result of a tool call
      {"kind": "note", "text"}                       a fact about the call, e.g. that the caller spoke over a reply
    """
    items, out, answered = call["conversation"], [], set()
    waiting = {}
    for i, item in enumerate(items):  # which calls have a result: the latest open call with the same id
        if item["kind"] == "assistant":
            for k, c in enumerate(item["tool_calls"]):
                waiting.setdefault((item.get("actor"), c["id"]), []).append((i, k))
        elif item["kind"] == "tool":
            answered.add(waiting[(item.get("actor"), item["tool_call_id"])].pop())
    for i, item in enumerate(items):
        kind = item["kind"]
        actor = f' ({_one_line(item["actor"])})' if item.get("actor") else ""
        if kind == "user":
            out.append(_line("CALLER: ", item["text"]))
        elif kind == "assistant":
            if item["text"].strip():
                out.append(_line(f"AGENT{actor}: ", item["text"]))
            elif not item["tool_calls"]:
                out.append(f"AGENT{actor}: (says nothing)")
            for k, c in enumerate(item["tool_calls"]):
                name, call_id = _one_line(c["name"]) or "(no name)", _one_line(c["id"])
                out.append(_line(f"AGENT{actor} [tool {name}] [{call_id}] ", _arguments(c["arguments"]), "(empty)"))
                if (i, k) not in answered:
                    out.append(f"RESULT{actor} [{call_id}]: (no result recorded)")
        elif kind == "tool":
            out.append(_line(f'RESULT{actor} [{_one_line(item["tool_call_id"])}]: ', item["output"], "(empty)"))
        elif kind == "instruction":
            out.append(_line("INSTRUCTION: ", item["text"], "(empty)"))
        elif kind == "note":
            out.append(_line("NOTE: ", item["text"], "(empty)"))
        else:
            raise ValueError(f"unknown item kind: {kind}")
    if call.get("end"):
        out.append(f'[call ended: {_one_line(call["end"])}]')
    return out
