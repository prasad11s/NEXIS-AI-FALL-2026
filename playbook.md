# NEXIS 2026: Data pipeline playbook (draft)

Oct 28, 2026 · @Prasad Shimpi

## Purpose

Nothing in this doc is final. Every stage lists the options we will test, a suggested first try, and the reason; the exploration reports from our scripts decide what we keep.

How to read each lane: **Source → Fetch format → Structure → Date range → Cleaning → Methods to try → Storage.** Each lane can be owned by one or two people and built in parallel, because the lanes only meet at the fusion step.

One terminology note for the whole team: share price (or the return built from it) is our **target (y)**. Everything we feed the model, from lagged returns to news sentiment, is a **predictor (X)**.

## Big picture

Three independent lanes, one per data type, each going through the same six stages before they meet at fusion.

&#91;embedded content: data pipeline · 3 lanes, 6 stages each, 1 fusion step\]

Each lane can be owned and tested on its own; nothing crosses lanes until fusion, which is where the leakage rules apply.

## Lane 1: Stock prices

Start with yfinance for 10 years of daily prices, and use a second source only to cross-check it.

**1. Sources to test**

| Source | What it gives | Free tier | Role |
| --- | --- | --- | --- |
| yfinance (Python) | Daily OHLCV, decades of history, no key | Unofficial, can break or throttle | First try |
| Alpha Vantage | Daily OHLCV, technical indicators | 25 requests per day; free daily history capped at the latest \~100 points | Cross-check a few dates |
| Finnhub | Quotes, fundamentals, earnings | 60 calls per minute | Earnings dates as features |
| Stooq (via pandas-datareader) | Daily OHLCV, no key | Free (approximate, verify) | Backup if yfinance breaks |

**2. Fetch format.** yfinance returns a pandas DataFrame directly. Alpha Vantage and Finnhub return JSON keyed by date, which we convert to a DataFrame.

**3. Structure (pandas).** One long table: `date`, `ticker`, `open`, `high`, `low`, `close`, `volume`. Long format (one row per ticker per day) lets us add companies without changing code.

**4. Date range.** 2015-01-01 to today, about 2,500 trading days per ticker. This covers several market regimes (2018 selloff, 2020 COVID crash, 2022 rate hikes, recovery), so a model is not judged on one calm period only.

**5. Cleaning methods**

- Use split and dividend adjusted prices (`auto_adjust=True`) so splits don't look like crashes.
- Check missing trading days against the exchange calendar (`pandas_market_calendars`), not against every calendar day.
- Remove duplicate dates, flag zero-volume days.
- Flag daily moves above 5 standard deviations and check them against news before deciding to keep or drop.
- Flatten yfinance's two-level column names.

**6. Target (y) options**

- Next-day direction (up/down): classification, our first try.
- Next-day log return: regression.
- 5-day direction: less noisy, slower signal.

**7. Predictors (X) to build:** lagged returns (1, 5, 20 days), rolling volatility, moving average ratios, RSI, volume change, market return (SPY) and the sector ETF return.

**8. Methods to try:** naive baseline first, then logistic regression, ARIMA on returns, XGBoost or LightGBM, and an LSTM only if tree models beat the baseline. Always use walk-forward splits, never a random shuffle.

**9. Storage:** raw pulls in `data/raw/prices/<ticker>.parquet`; cleaned features in `data/processed/prices_features.parquet`.

**10. Exploration report must show:** row count and date range, missing days, return distribution, volatility over time, and autocorrelation of returns.

## Lane 2: News

Start with Finnhub company news, and test GDELT if we need history older than the free tier's roughly one year.

**1. Sources to test**

| Source | What it gives | Free tier | Role |
| --- | --- | --- | --- |
| Finnhub `/company-news` | Headlines and summaries per ticker | 60 calls per minute, about 1 year of history | First try |
| GDELT | Global news events back to 2015, no key | Free, but noisy and not ticker-tagged | Longer history |
| Alpha Vantage `NEWS_SENTIMENT` | Articles with ready-made sentiment scores | Shares the 25 requests per day limit | Compare against our own scoring |
| NewsAPI | Broad headline search | Free plan has limited recent history (verify) | Live news for the app later |

**2. Fetch format.** JSON list of articles: headline, summary, timestamp (Unix or ISO), source, URL, related ticker.

**3. Structure (pandas).** One row per article: `ticker`, `published_at` (UTC), `headline`, `summary`, `source`, `url`.

**4. Date range.** Whatever the source allows, likely about 1 year on free tiers. This is shorter than Lane 1's 10 years, so any model that uses news can only train on that overlap window.

