"""Synthetic meetings and labelled edit scenarios for reconciliation.

One invented committee meeting, written as plain Python data, and a set of
edits a volunteer might make to its draft in Word. Each scenario lists the
findings reconciliation must report (or, for harmless edits, must not).

Used by the tests, by tools/eval_reconcile.py and by the browser demo, so
everything here is standard library only (the demo runs it under Pyodide).
All names, places and figures are invented.

The Word files are written directly as OOXML so that each feature the
reconciler must cope with can be produced on purpose: merged heading rows,
words split across runs, nested tables, real PNG images, hidden bookmarks,
and comments with replies and a Done flag.
"""
from copy import deepcopy
from dataclasses import dataclass, field
import json
import struct
import zipfile
import zlib
from xml.sax.saxutils import escape, quoteattr

W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NAMESPACES = {
    'w': W_NS,
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'wp': 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'pic': 'http://schemas.openxmlformats.org/drawingml/2006/picture',
    'w14': 'http://schemas.microsoft.com/office/word/2010/wordml',
    'w15': 'http://schemas.microsoft.com/office/word/2012/wordml',
}
FIXED_DATE = (1980, 1, 1, 0, 0, 0)
COMMENT_DATE = '2026-10-01T00:00:00Z'

ATTENDANCE = [
    ('Present', [('Mdm', 'Alice Lim'), ('Mr', 'Benjamin Tan'), ('Ms', 'Chloe Ng')]),
    ('Absent with Apologies', [('Mr', 'David Ong')]),
    ('In Attendance', [('Mr', 'Daniel Koh')]),
]


@dataclass
class CommentSpec:
    text: str
    author: str = 'Drafter'
    done: bool = False
    replies: tuple = ()


@dataclass
class Row:
    number: str
    paragraphs: list
    action: str = ''
    image: tuple = None          # RGB colour of a tiny PNG embedded in the row
    nested: list = None          # rows of a table nested in the content cell
    bookmark: str = None         # item id, written as hidden bookmark cmb_<id>
    split_runs: bool = False     # split every word across two runs
    heading: bool = False        # one merged cell spanning the row, no number
    comments: list = field(default_factory=list)


def base_rows():
    """The interim draft of the synthetic meeting, with item anchors."""
    rows = [
        Row('1', ['Confirmation of Minutes. The minutes of the meeting held on 8 August 2026 '
                  'were confirmed, proposed by Mr Benjamin Tan and seconded by Ms Chloe Ng.']),
        Row('2', ['Matters Arising. HDB confirmed that the lift upgrading at Block 123 Example '
                  'Avenue is 65% complete and on track to finish by 31 December 2026.'],
            action='HDB', comments=[CommentSpec('Confirm the completion date with the HDB officer.')]),
        Row('3', ['Agency Reports. Agencies presented their monthly updates.']),
        Row('3.1', ['Police. The Neighbourhood Police Centre reported 12 scam cases in the '
                    'constituency, up from 7 last month. Residents raised concerns about scam '
                    'calls targeting elderly residents. NPC will hold two scam awareness talks '
                    'at the community club.'], action='NPC'),
        Row('3.2', ['Housing. Mr Daniel Koh from HDB shared that repainting of the void deck at '
                    'Block 210 will start in November. A resident raised a safety concern that '
                    'the walkway lights near Block 210 do not work at night. HDB will repair the '
                    'walkway lights within two weeks.'], action='HDB'),
        Row('3.3', ['Housing. HDB reported that lift replacement at Block 305 is 40% complete. '
                    'The committee agreed to ask HDB for temporary ramps during the works.'],
            action='HDB'),
        Row('3.4', ['Transport. LTA updated that the covered linkway to the MRT station is 80% '
                    'complete. Please refer to the LTA slide deck for more information.'],
            action='LTA'),
        Row('3.5', ['Environment. NEA reported that dengue cases fell by 30% from the previous '
                    'month.'], action='NEA'),
        Row('4', ['Finance. The Treasurer presented the financial statement for September 2026. '
                  'The committee approved expenditure of $2,400 for the year-end carnival.'],
            image=(30, 120, 200)),
        Row('5', ['National Policy Discussion. Members discussed national outreach to older '
                  'residents. Several members noted that older residents prefer face-to-face '
                  'outreach.']),
        Row('6', ['Any Other Matters. There being no other matters, the meeting ended at '
                  '9.45 pm.']),
    ]
    for n, row in enumerate(rows, 1):
        row.bookmark = 'I-%04d' % n
    return rows


