# X-KR-FUTSETTLE: Does Kraken charge a fee when a fixed-maturity future settles?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 815
- Verdict: CONTRADICTED
- Accessed: 2026-10-23

## Question

Does Kraken charge a fee when a fixed-maturity future settles?

## Answer

Yes: holding a fixed-maturity contract to settlement is charged as a taker fee (Tier 1 futures taker 0.05 %). The plan reserves 0 for Kraken until read.

## Sources (official; quotes of at most 25 words)

- URL: https://support.kraken.com/articles/360048917612-fee-schedule
  - Quote: "Note: Holding a Fixed Maturity contract until maturity (settlement) results in a taker fee."
  - Source date / kind: support, last updated 2026-10-08; accessed 2026-10-23
- URL: https://support.kraken.com/hc/articles/360030752992-Settlement
  - Quote: "Settlement results in a taker fee."
  - Source date / kind: support, last updated 2025-08-09; accessed 2026-10-23

## What it changes in the plan

The settlement fee reserve for Kraken FF_ is under-stated.

## Correction (CONTRADICTED)

- Corrected fact: Kraken FF_ settlement is charged at the futures taker rate (0.0005 at Tier 1) on the settled notional.
- Task text that must change: 7.4 'Settlement fee reserve' (815: 'Kraken 0 until read' -> 'Kraken = the futures taker ceiling, 0.0005 at Tier 1, until TradeVolume reads his rate'), and the FF_ cost model in FV7/FV8.