**5. Cleaning methods**

- Remove duplicates: same URL, and the same story repeated across outlets (fuzzy headline match).
- Convert UTC to US Eastern time, then assign each article to a trading day. Articles after the 4pm close count toward the next trading day.
- Relevance filter: keep articles that name the ticker or company in the headline or summary.
- Drop non-English and very short items.

**6. Sentiment methods to try**

- VADER: fast lexicon baseline, no training.
- FinBERT (`ProsusAI/finbert`): finance-tuned transformer.
- LLM scoring (for example Claude Haiku) with a fixed prompt and JSON output.
- Compare all three on 100 to 200 headlines we label by hand.

**7. Daily aggregation to try:** mean score, article count, strongest score of the day, and a time-decayed score.

**8. Storage:** raw JSON in `data/raw/news/<ticker>/`; daily table in `data/processed/news_daily.parquet` (`ticker`, `date`, `n_articles`, `mean_sentiment`, ...).

**9. Exploration report must show:** articles per day, days with no news, source mix, sentiment distribution, and the correlation between daily sentiment and next-day return.

## Lane 3: Annual reports

Use SEC EDGAR for 10-K filings: it is free, needs no key, and gives both the report text and the reported numbers.

**1. Source and access rules**

- SEC EDGAR, no API key. Every request must send a User-Agent with a name and contact email, or it gets a 403 error.
- Stay under 10 requests per second; going over can get our IP blocked.
- Endpoints: `data.sec.gov/submissions/CIK##########.json` lists filings; `data.sec.gov/api/xbrl/companyfacts/CIK##########.json` gives reported numbers; the 10-K documents sit under `sec.gov/Archives/edgar/data/`.
- The `edgartools` Python library wraps all of this and respects the rate limit by default; worth testing against raw requests.
- Only US-listed companies file 10-Ks. Foreign filers use 20-F, and companies not listed in the US are not on EDGAR at all.

**2. Fetch format.** Two things per company: the 10-K as HTML (text), and company facts as XBRL JSON (numbers like revenue, net income, EPS).

**3. Structure**

- Text: split each 10-K into sections (Item 1 Business, Item 1A Risk Factors, Item 7 MD&A), then into chunks. Each chunk keeps `ticker`, `fiscal_year`, `section`, `filing_date`, `url`, so the RAG agent can cite it.
- Numbers: one table per company with one row per fiscal year.

**4. Date range.** Last 5 annual reports (about 5 years). Reports are yearly, so the data is small; what matters is the filing date, not the fiscal year end.

**5. Cleaning methods**

- Strip HTML, page headers and footers, the table of contents, and legal boilerplate.
- Decide how to handle tables inside the text: drop, flatten to text, or keep separately.
- Remove near-duplicate chunks, since risk factors repeat year to year.

**6. Methods to try**

- Chunk size: about 500 vs about 1,000 tokens, with overlap.
- Embeddings: a small open-source model vs an API embedding model.
- Retrieval: dense only vs hybrid (BM25 keyword plus dense), top-k of 3, 5, and 10.
- Evaluate with 20 to 30 questions whose answers we know, scored by recall@k.

**7. Storage:** raw HTML in `data/raw/filings/`; chunks in `data/processed/filing_chunks.parquet`; vectors in a FAISS or Chroma index; numbers in `data/processed/fundamentals.parquet`.

**8. Exploration report must show:** filings found per company, section sizes, chunk count, and a few sample retrievals for known questions.

## Fusion: how the lanes come together

All three lanes join on `ticker` + `trading date`, and every row may only use information published before that day's prediction.

| Lane | Grain | How it joins |
| --- | --- | --- |
| Prices | One row per ticker per trading day | Base table |
| News | Daily aggregates per ticker | Left join on ticker + trading date; days with no news get count 0 |
| Reports | One filing per year | As-of join on filing date (`pd.merge_asof`), carried forward until the next filing |

**Leakage rules (the most common reason finance models look better than they are)**

- Features for day t use data up to the close of day t; the target is day t+1.
- News after the 4pm ET close belongs to the next trading day.
- A 10-K counts only from its filing date, never from its fiscal year end.
- Scalers and models are fit on the training window only.

The overlap window is set by the shortest lane. With about 1 year of free news, the full fused model trains on about 1 year, while the price-only model can use 10.

## Experiments and baselines

A model counts as outperforming only if it beats the naive baselines on walk-forward test data, after trading costs.

**Baselines every model must beat**

- Always predict up (stocks rise slightly more often than they fall).
- Tomorrow's direction = today's direction.
- Buy and hold over the same test period.

