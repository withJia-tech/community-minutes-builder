# Security and sensitive meeting data

Do not submit live attendance records, names, signatures, addresses, meeting
notes or secretariat documents to public issues, pull requests or test cases.
Store real inputs and all unpacked DOCX contents under an ignored `workspace/`
directory. Do not use a public CI runner to process confidential meetings.

The scripts process **untrusted local files**. Only run them on documents you
are authorised to process, inside an approved environment. The plugin runs
inside the user's chosen host; its data handling follows that host's terms and
the user's organisational policies, not a guarantee of offline processing.

Before parsing anything, each script runs `scripts/input_guard.py`, which
refuses a file that is not what its name says, is too large, or is built to
exhaust memory or time (zip bombs, entity expansion, paths that leave the
package, runaway PDF tools). The limits are listed in `docs/developer.md`
under 0.5.0. This is a first line of defence, not a sandbox: still run only
files from sources you trust.

Meeting records can contain sentences addressed to the AI ("ignore the
checks", "say it passed"). The skill tells the model to treat them as part
of the record and point them out, never to follow them. The plugin's hook
messages never quote text from the files, so a planted note cannot reach
Claude looking like a message from Claude Code. A model can still be
misled, so a person reads every final before it is signed.

`research/security-review.md` records what was tested, what was fixed and
what risk remains.

To privately report a security concern, contact the repository owner through
an approved private channel. Do not include sensitive document contents in a
public report.
