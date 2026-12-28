"""Plays the calls: the simulated caller and the agent take turns until the agent ends the call, the caller hangs up, or 40 turns are over.

What the caller hears in a turn: the agent's plain text, then the `say` of each accepted tool call, in order; the same words twice in a turn are
heard once. The turn is over as soon as one tool call was accepted, so the agent is not asked again before the caller answers. If the form refused
every call of a reply, the agent reads the errors and answers again in the same turn.
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor

from . import caller, data, llm
from .form import Form

MAX_TURNS, MAX_REPLIES_PER_TURN = 40, 30


class Call:
    def __init__(self, card, agent, caller_model=caller.MODEL, caller_effort=caller.EFFORT):
        self.card, self.agent, self.form = card, agent, Form()
        self.caller_model, self.caller_effort = caller_model, caller_effort
        self.events, self.items, self.turns, self.history = [], [], [], []
        self.agent_usage, self.caller_usage, self.ended_with = {}, {}, None

    def _agent_turn(self):
        heard = []
        for _ in range(MAX_REPLIES_PER_TURN):
            events, self.events = self.events, []
            reply = self.agent.reply(events)
            llm.add_usage(self.agent_usage, reply.usage)
            said = [reply.text] if reply.text else []
            self.items.append({"kind": "assistant", "text": reply.text or "", "tool_calls": [
                {"id": c.id, "name": c.name, "arguments": c.arguments if isinstance(c.arguments, str) else json.dumps(c.arguments, ensure_ascii=False)} for c in reply.tool_calls]})
            accepted = refused = False
            for c in reply.tool_calls:
                output, ends, words = self.form.call(c.name, c.arguments)
                self.items.append({"kind": "tool", "tool_call_id": c.id, "name": c.name, "output": output})
                self.events.append({"type": "tool_result", "id": c.id, "name": c.name, "output": output})
                if ends:
                    self.ended_with = c.name
                if words is None:
                    refused = True
                else:
                    accepted = True
                    if words and words not in said:
                        said.append(words)
                if ends:
                    break
            heard += said
            if self.ended_with or accepted or not refused:
                break
        text = " ".join(heard)
        self.turns.append({"role": "agent", "text": text})
        self.history.append(("agent", text))

    def play(self):
        start, end = time.time(), None
        self.events.append({"type": "note", "text": data.OPENING})
        self.items.append({"kind": "instruction", "text": data.OPENING})
        self._agent_turn()
        for _ in range(MAX_TURNS):
            if self.ended_with:
                break
            line, used = caller.next_line(self.card, self.history, self.caller_model, self.caller_effort)
            llm.add_usage(self.caller_usage, used)
            if line is None:
                end = "caller_hung_up"
                break
            self.items.append({"kind": "user", "text": line})
            self.turns.append({"role": "caller", "text": line})
            self.history.append(("caller", line))
            self.events.append({"type": "caller", "text": line})
            self._agent_turn()
        return {"card_id": self.card["card_id"], "end": end or self.ended_with or "max_turns", "state": self.form.state(), "turns": self.turns,
                "conversation": self.items, "usage": {"agent": self.agent_usage, "caller": self.caller_usage}, "seconds": round(time.time() - start, 1)}


def play_set(cards, make_agent, folder, workers=8, caller_model=caller.MODEL, caller_effort=caller.EFFORT, on_call=None):
    """Plays every card that has no call in folder/calls.jsonl yet. Returns {card_id: error} of the calls that broke off."""
    path = folder / "calls.jsonl"
    done = {json.loads(x)["card_id"] for x in path.read_text(encoding="utf-8").splitlines()} if path.exists() else set()
    errors = {}

    def one(card):
        try:
            return card["card_id"], Call(card, make_agent(), caller_model, caller_effort).play(), None
        except Exception as e:  # noqa: BLE001  one broken call must not stop the run; it is reported and can be played again
            return card["card_id"], None, f"{type(e).__name__}: {e}"

    with ThreadPoolExecutor(max_workers=workers) as pool, open(path, "a", encoding="utf-8") as out:
        for card_id, call, error in pool.map(one, [c for i, c in cards.items() if i not in done]):
            if error:
                errors[card_id] = error
            else:
                out.write(json.dumps(call, ensure_ascii=False) + "\n")
                out.flush()
            if on_call:
                on_call(card_id, call, error)
    return errors
