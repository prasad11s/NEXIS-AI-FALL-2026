"""Spend counter, hard stop and response cache for every OpenAI call (HANDOFF decision 4).

Every call goes through chat() or embed(). Each call:
  1. refuses if total spend is already at or above HARD_STOP,
  2. returns a cached answer if the same request was made before (costs nothing),
  3. caps output length,
  4. logs tokens and cost to eval/spend_log.csv, and warns once spend passes WARN_AT.

chat_stream() is the same as chat() but yields the answer piece by piece (for the app). It shares the cache
with chat(), and it logs the cost even if the reader stops early.
OFFLINE mode (set OFFLINE = True, or NEXIS_OFFLINE=1): only cached answers are allowed; any new call raises
OfflineMiss, so a demo without internet uses stored answers only.

The key (OPENROUTER_API_KEY) is read from .env by name and never printed.
"""
import csv
import hashlib
import json
import os
import threading
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).resolve().parent.parent
SPEND_LOG = ROOT / "eval" / "spend_log.csv"
CACHE_DIR = ROOT / "data" / "llm_cache"

WARN_AT = 10.0   # dollars
HARD_STOP = 20.0  # dollars
MAX_OUTPUT_TOKENS = 600

# Dollars per 1 million tokens: (input, output). CHECK against OpenAI's pricing page
# before relying on these. Unknown models are refused so spend is never untracked.
PRICES = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1-mini": (0.40, 1.60),
    "text-embedding-3-small": (0.02, 0.0),
}

_LOCK = threading.RLock()  # parallel agents (LangGraph) log one at a time

FIELDS = ["time", "kind", "model", "input_tokens", "output_tokens", "cost_usd", "total_usd", "cached"]


OFFLINE = os.getenv("NEXIS_OFFLINE", "0") == "1"


# Caps for the daily job (decision 47 follow up, Dec 16): dollars per calendar day and per month. They are off for
# interactive work and switched on by notebook 09 (NEXIS_JOB=1). They only stop NEW OpenAI calls; cached answers
# are always free. One call can overshoot a cap by about a tenth of a cent.
_JOB = os.getenv("NEXIS_JOB", "0") == "1"
DAILY_CAP = float(os.getenv("NEXIS_DAILY_CAP", "0.10")) if _JOB else None
MONTHLY_CAP = float(os.getenv("NEXIS_MONTHLY_CAP", "2.00")) if _JOB else None


class SpendLimitReached(RuntimeError):
    pass


class OfflineMiss(RuntimeError):
    pass


def _offline_check(path):
    if OFFLINE and not path.exists():
        raise OfflineMiss("offline mode: this answer is not stored yet")


def total_spend() -> float:
    with _LOCK:
        if not SPEND_LOG.exists():
            return 0.0
        with open(SPEND_LOG, newline="") as f:
            return sum(float(r["cost_usd"]) for r in csv.DictReader(f))


def spent_on(prefix):
    """Dollars spent by rows whose time starts with prefix ('2026-12-16' for a day, '2026-12' for a month)."""
    with _LOCK:
        if not SPEND_LOG.exists():
            return 0.0
        with open(SPEND_LOG, newline="") as f:
            return sum(float(r["cost_usd"]) for r in csv.DictReader(f) if r["time"].startswith(prefix))


def _check_caps():
    if DAILY_CAP is not None:
        day = datetime.now().strftime("%Y-%m-%d")
        if spent_on(day) >= DAILY_CAP:
            raise SpendLimitReached(f"Daily cap ${DAILY_CAP:.2f} reached ({day}). New OpenAI calls refused.")
    if MONTHLY_CAP is not None:
        month = datetime.now().strftime("%Y-%m")
        if spent_on(month) >= MONTHLY_CAP:
            raise SpendLimitReached(f"Monthly cap ${MONTHLY_CAP:.2f} reached ({month}). New OpenAI calls refused.")


def _log(kind, model, tin, tout, cost, cached):
    with _LOCK:
        SPEND_LOG.parent.mkdir(parents=True, exist_ok=True)
        new = not SPEND_LOG.exists()
        total = total_spend() + cost
        with open(SPEND_LOG, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(FIELDS)
            w.writerow([datetime.now().isoformat(timespec="seconds"), kind, model, tin, tout,
                        f"{cost:.6f}", f"{total:.6f}", int(cached)])
        if total >= WARN_AT and total - cost < WARN_AT:
            print(f"WARNING: OpenAI spend passed ${WARN_AT:.2f} (now ${total:.2f}). Hard stop at ${HARD_STOP:.2f}.")


def _check_budget(model):
    if model not in PRICES:
        raise ValueError(f"Model {model!r} has no price in PRICES; add it before using it.")
    spent = total_spend()
    if spent >= HARD_STOP:
        raise SpendLimitReached(f"Spend ${spent:.2f} reached the hard stop of ${HARD_STOP:.2f}. Call refused.")


# OpenRouter (Dec 16): the same OpenAI client, pointed at OpenRouter. Our model names (and so the cache keys) stay
# the same; names are mapped only when a request is sent. The provider is pinned to OpenAI with no fallbacks, so
# the answers come from the same models as before. This extra_body is never part of the cache key.
BASE_URL = "https://openrouter.ai/api/v1"
API_MODEL = {"gpt-4.1-mini": "openai/gpt-4.1-mini", "gpt-4o-mini": "openai/gpt-4o-mini",
             "text-embedding-3-small": "openai/text-embedding-3-small"}
EXTRA_BODY = {"provider": {"order": ["OpenAI"], "allow_fallbacks": False}}
OR_COST_LOG = ROOT / "eval" / "openrouter_cost_log.csv"


def _client():
    load_dotenv(ROOT / ".env")
    key = os.getenv("OPENROUTER_API_KEY")
    legacy = os.getenv("OPENAI_API_KEY") or ""
    if not key and legacy.startswith("sk-or-"):   # an OpenRouter key still stored under the old name
        key = legacy
    if not key:
        raise RuntimeError("OPENROUTER_API_KEY is not set (put it in .env, or in the GitHub secrets).")
    return OpenAI(api_key=key, base_url=BASE_URL)


def _log_or_cost(kind, model, ours, usage):
    """OpenRouter reports its own cost in usage.cost. Keep it next to ours so any difference is visible."""
    theirs = None
    if usage is not None:
        theirs = getattr(usage, "cost", None)
        if theirs is None and getattr(usage, "model_extra", None):
            theirs = usage.model_extra.get("cost")
    if theirs is None:
        return
    with _LOCK:
        new = not OR_COST_LOG.exists()
        with open(OR_COST_LOG, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "kind", "model", "our_cost_usd", "openrouter_cost_usd"])
            w.writerow([datetime.now().isoformat(timespec="seconds"), kind, model, f"{ours:.6f}", f"{float(theirs):.6f}"])


