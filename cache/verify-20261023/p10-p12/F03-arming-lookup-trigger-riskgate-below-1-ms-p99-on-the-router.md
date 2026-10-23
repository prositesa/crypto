# F03 Arming lookup + trigger + RiskGate below 1 ms p99 on the router; RiskGate.evaluate 1-6 ms per fire

| Field | Value |
|---|---|
| Verdict | NOT WEB-VERIFIABLE (needs OP13 perf on amd64 and `ctl bench trigger` on the router) |
| Plan line(s) | P10 PLAN:2305, 2417 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Does the fire-time local path stay below 1 ms p99 on the router, and what does RiskGate.evaluate cost there?

## Answer

Depends on our P4/OP code on the Cortex-A72; not a published fact.

## Sources (official only, unless labelled)

None: no official web source can state this; it is settled by the step named in the verdict.

## What it changes in the plan

None.
