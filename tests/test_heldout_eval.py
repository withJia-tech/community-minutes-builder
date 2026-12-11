"""The held-out split and score, on invented folders and text only."""
import json
import subprocess
import sys

from helpers import REPO

sys.path.insert(0, str(REPO / 'tools'))
import score_heldout as sh  # noqa: E402

SPLIT = REPO / 'tools' / 'eval_split.py'


def corpus(tmp_path, layout, exemplar=None):
    for forum, secs in layout.items():
        for sec, n in secs.items():
            for i in range(n):
                d = tmp_path / 'eval' / forum / sec / ('m%d' % i)
                d.mkdir(parents=True)
                (d / 'notes.txt').write_text('%s %s %d' % (forum, sec, i))
    if exemplar:
        (tmp_path / 'exemplars' / 'ccmc').mkdir(parents=True)
        (tmp_path / 'exemplars' / 'ccmc' / 'x.txt').write_text(exemplar)
    return tmp_path


def run(tmp_path, *extra):
    r = subprocess.run([sys.executable, str(SPLIT), '--corpus', str(tmp_path)] + list(extra),
                       capture_output=True, text=True, timeout=60)
    out = tmp_path / 'eval' / 'split.json'
    return r, (json.loads(out.read_text())['meetings'] if out.exists() else None)


LAYOUT = {'ccmc': {'secretariat-a': 3, 'secretariat-b': 2}, 'ccc': {'secretariat-a': 2, 'secretariat-c': 2},
          'rn': {'secretariat-d': 2}, 'wec': {'secretariat-e': 2}, 'nc': {'secretariat-f': 1}}


def test_unseen_forums_come_only_from_committees_without_a_forum_file(tmp_path):
    r, ms = run(corpus(tmp_path, LAYOUT))
    assert r.returncode == 0, r.stdout
    unseen = {m['forum'] for m in ms if m['split'] == 'unseen-forum'}
    assert unseen and not unseen & {'ccc', 'ccmc'}
    assert all(m['mode'] == 'zero-shot' for m in ms if m['split'] == 'unseen-forum')
    assert all(m['mode'] == 'with-forum-file' for m in ms if m['forum'] in ('ccc', 'ccmc'))


def test_one_secretariat_is_held_out_per_committee_that_has_two(tmp_path):
    _, ms = run(corpus(tmp_path, LAYOUT))
    for forum in ('ccc', 'ccmc'):
        held = {m['secretariat'] for m in ms if m['forum'] == forum and m['split'] == 'unseen-secretariat'}
        dev = {m['secretariat'] for m in ms if m['forum'] == forum and m['split'] == 'dev'}
        assert len(held) == 1 and dev and not held & dev


def test_split_is_stable_and_the_seed_can_change_it(tmp_path):
    c = corpus(tmp_path, LAYOUT)
    _, a = run(c)
    _, b = run(c)
    assert a == b
    seeds = {json.dumps([m['split'] for m in run(c, '--seed', str(s))[1]]) for s in range(6)}
    assert len(seeds) > 1


def test_a_meeting_that_is_also_an_exemplar_stops_the_split(tmp_path):
    c = corpus(tmp_path, LAYOUT, exemplar='ccmc secretariat-a 0')
    r, _ = run(c)
    assert r.returncode == 1 and 'also an exemplar' in r.stdout


def test_thin_corpora_are_warned_about(tmp_path):
    r, _ = run(corpus(tmp_path, {'ccmc': {'secretariat-a': 2}}))
    assert r.returncode == 0
    assert 'aim for 4 to 6' in r.stdout and 'nothing can be tested zero-shot' in r.stdout
    assert 'one secretariat' in r.stdout


def test_empty_or_missing_eval_folder_is_bad_input(tmp_path):
    assert run(tmp_path)[0].returncode == 2
    (tmp_path / 'eval' / 'rn' / 'secretariat-a').mkdir(parents=True)
    assert run(tmp_path)[0].returncode == 2


APPROVED = '1 Commencement\n2 Confirmation of minutes\n3 Matters arising\n4 Chairman report\n'


def test_score_counts_sections_and_open_items():
    draft = '1. Commencement\n2. Confirmation of minutes\n4. Chairman report [TBC]\n'
    r = sh.score(draft, APPROVED, ['notes'], [], [])
    assert r['sections'] == (3, 4) and r['open'] == 1 and not r['invented'] and not r['leaks']


def test_score_flags_a_figure_no_source_contains():
    r = sh.score('Payment of $12,300.00 was approved.', APPROVED, ['Payment approved'], [], [])
    assert r['invented'] == ['$12,300.00']
    assert sh.score('Payment of $12,300.00.', APPROVED, ['invoice $12,300.00'], [], [])['invented'] == []


def test_score_includes_the_leak_check():
    ex = [('ex', 'Chairman thanked the Project and Programme Committee and the volunteers for the walk')]
    r = sh.score('Chairman thanked the Project and Programme Committee and the volunteers for the fair',
                 APPROVED, ['notes'], ex, [])
    assert r['leaks']
