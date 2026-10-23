# F32 COIN-M liquidation formula

| Field | Value |
|---|---|
| Verdict | STILL UNVERIFIED |
| Plan line(s) | P12 PLAN:1505 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Does the derived COIN-M liquidation formula (P4 PLAN:692-694) match Binance's?

## Answer

Binance's COIN-M FAQ (updated 2026-01-02) shows the formula only as an image. Its variable list (WB, TMM1, UPNL1, cumB/L/S, SideBOTH, sizes, entry prices, MMR, contract size) matches the derived formula's inputs, and for isolated mode it sets TMM1 = UPNL1 = 0 with WB = the isolated wallet balance, as P4 does. The closed form cannot be read as text.

## Sources (official only, unless labelled)

1. https://www.binance.com/en/support/faq/how-to-calculate-liquidation-price-of-coin-m-futures-contracts-ceccfcfb4e3a45e3b48b0b1bb1a8ae46
   - Note: formula is an image; variable definitions and the isolated substitution read from the text
   - Accessed: 2026-10-23

## What it changes in the plan

None; the P5 positionRisk comparison remains the settling step.
