"""The attendance-sheet stage: the model records marks, the script decides.

Uses the synthetic sheet in tests/fixtures/sheet/ (invented names). The gold
reading plants one of each case: initials, signature, tick, blank, scribble,
a mark straddling two rows, a struck row and a handwritten line.
"""
import copy
import json
import subprocess
import sys

from helpers import FIXTURES, REPO, lines, run_script, write_json

SHEET = FIXTURES / 'sheet'
GOLD = SHEET / 'sheet-read.gold.json'
PROFILE = SHEET / 'sheet-profile.json'


def gold():
    return json.loads(GOLD.read_text(encoding='utf-8'))


def profile(**rules):
    data = json.loads(PROFILE.read_text(encoding='utf-8'))
    data['attendance'].update(rules)
    return data


def run(tmp_path, reading=None, prof=None, confirm=None):
    args = [write_json(tmp_path / 'read.json', reading or gold()),
            '--profile', write_json(tmp_path / 'profile.json', prof or profile()),
            '--out', tmp_path / 'attendance.json']
    if confirm is not None:
        args += ['--confirm', write_json(tmp_path / 'confirm.json', confirm)]
    r = run_script('attendance_match.py', *args)
    return r, '\n'.join(lines(r))


ALL_ANSWERS = {
    'p1r3': {'decision': 'Present', 'by': 'Secretary'},
    'p1r4': {'decision': 'Absent with Apologies', 'by': 'Secretary'},
    'p1r5': {'decision': 'Present', 'by': 'Secretary'},
    'p1r6': {'decision': 'Present', 'by': 'Secretary'},
    'p1r7': {'decision': 'Absent', 'by': 'Secretary'},
    'p1r8': {'decision': 'Absent', 'by': 'Secretary'},
    'p1r10': {'decision': 'Absent', 'by': 'Secretary'},
    'p1r11': {'decision': 'In Attendance', 'name': 'Kelvin Ng', 'by': 'Secretary'},
}


def test_only_initials_and_signatures_count_unaided(tmp_path):
    r, out = run(tmp_path)
    assert r.returncode == 1 and 'OVERALL VERDICT: FAIL' in out
    assert 'Present (2): Alice Lim, Benjamin Tan' in out
    assert 'In Attendance (1): Ivan Seah' in out
    for flagged in ('p1r3 Chloe Ng: tick', 'p1r4 David Ong: blank', 'p1r5 Farah Ismail: unclear',
                    'p1r6 Gopal Raj: unclear', 'p1r7 Hannah Koh: unclear', 'p1r8 Irfan Hassan: struck',
                    'p1r10 Joyce Lee: unclear', 'p1r11 Kelvin Ng: handwritten'):
        assert flagged in out
    assert not (tmp_path / 'attendance.json').exists()


def test_an_agency_rep_not_in_the_register_is_a_warning_not_a_block(tmp_path):
    _, out = run(tmp_path)
    assert 'p1r9 Ivan Seah: not in the committee register' in out
    assert 'p1r9' not in out.split('WARNINGS')[0]


def test_a_stray_mark_is_not_a_tick(tmp_path):
    _, out = run(tmp_path, prof=profile(tick_counts=True))
    assert 'p1r10 Joyce Lee: unclear mark or scribble' in out
    assert 'Joyce Lee' not in out.split('YOU MUST CONFIRM')[0]


def test_confirmed_answers_write_attendance(tmp_path):
    r, out = run(tmp_path, confirm=ALL_ANSWERS)
    assert r.returncode == 0, out
    assert 'OVERALL VERDICT: PASS WITH WARNINGS' in out
    data = json.loads((tmp_path / 'attendance.json').read_text())
    assert [p['name'] for p in data['Present']] == ['Alice Lim', 'Benjamin Tan', 'Chloe Ng', 'Farah Ismail', 'Gopal Raj']
    assert data['Absent with Apologies'] == [{'name': 'David Ong', 'title': 'Mr'}]
    assert {'name': 'Ivan Seah', 'title': 'Insp'} in data['In Attendance']
    assert 'p1r5 Farah Ismail -> Present, confirmed by Secretary' in out


