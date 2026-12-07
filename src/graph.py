"""NEXIS graph (decisions 10, 17, 28): market, news and report agents run in parallel, then the critic,
then the aggregator. One call: run(as_of, question=None) returns the final state with the Decision.

Each agent node turns its agent's raw output into claims with cited sources (the shared contract):
* market: two claims written by a fixed template from the numbers (no LLM).
* news: one template claim on the sentiment signal, plus up to 3 claims written by the LLM from the headlines.
* report: up to 3 claims written by the LLM from the retrieved 10-K / 10-Q passages.
Every LLM call goes through src/llm_guard.py (spend counter, cache, hard stop). LangGraph only orchestrates.
Time per step is stored in the state and appended to eval/latency_log.csv (decision 17).
"""
import csv
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Annotated, Optional, TypedDict

import pandas as pd
from langgraph.graph import END, START, StateGraph

from src import llm_guard
from src.agents import aggregator, critic, market_agent, news_agent, report_agent
from src.contract import AgentOutput, Claim, CriticOutput, Decision, Source

ROOT = Path(__file__).resolve().parent.parent
LATENCY_LOG = ROOT / "eval" / "latency_log.csv"
MODEL = "gpt-4.1-mini"
SOURCE_CHARS = critic.SOURCE_CHARS
ET = "US/Eastern"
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
    outputs: Annotated[dict, merge]    # the three agents write here at the same time
    timings: Annotated[dict, merge]
    critic: CriticOutput
    decision: Decision


def _write_claims(prefix, agent, instructions, sources):
    """One LLM call: claims citing the given sources. Bad JSON gives no claims (and an error), never a crash."""
    material = "\n\n".join(f"[{s.source_id}] {s.title}, {s.date}: {s.text}" for s in sources)
    text = llm_guard.chat(MODEL, [{"role": "system", "content": WRITER},
                                  {"role": "user", "content": f"{instructions}\n\nSources:\n{material}"}],
                          temperature=0, response_format={"type": "json_object"})
    raw = json.loads(text).get("claims", [])[:3]
    valid = {s.source_id for s in sources}

    def fix(sid):  # the LLM sometimes drops the "report:" or "news:" part of an id; content is still checked by the critic
        sid = str(sid).strip().strip("[]")
        return sid if sid in valid else f"{agent}:{sid}" if f"{agent}:{sid}" in valid else sid

    return [Claim(claim_id=f"{prefix}{i}", agent=agent, text=c["text"],
                  source_ids=[fix(s) for s in c.get("source_ids") or []] or ["none"],
                  stance=c.get("stance", "neutral") if c.get("stance") in ("positive", "negative", "neutral") else "neutral")
            for i, c in enumerate(raw, start=1)]


def _node(name, build):
    """Wraps an agent: times it and turns any exception into an AgentOutput with an error (the rule then HOLDs)."""
    def node(state):
        t = time.perf_counter()
        try:
            out = build(state)
        except Exception as e:
            out = AgentOutput(agent=name, ticker=state["ticker"], as_of=state["as_of"], error=f"{type(e).__name__}: {e}")
        out.seconds = round(time.perf_counter() - t, 3)
        return {"outputs": {name: out}, "timings": {name: out.seconds}}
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
    sig_text = (f"About Apple articles in the last 3 trading days (newest 30) up to {n['as_of']}: {w['n']} articles, "
                f"mean sentiment {w['mean_sentiment']} on a -1 to +1 scale, {w['positive']} positive, "
                f"{w['neutral']} neutral, {w['negative']} negative.")
    sources = [Source(source_id="news:signal", agent="news", title="News sentiment summary", date=n["as_of"][:16],
                      text=sig_text)]
    for i, a in enumerate(n["articles"][:12], start=1):
        sources.append(Source(source_id=f"news:{i}", agent="news", title=a["source"], date=a["published_et"],
                              text=a["headline"], url=a.get("url")))
    if w["n"] == 0:
        return AgentOutput(agent="news", ticker=state["ticker"], as_of=state["as_of"], sources=sources, data=n)
    z = aggregator.NEUTRAL
    lean = "positive" if w["mean_sentiment"] > z else "negative" if w["mean_sentiment"] < -z else "neutral"
    claims = [Claim(claim_id="N1", agent="news", source_ids=["news:signal"], stance=lean,
                    text=f"Recent Apple news is {lean} on balance: mean sentiment {w['mean_sentiment']} across {w['n']} articles "
                         f"(between -{z} and +{z} counts as neutral).")]
    claims += _write_claims("N", "news", "Summarize what these recent headlines say about Apple's business.",
                            sources[1:])
    for i, c in enumerate(claims[1:], start=2):
        c.claim_id = f"N{i}"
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
                                  date=p["filing_date"], text=p["text"][:SOURCE_CHARS]))
    task = state.get("question") or "State Apple's latest total net sales and its main business risks."
    claims = _write_claims("R", "report", task, sources) if sources else []
    data = {"searches": [{k: s[k] for k in ("question", "route", "filters")} for s in searches]}
    return AgentOutput(agent="report", ticker=state["ticker"], as_of=state["as_of"], claims=claims, sources=sources,
                       data=data)


def critic_node(state):
    t = time.perf_counter()
    out = critic.check([state["outputs"][k] for k in ("market", "news", "report")])
    return {"critic": out, "timings": {"critic": round(time.perf_counter() - t, 3)}}


def aggregator_node(state):
    t = time.perf_counter()
    dec = aggregator.decide(state["ticker"], state["as_of"], state["outputs"], state["critic"])
    return {"decision": dec, "timings": {"aggregator": round(time.perf_counter() - t, 3)}}


def build_graph():
    g = StateGraph(State)
    g.add_node("market", _node("market", build_market))
    g.add_node("news", _node("news", build_news))
    g.add_node("report", _node("report", build_report))
    g.add_node("critic", critic_node)
    g.add_node("aggregator", aggregator_node)
    for name in ("market", "news", "report"):
        g.add_edge(START, name)                          # fan out: the three start together
    g.add_edge(["market", "news", "report"], "critic")   # join: critic waits for all three
    g.add_edge("critic", "aggregator")
    g.add_edge("aggregator", END)
    return g.compile()


GRAPH = None


def warm_up():
    """Load data, indexes and models once (the app calls this at start so the first question is fast)."""
    market_agent.load(), news_agent.load(), report_agent.load()


def _log_latency(state, total):
    LATENCY_LOG.parent.mkdir(parents=True, exist_ok=True)
    cols = ["time", "as_of", "question", "market", "news", "report", "critic", "aggregator", "total", "action"]
    new = not LATENCY_LOG.exists()
    t = state["timings"]
    with open(LATENCY_LOG, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(cols)
        w.writerow([datetime.now().isoformat(timespec="seconds"), state["as_of"], state.get("question") or "",
                    *[t.get(k) for k in cols[3:8]], total, state["decision"].action])


def run(as_of, question=None, ticker="AAPL", log=True):
    """Full NEXIS answer for a decision at as_of (a date and time, Eastern if no zone). Returns the final state."""
    global GRAPH
    GRAPH = GRAPH or build_graph()
    t = time.perf_counter()
    state = GRAPH.invoke({"ticker": ticker, "as_of": str(as_of), "question": question, "outputs": {}, "timings": {}})
    total = round(time.perf_counter() - t, 3)
    state["timings"]["total"] = total
    state["decision"].timings = state["timings"]
    if log:
        _log_latency(state, total)
    return state
