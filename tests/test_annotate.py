"""annotate_docx.py: anchors every ledger row and puts each open question in Word."""
import hashlib
import json

import docx_model
import reconcile
import scenarios as sc
from helpers import run_script, write_json

QUESTION = 'What percentage complete did HDB report for the Block 123 lift upgrading?'


def _draft(tmp_path, anchored=False):
    rows = sc.base_rows()
    ledger = sc.ledger_for(rows)
    for row in rows:
        row.comments = []
        if not anchored:
            row.bookmark = None
    for item in ledger['items']:
        if item['number'] == '2':
            item['annotations'] = [{'id': 'A-1', 'question': QUESTION}]
    draft = sc.build_minutes(tmp_path / 'draft.docx', rows)
    return draft, write_json(tmp_path / 'minutes-items.json', ledger)


def test_anchors_rows_and_adds_open_questions_as_comments(tmp_path):
    draft, ledger = _draft(tmp_path)
    before = hashlib.sha256(draft.read_bytes()).hexdigest()
    r = run_script('annotate_docx.py', draft, '--items', ledger, '--out', tmp_path / 'annotated.docx')
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'ANCHORED  11 row(s)' in r.stdout and 'QUESTIONS  1' in r.stdout
    doc = docx_model.read_doc(tmp_path / 'annotated.docx')
    assert [row.item_id for row in doc.items()] == ['I-%04d' % n for n in range(1, 12)]
    [comment] = doc.comments.values()
    assert comment.text == QUESTION and comment.row_position == doc.row('2').position
    assert hashlib.sha256(draft.read_bytes()).hexdigest() == before  # input untouched


def test_existing_anchors_are_kept_not_duplicated(tmp_path):
    draft, ledger = _draft(tmp_path, anchored=True)
    r = run_script('annotate_docx.py', draft, '--items', ledger, '--out', tmp_path / 'annotated.docx')
    assert r.returncode == 0, r.stdout
    assert 'ANCHORED  0 row(s)' in r.stdout
    doc = docx_model.read_doc(tmp_path / 'annotated.docx')
    assert all(len([b for b in row.bookmarks if b.startswith('cmb_')]) == 1 for row in doc.items())


def test_a_ledger_row_missing_from_the_draft_fails_closed(tmp_path):
    draft, ledger = _draft(tmp_path)
    data = json.loads(ledger.read_text())
    data['items'][4]['number'] = '3.9'
    write_json(ledger, data)
    r = run_script('annotate_docx.py', draft, '--items', ledger, '--out', tmp_path / 'annotated.docx')
    assert r.returncode == 1
    assert 'ledger item I-0005 (row 3.9) has no row in the draft' in r.stdout
    assert not (tmp_path / 'annotated.docx').exists()


def test_annotated_draft_reconciles_cleanly_and_lists_the_question(tmp_path):
    draft, ledger = _draft(tmp_path)
    annotated = tmp_path / 'annotated.docx'
    run_script('annotate_docx.py', draft, '--items', ledger, '--out', annotated)
    report = reconcile.reconcile(annotated, annotated, items_path=ledger)
    assert report.findings == []
    assert [q.text for q in report.open_questions] == [QUESTION]
