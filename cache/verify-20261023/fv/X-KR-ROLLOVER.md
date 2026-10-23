# X-KR-ROLLOVER: Are Kraken spot-margin rollover rates available as an API field?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 1100
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Are Kraken spot-margin rollover rates available as an API field?

## Answer

Not before a trade: AssetPairs has no rollover field (LIVE XBTUSD: leverage, margin_call 80, margin_stop 40 only). After opening, OpenPositions returns 'terms' (funding cost and term) and 'rollovertm'. The fee page gives the per-asset ranges and says the rate is locked at execution.

## Sources (official; quotes of at most 25 words)

- URL: https://docs.kraken.com/api/docs/rest-api/get-open-positions
  - Quote: "Funding cost and term of position"
  - Source date / kind: developer docs (terms field); accessed 2026-10-23
- URL: https://www.kraken.com/features/fee-schedule
  - Quote: "your rollover rate will be locked in at the time of order execution"
  - Source date / kind: official fee page; accessed 2026-10-23

## What it changes in the plan

1100: keep 'rollover rates on the fee page'; add 'per-position terms in OpenPositions (signed)'. Kraken margin stays refused anyway.
