# House style

## Naming

- **Presenters are named as recorded on the attendance sheet**, not as the
  previous minutes named them. Officers rotate; the sheet is the record of
  who was in the room. Where a name is struck through and replaced by hand,
  the replacement is the presenter.
- **State handovers explicitly** when an agency changes representative:
  *"Mr X formally took over from Mr Y as the Town Council representative to
  the constituency."* This matters to members who will deal with them.
- **One representative present is sufficient.** If an agency's report was
  tabled, write *"Mr X shared…"* plainly. Never append a note about who did
  or did not sign the sheet — that is the drafter's private reconciliation
  problem, not part of the record.
- **Appointment before name** on first mention in a sentence where the
  appointment carries weight: *"Assistant Secretary, Mr A B, proposed…"*,
  *"Adviser, Mr C D, asked…"*.
- Do not carry honorific guesses. If a handwritten name's title or spelling
  is uncertain, ask.

### Canonical name and title register

Before drafting, create one working register from the current attendance
sheet, official notes and any approved committee profile. Record each person's
canonical name, allowed title or committee role, confirmed aliases and the
source location. Current official evidence overrides an older roster. A
previous-minute spelling is not authority when the current record differs.

Check the completed document in both directions:

- every name in the attendance block appears once in the correct category;
- every person named in the body uses a canonical spelling;
- the first substantive mention uses an approved title or committee role;
- no title is upgraded, translated or inferred from general knowledge; and
- an apparent misspelling of a proper noun is flagged, never silently fixed.

When using `scripts/lint_minutes.py --profile`, supply a JSON profile such as:

```json
{
  "term_replacements": {
    "Citizens Consultative Committee": "Citizens' Consultative Committee"
  },
  "people": [
    {
      "name": "Example Name",
      "titles": ["Assistant Secretary"],
      "aliases": ["Exmaple Name"]
    }
  ],
  "action_tags": ["AGENCY-A", "AGENCY-B"]
}
```

`action_tags` lists the agency or office tags that appear in the action
column. When a row's action column carries a tag that the row text never
mentions, the linter warns that it was probably carried over from last month.
There is no built-in list, because agencies differ by committee: leave the key
out and the check is off. A ready-to-copy file is in
`examples/committee-profile.example.json`.

Replace the example values with approved evidence. Treat aliases as spellings
that must not appear in the final document, not as permission to rewrite a
name without review.

## Concerns and follow-ups: four parts

When a member or resident raises a concern, the row records four things, in
this order, each taken from the record:

1. **Who raised it**: the member by appointment and name, or "a resident"
   when the source does not name them.
2. **The concern**, in their terms, with the place or group affected.
3. **The agency's response**, attributed to the agency (and the officer, if
   recorded).
4. **The agreed follow-up**: who owes what, and by when if a date was given.

A part the record does not give is `[TBC]`, never inferred. If no follow-up
was agreed, do not invent one. A safety concern is never cut for length.

> A resident raised a safety concern that the walkway lights near Block 210
> do not work at night. HDB will repair the walkway lights within two weeks.

## National policy discussions

A national policy item (a ministry consultation, for example) draws many
overlapping views. Synthesis is allowed here, and only here:

- Group views into themes: *"Several members noted that…"*, *"Members also
  raised…"*.
- Every figure, attribution and commitment inside a theme is still checked
  against the record.
- Name a member only where the record attributes the view to them.
- Keep a dissenting or minority view if it was recorded.
- Never invent a consensus, a position or a recommendation the meeting did
  not reach. *"Members discussed"* is not *"members agreed"*.

## Tone

- Past tense, third person, no adjectives of approval.
- Report what was said, not whether it was good. *"Chairman noted that the
  tour was well put together, and thanked the volunteers"* records the
  Chairman's assessment; it does not offer the secretariat's.
- Resolve pronouns to names where a reader outside the meeting would guess.
- Expand an acronym on first use in the document, then use it freely.
- Keep the standing boilerplate items (conflict-of-interest reminders,
  annex pointers) verbatim from the previous minutes. They are not
  drafting opportunities.

## Numbers and dates

- Dates in full: *8 August 2026*, not *8/8/26*.
- Money with the currency symbol and two decimals where the source has them.
- Where a figure is approximate in the source, say so: *"some 1,000 pieces
  of feedback"*.

## The closing item

The final numbered item records the adjournment and the next meeting. Check
three things every time, because all three drift:

1. The **adjournment time** — comes from the drafter, never the deck.
2. The **next meeting date** — usually the same weekday-of-month pattern,
   but confirm against the deck's closing slide.
3. The **venue** — do not assume it repeats. A venue change is easy to miss
   and embarrassing to get wrong.
