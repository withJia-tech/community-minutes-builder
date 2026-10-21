#!/usr/bin/env python3
"""Stop hook: Claude may not finish without mentioning open blockers.

When review/reconciliation.json (in the hook cwd, or CCC_MINUTES_OUTPUT_DIR)
has blocking findings with no recorded answer, the first attempt to stop is
blocked with a reason telling Claude to report them and not to call the
minutes ready. It reminds once per session and version of the report
(remembered in review/.stop-reminded), so unrelated turns are not
interrupted again and again. The second attempt in a turn
(stop_hook_active) always goes through, so this never loops.

This is a reminder, not a gate: on any error of its own it lets Claude stop.
The final-document gate (check_final_docx.py) is what refuses a final file.
"""
import hashlib
import json
import sys

from check_final_docx import (RECONCILIATION, output_dir, read_reconciliation, read_resolutions,
                              unresolved_blockers)

STATE = RECONCILIATION.parent / '.stop-reminded'


def main():
    try:
        payload = json.load(sys.stdin)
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
    print(json.dumps({'decision': 'block', 'reason': reason}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
