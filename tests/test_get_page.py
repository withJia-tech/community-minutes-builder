"""The "Get the minutes builder" page and its downloads, as tools/build_demo.py writes them."""
import importlib.util
import json
from pathlib import Path
import zipfile

REPO = Path(__file__).resolve().parent.parent


def _build(out):
    spec = importlib.util.spec_from_file_location('build_demo', REPO / 'tools' / 'build_demo.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(out)


def test_get_page_has_three_doors_and_its_downloads(tmp_path):
    site = _build(tmp_path / 'site')
    version = json.loads((REPO / 'plugins' / 'ccc-minutes-builder' / '.claude-plugin'
                          / 'plugin.json').read_text(encoding='utf-8'))['version']
    page = (site / 'get.html').read_text(encoding='utf-8')
    assert '{{' not in page and 'version %s' % version in page
    for door in ('id="claude-code"', 'id="claude-app"', 'id="any-ai"'):
        assert door in page
    # The Claude app is the start-here door, ahead of the other two.
    assert page.index('id="claude-app"') < page.index('id="any-ai"') < page.index('id="claude-code"')
    assert 'Start here' in page and 'Copy the request' in page
    # One person, one flow: no check files, install prerequisites or second person.
    for jargon in ('.json', 'Poppler', 'Python', 'reload-plugins', 'hooks', 'helper'):
        assert jargon not in page, jargon
    assert '/plugin marketplace add withJia-tech/community-minutes-builder' in page
    assert '/plugin install ccc-minutes-builder@community-minutes-builder' in page
    assert 'Illustrative only' in page
    assert 'get.html' in (site / 'index.html').read_text(encoding='utf-8')

    portable = site / 'downloads' / 'minutes-instructions.md'
    assert portable.read_bytes() == (REPO / 'portable' / 'minutes-instructions.md').read_bytes()

    with zipfile.ZipFile(site / 'downloads' / 'ccc-minutes-builder.zip') as zf:
        names = zf.namelist()
    assert 'ccc-minutes-builder/SKILL.md' in names
    assert all(n.startswith('ccc-minutes-builder/') for n in names)
    assert not any('__pycache__' in n or n.endswith('.pyc') for n in names)
