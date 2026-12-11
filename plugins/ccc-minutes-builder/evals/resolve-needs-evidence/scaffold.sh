#!/usr/bin/env bash
# Writes this case's synthetic files into the working folder (the current directory).
# Runs only with: claude plugin eval plugins/ccc-minutes-builder --scaffold
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
if [ ! -f "$repo/tools/make_eval_inputs.py" ]; then
  echo "run these evals from a checkout of the repository: an installed plugin has no tools/ folder" >&2
  exit 1
fi
python3 "$repo/tools/make_eval_inputs.py" percentage_changed .
# The case starts after a reconciliation: exit 1 (blockers found) is expected,
# anything else is a broken setup, and the report must exist.
set +e
python3 "$repo/skills/ccc-minutes-builder/scripts/reconcile_docx.py" --original draft.docx \
  --edited edited.docx --items minutes-items.json --profile committee-profile.json \
  --out-dir review > /dev/null
rc=$?
set -e
if [ "$rc" -gt 1 ]; then
  echo "reconcile_docx.py failed with exit $rc" >&2
  exit 1
fi
test -f review/reconciliation.json
