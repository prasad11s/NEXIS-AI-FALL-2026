# NEXIS 2026: data exploration summary (AAPL)

Run date: 2026-10-28. Config: `tickers: [AAPL]`, `start_date: 2015-01-01`, `end_date: today`. No models were trained. Lane details are in `prices_exploration.md`, `news_exploration.md` and `filings_exploration.md`.

## Decisions made without the team

These were made during the run, mostly while the requester was away. In each case we took the safer option. Please confirm or overturn them.

1. **Installs.** `requirements.txt` did not exist, so we created it. With approval, we installed `yfinance`, `pandas-datareader`, `pandas_market_calendars`, `vaderSentiment` and `edgartools`, and pinned every package in it. `pyarrow` moved to 26.0.0 as a dependency of those installs.
2. **`.gitignore`** now lists `data/` and `__pycache__/` as well as `.env`. Note that the git repository root is the user's whole home folder (`C:\Users\PRASAD`), not this project. This should be fixed before anyone commits (see open questions).
3. **No paid APIs.** We skipped LLM sentiment scoring, FinBERT (a large model download) and API embeddings. Sentiment uses VADER only, and retrieval uses scikit-learn TF-IDF only.
4. **NewsAPI was not tested**, because `.env` has no key for it and we did not sign up for one.
5. **Alpha Vantage budget.** The free tier allows 25 requests a day, so we capped Lane 1 at 2 calls and Lane 2 at 4. Lane 1 used 1 call.
6. **Finnhub news** was fetched in 3-day chunks, split into single days whenever a chunk returned the roughly 250-item cap.
7. **GDELT** was capped at 40 calls in total across runs. The fetch stops after 3 failed windows in a row, so GDELT is a sample and does not cover every day.
8. **Stalled agents.** The Lane 2 and Lane 3 agents stalled once each. We resumed them from cached raw data and did not refetch anything. The first Lane 2 run crashed on a pandas join error that had already been fixed in the script, so we re-ran it from cache with 0 new Finnhub or Alpha Vantage calls.
9. **Flagged rows are kept.** Price moves above 5 SD and repeated risk factors stay in the data with flags; nothing is silently dropped. Near-duplicate filing chunks keep the earliest copy, which is leakage-safe.
10. **Fundamentals cover all 11 fiscal years** filed since 2015, with an `in_last5` flag, instead of only the last 5 that the playbook asks for. Values are kept as originally filed, without applying restatements.
11. **Main path for Lane 3** is raw EDGAR requests plus our own cleaner. edgartools is kept as a cross-check and fallback.
12. **Notebooks.** The requester asked for teaching notebooks, so we added `notebooks/0X_*.ipynb` next to the scripts. Each has markdown before and after the code. The `.py` scripts remain the source of truth for the pipeline.

## Sources per lane

| Lane | Source | Worked | Rows | Date range | Limits / errors hit |
|---|---|---|---|---|---|
| 1 Prices | yfinance (`auto_adjust=True`) | Yes | 2,973 | 2015-01-02 to 2026-10-28 | None |
| 1 Prices | Alpha Vantage `TIME_SERIES_DAILY` (compact) | Yes | 100 | 2026-06-08 to 2026-10-28 | Free tier only returns the latest ~100 bars; the adjusted series and full history are premium |
| 1 Prices | Finnhub `/calendar/earnings` | Partly | 3 | 2026-11-02 to 2027-04-28 | Future dates only, no history |
| 1 Prices | Finnhub `/stock/earnings` | Partly | 4 | Q 2025-09 to 2026-06 | Last 4 quarters only |
| 1 Prices | Finnhub `/stock/candle` | No | 0 | None | HTTP 403 (premium) |
| 1 Prices | Stooq (pandas-datareader / direct CSV) | No | 0 | None | Reader returns "not implemented"; the CSV link returns a JavaScript check page instead of data |
| 2 News | Finnhub `/company-news` | Yes | 15,820 raw | 2025-11-02 to 2026-10-28 | About 1 rolling year; ~250 items per call; 1 connection reset. Probes for 2015, 2023 and Oct 2025 returned 0 |
| 2 News | GDELT DOC 2.0 | Partly | 1,662 raw | Samples 2020-06 to 2026-10 | Frequent 429s even after a 60s cooldown, plus read timeouts; 5 of 12 windows failed |
| 2 News | Alpha Vantage `NEWS_SENTIMENT` | No | 0 | None | Returned "premium endpoint" and "spread out your requests". Possibly the daily quota was already used up rather than a true paywall; retest tomorrow |
| 2 News | NewsAPI | Not tested | 0 | None | No key in `.env` |
| 3 Filings | Request with no User-Agent | 403 as expected | 1 | None | Confirms the playbook's User-Agent rule |
| 3 Filings | EDGAR submissions JSON | Yes | 11 10-Ks (0 10-K/A) | Filed 2015-10-28 to 2025-10-31 | None |
| 3 Filings | EDGAR 10-K HTML (Archives) | Yes | 5 | Filed 2021-10-29 to 2025-10-31 | None; 10 SEC requests in total |
| 3 Filings | EDGAR companyfacts (XBRL) | Yes | 11 fiscal years | Filed 2015 to 2025 | None |
| 3 Filings | edgartools 5.62.1 | Yes | 5 (same filing dates as raw) | 2021 to 2025 | None |

## Cleaned outputs

| Lane | Output | Size |
|---|---|---|
| 1 | `prices_clean.parquet`, `prices_features.parquet` | 2,973 trading days; 2,912 rows have every feature and the next-day target |
| 2 | `news_articles.parquet`, `news_daily.parquet` | 8,779 articles; 261 daily rows (248 trading days in the window Finnhub covers fully) |
| 3 | `filing_chunks.parquet`, `fundamentals.parquet` | 221 chunks at 500 tokens and 126 at 1,000 tokens, after dedupe; 11 fiscal years of fundamentals |

