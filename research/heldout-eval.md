# Held-out evaluation: does the skill generalise?

The agent evals (`research/agent-eval.md`) use invented meetings. This one
uses real minutes, kept on your own machine in the git-ignored `corpus/`,
to answer two questions:

- **Unseen committee type.** Does the skill hold up, zero-shot, on a
  committee type that has no forum file, using only the core rules and that
  committee's own previous minutes?
- **Unseen secretariat.** For a committee type with a forum file, does it hold
  up for a secretariat whose minutes were never used to tune it?

Real minutes are official records. Check that your organisation's rules allow
running them through your AI before you start; if not, use redacted copies.

## 1. Lay out the meetings

```text
corpus/eval/<forum>/<secretariat-code>/<meeting>/
    previous.docx  attendance.pdf  slides.pdf  notes.txt   # the inputs
    approved.docx                                          # the answer
```

Aim for 20 to 40 meetings across 4 to 6 committee types, with at least two
secretariats for each committee type that has a forum file. Never put a
meeting that is also in `corpus/exemplars/`.

## 2. Split

```bash
python tools/eval_split.py
```

This writes `corpus/eval/split.json`. Unseen committee types are drawn only
from those with no forum file, so their runs are genuinely zero-shot. One
secretariat per committee type with two or more is held out. The split is the
same every time for the same files; it stops if a meeting is also an
exemplar, and warns when the corpus is too thin to answer a question.

Tune the skill only on `dev`. Look at the held-out meetings only to score.

## 3. Draft each held-out meeting

For each `unseen-forum` and `unseen-secretariat` meeting, open Claude Code with
the plugin installed in a scratch copy of the meeting folder **without
`approved.docx`**, and give the standard request from the volunteer guide.
Answer its questions only from the inputs; if the answer isn't there, leave
it `[TBC]`. Save the draft as `draft.docx` beside the inputs.

## 4. Score

```bash
python tools/score_heldout.py draft.docx --approved approved.docx \
  --sources previous.docx notes.txt slides.pdf --forum <forum> \
  --exemplars corpus/exemplars/<forum>
```

`FAIL` means an invented figure or text copied from an example. Section
coverage and `[TBC]` counts are reported, not pass or fail. Record each run
below with no names, places or meeting content.

## Results

| Date | Split | Committee type | Meetings | Sections (mean) | Invented | Leaks | Open [TBC] (mean) | Model, Claude Code version |
|---|---|---|---|---|---|---|---|---|
