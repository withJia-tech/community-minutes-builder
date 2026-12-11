"""Regression and true-positive tests for the code-review findings (failure 14)."""
import copy
import hashlib
import json

import pytest

import build
import facts
import reconcile
import scenarios as sc
from helpers import FIXTURES, REPO, lines, run_script, write_json


# --- F2: an honorific is compared only with honorifics, a role only with roles ------

ROLES_ONLY = {'people': [{'name': 'Alice Lim', 'titles': ['Chairman'], 'aliases': ['Alice Lee']},
                         {'name': 'Benjamin Tan', 'titles': ['Treasurer'], 'aliases': ['Benjamin Tang']},
                         {'name': 'Chloe Ng', 'titles': ['Secretary']},
                         {'name': 'David Ong', 'titles': ['Member']}]}


def test_a_role_only_register_does_not_judge_honorifics():
    x = facts.Extractor(ROLES_ONLY)
    assert x.name_status('Mr Benjamin Tan') == 'approved'
    assert x.name_status('Mr Benjamin Tang') == 'alias'  # a misspelling still blocks


def test_an_honorific_register_still_catches_a_wrong_honorific():
    x = facts.Extractor({'people': [{'name': 'Alice Lim', 'titles': ['Mdm', 'Chairman']}]})
    assert x.name_status('Ms Alice Lim') == 'wrong_title'
    assert x.name_status('Mdm Alice Lim') == 'approved'


def test_attendance_with_a_role_only_register_passes(docs, tmp_path):
    profile = write_json(tmp_path / 'profile.json', ROLES_ONLY)
    r = run_script('attendance_audit.py', docs['draft'], '--evidence', FIXTURES / 'attendance.json',
                   '--profile', profile)
    assert r.returncode == 0, r.stdout
    assert 'OVERALL VERDICT: PASS' in lines(r)


def test_attendance_role_title_is_checked_against_roles(tmp_path):
    attendance = copy.deepcopy(build.ATTENDANCE)
    attendance[0] = ('Present', [('Treasurer', 'Alice Lim')] + attendance[0][1][1:])
    draft = build.build_docx(tmp_path / 'draft.docx', attendance=attendance)
    evidence = write_json(tmp_path / 'attendance.json', {
        'Present': [{'name': 'Alice Lim', 'title': 'Treasurer'}, {'name': 'Benjamin Tan', 'title': 'Mr'},
                    {'name': 'Chloe Ng', 'title': 'Ms'}],
        'Absent with Apologies': [{'name': 'David Ong', 'title': 'Mr'}], 'In Attendance': []})
    profile = write_json(tmp_path / 'profile.json', ROLES_ONLY)
    r = run_script('attendance_audit.py', draft, '--evidence', evidence, '--profile', profile)
    assert r.returncode == 1
    assert "BLOCKER  'Alice Lim' has title 'Treasurer', which is not an approved title (Chairman)" in lines(r)


# --- F8: the placeholder message names the placeholder --------------------------

def test_filling_one_of_two_placeholders_names_it(tmp_path):
    before, after = sc.base_rows(), sc.base_rows()
    sc.replace_text(before, '1', 'proposed by Mr Benjamin Tan and seconded by Ms Chloe Ng.',
                    'proposed by [TBC] and seconded by [TBC].')
    sc.replace_text(after, '1', 'proposed by Mr Benjamin Tan and seconded by Ms Chloe Ng.',
                    'proposed by Mr Benjamin Tan and seconded by [TBC].')
    original = sc.build_minutes(tmp_path / 'o.docx', before)
    edited = sc.build_minutes(tmp_path / 'e.docx', after)
    [finding] = [f for f in reconcile.reconcile(original, edited).findings if f.kind == 'marker_resolved']
    assert finding.what_changed == 'placeholder [TBC] replaced'


# --- F3: an answer to a fact always needs evidence, and the hook checks the answers ----

AT = '2026-10-21T00:00:00Z'


def test_resolving_without_any_report_needs_evidence(tmp_path):
    no_evidence = run_script('review_resolve.py', tmp_path / 'resolutions.json', '--finding', 'F-1',
                             '--answer', 'I typed it', '--by', 'Secretary', '--at', AT)
    assert no_evidence.returncode == 1
    assert 'cannot tell whether F-1 is about a fact' in no_evidence.stdout
    assert not (tmp_path / 'resolutions.json').exists()
    with_evidence = run_script('review_resolve.py', tmp_path / 'resolutions.json', '--finding', 'F-1',
                               '--answer', 'HDB email', '--by', 'Secretary', '--evidence', 'SRC-03 email',
                               '--at', AT)
    assert with_evidence.returncode == 0, with_evidence.stdout


