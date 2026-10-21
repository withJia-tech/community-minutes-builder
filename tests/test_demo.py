"""Browser smoke test for the live demo (demo/), run by its own CI job.

Builds the site with tools/build_demo.py, serves it locally and drives it
with Playwright: the real engine loads under Pyodide, a deleted safety
concern shows a blocker, a harmless move shows none, and a download works.

Pyodide comes from the CDN the page names. Where the CDN is unreachable,
set PYODIDE_LOCAL_DIR to a folder holding pyodide.js, pyodide.asm.js,
pyodide.asm.wasm, python_stdlib.zip, pyodide-lock.json and the lxml wheel
from the same Pyodide release; requests are then answered from there, and
the page itself is unchanged.
"""
import functools
import http.server
import importlib.util
import os
from pathlib import Path
import threading

import pytest

from helpers import REPO

sync_api = pytest.importorskip('playwright.sync_api')

CDN = 'https://cdn.jsdelivr.net/pyodide/v0.26.4/full/'
TYPES = {'.js': 'text/javascript', '.mjs': 'text/javascript', '.wasm': 'application/wasm',
         '.json': 'application/json', '.zip': 'application/zip', '.whl': 'application/zip'}


def _build(out):
    spec = importlib.util.spec_from_file_location('build_demo', REPO / 'tools' / 'build_demo.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(out)


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture
def site(tmp_path):
    root = _build(tmp_path / 'site')
    handler = functools.partial(_Quiet, directory=str(root))
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield 'http://127.0.0.1:%d/' % server.server_address[1]
    server.shutdown()


def _serve_pyodide_locally(page, folder):
    folder = Path(folder)

    def answer(route):
        name = route.request.url[len(CDN):].split('?')[0]
        path = folder / name
        if not path.is_file():
            route.fulfill(status=404, body='not in PYODIDE_LOCAL_DIR: ' + name)
            return
        route.fulfill(path=str(path), content_type=TYPES.get(path.suffix, 'application/octet-stream'),
                      headers={'Access-Control-Allow-Origin': '*'})

    page.route(CDN + '**', answer)


def _cdn_reachable():
    import urllib.request
    try:
        urllib.request.urlopen(CDN + 'pyodide.js', timeout=10).close()
        return True
    except OSError:
        return False


def test_demo_runs_the_real_engine(site, tmp_path):
    # The CI demo job sets REQUIRE_DEMO=1, so there an unreachable CDN fails
    # instead of skipping.
    if not os.environ.get('PYODIDE_LOCAL_DIR') and not os.environ.get('REQUIRE_DEMO') \
            and not _cdn_reachable():
        pytest.skip('Pyodide CDN unreachable; set PYODIDE_LOCAL_DIR to test offline')
    errors = []
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 390, 'height': 844})  # a phone
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        if os.environ.get('PYODIDE_LOCAL_DIR'):
            _serve_pyodide_locally(page, os.environ['PYODIDE_LOCAL_DIR'])
        page.goto(site)
        page.wait_for_selector('body[data-ready="true"]', timeout=180_000)

        page.click('#tab-draft')
        page.wait_for_selector('#draft-view mark.tbc')
        assert 'What time did the meeting end?' in page.inner_text('#draft-view')

        page.click('#tab-reconcile')
        page.wait_for_selector('#verdict.FAIL')
        overflow = page.evaluate('document.documentElement.scrollWidth - window.innerWidth')
        assert overflow <= 0, 'the page scrolls sideways on a phone by %dpx' % overflow
        blocking = page.locator('.finding.blocking')
        assert blocking.count() == 1
        assert 'walkway lights' in blocking.first.inner_text()

        with page.expect_download() as info:
            page.click('#downloads button:has-text("reviewed.docx")')
        saved = tmp_path / 'reviewed.docx'
        info.value.save_as(saved)
        assert saved.read_bytes()[:2] == b'PK'

        page.select_option('#scenario', 'section_moved')
        page.wait_for_selector('#verdict.WARN')
        assert page.locator('.finding.blocking').count() == 0
        assert page.locator('.finding.review_required').count() == 0

        page.uncheck('#anchors')
        page.select_option('#scenario', 'same_agency_row_deleted')
        page.wait_for_selector('#verdict.FAIL')
        assert 'walkway lights' in page.locator('.finding.blocking').first.inner_text()
        browser.close()
    assert errors == []
