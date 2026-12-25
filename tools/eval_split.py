#!/usr/bin/env python3
"""Split the local evaluation set by committee and by secretariat.

    python tools/eval_split.py [--corpus corpus] [--seed 1] [--out corpus/eval/split.json]

Reads corpus/eval/<forum>/<secretariat>/<meeting>/ (a file directly inside a
secretariat folder counts as one meeting) and assigns every meeting to:

  dev                 tune the skill on these
  unseen-forum        a committee type with no forum file: runs zero-shot,
                      on the core rules and its own previous minutes only
  unseen-secretariat  a known committee type, written by a secretariat the
                      skill was never tuned on

Unseen forums are drawn only from committee types without a forum file, so
"zero-shot" is real rather than simulated. One secretariat per committee type
that has two or more is held out. The split is the same on every run for the
same files and seed. Fails (exit 1) if a file in eval/ is also in exemplars/.
The output lists paths and secretariat codes, so it stays in corpus/.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parent.parent
FORUMS = REPO / 'skills' / 'ccc-minutes-builder' / 'references' / 'forums'
TARGET = 0.2


def rank(seed, name):
    return hashlib.sha256(('%s:%s' % (seed, name)).encode()).hexdigest()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(folder):
    return [p for p in sorted(folder.rglob('*')) if p.is_file() and not p.name.startswith('.')]


def meetings(eval_dir):
    found = []
    for forum in sorted(p for p in eval_dir.iterdir() if p.is_dir()):
        for sec in sorted(p for p in forum.iterdir() if p.is_dir()):
            for item in sorted(sec.iterdir()):
                if item.name.startswith('.') or (item.is_dir() and not files(item)):
                    continue
                found.append({'forum': forum.name, 'secretariat': sec.name,
                              'meeting': str(item.relative_to(eval_dir))})
    return found


def split(found, with_file, seed):
    total = len(found)
    by_forum = {}
    for m in found:
        by_forum.setdefault(m['forum'], []).append(m)
    unseen_forums, held = [], 0
    if len(by_forum) >= 2:
        for forum in sorted((f for f in by_forum if f not in with_file), key=lambda f: rank(seed, f)):
            if held >= TARGET * total:
                break
            unseen_forums.append(forum)
            held += len(by_forum[forum])
    unseen_secs = set()
    for forum, ms in by_forum.items():
        secs = sorted({m['secretariat'] for m in ms})
        if forum not in unseen_forums and len(secs) >= 2:
            unseen_secs.add((forum, min(secs, key=lambda s: rank(seed, forum + '/' + s))))
    for m in found:
        if m['forum'] in unseen_forums:
            m['split'], m['mode'] = 'unseen-forum', 'zero-shot'
        else:
            m['split'] = 'unseen-secretariat' if (m['forum'], m['secretariat']) in unseen_secs else 'dev'
            m['mode'] = 'with-forum-file' if m['forum'] in with_file else 'zero-shot'
    return found


def warnings(found, with_file):
    out, total = [], len(found) or 1
    forums = {m['forum'] for m in found}
    if len(forums) < 4:
        out.append('only %d committee type(s); aim for 4 to 6' % len(forums))
    if not forums - with_file:
        out.append('every committee type has a forum file, so nothing can be tested zero-shot')
    for forum in sorted(forums):
        if len({m['secretariat'] for m in found if m['forum'] == forum}) < 2:
            out.append('%s has one secretariat, so it adds nothing to the unseen-secretariat test' % forum)
    for name in ('unseen-forum', 'unseen-secretariat'):
        share = sum(m['split'] == name for m in found) / total
        if not 0.1 <= share <= 0.35:
            out.append('%s holds %.0f%% of meetings; aim for about 20%%' % (name, 100 * share))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--corpus', type=Path, default=REPO / 'corpus')
    ap.add_argument('--seed', default='1')
    ap.add_argument('--out', type=Path, help='default: <corpus>/eval/split.json')
    a = ap.parse_args(argv)
    eval_dir, ex_dir = a.corpus / 'eval', a.corpus / 'exemplars'
    if not eval_dir.is_dir():
        print('ERROR  no eval folder at %s' % eval_dir)
        return 2
    seen = {digest(p): p for p in files(ex_dir)} if ex_dir.is_dir() else {}
    clashes = [(p, seen[digest(p)]) for p in files(eval_dir) if digest(p) in seen]
    for p, q in clashes:
        print('ERROR  %s is also an exemplar (%s): it cannot test generalisation' % (p, q))
    if clashes:
        return 1
    found = meetings(eval_dir)
    if not found:
        print('ERROR  no meetings under %s/<forum>/<secretariat>/' % eval_dir)
        return 2
    with_file = {p.stem for p in FORUMS.glob('*.md') if p.stem != 'index' and not p.stem.startswith('_')}
    result = split(found, with_file, a.seed)
    for w in warnings(result, with_file):
        print('WARN   ' + w)
    for name in ('dev', 'unseen-forum', 'unseen-secretariat'):
        group = [m for m in result if m['split'] == name]
        print('%-19s %3d meeting(s)  %s' % (name, len(group), ', '.join(sorted({m['forum'] for m in group}))))
    out = a.out or eval_dir / 'split.json'
    out.write_text(json.dumps({'schema': 'cmb.split/1', 'seed': a.seed, 'meetings': result}, indent=2))
    print('wrote  %s' % out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
