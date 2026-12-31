# Deploy checklist (your manual steps)

Claude never pushes; you run the git commands. Project folder (quote it in PowerShell, it has spaces):
`C:\Users\PRASAD\Desktop\Syracuse\NEXIS Fall 2026`

**How the branches work.** `main` holds code only. A second branch, `deploy`, holds main's code plus the fresh data as
**one commit that is force pushed every run**, so history never grows. Streamlit deploys from `deploy`.

## 0. Already done (for the record)
- Model calls go through OpenRouter (`src/llm_guard.py`), pinned to the OpenAI provider, same model names and same cache.
  Tested: cached answers cost $0, JSON mode, temperature 0, streaming with usage, embeddings, and OpenRouter's own cost
  matches ours to the cent (`eval/openrouter_cost_log.csv`).
- Notebook 09 ran once on your PC: 276 new articles scored, today's answers stored, total $0.026.

## 1. `.env`: rename the key line
The line in `.env` is still called `OPENAI_API_KEY`. Rename it to `OPENROUTER_API_KEY` (same value, no quotes). Until you
do, the code accepts the old name only when the value starts with `sk-or-`. Do not paste the key anywhere else. Ask the
owner of the old OpenAI key to delete it.

## 2. Your stage 0 git cleanup
```powershell
cd "C:\Users\PRASAD\Desktop\Syracuse\NEXIS Fall 2026"
git branch --show-current          # must say team-main
git restore eval/e2_rag_answers.csv
```

## 3. Commit the code and push to main
```powershell
git add .gitignore .env.example .github requirements-job.txt scripts src notebooks/09_daily_update.ipynb docs/DEPLOY_CHECKLIST.md eval/spend_log.csv eval/latency_log_v2.csv reports/poster
git status --short                 # data/ and Poster/ must NOT be listed; .env must not appear
git commit -m "Daily update pipeline, OpenRouter, cloud mode, deploy branch workflow"
git push origin HEAD:main
```
`docs/WHAT_WE_BUILT.md` is your interview note; add it to the `git add` line only if you want it public.
The scheduled workflow only runs from `main`, so this push matters.

## 4. Seed the deploy branch once (from your PC)
```powershell
bash scripts/build_deploy.sh
```
(`bash` comes with Git for Windows.) It builds one commit from main's code plus your local data (news tables without the
summary column) and pushes it to `origin/deploy`. It does not touch your branch or working files. Check on GitHub that
the branch `deploy` exists and has `data/` in it. Run this only after step 3, because it reads the code from your current commit.

## 5. GitHub: secrets, permissions, emails
1. Repo > Settings > Secrets and variables > Actions > New repository secret. Exact names:
   - `OPENROUTER_API_KEY`
   - `FINNHUB_KEY`
   - `ALPHA_VANTAGE_KEY` (backup price source; optional)
2. Repo > Settings > Actions > General > Workflow permissions: **Read and write permissions**, save.
3. If `deploy` is a protected branch, do not protect it (the job force pushes it). Leave `main` as you like.
4. GitHub avatar > Settings > Notifications > Actions: email for failed workflows on. Watch the repo (Participating or All
   activity) so the "history rescaled" Issue emails you.

## 6. First cloud run by hand
1. Repo > Actions > Daily update > Run workflow > branch main > Run.
2. Wait about 5 to 10 minutes. Green means prices, news and answers refreshed and `deploy` was rebuilt (open the run to read the log).
3. If red, copy the red lines to Claude. The log never prints keys. "The deploy branch does not exist yet" means step 4 was skipped.

## 7. Streamlit Community Cloud
1. share.streamlit.io > Create app. Repo: yours. Branch: **deploy**. Main file path: **src/app.py**.
2. Advanced settings: Python **3.13**. Secrets box, exactly:
   ```toml
   NEXIS_CLOUD = "1"
   ```
   No OpenRouter key here, on purpose: stored answers only.
3. It installs from `src/requirements.txt` (next to the entry point, it wins over the root `requirements.txt`).
4. Deploy and open the link. It redeploys by itself after every daily push to `deploy`.
5. Check: no sidebar; the line "Signal for ..., made with the ... close and news up to ... ET"; the live price caption;
   the three suggested report questions answer; For you works; no stale data warning.
6. Make the app public if you want to share the link, and pick a short subdomain.

## 8. Every day after
- Failure emails come from GitHub. `data/update_log.csv` (on `deploy`) has one row per run.
- Spend is capped at $0.10 per day and $2 per month in code; OpenRouter's own credit limit is your second wall.
- Free Streamlit apps sleep without visitors; the first visitor waits a moment.
- Pulling data to your PC: `git fetch origin deploy` then `git restore --source origin/deploy --worktree -- data`.

## Known risks
- Keeping the scheduled job alive: GitHub disables scheduled workflows after 60 days without repository activity. Main now
  gets no daily commits, so the job re-enables itself at the end of every run (`gh workflow enable`). Whether that resets
  the clock is not confirmed. If the job ever stops, press Enable in the Actions tab (or push any commit to main).
- Force pushed commits leave old objects on GitHub until it cleans up; it does not show in history.
- The deploy copy drops the news `summary` column. Headlines, sources and links are still public.
- `deploy` is rebuilt, never edited by hand. Do not commit to it.
