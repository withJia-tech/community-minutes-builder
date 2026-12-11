#!/usr/bin/env python3
"""Stop hook: Claude may not finish while a final is unsafe, or without
mentioning open blockers.

Gate. If any final*.docx in scope is unsafe in itself (unresolved markers,
Word comments, damaged or unsupported file), the stop is blocked every time,
including on the retry. That cannot trap the session: renaming
the file back to a draft always clears it, and needs no invented facts.
Open reconciliation findings are left to the reminder below, because they
wait on a person's answer and should not interrupt every later turn.
If the gate cannot run (bad input, missing folder or packages), it stays out
of the way; the PostToolUse hook already fails closed on those.

Reminder.
When review/reconciliation.json (in the hook cwd, or CCC_MINUTES_OUTPUT_DIR)
has blocking findings with no recorded answer, the first attempt to stop is
blocked with a reason telling Claude to report them and not to call the
minutes ready. It reminds once per session and version of the report
(remembered in review/.stop-reminded), so unrelated turns are not
interrupted again and again. The second attempt in a turn
(stop_hook_active) always goes through, so this never loops.

The reminder is not a gate: on any error of its own it lets Claude stop.
"""
import hashlib
import json
import sys

from check_final_docx import (RECONCILIATION, output_dir, read_reconciliation, read_resolutions,
                              scan, unresolved_blockers)

STATE = RECONCILIATION.parent / '.stop-reminded'


def unsafe_finals(payload):
    """Problems with finals in scope; empty when clean or when the gate cannot run."""
    try:
        return scan(payload, reconcile=False)
    except Exception:
        return []


def block(reason):
    print(json.dumps({'decision': 'block', 'reason': reason}))
    return 0


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    problems = unsafe_finals(payload)
    if problems:
        listed = '; '.join('%s: %s' % p for p in problems[:5])
        return block('Do not finish: these final files are not safe to sign: %s. Resolve every '
                     'item from the source records, or rename the file back to a draft (for '
                     'example draft.docx) and tell the user what is still missing. Never invent '
                     'a fact or strip a marker to get past this.' % listed)
    try:
        if payload.get('stop_hook_active'):
            return 0
        target = output_dir(payload)
        report = read_reconciliation(target)
        if report is None:
            return 0
        blockers = unresolved_blockers(report, read_resolutions(target))
        if not blockers:
            return 0
        stamp = {'session': str(payload.get('session_id', '')),
                 'report': hashlib.sha256((target / RECONCILIATION).read_bytes()).hexdigest()}
        state = target / STATE
        try:
            if json.loads(state.read_text(encoding='utf-8')) == stamp:
                return 0  # already reminded in this session about this report
        except (OSError, ValueError):
            pass
        try:
            state.write_text(json.dumps(stamp), encoding='utf-8')
        except OSError:
            pass  # remind anyway
    except Exception:  # a reminder must never trap the session
        return 0
    listed = '; '.join('%s (%s): %s' % (f.get('id', '?'), f.get('location', '?'),
                                         f.get('what_changed', f.get('kind', '')))
                       for f in blockers[:5])
    reason = ('%s has %d unresolved blocking finding(s): %s. Before finishing, tell the user about '
              'them (details in %s) and do not describe the minutes as ready or final. Each one '
              'needs an answer recorded with review_resolve.py, with --evidence for a fact.'
              % (RECONCILIATION.as_posix(), len(blockers), listed,
                 RECONCILIATION.with_suffix('.md').as_posix()))
    return block(reason)


if __name__ == '__main__':
    sys.exit(main())
