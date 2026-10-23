# V04: memory files visibility, per-veth address-lists, root-dir, mounts across re-create

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 308, 309, 3376, 2184
- Unverified item: U3
- Access date: 2026-10-23

## Question
Are memory.events, memory.stat and memory.pressure visible inside each container; do per-veth address-lists work; is root-dir kept per image version; do mounts survive a re-create?

## Answer
Not documented. The RouterOS 7.25 container manual describes root-dir only as an external store location and documents no cgroup file visibility inside a container.

## Sources (official, accessed 2026-10-23)
- https://manual.mikrotik.com/docs/7.25/containers/ : "used to save container store outside main memory"

## Verdict
NOT WEB-VERIFIABLE (needs SI10 and the SI9/SI14 kits on his router (C-SB27))

## What it changes in the plan
None.
