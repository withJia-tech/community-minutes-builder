"""First-round input guard: each rule refuses a crafted bad file (true
positive) and still lets the ordinary file through (regression)."""
import subprocess
from types import SimpleNamespace
import zipfile

import pytest

import input_guard as G
from helpers import FIXTURES, lines, run_script

EVIDENCE = FIXTURES / 'attendance.json'
PROFILE = FIXTURES / 'committee-profile.json'


def rebuilt(src, dst, extra=None, replace=None):
    """Copy a DOCX, adding entries or replacing one entry's bytes."""
    replace = replace or {}
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            zout.writestr(info.filename, replace.get(info.filename, zin.read(info.filename)))
        for name, data in (extra or {}).items():
            zout.writestr(name, data)
    return dst


def refused(fn, *args):
    with pytest.raises(G.InputRefused) as exc:
        fn(*args)
    return str(exc.value)


# --- every file -----------------------------------------------------------

def test_not_a_regular_file_is_refused(tmp_path):
    assert 'not a regular file' in refused(G.check_file, tmp_path, 'text')


def test_oversized_file_is_refused(tmp_path, monkeypatch, docs):
    monkeypatch.setitem(G.MAX_BYTES, 'docx', 100)
    assert 'over the 0 MB limit' in refused(G.check_docx, docs['draft'])


def test_ordinary_draft_passes_every_docx_rule(docs):
    G.check_docx(docs['draft'])
    G.check_docx(docs['previous'])


# --- Word packages ------------------------------------------------------------

def test_text_file_renamed_to_docx_is_refused(tmp_path):
    fake = tmp_path / 'draft.docx'
    fake.write_text('not really a Word file')
    assert 'not a Word (.docx) file' in refused(G.check_docx, fake)


def test_too_many_parts_is_refused(tmp_path, monkeypatch, docs):
    monkeypatch.setattr(G, 'MAX_ENTRIES', 1)
    assert 'parts, over the limit' in refused(G.check_docx, docs['draft'])


def test_too_much_unpacked_data_is_refused(tmp_path, monkeypatch, docs):
    monkeypatch.setattr(G, 'MAX_UNPACKED', 1000)
    assert 'unpacks to' in refused(G.check_docx, docs['draft'])


def test_zip_bomb_entry_is_refused(tmp_path, docs):
    bomb = rebuilt(docs['draft'], tmp_path / 'bomb.docx',
                   extra={'word/media/pad.bin': b'\0' * (5 * G.MB)})
    assert 'likely zip bomb' in refused(G.check_docx, bomb)


def test_large_but_ordinary_media_passes(tmp_path, docs):
    import os
    noisy = rebuilt(docs['draft'], tmp_path / 'photo.docx',
                    extra={'word/media/photo.jpg': os.urandom(2 * G.MB)})
    G.check_docx(noisy)


@pytest.mark.parametrize('name', ['../escape.xml', '/etc/passwd', 'C:/x.xml', 'word/../../x'])
def test_part_name_outside_the_package_is_refused(tmp_path, docs, name):
    bad = rebuilt(docs['draft'], tmp_path / 'slip.docx', extra={name: b'x'})
    assert 'outside the package' in refused(G.check_docx, bad)


BILLION_LAUGHS = b'''<?xml version="1.0"?>
<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;">]>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:body><w:p><w:r><w:t>&lol2;</w:t></w:r></w:p></w:body></w:document>'''


def test_doctype_in_word_xml_is_refused(tmp_path, docs):
    bad = rebuilt(docs['draft'], tmp_path / 'laughs.docx',
                  replace={'word/document.xml': BILLION_LAUGHS})
    assert 'DOCTYPE or entity' in refused(G.check_docx, bad)


# --- PDF, text, JSON ----------------------------------------------------------

def test_pdf_without_pdf_header_is_refused(tmp_path, docs):
    fake = tmp_path / 'renamed.pdf'
    fake.write_bytes(b'PK\x03\x04 a zip renamed to pdf')
    assert 'not a PDF' in refused(G.check_pdf, fake)
    G.check_pdf(docs['deck'])


def test_binary_under_a_text_name_is_refused(tmp_path):
    bad = tmp_path / 'transcript.vtt'
    bad.write_bytes(b'WEBVTT\n\x00\x01\x02')
    assert 'binary data' in refused(G.read_text, bad)


def test_non_utf8_text_is_refused(tmp_path):
    bad = tmp_path / 'notes.txt'
    bad.write_bytes('caf\u00e9'.encode('latin-1'))
    assert 'not UTF-8' in refused(G.read_text, bad)


