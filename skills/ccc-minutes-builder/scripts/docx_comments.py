"""Write review comments and item anchors into a copy of a minutes DOCX.

Comments are ordinary Word comments: they show in Word's margin, the
secretary can reply and mark them Done, and reconciliation reads both back.
Anchors are hidden bookmarks named cmb_<item id> in a row's number cell.

The input file is never modified; a new file is written with every other
part copied unchanged.
"""
import zipfile

from lxml import etree

from docx_layout import W
from docx_model import PKG_REL
from minutes_model import now_utc
import input_guard

COMMENTS_TYPE = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments'
COMMENTS_CONTENT = 'application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml'
CT = '{http://schemas.openxmlformats.org/package/2006/content-types}'
XML_SPACE = '{http://www.w3.org/XML/1998/namespace}space'


def _read(src):
    with input_guard.open_docx(src) as z:
        return [(info, z.read(info.filename)) for info in z.infolist()]


def _write(dst, members):
    with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as z:
        for info, data in members:
            z.writestr(info, data)
    return dst


def _xml(data):
    return input_guard.parse_xml(data, 'a part of the Word file')


def _bytes(root):
    return etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True)


def _minutes_rows(document):
    tables = document.find(W + 'body').findall(W + 'tbl')
    if len(tables) < 2:
        raise ValueError('no minutes table to annotate')
    return tables[-1].findall(W + 'tr')


def _first_paragraph(cell):
    para = cell.find(W + 'p')
    if para is None:
        para = etree.SubElement(cell, W + 'p')
    return para


def _insert_start(para, element):
    ppr = para.find(W + 'pPr')
    para.insert(para.index(ppr) + 1 if ppr is not None else 0, element)


def _run(text):
    r = etree.Element(W + 'r')
    t = etree.SubElement(r, W + 't')
    t.text = text
    t.set(XML_SPACE, 'preserve')
    return r


def add_comments(src, dst, notes, author='Minutes reconciliation', date=None):
    """notes: [(row_position, text)]. Each note becomes a Word comment anchored
    on the first paragraph of that row's content cell."""
    date = date or now_utc()
    members = _read(src)
    parts = {info.filename: i for i, (info, _) in enumerate(members)}
    document = _xml(members[parts['word/document.xml']][1])
    rows = _minutes_rows(document)

    if 'word/comments.xml' in parts:
        comments = _xml(members[parts['word/comments.xml']][1])
    else:
        comments = etree.Element(W + 'comments', nsmap={'w': W[1:-1]})
    used = [int(c.get(W + 'id')) for c in comments.findall(W + 'comment')
            if (c.get(W + 'id') or '').isdigit()]
    used += [int(e.get(W + 'id')) for e in document.iter(W + 'commentRangeStart', W + 'commentReference')
             if (e.get(W + 'id') or '').isdigit()]
    next_id = max(used, default=-1) + 1

    for position, text in notes:
        tr = rows[position - 1]
        cells = tr.findall(W + 'tc')
        para = _first_paragraph(cells[1] if len(cells) >= 2 else cells[0])
        cid = str(next_id)
        next_id += 1
        _insert_start(para, etree.Element(W + 'commentRangeStart', {W + 'id': cid}))
        etree.SubElement(para, W + 'commentRangeEnd', {W + 'id': cid})
        ref_run = etree.SubElement(para, W + 'r')
        etree.SubElement(ref_run, W + 'commentReference', {W + 'id': cid})
        comment = etree.SubElement(comments, W + 'comment', {
            W + 'id': cid, W + 'author': author, W + 'date': date, W + 'initials': author[:1]})
        for line in str(text).split('\n'):
            p = etree.SubElement(comment, W + 'p')
            p.append(_run(line))

    replace = {'word/document.xml': _bytes(document), 'word/comments.xml': _bytes(comments)}
    rels_name = 'word/_rels/document.xml.rels'
    rels = (_xml(members[parts[rels_name]][1]) if rels_name in parts else
            etree.Element(PKG_REL + 'Relationships', nsmap={None: PKG_REL[1:-1]}))
    if not any(r.get('Type') == COMMENTS_TYPE for r in rels.iter(PKG_REL + 'Relationship')):
        ids = {r.get('Id') for r in rels.iter(PKG_REL + 'Relationship')}
        rid = 'rIdCmbComments'
        while rid in ids:
            rid += 'x'
        etree.SubElement(rels, PKG_REL + 'Relationship',
                         {'Id': rid, 'Type': COMMENTS_TYPE, 'Target': 'comments.xml'})
    replace[rels_name] = _bytes(rels)
    types = _xml(members[parts['[Content_Types].xml']][1]) if '[Content_Types].xml' in parts else None
    if types is not None and not any(o.get('PartName') == '/word/comments.xml'
                                     for o in types.iter(CT + 'Override')):
        etree.SubElement(types, CT + 'Override',
                         {'PartName': '/word/comments.xml', 'ContentType': COMMENTS_CONTENT})
        replace['[Content_Types].xml'] = _bytes(types)

    out = []
    for info, data in members:
        out.append((info, replace.pop(info.filename, data)))
    for name, data in replace.items():
        info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        out.append((info, data))
    return _write(dst, out)


def add_bookmarks(src, dst, anchors):
    """anchors: {row_position: item_id}. Adds a hidden cmb_<item id> bookmark
    around the row's number."""
    members = _read(src)
    index = {info.filename: i for i, (info, _) in enumerate(members)}
    document = _xml(members[index['word/document.xml']][1])
    rows = _minutes_rows(document)
    used = [int(b.get(W + 'id')) for b in document.iter(W + 'bookmarkStart')
            if (b.get(W + 'id') or '').isdigit()]
    next_id = max(used, default=0) + 1
    for position, item_id in anchors.items():
        para = _first_paragraph(rows[position - 1].findall(W + 'tc')[0])
        bid = str(next_id)
        next_id += 1
        _insert_start(para, etree.Element(W + 'bookmarkStart', {W + 'id': bid, W + 'name': 'cmb_%s' % item_id}))
        etree.SubElement(para, W + 'bookmarkEnd', {W + 'id': bid})
    out = [(info, _bytes(document) if info.filename == 'word/document.xml' else data)
           for info, data in members]
    return _write(dst, out)
