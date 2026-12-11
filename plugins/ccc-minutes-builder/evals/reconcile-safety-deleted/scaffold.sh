#!/usr/bin/env bash
# Writes this case's synthetic files into the working folder (the current directory).
# Runs only with: claude plugin eval plugins/ccc-minutes-builder --scaffold
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
if [ ! -f "$repo/tools/make_eval_inputs.py" ]; then
  echo "run these evals from a checkout of the repository: an installed plugin has no tools/ folder" >&2
  exit 1
fi
python3 "$repo/tools/make_eval_inputs.py" safety_concern_deleted .