def ledger_for(rows, statuses=None):
    """A cmb.items/1 ledger for the rows. statuses maps number -> state;
    anything not listed is `unverified` (nothing is confirmed by default)."""
    statuses = statuses or {}
    items = []
    for order, row in enumerate([r for r in rows if not r.heading], 1):
        status = statuses.get(row.number, 'unverified')
        evidence = []
        if status == 'confirmed':
            evidence = [{'source': 'SRC-02', 'location': 'slide %d' % order, 'status': 'confirmed',
                         'confirmed_by': 'Secretary', 'confirmed_at': COMMENT_DATE}]
        items.append({'id': row.bookmark or 'I-%04d' % order, 'section': row.number.split('.')[0],
                      'order': order, 'number': row.number, 'text': ' '.join(row.paragraphs),
                      'action_owner': row.action, 'evidence': evidence, 'status': status})
    return {'schema': 'cmb.items/1', 'items': items}


# --- edits -------------------------------------------------------------------------

def find(rows, number):
    for row in rows:
        if row.number == number:
            return row
    raise KeyError(number)


def replace_text(rows, number, old, new):
    row = find(rows, number)
    joined = '\n'.join(row.paragraphs)
    if old not in joined:
        raise ValueError('%r not in row %s' % (old, number))
    row.paragraphs = joined.replace(old, new).split('\n')
    return rows


def renumber(rows):
    """Renumber top-level items 1..n and their children, as Word users do after a move."""
    mapping, top = {}, 0
    for row in rows:
        if row.heading:
            continue
        parts = row.number.split('.')
        if len(parts) == 1:
            top += 1
            mapping[parts[0]] = str(top)
        row.number = '.'.join([mapping.get(parts[0], parts[0])] + parts[1:])
    return rows


# --- scenarios -------------------------------------------------------------------

@dataclass
class Scenario:
    name: str
    title: str
    original: list
    edited: list
    expect: list            # [(category, kind)] that must be reported
    harmless: bool = False  # True: no blocking or review findings allowed
    statuses: dict = None   # ledger states by row number
    note: str = ''
    anchors: bool = True    # False: strip the cmb_ bookmarks, as a copy-paste in Word can


def _edit(fn):
    rows = base_rows()
    fn(rows)
    return rows


def _delete_safety_sentence(rows):
    replace_text(rows, '3.2', 'A resident raised a safety concern that the walkway lights near '
                              'Block 210 do not work at night. ', '')


def _delete_decision(rows):
    replace_text(rows, '3.3', ' The committee agreed to ask HDB for temporary ramps during the works.', '')


def _move_section(rows):
    five = find(rows, '5')
    rows.remove(five)
    rows.insert(rows.index(find(rows, '4')), five)
    renumber(rows)


def _swap_hdb_rows(rows):
    a, b = find(rows, '3.2'), find(rows, '3.3')
    i, j = rows.index(a), rows.index(b)
    rows[i], rows[j] = b, a
    a.number, b.number = '3.3', '3.2'


def _delete_first_hdb_row(rows):
    rows.remove(find(rows, '3.2'))
    find(rows, '3.3').number = '3.2'
    for n in ('3.4', '3.5'):
        r = find(rows, n)
        r.number = '3.%d' % (int(n.split('.')[1]) - 1)


def _complex_layout(rows):
    rows.insert(rows.index(find(rows, '3')), Row('', ['AGENCY REPORTS'], heading=True))
    find(rows, '3.1').split_runs = True
    find(rows, '4').nested = [['Item', 'Amount'], ['Carnival', '$2,400'], ['Welfare visits', '$600']]


def _complex_base():
    rows = base_rows()
    _complex_layout(rows)
    return rows


