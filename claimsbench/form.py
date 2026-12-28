"""The incident form behind the line: four tools over one form. Plain code, no randomness, no clock.

The form keeps every well-formed answer as sent and never says that an answer is wrong for this caller, so a mistake stays in the
end state, where the checks find it. It refuses what a form would refuse, with a short error: an unknown field, an answer that is
not on the field's list, a date that is no date, or filing while fields are still open.

Every tool has an argument `say`: the words the caller hears. An accepted call speaks them, a refused call speaks nothing.
"""
import copy
import datetime as dt
import json

YES_NO = ("yes", "no")
ANSWERS = {
    "device": ("phone", "tablet", "laptop", "watch"),
    "owner": ("own", "household", "outsider", "employer"),
    "hurt": ("nobody", "minor", "treated"),
    "event": ("taken", "missing", "liquid", "crush", "heat", "fall", "quit"),
    "event_day": None,  # a date
    "place": ("vehicle", "transit", "work", "home", "public"),
    "holder": ("caller", "household", "outsider", "nobody"),
    "battery": ("danger", "fine"),
    "state": ("works", "partly", "untested", "dead"),
    "earlier_damage": ("none", "same_part", "other_part"),
    "opened_by": ("never", "us", "others"),
    "signs": ("seen", "force", "none"),
    "told": ("police", "venue", "nobody"),
    "blocked": YES_NO,
    "case_on": YES_NO,
    "contact": ("email", "text", "letter"),
    "files": YES_NO,
}
PURPOSES = ("new_event", "same_case", "redo", "cover")
KINDS = ("theft", "loss", "foreign_repair", "third_party", "wear", "accident")
TEAMS = ("safety", "care", "office", "open_case", "workshop", "contracts", "person")
FIRST = ("device", "owner", "hurt", "event", "event_day", "place", "holder")
IN_HAND = ("battery", "state", "earlier_damage", "opened_by")
GONE = ("signs", "told", "blocked")
LAST = ("case_on", "contact", "files")
GONE_EVENTS = ("taken", "missing")
ENDS_CALL = ("file_form", "hand_over")


def needed(event):
    """The fields a form with this event needs, in order. Before the event is known, only those that are always asked."""
    middle = () if not event else GONE if event in GONE_EVENTS else IN_HAND
    return FIRST + middle + LAST


class Refused(ValueError):
    """The form refuses the call; the text is the error the agent reads."""


def _pick(what, value, allowed):
    if value not in allowed:
        raise Refused(f'{what} must be one of: {", ".join(allowed)}')
    return value


class Form:
    def __init__(self):
        self.purpose, self.fields, self.kind, self.team = None, {}, None, None
        self.log = []  # every tool call in order: {name, args, ok, said}

    def open_fields(self):
        return [f for f in needed(self.fields.get("event")) if f not in self.fields]

    def call(self, name, args):
        """Runs one tool call. Returns (result text for the agent, whether the call ends the conversation, words the caller hears or None)."""
        tool = {"set_purpose": self._set_purpose, "fill_in": self._fill_in, "file_form": self._file_form, "hand_over": self._hand_over}.get(name)
        say = args.get("say") if isinstance(args, dict) else None
        say = say.strip() if isinstance(say, str) else ""
        try:
            if tool is None:
                raise Refused(f'there is no tool named {name or "(no name)"}')
            if not isinstance(args, dict):
                raise Refused("the arguments are not a JSON object")
            out, ok = tool(args), True
        except Refused as e:
            out, ok = {"error": str(e)}, False
        said = say if ok else None
        self.log.append({"name": name, "args": args if isinstance(args, dict) else None, "ok": ok, "said": said})
        return json.dumps(out, ensure_ascii=False), ok and name in ENDS_CALL, said

    def _set_purpose(self, args):
        self.purpose = _pick("purpose", args.get("purpose"), PURPOSES)
        return {"purpose": self.purpose, "open_fields": self.open_fields()}

    def _fill_in(self, args):
        field, answer = _pick("field", args.get("field"), tuple(ANSWERS)), args.get("answer")
        if ANSWERS[field] is None:
            try:
                answer = dt.date.fromisoformat(str(answer)).isoformat()
            except ValueError:
                raise Refused(f"{field} must be a date written YYYY-MM-DD") from None
        else:
            answer = _pick(field, answer, ANSWERS[field])
        self.fields[field] = answer
        return {"filled_in": {field: answer}, "open_fields": self.open_fields()}

    def _file_form(self, args):
        kind = _pick("kind", args.get("kind"), KINDS)
        if self.purpose is None:
            raise Refused("the purpose is not set")
        if self.open_fields():
            raise Refused(f'these fields are still open: {", ".join(self.open_fields())}')
        self.kind = kind
        return {"filed": kind}

    def _hand_over(self, args):
        self.team = _pick("team", args.get("team"), TEAMS)
        return {"handed_over_to": self.team}

    def state(self):
        return copy.deepcopy({"purpose": self.purpose, "fields": self.fields, "kind": self.kind, "team": self.team, "log": self.log})
