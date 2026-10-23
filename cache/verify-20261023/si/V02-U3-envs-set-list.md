# V02: /container/envs set list= on an existing entry

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 2106, 3584 (PC2-10), 3376
- Unverified item: U3
- Access date: 2026-10-23

## Question
Can `/container/envs/set ... list=` change the list of an existing env entry?

## Answer
The RouterOS 7.25 CLI reference for /container/envs lists only the arguments list, key and value (all mandatory) and documents no set semantics. The docs cannot settle it; the plan's own V0 probe (`/console/inspect request=child path=container,envs,set`) is the right check.

## Sources (official, accessed 2026-10-23)
- https://manual.mikrotik.com/docs/7.25/cli-reference/container/envs/ : "list ( mandatory ) ... key ( mandatory ) ... value ( mandatory )"

## Verdict
NOT WEB-VERIFIABLE (needs /console/inspect on his router in SI9 V0)

## What it changes in the plan
None. Keep the typed fallback recorded in PC2-10.
