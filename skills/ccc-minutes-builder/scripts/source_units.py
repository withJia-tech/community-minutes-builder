#!/usr/bin/env python3
"""Cut a transcript, notes or a summary into numbered units, losing nothing.

Usage:
    python source_units.py meeting.vtt --out units.json
    python source_units.py notes.txt --kind notes --out units.json
    python source_units.py recap.txt --kind summary --out units.json

A unit is one transcript cue, or one paragraph or bullet of notes. Each gets
a stable id (U-001) and its place in the source (a time range, or line
numbers), so every point placed in the minutes can be traced back to it.
place_check.py then requires every unit to be placed or skipped with a
reason, so nothing is quietly dropped.

Kinds: transcript (.vtt, .srt, or .txt with [hh:mm:ss] lines), notes (the
secretary's own notes) and summary (an AI recap; every point placed from it
stays unverified until confirmed).
"""
import argparse
import json
import re
import sys
from pathlib import Path

from transcript_windows import TranscriptError, fmt_offset, load_transcript
import input_guard

SCHEMA = 'cmb.units/1'
BULLET = re.compile(r'^\s*(?:[-*•]|\d+[.)]|[a-z][.)])\s+')
STAMPED = re.compile(r'^\s*\[\d{1,2}:\d{2}(?::\d{2})?\]')


def note_units(text):
    """A unit is a paragraph, or a bullet with its indented continuation lines.

    A blank line, a new bullet, or an unindented line after a bullet starts a
    new unit."""
    units, current, in_bullet = [], None, False
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            current = None
            continue
        bullet = bool(BULLET.match(raw))
        if bullet or current is None or (in_bullet and not raw[:1].isspace()):
            current = {'line_from': number, 'line_to': number, 'text': line}
            units.append(current)
            in_bullet = bullet
        else:
            current['line_to'] = number
            current['text'] += ' ' + line
    return units


def transcript_units(path):
    units = []
    for cue in load_transcript(path):
        unit = {'from': fmt_offset(cue['start']), 'to': fmt_offset(cue['end']), 'text': cue['text']}
        if cue.get('speaker'):
            unit['speaker'] = cue['speaker']
        units.append(unit)
    return units


def guess_kind(path, text):
    if path.suffix.lower() in ('.vtt', '.srt'):
        return 'transcript'
    if path.suffix.lower() == '.txt' and any(STAMPED.match(l) for l in text.splitlines()[:5]):
        return 'transcript'
    return 'notes'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('source')
    parser.add_argument('--kind', choices=('transcript', 'notes', 'summary'))
    parser.add_argument('--out', required=True)
    args = parser.parse_args(argv)

    path = Path(args.source)
    try:
        text = input_guard.read_text(path, encoding='utf-8-sig')
    except (OSError, UnicodeDecodeError) as exc:
        print('cannot read %s: %s' % (path, exc))
        return 1
    kind = args.kind or guess_kind(path, text)
    try:
        units = transcript_units(path) if kind == 'transcript' else note_units(text)
    except TranscriptError as exc:
        print('TRANSCRIPT REJECTED: %s' % exc)
        return 1
    if not units:
        print('no text found in %s' % path.name)
        return 1
    if kind != 'transcript':
        # Nothing lost: every non-space character of the source is in some unit.
        squash = lambda s: re.sub(r'\s+', '', s)
        assert squash(text) == squash(''.join(u['text'] for u in units)), 'a line was lost'
    for i, unit in enumerate(units, 1):
        unit['id'] = 'U-%03d' % i
    out = {'schema': SCHEMA, 'source': path.name, 'kind': kind,
           'units': [dict(id=u.pop('id'), **u) for u in units]}
    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('%d units from %s (%s) -> %s' % (len(units), path.name, kind, args.out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
