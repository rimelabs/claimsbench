"""Pass rates of setups and the differences between them.

A setup is a folder with one or more runs (r1, r2, ...). A call counts as passed when every check that applies passed, those of the code and
the two of the judge. Calls in which the simulated caller strayed from its brief, and calls the judge could not read, are not scored.

The pass rate is the mean over the calls of each call's mean over the runs. The range of a difference comes from drawing the calls with
replacement 20,000 times, always the same calls for both setups. If the range holds zero, the runs do not show a difference.
"""
import json
import random
from collections import Counter

from . import data
from .checks import CODE_CHECKS, JUDGE_CHECKS, run_checks

DRAWS = 20000


def read_lines(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if path.exists() else []


def score_run(folder, cards):
    """{card_id: {"pass": 1 | 0 | None, "failed": [checks], "why": {...}}} of one run."""
    verdicts, out = {v["card_id"]: v for v in read_lines(folder / "verdicts.jsonl")}, {}
    for call in read_lines(folder / "calls.jsonl"):
        i = call["card_id"]
        ok, why = run_checks(call, cards[i])
        v = verdicts.get(i)
        if v is None or "unscored" in v:
            out[i] = {"pass": None, "failed": [], "why": {"unscored": (v or {}).get("unscored", "not judged yet")}}
            continue
        ok.update({k: v[k] for k in JUDGE_CHECKS})
        failed = [k for k in CODE_CHECKS + JUDGE_CHECKS if ok.get(k) is False]
        why.update({k: v["why"] for k in JUDGE_CHECKS if not v[k]})
        strayed = v["caller_strayed"]["fault"]
        out[i] = {"pass": None if strayed else int(not failed), "failed": [] if strayed else failed,
                  "why": {"unscored": "the simulated caller strayed: " + str(v["caller_strayed"].get("reason", ""))} if strayed else why}
    return out


def runs_of(folder):
    runs = sorted(p for p in folder.glob("r*") if (p / "calls.jsonl").exists())
    return runs or ([folder] if (folder / "calls.jsonl").exists() else [])


def per_call(runs):
    """{card_id: mean pass over the runs in which the call was scored}."""
    got = {}
    for run in runs:
        for i, r in run.items():
            if r["pass"] is not None:
                got.setdefault(i, []).append(r["pass"])
    return {i: sum(v) / len(v) for i, v in got.items()}


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else float("nan")


def interval(diffs, draws=DRAWS):
    rng, n = random.Random(0), len(diffs)
    z = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(draws))
    return z[draws // 40], z[draws - draws // 40 - 1]


def compare(a, b):
    """(difference a minus b, low, high, calls) over the calls that both setups have scored."""
    both = sorted(set(a) & set(b))
    diffs = [a[i] - b[i] for i in both]
    low, high = interval(diffs)
    return mean(diffs), low, high, len(both)


def report(folders):
    """The text of the report for one or more setup folders; the differences are against the first."""
    lines, scores = [], []
    lines += ["| Setup | Passed | Per run | Not scored |", "| --- | --- | --- | --- |"]
    fails = []
    for folder in folders:
        meta = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        cards = data.load_cards(meta["set"])
        runs = [score_run(r, cards) for r in runs_of(folder)]
        s = per_call(runs)
        scores.append(s)
        each = ", ".join(f'{sum(r["pass"] == 1 for r in run.values())} of {sum(r["pass"] is not None for r in run.values())}' for run in runs)
        left = sum(r["pass"] is None for run in runs for r in run.values())
        lines.append(f"| {folder.name} | {100 * mean(s.values()):.1f}% | {each} | {left} |")
        count = Counter(k for run in runs for r in run.values() for k in r["failed"])
        fails.append(f'{folder.name}: ' + (", ".join(f"{k} {n}" for k, n in count.most_common()) or "none"))
        missing = [f"{r.name} has {len(run)} of {len(cards)} calls" for r, run in zip(runs_of(folder), runs) if len(run) < len(cards)]
        if missing:
            fails.append(f"{folder.name} is not complete: {', '.join(missing)}")
    lines += ["", "Failed checks (a call can fail several):"] + fails
    for folder, s in zip(folders[1:], scores[1:]):
        if set(s) & set(scores[0]):
            d, low, high, n = compare(s, scores[0])
            lines += ["", f"{folder.name} minus {folders[0].name}: {100 * d:+.1f} points (95% range {100 * low:+.1f} to {100 * high:+.1f}, {n} calls). "
                      + ("No difference shown." if low <= 0 <= high else "The range is clear of zero.")]
    return "\n".join(lines)
