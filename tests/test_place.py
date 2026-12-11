"""Placing each chunk under a standing header: the model proposes, rules decide.

Synthetic notes and a synthetic briefing transcript in tests/fixtures/place/
(invented names). The notes plant one of each outcome: placed, a missing
field, a missing approval, two sections that both fit, no section that fits,
a pleasantry to skip, and a reference to a unit that does not exist.
"""
import copy
import json

from helpers import FIXTURES, SKILL, lines, run_script, write_json

PLACE = FIXTURES / 'place'
HEADERS = SKILL / 'references' / 'forums' / 'ccmc.headers.json'


def units(tmp_path, source='notes.txt', *extra):
    out = tmp_path / 'units.json'
    r = run_script('source_units.py', PLACE / source, '--out', out, *extra)
    assert r.returncode == 0, r.stdout
    return out


def check(tmp_path, plan, unit_file):
    path = write_json(tmp_path / 'plan.json', plan)
    r = run_script('place_check.py', path, '--units', unit_file, '--headers', HEADERS,
                   '--out', tmp_path / 'placed.json')
    return r, '\n'.join(lines(r))


def plan(name='placements.json'):
    return json.loads((PLACE / name).read_text(encoding='utf-8'))


# --- source_units.py -------------------------------------------------------------

def test_notes_become_units_with_line_numbers_and_nothing_is_lost(tmp_path):
    data = json.loads(units(tmp_path).read_text())
    assert data['kind'] == 'notes' and len(data['units']) == 10
    lantern = data['units'][3]
    assert lantern['id'] == 'U-004' and (lantern['line_from'], lantern['line_to']) == (5, 6)
    assert 'about 300 residents came' in lantern['text']


def test_a_transcript_becomes_timed_units_with_speakers(tmp_path):
    data = json.loads(units(tmp_path, 'briefing.vtt').read_text())
    assert data['kind'] == 'transcript'
    assert data['units'][1]['speaker'] == 'Inspector' and data['units'][1]['from'] == '0:00:15'


def test_a_summary_is_marked_as_one(tmp_path):
    data = json.loads(units(tmp_path, 'notes.txt', '--kind', 'summary').read_text())
    assert data['kind'] == 'summary'


# --- place_check.py --------------------------------------------------------------

def test_each_planted_case_gets_its_outcome(tmp_path):
    r, out = check(tmp_path, plan(), units(tmp_path))
    assert r.returncode == 1 and 'OVERALL VERDICT: FAIL' in out
    assert 'PLACED (4)' in out
    assert 'P-03 [lines 5-6] Chairman\'s report: past event: no venue' in out
    assert 'P-05 [lines 8-8] Treasurer\'s report: contribution to another grassroots organisation: no amount; no approval' in out
    assert 'P-06 [lines 9-9]' in out and 'could also be 8.programme: you decide' in out
    assert 'P-07 [lines 10-10] none: no section fits' in out
    assert 'U-009: pleasantry' in out
    assert "P-08 [lines 12-12] End of meeting" in out


def test_a_unit_that_does_not_exist_fails(tmp_path):
    p = plan()
    p['items'][-1]['units'] = ['U-011']
    _, out = check(tmp_path, p, units(tmp_path))
    assert 'cites units that do not exist: U-011' in out
    assert 'U-010 (lines 12-12) is neither placed nor skipped' in out


def test_an_invented_value_fails(tmp_path):
    p = plan()
    p['items'][1]['fields']['seconder'] = 'David Ong'          # not in the notes
    _, out = check(tmp_path, p, units(tmp_path))
    assert "P-02 [lines 4-4] Confirmation of minutes: seconder 'David Ong' is not in the source words" in out


def test_a_missing_seconder_is_insufficient_and_named(tmp_path):
    p = plan()
    del p['items'][1]['fields']['seconder']
    _, out = check(tmp_path, p, units(tmp_path))
    assert 'Confirmation of minutes: no seconder' in out


def test_a_quote_must_be_verbatim_and_short(tmp_path):
    p = plan()
    p['items'][0]['quote'] = 'The meeting began at 8.05pm'
    _, out = check(tmp_path, p, units(tmp_path))
    assert 'quote is not found word for word' in out
    p['items'][0]['quote'] = ' '.join(['word'] * 13)
    _, out = check(tmp_path, p, units(tmp_path))
    assert 'quote is longer than 12 words' in out


def test_a_remark_the_section_does_not_allow_fails(tmp_path):
    p = plan()
    p['items'][1]['remark'] = 'Approved'
    _, out = check(tmp_path, p, units(tmp_path))
    assert "remark 'Approved' is not allowed here (allowed: Info)" in out


def test_a_unit_used_twice_or_dropped_blocks(tmp_path):
    p = plan()
    p['items'][0]['units'] = ['U-002', 'U-003']
    _, out = check(tmp_path, p, units(tmp_path))
    assert 'U-003 is used by both P-01 and P-02' in out
    p = plan()
    p['skipped'] = p['skipped'][:1]
    _, out = check(tmp_path, p, units(tmp_path))
    assert 'U-009 (lines 11-11) is neither placed nor skipped' in out