def _cache_path(payload):
    h = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return CACHE_DIR / f"{h}.json"


def chat(model, messages, max_tokens=MAX_OUTPUT_TOKENS, **kwargs):
    """Returns the answer text. Cached, capped and logged."""
    _check_budget(model)
    max_tokens = min(max_tokens, MAX_OUTPUT_TOKENS)
    payload = {"kind": "chat", "model": model, "messages": messages, "max_tokens": max_tokens, **kwargs}
    path = _cache_path(payload)
    if path.exists():
        _log("chat", model, 0, 0, 0.0, True)
        return json.loads(path.read_text())["text"]
    _offline_check(path)
    _check_caps()
    r = _client().chat.completions.create(model=API_MODEL[model], messages=messages, extra_body=EXTRA_BODY,
                                          max_completion_tokens=max_tokens, **kwargs)
    text = r.choices[0].message.content
    pin, pout = PRICES[model]
    cost = (r.usage.prompt_tokens * pin + r.usage.completion_tokens * pout) / 1e6
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"text": text}))
    _log("chat", model, r.usage.prompt_tokens, r.usage.completion_tokens, cost, False)
    _log_or_cost("chat", model, cost, r.usage)
    return text


def chat_stream(model, messages, max_tokens=MAX_OUTPUT_TOKENS, **kwargs):
    """Like chat(), but yields the answer in pieces as OpenAI writes it. Same cache key as chat().
    Cost is logged from OpenAI's usage numbers; if those are missing or the reader stops early, tokens are
    estimated (4 characters per token) so spend is never untracked. If streaming fails before any text,
    it falls back to chat()."""
    _check_budget(model)
    max_tokens = min(max_tokens, MAX_OUTPUT_TOKENS)
    payload = {"kind": "chat", "model": model, "messages": messages, "max_tokens": max_tokens, **kwargs}
    path = _cache_path(payload)
    if path.exists():
        _log("chat", model, 0, 0, 0.0, True)
        yield json.loads(path.read_text())["text"]
        return
    _offline_check(path)
    _check_caps()
    try:
        stream = _client().chat.completions.create(model=API_MODEL[model], messages=messages, extra_body=EXTRA_BODY,
                                                   max_completion_tokens=max_tokens,
                                                   stream=True, stream_options={"include_usage": True}, **kwargs)
    except Exception:
        yield chat(model, messages, max_tokens=max_tokens, **kwargs)
        return
    parts, usage, done = [], None, False
    try:
        for chunk in stream:
            if getattr(chunk, "usage", None):
                usage = chunk.usage
            if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                piece = chunk.choices[0].delta.content
                parts.append(piece)
                yield piece
        done = True
    finally:
        text = "".join(parts)
        if usage:
            tin, tout = usage.prompt_tokens, usage.completion_tokens
        else:  # estimate so the spend counter still moves
            tin, tout = len(json.dumps(messages)) // 4, len(text) // 4 + 1
        pin, pout = PRICES[model]
        _log("chat", model, tin, tout, (tin * pin + tout * pout) / 1e6, False)
        if usage:
            _log_or_cost("chat_stream", model, (tin * pin + tout * pout) / 1e6, usage)
        if done and text:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"text": text}))


def embed(texts, model="text-embedding-3-small"):
    """Returns a list of vectors. Cached per batch, capped by the hard stop, logged."""
    _check_budget(model)
    payload = {"kind": "embed", "model": model, "texts": texts}
    path = _cache_path(payload)
    if path.exists():
        _log("embed", model, 0, 0, 0.0, True)
        return json.loads(path.read_text())["vectors"]
    _offline_check(path)
    _check_caps()
    r = _client().embeddings.create(model=API_MODEL[model], input=texts, extra_body=EXTRA_BODY)
    cost = r.usage.total_tokens * PRICES[model][0] / 1e6
    vectors = [d.embedding for d in r.data]
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"vectors": vectors}))
    _log("embed", model, r.usage.total_tokens, 0, cost, False)
    _log_or_cost("embed", model, cost, r.usage)
    return vectors
