# V32: Binance v3 account/positionRisk fields incl. leverage

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3393, 609
- Unverified item: U20
- Access date: 2026-10-23

## Question
Which Binance /fapi/v3/account and /fapi/v3/positionRisk fields carry the guard view, including leverage?

## Answer
v3 account returns totals (totalWalletBalance, totalMarginBalance, availableBalance, ...), assets[] and positions[] (symbol, positionSide, positionAmt, unrealizedProfit, isolatedMargin, notional, isolatedWallet, initialMargin, maintMargin, updateTime); v3 positionRisk adds breakEvenPrice, markPrice, liquidationPrice and adl. Both return only symbols with a position or open order. Leverage and other configuration fields were removed from v3 and are read from GET /fapi/v1/symbolConfig and GET /fapi/v1/accountConfig; the v2 endpoints are announced for deprecation.

## Sources (official, accessed 2026-10-23)
- https://developers.binance.com/docs/derivatives/change-log : "Configuration-related fields have been removed and can now be queried from GET /fapi/v1/symbolConfig and GET /fapi/v1/accountConfig"
- https://developers.binance.com/docs/derivatives/usds-margined-futures/account/rest-api/Account-Information-V3 : "User in single-asset/ multi-assets mode will see different value"

## Verdict
CONTRADICTED

## Corrected fact
Binance leverage (and margin type) are not fields of /fapi/v3/positionRisk or /fapi/v3/account; the guard reads them from GET /fapi/v1/symbolConfig (and ACCOUNT_CONFIG_UPDATE). positionRisk carries leverage only in v2, which Binance is deprecating.

## Task text that must change
Line 609 (L_g, item (b)) 'Binance symbolConfig or positionRisk' should read 'Binance symbolConfig'; the U20 row (3393) 'the funding and leverage fields' is settled for leverage by symbolConfig; SI6's FakeBinance v3 responses must not carry leverage.

## What it changes in the plan
Task text of line 609 and the SI6 fake (see corrected fact).
