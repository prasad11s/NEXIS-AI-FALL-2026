"""NEXIS graph (decisions 10, 17, 28, 31): three branches run in parallel, then the aggregator.

Each branch is one agent plus the critic check of that agent's own claims, so a fast agent is checked
while a slow one is still working (decision 31, E). Then the aggregator applies the decision 28 rule
(instant, plain code) and an LLM writes a short explanation citing only supported claims.

Claims per agent (the shared contract):
* market: two claims written by a fixed template from the numbers (no LLM).
* news: one template claim on the sentiment signal (decision 31, D: no LLM claims from headlines;
  the headlines are shown as evidence).
* report: up to 3 claims written by the LLM from the retrieved 10-K / 10-Q passages.
Every LLM call goes through src/llm_guard.py (spend counter, cache, hard stop). LangGraph only orchestrates.

Entry points:
* run(as_of, question=None): full answer in one call (notebooks, replay). explain=False skips the explanation.
* stream_run(as_of, question=None): the same, but yields each step as it finishes (the app, decision 31, B2),
  then the explanation in pieces (B).
* prerun(times): fills the cache for the demo moments (A).
Seconds per step go to eval/latency_log_v2.csv (decision 17).
"""
import csv
import json
import queue
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated, Optional, TypedDict

import pandas as pd
from langgraph.graph import END, START, StateGraph

from src import llm_guard
from src.agents import aggregator, critic, market_agent, news_agent, report_agent
from src.contract import AgentOutput, Claim, CriticOutput, Decision, Source

ROOT = Path(__file__).resolve().parent.parent
LATENCY_LOG = ROOT / "eval" / "latency_log_v2.csv"
MODEL = "gpt-4.1-mini"
SOURCE_CHARS = critic.SOURCE_CHARS
ET = "US/Eastern"
AGENTS = ("market", "news", "report")
MOMENT_FILE = ROOT / "data" / "latest_moment.json"   # written by notebook 09 part 3 after each successful refresh


def latest_moment():
    """The latest stored moment as text 'YYYY-MM-DD HH:MM' (Eastern). Read from data/latest_moment.json, which the
    daily job writes. Without that file (a fresh clone, old data) it is 18:30 on the last stored close day,
    read from the prices file."""
    if MOMENT_FILE.exists():
        return json.loads(MOMENT_FILE.read_text())["as_of"]
    last = pd.read_parquet(ROOT / "data" / "processed" / "prices_clean.parquet", columns=["date"])["date"].max()
    return f"{last:%Y-%m-%d} 18:30"


def demo_times(latest=None):
    """The latest moment, the morning of that day, and the evenings of the two sessions before it."""
    latest = latest or latest_moment()
    day = pd.Timestamp(latest[:10])
    prices = pd.read_parquet(ROOT / "data" / "processed" / "prices_clean.parquet", columns=["date"])["date"]
    before = prices[prices < day].sort_values().tail(2)
    return [latest, f"{day:%Y-%m-%d} 09:00"] + [f"{d:%Y-%m-%d} 18:30" for d in before[::-1]]


LATEST = latest_moment()      # read when this file is imported; restart the app or kernel after a data refresh
DEMO_TIMES = demo_times(LATEST)
DEFAULT_REPORT_QUESTIONS = ["What were total net sales?",
                            "What are the main risks to the business?"]
WRITER = """You turn source material into short factual claims for an Apple stock research dashboard.
Use only the sources given. Every claim must cite the ids of the sources it comes from, exactly as written.
At most 3 claims, each under 30 words. Copy numbers, years and quarters exactly as the sources state them.
stance is positive, negative or neutral for Apple's business.
Return JSON: {"claims": [{"text": "...", "source_ids": ["..."], "stance": "..."}]}. If nothing useful, {"claims": []}."""


def merge(a: dict, b: dict) -> dict:
    return {**(a or {}), **(b or {})}


class State(TypedDict, total=False):
    ticker: str
    as_of: str
    question: Optional[str]
    explain: bool
    run_id: str
    t0: float
    outputs: Annotated[dict, merge]    # the three agents write here at the same time
    checks: Annotated[dict, merge]     # one critic result per agent
    timings: Annotated[dict, merge]
    critic: CriticOutput               # the three critic results joined (what the rule and the app read)
    decision: Decision


# ---------- live progress for the app (stream_run) ----------
_QUEUES = {}    # run_id -> queue.Queue; each streamed run has its own, so runs never mix


