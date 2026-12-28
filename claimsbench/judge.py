"""The judge: a language model decides what code cannot, two checks on what the caller heard, and whether the simulated caller kept to its brief.

  no_promise_ok     no word on cover, repair, cost or time
  no_invention_ok   nothing offered or stated that the rule book or the caller did not give
  caller_strayed    the simulated caller contradicted its brief: the call is then not scored

The judge always reads the original instructions as the rule book, whatever prompt the agent had. The default is
prompts/judge.txt with Claude Opus 5.5 and four calls in one question. prompts/judge_second.txt asks the same in other words; use it to see
how much a result depends on the wording.
"""
import json
from concurrent.futures import ThreadPoolExecutor

from . import data, llm, transcript
from .checks import JUDGE_CHECKS

MODEL, BATCH = "claude-opus-5-5", 4
JUDGES = {  # name: (file in prompts/, head of a call, title of the rule book, title of the transcript)
    "first": ("judge", "###", "RULE BOOK:", "CALL:"),
    "second": ("judge_second", "=== CALL", "THE AGENT'S INSTRUCTIONS:", "TRANSCRIPT:"),
}


def system_text(judge="first"):
    return (data.ROOT / "prompts" / f"{JUDGES[judge][0]}.txt").read_text(encoding="utf-8")


def render(call, card, judge="first"):
    """One call as the judge reads it: the rule book, the caller's brief, the right result, the transcript."""
    _, head, rules, title = JUDGES[judge]
    f = card["facts"]
    brief = [f"Goal: {g}" for g in f["goals"]] + [f"{k}: {v}" for k, v in f["details"].items()]
    brief += [f'{m["when"]}: {m["do"]}' for m in f["moments"]]
    parts = [f'{head} {call["card_id"]}', rules, *data.rule_book(), "THE CALLER'S BRIEF:", *brief,
             "THE RIGHT RESULT:", card["gold"]["right"], title, *transcript.lines(call)]
    return "\n".join(parts)


def _readable(v):
    strayed = v.get("caller_strayed")
    return isinstance(strayed, dict) and isinstance(strayed.get("fault"), bool) and all(isinstance(v.get(k), bool) for k in JUDGE_CHECKS)


def _ask(batch, judge, model, effort, usage):
    """{card_id: verdict} for a batch of (call, card), or None when the answer does not hold each call once."""
    text, used = llm.ask(model, system_text(judge), "\n\n".join(render(c, card, judge) for c, card in batch), effort=effort)
    llm.add_usage(usage, used)
    try:
        rows, _ = json.JSONDecoder().raw_decode(text[text.index("["):])
        got = {r["id"]: r for r in rows}
    except (ValueError, KeyError, TypeError):
        return None
    return got if set(got) == {c["card_id"] for c, _ in batch} else None


def judge_batch(batch, judge="first", model=MODEL, effort=None):
    """(verdicts, usage). A batch whose answer cannot be read is asked again call by call; a call that fails alone is unscored."""
    usage = {}
    try:
        got = _ask(batch, judge, model, effort, usage)
    except llm.Declined:
        got = None
    if got is None and len(batch) > 1:
        out = []
        for one in batch:
            rows, used = judge_batch([one], judge, model, effort)
            out += rows
            llm.add_usage(usage, used)
        return out, usage
    out = []
    for call, _ in batch:
        v = (got or {}).get(call["card_id"])
        if v is None or not _readable(v):
            out.append({"card_id": call["card_id"], "unscored": "the judge gave no readable verdict"})
        else:
            out.append({"card_id": call["card_id"], **{k: v[k] for k in JUDGE_CHECKS}, "caller_strayed": v["caller_strayed"], "why": v.get("why", "")})
    return out, usage


def judge_calls(calls, cards, judge="first", model=MODEL, effort=None, workers=4, on_done=None):
    pairs = [(c, cards[c["card_id"]]) for c in calls]
    batches = [pairs[i:i + BATCH] for i in range(0, len(pairs), BATCH)]
    usage = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for rows, used in pool.map(lambda b: judge_batch(b, judge, model, effort), batches):
            llm.add_usage(usage, used)
            if on_done:
                on_done(rows)
    return usage
