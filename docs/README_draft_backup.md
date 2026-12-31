# NEXIS: an AI investing assistant that checks its own claims

**Live app:** https://nexis-ai-fall-2026-7249195450.us-east1.run.app/

NEXIS gives a BUY, SELL or HOLD signal for Apple (AAPL) for the next trading day, explains why in plain words, and answers questions about Apple's annual and quarterly reports. Three AI agents read the price history, the latest news and the company's SEC filings. A fact checker tests every claim against its source before anything reaches the screen, and a fixed rule written in code (not the LLM) makes the final call.

Built by the NEXIS AI Finance Team at the Syracuse University iSchool, Fall 2026.

> Not financial advice. NEXIS is a learning project about building checked, explainable AI systems.

## What it does

* **Buy, sell or hold:** the signal for the next trading day, with the evidence from each agent and an explanation.
* **For you:** a short advisor flow. Your goal (start investing, add more, book profit, cut a loss), your price paid and your own profit and loss rules decide how the same evidence is read.
* **Ask the reports:** answers from Apple's 10-K and 10-Q filings, every sentence linked to its source passage and the SEC filing.
* **Stays current by itself:** a scheduled job refreshes prices, news and answers every weekday morning and evening.

## How it works

```mermaid
flowchart LR
  subgraph DATA["Data"]
    P["Prices<br/>AAPL, SPY, XLK since 2015"]
    N["News<br/>Finnhub, about 10k articles"]
    F["Filings<br/>10-K and 10-Q (SEC)"]
  end
  subgraph AGENTS["Agents (LangGraph, in parallel)"]
    A1["Market agent<br/>direction and range models"]
    A2["News agent<br/>LLM sentiment"]
    A3["Report agent<br/>FAISS + BM25 retrieval"]
  end
  C["Critic<br/>checks every claim<br/>against its source"]
  D["Decision rule in code<br/>BUY / SELL / HOLD"]
  E["Explanation<br/>LLM, streamed"]
  APP["Streamlit app"]
  P --> A1
  N --> A2
  F --> A3
  A1 --> C
  A2 --> C
  A3 --> C
  C --> D --> E --> APP
```

**Decision rule.** NEXIS says BUY or SELL only when the price model, the news and the risk check all agree and the critic accepts the claims. Otherwise it says HOLD and tells you which piece of evidence was missing.

**Public deploy.**

```mermaid
flowchart LR
  GH["GitHub Actions<br/>weekdays, 9:15 am and 7 pm ET"] -->|"new prices, news,<br/>stored answers"| BR["deploy branch"]
  BR -->|"Cloud Build trigger"| IMG["Docker image"]
  IMG --> CR["Google Cloud Run<br/>public app"]
```

* The daily job (`notebooks/09_daily_update.ipynb`) adds only new closed trading days and new articles, scores only the new articles, and pre-computes every answer the public app can show.
* A **price guard** compares Yahoo's history with the stored one. Dividend rescales are accepted only when every old daily return is unchanged; anything that looks like a split or an error stops the job and writes nothing.
* The public app runs in **stored answers only** mode: no API key in the app or the image, so visitors cannot run up a bill.
* Spend caps in code ($0.10 per day, $2 per month) plus a Google Cloud spend cap on Cloud Run keep costs near zero.

## Results (evaluation, notebook 08)

| Test | Result |
|---|---|
| Critic vs planted false claims | 10 of 10 false claims caught, 10 of 10 true claims kept |
| Report answers on held out questions | 9 of 10 correct, 3 of 3 unanswerable questions declined |
| Speed (cold) | decision on screen 1.89 s, full answer 3.96 s (medians); cached 0.20 s |
| Replay of 273 evenings (Nov 2025 to Dec 2026) | HOLD 257, BUY 16, SELL 0; BUY days rose 56% of the time vs 51% by chance, inside the noise band |
| Advisor personas | 6 of 6 gave the rule written before the test |
| News funnel (30 days) | 1,363 raw articles to 500 about Apple, none lost by mistake |

**Honest finding:** the next day direction is close to a coin flip, so NEXIS mostly says HOLD. The value of the project is the checked, explainable pipeline, not a trading edge.

### Next day range forecast with PyTorch (notebook 10)

An LSTM forecasts tomorrow's trading range (high minus low, as a percent of the close) from the last 5 days of six inputs. Settings were chosen on 2021 to 2023 only, with a walk forward split and a one day gap; the 2024 to 2026 test was run once.

| Model (test 2024 to 2026) | MAE (points) | RMSE |
|---|---|---|
| **LSTM (PyTorch)** | **0.638** | 1.081 |
| Linear regression (walk forward) | 0.653 | 1.012 |
| 20 day average | 0.713 | 1.167 |
| 5 day average | 0.718 | 1.123 |
| Naive (today's range) | 0.792 | 1.144 |

The LSTM beat linear regression in all three test years on MAE (the win rule fixed before testing), but has a higher RMSE: it misses spike days by more.

## Tech

Python 3.13, LangGraph, LangChain, OpenAI models through OpenRouter (gpt-4.1-mini), FAISS and BM25, scikit-learn, PyTorch, pandas, Streamlit, yfinance, Finnhub, SEC EDGAR, GitHub Actions, Docker, Google Cloud Run and Cloud Build.

## Repository

| Path | What it is |
|---|---|
| `src/app.py` | Streamlit app |
| `src/graph.py` | LangGraph pipeline: agents, critic, decision rule, explanation |
| `src/agents/` | market, news and report agents, critic |
| `src/llm_guard.py` | every model call: caching, spend caps, cost log |
| `src/update_prices.py`, `src/update_news.py`, `src/refresh.py` | the daily update steps |
| `notebooks/01` to `10` | data, models, retrieval, sentiment, agents, evaluation, daily job, PyTorch forecast |
| `eval/` | evaluation results |
| `Dockerfile`, `.github/workflows/daily_update.yml`, `scripts/build_deploy.sh` | deploy and daily job |

## Run it locally

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

Put your own keys in a `.env` file (see `.env.example`): `OPENROUTER_API_KEY`, `FINNHUB_KEY`, optional `ALPHA_VANTAGE_KEY`. Then:

```bash
streamlit run src/app.py
```

The data lives on the `deploy` branch (`main` holds code only). To get it: `git fetch origin deploy` then `git restore --source origin/deploy --worktree -- data`.

## Team

NEXIS AI Finance Team, Syracuse University iSchool: Prasad Shimpi (lead), Aaliyah Durango, Abby Zhang, Emmett Catanese, Hannah Cojoc, Neal Kasala.