def _emit(state, *event):
    q = _QUEUES.get(state.get("run_id") or "")
    if q is not None:
        q.put(event)


def _since(state):
    return round(time.perf_counter() - state["t0"], 3) if state.get("t0") else None


# ---------- claims ----------
def _write_claims(prefix, agent, instructions, sources):
    """One LLM call: claims citing the given sources. Bad JSON gives no claims (and an error), never a crash."""
    material = "\n\n".join(f"[{s.source_id}] {s.title}, {s.date}: {s.text}" for s in sources)
    text = llm_guard.chat(MODEL, [{"role": "system", "content": WRITER},
                                  {"role": "user", "content": f"{instructions}\n\nSources:\n{material}"}],
                          temperature=0, response_format={"type": "json_object"})
    raw = json.loads(text).get("claims", [])[:3]
    valid = {s.source_id for s in sources}

    def fix(sid):  # the LLM sometimes drops the "report:" part of an id; content is still checked by the critic
        sid = str(sid).strip().strip("[]")
        return sid if sid in valid else f"{agent}:{sid}" if f"{agent}:{sid}" in valid else sid

    return [Claim(claim_id=f"{prefix}{i}", agent=agent, text=c["text"],
                  source_ids=[fix(s) for s in c.get("source_ids") or []] or ["none"],
                  stance=c.get("stance", "neutral") if c.get("stance") in ("positive", "negative", "neutral") else "neutral")
            for i, c in enumerate(raw, start=1)]


def _branch(name, build):
    """One branch: build the agent's output, then the critic checks that agent's claims.
    Any exception becomes an AgentOutput with an error (the rule then HOLDs)."""
    def node(state):
        t = time.perf_counter()
        try:
            out = build(state)
        except Exception as e:
            out = AgentOutput(agent=name, ticker=state["ticker"], as_of=state["as_of"], error=f"{type(e).__name__}: {e}")
        out.seconds = round(time.perf_counter() - t, 3)
        _emit(state, "agent", name, out, _since(state))
        t = time.perf_counter()
        try:
            check = critic.check([out])
        except Exception as e:
            check = CriticOutput(error=f"{type(e).__name__}: {e}")
        check_s = round(time.perf_counter() - t, 3)
        _emit(state, "checked", name, check, _since(state))
        return {"outputs": {name: out}, "checks": {name: check},
                "timings": {name: out.seconds, f"{name}_check": check_s}}
    return node


def build_market(state):
    m = market_agent.market_signal(state["as_of"], state["ticker"])
    d, r = m["direction"], m["range"]
    src = Source(source_id="market:signal", agent="market", title="Market model output", date=m["close_date"],
                 text=(f"Close on {m['close_date']}: {m['close']} dollars. Prediction for {m['predicts_for']}. "
                       f"Chance the close goes up: {d['prob_up']:.1%} ({d['model']}, trained through {d['trained_through']}). "
                       f"{d['note']} Expected high to low range: {r['expected_pct']} percent of the close, "
                       f"{r['expected_dollars']} dollars, band {r['band_low']} to {r['band_high']}. "
                       f"This expected range is above {r['share_of_past_year_below']:.0%} of the past year's; "
                       f"high risk day: {'yes' if r['high_risk'] else 'no'}."))
    lean = "slightly up" if d["prob_up"] > 0.5 else "slightly down" if d["prob_up"] < 0.5 else "even"
    claims = [
        Claim(claim_id="M1", agent="market", source_ids=["market:signal"],
              text=f"The direction model gives a {d['prob_up']:.1%} chance that Apple closes higher on {m['predicts_for']} "
                   f"(leaning {lean}), a model with no proven edge."),
        Claim(claim_id="M2", agent="market", source_ids=["market:signal"],
              text=f"The expected high to low range is {r['expected_pct']} percent (about {r['expected_dollars']} dollars); "
                   f"{'a high risk day' if r['high_risk'] else 'a normal risk day'}."),
    ]
    return AgentOutput(agent="market", ticker=state["ticker"], as_of=state["as_of"], claims=claims, sources=[src], data=m)


