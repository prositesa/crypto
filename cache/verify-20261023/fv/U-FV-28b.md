# U-FV-28b: Do all Kraken option legs of one expiry settle at one price?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2249 (U-FV-28)
- Verdict: NOT WEB-VERIFIABLE (needs D-OPT2 delivery records on the Kraken SUB)
- Accessed: 2026-10-23

## Question

Do all Kraken option legs of one expiry settle at one price?

## Answer

No public Kraken option settlement record was found; the spec gives one 30-minute observation window before 08:00 UTC.

## Sources (official; quotes of at most 25 words)

- URL: https://support.kraken.com/cn/articles/options-contract-specifications
  - Quote: "30 minute observation window before 8 UTC"
  - Source date / kind: support, last updated 2026-07-27; accessed 2026-10-23

## What it changes in the plan

None; the T - 7,200 s rule stays for Kraken.
