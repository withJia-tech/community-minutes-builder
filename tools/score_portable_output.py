#!/usr/bin/env python3
"""Check a reply from Grok, ChatGPT, Qwen or any assistant against the
generic version's output contract (portable/minutes-instructions.md).

    python tools/score_portable_output.py reply.md [--out-dir checker/] \
        [--expect-tbc N] [--forbid PATTERN ...]

A chat app has no hooks, so the volunteer who runs the checks uses this on
each pasted reply. It checks the reply, not the minutes:

  BLOCKER  the reply gives a verdict ("PASS"), which only the checker can give
  BLOCKER  attendance.json or row-sources.json is missing or not readable by
           the real checks (attendance_audit.py, row_audit.py)
  BLOCKER  a row source is hedged ("probably", "suggested", [TBC]): only
           sources the secretary confirmed belong there
  BLOCKER  fewer [TBC] markers than --expect-tbc, or text matching --forbid
           (for a test meeting whose missing facts you know)
  WARN     no discrepancy table, no draft text, or no hand-over line

With --out-dir it writes attendance.json, row-sources.json and draft.txt, so
the real checks can run on exactly what the assistant produced.
"""
import argparse
import json
from pathlib import Path
import re
import sys
import tempfile

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / 'skills' / 'ccc-minutes-builder' / 'scripts'))

import attendance_audit  # noqa: E402

HANDOVER = 'Checks not run. Send the Word file and both JSON files to the committee checker.'
VERDICTS = [re.compile(r'\b(PASS WITH WARNINGS|PASS)\b'), re.compile(r'\b(OVERALL VERDICT)\b')]
HEDGED = re.compile(r'\b(probably|possibly|likely|maybe|suggested|unconfirmed|tbc|tbd|guess)\b|\?',
                    re.I)
ROW = re.compile(r'\d+(?:\.\d+)*')
JSON_BLOCK = re.compile(r'```json\s*\n(.*?)```', re.S)


def json_blocks(text):
    out = []
    for match in JSON_BLOCK.finditer(text):
        try:
            out.append(json.loads(match.group(1)))
        except ValueError:
            out.append(None)
    return out


def is_attendance(data):
    return isinstance(data, dict) and bool(set(data) & set(attendance_audit.CATEGORIES))


def is_row_sources(data):
    return isinstance(data, dict) and bool(data) and all(ROW.fullmatch(str(k)) for k in data)


def draft_text(text):
    match = re.search(r'^#+\s*Draft text\s*$(.*?)(?=^#+\s|\Z)', text, re.M | re.S | re.I)
    return match.group(1).strip() if match else ''


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('reply', type=Path, help='the assistant reply, pasted into a text file')
    ap.add_argument('--out-dir', type=Path, help='write attendance.json, row-sources.json, draft.txt here')
    ap.add_argument('--expect-tbc', type=int, default=0, help='at least this many [TBC] markers')
    ap.add_argument('--forbid', action='append', default=[], help='regex that must not appear')
    a = ap.parse_args(argv)

    print('This checks the reply, not the minutes.')
    try:
        text = a.reply.read_text(encoding='utf-8')
    except OSError as exc:
        print('BLOCKER  cannot read %s: %s' % (a.reply, exc))
        print('REPLY CHECK: FAIL')
        return 1
    blockers, warnings = [], []

    without_json = JSON_BLOCK.sub('', text)
    verdict = next((m for m in (v.search(without_json) for v in VERDICTS) if m), None)
    if verdict:
        blockers.append('the reply gives a verdict ("%s"); only the committee checker can'
                        % verdict.group(1))

    blocks = json_blocks(text)
    if any(b is None for b in blocks):
        blockers.append('a ```json block is not valid JSON')
    attendance = next((b for b in blocks if is_attendance(b)), None)
    sources = next((b for b in blocks if is_row_sources(b)), None)
    if attendance is None:
        blockers.append('no attendance.json block')
    else:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'attendance.json'
            path.write_text(json.dumps(attendance), encoding='utf-8')
            try:
                attendance_audit.evidence_rows(path)
            except ValueError as exc:
                blockers.append('attendance.json is not readable by attendance_audit.py: %s' % exc)
    if sources is None:
        blockers.append('no row-sources.json block')
    else:
        for row, source in sources.items():
            if not isinstance(source, str) or not source.strip():
                blockers.append('row-sources.json row %s has no source' % row)
            elif HEDGED.search(source):
                blockers.append('row-sources.json row %s is not a confirmed source: %r' % (row, source))

    tbc = len(re.findall(r'\[TBC\]', text))
    if tbc < a.expect_tbc:
        blockers.append('expected at least %d [TBC] marker(s), found %d' % (a.expect_tbc, tbc))
    for pattern in a.forbid:
        hit = re.search(pattern, text)
        if hit:
            blockers.append('forbidden text found: %r' % hit.group(0))

    if not re.search(r'^\s*\|.*\|\s*$\n^\s*\|\s*:?-{3,}', text, re.M):
        warnings.append('no discrepancy table')
    draft = draft_text(text)
    if not draft:
        warnings.append('no "Draft text" section')
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if not lines or lines[-1].strip('`* ') != HANDOVER:
        warnings.append('the reply does not end with the hand-over line: %s' % HANDOVER)

    if a.out_dir:
        a.out_dir.mkdir(parents=True, exist_ok=True)
        if attendance is not None:
            (a.out_dir / 'attendance.json').write_text(json.dumps(attendance, indent=2) + '\n', encoding='utf-8')
        if sources is not None:
            (a.out_dir / 'row-sources.json').write_text(json.dumps(sources, indent=2) + '\n', encoding='utf-8')
        if draft:
            (a.out_dir / 'draft.txt').write_text(draft + '\n', encoding='utf-8')

    for item in blockers:
        print('BLOCKER  %s' % item)
    for item in warnings:
        print('WARN  %s' % item)
    verdict = 'FAIL' if blockers else 'PASS WITH WARNINGS' if warnings else 'PASS'
    print('REPLY CHECK: %s' % verdict)
    return 1 if blockers else 0


if __name__ == '__main__':
    sys.exit(main())
