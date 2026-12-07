"""News agent, evidence part (decisions 8, 25, 27): recent Apple news with LLM sentiment, as of a moment in time.

Reads data/processed/news_scored.parquet (made in notebook 06): every article with about_apple, sentiment
(-1 to 1, from gpt-4.1-mini) and label. No LLM call here; scores were computed ahead of time (decision 17).

Rules:
* No look ahead: only articles published at or before as_of.
* Only articles about Apple (about_apple True), from the last 3 trading days, newest 30 at most (decision 8).
* Mode from the time of the question (decision 25): before 4 pm ET on a trading day is "morning"
  (midday questions are treated as morning); after the close or on a non trading day is "evening".
  Both modes report the news since the previous close separately: in the morning that is the overnight news
  (plus any news since the open), in the evening it is the after hours news.
* After close news belongs to the next trading day but is included as soon as it is published.
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SCORED = ROOT / "data" / "processed" / "news_scored.parquet"
ET = "US/Eastern"
DAYS, MAX_ARTICLES = 3, 30
_store = {}


def load():
    if not _store:
        df = pd.read_parquet(SCORED)
        df["published_at"] = pd.to_datetime(df["published_at"], utc=True)
        df["trading_date"] = pd.to_datetime(df["trading_date"]).dt.normalize()
        _store["df"] = df[df["about_apple"]].sort_values("published_at")
        _store["sessions"] = pd.DatetimeIndex(sorted(df["trading_date"].unique()))
    return _store


def _as_ts(as_of):
    ts = pd.Timestamp(as_of)
    return ts.tz_localize(ET) if ts.tzinfo is None else ts.tz_convert(ET)  # a time without a zone means Eastern


def mode_for(as_of):
    ts = _as_ts(as_of)
    trading_day = ts.normalize().tz_localize(None) in load()["sessions"]
    return "morning" if trading_day and ts.hour < 16 else "evening"


def _summary(part):
    if part.empty:
        return {"n": 0, "mean_sentiment": None, "positive": 0, "neutral": 0, "negative": 0}
    counts = part["label"].value_counts()
    return {"n": int(len(part)), "mean_sentiment": round(float(part["sentiment"].mean()), 3),
            **{k: int(counts.get(k, 0)) for k in ("positive", "neutral", "negative")}}


def news_evidence(as_of, ticker="AAPL", mode=None):
    """Signal and source articles for a decision made at as_of (a date and time, Eastern if no zone given)."""
    s = load()
    ts = _as_ts(as_of)
    mode = mode or mode_for(ts)
    df = s["df"][(s["df"]["ticker"] == ticker) & (s["df"]["published_at"] <= ts)]
    past = s["sessions"][s["sessions"] <= ts.normalize().tz_localize(None)]
    window = df[df["trading_date"] >= past[-DAYS:].min()].tail(MAX_ARTICLES) if len(past) else df.iloc[0:0]
    closes = past[(past + pd.Timedelta(hours=16)).tz_localize(ET) < ts]
    prev_close = (closes[-1] + pd.Timedelta(hours=16)).tz_localize(ET) if len(closes) else None
    since = window[window["published_at"] > prev_close] if prev_close is not None else window.iloc[0:0]
    arts = window.iloc[::-1].assign(published_et=lambda d: d["published_at"].dt.tz_convert(ET).dt.strftime("%Y-%m-%d %H:%M"),
                                    since_close=lambda d: d.index.isin(since.index))
    cols = ["published_et", "source", "headline", "url", "sentiment", "label", "since_close"]
    return {"ticker": ticker, "as_of": ts.isoformat(), "mode": mode,
            "previous_close": prev_close.isoformat() if prev_close is not None else None,
            "latest_article": arts["published_et"].iloc[0] if len(arts) else None,
            "signal": {"window": _summary(window), "since_close": _summary(since)},
            "articles": arts[cols].to_dict("records")}
