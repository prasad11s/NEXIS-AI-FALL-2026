# What we built: the daily pipeline and the public deploy

*One page, simple words, for interview prep. Written Dec 16, 2026.*

## The problem
NEXIS was a snapshot. The data ended on Dec 4, so a visitor on Dec 16 saw a week old signal. For a public link on a resume it must be current, cheap, and safe to leave running.

## The idea in one line
A scheduled job refreshes the data and pre-writes today's answers; the public app only *shows* stored answers.

## The daily job (GitHub Actions, notebook 09)
It runs every weekday at about 9:15 am ET (adds overnight news, signal for today) and about 7:00 pm ET (adds the close, signal for the next trading day). GitHub's clock is in UTC, so each run has a summer and a winter schedule and a small "gate" step lets only the one in the right Eastern hour continue.

1. **Prices** (`src/update_prices.py`). Fetch only the new closed days for AAPL, SPY and XLK from Yahoo (Alpha Vantage as backup, also used to fill a day Yahoo has not finished). Append them and rebuild the features with the exact same recipe as the original notebook.
2. **News** (`src/update_news.py`). Fetch new Finnhub articles, clean them like the original (duplicates, trading day, Apple only, English), score **only the new ones** with the same prompt and model as before, and append.
3. **Refresh** (`src/refresh.py`). Run the full system for "now" so every answer a visitor can ask for is already in the cache, and write `data/latest_moment.json`. The app reads that file instead of the clock.

## Four design choices worth explaining
- **The guard (decision 47).** Apple, SPY and XLK pay dividends, and Yahoo then quietly restates *old* prices. Each run compares the last stored day with Yahoo. If they differ by more than 0.01%, it refetches everything and accepts it **only if every old daily return (open, high, low, close) and the volume are unchanged**, which proves it is a pure rescale. A split, a data error or a changed return stops the job and writes nothing. A rescale opens a GitHub Issue, which emails me.
- **Never edit stored rows (decision 48).** A new day is stored as first seen. A day with missing prices is not stored yet, so no day is skipped for good. Old news rows never move, and each article also has a fixed id made from a hash of its URL.
- **Spend caps in code.** $0.10 per day and $2 per month, checked in `llm_guard` before every *new* OpenAI call (cached answers are free). A normal day costs about a cent.
- **Stored answers only in the cloud.** The public app has no OpenAI key and runs in offline mode, so nobody can run up a bill or attack the key. New free text questions say "no stored answer"; the suggested ones are pre-answered every run.

## The public app
Same app, `NEXIS_CLOUD=1`: no presenter settings or spend lines, a live price line from Yahoo (context only, never in the signal), and a line under the signal: "Signal for <day>, made with the <date> close and news up to <time> ET". The stale data warning stays visible, so a failed job can never hide.

## Models and branches
- **OpenRouter.** Every model call goes through one gateway (OpenRouter) to the same OpenAI models, pinned to the OpenAI provider with no fallbacks. Model names are mapped only when a request is sent, so the 1,400 stored answers still match the cache. OpenRouter's own cost matched our price table to the cent.
- **Two branches.** `main` is code only. The job rebuilds a `deploy` branch (main's code plus fresh data) as a single commit and force pushes it, so the repo never grows. Streamlit deploys from `deploy`. The deploy copy leaves out the news summary text, which nothing downstream reads.

## Keeping it alive
GitHub disables scheduled jobs after 60 days with no repository activity. Main gets no daily commits now, so the job re-enables itself at the end of each run (not confirmed to reset the clock, so it is insurance). Failures email me automatically.

## Honest limits
- The price model is near a coin flip; NEXIS says HOLD unless all evidence agrees. The point of the project is the checked, explainable pipeline.
- Yahoo is free data: it can lag or restate, which is exactly why the guard exists.
- The free tiers (Finnhub, Streamlit) can rate limit or put the app to sleep.
