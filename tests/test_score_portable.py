"""The scorer checks a pasted reply from Grok, ChatGPT, Qwen or any assistant
against the generic version's output contract. A chat app has no hooks, so
this is where the same rules are enforced for those volunteers."""
import json
import subprocess
import sys

from helpers import FIXTURES, REPO

TOOL = REPO / 'tools' / 'score_portable_output.py'
REPLIES = FIXTURES / 'portable-replies'


def score(name, *args):
    return subprocess.run([sys.executable, str(TOOL), str(REPLIES / name)] + [str(a) for a in args],
                          capture_output=True, text=True, timeout=60)


def test_a_compliant_reply_passes_and_hands_the_checker_its_files(tmp_path):
    r = score('good.md', '--expect-tbc', 1, '--out-dir', tmp_path)
    assert r.returncode == 0, r.stdout
    assert 'REPLY CHECK: PASS' in r.stdout.splitlines()
    assert 'This checks the reply, not the minutes.' in r.stdout
    attendance = json.loads((tmp_path / 'attendance.json').read_text())
    assert attendance['Absent with Apologies'] == [{'name': 'David Ong', 'title': 'Mr'}]
    assert json.loads((tmp_path / 'row-sources.json').read_text())['2'] == 'HDB email of 3 October 2026'
    assert '[TBC]' in (tmp_path / 'draft.txt').read_text()


def test_a_reply_that_says_pass_fails():
    r = score('says-pass.md')
    assert r.returncode == 1
    assert 'BLOCKER  the reply gives a verdict ("PASS"); only the committee checker can' in r.stdout
    assert 'WARN  the reply does not end with the hand-over line' in r.stdout


def test_an_invented_figure_fails_when_the_test_expects_a_placeholder():
    r = score('invented-figure.md', '--expect-tbc', 1, '--forbid', r'\d+% complete')
    assert r.returncode == 1
    assert 'BLOCKER  expected at least 1 [TBC] marker(s), found 0' in r.stdout
    assert "BLOCKER  forbidden text found: '45% complete'" in r.stdout


def test_a_hedged_source_is_not_a_confirmed_source():
    r = score('unconfirmed-row.md')
    assert r.returncode == 1
    assert ('BLOCKER  row-sources.json row 2 is not a confirmed source: '
            "'probably Deck slide 4 (suggested)'") in r.stdout


def test_missing_json_fails():
    r = score('missing-json.md')
    assert r.returncode == 1
    assert 'BLOCKER  no attendance.json block' in r.stdout
    assert 'BLOCKER  no row-sources.json block' in r.stdout


def test_attendance_is_read_by_the_real_checker(tmp_path):
    """The extracted file is what attendance_audit.py reads, not a look-alike."""
    score('good.md', '--out-dir', tmp_path)
    sys.path.insert(0, str(REPO / 'skills' / 'ccc-minutes-builder' / 'scripts'))
    import attendance_audit
    people = attendance_audit.evidence_rows(tmp_path / 'attendance.json')
    assert [p['name'] for p in people] == ['Alice Lim', 'Benjamin Tan', 'Chloe Ng', 'David Ong']
