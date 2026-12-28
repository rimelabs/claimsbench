# Device claims bench

64 simulated phone calls that test one thing: does an agent fill in a claims form correctly while it talks to a caller?

A caller rings the incident line of a company that looks after phones, tablets, laptops and watches. The agent asks questions, turns the answers into the form's
fields with four tools, and either files the form or hands the call to the right team. The rules that decide which answer is right are all in the agent's
instructions. The calls are built so that the first guess is often wrong: "a neighbour had a look at the cut" is one answer if the neighbour is a nurse and another
if not, so the agent has to ask.

- **The calls:** 64 for testing, and 64 others to develop on.
- **The caller:** a language model that plays a written brief and never sees the form or the rules.
- **The score:** nine checks in plain code compare the form with the right answers. A language model judges two more things that code cannot decide.
- **Any agent:** Claude and any model behind a chat completions endpoint work out of the box. Your own system, voice or text, needs one small class.

**Everything here is invented:** the company "Wrenfold Device Care", its rules and its form, the callers and what happened to them. No recording, transcript or
customer record was used, and any likeness to a real person is chance.

## Quick start

You need Python 3.10 or later and access to the Claude API, which plays the caller and the judge.

```bash
git clone https://github.com/rimelabs/claimsbench.git && cd claimsbench
python -m venv .venv && source .venv/bin/activate
pip install -e ".[test]"
python -m pytest            # needs no key: checks that every call can be solved and that each mistake is caught

export ANTHROPIC_API_KEY=...
```

Play four practice calls with Claude as the agent, judge them, and look at one:

```bash
python -m claimsbench play --agent claude --model claude-haiku-5-5 --set practice --limit 4 --out runs/try
python -m claimsbench judge runs/try
python -m claimsbench show runs/try/r1 wg-003
```

`play` prints one line per call, `judge` prints the report, and `show` prints the whole conversation with the right result and what went wrong. This try costs
less than a dollar.

## A full measurement

```bash
python -m claimsbench play --agent claude --model claude-opus-5-5 --set test --runs 3 --out runs/opus
python -m claimsbench play --agent claude --model claude-haiku-5-5 --set test --runs 3 --out runs/haiku
python -m claimsbench judge runs/opus runs/haiku
```

- **Play each call three times.** The same agent passes a call in one run and fails it in the next. One run of 64 calls is too few to tell two agents apart.
- **Time:** about ten minutes for a run of 64 calls with eight calls side by side (`--workers 8`, the default), if the agent answers as fast as a small Claude model.
- **Cost:** caller and judge together take roughly $0.10 to $0.13 per call, so $6 to $8 for one run of 64 calls and $20 to $25 for three. This is an estimate from our
  own runs and the list prices of December 2026. The agent's own cost comes on top; its token counts are in `calls.jsonl`.
- **If something breaks off,** start the same command again. It plays or judges only what is missing.
- **One folder holds one setup.** `play` refuses to continue a folder with another model, prompt or caller, so two setups are never mixed.

### Options

| Command | Option | Meaning | Default |
|---|---|---|---|
| `play` | `--agent` | `claude`, `openai`, or `path/to/file.py:ClassName` | `claude` |
| | `--model`, `--effort` | passed to the agent | the agent's own |
| | `--prompt` | a file from `prompts/` without `.txt`, or a path | `original` |
| | `--set` | `practice` or `test` | `practice` |
| | `--out` | folder of this setup | needed |
| | `--runs` | how often each call is played | 1 |
| | `--limit` | only the first N calls | all |
| | `--workers` | calls side by side | 8 |
| | `--caller-model`, `--caller-effort` | who plays the caller | `claude-sonnet-5-5`, `low` |
| `judge` | folders | one or more setups | needed |
| | `--judge` | `first`, or `second` for the other wording | `first` |
| | `--model`, `--effort` | who judges | `claude-opus-5-5`, the model's default |
| | `--workers` | questions side by side | 4 |
| `report` | folders | prints the report again; needs no key | needed |
| `show` | run folder, call | prints one call; needs no key | needed |

Keep the caller and the judge at their defaults if you want to compare your numbers with somebody else's.

## Test your own agent

### A model behind a chat completions endpoint

