# NEXIS: Project Plan, December 3 to 8, 2026

One person (Prasad) plus Claude. Prasad makes every decision and does anything that needs an account, a password or a payment. Claude writes and runs the code and explains it.

Rule for every day: nothing gets built on a choice Prasad has not approved. At the end of each day, HANDOFF.md is updated.

**Revised on December 4:** the data refresh planned for today could not run, because this Claude session has no internet access. The plan is compressed by one day. From now on, code runs in Claude Code on Prasad's Windows PC, which has internet.

## Thursday, December 3: Plan and decide (done)

Audit, folder structure, news API research, resources list, all four documents, data amounts confirmed.

## Friday, December 4: Setup (tonight)

| Prasad | Claude |
| --- | --- |
| Add the OpenAI key to .env | Back up data/processed and reports (done) |
| Open Claude Code on the Windows PC in the project folder | Install LangChain, LangGraph, OpenAI, Streamlit; test the key without showing it |
| Approve the git fix | Start a separate git for the project folder |
| | Refresh prices and news to today; download the FY2026 10-K and three FY2026 10-Qs |

**Done when:** the key works and data runs to December 4.

## Saturday, December 5: Price model and report search

**Status (Dec 5, evening):** price model and range model done (notebook 04, saved to models/). Report search starts next; news sentiment moves to Sunday morning.

| Prasad | Claude |
| --- | --- |
| Check one closing price on Yahoo Finance against our data | Train the price model with walk forward testing; compare with baselines |
| Pick which model to keep from the results table | Clean, chunk and embed the reports; build the search index |
| Approve the 20 report test questions | Score news sentiment with the LLM |

**Done when:** a results table shows model vs baselines, and the index finds the right passage for test questions.

## Sunday, December 6: The agents

| Prasad | Claude |
| --- | --- |
| Approve the HOLD rule | Build the five agents in LangGraph using the charter's JSON format |
| Try 5 questions and say what feels wrong | Critic checks every claim; time logging on every step |
| Create a free LangSmith account | Turn on LangSmith tracing |

**Done when:** one command produces BUY, SELL or HOLD with checked citations for any date.

## Monday, December 7: App, evaluation, poster

| Prasad | Claude |
| --- | --- |
| Use the app like a poster visitor and list fixes | Build the Streamlit app with the charter's view card |
| Build the poster; rehearse a 2 minute pitch | Run the evaluation and save results in eval/ |
| Final check of poster numbers | Poster charts, architecture diagram, offline backup mode, short README |

**Done when:** the app runs end to end in offline mode twice. Code is frozen tonight.

## Tuesday, December 8: Poster day

Start the app once at home and once on site. Offline mode as backup. No code changes.

## If we fall behind

Cut in this order: (1) LangSmith, (2) the critic becomes a simple rule check, (3) 10-Qs are dropped, (4) the news comparison becomes one chart, (5) evaluation sizes are halved. The price model, the report agent and the app are never cut.
