"""Market agent (decisions 5, 20, 28, 29): two numbers for the next trading day, as of a moment in time.

1. prob_up: chance that the next close is higher (logistic regression on the 14 price features of notebook 04).
   Honest note: no edge in the walk forward test (0.504 vs always up 0.535), so it stays near 50 percent.
2. expected range: size of the next day's high minus low, as a share of the latest close (linear regression,
   notebook 04). high_risk is True when it is in the top 20 percent of the past year's expected ranges
   (decision 28 uses it as a risk filter).

No look ahead (decision 29):
* Only the latest close at or before as_of is used (a close counts from 4 pm Eastern).
* Models are refit on past days only, once per month. The model for a month learns only from days whose
  answer (the next day's move) was known before that month started, so a replay of March 2025 never sees April.
* For decisions made after the 2026-12-04 close, the range comes from the saved models/range_model.joblib
  (trained on data up to that close, so it knows nothing after as_of).
No LLM call here.
"""
from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
PROCESSED = ROOT / "data" / "processed"
RANGE_MODEL = ROOT / "models" / "range_model.joblib"
JOBLIB_SAFE_FROM = pd.Timestamp("2026-12-04")  # last close the saved range model learned from
ET = "US/Eastern"

FEATURES = ["ret_1d", "ret_5d", "ret_20d", "vol_20d", "vol_60d",
            "ma_ratio_5_20", "ma_ratio_20_50", "close_ma50_ratio", "rsi_14",
            "volume_chg_1d", "volume_ratio_20d", "spy_ret_1d",
            "sector_ret_1d", "excess_ret_vs_spy_1d"]
RANGE_COLS = ["range_today", "range_5d_avg", "range_20d_avg", "vol_20d", "vol_60d", "ret_1d_abs"]
TARGET = "target_dir_1d"
HIGH_RISK_SHARE = 0.80   # decision 28: top 20 percent of the past year
YEAR = 252               # trading days
NOTE = "Direction has no proven edge (walk forward 0.504 vs always up 0.535); treat prob_up as near a coin flip."
_store = {}


def _read(name):
    return pd.read_parquet(PROCESSED / f"{name}.parquet")


def load():
    """One table per ticker: date, close, the 14 features, the 6 range inputs and both answers (loaded once)."""
    if not _store:
        feats, prices = _read("prices_features"), _read("prices_clean")
        for df in (feats, prices):
            df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
        for ticker, f in feats.groupby("ticker"):
            p = prices[prices["ticker"] == ticker] if "ticker" in prices else prices
            p = p.sort_values("date").reset_index(drop=True)
            p["range_today"] = (p["high"] - p["low"]) / p["close"]
            p["range_5d_avg"] = p["range_today"].rolling(5).mean()
            p["range_20d_avg"] = p["range_today"].rolling(20).mean()
            p["next_range"] = (p["high"].shift(-1) - p["low"].shift(-1)) / p["close"]
            d = f.sort_values("date").merge(
                p[["date", "range_today", "range_5d_avg", "range_20d_avg", "next_range"]], on="date", how="left")
            d["ret_1d_abs"] = d["ret_1d"].abs()
            d["next_date"] = d["date"].shift(-1)   # when the answer for this row becomes known
            _store[ticker] = d.reset_index(drop=True)
        _store["joblib"] = joblib.load(RANGE_MODEL)
    return _store


@lru_cache(maxsize=None)
def models_for_month(month_start, ticker="AAPL"):
    """Direction and range models trained only on rows whose answer was known before month_start."""
    d = load()[ticker]
    past = d[d["next_date"] < month_start]
    rows = past.dropna(subset=FEATURES + [TARGET])
    direction = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    direction.fit(rows[FEATURES], rows[TARGET].astype(int))
    rows_r = past.dropna(subset=RANGE_COLS + ["next_range"])
    range_lr = LinearRegression().fit(rows_r[RANGE_COLS], rows_r["next_range"])
    return direction, range_lr, past["date"].max(), len(rows)


def _as_ts(as_of):
    ts = pd.Timestamp(as_of)
    return ts.tz_localize(ET) if ts.tzinfo is None else ts.tz_convert(ET)  # a time without a zone means Eastern


