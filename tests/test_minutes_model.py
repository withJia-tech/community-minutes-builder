"""The review contract: item states, invariants, and the append-only resolution record."""
import json

import pytest

import minutes_model as mm
from helpers import run_script, write_json

AT = '2026-10-20T09:00:00Z'


def item(**overrides):
    data = {'id': 'I-0001', 'section': '3', 'order': 1, 'number': '3.1',
            'text': 'HDB shared that lift upgrading at Block 123 is 65% complete.',
            'raised_by': '', 'concern': '', 'response': 'Lift upgrading 65% complete',
            'decision': '', 'action_owner': 'HDB', 'deadline': '',
            'evidence': [], 'status': 'unverified', 'annotations': [], 'history': []}
    data.update(overrides)
    return data


def ledger(*items):
    return {'schema': mm.SCHEMA_ITEMS, 'items': list(items)}


def test_ledger_round_trips(tmp_path):
    path = write_json(tmp_path / 'items.json', ledger(item()))
    items = mm.load_items(path)
    assert items[0].id == 'I-0001' and items[0].status == 'unverified'
    mm.save_items(tmp_path / 'out.json', items)
    assert json.loads((tmp_path / 'out.json').read_text())['items'][0]['response'] == 'Lift upgrading 65% complete'


@pytest.mark.parametrize('bad, message', [
    ({'schema': 'something-else', 'items': []}, 'schema'),
    (ledger(item(status='approved')), 'unknown state'),
    (ledger(item(id='item one')), 'item id'),
    (ledger(item(), item()), 'duplicate item id'),
    (ledger(item(evidence=[{'source': 'SRC-01', 'status': 'maybe'}])), 'evidence status'),
])
def test_ledger_fails_closed_on_malformed_input(tmp_path, bad, message):
    path = write_json(tmp_path / 'items.json', bad)
    with pytest.raises(mm.ContractError, match=message):
        mm.load_items(path)


def test_confirmed_status_needs_confirmed_evidence(tmp_path):
    path = write_json(tmp_path / 'items.json', ledger(item(status='confirmed')))
    with pytest.raises(mm.ContractError, match='confirmed evidence'):
        mm.load_items(path)


def test_suggested_evidence_never_counts_as_confirmation(tmp_path):
    suggested = [{'source': 'SRC-02', 'location': 'slide 4', 'status': 'suggested'}]
    path = write_json(tmp_path / 'items.json', ledger(item(status='confirmed', evidence=suggested)))
    with pytest.raises(mm.ContractError, match='confirmed evidence'):
        mm.load_items(path)


def test_transition_to_confirmed_requires_evidence_and_records_history():
    it = mm.Item.from_dict(item())
    with pytest.raises(mm.ContractError, match='confirmed evidence'):
        mm.transition(it, 'confirmed', actor='Secretary', reason='looked right', at=AT)
    it.evidence.append(mm.Evidence(source='SRC-02', location='slide 4', status='confirmed',
                                   confirmed_by='Secretary', confirmed_at=AT))
    mm.transition(it, 'confirmed', actor='Secretary', reason='checked slide 4', at=AT)
    assert it.status == 'confirmed'
    assert it.history[-1].event == 'unverified -> confirmed'


def test_a_change_to_a_confirmed_item_reopens_it():
    it = mm.Item.from_dict(item(status='confirmed', evidence=[
        {'source': 'SRC-02', 'location': 'slide 4', 'status': 'confirmed',
         'confirmed_by': 'Secretary', 'confirmed_at': AT}]))
    mm.mark_changed(it, actor='edited DOCX', reason='65% became 56%', at=AT)
    assert it.status == 'changed'
    assert all(e.status == 'suggested' for e in it.evidence)


def test_disallowed_transition_is_refused():
    it = mm.Item.from_dict(item(status='suggested'))
    with pytest.raises(mm.ContractError, match='not allowed'):
        mm.transition(it, 'resolved', actor='Secretary', reason='done', at=AT)


def test_resolved_needs_every_annotation_answered(tmp_path):
    open_q = [{'id': 'Q-1', 'question': 'Who seconded?', 'status': 'open'}]
    path = write_json(tmp_path / 'items.json', ledger(item(status='resolved', annotations=open_q)))
    with pytest.raises(mm.ContractError, match='annotation'):
        mm.load_items(path)


