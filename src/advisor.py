"""Advisor (decisions 38, 41, 42): reads the same evidence against the visitor's own situation.

Three parts, all fixed code (the LLM writes none of this text):
1. position(): latest price, gain or loss since the price paid, compared with a safe bond and the market average
   over the same time (decision 38), and the distance from the past year's high.
2. bigger_picture(): three checks with no LLM: sales and profit vs the year before (10-K, fundamentals.parquet,
   only filings filed by as_of) and the 30 day news mood (about the company articles, beyond +-0.05).
   lean(): positive if at least 2 of 3 point up and none down, negative is the mirror, otherwise mixed.
   Short horizon: the lean is the next day signal instead (BUY positive, SELL negative, HOLD mixed).
3. fits(): the rule table of decision 41, written before any test and never tuned afterwards.
   A. Own rules first (owners): loss at or past the limit, then gain at or past the target. First match wins.
   B. Goal x evidence lean.
4. return_range(): what history shows, not a forecast. Every start day since the data begins, the price change over
   the next 21 trading days (short horizon) or 252 (long horizon): worst, middle, best, share of periods up.
   Windows overlap, so they are not independent; price only, dividends not included.
5. snapshot() (decision 44): for visitors thinking of buying (and owners on a days or weeks horizon): recent moves,
   news mood over 3 and 30 days, tomorrow's expected range from the tested range model (decision 20) and a watch
   price at its lower end (a limit order idea, not a prediction). Direction is never claimed (no edge).
Honest note: the bigger picture describes recent facts; it is not a tested prediction.
"""
from pathlib import Path

import pandas as pd

from src.agents import market_agent, news_agent

ROOT = Path(__file__).resolve().parent.parent
FUNDAMENTALS = ROOT / "data" / "processed" / "fundamentals.parquet"
ET = "US/Eastern"
NEWS_DAYS, NEUTRAL, TOP_HEADLINES = 30, 0.05, 5

# Decision 38: stored with date and source so offline mode works. Update by hand when rates move.
BENCHMARKS = {"safe_bond": 0.04, "market_avg": 0.10, "as_of": "2026-12-07",
              "source": "safe bond: Fed funds target 3.75 to 4 percent (Oct 28, 2026 FOMC) and 1 year Treasury about 4 percent; "
                        "market: S&P 500 about 10.6 percent a year with dividends, 1957 to 2025 (Damodaran data)"}
DEFAULT_TARGET, DEFAULT_LIMIT = 20.0, 10.0      # percent, decision 41 and 37

GOALS_OWN = ["Add more", "Keep", "Book some profit", "Cut my loss", "Sell everything"]
GOALS_NEW = ["Start investing", "Just looking"]
HONEST = ("Not financial advice. NEXIS applies your own rules to checked evidence. The bigger picture describes "
          "recent facts; it is not a tested prediction, and in our tests the next day model was about a coin flip.")
FIRST_TIME = ("First time? Buying in small amounts over time, and not putting money you need soon into one stock, "
              "lowers your risk.")

# B. goal x lean (decision 41). Keys: goal, then lean.
TABLE = {
    "Add more": {"positive": "Adding fits your goal.", "mixed": "Adding a small amount fits your goal.",
                 "negative": "Waiting fits better than adding now."},
    "Keep": {"positive": "Keeping fits your goal.", "mixed": "Keeping fits your goal.",
             "negative": "Keeping fits your goal; watch your loss limit."},
    "Book some profit": {"positive": "Your gain is below your target, so waiting fits your rule.",
                         "mixed": "Your gain is below your target, so waiting fits your rule.",
                         "negative": "Selling part fits your goal."},
    "Cut my loss": {"positive": "Your loss is within your limit and the evidence is positive, so holding on is reasonable.",
                    "mixed": "Your loss is within your limit, so your rule doesn't say sell yet.",
                    "negative": "Selling fits your goal."},
    "Sell everything": {"positive": "Selling fits your goal. The evidence leans positive, so selling part is also an option.",
                        "mixed": "Selling fits your goal.", "negative": "Selling fits your goal."},
    "Start investing": {"positive": "Buying a small first amount fits your goal.",
                        "mixed": "Starting small and spreading your buys over time fits your goal.",
                        "negative": "Waiting fits better than buying now."},
    "Just looking": {"positive": "Nothing to do: here is the evidence.", "mixed": "Nothing to do: here is the evidence.",
                     "negative": "Nothing to do: here is the evidence."},
}


