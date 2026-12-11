#!/usr/bin/env python3
"""Turn a row-by-row reading of the attendance sheet into attendance.json.

Usage:
    python attendance_match.py sheet-read.json --profile committee-profile.json \
        [--confirm confirmations.json] [--out attendance.json]

The model reads the sheet photo and only records what mark is on each row
(see references/attendance-sheet.md). This script, not the model, decides
what a mark means:

  initials, signature   -> attended (Present, or In Attendance by section)
  tick                  -> attended only if the profile says ticks count
  blank                 -> not attended; never apologies unless the profile
                           says a blank means apologies
  unclear, unreadable,  -> nothing; you must confirm
  struck
  any handwritten line  -> nothing; you must confirm

It also matches printed names against the committee's expected list, both
ways. Every unresolved item blocks. attendance.json is written only when
nothing blocks, so a guess can never reach the minutes. You resolve a row by
adding it to --confirm with your decision and your name.
"""
import argparse
import json
import sys

from facts import is_honorific

SCHEMA = 'cmb.sheet/1'
MARKS = {'initials', 'signature', 'tick', 'blank', 'unclear', 'unreadable', 'struck'}
ATTENDED = {'initials', 'signature'}
SECTIONS = {'members': 'Present', 'in_attendance': 'In Attendance'}
CATEGORIES = ('Present', 'Absent with Apologies', 'In Attendance')
DECISIONS = set(CATEGORIES) | {'Absent', 'Exclude'}


def clean(value):
    return ' '.join(str(value or '').split())


def key(value):
    return clean(value).casefold()


def load(path, what):
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        raise SystemExit('cannot read %s %s: %s' % (what, path, exc))
    if not isinstance(data, dict):
        raise SystemExit('%s must be a JSON object' % what)
    return data


class Register:
    """Names, aliases, titles and the expected list from the committee profile."""

    def __init__(self, profile):
        self.canonical, self.titles = {}, {}
        for person in profile.get('people', []):
            name = clean(person.get('name'))
            if not name:
                continue
            self.canonical[key(name)] = name
            for alias in person.get('aliases', []):
                self.canonical.setdefault(key(alias), name)
            honorifics = [t for t in person.get('titles', []) if is_honorific(t)]
            self.titles[name] = honorifics[0] if honorifics else ''
        rules = profile.get('attendance', {})
        roster = rules.get('roster')
        self.roster = [self.resolve(n) or clean(n) for n in roster] if roster else []
        self.tick_counts = rules.get('tick_counts')            # None = not yet decided
        self.blank_is_apologies = rules.get('blank_means_apologies', False)

    def resolve(self, name):
        return self.canonical.get(key(name))


def row_id(row):
    return 'p%sr%s' % (row.get('page', 1), row.get('row'))


def check_shape(read):
    problems = []
    if read.get('schema') != SCHEMA:
        problems.append('schema must be %r' % SCHEMA)
    rows = read.get('rows')
    if not isinstance(rows, list) or not rows:
        return problems + ['rows must be a non-empty list']
    seen = set()
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            problems.append('row %d is not an object' % i)
            continue
        rid = row_id(row)
        if row.get('row') is None:
            problems.append('row %d has no row number' % i)
        elif rid in seen:
            problems.append('%s appears twice in the reading' % rid)
        seen.add(rid)
        if row.get('mark') not in MARKS:
            problems.append('%s mark %r is not one of: %s' % (rid, row.get('mark'), ', '.join(sorted(MARKS))))
        if row.get('section') not in SECTIONS:
            problems.append('%s section %r is not one of: %s' % (rid, row.get('section'), ', '.join(SECTIONS)))
        if row.get('printed', True) and not clean(row.get('name')):
            problems.append('%s is a printed row with no name' % rid)
    return problems


def check_confirmations(confirm):
    problems, out = [], {}
    for rid, entry in confirm.items():
        if not isinstance(entry, dict):
            problems.append('confirmation %s must be an object' % rid)
            continue
        if entry.get('decision') not in DECISIONS:
            problems.append('confirmation %s decision must be one of: %s' % (rid, ', '.join(sorted(DECISIONS))))
        elif not clean(entry.get('by')):
            problems.append('confirmation %s has no "by": say who confirmed it' % rid)
        else:
            out[rid] = entry
    return problems, out


