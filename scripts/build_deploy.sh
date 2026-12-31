#!/usr/bin/env bash
# Builds the "deploy" branch and force pushes it as ONE commit with no parent, so history never grows.
# Content = the code of HEAD (main) + the data the public app needs (data/ is ignored on main).
# It never touches your working tree, your branch or your index (it uses a temporary index).
#   Local seeding, after main is pushed:   bash scripts/build_deploy.sh
#   The daily workflow runs the same script after notebook 09.
# Test without pushing anywhere real:      DEPLOY_REMOTE=/path/to/a/bare/repo bash scripts/build_deploy.sh
set -euo pipefail
REMOTE="${DEPLOY_REMOTE:-origin}"
BRANCH="${DEPLOY_BRANCH:-deploy}"
PY="${PYTHON:-python}"
cd "$(git rev-parse --show-toplevel)"

TMP="$(mktemp -d)"
export GIT_INDEX_FILE="$TMP/index"
trap 'rm -rf "$TMP"' EXIT

git read-tree HEAD                                   # the code
git rm -r -q --cached --ignore-unmatch .github       # not needed on deploy (schedules run from main), and a push by
                                                     # GITHUB_TOKEN may not touch workflow files
add() { for p in "$@"; do [ -e "$p" ] && git add -f -- "$p"; done; return 0; }
add data/processed data/index data/llm_cache data/latest_moment.json data/update_log.csv \
    data/raw/prices/AAPL.parquet data/raw/prices/SPY.parquet data/raw/prices/XLK.parquet \
    data/raw/filings/AAPL_submissions.json \
    eval/spend_log.csv eval/latency_log_v2.csv eval/openrouter_cost_log.csv

mkdir "$TMP/lite"
"$PY" scripts/strip_summaries.py "$TMP/lite"          # news tables without the summary column
for f in news_articles news_scored; do
  h="$(git hash-object -w "$TMP/lite/$f.parquet")"
  git update-index --add --cacheinfo "100644,$h,data/processed/$f.parquet"
done

export GIT_AUTHOR_NAME="${GIT_AUTHOR_NAME:-nexis-daily-update}" GIT_AUTHOR_EMAIL="${GIT_AUTHOR_EMAIL:-nexis-daily-update@users.noreply.github.com}"
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
TREE="$(git write-tree)"
COMMIT="$(git commit-tree "$TREE" -m "Deploy $(date +'%Y-%m-%d %H:%M') (code of $(git rev-parse --short HEAD) + fresh data, one commit)")"
echo "Files in the deploy tree: $(git ls-tree -r --name-only "$TREE" | wc -l)"
git push --force "$REMOTE" "$COMMIT:refs/heads/$BRANCH"
echo "Pushed $COMMIT to $REMOTE/$BRANCH"
