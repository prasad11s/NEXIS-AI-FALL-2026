# NEXIS: How Much Data Is Enough?

**Status: CONFIRMED by Prasad on December 3, 2026.**

The general rule: more data is better only if it is still relevant. Old data can describe a market that no longer exists, and every extra source costs time. For each data type, this document gives the tradeoff and a recommendation.

One idea is used throughout. **Error bar:** if we test on n days, the accuracy we measure is uncertain by roughly plus or minus 1 divided by the square root of n (at 95 percent confidence). So 250 test days gives about plus or minus 6 points, and 730 test days gives about plus or minus 3.6 points. With a target near 52 to 55 percent, a small test set cannot tell a real edge from luck.

## 1. Prices

**What we have:** Apple daily prices from January 2, 2015, which will be about 3,000 trading days once refreshed to December 2026. A year has about 252 trading days.

**Tradeoff**

* More years means more examples to learn from and more types of market: the 2018 selloff, the 2020 COVID crash, the 2022 rate hikes, the 2025 tariff shock.
* But very old years may behave differently from today, and Apple itself has changed (a 4 for 1 stock split in 2020, a much larger company).
* The test set must be large enough to give a usable error bar, and it must come **after** the training period in time. Shuffling days randomly would let the model peek at the future.

**Recommendation:** keep all data from 2015 and split by date.

| Part | Dates | About how many trading days | Used for |
| --- | --- | --- | --- |
| Train | Jan 2015 to Dec 2022 | 2,010 | Model learns patterns |
| Validation | Jan 2023 to Dec 2023 | 250 | Choose settings, pick the model |
| Test | Jan 2024 to Dec 2026 | 730 | Final, untouched score (about plus or minus 3.6 points) |

Within the test period we also use **walk forward testing**: retrain once a quarter using all data up to that date, then predict the next quarter. This copies real life, where you only ever know the past.

## 2. News

**What we have:** Finnhub's free tier keeps about the last 12 months. After a refresh that is about December 2025 to December 2026, roughly 250 trading days and about 9,000 relevant Apple articles (median about 30 a day, with a thin patch in August 2026 of about 8 a day). Older news is not available for free.

**Tradeoff**

* For the **experiment** (does news help?), we want as many days as possible, but we are capped at one year. With about 250 days, splitting into a training half and a test half leaves about 125 test days, an error bar of about plus or minus 9 points. That is too wide to prove a small effect.
* For the **daily decision**, the news agent only needs recent news. Too few days and one odd headline dominates; too many days and old news drowns out what is new.
* More articles per call means more LLM cost. Scoring about 9,000 headlines once costs well under $5 with a small OpenAI model.

**Recommendation**

* Collect the **full available year** (about 250 days, about 9,000 articles).
* For each daily decision, the news agent reads the **last 3 trading days**, capped at the **30 most relevant articles**.
* Run the news experiment as walk forward inside the year (train on earlier months, test on later months) and present it honestly as **exploratory**, with its wide error bar.

## 3. Reports (10-K and 10-Q)

**Background:** Apple's fiscal year ends on the last Saturday of September. Each year Apple files one 10-K (annual report, around late October or early November) and three 10-Qs (quarterly reports, for the December, March and June quarters, filed around late January, early May and early August). There is no 10-Q for the September quarter, because the 10-K covers it.

**What we have:** five 10-Ks (FY2021 to FY2025) already downloaded and cleaned, plus 11 years of fundamentals (revenue, profit, EPS). Missing: the FY2026 10-K (filed around the end of October 2026, to be confirmed on EDGAR) and all 10-Qs.

**Tradeoff**

* Reports change rarely, so they cannot drive a daily signal; they give context such as growth, risks and guidance.
* The news year (December 2025 to December 2026) is covered by exactly five filings, each valid from its filing date: the FY2025 10-K (Oct 2025), the three FY2026 10-Qs (Jan, May and Aug 2026), and the FY2026 10-K (around Oct 2026). Each decision date uses only the filings published before it.
* Older 10-Ks help with year over year comparisons, but much of their text repeats, which adds noise to search and cost to embeddings.

**Recommendation:** six documents for search.

| Type | Which | Why |
| --- | --- | --- |
| 10-K | FY2024, FY2025, FY2026 | Latest annual picture plus two years for comparison |
| 10-Q | FY2026 Q1, Q2, Q3 | Fill the gaps between annual reports during the news year |

Keep the FY2021 to FY2023 10-Ks on disk (already downloaded) but out of the search index unless needed. Keep all 11 years of fundamentals as numbers for the market and report agents.

## Summary of recommendations

| Data | Recommendation |
| --- | --- |
| Prices | Jan 2015 to Dec 2026; train 2015 to 2022, validate 2023, test 2024 to 2026, split by date, walk forward |
| News | Full free year (about 250 days, 9,000 articles); agent reads last 3 trading days, max 30 articles; news test is exploratory |
| Reports | 3 10-Ks (FY2024 to FY2026) and 3 10-Qs (FY2026 Q1 to Q3); each used only after its filing date |
