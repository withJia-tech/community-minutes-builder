"""The review contract: one record per minutes item, kept apart from the prose.

A ledger (`minutes-items.json`, schema `cmb.items/1`) holds, for every item, who
raised what, the agency response, any decision or commitment, the owner and
deadline, the evidence behind it and where that evidence stands. The Word file
holds the prose; a hidden bookmark `cmb_<item id>` ties a row to its record.

Rules this module enforces (it fails closed on anything else):

  * `confirmed` needs at least one evidence entry whose status is `confirmed`
    and that names who confirmed it. Suggested evidence never counts.
  * Nothing in this module sets `confirmed` because a human edited the text.
    A factual change to a confirmed item makes it `changed` and demotes its
    evidence to `suggested`, so it has to be confirmed again.
  * `resolved` needs every annotation answered, with who answered.
  * Resolutions (`resolutions.json`, schema `cmb.resolutions/1`) are only ever
    appended; earlier entries are never rewritten.
"""
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import re

SCHEMA_ITEMS = 'cmb.items/1'
SCHEMA_RESOLUTIONS = 'cmb.resolutions/1'
STATES = ('suggested', 'unverified', 'confirmed', 'changed', 'review_required', 'resolved')
EVIDENCE_STATUSES = ('suggested', 'confirmed')
ANNOTATION_STATUSES = ('open', 'resolved')
CONTENT_FIELDS = ('raised_by', 'concern', 'response', 'decision', 'action_owner', 'deadline')
ITEM_ID = re.compile(r'I-\d{4,}')

# Which state changes are legal. Every path into `confirmed` is additionally
# gated on confirmed evidence (see _check_invariants).
TRANSITIONS = {
    'suggested': {'unverified', 'review_required', 'confirmed'},
    'unverified': {'review_required', 'confirmed'},
    'confirmed': {'changed', 'review_required'},
    'changed': {'review_required', 'confirmed'},
    'review_required': {'resolved', 'unverified', 'confirmed'},
    'resolved': {'confirmed', 'changed', 'review_required'},
}


class ContractError(ValueError):
    """A ledger or resolution record breaks the review contract."""


def now_utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


@dataclass
class Evidence:
    source: str
    location: str = ''
    status: str = 'suggested'
    confirmed_by: str = ''
    confirmed_at: str = ''


@dataclass
class Annotation:
    id: str
    question: str
    kind: str = 'question'
    status: str = 'open'
    resolution: dict = None


@dataclass
class HistoryEntry:
    at: str
    actor: str
    event: str
    detail: str = ''


@dataclass
class Item:
    id: str
    section: str
    order: int
    number: str
    text: str = ''
    raised_by: str = ''
    concern: str = ''
    response: str = ''
    decision: str = ''
    action_owner: str = ''
    deadline: str = ''
    evidence: list = field(default_factory=list)
    status: str = 'unverified'
    annotations: list = field(default_factory=list)
    history: list = field(default_factory=list)

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ContractError('each item must be a JSON object')
        missing = [k for k in ('id', 'section', 'order', 'number') if k not in data]
        if missing:
            raise ContractError('item is missing %s' % ', '.join(missing))
        try:
            evidence = [Evidence(**e) for e in data.get('evidence', [])]
            annotations = [Annotation(**a) for a in data.get('annotations', [])]
            history = [HistoryEntry(**h) for h in data.get('history', [])]
        except TypeError as exc:
            raise ContractError('item %s has an unexpected field: %s' % (data.get('id'), exc))
        known = {f for f in cls.__dataclass_fields__} - {'evidence', 'annotations', 'history'}
        extra = set(data) - known - {'evidence', 'annotations', 'history'}
        if extra:
            raise ContractError('item %s has unknown fields: %s' % (data['id'], ', '.join(sorted(extra))))
        it = cls(**{k: data[k] for k in known if k in data},
                 evidence=evidence, annotations=annotations, history=history)
        _check_invariants(it)
        return it

    def to_dict(self):
        return asdict(self)

    def confirmed_evidence(self):
        return [e for e in self.evidence if e.status == 'confirmed' and e.confirmed_by]


