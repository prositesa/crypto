# D08 Identical uid maps across RouterOS containers

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 188, 1469
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **NOT WEB-VERIFIABLE (needs probe P0 on the router)**

## Question

Do two RouterOS containers share identical uid maps, so SO_PEERCRED uids match across them?

## Answer

Not documented. The container pages document only a `user` property and no user-namespace or uid-map control. No P0 result is recorded in the repo (searched docs/ and .cache on 2026-10-23).

## Sources (accessed 2026-10-23)

- https://manual.mikrotik.com/docs/7.24/containers/
  - quote: "user ( string ; Default: ) sets the user and group the container process runs as before execution."

## Plan impact

None; P0 stays the decider.
