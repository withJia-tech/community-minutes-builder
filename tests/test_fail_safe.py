"""Fail-safe defaults: when a gate cannot establish that its input is good, it says no.

Saltzer and Schroeder (1975): "Base access decisions on permission rather than
exclusion." The October 2026 fail-safe audit (research/failures.md, entry 19)
fed missing, ambiguous and malformed inputs to every check and found 15 cases
where a gate still exited 0. Each is pinned here by a regression test (it now
blocks, or says plainly that it did not run) and a true-positive test (a
complete, valid input still passes, so the gate was not simply made stricter
everywhere).

A check that cannot run in --final mode is an ERROR unless the secretary
waives it explicitly with --waive, which prints a WAIVED line. A waiver is a
recorded permission, not a silent skip.
"""
import json
import zipfile

import build
from helpers import FIXTURES, lines, run_script, write_json

PROFILE = FIXTURES / 'committee-profile.json'
EVIDENCE = FIXTURES / 'attendance.json'
SOURCES = FIXTURES / 'row-sources.json'


def items_with(row, text, action=None):
    return [(num, text if num == row else body,
             action if (num == row and action is not None) else act)
            for num, body, act in build.DRAFT_ITEMS]


def full_args(tmp_path, previous=None):
    """Every input the final linter needs, for a June report in July 2026."""
    previous = previous or build.build_docx(tmp_path / 'previous.docx',
                                            items=build.PREVIOUS_ITEMS)
    return ['--previous', previous, '--profile', PROFILE, '--period', 'June',
            '--month', 'July', '--report-year', '2026', '--final']


def lint(*args):
    return run_script('lint_minutes.py', *args)


def errors(result):
    return [l for l in lines(result) if l.startswith('ERROR')]


def add_media(path):
    with zipfile.ZipFile(path, 'a') as archive:
        archive.writestr('word/media/image1.png', b'table-one')
        archive.writestr('word/media/image2.png', b'table-two')
    return path


def test_complete_inputs_still_pass(tmp_path):
    draft = build.build_docx(tmp_path / 'draft.docx')
    r = lint(draft, *full_args(tmp_path))
    assert r.returncode == 0, r.stdout
    assert lines(r) == ['OK     nothing flagged']


# --- L4, L7: no --profile -------------------------------------------------------------

def test_final_without_profile_blocks(tmp_path):
    # Probe L7: the misspelling "Alice Lee" passed silently without --profile.
    draft = build.build_docx(tmp_path / 'draft.docx', items=items_with(
        '3', "Chairman's Report. Mdm Alice Lee thanked Mr Benjamin Tan."))
    args = [a for a in full_args(tmp_path) if a != PROFILE and a != '--profile']
    r = lint(draft, *args)
    assert r.returncode == 1, r.stdout
    assert any('--profile' in e for e in errors(r)), r.stdout


def test_waived_profile_is_recorded_not_silent(tmp_path):
    draft = build.build_docx(tmp_path / 'draft.docx')
    args = [a for a in full_args(tmp_path) if a != PROFILE and a != '--profile']
    r = lint(draft, *args, '--waive', 'profile')
    assert r.returncode == 0, r.stdout
    assert any(l.startswith('WAIVED') and 'profile' in l for l in lines(r)), r.stdout
    assert 'OK     nothing flagged' not in lines(r)


# --- L9: a profile person with no titles -------------------------------------------------

def test_profile_person_without_titles_blocks_final(tmp_path):
    profile = write_json(tmp_path / 'profile.json', {
        'people': [{'name': 'Benjamin Tan'}], 'action_tags': ['NEA']})
    draft = build.build_docx(tmp_path / 'draft.docx', items=items_with(
        '3', "Chairman's Report. Benjamin Tan organised the lantern walk."))
    args = full_args(tmp_path)
    args[args.index(PROFILE)] = profile
    r = lint(draft, *args)
    assert r.returncode == 1, r.stdout
    assert any('Benjamin Tan' in e and 'title' in e for e in errors(r)), r.stdout


# --- L11, L12, L13: reporting period -------------------------------------------------------

def without(args, flag):
    i = args.index(flag)
    return args[:i] + args[i + 2:]


def test_final_without_period_blocks(tmp_path):
    # Probe L11: "May 2026" in a June report passed when --period was omitted.
    draft = build.build_docx(tmp_path / 'draft.docx', items=items_with(
        '4', 'Any Other Matters. Figures were reported in May 2026.'))
    r = lint(draft, *without(without(full_args(tmp_path), '--period'), '--report-year'))
    assert r.returncode == 1, r.stdout
    assert any('--period' in e for e in errors(r)), r.stdout