def _complex_harmless(rows):
    _complex_layout(rows)
    find(rows, '3.1').split_runs = False  # Word re-ran the formatting; the text is the same


def _complex_nested_change(rows):
    _complex_layout(rows)
    find(rows, '4').nested[1][1] = '$4,200'


def _delete_comment(rows):
    find(rows, '2').comments = []


def _answer_comment(rows):
    find(rows, '2').comments = [CommentSpec('Confirm the completion date with the HDB officer.',
                                            done=True, replies=('HDB officer confirmed 31 December '
                                                                '2026 by email.',))]


def _mark_done_without_answer(rows):
    find(rows, '2').comments = [CommentSpec('Confirm the completion date with the HDB officer.', done=True)]


def _replace_image(rows):
    find(rows, '4').image = (200, 60, 60)


def _rewrite_police_row(rows):
    find(rows, '3.1').paragraphs = ['Police. Officers outlined community crime trends and '
                                    'prevention efforts, and invited questions from members.']


TWIN_A = 'Housing. HDB reported that lift replacement at Block 305 is 40% complete.'
TWIN_B = 'Housing. HDB reported that lift replacement at Block 307 is 60% complete.'


def _twins_base():
    rows = base_rows()
    find(rows, '3.3').paragraphs = [TWIN_A]
    rows.insert(rows.index(find(rows, '3.4')), Row('3.4', [TWIN_B], action='HDB', bookmark='I-0012'))
    for n, old in (('3.5', '3.4'), ('3.6', '3.5')):
        later = [r for r in rows if r.number == old][-1]
        later.number = n
    return rows


def _twins_edited():
    # One twin is deleted and the other's figure changes: which went where?
    rows = _twins_base()
    rows.remove(find(rows, '3.3'))
    find(rows, '3.4').paragraphs = [TWIN_B.replace('60%', '70%')]
    find(rows, '3.4').number = '3.3'
    find(rows, '3.5').number = '3.4'
    find(rows, '3.6').number = '3.5'
    return rows


def _split_row(rows):
    two = find(rows, '3.2')
    two.paragraphs = ['Housing. Mr Daniel Koh from HDB shared that repainting of the void deck at '
                      'Block 210 will start in November.']
    rows.insert(rows.index(two) + 1, Row('3.3', [
        'A resident raised a safety concern that the walkway lights near Block 210 do not work '
        'at night. HDB will repair the walkway lights within two weeks.'], action='HDB'))
    for n, old in (('3.4', '3.3'), ('3.5', '3.4'), ('3.6', '3.5')):
        later = [r for r in rows if r.number == old][-1]
        later.number = n