def test_a_skip_needs_a_reason(tmp_path):
    p = plan()
    p['skipped'][1]['why'] = ''
    _, out = check(tmp_path, p, units(tmp_path))
    assert 'skip 2 gives no reason' in out


def test_a_spoken_point_not_in_the_slides_is_placed_from_the_transcript(tmp_path):
    r, out = check(tmp_path, plan('briefing-placements.json'), units(tmp_path, 'briefing.vtt'))
    assert r.returncode == 0 and 'OVERALL VERDICT: PASS' in out
    assert 'P-01 [0:00:15-0:00:44] Any other matters' in out
    placed = json.loads((tmp_path / 'placed.json').read_text())
    assert placed['items'][0]['status'] == 'placed' and placed['items'][0]['source'] == '0:00:15-0:00:44'


def test_points_from_a_summary_stay_unverified(tmp_path):
    p = copy.deepcopy(plan('briefing-placements.json'))
    summary = tmp_path / 'recap.txt'
    summary.write_text('Chairman invited the police.\n\nscammers now call residents pretending to be from the CC.\n\n'
                       'The CC will never ask for bank details.\n\nNoted.\n', encoding='utf-8')
    r = run_script('source_units.py', summary, '--kind', 'summary', '--out', tmp_path / 'u.json')
    assert r.returncode == 0
    r, out = check(tmp_path, p, tmp_path / 'u.json')
    assert r.returncode == 0 and 'PLACED, UNVERIFIED (1)' in out and 'PASS WITH WARNINGS' in out


def test_every_section_in_the_headers_file_is_well_formed():
    data = json.loads(HEADERS.read_text(encoding='utf-8'))
    ids = [s['id'] for s in data['sections']]
    assert len(ids) == len(set(ids))
    for s in data['sections']:
        assert s['title'] and isinstance(s['required'], list)
        assert s['remarks'] and set(s['remarks']) <= {'Info', 'Approved', 'All'}


# --- Failure 17: an approval in the Remarks column was not counted (synthetic) --

def column_units(tmp_path, remark):
    return write_json(tmp_path / 'units.json', {'schema': 'cmb.units/1', 'source': 'cut minutes', 'kind': 'notes', 'units': [
        {'id': 'U-001', 'line_from': 1, 'line_to': 1, 'remark': remark,
         'text': 'Statement of account for the Harvest Fair: $2,180.00.'}]})


def soa(**extra):
    item = {'id': 'P-01', 'units': ['U-001'], 'section': '4.soa', 'remark': 'Approved',
            'reason': 'statement of account for a past event',
            'fields': {'event': 'Harvest Fair', 'amount': '$2,180.00'},
            'quote': 'Statement of account for the Harvest Fair'}
    item.update(extra)
    return {'schema': 'cmb.place/1', 'items': [item]}


def test_failure_17_an_approved_remark_column_is_the_approval(tmp_path):
    r, out = check(tmp_path, soa(), column_units(tmp_path, 'Approved'))
    assert r.returncode == 0 and 'PLACED (1)' in out and 'no approval' not in out


def test_failure_17_the_column_word_may_be_cited_as_the_approval(tmp_path):
    p = soa(fields={'event': 'Harvest Fair', 'amount': '$2,180.00', 'approval': 'Approved'})
    r, out = check(tmp_path, p, column_units(tmp_path, 'Approved'))
    assert r.returncode == 0 and 'not in the source words' not in out


def test_failure_17_true_positive_no_approval_anywhere_is_still_insufficient(tmp_path):
    """The column says Info, and the sentence has no approval words."""
    r, out = check(tmp_path, soa(), column_units(tmp_path, 'Info'))
    assert r.returncode == 1 and 'P-01 [lines 1-1]' in out and ': no approval' in out


# --- Failure 18: no standing header for refund cases (synthetic) -------------

def refund(tmp_path, fields):
    u = write_json(tmp_path / 'units.json', {'schema': 'cmb.units/1', 'source': 'notes', 'kind': 'notes', 'units': [
        {'id': 'U-001', 'line_from': 1, 'line_to': 1,
         'text': 'Treasurer tabled a refund of $650.00 to a resident for a cancelled course.'}]})
    p = {'schema': 'cmb.place/1', 'items': [
        {'id': 'P-01', 'units': ['U-001'], 'section': '6.refunds', 'remark': 'Info',
         'reason': 'a refund case tabled by the Treasurer', 'fields': fields,
         'quote': 'Treasurer tabled a refund'}]}
    return check(tmp_path, p, u)


def test_failure_18_a_refund_case_has_a_standing_header(tmp_path):
    r, out = refund(tmp_path, {'amount': '$650.00'})
    assert r.returncode == 0 and "Treasurer's report: refund cases" in out


def test_failure_18_true_positive_a_refund_without_its_amount_is_insufficient(tmp_path):
    r, out = refund(tmp_path, {})
    assert r.returncode == 1 and ': no amount' in out
