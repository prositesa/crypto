# U-FV-17: Does OKX allow isolated FUTURES/SWAP/OPTION (including short option legs) in Futures mode?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 895, 2238 (U-FV-17)
- Verdict: STILL UNVERIFIED
- Accessed: 2026-10-23

## Question

Does OKX allow isolated FUTURES/SWAP/OPTION (including short option legs) in Futures mode?

## Answer

Official texts still disagree. The REST place-order text limits 'isolated' to spot margin; the help comparison page lists perpetual, expiry futures and options with cross and isolated margin as supported, and says long options cannot be cross.

## Sources (official; quotes of at most 25 words)

- URL: https://www.okx.com/docs-v5/en/
  - Quote: "isolated is only applicable to spot margin isolated"
  - Source date / kind: API docs, Place order tdMode; accessed 2026-10-23
- URL: https://www.okx.com/help/comparing-futures-mode-and-multi-currency-margin-mode
  - Quote: "Options (cross and isolated margin) ... Long option positions in cross-margin aren't supported."
  - Source date / kind: help center, updated 2026-08-11; accessed 2026-10-23

## What it changes in the plan

None; the MV drill and D-OPT1 settle. Note for 7.5(k): long option legs are isolated-only on OKX.
