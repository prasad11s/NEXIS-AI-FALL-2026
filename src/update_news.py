"""Daily news update (notebook 09, part 2).

Steps:
  1. Fetch Finnhub company news from the day before the newest stored article to today.
  2. Keep only articles published AFTER the newest stored one and not seen before (normalized URL).
  3. Clean exactly like notebook 02: sanity, fuzzy headline dedupe (also against the last stored days),
     trading day (4 pm rule), relevance, English, not too short, VADER columns.
  4. Score ONLY the new articles with the decision 27 prompt and gpt-4.1-mini, 15 per call, through llm_guard.
  5. Append to news_articles, news_llm_scores.csv and news_scored; rebuild news_signal and news_daily.
New rows go at the END, so the row numbers (article_id of notebook 06) of old articles never move. Every article
also gets url_id, a fixed id made from its URL (first 12 characters of the SHA 1 of the normalized URL).
Only articles that were scored are appended; the rest are fetched again next time.
"""
import datetime as dt
import difflib
import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal
import requests
import yaml

from src import llm_guard

ROOT = Path(__file__).resolve().parent.parent
TICKER = "AAPL"
MODEL = "gpt-4.1-mini"      # decision 27
BATCH = 15
FINNHUB_SLEEP = 1.25
CAP = 240                    # Finnhub returns at most about 250 items per call
FUZZY_THRESHOLD = 0.90
MIN_WORDS_HEADLINE = 3
MIN_CHARS_TEXT = 25
DECAY_HALF_LIFE_H = 12.0
DENSE_FROM = "2025-11-01"
COST_PER_CALL = 0.00103      # measured in notebook 06: $0.684 for 661 calls of 15 articles

ALIASES = [r"\bAAPL\b", r"\bApple(?:'s)?\b", r"\biPhones?\b", r"\biPad\b", r"\bMacBook\b", r"\bTim Cook\b",
           r"\bApp Store\b", r"\bApple Watch\b", r"\bVision Pro\b", r"\bCupertino\b", r"\biOS\b", r"\bAirPods\b"]

SYSTEM = """You rate financial news for Apple Inc. (ticker AAPL) stock.
For each numbered article return one object with:
  "id": the article number,
  "about_apple": true only if Apple is the main subject: its products, sales, results, costs, management,
                 legal or regulatory issues, a competitor's move aimed directly at Apple, or Apple's stock price.
                 Test: if the article still makes sense with Apple removed, it is false.
                 So these are false: investing lessons or advice, crypto opinions, lists of stocks or ETF holdings,
                 the general market, market research reports, other companies' news that only mentions Apple,
  "sentiment": a number from -1 (very bad for Apple's stock) to 1 (very good); 0 if neutral or if about_apple is false,
  "label": "positive", "neutral" or "negative".
Judge the likely effect on Apple's share price, not the tone of the writing.
Answer only with JSON: {"results": [ ... ]}"""

ART_COLS = ["ticker", "published_at", "published_et", "trading_date", "headline", "summary", "source", "url",
            "provider", "providers", "vader_compound", "vader_full", "av_sentiment", "av_overall", "cluster_size"]
SCORED_COLS = ["ticker", "published_at", "trading_date", "headline", "summary", "source", "url",
               "about_apple", "sentiment", "label"]


# ---------------------------------------------------------------- text helpers (notebook 02)

def norm_url(u):
    u = (u or "").strip()
    u = re.sub(r"^https?://(www\.)?", "", u, flags=re.I)
    u = re.sub(r"[?&](utm_[^=]+|guccounter|guce_[^=]+|cmpid|ncid)=[^&]*", "", u, flags=re.I)
    return u.rstrip("/").lower()


def norm_head(h):
    h = (h or "").lower()
    h = re.sub(r"[^a-z0-9 ]+", " ", h)
    return re.sub(r"\s+", " ", h).strip()


