# V01: RouterOS over-committed memory maxima

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 302 (also 3376, 2184)
- Unverified item: U3
- Access date: 2026-10-23

## Question
How does RouterOS treat per-container memory maxima whose sum exceeds the router's RAM (rule MX-1, local model on)?

## Answer
The RouterOS 7.25 container manual says memory-high throttles and never kills, and memory-max kills the container; it says nothing about over-committed maxima. RouterOS describes these as cgroup limits, and Linux cgroup v2 allows limits to be over-committed. Whether RouterOS accepts or refuses such a setting is only visible on the router.

## Sources (official, accessed 2026-10-23)
- https://manual.mikrotik.com/docs/7.25/containers/ : "Unlike memory-max, the container is never killed for exceeding this limit."
- https://docs.kernel.org/admin-guide/cgroup-v2.html : "Limits can be over-committed - the sum of the limits of children can exceed the amount of resource available to the parent."

## Verdict
NOT WEB-VERIFIABLE (needs the SI10 router measurement on his CCR2116 (set the maxima, read /container print and memory-current))

## What it changes in the plan
None. MX-1 (no local model while a workshop job runs) stays the protection; SI10 remains the settling step.
