"""The PostToolUse hook blocks a final that still carries a marker, and nothing else."""
import json
import os

import build
from helpers import run_script

HOOK = 'check_final_docx.py'


def items_with(row, text):
    return [(num, text if num == row else body, action)
            for num, body, action in build.DRAFT_ITEMS]


def run_hook(cwd, output_dir=None):
    env = dict(os.environ)
    if output_dir is not None:
        env['CCC_MINUTES_OUTPUT_DIR'] = str(output_dir)
    return run_script(HOOK, stdin=json.dumps({'cwd': str(cwd), 'tool_name': 'Bash'}), env=env)


def test_final_with_tbc_blocks(tmp_path):
    build.build_docx(tmp_path / 'final.docx',
                     items=items_with('4', 'The meeting ended at [TBC].'))
    r = run_hook(tmp_path)
    assert r.returncode == 2, r.stderr
    assert 'final.docx' in r.stderr
    assert '[TBC]' in r.stderr


def test_final_in_subfolder_with_mixed_case_name_blocks(tmp_path):
    (tmp_path / 'july').mkdir()
    build.build_docx(tmp_path / 'july' / 'Final_July_Minutes.docx',
                     items=items_with('4', 'Proposed by [name of proposer].'))
    r = run_hook(tmp_path, output_dir=tmp_path / 'july')
    assert r.returncode == 2, r.stderr
    # Free text inside a marker is never quoted back to Claude (failure 15).
    assert 'unresolved markers: 1 bracketed note(s)' in r.stderr
    assert 'name of proposer' not in r.stderr


def test_clean_final_passes(tmp_path):
    build.build_docx(tmp_path / 'final.docx')
    r = run_hook(tmp_path)
    assert r.returncode == 0, r.stderr


def test_draft_with_tbc_is_not_checked(tmp_path):
    build.build_docx(tmp_path / 'draft.docx',
                     items=items_with('4', 'The meeting ended at [TBC].'))
    r = run_hook(tmp_path)
    assert r.returncode == 0, r.stderr


def test_final_with_short_citation_passes(tmp_path):
    build.build_docx(tmp_path / 'final.docx',
                     items=items_with('2', 'The NEA officer shared the dengue '
                                           'figures for Block 123 [1].'))
    r = run_hook(tmp_path)
    assert r.returncode == 0, r.stderr


def test_skipped_folders_are_not_searched(tmp_path):
    for folder in ('.git', 'node_modules', 'unpacked'):
        (tmp_path / folder).mkdir()
        build.build_docx(tmp_path / folder / 'final.docx',
                         items=items_with('4', 'The meeting ended at [TBC].'))
    r = run_hook(tmp_path)
    assert r.returncode == 0, r.stderr


def test_non_json_input_fails_closed(tmp_path):
    r = run_script(HOOK, stdin='this is not json')
    assert r.returncode == 2
    assert 'cannot establish final-document scope' in r.stderr


def test_unreadable_final_fails_closed(tmp_path):
    (tmp_path / 'final.docx').write_bytes(b'not a zip file')
    r = run_hook(tmp_path)
    assert r.returncode == 2
    assert 'cannot validate DOCX' in r.stderr


# --- reconciliation and comments reach the hooks ---------------------------------

import hashlib  # noqa: E402

import scenarios as sc  # noqa: E402

STOP = 'check_stop.py'


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _reconciliation(folder, edited_sha, blocking=1, resolved=0):
    findings = [{'id': 'F-%d' % n, 'category': 'blocking', 'kind': 'sentence_deleted',
                 'location': 'row 3.2', 'what_changed': 'Sentence deleted.',
                 'resolution_status': 'resolved' if n < resolved else 'open'}
                for n in range(blocking)]
    (folder / 'review').mkdir(exist_ok=True)
    path = folder / 'review' / 'reconciliation.json'
    path.write_text(json.dumps({'schema': 'cmb.reconcile/1', 'verdict': 'FAIL',
                                'inputs': {'edited': {'file': 'final.docx', 'sha256': edited_sha}},
                                'findings': findings}), encoding='utf-8')
    # A finding counts as resolved only when resolutions.json answers it.
    answers = [{'finding': f['id'], 'answer': 'Agreed by the Chairman', 'by': 'Secretary',
                'evidence': '', 'at': '2026-10-21T00:00:00Z'}
               for f in findings if f['resolution_status'] == 'resolved']
    if answers:
        (folder / 'review' / 'resolutions.json').write_text(json.dumps(
            {'schema': 'cmb.resolutions/1', 'resolutions': answers}), encoding='utf-8')
    return path


