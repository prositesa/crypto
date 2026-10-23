# U-FV-21: Does an OKX SPOT conditional stop accept an index trigger?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 1002, 2242 (U-FV-21)
- Verdict: NOT WEB-VERIFIABLE (needs the D-SPOT3 order)
- Accessed: 2026-10-23

## Question

Does an OKX SPOT conditional stop accept an index trigger?

## Answer

The docs list slTriggerPxType last, index, mark (default last) with no instrument-type restriction stated; whether SPOT accepts index is only shown by an order.

## Sources (official; quotes of at most 25 words)

- URL: https://www.okx.com/docs-v5/en/
  - Quote: "slTriggerPxType String No Stop-loss trigger price type last : last price index : index price mark : mark price The default is last"
  - Source date / kind: API docs, Place algo order; accessed 2026-10-23

## What it changes in the plan

None; the fallback to last stays.
