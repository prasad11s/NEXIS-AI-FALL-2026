"""Daily prices update (notebook 09, part 1). Decisions 47 and 48.

What it does, in order:
  1. Find the NYSE trading days after the last stored close whose 4 pm close has passed.
  2. Fetch AAPL, SPY and XLK from Yahoo (Alpha Vantage as backup) starting at the last stored day.
  3. Overlap check: the last stored day must match Yahoo within 0.01% (close, high, low).
     If not, Yahoo restated old prices (dividend or split): refetch the full history and publish it only if
     every old daily return of Open, High, Low and Close is unchanged and volume is unchanged
     (volume and open of the newest 5 trading days are skipped, they are revised after the first look).
     Otherwise stop with PriceGuardError and write nothing.
  4. Append only the new days that are complete for all three symbols, in order, stopping at the first
     incomplete day (a day with missing prices is stored later, never skipped).
  5. Rebuild prices_features with the same build_features as notebook 01.
Old rows are never edited (decision 48), except by a guarded rescale (decision 47).
Nothing is written until every check has passed. Files are backed up to data/backups/<date>/ first.
"""
import os
import shutil
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal
import requests

ROOT = Path(__file__).resolve().parent.parent
SYMS = ["AAPL", "SPY", "XLK"]
TICKER = "AAPL"
SECTOR_ETF = {"AAPL": "XLK"}
DEFAULT_SECTOR_ETF = "SPY"
OUTLIER_SD = 5.0
LEVEL_TOL = 1e-4        # 0.01 percent: overlap check on close, high, low
RET_TOL = 1e-5          # daily log return tolerance; measured float32 noise is 1.3e-6, a dividend shifts levels by about 7e-4
SETTLE_DAYS = 5         # newest trading days: volume and open are skipped in the guard
VOL_TOL = 0.10          # volume: first estimate after the close is revised by a few percent; a split changes it 25%+
OHL_TOL = 1e-3          # open, high, low daily returns: small revisions after the first look are allowed
CLOSE_BUFFER = pd.Timedelta(minutes=15)
OHLC = ["open", "high", "low", "close"]
RAW_COLS = ["close", "high", "low", "open", "volume"]
CLEAN_COLS = ["date", "ticker", "open", "high", "low", "close", "volume",
              "flag_zero_volume", "flag_bad_ohlc", "flag_move_gt5sd"]


class PriceGuardError(RuntimeError):
    """Yahoo restated old prices in a way that is not a pure rescale. Nothing was written."""


class PriceFetchError(RuntimeError):
    pass


# ---------------------------------------------------------------- calendar

