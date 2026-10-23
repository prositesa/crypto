# V37: routing rule lookup falls back to main

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3395, 321
- Unverified item: U22
- Access date: 2026-10-23

## Question
Does a RouterOS routing rule with action=lookup fall back to the main table while lookup-only-in-table does not?

## Answer
Yes, per the RouterOS 7.25 policy-routing guide.

## Sources (official, accessed 2026-10-23)
- https://manual.mikrotik.com/docs/7.25/user-guides/routing-and-networking-protocols/policy-routing/ : "allow traffic to fall back to the main table by changing the action from lookup-only-in-table to lookup"

## Verdict
VERIFIED

## What it changes in the plan
None. Confirms the fallback design of line 321.
