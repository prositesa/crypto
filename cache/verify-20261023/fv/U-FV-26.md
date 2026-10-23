# U-FV-26: What are Kraken's current spot fee tiers (Tier 1)?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 724, 1074-1076, 2247 (U-FV-26)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

What are Kraken's current spot fee tiers (Tier 1)?

## Answer

Tier 1 ($0+ spot 30-day volume, futures volume under $5M): maker 0.40 %, taker 0.80 %. Tiers can also be reached through futures volume or assets on platform.

## Sources (official; quotes of at most 25 words)

- URL: https://www.kraken.com/features/fee-schedule
  - Quote: "Tier 1 $0+ < $5M N/A 0.40 % 0.80 %"
  - Source date / kind: official fee page, read 2026-10-23; accessed 2026-10-23

## What it changes in the plan

None; spot.fee_ceiling.KRAKEN 0.0080 stays; the round trip of about 1.6 % (1075) is confirmed.
