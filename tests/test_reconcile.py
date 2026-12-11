"""Edit reconciliation: what a volunteer changed in Word, sorted by what needs attention.

Every labelled scenario in tests/fixtures/scenarios.py runs here. Each
expected finding is a true-positive check; every harmless scenario is a
false-positive check (no blocking or review-required finding may appear).
"""
import json

import pytest

import reconcile
import scenarios as sc
from helpers import run_script, write_json


def run(tmp_path, scenario, anchors=None, ledger=True, **kwargs):
    original, edited, items = sc.write_scenario(scenario, tmp_path / scenario.name, anchors=anchors)
    return reconcile.reconcile(original, edited, items_path=items if ledger else None, **kwargs)


def found(report):
    out = {(f.category, f.kind) for f in report.findings}
    out |= {(u.category, u.kind) for u in report.unchanged_unverified}
    return out


def of_kind(report, kind):
    return [f for f in report.findings if f.kind == kind]


@pytest.mark.parametrize('scenario', sc.SCENARIOS, ids=lambda s: s.name)
def test_every_labelled_finding_is_reported(tmp_path, scenario):
    report = run(tmp_path, scenario)
    missing = [e for e in scenario.expect if tuple(e) not in found(report)]
    assert not missing, 'missing %s; got %s' % (missing, sorted(found(report)))


@pytest.mark.parametrize('scenario', [s for s in sc.SCENARIOS if s.harmless], ids=lambda s: s.name)
def test_harmless_edits_raise_no_blocking_or_review_finding(tmp_path, scenario):
    report = run(tmp_path, scenario)
    alerts = [(f.kind, f.what_changed) for f in report.findings if f.category != 'informational']
    assert not alerts


ANCHOR_FREE = ['safety_concern_deleted', 'percentage_changed', 'owner_changed', 'section_moved',
               'same_agency_rows_swapped', 'same_agency_row_deleted', 'decision_deleted', 'paraphrase']


@pytest.mark.parametrize('name', ANCHOR_FREE)
def test_the_same_results_without_item_anchors(tmp_path, name):
    """Copy-paste in Word can drop bookmarks; matching must still hold."""
    scenario = sc.by_name(name)
    report = run(tmp_path, scenario, anchors=False)
    missing = [e for e in scenario.expect if tuple(e) not in found(report)]
    assert not missing, 'missing %s; got %s' % (missing, sorted(found(report)))
    if scenario.harmless:
        assert not [f for f in report.findings if f.category != 'informational']


# --- specific behaviour -------------------------------------------------------------------

def test_identical_files_report_nothing(tmp_path):
    scenario = sc.Scenario('same', 'same', sc.base_rows(), sc.base_rows(), [])
    report = run(tmp_path, scenario)
    assert report.findings == []


def test_deleted_safety_concern_names_the_sentence_and_its_roles(tmp_path):
    report = run(tmp_path, sc.by_name('safety_concern_deleted'))
    [finding] = [f for f in of_kind(report, 'sentence_deleted') if f.category == 'blocking']
    assert 'walkway lights' in finding.original
    assert 'safety' in finding.what_changed and 'concern' in finding.what_changed
    assert finding.question


def test_figure_change_shows_both_values_and_needs_evidence(tmp_path):
    report = run(tmp_path, sc.by_name('percentage_changed'))
    [finding] = of_kind(report, 'fact_changed')
    assert '65%' in finding.what_changed and '56%' in finding.what_changed
    assert finding.requires_evidence is True


def test_owner_change_is_read_from_the_action_column(tmp_path):
    report = run(tmp_path, sc.by_name('owner_changed'))
    [finding] = of_kind(report, 'owner_changed')
    assert 'HDB' in finding.what_changed and 'LTA' in finding.what_changed


def test_deleted_row_is_not_paired_with_the_other_row_of_the_same_agency(tmp_path):
    """Regression guard: two HDB rows on different issues must not be matched
    just because both mention HDB."""
    report = run(tmp_path, sc.by_name('same_agency_row_deleted'), anchors=False)
    [deleted] = of_kind(report, 'item_deleted')
    assert deleted.category == 'blocking' and 'walkway lights' in deleted.original
    assert not of_kind(report, 'fact_changed') and not of_kind(report, 'sentence_deleted')


def test_moved_section_is_not_reported_as_deleted_or_changed(tmp_path):
    report = run(tmp_path, sc.by_name('section_moved'))
    kinds = {f.kind for f in report.findings}
    assert 'section_moved' in kinds
    assert not kinds & {'item_deleted', 'item_added', 'fact_changed', 'sentence_deleted'}


