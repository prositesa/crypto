# U-FV-25: Does Kraken spot cl_ord_id accept a 32-character id without dashes?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2246 (U-FV-25)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Does Kraken spot cl_ord_id accept a 32-character id without dashes?

## Answer

Yes, as a 'short UUID': 32 hex characters with no dashes (free text is limited to 18 characters).

## Sources (official; quotes of at most 25 words)

- URL: https://docs.kraken.com/api/docs/rest-api/add-order
  - Quote: "Short UUID: da8e4ad59b78481c93e589746b0cf91f 32 hex characters with no dashes."
  - Source date / kind: developer docs, AddOrder cl_ord_id; accessed 2026-10-23

## What it changes in the plan

The 32-character id must be hexadecimal (a dashless UUID); AddOrder validate=true in D-SPOT stays a confirmation.
