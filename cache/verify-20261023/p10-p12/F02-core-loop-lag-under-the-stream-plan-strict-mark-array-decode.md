# F02 Core loop lag under the stream plan; strict mark-array decode time on the router

| Field | Value |
|---|---|
| Verdict | NOT WEB-VERIFIABLE (needs M0 / OP13 perf and the router probe) |
| Plan line(s) | P10 PLAN:2416 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

What is core's loop lag under the 4.1 stream plan, and how long does the strict !markPrice@arr@1s decode block on the router?

## Answer

A property of our code on our router; no official source can state it. AMENDMENT 1 computes about 26-33 ms per strict-decoded mark-array frame from the measured factor; the loop lag itself is still unmeasured.

## Sources (official only, unless labelled)

None: no official web source can state this; it is settled by the step named in the verdict.

## What it changes in the plan

None.