def match(read, register, confirm):
    """Return (people by category, blockers, warnings, notes)."""
    blockers, warnings, notes = [], [], []
    people = {c: [] for c in CATEGORIES}
    placed = {}                                   # canonical key -> row id
    on_sheet = set()                              # canonical keys of every printed row
    used = set()

    rows = read['rows']
    counted = read.get('printed_rows_counted')
    printed = [r for r in rows if r.get('printed', True)]
    if counted is None:
        blockers.append('the reading does not say how many printed rows the sheet has (printed_rows_counted)')
    elif counted != len(printed):
        blockers.append('the sheet has %s printed rows but %d were read: a row was skipped or invented'
                        % (counted, len(printed)))

    def place(category, name, rid, printed_title=''):
        canon = register.resolve(name) or clean(name)
        if key(canon) in placed:
            blockers.append('%s and %s both place %s: duplicate' % (placed[key(canon)], rid, canon))
            return
        placed[key(canon)] = rid
        title = register.titles.get(canon) or clean(printed_title)
        if category != 'Absent':
            people[category].append({'name': canon, 'title': title, 'row': rid})

    for row in rows:
        rid = row_id(row)
        name = clean(row.get('name'))
        mark = row['mark']
        is_printed = row.get('printed', True)
        attended_as = SECTIONS[row['section']]
        label = '%s %s' % (rid, name or '(no name)')
        if is_printed and name:
            on_sheet.add(key(register.resolve(name) or name))

        if rid in confirm:
            used.add(rid)
            entry = confirm[rid]
            if entry['decision'] == 'Exclude':
                notes.append('%s excluded, confirmed by %s' % (label, clean(entry['by'])))
                continue
            name = clean(entry.get('name')) or name
            if not name:
                blockers.append('%s confirmed as %s but no name was given' % (rid, entry['decision']))
                continue
            notes.append('%s -> %s, confirmed by %s' % (label, entry['decision'], clean(entry['by'])))
            place(entry['decision'], name, rid, row.get('title'))
            continue

        if not is_printed:
            blockers.append('%s: handwritten line (%s), confirm who and which category' % (label, mark))
            continue
        if mark in ('unclear', 'unreadable', 'struck'):
            why = {'unclear': 'unclear mark or scribble', 'unreadable': 'cannot be read (glare, blur, cropped)',
                   'struck': 'struck through'}[mark]
            blockers.append('%s: %s, confirm whether they attended' % (label, why))
            continue
        if mark == 'tick' and register.tick_counts is None:
            blockers.append('%s: tick, and the profile does not say whether a tick counts '
                            '(attendance.tick_counts)' % label)
            continue

        if register.resolve(name) is None:
            message = '%s: not in the committee register' % label
            if row['section'] == 'members':
                blockers.append(message + ', confirm the name')
                continue
            warnings.append(message)
        elif key(register.resolve(name)) != key(name):
            warnings.append('%s: printed spelling, register has %s' % (label, register.resolve(name)))

        if mark in ATTENDED or (mark == 'tick' and register.tick_counts):
            place(attended_as, name, rid, row.get('title'))
        elif row['section'] == 'members':
            if register.blank_is_apologies:
                place('Absent with Apologies', name, rid)
            else:
                blockers.append('%s: %s, decide apologies or absent' % (label, 'blank' if mark == 'blank'
                                                                         else 'tick not counted'))
        else:
            place('Absent', name, rid)   # an agency rep who did not sign is simply not listed

    for rid in sorted(set(confirm) - used):
        blockers.append('confirmation %s matches no row on the reading' % rid)

    for member in register.roster:
        if key(member) not in on_sheet:
            blockers.append('%s is on the expected list but not on the sheet' % member)

    return people, blockers, warnings, notes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('reading', help='sheet-read.json from the photo (schema %s)' % SCHEMA)
    parser.add_argument('--profile', required=True, help='committee-profile.json')
    parser.add_argument('--confirm', help='your decisions for flagged rows, keyed by row id (p1r5)')
    parser.add_argument('--out', help='where to write attendance.json; written only when nothing blocks')
    args = parser.parse_args(argv)

    read = load(args.reading, 'reading')
    register = Register(load(args.profile, 'profile'))
    problems = check_shape(read)
    confirm = {}
    if args.confirm:
        more, confirm = check_confirmations(load(args.confirm, 'confirmations'))
        problems += more
    if problems:
        print('READING REJECTED')
        for p in problems:
            print('  - ' + p)
        print('OVERALL VERDICT: FAIL')
        return 1

    people, blockers, warnings, notes = match(read, register, confirm)
    rows = read['rows']
    print('ROWS READ: %d (%d printed, %d handwritten)' % (
        len(rows), sum(1 for r in rows if r.get('printed', True)),
        sum(1 for r in rows if not r.get('printed', True))))
    for category in CATEGORIES:
        names = ', '.join(p['name'] for p in people[category]) or '-'
        print('%s (%d): %s' % (category, len(people[category]), names))
    for title, items in (('YOU MUST CONFIRM', blockers), ('WARNINGS', warnings), ('CONFIRMED BY YOU', notes)):
        if items:
            print(title)
            for item in items:
                print('  - ' + item)

    verdict = 'FAIL' if blockers else ('PASS WITH WARNINGS' if warnings else 'PASS')
    if args.out:
        if blockers:
            print('attendance.json NOT written: %d item(s) need you' % len(blockers))
        else:
            out = {c: [{'name': p['name'], 'title': p['title']} for p in people[c]] for c in CATEGORIES}
            with open(args.out, 'w', encoding='utf-8') as f:
                json.dump(out, f, indent=2)
                f.write('\n')
            print('wrote %s' % args.out)
    print('OVERALL VERDICT: %s' % verdict)
    return 1 if blockers else 0


if __name__ == '__main__':
    sys.exit(main())
