"""Read a minutes DOCX into what reconciliation compares.

Unlike docx_layout (which the release gates use, and which rejects any layout
it cannot verify), this reader is tolerant: it keeps reading past merged
heading rows, continuation rows, nested tables and tracked changes, and
records structural problems in `Doc.errors` for reconciliation to report as
blocking findings. Only a file that is not a readable Word package raises.

Each row keeps its paragraphs separately (sentences are compared within a
row), its images as SHA-256 digests, its hidden `cmb_<item id>` bookmarks and
the ids of comments anchored in it. Comments come with their replies and the
Done flag Word keeps in commentsExtended.xml.
"""
from dataclasses import dataclass, field
import hashlib
import posixpath
import zipfile

from lxml import etree

from docx_layout import CATEGORIES, NUMBER, W
import input_guard

R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
V = '{urn:schemas-microsoft-com:vml}'
W14 = '{http://schemas.microsoft.com/office/word/2010/wordml}'
W15 = '{http://schemas.microsoft.com/office/word/2012/wordml}'
PKG_REL = '{http://schemas.openxmlformats.org/package/2006/relationships}'
PARSER = etree.XMLParser(resolve_entities=False, no_network=True)
HEADER_WORDS = {'item', 'no.', 'no', 'number'}
ANCHOR_PREFIX = 'cmb_'


class DocxReadError(ValueError):
    """The file is not a readable Word package."""


@dataclass
class Row:
    position: int                 # 1-based row index in the minutes table
    kind: str                     # 'item' or 'heading'
    number: str
    paragraphs: list
    action: str = ''
    images: list = field(default_factory=list)
    bookmarks: list = field(default_factory=list)
    comment_ids: list = field(default_factory=list)

    @property
    def text(self):
        return ' '.join(p for p in self.paragraphs if p)

    @property
    def item_id(self):
        for name in self.bookmarks:
            if name and name.startswith(ANCHOR_PREFIX):
                return name[len(ANCHOR_PREFIX):]
        return None


@dataclass
class Comment:
    id: str
    author: str
    text: str
    row_position: int = None
    done: bool = False
    replies: list = field(default_factory=list)


@dataclass
class Doc:
    rows: list
    comments: dict
    attendance: list
    errors: list
    tracked_changes: bool = False

    def items(self):
        return [r for r in self.rows if r.kind == 'item']

    def row(self, number):
        for r in self.rows:
            if r.kind == 'item' and r.number == number:
                return r
        raise KeyError(number)


def _own_text(para):
    """Text of a paragraph, excluding paragraphs nested inside it (text boxes)."""
    return ''.join(t.text or '' for t in para.iter(W + 't')
                   if next(t.iterancestors(W + 'p'), None) is para)


def _cell_paragraphs(cell):
    out = []
    for child in cell:
        if child.tag == W + 'p':
            text = ' '.join(_own_text(child).split())
            if text:
                out.append(text)
        elif child.tag == W + 'tbl':
            for tr in child.iter(W + 'tr'):
                cells = [' '.join(' '.join(_cell_paragraphs(tc)).split()) for tc in tr.findall(W + 'tc')]
                line = ' | '.join(cells).strip(' |')
                if line:
                    out.append(line)
        elif child.tag == W + 'sdt':
            content = child.find(W + 'sdtContent')
            if content is not None:
                out.extend(_cell_paragraphs(content))
    return out


def _span(tc):
    grid = tc.find(W + 'tcPr/' + W + 'gridSpan')
    try:
        return int(grid.get(W + 'val')) if grid is not None else 1
    except (TypeError, ValueError):
        return 1


def _continues_merge(tc):
    vmerge = tc.find(W + 'tcPr/' + W + 'vMerge')
    return vmerge is not None and vmerge.get(W + 'val') != 'restart'


def _relationships(archive, names):
    if 'word/_rels/document.xml.rels' not in names:
        return {}
    root = etree.fromstring(archive.read('word/_rels/document.xml.rels'), parser=PARSER)
    return {rel.get('Id'): rel.get('Target') for rel in root.iter(PKG_REL + 'Relationship')}


def _image_digests(tr, rels, archive, names):
    digests = []
    for element in tr.iter(A + 'blip', V + 'imagedata'):
        rid = element.get(R + 'embed') or element.get(R + 'link') or element.get(R + 'id')
        target = rels.get(rid)
        member = posixpath.normpath(posixpath.join('word', target)) if target else None
        if member in names:
            digests.append(hashlib.sha256(archive.read(member)).hexdigest())
        else:
            digests.append('missing:%s' % rid)
    for drawing in tr.iter(W + 'drawing'):
        if drawing.find('.//' + A + 'blip') is None:
            digests.append(hashlib.sha256(etree.tostring(drawing)).hexdigest())
    return digests


