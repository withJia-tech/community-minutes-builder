"""The leak check catches an example's wording or figures copied into minutes,
and leaves alone what this meeting's own records say. All text is invented."""
import subprocess
import sys

from docx import Document

from helpers import REPO

sys.path.insert(0, str(REPO / 'tools'))
import leak_check as lc  # noqa: E402

TOOL = REPO / 'tools' / 'leak_check.py'
EXAMPLE = [('ex', 'Chairman thanked the Project and Programme Committee and the volunteers '
                  'for organising the walk, which some 300 residents attended. Payment of '
                  '$8,450.00 was approved.')]


def run(*args):
    return subprocess.run([sys.executable, str(TOOL)] + [str(a) for a in args],
                          capture_output=True, text=True, timeout=60)


def test_copied_run_of_words_is_a_leak():
    out = ('Chairman thanked the Project and Programme Committee and the volunteers '
           'for organising the fair.')
    leaks = lc.check(out, [], EXAMPLE)
    assert [k for _, k, _ in leaks] == ['words']
    assert 'project and programme committee and the volunteers' in leaks[0][2]


def test_seven_shared_words_are_not_a_leak_at_the_default_length():
    out = 'The Chairman thanked the Project and Programme Committee warmly.'
    assert lc.check(out, [], EXAMPLE) == []


def test_text_in_this_meetings_own_sources_is_never_a_leak():
    out = ('Chairman thanked the Project and Programme Committee and the volunteers '
           'for organising the walk.')
    notes = 'Chairman thanked the Project and Programme Committee and the volunteers for organising the walk'
    assert lc.check(out, [notes], EXAMPLE) == []


def test_example_figure_absent_from_sources_is_a_leak():
    out = 'Treasurer sought approval for a payment of $8,450.00 to the vendor.'
    assert ('ex', 'figure', '$8,450.00') in lc.check(out, [], EXAMPLE)
    assert lc.check(out, ['Invoice total $8,450.00'], EXAMPLE) == []


def test_short_numbers_are_not_treated_as_figures():
    out = 'Item 12 was noted at the 2nd meeting; 30 members attended.'
    assert lc.check(out, [], [('ex', 'Item 12; 30 members; 2nd meeting')]) == []


def test_standing_wording_with_a_placeholder_is_allowed():
    allowed = lc.allowed_patterns(['## Standing wording\n\n- "The meeting ended at <time> with thanks to all members and volunteers present today."\n'])
    example = [('ex', 'The meeting ended at 9.45 pm with thanks to all members and volunteers present today.')]
    out = 'The meeting ended at 10.15 pm with thanks to all members and volunteers present today.'
    assert lc.check(out, [], example) != []
    assert lc.check(out, [], example, allowed) == []


def test_an_allowed_phrase_does_not_join_the_words_around_it():
    allowed = lc.allowed_patterns(['## Standing wording\n\n- "NIL"\n'])
    example = [('ex', 'alpha beta gamma delta epsilon zeta eta theta')]
    out = 'alpha beta gamma delta NIL epsilon zeta eta theta'
    assert lc.check(out, [], example, allowed) == []


def test_case_and_curly_quotes_do_not_hide_a_copy():
    out = "CHAIRMAN THANKED THE PROJECT AND PROGRAMME COMMITTEE AND THE VOLUNTEERS’ EFFORTS"
    assert lc.check(out, [], EXAMPLE)


def test_every_forum_file_has_examples_and_their_own_text_is_flagged():
    _, examples = lc.load_examples(None, None)
    assert examples and all(text.strip() for _, text in examples)
    for name, text in examples:
        assert lc.check(text, [], [(name, text)]), name


def test_cli_reads_docx_and_exemplar_folder_and_fails_on_a_leak(tmp_path):
    ex = tmp_path / 'exemplars'
    ex.mkdir()
    (ex / 'old.txt').write_text('Members agreed to install three additional benches along the riverside path.')
    draft = tmp_path / 'draft.docx'
    doc = Document()
    doc.add_paragraph('Members agreed to install three additional benches along the riverside path.')
    doc.save(draft)
    r = run(draft, '--exemplars', ex, '--forum', 'ccmc')
    assert r.returncode == 1 and 'LEAK CHECK: FAIL' in r.stdout and 'old.txt' in r.stdout
    notes = tmp_path / 'notes.txt'
    notes.write_text('Members agreed to install three additional benches along the riverside path.')
    r = run(draft, '--exemplars', ex, '--forum', 'ccmc', '--sources', notes)
    assert r.returncode == 0 and 'LEAK CHECK: PASS' in r.stdout


def test_cli_rejects_missing_input_and_a_tiny_n(tmp_path):
    assert run(tmp_path / 'nope.docx').returncode == 2
    draft = tmp_path / 'd.md'
    draft.write_text('x')
    assert run(draft, '--forum', 'no-such-forum').returncode == 2
    assert run(draft, '-n', 2).returncode == 2
