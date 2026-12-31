# NEXIS: Scope

## In scope

* One company: Apple (AAPL).
* One decision per trading day, made after the market closes: BUY, SELL or HOLD for the next trading day. HOLD is used when the evidence is weak or the agents disagree.
* A market model with two outputs: the probability that Apple goes up tomorrow (expected near 50 percent, see the honest note below) and the expected size of tomorrow's high to low range.
* Three data sources: daily prices (yfinance), news (Finnhub), and SEC reports (10-K and 10-Q from EDGAR).
* Five agents in LangGraph: market, news, report, critic and decision.
* An explanation with citations for every decision, with each claim checked by the critic agent.
* Time logging for every step (target: full answer within 8 seconds).
* A Streamlit app for the poster, with an offline backup mode.
* Honest evaluation against simple baselines, saved in eval/.

## Out of scope

* Real trading or connecting to a brokerage account. NEXIS is a research demo, not financial advice.
* Intraday or truly live, minute by minute signals. "Real time" here means updated once per day.
* Other companies, portfolios, or comparing stocks.
* Training or fine tuning our own LLM.
* Hosting the app online for the public.
* Paid news data or more than about one year of news.

## Assumptions

* Free Finnhub news keeps covering about the last 12 months.
* yfinance keeps working until December 8. If it breaks, we use the prices already saved.
* OpenAI API costs stay well under the $25 cap (expected total: a few dollars).
* Apple's reports on SEC EDGAR are the official source and need no cleaning beyond what our script already does.
* Decisions use only information available before the decision is made. A 10-K counts from the day it was filed, and news after 4 pm Eastern counts for the next trading day.

## Limitations

* **Only one stock.** Results may not hold for other companies.
* **Only one year of news.** The news test covers a single market period, so it cannot show whether news helps in very different markets.
* **Report information changes rarely.** Apple files four reports a year, so report facts stay the same for weeks at a time.
* **Earlier results are weak for news.** In October, headline sentiment from a simple tool (VADER) showed almost zero link to the next day's price (correlation about 0). An LLM may read news better, but there is no guarantee.
* **Small test sets mean wide error bars** (see DATA_SUFFICIENCY.md).

## Risks and what we do about them

| Risk | Plan |
| --- | --- |
| An API is down on poster day | Offline mode with saved results |
| Not enough time | Cut list in PROJECT_PLAN.md |
| The LLM invents facts | Report agent must cite passages; critic agent checks; answers without citations are rejected |
| Leakage: the model accidentally sees future data and looks better than it is | Split by date only, never shuffle; time rules above; checked in evaluation |
| Costs grow | $25 hard limit set in the OpenAI billing page |
| API keys leak | Keys only in .env, which git ignores; never in notebooks or chat |

## An honest note on predicting stock direction

Whether a large, heavily traded stock like Apple goes up or down tomorrow is very hard to predict. Thousands of professional traders are already using the same public information, so most predictable patterns get traded away quickly. Day to day moves are mostly noise.

That means:

* A coin flip gets 50 percent. Simply guessing "up" every day gets about 52 to 54 percent, because stocks rise slightly more often than they fall.
* **Realistic target: 51 to 55 percent directional accuracy**, and the real test is whether NEXIS beats the "always up" baseline at all.
* Anyone claiming 70 percent or more on next day direction almost always has a mistake, usually leakage.
* Even a small accuracy edge does not guarantee profit after trading costs, and in a strong market simply holding the stock is hard to beat.

**What counts as success for this project:** a working, explainable system; claims checked against their sources; answers within 8 seconds; an honest comparison with baselines; and a clear answer to "does adding news and reports change the decision quality?" The targets are in PROJECT_PROPOSAL.md. A result of "news did not help" is still a valid, presentable finding.
