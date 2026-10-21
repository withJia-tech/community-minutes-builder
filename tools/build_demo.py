#!/usr/bin/env python3
"""Assemble the browser demo into a static site.

    python tools/build_demo.py --out _site

Copies demo/ (the page) and, into py/, the real engine modules from the skill
plus the synthetic scenarios, with a manifest the page reads. Nothing is
re-implemented for the browser: the page runs these exact files under
Pyodide. The GitHub Pages workflow and the browser test both use this.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / 'demo'
SCRIPTS = REPO / 'skills' / 'ccc-minutes-builder' / 'scripts'
ENGINE = ['annotate_docx.py', 'docx_comments.py', 'docx_layout.py', 'docx_model.py', 'facts.py',
          'lint_minutes.py', 'minutes_model.py', 'reconcile.py', 'reconcile_docx.py']
PAGE = ['index.html', 'app.js', 'style.css']


def build(out):
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    (out / 'py').mkdir(parents=True)
    for name in PAGE:
        shutil.copyfile(DEMO / name, out / name)
    sources = [(SCRIPTS / name) for name in ENGINE]
    sources += [REPO / 'tests' / 'fixtures' / 'scenarios.py', DEMO / 'demo_api.py']
    for src in sources:
        shutil.copyfile(src, out / 'py' / src.name)
    (out / 'py' / 'manifest.json').write_text(
        json.dumps({'files': [src.name for src in sources]}, indent=2) + '\n', encoding='utf-8')
    (out / '.nojekyll').write_text('', encoding='utf-8')
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', default='_site', help='output folder (replaced)')
    a = ap.parse_args(argv)
    out = build(a.out)
    print('built  %s (%d engine files)' % (out, len(list((out / 'py').glob('*.py')))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