def latest_close_date(as_of, ticker="AAPL"):
    """Last trading day whose 4 pm close is at or before as_of."""
    ts = _as_ts(as_of)
    dates = load()[ticker]["date"]
    closes = (dates + pd.Timedelta(hours=16)).dt.tz_localize(ET)
    known = dates[closes <= ts]
    if known.empty:
        raise ValueError(f"No close at or before {ts} for {ticker}")
    return known.iloc[-1]


def next_trading_day(day):
    """The trading day after day, from the NYSE calendar (weekends and holidays skipped)."""
    try:
        import pandas_market_calendars as mcal
        days = mcal.get_calendar("NYSE").valid_days(start_date=day + pd.Timedelta(days=1),
                                                    end_date=day + pd.Timedelta(days=10))
        return pd.Timestamp(days[0]).tz_localize(None).date().isoformat()
    except Exception:  # calendar missing: next weekday
        return (day + pd.offsets.BDay(1)).date().isoformat()


def _range_model(day, ticker):
    if day >= JOBLIB_SAFE_FROM:
        return load()["joblib"], "models/range_model.joblib", JOBLIB_SAFE_FROM
    _, range_lr, trained_through, _ = models_for_month(day.replace(day=1), ticker)
    return range_lr, "linear regression refit on past days", trained_through


def market_signal(as_of, ticker="AAPL"):
    """prob_up and expected range for the trading day after the latest close at or before as_of."""
    d = load()[ticker]
    day = latest_close_date(as_of, ticker)
    i = d.index[d["date"] == day][0]
    row = d.loc[[i]]
    direction, _, dir_through, n_train = models_for_month(day.replace(day=1), ticker)
    prob_up = float(direction.predict_proba(row[FEATURES])[0, 1])

    range_model, range_source, range_through = _range_model(day, ticker)
    expected = float(range_model.predict(row[RANGE_COLS])[0])
    prior = d.loc[max(0, i - YEAR):i - 1].dropna(subset=RANGE_COLS)   # the past year, before today
    share_below = float((range_model.predict(prior[RANGE_COLS]) < expected).mean())
    close = float(row["close"].iloc[0])
    nxt = d.loc[i + 1, "date"].date().isoformat() if i + 1 < len(d) else next_trading_day(day)

    return {
        "ticker": ticker, "as_of": _as_ts(as_of).isoformat(),
        "close_date": day.date().isoformat(), "close": round(close, 2),
        "predicts_for": nxt,
        "direction": {"prob_up": round(prob_up, 3), "model": "logistic regression, refit monthly",
                      "trained_through": dir_through.date().isoformat(), "n_train_days": int(n_train),
                      "note": NOTE},
        "range": {"expected_pct": round(expected * 100, 2), "expected_dollars": round(expected * close, 2),
                  "band_low": round(close - expected * close / 2, 2),
                  "band_high": round(close + expected * close / 2, 2),
                  "share_of_past_year_below": round(share_below, 3),
                  "high_risk": bool(share_below >= HIGH_RISK_SHARE),
                  "model": range_source, "trained_through": range_through.date().isoformat()},
    }


def history(start, end, ticker="AAPL"):
    """Walk forward table for replay and evaluation: one row per trading day in [start, end] with
    prob_up, expected_range, high_risk and what really happened. Same monthly refits as market_signal."""
    d = load()[ticker].dropna(subset=FEATURES + RANGE_COLS)
    days = d[(d["date"] >= pd.Timestamp(start)) & (d["date"] <= pd.Timestamp(end))]
    out = []
    for month, part in days.groupby(days["date"].dt.to_period("M")):
        direction, range_lr, _, _ = models_for_month(month.to_timestamp(), ticker)
        part = part.copy()
        part["prob_up"] = direction.predict_proba(part[FEATURES])[:, 1]
        # same model on the year before each day, so high_risk matches market_signal (minus the joblib case)
        pos = d.index.get_indexer(part.index)
        window = d.iloc[max(0, pos[0] - YEAR):pos[-1] + 1]
        pred = pd.Series(range_lr.predict(window[RANGE_COLS]), index=window.index)
        share = pred.rolling(YEAR + 1, min_periods=2).apply(lambda w: (w[:-1] < w[-1]).mean(), raw=True)
        part["expected_range"] = pred.loc[part.index]
        part["high_risk"] = share.loc[part.index] >= HIGH_RISK_SHARE
        out.append(part)
    h = pd.concat(out).rename(columns={TARGET: "went_up"})
    return h[["date", "close", "prob_up", "expected_range", "high_risk", "went_up", "next_range"]].reset_index(drop=True)
