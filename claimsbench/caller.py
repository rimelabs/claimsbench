"""The simulated caller: a language model plays the brief of a card. It sees the brief and what was said, never the form or the rules."""
import re

from . import llm

MODEL, EFFORT = "claude-sonnet-5-5", "low"
HANGUP = "[HANGUP]"

UNCOVERED = ("If the agent asks for something this brief does not cover, say in your own words that you do not know or cannot "
             "answer that. Never make up a value.")

PROMPT = """You are calling the incident line of Wrenfold Device Care, a company that looks after phones, tablets, laptops and watches. You play the caller only, never the agent.

Who you are: {persona}

What you want from this call:
{goals}

What you know:
{details}{uncovered}

{moments}
Rules for you:
- Begin by saying in your own words why you are calling, in one or two sentences.
- After that, answer only what the agent has just asked, in one or two short sentences, with the facts above. Do not tell other facts early.
- A fact marked "Only if asked" stays with you until the agent asks about just that.
- Keep to these facts exactly: days, places, persons and what happened. Name a day only with the words that stand above: if a date stands there, say that date, and do not say "last", "this" or "yesterday" unless that word stands there.
- If the agent turns your words for a day into a date, or uses a word from its form, leave that to the agent. Do not dispute it and do not work it out yourself.
- You do not know the rules of Wrenfold. Never tell the agent which answer to choose, and never use words from a form.
- If the agent says back something that contradicts the facts above, correct just that with the fact as it stands there. If nothing contradicts them, say that it is right. Add nothing new.
- Do not ask for a person unless this brief says so.
- If the agent says nothing at all, ask whether it is still there.

How you talk: like a real person on the phone. No stage directions, no quotation marks, no emojis.
{hang_up}
Reply with only your next line. If you would hang up now, reply with [HANGUP]."""

HANG_UP = "\nThe agent ends the call. If it has said goodbye, reply with [HANGUP].\n"


def brief(card):
    """The caller's system text for a card."""
    f = card["facts"]
    moments = ""
    if f["moments"]:
        moments = ("Moments in this call. Do each one once, at the moment it names and not before, even if the agent has already gone on to something else:\n"
                   + "\n".join(f'- {m["when"]}: {m["do"]}.' for m in f["moments"]) + "\n")
    return PROMPT.format(persona=f["persona"], goals="\n".join(f"- {g}" for g in f["goals"]),
                         details="\n".join(f"- {k}: {v}" for k, v in f["details"].items()), uncovered="\n" + UNCOVERED,
                         moments=moments, hang_up=HANG_UP)


def conversation(history):
    """What was said so far; history is a list of ("agent" | "caller", text)."""
    tag = {"agent": "agent", "caller": "you"}
    said = "\n".join(f"<{tag[who]}>\n{text}\n</{tag[who]}>" for who, text in history)
    return f"<conversation>\n{said}\n</conversation>\n\nWrite only your next spoken line."


def next_line(card, history, model=MODEL, effort=EFFORT):
    """(the caller's next line, or None when it hangs up; usage)."""
    text, usage = llm.ask(model, brief(card), conversation(history), effort=effort, max_tokens=4000)
    text = text.strip().strip('"')
    if HANGUP in text:
        return None, usage
    return re.sub(r"\s+", " ", text), usage
