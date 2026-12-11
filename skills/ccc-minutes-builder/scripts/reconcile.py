"""Edit reconciliation: what changed between the drafted minutes and the copy a
person edited in Word, sorted by what needs attention.

Everything here is deterministic. The same two files always give the same
findings, with the same IDs. A meaning check by the volunteer's own AI
assistant can be fed back in, but it can only add a finding; it never clears
or lowers one this module found.

How rows are paired, in order, so that nothing is guessed:
  1. hidden item anchors (bookmarks cmb_I-0001), when unique on both sides;
  2. identical text;
  3. similar content words, accepted only when each row is the other's best
     match and clears the runner-up by a margin. Names, agencies, figures and
     source pointers are left out of this comparison, so two HDB rows about
     different issues do not look alike just because both say HDB;
  4. whatever is still close but ambiguous is reported as an uncertain match
     for a person to settle. Whatever is left is deleted or added.

Within a paired row, sentences are paired the same way and their facts are
compared (see facts.py). A sentence that vanished from one row but appears in
another is reported as moved, not deleted.

Unchanged is not verified: an unchanged row keeps the status it has in the
evidence ledger, and anything not confirmed there is listed as still
unverified.
"""
from bisect import bisect_left
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, dataclass, field
import difflib
import hashlib
import json
from pathlib import Path
import re

import docx_model
import facts as F
from lint_minutes import unresolved_markers
import minutes_model as mm

SCHEMA = 'cmb.reconcile/1'
SCHEMA_REQUESTS = 'cmb.semantic-requests/1'
SCHEMA_JUDGEMENTS = 'cmb.semantic/1'
AUTHOR = 'Minutes reconciliation'
CATEGORIES = ('blocking', 'review_required', 'informational')
CATEGORY_LABELS = {'blocking': 'Blocking', 'review_required': 'Review required',
                   'informational': 'Informational'}

ACCEPT, MARGIN, UNCERTAIN = 0.5, 0.15, 0.2     # row pairing
SENTENCE_ACCEPT, MOVE_ACCEPT = 0.5, 0.8        # sentence pairing, moves between rows
SERIOUS_ROLES = ('safety', 'concern', 'decision', 'commitment')
FACTUAL = {'fact_changed', 'owner_changed', 'name_changed', 'attendance_changed', 'marker_resolved',
           'annotation_answered'}

WHY = {
    'sentence_deleted': 'The minutes are the record of what was raised, answered, decided and promised. '
                        'Removing this changes that record.',
    'item_deleted': 'A whole item is gone from the record.',
    'item_merged': 'Every sentence of this row still appears in another row.',
    'item_added': 'New content needs a source like any other content. Editing in Word does not verify it.',
    'item_split': 'Every sentence of this new row was moved here from another row.',
    'sentence_added': 'New content needs a source like any other content. Editing in Word does not verify it.',
    'sentence_moved': 'The sentence is unchanged; only its row changed.',
    'fact_changed': 'A figure, date, amount or agency is a checkable fact. The new value must match a source.',
    'owner_changed': 'The action owner is who the committee will chase for follow-up.',
    'name_changed': 'Names and titles are how the record says who said what.',
    'attendance_changed': 'The attendance list is a factual record of who was there.',
    'source_removed': 'Readers lose the pointer to where the detail is.',
    'marker_resolved': 'A placeholder was filled in. What replaced it needs a source.',
    'role_changed': 'The sentence no longer reads as the same kind of record (for example, a decision '
                    'now reads as a discussion).',
    'meaning_changed': 'The revised sentence may not say the same thing as the original.',
    'wording_changed': 'Same facts, different words.',
    'spelling_change': 'One word changed by a letter or two.',
    'formatting_change': 'Only punctuation, spacing or capitals changed.',
    'section_moved': 'The section moved with its content unchanged.',
    'item_moved': 'The row moved with its content unchanged.',
    'uncertain_match': 'The checker cannot tell which original row became which edited row, so it will '
                       'not guess.',
    'image_replaced': 'A picture in this row is a different picture now.',
    'image_removed': 'A picture (often a table or chart from a slide) is gone from the record.',
    'image_added': 'A new picture needs a source like any other content.',
    'annotation_deleted': 'An unanswered question was deleted. Deleting a question does not answer it.',
    'annotation_answered': 'An answer typed into a Word reply is a proposed resolution until it is '
                           'recorded with its source.',
    'annotation_done_without_answer': 'Marking a question Done does not answer it.',
    'structure_error': 'The minutes table cannot be read reliably, so the rest of this report cannot be '
                       'trusted until it is fixed.',
    'numbering_gap': 'A skipped number usually means a row was deleted or numbered by hand.',
    'numbering_out_of_order': 'Out-of-order numbers confuse references to items.',
}
QUESTION = {
    'sentence_deleted': 'Should this be removed from the record? If yes, who agreed, and why?',
    'item_deleted': 'Was this item withdrawn, or merged elsewhere? Who agreed to remove it?',
    'item_added': 'What is the source for this content (deck, slide, email, notes)?',
    'sentence_added': 'What is the source for this sentence (deck, slide, email, notes)?',
    'fact_changed': 'Which source supports the new value?',
    'owner_changed': 'Who agreed the new owner, and where is that recorded?',
    'name_changed': 'Is the new name and title right, as in the approved register?',
    'attendance_changed': 'Which attendance record supports this change?',
    'source_removed': 'Should the pointer to the source stay?',
    'marker_resolved': 'What is the source for the text that replaced the placeholder?',
    'role_changed': 'Does the revised sentence still record the same concern, decision or commitment?',
    'meaning_changed': 'Does the revised sentence say the same thing as the original?',
    'uncertain_match': 'Which original row does each edited row come from?',
    'image_replaced': 'Is the new picture from the right source and slide?',
    'image_removed': 'Should the picture stay? If not, is its content written out in full?',
    'image_added': 'What is the source for the new picture?',
    'annotation_answered': 'Record this answer with its source (review_resolve.py).',
    'structure_error': 'Fix the table in Word, then run the reconciliation again.',
    'numbering_gap': 'Should the rows be renumbered, or is a row missing?',
    'numbering_out_of_order': 'Should the rows be renumbered?',
}


