"""Glue between the browser demo and the real engine.

The page (app.js) loads Pyodide, copies the skill's scripts and the synthetic
scenarios into the in-browser file system, and calls these functions. Nothing
here re-implements a check: every finding comes from reconcile.py, every row
from docx_model.py, every comment from docx_comments.py. The same functions
run under ordinary Python in tests/test_demo_api.py.

All data is invented (tests/fixtures/scenarios.py).
"""
import json
from pathlib import Path
import shutil

import annotate_docx
import docx_model
import reconcile
import reconcile_docx
import scenarios as sc

WORK = Path('/tmp/cmb-demo')
FEATURED = ['safety_concern_deleted', 'percentage_changed', 'section_moved', 'annotation_deleted',
            'paraphrase', 'complex_layout_harmless', 'same_agency_row_deleted',
            'near_duplicate_rows_ambiguous']


def _fresh(name):
    folder = WORK / name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    return folder


def _rows(path):
    doc = docx_model.read_doc(path)
    comments = {}
    for c in doc.comments.values():
        comments.setdefault(c.row_position, []).append(
            {'author': c.author, 'text': c.text, 'done': c.done, 'replies': c.replies})
    return [{'position': r.position, 'number': r.number, 'kind': r.kind, 'paragraphs': r.paragraphs,
             'action': r.action, 'images': len(r.images), 'anchor': r.item_id,
             'comments': comments.get(r.position, [])} for r in doc.rows]


def list_scenarios():
    order = {name: n for n, name in enumerate(FEATURED)}
    items = sorted(sc.SCENARIOS, key=lambda s: (order.get(s.name, len(order)), sc.SCENARIOS.index(s)))
    return json.dumps([{'name': s.name, 'title': s.title, 'harmless': s.harmless, 'featured': s.name in order,
                        'expect': [list(e) for e in s.expect], 'note': s.note} for s in items])


def guided_draft():
    """Scene 2: a draft with [TBC] gaps, anchored and annotated by the real scripts.
    The prose stands in for the AI drafting step (no AI runs in the browser)."""
    folder = _fresh('guided')
    rows = sc.base_rows()
    for row in rows:
        row.comments = []
        row.bookmark = None
    sc.replace_text(rows, '6', 'the meeting ended at 9.45 pm.', 'the meeting ended at [TBC].')
    sc.replace_text(rows, '1', 'proposed by Mr Benjamin Tan and seconded by Ms Chloe Ng.',
                    'proposed by [TBC] and seconded by [TBC].')
    ledger = sc.ledger_for(sc.base_rows())
    questions = {'1': 'Who proposed and who seconded the confirmation of the last minutes?',
                 '2': 'Confirm the completion date with the HDB officer.',
                 '6': 'What time did the meeting end? A scheduled time is not a record.'}
    for item in ledger['items']:
        if item['number'] in questions:
            item['annotations'] = [{'id': 'A-%s' % item['number'], 'question': questions[item['number']]}]
    draft = sc.build_minutes(folder / 'draft.docx', rows)
    (folder / 'minutes-items.json').write_text(json.dumps(ledger), encoding='utf-8')
    code = annotate_docx.main([str(draft), '--items', str(folder / 'minutes-items.json'),
                               '--out', str(folder / 'draft-annotated.docx')])
    if code != 0:
        raise RuntimeError('annotate_docx failed')
    statuses = [{'id': it['id'], 'number': it['number'], 'status': it['status'],
                 'evidence': it['evidence']} for it in ledger['items']]
    return json.dumps({'rows': _rows(folder / 'draft-annotated.docx'), 'ledger': statuses,
                       'files': {'draft-annotated.docx': str(folder / 'draft-annotated.docx')}})


def run_scenario(name, anchors=True):
    """Scene 3: write the scenario's two Word files, reconcile them, and return
    both versions plus the report. Outputs are kept for download."""
    scenario = sc.by_name(name)
    folder = _fresh('run-' + name)
    original, edited, items = sc.write_scenario(scenario, folder, anchors=None if anchors else False)
    report = reconcile.reconcile(original, edited, items_path=items)
    written = reconcile_docx.write_outputs(report, edited, folder / 'review')
    data = report.to_dict()
    for finding, raw in zip(data['findings'], report.findings):
        finding['row_position'] = raw.row_position
    return json.dumps({
        'scenario': {'name': scenario.name, 'title': scenario.title, 'harmless': scenario.harmless,
                     'expect': [list(e) for e in scenario.expect], 'note': scenario.note},
        'original': _rows(original), 'edited': _rows(edited), 'report': data,
        'markdown': reconcile.render_markdown(report),
        'files': {w: str(folder / 'review' / w) for w in written},
    })
