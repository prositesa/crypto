# D06 RouterOS 7.24.5: cpu-list format

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 212, 280, 282, 1486
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **NOT WEB-VERIFIABLE (needs `/console/inspect request=completion` on the router's container set path, or a trial set on a stopped test container)**

## Question

Is `cpu-list=8-13` a valid value on 7.24.5?

## Answer

Not settled by the docs. The type is `multi { cpu: enum }` (a list of enum items) and the guide only says it selects the cores; no example, no range syntax and no item names (`8` or `cpu8`) are published.

## Sources (accessed 2026-10-23)

- https://manual.mikrotik.com/docs/7.24/cli-reference/container/
  - quote: "cpu-list multi { cpu: enum }"
- https://manual.mikrotik.com/docs/7.24/containers/
  - quote: "cpu-list ( string ; Default: ) specifies which CPU cores the container is allowed to run on"

## Plan impact

BR6 (line 282) stays gated: before it runs, replace `8-13` by the item list inspect shows (a `multi` value is normally a comma list).
