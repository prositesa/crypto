# Binance futures order mechanics - running notes (investigator scratch, 2026-10-15)

## Change log (https://developers.binance.com/docs/derivatives/change-log), read 2026-10-15
- 2025-11-06: conditional orders -> Algo Service effective 2025-12-09; /fapi/v1/algoOrder; algoOrder.place/cancel WS API; -4120 STOP_ORDER_SWITCH_ALGO on old endpoints; ALGO_UPDATE; modification of untriggered conditional not supported; no margin check before trigger; GTE_GTC depends only on positions.
- 2025-12-10: CONDITIONAL_ORDER_TRIGGER_REJECT deprecated eff 2025-12-15 -> rejection reasons in ALGO_UPDATE.
- 2025-12-29: MAX_NUM_ALGO_ORDERS filter removed; conditional order limit 200 across all symbols.
- 2025-12-11: GET /fapi/v1/tradingSchedule, POST /fapi/v1/stock/contract (TradFi-Perps agreement), WS API tradingSession.
- 2025-11-18: RPI order type (timeInForce RPI) for USD-M.
- 2025-10-21 (eff 10-23): priceMatch OPPONENT_10, OPPONENT_20 temporarily removed from place/amend.
- 2025-10-20 (eff 10-23): ORDER_TRADE_UPDATE adds expire reason `er` (UM). CM 2025-12-09 (eff 12-10).
- 2025-10-14: -1008 message: "Request throttled by system-level protection. Reduce-only/close-position orders are exempt."
- 2025-10-09: symbols may contain Chinese chars; URL-encode.
- 2025-07-25: -4109 account inactive.
- 2025-02-20: COIN-M WS API wss://ws-dapi.binance.com/ws-dapi/v1 from 2025-02-25.
- 2026-03-05 / 04-02: WS routed paths /public /market /private; legacy fstream /ws /stream decommissioned 2026-04-23.
- 2026-04-14: PM UM algo endpoints 2026-04-28.
- 2026-05-11: -4531 changing UM dualSidePosition if CM has open positions/orders.
- 2026-06-10 (eff 06-30): CM-UM architecture integration (see notice).
- 2026-06-20: POST /fapi/v1/algoOrder weight follows order rate limits.
- 2026-06-29: CM countdownCancelAll suspended during migration; restored after CM resumes.
- 2026-07-21 (eff 07-30): modifyId on PUT order / order.modify; ORDER_TRADE_UPDATE AMENDMENT adds `M`.
- 2026-07-29: historicalTrades weight 20->200.
- 2026-08-07: ACCOUNT_UPDATE adds `S` for FUNDING_FEE; ALGO_UPDATE adds `ia` placeholder.
- 2026-08-21: ALGO_UPDATE `ia` active; trailing stop may send two NEW pushes.
- 2026-08-25: GET /fapi/v1/allOrders symbol optional.
- 2026-09-15: PUT /fapi/v1/order & order.modify add optional reduceOnly (skips min_notional only if original reduce-only).
- 2026-09-21: tradingSchedule FX sessions.
- 2026-09-28: -4425.

## CM-UM notice https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice
- dualSidePosition shared UM+CM; -4067/-4068.
- STP: UM setting applies.
- Shared rate limits: IP 2400/min fapi+dapi; orders 1200/min + 300/10s shared.
- Order place/modify/cancel responses drop avgPrice, cumQuote/cumBase.
- PUT /dapi/v1/order requires price and quantity (-1102).
- CM algo endpoints POST /dapi/v1/algoOrder, GET /dapi/v1/openAlgoOrders, DELETE /dapi/v1/algoOrder; C.6 -4120 on CM stop types "after delayed effective date TBA".
- GET /dapi/v1/openOrders invalid symbol -> -1121.
- maintenance errors -1016, 239999, -1109.

