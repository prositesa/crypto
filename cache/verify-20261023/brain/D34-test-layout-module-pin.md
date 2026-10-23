# D34 Does test_layout pin the trader_domain module list

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 1490
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **NOT WEB-VERIFIABLE (repository fact; answered by a read-only repo read, no web source applies)**

## Question

Does test_layout or another test pin the module list of trader_domain?

## Answer

A repository question. A read-only read on 2026-10-23: tests/unit/scaffold/test_layout.py pins PACKAGES (TOP_LEVEL_PACKAGES, EXPECTED_PACKAGES) and requires every source directory to be a package; it does not pin the modules inside trader_domain. Other tests import single trader_domain modules by name, which is not a list pin.

## Sources (accessed 2026-10-23)

- none: no official web source can settle this; see the verdict for what is needed.

## Plan impact

None; B0/B1 are historical.
