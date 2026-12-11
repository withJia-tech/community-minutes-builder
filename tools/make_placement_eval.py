#!/usr/bin/env python3
"""Turn one finished set of minutes into a placement test with a hidden answer key.

    python tools/make_placement_eval.py minutes.txt --out-dir corpus/eval-jun/ [--seed 1]

minutes.txt is the text of approved minutes (for a PDF: pdftotext -layout
minutes.pdf minutes.txt). Every numbered row with content becomes one unit,
with its numbering and headings removed, and the units are shuffled. The
Remarks column word (Info, Approved, All) is taken out of the text and kept
as the unit's "remark": in CCMC minutes that column is where an approval is
recorded. The script writes:

  units.json    what the model sees (schema cmb.units/1, kind notes)
  answer.json   the top-level section each unit came from; never show it
                to the model

Then have the model place units.json as references/placing.md says, and
score the result with tools/score_placement.py. Real minutes stay in the
gitignored corpus/ folder; so does everything this script writes.
"""
import argparse
import json
import random
import re
import sys
from pathlib import Path

ROW = re.compile(r'^\s*(\d{1,2}(?:\.\d{1,2}){1,3})\s{2,}(\S.*)$')
TOP = re.compile(r'^\s*\d{1,2}\s{2,}[A-Z][A-Z\'’&,() -]+$')
REMARK = re.compile(r'(\s+)(Info|Approved|All)\s*$')
HEADING = re.compile(r'\s(Remarks?)\s*$', re.I)
MIN_WORDS = 6
MARKING = re.compile(r'^\s*(restricted|confidential|official(?:\s*\(closed\))?|sensitive.*|page \d+.*)\s*$', re.I)


def remark_column(lines):
    """Where the Remarks column starts: its heading, or else the column most
    remark words start at when they stand clear of the text."""
    for line in lines:
        m = HEADING.search(line)
        if m and not line[:m.start()].strip():
            return m.start(1)
    starts = [m.start(2) for m in map(REMARK.search, lines) if m and len(m.group(1)) >= 2]
    return max(set(starts), key=starts.count) if starts else None


def split_remark(line, column):
    """(text, remark). A remark word at the end of a line is the remark when
    two or more spaces set it off, or when it starts in the Remarks column.
    pdftotext -layout leaves only one space when a long line runs up to the
    column, and the word would otherwise end up inside a sentence."""
    m = REMARK.search(line)
    if m and (len(m.group(1)) >= 2 or (column is not None and m.start(2) >= column - 3)):
        return line[:m.start()], m.group(2)
    return line, None


def rows(text):
    """(number, text, remark) for each numbered row, continuation lines joined.

    The remark comes from the Remarks column (Info, Approved or All) and is
    kept apart from the text, never left inside it."""
    lines = text.splitlines()
    column = remark_column(lines)
    out, current = [], None
    for line in lines:
        if MARKING.match(line):
            continue           # page header or footer, not content
        m = ROW.match(line)
        if m:
            body, remark = split_remark(line, column)
            current = [m.group(1), ROW.match(body).group(2).strip() if ROW.match(body) else '', remark]
            out.append(current)
        elif TOP.match(line) or not line.strip():
            current = None if TOP.match(line) else current
        elif current is not None and line.startswith(' '):
            body, remark = split_remark(line, column)
            current[1] += ' ' + body.strip()
            current[2] = current[2] or remark
    return [(n, ' '.join(t.split()), r) for n, t, r in out]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('minutes')
    parser.add_argument('--out-dir', required=True)
    parser.add_argument('--seed', type=int, default=1)
    args = parser.parse_args(argv)

    text = Path(args.minutes).read_text(encoding='utf-8-sig')
    items = [row for row in rows(text) if len(row[1].split()) >= MIN_WORDS]
    if not items:
        print('no numbered rows with content found: is this pdftotext -layout output?')
        return 1
    random.Random(args.seed).shuffle(items)
    units, answer = [], {}
    for i, (number, words, remark) in enumerate(items, 1):
        uid = 'U-%03d' % i
        unit = {'id': uid, 'line_from': i, 'line_to': i, 'text': words}
        if remark:
            unit['remark'] = remark    # the Remarks column, kept apart from the text
        units.append(unit)
        answer[uid] = number.split('.')[0]
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'units.json').write_text(json.dumps(
        {'schema': 'cmb.units/1', 'source': 'held-out minutes (shuffled)', 'kind': 'notes', 'units': units},
        indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    (out / 'answer.json').write_text(json.dumps(
        {'schema': 'cmb.answer/1', 'section_of': answer}, indent=2) + '\n', encoding='utf-8')
    print('%d units -> %s (answer key in answer.json: do not show it to the model)' % (len(units), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
