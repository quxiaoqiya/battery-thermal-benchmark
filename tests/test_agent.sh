#!/usr/bin/env bash
# Structural validation of a submission (no scoring — scoring lives in the
# separate evaluator package held by the judge).
#
# Usage:
#   ./tests/test_agent.sh                     # validates ./predictions.json ./trace.jsonl
#   ./tests/test_agent.sh my_pred.json my.jsonl
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
pred="${1:-predictions.json}"
trace="${2:-trace.jsonl}"
if [ ! -f "$pred" ]; then
  echo "usage: $0 [predictions.json] [trace.jsonl]"
  echo "  '$pred' not found — run from the directory containing the submission,"
  echo "  or pass the paths as arguments."
  exit 1
fi
python3 "$ROOT/tests/validate_submission.py" "$pred" "$trace"
echo "note: scoring is performed by the separate evaluator package"
