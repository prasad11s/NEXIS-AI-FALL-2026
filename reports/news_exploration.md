# Lane 2: News exploration (AAPL)

Generated 2026-12-04 19:05 by `scripts/02_news.py`. Config window 2015-01-01 .. 2026-12-04. Sentiment = VADER only (no FinBERT / LLM in this pass).

## Source comparison

| source | worked | rows | date_min | date_max | calls_this_run | limits_or_errors |
|---|---|---|---|---|---|---|
| Finnhub /company-news | True | 18034 | 2025-11-02 | 2026-12-04 | 135 | error 2026-04-22..2026-04-22: ConnectionError(ProtocolError('Connection aborted.', ConnectionResetError(10054, 'An existing connection was forcibly cl / probes {'2015-06-01..2015-06-07': 0, '2023-06-01..2023-06-07': 0, '2025-12-01..2025-12-07': 0}; capped single days: none; ~250 items/call cap so pulled in 3-day chunks (split to single days when capped) |
| Alpha Vantage NEWS_SENTIMENT | False | 0 | None | None | 0 | rate_limit latest1000: {"Information": "Thank you for using Alpha Vantage! This is a premium endpoint. You may subscribe to any of the premium; rate_limit probe_2023-06: {"Information": "Thank you for using Alpha Vantage! Please consider spreading out your free API requests more sparingly; rate_limit probe_2019: {"Information": "Thank you for using Alpha Vantage! Please consider spreading out your |
| GDELT DOC 2.0 artlist | True | 1662 | 2020-06-01 | 2026-10-26 | 0 | rate_limit_429 20150601_20150607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-; rate_limit_429 20150601_20150607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-; rate_limit_429 manual_test_timespan1d: single call after 60s+ cooldown still returned ht |
| NewsAPI | False | 0 | None | None | 0 | not tested, no key in .env |

`rows` = raw rows parsed from cached responses for that provider (before cleaning). `calls_this_run` = HTTP requests made in this run (0 means everything came from cache).

Rate-limit / error events (cumulative across all runs, from `data/raw/news/events_log.jsonl`):

- run1 (2026-10-28) finnhub error 2026-04-22..2026-04-22: ConnectionError(ProtocolError('Connection aborted.', ConnectionResetError(10054, 'An existing connection was forcibly closed by the remote host', None, 10054, N
- run2 (2026-10-28) alphavantage rate_limit latest1000: {"Information": "Thank you for using Alpha Vantage! This is a premium endpoint. You may subscribe to any of the premium plans at https://www.alphavantage.co/pre
- run2 (2026-10-28) alphavantage rate_limit probe_2023-06: {"Information": "Thank you for using Alpha Vantage! Please consider spreading out your free API requests more sparingly (1 request per second). You may subscrib
- run2 (2026-10-28) alphavantage rate_limit probe_2019: {"Information": "Thank you for using Alpha Vantage! Please consider spreading out your free API requests more sparingly (1 request per second). You may subscrib
- run2 (2026-10-28) gdelt rate_limit_429 20150601_20150607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- run2 (2026-10-28) gdelt rate_limit_429 20150601_20150607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- manual test 2026-10-28 gdelt rate_limit_429 manual_test_timespan1d: single call after 60s+ cooldown still returned http 429: Please limit requests to one every 5 seconds
- 2026-10-28T23:19:17+00:00 alphavantage rate_limit_or_premium latest_default: {"Information": "Thank you for using Alpha Vantage! This is a premium endpoint. You may subscribe to any of the premium plans at https://www.alphavantage.co/pre
- 2026-10-28T23:19:33+00:00 gdelt rate_limit_429 20170601_20170607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:20:20+00:00 gdelt error 20170601_20170607: ReadTimeout(ReadTimeoutError("HTTPSConnectionPool(host='api.gdeltproject.org', port=443): Read timed out. (read timeout=10)"))
- 2026-10-28T23:20:59+00:00 gdelt rate_limit_429 20170601_20170607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:23:15+00:00 gdelt rate_limit_429 20200601_20200607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:24:01+00:00 gdelt rate_limit_429 20200601_20200607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:25:18+00:00 gdelt error 20200601_20200607: ReadTimeout(ReadTimeoutError("HTTPSConnectionPool(host='api.gdeltproject.org', port=443): Read timed out. (read timeout=10)"))
- 2026-10-28T23:26:04+00:00 gdelt rate_limit_429 20240601_20240607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:26:48+00:00 gdelt rate_limit_429 20240601_20240607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:28:49+00:00 gdelt rate_limit_429 20261015_20261021: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:29:33+00:00 gdelt rate_limit_429 20261015_20261021: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:30:50+00:00 gdelt error 20261015_20261021: ReadTimeout(ReadTimeoutError("HTTPSConnectionPool(host='api.gdeltproject.org', port=443): Read timed out. (read timeout=10)"))
- 2026-10-28T23:31:36+00:00 gdelt error 20261008_20261014: ReadTimeout(ReadTimeoutError("HTTPSConnectionPool(host='api.gdeltproject.org', port=443): Read timed out. (read timeout=10)"))
- 2026-10-28T23:32:03+00:00 gdelt error 20261008_20261014: ReadTimeout(ReadTimeoutError("HTTPSConnectionPool(host='api.gdeltproject.org', port=443): Read timed out. (read timeout=10)"))
- 2026-10-28T23:32:42+00:00 gdelt rate_limit_429 20261008_20261014: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:34:59+00:00 gdelt error 20261001_20261007: ReadTimeout(ReadTimeoutError("HTTPSConnectionPool(host='api.gdeltproject.org', port=443): Read timed out. (read timeout=10)"))
- 2026-10-28T23:35:28+00:00 gdelt rate_limit_429 20261001_20261007: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:37:36+00:00 gdelt rate_limit_429 20260910_20260916: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:38:22+00:00 gdelt rate_limit_429 20260910_20260916: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:39:38+00:00 gdelt rate_limit_429 20260910_20260916: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:41:55+00:00 gdelt rate_limit_429 20260903_20260909: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:42:41+00:00 gdelt rate_limit_429 20260903_20260909: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:43:55+00:00 gdelt rate_limit_429 20260903_20260909: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:46:14+00:00 gdelt rate_limit_429 20260827_20260902: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:47:02+00:00 gdelt rate_limit_429 20260827_20260902: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:48:21+00:00 gdelt rate_limit_429 20260827_20260902: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:50:21+00:00 gdelt skipped 20260827: stopped GDELT phase after 3 consecutive failed windows
- 2026-10-28T23:52:26+00:00 gdelt rate_limit_429 20170601_20170607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:53:11+00:00 gdelt rate_limit_429 20170601_20170607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:54:29+00:00 gdelt rate_limit_429 20170601_20170607: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:57:08+00:00 gdelt rate_limit_429 20261015_20261021: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:58:23+00:00 gdelt rate_limit_429 20261008_20261014: http 429: Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries. All high-traffic us
- 2026-10-28T23:58:53+00:00 gdelt skipped 20261008_20261014: GDELT call budget (40, cumulative across runs) exhausted
- 2026-10-28T23:58:53+00:00 gdelt skipped 20260910_20260916: GDELT call budget (40, cumulative across runs) exhausted
- 2026-10-28T23:58:53+00:00 gdelt skipped 20260903_20260909: GDELT call budget (40, cumulative across runs) exhausted
- 2026-10-28T23:58:53+00:00 gdelt skipped 20260827_20260902: GDELT call budget (40, cumulative across runs) exhausted
- 2026-10-28T23:58:53+00:00 gdelt skipped 20260827: stopped GDELT phase after 3 consecutive failed windows
- 2026-12-05T00:04:57+00:00 gdelt skipped 20170601_20170607: GDELT call budget (40, cumulative across runs) exhausted
- 2026-12-05T00:04:57+00:00 gdelt skipped 20261128_20261204: GDELT call budget (40, cumulative across runs) exhausted
- 2026-12-05T00:04:57+00:00 gdelt skipped 20261121_20261127: GDELT call budget (40, cumulative across runs) exhausted
- 2026-12-05T00:04:57+00:00 gdelt skipped 20261114_20261120: GDELT call budget (40, cumulative across runs) exhausted
- 2026-12-05T00:04:57+00:00 gdelt skipped 20261114: stopped GDELT phase after 3 consecutive failed windows

Alpha Vantage timestamp zone: assumed **US/Eastern** (default).

## Cleaning log

| step | rows_after | removed |
|---|---|---|
| raw rows (all providers) | 19696 | 0 |
| drop missing timestamp/headline | 19695 | 1 |
| outside config window 2015-01-01..2026-12-04 | 19695 | 0 |
| dedupe same URL (normalized) | 19692 | 3 |
| dedupe same story across outlets (difflib ratio >= 0.9, same/adjacent ET day) | 19006 | 686 |
| no NYSE session found for timestamp | 19006 | 0 |
| relevance filter (ticker/name/aliases in headline or summary) | 9906 | 9100 |
| non-English (ASCII/stopword heuristic + GDELT language tag) | 9904 | 2 |
| very short (headline < 3 words or text < 25 chars) | 9902 | 2 |

Rules: URL normalized (scheme, `www.`, tracking params, trailing slash stripped). Fuzzy dedupe: headlines lowercased, punctuation stripped, `difflib.SequenceMatcher.ratio() >= 0.9` against kept headlines on the same or previous ET calendar day; earliest copy kept, AV score and provider list carried onto it. Trading day: first NYSE session (pandas_market_calendars) whose actual close (16:00 ET, or 13:00 on early-close days) is after the timestamp, so after-close, weekend and holiday news rolls to the next session and pre-market news stays on the same day. Relevance: case-sensitive regex for AAPL, Apple(?:'s)?, iPhones?, iPad, MacBook, Tim Cook, App Store, Apple Watch, Vision Pro, Cupertino, iOS, AirPods in headline+summary. Language: **heuristic, not a real detector** (>=90% of letters ASCII and, for >=20 tokens, >=3% English stopwords; plus GDELT's own language tag). Short: headline < 3 words or headline+summary < 25 characters.

## Articles per day

Dense window (Finnhub coverage): **2025-11-03 .. 2026-12-04**, 274 NYSE sessions. Cleaned articles in window: 9517. Per session: mean 34.7, median 26, min 3, max 148 (max on 2026-07-31).

**Days with no news: 0 of 274 sessions** in the dense window.

Outside the dense window there are 12 sessions with news (385 articles), all from GDELT/AV probe windows. They are flagged `coverage = sparse_probe` in news_daily.parquet and must not be read as 'no news' elsewhere.

![articles per day](figs/news_articles_per_day.png)

## Source mix

Top outlets (cleaned):

| outlet | articles |
|---|---|
| Yahoo | 6494 |
| Benzinga | 1353 |
| CNBC | 484 |
| SeekingAlpha | 336 |
| Finnhub | 77 |
| 9to5mac.com | 72 |
| cnet.com | 34 |
| ChartMill | 30 |
| tomsguide.com | 30 |
| bgr.com | 30 |
| macdailynews.com | 26 |
| mashable.com | 23 |
| DowJones | 23 |
| cultofmac.com | 21 |
| techradar.com | 20 |

Provider combination per cleaned article (after cross-provider dedupe):

| providers | articles |
|---|---|
| finnhub | 8758 |
| gdelt | 1089 |
| finnhub,gdelt | 55 |

![source mix](figs/news_source_mix.png)

## Sentiment distribution

| index | count | mean | std | min | 25% | 50% | 75% | max |
|---|---|---|---|---|---|---|---|---|
| vader_compound | 9902.0 | 0.072 | 0.304 | -0.915 | 0.0 | 0.0 | 0.273 | 0.96 |
| vader_full | 9902.0 | 0.233 | 0.458 | -0.968 | 0.0 | 0.25 | 0.631 | 0.993 |
| av_sentiment | 0.0 | nan | nan | nan | nan | nan | nan | nan |

Share of headlines with VADER exactly 0 (no lexicon hit): 46%. `vader_compound` scores the headline only (consistent across providers; GDELT has no summary); `vader_full` = headline + first 600 chars of summary.

![sentiment distribution](figs/news_sentiment_distribution.png)

## Sentiment vs return

Prices: data/processed/prices_clean.parquet (close). Next-day return for session t = close(t+1)/close(t) - 1; sentiment on t uses only news up to the close of t (after-close news is already on t+1). Same-day return = close(t)/close(t-1) - 1 (contemporaneous, shown for contrast; not a usable feature). Dense window only, days with news.

| feature | target | n | pearson | pearson_p | spearman | spearman_p |
|---|---|---|---|---|---|---|
| mean_sentiment | next_day | 273 | -0.015 | 0.802 | -0.016 | 0.796 |
| mean_sentiment | same_day | 274 | 0.166 | 0.006 | 0.141 | 0.019 |
| decayed_sentiment | next_day | 273 | -0.006 | 0.917 | -0.004 | 0.947 |
| decayed_sentiment | same_day | 274 | 0.170 | 0.005 | 0.154 | 0.011 |
| strongest_sentiment | next_day | 273 | -0.014 | 0.817 | -0.083 | 0.171 |
| strongest_sentiment | same_day | 274 | 0.089 | 0.142 | -0.015 | 0.804 |
| mean_sentiment_full | next_day | 273 | -0.015 | 0.808 | -0.002 | 0.979 |
| mean_sentiment_full | same_day | 274 | 0.117 | 0.053 | 0.083 | 0.169 |
| av_sentiment_mean | next_day | 0 | nan | nan | nan | nan |
| av_sentiment_mean | same_day | 0 | nan | nan | nan | nan |

![sentiment vs return](figs/news_sentiment_vs_return.png)

## VADER vs Alpha Vantage sentiment

No AV-scored articles survived; comparison not possible.

## Outputs

- `data/raw/news/<ticker>/` raw JSON, one file per call (`finnhub_<from>_<to>.json`, `alphavantage_<tag>.json`, `gdelt_<start>_<end>.json`); keys stripped.
- `data/processed/news_articles.parquet` article level.
- `data/processed/news_daily.parquet` one row per ticker per trading date with news (n_articles, mean_sentiment, max_abs_sentiment, strongest_sentiment, decayed_sentiment [weights 0.5^(hours before session close / 12)], mean_sentiment_full, av_sentiment_mean, n_av_scored, per-provider counts, coverage). Days with no news are absent: left-join on trading date and fill n_articles = 0.

## Data quality notes

- Finnhub tags every returned item `related=AAPL` (100% of raw rows), but about half are general market pieces that never name Apple; the relevance filter is what removes them.
- Finnhub URLs are `finnhub.io/api/news?id=...` redirect links (100% of raw rows), so URL dedupe cannot match the same story across outlets; the fuzzy headline step does that work.
- The outlet field is coarse: 'Yahoo' alone is 66% of cleaned articles (Yahoo aggregates other publishers).
- 0 articles published after today's close sit on the next session (2026-12-04), which has no return yet; they are in news_daily.parquet but excluded from the stats above.
- Free Finnhub history is a rolling ~1 year: the first covered session is 2025-11-03; the 2015, 2023 and Oct-2025 probe windows returned 0 articles.
- Mean cleaned articles by weekday (dense window): {'Friday': 32.4, 'Monday': 46.3, 'Thursday': 32.2, 'Tuesday': 35.0, 'Wednesday': 28.3}. Monday buckets include weekend news.
- Volume is uneven: the 10-session mean bottoms at 7.9 (window ending 2026-08-28) against a median of 34.1. Raw Finnhub volume (before cleaning) is also low there, so this is low supply from Finnhub, not an artifact of cleaning. It needs a check against another source.
- The language heuristic flagged only a couple of items, and on inspection they were English (a ticker-list headline, a summary that was just a URL). Finnhub output is effectively all English.
- Alpha Vantage NEWS_SENTIMENT returned 'This is a premium endpoint' for this key, even for the minimal tickers-only call, so there is no AV sentiment to compare with VADER.

## Next steps

- Score with FinBERT (`ProsusAI/finbert`) and an LLM with a fixed JSON prompt; hand-label 100-200 headlines to compare all three against VADER and AV.
- NewsAPI: not tested (no key in .env).
- Finnhub free history is ~1 year; any fused model can only train on that overlap.
