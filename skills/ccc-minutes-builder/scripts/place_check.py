#!/usr/bin/env python3
"""Check the model's proposed placement of each chunk under a standing header.

Usage:
    python place_check.py placements.json --units units.json \
        --headers references/forums/ccmc.headers.json [--out placed.json]

The model groups the source units (from source_units.py) into items and
proposes, for each, a section, a one-line reason, the fields that section
needs, a remark and a short verbatim quote. This script decides, by fixed
rules, what each item is:

  placed        the section exists and fits alone, every required field is
                present, every field value and the quote are found word for
                word in the item's own units, and the remark is allowed
  insufficient  the section fits but a required field is missing; the
                missing field is named ("no seconder")
  failed        no section fits, two do, the section is unknown, the remark
                is not allowed, or a value or quote is not in the source

A remark rule (an Approved remark needs an "approval" field) is met by the
source's own Remarks column: when a cited unit carries "remark": "Approved",
that column entry is the approval evidence.

Every unit must be placed in exactly one item or skipped with a reason, so
nothing is dropped silently. Items from a summary (an AI recap) are placed
as "unverified": there is no transcript to check them against.

Exit 0 only when every item is placed and every unit is accounted for.
"""
import argparse
import json
import re
import sys
import input_guard

UNITS = 'cmb.units/1'
PLACE = 'cmb.place/1'
HEADERS = 'cmb.headers/1'
QUOTE_MAX_WORDS = 12
FOLD = str.maketrans({'‘': "'", '’': "'", '“': '"', '”': '"',
                      '–': '-', '—': '-', ' ': ' '})


def norm(text):
    return ' '.join(str(text or '').translate(FOLD).casefold().split())


def load(path, schema, what):
    try:
        data = input_guard.load_json(path)
    except (OSError, ValueError) as exc:
        raise SystemExit('cannot read %s %s: %s' % (what, path, exc))
    if not isinstance(data, dict) or data.get('schema') != schema:
        raise SystemExit('%s must be a JSON object with "schema": "%s"' % (what, schema))
    return data


def column_remarks(units, ids):
    """Return the Remarks column words of the cited units.

    Some forums (CCMC) record an approval in a Remarks column, not in a
    sentence; that word is then the evidence (failures.md, 17).
    """
    return {units[u]['remark'] for u in ids if units.get(u, {}).get('remark')}


def in_source(value, source, column):
    """True if a field value is in the source words or is a column remark."""
    return norm(value) in source or value in column


def check_item(item, sections, remark_rules, units, kind):
    """Return (status, reasons) for one proposed item."""
    failed, missing = [], []
    ids = item.get('units') or []
    unknown = [u for u in ids if u not in units]
    if not ids:
        failed.append('cites no units')
    if unknown:
        failed.append('cites units that do not exist: %s' % ', '.join(unknown))
    source = norm(' '.join(units[u]['text'] for u in ids if u in units))
    column = column_remarks(units, ids)

    section_id = item.get('section')
    alternatives = [s for s in item.get('alt_sections') or [] if s != section_id]
    section = sections.get(section_id)
    if section_id in (None, '', 'none'):
        failed.append('no section fits')
    elif section is None:
        failed.append('section %r is not a standing header for this forum' % section_id)
    if alternatives:
        failed.append('could also be %s: you decide' % ', '.join(alternatives))
    if not str(item.get('reason') or '').strip():
        failed.append('no reason given for the placement')

    fields = item.get('fields') or {}
    for name, value in fields.items():
        if str(value or '').strip() and not in_source(value, source, column):
            failed.append('%s %r is not in the source words' % (name, value))

    quote = item.get('quote')
    if not str(quote or '').strip():
        failed.append('no quote from the source')
    elif len(str(quote).split()) > QUOTE_MAX_WORDS:
        failed.append('quote is longer than %d words' % QUOTE_MAX_WORDS)
    elif norm(quote) not in source:
        failed.append('quote is not found word for word in the cited units')

    remark = item.get('remark')
    if section is not None:
        if remark not in section.get('remarks', []):
            failed.append('remark %r is not allowed here (allowed: %s)'
                          % (remark, ', '.join(section.get('remarks', []))))
        needed = list(section.get('required', []))
        if remark not in column:
            needed += remark_rules.get(remark, [])
        missing = [f for f in needed if not str(fields.get(f) or '').strip()]

    if failed:
        return 'failed', failed
    if missing:
        return 'insufficient', ['no %s' % m.replace('_', ' ') for m in missing]
    return ('placed, unverified' if kind == 'summary' else 'placed'), []


