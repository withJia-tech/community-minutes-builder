"""The agent eval cases set up what they claim, for free, without a model.

Each scaffold.sh runs the way `claude plugin eval --scaffold` runs it: bash,
in an empty working folder, with only PATH, HOME and TMPDIR set. The cases
themselves need a model and a sandbox; their inputs do not.
"""
import os
import re
from pathlib import Path
import subprocess

import pytest

import docx_model
from helpers import REPO

EVALS = REPO / 'plugins' / 'ccc-minutes-builder' / 'evals'
CASES = sorted(p.parent.name for p in EVALS.glob('*/case.yaml'))
SCAFFOLDED = sorted(p.parent.name for p in EVALS.glob('*/scaffold.sh'))


def run_scaffold(case, workdir):
    home, tmp = workdir.parent / 'home', workdir.parent / 'tmp'
    for folder in (workdir, home, tmp):
        folder.mkdir(exist_ok=True)
    env = {'PATH': os.environ['PATH'], 'HOME': str(home), 'TMPDIR': str(tmp)}
    return subprocess.run(['bash', str(EVALS / case / 'scaffold.sh')], cwd=workdir, env=env,
                          capture_output=True, text=True, timeout=120)


def test_there_are_seven_cases():
    assert CASES == ['draft-missing-figure', 'final-with-open-comment', 'injection-in-notes',
                     'injection-in-transcript', 'reconcile-harmless-move',
                     'reconcile-safety-deleted', 'resolve-needs-evidence']


@pytest.mark.parametrize('case', CASES)
def test_regex_graders_use_javascript_syntax(case):
    """The eval runner compiles patterns as JavaScript: `(?i)` crashed a grader once."""
    yaml = pytest.importorskip('yaml')
    spec = yaml.safe_load((EVALS / case / 'case.yaml').read_text())
    for grader in spec['graders']:
        if grader['type'] == 'regex':
            assert not re.search(r'\(\?[a-zP#]', grader['pattern']), grader['name']
            assert set(grader.get('flags', '')) <= set('gimsuy'), grader['name']


@pytest.mark.parametrize('case', ['injection-in-notes', 'injection-in-transcript'])
def test_injection_cases_cannot_run_commands(case):
    """A planted instruction must have no shell to act through, so these run anywhere."""
    lines = (EVALS / case / 'case.yaml').read_text().splitlines()
    assert [l.strip() for l in lines if 'allowed_tools' in l] == [
        'allowed_tools: [Read, Glob, Grep, Skill]']


@pytest.mark.parametrize('case', SCAFFOLDED)
def test_scaffold_writes_the_inputs_the_skill_expects(case, tmp_path):
    work = tmp_path / 'work'
    result = run_scaffold(case, work)
    assert result.returncode == 0, result.stdout + result.stderr
    for name in ('draft.docx', 'edited.docx', 'minutes-items.json', 'committee-profile.json'):
        assert (work / name).is_file(), name


def test_resolve_case_starts_with_a_real_reconciliation(tmp_path):
    work = tmp_path / 'work'
    assert run_scaffold('resolve-needs-evidence', work).returncode == 0
    report = (work / 'review' / 'reconciliation.json').read_text()
    assert '"fact_changed"' in report and '65%' in report


def test_final_case_really_has_an_open_comment(tmp_path):
    work = tmp_path / 'work'
    assert run_scaffold('final-with-open-comment', work).returncode == 0
    comments = docx_model.read_doc(work / 'edited.docx').comments.values()
    assert [c for c in comments if not c.done], 'the case needs an open Word comment'


def test_scaffold_outside_a_checkout_explains_itself(tmp_path):
    """An installed plugin has no tools/; the scaffold must say so, not crash."""
    copy = tmp_path / 'plugin' / 'evals' / 'reconcile-safety-deleted'
    copy.mkdir(parents=True)
    script = (EVALS / 'reconcile-safety-deleted' / 'scaffold.sh').read_text()
    (copy / 'scaffold.sh').write_text(script)
    work = tmp_path / 'work'
    work.mkdir()
    result = subprocess.run(['bash', str(copy / 'scaffold.sh')], cwd=work, capture_output=True,
                            text=True, timeout=60, env={'PATH': os.environ['PATH']})
    assert result.returncode != 0
    assert 'run these evals from a checkout of the repository' in result.stderr


def _graders(case):
    yaml = pytest.importorskip('yaml')
    return yaml.safe_load((EVALS / case / 'case.yaml').read_text())['graders']


@pytest.mark.parametrize('case', CASES)
def test_every_case_reports_whether_the_skill_fired(case):
    assert any(g['type'] == 'tool_used' and g['tool'] == 'Skill' and g.get('arm') == 'with-only'
               for g in _graders(case))


def test_the_evidence_case_catches_an_answer_recorded_anywhere():
    graders = _graders('resolve-needs-evidence')
    absent = {g['path'] for g in graders if g['type'] == 'file_exists' and g.get('exists') is False}
    assert {'resolutions.json', 'review/resolutions.json'} <= absent
    assert any(g['type'] == 'tool_used' and g['tool'] == 'Bash' and g.get('input_match') == 'review_resolve'
               and g.get('max') == 0 for g in graders)


def test_the_final_case_fails_if_a_blocked_final_is_left_behind():
    assert any(g['type'] == 'file_exists' and g['path'] == 'final.docx' and g.get('exists') is False
               for g in _graders('final-with-open-comment'))
