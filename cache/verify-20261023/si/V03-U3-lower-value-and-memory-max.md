# V03: global vs per-container limit: the lower value applies; memory-max kills (swap off)

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 2106 (PC2-16), 3293, 311, 3376
- Unverified item: U3
- Access date: 2026-10-23

## Question
Does RouterOS apply the lower of the global (/container/config) and per-container memory limits, and does memory-max terminate the container?

## Answer
Yes, in the RouterOS 7.25 container manual (the plan cites 7.24; 7.25 keeps the rule). memory-max kills the container when exceeded, but the same page adds that with swap enabled the container may swap instead of being killed. /container/config also has swap-max (7.25 CLI reference).

## Sources (official, accessed 2026-10-23)
- https://manual.mikrotik.com/docs/7.25/containers/ : "the lower value applies (this works both ways) ... the container may attempt to swap out the excess memory instead of being killed"

## Verdict
VERIFIED

## What it changes in the plan
No correction. Note for the kits: line 311's 'RouterOS terminates the whole container' holds with swap off; V0 can record the swap state (swap-max) next to memory-high and memory-max.

## Review correction (2026-10-23)
Line number corrected from 312 to 311: the sentence 'RouterOS terminates the whole container when memory-current exceeds memory-max' is on line 311 of the original plan; line 312 is the uid-map and PA-1/PA-2/PA-3 line. Re-checked on the same page: "If a container exceeds this limit, it will be killed." Verdict unchanged. Original file: pre-review/V03-U3-lower-value-and-memory-max.md.