## General info UM https://developers.binance.com/docs/derivatives/usds-margined-futures/general-info
- REST https://fapi.binance.com ; testnet REST https://demo-fapi.binance.com ; testnet WS wss://demo-fstream.binance.com
- 503 "Unknown error, please check your request or try again later." = execution status UNKNOWN (may have succeeded) -> verify via WS or orderId query; may or may not count.
- 503 "Service Unavailable." = failure, retry w/ backoff, not counted. "Internal error; unable to process your request. Please try again." = failure, can resend.
- -1008 throttled: failure; applies to POST order, batchOrders, order/test; close-position, reduce-only, cancel exempt; not counted.
- 403 WAF; 408 backend timeout; 429; 418 ban 2 min -> 3 days.
- X-MBX-USED-WEIGHT-(n)(l) per IP; X-MBX-ORDER-COUNT-(n)(l) per account; rejected orders not guaranteed to include header.
- recvWindow default 5000; algoOrder page says max 60000. timestamp < serverTime+1000 && serverTime-timestamp <= recvWindow.
- Signing: HMAC SHA256 and RSA (PKCS#8) documented on REST general-info.

## WS API UM https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-api-general-info
- wss://ws-fapi.binance.com/ws-fapi/v1 ; testnet wss://testnet.binancefuture.com/ws-fapi/v1
- 24h connection; server ping every 3 min, pong within 10 min.
- IP weight pool of WS API separate from REST, except order place/modify/cancel share. ORDERS per UID shared with REST.
- handshake 5 weight; session.logon/status/logout weight 2; "Only Ed25519 keys are supported for this feature" (session logon).
- key revoked mid-session -> 401 -2015.

## User data streams
- POST/PUT/DELETE /fapi/v1/listenKey weight 1; 60 min validity; start returns existing key and extends 60 min.
- Routed: wss://fstream.binance.com/private/ws?listenKey=<k>&events=ORDER_TRADE_UPDATE/ACCOUNT_UPDATE ; /private/stream?listenKey=..&events=..; multiple listenKeys allowed. Legacy /ws /stream decommissioned 2026-04-23 (WS change notice).

## UM trade endpoints (legacy-docs pages, which carry the July 2026 modifyId so they are current)
- POST /fapi/v1/order: order 1/10s + 1/1m, IP 0. types listed LIMIT, MARKET, STOP..TRAILING but no stopPrice/closePosition/workingType/priceProtect/activationPrice/callbackRate param -> conditional via algo (-4120). STP default EXPIRE_MAKER (batch page says NONE: doc inconsistency). newClientOrderId ^[\.A-Z\:/a-z0-9_-]{1,36}$ unique among open orders. GTD: goodTillDate > now+600s, < 253402300799000, second precision. TIF GTC IOC FOK GTX GTD RPI.
- Response no longer avgPrice/cumQuote (CM-UM notice C.1); fields clientOrderId cumQty executedQty orderId origQty price reduceOnly side positionSide status stopPrice closePosition symbol timeInForce type origType updateTime workingType priceProtect priceMatch selfTradePreventionMode goodTillDate.
- POST /fapi/v1/order/test (legacy page still lists stopPrice etc.; "will not be submitted to matching engine"; weight not listed; -1008 applies).
- PUT /fapi/v1/order: LIMIT only; quantity+price mandatory; priceMatch alt; modifyId; reduceOnly (-5047); requeued; cancelled if partially filled and new qty <= executedQty, or GTX would take; < 10000 modifications per order; order 1/10s+1/1m, IP 0.
- POST /fapi/v1/batchOrders: max 5; order 5/10s + 1/1m; IP 5; processed concurrently; response order = request order; element errors as {code,msg}.
- PUT /fapi/v1/batchOrders: max 5; same weights.
- DELETE /fapi/v1/batchOrders: max 10 ids; weight 1.
- DELETE /fapi/v1/order weight 1; DELETE /fapi/v1/allOpenOrders weight 1 (regular orders); DELETE /fapi/v1/algoOpenOrders (algo).
- POST /fapi/v1/countdownCancelAll weight 10; countdownTime ms, 0 stops; check ~10ms; example 30s heartbeat with 120000.
- GET /fapi/v1/order weight 1; not found if CANCELED/EXPIRED no fills & >3 days, or >90 days. orderId self-increment per symbol.
- GET /fapi/v1/openOrders 1 with symbol, 40 without. GET /fapi/v1/openOrder (single).
- GET /fapi/v1/allOrders weight 5; limit 500/1000; window < 7 days; symbol optional since 2026-08-25.
- GET /fapi/v1/userTrades weight 5; 7d window; 3 months.
- algo: POST/GET/DELETE /fapi/v1/algoOrder, DELETE /fapi/v1/algoOpenOrders, GET /fapi/v1/openAlgoOrders, GET /fapi/v1/allAlgoOrders.
- WS API methods: order.place, order.modify, order.cancel, order.status, algoOrder.place, algoOrder.cancel, account.status/balance/position (v2), userDataStream.start/ping/stop (no subscribe).

## UDS events (https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/user-data-streams.md)
- MARGIN_CALL, ACCOUNT_UPDATE, ORDER_TRADE_UPDATE, ACCOUNT_CONFIG_UPDATE, TRADE_LITE, CONDITIONAL_ORDER_TRIGGER_REJECT (deprecated 2025-12-15), STRATEGY_UPDATE, GRID_UPDATE (dep), ALGO_UPDATE, listenKeyExpired.
- er codes 0..9; c prefixes autoclose- / adl_autoclose / settlement_autoclose- (legacy event page).
- ALGO_UPDATE fields caid aid at o s S ps f q X ai ap aq act tp p V wt pm cp pP R tt gtd rm ia.

## LIVE (public GET only, 2026-10-15 ~11:30 UTC; total ~9 requests, peak used weight seen 95/2400)
- fapi exchangeInfo rateLimits: REQUEST_WEIGHT 2400/1m; ORDERS 1200/1m; ORDERS 300/10s.
- 927 UM symbols: PERPETUAL TRADING 568, SETTLING 133, PENDING_TRADING 1; TRADIFI_PERPETUAL TRADING 221; CURRENT_QUARTER 2 (BTCUSDT_261225, ETHUSDT_261225; deliveryDate 1798185600000 = 2026-12-25 08:00 UTC); NEXT_QUARTER 2 (_270326).
- All UM symbols: orderTypes LIMIT MARKET STOP STOP_MARKET TAKE_PROFIT TAKE_PROFIT_MARKET TRAILING_STOP_MARKET; timeInForce GTC IOC FOK GTX GTD (no RPI listed); filters PRICE_FILTER LOT_SIZE MARKET_LOT_SIZE MAX_NUM_ORDERS(200) MIN_NOTIONAL PERCENT_PRICE POSITION_RISK_CONTROL(905, all NONE); no MAX_NUM_ALGO_ORDERS.
- MIN_NOTIONAL: 5 for 917 symbols, 20 for 6, 50 for 3 (BTCUSDT=50, BTCUSDC=50), 0.001 for 1.
- triggerProtect BTCUSDT 0.05, XAUUSDT 0.02, TSLAUSDT 0.03; marketTakeBound same; maxMoveOrderLimit 10000 everywhere.
- TradFi: underlyingType EQUITY 183, HK_EQUITY 15, COMMODITY 8, KR_EQUITY 8, PREMARKET 4, CN_EQUITY 2, FX 1; marginAsset USDT 220, USD1 1.
- dapi exchangeInfo: rateLimits REQUEST_WEIGHT 2400/1m, ORDERS 1200/1m (no 10s entry); 30 symbols (20 PERP, 5 CQ, 5 NQ); TIF GTC IOC FOK GTX (no GTD); filters incl MAX_NUM_ALGO_ORDERS 20, no MIN_NOTIONAL; BTCUSD contractSize 100.
- x-mbx-used-weight-1m went 92,93,94 on fapi then 95 on dapi within the same minute: consistent with the shared fapi+dapi IP pool (CM-UM notice A.3), not proof (other agents share the IP).
- GET /fapi/v1/tradingSchedule (weight 5): EQUITY sessions OVERNIGHT 00:00-08:00, PRE_MARKET 08:00-13:30, REGULAR 13:30-20:00, AFTER_MARKET 20:00-24:00 UTC (Oct 2026), NO_TRADING (weekend); KR/HK/CN/COMMODITY/FX REGULAR|NO_TRADING.
- SKHYNIXUSDT (KR_EQUITY) and MINIMAXUSDT (HK_EQUITY) printed trades at 11:33-11:34 UTC while their underlying sessions were NO_TRADING -> perps keep trading; all 221 TradFi symbols status TRADING.

## Other docs
- STP FAQ: taker's mode decides; Modify resets STP to NONE; STP for GTC/IOC/GTD only; tradeGroupId (-1 = none); X=EXPIRED_IN_MATCH; V field.
- forceOrders GET /fapi/v1/forceOrders weight 20 (symbol) / 50; autoCloseType LIQUIDATION|ADL; 90 days.
- adlQuantile weight 5; 0..4; 30 s refresh.
- rateLimit/order weight 1.
- apiTradingStatus weight 1/10; UFR IFER GCR DR TMV.
- orderAmendment weight 1; 3 months.
- positionRisk v3 weight 5 (only symbols with position or open orders); account v3 weight 5.
- Delivery FAQ: last Friday of quarter 08:00 UTC; settlement = mean of index sampled each second over last 30 min; reduce-only 10 min before delivery; settlement fee = taker fee; may be postponed.
- Liquidation FAQ: cancel all open orders (cross: all symbols; isolated: that symbol), IOC partial, insurance fund, ADL last.
- Rate limits FAQ (updated 2026-06-30): 2400/min per IP, 1200/min per account/sub-account, 300/10s USD-M.
- Quant rules FAQ: UFR/GCR/IFER/DR, 10-min cycles, -4400 reduce-only lock.
