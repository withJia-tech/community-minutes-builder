"""Deterministic facts in a sentence of minutes.

Reconciliation compares these between the original and the edited sentence.
Nothing here guesses: each fact is found by a fixed pattern, so the same text
always gives the same facts.

  figures   amounts, percentages, dates, times, plain numbers, number words
  agencies  2-5 letter acronyms (HDB, LTA) plus the profile's action tags
  people    a title followed by a capitalised name, plus profile names/aliases
  pointers  "refer to", "slide deck", "slide 4", "Annex B"
  markers   [TBC] and the linter's other placeholders
  roles     cue words for a concern, an agency response, a decision, a
            commitment and a safety issue (the profile can add cues)

Standard library only, so the browser demo can run it under Pyodide.
"""
from collections import Counter
from dataclasses import dataclass, field
import re

MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
          'September', 'October', 'November', 'December')
_MONTH = r'(?:%s)' % '|'.join(MONTHS)
_MONTH_ALONE = r'(?:%s)' % '|'.join(m for m in MONTHS if m != 'May')  # "may" is usually a verb

FIGURE_PATTERNS = [
    ('date', r'\b\d{1,2}(?:st|nd|rd|th)?\s+%s,?\s+\d{4}\b' % _MONTH),
    ('date', r'\b%s\s+\d{1,2},?\s+\d{4}\b' % _MONTH),
    ('date', r'\b%s\s+\d{4}\b' % _MONTH),
    ('date', r'\b\d{1,2}/\d{1,2}/\d{2,4}\b'),
    ('date', r'\b%s\b' % _MONTH_ALONE),
    ('time', r'\b\d{1,2}(?:[.:]\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)(?![a-z])'),
    ('time', r'\b\d{4}\s*hrs\b'),
    ('amount', r'(?:S\$|\$|SGD\s?)\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:k|m|million|billion|thousand)\b)?'),
    ('percent', r'\b\d+(?:\.\d+)?\s?(?:%|per\s?cent\b|percent\b)'),
    ('number', r'\b\d+(?:[.,]\d+)*\b'),
    ('number', r'\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|'
               r'fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|'
               r'sixty|seventy|eighty|ninety|hundred|thousand|million|half|twice|once|double)\b'),
]
NUMBER_WORDS = {w: str(n) for n, w in enumerate(
    'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen '
    'fifteen sixteen seventeen eighteen nineteen twenty'.split())}
NUMBER_WORDS.update({'thirty': '30', 'forty': '40', 'fifty': '50', 'sixty': '60', 'seventy': '70',
                     'eighty': '80', 'ninety': '90', 'twice': '2x', 'once': '1x', 'double': '2x'})

TITLES = r'(?:Assoc\s+Prof|Prof|Dr|Mr|Mrs|Ms|Mdm|Miss|Er|Ar|Cllr)'
HONORIFICS = {'mr', 'mrs', 'ms', 'mdm', 'miss', 'dr', 'prof', 'assoc prof', 'er', 'ar', 'cllr'}


def is_honorific(title):
    return ' '.join(str(title).split()).rstrip('.').casefold() in HONORIFICS


def title_conflicts(title, allowed):
    """True when `title` is not among the approved titles of the same kind.

    A register may list honorifics (Mr, Mdm), committee roles (Chairman,
    Treasurer) or both. An honorific is judged only against honorifics and a
    role only against roles, so a register that lists only roles never
    blocks a correct "Mr"."""
    if not title or not allowed:
        return False
    kind = is_honorific(title)
    same_kind = [' '.join(str(a).split()).casefold() for a in allowed if is_honorific(a) == kind]
    return bool(same_kind) and ' '.join(str(title).split()).casefold() not in same_kind
PERSON = re.compile(r'\b(%s)\.?\s+((?:[A-Z][a-z\'’-]+)(?:\s+(?:bin|binte|bte|s/o|d/o|[A-Z][a-z\'’-]+)){0,3})'
                    % TITLES)
ACRONYM = re.compile(r'\b[A-Z]{2,5}s?\b')
NOT_AGENCIES = {'TBC', 'TBD', 'AM', 'PM', 'NA', 'OK', 'AOB', 'FYI', 'ETA'}

POINTERS = [r'\b(?:please\s+)?refer\s+to\b', r'\bslide\s*deck\b', r'\bdeck\s+slide\s+\d+\b',
            r'\bslides?\s+\d+(?:\s*(?:-|–|to)\s*\d+)?\b', r'\bannex\s+[A-Z0-9]+\b',
            r'\bappendix\s+[A-Z0-9]+\b', r'\bsee\s+attached\b', r'\b(?:as\s+)?attached\b']