def test_waived_period_is_recorded(tmp_path):
    draft = build.build_docx(tmp_path / 'draft.docx')
    args = without(without(full_args(tmp_path), '--period'), '--report-year')
    r = lint(draft, *args, '--waive', 'period')
    assert r.returncode == 0, r.stdout
    assert any(l.startswith('WAIVED') and 'period' in l for l in lines(r)), r.stdout


def test_unrecognised_period_is_an_error_not_a_silent_skip(tmp_path):
    draft = build.build_docx(tmp_path / 'draft.docx')
    args = full_args(tmp_path)
    args[args.index('June')] = 'Junee'
    for mode in (args, [a for a in args if a != '--final']):
        r = lint(draft, *mode)
        assert r.returncode == 1, r.stdout
        assert any('Junee' in e for e in errors(r)), r.stdout


def test_abbreviated_period_is_read_as_the_month(tmp_path):
    # Probe L12: "--period Jun" switched the stale-month check off silently.
    draft = build.build_docx(tmp_path / 'draft.docx', items=items_with(
        '4', 'Any Other Matters. Figures were reported in May 2026.'))
    args = full_args(tmp_path)
    args[args.index('June')] = 'Jun'
    args[args.index('July')] = 'jul'
    r = lint(draft, *args)
    assert r.returncode == 1, r.stdout
    assert any('May 2026' in l for l in lines(r)), r.stdout


def test_final_period_without_report_year_blocks(tmp_path):
    # Probe L13: "December 2025" in a January report passed without --report-year.
    draft = build.build_docx(tmp_path / 'draft.docx', items=items_with(
        '4', 'Any Other Matters. Figures were reported in December 2025.'))
    args = without(full_args(tmp_path), '--report-year')
    args[args.index('June')] = 'January'
    args[args.index('July')] = 'February'
    r = lint(draft, *args)
    assert r.returncode == 1, r.stdout
    assert any('--report-year' in e for e in errors(r)), r.stdout
    # True positive: with the year given, the stale month itself is caught.
    r = lint(draft, *args, '--report-year', '2026')
    assert r.returncode == 1
    assert any('December 2025' in l for l in lines(r)), r.stdout


# --- L14: embedded images without --previous ------------------------------------------------

def test_images_without_previous_block_final(tmp_path):
    draft = add_media(build.build_docx(tmp_path / 'draft.docx'))
    r = lint(draft, *without(full_args(tmp_path), '--previous'))
    assert r.returncode == 1, r.stdout
    assert any('--previous' in e and 'image' in e for e in errors(r)), r.stdout
    r = lint(draft, *without(full_args(tmp_path), '--previous'), '--waive', 'previous')
    assert r.returncode == 0, r.stdout
    assert any(l.startswith('WAIVED') for l in lines(r)), r.stdout


def test_no_images_means_previous_is_not_needed(tmp_path):
    draft = build.build_docx(tmp_path / 'draft.docx')
    r = lint(draft, *without(full_args(tmp_path), '--previous'))
    assert r.returncode == 0, r.stdout


# --- L19, L20: action-column tags --------------------------------------------------------------

def test_action_column_without_tag_list_blocks_final(tmp_path):
    profile = json.loads(PROFILE.read_text(encoding='utf-8'))
    del profile['action_tags']
    path = write_json(tmp_path / 'profile.json', profile)
    draft = build.build_docx(tmp_path / 'draft.docx', items=items_with(
        '4', 'Any Other Matters. Residents asked about a bus shelter.', action='LTA'))
    args = full_args(tmp_path)
    args[args.index(PROFILE)] = path
    r = lint(draft, *args)
    assert r.returncode == 1, r.stdout
    assert any('action_tags' in e for e in errors(r)), r.stdout


def test_unlisted_action_tag_blocks_final(tmp_path):
    draft = build.build_docx(tmp_path / 'draft.docx', items=items_with(
        '4', 'Any Other Matters. Residents asked about a bus shelter.', action='PUB'))
    r = lint(draft, *full_args(tmp_path))
    assert r.returncode == 1, r.stdout
    assert any('PUB' in e for e in errors(r)), r.stdout


# --- A2: a title no evidence confirms ----------------------------------------------------------

def test_title_confirmed_by_nothing_blocks(tmp_path):
    attendance = [build.ATTENDANCE[0], ('Absent with Apologies', [('Dr', 'David Ong')]),
                  ('In Attendance', [])]
    draft = build.build_docx(tmp_path / 'draft.docx', attendance=attendance)
    evidence = json.loads(EVIDENCE.read_text(encoding='utf-8'))
    evidence['Absent with Apologies'] = ['David Ong']          # no title given
    ev = write_json(tmp_path / 'evidence.json', evidence)
    r = run_script('attendance_audit.py', draft, '--evidence', ev)
    assert r.returncode == 1, r.stdout
    assert any(l.startswith('BLOCKER') and 'David Ong' in l and 'Dr' in l
               for l in lines(r)), r.stdout