**Metrics**

- Directional accuracy and F1 (classification quality).
- Backtest of trading the signal: cumulative return, Sharpe ratio, maximum drawdown, with a small cost per trade.

**Validation:** walk-forward. Train on years 1 to n, test on the next block, roll forward, repeat. Report the average and the spread across folds.

**Experiment ladder (each step answers one question)**

| # | Data | Question it answers |
| --- | --- | --- |
| E1 | Prices, 1 ticker | Can any model beat the baselines on one stock? |
| E2 | Prices, 3 to 5 tickers in one industry | Does that hold across similar companies? |
| E3 | Prices + news, overlap window | Does news sentiment add anything? |
| E4 | Prices + news + report features | Do annual report signals add anything? |
| E5 | Agents on top of the best model | Does the critic agent catch bad signals? |

## Running it with Claude Code

One repo, one script per lane, and each script writes its own exploration report, so Claude Code can build and run the three lanes in parallel.

**Repo layout**

```text
nexis-2026/
├── .env                  # API keys, never committed
├── .gitignore            # includes .env and data/
├── PLAYBOOK.md           # this doc, exported
├── config.yaml           # tickers, date range, sources to use
├── scripts/
│   ├── 01_prices.py
│   ├── 02_news.py
│   └── 03_filings.py
├── data/
│   ├── raw/              # untouched API responses
│   └── processed/        # cleaned parquet files
└── reports/
    ├── prices_exploration.md
    ├── news_exploration.md
    ├── filings_exploration.md
    └── figs/
```

**Rules for every script**

- Read tickers and dates from `config.yaml`, keys from `.env`. Nothing hardcoded.
- Save raw responses before cleaning, so we can re-clean without re-fetching.
- Respect rate limits with sleeps and retries.
- End by writing the lane's exploration report (the checklist in each lane section) with plots in `reports/figs/`.

**Prompt to give Claude Code (one per lane)**

```text
Read PLAYBOOK.md, section "Lane 1: Stock prices".
Build scripts/01_prices.py for the tickers in config.yaml.
Fetch from yfinance and cross-check 5 random dates against Alpha Vantage.
Apply every cleaning step listed. Save raw and processed data to the paths listed.
Write reports/prices_exploration.md covering every item in the exploration checklist.
Read keys from .env. Run the script on one ticker first and show me the report.
```

Replace the lane name, script name, and sources for Lanes 2 and 3. Ask Claude Code to run the three as separate subagents if you want them built at the same time.

**Before trusting the output:** read each script once, check the report numbers against a quick manual look (for example, one day's close on Yahoo Finance), and confirm `.env` is not in git.

## Team allocation and open questions

Five workstreams for five people; the three lanes can start this week because they don't depend on each other.

| Workstream | Owns | Depends on | Owner |
| --- | --- | --- | --- |
| Lane 1: Stock prices | `01_prices.py`, E1 and E2 | Nothing | Prasad |
| Lane 2: News | `02_news.py`, sentiment comparison | Nothing | Open |
| Lane 3: Annual reports | `03_filings.py`, RAG retrieval tests | Nothing | Open |
| Fusion and experiments | Join logic, leakage checks, backtest harness | Lanes 1 to 3 outputs | Open |
| Agents and app | Critic, aggregator, Streamlit | Fusion outputs | Open |

**Open questions for the meeting**

- [ ] Which companies are in the portfolio, and which industry do we test first?
- [ ] Are all of them US-listed? If not, Lane 3 needs a source other than EDGAR.
- [ ] Target: next-day direction, next-day return, or 5-day direction?
- [ ] Is about 1 year of free news enough, or do we spend budget on a paid news API?
- [ ] Does "real time" mean daily signals or intraday? Intraday changes every lane.

## Sources

- [SEC: Accessing EDGAR Data](https://www.sec.gov/os/accessing-edgar-data) (rate limit, User-Agent)
- [SEC EDGAR API guide, DEV Community](https://dev.to/odeeb/the-sec-edgar-api-a-practical-guide-to-free-filing-data-in-python-15b) (endpoints)
- [edgartools configuration](https://edgartools.readthedocs.io/en/latest/configuration/) (default rate limiting)
- [Alpha Vantage free tier limits, Improvado docs](https://improvado.io/docs/alpha-vantage-troubleshooting) (25 per day, \~100 daily points)
- [Finnhub free tier summary](https://playbooks.com/skills/adaptationio/skrillz/finnhub-api) (60 per minute, 1 year history; confirm on signup)

Free tier limits change often; each lane owner confirms them when creating the API key.
