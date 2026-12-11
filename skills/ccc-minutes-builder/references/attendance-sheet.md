# Reading the attendance sheet

Read this when the drafter supplies a photo or scan of the signed attendance
sheet. Reading the sheet and deciding attendance are two separate steps. You
do the first. `scripts/attendance_match.py` does the second, so the rules
below are applied the same way every month, whatever model reads the photo.

## Step 1: record what is on each row, nothing more

Go row by row, top to bottom, page by page. Write `sheet-read.json`:

```json
{
  "schema": "cmb.sheet/1",
  "source": "SRC-01",
  "printed_rows_counted": 10,
  "rows": [
    {"page": 1, "row": 1, "section": "members", "name": "Alice Lim",
     "mark": "initials", "note": "AL"},
    {"page": 1, "row": 9, "section": "in_attendance", "title": "Insp",
     "name": "Ivan Seah", "mark": "initials", "note": "IS"},
    {"page": 1, "row": 11, "section": "members", "printed": false,
     "name": "Kelvin Ng", "mark": "signature", "note": "written in below the table"}
  ]
}
```

- `printed_rows_counted`: count the printed rows on the sheet separately
  from reading them. The script checks that the two agree, which catches a
  skipped or invented row.
- `row`: the printed number, or the next number after the last row for a
  line written in by hand.
- `section`: `members`, or `in_attendance` for agency and office
  representatives, from the sheet's own headings.
- `name` and `title`: exactly as printed. Never correct a spelling; the
  committee register does that.
- `printed: false`: for any name written in by hand.
- `note`: what you actually see, briefly ("AL", "looped signature", "two
  strokes, no letters").

`mark` is exactly one of these:

| Mark | Use it when |
|---|---|
| `initials` | letters you can read, in this row's signature cell |
| `signature` | a deliberate signature in this row's signature cell |
| `tick` | a deliberate check shape: a short stroke down, then a longer stroke up |
| `blank` | the cell is empty and clearly visible |
| `unclear` | a scribble, a dot, a short dash or stray line, a pen rest, or a mark that crosses into another row |
| `unreadable` | glare, blur, shadow, a fold or a cropped edge hides the cell |
| `struck` | the row's name or mark is crossed out |

Handwritten initials or a signature in a printed row's signature cell are
`initials` or `signature`. A name written in by hand, anywhere, is a row of
its own with `printed: false`.

When in doubt between two classes, choose the one lower in this table. A
mark only counts as a `tick` when its shape is clearly a tick: anything
smaller or less deliberate is `unclear`. A
mark that sits on the line between two rows makes **both** rows `unclear`.
An empty cell you cannot see clearly is `unreadable`, never `blank`. If the
photo is too poor to read several rows, say so and ask for a retake rather
than filling in a reading.

## Step 2: run the match

```bash
python scripts/attendance_match.py sheet-read.json \
  --profile committee-profile.json --out attendance.json
```

The script applies the committee's rules from the profile's `attendance`
block:

```json
"attendance": {
  "roster": ["Alice Lim", "Benjamin Tan"],
  "tick_counts": true,
  "blank_means_apologies": false
}
```

`roster` is the expected list of members. Leave `tick_counts` out until the
secretary has decided; until then every tick is flagged. Initials or a
signature on a printed row count as attendance. Everything else that is not
blank is flagged for the secretary.

## Step 3: show the flags, and record the secretary's answers

Show the `YOU MUST CONFIRM` list in the chat, as it is. Never resolve an item
yourself. Write the secretary's answers to `confirmations.json`, keyed by
row id, and run the match again with `--confirm confirmations.json`:

```json
{
  "p1r5": {"decision": "Present", "by": "Secretary"},
  "p1r11": {"decision": "In Attendance", "name": "Kelvin Ng", "by": "Secretary"}
}
```

`decision` is one of `Present`, `Absent with Apologies`, `In Attendance`,
`Absent` (not listed) or `Exclude` (not a person, such as a stray note).

`attendance.json` is written only when nothing is left to confirm. It feeds
the attendance block at the top of the minutes, and later
`attendance_audit.py`, which checks the draft against it.

## What this cannot catch

Someone initialling for an absent colleague looks like a real attendance.
No reading of the image can tell the difference, so do not claim to.