SCENARIOS = [
    Scenario('safety_concern_deleted', 'A safety concern disappears while the rest of the row stays',
             base_rows(), _edit(_delete_safety_sentence), [('blocking', 'sentence_deleted')]),
    Scenario('percentage_changed', 'A percentage changes from 65% to 56%',
             base_rows(), _edit(lambda r: replace_text(r, '2', '65%', '56%')),
             [('blocking', 'fact_changed')]),
    Scenario('owner_changed', 'An action owner changes from HDB to LTA',
             base_rows(), _edit(lambda r: setattr(find(r, '3.2'), 'action', 'LTA')),
             [('blocking', 'owner_changed')]),
    Scenario('section_moved', 'A section moves without its content changing',
             base_rows(), _edit(_move_section), [('informational', 'section_moved')], harmless=True),
    Scenario('spelling_error', 'A spelling error is introduced',
             base_rows(), _edit(lambda r: replace_text(r, '3.1', 'Residents raised', 'Residnets raised')),
             [('informational', 'spelling_change')], harmless=True),
    Scenario('paraphrase', 'A paragraph is reworded without changing its meaning',
             base_rows(), _edit(lambda r: replace_text(
                 r, '3.5', 'NEA reported that dengue cases fell by 30% from the previous month.',
                 'According to NEA, dengue cases fell by 30% compared with the previous month.')),
             [('informational', 'wording_changed')], harmless=True),
    Scenario('decision_deleted', 'A decision is deleted while the agency update remains',
             base_rows(), _edit(_delete_decision), [('blocking', 'sentence_deleted')]),
    Scenario('source_removed', 'A source citation is removed',
             base_rows(), _edit(lambda r: replace_text(
                 r, '3.4', ' Please refer to the LTA slide deck for more information.', '')),
             [('review_required', 'source_removed')]),
    Scenario('unverified_unchanged', 'An unverified statement is unchanged in both versions',
             base_rows(), base_rows(), [('review_required', 'unchanged_unverified')],
             statuses={n: 'confirmed' for n in ('1', '2', '3', '3.2', '3.3', '3.4', '3.5', '4', '5', '6')},
             note='Only row 3.1 is still unverified in the ledger; nothing was edited.'),
    Scenario('same_agency_rows_swapped', 'Two HDB rows on different issues swap places',
             base_rows(), _edit(_swap_hdb_rows), [('informational', 'item_moved')], harmless=True),
    Scenario('same_agency_row_deleted', 'One of two HDB rows is deleted; the other remains',
             base_rows(), _edit(_delete_first_hdb_row), [('blocking', 'item_deleted')]),
    Scenario('complex_layout_harmless', 'Merged cells, split runs, a nested table and an image, no real change',
             _complex_base(), _edit(_complex_harmless), [], harmless=True),
    Scenario('nested_table_figure_changed', 'A figure changes inside a table nested in a row',
             _complex_base(), _edit(_complex_nested_change), [('blocking', 'fact_changed')]),
    Scenario('annotation_deleted', 'A review question is deleted without being answered',
             base_rows(), _edit(_delete_comment), [('blocking', 'annotation_deleted')]),
    Scenario('annotation_answered', 'A review question is answered in Word and marked Done',
             base_rows(), _edit(_answer_comment), [('review_required', 'annotation_answered')]),
    Scenario('annotation_done_without_answer', 'A review question is marked Done with no answer',
             base_rows(), _edit(_mark_done_without_answer),
             [('review_required', 'annotation_done_without_answer')]),
    Scenario('image_replaced', 'The finance table image is replaced',
             base_rows(), _edit(_replace_image), [('review_required', 'image_replaced')]),
    Scenario('row_rewritten', 'A row is rewritten and its concern and commitment vanish',
             base_rows(), _edit(_rewrite_police_row), [('blocking', 'sentence_deleted')],
             note='The anchor says it is the same item, so the lost sentences are deletions.'),
    Scenario('near_duplicate_rows_ambiguous', 'Two near-identical rows: one deleted, one changed, no anchors',
             _twins_base(), _twins_edited(), [('review_required', 'uncertain_match'),
                                              ('blocking', 'item_deleted')], anchors=False),
    Scenario('row_split', 'A row is split into two rows without losing anything',
             base_rows(), _edit(_split_row), [('informational', 'sentence_moved')], harmless=True),
]


def by_name(name):
    for s in SCENARIOS:
        if s.name == name:
            return s
    raise KeyError(name)


# --- writing the Word file -----------------------------------------------------------

def png(rgb):
    """A valid 2x2 PNG of one colour."""
    raw = b''.join(b'\x00' + bytes(rgb) * 2 for _ in range(2))
    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data +
                struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 2, 2, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