def test_utf8_text_with_bom_still_reads(tmp_path):
    ok = tmp_path / 'transcript.vtt'
    ok.write_bytes('\ufeffWEBVTT\n'.encode('utf-8'))
    assert G.read_text(ok, encoding='utf-8-sig') == 'WEBVTT\n'


def test_deeply_nested_json_is_refused(tmp_path):
    bad = tmp_path / 'profile.json'
    bad.write_text('[' * 200000 + ']' * 200000)
    assert 'nested too deeply' in refused(G.load_json, bad)


def test_real_profile_json_still_loads():
    assert isinstance(G.load_json(PROFILE), dict)


# --- the scripts fail closed, with a message rather than a traceback ----------

def test_attendance_audit_refuses_billion_laughs(tmp_path, docs):
    bad = rebuilt(docs['draft'], tmp_path / 'laughs.docx',
                  replace={'word/document.xml': BILLION_LAUGHS})
    r = run_script('attendance_audit.py', bad, '--evidence', EVIDENCE)
    assert r.returncode == 1
    assert 'OVERALL VERDICT: FAIL' in lines(r)
    assert 'refused laughs.docx' in r.stdout
    assert 'Traceback' not in r.stderr


def test_attendance_audit_still_passes_the_ordinary_draft(docs):
    r = run_script('attendance_audit.py', docs['draft'], '--evidence', EVIDENCE)
    assert r.returncode == 0, r.stdout


def test_attendance_audit_parser_no_longer_expands_entities():
    # Root cause: load_tables used etree.fromstring with the default parser.
    import attendance_audit
    import inspect
    assert 'resolve_entities=False' in inspect.getsource(attendance_audit.load_tables)


def test_lint_refuses_a_renamed_file(tmp_path):
    fake = tmp_path / 'draft.docx'
    fake.write_text('hello')
    r = run_script('lint_minutes.py', fake)
    assert r.returncode != 0
    assert 'refused draft.docx' in r.stdout + r.stderr
    assert 'Traceback' not in r.stderr


def test_transcript_with_binary_content_is_refused(tmp_path):
    import transcript_windows as T
    bad = tmp_path / 'meeting.vtt'
    bad.write_bytes(b'WEBVTT\n\x00')
    with pytest.raises(T.TranscriptError, match='binary data'):
        T.load_transcript(bad)


def test_pdf_tools_time_out_and_fail_closed(monkeypatch, docs):
    import row_audit

    def hang(argv, **kwargs):
        assert kwargs.get('timeout') == G.SUBPROCESS_TIMEOUT
        raise subprocess.TimeoutExpired(argv, kwargs['timeout'])
    monkeypatch.setattr(row_audit.subprocess, 'run', hang)
    with pytest.raises(ValueError, match='timed out'):
        row_audit.deck_pages(docs['deck'])


def test_swap_refuses_extreme_dpi():
    import swap_slide_images as S
    r = run_script('swap_slide_images.py', 'swap', 'unpacked', 'deck.pdf',
                   '--page', '1', '--rid', 'rId1', '--dpi', '5000')
    assert r.returncode == 1
    assert 'dpi between 1 and %d' % S.MAX_DPI in r.stderr


def test_swap_refuses_a_page_that_renders_too_large(tmp_path, monkeypatch, docs):
    from PIL import Image
    import swap_slide_images as S
    word = tmp_path / 'unpacked' / 'word'
    (word / 'media').mkdir(parents=True)
    (word / '_rels').mkdir()
    Image.new('RGB', (10, 10)).save(word / 'media' / 'image1.png')
    (word / '_rels' / 'document.xml.rels').write_text(
        '<Relationships><Relationship Id="rId8" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/image" Target="media/image1.png"/></Relationships>')
    (word / 'document.xml').write_text(
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
        '<w:body><w:drawing><wp:extent cx="2000" cy="1500"/><a:blip r:embed="rId8"/>'
        '</w:drawing></w:body></w:document>')

    def huge_render(argv, **kwargs):
        Image.new('1', (9000, 9000)).save(str(argv[-1]) + '-1.png')  # 81 MP
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(S.subprocess, 'run', huge_render)
    args = SimpleNamespace(unpacked=str(tmp_path / 'unpacked'), rid='rId8', pdf=str(docs['deck']),
                           page=1, dpi=72, left=0.1, right=0.9, top=0.1, bottom=0.9, preview=None)
    with pytest.raises(ValueError, match='too large to process safely'):
        S.cmd_swap(args)
    assert (word / 'media' / 'image1.png').stat().st_size < 1000   # untouched
