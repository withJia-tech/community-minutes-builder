#!/usr/bin/env python3
"""Stop hook: Claude may not finish a turn without mentioning open blockers.

When review/reconciliation.json (in the hook cwd, or CCC_MINUTES_OUTPUT_DIR)
has unresolved blocking findings, the first attempt to stop is blocked with a
reason telling Claude to report them and not to call the minutes ready. The
second attempt (stop_hook_active) always goes through, so this never loops.

This is a reminder, not a gate: on any error of its own it lets Claude stop.
The final-document gate (check_final_docx.py) is what refuses a final file.
"""
import json
import sys

from check_final_docx import RECONCILIATION, output_dir, read_reconciliation, unresolved_blockers


def main():
    try:
        payload = json.load(sys.stdin)
        if payload.get('stop_hook_active'):
            return 0
        report = read_reconciliation(output_dir(payload))
    except Exception:  # a reminder must never trap the session
        return 0
    if report is None:
        return 0
    blockers = unresolved_blockers(report)
    if not blockers:
        return 0
    listed = '; '.join('%s (%s): %s' % (f.get('id', '?'), f.get('location', '?'),
                                         f.get('what_changed', f.get('kind', '')))
                       for f in blockers[:5])
    reason = ('%s has %d unresolved blocking finding(s): %s. Before finishing, tell the user about '
              'them (details in %s) and do not describe the minutes as ready or final. Each one '
              'needs an answer recorded with review_resolve.py, with --evidence for a fact.'
              % (RECONCILIATION.as_posix(), len(blockers), listed,
                 RECONCILIATION.with_suffix('.md').as_posix()))
    print(json.dumps({'decision': 'block', 'reason': reason}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
