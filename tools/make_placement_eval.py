#!/usr/bin/env python3
"""Turn one finished set of minutes into a placement test with a hidden answer key.

    python tools/make_placement_eval.py minutes.txt --out-dir corpus/eval-jun/ [--seed 1]

minutes.txt is the text of approved minutes (for a PDF: pdftotext -layout
minutes.pdf minutes.txt). Every numbered row with content becomes one unit,
with its numbering, headings and Remarks word removed, and the units are
shuffled. The script writes:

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
REMARK = re.compile(r'\s{2,}(Info|Approved|All)\s*$')
MIN_WORDS = 6
MARKING = re.compile(r'^\s*(restricted|confidential|official(?:\s*\(closed\))?|sensitive.*|page \d+.*)\s*$', re.I)


def rows(text):
    """(number, text) for each numbered row, continuation lines joined."""
    out, current = [], None
    for line in text.splitlines():
        if MARKING.match(line):
            continue           # page header or footer, not content
        m = ROW.match(line)
        if m:
            current = [m.group(1), REMARK.sub('', m.group(2)).strip()]
            out.append(current)
        elif TOP.match(line) or not line.strip():
            current = None if TOP.match(line) else current
        elif current is not None and line.startswith(' '):
            current[1] += ' ' + REMARK.sub('', line).strip()
    return [(n, ' '.join(t.split())) for n, t in out]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('minutes')
    parser.add_argument('--out-dir', required=True)
    parser.add_argument('--seed', type=int, default=1)
    args = parser.parse_args(argv)

    text = Path(args.minutes).read_text(encoding='utf-8-sig')
    items = [(n, t) for n, t in rows(text) if len(t.split()) >= MIN_WORDS]
    if not items:
        print('no numbered rows with content found: is this pdftotext -layout output?')
        return 1
    random.Random(args.seed).shuffle(items)
    units, answer = [], {}
    for i, (number, words) in enumerate(items, 1):
        uid = 'U-%03d' % i
        units.append({'id': uid, 'line_from': i, 'line_to': i, 'text': words})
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