def test_register_title_confirms_an_untitled_evidence_entry(tmp_path):
    draft = build.build_docx(tmp_path / 'draft.docx')
    evidence = json.loads(EVIDENCE.read_text(encoding='utf-8'))
    evidence['Absent with Apologies'] = ['David Ong']          # register says Mr
    ev = write_json(tmp_path / 'evidence.json', evidence)
    r = run_script('attendance_audit.py', draft, '--evidence', ev, '--profile', PROFILE)
    assert r.returncode == 0, r.stdout


# --- R10, R11, R14: row audit --------------------------------------------------------------------

def test_row_audit_without_previous_blocks(tmp_path):
    draft = build.build_docx(tmp_path / 'draft.docx')
    r = run_script('row_audit.py', draft, '--source-map', SOURCES)
    assert r.returncode == 1, r.stdout
    assert any(l.startswith('BLOCKER') and '--previous' in l for l in lines(r)), r.stdout
    r = run_script('row_audit.py', draft, '--source-map', SOURCES, '--waive', 'previous')
    assert r.returncode == 0, r.stdout
    assert any(l.startswith('WAIVED') for l in lines(r)), r.stdout


def test_row_identical_to_last_month_blocks_unless_marked(tmp_path):
    draft = build.build_docx(tmp_path / 'draft.docx')
    previous = build.build_docx(tmp_path / 'previous.docx', items=build.PREVIOUS_ITEMS)
    plain = write_json(tmp_path / 'plain.json', {
        '1': "Secretary's notes, item 1", '2': 'Deck slide 1',
        '3': "Secretary's notes, item 3", '4': "Secretary's notes, item 4"})
    r = run_script('row_audit.py', draft, '--previous', previous, '--source-map', plain)
    assert r.returncode == 1, r.stdout
    assert any(l.startswith('BLOCKER') and 'row 1' in l and 'last month' in l
               for l in lines(r)), r.stdout
    # True positive: the shared fixture marks row 1 as standing wording.
    r = run_script('row_audit.py', draft, '--previous', previous, '--source-map', SOURCES)
    assert r.returncode == 0, r.stdout


def test_source_map_for_rows_not_in_the_draft_blocks(tmp_path):
    draft = build.build_docx(tmp_path / 'draft.docx')
    mapping = json.loads(SOURCES.read_text(encoding='utf-8'))
    mapping['9'] = "Secretary's notes, item 9"
    path = write_json(tmp_path / 'map.json', mapping)
    r = run_script('row_audit.py', draft, '--source-map', path, '--waive', 'previous')
    assert r.returncode == 1, r.stdout
    assert any(l.startswith('BLOCKER') and '9' in l for l in lines(r)), r.stdout


# --- H5, H6: which files the hooks treat as finals ------------------------------------------------

def hook(cwd):
    return run_script('check_final_docx.py', stdin=json.dumps({'cwd': str(cwd)}))


TBC = items_with('4', 'The meeting ended at [TBC].')


def test_final_saved_in_workspace_is_checked(tmp_path):
    (tmp_path / 'workspace' / 'july').mkdir(parents=True)
    build.build_docx(tmp_path / 'workspace' / 'july' / 'final.docx', items=TBC)
    r = hook(tmp_path)
    assert r.returncode == 2, r.stderr
    assert '[TBC]' in r.stderr


def test_unpacked_folder_inside_workspace_is_still_skipped(tmp_path):
    (tmp_path / 'workspace' / 'unpacked').mkdir(parents=True)
    build.build_docx(tmp_path / 'workspace' / 'unpacked' / 'final.docx', items=TBC)
    assert hook(tmp_path).returncode == 0


def test_final_as_a_word_in_the_name_is_checked(tmp_path):
    build.build_docx(tmp_path / 'Minutes_July_FINAL.docx', items=TBC)
    r = hook(tmp_path)
    assert r.returncode == 2, r.stderr
    assert 'Minutes_July_FINAL.docx' in r.stderr


def test_word_lock_files_and_drafts_are_not_finals(tmp_path):
    (tmp_path / '~$final.docx').write_bytes(b'Word lock file, not a document')
    build.build_docx(tmp_path / 'draft.docx', items=TBC)
    build.build_docx(tmp_path / 'finalised-agenda-draft.docx')   # starts with final: still a final
    assert hook(tmp_path).returncode == 0


def test_promote_hook_uses_the_same_final_names(tmp_path):
    draft = build.build_docx(tmp_path / 'draft.docx', items=TBC)
    payload = {'cwd': str(tmp_path), 'tool_name': 'Bash',
               'tool_input': {'command': 'cp draft.docx Minutes_July_FINAL.docx'}}
    r = run_script('check_promote.py', stdin=json.dumps(payload))
    assert r.returncode == 2, r.stderr
    assert draft.exists()
