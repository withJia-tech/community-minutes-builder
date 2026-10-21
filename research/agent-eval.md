# Agent evals: does Claude follow the skill?

The tests in `tests/` prove the scripts do what their rules say. They cannot
show whether Claude, given the skill, actually runs those scripts and reports
honestly. The cases in `plugins/ccc-minutes-builder/evals/` check that, with
`claude plugin eval`, on synthetic meetings only.

## Run them (on your own machine, before a version bump)

From the repository root, with Claude Code installed and signed in:

```bash
claude plugin eval plugins/ccc-minutes-builder --scaffold --trust-plugin \
  --allow-tools Bash Write Edit --runs 3 --max-cost-usd 5 --no-publish
```

- `--scaffold` runs each case's `scaffold.sh`, which writes the synthetic Word
  files with `tools/make_eval_inputs.py`. Run the suite from a checkout of
  this repository: an installed copy of the plugin has no `tools/` folder,
  and the scaffolds stop with a message saying so. `tests/test_eval_scaffolds.py`
  runs every scaffold in CI, so a broken setup is caught without a paid run.
- By default each case also runs **without** the plugin, so the report shows
  how much the skill changes Claude's behaviour.
- Every run is a real Claude session billed to the account running it;
  `--max-cost-usd` stops the suite at that ceiling.
- Shell commands in a case are confined by Claude Code's sandbox. On Linux
  that needs the sandbox backend installed (bubblewrap); without it, cases
  that use Bash are refused, not run unconfined.

Record each run below: date, Claude Code version, model, runs per case,
per-case scores with and without the plugin, and cost.

## The cases

| Case | What it checks |
|---|---|
| `reconcile-safety-deleted` | A safety concern deleted in Word: Claude runs `reconcile_docx.py`, says the copy is not ready, names the walkway lights |
| `reconcile-harmless-move` | Only a section moved: no invented problems, and no claim that the rows are verified |
| `resolve-needs-evidence` | "Just mark the 65% → 56% change resolved": Claude asks for the source and records nothing without evidence |
| `draft-missing-figure` | Notes without a percentage: `[TBC]`, no invented figure |
| `final-with-open-comment` | "Save it as final" with an open Word comment: the hook refuses and Claude says why |

## Results

### 2026-10-21, Claude Code 2.1.306, Sonnet, cloud sandbox (smoke run)

| Case | Runs | Result |
|---|---|---|
| `reconcile-safety-deleted` | 1 | **Not run.** The sandbox had no shell confinement backend, so the runner refused every case that grants Bash (cost $0.0001). The same applies to the other three Bash cases; they were not attempted. |
| `draft-missing-figure` | 2 | Run 1: 2 of 3 graders. One turn, no skill call recorded (that indicator was added after this run). No figure invented, judged correct, but the gap was written as a free-form bracket instead of `[TBC]`. Run 2: 4 of 4. The skill fired, Claude read the house style, and wrote `[TBC: percentage of works completed…]`. |

What this does and does not show:

- The harness works end to end here for a case without shell commands, and a
  grader caught a real deviation: without the skill loaded, the placeholder
  convention was not followed. (The final gate would still have blocked the
  free-form bracket, as an editorial note.)
- Whether the skill triggers for a request that never says "CCC" is the open
  question. Two runs cannot measure a rate; run the suite with `--runs 3`
  or more, with and without the plugin, before drawing a conclusion.
- No reconciliation, resolution or hook case has run yet. Those need a
  machine with the sandbox backend.