# --- resolutions ---------------------------------------------------------------

def test_resolutions_are_append_only(tmp_path):
    path = tmp_path / 'resolutions.json'
    mm.append_resolution(path, finding='F-aaaa', answer='Confirmed with HDB officer', by='Secretary',
                         evidence='SRC-02 slide 4', at=AT)
    first = json.loads(path.read_text())['resolutions'][0]
    mm.append_resolution(path, finding='F-bbbb', answer='Moved on purpose', by='Chair', at=AT)
    entries = json.loads(path.read_text())['resolutions']
    assert entries[0] == first and len(entries) == 2
    assert mm.latest_resolutions(mm.load_resolutions(path))['F-bbbb']['by'] == 'Chair'


@pytest.mark.parametrize('entry, message', [
    ({'finding': 'F-1', 'answer': '', 'by': 'S', 'at': AT}, 'answer'),
    ({'finding': 'F-1', 'answer': 'ok', 'by': '', 'at': AT}, 'who'),
])
def test_resolution_entries_need_an_answer_and_a_person(tmp_path, entry, message):
    path = write_json(tmp_path / 'r.json', {'schema': mm.SCHEMA_RESOLUTIONS, 'resolutions': [entry]})
    with pytest.raises(mm.ContractError, match=message):
        mm.load_resolutions(path)


def _reconciliation(tmp_path):
    return write_json(tmp_path / 'reconciliation.json', {
        'schema': 'cmb.reconcile/1',
        'findings': [
            {'id': 'F-fact', 'kind': 'fact_changed', 'requires_evidence': True},
            {'id': 'F-move', 'kind': 'section_moved', 'requires_evidence': False},
        ]})


def test_resolve_cli_refuses_a_factual_answer_without_evidence(tmp_path):
    rec = _reconciliation(tmp_path)
    result = run_script('review_resolve.py', tmp_path / 'r.json', '--finding', 'F-fact',
                        '--answer', 'It is 56%', '--by', 'Secretary', '--reconciliation', rec, '--at', AT)
    assert result.returncode == 1
    assert 'needs --evidence' in result.stdout
    assert not (tmp_path / 'r.json').exists()


def test_resolve_cli_records_answers(tmp_path):
    rec = _reconciliation(tmp_path)
    ok = run_script('review_resolve.py', tmp_path / 'r.json', '--finding', 'F-fact', '--answer', 'It is 56%',
                    '--evidence', 'SRC-02 slide 4', '--by', 'Secretary', '--reconciliation', rec, '--at', AT)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    moved = run_script('review_resolve.py', tmp_path / 'r.json', '--finding', 'F-move',
                       '--answer', 'Chair asked for this order', '--by', 'Chair', '--reconciliation', rec, '--at', AT)
    assert moved.returncode == 0, moved.stdout + moved.stderr
    entries = json.loads((tmp_path / 'r.json').read_text())['resolutions']
    assert [e['finding'] for e in entries] == ['F-fact', 'F-move']
    unknown = run_script('review_resolve.py', tmp_path / 'r.json', '--finding', 'F-nope', '--answer', 'x',
                         '--by', 'S', '--reconciliation', rec, '--at', AT)
    assert unknown.returncode == 1 and 'not in' in unknown.stdout


def test_resolve_cli_finds_the_reconciliation_next_to_the_resolutions(tmp_path):
    """Regression: without --reconciliation the CLI could not tell a factual
    finding from any other and recorded an answer with no evidence."""
    _reconciliation(tmp_path)  # tmp_path/reconciliation.json, beside r.json
    result = run_script('review_resolve.py', tmp_path / 'r.json', '--finding', 'F-fact',
                        '--answer', 'It is 56%', '--by', 'Secretary', '--at', AT)
    assert result.returncode == 1, result.stdout
    assert 'needs --evidence' in result.stdout
    assert not (tmp_path / 'r.json').exists()
    moved = run_script('review_resolve.py', tmp_path / 'r.json', '--finding', 'F-move',
                       '--answer', 'Chair asked for this order', '--by', 'Chair', '--at', AT)
    assert moved.returncode == 0, moved.stdout  # a non-factual answer still records
