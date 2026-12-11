#!/usr/bin/env python3
"""Write one synthetic scenario's files into a folder, for an agent eval case.

    python tools/make_eval_inputs.py safety_concern_deleted path/to/workspace [--force]

Writes draft.docx (the drafted minutes), edited.docx (the copy a secretary
changed in Word), minutes-items.json (the evidence ledger) and
committee-profile.json (the synthetic register). Everything comes from
tests/fixtures/: invented names, places and figures. Word files are never
committed (.gitignore); the eval cases' scaffold scripts call this instead.

These are the same file names a secretary uses for real minutes, so the
script refuses to replace any of them unless --force is given.
"""
import argparse
from pathlib import Path
import shutil
import sys
import tempfile

REPO = Path(__file__).resolve().parent.parent
FIXTURES = REPO / 'tests' / 'fixtures'
sys.path.insert(0, str(FIXTURES))

import scenarios as sc  # noqa: E402

TARGETS = ('draft.docx', 'edited.docx', 'minutes-items.json', 'committee-profile.json')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('scenario', choices=[s.name for s in sc.SCENARIOS])
    ap.add_argument('dest', type=Path)
    ap.add_argument('--no-ledger', action='store_true', help='leave out minutes-items.json')
    ap.add_argument('--force', action='store_true', help='replace files that already exist')
    a = ap.parse_args(argv)
    existing = [name for name in TARGETS if (a.dest / name).exists()]
    if existing and not a.force:
        for name in existing:
            print('ERROR  %s already exists in %s; pass --force to replace it' % (name, a.dest))
        return 1
    a.dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        original, edited, ledger = sc.write_scenario(sc.by_name(a.scenario), tmp)
        shutil.copyfile(original, a.dest / 'draft.docx')
        shutil.copyfile(edited, a.dest / 'edited.docx')
        if a.no_ledger:
            (a.dest / 'minutes-items.json').unlink(missing_ok=True)
        else:
            shutil.copyfile(ledger, a.dest / 'minutes-items.json')
    shutil.copyfile(FIXTURES / 'committee-profile.json', a.dest / 'committee-profile.json')
    print('wrote  %s: draft.docx, edited.docx, %scommittee-profile.json'
          % (a.dest, '' if a.no_ledger else 'minutes-items.json, '))
    return 0


if __name__ == '__main__':
    sys.exit(main())