def _clean_rows():
    rows = sc.base_rows()
    for row in rows:
        row.comments = []
    return rows


def test_final_with_a_word_comment_blocks(tmp_path):
    sc.build_minutes(tmp_path / 'final.docx', sc.base_rows())  # row 2 carries a question
    r = run_hook(tmp_path)
    assert r.returncode == 2, r.stderr
    assert '1 Word comment(s) still in the file' in r.stderr


def test_final_with_unresolved_blockers_in_its_reconciliation_blocks(tmp_path):
    final = sc.build_minutes(tmp_path / 'final.docx', _clean_rows())
    _reconciliation(tmp_path, _sha(final), blocking=2)
    r = run_hook(tmp_path)
    assert r.returncode == 2, r.stderr
    assert 'review/reconciliation.json has 2 unresolved blocking finding(s)' in r.stderr


def test_final_whose_reconciliation_is_resolved_passes(tmp_path):
    final = sc.build_minutes(tmp_path / 'final.docx', _clean_rows())
    _reconciliation(tmp_path, _sha(final), blocking=2, resolved=2)
    r = run_hook(tmp_path)
    assert r.returncode == 0, r.stderr


def test_final_changed_after_its_reconciliation_blocks(tmp_path):
    final = sc.build_minutes(tmp_path / 'final.docx', _clean_rows())
    _reconciliation(tmp_path, '0' * 64, blocking=0)
    r = run_hook(tmp_path)
    assert r.returncode == 2, r.stderr
    assert 'was run on a different file' in r.stderr


def test_unreadable_reconciliation_blocks(tmp_path):
    sc.build_minutes(tmp_path / 'final.docx', _clean_rows())
    (tmp_path / 'review').mkdir()
    (tmp_path / 'review' / 'reconciliation.json').write_text('{oops', encoding='utf-8')
    r = run_hook(tmp_path)
    assert r.returncode == 2
    assert 'cannot read review/reconciliation.json' in r.stderr


def test_end_to_end_reconcile_then_finalise(tmp_path):
    """The real reconciliation output drives the hook: a deleted safety concern
    keeps the final blocked; reconciling a faithful final lets it through."""
    original = sc.build_minutes(tmp_path / 'draft.docx', _clean_rows())
    edited = _clean_rows()
    sc.replace_text(edited, '3.2', 'A resident raised a safety concern that the walkway lights near '
                                   'Block 210 do not work at night. ', '')
    final = sc.build_minutes(tmp_path / 'final.docx', edited)
    run_script('reconcile_docx.py', '--original', original, '--edited', final, '--out-dir', tmp_path / 'review')
    assert run_hook(tmp_path).returncode == 2
    sc.build_minutes(final, _clean_rows())
    assert run_hook(tmp_path).returncode == 2  # the reconciliation is now stale
    run_script('reconcile_docx.py', '--original', original, '--edited', final, '--out-dir', tmp_path / 'review')
    r = run_hook(tmp_path)
    assert r.returncode == 0, r.stderr


# --- the Stop hook: Claude may not finish without mentioning open blockers ----------

def run_stop(cwd, active=False, raw=None):
    payload = raw if raw is not None else json.dumps(
        {'cwd': str(cwd), 'hook_event_name': 'Stop', 'stop_hook_active': active})
    return run_script(STOP, stdin=payload)


def test_stop_is_blocked_once_while_blockers_are_unresolved(tmp_path):
    _reconciliation(tmp_path, 'x' * 64, blocking=3)
    r = run_stop(tmp_path)
    assert r.returncode == 0, r.stderr
    decision = json.loads(r.stdout)
    assert decision['decision'] == 'block'
    assert '3 unresolved blocking finding(s)' in decision['reason']
    assert 'review/reconciliation.md' in decision['reason']
    again = run_stop(tmp_path, active=True)
    assert again.returncode == 0 and again.stdout.strip() == ''


def test_stop_is_silent_without_blockers(tmp_path):
    assert run_stop(tmp_path).stdout.strip() == ''
    _reconciliation(tmp_path, 'x' * 64, blocking=1, resolved=1)
    assert run_stop(tmp_path).stdout.strip() == ''


def test_stop_hook_fails_open_on_bad_input(tmp_path):
    r = run_stop(tmp_path, raw='not json')
    assert r.returncode == 0 and r.stdout.strip() == ''
    (tmp_path / 'review').mkdir()
    (tmp_path / 'review' / 'reconciliation.json').write_text('{oops', encoding='utf-8')
    r = run_stop(tmp_path)
    assert r.returncode == 0 and r.stdout.strip() == ''
