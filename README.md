# Community Minutes Builder

A polished draft is not necessarily an accurate record. Reusing last month's
minutes saves formatting time, but it also makes it easy to carry forward
outdated figures, attendance, titles and unresolved actions.

Community Minutes Builder is a public, forkable Claude Code skill
(`ccc-minutes-builder`) that combines AI-assisted drafting with
deterministic checks and human approval. Given the previous approved
minutes, current attendance sheet, meeting deck and secretary's notes, it
helps produce:

1. a formatted Word draft;
2. a discrepancy report; and
3. a row-by-row source audit.

This is a developer-preview implementation of evidence and formatting gates.
A script `PASS` is not committee approval, and unsupported Word layouts are
blocked rather than being mistaken for clean records.

## How it runs

The skill runs inside the user's supported AI workspace. Meeting records are
provided directly within that user instance, and the draft and audit are
returned there.

It is not a separate website or document portal. The project does not operate
an additional service for uploading meeting records or downloading completed
minutes. This repository holds the skill and its supporting checks.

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
- detect placeholders, repeated words and structural anomalies; and
- preserve the latest approved Word structure where possible.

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
- annexes and supporting records; and
- the secretary's meeting notes.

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
[`tests/fixtures/`](tests/fixtures/); do **not** put real roster data there.

## Quick start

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

# Compare the Word attendance table with confirmed current evidence
python scripts/attendance_audit.py draft.docx \
  --evidence attendance.json

# Check placeholders, dates, terms, names, titles and document structure
python scripts/lint_minutes.py draft.docx \
  --previous previous.docx \
  --period January --month February --report-year 2026 \
  --profile committee-profile.json \
  --final

# Require every numbered row to have a confirmed source
python scripts/row_audit.py draft.docx \
  --deck slides.pdf \
  --previous previous.docx \
  --source-map row-sources.json
```

Each final check returns a non-zero exit status when a blocking condition
remains. This makes the checks usable in a repeatable workflow rather than only
as instructions to the model.

## Enforcement hooks: the harness blocks the wrong action

`SKILL.md` tells the model not to call minutes final while a placeholder
remains. Instructions can be ignored; hooks cannot. The plugin's
[`hooks/hooks.json`](plugins/ccc-minutes-builder/hooks/hooks.json) wires the
same check into Claude Code at three points, and exit code `2` is what makes
each one a block rather than a warning.

| When | Hook event and script | What exit code 2 does |
| :- | :- | :- |
| Before a `cp` or `mv` that would produce `final*.docx` | `PreToolUse` → `check_promote.py` | Claude Code cancels the command, so a dirty draft never becomes a final |
| After any shell command | `PostToolUse` → `check_final_docx.py` | Tells Claude straight away that a final on disk is unsafe (the command already ran) |
| When Claude tries to end its turn | `Stop` → `check_stop.py` | Claude Code refuses to stop and sends Claude back to fix it |

The `Stop` hook is the backstop. However a final was written, a session
cannot finish while one still carries `[TBC]`, `[name of proposer]` or
another marker, or cannot be validated. Claude always has a way out that
needs no invented facts: rename the file back to a draft and tell the user
what is missing. If the gate itself cannot run, the first stop is blocked so
Claude reports it, and the next is allowed, so a broken install cannot trap
the session in a loop.

`check_promote.py` only recognises plain `cp` and `mv`. A script that writes
`final.docx` directly is not stopped before it runs; the other two hooks
catch it.

All three check `final*.docx` in the **current working directory only** by
default, including mixed-case filenames. Set `CCC_MINUTES_OUTPUT_DIR` to a
dedicated output folder (absolute path, or relative to the hook's working
directory) when final files live elsewhere. Drafts are left alone.

This is only a marker and structural safeguard. It does **not** certify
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
5. Edit `references/house-style.md` and the wording in `SKILL.md` to match
   your committee's naming, register and section order. These are prose,
   not code, and are the parts most likely to need your own judgement.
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

**0.4.0** turns the final-document check into a block. A `Stop` hook keeps
Claude working while any `final*.docx` in scope is unsafe to sign, and a
`PreToolUse` hook cancels a `cp`/`mv` that would promote a dirty draft to
final. If you leave a dirty final in your working folder, Claude will not end
its turn until it is fixed or renamed to a draft.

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
reported. See [`RELEASE_CHECKLIST.md`](RELEASE_CHECKLIST.md) for the gates that
must pass before a release is tagged. CI tests Python 3.10–3.12 and validates
Claude Code plugin metadata. CI evidence is pending until it has run against
the exact candidate commit.

Further tests confirm that the example committee profile is valid and runs
through the linter, and that action tags are checked only when the profile
lists them. The plugin's manifests, skill paths and hook paths resolve, and no
symlink loops back into the plugin. The failures in
[`research/failures.md`](research/failures.md) stay fixed, each pinned by a
regression test. Every entry in the failures log so far comes from synthetic
stress tests, not real meetings.

## Repository structure

```text
community-minutes-builder/
├── README.md
├── LICENSE
├── requirements.txt              # lxml, Pillow runtime
├── requirements-dev.txt          # pytest, python-docx test runtime
├── CONTRIBUTING.md              # MIT contributions policy
├── THIRD_PARTY_NOTICES.md       # dependency attribution
├── RELEASE_CHECKLIST.md         # mandatory release gates
├── SECURITY.md                  # meeting-data handling
├── .claude-plugin/
│   └── marketplace.json          # lists the plugin below
├── .github/workflows/ci.yml      # py_compile + pytest on Python 3.10–3.12
├── skills/
│   └── ccc-minutes-builder/      # the skill itself
│       ├── SKILL.md
│       ├── examples/
│       │   └── committee-profile.example.json
│       ├── references/
│       │   ├── house-style.md
│       │   └── docx-mechanics.md
│       └── scripts/
│           ├── docx_layout.py      # shared fail-closed document shape
│           ├── preflight.py        # runtime dependency check
│           ├── attendance_audit.py
│           ├── check_final_docx.py   # the Phase 4 hook
│           ├── lint_minutes.py
│           ├── row_audit.py
│           └── swap_slide_images.py
├── plugins/
│   └── ccc-minutes-builder/
│       ├── .claude-plugin/plugin.json
│       ├── hooks/hooks.json
│       └── skills/ccc-minutes-builder -> ../../../skills/ccc-minutes-builder
├── research/
│   └── failures.md               # observed failures, fixes and their tests
└── tests/
    ├── fixtures/                 # synthetic JSON + build.py (no binaries)
    ├── test_gates.py
    ├── test_hook.py
    └── test_structure.py