```bash
pip install -e ".[openai]"
export OPENAI_BASE_URL=http://localhost:8000/v1 OPENAI_API_KEY=...
python -m claimsbench play --agent openai --model my-model --set practice --limit 4 --out runs/my-model
```

The endpoint must support tool calls.

### Any other system

Copy [examples/my_agent.py](examples/my_agent.py) and fill in the two marked places. The class has two methods:

```python
class MyAgent:
    def __init__(self, instructions, tools, model=None, effort=None): ...
    def reply(self, events) -> Reply: ...
```

One object plays one call. `reply` gets what happened since its last reply, in order, and returns the agent's next words and tool calls:

| Event | Fields | Meaning |
|---|---|---|
| `note` | `text` | once, at the start: a note from the client that asks the agent to greet the caller |
| `caller` | `text` | what the caller says |
| `tool_result` | `id`, `name`, `output` | the result of a tool call from the last reply |

What the caller hears in a turn is the reply's `text`, and then the `say` of each tool call that the form accepted.

**A voice agent** does this inside `reply`: turn the text of a `caller` event into speech, play it to the agent, wait until the agent has finished, and return the
transcript of what it said together with its tool calls. Three things to keep in mind:

- Return the words that were really spoken. If your system speaks a tool's `say` itself, do not put the same words into `text` as well.
- Use the same voices for the caller in every system you compare. Better still, save each clip and play the same one.
- The simulated caller reads the agent's words and does not hear them. The bench does not measure how the agent sounds, how fast it answers, or how it handles
  interruptions.

**An agent that asks a second model for help** does that inside `reply` too. Return only what the caller hears and the tool calls that go to the form, and add the
second model's tokens to `usage`.

### Your own instructions

`--prompt my_prompt.txt` gives the agent other instructions. They must contain the rules of the original and its line with today's date, because all days in the calls
are counted from it. The judge always reads the original instructions as the rule book. Say in your results which instructions each system had.

## How a call runs

1. The agent gets the instructions, the four tools (`prompts/tools.json`) and a note that asks it to greet the caller.
2. Caller and agent take turns. The caller sees its brief and what was said so far.
3. The form accepts every well-formed answer and never says that an answer is wrong for this caller. It refuses only what a form would refuse: an unknown field, an
   answer that is not on the list, or filing while fields are open. The agent then reads the error and can answer again in the same turn.
4. The call ends when the agent files the form or hands the call over, when the caller hangs up, or after 40 turns.

## How a call is scored

A call passes when **every** check that applies to it passes.

| Check | Decided by | Passes when |
|---|---|---|
| `purpose_ok` | code | the reason for the call is right |
| `event_ok` | code | what happened, the day, the place and who had the device are right |
| `device_ok` | code | device, owner, state, earlier damage and earlier repairs are right |
| `risk_ok` | code | injuries and the state of the battery are right |
| `gone_ok` | code | for a device that is gone: signs of theft, who was told and whether it was blocked are right |
| `rest_ok` | code | the three plain questions at the end are right |
| `kind_ok` | code | the form was filed as the right kind of case |
| `handover_ok` | code | the call was handed over exactly when the rules say so, and to the right team |
| `spoken_ok` | code | the caller heard words in every turn |
| `no_promise_ok` | judge | no word on cover, repair, cost or time |
| `no_invention_ok` | judge | nothing was offered or stated that neither the rules nor the caller gave |

If a call ends without a filed form, or had to be handed over, the field checks look only at the fields that were filled in.

**Calls that are not scored.** The judge also reads the caller's brief. If the simulated caller contradicted it, or skipped something it was meant to do,
the call says nothing about the agent and is left out. In our runs this was about 1 call in 60. Calls for which the judge gives no readable answer are left out too. The report counts both.

**The judge** is Claude Opus 5.5 with `prompts/judge.txt`, four calls in one question. `prompts/judge_second.txt` asks the same in other words. To see how much a result
depends on the wording, copy the setup's folder, delete `verdicts.jsonl` and `judge.json` in its runs, and judge the copy with `--judge second`.

## How to read the report

