# D03 RouterOS 7.24.5: envlist vs envlists

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 70, 71, 269, 271, 297-298, 1486
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

Which /container property takes env lists on 7.24.x: `envlist` or `envlists`?

## Answer

`envlists` (type multi { envlist: enum }). The 7.24 CLI reference lists no singular `envlist`. The older help.mikrotik.com Container page (read by the plan on 2026-10-15) and the prose of the 7.24 Containers guide still say `envlist`, which is documentation lag. This matches the user's own 7.24.5 /console/inspect output used by Linux plan R3.

## Sources (accessed 2026-10-23)

- https://manual.mikrotik.com/docs/7.24/cli-reference/container/
  - quote: "envlists multi { envlist: enum }"
- https://manual.mikrotik.com/docs/7.24/containers/
  - quote: "envlist ( string ; Default: ) List of environmental variables (configured under /container/envs ) to be used with the container"

## Plan impact

BR5 (line 271) and P0 (lines 297-298) are correct as written with `envlists=`. The DOC summary on line 70 (`envlist=`) and the notes on lines 71 and 269 ("the DOC page says envlist") are outdated for 7.24: read them as `envlists`. No command changes.