class ReconcileInputError(ValueError):
    """An input the reconciliation cannot use: the original draft, the ledger,
    the profile, the resolutions or the meaning judgements."""


@dataclass
class Finding:
    id: str
    category: str
    kind: str
    item: str
    item_id: str
    location: str
    original: str
    revised: str
    what_changed: str
    why_it_matters: str
    evidence: str
    question: str
    requires_evidence: bool
    resolution_status: str = 'open'
    resolution: dict = None
    row_position: int = None
    source: str = 'deterministic'


@dataclass
class Unverified:
    item: str
    item_id: str
    status: str
    text: str
    category: str = 'review_required'
    kind: str = 'unchanged_unverified'


@dataclass
class OpenQuestion:
    text: str
    item: str
    author: str = ''
    replies: list = field(default_factory=list)


@dataclass
class Report:
    findings: list
    unchanged_unverified: list
    open_questions: list
    semantic_requests: list
    notes: list
    summary: dict
    inputs: dict
    next_items: list = None
    verdict: str = ''

    def unresolved(self, category):
        return [f for f in self.findings if f.category == category and f.resolution_status != 'resolved']

    def to_dict(self):
        drop = ('row_position',)
        return {
            'schema': SCHEMA,
            'verdict': self.verdict,
            'inputs': self.inputs,
            'summary': self.summary,
            'findings': [{k: v for k, v in asdict(f).items() if k not in drop} for f in self.findings],
            'unchanged_unverified': [asdict(u) for u in self.unchanged_unverified],
            'open_questions': [asdict(q) for q in self.open_questions],
            'semantic_requests': len(self.semantic_requests),
            'notes': self.notes,
        }


# --- reading -----------------------------------------------------------------------------

@dataclass
class _Sentence:
    text: str
    facts: object
    tokens: set
    key: str
    unit: object = None


@dataclass
class _Unit:
    side: str
    index: int
    row: object
    sentences: list
    tokens: set
    key: str
    ledger: object = None

    @property
    def label(self):
        return self.row.number or 'heading'


