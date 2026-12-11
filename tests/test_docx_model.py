"""docx_model reads what reconciliation needs; docx_comments writes review comments."""
import hashlib
import zipfile

import pytest
from docx import Document

import docx_comments
import docx_model
import scenarios as sc


def _write(tmp_path, rows, name='m.docx'):
    return sc.build_minutes(tmp_path / name, rows)


def test_reads_rows_actions_bookmarks_images_and_comments(tmp_path):
    doc = docx_model.read_doc(_write(tmp_path, sc.base_rows()))
    items = doc.items()
    assert [r.number for r in items] == ['1', '2', '3', '3.1', '3.2', '3.3', '3.4', '3.5', '4', '5', '6']
    two = doc.row('2')
    assert two.action == 'HDB'
    assert two.item_id == 'I-0002'
    assert two.text.startswith('Matters Arising. HDB confirmed')
    four = doc.row('4')
    assert four.images == [hashlib.sha256(sc.png((30, 120, 200))).hexdigest()]
    [comment] = doc.comments.values()
    assert comment.text == 'Confirm the completion date with the HDB officer.'
    assert comment.row_position == two.position
    assert comment.done is False and comment.replies == []
    assert doc.errors == []


def test_merged_heading_split_runs_and_nested_tables(tmp_path):
    plain = docx_model.read_doc(_write(tmp_path, sc.base_rows(), 'plain.docx'))
    doc = docx_model.read_doc(_write(tmp_path, sc._complex_base(), 'complex.docx'))
    headings = [r for r in doc.rows if r.kind == 'heading']
    assert [h.text for h in headings] == ['AGENCY REPORTS']
    assert doc.row('3.1').text == plain.row('3.1').text  # split runs read back exactly
    assert 'Carnival | $2,400' in doc.row('4').paragraphs
    assert doc.errors == []


def test_answered_and_done_comment(tmp_path):
    rows = sc.base_rows()
    sc._answer_comment(rows)
    doc = docx_model.read_doc(_write(tmp_path, rows))
    [comment] = doc.comments.values()
    assert comment.done is True
    assert comment.replies == ['HDB officer confirmed 31 December 2026 by email.']


@pytest.mark.parametrize('mutate, message', [
    (lambda rows: setattr(rows[2], 'number', '2'), 'duplicate'),
    (lambda rows: setattr(rows[2], 'number', ''), 'no valid number'),
])
def test_structure_problems_are_reported_not_raised(tmp_path, mutate, message):
    rows = sc.base_rows()
    mutate(rows)
    doc = docx_model.read_doc(_write(tmp_path, rows))
    assert any(message in e for e in doc.errors), doc.errors


def test_missing_tables_is_a_structure_error(tmp_path):
    path = tmp_path / 'empty.docx'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('word/document.xml', '<w:document xmlns:w="%s"><w:body><w:p/></w:body></w:document>'
                   % sc.W_NS)
    doc = docx_model.read_doc(path)
    assert doc.rows == [] and any('table' in e for e in doc.errors)


def test_unreadable_package_raises(tmp_path):
    bad = tmp_path / 'bad.docx'
    bad.write_bytes(b'not a zip')
    with pytest.raises(docx_model.DocxReadError):
        docx_model.read_doc(bad)


def test_tracked_changes_read_as_accepted(tmp_path):
    path = _write(tmp_path, sc.base_rows())
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    xml = parts['word/document.xml'].decode()
    old = '<w:t xml:space="preserve">Environment. NEA reported that dengue cases fell by 30% from the previous month.</w:t></w:r>'
    new = ('<w:t xml:space="preserve">Environment. NEA reported that dengue cases fell by </w:t></w:r>'
           '<w:del w:id="900" w:author="S"><w:r><w:delText>30%</w:delText></w:r></w:del>'
           '<w:ins w:id="901" w:author="S"><w:r><w:t>25%</w:t></w:r></w:ins>'
           '<w:r><w:t xml:space="preserve"> from the previous month.</w:t></w:r>')
    assert old in xml
    parts['word/document.xml'] = xml.replace(old, new).encode()
    tracked = tmp_path / 'tracked.docx'
    with zipfile.ZipFile(tracked, 'w') as z:
        for n, data in parts.items():
            z.writestr(n, data)
    doc = docx_model.read_doc(tracked)
    assert doc.row('3.5').text == 'Environment. NEA reported that dengue cases fell by 25% from the previous month.'
    assert doc.tracked_changes is True


def test_added_comments_are_readable_by_word_tools(tmp_path):
    src = _write(tmp_path, sc.base_rows())
    before = docx_model.read_doc(src)
    dst = docx_comments.add_comments(src, tmp_path / 'reviewed.docx', [
        (before.row('3.2').position, 'CMB-B1: a safety concern was deleted here.'),
        (before.row('4').position, 'CMB-R1: the finance image changed.'),
    ], author='Minutes reconciliation', date='2026-10-20T00:00:00Z')
    after = docx_model.read_doc(dst)
    texts = {c.text: c.row_position for c in after.comments.values()}
    assert texts['CMB-B1: a safety concern was deleted here.'] == before.row('3.2').position
    assert texts['CMB-R1: the finance image changed.'] == before.row('4').position
    assert 'Confirm the completion date with the HDB officer.' in texts  # existing comment kept
    assert len({c.id for c in after.comments.values()}) == 3
    Document(str(dst))  # still opens in python-docx


def test_comments_can_be_added_to_a_file_without_a_comments_part(tmp_path):
    rows = sc.base_rows()
    find2 = sc.find(rows, '2')
    find2.comments = []
    src = _write(tmp_path, rows)
    dst = docx_comments.add_comments(src, tmp_path / 'out.docx', [(docx_model.read_doc(src).row('2').position, 'Q')])
    after = docx_model.read_doc(dst)
    assert [c.text for c in after.comments.values()] == ['Q']
    Document(str(dst))


def test_bookmarks_can_be_added(tmp_path):
    rows = sc.base_rows()
    for r in rows:
        r.bookmark = None
    src = _write(tmp_path, rows)
    doc = docx_model.read_doc(src)
    dst = docx_comments.add_bookmarks(src, tmp_path / 'anchored.docx',
                                      {doc.row('3.2').position: 'I-0005'})
    assert docx_model.read_doc(dst).row('3.2').item_id == 'I-0005'
    Document(str(dst))
