# V42: /usage quota cost; resetsAt unit

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3398, 1426
- Unverified item: U25
- Access date: 2026-10-23

## Question
Does /usage cost quota; what is the unit of resetsAt?

## Answer
Not documented. SDKRateLimitEvent types resetsAt as a number with no unit; usage_report.resets_at is an ISO 8601 string. Whether /usage spends quota is not stated.

## Sources (official, accessed 2026-10-23)
- https://code.claude.com/docs/en/agent-sdk/typescript : "resetsAt?: number; ... resets_at (string | null): ISO 8601 reset time"

## Verdict
STILL UNVERIFIED

## What it changes in the plan
No correction. Prefer usage_report.resets_at (documented unit) and treat rate_limit_event.resetsAt's unit as unknown until SI19 records it.