def _sha256(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def _load_profile(path):
    if not path:
        return {}
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ReconcileInputError('cannot read the committee profile: %s' % exc)
    if not isinstance(data, dict):
        raise ReconcileInputError('the committee profile must be a JSON object')
    return data


def _load_judgements(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ReconcileInputError('cannot read the meaning judgements: %s' % exc)
    if not isinstance(data, dict) or data.get('schema') != SCHEMA_JUDGEMENTS:
        raise ReconcileInputError('meaning judgements must declare schema %r' % SCHEMA_JUDGEMENTS)
    entries = data.get('judgements')
    if not isinstance(entries, list):
        raise ReconcileInputError('meaning judgements need a "judgements" list')
    for n, entry in enumerate(entries, 1):
        if not (isinstance(entry, dict) and isinstance(entry.get('id'), str)
                and isinstance(entry.get('same_meaning'), bool)
                and isinstance(entry.get('explanation'), str)):
            raise ReconcileInputError('judgement %d must have a text "id", "same_meaning" true or false, '
                                      'and a text "explanation"' % n)
    return entries


def _lis(sequence):
    """Positions of one longest increasing subsequence (deterministic)."""
    tails, tail_pos, back = [], [], [-1] * len(sequence)
    for i, value in enumerate(sequence):
        k = bisect_left(tails, value)
        if k == len(tails):
            tails.append(value)
            tail_pos.append(i)
        else:
            tails[k] = value
            tail_pos[k] = i
        back[i] = tail_pos[k - 1] if k else -1
    keep, i = set(), tail_pos[-1] if tail_pos else -1
    while i >= 0:
        keep.add(i)
        i = back[i]
    return keep


def numbering_problems(rows):
    """(kind, message) for skipped or out-of-order item numbers."""
    problems, last, seen = [], {}, set()
    for row in rows:
        if row.kind != 'item' or not docx_model.NUMBER.fullmatch(row.number) or row.number in seen:
            continue
        seen.add(row.number)
        parts = tuple(int(p) for p in row.number.split('.'))
        parent = parts[:-1]
        if parent and '.'.join(map(str, parent)) not in seen:
            problems.append(('numbering_out_of_order', 'row %s comes before row %s'
                             % (row.number, '.'.join(map(str, parent)))))
        expected = last.get(parent, 0) + 1
        if parts[-1] > expected:
            problems.append(('numbering_gap', 'row %s follows %s: a number is skipped' % (
                row.number, '.'.join(map(str, parent + (expected - 1,))) if expected > 1 else
                ('.'.join(map(str, parent)) or 'the start'))))
        elif parts[-1] < expected:
            problems.append(('numbering_out_of_order', 'row %s comes after a higher number' % row.number))
        last[parent] = max(last.get(parent, 0), parts[-1])
    return problems


def _words(text):
    return re.findall(r"[A-Za-z0-9$%'’]+", text)


def _roles_text(roles):
    order = ('safety', 'concern', 'response', 'decision', 'commitment')
    named = [F.ROLE_WORDS[r] for r in order if r in roles]
    return ', '.join(named)


# --- the run -------------------------------------------------------------------------------

class _Run:
    def __init__(self, extractor, ledger, at):
        self.x = extractor
        self.ledger = ledger
        self.at = at
        self.findings, self.notes, self.requests = [], [], []
        self.pairs = {}          # original unit index -> edited unit
        self.changed_facts = {}  # ledger id -> [what changed]
        self.attention = set()   # original unit indexes with a blocking or review finding
        self.attention_notes = {}  # original unit index -> what changed, for the ledger history

    # -- units ---------------------------------------------------------------------------

    def units(self, doc, side):
        out = []
        for i, row in enumerate(doc.rows):
            sentences = []
            for paragraph in row.paragraphs:
                for text in F.sentences(paragraph):
                    facts = self.x.extract(text, unresolved_markers)
                    sentences.append(_Sentence(text, facts, self.x.tokens(text, facts), F.normalise(text)))
            tokens = set().union(*(s.tokens for s in sentences)) if sentences else set()
            unit = _Unit(side, i, row, sentences, tokens, F.normalise(row.text))
            for s in sentences:
                s.unit = unit
            out.append(unit)
        return out

    def attach_ledger(self, units):
        if self.ledger is None:
            return
        by_anchor = {u.row.item_id: u for u in units if u.row.item_id}
        by_number = {u.row.number: u for u in units if u.row.number and not u.row.item_id}
        for item in self.ledger:
            unit = by_anchor.get(item.id) or by_number.get(item.number)
            if unit is None or unit.ledger is not None:
                self.notes.append('Ledger item %s (row %s) was not found in the original file.'
                                  % (item.id, item.number))
                continue
            unit.ledger = item

    # -- findings ------------------------------------------------------------------------

    def evidence(self, unit):
        if self.ledger is None:
            return 'No evidence ledger was given.'
        item = unit.ledger if unit is not None else None
        if item is None:
            return 'This row has no entry in the evidence ledger.'
        if not item.evidence:
            return 'Ledger %s (%s): no evidence recorded.' % (item.id, item.status)
        listed = '; '.join('%s %s (%s%s)' % (e.source, e.location, e.status,
                                              ', ' + e.confirmed_by if e.confirmed_by else '')
                           for e in item.evidence)
        return 'Ledger %s (%s): %s' % (item.id, item.status, listed.replace('  ', ' '))

    def position_after(self, o):
        later = sorted(i for i in self.pairs if i > o.index)
        if later:
            return self.pairs[later[0]].row.position
        return self.last_position

    def add(self, category, kind, what, o=None, e=None, original=None, revised=None,
            requires_evidence=None, source='deterministic', question=None, location=None):
        if original is None:
            original = o.row.text if o is not None else ''
        if revised is None:
            revised = e.row.text if e is not None else ''
        unit = o if o is not None else e
        ledger = o.ledger if o is not None else None
        anchor = (ledger.id if ledger else None) or (unit.row.item_id if unit else None) or \
                 (unit.row.number if unit else '') or ''
        digest = hashlib.sha1('|'.join((kind, anchor, original, revised)).encode('utf-8')).hexdigest()
        fid = 'F-' + digest[:10]
        taken = {f.id for f in self.findings}
        n = 2
        while fid in taken:
            fid = 'F-%s-%d' % (digest[:10], n)
            n += 1
        if location is None:
            if e is not None:
                location = 'row %s' % e.label
            elif o is not None:
                location = 'row %s of the original, no longer in the edited file' % o.label
            else:
                location = 'whole document'
        if e is not None:
            position = e.row.position
        elif o is not None:
            position = self.position_after(o)
        else:
            position = self.first_position
        finding = Finding(
            id=fid, category=category, kind=kind,
            item=(e.label if e is not None else o.label if o is not None else ''),
            item_id=anchor if anchor.startswith('I-') else '', location=location,
            original=original, revised=revised, what_changed=what, why_it_matters=WHY.get(kind, ''),
            evidence=self.evidence(o if o is not None else e),
            question=question if question is not None else QUESTION.get(kind, ''),
            requires_evidence=kind in FACTUAL if requires_evidence is None else requires_evidence,
            row_position=position, source=source)
        self.findings.append(finding)
        if category != 'informational' and o is not None:
            self.attention.add(o.index)
            self.attention_notes.setdefault(o.index, []).append(what)
        if kind in ('fact_changed', 'owner_changed', 'name_changed') and ledger is not None:
            self.changed_facts.setdefault(ledger.id, []).append(what)
        return finding

    # -- pairing rows --------------------------------------------------------------------

    def pair_rows(self, O, E):
        matched_e = set()

        def pair(o, e):
            self.pairs[o.index] = e
            matched_e.add(e.index)

        o_ids = Counter(u.row.item_id for u in O if u.row.item_id)
        e_ids = Counter(u.row.item_id for u in E if u.row.item_id)
        e_by_id = {u.row.item_id: u for u in E if u.row.item_id and e_ids[u.row.item_id] == 1}
        for o in O:
            aid = o.row.item_id
            if aid and o_ids[aid] == 1 and aid in e_by_id and e_by_id[aid].row.kind == o.row.kind:
                pair(o, e_by_id[aid])
        duplicated = sorted({a for a, n in list(o_ids.items()) + list(e_ids.items()) if n > 1})
        if duplicated:
            self.notes.append('Item anchors %s appear more than once (rows copied in Word?); those rows '
                              'were paired by their content instead.' % ', '.join(duplicated))

        for o in O:
            if o.index in self.pairs:
                continue
            for e in E:
                if e.index not in matched_e and e.row.kind == o.row.kind and e.key == o.key:
                    pair(o, e)
                    break

        while True:
            ro = [o for o in O if o.index not in self.pairs]
            re_ = [e for e in E if e.index not in matched_e]
            score = {(o.index, e.index): F.dice(o.tokens, e.tokens)
                     for o in ro for e in re_ if o.row.kind == e.row.kind}
            accepted = []
            for o in ro:
                cands = sorted(((s, -ei) for (oi, ei), s in score.items() if oi == o.index), reverse=True)
                if not cands or cands[0][0] < ACCEPT:
                    continue
                best, ei = cands[0][0], -cands[0][1]
                runner = cands[1][0] if len(cands) > 1 else 0.0
                rivals = sorted((s for (oi, ej), s in score.items() if ej == ei and oi != o.index), reverse=True)
                if best - runner >= MARGIN and best - (rivals[0] if rivals else 0.0) >= MARGIN:
                    accepted.append((o, next(e for e in re_ if e.index == ei)))
            if not accepted:
                break
            for o, e in accepted:
                pair(o, e)

        # Close but ambiguous: group what is left and ask, rather than guess.
        ro = [o for o in O if o.index not in self.pairs]
        re_ = [e for e in E if e.index not in matched_e]
        parent = {('o', o.index): ('o', o.index) for o in ro}
        parent.update({('e', e.index): ('e', e.index) for e in re_})

        def root(k):
            while parent[k] != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k

        for o in ro:
            for e in re_:
                if o.row.kind == e.row.kind and F.dice(o.tokens, e.tokens) >= UNCERTAIN:
                    parent[root(('o', o.index))] = root(('e', e.index))
        groups = {}
        for k in parent:
            groups.setdefault(root(k), []).append(k)
        uncertain = []
        for members in groups.values():
            os_ = sorted(i for side, i in members if side == 'o')
            es_ = sorted(i for side, i in members if side == 'e')
            if os_ and es_:
                uncertain.append(([O[i] for i in os_], [E[i] for i in es_]))
        uncertain.sort(key=lambda g: g[0][0].index)
        in_groups = {('o', u.index) for g in uncertain for u in g[0]} | \
                    {('e', u.index) for g in uncertain for u in g[1]}
        deleted = [o for o in ro if ('o', o.index) not in in_groups]
        added = [e for e in re_ if ('e', e.index) not in in_groups]
        return uncertain, deleted, added

    # -- comparing ------------------------------------------------------------------------

    def align_sentences(self, a, b):
        """Pair sentences of two rows: identical first, then mutual best similarity."""
        pairs, used = [], set()
        left = []
        for s in a:
            for j, t in enumerate(b):
                if j not in used and t.key == s.key:
                    used.add(j)
                    pairs.append((s, t))
                    break
            else:
                left.append(s)
        right = [t for j, t in enumerate(b) if j not in used]
        while left and right:
            chosen = None
            for i, s in enumerate(left):
                row = [F.dice(s.tokens, t.tokens) for t in right]
                j = max(range(len(right)), key=lambda k: (row[k], -k))
                if row[j] < SENTENCE_ACCEPT:
                    continue
                column = [F.dice(x.tokens, right[j].tokens) for x in left]
                if max(range(len(left)), key=lambda k: (column[k], -k)) == i:
                    chosen = (i, j)
                    break
            if chosen is None:
                break
            i, j = chosen
            pairs.append((left.pop(i), right.pop(j)))
        return pairs, left, right

    def compare_sentences(self, o, e, s, t):
        """A paired sentence that changed: facts first, then wording."""
        fo, fe = s.facts, t.facts
        serious = False
        if fo.figures != fe.figures:
            gone, new = fo.figures - fe.figures, fe.figures - fo.figures
            self.add('blocking', 'fact_changed', '%s changed to %s' % (F.describe(gone, fo.raw),
                                                                        F.describe(new, fe.raw)),
                     o, e, s.text, t.text)
            serious = True
        if fo.agencies != fe.agencies:
            gone, new = fo.agencies - fe.agencies, fe.agencies - fo.agencies
            self.add('blocking', 'fact_changed', 'agency %s changed to %s' % (F.describe(gone), F.describe(new)),
                     o, e, s.text, t.text)
            serious = True
        if fo.people != fe.people:
            gone, new = fo.people - fe.people, fe.people - fo.people
            statuses = [self.x.name_status(p) for p in new]
            category = 'blocking' if any(st in ('alias', 'unknown', 'wrong_title') for st in statuses) \
                else 'review_required'
            note = ''
            if 'alias' in statuses:
                note = ' (a known misspelling in the approved register)'
            elif 'unknown' in statuses or 'wrong_title' in statuses:
                note = ' (not as in the approved register)'
            elif 'no_register' in statuses:
                note = ' (no approved register given to check against)'
            self.add(category, 'name_changed', '%s changed to %s%s' % (F.describe(gone), F.describe(new), note),
                     o, e, s.text, t.text)
            serious = True
        gone_pointers = fo.pointers - fe.pointers
        if gone_pointers:
            self.add('review_required', 'source_removed', 'source pointer removed: %s' % F.describe(gone_pointers),
                     o, e, s.text, t.text)
            serious = True
        if len(fo.markers) > len(fe.markers):
            self.add('review_required', 'marker_resolved', 'placeholder %s replaced'
                     % (', '.join(m for m in fo.markers if m not in fe.markers) or fo.markers[0]),
                     o, e, s.text, t.text)
            serious = True
        lost = [r for r in SERIOUS_ROLES if r in fo.roles and r not in fe.roles]
        if lost:
            self.add('review_required', 'role_changed', 'no longer reads as %s' % _roles_text(lost),
                     o, e, s.text, t.text)
            serious = True
        if fo.negations != fe.negations:
            self.add('review_required', 'meaning_changed', 'a "not", "no" or "never" was added or removed',
                     o, e, s.text, t.text)
            serious = True
        if serious:
            return
        wa, wb = _words(s.text), _words(t.text)
        if [w.casefold() for w in wa] == [w.casefold() for w in wb]:
            self.add('informational', 'formatting_change', 'punctuation, spacing or capitals only',
                     o, e, s.text, t.text)
            return
        ops = [op for op in difflib.SequenceMatcher(a=[w.casefold() for w in wa], b=[w.casefold() for w in wb],
                                                    autojunk=False).get_opcodes() if op[0] != 'equal']
        if len(ops) == 1 and ops[0][0] == 'replace' and ops[0][2] - ops[0][1] == 1 and ops[0][4] - ops[0][3] == 1:
            x, y = wa[ops[0][1]], wb[ops[0][3]]
            if min(len(x), len(y)) >= 4 and F.edit_distance(x.casefold(), y.casefold()) <= 2:
                self.add('informational', 'spelling_change', '"%s" became "%s"' % (x, y), o, e, s.text, t.text)
                return
        self.add('informational', 'wording_changed', 'reworded; the same figures, names, agencies and '
                 'pointers are present', o, e, s.text, t.text)
        rid = 'S-' + hashlib.sha1('|'.join((o.label, s.text, t.text)).encode('utf-8')).hexdigest()[:10]
        self.requests.append({'id': rid, 'item': e.label, 'original': s.text, 'revised': t.text})

    def compare_rows(self, o, e, pool_deleted, pool_added):
        if F.normalise(o.row.action) != F.normalise(e.row.action):
            self.add('blocking', 'owner_changed', 'action owner %s changed to %s'
                     % (o.row.action or '(none)', e.row.action or '(none)'), o, e,
                     o.row.action, e.row.action)
        gone, new = Counter(o.row.images) - Counter(e.row.images), Counter(e.row.images) - Counter(o.row.images)
        replaced = min(sum(gone.values()), sum(new.values()))
        if replaced:
            self.add('review_required', 'image_replaced', '%d picture(s) replaced' % replaced, o, e,
                     'picture %s' % ', '.join(sorted(gone))[:23], 'picture %s' % ', '.join(sorted(new))[:23])
        if sum(gone.values()) > replaced:
            self.add('blocking', 'image_removed', '%d picture(s) removed' % (sum(gone.values()) - replaced), o, e)
        if sum(new.values()) > replaced:
            self.add('review_required', 'image_added', '%d picture(s) added' % (sum(new.values()) - replaced), o, e)
        pairs, left, right = self.align_sentences(o.sentences, e.sentences)
        for s, t in pairs:
            if s.key != t.key:
                self.compare_sentences(o, e, s, t)
        pool_deleted.extend(left)
        pool_added.extend(right)

    def find_moves(self, deleted, added):
        """(deleted sentence, added sentence) pairs: text that left one row and
        appears in another, identical or with the same facts and nearly the same words."""
        moves, taken = [], set()
        for exact in (True, False):
            for s in deleted:
                if any(s is m for m, _ in moves):
                    continue
                for j, t in enumerate(added):
                    if j in taken or s.unit is t.unit:
                        continue
                    if exact:
                        same = s.key == t.key
                    else:
                        same = (s.tokens and t.tokens and F.dice(s.tokens, t.tokens) >= MOVE_ACCEPT
                                and s.facts.figures == t.facts.figures and s.facts.agencies == t.facts.agencies
                                and s.facts.people == t.facts.people)
                    if same:
                        moves.append((s, t))
                        taken.add(j)
                        break
        return moves

    def judge_deleted_sentence(self, s, o, e):
        f = s.facts
        serious = [r for r in SERIOUS_ROLES if r in f.roles]
        if f.pointers:
            self.add('review_required', 'source_removed', 'source pointer removed: %s' % F.describe(f.pointers),
                     o, e, s.text, '')
        only_a_pointer = f.pointers and not (f.figures or f.people or f.roles)
        if serious:
            self.add('blocking', 'sentence_deleted', 'Sentence deleted. It recorded %s.' % _roles_text(serious),
                     o, e, s.text, '')
        elif only_a_pointer:
            return
        elif f.checkable() or f.roles or f.markers or len(_words(s.text)) > 3:
            what = 'Sentence deleted.'
            if f.roles:
                what += ' It recorded %s.' % _roles_text(f.roles)
            self.add('review_required', 'sentence_deleted', what, o, e, s.text, '')
        else:
            self.add('informational', 'sentence_deleted', 'a short label was deleted', o, e, s.text, '')

    def judge_added_sentence(self, t, e):
        f = t.facts
        if f.checkable() or (f.roles & set(SERIOUS_ROLES)):
            self.add('review_required', 'sentence_added', 'Sentence added%s.' % (
                ' with %s' % _roles_text(f.roles & set(SERIOUS_ROLES)) if f.roles & set(SERIOUS_ROLES) else ''),
                     None, e, '', t.text, requires_evidence=f.checkable())
        else:
            self.add('informational', 'sentence_added', 'Sentence added; it states no figure, name or agency.',
                     None, e, '', t.text)

    # -- annotations ------------------------------------------------------------------------

    def annotations(self, before, after, label_after):
        def ours(c):
            return c.author == AUTHOR

        after_by_text = {}
        for c in after.comments.values():
            if not ours(c):
                after_by_text.setdefault(F.normalise(c.text), []).append(c)
        open_questions, seen = [], set()
        for c in before.comments.values():
            if ours(c):
                continue
            same = after_by_text.get(F.normalise(c.text), [])
            match = next((x for x in same if x.id not in seen), None)
            o = self.unit_at(self.o_units, c.row_position)
            if match is None:
                if not c.done:
                    self.add('blocking', 'annotation_deleted', 'An open question was deleted without an answer.',
                             o, None, c.text, '', question=c.text, location='comment on row %s of the original'
                             % (o.label if o else '?'))
                continue
            seen.add(match.id)
        for c in after.comments.values():
            if ours(c):
                continue
            e = self.unit_at(self.e_units, c.row_position)
            o = self.original_of(e)
            if c.replies:
                self.add('review_required', 'annotation_answered', 'Answered in Word: %s%s' % (
                    ' / '.join(c.replies), ' (marked Done)' if c.done else ''), o, e, c.text, ' / '.join(c.replies),
                    location='comment on row %s' % (e.label if e else '?'))
            elif c.done:
                self.add('review_required', 'annotation_done_without_answer',
                         'Marked Done with no answer written.', o, e, c.text, '', question=c.text,
                         location='comment on row %s' % (e.label if e else '?'))
            else:
                open_questions.append(OpenQuestion(c.text, label_after(e), c.author, list(c.replies)))
        return open_questions

    def unit_at(self, units, position):
        if position is None:
            return None
        best = None
        for u in units:
            if u.row.position <= position:
                best = u
        return best

    def original_of(self, e):
        if e is None:
            return None
        for i, u in self.pairs.items():
            if u is e:
                return self.o_units[i]
        return None


# --- the public function -----------------------------------------------------------------

def reconcile(original, edited, items_path=None, profile_path=None, resolutions_path=None,
              judgements_path=None, at=None):
    """Compare the drafted minutes with the edited copy. Returns a Report.

    Raises ReconcileInputError when the original draft, ledger, profile,
    resolutions or judgements cannot be used. An unreadable *edited* file is
    not an error: it is a blocking finding, because that is the file a person
    is about to send."""
    at = at or mm.now_utc()
    profile = _load_profile(profile_path)
    try:
        ledger = mm.load_items(items_path) if items_path else None
        resolutions = mm.latest_resolutions(mm.load_resolutions(resolutions_path)) if resolutions_path else {}
    except mm.ContractError as exc:
        raise ReconcileInputError(str(exc))
    judgements = _load_judgements(judgements_path) if judgements_path else []
    try:
        before = docx_model.read_doc(original)
    except docx_model.DocxReadError as exc:
        raise ReconcileInputError('the original draft: %s' % exc)
    if not before.items():
        raise ReconcileInputError('the original draft has no readable minutes table: %s'
                                  % '; '.join(before.errors))

    run = _Run(F.Extractor(profile), ledger, at)
    inputs = {name: {'file': Path(p).name, 'sha256': _sha256(p)} for name, p in (
        ('original', original), ('edited', edited), ('items', items_path), ('profile', profile_path),
        ('resolutions', resolutions_path), ('judgements', judgements_path)) if p}
    run.o_units = run.units(before, 'o')
    run.attach_ledger(run.o_units)
    if before.errors:
        run.notes.append('The original draft itself has structure problems: %s' % '; '.join(before.errors))

    try:
        after = docx_model.read_doc(edited)
    except docx_model.DocxReadError as exc:
        after = None
        error = str(exc)
    if after is None or not after.items():
        run.first_position = run.last_position = None
        problems = [error] if after is None else after.errors
        for message in problems:
            run.add('blocking', 'structure_error', message, location='whole document')
        return _finish(run, before, None, inputs, resolutions, judgements, [], ledger)

    run.e_units = run.units(after, 'e')
    run.first_position = run.e_units[0].row.position if run.e_units else None
    run.last_position = run.e_units[-1].row.position if run.e_units else None
    for message in after.errors:
        run.add('blocking', 'structure_error', message, location='whole document')
    if after.tracked_changes:
        run.notes.append('The edited file still has tracked changes. They were read as if accepted; accept '
                         'or reject them in Word before sending.')

    uncertain, deleted, added = run.pair_rows(run.o_units, run.e_units)

    # Moves: rows outside the longest run that kept its order.
    pairs = sorted(run.pairs.items(), key=lambda kv: kv[1].index)
    keep = _lis([oi for oi, _ in pairs])
    moved = {pairs[k][0] for k in range(len(pairs)) if k not in keep}
    o_by_number = {u.row.number: u for u in run.o_units if u.row.number}
    for oi in sorted(moved):
        o, e = run.o_units[oi], run.pairs[oi]
        parent = o_by_number.get(o.row.number.rsplit('.', 1)[0]) if '.' in o.row.number else None
        if parent is not None and parent.index in moved:
            continue
        kind = 'item_moved' if '.' in o.row.number else 'section_moved'
        run.add('informational', kind, 'moved from row %s to row %s' % (o.label, e.label), o, e, o.row.text,
                e.row.text)

    pool_deleted, pool_added = [], []
    for oi in sorted(run.pairs):
        run.compare_rows(run.o_units[oi], run.pairs[oi], pool_deleted, pool_added)
    for o in deleted:
        pool_deleted.extend(o.sentences)
    for e in added:
        pool_added.extend(e.sentences)
    moves = run.find_moves(pool_deleted, pool_added)
    moved_out = {id(s) for s, _ in moves}
    moved_in = {id(t) for _, t in moves}
    for s, t in moves:
        run.add('informational', 'sentence_moved', 'moved from row %s to row %s' % (s.unit.label, t.unit.label),
                s.unit, t.unit, s.text, t.text)

    deleted_ids = {o.index for o in deleted}
    added_ids = {e.index for e in added}
    for s in pool_deleted:
        if id(s) in moved_out or s.unit.index in deleted_ids:
            continue
        run.judge_deleted_sentence(s, s.unit, run.pairs[s.unit.index])
    for t in pool_added:
        if id(t) in moved_in or t.unit.index in added_ids:
            continue
        run.judge_added_sentence(t, t.unit)

    for o in deleted:
        rest = [s for s in o.sentences if id(s) not in moved_out]
        if o.sentences and not rest:
            run.add('informational', 'item_merged', 'every sentence now appears in another row', o, None)
            continue
        roles = set().union(*(s.facts.roles for s in rest)) if rest else set()
        serious = [r for r in SERIOUS_ROLES if r in roles]
        checkable = any(s.facts.checkable() for s in rest) or o.row.images
        what = 'Row deleted.'
        if serious:
            what += ' It recorded %s.' % _roles_text(serious)
        if len(rest) < len(o.sentences):
            what += ' Some of its sentences moved to other rows.'
        run.add('blocking' if (serious or checkable) and o.row.kind == 'item' else 'review_required',
                'item_deleted', what, o, None)
    for e in added:
        rest = [t for t in e.sentences if id(t) not in moved_in]
        if e.sentences and not rest:
            run.add('informational', 'item_split', 'a new row made of sentences moved from other rows', None, e)
            continue
        checkable = any(t.facts.checkable() for t in rest)
        roles = set().union(*(t.facts.roles for t in rest)) if rest else set()
        serious = [r for r in SERIOUS_ROLES if r in roles]
        if checkable or serious or e.row.images:
            run.add('review_required', 'item_added', 'Row added%s.' % (
                ' with %s' % _roles_text(serious) if serious else ''), None, e, requires_evidence=checkable)
        else:
            run.add('informational', 'item_added', 'Row added; it states no figure, name or agency.', None, e)

    for os_, es_ in uncertain:
        listing = lambda units: '\n'.join('%s: %s' % (u.label, u.row.text) for u in units)
        run.add('review_required', 'uncertain_match', '%d original row(s) and %d edited row(s) look alike; '
                'the checker will not guess which became which' % (len(os_), len(es_)), os_[0], es_[0],
                listing(os_), listing(es_), location='rows %s of the original; rows %s of the edited file'
                % (', '.join(u.label for u in os_), ', '.join(u.label for u in es_)))
        for o in os_:
            run.attention.add(o.index)
        if len(os_) > len(es_):
            run.add('blocking', 'item_deleted', '%d row(s) are missing from this group, and it is not clear '
                    'which' % (len(os_) - len(es_)), os_[0], None, listing(os_), listing(es_),
                    location='one of rows %s of the original' % ', '.join(u.label for u in os_))

    old_problems = set(numbering_problems(before.rows))
    for kind, message in numbering_problems(after.rows):
        if (kind, message) not in old_problems:
            run.add('blocking' if kind == 'numbering_gap' else 'review_required', kind, message,
                    location='numbering', original='', revised=message)

    gone = Counter(before.attendance) - Counter(after.attendance)
    new = Counter(after.attendance) - Counter(before.attendance)
    if gone or new:
        def people(c):
            return '; '.join('%s: %s %s' % (cat, title, name) for (cat, title, name) in c) or 'nothing'
        run.add('blocking', 'attendance_changed', 'removed %s; added %s' % (people(gone), people(new)),
                original=people(gone), revised=people(new), location='attendance table')

    open_questions = run.annotations(before, after, lambda e: e.label if e else '')
    for e in run.e_units:
        for s in e.sentences:
            for marker in s.facts.markers:
                open_questions.append(OpenQuestion('%s still in the text' % marker, e.label))
    return _finish(run, before, after, inputs, resolutions, judgements, open_questions, ledger)


def _finish(run, before, after, inputs, resolutions, judgements, open_questions, ledger):
    # Meaning checks can only add findings.
    requests = {r['id']: r for r in run.requests}
    ignored = 0
    for j in judgements:
        request = requests.get(j['id'])
        if request is None:
            ignored += 1
            continue
        if j['same_meaning'] is False:
            o = next((u for u in run.o_units if u.label == request['item']), None)
            e = next((u for u in getattr(run, 'e_units', []) if u.label == request['item']), None)
            o = run.original_of(e) or o
            run.add('review_required', 'meaning_changed', 'Meaning check: %s' % (j['explanation'] or
                    'the meaning changed'), o, e, request['original'], request['revised'], source='meaning_check')
    if ignored:
        run.notes.append('%d meaning judgement(s) did not match a request from this run and were ignored. '
                         'A judgement can only add a finding, never clear one.' % ignored)

    known = {f.id for f in run.findings}
    for f in run.findings:
        entry = resolutions.get(f.id)
        if entry is None:
            continue
        f.resolution = entry
        f.resolution_status = 'needs_evidence' if f.requires_evidence and not str(
            entry.get('evidence', '')).strip() else 'resolved'
    stale = [fid for fid in resolutions if fid not in known]
    if stale:
        run.notes.append('%d recorded answer(s) refer to findings not in this run (the text may have changed '
                         'since): %s' % (len(stale), ', '.join(sorted(stale))))

    order = {c: n for n, c in enumerate(CATEGORIES)}
    run.findings.sort(key=lambda f: (order[f.category], f.row_position if f.row_position is not None else 10 ** 6,
                                     f.kind, f.id))

    unverified, without_ledger, unchanged = [], 0, 0
    if after is not None:
        for oi, e in sorted(run.pairs.items()):
            o = run.o_units[oi]
            if o.row.kind != 'item' or oi in run.attention:
                continue
            unchanged += 1
            if ledger is None:
                without_ledger += 1
            elif o.ledger is None:
                unverified.append(Unverified(e.label, '', 'not in ledger', e.row.text))
            elif o.ledger.status not in ('confirmed', 'resolved') or o.ledger.id in run.changed_facts:
                unverified.append(Unverified(e.label, o.ledger.id, o.ledger.status, e.row.text))
    if ledger is None and after is not None:
        run.notes.append('No evidence ledger was given, so %d row(s) with no change needing review are '
                         'counted as unverified. Unchanged does not mean checked.' % without_ledger)

    counts = Counter(f.category for f in run.findings)
    open_counts = Counter(f.category for f in run.findings if f.resolution_status != 'resolved')
    attention = open_counts['blocking'] + open_counts['review_required']
    items_after = len([u for u in getattr(run, 'e_units', []) if u.row.kind == 'item'])
    summary = {
        'findings': {c: counts[c] for c in CATEGORIES},
        'unresolved': {c: open_counts[c] for c in CATEGORIES},
        'items_original': len(before.items()),
        'items_edited': items_after,
        'rows_without_review_findings': unchanged,
        'still_unverified': len(unverified),
        'unverified_without_ledger': without_ledger,
        'open_questions': len(open_questions),
        'needs_attention': attention,
        'reviewer_effort': round(attention / items_after, 3) if items_after else None,
    }
    if open_counts['blocking']:
        verdict = 'FAIL'
    elif open_counts['review_required'] or unverified or open_questions or without_ledger:
        verdict = 'PASS WITH WARNINGS'
    else:
        verdict = 'PASS'
    report = Report(run.findings, unverified, open_questions, run.requests, run.notes, summary, inputs,
                    verdict=verdict)
    if ledger is not None:
        report.next_items = _next_ledger(run, ledger, after)
    return report


def _next_ledger(run, ledger, after):
    """The ledger carried forward: new numbers and text, and a history entry for
    every change. Nothing is ever promoted to confirmed here."""
    items = {it.id: deepcopy(it) for it in ledger}
    out = []
    if after is not None:
        for order, e in enumerate([u for u in run.e_units if u.row.kind == 'item'], 1):
            o = run.original_of(e)
            if o is not None and o.ledger is not None:
                it = items.pop(o.ledger.id)
                it.number, it.order, it.text, it.action_owner = e.row.number, order, e.row.text, e.row.action
                it.section = e.row.number.split('.')[0]
                for what in run.changed_facts.get(it.id, []):
                    mm.mark_changed(it, 'reconciliation', what, at=run.at)
                if o.index in run.attention and it.status != 'review_required' and \
                        'review_required' in mm.TRANSITIONS[it.status]:
                    reason = 'edited in Word: %s' % '; '.join(run.attention_notes.get(o.index, []))
                    mm.transition(it, 'review_required', 'reconciliation', reason[:500], at=run.at)
                out.append(it)
            else:
                used = {i.id for i in ledger} | {i.id for i in out}
                n = 1
                while 'I-%04d' % n in used:
                    n += 1
                it = mm.Item(id='I-%04d' % n, section=e.row.number.split('.')[0], order=order,
                             number=e.row.number, text=e.row.text, action_owner=e.row.action)
                it.history.append(mm.HistoryEntry(run.at, 'reconciliation', 'added', 'added in Word'))
                out.append(it)
    for it in items.values():
        it.history.append(mm.HistoryEntry(run.at, 'reconciliation', 'deleted',
                                          'not in the edited file, or not paired with certainty'))
        if it.status != 'review_required' and 'review_required' in mm.TRANSITIONS[it.status]:
            mm.transition(it, 'review_required', 'reconciliation', 'deleted or uncertain in the edited file',
                          at=run.at)
        out.append(it)
    return out


# --- rendering ---------------------------------------------------------------------------------

def comment_notes(report):
    """(row_position, text) for each unresolved blocking or review finding."""
    notes, counters = [], {'blocking': 0, 'review_required': 0}
    for f in report.findings:
        if f.category == 'informational' or f.resolution_status == 'resolved' or f.row_position is None:
            continue
        counters[f.category] += 1
        label = '%s%d' % ('B' if f.category == 'blocking' else 'R', counters[f.category])
        lines = ['CMB %s: %s. %s' % (label, CATEGORY_LABELS[f.category], f.what_changed)]
        if f.kind == 'item_deleted' or 'no longer in the edited file' in f.location:
            lines.append('This was deleted before or near this row.')
        if f.original:
            lines.append('Original: %s' % f.original)
        if f.revised:
            lines.append('Revised: %s' % f.revised)
        lines.append('Why it matters: %s' % f.why_it_matters)
        if f.question:
            lines.append('Question: %s' % f.question)
        lines.append('Finding %s%s' % (f.id, ' (needs evidence when you answer)' if f.requires_evidence else ''))
        notes.append((f.row_position, '\n'.join(lines)))
    return notes


def render_markdown(report):
    s = report.summary
    out = ['# Edit reconciliation', '',
           '**Verdict: %s.** %d blocking and %d review-required finding(s) unresolved; %d row(s) still '
           'unverified; %d open question(s).' % (report.verdict, s['unresolved']['blocking'],
                                                  s['unresolved']['review_required'], s['still_unverified'],
                                                  s['open_questions']), '',
           'Original: `%s`  Edited: `%s`' % (report.inputs.get('original', {}).get('file', ''),
                                              report.inputs.get('edited', {}).get('file', '')), '']
    if report.notes:
        out += ['> ' + n for n in report.notes] + ['']

    def section(category):
        rows = [f for f in report.findings if f.category == category]
        lines = ['## %s' % CATEGORY_LABELS[category], '']
        if not rows:
            return lines + ['None.', '']
        for f in rows:
            lines.append('### %s · %s · %s' % (f.id, f.kind.replace('_', ' '), f.location))
            lines.append('')
            lines.append('- **What changed:** %s' % f.what_changed)
            if f.original:
                lines.append('- **Original:** %s' % f.original.replace('\n', ' / '))
            if f.revised:
                lines.append('- **Revised:** %s' % f.revised.replace('\n', ' / '))
            lines.append('- **Why it matters:** %s' % f.why_it_matters)
            lines.append('- **Evidence:** %s' % f.evidence)
            if f.question:
                lines.append('- **Question:** %s' % f.question)
            status = f.resolution_status.replace('_', ' ')
            if f.resolution:
                status += ' (%s, by %s%s)' % (f.resolution.get('answer'), f.resolution.get('by'),
                                              '; evidence: %s' % f.resolution['evidence']
                                              if f.resolution.get('evidence') else '')
            lines.append('- **Status:** %s%s' % (status, '; needs evidence' if f.requires_evidence and
                                                  f.resolution_status == 'open' else ''))
            lines.append('')
        return lines

    out += section('blocking') + section('review_required')
    out += ['## Still unverified', '',
            'These rows have no change that needs review, but nothing confirms them either. Unchanged is '
            'not the same as checked.', '']
    if report.unchanged_unverified:
        out += ['| Row | Item | Ledger status | Text |', '|---|---|---|---|']
        out += ['| %s | %s | %s | %s |' % (u.item, u.item_id, u.status, u.text.replace('|', '/')[:120])
                for u in report.unchanged_unverified]
    elif s['unverified_without_ledger']:
        out.append('No evidence ledger was given: all %d such row(s) are unverified.'
                   % s['unverified_without_ledger'])
    else:
        out.append('None.')
    out += ['', '## Open questions', '']
    out += ['- Row %s: %s' % (q.item or '?', q.text) for q in report.open_questions] or ['None.']
    info = [f for f in report.findings if f.category == 'informational']
    out += ['', '## Informational', '', '<details><summary>%d change(s) that need no action</summary>' % len(info),
            '']
    out += ['- %s · %s: %s' % (f.location, f.kind.replace('_', ' '), f.what_changed) for f in info] or ['None.']
    out += ['', '</details>', '']
    return '\n'.join(out)


def semantic_requests_document(report):
    return {
        'schema': SCHEMA_REQUESTS,
        'instructions': (
            'For each request, decide whether the revised sentence says the same thing as the original: '
            'nothing added, removed, softened or strengthened, and the same people, agencies and figures. '
            'Answer in a file with schema %r: {"schema": "%s", "judgements": [{"id": "<request id>", '
            '"same_meaning": true or false, "explanation": "<one sentence>"}]}. Answering false adds a '
            'review finding; answering true changes nothing.' % (SCHEMA_JUDGEMENTS, SCHEMA_JUDGEMENTS)),
        'requests': report.semantic_requests,
    }
