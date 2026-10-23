# V38: relay rule order and via-exit time after boot

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3395
- Unverified item: U22
- Access date: 2026-10-23

## Question
The relay policy route for the sbox address with the bridges kept local, removal of the 172.31.0.2 rule, and the via-exit route time after boot.

## Answer
Router configuration and timing; the RouterOS guide does not describe rule evaluation order or boot timing.

## Sources (official, accessed 2026-10-23)
- https://manual.mikrotik.com/docs/7.25/user-guides/routing-and-networking-protocols/policy-routing/ : "(no text on rule order or boot timing)"

## Verdict
NOT WEB-VERIFIABLE (needs SI9 with .cache/static-ip/RECOMMENDATION.md and C-SB20)

## What it changes in the plan
None.
