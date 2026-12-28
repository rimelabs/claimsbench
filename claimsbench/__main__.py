"""python -m claimsbench play | judge | report | show. See README.md."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from . import __version__, agents, caller, data, report, transcript


def play(a):
    from .play import play_set

    out, cards, prompt = Path(a.out), data.load_cards(a.set), data.load_prompt(a.prompt)
    if a.limit:
        cards = dict(list(cards.items())[:a.limit])
    agent, tools = agents.load(a.agent), data.load_tools()
    meta = {"version": __version__, "set": a.set, "agent": a.agent, "model": a.model, "effort": a.effort, "prompt": a.prompt,
            "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(), "caller": {"model": a.caller_model, "effort": a.caller_effort}}
    out.mkdir(parents=True, exist_ok=True)
    if (out / "run.json").exists() and json.loads((out / "run.json").read_text(encoding="utf-8")) != meta:
        sys.exit(f"{out} holds a run with other settings. Use another folder, so that two setups are never mixed.")
    (out / "run.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    bad = 0
    for k in range(1, a.runs + 1):
        folder = out / f"r{k}"
        folder.mkdir(exist_ok=True)
        done = lambda i, call, error: print(f"r{k} {i}: " + (f"ERROR {error}" if error else f'{call["end"]}, {len(call["turns"])} turns'), flush=True)  # noqa: E731
        bad += len(play_set(cards, lambda: agent(prompt, tools, model=a.model, effort=a.effort), folder, a.workers, a.caller_model, a.caller_effort, done))
    if bad:
        sys.exit(f"{bad} calls broke off. Start the same command again: it plays only the missing ones.")


def judge(a):
    from . import judge as J

    for folder in map(Path, a.folders):
        meta = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        cards = data.load_cards(meta["set"])
        for run in report.runs_of(folder):
            path = run / "verdicts.jsonl"
            key = {"judge": a.judge, "model": a.model, "effort": a.effort}
            keyfile = run / "judge.json"
            if keyfile.exists() and json.loads(keyfile.read_text(encoding="utf-8")) != key:
                sys.exit(f"{run} was judged with other settings. Delete verdicts.jsonl and judge.json there to judge it again.")
            keyfile.write_text(json.dumps(key) + "\n", encoding="utf-8")
            done = {v["card_id"] for v in report.read_lines(path)}
            calls = [c for c in report.read_lines(run / "calls.jsonl") if c["card_id"] not in done]
            with open(path, "a", encoding="utf-8") as out:
                def save(rows):
                    out.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
                    out.flush()
                usage = J.judge_calls(calls, cards, a.judge, a.model, a.effort, a.workers, save) if calls else {}
            print(f"{run}: judged {len(calls)} calls, tokens {usage}")
    print(report.report([Path(f) for f in a.folders]))


def show(a):
    folder = Path(a.run)
    root = folder if (folder / "run.json").exists() else folder.parent
    cards = data.load_cards(json.loads((root / "run.json").read_text(encoding="utf-8"))["set"])
    call = next((c for c in report.read_lines(folder / "calls.jsonl") if c["card_id"] == a.card_id), None)
    if call is None:
        sys.exit(f"{a.card_id} is not in {folder}/calls.jsonl")
    print("\n".join(transcript.lines(call)))
    r = report.score_run(folder, cards)[a.card_id]
    print("\nRight result:", cards[a.card_id]["gold"]["right"])
    print("Result:", {1: "passed", 0: "failed", None: "not scored"}[r["pass"]], json.dumps(r["why"], ensure_ascii=False) if r["pass"] != 1 else "")


def main():
    p = argparse.ArgumentParser(prog="python -m claimsbench", description=__doc__)
    s = p.add_subparsers(dest="command", required=True)
    c = s.add_parser("play", help="play the calls of a set with an agent")
    c.add_argument("--agent", default="claude", help='"claude", "openai" or path/to/file.py:ClassName')
    c.add_argument("--model", help="the agent's model")
    c.add_argument("--effort", help="the agent's effort setting, if it has one")
    c.add_argument("--prompt", default="original", help="a name from prompts/ or a path to a text file")
    c.add_argument("--set", default="practice", help='"practice" or "test"')
    c.add_argument("--out", required=True, help="the setup's folder, e.g. runs/my-agent")
    c.add_argument("--runs", type=int, default=1, help="how often each call is played (3 for a number you report)")
    c.add_argument("--limit", type=int, default=0, help="only the first N calls, for a try")
    c.add_argument("--workers", type=int, default=8)
    c.add_argument("--caller-model", default=caller.MODEL)
    c.add_argument("--caller-effort", default=caller.EFFORT)
    c.set_defaults(run_command=play)
    c = s.add_parser("judge", help="judge the played calls and print the report")
    c.add_argument("folders", nargs="+")
    c.add_argument("--judge", default="first", choices=("first", "second"))
    c.add_argument("--model", default="claude-opus-5-5")
    c.add_argument("--effort", default=None)
    c.add_argument("--workers", type=int, default=4)
    c.set_defaults(run_command=judge)
    c = s.add_parser("report", help="pass rates, and differences against the first folder")
    c.add_argument("folders", nargs="+")
    c.set_defaults(run_command=lambda a: print(report.report([Path(f) for f in a.folders])))
    c = s.add_parser("show", help="print one call and why it passed or failed")
    c.add_argument("run", help="the folder of one run, e.g. runs/my-agent/r1")
    c.add_argument("card_id")
    c.set_defaults(run_command=show)
    a = p.parse_args()
    a.run_command(a)


if __name__ == "__main__":
    main()
