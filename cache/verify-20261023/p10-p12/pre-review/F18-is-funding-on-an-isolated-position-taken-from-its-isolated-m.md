# F18 Is funding on an isolated position taken from its isolated margin?

| Field | Value |
|---|---|
| Verdict | VERIFIED |
| Plan line(s) | P10 PLAN:2002, 2429 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Does Binance deduct funding for an isolated position from that position's isolated margin?

## Answer

Normally no. The funding FAQ (updated 2026-03-06) says funding is deducted from the available balance of the Futures account, and only if that balance is insufficient from the position margin, which may move the liquidation price. The FAQ does not distinguish isolated from cross; P5 can confirm once on positionRisk isolatedWallet.

## Sources (official only, unless labelled)

1. https://www.binance.com/en/support/faq/introduction-to-binance-futures-funding-rates-360033525031
   - Quote (words: 19): "will be deducted from the available balance in your Futures Account ... will be deducted from your position margin"
   - Note: the second clause applies when the balance is insufficient
   - Accessed: 2026-10-23

## What it changes in the plan

OP15 (P10 PLAN:2002-2003): the isolated-funding drift golden is zero while the available balance covers funding; the margin (and liquidation-price) drift case applies only when the available balance is insufficient.
