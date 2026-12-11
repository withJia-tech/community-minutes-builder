#!/usr/bin/env python3
"""Compare the drafted minutes with the copy a person edited in Word.

    python reconcile_docx.py --original draft.docx --edited edited.docx \
        [--items minutes-items.json] [--profile committee-profile.json] \
        [--resolutions resolutions.json] [--semantic semantic-judgements.json] \
        --out-dir review/

Writes to --out-dir:
  reconciliation.json      every finding, in schema cmb.reconcile/1
  reconciliation.md        the same, for a person: Blocking first
  reviewed.docx            the edited file with one Word comment per open
                           Blocking or Review-required finding
  semantic-requests.json   reworded sentences for a meaning check by your own
                           AI assistant (answers come back via --semantic)
  minutes-items.next.json  the ledger carried forward (only with --items)

Exit 0: no unresolved blocking finding. Exit 1: at least one. Exit 2: an
input could not be used. Unchanged content is not verified content: rows
that are still unverified are listed, whatever the exit code.
"""
import argparse
import json
from pathlib import Path
import sys

import docx_comments
import minutes_model as mm
import reconcile


def write_outputs(report, edited, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / 'reconciliation.json').write_text(
        json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    (out_dir / 'reconciliation.md').write_text(reconcile.render_markdown(report), encoding='utf-8')
    (out_dir / 'semantic-requests.json').write_text(
        json.dumps(reconcile.semantic_requests_document(report), indent=2, ensure_ascii=False) + '\n',
        encoding='utf-8')
    written = ['reconciliation.json', 'reconciliation.md', 'semantic-requests.json']
    notes = reconcile.comment_notes(report)
    try:
        docx_comments.add_comments(edited, out_dir / 'reviewed.docx', notes, author=reconcile.AUTHOR)
        written.append('reviewed.docx')
    except Exception as exc:  # an unreadable edited file still gets the JSON and Markdown
        report.notes.append('reviewed.docx was not written: %s' % exc)
    if report.next_items is not None:
        mm.save_items(out_dir / 'minutes-items.next.json', report.next_items)
        written.append('minutes-items.next.json')
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--original', required=True, help='the draft as generated (before Word edits)')
    ap.add_argument('--edited', required=True, help='the copy edited in Word')
    ap.add_argument('--items', help='evidence ledger, minutes-items.json')
    ap.add_argument('--profile', help='committee profile (approved names, titles, action tags)')
    ap.add_argument('--resolutions', help='resolutions.json from review_resolve.py')
    ap.add_argument('--semantic', help='meaning judgements from your assistant (cmb.semantic/1)')
    ap.add_argument('--out-dir', required=True, help='folder for the outputs')
    a = ap.parse_args(argv)

    try:
        report = reconcile.reconcile(a.original, a.edited, items_path=a.items, profile_path=a.profile,
                                     resolutions_path=a.resolutions, judgements_path=a.semantic)
    except reconcile.ReconcileInputError as exc:
        print('ERROR  %s' % exc)
        print('OVERALL VERDICT: FAIL')
        return 2
    written = write_outputs(report, a.edited, a.out_dir)

    print('RECONCILE  %s -> %s' % (Path(a.original).name, Path(a.edited).name))
    labels = {'blocking': 'BLOCKER', 'review_required': 'REVIEW '}
    for f in report.findings:
        if f.category == 'informational' or f.resolution_status == 'resolved':
            continue
        print('%s  %s  %s  %s: %s' % (labels[f.category], f.id, f.location, f.kind, f.what_changed))
    if report.unchanged_unverified:
        print('WARN  %d row(s) unchanged but still unverified: %s' % (
            len(report.unchanged_unverified), ', '.join(u.item for u in report.unchanged_unverified)))
    for q in report.open_questions:
        print('WARN  open question on row %s: %s' % (q.item or '?', q.text))
    for note in report.notes:
        print('NOTE  %s' % note)
    s = report.summary
    print('SUMMARY  blocking %d, review %d, informational %d (unresolved: %d blocking, %d review)' % (
        s['findings']['blocking'], s['findings']['review_required'], s['findings']['informational'],
        s['unresolved']['blocking'], s['unresolved']['review_required']))
    print('WROTE  %s' % ', '.join(str(Path(a.out_dir) / w) for w in written))
    print('OVERALL VERDICT: %s' % report.verdict)
    return 1 if report.verdict == 'FAIL' else 0


if __name__ == '__main__':
    sys.exit(main())
