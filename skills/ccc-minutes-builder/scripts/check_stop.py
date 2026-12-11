#!/usr/bin/env python3
"""Stop hook: Claude may not end its turn while a final*.docx is unsafe.

PostToolUse can only complain after a file is written. A Stop hook that
exits 2 is a real block: Claude Code refuses to end the turn and hands the
stderr text back to Claude as the reason to keep working. So a session can
never finish with "your minutes are ready" next to a final that still says
[TBC].

There is always a way out that needs no new facts: rename the file back to a
draft (for example final.docx -> draft.docx) and tell the user what is
missing. That is why blocking on a dirty final cannot trap the session.

If the gate cannot run at all (bad payload, missing folder, missing
packages), the first stop is blocked so Claude reports it. On the retry
(stop_hook_active is true) the stop is allowed with a warning, because
Claude cannot repair a broken hook and would otherwise loop.
"""
import json
import sys

from check_final_docx import ScopeError, report, scan

PROG = 'check_stop'


def note(message):
    print('%s: %s' % (PROG, message), file=sys.stderr)


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError as exc:
        note('cannot read hook input (%s); final-document gate not run' % exc)
        return 2

    retry = isinstance(payload, dict) and payload.get('stop_hook_active') is True
    try:
        problems = scan(payload)
    except (ScopeError, ImportError) as exc:
        if retry:
            note('gate still cannot run (%s); allowing stop. Tell the user the '
                 'final-document check did not run.' % exc)
            return 0
        note('final-document gate cannot run (%s). Do not describe any '
             'final*.docx as signature-ready; tell the user the check did '
             'not run.' % exc)
        return 2

    if not problems:
        return 0
    note('BLOCKED: do not finish while these final files are unsafe to sign:')
    report(problems, PROG)
    note('Either resolve every marker from the source records, or rename the '
         'file back to a draft (e.g. draft.docx) and list for the user what '
         'is still missing. Do not invent the missing facts.')
    return 2


if __name__ == '__main__':
    sys.exit(main())
