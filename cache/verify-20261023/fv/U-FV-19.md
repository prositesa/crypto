# U-FV-19: OKX expiry settlement window: 30 minutes or one hour?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 813, 2240 (U-FV-19)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

OKX expiry settlement window: 30 minutes or one hour?

## Answer

30 minutes (200 ms samples) on the dedicated delivery/exercise rules page; the options introduction and the X-Perp spec also say 30 minutes. The expiry-futures settlement page still carries a one-hour worked example (a stale example, not the rule).

## Sources (official; quotes of at most 25 words)

- URL: https://www.okx.com/help/iv-introduction-to-delivery-exercise-rules-6-20-2022
  - Quote: "using the average of the index prices in the last 30 minutes"
  - Source date / kind: help center, updated 2026-08-05; accessed 2026-10-23
- URL: https://www.okx.com/help/iv-expiry-futures-settlement-rules
  - Quote: "the platform will calculate the settlement price using the average of index prices in the 30 minutes before expiration"
  - Source date / kind: help center, updated 2026-08-05; accessed 2026-10-23

## What it changes in the plan

None; the plan's 30 min (813) stands; the settlement-history comparison in FV22 is optional.
