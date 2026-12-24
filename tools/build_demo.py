#!/usr/bin/env python3
"""Assemble the browser demo into a static site.

    python tools/build_demo.py --out _site

Copies demo/ (the page) and, into py/, the real engine modules from the skill
plus the synthetic scenarios, with a manifest the page reads. Also writes the
"Get the minutes builder" page (get.html) and its downloads: the skill as a
zip for the Claude app, and the generic instructions for any other assistant. Nothing is
re-implemented for the browser: the page runs these exact files under
Pyodide. The GitHub Pages workflow and the browser test both use this.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / 'demo'
SCRIPTS = REPO / 'skills' / 'ccc-minutes-builder' / 'scripts'
ENGINE = ['annotate_docx.py', 'docx_comments.py', 'docx_layout.py', 'docx_model.py', 'facts.py',
          'input_guard.py',
          'lint_minutes.py', 'minutes_model.py', 'reconcile.py', 'reconcile_docx.py']
PAGE = ['index.html', 'app.js', 'style.css']
SKILL = REPO / 'skills' / 'ccc-minutes-builder'
PLUGIN_JSON = REPO / 'plugins' / 'ccc-minutes-builder' / '.claude-plugin' / 'plugin.json'
PORTABLE = REPO / 'portable' / 'minutes-instructions.md'


def skill_files():
    """The skill's git-tracked files, and nothing else.

    A folder on disk can hold git-ignored local files (a real committee
    profile, unpacked minutes in workspace/). Only what git tracks may reach
    a public download (failure 15), and symbolic links are never followed."""
    try:
        listed = subprocess.run(['git', 'ls-files', '-z', '--', str(SKILL.relative_to(REPO))],
                                cwd=REPO, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError('cannot list the skill\'s tracked files (%s); build the site from a git '
                         'checkout' % exc)
    paths = [REPO / name for name in listed.decode('utf-8').split('\0') if name]
    paths = [p for p in paths if p.is_file() and not p.is_symlink()]
    if not paths:
        raise ValueError('no tracked skill files found; build the site from a git checkout')
    return sorted(paths)


def _skill_zip(dest):
    """Zip the skill with a top-level ccc-minutes-builder/ folder, as the Claude app expects."""
    with zipfile.ZipFile(dest, 'w', zipfile.ZIP_DEFLATED) as zf:
        for path in skill_files():
            zf.write(path, Path(SKILL.name) / path.relative_to(SKILL))


def _previous_build(folder):
    return (folder / 'py' / 'manifest.json').is_file() and (folder / '.nojekyll').is_file()


def build(out):
    """Write the site into `out`, replacing only an earlier build of it."""
    out = Path(out)
    if out.exists():
        if any(out.iterdir()) and not _previous_build(out):
            raise ValueError('%s is not empty and is not a previous demo build; choose a new folder'
                             % out)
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
    version = json.loads(PLUGIN_JSON.read_text(encoding='utf-8'))['version']
    (out / 'get.html').write_text(
        (DEMO / 'get.html').read_text(encoding='utf-8').replace('{{VERSION}}', version),
        encoding='utf-8')
    (out / 'downloads').mkdir()
    _skill_zip(out / 'downloads' / 'ccc-minutes-builder.zip')
    shutil.copyfile(PORTABLE, out / 'downloads' / PORTABLE.name)
    (out / '.nojekyll').write_text('', encoding='utf-8')
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', default='_site', help='output folder (replaced)')
    a = ap.parse_args(argv)
    try:
        out = build(a.out)
    except ValueError as exc:
        print('ERROR  %s' % exc)
        return 1
    print('built  %s (%d engine files)' % (out, len(list((out / 'py').glob('*.py')))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