def closed_sessions(last_day, now=None):
    """NYSE trading days after last_day whose close (plus 15 minutes) is already in the past."""
    now = pd.Timestamp.now(tz="UTC") if now is None else now
    start = (pd.Timestamp(last_day) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    end = (now.tz_convert("UTC").tz_localize(None).normalize() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    sched = mcal.get_calendar("NYSE").schedule(start_date=start, end_date=end)
    done = sched[sched["market_close"] + CLOSE_BUFFER < now]
    return pd.DatetimeIndex(done.index).tz_localize(None).normalize()


# ---------------------------------------------------------------- fetching

def _flatten(d):
    d = d.copy()
    d.columns = [str(c).lower().replace(" ", "_") for c in d.columns.get_level_values(0)]
    d.index = pd.to_datetime(d.index).tz_localize(None).normalize()
    d.index.name = "date"
    return d[RAW_COLS].sort_index()


def fetch_yahoo(sym, start_day, retries=3):
    import yfinance as yf
    end = (pd.Timestamp.now() + pd.Timedelta(days=2)).strftime("%Y-%m-%d")
    last_err = None
    for k in range(retries):
        try:
            d = yf.download(sym, start=pd.Timestamp(start_day).strftime("%Y-%m-%d"), end=end, auto_adjust=True,
                            progress=False, actions=False, threads=False)
            if d is not None and not d.empty:
                return _flatten(d)
            last_err = "empty answer"
        except Exception as e:  # noqa: BLE001
            last_err = type(e).__name__
        time.sleep(3 * (k + 1))
    raise PriceFetchError(f"Yahoo failed for {sym}: {last_err}")


def fetch_alphavantage(sym):
    """Backup: about the latest 100 daily bars, UNADJUSTED. Only valid when no dividend happened since
    the last stored day, which the overlap check proves. Errors never show the key."""
    key = os.getenv("ALPHA_VANTAGE_KEY") or ""
    if not key:
        raise PriceFetchError("Alpha Vantage key missing")
    try:
        r = requests.get("https://www.alphavantage.co/query", timeout=30,
                         params={"function": "TIME_SERIES_DAILY", "symbol": sym, "outputsize": "compact", "apikey": key})
        body = r.json()
    except Exception as e:  # noqa: BLE001
        raise PriceFetchError(f"Alpha Vantage failed for {sym}: {type(e).__name__}") from None
    ts = body.get("Time Series (Daily)")
    if not ts:
        raise PriceFetchError(f"Alpha Vantage gave no data for {sym}")
    d = pd.DataFrame.from_dict(ts, orient="index").astype(float)
    d.columns = [c.split(". ", 1)[1] for c in d.columns]
    d.index = pd.to_datetime(d.index)
    d.index.name = "date"
    return d[RAW_COLS].sort_index()


def fetch_any(sym, start_day, log):
    """Yahoo first, Alpha Vantage if Yahoo fails. Returns (frame, source)."""
    try:
        return fetch_yahoo(sym, start_day), "yahoo"
    except PriceFetchError as e:
        log["warnings"].append(str(e))
    time.sleep(1.5)   # the free plan allows about 1 request per second
    d = fetch_alphavantage(sym)
    return d[d.index >= pd.Timestamp(start_day)], "alphavantage"


# ---------------------------------------------------------------- checks

def overlap_diff(fresh, stored, day):
    """Relative difference of close, high, low on one day (open and volume are revised after the first look)."""
    if day not in fresh.index or day not in stored.index:
        return {"close": np.nan, "high": np.nan, "low": np.nan}
    return {c: float(abs(fresh.loc[day, c] / stored.loc[day, c] - 1)) for c in ("close", "high", "low")}


def guard_full_history(fresh, stored):
    """Decision 47: a restated history is accepted only if it is a pure rescale. Returns a report dict.
    Daily log returns of open, high, low and close and the volume must be unchanged for every stored day.
    The newest 5 stored trading days are revised by Yahoo after the first look, so for them only the close
    return is compared (open, high, low and volume are skipped)."""
    dates = stored.index
    missing = dates.difference(fresh.index)
    rep = {"missing_dates": len(missing), "max_ret_diff": {}, "max_volume_diff": 0.0, "ok": True, "reasons": []}
    if len(missing):
        rep["ok"] = False
        rep["reasons"].append(f"{len(missing)} stored dates are missing in the refetched history")
        return rep
    f, s = fresh.loc[dates], stored
    settled = dates[:-SETTLE_DAYS]
    for c in OHLC:
        diff = (np.log(f[c].astype(float)).diff() - np.log(s[c].astype(float)).diff()).abs().iloc[1:]
        if c != "close":
            diff = diff.loc[diff.index.intersection(settled)]
        rep["max_ret_diff"][c] = float(diff.max())
        tol = RET_TOL if c == "close" else OHL_TOL
        if diff.max() > tol:
            rep["ok"] = False
            rep["reasons"].append(f"{c} daily returns changed (max {diff.max():.2e} > {tol:.0e})")
    vol = (f["volume"].astype(float) / s["volume"].astype(float) - 1).abs().loc[settled]
    rep["max_volume_diff"] = float(vol.max())
    if vol.max() > VOL_TOL:
        rep["ok"] = False
        rep["reasons"].append(f"volume changed (max {vol.max():.2e}): looks like a split")
    return rep


def usable_new_days(fresh_by_sym, last_day, sessions):
    """Contiguous run of new closed sessions that are complete (all 4 prices) for every symbol.
    Stops at the first incomplete one, so no day is ever skipped for good (decision 48)."""
    good = []
    for day in sessions:
        ok = all(day in fresh_by_sym[s].index and fresh_by_sym[s].loc[day, OHLC].notna().all()
                 and fresh_by_sym[s].loc[day, "volume"] > 0 for s in SYMS)
        if not ok:
            break
        good.append(day)
    return pd.DatetimeIndex(good)


def fill_gaps_from_alphavantage(fresh, sessions, new_days, log):
    """Yahoo sometimes leaves the newest day without prices for hours. Alpha Vantage may have it. Its rows are used
    only if, for every symbol, its close matches Yahoo's close on the days both have (within 0.01%), which proves
    both are on the same price basis. All three symbols or none. Returns the new list of usable days."""
    missing = sessions.difference(new_days)
    if len(missing) == 0:
        return new_days
    try:
        av = {}
        for k, s in enumerate(SYMS):
            if k:
                time.sleep(1.5)
            av[s] = fetch_alphavantage(s)
        for s in SYMS:
            both = [d for d in fresh[s].index if d in av[s].index and fresh[s].loc[d, OHLC].notna().all()][-3:]
            if not both:
                raise PriceFetchError(f"no common days to compare for {s}")
            diff = max(abs(av[s].loc[d, "close"] / fresh[s].loc[d, "close"] - 1) for d in both)
            if diff > LEVEL_TOL:
                raise PriceFetchError(f"Alpha Vantage close differs from Yahoo for {s} ({diff:.2e}), not used")
    except PriceFetchError as e:
        log["warnings"].append(f"gap fill skipped: {e}")
        return new_days
    filled = []
    for s in SYMS:
        for d in missing:
            if d in av[s].index:
                fresh[s] = fresh[s].reindex(fresh[s].index.union([d]))
                fresh[s].loc[d, RAW_COLS] = av[s].loc[d, RAW_COLS].values
    new = usable_new_days(fresh, new_days.max() if len(new_days) else None, sessions)
    filled = sorted(set(new.difference(new_days)))
    if filled:
        log["warnings"].append("filled from Alpha Vantage (Yahoo had no prices yet): " + ", ".join(str(d.date()) for d in filled))
        for s in SYMS:
            log["sources"][s] = "yahoo+alphavantage"
    return new


# ---------------------------------------------------------------- cleaning and features

def rsi(close, n=14):
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = gain / loss
    return 100 - 100 / (1 + rs)


def build_features(clean_df, market):
    """Copied unchanged from notebooks/01_prices.ipynb (cell 56). All features for row t use data up to
    the close of t; targets are t+1 (or t+5)."""
    frames = []
    for ticker, g in clean_df.groupby("ticker"):
        g = g.sort_values("date").set_index("date").copy()
        c, v = g["close"], g["volume"].astype(float)
        lr = np.log(c).diff()
        f = pd.DataFrame(index=g.index)
        f["ticker"] = ticker
        f["close"] = c
        f["ret_1d"] = lr
        f["ret_5d"] = np.log(c / c.shift(5))
        f["ret_20d"] = np.log(c / c.shift(20))
        f["vol_20d"] = lr.rolling(20).std() * np.sqrt(252)
        f["vol_60d"] = lr.rolling(60).std() * np.sqrt(252)
        f["ma_ratio_5_20"] = c.rolling(5).mean() / c.rolling(20).mean()
        f["ma_ratio_20_50"] = c.rolling(20).mean() / c.rolling(50).mean()
        f["close_ma50_ratio"] = c / c.rolling(50).mean()
        f["rsi_14"] = rsi(c, 14)
        f["volume_chg_1d"] = np.log(v.replace(0, np.nan) / v.shift(1).replace(0, np.nan))
        f["volume_ratio_20d"] = v / v.rolling(20).mean()
        spy = market["SPY"].reindex(f.index)
        sec_sym = SECTOR_ETF.get(ticker, DEFAULT_SECTOR_ETF)
        sec = market[sec_sym].reindex(f.index)
        f["spy_ret_1d"] = np.log(spy).diff()
        f["sector_etf"] = sec_sym
        f["sector_ret_1d"] = np.log(sec).diff()
        f["excess_ret_vs_spy_1d"] = f["ret_1d"] - f["spy_ret_1d"]
        for flag in ("flag_zero_volume", "flag_bad_ohlc", "flag_move_gt5sd"):
            f[flag] = g[flag]
        f["target_logret_1d"] = lr.shift(-1)
        f["target_dir_1d"] = (f["target_logret_1d"] > 0).astype("Int8").where(f["target_logret_1d"].notna())
        fwd5 = np.log(c.shift(-5) / c)
        f["target_dir_5d"] = (fwd5 > 0).astype("Int8").where(fwd5.notna())
        frames.append(f.reset_index())
    return pd.concat(frames, ignore_index=True)


def clean_rows(raw, stats, old_flags=None):
    """Notebook 01 cleaning for AAPL rows: drop duplicates, rows with missing prices and non NYSE days;
    flag zero volume, inconsistent OHLC and moves over 5 SD (with the FROZEN mean and SD of the stored
    history, so old flags never change). old_flags: stored flags to copy for dates already stored."""
    df = raw[~raw.index.duplicated(keep="last")].sort_index()
    df = df.dropna(subset=OHLC)
    sched = mcal.get_calendar("NYSE").schedule(start_date=df.index.min().strftime("%Y-%m-%d"),
                                               end_date=df.index.max().strftime("%Y-%m-%d"))
    df = df[df.index.isin(pd.DatetimeIndex(sched.index).tz_localize(None).normalize())].copy()
    df["flag_zero_volume"] = df["volume"].fillna(0) <= 0
    df["flag_bad_ohlc"] = ((df["high"] < df[["open", "close", "low"]].max(axis=1) - 1e-9)
                           | (df["low"] > df[["open", "close", "high"]].min(axis=1) + 1e-9) | (df["close"] <= 0))
    z = (np.log(df["close"]).diff() - stats["mean"]) / stats["std"]
    df["flag_move_gt5sd"] = z.abs() > OUTLIER_SD
    if old_flags is not None:
        for c in ("flag_zero_volume", "flag_bad_ohlc", "flag_move_gt5sd"):
            common = df.index.intersection(old_flags.index)
            df.loc[common, c] = old_flags.loc[common, c].values
    df = df.reset_index()
    df.insert(1, "ticker", TICKER)
    return df[CLEAN_COLS]


def frozen_stats(stored_clean):
    lr = np.log(stored_clean["close"]).diff()
    return {"mean": float(lr.mean()), "std": float(lr.std())}


def check_features_unchanged(old, new, rescale):
    """Old feature rows must not change, except the target columns of the newest old rows (their future is now known).
    In a rescale the close level may change (returns and ratios may not)."""
    n_old = len(old)
    rt, at = (1e-4, 1e-4) if rescale else (1e-5, 1e-8)   # a rescale carries float32 noise of about 1e-6 per return
    skip = ["ticker", "sector_etf"]
    cols = [c for c in old.columns if c not in skip]
    if rescale:
        cols = [c for c in cols if c != "close"]
    target = ["target_logret_1d", "target_dir_1d", "target_dir_5d"]
    cmp_cols = [c for c in cols if c not in target]
    a = old[cmp_cols].reset_index(drop=True)
    b = new[cmp_cols].iloc[:n_old].reset_index(drop=True)
    bad = []
    for c in cmp_cols:
        x, y = a[c], b[c]
        if x.dtype == bool or str(x.dtype) in ("object", "datetime64[ns]"):
            same = (x == y).all()
        else:
            same = np.allclose(x.astype(float), y.astype(float), rtol=rt, atol=at, equal_nan=True)
        if not same:
            bad.append(c)
    keep = old[target].iloc[:-SETTLE_DAYS].reset_index(drop=True)
    now = new[target].iloc[:n_old - SETTLE_DAYS].reset_index(drop=True)
    for c in target:
        if not np.allclose(keep[c].astype(float), now[c].astype(float), rtol=rt, atol=at, equal_nan=True):
            bad.append(c)
    if bad:
        raise PriceGuardError(f"old feature rows changed in columns: {bad}")


# ---------------------------------------------------------------- the update

def _backup(files, root, day):
    dest = root / "data" / "backups" / day
    dest.mkdir(parents=True, exist_ok=True)
    for f in files:
        if f.exists() and not (dest / f.name).exists():   # keep the first copy of the day
            shutil.copy2(f, dest / f.name)
    return dest


def update_prices(root=ROOT, now=None, write=True):
    """Run the whole prices update. Returns a log dict. write=False checks everything but saves nothing."""
    now = pd.Timestamp.now(tz="UTC") if now is None else now
    proc, raw_dir = root / "data" / "processed", root / "data" / "raw" / "prices"
    log = {"warnings": [], "rescale": False, "sources": {}, "rows_added": 0, "days_added": [], "overlap": {},
           "guard": {}, "waiting_for": []}

    clean_old = pd.read_parquet(proc / "prices_clean.parquet")
    feats_old = pd.read_parquet(proc / "prices_features.parquet")
    last_day = clean_old["date"].max()
    log["last_day_before"] = str(last_day.date())
    raw_old = {s: pd.read_parquet(raw_dir / f"{s}.parquet") for s in SYMS}
    for s in SYMS:
        if raw_old[s].index.max() != last_day:
            raise PriceGuardError(f"{s} raw file ends {raw_old[s].index.max().date()}, clean file ends {last_day.date()}")

    sessions = closed_sessions(last_day, now)
    log["sessions_to_fetch"] = [str(d.date()) for d in sessions]
    if len(sessions) == 0:
        log["last_day_after"] = log["last_day_before"]
        return log

    fresh = {}
    for s in SYMS:
        fresh[s], log["sources"][s] = fetch_any(s, last_day, log)

    # overlap check, per symbol; a mismatch triggers a guarded full refetch of that symbol
    rescaled = {}
    for s in SYMS:
        d = overlap_diff(fresh[s], raw_old[s], last_day)
        log["overlap"][s] = {k: round(v, 8) for k, v in d.items()}
        if not all(v <= LEVEL_TOL for v in d.values()):     # NaN also lands here
            if log["sources"][s] != "yahoo":
                raise PriceGuardError(f"{s}: backup source does not match the stored last day, nothing written")
            full = fetch_yahoo(s, pd.Timestamp("2015-01-01"))
            rep = guard_full_history(full, raw_old[s])
            log["guard"][s] = rep
            if not rep["ok"]:
                raise PriceGuardError(f"{s}: restated history is not a pure rescale: {rep['reasons']}")
            rescaled[s] = full
            fresh[s] = full[full.index >= last_day]
    log["rescale"] = bool(rescaled)

    new_days = usable_new_days(fresh, last_day, sessions)
    if all(v == "yahoo" for v in log["sources"].values()):
        new_days = fill_gaps_from_alphavantage(fresh, sessions, new_days, log)
    log["waiting_for"] = [str(d.date()) for d in sessions.difference(new_days)]
    if len(new_days) == 0 and not rescaled:
        log["last_day_after"] = log["last_day_before"]
        return log

    # new raw rows: every symbol on the same days
    raw_new = {}
    for s in SYMS:
        if s in rescaled:
            base = rescaled[s][rescaled[s].index <= last_day].copy()
            newest = raw_old[s].index[-SETTLE_DAYS:]    # decision 48: open and volume of these rows stay as stored
            base.loc[newest, ["open", "volume"]] = raw_old[s].loc[newest, ["open", "volume"]].values
            base = base.loc[raw_old[s].index].astype(raw_old[s].dtypes.to_dict())
        else:
            base = raw_old[s]
        add = fresh[s].loc[new_days, RAW_COLS].astype(base.dtypes.to_dict())
        raw_new[s] = pd.concat([base, add])
        raw_new[s].index.name = "date"
        assert raw_new[s].index.is_monotonic_increasing and not raw_new[s].index.duplicated().any()

    stats = frozen_stats(clean_old)
    old_flags = clean_old.set_index("date")[["flag_zero_volume", "flag_bad_ohlc", "flag_move_gt5sd"]]
    clean_new = clean_rows(raw_new[TICKER], stats, old_flags)
    clean_new = clean_new.astype({c: clean_old[c].dtype for c in clean_old.columns})
    if len(clean_new) != len(clean_old) + len(new_days):
        raise PriceGuardError(f"clean rows {len(clean_new)} != old {len(clean_old)} + new {len(new_days)}")
    market = {s: raw_new[s]["close"] for s in ("SPY", "XLK")}
    feats_new = build_features(clean_new, market)
    check_features_unchanged(feats_old, feats_new, log["rescale"])

    log["rows_added"] = len(new_days)
    log["days_added"] = [str(d.date()) for d in new_days]
    log["last_day_after"] = str(new_days.max().date()) if len(new_days) else log["last_day_before"]
    log["_frames"] = {"clean": clean_new, "features": feats_new, "raw": raw_new}
    if not write:
        return log

    files = [proc / "prices_clean.parquet", proc / "prices_features.parquet"] + [raw_dir / f"{s}.parquet" for s in SYMS]
    log["backup_dir"] = str(_backup(files, root, now.tz_convert("America/New_York").strftime("%Y-%m-%d")))
    for s in SYMS:
        raw_new[s].to_parquet(raw_dir / f"{s}.parquet")
    clean_new.to_parquet(proc / "prices_clean.parquet", index=False)
    feats_new.to_parquet(proc / "prices_features.parquet", index=False)
    log.pop("_frames")
    return log
