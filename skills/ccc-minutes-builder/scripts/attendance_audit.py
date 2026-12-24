#!/usr/bin/env python3
"""Compare a minutes attendance table with a confirmed evidence ledger.

Usage:
    python attendance_audit.py draft.docx --evidence attendance.json \
        [--profile committee-profile.json]

The evidence JSON maps the three attendance categories to people. Each person
may be a name string or an object with `name` and optional `title` fields.
The script reports category counts, missing or extra people, duplicates,
spelling/capitalisation differences, category conflicts and title conflicts.

Agreement is not confirmation: the minutes and the evidence can both carry
the same wrong name if both were copied from one mistaken source. With
--profile, names and titles are also checked against the approved register:
a known misspelling or an unapproved title blocks, and a name the register
does not know is a warning (PASS WITH WARNINGS).

A title in the minutes must be confirmed by something: the evidence, or the
approved register when the evidence gives no title. A title neither confirms
blocks, so an untitled evidence entry cannot let any title through.
"""
import argparse
import re
import sys
import zipfile

from lxml import etree

from facts import title_conflicts
import input_guard


W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
CATEGORIES = ('Present', 'Absent with Apologies', 'In Attendance')


def clean(value):
    return ' '.join(str(value or '').split())


def key(value):
    return clean(value).casefold()


def cell_text(cell):
    return clean(''.join(t.text or '' for t in cell.iter(W + 't')))


def load_tables(path):
    with input_guard.open_docx(path) as z:
        root = etree.fromstring(z.read('word/document.xml'), parser=etree.XMLParser(
            resolve_entities=False, no_network=True))
    return root.find(W + 'body').findall(W + 'tbl')


def attendance_rows(path):
    tables = load_tables(path)
    if not tables:
        raise ValueError('document contains no tables')
    category_keys = {key(c): c for c in CATEGORIES}
    best = None
    best_score = -1
    for table in tables:
        text = key(' '.join(cell_text(c) for c in table.iter(W + 'tc')))
        score = sum(1 for category in category_keys if category in text)
        if score > best_score:
            best, best_score = table, score
    if best_score < 2:
        raise ValueError('could not identify the attendance table by its category headings')

    current = None
    people = []
    for tr in best.findall(W + 'tr'):
        cells = [cell_text(c) for c in tr.findall(W + 'tc')]
        # Header rows are short and person rows have 4 cells, so only a short
        # row can be a category header. A title such as "Grassroots Adviser
        # (present today)" must not switch the category.
        if len(cells) < 4:
            row_text = key(' '.join(cells))
            matched = [label for label in CATEGORIES if key(label) in row_text]
            if matched:
                current = matched[0]
                continue
        if current is None or len(cells) < 4:
            continue
        title, name = cells[1], cells[3]
        if name:
            people.append({'name': name, 'title': title, 'category': current})
    return people


def evidence_rows(path):
    data = input_guard.load_json(path)
    if not isinstance(data, dict):
        raise ValueError('attendance evidence must be a JSON object')
    people = []
    for category in CATEGORIES:
        raw = data.get(category, [])
        if not isinstance(raw, list):
            raise ValueError('%s must be a list' % category)
        for person in raw:
            if isinstance(person, str):
                name, title = clean(person), ''
            elif isinstance(person, dict):
                name = clean(person.get('name'))
                title = clean(person.get('title'))
            else:
                raise ValueError('%s entries must be strings or objects' % category)
            if not name:
                raise ValueError('%s contains an entry without a name' % category)
            people.append({'name': name, 'title': title, 'category': category})
    return people


def index(people, side, blockers):
    out = {}
    for person in people:
        person_key = key(person['name'])
        if person_key in out:
            blockers.append('%s duplicates %r' % (side, person['name']))
        else:
            out[person_key] = person
    return out


def load_register(path):
    """Approved names from the committee profile: {name key: (name, titles)}
    and {alias key: approved name}. Fails closed on a malformed profile."""
    profile = input_guard.load_json(path)
    people = profile.get('people') if isinstance(profile, dict) else None
    if not isinstance(people, list):
        raise ValueError('the profile needs a "people" list to check attendance against')
    register, aliases = {}, {}
    for person in people:
        if not isinstance(person, dict) or not clean(person.get('name')):
            raise ValueError('each profile person needs a name')
        titles, known_wrong = person.get('titles', []), person.get('aliases', [])
        if not isinstance(titles, list) or not isinstance(known_wrong, list):
            raise ValueError('titles and aliases must be lists for %s' % person['name'])
        name = clean(person['name'])
        register[key(name)] = (name, [clean(t) for t in titles if clean(t)])
        for alias in known_wrong:
            aliases[key(alias)] = name
    return register, aliases