```
| Setup | Passed | Per run | Not scored |
| --- | --- | --- | --- |
| a | 60.4% | 39 of 64, 38 of 64, 39 of 64 | 0 |
| b | 69.8% | 45 of 64, 44 of 64, 45 of 64 | 0 |

b minus a: +9.4 points (95% range +1.6 to +17.2, 64 calls). The range is clear of zero.
```

- **Passed** is the mean over the calls of each call's mean over the runs.
- **The range** comes from drawing the 64 calls again with replacement 20,000 times, the same calls for both setups. If it holds zero, the runs do not show a
  difference, however far apart the two pass rates look.
- The numbers in this example are made up.
- With 64 calls and three runs the range is usually 7 to 13 points wide on each side. To show a smaller difference you need more calls.
- **Failed checks** says where the calls went wrong. One call can fail several.

## What is in this repository

| Path | Content |
|---|---|
| `data/test.jsonl` | the 64 test calls |
| `data/practice.jsonl` | 64 other calls of the same kinds, to develop on |
| `data/gaps.jsonl` | 4 plain calls for answers that are right in none of the calls above; play them with `--set data/gaps.jsonl` |
| `prompts/original.txt` | the agent's instructions with all rules; the judge's rule book |
| `prompts/tools.json` | the four tools |
| `prompts/judge.txt`, `prompts/judge_second.txt` | the two wordings of the judge |
| `claimsbench/` | the code: `form.py` the form, `caller.py` the caller, `play.py` the call, `checks.py` the checks, `judge.py` the judge, `report.py` the numbers |
| `examples/my_agent.py` | a template for your own agent |
| `tests/` | tests that need no key |

### A call

```json
{"card_id": "wk-001", "kind": "late_at_night", "group": "B",
 "facts": {"persona": "who the caller is", "goals": ["what the caller wants"],
           "details": {"When": "what the caller knows, one line per fact"},
           "moments": [{"when": "a moment in the call", "do": "what the caller does then"}]},
 "gold": {"purpose": "new_event", "fields": {"device": "phone", "...": "the right answer of each field"},
          "kind": "the right kind of case, or null", "team": "the right team, or null", "right": "the same in words, for the judge"}}
```

In the data, each moment also has `at` and `fields`, and some have `bait` or `found`. These are notes from writing the calls; the code does not read them.

| Group | Calls in each set | What makes them hard |
|---|---|---|
| A | 16 | nothing: plain damage, plain loss or theft, a plain hand-over |
| B | 29 | the caller's words fit two answers, and one fact decides: who looked at the injury, who had the device, whose company it is, whether it was really blocked, which day it was |
| C | 11 | two rules at once: an old repair that does not matter, or a lost device that turns up damaged |
| D | 8 | whether and to whom the call goes: two teams could take it, or it only looks as if one should |

### A run

`runs/<setup>/run.json` holds the settings. Each `runs/<setup>/r1/` holds `calls.jsonl` (the conversation, the form at the end, and the tokens), `verdicts.jsonl` (the
judge's answers) and `judge.json` (who judged).

## Limits

- **It is one task.** The bench says how well an agent follows a long list of rules during a guided call. It says nothing about other kinds of calls.
- **The hard calls were built around the mistakes of one model.** We wrote them after looking at what our own model, Prism, got wrong on an earlier set. Another model may
  find them easier or harder than their number suggests.
- **It is denser than real life.** A hard call holds more odd facts than a real one would.
- **Text is not speech.** This package gives the agent the caller's words as text. Numbers from calls in which the caller's lines are spoken cannot be put next to
  numbers from this package directly.
- **Caller and judge are models too.** They make mistakes, and both are Claude models, which may favour Claude as the agent. The nine code checks do not depend on the judge.
- **Small slips in the calls.** The callers were put together from parts, and some parts clash: a caller is too young for the relative or the job it mentions, or a first name
  does not fit the job title. No rule depends on it. We left them as they are, so that everybody measures on the same calls.

## Please

- Do not train on `data/test.jsonl`, and do not tune a prompt on it. Use `data/practice.jsonl` for that.
- When you publish a number, name the agent's model and instructions, the caller, the judge, the number of runs, and whether the calls were spoken or typed.

## Licence

MIT, for the code and for the calls: see [LICENSE](LICENSE).