def url_id(u):
    """Fixed article id: the same URL always gives the same id, whatever else changes."""
    return hashlib.sha1(norm_url(u).encode("utf-8")).hexdigest()[:12]


EN_STOP = set("the a an and or of to in on for with is are was were be by at from as that this it its "
              "will has have had not but after over into about up out new more than says said can how why what".split())


def looks_english(text):
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    if sum(c.isascii() for c in letters) / len(letters) < 0.90:
        return False
    toks = re.findall(r"[a-zA-Z']+", text.lower())
    if len(toks) >= 20 and sum(t in EN_STOP for t in toks) / len(toks) < 0.03:
        return False
    return True


def fuzzy_dedupe(df):
    """Copied from notebook 02 (cell 52): greedy clustering of near identical headlines on the same or adjacent
    ET day; keeps the earliest article per cluster."""
    prio = {"finnhub": 0, "alphavantage": 1, "gdelt": 2}
    df = df.assign(_p=df["provider"].map(prio)).sort_values(["published_at", "_p"]).reset_index(drop=True)
    df["_nh"] = df["headline"].map(norm_head)
    df["_day"] = df["published_et"].dt.date
    keep_idx = []
    by_day = {}
    cluster_of = np.full(len(df), -1)
    nhs = df["_nh"].tolist()
    for i, (nh, day) in enumerate(zip(df["_nh"], df["_day"])):
        match = -1
        sm = difflib.SequenceMatcher(None, autojunk=False)
        sm.set_seq2(nh)
        la = len(nh)
        for d in (day - dt.timedelta(days=1), day):
            for j in by_day.get(d, []):
                other = nhs[j]
                if nh == other:
                    match = j
                    break
                lb = len(other)
                if la + lb == 0 or 2 * min(la, lb) / (la + lb) < FUZZY_THRESHOLD:
                    continue
                sm.set_seq1(other)
                if sm.quick_ratio() >= FUZZY_THRESHOLD and sm.ratio() >= FUZZY_THRESHOLD:
                    match = j
                    break
            if match >= 0:
                break
        if match >= 0:
            cluster_of[i] = match
        else:
            cluster_of[i] = i
            keep_idx.append(i)
            by_day.setdefault(day, []).append(i)
    df["_cluster"] = cluster_of
    sizes = df.groupby("_cluster").size()
    kept = df.loc[keep_idx].copy()
    kept["cluster_size"] = kept["_cluster"].map(sizes).astype(int)
    return kept.drop(columns=["_p", "_nh", "_day", "_cluster"]).reset_index(drop=True), len(df) - len(kept)


def assign_trading_day(df, sched):
    """First NYSE session whose close (UTC, early closes included) is strictly after the article time."""
    closes = sched["market_close"].dt.tz_convert("UTC").values.astype("datetime64[ns]")
    ts = df["published_at"].dt.tz_convert("UTC").dt.tz_localize(None).values.astype("datetime64[ns]")
    idx = np.searchsorted(closes, ts, side="right")
    out = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    ok = idx < len(sched)
    out[ok] = sched.index.values[idx[ok]]
    return out


# ---------------------------------------------------------------- fetching

class NewsFetchError(RuntimeError):
    pass


def finnhub_call(d0, d1, key):
    last = None
    for attempt in range(5):
        time.sleep(FINNHUB_SLEEP)
        try:
            r = requests.get("https://finnhub.io/api/v1/company-news", timeout=(10, 30),
                             params={"symbol": TICKER, "from": str(d0), "to": str(d1), "token": key})
        except Exception as e:  # noqa: BLE001  (message could carry the URL with the key, so only the type is kept)
            last = type(e).__name__
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code == 429:
            last = "HTTP 429"
            time.sleep(10 * (attempt + 1))
            continue
        if r.status_code != 200:
            raise NewsFetchError(f"Finnhub HTTP {r.status_code} for {d0}..{d1}")
        return r.json()
    raise NewsFetchError(f"Finnhub failed for {d0}..{d1}: {last}")


