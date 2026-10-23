# V30: SCHED_IDLE/nice across containers; cpu-list format

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3391, 1432
- Unverified item: U18
- Access date: 2026-10-23

## Question
Do SCHED_IDLE and nice order work across containers; what is the cpu-list value format and numbering?

## Answer
sched(7) says a nice value matters only relative to threads in the same task group, and SCHED_IDLE ignores nice; this supports the plan's expectation that they order only inside the workshop. The RouterOS 7.25 CLI reference types cpu-list as 'multi { cpu: enum }' without a format or numbering.

## Sources (official, accessed 2026-10-23)
- https://man7.org/linux/man-pages/man7/sched.7.html : "only relative to other threads in the same task group"
- https://manual.mikrotik.com/docs/7.25/cli-reference/container/ : "multi { cpu: enum }"

## Verdict
NOT WEB-VERIFIABLE (needs SI10 and C-W13 on the router)

## What it changes in the plan
None.
