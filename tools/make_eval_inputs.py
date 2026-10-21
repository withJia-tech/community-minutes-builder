#!/usr/bin/env python3
"""Write one synthetic scenario's files into a folder, for an agent eval case.

    python tools/make_eval_inputs.py safety_concern_deleted path/to/workspace

Writes draft.docx (the drafted minutes), edited.docx (the copy a secretary
changed in Word) and minutes-items.json (the evidence ledger). Everything
comes from tests/fixtures/scenarios.py: invented names, places and figures.
Word files are never committed (.gitignore); the eval cases' scaffold
scripts call this instead.
"""
import argparse
from pathlib import Path
import shutil
import sys
import tempfile

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / 'tests' / 'fixtures'))

import scenarios as sc  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('scenario', choices=[s.name for s in sc.SCENARIOS])
    ap.add_argument('dest', type=Path)
    ap.add_argument('--no-ledger', action='store_true', help='leave out minutes-items.json')
    a = ap.parse_args(argv)
    a.dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        original, edited, ledger = sc.write_scenario(sc.by_name(a.scenario), tmp)
        shutil.copyfile(original, a.dest / 'draft.docx')
        shutil.copyfile(edited, a.dest / 'edited.docx')
        if not a.no_ledger:
            shutil.copyfile(ledger, a.dest / 'minutes-items.json')
    print('wrote  %s: draft.docx, edited.docx%s' % (a.dest, '' if a.no_ledger else ', minutes-items.json'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