def fetch_finnhub(d0, d1, key):
    """3 day chunks from d0 to d1; a chunk that looks capped is pulled again one day at a time."""
    rows, calls, capped = [], 0, []
    cur = d0
    while cur <= d1:
        end = min(d1, cur + dt.timedelta(days=2))
        data = finnhub_call(cur, end, key)
        calls += 1
        if len(data) >= CAP:
            data = []
            for i in range((end - cur).days + 1):
                day = cur + dt.timedelta(days=i)
                dd = finnhub_call(day, day, key)
                calls += 1
                if len(dd) >= CAP:
                    capped.append(str(day))
                data += dd
        for a in data:
            if isinstance(a, dict) and a.get("datetime"):
                rows.append({"ticker": TICKER, "provider": "finnhub",
                             "published_at": pd.Timestamp(int(a["datetime"]), unit="s", tz="UTC"),
                             "headline": a.get("headline") or "", "summary": a.get("summary") or "",
                             "source": a.get("source") or "", "url": a.get("url") or "",
                             "provider_id": str(a.get("id", ""))})
        cur = end + dt.timedelta(days=1)
    df = pd.DataFrame(rows)
    if len(df):
        df = df.drop_duplicates(subset=["provider_id"])
    return df, calls, capped


# ---------------------------------------------------------------- cleaning (notebook 02 order)

def clean_new(raw, stored, now, log):
    """raw: Finnhub rows. stored: news_articles. Returns the new clean articles (ART_COLS plus url_id)."""
    steps = [("fetched (Finnhub)", len(raw))]
    df = raw[raw["published_at"].notna() & raw["headline"].str.strip().ne("")].copy()
    steps.append(("with timestamp and headline", len(df)))
    df = df[df["published_at"] < now + pd.Timedelta(minutes=1)]
    df = df[df["published_at"] > stored["published_at"].max()]
    steps.append(("published after the newest stored article", len(df)))
    df["url_norm"] = df["url"].map(norm_url)
    seen = set(stored["url"].map(norm_url))
    df = df[~df["url_norm"].isin(seen)].sort_values("published_at").drop_duplicates("url_norm")
    steps.append(("URL not seen before", len(df)))
    if df.empty:
        log["steps"] = steps
        return df
    df["providers"] = "finnhub"
    df["av_sentiment"] = np.nan
    df["av_overall"] = np.nan
    df["published_et"] = df["published_at"].dt.tz_convert("US/Eastern")
    df["_new"] = True
    ctx_from = df["published_et"].min().normalize() - pd.Timedelta(days=1)
    ctx = stored[stored["published_et"] >= ctx_from].copy()
    ctx["_new"] = False
    both = pd.concat([ctx, df], ignore_index=True)
    kept, _ = fuzzy_dedupe(both)
    df = kept[kept["_new"].astype(bool)].drop(columns="_new")
    steps.append(("not a copy of the same story (fuzzy)", len(df)))
    sched = mcal.get_calendar("NYSE").schedule(
        start_date=(df["published_at"].min() - pd.Timedelta(days=10)).strftime("%Y-%m-%d"),
        end_date=(now + pd.Timedelta(days=14)).strftime("%Y-%m-%d"))
    df["trading_date"] = assign_trading_day(df, sched)
    df = df[df["trading_date"].notna()]
    text = df["headline"].fillna("") + " " + df["summary"].fillna("")
    pats = [re.compile(p) for p in ALIASES]
    df = df[text.map(lambda t: any(p.search(t) for p in pats)).astype(bool)]
    steps.append(("about Apple by name (relevance)", len(df)))
    text = df["headline"].fillna("") + " " + df["summary"].fillna("")
    df = df[text.map(looks_english).astype(bool)]
    steps.append(("English", len(df)))
    text = df["headline"].fillna("") + " " + df["summary"].fillna("")
    df = df[(df["headline"].str.split().str.len() >= MIN_WORDS_HEADLINE) & (text.str.strip().str.len() >= MIN_CHARS_TEXT)]
    steps.append(("not too short", len(df)))
    log["steps"] = steps
    if df.empty:
        return df
    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
    vader = SentimentIntensityAnalyzer()
    df["vader_compound"] = df["headline"].map(lambda h: vader.polarity_scores(h)["compound"])
    df["vader_full"] = (df["headline"] + ". " + df["summary"].fillna("").str.slice(0, 600)).map(
        lambda h: vader.polarity_scores(h)["compound"])
    bad = df["url"].str.contains(r"token=|apikey=", case=False, na=False)
    df.loc[bad, "url"] = ""
    df["url_id"] = df["url"].map(url_id)
    df = df.sort_values("published_at").reset_index(drop=True)
    return df[ART_COLS + ["url_id"]]


