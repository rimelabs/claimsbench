"""Where the calls, the prompts and the tools are."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETS = ("practice", "test")
TODAY = "Today is Thursday, September 23, 2027."

# Sent to the agent before the caller speaks, as a note from the client and not as words of the caller.
OPENING = "Greet the caller: say that you are Ida from the Wrenfold incident line and ask what you can do. Do not use a tool."


def load_cards(name):
    """{card_id: card} of a set ("practice" or "test") or of a .jsonl file in the same form."""
    path = ROOT / "data" / f"{name}.jsonl" if name in SETS else Path(name)
    cards = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {c["card_id"]: c for c in cards}


def load_prompt(name):
    """The agent's instructions: a file in prompts/ by its name without .txt, or a path to a text file."""
    path = ROOT / "prompts" / f"{name}.txt"
    text = (path if path.exists() else Path(name)).read_text(encoding="utf-8")
    if TODAY not in text:
        raise ValueError(f"the instructions must contain the line: {TODAY} All calls happen on that day.")
    return text


def load_tools():
    """The four tools, each {name, description, parameters (JSON Schema)}."""
    return json.loads((ROOT / "prompts" / "tools.json").read_text(encoding="utf-8"))


def rule_book():
    """The original instructions. The judge always reads these, whatever prompt the agent had."""
    return (ROOT / "prompts" / "original.txt").read_text(encoding="utf-8").strip().splitlines()
