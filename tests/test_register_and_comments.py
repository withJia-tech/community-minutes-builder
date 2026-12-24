"""Agreement is not confirmation, and nothing unresolved reaches the Chairman.

1. attendance_audit.py --profile: the draft and the evidence can agree on a
   wrong name or title (both copied from the same mistaken source). With the
   approved register, an alias or an unapproved title blocks; a name the
   register does not know is a warning.
2. lint_minutes.py --final: any Word comment left in the file blocks the final.
"""
import copy

import build
import docx_comments
import docx_model
from helpers import FIXTURES, lines, run_script, write_json

PROFILE = FIXTURES / 'committee-profile.json'
EVIDENCE = FIXTURES / 'attendance.json'


def _agreeing(tmp_path, title, name, replace='Alice Lim'):
    """Minutes and evidence that agree with each other on one person."""
    attendance = copy.deepcopy(build.ATTENDANCE)
    present = [(name, title) if n == replace else (n, t) for (t, n) in attendance[0][1]]
    attendance[0] = ('Present', [(t, n) for (n, t) in present])
    draft = build.build_docx(tmp_path / 'draft.docx', attendance=attendance)
    evidence = {'Present': [{'name': n, 'title': t} for (n, t) in present],
                'Absent with Apologies': [{'name': 'David Ong', 'title': 'Mr'}],
                'In Attendance': []}
    return draft, write_json(tmp_path / 'attendance.json', evidence)


# --- attendance_audit.py --profile ----------------------------------------------

def test_agreed_alias_passes_without_the_register(tmp_path):
    """Regression baseline: without --profile the behaviour is unchanged."""
    draft, evidence = _agreeing(tmp_path, 'Mdm', 'Alice Lee')
    r = run_script('attendance_audit.py', draft, '--evidence', evidence)
    assert r.returncode == 0 and 'OVERALL VERDICT: PASS' in lines(r)


def test_agreed_alias_blocks_with_the_register(tmp_path):
    draft, evidence = _agreeing(tmp_path, 'Mdm', 'Alice Lee')
    r = run_script('attendance_audit.py', draft, '--evidence', evidence, '--profile', PROFILE)
    assert r.returncode == 1, r.stdout
    assert 'OVERALL VERDICT: FAIL' in lines(r)
    assert ("BLOCKER  'Alice Lee' is a known misspelling in the approved register; "
            "the approved name is 'Alice Lim'") in lines(r)


def test_agreed_wrong_title_blocks_with_the_register(tmp_path):
    draft, evidence = _agreeing(tmp_path, 'Ms', 'Alice Lim')
    r = run_script('attendance_audit.py', draft, '--evidence', evidence, '--profile', PROFILE)
    assert r.returncode == 1, r.stdout
    assert ("BLOCKER  'Alice Lim' has title 'Ms', which is not an approved title "
            "(Mdm, Chairman)") in lines(r)


def test_name_unknown_to_the_register_is_a_warning(tmp_path):
    draft, evidence = _agreeing(tmp_path, 'Ms', 'Eve Sim')
    r = run_script('attendance_audit.py', draft, '--evidence', evidence, '--profile', PROFILE)
    assert r.returncode == 0, r.stdout
    assert 'OVERALL VERDICT: PASS WITH WARNINGS' in lines(r)
    assert "WARN  'Eve Sim' is not in the approved register; confirm the spelling and title" in lines(r)


def test_clean_attendance_passes_with_the_register(docs):
    """True negative: correct names and titles still pass."""
    r = run_script('attendance_audit.py', docs['draft'], '--evidence', EVIDENCE, '--profile', PROFILE)
    assert r.returncode == 0, r.stdout
    assert 'OVERALL VERDICT: PASS' in lines(r)


def test_unreadable_register_fails_closed(docs, tmp_path):
    bad = tmp_path / 'profile.json'
    bad.write_text('{not json', encoding='utf-8')
    r = run_script('attendance_audit.py', docs['draft'], '--evidence', EVIDENCE, '--profile', bad)
    assert r.returncode == 1
    assert 'OVERALL VERDICT: FAIL' in lines(r)


# --- lint_minutes.py --final and Word comments ---------------------------------

def _with_comment(docs, tmp_path):
    row = docx_model.read_doc(docs['draft']).items()[0].position
    return docx_comments.add_comments(docs['draft'], tmp_path / 'commented.docx',
                                      [(row, 'Who seconded the motion?')], author='Drafter',
                                      date='2026-10-01T00:00:00Z')


def test_final_with_a_word_comment_blocks(docs, tmp_path):
    commented = _with_comment(docs, tmp_path)
    r = run_script('lint_minutes.py', commented, '--previous', docs['previous'],
                   '--profile', PROFILE, '--period', 'June', '--month', 'July', '--report-year', '2026', '--final')
    assert r.returncode == 1, r.stdout
    assert lines(r) == ['ERROR  document still has 1 Word comment(s); answer each one, record '
                        'the answer, and delete the comments before the final']


def test_draft_with_a_word_comment_only_notes_it(docs, tmp_path):
    commented = _with_comment(docs, tmp_path)
    r = run_script('lint_minutes.py', commented, '--previous', docs['previous'], '--profile', PROFILE,
                   '--period', 'June', '--month', 'July', '--report-year', '2026')
    assert r.returncode == 0, r.stdout
    assert lines(r) == ['NOTE   document has 1 open Word comment(s)']