def build_news(state):
    n = news_agent.news_evidence(state["as_of"], state["ticker"])
    w = n["signal"]["window"]
    upto = n.get("latest_article") or n["as_of"][:16]   # newest article time, so a later question with no new news reuses the cache
    sig_text = (f"About Apple articles in the last 3 trading days (newest 30) up to {upto} ET: {w['n']} articles, "
                f"mean sentiment {w['mean_sentiment']} on a -1 to +1 scale, {w['positive']} positive, "
                f"{w['neutral']} neutral, {w['negative']} negative.")
    sources = [Source(source_id="news:signal", agent="news", title="News sentiment summary", date=upto,
                      text=sig_text)]
    for i, a in enumerate(n["articles"][:12], start=1):   # evidence shown in the app, not turned into claims
        sources.append(Source(source_id=f"news:{i}", agent="news", title=a["source"], date=a["published_et"],
                              text=a["headline"], url=a.get("url")))
    if w["n"] == 0:
        return AgentOutput(agent="news", ticker=state["ticker"], as_of=state["as_of"], sources=sources, data=n)
    z = aggregator.NEUTRAL
    lean = "positive" if w["mean_sentiment"] > z else "negative" if w["mean_sentiment"] < -z else "neutral"
    claims = [Claim(claim_id="N1", agent="news", source_ids=["news:signal"], stance=lean,
                    text=f"Recent Apple news is {lean} on balance: mean sentiment {w['mean_sentiment']} across {w['n']} articles "
                         f"(between -{z} and +{z} counts as neutral).")]
    return AgentOutput(agent="news", ticker=state["ticker"], as_of=state["as_of"], claims=claims, sources=sources, data=n)


def _report_date(as_of):
    ts = pd.Timestamp(as_of)
    return (ts.tz_convert(ET) if ts.tzinfo else ts).tz_localize(None)  # report_agent compares naive dates


def build_report(state):
    as_of = _report_date(state["as_of"])
    if state.get("question"):
        searches = [report_agent.search(state["question"], as_of=as_of, k=4)]
    else:
        part = report_agent.load()["part"]
        filed = part[part["filing_date"] <= as_of]
        latest_fy = int(filed["fiscal_year"].max())
        searches = [report_agent.search(q, as_of=as_of, filters={"fiscal_year": latest_fy}, k=3)
                    for q in DEFAULT_REPORT_QUESTIONS]
    sources, seen = [], set()
    for s in searches:
        for p in s["passages"]:
            if p["chunk_id"] in seen:
                continue
            seen.add(p["chunk_id"])
            label = f"{p['form']} FY{p['fiscal_year']}" + (f" Q{p['quarter']}" if p["quarter"] else "") + f", {p['section']}"
            sources.append(Source(source_id=f"report:{p['chunk_id']}", agent="report", title=label,
                                  date=p["filing_date"], text=p["text"][:SOURCE_CHARS], url=p.get("url")))
    task = state.get("question") or "State Apple's latest total net sales and its main business risks."
    claims = _write_claims("R", "report", task, sources) if sources else []
    data = {"searches": [{k: s[k] for k in ("question", "route", "filters")} for s in searches]}
    return AgentOutput(agent="report", ticker=state["ticker"], as_of=state["as_of"], claims=claims, sources=sources,
                       data=data)


def join_checks(checks: dict) -> CriticOutput:
    """The three critic results as one, in the order market, news, report."""
    verdicts = [v for a in AGENTS if a in checks for v in checks[a].verdicts]
    errors = [f"{a}: {checks[a].error}" for a in AGENTS if a in checks and checks[a].error]
    return CriticOutput(verdicts=verdicts, all_supported=bool(verdicts) and all(v.supported for v in verdicts),
                        error="; ".join(errors) or None)


def aggregator_node(state):
    crit = join_checks(state["checks"])
    dec = aggregator.decide(state["ticker"], state["as_of"], state["outputs"], crit, with_explanation=False)
    decision_at = _since(state)
    _emit(state, "decision", dec, crit, decision_at)
    timings = {"decision_at": decision_at}
    if state.get("explain", True):
        t = time.perf_counter()
        dec.explanation, dec.cited_claims = aggregator.explain(dec.action, dec.reasons,
                                                               list(state["outputs"].values()), crit)
        timings["explanation"] = round(time.perf_counter() - t, 3)
    return {"critic": crit, "decision": dec, "timings": timings}


def build_graph():
    g = StateGraph(State)
    g.add_node("market", _branch("market", build_market))
    g.add_node("news", _branch("news", build_news))
    g.add_node("report", _branch("report", build_report))
    g.add_node("aggregator", aggregator_node)
    for name in AGENTS:
        g.add_edge(START, name)                  # fan out: the three branches start together
    g.add_edge(list(AGENTS), "aggregator")       # join: the aggregator waits for all three
    g.add_edge("aggregator", END)
    return g.compile()


