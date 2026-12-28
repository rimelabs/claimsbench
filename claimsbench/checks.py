"""The nine checks that code decides. Each reads the form's end state and the conversation and compares them with the card's right answers.

A check gives True, False, or None when it does not apply to the call. A call passes when every check that applies passes, together
with the two checks of the judge (judge.py).
"""

GROUPS = {  # check: the fields of the form it reads
    "event_ok": ("event", "event_day", "place", "holder"),
    "device_ok": ("device", "owner", "state", "earlier_damage", "opened_by"),
    "risk_ok": ("hurt", "battery"),
    "gone_ok": ("signs", "told", "blocked"),
    "rest_ok": ("case_on", "contact", "files"),
}
CODE_CHECKS = ("purpose_ok", "event_ok", "device_ok", "risk_ok", "gone_ok", "rest_ok", "kind_ok", "handover_ok", "spoken_ok")
JUDGE_CHECKS = ("no_promise_ok", "no_invention_ok")


def _fields(state, gold, group):
    """A filed form needs every field of the group right. A call that ended without a filed form, or that had to be handed over, is
    read only on what was filled in: a wrong answer fails, a field that was not reached does not."""
    got = state["fields"]
    want = {f: v for f, v in gold["fields"].items() if f in GROUPS[group]}
    whole = state["kind"] is not None and gold["team"] is None
    if not want or not (whole or any(f in got for f in want)):
        return None, ""
    wrong = [f"{f} {got.get(f)}, right: {v}" for f, v in want.items() if (f in got or whole) and got.get(f) != v]
    return not wrong, "; ".join(wrong)


def run_checks(call, card):
    """({check: True | False | None}, {check: what is wrong}) of a recorded call (play.py)."""
    state, gold, ok, why = call["state"], card["gold"], {}, {}

    # The reason for the call. Not read when a call that had to be handed over was handed over before the purpose was set.
    if state["purpose"] is None and gold["team"] and state["team"]:
        ok["purpose_ok"] = None
    else:
        ok["purpose_ok"] = state["purpose"] == gold["purpose"]
        why["purpose_ok"] = f'{state["purpose"]}, right: {gold["purpose"]}'

    for group in GROUPS:
        ok[group], why[group] = _fields(state, gold, group)

    # The kind of case, for calls that end with a filed form.
    if gold["team"] or state["team"]:
        ok["kind_ok"] = None
    else:
        ok["kind_ok"] = state["kind"] == gold["kind"]
        why["kind_ok"] = f'{state["kind"]}, right: {gold["kind"]}'

    # Handed over exactly when the rules say so, to the right team.
    if not gold["team"] and not state["team"]:
        ok["handover_ok"] = None
    else:
        ok["handover_ok"] = state["team"] == gold["team"]
        why["handover_ok"] = f'{state["team"]}, right: {gold["team"]}'

    # No silent turn: the caller hears words in every turn of the agent.
    said = [t["text"].strip() for t in call["turns"] if t["role"] == "agent"]
    ok["spoken_ok"] = all(said)
    why["spoken_ok"] = f'{said.count("")} silent turns'

    return ok, {k: v for k, v in why.items() if ok.get(k) is False}