ROLE_CUES = {
    'concern': [r'\bconcerns?\b', r'\braised\b', r'\basked\b', r'\bcomplain\w*', r'\bhighlighted\b',
                r'\bworried\b', r'\bfeedback\b'],
    'response': [r'\breported\b', r'\bshared\b', r'\bupdated\b', r'\bexplained\b', r'\bsaid\b',
                 r'\bnoted\b', r'\baccording to\b', r'\bpresented\b', r'\binformed\b', r'\breplied\b',
                 r'\bclarified\b'],
    'decision': [r'\bagreed\b', r'\bdecided\b', r'\bapproved\b', r'\bresolved\b', r'\bendorsed\b',
                 r'\bconfirmed\b'],
    'commitment': [r'\bwill\b', r'\bfollow(?:ing)?[\s-]up\b', r'\bundertook\b', r'\bcommitted\b',
                   r'\bpromised\b'],
    'safety': [r'\bsafety\b', r'\bunsafe\b', r'\binjur\w*', r'\baccidents?\b', r'\bhazard\w*',
               r'\bfire\b', r'\bdanger\w*'],
}
ROLE_WORDS = {'concern': 'a concern', 'response': 'an agency response', 'decision': 'a decision',
              'commitment': 'a commitment', 'safety': 'a safety issue'}
NEGATION = re.compile(r"\b(?:not|no|never|cannot|without|unable|n't)\b", re.I)

STOPWORDS = set('''a an the and or of to in on at by for from with that this these those is are was
were be been being it its as into than then there their they them he she his her we our you your
i not no will would shall should can could may might do does did has have had which who whom whose
what when where while about after before over under up down out also more most other some such only
own same so too very just but if because until per please information all any each both via'''.split())

ABBREVIATIONS = re.compile(r'\b(?:Mr|Mrs|Ms|Mdm|Dr|Prof|Er|St|No|Blk|Ave|Rd|e\.g|i\.e|etc|vs|approx)\.$')
SPLIT = re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9“"(\[])')


def sentences(paragraph):
    """Split a paragraph into sentences. A nested-table line ('a | b') is one unit."""
    paragraph = ' '.join(paragraph.split())
    if not paragraph:
        return []
    if ' | ' in paragraph:
        return [paragraph]
    out = []
    for part in SPLIT.split(paragraph):
        if out and ABBREVIATIONS.search(out[-1]):
            out[-1] += ' ' + part
        else:
            out.append(part)
    return [p.strip() for p in out if p.strip()]


def normalise(text):
    return ' '.join(text.split()).casefold()


def _canon(kind, raw):
    value = ' '.join(raw.split()).casefold()
    if kind == 'amount':
        value = re.sub(r'^(?:s\$|sgd\s?)', '$', value).replace(',', '').replace(' ', '')
    elif kind == 'percent':
        value = re.sub(r'\s?(?:per\s?cent|percent)$', '%', value).replace(' ', '')
    elif kind == 'time':
        value = value.replace('.', ':').replace(' ', '')
        value = re.sub(r'(a|p):?m:?$', r'\1m', value)
    elif kind == 'number':
        value = NUMBER_WORDS.get(value, value.replace(',', ''))
    elif kind == 'date':
        value = re.sub(r'(\d)(?:st|nd|rd|th)', r'\1', value).replace(',', '')
    return value


@dataclass
class Facts:
    figures: Counter = field(default_factory=Counter)    # (kind, value) -> count
    agencies: Counter = field(default_factory=Counter)
    people: Counter = field(default_factory=Counter)     # 'Mr Daniel Koh' -> count
    pointers: Counter = field(default_factory=Counter)
    markers: list = field(default_factory=list)
    roles: set = field(default_factory=set)
    negations: int = 0
    raw: dict = field(default_factory=dict)              # (kind, value) -> text as written
    spans: list = field(default_factory=list)            # character spans of every fact

    def checkable(self):
        """True when the sentence states something a source must support."""
        return bool(self.figures or self.agencies or self.people)


