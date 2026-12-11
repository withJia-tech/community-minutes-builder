#!/usr/bin/env python3
"""One line per stage, so a run can be traced and the failing stage found.

Run any check through it:
    python run_log.py run attendance_match.py sheet-read.json --profile p.json --out attendance.json

Record a step the model or the secretary did (no script to run):
    python run_log.py note --stage "1 Read sheet" --by model --output sheet-read.json
    python run_log.py note --stage "4 Confirm flags" --by "Secretary" --output confirmations.json

Show the run, with the first failure called out:
    python run_log.py show

`run` passes the script's output through unchanged, saves it whole under
run-log/ and appends one line to run-log.jsonl: when, the stage, who did it,
each input and output file with a short fingerprint (so you can tell later
whether a file changed), the verdict, the exit code and the counts the
script printed. The log line holds no names or meeting content; the saved
output under run-log/ does, so both stay in the secretary's working folder
and are gitignored.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGES = {
    'preflight.py': '0 Preflight',
    'score_sheet_read.py': '1 Score the sheet reading',
    'attendance_match.py': '4 Match expected list',
    'transcript_windows.py': '3 Transcript windows',
    'source_units.py': '3 Cut source into units',
    'place_check.py': '5 Place each chunk',
    'attendance_audit.py': '8 Check attendance',
    'lint_minutes.py': '8 Lint',
    'row_audit.py': '8 Row audit',
    'reconcile_docx.py': '9 Reconcile Word edits',
}
VERDICT = re.compile(r'VERDICT:\s*(PASS WITH WARNINGS|PASS|FAIL)')
COUNT_GROUP = re.compile(r'^([A-Z][A-Z ,\'-]*[A-Z])\s*\((\d+)\)')
COUNT_LINE = re.compile(r'^([A-Z][A-Z ]*[A-Z]):\s*(\d+)(?:\s+of\s+(\d+))?')
BARE = re.compile(r'^[A-Z][A-Z ]+[A-Z]$')
OUT_FLAGS = {'--out', '--out-dir', '--output'}


def fingerprint(path):
    p = Path(path)
    if not p.is_file():
        return None
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12]


def files(paths):
    return [{'file': str(p), 'sha': fingerprint(p)} for p in paths if fingerprint(p)]


def counts(text):
    """Numbers the script printed: "PLACED (4)", "ROWS READ: 11", "PLACED CORRECTLY: 3 of 4",
    and the number of "  - " items under a bare heading such as "YOU MUST CONFIRM"."""
    found, heading = {}, None
    for raw in text.splitlines():
        line = raw.strip()
        m = COUNT_GROUP.match(line) or COUNT_LINE.match(line)
        if m:
            heading = None
            found[m.group(1).strip().lower()] = int(m.group(2)) if not (m.lastindex == 3 and m.group(3)) \
                else '%s of %s' % (m.group(2), m.group(3))
        elif BARE.match(line):
            heading = line.lower()
            found.setdefault(heading, 0)
        elif heading and raw.startswith('  - '):
            found[heading] += 1
        elif line:
            heading = None
    return found


def append(log, entry):
    entry = dict({'at': datetime.now().isoformat(timespec='seconds')}, **entry)
    with open(log, 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')
    return entry


def lines(log):
    if not Path(log).is_file():
        return []
    with open(log, encoding='utf-8') as f:
        return [json.loads(l) for l in f if l.strip()]


def cmd_run(args):
    script = Path(args.script)
    if not script.is_file():
        script = HERE / args.script
    if not script.is_file():
        print('no such script: %s' % args.script)
        return 2
    rest = args.args
    outs = [rest[i + 1] for i, a in enumerate(rest[:-1]) if a in OUT_FLAGS]
    ins = [a for a in rest if not a.startswith('-') and a not in outs and Path(a).is_file()]
    result = subprocess.run([sys.executable, str(script)] + rest, capture_output=True, text=True)
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    found = VERDICT.findall(result.stdout)
    verdict = found[-1] if found else ('OK' if result.returncode == 0 else 'ERROR')
    number = len(lines(args.log)) + 1
    saved = Path(args.log).with_suffix('') / ('%03d-%s.txt' % (number, script.stem))
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_text(result.stdout + result.stderr, encoding='utf-8')
    append(args.log, {'n': number, 'stage': args.stage or STAGES.get(script.name, script.name),
                      'by': 'script', 'tool': script.name, 'inputs': files(ins),
                      'outputs': files(outs), 'verdict': verdict, 'exit': result.returncode,
                      'counts': counts(result.stdout), 'detail': str(saved)})
    return result.returncode


def cmd_note(args):
    number = len(lines(args.log)) + 1
    entry = {'n': number, 'stage': args.stage, 'by': args.by, 'tool': args.tool or '',
             'inputs': files(args.input or []), 'outputs': files(args.output or []),
             'verdict': args.verdict, 'exit': None, 'counts': {}, 'detail': args.detail or ''}
    missing = [p for p in (args.output or []) if not fingerprint(p)]
    if missing:
        print('output not found: %s' % ', '.join(missing))
        return 1
    append(args.log, entry)
    print('logged %d: %s' % (number, args.stage))
    return 0


def cmd_show(args):
    entries = lines(args.log)
    if not entries:
        print('no run log at %s' % args.log)
        return 1
    seen = {}
    first_fail = None
    for e in entries:
        count_text = ', '.join('%s %s' % (k, v) for k, v in e.get('counts', {}).items())
        print('%3s  %s  %-28s %-8s %-19s %s' % (e['n'], e['at'][11:16], e['stage'][:28], e['by'][:8],
                                               e['verdict'], count_text))
        for f in e.get('inputs', []):
            if f['file'] in seen and seen[f['file']] != f['sha']:
                print('     ! %s changed since step %s used it' % (f['file'], seen[f['file'] + '#n']))
        for f in e.get('inputs', []) + e.get('outputs', []):
            seen[f['file']], seen[f['file'] + '#n'] = f['sha'], e['n']
        if first_fail is None and e['verdict'] in ('FAIL', 'ERROR'):
            first_fail = e
    if first_fail:
        print('\nFIRST FAILURE: step %s, %s (%s). Full output: %s'
              % (first_fail['n'], first_fail['stage'], first_fail['tool'], first_fail['detail']))
    else:
        print('\nNo failures logged.')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--log', default=os.environ.get('CMB_RUN_LOG', 'run-log.jsonl'))
    sub = parser.add_subparsers(dest='cmd', required=True)
    run = sub.add_parser('run', help='run a check and log it')
    run.add_argument('--stage', help='override the stage name')
    run.add_argument('script')
    run.add_argument('args', nargs=argparse.REMAINDER)
    note = sub.add_parser('note', help='log a step done by the model or a person')
    note.add_argument('--stage', required=True)
    note.add_argument('--by', required=True, help='"model", or the name of who confirmed')
    note.add_argument('--tool')
    note.add_argument('--input', action='append')
    note.add_argument('--output', action='append')
    note.add_argument('--verdict', default='DONE')
    note.add_argument('--detail')
    sub.add_parser('show', help='print the run, one line per stage')
    args = parser.parse_args(argv)
    return {'run': cmd_run, 'note': cmd_note, 'show': cmd_show}[args.cmd](args)


if __name__ == '__main__':
    sys.exit(main())
