# Placing notes, a transcript or a summary under the standing headers

Read this when the drafter gives you meeting content to sort into the
minutes: their notes, a transcript from a recording, or an AI recap. The
point is to save them copying each paragraph to the right section by hand,
while never guessing on their behalf. You propose; the rules decide; the
drafter settles whatever the rules cannot.

## Step 1: cut the source into units

```bash
python scripts/source_units.py meeting.vtt --out units.json      # transcript
python scripts/source_units.py notes.txt --kind notes --out units.json
python scripts/source_units.py recap.txt --kind summary --out units.json
```

A unit is one transcript cue, or one paragraph or bullet of notes, with an
id (`U-001`) and its time range or line numbers. Claude cannot take an audio
file; transcribe the recording first, ideally on the drafter's own computer
so a restricted recording never leaves it.

## Step 2: propose a placement for every unit

Load the forum's headers file (for example
`references/forums/ccmc.headers.json`). Write `placements.json`:

```json
{
  "schema": "cmb.place/1",
  "forum": "ccmc",
  "items": [
    {"id": "P-01", "units": ["U-003"], "section": "2", "remark": "Info",
     "reason": "adoption of the last minutes",
     "fields": {"proposer": "Benjamin Tan", "seconder": "Chloe Ng"},
     "quote": "proposed by Mr Benjamin Tan, seconded by Ms Chloe Ng"}
  ],
  "skipped": [{"units": ["U-009"], "why": "pleasantry"}]
}
```

- Group neighbouring units that make one point into one item.
- `section` is a section id from the headers file, or `"none"` when nothing
  fits. Never force a fit.
- If a second section could also fit, list it in `alt_sections`. The
  drafter decides; do not pick for them.
- `fields`: the fields that section requires, each **copied word for word**
  from the units. Leave a field out when the source does not give it. The
  check names what is missing; it is not yours to fill.
- `quote`: up to 12 words, copied exactly, that show the point is there.
- `remark`: one the section allows. `Approved` also needs an `approval`
  field quoting the words that show the approval, unless a cited unit
  already carries `"remark": "Approved"` from the source's Remarks column
  (CCMC minutes record approvals there); that column is the evidence.
- Every unit goes in exactly one item or in `skipped` with a reason. Skip
  only what is not meeting business: pleasantries, procedural lines,
  acknowledgements, false starts.

## Step 3: run the check, and show the result as it is

```bash
python scripts/place_check.py placements.json --units units.json \
  --headers references/forums/ccmc.headers.json --out placed.json
```

| Outcome | Meaning | Who acts |
|---|---|---|
| placed | rules met, values and quote found in the source | nobody; goes to the ledger |
| placed, unverified | from a summary, so there is no transcript to check against | drafter confirms |
| insufficient | the section fits but a field is missing ("no seconder") | drafter supplies it or marks it [TBC] |
| failed | no section, two sections, a wrong remark, or words not in the source | drafter places it |

Show the drafter the insufficient, failed and unverified items, and any
unit not accounted for. Never rewrite a failed item to make it pass: a value
that is not in the source stays out.

## Writing the placed points

When drafting from a placed item, keep the speaker's intent and stay close
to the words they used. Write in reported speech and the passive voice
("Members were reminded that..."). Attribute by role. Drop fillers and
repetition; do not add anything the units do not say.