def test_unchanged_does_not_mean_verified(tmp_path):
    report = run(tmp_path, sc.by_name('unverified_unchanged'))
    assert report.findings == []
    listed = [(u.item_id, u.status) for u in report.unchanged_unverified]
    assert listed == [('I-0004', 'unverified')]


def test_without_a_ledger_unchanged_items_are_counted_as_unverified(tmp_path):
    report = run(tmp_path, sc.by_name('unverified_unchanged'), ledger=False)
    assert report.unchanged_unverified == []
    assert report.summary['unverified_without_ledger'] == 11
    assert any('no evidence ledger' in note.casefold() for note in report.notes)


def test_ambiguous_twin_rows_are_not_guessed(tmp_path):
    report = run(tmp_path, sc.by_name('near_duplicate_rows_ambiguous'))
    [uncertain] = of_kind(report, 'uncertain_match')
    assert '3.3' in uncertain.original and '3.4' in uncertain.original
    assert not of_kind(report, 'fact_changed')  # no claim about which twin changed


def test_split_row_is_moved_content_not_a_deletion(tmp_path):
    report = run(tmp_path, sc.by_name('row_split'))
    assert not [f for f in report.findings if f.kind in ('sentence_deleted', 'item_deleted')]


def test_open_questions_are_listed_separately_not_as_changes(tmp_path):
    report = run(tmp_path, sc.by_name('paraphrase'))
    assert [q.text for q in report.open_questions] == ['Confirm the completion date with the HDB officer.']
    assert not of_kind(report, 'annotation_deleted')


def test_name_change_against_the_register(tmp_path):
    rows = sc.base_rows()
    sc.replace_text(rows, '3.2', 'Mr Daniel Koh', 'Mr Daniel Kho')
    scenario = sc.Scenario('name', 'name', sc.base_rows(), rows, [])
    profile = write_json(tmp_path / 'profile.json', {'people': [
        {'name': 'Daniel Koh', 'titles': ['Mr'], 'aliases': ['Daniel Kho']}]})
    with_profile = run(tmp_path, scenario, profile_path=profile)
    [f] = of_kind(with_profile, 'name_changed')
    assert f.category == 'blocking' and 'Daniel Kho' in f.what_changed
    without = run(tmp_path / 'b', scenario)
    [g] = of_kind(without, 'name_changed')
    assert g.category == 'review_required'


def test_structure_corruption_blocks(tmp_path):
    rows = sc.base_rows()
    sc.find(rows, '3.3').number = '3.2'
    report = run(tmp_path, sc.Scenario('dup', 'dup', sc.base_rows(), rows, []))
    assert any(f.category == 'blocking' and f.kind == 'structure_error' for f in report.findings)


def test_unreadable_edited_file_blocks_and_unreadable_original_raises(tmp_path):
    good = sc.build_minutes(tmp_path / 'good.docx', sc.base_rows())
    bad = tmp_path / 'bad.docx'
    bad.write_bytes(b'not a docx')
    report = reconcile.reconcile(good, bad)
    assert [f.kind for f in report.findings] == ['structure_error']
    with pytest.raises(reconcile.ReconcileInputError):
        reconcile.reconcile(bad, good)


def test_finding_ids_are_stable_across_runs(tmp_path):
    first = run(tmp_path / 'a', sc.by_name('percentage_changed'))
    second = run(tmp_path / 'b', sc.by_name('percentage_changed'))
    assert [f.id for f in first.findings] == [f.id for f in second.findings]


def test_ledger_change_history_records_the_change(tmp_path):
    report = run(tmp_path, sc.by_name('percentage_changed'))
    item = {i.id: i for i in report.next_items}['I-0002']
    assert item.history and '65%' in item.history[-1].detail


# --- semantic round-trip ----------------------------------------------------------

def test_reworded_sentences_are_offered_for_a_meaning_check(tmp_path):
    report = run(tmp_path, sc.by_name('paraphrase'))
    [request] = report.semantic_requests
    assert 'previous month' in request['original'] and 'compared with' in request['revised']


def _judgements(tmp_path, report, same_meaning):
    return write_json(tmp_path / 'judgements.json', {'schema': reconcile.SCHEMA_JUDGEMENTS, 'judgements': [
        {'id': r['id'], 'same_meaning': same_meaning, 'explanation': 'checked'} for r in report.semantic_requests]})


