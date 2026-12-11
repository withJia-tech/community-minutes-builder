# Community Minutes Builder

Committee minutes are written by volunteer secretaries who take turns, each
in a personal capacity and each with their own AI subscription. There is no
shared organisational account where one approved tool could sit for
everyone. This repository gives every volunteer the same standard in a file
they load into their own AI.

## The problem

**Style drift.** Each secretary prompts their own AI in their own way, so the
minutes read differently from month to month. Committee minutes have a fixed
structure and governance (attendance categories, agency sections, matters
arising), so the drift shows.

**Manual re-checking.** Someone hand-edits the sections and hand-checks
names, dates, figures and carried-forward items every time. Because the job
comes round rarely, each secretary is relearning it.

## The fix
**Get the minutes builder:**
<https://withjia-tech.github.io/community-minutes-builder/get.html> is the one
link to send volunteers. It has three doors (Claude Code, the Claude app, any
other AI), each with its download and three steps.

This is a developer-preview implementation of evidence and formatting gates.
A script `PASS` is not committee approval, and unsupported Word layouts are
blocked rather than being mistaken for clean records.

A portable skill. The shared standard travels with the file, not with an
organisation account. It does two jobs:

1. **Consistency.** The house style and the committee's structure are written
   down once, so every volunteer's AI drafts the same way. Rules that hold for
   every committee live in the core; each kind of committee (CCC, CCMC, RN and
   so on) gets its own short forum file for its layout.
2. **Checking.** Scripts, not the AI, check attendance, names and titles,
   dates, figures, carried-forward items, placeholders and the Word layout,
   and compare the secretary's Word edits with the draft. A check that fails
   blocks the final.

```mermaid
flowchart LR
    A[Records<br/>attendance, slides, notes] --> B[AI drafts<br/>from the records only]
    P[Last month's minutes<br/>layout, open actions] --> B
    B --> C{Scripts check}
    C -->|gaps| D[Questions for the secretary<br/>marked TBC]
    D --> B
    C -->|clean| E[Secretary reviews<br/>committee approves]
```

## Which version you use

| You use | Load | Checking you get today |
|---|---|---|
| Claude Code | the plugin (below) | The AI runs every check, and hooks refuse a final that still has open questions |
| Claude app or web, with skills | the `skills/ccc-minutes-builder` folder as a ZIP | The AI runs the checks where code execution is available; no hooks |
| ChatGPT, Gemini, Grok, Qwen or another chat assistant | [`portable/minutes-instructions.md`](portable/minutes-instructions.md), attached to each chat | Same drafting rules. The checks run only when someone with Python runs them on your files (see the gap below) |

Start with the [volunteer guide](docs/volunteer-guide.md). It covers set-up,
the shared committee profile and the standard request text.

Claude Code install:

```text
/plugin marketplace add withJia-tech/community-minutes-builder
/plugin install ccc-minutes-builder@community-minutes-builder
```

## What AI does and does not do here

- **The AI drafts; the scripts check; people decide.** A script `PASS` is not
  approval. The secretary reviews and the committee approves.
- **Consistency comes from the file, not the model.** Nobody can control
  another volunteer's model, version or settings. The skill is written to hold
  up on a smaller model, and the checks give the same answer whichever model
  wrote the draft.
- **Nothing is trained.** The skill's rules and examples shape the output each
  time it runs. It does not learn from your meetings, and one committee's
  wording must not leak into another's minutes.
- **The AI is kept to the records.** Anything the records don't say is marked
  `[TBC]` and asked, never filled with a plausible guess.
- **Size has a cost.** The portable file is long (about 7,000 tokens), too long
  for some assistants' saved-instructions box, so attach it to each chat.
- **The gap: chat assistants can't run the checks.** Without code execution,
  the scripts don't run, so those volunteers still depend on someone with
  Python. A browser checker is on the roadmap.

## Roadmap

| | |
|---|---|
| **Now** | A Claude-based prototype: the skill, scripts, hooks and evals. Core rules separated from per-committee forum files. |
| **Next** | Generalise across committees and secretariats: more forum files, a held-out evaluation on committees and secretariats the skill has not seen, and a check that examples don't leak into output. |
| **Later** | Model- and tool-agnostic: a browser checker (the [live demo](https://withjia-tech.github.io/community-minutes-builder/) already runs the real reconciliation script in the browser) so volunteers on any assistant get the same checks with no install and no upload. |

## Privacy and affiliation

This is an **independent, unofficial** community project. It is not
affiliated with, endorsed by, sponsored by, or approved by any CCC,
grassroots organisation, government agency, or AI model provider.
Official minutes require authorised review and approval. The skill is not
an automated approval authority and does not replace secretariat review.

Do not commit real minutes, attendance sheets, signatures, personal data or
other meeting records to this public repository. Keep them in
[`corpus/`](corpus/README.md), which git ignores. See
[`SECURITY.md`](SECURITY.md). Each volunteer remains responsible for applying
their organisation's information-handling rules to what they give their own
AI.

**Examples are illustrations only.** Every name, block, address, figure and
meeting in this repository's examples, forum files, fixtures and demo is
invented. Public agencies (for example HDB, NEA or a Town Council) appear only
as illustrative roles, not as records of anything they said or did. The
examples are written from scratch, never adapted from real minutes, and any
resemblance to real minutes, people or meetings is coincidental.

## For developers

[`docs/reference.md`](docs/reference.md) is a one-page list of the memory,
packages, controls and evaluations the skill uses. [`docs/developer.md`](docs/developer.md) covers how the checks work, running
them directly, the enforcement hooks, edit reconciliation, transcripts,
tailoring for your committee, releases, validation and the repository
layout. Contributions: [`CONTRIBUTING.md`](CONTRIBUTING.md). Licence: MIT.
