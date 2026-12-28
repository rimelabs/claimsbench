"""One place for the calls to Claude made by the simulated caller and by the judge.

A reply that the model declines (stop_reason "refusal") raises Declined. There is no silent switch to another model on purpose:
a benchmark must know which model played the caller and which one judged.
"""
import threading

import anthropic

_client, _lock = None, threading.Lock()


class Declined(RuntimeError):
    """The model declined to answer."""


def client():
    """Reads ANTHROPIC_API_KEY, or the sign-in of `ant auth login`; ANTHROPIC_BASE_URL works too."""
    global _client
    with _lock:
        if _client is None:
            _client = anthropic.Anthropic(max_retries=5)
        return _client


def usage_of(message):
    u = message.usage
    return {"input_tokens": u.input_tokens or 0, "cache_write_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
            "cache_read_tokens": getattr(u, "cache_read_input_tokens", 0) or 0, "output_tokens": u.output_tokens or 0}


def add_usage(total, more):
    for k, v in more.items():
        total[k] = total.get(k, 0) + v
    return total


def ask(model, system, prompt, effort=None, max_tokens=16000):
    """One question, one answer: (text, usage). The system text is cached, because it comes again with every call."""
    extra = {"output_config": {"effort": effort}} if effort else {}
    message = client().messages.create(
        model=model, max_tokens=max_tokens,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": prompt}], **extra)
    if message.stop_reason == "refusal":
        raise Declined(f"{model} declined")
    return "".join(b.text for b in message.content if b.type == "text"), usage_of(message)