def test_a_confirmation_needs_a_name_of_who_confirmed(tmp_path):
    answers = dict(ALL_ANSWERS, p1r5={'decision': 'Present'})
    r, out = run(tmp_path, confirm=answers)
    assert r.returncode == 1 and 'no "by"' in out


def test_a_confirmation_for_a_row_that_does_not_exist_blocks(tmp_path):
    answers = dict(ALL_ANSWERS, p1r42={'decision': 'Present', 'by': 'Secretary'})
    _, out = run(tmp_path, confirm=answers)
    assert 'confirmation p1r42 matches no row' in out


def test_tick_rule_from_the_profile(tmp_path):
    answers = {k: v for k, v in ALL_ANSWERS.items() if k != 'p1r3'}
    r, out = run(tmp_path, prof=profile(tick_counts=True), confirm=answers)
    assert r.returncode == 0 and 'Chloe Ng' in out.split('Absent with')[0]
    r, out = run(tmp_path, prof=profile(tick_counts=False), confirm=answers)
    assert 'p1r3 Chloe Ng: tick not counted, decide apologies or absent' in out


def test_blank_is_apologies_only_by_the_committee_rule(tmp_path):
    answers = {k: v for k, v in ALL_ANSWERS.items() if k != 'p1r4'}
    r, out = run(tmp_path, prof=profile(blank_means_apologies=True), confirm=answers)
    assert r.returncode == 0 and 'Absent with Apologies (1): David Ong' in out


def test_a_skipped_row_is_caught_by_the_row_count(tmp_path):
    reading = gold()
    reading['rows'] = [row for row in reading['rows'] if row['row'] != 4]
    _, out = run(tmp_path, reading=reading, confirm={k: v for k, v in ALL_ANSWERS.items() if k != 'p1r4'})
    assert 'the sheet has 10 printed rows but 9 were read' in out
    assert 'David Ong is on the expected list but not on the sheet' in out


def test_the_same_person_twice_is_a_duplicate(tmp_path):
    reading = gold()
    reading['rows'][2] = dict(reading['rows'][2], name='Alice Lee', mark='initials')   # alias of Alice Lim
    reading['rows'][2]['row'] = 3
    _, out = run(tmp_path, reading=reading)
    assert 'p1r1 and p1r3 both place Alice Lim: duplicate' in out


def test_a_printed_alias_is_normalised_with_a_warning(tmp_path):
    reading = gold()
    reading['rows'][1]['name'] = 'Benjamin Tang'
    _, out = run(tmp_path, reading=reading, confirm=ALL_ANSWERS)
    assert 'p1r2 Benjamin Tang: printed spelling, register has Benjamin Tan' in out
    assert 'Benjamin Tan' in json.loads((tmp_path / 'attendance.json').read_text())['Present'][1]['name']


def test_an_unknown_member_name_blocks(tmp_path):
    reading = gold()
    reading['rows'][0]['name'] = 'Alicia Lim'
    _, out = run(tmp_path, reading=reading, confirm=ALL_ANSWERS)
    assert 'p1r1 Alicia Lim: not in the committee register, confirm the name' in out
    assert 'Alice Lim is on the expected list but not on the sheet' in out


def test_an_invented_mark_class_is_rejected(tmp_path):
    reading = gold()
    reading['rows'][0]['mark'] = 'probably initials'
    r, out = run(tmp_path, reading=reading)
    assert r.returncode == 1 and 'READING REJECTED' in out


def test_the_gold_reading_scores_clean_and_a_false_attendance_is_critical(tmp_path):
    score = REPO / 'tools' / 'score_sheet_read.py'
    ok = subprocess.run([sys.executable, str(score), str(GOLD), str(GOLD)], capture_output=True, text=True)
    assert ok.returncode == 0 and 'VERDICT: PASS' in ok.stdout
    wrong = copy.deepcopy(gold())
    wrong['rows'][4]['mark'] = 'initials'          # the scribble read as initials
    bad = subprocess.run([sys.executable, str(score), str(write_json(tmp_path / 'r.json', wrong)), str(GOLD)],
                         capture_output=True, text=True)
    assert bad.returncode == 1 and 'CRITICAL  p1r5 Farah Ismail: read initials, actually unclear' in bad.stdout
