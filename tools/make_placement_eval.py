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
MARKING = re.compile(r'^\s*(restricted|confidential|official(?:\s*\(closed\))?'
                     r'|sensitive.*|page \d+.*)\s*$', re.I)
REMARK = re.compile(r'(?P<gap>\s+)(?P<word>Info|Approved|All)\s*$')
REMARKS_HEADING = re.compile(r'^\s+(?P<word>Remarks?)\s*$', re.I)
MIN_WORDS = 6
MIN_GAP = 2         # spaces that set a remark clear of the text
COLUMN_SLACK = 3    # how far left of the column a remark word may start


def remark_column(lines):
    """Return where the Remarks column starts, or None if there is none.

    Use the column's heading if there is one; otherwise the place most
    remark words start when they stand clear of the text.
    """
    for line in lines:
        heading = REMARKS_HEADING.match(line)
        if heading:
            return heading.start('word')
    starts = [m.start('word') for m in map(REMARK.search, lines)
              if m and len(m.group('gap')) >= MIN_GAP]
    return max(set(starts), key=starts.count) if starts else None


def split_remark(line, column):
    """Return (text, remark) for one line; remark is None if there is none.

    A remark word at the end of a line is the remark when it stands clear of
    the text or starts in the Remarks column. pdftotext -layout leaves only
    one space when a long line runs up to the column (failures.md, 16).
    """
    m = REMARK.search(line)
    if not m:
        return line, None
    clear = len(m.group('gap')) >= MIN_GAP
    in_column = column is not None and m.start('word') >= column - COLUMN_SLACK
    if clear or in_column:
        return line[:m.start()], m.group('word')
    return line, None


def rows(text):
    """Return (number, text, remark) for each numbered row.

    Continuation lines are joined to their row. The remark (Info, Approved
    or All) is kept apart from the text, never left inside it.
    """
    lines = text.splitlines()
    column = remark_column(lines)
    out = []
    for line in lines:
        if MARKING.match(line) or not line.strip():
            continue                    # page marking or blank line
        if TOP.match(line):
            out.append(None)            # a section heading ends the row
            continue
        body, remark = split_remark(line, column)
        row = ROW.match(line)
        if row:
            out.append([row.group(1), body[row.start(2):], remark])
        elif out and out[-1] and line.startswith(' '):
            out[-1][1] += ' ' + body
            out[-1][2] = out[-1][2] or remark
    return [(number, ' '.join(words.split()), remark)
            for number, words, remark in filter(None, out)]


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
