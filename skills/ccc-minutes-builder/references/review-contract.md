# Review contract and edit reconciliation

Read this when you write the evidence ledger (Phase 1), when a secretary has
edited the draft in Word (Phase 6), or when you record an answer to a finding.

The rule underneath everything here: **a human edit is not a confirmation, and
unchanged text is not checked text.** Only evidence with a named confirmer
confirms anything.

## The evidence ledger: `minutes-items.json`

One record per minutes row, kept apart from the prose (schema `cmb.items/1`).
The Word file holds the words; a hidden bookmark `cmb_I-0001` in the row's
number cell ties the row to its record. `scripts/minutes_model.py` reads and
writes it and refuses anything outside these rules.

```json
{"schema": "cmb.items/1", "items": [{
  "id": "I-0005", "section": "3", "order": 5, "number": "3.2",
  "text": "Housing. …",
  "raised_by": "A resident", "concern": "walkway lights do not work at night",
  "response": "HDB will repair within two weeks", "decision": "",
  "action_owner": "HDB", "deadline": "",
  "evidence": [{"source": "SRC-02", "location": "slide 4", "status": "confirmed",
                "confirmed_by": "Secretary", "confirmed_at": "2026-10-01T00:00:00Z"}],
  "status": "confirmed", "annotations": [], "history": []}]}
```

- `id` is assigned once (`I-0001`, `I-0002`, …) and never recomputed, even when
  rows are renumbered or moved.
- Evidence is `suggested` (a keyword hit or an AI proposal; it never counts) or
  `confirmed` (needs `confirmed_by`).

### States

| State | Meaning |
|---|---|
| `suggested` | Proposed by a keyword or the AI; not yet in the draft as fact |
| `unverified` | In the draft, with no confirmed evidence (the default) |
| `confirmed` | Has confirmed evidence and a named confirmer |
| `changed` | A fact changed after confirmation; its evidence is demoted to `suggested` |
| `review_required` | An open question or a finding is attached |
| `resolved` | Every question has a recorded answer and who gave it |

Nothing moves an item to `confirmed` without confirmed evidence, and no
reconciliation step ever does it.

## Reconciling a Word edit

```bash
python scripts/reconcile_docx.py --original draft.docx --edited edited.docx \
  --items minutes-items.json --profile committee-profile.json --out-dir review/
```

Rows are paired by anchor, then identical text, then similar content words.
A similarity pair is accepted only when each row is the other's clear best
match; names, agencies and figures are left out of the comparison so two HDB
rows on different issues never pair just because both say HDB. Anything still
ambiguous is an **uncertain match**: the checker asks rather than guesses.

Outputs in `review/`: `reconciliation.json` (schema `cmb.reconcile/1`),
`reconciliation.md`, `reviewed.docx` (one Word comment per open finding,
starting `CMB B1:` or `CMB R1:`), `semantic-requests.json`, and
`minutes-items.next.json` (the ledger carried forward, with history).
Exit 1 while any blocking finding is unresolved.

### What each finding means

| Category | Kinds |
|---|---|
| **Blocking** | a deleted sentence or row that recorded a concern, decision, commitment or safety issue (`sentence_deleted`, `item_deleted`); a changed figure, date, amount or agency (`fact_changed`); a changed action owner (`owner_changed`); a name changed to one not in the approved register (`name_changed`); a removed picture (`image_removed`); a changed attendance list; a skipped item number; a damaged table (`structure_error`); an open question deleted without an answer (`annotation_deleted`) |
| **Review required** | an uncertain match; other deleted sentences; a removed source pointer (`source_removed`); a placeholder filled in (`marker_resolved`); a sentence that no longer reads as a decision or commitment (`role_changed`); a "not" added or removed, or a meaning check that says the meaning changed (`meaning_changed`); added content with figures, names or agencies; a replaced or added picture; a name change when there is no register; a question answered in a Word reply (`annotation_answered`) or marked Done with no answer |
| **Informational** | a moved section or row; a sentence moved to another row; a row split or merged with nothing lost; a one-word spelling change; punctuation only; a rewording with the same facts (`wording_changed`) |

Separately, the report lists rows that are **still unverified**: no change
needed review, but the ledger does not show them confirmed. Without a ledger,
every such row counts as unverified.

## Meaning checks with your own assistant

Reworded sentences go to `semantic-requests.json` with instructions. Paste it
into your assistant, save its answer as `semantic-judgements.json`:

```json
{"schema": "cmb.semantic/1", "judgements": [
  {"id": "S-1a2b3c4d5e", "same_meaning": false, "explanation": "'fell' became 'stayed level'"}]}
```

and run the reconciliation again with `--semantic semantic-judgements.json`.
A `false` adds a review finding. A `true` changes nothing: a meaning check can
never clear or lower a finding the checker found itself.

## Recording answers

```bash
python scripts/review_resolve.py review/resolutions.json --finding F-1a2b3c4d5e \
  --answer "Confirmed with the HDB officer" --by "Secretary" \
  --evidence "SRC-02 slide 4" --reconciliation review/reconciliation.json
```

Answers are appended, never rewritten. A finding about a fact needs
`--evidence`; without it the answer is not recorded. Without the
reconciliation report (beside `resolutions.json`, or passed with
`--reconciliation`) the script cannot tell a fact from anything else, so it
then refuses any answer without `--evidence`. Pass the file back with
`--resolutions` and the finding shows as resolved. An answer typed into a
Word reply is only a proposal until it is recorded this way.

The final-document hook does not trust the report's own `resolution_status`:
a blocking finding counts as resolved only when `review/resolutions.json`
answers it, with evidence for a fact. Limits: someone who edits
`reconciliation.json` to delete a finding, or writes a false entry into
`resolutions.json` by hand, is not caught; the second at least leaves a
named, dated record.