def register_findings(people, register, aliases):
    """The minutes and the evidence can agree and both be wrong. Check the
    names and titles in the minutes against the approved register."""
    blockers, warnings = [], []
    for person in people:
        person_key = key(person['name'])
        if person_key not in register and person_key in aliases:
            blockers.append('%r is a known misspelling in the approved register; the approved '
                            'name is %r' % (person['name'], aliases[person_key]))
        elif person_key not in register:
            warnings.append('%r is not in the approved register; confirm the spelling and title'
                            % person['name'])
        else:
            _, titles = register[person_key]
            if title_conflicts(clean(person['title']), titles):
                blockers.append('%r has title %r, which is not an approved title (%s)'
                                % (person['name'], person['title'], ', '.join(titles)))
    return blockers, warnings


def unconfirmed_title(person, register):
    """A blocker when no source confirms the minutes' title for `person`,
    whose evidence entry gives no title; None when the register confirms it.

    A title the register rejects is already reported by register_findings."""
    title = clean(person['title'])
    if register is None:
        return ('%r has title %r in the minutes, but the evidence gives no title and no '
                '--profile was given to confirm it' % (person['name'], title))
    approved = register[0].get(key(person['name']))
    titles = approved[1] if approved else []
    if any(key(t) == key(title) for t in titles) or title_conflicts(title, titles):
        return None
    return ('%r has title %r in the minutes, but neither the evidence nor the approved '
            'register confirms it' % (person['name'], title))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('docx')
    ap.add_argument('--evidence', required=True,
                    help='confirmed attendance JSON extracted from the current source')
    ap.add_argument('--profile', help='committee profile: also check names and titles against '
                                      'the approved register')
    a = ap.parse_args()

    blockers, warnings = [], []
    try:
        actual_people = attendance_rows(a.docx)
        expected_people = evidence_rows(a.evidence)
        register = load_register(a.profile) if a.profile else None
    except (OSError, ValueError, zipfile.BadZipFile, etree.XMLSyntaxError) as exc:
        print('OVERALL VERDICT: FAIL')
        print('BLOCKER  %s' % exc)
        return 1
    if register is not None:
        blockers, warnings = register_findings(actual_people, *register)

    actual = index(actual_people, 'minutes', blockers)
    expected = index(expected_people, 'evidence', blockers)

    print('| Category | Evidence | Minutes |')
    print('|---|---:|---:|')
    for category in CATEGORIES:
        want = sum(1 for p in expected_people if p['category'] == category)
        got = sum(1 for p in actual_people if p['category'] == category)
        print('| %s | %d | %d |' % (category, want, got))
        if want != got:
            blockers.append('%s count is %d in evidence but %d in minutes' %
                            (category, want, got))

    for person_key, want in expected.items():
        got = actual.get(person_key)
        if got is None:
            blockers.append('%r is in evidence but missing from minutes' % want['name'])
            continue
        if got['name'] != want['name']:
            blockers.append('minutes spell or capitalise %r as %r' %
                            (want['name'], got['name']))
        if got['category'] != want['category']:
            blockers.append('%r is %s in evidence but %s in minutes' %
                            (want['name'], want['category'], got['category']))
        if want['title'] and clean(got['title']) != want['title']:
            blockers.append('%r has title %r in evidence but %r in minutes' %
                            (want['name'], want['title'], got['title']))
        elif not want['title'] and clean(got['title']):
            unconfirmed = unconfirmed_title(got, register)
            if unconfirmed:
                blockers.append(unconfirmed)

    for person_key, got in actual.items():
        if person_key not in expected:
            blockers.append('%r appears in minutes but not in attendance evidence' %
                            got['name'])

    if blockers:
        print('\nOVERALL VERDICT: FAIL')
        for item in blockers:
            print('BLOCKER  %s' % item)
        for item in warnings:
            print('WARN  %s' % item)
        return 1
    if warnings:
        print('\nOVERALL VERDICT: PASS WITH WARNINGS')
        for item in warnings:
            print('WARN  %s' % item)
        return 0
    print('\nOVERALL VERDICT: PASS')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
