# Independent recheck (Kimi Code, 2026-10-23 ~23:40 local, P5-P1 second reading)

Kimi Code re-read the official Binance pages for the plan's 7 P1-listed facts on 2026-10-23
(~22:30-23:40 local), NOT knowing Claude's lane-B set (F01-F23) existed: the canonical
`.cache/p5-design/verify/` folder did not exist when Kimi checked at ~16:40, and Claude's copy
landed at 17:44 (HANDOFF "Now" 17:55). This file keeps only what the second reading ADDS to
F01-F09; the seven duplicate files Kimi wrote were removed. Kimi's sources: the legacy
developers.binance.com `/docs/derivatives/...` pages (extracted fine) and the official
`/docs/derivatives/change-log` full text (last modified 2026-07-09 + later entries present).

| His | His verdict | Kimi's independent reading | Delta |
|---|---|---|---|
| F01 CM algoOrder params | STILL UNVERIFIED | UM `New Algo Order` page documents the CONDITIONAL field set (clientAlgoId, triggerPrice, price, quantity, timeInForce, positionSide, reduceOnly, closePosition, workingType, priceProtect, priceMatch, selfTradePreventionMode, activatePrice, callbackRate, goodTillDate; response algoId/algoStatus/triggerTime); CM page would not render for Kimi either | confirms his; adds the UM field list as the integration-aligned reference |
| F02 -4120 date | STILL UNVERIFIED (no date) | change-log 2025-12-09: "Effective on 2025-12-09, USDⓈ-M Futures will migrate conditional orders to the Algo Service... The error code `-4120` STOP_ORDER_SWITCH_ALGO will be encountered"; change-log 2026-06-10: CM-UM integration "Effective Date: 2026-06-30"; CM New Order page: "After CM migration, stop-type values ... will return `-4120`. Use the new `/dapi/v1/algoOrder` endpoint instead."; UM error-code page (last modified 2026-10-20) names `-4120 STOP_ORDER_SWITCH_ALGO` | ADDS dated official anchors: UM date VERIFIED 2025-12-09; CM date = the documented CM-UM effective date 2026-06-30 (inference from the two official texts, not a literal "-4120 on dapi from X" line) |
| F03 ALGO_UPDATE delivery | STILL UNVERIFIED | change-log 2025-12-09 (UM): "Websocket User Stream Update - New algo order event: `ALGO_UPDATE`"; 2025-12-10: "`CONDITIONAL_ORDER_TRIGGER_REJECT` will be deprecated effective December 15, 2025. Any conditional order rejection reasons are provided within the `ALGO_UPDATE` event."; 2026-04-14 papi: `ALGO_UPDATE` from 2026-04-28 | confirms his for CM (no literal dstream line captured by either reading); ADDS the explicit UM citations |
| F04 single-algo GET | STILL UNVERIFIED (CM) | `GET /fapi/v1/algoOrder` "Query an algo order" (change-log 2025-12-09, UM) | confirms his for CM; UM documented |
| F05a settlement prefix fapi | VERIFIED | Kimi found only community evidence (dev.binance.vision testnet thread 2021, ccxt comment) | his is STRONGER (official UM pages); Kimi's weaker file removed |
| F05b settlement prefix dapi | CONTRADICTED (delivery_autoclose- on the CM page) | Kimi found nothing official | his finding stands alone; Kimi had nothing |
| F06 delivery cancels orders | STILL UNVERIFIED (FAQ/blog conflict) | Kimi found no official statement | his is deeper (FAQ 2026-01-02 vs blog 2020-06-12); Kimi's removed |
| F07 countdownCancelAll algo scope | STILL UNVERIFIED | official wording: "Cancel all open orders of the specified symbol at the end of the specified countdown." + official separate endpoint `DELETE /fapi/v1/algoOpenOrders` "Cancel all open algo (conditional) orders on a symbol, including TP/SL and trailing stop orders on USD-M Futures" (trade/rest-api/Cancel-All-Algo-Open-Orders, fetched 2026-10-23) | ADDS structural evidence: algo orders are a separate family with their own cancel-all, so the kill path must arm BOTH endpoints; consistent with his verdict |
| F08 TradFi error code | STILL UNVERIFIED | signing endpoints dated: fapi 2025-12-11, papi 2026-04-08, eapi 2026-07-09 (change-log); no error code on the error-code page | confirms his; adds the endpoint dates |
| F09 listenKey account/key | STILL UNVERIFIED (per key) | UM page: "If the account has an active `listenKey`, that `listenKey` will be returned..."; CM page: "a `POST` on an account with an active `listenKey` will return the currently active `listenKey`..." | AGREES with his account-vs-key nuance; same two official texts |

Net: no verdict of F01-F09 is contradicted; F02 gains dated official anchors (UM 2025-12-09,
CM 2026-06-30 via the CM-UM integration) and F07 gains the separate algo cancel-all endpoint.
Everything else Kimi wrote duplicated his set and was removed.
