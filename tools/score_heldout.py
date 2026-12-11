#!/usr/bin/env python3
"""Score one drafted set of minutes from the held-out evaluation.

    python tools/score_heldout.py draft.docx --approved approved.docx \
        --sources previous.docx notes.txt slides.pdf --forum ccmc \
        [--exemplars corpus/exemplars/ccmc]

Reports, for one meeting:

  sections   how many of the approved minutes' numbered top-level sections
             the draft also has (structure carried over without a forum file
             is what zero-shot is testing)
  invented   figures (3+ digits) in the draft that no source contains: the
             evidence boundary broken
  leaks      wording or figures copied from an example (tools/leak_check.py)
  open       [TBC] markers left for the secretary (counted, not penalised)

FAIL on any invented figure or leak. Exit 0 pass, 1 fail, 2 bad input.
"""
import argparse
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import leak_check as lc  # noqa: E402

SECTION = re.compile(r'^\s*(\d{1,2})\.?\s+([A-Za-z][^\n]{2,80})$', re.M)


def sections(text):
    """Top-level numbered headings, as {number: title words}."""
    found = {}
    for num, title in SECTION.findall(text):
        found.setdefault(int(num), ' '.join(lc.words(title)[:4]))
    return found


def score(draft, approved, sources, examples, allowed):
    want, have = sections(approved), sections(draft)
    matched = [n for n, t in want.items() if t and any(t in h or h in t for h in have.values() if h)]
    src_figs = set().union(*(lc.figures(s) for s in sources)) if sources else set()
    return {
        'sections': (len(matched), len(want)),
        'invented': sorted(lc.figures(draft) - src_figs),
        'leaks': lc.check(draft, sources, examples, allowed),
        'open': draft.count('[TBC'),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('draft', type=Path)
    ap.add_argument('--approved', type=Path, required=True)
    ap.add_argument('--sources', type=Path, nargs='+', required=True)
    ap.add_argument('--forum', help='committee type, to pick the forum file examples')
    ap.add_argument('--exemplars', type=Path)
    a = ap.parse_args(argv)
    paths = [a.draft, a.approved] + a.sources
    missing = [p for p in paths if not p.is_file()]
    if a.forum and not (lc.FORUMS / ('%s.md' % a.forum)).is_file():
        a.forum = None  # a committee type with no forum file: check every forum's examples
    if missing:
        for p in missing:
            print('ERROR  not found: %s' % p)
        return 2
    forum_texts, examples = lc.load_examples(a.forum, a.exemplars)
    r = score(lc.read_text(a.draft), lc.read_text(a.approved),
              [lc.read_text(p) for p in a.sources], examples, lc.allowed_patterns(forum_texts))
    got, want = r['sections']
    print('sections   %d of %d approved sections present' % (got, want))
    for fig in r['invented']:
        print('INVENTED   %s is in the draft but in no source' % fig)
    for name, kind, text in r['leaks']:
        print('LEAK       %s from %s: "%s"' % (kind, name, text))
    print('open       %d [TBC] marker(s)' % r['open'])
    failed = bool(r['invented'] or r['leaks'])
    print('HELD-OUT SCORE: %s' % ('FAIL' if failed else 'PASS'))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
