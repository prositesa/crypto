# D33 import-linter: unknown module names

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 980, 1489
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23); review corrections applied 2026-10-23 (see the last section)
- Verdict: **CONTRADICTED**

## Question

Does import-linter refuse forbidden module names that do not exist yet?

## Answer

Not at the pinned 2.15 (pyproject `import-linter==2.15`, the latest release, 2026-09-04). It raises "Module '<name>' does not exist." only for SOURCE modules. FORBIDDEN modules that are not in the graph are silently skipped, so a missing or misspelled internal forbidden module makes the contract pass without checking it.

Upstream issue #386 is fixed on main but not released. The fix is commit 447ec81, authored 2026-10-11 and committed 2026-10-13; PR #387 closed the issue on 2026-10-13. The fix is listed under the "latest" (unreleased) heading of the release notes, and PyPI's newest release is still 2.15. External forbidden modules never need to be imported.

## Corrected fact

import-linter 2.15 refuses only missing SOURCE modules; missing internal FORBIDDEN modules are silently skipped. This is fixed on unreleased main (issue #386; commit 447ec81, authored 2026-10-11, committed 2026-10-13).

## Sources (accessed 2026-10-23)

- https://github.com/seddonym/import-linter/blob/v2.15/src/importlinter/contracts/forbidden.py
  - quote: "# We only need to check for illegal imports for forbidden modules that are in the graph."
- https://github.com/seddonym/import-linter/commit/447ec81c613c9f8560638ab5d9540e371608eae7
  - quote: "a forbidden module within the root packages that doesn't exist (e.g. a typo) made the contract pass without checking anything."
- https://api.github.com/repos/seddonym/import-linter/commits/447ec81c613c9f8560638ab5d9540e371608eae7
  - author date "2026-10-11T09:56:36Z"; committer date "2026-10-13T09:08:37Z"
- https://github.com/seddonym/import-linter/issues/386
  - closed as completed by PR #387 on 2026-10-13
- https://import-linter.readthedocs.io/en/latest/release_notes/
  - quote (under "latest"): "In `forbidden` contracts, error if a non-external module listed in `forbidden_modules` does not exist."
- https://import-linter.readthedocs.io/en/stable/release_notes/
  - quote: "2.15 (2026-09-04)"
- https://pypi.org/project/import-linter/
  - newest release 2.15, "Released: Sep 4, 2026"

## Plan impact

- Line 980 (B7, AR-B-10-AGENT): keep "lists only modules that exist", and ADD a guard test that every internal forbidden module named in AR-B-10-AGENT (and in the other forbidden contracts) exists, because 2.15 passes a missing one silently.
- After an upgrade past 2.15, a missing internal forbidden module becomes an error.
- Line 1489 is settled.

## Review correction 2026-10-23

- REAL (reviewer, low; date only, verdict unchanged): the first version gave "commit 447ec81, 2026-10-11". That is the author date; the commit date is 2026-10-13 (GitHub API above). Now written as "authored 2026-10-11, committed 2026-10-13, unreleased". The plan impact stands.
- Original bytes: pre-review/D33-import-linter-missing-modules.md.
