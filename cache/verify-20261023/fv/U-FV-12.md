# U-FV-12: Does Bybit UTA 2.0 support hedge mode for inverse contracts?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2233 (U-FV-12)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Does Bybit UTA 2.0 support hedge mode for inverse contracts?

## Answer

Yes, since the 2026-08-06 changelog (one-way and hedge mode).

## Sources (official; quotes of at most 25 words)

- URL: https://bybit-exchange.github.io/docs/changelog/v5
  - Quote: "Inverse perpetual, and Inverse futures now support both one-way and hedge-mode"
  - Source date / kind: changelog entry 2026-08-06; accessed 2026-10-23

## What it changes in the plan

None to the rule (one-way only). Readiness for INVERSE should read the position mode, since hedge mode can now be set on inverse (MV22 sets one-way).
