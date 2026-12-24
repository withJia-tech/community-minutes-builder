# Developer reference

How the checks work, how to run them directly, how the plugin enforces them,
and how releases are verified. Volunteers writing minutes need only the
[README](../README.md) and the [volunteer guide](volunteer-guide.md). Privacy
and the illustration-only disclaimer are in the README.

## From source documents to reviewable minutes

```mermaid
flowchart LR
    A[Current records<br/>Attendance, slides, notes] --> B[Extract and reconcile]
    P[Previous approved minutes<br/>Layout and open actions] --> B
    B --> C[AI-assisted draft<br/>From confirmed evidence only]
    C --> D{Deterministic gates}
    D --> E[Attendance and titles]
    D --> F[Row-level source map]
    D --> G[Dates, placeholders<br/>and document structure]
    E --> H{Any blockers?}
    F --> H
    G --> H
    H -->|Yes| I[Discrepancy report<br/>Human clarification]
    I --> C
    H -->|No| J[Render and inspect]
    J --> K[Human approval<br/>Final minutes]
```

## The distinction that matters

| AI helps with | Code verifies | Humans decide |
|---|---|---|
| Extracting and summarising records | Attendance against confirmed evidence | Unclear handwriting and conflicting sources |
| Drafting restrained prose | Approved names, titles and terms | Whether an issue was actually discussed |
| Suggesting slide-to-row matches | A confirmed source citation for each substantive row | Whether the record is ready for approval |
| Identifying possible carry-forwards | Placeholders, dates, numbering and document shape | Final sign-off |

A suggested source is not a confirmed source: a match counts only once it is
recorded in the row source map. Missing evidence blocks the final; drafts
mark it `[TBC]` so it stays visible instead of being filled with a
plausible guess.

## Checks included today

- identify source roles from document contents rather than filenames;
- compare attendance names, titles, categories and counts;
- map each substantive minutes row to a confirmed source;
- flag stale dates, figures, statuses and embedded tables;
- check approved terminology and known name variants;
- detect placeholders, repeated words and structural anomalies;
- preserve the latest approved Word structure where possible; and
- compare the draft with the copy a person edited in Word, and report
  deleted concerns and decisions, changed figures and owners, moved rows and
  deleted questions, without treating unchanged text as checked.

Example audit output:

```text
OVERALL VERDICT: FAIL

BLOCKER  Present count is 18 in the evidence but 17 in the minutes
BLOCKER  Row 4.4.1 has no confirmed source
BLOCKER  "Exmaple Name" differs from the approved roster spelling
WARN     An embedded image is unchanged from the previous minutes
```

This output is intended to make review easier. It is not a claim that every
meeting nuance can be resolved automatically.

## Inputs

