"""The held-out placement test: build it from minutes, then score a placement.

Uses invented CCMC minutes (tests/fixtures/place/minutes-ccmc.txt).
"""
import json
import subprocess
import sys

from helpers import FIXTURES, REPO, SKILL, run_script, write_json

MINUTES = FIXTURES / 'place' / 'minutes-ccmc.txt'
HEADERS = SKILL / 'references' / 'forums' / 'ccmc.headers.json'
TOOLS = REPO / 'tools'


def tool(name, *args):
    return subprocess.run([sys.executable, str(TOOLS / name)] + [str(a) for a in args],
                          capture_output=True, text=True, timeout=60)


def build(tmp_path):
    r = tool('make_placement_eval.py', MINUTES, '--out-dir', tmp_path)
    assert r.returncode == 0, r.stdout
    units = json.loads((tmp_path / 'units.json').read_text())['units']
    answer = json.loads((tmp_path / 'answer.json').read_text())['section_of']
    return units, answer


def test_numbering_headings_and_remarks_are_stripped(tmp_path):
    units, answer = build(tmp_path)
    assert len(units) == 11 and set(answer.values()) == {'1', '2', '4', '6', '8', '10', '11', '12'}
    text = ' '.join(u['text'] for u in units)
    for leak in ('CHAIRMAN', 'TREASURER', 'Approved', 'Remarks', '6.1', 'NIL', 'Restricted'):
        assert leak not in text
    assert 'The Committee approved the payment.' in text      # content words stay
    assert 'for a well attended walk' in text                 # a page marking mid-row is dropped


def test_the_same_seed_gives_the_same_order(tmp_path):
    a, _ = build(tmp_path / 'a')
    b, _ = build(tmp_path / 'b')
    assert [u['text'] for u in a] == [u['text'] for u in b]


def score(tmp_path, items):
    placed = write_json(tmp_path / 'placed.json', {'schema': 'cmb.placed/1', 'items': items})
    return tool('score_placement.py', placed, tmp_path / 'answer.json')


def test_a_perfect_placement_passes(tmp_path):
    _, answer = build(tmp_path)
    items = [{'units': [u], 'section': s, 'status': 'placed'} for u, s in answer.items()]
    r = score(tmp_path, items)
    assert r.returncode == 0 and 'PLACED CORRECTLY: 11 of 11' in r.stdout


def test_a_confident_wrong_section_is_critical_but_handing_over_is_not(tmp_path):
    _, answer = build(tmp_path)
    ids = sorted(answer)
    items = [{'units': [u], 'section': answer[u], 'status': 'placed'} for u in ids[2:]]
    wrong = '6' if answer[ids[0]] != '6' else '4'
    items.append({'units': [ids[0]], 'section': wrong + '.payment', 'status': 'placed'})
    items.append({'units': [ids[1]], 'section': 'none', 'status': 'failed'})
    r = score(tmp_path, items)
    assert r.returncode == 1
    assert 'CRITICAL  %s placed in section %s' % (ids[0], wrong) in r.stdout
    assert 'HANDED TO YOU: 1' in r.stdout and 'ERROR' not in r.stdout


def test_a_dropped_unit_is_an_error(tmp_path):
    _, answer = build(tmp_path)
    items = [{'units': [u], 'section': s, 'status': 'placed'} for u, s in list(answer.items())[1:]]
    r = score(tmp_path, items)
    assert r.returncode == 1 and 'was skipped or left out' in r.stdout


def test_the_eval_units_feed_place_check(tmp_path):
    """The units file is valid input for the real check, end to end."""
    units, answer = build(tmp_path)
    commenced = next(u for u in units if u['text'].startswith('The meeting commenced'))
    items = [{'id': 'P-01', 'units': [commenced['id']], 'section': '1.1', 'remark': 'Info',
              'reason': 'start time and chair', 'fields': {'time': '8.05pm', 'chaired_by': 'Alice Lim'},
              'quote': 'The meeting commenced at 8.05pm'}]
    skipped = [{'units': [u['id']], 'why': 'not scored here'} for u in units if u is not commenced]
    plan = write_json(tmp_path / 'plan.json', {'schema': 'cmb.place/1', 'items': items, 'skipped': skipped})
    r = run_script('place_check.py', plan, '--units', tmp_path / 'units.json', '--headers', HEADERS,
                   '--out', tmp_path / 'placed.json')
    assert r.returncode == 0, r.stdout
    s = tool('score_placement.py', tmp_path / 'placed.json', tmp_path / 'answer.json')
    assert 'PLACED CORRECTLY: 1 of 11' in s.stdout and s.stdout.count('ERROR') == 10
