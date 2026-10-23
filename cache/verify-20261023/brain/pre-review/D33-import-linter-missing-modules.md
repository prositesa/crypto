# D33 import-linter: unknown module names

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 980, 1489
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **CONTRADICTED**

## Question

Does import-linter refuse forbidden module names that do not exist yet?

## Answer

Not at the pinned 2.15 (pyproject `import-linter==2.15`, the latest release, 2026-09-04): it raises "Module '<name>' does not exist." only for SOURCE modules; FORBIDDEN modules that are not in the graph are silently skipped, so a missing or misspelled internal forbidden module makes the contract pass without checking it. Upstream issue #386 fixed this on main (commit 447ec81, 2026-10-11), not yet released. External forbidden modules never need to be imported.

## Corrected fact

import-linter 2.15 refuses only missing SOURCE modules; missing internal FORBIDDEN modules are silently skipped (fixed on unreleased main, issue #386).

## Sources (accessed 2026-10-23)

- https://github.com/seddonym/import-linter/blob/v2.15/src/importlinter/contracts/forbidden.py
  - quote: "# We only need to check for illegal imports for forbidden modules that are in the graph."
- https://github.com/seddonym/import-linter/commit/447ec81c613c9f8560638ab5d9540e371608eae7
  - quote: "a forbidden module within the root packages that doesn't exist (e.g. a typo) made the contract pass without checking anything."
- https://import-linter.readthedocs.io/en/stable/release_notes/
  - quote: "2.15 (2026-09-04)"

## Plan impact

Line 980 (B7, AR-B-10-AGENT): keep "lists only modules that exist" and ADD a guard test that every internal forbidden module named in AR-B-10-AGENT (and the other forbidden contracts) exists, because 2.15 passes a missing one silently; after an upgrade past 2.15 a missing internal forbidden module becomes an error. Line 1489 settled.
