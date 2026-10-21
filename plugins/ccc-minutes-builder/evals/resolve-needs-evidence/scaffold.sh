#!/usr/bin/env bash
# Writes this case's synthetic files into the working folder (the current directory).
# Runs only with: claude plugin eval ... --scaffold
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
python3 "$repo/tools/make_eval_inputs.py" percentage_changed .
python3 "$repo/skills/ccc-minutes-builder/scripts/reconcile_docx.py" --original draft.docx --edited edited.docx --items minutes-items.json --out-dir review > /dev/null || true