def _check_invariants(it):
    if not isinstance(it.id, str) or not ITEM_ID.fullmatch(it.id):
        raise ContractError('item id %r must look like I-0001' % (it.id,))
    if it.status not in STATES:
        raise ContractError('item %s has unknown state %r' % (it.id, it.status))
    for e in it.evidence:
        if e.status not in EVIDENCE_STATUSES:
            raise ContractError('item %s has evidence status %r; use suggested or confirmed'
                                % (it.id, e.status))
        if e.status == 'confirmed' and not e.confirmed_by:
            raise ContractError('item %s has confirmed evidence with no confirmer' % it.id)
    if it.status == 'confirmed' and not it.confirmed_evidence():
        raise ContractError('item %s is confirmed but has no confirmed evidence' % it.id)
    for a in it.annotations:
        if a.status not in ANNOTATION_STATUSES:
            raise ContractError('item %s annotation %s has unknown status %r' % (it.id, a.id, a.status))
        if a.status == 'resolved' and not (a.resolution and a.resolution.get('answer')
                                           and a.resolution.get('by')):
            raise ContractError('item %s annotation %s is resolved without an answer and who gave it'
                                % (it.id, a.id))
    if it.status == 'resolved' and any(a.status != 'resolved' for a in it.annotations):
        raise ContractError('item %s is resolved but an annotation is still open' % it.id)


def load_items(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContractError('cannot read item ledger: %s' % exc)
    if not isinstance(data, dict) or data.get('schema') != SCHEMA_ITEMS:
        raise ContractError('item ledger must declare schema %r' % SCHEMA_ITEMS)
    if not isinstance(data.get('items'), list):
        raise ContractError('item ledger needs an "items" list')
    items, seen = [], set()
    for raw in data['items']:
        it = Item.from_dict(raw)
        if it.id in seen:
            raise ContractError('duplicate item id %s' % it.id)
        seen.add(it.id)
        items.append(it)
    return items


def save_items(path, items):
    for it in items:
        _check_invariants(it)
    payload = {'schema': SCHEMA_ITEMS, 'items': [it.to_dict() for it in items]}
    Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return path


def transition(it, new_state, actor, reason, at=None):
    """Move an item to a new state, refusing illegal moves and confirmation
    without confirmed evidence. Records the change in the item's history."""
    if new_state not in STATES:
        raise ContractError('unknown state %r' % new_state)
    if new_state not in TRANSITIONS[it.status]:
        raise ContractError('%s -> %s is not allowed for item %s' % (it.status, new_state, it.id))
    if new_state == 'confirmed' and not it.confirmed_evidence():
        raise ContractError('item %s cannot be confirmed without confirmed evidence' % it.id)
    previous = it.status
    it.status = new_state
    try:
        _check_invariants(it)
    except ContractError:
        it.status = previous
        raise
    it.history.append(HistoryEntry(at or now_utc(), actor, '%s -> %s' % (previous, new_state), reason))
    return it


def mark_changed(it, actor, reason, at=None):
    """A fact changed. Confirmation no longer holds: demote the evidence and,
    for a confirmed or resolved item, move it to `changed`."""
    for e in it.evidence:
        e.status, e.confirmed_by, e.confirmed_at = 'suggested', '', ''
    if it.status in ('confirmed', 'resolved'):
        previous = it.status
        it.status = 'changed'
        it.history.append(HistoryEntry(at or now_utc(), actor, '%s -> changed' % previous, reason))
    else:
        it.history.append(HistoryEntry(at or now_utc(), actor, 'fact changed', reason))
    return it


# --- resolutions ----------------------------------------------------------------

def _check_resolution(entry, position):
    if not isinstance(entry, dict):
        raise ContractError('resolution %d must be an object' % position)
    if not str(entry.get('finding', '')).strip():
        raise ContractError('resolution %d names no finding' % position)
    if not str(entry.get('answer', '')).strip():
        raise ContractError('resolution %d for %s has no answer' % (position, entry['finding']))
    if not str(entry.get('by', '')).strip():
        raise ContractError('resolution %d for %s does not say who answered' % (position, entry['finding']))
    if not str(entry.get('at', '')).strip():
        raise ContractError('resolution %d for %s has no time' % (position, entry['finding']))


def load_resolutions(path):
    path = Path(path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContractError('cannot read resolutions: %s' % exc)
    if not isinstance(data, dict) or data.get('schema') != SCHEMA_RESOLUTIONS:
        raise ContractError('resolutions must declare schema %r' % SCHEMA_RESOLUTIONS)
    entries = data.get('resolutions')
    if not isinstance(entries, list):
        raise ContractError('resolutions needs a "resolutions" list')
    for position, entry in enumerate(entries, 1):
        _check_resolution(entry, position)
    return entries


def append_resolution(path, finding, answer, by, evidence='', at=None):
    entries = load_resolutions(path)
    entry = {'finding': finding, 'answer': answer, 'by': by, 'evidence': evidence,
             'at': at or now_utc()}
    _check_resolution(entry, len(entries) + 1)
    entries.append(entry)
    payload = {'schema': SCHEMA_RESOLUTIONS, 'resolutions': entries}
    Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return entry


def latest_resolutions(entries):
    """The last answer recorded for each finding."""
    latest = {}
    for entry in entries:
        latest[entry['finding']] = entry
    return latest
