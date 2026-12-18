#!/usr/bin/env bash
# Every eval, one command. From the repository folder:
#   bash eval/run.sh                               # retrieval only (no service needed)
#   bash eval/run.sh http://127.0.0.1:8000/ask     # plus end to end against a running service
#   bash eval/run.sh https://13-233-31-18.sslip.io/ask "what changed"
set -u
cd "$(dirname "$0")/.."
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
URL="${1:-}"; LABEL="${2:-$(git rev-parse --short HEAD 2>/dev/null)}"
fail=0
$PY kit/tools/score.py --selftest || fail=1
$PY eval/eval_retrieval.py --save || fail=1
if [ -n "$URL" ]; then
  $PY eval/eval_e2e.py --url "$URL" --set kit --trace --label "$LABEL" || fail=1
  $PY eval/eval_e2e.py --url "$URL" --set extra --trace --label "$LABEL" || fail=1
fi
exit $fail
