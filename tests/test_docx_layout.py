"""docx_layout reads multi-paragraph cells without gluing paragraphs together."""
import json

import build
from helpers import run_script, write_json

W_NS = build.W_NS


def _multi_para_docx(path, paragraphs, action=''):
    """One minutes row whose content cell holds several paragraphs."""
    content = ''.join(build._para(text) for text in paragraphs)
    items_xml = ('<w:tbl><w:tr>%s<w:tc>%s</w:tc>%s</w:tr></w:tbl>'
                 % (build._cell('1'), content, build._cell(action)))
    body = (build._para('Minutes') + build.attendance_table(build.ATTENDANCE) +
            build._para() + items_xml + '<w:sectPr/>')
    xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
           '<w:document xmlns:w="%s"><w:body>%s</w:body></w:document>' % (W_NS, body))
    return build._write_zip(path, [
        ('[Content_Types].xml', build.CONTENT_TYPES),
        ('_rels/.rels', build.ROOT_RELS),
        ('word/document.xml', xml),
    ])


def test_cell_paragraphs_are_separated(tmp_path):
    from docx_layout import read_rows
    docx = _multi_para_docx(tmp_path / 'm.docx', ["Chairman's report", 'Alice Lim thanked members.'])
    [row] = read_rows(docx)
    assert row.content == "Chairman's report Alice Lim thanked members."


def test_untitled_name_after_a_heading_paragraph_is_still_flagged(tmp_path):
    """Regression: paragraphs were joined with no separator ("reportAlice Lim"),
    so the name's word boundary vanished and the missing-title check passed."""
    docx = _multi_para_docx(tmp_path / 'm.docx', ["Chairman's report", 'Alice Lim thanked members.'])
    profile = write_json(tmp_path / 'p.json', {'people': [{'name': 'Alice Lim', 'titles': ['Mdm']}]})
    result = run_script('lint_minutes.py', docx, '--profile', profile)
    assert "'Alice Lim' first appears in minutes row 1 without an approved title" in result.stdout


def test_titled_name_after_a_heading_paragraph_passes(tmp_path):
    docx = _multi_para_docx(tmp_path / 'm.docx', ["Chairman's report", 'Mdm Alice Lim thanked members.'])
    profile = write_json(tmp_path / 'p.json', {'people': [{'name': 'Alice Lim', 'titles': ['Mdm']}]})
    result = run_script('lint_minutes.py', docx, '--profile', profile)
    assert 'without an approved title' not in result.stdout
