"""The demo's Python glue, run under ordinary Python (the browser runs the same code)."""
import json
import sys

import pytest

from helpers import REPO

sys.path.insert(0, str(REPO / 'demo'))
demo_api = pytest.importorskip('demo_api')


def test_scenarios_are_listed_with_the_featured_ones_first():
    listed = json.loads(demo_api.list_scenarios())
    assert len(listed) == 20
    assert [s['name'] for s in listed[:3]] == demo_api.FEATURED[:3]
    assert all(s['featured'] for s in listed[:len(demo_api.FEATURED)])


def test_guided_draft_has_gaps_anchors_and_question_comments():
    data = json.loads(demo_api.guided_draft())
    items = [r for r in data['rows'] if r['kind'] == 'item']
    assert all(r['anchor'] for r in items)
    by_number = {r['number']: r for r in items}
    assert '[TBC]' in ' '.join(by_number['6']['paragraphs'])
    assert [c['text'] for c in by_number['6']['comments']] == [
        'What time did the meeting end? A scheduled time is not a record.']
    assert {i['status'] for i in data['ledger']} == {'unverified'}  # nothing confirmed by default


def test_a_scenario_runs_the_real_engine_and_offers_downloads():
    data = json.loads(demo_api.run_scenario('safety_concern_deleted'))
    assert data['report']['verdict'] == 'FAIL'
    [blocker] = [f for f in data['report']['findings'] if f['category'] == 'blocking']
    assert 'walkway lights' in blocker['original'] and blocker['row_position']
    assert set(data['files']) >= {'reconciliation.json', 'reviewed.docx'}
    for path in data['files'].values():
        with open(path, 'rb') as fh:
            assert fh.read(2) in (b'PK', b'{\n', b'# ', b'{"')


def test_a_harmless_scenario_has_no_alerts_with_or_without_anchors():
    for anchors in (True, False):
        data = json.loads(demo_api.run_scenario('section_moved', anchors))
        assert [f for f in data['report']['findings'] if f['category'] != 'informational'] == []


def test_the_built_site_carries_every_module_the_engine_imports(tmp_path):
    """Regression guard: a new import in the engine must also reach the site."""
    import importlib.util
    import subprocess
    spec = importlib.util.spec_from_file_location('build_demo', REPO / 'tools' / 'build_demo.py')
    build_demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_demo)
    site = build_demo.build(tmp_path / 'site')
    manifest = json.loads((site / 'py' / 'manifest.json').read_text())
    assert all((site / 'py' / name).is_file() for name in manifest['files'])
    # Only the site's py/ folder, the standard library and lxml are importable here,
    # as in the browser.
    code = ('import sys; sys.path = [p for p in sys.path if "community-minutes-builder" not in p]; '
            'sys.path.insert(0, %r); import demo_api, json; '
            'print(len(json.loads(demo_api.list_scenarios())))' % str(site / 'py'))
    result = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True, timeout=60,
                            cwd=str(tmp_path))
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == '20'
