# Release gate

Do not tag or publish until every mandatory item is verified on the exact
release commit. Record a URL or command output for each check.

- [ ] Document the **actual copyright holder** in `LICENSE`; do not assume
      that a GitHub handle establishes ownership.
- [ ] Obtain a passing CI run on Python 3.10, 3.11 and 3.12.
- [ ] Obtain a passing `claude plugin validate . --strict` run.
- [ ] Confirm confirmed-only row-source tests fail for suggestions/empty maps.
- [ ] Confirm missing, malformed, unnumbered and duplicate DOCX cases fail.
- [ ] Confirm first-body-mention tests pass and missing titles fail.
- [ ] Confirm PostToolUse fails closed for damaged final files and no recursive
      scan of unrelated project directories.
- [ ] Verify temp media and previews stay within ignored workspaces.
- [ ] Confirm preflight and image-swap tests pass on supported platforms.
- [ ] Run the final gates against at least one **consented, fully sanitised**
      representative document, or explicitly declare that this evidence is
      unavailable and restrict the release to a developer preview.
- [ ] Review README, affiliated organisation disclaimer, third-party notices,
      CONTRIBUTING.md, and security guidance.
- [ ] Get a human review of the release commit and run all release tests again.
- [ ] Run `python -m pip_audit -r requirements.txt` on Python 3.11 or newer
      and record "No known vulnerabilities found", or the advisories you
      accept and why.
- [ ] Run `python -m pytest tests/test_security.py tests/test_input_guard.py`
      and re-read `research/security-review.md` if a hook, a script that
      opens files, a workflow or the demo changed.
- [ ] Rebuild the generic version with `python tools/build_portable.py`
      after any change to the skill or its version; CI fails until you do.
- [ ] Record the reconciliation numbers from `python tools/eval_reconcile.py`
      (CI fails below 100% recall with anchors or on any false alert).
- [ ] Run the agent evals on a machine with Claude Code's sandbox backend, as
      described in `research/agent-eval.md`, with a cost cap, and record the
      scores with and without the plugin. CI does not run them.
- [ ] Confirm the `demo` CI job is green, and after merging confirm the
      published demo loads. GitHub Pages must be enabled once: Settings →
      Pages → Source: GitHub Actions.
- [ ] Tag `v<version>` on that **verified** commit, where `<version>` is the
      version in `plugins/ccc-minutes-builder/.claude-plugin/plugin.json`
      (currently 0.5.2), and publish release notes.

Tagging is prohibited while ownership is unresolved or CI is unverified.
