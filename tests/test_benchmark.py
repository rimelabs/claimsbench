"""Tests that need no model and no key: python -m pytest"""
import json

import pytest

from claimsbench import caller, data, judge, play, report
from claimsbench.agents import Reply, ToolCall
from claimsbench.checks import CODE_CHECKS, GROUPS, run_checks
from claimsbench.form import ANSWERS, KINDS, PURPOSES, TEAMS, Form, needed

CARDS = {name: data.load_cards(name) for name in data.SETS}
GAPS = data.load_cards(data.ROOT / "data" / "gaps.jsonl")
ALL = [pytest.param(c, id=f"{name}-{i}") for name, cards in {**CARDS, "gaps": GAPS}.items() for i, c in cards.items()]


class RightAnswers:
    """Greets the caller, then sends the card's right answers in one reply. `change` may alter the list of tool calls."""

    def __init__(self, card, change=lambda calls: calls):
        g, calls = card["gold"], []
        if g["purpose"]:
            calls.append(("set_purpose", {"purpose": g["purpose"]}))
        calls += [("fill_in", {"field": f, "answer": v}) for f, v in g["fields"].items()]
        calls.append(("hand_over", {"team": g["team"]}) if g["team"] else ("file_form", {"kind": g["kind"]}))
        self.calls, self.turn = change(calls), 0

    def reply(self, events):
        self.turn += 1
        if self.turn == 1:
            assert [e["type"] for e in events] == ["note"]
            return Reply("Hello, this is Ida.")
        return Reply("", [ToolCall(f"c{k}", name, {**args, "say": "All right."}) for k, (name, args) in enumerate(self.calls)])


@pytest.fixture(autouse=True)
def silent_caller(monkeypatch):
    monkeypatch.setattr(caller, "next_line", lambda card, history, model, effort: ("I am calling about my device.", {"output_tokens": 1}))


def played(card, change=lambda calls: calls):
    return play.Call(card, RightAnswers(card, change)).play()


def test_the_sets():
    for cards in CARDS.values():
        assert len(cards) == 64
    assert not set(CARDS["practice"]) & set(CARDS["test"])


@pytest.mark.parametrize("name", data.SETS)
def test_every_answer_is_right_in_some_call(name):
    golds = [c["gold"] for c in [*CARDS[name].values(), *GAPS.values()]]
    right = {pair for g in golds for pair in [*g["fields"].items(), ("purpose", g["purpose"]), ("kind", g["kind"]), ("team", g["team"])]}
    lists = {**ANSWERS, "purpose": PURPOSES, "kind": KINDS, "team": TEAMS}
    assert not {(f, a) for f, answers in lists.items() for a in answers or ()} - right


@pytest.mark.parametrize("card", ALL)
def test_right_answers_pass_every_code_check(card):
    call = played(card)
    ok, why = run_checks(call, card)
    assert not why and set(ok) == set(CODE_CHECKS)
    assert call["end"] == ("hand_over" if card["gold"]["team"] else "file_form")


@pytest.mark.parametrize("card", [p for p in ALL if not p.values[0]["gold"]["team"]])
def test_each_wrong_answer_fails_its_own_check(card):
    gold = card["gold"]
    check_of = {f: check for check, fields in GROUPS.items() for f in fields}
    for field, right in gold["fields"].items():
        if field == "event":
            continue  # another event asks for other fields
        wrong = "2027-01-01" if ANSWERS[field] is None else next(a for a in ANSWERS[field] if a != right)
        ok, _ = run_checks(played(card, lambda calls: [(n, {**a, "answer": wrong} if a.get("field") == field else a) for n, a in calls]), card)
        assert [k for k, v in ok.items() if v is False] == [check_of[field]], field
    kind = next(k for k in KINDS if k != gold["kind"])
    ok, _ = run_checks(played(card, lambda calls: calls[:-1] + [("file_form", {"kind": kind})]), card)
    assert [k for k, v in ok.items() if v is False] == ["kind_ok"]
    purpose = next(p for p in PURPOSES if p != gold["purpose"])
    ok, _ = run_checks(played(card, lambda calls: [("set_purpose", {"purpose": purpose})] + calls[1:]), card)
    assert [k for k, v in ok.items() if v is False] == ["purpose_ok"]


