"""The run log: one line per stage, the first failure called out, changed files flagged."""
import json
import shutil

from helpers import FIXTURES, SKILL, run_script

HEADERS = SKILL / 'references' / 'forums' / 'ccmc.headers.json'


def setup(tmp_path):
    shutil.copy(FIXTURES / 'sheet' / 'sheet-read.gold.json', tmp_path / 'sheet-read.json')
    shutil.copy(FIXTURES / 'sheet' / 'sheet-profile.json', tmp_path / 'profile.json')
    shutil.copy(FIXTURES / 'place' / 'notes.txt', tmp_path / 'notes.txt')
    shutil.copy(FIXTURES / 'place' / 'placements.json', tmp_path / 'placements.json')
    return tmp_path / 'run-log.jsonl'


def log(tmp_path, *args):
    return run_script('run_log.py', '--log', tmp_path / 'run-log.jsonl', *args)


def entries(tmp_path):
    return [json.loads(l) for l in (tmp_path / 'run-log.jsonl').read_text().splitlines()]


def test_a_run_logs_stage_verdict_counts_and_fingerprints(tmp_path, monkeypatch):
    setup(tmp_path)
    monkeypatch.chdir(tmp_path)
    r = log(tmp_path, 'run', 'attendance_match.py', 'sheet-read.json', '--profile', 'profile.json')
    assert r.returncode == 1 and 'OVERALL VERDICT: FAIL' in r.stdout        # output passed through
    e = entries(tmp_path)[0]
    assert e['stage'] == '4 Match expected list' and e['verdict'] == 'FAIL' and e['exit'] == 1
    assert e['counts']['rows read'] == 11 and e['counts']['you must confirm'] == 8
    assert [f['file'] for f in e['inputs']] == ['sheet-read.json', 'profile.json']
    assert (tmp_path / e['detail']).read_text().startswith('ROWS READ')
    assert 'Alice' not in json.dumps(e)                                        # no names in the log line


def test_show_calls_out_the_first_failure_and_a_changed_input(tmp_path, monkeypatch):
    setup(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert log(tmp_path, 'note', '--stage', '1 Read sheet', '--by', 'model', '--output', 'sheet-read.json').returncode == 0
    log(tmp_path, 'run', 'source_units.py', 'notes.txt', '--out', 'units.json')
    log(tmp_path, 'run', 'place_check.py', 'placements.json', '--units', 'units.json',
        '--headers', HEADERS, '--out', 'placed.json')
    with open('notes.txt', 'a') as f:
        f.write('one more line\n')
    log(tmp_path, 'run', 'source_units.py', 'notes.txt', '--out', 'units.json')
    out = log(tmp_path, 'show').stdout
    assert 'FIRST FAILURE: step 3, 5 Place each chunk (place_check.py)' in out
    assert 'placed 4, insufficient 2, failed 2, skipped 2' in out
    assert '! notes.txt changed since step 2 used it' in out
    assert entries(tmp_path)[1]['outputs'][0]['file'] == 'units.json'


def test_a_note_needs_its_output_to_exist(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = log(tmp_path, 'note', '--stage', '5 Propose placements', '--by', 'model', '--output', 'missing.json')
    assert r.returncode == 1 and 'output not found' in r.stdout


def test_the_log_and_saved_outputs_are_gitignored():
    from helpers import REPO
    import subprocess
    for path in ('run-log.jsonl', 'corpus/run-log/001-place_check.txt'):
        r = subprocess.run(['git', 'check-ignore', '-q', path], cwd=REPO)
        assert r.returncode == 0, path
