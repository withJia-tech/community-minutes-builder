# Community Minutes Builder

[![CI](https://github.com/withJia-tech/community-minutes-builder/actions/workflows/ci.yml/badge.svg)](https://github.com/withJia-tech/community-minutes-builder/actions/workflows/ci.yml)

Committee minutes are written by volunteer secretaries who take turns, each
using their own AI account. This project gives every secretary the same
standard in one file they load into their own AI, so the minutes read the
same whoever writes them.

> **Volunteer secretary?** You don't need anything on this page.
> 1. Go to the [get page](https://withjia-tech.github.io/community-minutes-builder/get.html) and follow the steps.
> 2. Each month, follow the [volunteer guide](docs/volunteer-guide.md).

## For builders: maturity at a glance

| Area | Where it stands | Evidence |
|---|---|---|
| Status | Developer preview. Forum files for CCC and CCMC; more committees next | [Roadmap](#roadmap) |
| Tests | Tests run on every pull request and on main, on Python 3.10 to 3.12 | [`tests/`](tests/), [CI](.github/workflows/ci.yml) |
| Rules vs AI | Validation rules live in scripts that give the same answer every time. The AI drafts and calls them; it never decides a pass | [`scripts/`](skills/ccc-minutes-builder/scripts/), [how the checks work](docs/developer.md#checks-included-today) |
| Guardrails | Claude Code hooks refuse to call a file final while questions, comments or unreadable content remain | [Enforcement hooks](docs/developer.md#enforcement-hooks-the-harness-blocks-the-wrong-action) |
| Evals | Plugin eval cases (for example, a final with an open comment must be refused), plus scoring for agenda placement and attendance-sheet reading on held-out minutes | [`evals/`](plugins/ccc-minutes-builder/evals/), [`tools/`](tools/) |
| Portability | The same rules for any chat assistant, generated from the skill; CI fails if they drift | [`portable/`](portable/) |
| Honest gaps | Chat assistants other than Claude get the rules but no checks. A browser checker is planned | [Roadmap](#roadmap) |

Full list of files, controls and evaluations: [`docs/reference.md`](docs/reference.md).

## The problem

**Style drift.** Each secretary prompts their own AI in their own way, so the
minutes read differently from month to month. Committee minutes have a fixed
structure and governance (attendance categories, agency sections, matters
arising), so the drift shows.

**Manual re-checking.** Someone hand-edits the sections and hand-checks
names, dates, figures and carried-forward items every time. Because the job
comes round rarely, each secretary is relearning it.

## The fix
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

## How volunteers use it

Two routes, both on the [get page](https://withjia-tech.github.io/community-minutes-builder/get.html):

| Route | What the volunteer does | Checks |
|---|---|---|
| Claude app (start here) | Uploads one file once, then attaches the meeting papers and pastes one request | Run inside the chat |
| Any other AI | Attaches one instructions file and the papers, pastes the same request | None yet: the secretary reviews the AI's gap table |

Claude Code users install the plugin instead: see
[Install](docs/developer.md#install).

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
  the scripts don't run, so those volunteers review the AI's gap table
  themselves. A browser checker is on the roadmap.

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