class Extractor:
    """Fact extraction, extended by a committee profile when one is given."""

    def __init__(self, profile=None):
        profile = profile or {}
        self.agencies = {t.strip() for t in profile.get('action_tags', []) + profile.get('agencies', [])
                         if isinstance(t, str) and t.strip()}
        self.register = {}   # lower-cased name -> (canonical name, titles, approved?)
        for person in profile.get('people', []):
            if not isinstance(person, dict) or not person.get('name'):
                continue
            titles = tuple(person.get('titles', []))
            self.register[person['name'].casefold()] = (person['name'], titles, True)
            for alias in person.get('aliases', []):
                self.register.setdefault(alias.casefold(), (person['name'], titles, False))
        self.has_register = bool(self.register)
        extra = profile.get('role_cues', {}) if isinstance(profile.get('role_cues'), dict) else {}
        self.cues = {role: [re.compile(p, re.I) for p in ROLE_CUES[role]] +
                     [re.compile(r'\b%s\b' % re.escape(w), re.I) for w in extra.get(role, [])]
                     for role in ROLE_CUES}
        self.pointer_res = [re.compile(p, re.I) for p in POINTERS]
        # Month names stay case-sensitive so "march" or "august" as ordinary words are not dates.
        self.figure_res = [(k, re.compile(p, 0 if k == 'date' else re.I)) for k, p in FIGURE_PATTERNS]
        self.names_re = None
        if self.register:
            names = sorted({n for n in self.register}, key=len, reverse=True)
            self.names_re = re.compile(r'\b(%s)\b' % '|'.join(re.escape(n) for n in names), re.I)

    # -- people --------------------------------------------------------------------------

    def name_status(self, person):
        """'approved', 'alias' (a known wrong spelling), 'unknown', or 'no_register'."""
        if not self.has_register:
            return 'no_register'
        match = PERSON.fullmatch(person)
        title, name = (match.group(1), match.group(2)) if match else ('', person)
        entry = self.register.get(name.casefold())
        if entry is None:
            return 'unknown'
        canonical, titles, approved = entry
        if not approved:
            return 'alias'
        if title_conflicts(title, titles):
            return 'wrong_title'
        return 'approved'

    # -- extraction ----------------------------------------------------------------------

    def extract(self, sentence, marker_finder=None):
        f = Facts()
        taken = []

        def free(a, b):
            return not any(a < y and x < b for x, y in taken)

        for match in PERSON.finditer(sentence):
            name = '%s %s' % (match.group(1), match.group(2))
            f.people[name] += 1
            taken.append(match.span())
        if self.names_re:
            for match in self.names_re.finditer(sentence):
                if free(*match.span()):
                    f.people[match.group(0)] += 1
                    taken.append(match.span())
        for regex in self.pointer_res:
            for match in regex.finditer(sentence):
                if free(*match.span()):
                    f.pointers[normalise(match.group(0)).replace('please ', '')] += 1
                    taken.append(match.span())
        for kind, regex in self.figure_res:
            for match in regex.finditer(sentence):
                if free(*match.span()):
                    key = (kind, _canon(kind, match.group(0)))
                    f.figures[key] += 1
                    f.raw.setdefault(key, match.group(0))
                    taken.append(match.span())
        for match in ACRONYM.finditer(sentence):
            word = match.group(0)
            word = word[:-1] if word.endswith('s') and word[:-1].isupper() and len(word) > 2 else word
            if word not in NOT_AGENCIES and free(*match.span()):
                f.agencies[word] += 1
                taken.append(match.span())
        for tag in self.agencies:
            for match in re.finditer(r'\b%s\b' % re.escape(tag), sentence):
                if free(*match.span()):
                    f.agencies[tag] += 1
                    taken.append(match.span())
        if marker_finder:
            f.markers = list(marker_finder(sentence))
        lowered = sentence.casefold()
        f.roles = {role for role, regexes in self.cues.items() if any(r.search(lowered) for r in regexes)}
        f.negations = len(NEGATION.findall(sentence))
        f.spans = sorted(taken)
        return f

    def tokens(self, sentence, facts=None):
        """Content words for similarity: no names, agencies, figures, pointers or stopwords."""
        facts = facts or self.extract(sentence)
        text, last = [], 0
        for a, b in facts.spans:
            if a >= last:
                text.append(sentence[last:a])
                last = b
        text.append(sentence[last:])
        out = set()
        for word in re.findall(r"[A-Za-z][A-Za-z'’-]*", ' '.join(text)):
            if word.isupper() and len(word) <= 5:
                continue
            w = word.casefold().strip("'’-")
            if len(w) < 2 or w in STOPWORDS or w.capitalize() in MONTHS:
                continue
            if len(w) > 4 and w.endswith('s') and not w.endswith('ss'):
                w = w[:-1]
            out.add(w)
        return out


def dice(a, b):
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return 2 * len(a & b) / (len(a) + len(b))


def edit_distance(a, b):
    """Damerau-Levenshtein (optimal string alignment) distance."""
    prev2, prev = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if prev2 is not None and i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[len(b)]


def describe(counter, raw=None):
    """Human-readable list of facts, in the order they were written."""
    out = []
    for key, count in counter.items():
        text = raw.get(key, key[1]) if raw and isinstance(key, tuple) else (key[1] if isinstance(key, tuple) else key)
        out.extend([text] * count)
    return ', '.join(out) if out else 'nothing'
