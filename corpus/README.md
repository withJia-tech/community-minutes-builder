# corpus/ — your local minutes, never committed

This folder is where you keep real minutes for building and testing the
skill. **Git ignores everything in it** except this README, its `.gitignore`
and the empty-folder markers, so nothing you put here can be pushed to this
public repository. CI checks that it stays that way. Never use `git add -f`
here.

Real minutes are official records. Before you give any of them to an AI
(including for an eval run), check that your organisation's rules allow it.
If they don't, use redacted copies.

## Layout

```text
corpus/
├── exemplars/<forum>/                 # 2 to 3 approved minutes per committee type
└── eval/<forum>/<secretariat>/        # the evaluation set
```

`<forum>` is one folder per committee type in
`skills/ccc-minutes-builder/references/forums/index.md`: `ccc`, `ccmc`,
`c2e`, `rn`, `rn-council`, `rc`, `nc`, `wec`, `iaec`, `malay-activity-ec`,
`scec`, `active-ageing`, `csn`, `youth-network`, `harmony-circle`. Add a
folder if your committee isn't there, and tell the maintainer so the
register gets a row.

## exemplars/

Two or three recent, approved minutes per committee type, as `.docx` or
`.pdf`. They show the layout (section order, attendance categories, standing
items). Only that form goes into the committed forum file, as headings. No
sentence, name, place or figure from them is ever copied into the repository.
The leak check compares the skill's output against these files.

## eval/

About 20 to 40 documents across 4 to 6 committee types, in one subfolder per
secretariat inside each committee type. Name secretariats by a code
(`secretariat-a`, `secretariat-b`), not by a person or a constituency. Where
you can, put the inputs and the approved minutes for one meeting together in
their own folder:

```text
eval/rn/secretariat-a/2026-07/
    previous.docx  attendance.pdf  slides.pdf  notes.txt  approved.docx
```

The folder layout is the manifest: the evaluation splits by `<forum>` (to test
committees the skill has never seen) and by `<secretariat>` (to test
secretariats it has never seen). **Never put the same meeting in both
`exemplars/` and `eval/`**: an example the skill has seen can't test whether
it generalises.
