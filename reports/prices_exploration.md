# Lane 1: Stock prices, exploration report

Generated 2026-12-05 16:00 by `notebooks/01_prices.ipynb`. Config: tickers ['AAPL'], 2015-01-01 to 2026-12-05.

## Sources

| ticker | source | worked | rows | date_min | date_max | limits_or_errors |
| --- | --- | --- | --- | --- | --- | --- |
| AAPL | yfinance (auto_adjust=True) | True | 2999 | 2015-01-02 | 2026-12-04 | none; also pulled auto_adjust=False for cross-checks |
| AAPL | Alpha Vantage TIME_SERIES_DAILY (compact) | True | 100 | 2026-07-16 | 2026-12-04 | reused saved raw response (no new request); TIME_SERIES_DAILY compact (latest ~100 bars, unadjusted). DAILY_ADJUSTED and outputsize=full are premium on free tier; not requested. |
| AAPL | Finnhub /calendar/earnings | True | 4 | 2027-01-27 | 2027-11-01 | HTTP 200; reused saved raw response |
| AAPL | Finnhub /stock/earnings | True | 4 | 2025-12-31 | 2026-09-30 | HTTP 200; reused saved raw response |
| AAPL | Finnhub /stock/candle | False | 0 | None | None | HTTP 403; API error: You don't have access to this resource.; candle status=None; reused saved raw response |
| AAPL | Stooq | False | 0 | None | None | pandas-datareader: skipped (REFETCH=False, reused saved direct response); direct CSV: failed: HTTP 200, body starts '<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"></head><body><noscript>T' |

## AAPL

**Rows:** 2999 trading days, 2015-01-02 to 2026-12-04. Features table: 24 columns; rows with all features + 1-day target non-null: 2938.

**Missing NYSE trading days:** 0

![close](figs/prices_AAPL_close.png)

### Return distribution

| stat | value |
| --- | --- |
| mean daily log return | 0.00089 (22.37% annualised) |
| sd daily | 0.0180 (28.59% annualised) |
| skew | -0.111 |
| excess kurtosis | 6.23 |
| min / max | -0.1377 (2020-03-16) / +0.1426 (2025-04-09) |
| share of up days | 53.04% |
| share of up days (target_dir_1d, non-null) | 53.04% |
| share of up 5-day windows | 57.82% |

![return histogram](figs/prices_AAPL_return_hist.png)

### Volatility over time

Annualised volatility by calendar year: 2015: 27%, 2016: 23%, 2017: 18%, 2018: 29%, 2019: 26%, 2020: 47%, 2021: 25%, 2022: 36%, 2023: 20%, 2024: 23%, 2025: 32%, 2026: 26%.
 Peak 20-day vol 108% on 2020-03-27; lowest 8% on 2017-01-24.

![rolling vol](figs/prices_AAPL_rolling_vol.png)

### Autocorrelation of returns

95% band for white noise: +/-0.036 (n=2998).

| lag | ACF(r) | ACF(abs r) |
| --- | --- | --- |
| 1 | -0.050 | +0.222 |
| 2 | +0.009 | +0.179 |
| 3 | -0.028 | +0.173 |
| 5 | +0.012 | +0.186 |
| 10 | -0.024 | +0.121 |
| 20 | -0.011 | +0.121 |

Lags with |ACF(r)| outside the band: [1, 7, 8, 9, 18]. |ACF(abs r)| outside band at 20 of 20 lags (volatility clustering, i.e. magnitude is predictable while direction mostly is not).

![acf](figs/prices_AAPL_acf.png)

### Moves > 5 SD (flagged, kept; check against news)

| date | simple_return_% | z | close | volume |
| --- | --- | --- | --- | --- |
| 2019-01-03 | -9.96 | -5.87 | 33.68 | 365248800 |
| 2020-03-12 | -9.88 | -5.82 | 59.83 | 418474000 |
| 2020-03-13 | 11.98 | 6.23 | 66.99 | 370732000 |
| 2020-03-16 | -12.86 | -7.7 | 58.38 | 322423600 |
| 2020-03-24 | 10.03 | 5.26 | 59.5 | 287531200 |
| 2020-07-31 | 10.47 | 5.48 | 102.72 | 374336800 |
| 2025-04-03 | -9.25 | -5.44 | 201.79 | 103419000 |
| 2025-04-09 | 15.33 | 7.87 | 197.48 | 184395900 |

### Cross-check: Alpha Vantage vs yfinance (5 random overlapping dates)

