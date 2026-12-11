#!/usr/bin/env python3
"""Score the model's placement of held-out minutes against the answer key.

    python tools/score_placement.py placed.json answer.json

placed.json is the output of `place_check.py --out`; answer.json comes from
make_placement_eval.py. A unit counts by the top-level section it was put
in (rule id "4.past" counts as section 4):

  CRITICAL  placed (the rules passed) but in the wrong section: a confident
            mistake a volunteer would not catch
  ERROR     skipped or left out: every unit of approved minutes is content
  handed    insufficient or failed: the model gave it to the human; this is
            the honest outcome and is counted, not penalised

Exit 0 only with no critical findings and no errors.
"""
import json
import sys


def top(section):
    return str(section or '').split('.')[0]


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    with open(argv[0], encoding='utf-8') as f:
        placed = json.load(f)
    with open(argv[1], encoding='utf-8') as f:
        answer = json.load(f)['section_of']
    seen, critical, handed, right = {}, [], [], 0
    for item in placed.get('items', []):
        for u in item.get('units') or []:
            seen[u] = item
    for u, truth in sorted(answer.items()):
        item = seen.get(u)
        if item is None:
            continue
        guess = top(item.get('section'))
        if item.get('status', '').startswith('placed'):
            if guess == truth:
                right += 1
            else:
                critical.append('%s placed in section %s, belongs in %s' % (u, guess or '-', truth))
        else:
            handed.append('%s %s (%s)' % (u, item.get('status'), 'right section' if guess == truth else
                                          'section %s, belongs in %s' % (guess or 'none', truth)))
    errors = ['%s was skipped or left out (belongs in %s)' % (u, answer[u]) for u in sorted(answer) if u not in seen]
    total = len(answer)
    print('PLACED CORRECTLY: %d of %d units' % (right, total))
    print('HANDED TO YOU: %d' % len(handed))
    for line in handed:
        print('  - ' + line)
    for title, items in (('CRITICAL', critical), ('ERROR', errors)):
        for line in items:
            print('%s  %s' % (title, line))
    print('VERDICT: %s' % ('FAIL' if critical or errors else 'PASS'))
    return 1 if critical or errors else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