def _as_ts(as_of):
    ts = pd.Timestamp(as_of)
    return ts.tz_localize(ET) if ts.tzinfo is None else ts.tz_convert(ET)


def closes(ticker="AAPL", as_of=None):
    """Daily closes known at as_of (a close counts from 4 pm Eastern)."""
    d = market_agent.load()[ticker][["date", "close"]].dropna()
    if as_of is not None:
        d = d[(d["date"] + pd.Timedelta(hours=16)).dt.tz_localize(ET) <= _as_ts(as_of)]
    return d.reset_index(drop=True)


def _grow(rate, years):
    return (1 + rate) ** years - 1


def position(ticker, paid, since, as_of=None):
    """The visitor's position. paid in dollars, since a date. Numbers only; the app writes the words."""
    d = closes(ticker, as_of)
    last = d.iloc[-1]
    price, day = float(last["close"]), last["date"]
    year = d[d["date"] > day - pd.DateOffset(years=1)]
    high_row = year.loc[year["close"].idxmax()]
    years = max((day - pd.Timestamp(since)).days, 0) / 365.25
    gain = price / paid - 1
    return {"price": round(price, 2), "date": day.date().isoformat(), "paid": paid,
            "since": pd.Timestamp(since).date().isoformat(), "years": round(years, 2),
            "gain_pct": round(gain * 100, 1),
            "per_year_pct": round(((1 + gain) ** (1 / years) - 1) * 100, 1) if years >= 1 else None,
            "bond_same_time_pct": round(_grow(BENCHMARKS["safe_bond"], years) * 100, 1),
            "market_same_time_pct": round(_grow(BENCHMARKS["market_avg"], years) * 100, 1),
            "year_high": round(float(high_row["close"]), 2), "year_high_date": high_row["date"].date().isoformat(),
            "below_high_pct": round((1 - price / float(high_row["close"])) * 100, 1)}


def _sign(x, zero=0.0):
    return "up" if x > zero else "down" if x < -zero else "flat"


def news_window(ticker, ts, days):
    """About the company articles published in the `days` calendar days up to ts."""
    df = news_agent.load()["df"]
    return df[(df["ticker"] == ticker) & (df["published_at"] <= ts) & (df["published_at"] > ts - pd.Timedelta(days=days))]


def snapshot(ticker, as_of, market=None, news=None):
    """Numbers for Today's snapshot. market and news are the agents' data dicts from the signal run (may be None)."""
    d = closes(ticker, as_of)
    last = float(d["close"].iloc[-1])
    year = d[d["date"] > d["date"].iloc[-1] - pd.DateOffset(years=1)]

    def change(n):
        return round((last / float(d["close"].iloc[-1 - n]) - 1) * 100, 1) if len(d) > n else None

    out = {"close": round(last, 2), "date": d["date"].iloc[-1].date().isoformat(),
           "chg_5d_pct": change(5), "chg_1m_pct": change(21),
           "below_high_pct": round((1 - last / float(year["close"].max())) * 100, 1)}
    w30 = news_window(ticker, _as_ts(as_of), NEWS_DAYS)
    out["news_30d"] = {"mean": round(float(w30["sentiment"].mean()), 3), "n": int(len(w30))} if len(w30) else None
    w3 = (news or {}).get("signal", {}).get("window", {})
    out["news_3d"] = {"mean": w3.get("mean_sentiment"), "n": w3.get("n", 0)} if w3.get("n") else None
    if market:
        r = market["range"]
        out["range"] = {"day": market["predicts_for"], "low": r["band_low"], "high": r["band_high"],
                        "pct": r["expected_pct"], "high_risk": r["high_risk"]}
    else:
        out["range"] = None
    return out


