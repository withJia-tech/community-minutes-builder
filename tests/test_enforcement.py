"""Stop and PreToolUse hooks block an unsafe final, not just report it."""
import json
import os

import build
from helpers import run_script

DIRTY = 'The meeting ended at [TBC].'


def items_with(row, text):
    return [(num, text if num == row else body, action)
            for num, body, action in build.DRAFT_ITEMS]


def env_without_output_dir():
    env = dict(os.environ)
    env.pop('CCC_MINUTES_OUTPUT_DIR', None)
    return env


def stop(cwd, retry=False):
    payload = {'cwd': str(cwd), 'hook_event_name': 'Stop',
               'stop_hook_active': retry}
    return run_script('check_stop.py', stdin=json.dumps(payload),
                      env=env_without_output_dir())


def pre_bash(cwd, command):
    payload = {'cwd': str(cwd), 'hook_event_name': 'PreToolUse',
               'tool_name': 'Bash', 'tool_input': {'command': command}}
    return run_script('check_promote.py', stdin=json.dumps(payload),
                      env=env_without_output_dir())


def blocked(result):
    out = result.stdout.strip()
    return result.returncode == 0 and bool(out) and json.loads(out).get('decision') == 'block'


# --- Stop ---------------------------------------------------------------

def test_stop_blocked_while_final_has_marker(tmp_path):
    build.build_docx(tmp_path / 'final.docx', items=items_with('4', DIRTY))
    r = stop(tmp_path)
    assert blocked(r), r.stdout + r.stderr
    reason = json.loads(r.stdout)['reason']
    assert 'final.docx' in reason and '[TBC]' in reason
    assert 'rename the file back to a draft' in reason


def test_stop_still_blocked_on_retry_while_final_is_dirty(tmp_path):
    build.build_docx(tmp_path / 'final.docx', items=items_with('4', DIRTY))
    assert blocked(stop(tmp_path, retry=True))


def test_stop_allowed_after_renaming_to_draft(tmp_path):
    build.build_docx(tmp_path / 'final.docx', items=items_with('4', DIRTY))
    (tmp_path / 'final.docx').rename(tmp_path / 'draft.docx')
    r = stop(tmp_path)
    assert r.returncode == 0 and not r.stdout.strip()


def test_stop_allowed_with_clean_final(tmp_path):
    build.build_docx(tmp_path / 'final.docx')
    r = stop(tmp_path)
    assert r.returncode == 0 and not r.stdout.strip()


def test_stop_allowed_with_no_finals(tmp_path):
    r = stop(tmp_path)
    assert r.returncode == 0 and not r.stdout.strip()


def test_stop_does_not_trap_when_gate_cannot_run(tmp_path):
    r = stop(tmp_path / 'gone')
    assert r.returncode == 0 and not r.stdout.strip()


# --- PreToolUse -----------------------------------------------------------

def test_copy_dirty_draft_to_final_is_blocked(tmp_path):
    build.build_docx(tmp_path / 'draft.docx', items=items_with('4', DIRTY))
    r = pre_bash(tmp_path, 'cp draft.docx final.docx')
    assert r.returncode == 2, r.stderr
    assert '[TBC]' in r.stderr


def test_move_dirty_draft_into_folder_as_final_is_blocked(tmp_path):
    (tmp_path / 'out').mkdir()
    build.build_docx(tmp_path / 'draft.docx', items=items_with('4', DIRTY))
    r = pre_bash(tmp_path, 'cd . && mv -f draft.docx out/Final_July.docx')
    assert r.returncode == 2, r.stderr


def test_copy_dirty_final_into_directory_is_blocked(tmp_path):
    (tmp_path / 'send').mkdir()
    build.build_docx(tmp_path / 'final.docx', items=items_with('4', DIRTY))
    assert pre_bash(tmp_path, 'cp final.docx send/').returncode == 2


def test_copy_clean_draft_to_final_is_allowed(tmp_path):
    build.build_docx(tmp_path / 'draft.docx')
    assert pre_bash(tmp_path, 'cp draft.docx final.docx').returncode == 0


def test_copy_dirty_draft_to_another_draft_is_allowed(tmp_path):
    build.build_docx(tmp_path / 'draft.docx', items=items_with('4', DIRTY))
    assert pre_bash(tmp_path, 'cp draft.docx draft-v2.docx').returncode == 0


def test_unrelated_commands_are_allowed(tmp_path):
    for command in ('ls -la', 'python3 build.py', 'echo "unbalanced'):
        assert pre_bash(tmp_path, command).returncode == 0


def test_unreadable_source_is_blocked(tmp_path):
    (tmp_path / 'draft.docx').write_bytes(b'not a zip file')
    r = pre_bash(tmp_path, 'cp draft.docx final.docx')
    assert r.returncode == 2
    assert 'cannot validate DOCX' in r.stderr
