#!/usr/bin/env python3
"""Flag minutes text copied from an example instead of from this meeting's records.

    python tools/leak_check.py draft.docx --sources previous.docx notes.txt \
        [--exemplars corpus/exemplars/ccmc] [--forum ccmc] [-n 8]

A leak is a run of N or more words (default 8), or a figure, that appears in
an example and in the output but NOT in this meeting's own sources. Text the
sources contain is never a leak: a committee's standing wording repeated from
its own previous minutes is correct. The examples checked are:

- the `## Examples` section of every forum file in the skill (or only
  `--forum`), always; and
- any `.docx`, `.pdf`, `.txt` or `.md` file under `--exemplars`, such as the
  real minutes kept in the git-ignored corpus/.

Phrases under a forum file's `## Standing wording` are allowed; `<...>` in
one matches a few words. Exit status: 0 clean, 1 leak found, 2 bad input.
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import zipfile

from lxml import etree

REPO = Path(__file__).resolve().parent.parent
FORUMS = REPO / 'skills' / 'ccc-minutes-builder' / 'references' / 'forums'
sys.path.insert(0, str(REPO / 'skills' / 'ccc-minutes-builder' / 'scripts'))
import input_guard  # noqa: E402

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
SUFFIXES = ('.docx', '.pdf', '.txt', '.md')
WORD = re.compile(r"[a-z0-9]+(?:['’.,][a-z0-9]+)*")
FIGURE = re.compile(r'\$?\d[\d,]*(?:\.\d+)?%?')
PARSER = etree.XMLParser(resolve_entities=False, no_network=True)


def read_text(path):
    """Read a source the same guarded way the skill's scripts do (failure 15):
    size and archive checks first, no entity expansion, a time limit on pdftotext."""
    path = Path(path)
    if path.suffix == '.docx':
        with input_guard.open_docx(path) as z:
            root = etree.fromstring(z.read('word/document.xml'), parser=PARSER)
        return '\n'.join(''.join(t.text or '' for t in p.iter(W + 't'))
                         for p in root.iter(W + 'p'))
    if path.suffix == '.pdf':
        input_guard.check_pdf(path)
        return subprocess.run(['pdftotext', '-layout', str(path.resolve()), '-'], check=True,
                              capture_output=True, text=True,
                              timeout=input_guard.SUBPROCESS_TIMEOUT).stdout
    return input_guard.read_text(path)


def section(markdown, heading):
    m = re.search(r'^## %s\s*\n(.*?)(?=^## |\Z)' % re.escape(heading), markdown, re.M | re.S)
    return m.group(1) if m else ''


def words(text):
    return WORD.findall(text.lower().replace('’', "'"))


def ngrams(tokens, n):
    return {tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def figures(text):
    # Only figures specific enough to identify a meeting: three or more digits.
    return {f.rstrip('.,') for f in FIGURE.findall(text) if sum(c.isdigit() for c in f) >= 3}


def allowed_patterns(forum_texts):
    pats = []
    for text in forum_texts:
        for line in section(text, 'Standing wording').splitlines():
            m = re.match(r'\s*-\s*"(.+)"\s*$', line)
            if m:
                parts = re.split(r'<[^>]*>', m.group(1))
                pats.append(re.compile(r'\S+(?:\s+\S+){0,5}?'.join(re.escape(p) for p in parts),
                                       re.I))
    return pats


def load_examples(forum, exemplar_dir):
    names = [FORUMS / ('%s.md' % forum)] if forum else sorted(
        p for p in FORUMS.glob('*.md') if p.name != 'index.md' and not p.name.startswith('_'))
    forum_texts, examples = [], []
    for path in names:
        text = path.read_text(encoding='utf-8')
        forum_texts.append(text)
        examples.append(('%s (examples)' % path.name, section(text, 'Examples')))
    if exemplar_dir:
        for path in sorted(Path(exemplar_dir).rglob('*')):
            if path.is_file() and path.suffix in SUFFIXES:
                examples.append((str(path), read_text(path)))
    return forum_texts, examples


def check(output_text, source_texts, examples, allowed=(), n=8):
    """Return a list of (example name, kind, text) leaks."""
    for pat in allowed:
        output_text = pat.sub(' qqallowedqq ', output_text)  # breaks runs across it
    out_tokens = words(output_text)
    out_grams = ngrams(out_tokens, n)
    src_grams, src_figs = set(), set()
    for text in source_texts:
        src_grams |= ngrams(words(text), n)
        src_figs |= figures(text)
    out_figs = figures(output_text)
    leaks = []
    for name, text in examples:
        shared = (out_grams & ngrams(words(text), n)) - src_grams
        # Merge overlapping n-grams into the longest copied runs, in output order.
        run, runs = [], []
        for i in range(len(out_tokens) - n + 1):
            if tuple(out_tokens[i:i + n]) in shared:
                run = run or [i]
                run[1:] = [i + n]
            elif run:
                runs.append(run)
                run = []
        if run:
            runs.append(run)
        for start, end in runs:
            leaks.append((name, 'words', ' '.join(out_tokens[start:end])))
        for fig in sorted((out_figs & figures(text)) - src_figs):
            leaks.append((name, 'figure', fig))
    return leaks


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('output', type=Path, help='the drafted minutes (.docx, .md or .txt)')
    ap.add_argument('--sources', type=Path, nargs='*', default=[],
                    help="this meeting's own records: previous minutes, notes, slides")
    ap.add_argument('--exemplars', type=Path, help='folder of example minutes, e.g. corpus/exemplars/ccmc')
    ap.add_argument('--forum', help='check only this forum file, e.g. ccmc')
    ap.add_argument('-n', type=int, default=8, help='shortest copied run that counts (words)')
    a = ap.parse_args(argv)
    paths = [a.output] + list(a.sources)
    missing = [p for p in paths if not p.is_file()]
    if a.exemplars and not a.exemplars.is_dir():
        missing.append(a.exemplars)
    if a.forum and not (FORUMS / ('%s.md' % a.forum)).is_file():
        missing.append(FORUMS / ('%s.md' % a.forum))
    if missing:
        for p in missing:
            print('ERROR  not found: %s' % p)
        return 2
    if a.n < 4:
        print('ERROR  -n below 4 flags ordinary phrases; use 4 or more')
        return 2
    try:
        forum_texts, examples = load_examples(a.forum, a.exemplars)
        output, sources = read_text(a.output), [read_text(p) for p in a.sources]
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, etree.XMLSyntaxError,
            subprocess.SubprocessError) as exc:
        print('ERROR  %s' % exc)
        return 2
    leaks = check(output, sources, examples, allowed_patterns(forum_texts), a.n)
    for name, kind, text in leaks:
        print('LEAK   %-6s from %s: "%s"' % (kind, name, text))
    print('LEAK CHECK: %s (%d example(s), %d finding(s))'
          % ('FAIL' if leaks else 'PASS', len(examples), len(leaks)))
    return 1 if leaks else 0


if __name__ == '__main__':
    sys.exit(main())