def bigger_picture(ticker="AAPL", as_of=None):
    """Three fixed checks. Each: label, direction (up, down, flat or None), and the numbers behind it."""
    ts = _as_ts(as_of or pd.Timestamp.now(tz=ET))
    checks = []
    f = pd.read_parquet(FUNDAMENTALS)
    f = f[(f["ticker"] == ticker) & (pd.to_datetime(f["filed"]) <= ts.tz_localize(None))].sort_values("fiscal_year")
    for col, name in (("revenue", "Sales"), ("net_income", "Profit")):
        rows = f.dropna(subset=[col]).tail(2)
        if len(rows) < 2:
            checks.append({"name": name, "direction": None, "text": "not available"})
            continue
        prev, cur = (float(v) for v in rows[col])
        chg = (cur / prev - 1) * 100
        r = rows.iloc[-1]
        checks.append({"name": name, "direction": _sign(chg), "change_pct": round(chg, 1),
                       "latest": cur, "previous": prev, "fiscal_year": int(r["fiscal_year"]),
                       "filed": str(r["filed"])[:10], "form": "10-K"})
    win = news_window(ticker, ts, NEWS_DAYS)
    if win.empty:
        checks.append({"name": "News mood", "direction": None, "text": "no articles in the last 30 days"})
        top = []
    else:
        mean = float(win["sentiment"].mean())
        checks.append({"name": "News mood", "direction": _sign(mean, NEUTRAL), "mean": round(mean, 3), "n": int(len(win)),
                       "from": win["published_at"].min().tz_convert(ET).date().isoformat(),
                       "to": win["published_at"].max().tz_convert(ET).date().isoformat()})
        strong = (win.assign(strength=win["sentiment"].abs())                 # strongest first, newest on ties
                  .sort_values(["strength", "published_at"], ascending=[False, False]).head(TOP_HEADLINES))
        top = [{"headline": a["headline"], "source": a["source"], "url": a.get("url"), "label": a["label"],
                "published_et": a["published_at"].tz_convert(ET).strftime("%Y-%m-%d")} for _, a in strong.iterrows()]
    return {"checks": checks, "lean": lean(checks), "headlines": top}


def return_range(ticker="AAPL", as_of=None, days=252):
    """Price change over `days` trading days from every start day in the stored history (descriptive only)."""
    d = closes(ticker, as_of)
    r = (d["close"].shift(-days) / d["close"] - 1).dropna()
    if r.empty:
        return None
    return {"days": days, "n": int(len(r)), "since": int(d["date"].iloc[0].year),
            "worst_pct": round(float(r.min()) * 100, 1), "median_pct": round(float(r.median()) * 100, 1),
            "best_pct": round(float(r.max()) * 100, 1), "share_up_pct": round(float((r > 0).mean()) * 100)}


def lean(checks):
    """Positive: at least 2 of 3 up and none down. Negative: the mirror. Otherwise mixed."""
    ups = sum(c["direction"] == "up" for c in checks)
    downs = sum(c["direction"] == "down" for c in checks)
    if ups >= 2 and downs == 0:
        return "positive"
    if downs >= 2 and ups == 0:
        return "negative"
    return "mixed"


def signal_lean(action):
    return {"BUY": "positive", "SELL": "negative"}.get(action, "mixed")


def fits(goal, lean_, owns, gain_pct=None, target=DEFAULT_TARGET, limit=DEFAULT_LIMIT, first_time=False):
    """Decision 41. Returns (rule_id, text) pairs; the first is the main line."""
    out = []
    if owns and gain_pct is not None:
        if gain_pct <= -limit:
            out.append(("A1", f"Your own loss rule is reached (down {abs(gain_pct):.1f}%, limit {limit:g}%): "
                              "selling fits your rule."))
        elif gain_pct >= target:
            out.append(("A2", f"Your own profit target is reached (up {gain_pct:.1f}%, target {target:g}%): "
                              "taking some profit fits your rule."))
    if not out:
        if goal == "Book some profit" and gain_pct is not None and gain_pct < 0:
            out.append(("B-edge", "You are at a loss, so there is no profit to book."))
        elif goal == "Cut my loss" and gain_pct is not None and gain_pct >= 0:
            out.append(("B-edge", f"You are up {gain_pct:.1f}%, so there is no loss to cut."))
        else:
            out.append((f"B-{goal}-{lean_}", TABLE[goal][lean_]))
    if first_time:
        out.append(("F", FIRST_TIME))
    return out