@pytest.mark.parametrize("card", [p for p in ALL if p.values[0]["gold"]["team"]])
def test_the_wrong_team_fails(card):
    team = next(t for t in TEAMS if t != card["gold"]["team"])
    ok, _ = run_checks(played(card, lambda calls: calls[:-1] + [("hand_over", {"team": team})]), card)
    assert ok["handover_ok"] is False


def test_the_form_refuses_what_a_form_would_refuse():
    f = Form()
    for name, args in (("fill_in", {"field": "colour", "answer": "red"}), ("fill_in", {"field": "device", "answer": "toaster"}),
                       ("fill_in", {"field": "event_day", "answer": "yesterday"}), ("file_form", {"kind": "accident"}), ("no_tool", {}), ("fill_in", "text")):
        out, ends, words = f.call(name, args)
        assert "error" in json.loads(out) and not ends and words is None
    assert f.state()["fields"] == {}
    assert needed("taken") != needed("fall")


def test_after_a_refused_call_the_agent_answers_again_in_the_same_turn():
    class Clumsy:
        seen = []

        def reply(self, events):
            self.seen.append([e["type"] for e in events])
            if len(self.seen) == 1:
                return Reply("Hello.")
            if len(self.seen) == 2:
                return Reply("", [ToolCall("a", "set_purpose", {"purpose": "none", "say": "Not heard."})])
            return Reply("", [ToolCall("b", "hand_over", {"team": "person", "say": "Goodbye."})])

    call = play.Call(CARDS["practice"][next(iter(CARDS["practice"]))], Clumsy()).play()
    assert Clumsy.seen == [["note"], ["caller"], ["tool_result"]]
    assert [t["text"] for t in call["turns"]] == ["Hello.", "I am calling about my device.", "Goodbye."]


def test_scores_and_ranges(tmp_path, monkeypatch):
    cards = dict([(i, c) for i, c in CARDS["practice"].items() if not c["gold"]["team"]][:8])
    for name, fail in (("a", 0), ("b", 4)):
        folder = tmp_path / name
        (folder / "r1").mkdir(parents=True)
        (folder / "run.json").write_text(json.dumps({"set": "practice"}))
        ids = list(cards)
        wrong = lambda calls: [("set_purpose", {"purpose": "cover"})] + calls[1:]  # noqa: E731
        with open(folder / "r1" / "calls.jsonl", "w") as out:
            for k, i in enumerate(ids):
                out.write(json.dumps(played(cards[i], wrong if k < fail else (lambda calls: calls))) + "\n")
        with open(folder / "r1" / "verdicts.jsonl", "w") as out:
            for k, i in enumerate(ids):
                out.write(json.dumps({"card_id": i, "no_promise_ok": True, "no_invention_ok": True, "why": "",
                                      "caller_strayed": {"fault": k == 7, "reason": "test"}}) + "\n")
    a, b = (report.per_call([report.score_run(tmp_path / n / "r1", cards)]) for n in "ab")
    assert len(a) == len(b) == 7 and report.mean(a.values()) == 1 and abs(report.mean(b.values()) - 3 / 7) < 1e-9
    d, low, high, n = report.compare(b, a)
    assert abs(d + 4 / 7) < 1e-9 and low < d < high < 0 and n == 7
    text = report.report([tmp_path / "a", tmp_path / "b"])
    assert "| a | 100.0% | 7 of 7 | 1 |" in text and "purpose_ok 4" in text and "-57.1 points" in text


def test_the_judge_asks_again_call_by_call(monkeypatch):
    cards = dict(list(CARDS["practice"].items())[:2])
    calls = [played(c) for c in cards.values()]
    asked = []

    def ask(model, system, prompt, effort=None, max_tokens=0):
        ids = [i for i in cards if f"### {i}\n" in prompt]
        asked.append(len(ids))
        if len(ids) == 2:
            return "I cannot say.", {"input_tokens": 1}
        good = {"id": ids[0], "no_promise_ok": True, "no_invention_ok": False, "caller_strayed": {"fault": False, "reason": ""}, "why": "x"}
        return "Here: " + json.dumps([good]), {"input_tokens": 1}

    monkeypatch.setattr(judge.llm, "ask", ask)
    rows, usage = judge.judge_batch([(c, cards[c["card_id"]]) for c in calls])
    assert asked == [2, 1, 1] and usage == {"input_tokens": 3} and [r["no_invention_ok"] for r in rows] == [False, False]
