# One-page reference: memory, packages, controls and evaluations

What the skill keeps, ships, enforces and measures. The AI itself has no
memory: nothing carries between meetings inside the model. All continuity
lives in files the secretary keeps, so it can be inspected.

## 1. Memory: state kept in files

| File | Holds | Who keeps it |
|---|---|---|
| `committee-profile.json` | Approved names, titles, aliases, terms, agency tags | One keeper per committee, shared privately |
| Previous approved minutes | Structure, standing wording, open actions; never evidence that something recurred | The secretariat |
| `minutes-items.json` | One record per row: stable ID, source and location, *suggested* or *confirmed* | Written by the AI, confirmed by the secretary |
| `draft-annotated.docx` | Hidden anchors tying each row to its ledger ID; open questions as Word comments | The draft the secretary edits from |
| `review/reconciliation.json`, `review/resolutions.json` | Findings on the secretary's Word edits; each answer with who gave it and the evidence | Written by the scripts |

All of these are git-ignored.

## 2. Agent packages

| Package | For | Contains |
|---|---|---|
| Skill (`skills/ccc-minutes-builder`) | Claude with skills | `SKILL.md`, references, forum files and register, checking scripts |
| Claude Code plugin (`plugins/ccc-minutes-builder`) | Claude Code | The skill plus three enforcement hooks |
| Portable pack (`portable/minutes-instructions.md`) | Any chat assistant | The same rules, generated from the skill; CI fails if stale |
| Live demo (`demo/`) | Anyone with a browser | The real reconciliation script on invented meetings |

## 3. Controls and guardrails

**Rules the AI follows** (`SKILL.md`, `references/`): only the supplied
records are sources, and a meeting tool's AI recap is not one; anything
unknown is `[TBC]` and asked; gated items (proposer and seconder, times,
uncertain names, recording consent) are always asked; filenames are never
trusted; an unknown or ambiguous committee gets a question.

**Checks the scripts run** (non-zero exit blocks a final):

| Script | Checks |
|---|---|
| `attendance_audit.py` | Names, categories and counts against confirmed evidence and the profile |
| `lint_minutes.py` | Placeholders, stale dates, terms, titles, numbering, document shape |
| `row_audit.py` | Every numbered row has a confirmed source |
| `transcript_windows.py` | Only the secretary's marked moments of a transcript feed the draft |
| `reconcile_docx.py`, `review_resolve.py` | What the secretary changed in Word; answers to facts need evidence |

**Hooks** (Claude Code only): `check_promote.py` refuses to copy or move a
dirty draft to `final*.docx`; `check_final_docx.py` blocks a final with
markers, comments or open findings; `check_stop.py` stops Claude ending its
turn while a final is unsafe.

**Repository guardrails**: `.gitignore` keeps real records, transcripts and
`corpus/` out of git; CI checks those ignore rules; tests require the
illustration-only disclaimer on every forum file and allow nothing but
folder markers in `corpus/`.

## 4. Evaluations

| Evaluation | Measures | Where it runs |
|---|---|---|
| Script tests (`tests/`) | Each rule does what it says, on synthetic meetings | CI, Python 3.10 to 3.12 |
| `tools/eval_reconcile.py` | Reconciliation on 20 labelled scenarios; fails if recall with anchors drops below 100% or a harmless edit raises an alert | CI |
| Agent evals (`plugins/ccc-minutes-builder/evals/`) | Whether Claude follows the skill: deleted safety concern, missing figure, harmless move, evidence for answers, final with an open comment | A maintainer's machine, before a release (`claude plugin eval`) |
| `tools/leak_check.py` | Whether output copies 8+ words or a figure from an example (forum file examples, or real minutes in `corpus/exemplars/`) that this meeting's own records don't contain; standing wording is allowed | CI tests; run on drafts during evaluation |
| `tools/eval_split.py`, `tools/score_heldout.py` | Held-out evaluation on real minutes in `corpus/`: split by committee type and secretariat, unseen committee types run zero-shot; FAIL on any invented figure or leak | Your machine; see `research/heldout-eval.md` |
| `tools/score_portable_output.py` | Whether a chat assistant's reply kept to the rules: no verdict of its own, no hedged sources, both JSON files present | The committee's checker |

## Known gaps

- Agent evals have had one smoke run; the shell-based cases have not run yet
  (see `research/agent-eval.md`).
- The held-out evaluation is built but has not been run on real minutes yet.
- Chat assistants without code execution cannot run the checks; a browser
  checker is on the roadmap.