| date | av_close (unadj) | yf_close (unadj) | yf_close (adj) | diff_vs_unadj_% | diff_vs_adj_% |
| --- | --- | --- | --- | --- | --- |
| 2026-07-28 | 340.08 | 340.08 | 339.529 | 0.0 | 0.1623 |
| 2026-09-16 | 332.41 | 332.41 | 332.1576 | -0.0 | 0.076 |
| 2026-10-15 | 342.0 | 342.0 | 341.7403 | 0.0 | 0.076 |
| 2026-10-30 | 344.63 | 344.63 | 344.3683 | -0.0 | 0.076 |
| 2026-12-04 | 345.87 | 345.87 | 345.87 | 0.0 | 0.0 |

All 100 overlapping days: median |rel diff| vs yfinance unadjusted close 0.0000% (max 0.0014%); vs adjusted close 0.0760% (max 0.1623%). Volume median |rel diff| 0.00%.
Alpha Vantage TIME_SERIES_DAILY is unadjusted; differences vs the adjusted series come from dividends paid inside the window (adjustment factor applies to earlier dates).

### Cross-check: Stooq vs yfinance

Stooq not available. pandas-datareader: skipped (REFETCH=False, reused saved direct response). Direct CSV: failed: HTTP 200, body starts '<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"></head><body><noscript>T'.

### Finnhub earnings

Earnings calendar rows: 4 (2027-01-27 to 2027-11-01); upcoming: 2027-01-27 (), 2027-04-28 (), 2027-07-28 (), 2027-11-01 (amc). EPS surprise rows: 4 (periods 2025-12-31 to 2026-09-30).
Not yet merged into features: the free calendar history is short, so an `days_to_next_earnings` feature would only cover part of the sample (see open questions).

## Cleaning log

| ticker | step | count | detail |
| --- | --- | --- | --- |
| AAPL | raw rows (yfinance auto_adjust=True, columns flattened) | 2999 | 2015-01-02 to 2026-12-04 |
| AAPL | duplicate dates removed | 0 |  |
| AAPL | rows with NaN OHLC removed | 0 |  |
| AAPL | missing NYSE trading days (not filled) | 0 |  |
| AAPL | rows on non-NYSE trading days removed | 0 |  |
| AAPL | zero-volume days flagged | 0 |  |
| AAPL | inconsistent OHLC rows flagged (high<max or low<min or close<=0) | 0 |  |
| AAPL | daily moves > 5 SD flagged (kept) | 8 | 2019-01-03 (-9.96%, z=-5.9); 2020-03-12 (-9.88%, z=-5.8); 2020-03-13 (+11.98%, z=+6.2); 2020-03-16 (-12.86%, z=-7.7); 2020-03-24 (+10.03%, z=+5.3); 2020-07-31 (+10.47%, z=+5.5); 2025-04-03 (-9.25%, z=-5.4); 2025-04-09 (+15.33%, z=+7.9) |
| AAPL | final clean rows | 2999 |  |

## Outputs

- `data/raw/prices/<ticker>.parquet` (yfinance adjusted), `<ticker>_unadjusted.parquet`, `SPY.parquet`, `XLK.parquet`, `<ticker>_alphavantage.json`, `<ticker>_finnhub_earnings.json`, `<ticker>_stooq.csv` (if Stooq worked)
- `data/processed/prices_clean.parquet`: 2999 rows, columns ['date', 'ticker', 'open', 'high', 'low', 'close', 'volume', 'flag_zero_volume', 'flag_bad_ohlc', 'flag_move_gt5sd']
- `data/processed/prices_features.parquet`: 2999 rows, columns ['date', 'ticker', 'close', 'ret_1d', 'ret_5d', 'ret_20d', 'vol_20d', 'vol_60d', 'ma_ratio_5_20', 'ma_ratio_20_50', 'close_ma50_ratio', 'rsi_14', 'volume_chg_1d', 'volume_ratio_20d', 'spy_ret_1d', 'sector_etf', 'sector_ret_1d', 'excess_ret_vs_spy_1d', 'flag_zero_volume', 'flag_bad_ohlc', 'flag_move_gt5sd', 'target_logret_1d', 'target_dir_1d', 'target_dir_5d']
- Features at row t use data up to the close of t; `target_*` columns are t+1 (or t+1..t+5) and are NaN on the last rows. The >5 SD flag uses the full-sample SD, so it is a QA flag, not a feature.
- No models were trained.