def test_a_meaning_judgement_can_raise_a_finding(tmp_path):
    first = run(tmp_path, sc.by_name('paraphrase'))
    judgements = _judgements(tmp_path, first, False)
    second = run(tmp_path / 'again', sc.by_name('paraphrase'), judgements_path=judgements)
    assert ('review_required', 'meaning_changed') in found(second)


def test_a_meaning_judgement_never_clears_a_deterministic_finding(tmp_path):
    scenario = sc.by_name('percentage_changed')
    first = run(tmp_path, scenario)
    request = {'id': 'S-anything', 'original': '', 'revised': ''}
    judgements = write_json(tmp_path / 'j.json', {'schema': reconcile.SCHEMA_JUDGEMENTS, 'judgements': [
        {'id': f.id, 'same_meaning': True, 'explanation': 'same'} for f in first.findings] + [
        dict(request, same_meaning=True, explanation='same')]})
    second = run(tmp_path / 'again', scenario, judgements_path=judgements)
    assert [(f.category, f.kind) for f in second.findings] == [(f.category, f.kind) for f in first.findings]


def test_malformed_judgements_are_refused(tmp_path):
    bad = write_json(tmp_path / 'j.json', {'schema': reconcile.SCHEMA_JUDGEMENTS,
                                           'judgements': [{'id': 'S-1', 'same_meaning': 'yes'}]})
    with pytest.raises(reconcile.ReconcileInputError):
        run(tmp_path, sc.by_name('paraphrase'), judgements_path=bad)


# --- resolutions --------------------------------------------------------------------

def test_resolving_a_fact_needs_evidence(tmp_path):
    first = run(tmp_path, sc.by_name('percentage_changed'))
    [fact] = of_kind(first, 'fact_changed')
    no_evidence = write_json(tmp_path / 'r1.json', {'schema': 'cmb.resolutions/1', 'resolutions': [
        {'finding': fact.id, 'answer': 'It is 56%', 'by': 'Secretary', 'evidence': '', 'at': 'now'}]})
    still = run(tmp_path / 'b', sc.by_name('percentage_changed'), resolutions_path=no_evidence)
    assert of_kind(still, 'fact_changed')[0].resolution_status == 'needs_evidence'
    assert still.summary['unresolved']['blocking'] == 1
    with_evidence = write_json(tmp_path / 'r2.json', {'schema': 'cmb.resolutions/1', 'resolutions': [
        {'finding': fact.id, 'answer': 'It is 56%', 'by': 'Secretary', 'evidence': 'SRC-02 slide 4',
         'at': 'now'}]})
    done = run(tmp_path / 'c', sc.by_name('percentage_changed'), resolutions_path=with_evidence)
    assert of_kind(done, 'fact_changed')[0].resolution_status == 'resolved'
    assert done.summary['unresolved']['blocking'] == 0


# --- the command line and its three outputs ------------------------------------------------

def test_cli_writes_json_markdown_and_annotated_docx(tmp_path):
    original, edited, items = sc.write_scenario(sc.by_name('safety_concern_deleted'), tmp_path / 's')
    out = tmp_path / 'review'
    result = run_script('reconcile_docx.py', '--original', original, '--edited', edited,
                        '--items', items, '--out-dir', out)
    assert result.returncode == 1, result.stdout + result.stderr
    assert 'OVERALL VERDICT: FAIL' in result.stdout
    data = json.loads((out / 'reconciliation.json').read_text())
    assert data['schema'] == 'cmb.reconcile/1'
    finding = data['findings'][0]
    for key in ('id', 'category', 'kind', 'item', 'original', 'revised', 'what_changed',
                'why_it_matters', 'evidence', 'question', 'resolution_status', 'requires_evidence'):
        assert key in finding
    md = (out / 'reconciliation.md').read_text()
    assert md.index('## Blocking') < md.index('## Review required') < md.index('## Informational')
    import docx_model
    reviewed = docx_model.read_doc(out / 'reviewed.docx')
    notes = [c.text for c in reviewed.comments.values() if c.author == 'Minutes reconciliation']
    assert any('walkway lights' in n for n in notes)
    assert (out / 'semantic-requests.json').exists()


def test_cli_passes_harmless_edits(tmp_path):
    original, edited, items = sc.write_scenario(sc.by_name('section_moved'), tmp_path / 's')
    result = run_script('reconcile_docx.py', '--original', original, '--edited', edited,
                        '--out-dir', tmp_path / 'review')
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'BLOCKER' not in result.stdout