# ---------------------------------------------------------------- scoring (notebook 06)

def article_text(row):
    summary = "" if pd.isna(row["summary"]) else str(row["summary"])[:300]
    return " ".join(f"{row['headline']}. {summary}".split())


def score_batch(rows, model=MODEL):
    numbered = "\n".join(f"{i}. {article_text(r)}" for i, (_, r) in enumerate(rows.iterrows(), start=1))
    answer = llm_guard.chat(model, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": numbered}],
                            temperature=0, response_format={"type": "json_object"})
    res = pd.DataFrame(json.loads(answer)["results"]).sort_values("id")
    if res["id"].tolist() != list(range(1, len(rows) + 1)):
        raise ValueError(f"expected ids 1 to {len(rows)}, got {res['id'].tolist()}")
    return res.drop(columns="id").set_index(rows.index)


def score_safe(rows):
    try:
        return score_batch(rows)
    except (ValueError, KeyError, json.JSONDecodeError):
        if len(rows) == 1:
            return pd.DataFrame({"about_apple": [None], "sentiment": [None], "label": [None]}, index=rows.index)
        half = len(rows) // 2
        return pd.concat([score_safe(rows.iloc[:half]), score_safe(rows.iloc[half:])])


def estimate_cost(n_articles):
    calls = -(-n_articles // BATCH)
    return calls, calls * COST_PER_CALL


# ---------------------------------------------------------------- daily tables

def build_signal(scored):
    """news_signal as in notebook 06 step 5: Apple articles in the dense window, all day and overnight means."""
    news = scored[(scored["about_apple"] == True) & scored["sentiment"].notna()  # noqa: E712
                  & (scored["trading_date"] >= DENSE_FROM)].copy()
    et = news["published_at"].dt.tz_convert("US/Eastern")
    open_et = (news["trading_date"] + pd.Timedelta(hours=9, minutes=30)).dt.tz_localize("US/Eastern")
    news["window"] = np.where(et < open_et, "overnight", "daytime")

    def daily(part, prefix):
        g = part.groupby("trading_date")["sentiment"]
        return pd.DataFrame({f"{prefix}_mean": g.mean(), f"{prefix}_n": g.size()})

    feats = daily(news, "all").join(daily(news[news["window"] == "overnight"], "overnight"))
    return feats.assign(ticker=TICKER).rename_axis("date").reset_index()


def build_daily(arts):
    """news_daily as in notebook 02 step 6 (VADER daily features)."""
    sched = mcal.get_calendar("NYSE").schedule(start_date=str(arts["trading_date"].min().date()),
                                               end_date=str((arts["trading_date"].max() + pd.Timedelta(days=1)).date()))
    close_map = pd.Series(sched["market_close"].dt.tz_convert("UTC").values, index=sched.index.normalize())
    d = arts.copy()
    d["session_close"] = pd.to_datetime(d["trading_date"].map(close_map), utc=True)
    d["age_h"] = (d["session_close"] - d["published_at"]).dt.total_seconds() / 3600
    d["w"] = np.power(0.5, d["age_h"].clip(lower=0) / DECAY_HALF_LIFE_H)
    g = d.groupby("trading_date")
    daily = pd.DataFrame({
        "n_articles": g.size(),
        "mean_sentiment": g["vader_compound"].mean(),
        "max_abs_sentiment": g["vader_compound"].apply(lambda s: s.abs().max()),
        "strongest_sentiment": g["vader_compound"].apply(lambda s: s.loc[s.abs().idxmax()]),
        "decayed_sentiment": g.apply(lambda x: float((x["w"] * x["vader_compound"]).sum() / x["w"].sum())
                                     if x["w"].sum() > 0 else np.nan, include_groups=False),
        "mean_sentiment_full": g["vader_full"].mean(),
        "av_sentiment_mean": g["av_sentiment"].mean(),
        "n_av_scored": g["av_sentiment"].count(),
        "n_finnhub": g["providers"].apply(lambda s: s.str.contains("finnhub").sum()),
        "n_alphavantage": g["providers"].apply(lambda s: s.str.contains("alphavantage").sum()),
        "n_gdelt": g["providers"].apply(lambda s: s.str.contains("gdelt").sum()),
    }).reset_index().rename(columns={"trading_date": "date"})
    daily.insert(0, "ticker", TICKER)
    fh_days = arts.loc[arts["providers"].str.contains("finnhub"), "trading_date"]
    lo, hi = fh_days.min(), fh_days.max()
    daily["coverage"] = np.where((daily["date"] >= lo) & (daily["date"] <= hi), "dense", "sparse_probe")
    return daily


# ---------------------------------------------------------------- the update

def _backup(files, root, day):
    dest = root / "data" / "backups" / day
    dest.mkdir(parents=True, exist_ok=True)
    for f in files:
        if f.exists() and not (dest / f.name).exists():
            shutil.copy2(f, dest / f.name)
    return dest


def prepare_news(root=ROOT, now=None):
    """Fetch and clean. Returns a plan dict (no OpenAI call, nothing written)."""
    now = pd.Timestamp.now(tz="UTC") if now is None else now
    key = os.getenv("FINNHUB_KEY") or ""
    if not key:
        raise NewsFetchError("FINNHUB_KEY missing")
    proc = root / "data" / "processed"
    stored = pd.read_parquet(proc / "news_articles.parquet")
    last = stored["published_at"].max()
    d0 = (last - pd.Timedelta(days=1)).date()
    d1 = now.date()
    raw, calls, capped = fetch_finnhub(d0, d1, key)
    log = {"stored_before": len(stored), "last_stored": str(last), "window": f"{d0}..{d1}",
           "finnhub_calls": calls, "capped_days": capped}
    new = clean_new(raw, stored, now, log) if len(raw) else raw
    if len(raw) == 0:
        log["steps"] = [("fetched (Finnhub)", 0)]
    log["new_articles"] = len(new)
    log["estimate_calls"], log["estimate_usd"] = estimate_cost(len(new))
    return {"log": log, "new": new, "stored": stored}


def score_and_save(plan, root=ROOT, now=None, write=True, max_cost=0.50):
    """Score the new articles (oldest first, stops if the cost passes max_cost or llm_guard refuses) and append
    the scored prefix everywhere. Returns the log."""
    now = pd.Timestamp.now(tz="UTC") if now is None else now
    log, new, stored = plan["log"], plan["new"].copy(), plan["stored"]
    proc = root / "data" / "processed"
    log.update({"scored": 0, "spend_usd": 0.0, "stopped": None, "rebuilt": False})
    if new.empty:
        return log
    before = llm_guard.total_spend()
    pieces = []
    try:
        for i in range(0, len(new), BATCH):
            if llm_guard.total_spend() - before + COST_PER_CALL > max_cost:
                log["stopped"] = f"cost limit ${max_cost:.2f} reached"
                break
            rows = new.iloc[i:i + BATCH]
            res = score_safe(rows)
            pieces.append(res)
    except (llm_guard.SpendLimitReached, llm_guard.OfflineMiss) as e:
        log["stopped"] = f"{type(e).__name__}: {e}"
    log["spend_usd"] = round(llm_guard.total_spend() - before, 5)
    if not pieces:
        return log
    res = pd.concat(pieces)
    n = len(res)
    new = new.iloc[:n]
    log["scored"] = n
    log["failed_to_score"] = int(res["label"].isna().sum())
    if not write:
        log["_new"], log["_res"] = new, res
        return log

    scores_csv = proc / "news_llm_scores.csv"
    files = [proc / f for f in ("news_articles.parquet", "news_scored.parquet", "news_signal.parquet",
                                "news_daily.parquet", "news_llm_scores.csv")]
    log["backup_dir"] = str(_backup(files, root, now.tz_convert("America/New_York").strftime("%Y-%m-%d")))

    # 1. articles (old rows keep their row numbers; new rows go to the end)
    old_scored = pd.read_parquet(proc / "news_scored.parquet")
    if "url_id" not in stored.columns:
        stored = stored.assign(url_id=stored["url"].map(url_id))
    arts = pd.concat([stored, new], ignore_index=True)
    arts["trading_date"] = pd.to_datetime(arts["trading_date"])
    # 2. score table, row number = article_id as in notebook 06, plus url_id for every row
    first_id = len(stored)
    out = res.copy()
    out.insert(0, "article_id", range(first_id, first_id + n))
    out.insert(1, "headline", new["headline"].values)
    out["model"] = MODEL
    out["url_id"] = new["url_id"].values
    old_scores = pd.read_csv(scores_csv)
    if "url_id" not in old_scores.columns:
        old_scores["url_id"] = stored["url"].map(url_id).values[old_scores["article_id"].values]
    scores_all = pd.concat([old_scores, out], ignore_index=True)
    # 3. scored articles
    add = new.copy()
    add["about_apple"] = res["about_apple"].eq(True).values
    add["sentiment"] = res["sentiment"].values
    add["label"] = res["label"].values
    scored_all = pd.concat([old_scores_to_scored(old_scored, stored), add[SCORED_COLS + ["url_id"]]], ignore_index=True)
    scored_all["trading_date"] = pd.to_datetime(scored_all["trading_date"])

    signal_old = pd.read_parquet(proc / "news_signal.parquet")
    daily_old = pd.read_parquet(proc / "news_daily.parquet")
    signal = build_signal(scored_all)
    daily = build_daily(arts)
    first_new_day = new["trading_date"].min()
    for name, old, newt in (("news_signal", signal_old, signal), ("news_daily", daily_old, daily)):
        cut = old[old["date"] < first_new_day].reset_index(drop=True)
        same = newt[newt["date"] < first_new_day].reset_index(drop=True)
        pd.testing.assert_frame_equal(cut, same[cut.columns], check_dtype=False, rtol=1e-9, atol=1e-12,
                                      obj=f"{name} (days before {first_new_day.date()})")

    arts.to_parquet(proc / "news_articles.parquet", index=False)
    scored_all.to_parquet(proc / "news_scored.parquet", index=False)
    scores_all.to_csv(scores_csv, index=False)
    signal.to_parquet(proc / "news_signal.parquet", index=False)
    daily.to_parquet(proc / "news_daily.parquet", index=False)
    log["rebuilt"] = True
    log["stored_after"] = len(arts)
    log["newest_article"] = str(arts["published_at"].max())
    return log


def old_scores_to_scored(old_scored, stored):
    """The stored news_scored table plus url_id (taken from the same row numbers of news_articles)."""
    s = old_scored.copy()
    s["url_id"] = stored["url_id"].values if "url_id" in stored.columns else stored["url"].map(url_id).values
    return s