def _final_with_report(tmp_path, status, resolution=None):
    rows = sc.base_rows()
    for row in rows:
        row.comments = []
    final = sc.build_minutes(tmp_path / 'final.docx', rows)
    (tmp_path / 'review').mkdir()
    write_json(tmp_path / 'review' / 'reconciliation.json', {
        'schema': 'cmb.reconcile/1',
        'inputs': {'edited': {'file': 'final.docx', 'sha256': hashlib.sha256(final.read_bytes()).hexdigest()}},
        'findings': [{'id': 'F-fact', 'category': 'blocking', 'kind': 'fact_changed', 'location': 'row 2',
                      'what_changed': '65% changed to 56%', 'requires_evidence': True,
                      'resolution_status': status}]})
    if resolution is not None:
        write_json(tmp_path / 'review' / 'resolutions.json',
                   {'schema': 'cmb.resolutions/1', 'resolutions': [resolution]})
    return final


def _hook(tmp_path):
    return run_script('check_final_docx.py', stdin=json.dumps({'cwd': str(tmp_path)}))


def test_a_report_edited_to_say_resolved_does_not_pass_the_hook(tmp_path):
    _final_with_report(tmp_path, 'resolved')
    r = _hook(tmp_path)
    assert r.returncode == 2, r.stderr
    assert '1 unresolved blocking finding(s)' in r.stderr


def test_a_recorded_answer_without_evidence_does_not_pass_the_hook(tmp_path):
    _final_with_report(tmp_path, 'resolved', {'finding': 'F-fact', 'answer': 'fine', 'by': 'S',
                                              'evidence': '', 'at': AT})
    assert _hook(tmp_path).returncode == 2


def test_a_recorded_answer_with_evidence_passes_the_hook(tmp_path):
    _final_with_report(tmp_path, 'open', {'finding': 'F-fact', 'answer': 'It is 56%', 'by': 'S',
                                          'evidence': 'SRC-02 slide 4', 'at': AT})
    r = _hook(tmp_path)
    assert r.returncode == 0, r.stderr


# --- F10: the Stop hook reminds once per session and report, not every turn --------

def _stop(cwd, session='s-1'):
    return run_script('check_stop.py', stdin=json.dumps({'cwd': str(cwd), 'session_id': session,
                                                         'hook_event_name': 'Stop',
                                                         'stop_hook_active': False}))


def test_stop_reminder_is_not_repeated_every_turn(tmp_path):
    _final_with_report(tmp_path, 'open')
    assert json.loads(_stop(tmp_path).stdout)['decision'] == 'block'
    assert _stop(tmp_path).stdout.strip() == ''          # the next turn: already told
    assert json.loads(_stop(tmp_path, session='s-2').stdout)['decision'] == 'block'  # a new session
    report = tmp_path / 'review' / 'reconciliation.json'
    data = json.loads(report.read_text())
    data['findings'][0]['what_changed'] = '65% changed to 57%'
    report.write_text(json.dumps(data))
    assert json.loads(_stop(tmp_path, session='s-2').stdout)['decision'] == 'block'  # a new report


# --- F9 and F6: tools refuse to delete or overwrite what they did not make ------------

def _tool(name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, REPO / 'tools' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_build_demo_refuses_a_folder_it_did_not_build(tmp_path):
    keep = tmp_path / 'minutes.docx'
    keep.write_bytes(b'real minutes')
    with pytest.raises(ValueError, match='not a previous demo build'):
        _tool('build_demo').build(tmp_path)
    assert keep.read_bytes() == b'real minutes'
    site = _tool('build_demo').build(tmp_path / 'site')
    _tool('build_demo').build(site)  # rebuilding its own output is fine


def test_eval_inputs_refuse_to_overwrite(tmp_path):
    first = run_script_tool('make_eval_inputs.py', 'section_moved', tmp_path)
    assert first.returncode == 0, first.stdout + first.stderr
    assert (tmp_path / 'committee-profile.json').exists()
    again = run_script_tool('make_eval_inputs.py', 'section_moved', tmp_path)
    assert again.returncode == 1 and 'already exists' in again.stdout
    forced = run_script_tool('make_eval_inputs.py', 'section_moved', tmp_path, '--force')
    assert forced.returncode == 0


def run_script_tool(name, *args):
    import subprocess
    import sys
    return subprocess.run([sys.executable, str(REPO / 'tools' / name)] + [str(a) for a in args],
                          capture_output=True, text=True, timeout=60)
