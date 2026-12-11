#!/usr/bin/env python3
"""Add item anchors and open questions to a draft, for the secretary's Word pass.

    python annotate_docx.py draft.docx --items minutes-items.json --out draft-annotated.docx

Every ledger item gets a hidden bookmark cmb_<item id> in its row's number
cell (rows that already have one keep it), so edit reconciliation can follow
a row through renumbering and moves. Every open annotation in the ledger
becomes a Word comment on its row, so the question sits next to the text it
is about. The [TBC] markers in the text stay as they are.

The input is never changed. A ledger item whose row is not in the draft
stops the run (exit 1): the ledger and the draft must describe the same rows.
"""
import argparse
from pathlib import Path
import sys
import tempfile

import docx_comments
import docx_model
import minutes_model as mm

AUTHOR = 'Minutes drafter'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('docx', type=Path)
    ap.add_argument('--items', required=True, type=Path, help='the evidence ledger, minutes-items.json')
    ap.add_argument('--out', required=True, type=Path, help='where to write the annotated copy')
    a = ap.parse_args(argv)

    if a.out.resolve() == a.docx.resolve():
        print('ERROR  --out must be a new file; the draft is never changed in place')
        return 1
    try:
        items = mm.load_items(a.items)
        doc = docx_model.read_doc(a.docx)
    except (mm.ContractError, docx_model.DocxReadError) as exc:
        print('ERROR  %s' % exc)
        return 1
    if doc.errors:
        print('ERROR  the draft table cannot be read reliably: %s' % '; '.join(doc.errors))
        return 1

    rows = {row.number: row for row in doc.items()}
    missing = [it for it in items if it.number not in rows]
    if missing:
        for it in missing:
            print('ERROR  ledger item %s (row %s) has no row in the draft' % (it.id, it.number))
        return 1

    anchors = {rows[it.number].position: it.id for it in items if rows[it.number].item_id is None}
    questions = [(rows[it.number].position, an.question)
                 for it in items for an in it.annotations if an.status == 'open']
    with tempfile.TemporaryDirectory() as tmp:
        anchored = docx_comments.add_bookmarks(a.docx, Path(tmp) / 'anchored.docx', anchors)
        docx_comments.add_comments(anchored, a.out, questions, author=AUTHOR)
    print('ANCHORED  %d row(s)' % len(anchors))
    print('QUESTIONS  %d open question(s) added as Word comments' % len(questions))
    print('WROTE  %s' % a.out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
