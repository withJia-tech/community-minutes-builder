#!/usr/bin/env python3
"""Record a secretary's answer to a reconciliation finding.

    python review_resolve.py resolutions.json --finding F-1a2b3c4d5e \
        --answer "Confirmed with the HDB officer" --by "Secretary" \
        --evidence "SRC-02 slide 4" --reconciliation review/reconciliation.json

Answers are appended to resolutions.json and never rewritten. A finding about
a fact (a changed figure, owner, name or date) needs --evidence: an answer on
its own does not confirm a fact.
"""
import argparse
import json
import sys
from pathlib import Path

import minutes_model as mm


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('resolutions', help='resolutions.json (created if missing)')
    ap.add_argument('--finding', required=True, help='finding id from reconciliation.json')
    ap.add_argument('--answer', required=True, help='what the secretary decided, in words')
    ap.add_argument('--by', required=True, help='who is answering (name or role)')
    ap.add_argument('--evidence', default='', help='source and location, e.g. "SRC-02 slide 4"')
    ap.add_argument('--reconciliation', help='reconciliation.json, to check the finding exists')
    ap.add_argument('--at', help='timestamp to record (default: now, UTC)')
    a = ap.parse_args(argv)

    # Without the report this script cannot tell a fact from any other finding,
    # so look for it beside resolutions.json (both live in review/).
    if not a.reconciliation:
        beside = Path(a.resolutions).resolve().parent / 'reconciliation.json'
        if beside.exists():
            a.reconciliation = str(beside)
    if a.reconciliation:
        try:
            report = json.loads(Path(a.reconciliation).read_text(encoding='utf-8'))
            findings = {f['id']: f for f in report.get('findings', [])}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print('NOT RECORDED  cannot read %s: %s' % (a.reconciliation, exc))
            return 1
        finding = findings.get(a.finding)
        if finding is None:
            print('NOT RECORDED  %s is not in %s' % (a.finding, a.reconciliation))
            return 1
        if finding.get('requires_evidence') and not a.evidence.strip():
            print('NOT RECORDED  %s (%s) is about a fact, so it needs --evidence naming the '
                  'source and location' % (a.finding, finding.get('kind')))
            return 1
    elif not a.evidence.strip():
        print('NOT RECORDED  cannot tell whether %s is about a fact without the reconciliation '
              'report; pass --reconciliation review/reconciliation.json, or --evidence naming '
              'the source' % a.finding)
        return 1
    try:
        entry = mm.append_resolution(a.resolutions, a.finding, a.answer, a.by, a.evidence, a.at)
    except mm.ContractError as exc:
        print('NOT RECORDED  %s' % exc)
        return 1
    print('RECORDED  %s by %s at %s%s' % (entry['finding'], entry['by'], entry['at'],
                                          ' (evidence: %s)' % entry['evidence'] if entry['evidence'] else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