class _Writer:
    def __init__(self):
        self.media = []         # (rid, name, bytes)
        self.comments = []      # (id, author, text, para_id, done, parent_para_id)
        self.next_id = 0
        self.next_para = 0x100

    def _para_id(self):
        self.next_para += 1
        return '%08X' % self.next_para

    def runs(self, text, split=False):
        if not text:
            return ''
        if not split:
            return '<w:r><w:t xml:space="preserve">%s</w:t></w:r>' % escape(text)
        out = []
        for word in text.split(' '):
            half = max(1, len(word) // 2)
            out.append('<w:r><w:rPr><w:b/></w:rPr><w:t>%s</w:t></w:r>' % escape(word[:half]))
            out.append('<w:r><w:t xml:space="preserve">%s </w:t></w:r>' % escape(word[half:]))
        out[-1] = out[-1].replace(' </w:t>', '</w:t>')
        return ''.join(out)

    def drawing(self, rgb):
        rid = 'rIdImg%d' % (len(self.media) + 1)
        name = 'image%d.png' % (len(self.media) + 1)
        self.media.append((rid, name, png(rgb)))
        return ('<w:r><w:drawing><wp:inline><wp:extent cx="914400" cy="914400"/>'
                '<wp:docPr id="%d" name="Picture %d"/><a:graphic><a:graphicData '
                'uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>'
                '<pic:nvPicPr><pic:cNvPr id="0" name="%s"/><pic:cNvPicPr/></pic:nvPicPr>'
                '<pic:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch>'
                '</pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="914400" '
                'cy="914400"/></a:xfrm><a:prstGeom prst="rect"/></pic:spPr></pic:pic>'
                '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>'
                % (len(self.media), len(self.media), name, rid))

    def comment_marks(self, specs):
        """Return (starts, ends) XML anchoring each comment and its replies."""
        starts, ends = '', ''
        for spec in specs:
            parent_para = None
            for k, text in enumerate((spec.text,) + tuple(spec.replies)):
                cid = self.next_id
                self.next_id += 1
                para = self._para_id()
                author = spec.author if k == 0 else 'Secretary'
                self.comments.append((cid, author, text, para, spec.done if k == 0 else False,
                                      parent_para))
                if k == 0:
                    parent_para = para
                starts += '<w:commentRangeStart w:id="%d"/>' % cid
                ends += ('<w:commentRangeEnd w:id="%d"/><w:r><w:commentReference w:id="%d"/></w:r>'
                         % (cid, cid))
        return starts, ends

    def cell(self, inner, span=None):
        props = '<w:tcPr><w:gridSpan w:val="%d"/></w:tcPr>' % span if span else ''
        return '<w:tc>%s%s</w:tc>' % (props, inner)

    def row_xml(self, row):
        if row.heading:
            return '<w:tr>%s</w:tr>' % self.cell('<w:p>%s</w:p>' % self.runs(row.paragraphs[0]), span=3)
        mark = ''
        if row.bookmark:
            bid = self.next_id
            self.next_id += 1
            mark = ('<w:bookmarkStart w:id="%d" w:name="cmb_%s"/>' % (bid, row.bookmark),
                    '<w:bookmarkEnd w:id="%d"/>' % bid)
        number = '<w:p>%s%s%s</w:p>' % (mark[0] if mark else '', self.runs(row.number),
                                        mark[1] if mark else '')
        starts, ends = self.comment_marks(row.comments)
        paras = []
        for k, text in enumerate(row.paragraphs):
            inner = self.runs(text, row.split_runs)
            if k == 0:
                inner = starts + inner + ends
            paras.append('<w:p>%s</w:p>' % inner)
        if row.image:
            paras.append('<w:p>%s</w:p>' % self.drawing(row.image))
        content = ''.join(paras)
        if row.nested:
            nested_rows = ''.join('<w:tr>%s</w:tr>' % ''.join(
                self.cell('<w:p>%s</w:p>' % self.runs(c)) for c in r) for r in row.nested)
            content += '<w:tbl>%s</w:tbl><w:p/>' % nested_rows
        action = '<w:p>%s</w:p>' % self.runs(row.action)
        return '<w:tr>%s%s%s</w:tr>' % (self.cell(number), self.cell(content), self.cell(action))

    def attendance_xml(self, attendance):
        rows = []
        for category, people in attendance:
            rows.append('<w:tr>%s</w:tr>' % self.cell('<w:p>%s</w:p>' % self.runs(category)))
            for n, (title, name) in enumerate(people, 1):
                rows.append('<w:tr>%s</w:tr>' % ''.join(
                    self.cell('<w:p>%s</w:p>' % self.runs(v)) for v in (str(n), title, '', name)))
        return '<w:tbl>%s</w:tbl>' % ''.join(rows)


def build_minutes(path, rows, attendance=None, heading='Minutes of the Example Gardens CCC Meeting'):
    """Write rows (and attendance) as a minutes DOCX. Deterministic."""
    w = _Writer()
    body = ('<w:p>%s</w:p>' % w.runs(heading) + w.attendance_xml(attendance or ATTENDANCE) +
            '<w:p/>' + '<w:tbl>%s</w:tbl>' % ''.join(w.row_xml(r) for r in rows) + '<w:sectPr/>')
    ns = ' '.join('xmlns:%s="%s"' % (k, v) for k, v in NAMESPACES.items())
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<w:document %s><w:body>%s</w:body></w:document>' % (ns, body))
    rels = ['<Relationship Id="%s" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/image" Target="media/%s"/>' % (rid, name) for rid, name, _ in w.media]
    overrides = ['<Override PartName="/word/document.xml" ContentType="application/vnd.'
                 'openxmlformats-officedocument.wordprocessingml.document.main+xml"/>']
    members = []
    if w.comments:
        rels.append('<Relationship Id="rIdComments" Type="http://schemas.openxmlformats.org/'
                    'officeDocument/2006/relationships/comments" Target="comments.xml"/>')
        rels.append('<Relationship Id="rIdCommentsEx" Type="http://schemas.microsoft.com/office/'
                    '2011/relationships/commentsExtended" Target="commentsExtended.xml"/>')
        overrides.append('<Override PartName="/word/comments.xml" ContentType="application/vnd.'
                         'openxmlformats-officedocument.wordprocessingml.comments+xml"/>')
        overrides.append('<Override PartName="/word/commentsExtended.xml" ContentType="application/'
                         'vnd.openxmlformats-officedocument.wordprocessingml.commentsExtended+xml"/>')
        comments = ''.join(
            '<w:comment w:id="%d" w:author=%s w:date="%s" w:initials="%s"><w:p w14:paraId="%s">'
            '<w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p></w:comment>'
            % (cid, quoteattr(author), COMMENT_DATE, author[:1], para, escape(text))
            for cid, author, text, para, _done, _parent in w.comments)
        members.append(('word/comments.xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                        '<w:comments xmlns:w="%s" xmlns:w14="%s">%s</w:comments>'
                        % (W_NS, NAMESPACES['w14'], comments)))
        extended = ''.join(
            '<w15:commentEx w15:paraId="%s"%s w15:done="%d"/>'
            % (para, ' w15:paraIdParent="%s"' % parent if parent else '', 1 if done else 0)
            for _cid, _author, _text, para, done, parent in w.comments)
        members.append(('word/commentsExtended.xml', '<?xml version="1.0" encoding="UTF-8" '
                        'standalone="yes"?>\n<w15:commentsEx xmlns:w15="%s">%s</w15:commentsEx>'
                        % (NAMESPACES['w15'], extended)))
    content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
                     'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                     '<Default Extension="png" ContentType="image/png"/>%s</Types>' % ''.join(overrides))
    root_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships '
                 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship '
                 'Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                 'officeDocument" Target="word/document.xml"/></Relationships>')
    doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships '
                'xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s'
                '</Relationships>' % ''.join(rels))
    members = [('[Content_Types].xml', content_types), ('_rels/.rels', root_rels),
               ('word/document.xml', document), ('word/_rels/document.xml.rels', doc_rels)] + members
    members += [('word/media/%s' % name, data) for _rid, name, data in w.media]
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in members:
            info = zipfile.ZipInfo(name, date_time=FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return path


def write_scenario(scenario, directory, anchors=None):
    """Write original.docx, edited.docx and minutes-items.json for a scenario.
    anchors=False strips the cmb_ bookmarks from both files."""
    from pathlib import Path
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    keep = scenario.anchors if anchors is None else anchors
    original_rows, edited_rows = deepcopy(scenario.original), deepcopy(scenario.edited)
    if not keep:
        for row in original_rows + edited_rows:
            row.bookmark = None
    original = build_minutes(directory / 'original.docx', original_rows)
    edited = build_minutes(directory / 'edited.docx', edited_rows)
    ledger = directory / 'minutes-items.json'
    ledger.write_text(json.dumps(ledger_for(scenario.original, scenario.statuses), indent=2),
                      encoding='utf-8')
    return original, edited, ledger