def _attendance(table):
    people, category = [], None
    for tr in table.findall(W + 'tr'):
        cells = [' '.join(_cell_paragraphs(tc)) for tc in tr.findall(W + 'tc')]
        if len(cells) < 4:
            text = ' '.join(cells).casefold()
            for label in CATEGORIES:
                if label.casefold() in text:
                    category = label
            continue
        if category and cells[3].strip():
            people.append((category, cells[1].strip(), cells[3].strip()))
    return people


def _rows(table, rels, archive, names, errors):
    rows, seen = [], set()
    for position, tr in enumerate(table.findall(W + 'tr'), 1):
        cells = tr.findall(W + 'tc')
        if not cells:
            continue
        bookmarks = [b.get(W + 'name') for b in tr.iter(W + 'bookmarkStart')]
        comment_ids = []
        for el in tr.iter(W + 'commentRangeStart', W + 'commentReference'):
            cid = el.get(W + 'id')
            if cid not in comment_ids:
                comment_ids.append(cid)
        images = _image_digests(tr, rels, archive, names)
        if len(cells) == 1:
            paras = _cell_paragraphs(cells[0])
            if paras or images:
                rows.append(Row(position, 'heading', '', paras, '', images, bookmarks, comment_ids))
            continue
        number = ' '.join(_cell_paragraphs(cells[0])).strip()
        middle = cells[1:-1] if len(cells) >= 3 else cells[1:]
        paras = [p for tc in middle for p in _cell_paragraphs(tc)]
        action = ' '.join(_cell_paragraphs(cells[-1])).strip() if len(cells) >= 3 else ''
        if not (number or paras or action or images):
            continue
        if position == 1 and number.casefold() in HEADER_WORDS:
            continue
        if not number and _continues_merge(cells[0]) and rows and rows[-1].kind == 'item':
            last = rows[-1]
            last.paragraphs.extend(paras)
            last.images.extend(images)
            last.bookmarks.extend(bookmarks)
            last.comment_ids.extend(c for c in comment_ids if c not in last.comment_ids)
            continue
        if not NUMBER.fullmatch(number):
            errors.append('minutes row %d has content but no valid number (%r)' % (position, number))
        elif number in seen:
            errors.append('duplicate minutes row number %s' % number)
        seen.add(number)
        rows.append(Row(position, 'item', number, paras, action, images, bookmarks, comment_ids))
    if not any(r.kind == 'item' for r in rows):
        errors.append('the minutes table has no numbered items')
    return rows


def _comments(archive, names, rows):
    if 'word/comments.xml' not in names:
        return {}
    root = etree.fromstring(archive.read('word/comments.xml'), parser=PARSER)
    extended = {}
    if 'word/commentsExtended.xml' in names:
        ext = etree.fromstring(archive.read('word/commentsExtended.xml'), parser=PARSER)
        for item in ext.iter(W15 + 'commentEx'):
            extended[item.get(W15 + 'paraId')] = (item.get(W15 + 'done') in ('1', 'true'),
                                                  item.get(W15 + 'paraIdParent'))
    where = {}
    for row in rows:
        for cid in row.comment_ids:
            where.setdefault(cid, row.position)
    raw, owner_of_para = {}, {}
    for c in root.findall(W + 'comment'):
        cid = c.get(W + 'id')
        paras = c.findall(W + 'p')
        para_ids = [p.get(W14 + 'paraId') for p in paras if p.get(W14 + 'paraId')]
        for pid in para_ids:
            owner_of_para[pid] = cid
        done, parent = extended.get(para_ids[-1], (False, None)) if para_ids else (False, None)
        raw[cid] = {'author': c.get(W + 'author', ''), 'done': done, 'parent': parent,
                    'text': ' '.join(' '.join(_own_text(p).split()) for p in paras).strip()}
    comments = {}
    for cid, info in raw.items():
        if info['parent'] and owner_of_para.get(info['parent']) in raw:
            continue
        comments[cid] = Comment(cid, info['author'], info['text'], where.get(cid), info['done'])
    for cid, info in raw.items():
        parent = owner_of_para.get(info['parent']) if info['parent'] else None
        if parent in comments:
            comments[parent].replies.append(info['text'])
    return comments


def read_doc(path):
    try:
        with input_guard.open_docx(path) as archive:
            names = set(archive.namelist())
            root = etree.fromstring(archive.read('word/document.xml'), parser=PARSER)
            rels = _relationships(archive, names)
            errors = []
            body = root.find(W + 'body')
            if body is None:
                return Doc([], {}, [], ['the document has no body'])
            tables = body.findall(W + 'tbl')
            if len(tables) < 2:
                return Doc([], {}, [], ['expected an attendance table and a separate minutes table'])
            rows = _rows(tables[-1], rels, archive, names, errors)
            comments = _comments(archive, names, rows)
            tracked = (root.find('.//' + W + 'ins') is not None or
                       root.find('.//' + W + 'del') is not None)
            return Doc(rows, comments, _attendance(tables[0]), errors, tracked)
    except (OSError, KeyError, zipfile.BadZipFile, etree.XMLSyntaxError) as exc:
        raise DocxReadError('not a readable Word file: %s' % exc) from exc