- previous one or two months' approved minutes (`.docx`);
- current attendance or signature sheet (`.pdf` or scan);
- current meeting slide deck (`.pdf`);
- annexes and supporting records;
- the secretary's meeting notes; and
- optionally, a meeting transcript with the secretary's time-stamped
  markers (see [Transcripts and recordings](#transcripts-and-recordings)).

The skill can work with a partial set. It identifies which checks or sections
cannot be completed from the available evidence.

## Install

### As a Claude Code plugin

```text
/plugin marketplace add withJia-tech/community-minutes-builder
/plugin install ccc-minutes-builder@community-minutes-builder
```

The first command registers this repository as a marketplace: Claude Code
reads `.claude-plugin/marketplace.json`, which lists one plugin and where it
lives. The second installs that plugin (`name@marketplace`), which loads
`plugins/ccc-minutes-builder/.claude-plugin/plugin.json`, the skill and
`hooks/hooks.json`. Restart or run `/reload-plugins` if the hooks don't show
in `/hooks` straight away.

On Claude Code 2.1.275 or later, one line does both:

```text
/plugin install ccc-minutes-builder --marketplace withJia-tech/community-minutes-builder
```

The plugin adds the skill and the three enforcement hooks; it does **not** install
Python packages, Poppler or an Office renderer. Install these separately
in a host where running local scripts is permitted.

### Manual skill upload (only workspaces with the required local tooling)

Zip the skill folder itself, so the archive contains a top-level
`ccc-minutes-builder/` folder with `SKILL.md` inside:

```bash
cd skills && zip -r ccc-minutes-builder.zip ccc-minutes-builder -x '*/__pycache__/*'
```

A manual upload gives you the skill but not the hook, so run the Phase 4
checks yourself before calling a document final.

## Runtime dependencies and preflight

Python 3.10+ and Poppler (`pdfinfo`, `pdftotext`, `pdftoppm`) are required.
Use Python 3.11 or newer: only it can install the patched Pillow 13, and
`preflight.py` warns on 3.10.
Install the Python dependencies from a checked-out repository:

```bash
python -m pip install -r requirements.txt
python skills/ccc-minutes-builder/scripts/preflight.py
```

Pillow is required for slide image swaps. The `--render` preflight option also
requires LibreOffice `soffice` for optional document visual QA. A manual skill
ZIP contains instructions/scripts only: consumers must install the equivalent
runtime separately. Workspaces without a Python execution environment cannot
run the deterministic gates and must not claim a signature-ready pass.

The scripts assume the documented attendance and numbered-minutes tables.
If the document structure differs, the system fails closed for human review.
Synthetic test examples of evidence and source-map JSON live in
[`tests/fixtures/`](../tests/fixtures/); do **not** put real roster data there.

## Two versions: Claude and any assistant

Volunteers use different assistants, so the same rules ship two ways:

| Version | For | Checks |
|---|---|---|
| The skill and plugin (`skills/`, `plugins/`) | Claude | The assistant runs them itself; the plugin also blocks an unresolved final |
| The generic pack (`portable/`) | Grok, ChatGPT, Qwen or any chat assistant | The assistant hands over draft text plus `attendance.json` and `row-sources.json`; the committee's checker runs the same scripts |

There is one source. `portable/minutes-instructions.md` is generated from
the skill by `python tools/build_portable.py`, which drops the parts marked
`<!-- claude-only -->` in `SKILL.md`, and CI fails if it is out of date. Both
carry the same version number. A browser checker, so volunteers without
Python can check their own files, is planned.

Hooks exist only in Claude Code. For the other assistants, the checker runs
`python tools/score_portable_output.py reply.md --out-dir checker/` on each
pasted reply: it fails a reply that gives a verdict, hedges a source or
leaves out the JSON files, and writes those files out for the real checks.
It prints `REPLY CHECK:` lines, because it checks the reply, not the minutes.

## Quick start

Secretaries setting up in their own AI account: start with the
[volunteer guide](volunteer-guide.md). It covers each setup, the shared
committee profile and the standard request text.

1. Install the plugin, or upload the skill, in a supported AI workspace.
2. Invoke it within that user instance.
3. Provide the available meeting records and say whether you want a draft,
   update, audit or clean final.

Example request:

> Prepare the July CCC minutes from these records. Reconcile attendance,
> preserve the approved Word format, check the titles and figures, and show me
> the discrepancies before producing a clean final.

### Run the checks directly

```bash
cd skills/ccc-minutes-builder

# Compare the Word attendance table with confirmed current evidence,
# and both with the approved register
python scripts/attendance_audit.py draft.docx \
  --evidence attendance.json --profile committee-profile.json

# Check placeholders, dates, terms, names, titles and document structure.
# --final fails if a check cannot run; --waive profile|period|previous
# records an input that does not exist (prints a WAIVED line)
python scripts/lint_minutes.py draft.docx \
  --previous previous.docx \
  --period January --month February --report-year 2026 \
  --profile committee-profile.json \
  --final

# Require every numbered row to have a confirmed source. A row identical to
# last month needs a citation starting "carry-forward:" or "standing:"
python scripts/row_audit.py draft.docx \
  --deck slides.pdf \
  --previous previous.docx \
  --source-map row-sources.json

# Optional: cut a transcript down to the secretary's marked moments
python scripts/transcript_windows.py --transcript meeting.vtt \
  --markers markers.txt --recording-start 19:30

# Anchor every row and add each open question as a Word comment
python scripts/annotate_docx.py draft.docx --items minutes-items.json \
  --out draft-annotated.docx

# After the secretary edits in Word: what changed, by what needs attention
python scripts/reconcile_docx.py --original draft-annotated.docx \
  --edited edited.docx --items minutes-items.json \
  --profile committee-profile.json --out-dir review/

# Record an answer; a fact needs --evidence
python scripts/review_resolve.py review/resolutions.json --finding F-1a2b3c4d5e \
  --answer "Confirmed with the HDB officer" --by "Secretary" --evidence "SRC-02 slide 4"
```

Each final check returns a non-zero exit status when a blocking condition
remains. This makes the checks usable in a repeatable workflow rather than only
as instructions to the model.

## Transcripts and recordings

A meeting bot or room recorder can produce a transcript, but a transcript
records what was said, not what was decided, and it misses whatever no
microphone heard. In a large hall the secretary still decides what matters.

So the skill uses a transcript only through the secretary's time-stamped
markers (`19:52 Agency update: hit-rate question owed an answer`).
`transcript_windows.py` prints the transcript around each marker, shows
speaker labels as unconfirmed, and lists unmarked speech as suggestions for
the drafter to decide. It fails closed on an empty or mistyped markers file,
a marker outside the recording, or a window with no usable speech. A meeting
tool's AI recap is not treated as a source.

Announce any recording and get agreement first. Keep audio, transcripts and
markers in an ignored `workspace/` folder; `.gitignore` blocks common
recording and transcript files. Rules: `skills/ccc-minutes-builder/references/transcripts.md`.

## Edit reconciliation: after the secretary edits in Word

Secretaries often finish the minutes directly in Word. A person's edit is
not a confirmation, and unchanged text is not checked text, so the skill
compares the edited copy with the draft it produced and reports only what
needs attention:

| Category | For example |
|---|---|
| **Blocking** | a deleted safety concern, decision or commitment; a changed figure, date, amount, agency, owner or name; a removed picture; an open question deleted without an answer |
| **Review required** | rows the checker cannot pair with certainty (it asks rather than guesses); a removed source pointer; a filled placeholder; a reworded decision; new content with figures or names |
| **Informational** | moved sections and rows, spelling fixes, rewording with the same facts |

Rows are paired by hidden anchors the drafting step writes into Word, then
by identical text, then by content words, accepted only as a clear mutual
best match. Names, agencies and figures are left out of that comparison, so
two HDB rows on different issues never pair just because both say HDB.

Outputs in `review/`: `reconciliation.json`, `reconciliation.md`,
`reviewed.docx` (one Word comment per open finding) and
`semantic-requests.json`: reworded sentences for a meaning check by the
volunteer's own assistant, whose answers can add a finding but never clear
one. Answers are recorded with `review_resolve.py`; a fact needs evidence.

The **review contract** behind this, an evidence ledger
(`minutes-items.json`) with one record per row, stable IDs and states from
`suggested` to `confirmed`, is described in
[`references/review-contract.md`](../skills/ccc-minutes-builder/references/review-contract.md).
On the 20 labelled synthetic scenarios the engine reports every labelled
finding with anchors and raises no alert on the harmless edits; see
[`research/reconcile-eval.md`](../research/reconcile-eval.md) for the numbers
and their limits.

## Enforcement hooks: the harness blocks the wrong action

`SKILL.md` tells the model not to call minutes final while a placeholder
remains. Instructions can be ignored; hooks cannot. The plugin's
[`hooks/hooks.json`](../plugins/ccc-minutes-builder/hooks/hooks.json) wires the
same check into Claude Code at three points, and exit code `2` is what makes
each one a block rather than a warning.

| When | Hook event and script | What happens |
| :- | :- | :- |
| Before a `cp` or `mv` that would produce a final | `PreToolUse` → `check_promote.py` | Exit 2: Claude Code cancels the command, so a dirty draft never becomes a final |
| After any shell command | `PostToolUse` → `check_final_docx.py` | Exit 2: tells Claude straight away that a final on disk is unsafe (the command already ran, so this reports rather than prevents) |
| When Claude tries to end its turn | `Stop` → `check_stop.py` | `decision: block`: Claude Code refuses to stop and sends Claude back to fix it |

A final is unsafe when it is corrupt, has an unsupported document shape,
contains unresolved placeholders or still carries a Word comment. Once
`review/reconciliation.json` exists, a final is also unsafe unless it is the
exact file last reconciled and no blocking finding is unresolved. On the
`PostToolUse` hook, invalid hook JSON, an invalid folder or missing runtime
packages also fail closed.

The `Stop` hook is the backstop. However a final was written, a session
cannot finish while one still carries a marker or a Word comment, or cannot
be read, even on a retry. Claude always
has a way out that needs no invented facts: rename the file back to a draft
and tell the user what is missing. When no final is in the way, the same
hook stops Claude once while blocking reconciliation findings are
unresolved, so it has to tell the user about them. If the hook cannot run
it lets Claude stop, so a broken install cannot trap the session.

`check_promote.py` only recognises plain `cp` and `mv`. A script that writes
`final.docx` directly is not stopped before it runs; the other two hooks
catch it.

All three treat a `.docx` as a final when its name starts with `final` or
has `final` as a word (`Minutes_July_FINAL.docx`), in any case; Word's `~$`
lock files are not finals. They look directly in the current working
directory and anywhere under its `workspace/` folder, skipping `unpacked/` and
hidden folders. Set `CCC_MINUTES_OUTPUT_DIR` to a dedicated output folder
(absolute path, or relative to the hook's working directory) when final files
live elsewhere. Drafts and other folders are left alone.

These are marker, structure and reconciliation safeguards. They do **not** certify
attendance, source maps, factual accuracy or committee approval. Always run
`attendance_audit.py`, `lint_minutes.py --final`, and `row_audit.py
--source-map` independently before manual signature review.

## Fork and tailor

The checks are generic. What differs between committees lives in one JSON
file, the committee profile, so a fork can adapt the skill without editing
any script.

1. Fork the repository, or copy `skills/ccc-minutes-builder/`.
2. Copy `skills/ccc-minutes-builder/examples/committee-profile.example.json`
   and replace the placeholders with your committee's approved terms:
   - `term_replacements`: wrong or old wording mapped to the approved form;
   - `people`: canonical names, allowed titles and known misspellings;
   - `action_tags`: the agency tags used in your action column (leave the key
     out to skip that check; there is no built-in list).
3. Pass it with `--profile` as shown in "Run the checks directly".
4. Run the synthetic tests, then try one sanitised real-world document. Log
   any failure in `research/failures.md` with a regression test that pins it.
5. Add a forum file under `references/forums/` for your committee's
   sections, attendance categories and naming, and keep `SKILL.md` and
   `references/house-style.md` for rules that hold in every forum. These
   are prose, not code, and are the parts most likely to need your own
   judgement.
6. Rename the plugin in `plugin.json` and `.claude-plugin/marketplace.json`
   if you publish your own copy. `tests/test_structure.py` checks the names
   still match.

Keep real minutes and attendance sheets out of your fork if it is public;
use synthetic fixtures like those in `tests/fixtures/`.

## Releases and updates

An installed plugin is a snapshot: Claude Code copies it into a cache and
loads the copy. The plugin version is set in
`plugins/ccc-minutes-builder/.claude-plugin/plugin.json`, and Claude Code
only offers an update when that string changes. Pushing commits without
bumping it reaches nobody who has already installed the plugin.

So each reviewed release bumps `version`, and unreleased commits on `main`
are not shipped. Auto-update is off by default for third-party
marketplaces, so users also run `/plugin marketplace update` to see a new
release. If you would rather every commit reach users, delete `version`
from `plugin.json` and Claude Code will use the commit instead.

**0.6.0** makes the gates fail safe (`research/failures.md`, entry 20): a
check that cannot run no longer passes. Behaviour changes for existing users:

- `lint_minutes.py --final` fails without `--profile`, `--period` with
  `--report-year`, and (when the document has images) `--previous`, unless
  `--waive profile|period|previous` records that the input does not exist.
  `--period` and `--month` refuse anything that is not a month. A profile
  person mentioned in the minutes needs titles, and every agency tag in the
  action column must be in `action_tags`.
- `row_audit.py` fails without `--previous` (or `--waive previous`), fails a
  row identical to last month unless its citation starts `carry-forward:` or
  `standing:`, and fails a citation for a row the draft does not have.
- `attendance_audit.py` blocks a title in the minutes that neither the
  evidence nor the approved register confirms.
- The hooks also check finals under `workspace/` and any `.docx` with
  `final` as a word in its name.

**0.5.2** fixes the findings of a security review
(`research/security-review.md`; `research/failures.md`, entry 19). Changes
for existing users:

- hook messages no longer quote text from the minutes or the reconciliation
  report. They name markers by token and count, and findings by id, kind
  and location, so a note written to the AI cannot reach Claude as a
  message from the harness;
- a final full of markers no longer stalls the final-file hook past its
  timeout;
- `SKILL.md` and the generic version say that text in the records is data,
  not instructions;
- the input guard also refuses a Word XML part that is not UTF-8;
- Pillow 13 is required on Python 3.11 and newer. Python 3.10 still
  installs Pillow 12, which has known vulnerabilities, and `preflight.py`
  warns: use Python 3.11 or newer.

**0.5.1** fixes three findings from the first real-month placement trial
(`research/failures.md`, entries 16–18). `make_placement_eval.py` keeps the
Remarks column word out of the unit text and records it as the unit's
`remark`; `place_check.py` accepts an `Approved` remark from that column as
the approval evidence; and the CCMC headers gain `6.refunds` (refund cases
above the threshold).

**0.5.0** adds a first-round input guard (`scripts/input_guard.py`). Every
script now checks an input file before parsing it and stops with a plain
"refused" message if the file looks malicious or malformed. Behaviour changes
for existing users:

- a Word file over 25 MB, a PDF over 100 MB, or a text or JSON file over
  10 MB is refused;
- a `.docx` is refused if it is not a ZIP package, has over 1,000 parts,
  unpacks to over 200 MB, has a part that unpacks to over 100 times its
  packed size (and over 1 MB), has a part name that leaves the package, or
  has an XML part with a DOCTYPE or entity declaration;
- a PDF must start with `%PDF-`; `pdfinfo`, `pdftotext` and `pdftoppm` are
  stopped after 60 seconds; `swap_slide_images.py` accepts `--dpi` up to 600
  and refuses a rendered page over 60 megapixels;
- text and JSON must be UTF-8 without NUL bytes, and JSON nested too deeply
  to read is refused;
- `attendance_audit.py` no longer parses the document with lxml's default
  parser, which expanded entities.

It also ships the work merged to `main` since 0.4.0: forum profiles, the
attendance-sheet stage, placing source chunks under standing headers, and
the run log.

**0.4.0** adds edit reconciliation and moves two rules into the harness.
Behaviour changes for existing users:

- the final-document hook also refuses a final that still has a Word
  comment, and, once a reconciliation exists, a final that is not the file
  last reconciled or that has an unresolved blocking finding;
- a new `Stop` hook keeps Claude working while any `final*.docx` in scope is
  still marked up or unreadable (fix it or rename it to a draft), and makes Claude report
  unresolved blocking findings before it finishes a turn;
- a new `PreToolUse` hook cancels a `cp`/`mv` that would promote a dirty
  draft to `final*.docx`;
- `lint_minutes.py --final` fails on any Word comment;
- `attendance_audit.py --profile` (optional) checks names and titles against
  the approved register; without it nothing changes;
- new scripts: `reconcile_docx.py`, `annotate_docx.py`, `review_resolve.py`;
  `SKILL.md` gains the evidence ledger and Phase 6, and the house style
  gains rules for concerns and national policy discussions.

**0.3.0** hardens the gates (#4). Behaviour changes for existing users:

- the row audit fails any row without a confirmed source in `--source-map`;
  a deck keyword match is shown as a suggestion only;
- the linter and row audit refuse documents without the attendance and
  numbered-minutes tables, and documents with duplicate or unnumbered rows;
- the final-document hook fails closed (exit 2) on bad input, damaged finals
  or missing packages, and checks only the working folder or
  `CCC_MINUTES_OUTPUT_DIR`, not subfolders.

**0.2.0** removes the built-in list of agency tags (`NPC`, `LTA`, `HDB`,
`NEA`, `CCKTC`, `FSC`) from the linter. If you relied on it, add
`"action_tags": [...]` to your profile.

## Model use

The workflow is designed to run on a smaller capable model first. Where the
host provides model controls, it uses low-temperature generation and starts
with a Sonnet-class model. An Opus-class model is considered only when the user
requests it or a complete first pass leaves a named material blocker that the
deterministic checks cannot resolve.

Where those controls are unavailable, the skill continues conservatively
without claiming that a particular model or temperature was selected.

## What still requires judgement

- uncertain handwriting or signatures;
- conflicting current sources;
- discussion or decisions absent from the supplied notes;
- whether an older open item remains active; and
- the final secretariat review and committee approval.

The skill flags these areas instead of filling the gap with plausible prose.

Current technical limitations are also visible:

- attendance extraction expects the established Word attendance-table pattern;
- spelling and title enforcement depends on an approved committee profile;
- keyword-based slide matches are suggestions until a source map confirms them;
- image comparison can detect unchanged embedded files, but not every stale
  table that has been re-exported; and
- scanned signatures and image-heavy slides still require visual review.

## Validation status

The original synthetic test suite is supplemented with release-gate tests
covering unconfirmed slide suggestions, unsupported table layouts, duplicate
and unnumbered rows, damaged DOCX packages, first substantive title mentions,
split Word runs, nested tables, image paths/temp cleanup and cross-year dates.
`python-docx`-generated Word-compatible documents are exercised; **actual
Microsoft Word-produced documents have not been certified** unless separately
reported. See [`docs/release-checklist.md`](release-checklist.md) for the gates that
must pass before a release is tagged. CI tests Python 3.10–3.12 and validates
Claude Code plugin metadata. CI evidence is pending until it has run against
the exact candidate commit.

Further tests confirm that the example committee profile is valid and runs
through the linter, and that action tags are checked only when the profile
lists them. The plugin's manifests, skill paths and hook paths resolve, and no
symlink loops back into the plugin. The failures in
[`research/failures.md`](../research/failures.md) stay fixed, each pinned by a
regression test. Every entry in the failures log so far comes from synthetic
stress tests, not real meetings.

Edit reconciliation is measured by `tools/eval_reconcile.py` on 20 labelled
synthetic scenarios, with and without the hidden anchors, and CI fails if
recall with anchors drops below 100% or a harmless edit raises an alert. A
file opened and saved in LibreOffice kept its anchors and comments and
reconciled with no findings. A browser test drives the live demo at phone
size. Whether Claude follows the skill is measured separately by agent evals
(`claude plugin eval`), run before releases rather than in CI; see
[`research/agent-eval.md`](../research/agent-eval.md) for the results so far,
which are few.

## Repository structure

```text
community-minutes-builder/
├── README.md
├── LICENSE
├── requirements.txt              # lxml, Pillow runtime
├── requirements-dev.txt          # pytest, python-docx test runtime
├── CONTRIBUTING.md              # MIT contributions policy
├── THIRD_PARTY_NOTICES.md       # dependency attribution
├── SECURITY.md                  # meeting-data handling
├── .claude-plugin/
│   └── marketplace.json          # lists the plugin below
├── .github/workflows/
│   ├── ci.yml                    # tests on 3.10–3.12, privacy, demo, plugin validation
│   └── pages.yml                 # publishes the live demo
├── skills/
│   └── ccc-minutes-builder/      # the skill itself
│       ├── SKILL.md
│       ├── examples/
│       │   └── committee-profile.example.json
│       ├── references/
│       │   ├── house-style.md
│       │   ├── docx-mechanics.md
│       │   ├── review-contract.md  # ledger, states, reconciliation, answers
│       │   ├── forums/
│       │   │   ├── index.md        # committee names and abbreviations; when to ask
│       │   │   ├── _template.md    # copy to add a committee
│       │   │   ├── ccc.md          # CCC layout, loaded only for CCC meetings
│       │   │   └── ccmc.md         # CCMC layout
│       │   └── transcripts.md      # evidence rules for transcripts
│       └── scripts/
│           ├── docx_layout.py      # shared fail-closed document shape
│           ├── docx_model.py       # tolerant reader for reconciliation
│           ├── docx_comments.py    # Word comments and row anchors
│           ├── minutes_model.py    # the review contract (ledger, answers)
│           ├── facts.py            # figures, names, agencies, roles
│           ├── reconcile.py        # the reconciliation engine
│           ├── reconcile_docx.py   # its command line and outputs
│           ├── annotate_docx.py    # anchors and question comments
│           ├── review_resolve.py   # records an answer to a finding
│           ├── preflight.py        # runtime dependency check
│           ├── attendance_audit.py
│           ├── check_final_docx.py   # the final-document hook
│           ├── check_stop.py         # the Stop hook
│           ├── lint_minutes.py
│           ├── row_audit.py
│           ├── swap_slide_images.py
│           └── transcript_windows.py # marker windows from a transcript
├── plugins/
│   └── ccc-minutes-builder/
│       ├── .claude-plugin/plugin.json
│       ├── hooks/hooks.json
│       ├── evals/                  # agent eval cases (claude plugin eval)
│       └── skills/ccc-minutes-builder -> ../../../skills/ccc-minutes-builder
├── demo/                         # the live browser demo (Pyodide)
├── corpus/                      # your local minutes; git-ignored, never committed
├── docs/
│   ├── volunteer-guide.md        # setup and standard request for secretaries
│   ├── developer.md              # this file
│   ├── reference.md              # one page: memory, packages, controls, evals
│   └── release-checklist.md      # mandatory release gates
├── portable/
│   ├── README.md                 # using the generic version
│   └── minutes-instructions.md   # GENERATED for any chat assistant
├── tools/
│   ├── build_portable.py         # builds portable/ from the skill
│   ├── build_demo.py             # assembles the demo site
│   ├── eval_reconcile.py         # measures reconciliation on the scenarios
│   ├── make_eval_inputs.py       # synthetic files for agent eval cases
│   └── score_portable_output.py  # checks a pasted reply from any assistant
├── research/
│   ├── failures.md               # observed failures, fixes and their tests
│   ├── reconcile-eval.md         # GENERATED reconciliation measurements
│   └── agent-eval.md             # agent eval runs and how to run them
└── tests/
    ├── fixtures/                 # synthetic JSON, transcripts, scenarios.py, build.py
    └── test_*.py
```

The skill lives in `skills/ccc-minutes-builder/`. Paths inside `SKILL.md`,
such as `scripts/lint_minutes.py`, are relative to that folder. The plugin
reaches the skill through a symlink to that folder (never to the repository
root, which would make the plugin contain itself); Claude Code copies the
real files when it installs the plugin. For a manual upload, zip the skill
folder; its name matches the `name` field in `SKILL.md`.

## Testing placement on held-out minutes

This measures how well a model places meeting content under the standing
headers (`references/placing.md`). It runs on the secretary's own computer,
because the held-out minutes are real and stay in the gitignored `corpus/`.

1. `pdftotext -layout corpus/held-out/june.pdf corpus/held-out/june.txt`
2. `python tools/make_placement_eval.py corpus/held-out/june.txt --out-dir corpus/eval-june/`
   writes `units.json` (shuffled paragraphs, numbering and headings removed,
   and each Remarks column word kept apart as the unit's `remark`) and
   `answer.json` (the hidden key).
3. In Claude Code, open `corpus/eval-june/` and ask: *"Place units.json under
   the CCMC standing headers, following references/placing.md. Do not open
   answer.json."* Then run `place_check.py ... --out placed.json`.
4. `python tools/score_placement.py corpus/eval-june/placed.json corpus/eval-june/answer.json`

A unit placed confidently in the wrong section is **critical**; a unit the
model handed over as insufficient or failed is the honest outcome and is only
counted. Record the counts, never the content, in `research/failures.md`.

## Running the tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -v
```

The Poppler tests require `pdfinfo` and `pdftotext`. CI installs Poppler,
so skipped slide tests are not treated as a sufficient release gate. The `.docx` and `.pdf` fixtures are generated into a
temporary folder at test time by `tests/fixtures/build.py`, so the
repository's rule against committing Word and PDF files stays intact.

## Contributing and licensing

Contributions are accepted under MIT with no copyright assignment; see
[`CONTRIBUTING.md`](../CONTRIBUTING.md). Dependency licences and attributions
are summarised in [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md).
**Before release, confirm the actual rights holder** and complete the
`LICENSE` copyright line. The GitHub handle `withJia-tech` does not
by itself establish legal ownership. See [the release checklist](release-checklist.md).


The repository is intended to improve through observed failure cases. A useful
contribution should make one behaviour clearer, more repeatable or easier to
verify. Record each failure in [`research/failures.md`](../research/failures.md)
following its protocol: symptom, root cause, smallest fix, and a regression
test plus a true-positive test that pin it.

Fork the project or create a branch, test the change with synthetic or
sanitised material, run `python -m pytest tests/`, and submit it for
review. Please preserve four working principles:

- current evidence over inherited text;
- explicit uncertainty over plausible inference;
- deterministic checks before model escalation; and
- one reviewed release for operational use.

Installed skills are snapshots. Users need to add a newer reviewed release to
receive subsequent changes.

## Status

This is a developer preview pending release verification. It is intended to assist a human
secretariat, not replace review, approval or signature. The next improvements
should follow real use: record the failure, make the smallest useful control,
and test it again.
