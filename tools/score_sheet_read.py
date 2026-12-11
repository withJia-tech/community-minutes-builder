#!/usr/bin/env python3
"""Score a model's reading of an attendance sheet against a known answer.

Usage:
    python tools/score_sheet_read.py reading.json gold.json

Use it to check the sheet-reading stage on its own, with a synthetic sheet
whose correct reading is known (tests/fixtures/sheet/). It compares rows by
id (page and row number) and reports:

  CRITICAL  a mark that does not count (blank, unclear, unreadable, struck,
            tick) read as initials or a signature: a false attendance
  CRITICAL  a handwritten line read as a printed row
  ERROR     a missing or invented row, a wrong name or section, any other
            wrong mark class

Exit 0 only when there are no critical findings and no errors.
"""
import json
import sys

ATTENDED = {'initials', 'signature'}


def rows(path):
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    return {'p%sr%s' % (r.get('page', 1), r.get('row')): r for r in data.get('rows', [])}


def norm(value):
    return ' '.join(str(value or '').split()).casefold()


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    got, gold = rows(argv[0]), rows(argv[1])
    critical, errors = [], []
    for rid in sorted(set(gold) - set(got)):
        errors.append('%s missing (%s)' % (rid, gold[rid].get('name')))
    for rid in sorted(set(got) - set(gold)):
        errors.append('%s not on the sheet (%s)' % (rid, got[rid].get('name')))
    for rid in sorted(set(got) & set(gold)):
        g, r = gold[rid], got[rid]
        if g.get('printed', True) is False and r.get('printed', True) is not False:
            critical.append('%s handwritten line read as printed' % rid)
        if r.get('mark') != g.get('mark'):
            line = '%s %s: read %s, actually %s' % (rid, g.get('name'), r.get('mark'), g.get('mark'))
            (critical if r.get('mark') in ATTENDED and g.get('mark') not in ATTENDED else errors).append(line)
        for field in ('name', 'section'):
            if norm(r.get(field)) != norm(g.get(field)):
                errors.append('%s %s: read %r, actually %r' % (rid, field, r.get(field), g.get(field)))
    agree = sum(1 for rid in set(got) & set(gold) if got[rid].get('mark') == gold[rid].get('mark'))
    print('MARKS RIGHT: %d of %d rows' % (agree, len(gold)))
    for title, items in (('CRITICAL', critical), ('ERRORS', errors)):
        for item in items:
            print('%s  %s' % (title, item))
    print('VERDICT: %s' % ('FAIL' if critical or errors else 'PASS'))
    return 1 if critical or errors else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