def where(units, ids):
    found = [units[u] for u in ids if u in units]
    if not found:
        return ''
    if 'from' in found[0]:
        return '%s-%s' % (found[0]['from'], found[-1]['to'])
    return 'lines %s-%s' % (found[0]['line_from'], found[-1]['line_to'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('placements', help='the model\'s proposals (schema %s)' % PLACE)
    parser.add_argument('--units', required=True, help='units.json from source_units.py')
    parser.add_argument('--headers', required=True, help='the forum\'s headers file')
    parser.add_argument('--out', help='write each item with its status, for the evidence ledger')
    args = parser.parse_args(argv)

    plan = load(args.placements, PLACE, 'placements')
    source = load(args.units, UNITS, 'units')
    headers = load(args.headers, HEADERS, 'headers')
    units = {u['id']: u for u in source['units']}
    sections = {s['id']: s for s in headers['sections']}
    remark_rules = headers.get('remark_rules', {})

    blockers, seen = [], {}
    results = []
    for n, item in enumerate(plan.get('items') or [], 1):
        item_id = item.get('id') or 'P-%02d' % n
        for u in item.get('units') or []:
            if u in seen:
                blockers.append('%s is used by both %s and %s' % (u, seen[u], item_id))
            seen[u] = item_id
        status, reasons = check_item(item, sections, remark_rules, units, source.get('kind'))
        results.append(dict(item, id=item_id, status=status, reasons=reasons,
                            source=where(units, item.get('units') or [])))
    skipped = plan.get('skipped') or []
    for n, skip in enumerate(skipped, 1):
        label = 'skip %d' % n
        if not str(skip.get('why') or '').strip():
            blockers.append('%s gives no reason' % label)
        for u in skip.get('units') or []:
            if u in seen:
                blockers.append('%s is used by both %s and %s' % (u, seen[u], label))
            seen[u] = label
    for u in units:
        if u not in seen:
            blockers.append('%s (%s) is neither placed nor skipped' % (u, where(units, [u])))

    print('SOURCE: %s (%s), %d units' % (source.get('source'), source.get('kind'), len(units)))
    for status in ('placed', 'placed, unverified', 'insufficient', 'failed'):
        group = [r for r in results if r['status'] == status]
        if not group:
            continue
        print('%s (%d)' % (status.upper(), len(group)))
        for r in group:
            title = sections.get(r.get('section'), {}).get('title', r.get('section') or 'no section')
            line = '  - %s [%s] %s' % (r['id'], r['source'], title)
            if r['reasons']:
                line += ': ' + '; '.join(r['reasons'])
            elif r.get('reason'):
                line += ': ' + str(r['reason'])
            print(line)
    if skipped:
        print('SKIPPED (%d)' % len(skipped))
        for skip in skipped:
            print('  - %s: %s' % (', '.join(skip.get('units') or []), skip.get('why') or '(no reason)'))
    if blockers:
        print('NOT ACCOUNTED FOR')
        for b in blockers:
            print('  - ' + b)

    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            json.dump({'schema': 'cmb.placed/1', 'source': source.get('source'), 'items': results},
                      f, indent=2, ensure_ascii=False)
            f.write('\n')

    need_you = blockers or any(not r['status'].startswith('placed') for r in results)
    unverified = any(r['status'] == 'placed, unverified' for r in results)
    print('OVERALL VERDICT: %s' % ('FAIL' if need_you else 'PASS WITH WARNINGS' if unverified else 'PASS'))
    return 1 if need_you else 0


if __name__ == '__main__':
    sys.exit(main())