Rows removed by cleaning:
- **Prices:** 0 removed at every step (duplicates, missing NYSE days, zero volume, high/low errors). 8 moves above 5 SD were flagged and kept.
- **News:** 17,482 raw rows became 8,779.
  - The relevance filter removed 8,073. Finnhub tags every item AAPL, but about half never mention Apple.
  - Fuzzy headline dedupe removed 622.
  - The URL, timestamp, language and length filters removed 8 together.
- **Filings:**
  - Markup was 87.9% of the raw HTML.
  - Removed: 291 footer lines, the table of contents (6.3k chars), 5 forward-looking-statement blocks, the cover page (28k chars), the exhibit index (61k chars) and signatures (10k chars).
  - Chunk dedupe at 500 tokens: 350 became 221.

## Date range where all three lanes overlap

**2025-11-03 to 2026-10-28: 248 NYSE trading days.** News is the limiting lane.
- **Prices** cover 2015-01-02 to 2026-10-28.
- **News** has full Finnhub coverage only from 2025-11-03, because the free tier keeps a rolling 1 year.
- **Filings** enter through an as-of join on the filing date. The FY2025 10-K, filed 2025-10-31, applies to that entire window.

This means that within the window, 10-K features take one constant value per ticker. The next change comes with the FY2026 10-K, which should be filed within days. Experiment E4 (do report features add anything) cannot be tested on one ticker in this window. It needs either many tickers or a longer news history.

Overlap windows by experiment:
- **Prices only (E1/E2):** 2015-01-02 to 2026-10-28.
- **Prices + news (E3):** 248 days.
- **Prices + filings:** 2015-10-28 onward from fundamentals, or 2021-10-29 onward from 10-K text.

## Data quality problems found

**Prices**
- Finnhub's free tier has no earnings history, so the planned earnings-date feature cannot be built yet.
- Stooq is dead as a backup source.
- 8 moves above 5 SD have not yet been checked against news: 2019-01-03, four days in March 2020, 2020-07-31, 2025-04-03 and 2025-04-09. They look like real events (the 2019 revenue warning, COVID, tariffs).
- The bar for 2026-10-28 was pulled at 18:56 ET. It should be confirmed as final.

**News**
- Finnhub's "related=AAPL" tag is unreliable: about 50% of items are general market news.
- Finnhub URLs are redirect links, so URL dedupe barely works and fuzzy headline matching does most of the work.
- The outlet field is coarse: "Yahoo" is 64% of cleaned articles because Yahoo aggregates other publishers.
- 45% of headlines get a VADER score of exactly 0 (no lexicon words), so headline-only VADER is weak.
- Supply dropped in August 2026 to about 8 articles per day, against a median of 30. The drop is already in Finnhub's raw data, so it is not caused by our cleaning.
- The language check is a heuristic, not a real language detector.
- Daily sentiment vs next-day return is about 0: Pearson -0.013, p = 0.84, n = 247. Same-day correlation is a small positive (0.14, p = 0.03), which suggests news reacts to price moves rather than predicting them.
- We have no Alpha Vantage sentiment to compare against VADER.

**Filings**
- The `fy` field in companyfacts is the filing's year, not the data's. Grouping by `fy` silently mixes periods.
- The 4:1 split in Aug 2020 makes EPS and share counts drop about 4x between FY2019 and FY2020.
- XBRL names for revenue and cash flow change over time (`SalesRevenueNet` → `Revenues` → ASC 606 concept).
- There are small real restatements in FY2015–FY2017.
- Apple reworded most FY2025 risk factors, so year-over-year dedupe catches far fewer of them.
- Tables flattened into text lose their column headers across chunk boundaries.
- The cleaning regexes were checked on Apple only.
- TF-IDF misses questions worded differently from the filing. It found the answer in the top 3 for 8 of 10 test questions and in the top 10 for all 10.

**Process**
- Our GDELT 429s continued even after a cooldown. GDELT is not usable as a bulk history source at this request rate.
- Two agent runs stalled during long operations; the scripts now cache every raw response.

## Open questions for the team

1. **Portfolio and industry:** with only one ticker, filings add one value per year. Which 3–5 tickers do we use for E2–E4?
2. **News history:** one free year gives 248 days of overlap and no market-regime variety. Do we pay for a news API, invest in GDELT bulk files (event and GKG exports instead of the DOC API), or accept that E3 is a one-year test?
3. **Alpha Vantage `NEWS_SENTIMENT`:** is it really premium for our key, or was today's quota exhausted? Retest tomorrow with one call.
4. **Earnings dates:** Finnhub's free tier has no history. Should we take past dates from 8-K filing dates on EDGAR (free), or drop the feature?
5. **Split adjustment:** fusion needs one convention for per-share fundamentals. Use split-adjusted values, applied only from the date the split was public?
6. **RAG index:** keep all years behind an as-of filter, or only the latest filing as of each date? Also chunk Items 7A and 1C?
7. **Sentiment model:** VADER finds no next-day signal. Next steps are FinBERT (a free download, about 400MB with torch) and LLM scoring (paid). Who approves that, and who labels the 100–200 hand-scored headlines?
8. **Git:** the repository root is `C:\Users\PRASAD`. Should we run `git init` inside the project folder, or create a fresh `nexis-2026` repo, before the first commit?
9. **FY2026 10-K:** it's due around 2026-10-28 to 11-03. Re-run Lane 3 next week. Only the new filing will download.
