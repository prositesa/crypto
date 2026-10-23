# V20: Binance closePosition stops coexisting per side; -4130

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3381
- Unverified item: U8
- Access date: 2026-10-23

## Question
Can two closePosition stops, or a closePosition stop and a reduce-only quantity stop, coexist per side on Binance, and with which error code (-4130)?

## Answer
Not documented. The official USD-M error-code page has no -4130 and no per-side uniqueness rule; the New Algo Order page says closePosition cannot be sent with quantity or reduceOnly but sets no per-side limit. The nearest documented refusals are -2022 REDUCE_ONLY_REJECT (conflicts with existing open orders) and -4045 MAX_STOP_ORDER_EXCEEDED. Since 2025-12-09 conditional orders go through /fapi/v1/algoOrder (the plan already uses it) and /fapi/v1/order answers -4120.

## Sources (official, accessed 2026-10-23)
- https://developers.binance.com/docs/derivatives/usds-margined-futures/error-code : "This indicates the new reduce-only order conflicts with existing open orders"
- https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order : "Cannot be used with `reduceOnly` parameter"
- https://developers.binance.com/docs/derivatives/change-log : "Effective on 2025-12-09, USDⓈ-M Futures will migrate conditional orders to the Algo Service"

## Verdict
NOT WEB-VERIFIABLE (needs a Binance futures testnet or live probe with his key (a drill), since the official docs are silent)

## What it changes in the plan
U8's 'Settled by: SI6 against DOC' cannot settle it: DOC is silent. SI6's FakeBinance must model both coexistence and refusal (-4130 and -2022), the G14 (6) zero-gap bridge must work in both cases, and the real answer needs a testnet or drill probe.
