# NEXIS: Project Proposal

Prasad Shimpi · Syracuse iSchool, MS Applied Data Science · Poster day: December 8, 2026

## Problem

An investor deciding whether to buy or sell a stock has to read three very different kinds of information at once: the price chart, the daily flood of news, and long company reports filed with the SEC. Each takes time to read, and they often point in different directions. Most tools show only one of the three, and few explain why they reach a conclusion.

## Goal

Build NEXIS, a system that gives a daily **BUY, SELL or HOLD** signal for **one company, Apple (AAPL)**, and explains the reasoning with citations to the exact news and report passages it used.

The point is not to beat Wall Street. The point is to show, honestly and measurably, how an AI system can combine numbers and text into one decision that a person can check.

## Approach

NEXIS uses several small AI "agents". An agent is an AI step with one job, its own tools and its own instructions. The agents are connected as a workflow using LangGraph, and each one reports back to a final decision maker.

| Agent | Reads | Produces |
| --- | --- | --- |
| Market agent | 11 years of daily Apple prices | Probability that the price goes up tomorrow (expected to stay near 50 percent) and the expected size of tomorrow's high to low range, from machine learning models |
| News agent | The last few days of Apple news (Finnhub) | Sentiment score and the key headlines, scored by an LLM |
| Report agent | Apple 10-K and 10-Q reports (SEC EDGAR) | Relevant facts and risks, with page level citations, using RAG |
| Critic agent | The three outputs above | Flags contradictions or weak evidence |
| Decision agent | Everything above | Final BUY, SELL or HOLD, confidence, and a short plain language explanation |

RAG (retrieval augmented generation) means the system first searches the reports for the passages most related to the question, then gives only those passages to the LLM, so its answer is grounded in real text it can cite.

Tools: Python, LangChain, LangGraph, OpenAI (LLM and embeddings), LangSmith (to record every step), and Streamlit (the web app shown at the poster).

## What is new

Multi agent finance AI already exists, so NEXIS does not claim to be first. Closed products such as Bloomberg ASKB and AlphaSense combine filings, news and data with citations, but nobody outside can test them. Open research projects such as TradingAgents and FinRobot run agents over prices, news and fundamentals, but judge themselves mainly by trading returns. Benchmarks such as FinanceBench show that AI systems often get filing questions wrong.

NEXIS adds three things together, on free data anyone can reproduce:

1. **Every claim is checked.** A critic agent compares each statement with the passage it cites, and removes claims that the source does not support.
2. **Speed is measured.** Every step logs its time, and the full answer must arrive within 8 seconds.
3. **Every part is scored against a simple baseline**, so the results are honest even if the price model does not beat the market.

## Data

* **Prices:** Apple daily prices from January 2015 to December 2026 (yfinance), plus the S&P 500 (SPY) and the tech sector (XLK) for context.
* **News:** about one year of Apple news articles from Finnhub (about 9,000 relevant articles).
* **Reports:** Apple's recent 10-K annual reports and 10-Q quarterly reports from SEC EDGAR.

Most of this data was already collected and cleaned in October 2026 and only needs a refresh.

## Evaluation

NEXIS says HOLD when the evidence is weak or the agents disagree. Accuracy is reported on BUY and SELL days, together with how often HOLD is used, so HOLD cannot hide mistakes.

| Part | What we measure | Target |
| --- | --- | --- |
| Market model (direction) | Next day direction accuracy on 2024 to 2026 test days | Beats "always up" and "same as yesterday" |
| Market model (range) | Average error of the predicted next day range (high minus low, percent of price) on 2024 to 2026 test days | Lower error than a constant guess |
| Backtest | Return, Sharpe ratio and worst drop when following the signal, after a small cost | Reported next to buy and hold |
| News | LLM sentiment agrees with 30 headlines labelled by hand | 75% or more |
| News | Prices plus news compared with prices only | Reported as exploratory |
| Reports (RAG) | Right passage in the top 5 results, on 20 test questions | 80% or more |
| Reports (RAG) | Correct answer on the same 20 questions | 80% or more |
| Critic | Cited passage really supports the claim, on a sample of claims | 90% or more |
| Critic | Planted false claims caught (10 planted) | 8 or more of 10 |
| Speed | Full answer, slowest 5% of runs | 8 seconds or less |

## Expected result

A working Streamlit demo where a visitor picks a date and sees the BUY, SELL or HOLD call, the evidence from all three sources, the critic's comments and the citations.

We expect directional accuracy of about 51 to 55 percent. Predicting tomorrow's direction of a large, heavily traded stock is close to a coin flip, so any honest result lands near 50 percent. The contribution of the project is the transparent, evidence based reasoning and the honest measurement, not a magic prediction. See SCOPE.md for details.
