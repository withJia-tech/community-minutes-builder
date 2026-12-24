#!/usr/bin/env python3
"""PreToolUse hook: refuse to promote a dirty draft to final*.docx.

The usual last step is a copy or rename, such as `cp draft.docx final.docx`.
This hook reads the Bash command before it runs. When a `cp` or `mv` would
produce a final (a .docx named final*, or with "final" as a word in its
name, as check_final_docx.is_final_name decides), it checks the source with the same rules
as check_final_docx.py (markers, Word comments, reconciliation). If the source still carries [TBC] or another marker,
or cannot be validated, the hook exits 2 and Claude Code cancels the command.

Scope, stated plainly: this only recognises plain cp/mv. A script that writes
final.docx directly is not caught here; check_final_docx.py reports it after
the command and check_stop.py stops the turn from ending until it is fixed.
"""
import json
import os
import re
import shlex
import sys
from pathlib import Path

from check_final_docx import audit, is_final_name, output_dir

PROG = 'check_promote'
SEPARATORS = re.compile(r'&&|\|\||[;|\n]')


def note(message):
    print('%s: %s' % (PROG, message), file=sys.stderr)


def is_final(name):
    return is_final_name(name)


def promotions(command, cwd):
    """Yield source paths that a cp/mv in `command` would turn into a final."""
    for segment in SEPARATORS.split(command):
        try:
            words = shlex.split(segment)
        except ValueError:
            continue
        while words and re.fullmatch(r'\w+=.*', words[0]):
            words = words[1:]           # FOO=bar cp ...
        if words and words[0] in ('sudo', 'command'):
            words = words[1:]
        if not words or os.path.basename(words[0]) not in ('cp', 'mv'):
            continue
        args = [w for w in words[1:] if not w.startswith('-')]
        if len(args) < 2:
            continue
        sources, dest = args[:-1], args[-1]
        dest_path = Path(cwd, os.path.expanduser(dest))
        for src in sources:
            src_path = Path(cwd, os.path.expanduser(src))
            becomes = (dest_path / src_path.name if dest_path.is_dir()
                       else dest_path)
            if is_final(becomes.name) and src_path.suffix.lower() == '.docx':
                yield src_path


def main():
    try:
        payload = json.load(sys.stdin)
        command = payload['tool_input']['command']
        cwd = payload.get('cwd') or os.getcwd()
        if not isinstance(command, str):
            raise TypeError('command is not a string')
    except (ValueError, KeyError, TypeError) as exc:
        note('cannot read hook input (%s); command allowed' % exc)
        return 0

    sources = [p for p in promotions(command, cwd) if p.is_file()]
    if not sources:
        return 0
    try:
        target = output_dir(payload)
    except (OSError, ValueError, TypeError):
        target = Path(cwd)
    try:
        problems = audit(target, sources)
    except ImportError as exc:
        note('validation is unavailable (%s); promotion to final BLOCKED' % exc)
        return 2
    if not problems:
        return 0
    note('BLOCKED: this command would create a final*.docx from a draft that '
         'is not safe to sign:')
    for filename, why in problems:
        note('  %s — %s' % (filename, why))
    note('Resolve every marker from the source records first, or keep the '
         'file as a draft and tell the user what is missing.')
    return 2


if __name__ == '__main__':
    sys.exit(main())