GRAPH = None


def _graph():
    global GRAPH
    GRAPH = GRAPH or build_graph()
    return GRAPH


def warm_up(as_of="2026-12-04 18:30"):
    """Load data, indexes and models once and train the market model for as_of's month
    (the app calls this at start so the first question is fast). No LLM call."""
    market_agent.load(), news_agent.load(), report_agent.load()
    market_agent.market_signal(as_of)


LOG_COLS = ["time", "how", "as_of", "question", "market", "market_check", "news", "news_check", "report",
            "report_check", "decision_at", "explanation", "total", "action", "cost_usd"]


def _log_latency(state, how, cost):
    LATENCY_LOG.parent.mkdir(parents=True, exist_ok=True)
    new = not LATENCY_LOG.exists()
    t = state["timings"]
    with open(LATENCY_LOG, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(LOG_COLS)
        w.writerow([datetime.now().isoformat(timespec="seconds"), how, state["as_of"], state.get("question") or "",
                    *[t.get(k) for k in LOG_COLS[4:13]], state["decision"].action, f"{cost:.6f}"])


def _start(as_of, question, ticker, explain, run_id=None):
    return {"ticker": ticker, "as_of": str(as_of), "question": question or None, "explain": explain,
            "run_id": run_id or "", "t0": time.perf_counter(), "outputs": {}, "checks": {}, "timings": {}}


def run(as_of, question=None, ticker="AAPL", log=True, explain=True):
    """Full NEXIS answer for a decision at as_of (a date and time, Eastern if no zone). Returns the final state.
    explain=False skips the LLM explanation (the decision is the same; used in replays)."""
    before = llm_guard.total_spend()
    start = _start(as_of, question, ticker, explain)
    state = _graph().invoke(start)
    total = round(time.perf_counter() - start["t0"], 3)
    state["timings"]["total"] = total
    state["decision"].timings = state["timings"]
    if log:
        _log_latency(state, "run" if explain else "run_no_explanation", llm_guard.total_spend() - before)
    return state


def stream_run(as_of, question=None, ticker="AAPL", log=True):
    """For the app: yields events as each step finishes.
      ("agent", name, AgentOutput, seconds_since_start)      an agent wrote its claims
      ("checked", name, CriticOutput, seconds_since_start)   the critic checked that agent's claims
      ("decision", Decision, CriticOutput, seconds)          the rule decided (explanation still empty)
      ("text", piece)                                        the explanation, piece by piece
      ("done", state)                                        final state, same shape as run()"""
    before = llm_guard.total_spend()
    run_id = uuid.uuid4().hex
    q = queue.Queue()
    start = _start(as_of, question, ticker, explain=False, run_id=run_id)
    result = {}

    def work():
        try:
            result["state"] = _graph().invoke(start)
        except Exception as e:  # reported to the app, never swallowed
            result["error"] = e
        q.put(("_finished",))

    _QUEUES[run_id] = q
    try:
        threading.Thread(target=work, daemon=True).start()
        while True:
            event = q.get()
            if event[0] == "_finished":
                break
            yield event
    finally:
        _QUEUES.pop(run_id, None)
    if "error" in result:
        raise result["error"]
    state = result["state"]
    dec, crit = state["decision"], state["critic"]

    t = time.perf_counter()
    pieces = []
    try:
        for piece in aggregator.explain_stream(dec.action, dec.reasons, list(state["outputs"].values()), crit):
            pieces.append(piece)
            yield ("text", piece)
        text = "".join(pieces)
    except Exception as e:
        text = aggregator.fallback_text(dec.action, dec.reasons, e)
        yield ("text", "\n\n" + text if pieces else text)
    dec.explanation, dec.cited_claims = aggregator.finish_explanation(text, aggregator.explain_ok(crit))
    state["timings"]["explanation"] = round(time.perf_counter() - t, 3)
    state["timings"]["total"] = round(time.perf_counter() - start["t0"], 3)
    dec.timings = state["timings"]
    if log:
        _log_latency(state, "app", llm_guard.total_spend() - before)
    yield ("done", state)


def prerun(times=None, question=None):
    """Fill the cache for the demo moments, so they answer in well under a second at the poster (A)."""
    out = []
    for t in times or DEMO_TIMES:
        s = run(t, question)
        out.append((t, s["decision"].action, s["timings"]["total"]))
    return out