```

The skill lives in `skills/ccc-minutes-builder/`. Paths inside `SKILL.md`,
such as `scripts/lint_minutes.py`, are relative to that folder. The plugin
reaches the skill through a symlink to that folder (never to the repository
root, which would make the plugin contain itself); Claude Code copies the
real files when it installs the plugin. For a manual upload, zip the skill
folder; its name matches the `name` field in `SKILL.md`.

## Running the tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -v
```

The Poppler tests require `pdfinfo` and `pdftotext`. CI installs Poppler,
so skipped slide tests are not treated as a sufficient release gate. The `.docx` and `.pdf` fixtures are generated into a
temporary folder at test time by `tests/fixtures/build.py`, so the
repository's rule against committing Word and PDF files stays intact.

## Privacy and affiliation

This is an **independent, unofficial** community project. It is not
affiliated with, endorsed by, sponsored by, or approved by any CCC,
grassroots organisation, government agency, or AI model provider.
Official minutes require authorised review and approval. The skill is not
an automated approval authority and does not replace secretariat review.
Passing tests do not prove correctness on unseen formats, scans or meeting
scenarios.

Do not commit real minutes, attendance sheets, signatures, personal data or
other meeting records to this public repository. Use an ignored
`workspace/` directory for live inputs, unpacked DOCX packages, temporary
renderings and previews. See [`SECURITY.md`](SECURITY.md). Use synthetic or fully
sanitised fixtures for testing.

Users remain responsible for applying their organisation's information-
handling requirements within the AI workspace they choose.

## Contributing and licensing

Contributions are accepted under MIT with no copyright assignment; see
[`CONTRIBUTING.md`](CONTRIBUTING.md). Dependency licences and attributions
are summarised in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
**Before release, confirm the actual rights holder** and complete the
`LICENSE` copyright line. The GitHub handle `withJia-tech` does not
by itself establish legal ownership. See the release checklist.


The repository is intended to improve through observed failure cases. A useful
contribution should make one behaviour clearer, more repeatable or easier to
verify. Record each failure in [`research/failures.md`](research/failures.md)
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
