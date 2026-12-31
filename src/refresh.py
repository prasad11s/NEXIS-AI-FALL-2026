"""Daily refresh (notebook 09, part 3): answer for the current moment, so a cloud visitor sees today's signal.

The cloud app can only show stored answers, so after the prices and news are updated this fills the answer cache
for the current moment (the signal with its explanation, the two advisor questions, the three suggested report
questions) and writes data/latest_moment.json. The app reads that file and uses that moment instead of the clock.
  morning run (before 4 pm on a trading day): signal for today, last close plus overnight news
  evening run (after the close):              signal for the next trading day
If today's close is not stored yet, the market agent uses the previous stored close and this module logs it.
"""
import csv
import json
import re
import time
from pathlib import Path

import pandas as pd

from src import graph, llm_guard
from src.agents import market_agent, news_agent, report_agent
from src.questions import BIG_QUESTIONS, EXAMPLES

ROOT = Path(__file__).resolve().parent.parent
ET = "US/Eastern"
LOG = ROOT / "data" / "update_log.csv"
LOG_COLS = ["time_et", "as_of", "mode", "price_days_added", "last_close", "rescale", "articles_added",
            "articles_scored", "spend_usd", "action", "seconds", "notes"]


def scrub(text):
    """Never let a key fragment (OpenAI masks keys in its error messages) reach a log."""
    return re.sub(r"sk-[\w\-\*]+", "sk-***", str(text))


def reload_data():
    """Forget the tables the agents loaded earlier in this process (after prices or news changed)."""
    market_agent._store.clear()
    market_agent.models_for_month.cache_clear()
    news_agent._store.clear()


def refresh(now=None, ticker="AAPL", write=True):
    now = pd.Timestamp.now(tz=ET) if now is None else now.tz_convert(ET)
    as_of = now.strftime("%Y-%m-%d %H:%M")
    reload_data()
    t0, before = time.perf_counter(), llm_guard.total_spend()
    out = {"as_of": as_of, "notes": [], "answers": {}}
    state = graph.run(as_of, None, ticker, True, True)           # signal and explanation (decision rule, critic)
    dec, outs = state["decision"], state["outputs"]
    out["action"] = dec.action
    for name, o in outs.items():
        if o is not None and o.error:
            out["notes"].append(scrub(f"{name} agent error: {o.error}")[:150])
    if state["critic"].error:
        out["notes"].append(scrub(f"critic could not run: {state['critic'].error}")[:150])
    m = outs["market"].data if outs.get("market") is not None and not outs["market"].error else None
    if m is None:
        out["notes"].append("market agent failed")
    for q in BIG_QUESTIONS + EXAMPLES:                           # report answers the app can show
        res = report_agent.answer(q, as_of=pd.Timestamp(as_of), ticker=ticker)
        out["answers"][q] = "ok" if res.get("sentences") or res.get("note") else scrub(res.get("error") or "empty")
        if res.get("error") and not res.get("sentences"):
            out["notes"].append(scrub(f"report answer failed: {q[:40]} ({res['error'][:60]})"))
    news = news_agent.load()["df"]
    seen = news[news["published_at"] <= pd.Timestamp(as_of, tz=ET)]
    out.update({
        "mode": news_agent.mode_for(as_of),
        "close_date": m["close_date"] if m else None,
        "predicts_for": m["predicts_for"] if m else None,
        "news_through": seen["published_at"].max().tz_convert(ET).strftime("%Y-%m-%d %H:%M") if len(seen) else None,
        "spend_usd": round(llm_guard.total_spend() - before, 5),
        "seconds": round(time.perf_counter() - t0, 1),
        "prepared_at": pd.Timestamp.now(tz=ET).isoformat(timespec="seconds"),
    })
    failed = [q for q, v in out["answers"].items() if v not in ("ok",)]
    out["ok"] = bool(m) and not failed and not state["critic"].error and not any(
        o is not None and o.error for o in outs.values())
    if write and out["ok"]:
        graph.MOMENT_FILE.write_text(json.dumps({k: out[k] for k in
                                                 ("as_of", "mode", "close_date", "predicts_for", "news_through",
                                                  "action", "prepared_at")}, indent=1))
    return out


def write_log(run):
    """One row per job run in data/update_log.csv."""
    LOG.parent.mkdir(parents=True, exist_ok=True)
    new = not LOG.exists()
    with open(LOG, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(LOG_COLS)
        w.writerow([run.get(c, "") for c in LOG_COLS])
