# BX - Binance USDⓈ-M Futures: execution, reconciliation and data facts

> **Historical platform research:** Windows-specific findings and commands below describe the original 2026-10-08/09 investigation. They are not current runtime or deployment instructions, and their probe results are not Linux evidence. All product runtime belongs on Linux in the CCR2116 router containers; the laptop is a development, test, sync and browser client. [Rules precedence](../spec/RULES-PRECEDENCE.md) and [current architecture](../ARCHITECTURE.md) govern current platform work. This annotation makes no new claim about provider capabilities or completed deployment.


Research note for the architecture documents (EXECUTION, RECONCILIATION, TOOLS, SECURITY). Date of reading: 2026-10-08. Scope: Binance USDⓈ-M Futures only (spec 30, UD-05). No implementation code.

## 0. How to read

**Tags.** `V` = VERIFIED: read in an official Binance source in this session (source id in the Src column, URLs in 0.1). `RV` = REQUIRES_VERIFICATION: not read, ambiguous, contradictory between pages, or only inferred; it must be proven by a probe (section 16) before money depends on it. No third-party blog is used as evidence anywhere in this note. Web search was used only to locate official pages.

**Extraction class** (the Src column ends with one of these):

| Class | Meaning | Reliability note |
|---|---|---|
| RAW | Markdown text of the official page read verbatim from disk | Highest |
| FETCH | Page text passed through the fetch tool's summarising model; numbers, names and enums copied, wording paraphrased | Re-check numbers before use; the tool truncates long pages |
| CONN | Comments and types in Binance's own connector repository (`binance/binance-connector-js`, USDⓈ-M client), generated from the same API definitions | May lag the site; where it conflicts with RAW, RAW wins |

**Pages that could not be read directly.** The developer site serves the per-endpoint pages Cancel Order, Current All Open Orders, Current All Algo Open Orders, Query Current Open Order, Test Order, Position Information V2/V3, Change Initial Leverage, Change Margin Type only inside one oversized "Trade" page that the fetch tool truncates after "New Order". Their facts come from CONN comments and are tagged CONN. Response-field lists for those endpoints are therefore weaker than for the rest.

**Stable IDs.** BX-ENV (environments), BX-SEC (keys), BX-TIME, BX-RL (rate limits), BX-ORD (orders), BX-LIF (lifecycle and fills), BX-ERR (errors and unknown outcomes), BX-CXL (cancel/modify), BX-ALG (algo/conditional orders), BX-ACC (account configuration), BX-FLT (filters), BX-STR (streams), BX-FND (funding), (section 13 market-data rows are cited by section number), BX-DC (design consequences), BX-PROBE (probes), BX-CFG (configuration keys). Every threshold named BX-CFG-xx is "proposed default - to be calibrated by evidence", never a fact.

### 0.1 Source index

Base `B` = `https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/`. A full URL is `B` followed by the file shown. The same pages are served in rendered form under `https://developers.binance.com/docs/derivatives/usds-margined-futures/`.

| Id | Source | Class |
|---|---|---|
| S1 | General Info, `B`+`general-info.md` | RAW |
| S2 | Error Codes, `B`+`error-code.md` | RAW |
| S3 | Public Endpoints Info, enums and filters, `B`+`common-definition.md` | RAW |
| S4 | Change Log, `B`+`change-log.md` (entries 2026-09-28 back to 2020-05-06 as served) and https://developers.binance.com/docs/derivatives/change-log | RAW, FETCH |
| S5 | User Data Streams, `B`+`user-data-streams.md` | RAW |
| S6 | Important WebSocket Change Notice, `B`+`websocket-market-streams/Important-WebSocket-Change-Notice.md` | RAW |
| S7 | Websocket Market Streams connection page, `B`+`websocket-market-streams/Connect.md` | RAW |
| S8 | How to manage a local order book correctly, `B`+`websocket-market-streams/How-to-manage-a-local-order-book-correctly.md` | RAW |
| S9 | Important CM-UM Integration Notice, https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice.md | RAW |
| S10 | Quick Start, `B`+`quick-start.md` | RAW |
| S11 | REST Trade endpoints https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api (readable part: Change Multi-Assets Mode ... New Order) | FETCH |
| S12 | REST Account endpoints https://developers.binance.com/docs/derivatives/usds-margined-futures/account/rest-api | FETCH |
| S13 | REST Market Data endpoints https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api (readable part: ADL Risk ... RPI Order Book) | FETCH |
| S14 | WebSocket API Trade methods https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/websocket-api | FETCH |
| S15 | WebSocket API General Info, `B`+`websocket-api-general-info.md` and https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-api-general-info | RAW, FETCH |
| S16 | API reference index https://developers.binance.com/en/docs/llms.txt (endpoint inventory with methods and paths) | FETCH |
| S17 | Official connector, folder `clients/derivatives-trading-usds-futures` under https://github.com/binance/binance-connector-js (files `src/rest-api/modules/*.ts`, `src/rest-api/types/*.ts`, `src/websocket-streams/types/*.ts`) | CONN |
| S18 | Get API Key Permission https://developers.binance.com/docs/wallet/account/api-key-permission | FETCH |
| S19 | Binance support: How to Create API Keys https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072 (support center, not the developer site) | FETCH |
| S20 | Binance support: How to Test My Functions on Binance Testnet, updated 2025-10-06 https://www.binance.com/en/support/faq/how-to-test-my-functions-on-binance-testnet-ab78f9a1b8824cf0a106b4229c76496d | FETCH |
| S21 | Binance support: Introduction to Binance Futures Funding Rates https://www.binance.com/en/support/faq/introduction-to-binance-futures-funding-rates-360033525031 | FETCH |
| S22 | Binance support: How to Access Mock Trading in Binance Futures, updated 2025-09-17 https://www.binance.com/en/support/faq/how-to-access-mock-trading-in-binance-futures-b3706b248f2b4b1caabb4bf253bf067f | FETCH |
| S23 | Spot demo mode general info (Spot only, used for contrast) https://developers.binance.com/en/docs/products/spot/demo-mode/general-info.md | RAW |
| S24 | binance/binance-public-data README https://github.com/binance/binance-public-data | FETCH |

## 1. Findings that change the design

| # | Finding | Status | Src | Consequence |
|---|---|---|---|---|
| 1 | Conditional orders (`STOP`, `STOP_MARKET`, `TAKE_PROFIT`, `TAKE_PROFIT_MARKET`, `TRAILING_STOP_MARKET`) moved to a separate Algo Service effective 2025-12-09. `POST /fapi/v1/order` and `batchOrders` reject them with `-4120`. Algo orders have their own ids (`algoId`, `clientAlgoId`), endpoints, statuses and a separate stream event `ALGO_UPDATE`. The recalled December 2025 move is confirmed. | V | S4 RAW, S2 RAW | Every protection check must query two order stores. BX-ALG |
| 2 | Placement, modify and cancel responses no longer carry `avgPrice` or `cumQuote` (they were always 0 in the ack). Fill price must come from `GET /fapi/v1/order` or `userTrades`. | V | S9 RAW | Spec 15 `average_price` cannot come from the place call. BX-DC-04 |
| 3 | `newClientOrderId` is documented as "unique among open orders", not unique forever. Duplicate id error is `-4116`. | V (wording) / RV (scope) | S17 CONN, S2 RAW | A resend after the first order filled may not be blocked by the duplicate check, which is why a blind resend (spec 17) is unsafe. BX-DC-03 |
| 4 | HTTP 503 "Unknown error, please check your request or try again later.", `-1006` and `-1007` mean execution status unknown. HTTP 503 "Service Unavailable." and `-1008` are 100 percent failures. | V | S1 RAW, S2 RAW | Outcome taxonomy with an INDETERMINATE class. BX-ERR |
| 5 | The user data stream has no sequence number or update id in any model read; only `E` and `T`, strictly ordered within one event type on one connection. No replay of missed messages is documented. | V (models) | S5 RAW, S17 CONN | Reconnect always triggers a REST resync. BX-STR |
| 6 | WebSocket URLs split into `/public`, `/market`, `/private`. Legacy `/ws` and `/stream` were to be decommissioned on 2026-04-23. | V | S6 RAW, S7 RAW | Use routed URLs only. BX-ENV-02 |
| 7 | Testnet host is contradictory in the docs (`demo-fapi.binance.com` vs `testnet.binancefuture.com`). Futures demo fidelity vs live is not documented. | V (conflict) / RV | S1 RAW, S15, S20 | Base URLs are configuration; a host probe is mandatory. BX-ENV-04 |
| 8 | A system-generated (HMAC) key without an IP allowlist is read-only. Trading needs an IPv4 allowlist or a self-generated key (Ed25519 or RSA). | V | S19 FETCH | A home PC with a changing IP cannot use trade-enabled HMAC. Key type becomes a user decision. BX-SEC |
| 9 | Since 2026-06-30 USDⓈ-M and COIN-M share `dualSidePosition`, one IP weight pool (2400 per minute) and one order pool (1200 per minute and 300 per 10 seconds). | V | S9 RAW | Preflight must check the COIN-M side is flat. BX-ACC-01 |
| 10 | Untriggered conditional orders cannot be modified, and there is no margin check before they trigger; a triggered algo order can end `REJECTED`. | V | S4 RAW, S5 RAW | A resting stop is not a guaranteed exit. Replace is cancel plus place. BX-ALG |

## 2. Environments and endpoints

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-ENV-01 | Production REST base `https://fapi.binance.com`. All timestamps are milliseconds; data ascending. | V | S1 RAW |
| BX-ENV-02 | Production WebSocket root `wss://fstream.binance.com` with routed paths: `/public` (bookTicker, `!bookTicker`, partial and diff depth), `/market` (aggTrade, markPrice, kline, continuousKline, miniTicker, ticker, forceOrder, compositeIndex, contractInfo, assetIndex), `/private` (user data). Unrouted connections receive only `/public` data. Legacy `/ws` and `/stream` were announced to end 2026-04-23. | V | S6 RAW, S7 RAW |
| BX-ENV-03 | User data URL form 1: `wss://fstream.binance.com/private/ws/<listenKey>`. Form 2: `wss://fstream.binance.com/private/ws?listenKey=<k>&events=ORDER_TRADE_UPDATE/ACCOUNT_UPDATE` (events subset syntax shown). Combined: `.../private/stream?listenKey=<k1>&events=...&listenKey=<k2>&events=...`. Behaviour when `events` is omitted is not stated. | V (forms) / RV (omitted events) | S5 RAW, S6 RAW |
| BX-ENV-04 | Test environment conflict. General Info: REST `https://demo-fapi.binance.com`, WebSocket `wss://demo-fstream.binance.com`. Quick Start: Futures testnet is "only available via the API"; keys are created on the Futures Demo Trading page. Support page (2025-10-06): Futures Demo Trading at `https://demo.binance.com/en/futures`, API Management at `https://demo.binance.com/en/my/settings/api-management`. The WebSocket API General Info and the Trade endpoint pages still show `https://testnet.binancefuture.com` and `wss://testnet.binancefuture.com/ws-fapi/v1`. Support says Mock Trading "has transitioned to Binance Demo Trading". | V (conflict exists) / RV (which host a demo key authenticates on) | S1 RAW, S10 RAW, S15, S11, S20, S22 |
| BX-ENV-05 | Futures demo versus live fidelity (prices, books, fills, filters, rate limits, algo service, stream events) is not documented for Futures. The Spot demo page states that IP limits, unfilled-order counts and exchange filters match live exactly in Demo Mode and that prices and books are "modeled to closely resemble" live; this is Spot only. | V (Spot statement) / RV (Futures) | S23 RAW |
| BX-ENV-06 | WebSocket API (order entry over WebSocket): production `wss://ws-fapi.binance.com/ws-fapi/v1`. Session logon supports Ed25519 keys only. Order methods: `order.place` (LIMIT or MARKET), `order.modify`, `order.cancel`, `order.status`, `algoOrder.place`, `algoOrder.cancel`, `account.position`, `v2/account.position`. The page has no guidance on unknown execution status. Not recommended for the first build (REST has the documented 503 guidance). | V | S14, S15 |
| BX-ENV-07 | Symbols may contain non-ASCII characters (example from `exchangeInfo`: a Chinese-named USDT symbol since 2025-10-09). Such symbols must be percent-encoded (UTF-8) in requests; push messages may carry them. | V | S4 RAW |
| BX-ENV-08 | `contractType` enum in definitions: `PERPETUAL`, `CURRENT_MONTH`, `NEXT_MONTH`, `CURRENT_QUARTER`, `NEXT_QUARTER`, `PERPETUAL_DELIVERING`. `continuousKlines` additionally accepts `TRADIFI_PERPETUAL`. An endpoint to sign the TradFi-Perps agreement exists (`POST /fapi/v1/stock/contract`, added 2025-12-11); whether trading them requires it is not stated here. The crypto universe filter must exclude them (BX-DC-16). | V | S3 RAW, S13, S4 RAW |

## 3. API keys, signing, permissions

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-SEC-01 | Key goes in header `X-MBX-APIKEY`. Endpoint security types: NONE; MARKET_DATA and USER_STREAM (key only, no signature); TRADE and USER_DATA (key plus `signature`). Keys can be restricted by endpoint type; by default a key can access all secure routes. | V | S1 RAW |
| BX-SEC-02 | HMAC SHA256 over the concatenated query string and body; `signature` must be last; not case sensitive. RSA supported in PKCS#8 (RSASSA-PKCS1-v1_5, SHA-256, base64 then URL-encode). | V | S1 RAW |
| BX-SEC-03 | Ed25519: documented for WebSocket API `session.logon` ("only Ed25519 keys are supported for this feature"). The REST General Info page documents HMAC and RSA only. Support lists key types: system-generated HMAC, self-generated Ed25519 or RSA. Whether `fapi` REST accepts Ed25519 signatures is not stated. | V (WS, support) / RV (REST) | S15, S19, S1 RAW |
| BX-SEC-04 | "Unrestricted-IP-Access HMAC API Key(s) won't have any permission other than reading." To enable other permissions: add IPv4 restrictions, use a self-generated key, or disable default security controls (rule since 2023-01-30). Withdrawal permission requires an IPv4 allowlist. New keys default to "Enable Reading". Futures permission cannot be enabled on a key created before the Futures account was enabled. | V | S19, S10 RAW |
| BX-SEC-05 | Programmatic permission read: `GET /sapi/v1/account/apiRestrictions` on `https://api.binance.com` (not the `fapi` host), SIGNED USER_DATA, weight 1. Response keys: `ipRestrict`, `createTime`, `enableReading`, `enableWithdrawals`, `enableInternalTransfer`, `enableMargin`, `enableFutures`, `permitsUniversalTransfer`, `enableVanillaOptions`, `enableFixApiTrade`, `enableFixReadOnly`, `enableSpotAndMarginTrading`, `enablePortfolioMarginTrading`. The page defines no field semantics (names only) and states no permission needed to call it. | V (endpoint, keys) / RV (semantics, callable by a futures-only key) | S18 |
| BX-SEC-06 | `canWithdraw` appears in `GET /fapi/v2/account` and `GET /fapi/v1/accountConfig` responses without a definition. It may describe the account, not the key. It must not be used as proof that the key cannot withdraw. | V (field exists) / RV (meaning) | S12 |
| BX-SEC-07 | Key and signature errors: `-1002` not authorized, `-1022` invalid signature, `-2014` API-key format invalid, `-2015` "Invalid API-key, IP, or permissions for action", `-4056` invalid api key type, `-4057` invalid api public key. A WebSocket API session is revoked after the next request if the key becomes invalid (IP not allowlisted, key deleted, missing permission). | V | S2 RAW, S15 |
| BX-SEC-08 | `ACCOUNT_UPDATE` carries a reason `m` that includes `DEPOSIT`, `WITHDRAW`, `WITHDRAW_REJECT`, `ADMIN_WITHDRAW`, `ADMIN_DEPOSIT`, `MARGIN_TRANSFER`, `ASSET_TRANSFER`, `AUTO_EXCHANGE`. An unexpected `WITHDRAW` or `ADMIN_WITHDRAW` is an alarm signal for a key that must not withdraw. | V | S5 RAW |

## 4. Time and rate limits

### 4.1 Time

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-TIME-01 | SIGNED requests need `timestamp` (ms). Accepted only if `timestamp < serverTime + 1000` and `serverTime - timestamp <= recvWindow`. `recvWindow` defaults to 5000 and "5000 or less" is recommended. Account endpoints list `recvWindow` max 60000. | V | S1 RAW, S12 |
| BX-TIME-02 | Error `-1021`: "Timestamp for this request is outside of the recvWindow" and "...was 1000ms ahead of the server's time". Error `-5028`: "Timestamp for this request is outside of the ME recvWindow" (a second check at the matching engine). | V | S2 RAW |
| BX-TIME-03 | `GET /fapi/v1/time`, weight 1, returns `serverTime` in ms. The `serverTime` inside `exchangeInfo` is marked ignorable in favour of this endpoint. | V | S13 |
| BX-TIME-04 | Machine fact: the Windows Time service was stopped on the user's PC. A local clock more than 1000 ms ahead produces `-1021` for every signed call. | V (machine fact) | user-decisions.md |

### 4.2 Limits

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-RL-01 | Two limiters: `REQUEST_WEIGHT` per IP (example 2400 per minute) and `ORDERS` per account (example 1200 per minute). After the CM-UM integration the account order budget is 1200 per minute and 300 per 10 seconds, shared by `fapi` and `dapi`; IP weight 2400 per minute is shared too. Live values are in `exchangeInfo.rateLimits` and `GET /fapi/v1/rateLimit/order` (Query User Rate Limit, weight 1). | V | S3 RAW, S9 RAW, S16, S17 CONN |
| BX-RL-02 | Every response carries `X-MBX-USED-WEIGHT-(n)(letter)`; order responses carry `X-MBX-ORDER-COUNT-(n)(letter)` (10S and 1M seen); rejected orders may lack it. `GET /fapi/v1/ticker/bookTicker` returns an inaccurate `X-MBX-USED-WEIGHT-1M`; ignore it there. | V | S1 RAW, S17 CONN |
| BX-RL-03 | HTTP 429 on breaking a limit; continuing yields HTTP 418 IP ban, scaling from 2 minutes to 3 days. IP limits are per IP, not per key. Binance may tighten limits for abusers. The docs strongly recommend WebSocket streams over polling. | V | S1 RAW |
| BX-RL-04 | Order-placing calls: `POST /fapi/v1/order` and `PUT /fapi/v1/order`: IP weight 0, order counters 1 (10s) and 1 (1m). `POST /fapi/v1/batchOrders` (max 5 orders): IP weight 5, order counters 5 (10s) and 1 (1m). `POST /fapi/v1/algoOrder`: IP weight 0, order counters 1 and 1 since 2026-06-20. Cancels cost IP weight 1. | V | S11, S4 RAW |
| BX-RL-05 | `-1008` system throttle applies to `POST /fapi/v1/order`, `POST /fapi/v1/batchOrders`, `POST /fapi/v1/order/test`. Exempt: close-position (`closePosition=true`), `reduceOnly=true` with `positionSide=BOTH`, `LONG`+`SELL`, `SHORT`+`BUY`, and cancels. It is a 100 percent failure and not counted toward limits. | V | S1 RAW |
| BX-RL-06 | WebSocket market connection: 10 incoming messages per second, 1024 streams per connection (raised from 200 on 2025-07-02), lowercase symbols, ping every 3 minutes, disconnect after 10 minutes without a pong, connection valid 24 hours, repeated disconnects can lead to an IP ban. WebSocket API: handshake costs 5 weight, ping/pong 5 per second, `ORDERS` limit shared with REST. | V | S7 RAW, S4 RAW, S15 |

Weights of the endpoints the tool catalogue needs:

| Endpoint | IP weight | Note | Src |
|---|---|---|---|
| `GET /fapi/v1/exchangeInfo` | 1 | | S13 |
| `GET /fapi/v1/depth` | 2 (limit 5 to 50), 5 (100), 10 (500), 20 (1000) | | S13 |
| `GET /fapi/v1/klines` | 1 (limit 1-99), 2 (100-499), 5 (500-1000), 10 (over 1000) | max limit 1500 | S13 |
| `GET /fapi/v1/aggTrades` | 20 | | S13 |
| `GET /fapi/v1/trades` | 5 | | S13 |
| `GET /fapi/v1/historicalTrades` | 200 (raised from 20 on 2026-07-29) | MARKET_DATA key | S4 RAW, S13 |
| `GET /fapi/v1/premiumIndex` | 1 with symbol, 10 without | | S13 |
| `GET /fapi/v1/fundingRate`, `GET /fapi/v1/fundingInfo` | 0 | share 500 requests per 5 minutes per IP | S13, S17 |
| `GET /fapi/v1/openInterest` | 1 | | S13 |
| `GET /futures/data/openInterestHist`, `.../globalLongShortAccountRatio` | 0 | 1000 requests per 5 minutes per IP | S13, S17 |
| `GET /fapi/v1/ticker/bookTicker` | 2 single, 5 all | public; an array of `symbol`, `bidPrice`, `bidQty`, `askPrice`, `askQty`, `time` without a symbol; re-read 2026-10-10 in the official OpenAPI schema linked from developers.binance.com | S17 |
| `GET /fapi/v1/ticker/24hr` | 1 single, 40 all | | S17 |
| `GET /fapi/v1/order` | 1 | | S11 |
| `GET /fapi/v1/openOrders`, `GET /fapi/v1/openAlgoOrders` | 1 with symbol, 40 without | | S17 |
| `GET /fapi/v1/allOrders` | 5 | | S11 |
| `GET /fapi/v1/userTrades` | 5 | | S11 |
| `GET /fapi/v1/algoOrder`, `DELETE /fapi/v1/algoOrder`, `DELETE /fapi/v1/algoOpenOrders`, `DELETE /fapi/v1/order`, `DELETE /fapi/v1/allOpenOrders` | 1 | | S11, S17 |
| `GET /fapi/v1/allAlgoOrders` | 5 | | S17 |
| `GET /fapi/v3/positionRisk`, `GET /fapi/v3/account`, `GET /fapi/v3/balance` | 5 each | | S17, S12 |
| `GET /fapi/v1/symbolConfig`, `GET /fapi/v1/accountConfig` | 5 | | S17 |
| `GET /fapi/v1/leverageBracket` | 1 | | S12 |
| `GET /fapi/v1/positionSide/dual`, `GET /fapi/v1/multiAssetsMargin` | 30 | | S12 |
| `GET /fapi/v1/apiTradingStatus` | 1 with symbol, 10 without | | S12 |
| `GET /fapi/v1/commissionRate` | 20 | | S17 |
| `GET /fapi/v1/income` | 30 | | S12 |
| `POST/PUT/DELETE /fapi/v1/listenKey` | 1 each | | S5 |
| `POST /fapi/v1/countdownCancelAll` | 10 | | S11 |
| `GET /fapi/v1/adlQuantile` | 5 | | S17 |

## 5. Order placement

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-ORD-01 | `POST /fapi/v1/order` (TRADE) accepts `LIMIT` and `MARKET`. Mandatory: LIMIT needs `timeInForce`, `quantity`, `price`; MARKET needs `quantity`. The five conditional types are rejected with `-4120` ("Order type not supported for this endpoint. Please use the Algo Order API endpoints instead.") since the 2025-12-09 migration, although the endpoint page still lists them in the `type` enum. `POST /fapi/v1/batchOrders` is blocked for them as well. | V | S4 RAW, S2 RAW, S11 |
| BX-ORD-02 | `symbol`, `side` (`BUY`/`SELL`), `type`, `timestamp` are mandatory. `positionSide` default `BOTH` (one-way), `LONG`/`SHORT` in hedge mode and then mandatory. `timeInForce`: `GTC` (valid one year), `IOC`, `FOK`, `GTX` (post-only), `GTD`, `RPI` (post-only, matched only against app/web orders; do not use). `GTD` needs `goodTillDate` greater than now plus 600 seconds, below 253402300799000, second precision; auto-cancel may be delayed under extreme conditions. | V | S11, S3 RAW, S2 RAW |
| BX-ORD-03 | `newClientOrderId`: optional, auto-generated if omitted, regex `^[\.A-Z\:/a-z0-9_-]{1,36}$` (letters, digits, `.` `:` `/` `_` `-`; 1 to 36 characters; regex updated 2021-01-21). Connector comment: "A unique id among open orders." Errors: `-4015` ("Client order id length should not be more than 36 chars"), `-4116` ("clientOrderId is duplicated", added 2024-12-03), `-1118` empty id. The same rule applies to `clientAlgoId`. | V (rule, wording) / RV (how long a closed order's id stays reserved; what a query by that id returns when it was reused) | S4 RAW, S2 RAW, S11, S17 |
| BX-ORD-04 | `newOrderRespType`: `ACK` (default) or `RESULT`. With `RESULT` a `MARKET` order returns the final `FILLED` result and a `LIMIT` order with a special time-in-force returns the final `FILLED` or `EXPIRED`. With `ACK` the body only confirms acceptance. | V | S11, S3 RAW |
| BX-ORD-05 | Placement response fields: `orderId`, `clientOrderId`, `symbol`, `side`, `positionSide`, `type`, `origType`, `status`, `timeInForce`, `price`, `origQty`, `executedQty`, `cumQty`, `reduceOnly`, `closePosition`, `stopPrice` (ignored for LIMIT/MARKET), `workingType`, `priceProtect`, `priceMatch`, `selfTradePreventionMode`, `goodTillDate`, `updateTime`. `avgPrice` and `cumQuote` were removed from place, modify and cancel responses (they were always 0 in the ack). Read endpoints (`GET /fapi/v1/order`, `allOrders`, `userTrades`) still return them. | V | S17 CONN, S9 RAW |
| BX-ORD-06 | `reduceOnly`: `"true"`/`"false"`, default false; cannot be sent in hedge mode and cannot be combined with `closePosition=true`. Related rejects: `-2022` (conflicts with existing open orders; cancel the existing order and resubmit), `-4118` (combined with a same-side open order it would open an opposite position and lack margin), `-2024` position not sufficient, `-2026` order type not supported with reduceOnly, `-4062` invalid reduceOnly, `-4087` and `-4189` account may place reduce-only orders only, `-4105`/`-4106`/`-4107` symbol under position risk control (reduce-only, buy only reduce-only, sell only reduce-only), `-4400`/`-4401` quantitative-rule and large-position rules ("only reduceOnly order is allowed"). | V | S11, S2 RAW |
| BX-ORD-07 | Minimum notional: `-4164` "Order's notional must be no smaller than 5.0 (unless you choose reduce only)". `MARKET` orders use mark price for notional. Modify accepts `reduceOnly=true` (since 2026-09-15) only to skip the check when the original was reduce-only; otherwise `-5047`. | V | S2 RAW, S3 RAW, S4 RAW |
| BX-ORD-08 | `selfTradePreventionMode` (`EXPIRE_TAKER`, `EXPIRE_MAKER`, `EXPIRE_BOTH`; default `EXPIRE_MAKER` on New Order, `NONE` on New Algo Order) is effective only with `IOC`, `GTC`, `GTD`. Outcomes appear as status `EXPIRED_IN_MATCH` and expiry reasons 1 and 3. | V | S11, S5 RAW |
| BX-ORD-09 | `priceMatch` (`OPPONENT*`, `QUEUE*`) only for LIMIT/STOP/TAKE_PROFIT, never with `price`. `OPPONENT_10` and `OPPONENT_20` were removed from place and amend on 2025-10-23. Enum churn is normal: validate enums against `exchangeInfo` and the changelog, not constants. | V | S11, S4 RAW |
| BX-ORD-10 | `POST /fapi/v1/order/test`: "this order will not be submitted to matching engine". Subject to `-1008`. The connector comment still describes STOP types with `stopPrice`. No test endpoint for `/fapi/v1/algoOrder` exists in the inventory, so protective-order requests cannot be dry-run. Whether the test checks balance and margin is not stated. | V (existence) / RV (coverage) | S17 CONN, S16, S1 RAW |
| BX-ORD-11 | `POST /fapi/v1/batchOrders`: at most 5 orders, processed concurrently, response order equals request order, per-element errors. Binance advises single orders over batches in peak periods to reduce uncertainty. | V | S11, S1 RAW |
| BX-ORD-12 | One-way versus hedge: `GET /fapi/v1/positionSide/dual` returns `dualSidePosition` (true = hedge). Error `-4061` "Order's position side does not match user's setting". See BX-ACC-01. | V | S12, S2 RAW |

## 6. Order lifecycle, partial fills, commission

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-LIF-01 | REST order `status` values: `NEW`, `PARTIALLY_FILLED`, `FILLED`, `CANCELED`, `REJECTED`, `EXPIRED`, `EXPIRED_IN_MATCH`. The user stream `X` list has the same set without `REJECTED`. The pages give no meanings; what a REST `REJECTED` order looks like (versus an error response) is undocumented. | V (enums) / RV (REJECTED) | S3 RAW, S5 RAW |
| BX-LIF-02 | Stream execution type `x`: `NEW`, `CANCELED`, `CALCULATED` (liquidation execution), `EXPIRED`, `TRADE`, `AMENDMENT` (order modified). Stream order type `o` adds `LIQUIDATION`. | V | S5 RAW |
| BX-LIF-03 | Fill data in `ORDER_TRADE_UPDATE` (`o` object): `i` order id, `c` client id, `x`, `X`, `q` original quantity, `p` original price, `ap` average price, `l` last filled quantity, `L` last filled price, `z` cumulative filled quantity, `n` commission, `N` commission asset, `t` trade id, `T` trade time, `m` maker flag, `rp` realized profit of the trade, `R` reduce-only, `ps` position side, `cp` close-all, `ot` original type, `wt` stop working type, `er` expiry reason, `M` modifyId. Cumulative fields are `z` and `ap`; `l`/`L` are per fill. Whether `n` is per fill or cumulative is not stated ("Commission"). | V (keys) / RV (n semantics) | S17 CONN |
| BX-LIF-04 | REST fill data: `GET /fapi/v1/order` returns `avgPrice`, `cumQuote`, `executedQty`, `origQty`, `status`, `updateTime`, `time`. Commission is not in the order object; it is in `GET /fapi/v1/userTrades` (`id`, `orderId`, `price`, `qty`, `quoteQty`, `commission`, `commissionAsset`, `realizedPnl`, `maker`, `buyer`, `side`, `positionSide`, `time`; `symbol` required; limit max 1000, default 500; default last 7 days, span at most 7 days; `fromId` not with time filters; last 3 months only). | V | S11, S4 RAW |
| BX-LIF-05 | Partial fill: status `PARTIALLY_FILLED` with `0 < executedQty < origQty`. An order that ends `CANCELED` or `EXPIRED` with `executedQty > 0` is a terminal partial. Reasons that leave a terminal partial: IOC not completely filled (2), IOC under self-trade prevention (3), "Market order could not be filled completely, remaining quantity is canceled" (9). The REST status such a market order ends in is not stated. | V (reasons) / RV (market-order status) | S5 RAW |
| BX-LIF-06 | Expiry reason `er` (since 2025-10-23): 0 none; 1 expired to prevent trading against yourself; 2 IOC not completely filled, remainder canceled; 3 IOC with self-trade prevention, remainder canceled; 4 canceled because knocked out by a higher-priority reduce-only (market) order or reversed positions would be opened; 5 expired when the account was liquidated; 6 expired because the GTE condition was unsatisfied; 7 canceled because the symbol is delisted; 8 the initial order expired after the stop order triggered; 9 market order not completely filled, remainder canceled. | V | S5 RAW |
| BX-LIF-07 | Liquidation and ADL markers on the user's own account: on insufficient margin `c` is "autoclose-XXX" with `X` = `NEW`; on ADL `c` is "adl_autoclose" with `X` = `NEW`. `GET /fapi/v1/forceOrders` returns the user's own force orders (weight 20 with symbol, 50 without; only the past 90 days). `GET /fapi/v1/adlQuantile` (weight 5) updates every 30 seconds with a 0 to 4 ADL rank; position info also has `adl`. | V | S5 RAW, S17 CONN, S4 RAW |
| BX-LIF-08 | Retention for `GET /fapi/v1/order`: not found if (status `CANCELED`/`EXPIRED`, no fills, created more than 3 days ago) or (created more than 90 days ago). `allOrders`: span under 7 days (default last 7), `symbol` optional since 2026-08-25, up to 1000 records; with `orderId` it returns orders greater or equal. `GET /fapi/v1/income`: last 3 months. `orderId` increments per symbol. | V | S11, S4 RAW |
| BX-LIF-09 | `TRADE_LITE` event: faster, only TRADE executions, keys `E`, `T`, `s`, `q`, `p`, `m`, `c`, `S`, `L`, `l`, `t`, `i` (no cumulative fields). Optional latency optimisation; not a source for cumulative state. | V | S5 RAW, S17 CONN |

## 7. Timeouts, unknown outcomes and error classification

### 7.1 Documented transport semantics

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-ERR-01 | HTTP 4XX malformed request (sender); 403 WAF limit; 408 timeout waiting for the backend; 429 rate limit; 418 auto-ban; 5XX Binance-side. | V | S1 RAW |
| BX-ERR-02 | HTTP 503 "Unknown error, please check your request or try again later.": the request was sent but no response arrived in time. "It is important to NOT treat this as a failure"; the execution status is unknown. Verify through WebSocket updates or `orderId` queries first. May or may not count against rate limits. | V | S1 RAW |
| BX-ERR-03 | HTTP 503 "Service Unavailable.": "100% failure"; retry with exponential backoff (example 200 ms, 400 ms, 800 ms, 3 to 5 attempts); not counted. | V | S1 RAW |
| BX-ERR-04 | `-1008` "Request throttled by system-level protection. Reduce-only/close-position orders are exempt." 100 percent failure; retry with backoff and lower concurrency; applies to `POST /fapi/v1/order`, `batchOrders`, `order/test`; not counted. | V | S1 RAW |
| BX-ERR-05 | `-1001` "Internal error; unable to process your request. Please try again.": documented as a failure that may be resent. 5XX "Request occur unknown error.": "please retry later" with no statement whether execution is excluded; classify as indeterminate for state-changing calls. | V | S1 RAW, S2 RAW |
| BX-ERR-06 | `-1006` "...message bus. Execution status unknown." and `-1007` "Timeout waiting for response from backend server. Send status unknown; execution status unknown." | V | S2 RAW |
| BX-ERR-07 | Query by client id: `GET /fapi/v1/order` needs `symbol` and `orderId` or `origClientOrderId`; `GET /fapi/v1/algoOrder` needs `algoId` or `clientAlgoId`. Not found: `-2013` "Order does not exist." The docs warn that REST queries may lag in volatile markets and recommend the user data stream as the primary source for orders and positions. | V | S11, S5 RAW, S2 RAW |
| BX-ERR-08 | `-2011` CANCEL_REJECTED: "Cancel request failure as open order not found in the orderbook: 'Unknown order sent'." It does not say whether the order filled, expired, was already canceled or never existed. | V | S2 RAW |

### 7.2 Outcome classes for state-changing calls

| Class | Members | An exchange order exists? | Evidence level |
|---|---|---|---|
| ACCEPTED | HTTP 200 with an order or algo body | Yes. With ACK its `status` only says accepted | Documented |
| REJECTED | HTTP 4XX JSON in these families: `-1100..-1130` request problems; `-2010`, `-2018`, `-2019`, `-2020`, `-2021`, `-2022`, `-2024`..`-2028`; filter and config errors `-4003..-4061`, `-4118`, `-4120`, `-4164`, `-4400`, `-4401`, `-4105..-4107`, `-4189`; `-5021` FOK, `-5022` GTX | No (derived from "4XX = sender side"; probe it) | Derived, RV |
| RETRYABLE_FAILURE | 503 "Service Unavailable."; `-1008`; `-1001` | No (documented "100% failure" for the first two) | Documented |
| RATE_LIMITED | HTTP 429, 418, `-1003`, `-1015` | No (not stated; treat as not executed, verify before retry) | RV |
| AUTH_OR_CLOCK | `-1002`, `-1021`, `-1022`, `-2014`, `-2015`, `-5028` | No | Derived, RV |
| STATE_CONFLICT | `-2011`, `-2013`, `-4116`, `-4117` (stop order triggering), `-4046`, `-4059` ("no need to change"), `-5026`, `-5027`, `-5043` | Unknown; read actual state | Documented codes |
| INDETERMINATE | 503 "Unknown error..."; `-1006`; `-1007`; HTTP 408; other 5XX; client timeout, connection reset or TLS failure after the request was written; process crash after the intent was marked SENT; lost WebSocket API response | Maybe | Documented for the first four, derived for the rest |

### 7.3 Resolution of an INDETERMINATE placement

```mermaid
flowchart TD
    A["Intent journaled as SENT, request written"] --> B{"Outcome?"}
    B -->|"HTTP 200 body"| C["ACCEPTED: read actual state"]
    B -->|"4XX Binance code"| D["REJECTED: no order, report reason"]
    B -->|"503 Service Unavailable or -1008"| E["RETRYABLE_FAILURE: policy decides"]
    B -->|"503 Unknown error, -1006, -1007, 408, timeout, 5XX"| F["INDETERMINATE"]
    F --> G["Freeze new intents on the symbol"]
    G --> H["Search user stream cache for the client id"]
    H --> I["GET /fapi/v1/order by origClientOrderId"]
    I -->|"found"| J["Order exists: report status and fills"]
    I -->|"-2013"| K["Wait settle window, re-check stream, openOrders, openAlgoOrders, positionRisk, recent allOrders"]
    I -->|"query fails"| M["UNKNOWN: pause symbol and escalate"]
    K -->|"found late"| J
    K -->|"still absent after window"| L["ABSENT_UNCONFIRMED: report to AI, never auto-resend"]
```

## 8. Cancel and modify

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-CXL-01 | `DELETE /fapi/v1/order` (symbol plus `orderId` or `origClientOrderId`), weight 1, exempt from `-1008`. Success returns the order with `status` `CANCELED` (partially filled orders keep `executedQty`). The response no longer has `avgPrice`/`cumQuote`. Failures `-2011`/`-2013` do not say why the order is not open. | V | S17 CONN, S1 RAW, S9 RAW, S2 RAW |
| BX-CXL-02 | `DELETE /fapi/v1/allOpenOrders` (symbol required, weight 1) returns `{code, msg}`. The endpoint description has no mention of algo orders; algo orders have their own `DELETE /fapi/v1/algoOpenOrders` (symbol required). Whether `allOpenOrders` also cancels algo orders is not stated. No all-symbols cancel exists in the endpoint inventory. | V (endpoints) / RV (scope) | S11, S16 |
| BX-CXL-03 | `DELETE /fapi/v1/batchOrders`: `orderIdList` or `origClientOrderIdList`, each at most 10 entries; error `-2012` batch cancel failure. | V | S11, S2 RAW |
| BX-CXL-04 | Modify `PUT /fapi/v1/order`: LIMIT orders only; `symbol`, `side`, `quantity`, `price` all required; `orderId` prevails over `origClientOrderId`; the order is re-queued (loses queue position); a rejected amendment leaves the order unchanged; the amendment cancels the order if it is partially filled and the new quantity is at most `executedQty`, or if GTX and the new price would execute immediately; fewer than 10000 modifications per order. Weight: order counters 1 and 1, IP 0. | V | S11, S14 |
| BX-CXL-05 | Modify idempotency aid: optional `modifyId` (INT, user-defined, passed through, not validated for uniqueness, effective 2026-07-30) is echoed in the response, in `GET /fapi/v1/orderAmendment` rows and in the `ORDER_TRADE_UPDATE` (`x` = `AMENDMENT`, key `M`). Modify errors: `-5027` no need to modify, `-5043` pending modification exists, `-5026` exceeded maximum modify count, `-5024` symbol not trading, `-5025` only limit orders, `-5029` minimum notional. | V | S4 RAW, S2 RAW |
| BX-CXL-06 | Dead-man switch: `POST /fapi/v1/countdownCancelAll` (`symbol`, `countdownTime` ms, `0` stops; weight 10) cancels all open orders of the symbol when the countdown ends; call it repeatedly as a heartbeat (example: every 30 s with 120000 ms); the system checks about every 10 ms, so avoid precise or small values. It says "all your orders", without saying whether algo orders are included. The COIN-M version was suspended for migration maintenance on 2026-06-29; nothing is said about USDⓈ-M. | V (mechanism) / RV (algo scope, current availability) | S11, S4 RAW |

## 9. Conditional (protective) orders: the Algo Service

Name clash to avoid: Binance also has a separate "Futures Algo" product family (VP and similar, seen only as search-result titles under `/docs/algo/future-algo`, not read, not used). In this note "algo order" always means the conditional-order service at `/fapi/v1/algoOrder`.

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-ALG-01 | Announced 2025-11-06, effective 2025-12-09: `STOP_MARKET`, `TAKE_PROFIT_MARKET`, `STOP`, `TAKE_PROFIT`, `TRAILING_STOP_MARKET` move to the Algo Service. New REST: `POST /fapi/v1/algoOrder`, `DELETE /fapi/v1/algoOrder`, `GET /fapi/v1/algoOrder`, `DELETE /fapi/v1/algoOpenOrders`, `GET /fapi/v1/openAlgoOrders`, `GET /fapi/v1/allAlgoOrders`. New user stream event `ALGO_UPDATE`. New WebSocket API `algoOrder.place`, `algoOrder.cancel`. `POST /fapi/v1/order` and `batchOrders` return `-4120` for these types. | V | S4 RAW, S16 |
| BX-ALG-02 | Behaviour notes stated by Binance for the migration: no margin check before a conditional order is triggered; `GTE_GTC` orders depend on positions only (not on opposite open orders); no added trigger latency; modification of untriggered conditional orders is not supported. `CONDITIONAL_ORDER_TRIGGER_REJECT` was deprecated from 2025-12-15; rejection reasons are in `ALGO_UPDATE`. | V | S4 RAW |
| BX-ALG-03 | `POST /fapi/v1/algoOrder` parameters: `algoType` (mandatory, only `CONDITIONAL`), `symbol`, `side`, `type`, `positionSide`, `timeInForce` (STOP/TAKE_PROFIT may send it, default `GTC`), `quantity`, `price`, `triggerPrice`, `workingType` (`MARK_PRICE` or `CONTRACT_PRICE`, default `CONTRACT_PRICE`), `priceMatch`, `closePosition`, `priceProtect` (default false), `reduceOnly`, `activatePrice` and `callbackRate` (trailing; callbackRate min 0.1, max 10), `clientAlgoId` (same regex as BX-ORD-03), `newOrderRespType`, `selfTradePreventionMode` (default `NONE`), `goodTillDate`, `recvWindow`. A per-type mandatory-parameter table is not on the algo pages (the connector's test-order comment lists legacy `stopPrice` names). Which of `triggerPrice`, `quantity`, `price` each type requires must be probed. | V (list) / RV (per-type requirements) | S11, S14, S17 |
| BX-ALG-04 | Trigger rules ("latest price" is `MARK_PRICE` or `CONTRACT_PRICE` per `workingType`): STOP and STOP_MARKET: BUY when price >= `triggerPrice`, SELL when price <= `triggerPrice`. TAKE_PROFIT and TAKE_PROFIT_MARKET: BUY when price <= `triggerPrice`, SELL when price >= `triggerPrice`. TRAILING_STOP_MARKET BUY: lowest price after placement <= `activatePrice` and latest >= lowest * (1 + `callbackRate`); SELL mirrored with highest price. A trigger that would fire immediately is rejected (`-2021`, `-4142`). | V | S14 |
| BX-ALG-05 | `priceProtect=true`: the gap between mark price and contract price at trigger time must not exceed the symbol's `triggerProtect` from `exchangeInfo`. | V | S14, S17 |
| BX-ALG-06 | `closePosition=true` (with STOP_MARKET or TAKE_PROFIT_MARKET) closes the whole current long (SELL) or short (BUY) position when triggered; the algo pages say it cannot be combined with `quantity` or `reduceOnly`; in hedge mode it cannot be BUY on LONG or SELL on SHORT. The error list says the opposite: `-4137` "Quantity must be zero with closePosition equals true" and `-4138` "Reduce only must be true with closePosition equals true". | V (both texts) / RV (which is current) | S14, S17, S2 RAW |
| BX-ALG-07 | Ids: `algoId` (int64, self-increment per symbol) and `clientAlgoId`. `GET /fapi/v1/algoOrder` needs one of them (weight 1) and returns `algoId`, `clientAlgoId`, `algoType`, `orderType`, `symbol`, `side`, `positionSide`, `timeInForce`, `quantity`, `algoStatus`, `actualOrderId` ("Empty string if not triggered; orderId if triggered"), `actualPrice` ("0 if not triggered; average price if filled/partially filled"), `actualType`, `actualQty`, `triggerPrice`, `price`, `workingType`, `priceMatch`, `closePosition`, `priceProtect`, `reduceOnly`, `createTime`, `updateTime`, `triggerTime`, `goodTillDate`. Not found if (CANCELED/EXPIRED, no fill, older than 3 days) or older than 90 days. | V | S11, S17 |
| BX-ALG-08 | `ALGO_UPDATE` status `X`: `NEW` placed, not yet triggered; `CANCELED`; `TRIGGERING` condition met, forwarded to the matching engine; `TRIGGERED` placed into the matching engine; `FINISHED` the triggered order was filled or canceled in the matching engine; `REJECTED` denied by the matching engine, for example margin-check failure; `EXPIRED` canceled by the system (example: a GTE_GTC conditional order whose symbol positions were all closed). The REST `algoStatus` value set is not listed on the pages read (examples `NEW`, `CANCELED`). | V (stream) / RV (REST set) | S5 RAW, S11 |
| BX-ALG-09 | `ALGO_UPDATE` `o` keys: `caid` client algo id, `aid` algo id, `at` algo type, `o` order type, `s`, `S`, `ps`, `f`, `q`, `X` status, `ai` matching-engine order id, `ap` average fill price and `aq` executed quantity (only once placed in the engine), `act` actual order type, `tp` trigger price, `p` order price, `V` STP mode, `wt`, `pm`, `cp` close-all, `pP`, `R`, `tt` trigger time, `gtd`, `rm` failure reason, `ia` activated flag (trailing only; fully active since 2026-08-21: two `NEW` pushes, `ia:false` then `ia:true`). Top level `E`, `T`. | V | S17 CONN, S4 RAW |
| BX-ALG-10 | After a trigger the resulting engine order is an ordinary order that should also appear on `ORDER_TRADE_UPDATE` under the id in `ai`/`actualOrderId`. Whether its `c` client id is derived from `clientAlgoId`, and the exact event order, is not documented. | RV | S17 CONN |
| BX-ALG-11 | Open algo orders are listed by `GET /fapi/v1/openAlgoOrders` (symbol optional, weight 1 with symbol and 40 without; "including TP/SL and trailing stop orders"). `GET /fapi/v1/openOrders` is described as "Get all open orders on a symbol" with no mention of algo orders. Whether `openOrders` also returns untriggered algo orders is not stated. | V (separate endpoint) / RV (overlap) | S17 CONN, S4 RAW |
| BX-ALG-12 | Cancel: `DELETE /fapi/v1/algoOrder` (`algoId` or `clientAlgoId`; response `algoId`, `clientAlgoId`, `code`, `msg`), `DELETE /fapi/v1/algoOpenOrders` (symbol). `-4117` "stop order is triggering" means retry later. | V | S11, S2 RAW |
| BX-ALG-13 | Counts: the per-symbol `MAX_NUM_ORDERS` filter counts algo and normal orders together. `MAX_NUM_ALGO_ORDERS` was removed from `exchangeInfo` on 2025-12-29 ("The condtional order limits is 200 across all symbols") but is still documented on the definitions page with an example limit of 100. Errors: `-4045` "Reach max stop order limit", `-2025` "Reach max open order limit". | V (conflict) / RV (live value) | S3 RAW, S4 RAW, S2 RAW |
| BX-ALG-14 | `POST /fapi/v1/algoOrder` consumes order-rate counters (1 on 10s, 1 on 1m) since 2026-06-20; IP weight 0. | V | S4 RAW |
| BX-ALG-15 | `GTE_GTC` is mentioned only in prose (BX-ALG-02, BX-ALG-08), never in the `timeInForce` enum for algo orders. Whether it can be requested through the API is unknown. | RV | S4 RAW, S5 RAW |

Status chain as implied by the descriptions (edges are inference; the descriptions are verbatim in BX-ALG-08):

```mermaid
stateDiagram-v2
    [*] --> NEW
    NEW --> CANCELED : cancel
    NEW --> EXPIRED : system cancel
    NEW --> TRIGGERING : condition met
    TRIGGERING --> TRIGGERED : accepted by engine
    TRIGGERING --> REJECTED : denied by engine
    TRIGGERED --> FINISHED : filled or canceled in engine
```

## 10. Account configuration, positions, liquidation

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-ACC-01 | Position mode: `GET /fapi/v1/positionSide/dual` (weight 30) returns `dualSidePosition` (true = hedge, false = one-way) for every symbol. `POST /fapi/v1/positionSide/dual` (weight 1, string `"true"`/`"false"`). Rejected with open orders (`-4067`) or an open position (`-4068`); `-4059` if no change. Since the CM-UM integration (rolled out from 2026-06-24, full by 2026-06-30) USDⓈ-M and COIN-M share this one setting; the change is rejected if either side has open orders or positions; during cutover windows it returned `-1016`. | V | S12, S2 RAW, S9 RAW |
| BX-ACC-02 | Asset mode: `GET /fapi/v1/multiAssetsMargin` (weight 30), `POST` (weight 1). Isolated margin and Multi-Assets mode exclude each other: `-4168` "Unable to adjust to isolated-margin mode under the Multi-Assets mode", `-4167`, `-4169`..`-4172`. Account endpoint values differ between single-asset and multi-assets mode. The user's required setup (One-way, single-asset, ISOLATED) is therefore internally consistent. | V | S12, S11, S2 RAW |
| BX-ACC-03 | Margin type: `POST /fapi/v1/marginType` (weight 1, per symbol). Errors: `-4046` no need to change, `-4047` cannot change with open orders, `-4048` cannot change with a position. Parameter names and values (`marginType`, ISOLATED/CROSSED) were not read. Whether algo orders count as "open orders" here is not stated. Verify with `GET /fapi/v1/symbolConfig` (weight 5): `symbol`, `marginType`, `isAutoAddMargin`, `leverage`, `maxNotionalValue`. | V (endpoint, errors) / RV (params, algo effect) | S17 CONN, S2 RAW |
| BX-ACC-04 | Leverage: `POST /fapi/v1/leverage` (weight 1; response fields not read). Errors: `-4028` invalid leverage, `-4161` "Leverage reduction is not supported in Isolated Margin Mode with open positions", `-2027` exceeds max allowable position at current leverage, `-2028`, and verification or region caps `-4202`, `-4203`, `-4205`, `-4206`, `-4208`, `-4209`, `-4403`. `ACCOUNT_CONFIG_UPDATE` pushes `ac` {`s`, `l`} on leverage change and `ai` {`j`} on asset-mode change. | V | S17 CONN, S2 RAW, S5 RAW |
| BX-ACC-05 | Brackets: `GET /fapi/v1/leverageBracket` (weight 1, symbol optional): `symbol`, `notionalCoef`, `brackets[]` with `bracket`, `initialLeverage`, `notionalCap`, `notionalFloor`, `maintMarginRatio`, `cum`. | V | S12 |
| BX-ACC-06 | Position read: `GET /fapi/v3/positionRisk` (weight 5; only symbols that have a position or open orders). Fields: `symbol`, `positionSide`, `positionAmt` ("positive for long, negative for short"), `entryPrice`, `breakEvenPrice`, `markPrice`, `unRealizedProfit`, `liquidationPrice`, `isolatedMargin`, `isolatedWallet`, `notional`, `marginAsset`, `initialMargin`, `maintMargin`, `positionInitialMargin`, `openOrderInitialMargin`, `adl`, `updateTime`. It has no `marginType` or `leverage`. The V2 variants exist; Binance says to combine REST with the `ACCOUNT_UPDATE` stream "to meet your timeliness and accuracy needs". | V | S17 CONN, S14 |
| BX-ACC-07 | Account read: `GET /fapi/v3/account` (weight 5; positions of symbols that had a position or open orders; per-position `symbol`, `positionSide`, `positionAmt`, `unrealizedProfit`, `isolatedMargin`, `notional`, `isolatedWallet`, `initialMargin`, `maintMargin`, `updateTime`) and `GET /fapi/v3/balance` (weight 5; `asset`, `balance`, `crossWalletBalance`, `crossUnPnl`, `availableBalance`, `maxWithdrawAmount`, `marginAvailable`, `updateTime`). Top-level totals include `totalWalletBalance`, `totalMarginBalance`, `availableBalance`. | V | S12 |
| BX-ACC-08 | Liquidation price: read `liquidationPrice` from position info. It is not in the `ACCOUNT_UPDATE` position (keys `s`, `pa`, `ep`, `bep`, `cr`, `up`, `mt`, `iw`, `ps`) nor in `MARGIN_CALL` positions (`s`, `ps`, `pa`, `mt`, `iw`, `mp`, `up`, `mm`). The formula is not documented in the pages read; the Risk Engine may cross-check with bracket `maintMarginRatio` and `cum` but the exchange value is authoritative. | V (where to read) / RV (formula) | S17 CONN, S12 |
| BX-ACC-09 | Isolated margin top-up: `POST /fapi/v1/positionMargin` (weight 1, "Only for isolated symbol", parameters not read); `-4051` isolated balance insufficient, `-4054` cannot add margin when position is 0. History: `GET /fapi/v1/positionMargin/history`. | V (existence) / RV (params) | S17 CONN, S2 RAW, S16 |
| BX-ACC-10 | Account state: `GET /fapi/v1/accountConfig` (weight 5): `feeTier`, `canTrade`, `canDeposit`, `canWithdraw`, `dualSidePosition`, `updateTime`, `multiAssetsMargin`, `tradeGroupId`. Restriction and risk-control states: `GET /fapi/v1/apiTradingStatus` (`indicators` keyed by symbol or `ACCOUNT`, each with `indicator`, `value`, `triggerValue`, `plannedRecoverTime`, `isLocked`); errors `-4400`/`-4401` (reduce-only only), `-4192` cooling-off, `-4109` inactive account (transfer any amount to reactivate), `-2023` user in liquidation mode, `-4088` cannot place order currently. | V | S12, S2 RAW, S4 RAW |
| BX-ACC-11 | Fees and income: commission rate `GET /fapi/v1/commissionRate` (weight 20). BNB fee discount `GET/POST /fapi/v1/feeBurn` applies to every symbol, so `commissionAsset` on fills may be BNB. `GET /fapi/v1/income` (weight 30, last 3 months, default last 7 days, limit max 1000) with `incomeType` such as `REALIZED_PNL`, `FUNDING_FEE`, `COMMISSION`, `TRANSFER`, and `SPECIAL_FUNDING_FEE` (added 2026-09-10). | V | S17 CONN, S12, S4 RAW |

## 11. exchangeInfo and filters

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-FLT-01 | `GET /fapi/v1/exchangeInfo` (weight 1): `exchangeFilters`, `rateLimits`, `serverTime` (ignorable), `assets`, `symbols`, `timezone`. Per symbol: `symbol`, `pair`, `contractType`, `deliveryDate`, `onboardDate`, `status`, `baseAsset`, `quoteAsset`, `marginAsset`, `pricePrecision` ("please do not use it as tickSize"), `quantityPrecision` ("please do not use it as stepSize"), `underlyingType`, `underlyingSubType`, `settlePlan`, `triggerProtect`, `filters`, `orderTypes`, `timeInForce`, `liquidationFee`, `marketTakeBound` ("the max price difference rate (from mark price) a market order can make"). | V | S13, S17 |
| BX-FLT-02 | `PRICE_FILTER` (`minPrice`, `maxPrice`, `tickSize`; a rule set to 0 is disabled; `(price - minPrice) % tickSize == 0`). `LOT_SIZE` and `MARKET_LOT_SIZE` (`minQty`, `maxQty`, `stepSize`; `(quantity - minQty) % stepSize == 0`). `MAX_NUM_ORDERS` (`limit`; counts algo and normal orders). `PERCENT_PRICE` (`multiplierUp`, `multiplierDown`, `multiplierDecimal`: BUY price <= markPrice * multiplierUp, SELL price >= markPrice * multiplierDown). `MIN_NOTIONAL` (`notional`; price * quantity, mark price for MARKET). | V | S3 RAW |
| BX-FLT-03 | Filter rejects: `-4003`, `-4004` (below min qty), `-4005` (above max qty), `-4013`, `-4014` (tick size), `-4023` (step size), `-4016` and `-4024` (mark price multiplier cap/floor), `-4131` "The counterparty's best price does not meet the PERCENT_PRICE filter limit" (market order), `-4164` min notional, `-1111` precision. | V | S2 RAW |
| BX-FLT-04 | Symbol `status` enum: `PENDING_TRADING`, `TRADING`, `PRE_DELIVERING`, `DELIVERING`, `DELIVERED`, `PRE_SETTLE`, `SETTLING`, `CLOSE`, `TRADING_HALT`, `TRADING_CANCEL_ONLY`. Related: `-4140` invalid symbol status for opening a position, `-4141` symbol is closed, `-5024` symbol not trading (amendment not permitted), expiry reason 7 (delisted). The `!contractInfo` stream pushes listing, settlement and bracket updates in real time. | V | S3 RAW, S2 RAW, S5 RAW, S17 CONN |

## 12. User data stream

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-STR-01 | listenKey lifecycle (USER_STREAM, API key only, weight 1 each): `POST /fapi/v1/listenKey` returns `{listenKey}`; if the account already has an active key it returns that key and extends validity by 60 minutes. `PUT` extends validity by 60 minutes; `-1125` "This listenKey does not exist" means create again with POST. `DELETE` closes the stream and invalidates the key. A key is valid 60 minutes after creation. The page states no recommended keepalive interval. | V | S5 RAW, S2 RAW |
| BX-STR-02 | A single connection is valid 24 hours; expect disconnection at the 24-hour mark. The page strongly recommends the user stream over REST for orders, positions and other information because REST "may experience query delays under volatile market conditions". | V | S5 RAW |
| BX-STR-03 | Ordering guarantee: for the same user on one connection, messages of the same event type are strictly ordered by both `T` (matching-engine time) and `E` (event time). Use `E` to compare across event types or against market streams; events from different services may share `T`. | V | S5 RAW |
| BX-STR-04 | No sequence number, update id or gap marker exists in the `ORDER_TRADE_UPDATE`, `ACCOUNT_UPDATE`, `ALGO_UPDATE`, `ACCOUNT_CONFIG_UPDATE`, `MARGIN_CALL`, `TRADE_LITE` or `listenKeyExpired` models (keys listed in this note). No replay of missed messages is documented. A client cannot detect a lost message from the stream itself. | V (models) / RV (full schema pages not rendered) | S17 CONN, S5 RAW |
| BX-STR-05 | Events: `MARGIN_CALL` (position risk ratio too high; "only used as risk guidance"; the position may already be liquidated when it arrives), `ACCOUNT_UPDATE`, `ORDER_TRADE_UPDATE`, `ACCOUNT_CONFIG_UPDATE` (formerly Leverage Update), `TRADE_LITE`, `ALGO_UPDATE`, `listenKeyExpired`, plus `STRATEGY_UPDATE` and `GRID_UPDATE` (deprecated) and `CONDITIONAL_ORDER_TRIGGER_REJECT` (deprecated, see BX-ALG-02). | V | S5 RAW |
| BX-STR-06 | `ACCOUNT_UPDATE` is pushed only on changes to balances, positions or margin type, and only for changed positions. Unfilled or cancelled orders do not trigger it. Funding fee on a crossed position pushes the balance (`B`, funding asset only) and symbol without `P`; on an isolated position it pushes `B` plus that position's `P`. Keys: `a.m` reason, `a.B[]` {`a` asset, `wb` wallet balance, `cw` cross wallet balance, `bc` balance change except PnL and commission}, `a.P[]` {`s`, `pa`, `ep`, `bep`, `cr` (pre-fee accumulated realized), `up`, `mt`, `iw`, `ps`}, `a.S` symbol (funding events only, since 2026-08-07). | V | S5 RAW, S17 CONN, S4 RAW |
| BX-STR-07 | `listenKeyExpired` is pushed when the key in use expires. It is unrelated to socket disconnection; no further user events arrive until a new valid listenKey is used. | V | S5 RAW |
| BX-STR-08 | `ORDER_TRADE_UPDATE` is pushed when an order is created or its status changes. Order `c` values `autoclose-...` and `adl_autoclose` mark liquidation and ADL (BX-LIF-07). Orders placed by other clients on the same account (the website, a phone) arrive on the same stream; the account is shared, so foreign orders must be recognised by client id prefix. | V (push rule) / RV (foreign-order visibility, derived) | S5 RAW |

### Entry, protection and verification (sequence of Binance calls and events)

```mermaid
sequenceDiagram
    participant T as Tool server
    participant R as Binance REST
    participant U as User stream
    T->>R: POST /fapi/v1/order clientOrderId C1 RESULT
    R-->>T: 200 order object
    U-->>T: ORDER_TRADE_UPDATE x=TRADE X=PARTIALLY_FILLED z l L n
    T->>R: GET /fapi/v1/order origClientOrderId C1
    R-->>T: executedQty avgPrice status
    T->>R: POST /fapi/v1/algoOrder clientAlgoId S1 closePosition
    R-->>T: 200 algoId
    U-->>T: ALGO_UPDATE X=NEW
    T->>R: GET /fapi/v1/openAlgoOrders symbol
    T->>R: GET /fapi/v3/positionRisk symbol
    T->>T: protection check passes or emergency procedure
```

## 13. Market data for the tool catalogue

| Need (spec 4, 39, 40) | REST | Stream | Limits and notes | Status | Src |
|---|---|---|---|---|---|
| Candles | `GET /fapi/v1/klines` (`symbol`, `interval`, `startTime`, `endTime`, `limit` default 500, max 1500); also `continuousKlines`, `markPriceKlines`, `indexPriceKlines`, `premiumIndexKlines` | `<symbol>@kline_<interval>` every 250 ms | Intervals `1s` to `1M`; a kline is identified by open time; each kline is a 12-element array; UM and COIN-M symbols are both accepted since the CM-UM merge | V | S13, S3 RAW, S17, S9 RAW |
| Order book | `GET /fapi/v1/depth` (`limit` 5, 10, 20, 50, 100, 500, 1000; default 500) returns `lastUpdateId`, bids, asks as `[price, quantity]` strings | `<symbol>@depth` diff (100, 250 or 500 ms; keys `U`, `u`, `pu`, `b`, `a`), `<symbol>@depth<levels>` partial, `<symbol>@bookTicker` real time | RPI orders are excluded from depth and book ticker since 2025-11-18 (`GET /fapi/v1/rpiDepth` is separate) | V | S13, S17, S4 RAW |
| Trades | `GET /fapi/v1/trades` (max 1000, market trades only), `GET /fapi/v1/aggTrades` (max 1000; only the last 48 hours since 2026-08-13; if both times are sent the window must be under 1 hour; `fromId`), `GET /fapi/v1/historicalTrades` (1 month, MARKET_DATA key, weight 200) | `<symbol>@aggTrade` every 100 ms (`nq` excludes RPI trades) | Insurance fund and ADL trades are excluded from trades and aggTrades | V | S13, S17, S4 RAW |
| Mark price, index, funding | `GET /fapi/v1/premiumIndex` returns `markPrice`, `indexPrice`, `estimatedSettlePrice`, `lastFundingRate`, `interestRate`, `nextFundingTime`, `time` | `<symbol>@markPrice` (3 s) or `@markPrice@1s`; `!markPrice@arr`; keys `p`, `i`, `P`, `r`, `T`, `ap` | `GET /fapi/v1/fundingRate` history (limit default 100, max 1000; without times the most recent 200; ascending; `rateType` Regular or Special) shares a 500 per 5 minutes per IP limit with `fundingInfo` | V | S13, S17, S4 RAW |
| Open interest | `GET /fapi/v1/openInterest` (now); `GET /futures/data/openInterestHist` (`period` 5m, 15m, 30m, 1h, 2h, 4h, 6h, 12h, 1d; limit default 30, max 500; only the latest 1 month; 1000 requests per 5 minutes per IP) | None found in the stream pages read | History cannot be backfilled beyond one month; poll and store locally | V (REST) / RV (no OI stream) | S13, S17 |
| Crowd positioning | `/futures/data/globalLongShortAccountRatio` (latest 30 days), `topLongShortAccountRatio`, `topLongShortPositionRatio`, `takerlongshortRatio`, `basis` | none | Period enum 5m to 1d (read for `openInterestHist` and the global ratio); 1000 requests per 5 minutes per IP on the two read in detail | V (existence) / RV (limits of the others) | S16, S13, S17 |
| Tickers | `GET /fapi/v1/ticker/24hr` (1 with symbol, 40 without), `ticker/bookTicker`, `ticker/price` and `v2/ticker/price` (v1 price ticker marked deprecated in the connector) | `<symbol>@ticker`, `@miniTicker`, `!ticker@arr`, `!bookTicker` | | V | S17, S16 |
| Liquidations (market-wide) | none (`GET /fapi/v1/forceOrders` is the user's own) | `<symbol>@forceOrder`, `!forceOrder@arr` with keys `s`, `S`, `o`, `f`, `q`, `p`, `ap`, `X`, `l`, `z`, `T` | Snapshots at most once per second, the largest liquidation within 1000 ms (wording changed in the 2026-04-10 entry, effective 2026-04-14): a sample, not a complete tape | V | S4 RAW, S17 |
| Risk context | `GET /fapi/v1/symbolAdlRisk` (high/medium/low, every 30 minutes), `insuranceBalance` snapshot, `constituents`, `indexInfo`, `delivery-price` | `!contractInfo`, `<symbol>@compositeIndex`, `!assetIndex@arr` | | V | S17, S13, S16, S6 RAW |
| Bulk history | Public dumps at data.binance.vision, README lists USD-M `aggTrades`, `klines`, `trades`; daily files appear the next day, monthly files the first Monday of the month; each zip has a `.CHECKSUM` | | Other USD-M datasets (funding, bookTicker, metrics) not confirmed by the README read | V (three datasets) / RV (others) | S24 |

Local order book procedure (official): open `wss://fstream.binance.com/public/stream?streams=btcusdt@depth`; buffer events; fetch `GET /fapi/v1/depth?symbol=BTCUSDT&limit=1000`; drop events with `u < lastUpdateId`; the first applied event must have `U <= lastUpdateId` and `u >= lastUpdateId`; every later event must have `pu` equal to the previous `u`, otherwise restart from the snapshot; quantities are absolute; quantity 0 removes the level; removing an unknown level is normal. VERIFIED, source S8 RAW. A 1000-limit snapshot costs IP weight 20 (weight table in section 4.2), so a resync storm across many symbols is a rate-limit risk.

## 14. Funding

| ID | Fact | Status | Src |
|---|---|---|---|
| BX-FND-01 | Default funding interval: every 8 hours at 00:00, 08:00, 16:00 UTC. Contracts that hit the cap or floor can move to 4-hour or 1-hour settlement (adjustment to 1 hour from 2025-05-02; reversion to 4 hours from 2026-01-02 after 16 consecutive 1-hour cycles at or below 0.025 percent absolute). Actual funding transactions can deviate by 15 seconds. | V | S21 |
| BX-FND-02 | Per symbol, `GET /fapi/v1/fundingInfo` (weight 0) lists only symbols with an adjusted cap, floor or interval: `adjustedFundingRateCap`, `adjustedFundingRateFloor`, `fundingIntervalHours`. `nextFundingTime` comes from `premiumIndex` and the mark price stream key `T`. A symbol absent from `fundingInfo` presumably uses the default interval. | V (endpoint) / RV (absence meaning) | S13, S17 |
| BX-FND-03 | Funding is paid or received only on positions open at the funding timestamp: amount = position nominal value times funding rate. Formula: rate = [average premium index + clamp(interest rate - premium index, +/-0.05 percent)] / (8 / N); default interest 0.03 percent per day; caps for other USDⓈ-M perpetuals +/-2 percent; extreme-condition adjustment limited to -1 and 1. | V | S21 |
| BX-FND-04 | Funding shows up as `ACCOUNT_UPDATE` with reason `FUNDING_FEE`, as income type `FUNDING_FEE` (and `SPECIAL_FUNDING_FEE` for TradFi dividends since 2026-09-10), and `fundingRate` rows carry `rateType` (`Regular` or `Special`, since 2026-07-23). | V | S5 RAW, S4 RAW |

## 15. Design consequences for a tool server that an LLM drives

These are design proposals derived from the facts above. They are not Binance facts. Thresholds appear only as BX-CFG keys (section 17).

### 15.1 Definitive versus indeterminate, per tool

| Tool (spec 15) | Binance call | Definitive outcomes | Indeterminate outcomes | Resolution read |
|---|---|---|---|---|
| place_limit_order, place_market_order | `POST /fapi/v1/order` | HTTP 200 body; 4XX code (REJECTED); 503 "Service Unavailable." or `-1008` (retryable failure, no order) | 503 "Unknown error...", `-1006`, `-1007`, 408, transport timeout or reset, crash after SENT | user stream cache by client id, then `GET /fapi/v1/order` by `origClientOrderId`, then `openOrders`, `positionRisk`, recent `allOrders` |
| place_stop_order, place_take_profit | `POST /fapi/v1/algoOrder` | HTTP 200 body (`algoStatus` `NEW`); 4XX | same set | `GET /fapi/v1/algoOrder` by `clientAlgoId`, `openAlgoOrders`, `ALGO_UPDATE` cache; if already triggered, `GET /fapi/v1/order` by `actualOrderId` |
| cancel_order | `DELETE /fapi/v1/order` | 200 `CANCELED` (with `executedQty`); `-2011`/`-2013` mean "not open now" and the real state is still unknown | timeout, 5XX | `GET /fapi/v1/order` |
| cancel (algo) | `DELETE /fapi/v1/algoOrder` | 200; `-4117` means retry later | timeout, 5XX | `GET /fapi/v1/algoOrder` |
| replace_order (LIMIT) | `PUT /fapi/v1/order` with `modifyId` | 200; `-5027`, `-5043`, `-5026` | timeout, 5XX | `GET /fapi/v1/order` and `GET /fapi/v1/orderAmendment` (find the `modifyId`) |
| replace stop | cancel plus place (no modify exists) | each step by its own rules | each step | both reads; the gap between steps is an unprotected window |
| close_position | `POST /fapi/v1/order` MARKET with `reduceOnly=true` (one-way) | as place | as place | `positionRisk` plus order query |
| cancel-all / kill switch | per-id cancels, or `DELETE /fapi/v1/allOpenOrders` and `DELETE /fapi/v1/algoOpenOrders` per symbol | `{code, msg}` per symbol | timeout | list `openOrders` and `openAlgoOrders` and compare |
| set leverage, margin type, position mode (setup tools, not AI tools) | `POST /fapi/v1/leverage`, `marginType`, `positionSide/dual` | 200; `-4046`, `-4059` ("no need to change") mean target state already holds | timeout | `symbolConfig`, `positionSide/dual` |

### 15.2 Rules

| ID | Consequence | Basis | Spec |
|---|---|---|---|
| BX-DC-01 | Every state-changing tool result carries `outcome_class` (section 7.2) and `execution_known` (boolean). The AI never sees raw HTTP codes or exchange error text as control flow. INDETERMINATE returns `execution_known=false` plus the resolution plan already running; the spec 15 fields (`success`, `exchange_order_id`, `status`, `filled_quantity`, `remaining_quantity`, `average_price`) are `null` rather than guessed. | BX-ERR-02..08 | 13, 15, 17 |
| BX-DC-02 | Journal first: write the intent (symbol, side, quantity, price, client id, request hash) to the local database as SENT before the request leaves the process. On restart every SENT intent without terminal evidence is INDETERMINATE and is resolved (7.3) before any new intent is allowed. | BX-ERR-02, BX-ERR-06 | 16, 17 |
| BX-DC-03 | Client ids are minted by the tool server, never by the AI: role prefix (entry, stop, take profit, close, replace) plus a time-ordered random token, within `^[\.A-Z\:/a-z0-9_-]{1,36}$`, and never reused. Reason: the duplicate guard only covers open orders, so resending the same id after the first order already filled might not be blocked. After ABSENT is confirmed the tool mints a new id. The prefix also identifies foreign orders on the shared account. | BX-ORD-03, BX-STR-08 | 17, 41 |
| BX-DC-04 | Placement is an acknowledgement. The fill report (`filled_quantity`, `average_price`, commission) is assembled from stream fills (`z`, `ap`, `l`, `L`, `n`, `N`, `t`), confirmed by `GET /fapi/v1/order` (`executedQty`, `avgPrice`) and by `userTrades` for commission (asset may be BNB). `remaining_quantity` is reported only for non-terminal orders; for terminal partials the tool reports `terminal_unfilled_quantity` and the reason (`er`). Use `RESULT` for MARKET and IOC/FOK to get final status in the response, never as the only evidence. | BX-ORD-04, BX-ORD-05, BX-LIF-03..06 | 14, 15 |
| BX-DC-05 | Post-action reconciliation (spec 16) = one authoritative REST read per object after each state change, compared with the stream-built view. A disagreement younger than the settle window is PENDING, not a mismatch, because REST may lag in volatile markets. A disagreement older than the window pauses trading on the symbol (spec 16, 41). | BX-STR-02, BX-ERR-07 | 16, 41 |
| BX-DC-06 | Protection verification (spec 18) is a three-way join per symbol: `positionRisk` (size, side) with `openOrders` (reduce-only take-profit limits) and `openAlgoOrders` (stops, take-profit markets). Both open-order queries must succeed; failure of either yields UNKNOWN (no-trade condition), never "missing". Checks: side opposite to the position; `closePosition=true` or `reduceOnly` with `quantity` at least `abs(positionAmt)`; `algoStatus` working; `triggerPrice` on the loss side of mark and before `liquidationPrice`; `workingType` as intended. | BX-ALG-07, BX-ALG-11, BX-ACC-06 | 18, 41 |
| BX-DC-07 | A resting stop is not a guaranteed exit: no pre-trigger margin check and `ALGO_UPDATE` can end `REJECTED`. The tool server escalates on `ALGO_UPDATE` status `REJECTED`, `EXPIRED`, or `TRIGGERING` without progress by sending a reduce-only MARKET close (exempt from `-1008` and from the minimum notional rule). A local mark-price backstop (BX-CFG-12) covers the case where the stop is lost without any event. Isolated-margin sizing must keep `liquidationPrice` beyond the stop. | BX-ALG-02, BX-ALG-08, BX-RL-05, BX-ORD-07 | 18, 19, 20 |
| BX-DC-08 | Replacing a stop is cancel plus place. Default: place the new stop first, verify it, then cancel the old one, if probe BX-PROBE-06 shows two protective orders can coexist; otherwise cancel, place, verify immediately, and run the emergency close if the place fails. The unprotected interval is measured and logged. LIMIT entries are replaced with `PUT` (queue priority is lost; quantity and price both required; always send `modifyId`). | BX-ALG-02, BX-CXL-04, BX-CXL-05 | 15, 18 |
| BX-DC-09 | Kill switch and CLOSE ALL (spec 42) must not use blanket cancels. Cancel entry orders by id after listing (`reduceOnly=false`, `closePosition=false`), because `allOpenOrders` may also remove reduce-only protective limits and its algo scope is unknown. Keep verified protective orders (user decision). CLOSE ALL = reduce-only MARKET for `abs(positionAmt)` per symbol, then cancel leftover protection once the position is flat. Cancels and reduce-only closes are exempt from `-1008`. | BX-CXL-02, BX-RL-05 | 42 |
| BX-DC-10 | Clock: measure the offset against `GET /fapi/v1/time` at start-up, after every sleep/resume and periodically; sign with the corrected time; alarm above the offset threshold; a stopped Windows Time service must be fixed during setup. `-1021` on an order is a definitive reject (request refused), handled by resync, never by resend loops. | BX-TIME-01..04 | 41 |
| BX-DC-11 | Streams: separate connections for `/private`, `/market`, `/public`. Rotate before 24 hours with overlap (new first, then close old, dedupe by order id and trade id). Keep the listenKey alive well inside 60 minutes. On any disconnect, `listenKeyExpired`, or silence: state STALE, pause new intents, run the full REST resync (open orders, open algo orders, positions, balances, `userTrades` since the last known trade id), then resume. Order events across types by `E`. There is no sequence number to detect a gap, so the resync is unconditional. | BX-STR-01..04, BX-ENV-02 | 16, 26 |
| BX-DC-12 | Rate governor in the tool server (not left to the AI): per-symbol calls only (no 40-weight sweeps in loops); cache reads with TTLs; market data from streams; track `X-MBX-USED-WEIGHT-1M` and `X-MBX-ORDER-COUNT-*`; on 429 stop non-essential reads; on 418 or ban stop everything and alert. The order pool (300 per 10 s, 1200 per minute) is shared with any other client on the account. | BX-RL-01..06 | 25, 41 |
| BX-DC-13 | Preflight before OBSERVE leaves the process and again at RUN/LIVE gates: One-way (`positionSide/dual` false), single-asset (`multiAssetsMargin` false), `symbolConfig` margin type reported as information only (the ISOLATED requirement is VOID, 2026-10-10, readme-answers "ISOLATED requirement") and leverage within the hard cap, COIN-M side flat (position mode is shared), no foreign open orders or positions on traded symbols, `canTrade` true, `apiTradingStatus` not locked, key permissions per BX-DC-14. The AI gets no tool that changes these (spec 19); setup tools are human-confirmed. | BX-ACC-01..03, BX-ACC-10 | 19, 21, 31 |
| BX-DC-14 | Key hygiene: separate read-only and trade keys. Live preflight reads `GET /sapi/v1/account/apiRestrictions` on the spot host: `enableWithdrawals=false`, `enableFutures=true` on the trade key, no spot/margin trading, and `ipRestrict=true` or a self-generated key. Never use `canWithdraw` from the futures account as proof. Runtime alarm and halt on `ACCOUNT_UPDATE` reasons `WITHDRAW`, `ADMIN_WITHDRAW`, `WITHDRAW_REJECT`. The check does not exist on demo, so it gates only live. | BX-SEC-04..08 | 31, 32 |
| BX-DC-15 | Dead-man switch is optional and gated: use `countdownCancelAll` heartbeats only if probe BX-PROBE-05 shows protective algo orders survive a countdown expiry. A lapsed heartbeat (laptop sleep, network loss) would then remove resting entries while stops stay. If algo orders are included in the countdown, do not enable it. | BX-CXL-06 | 2, 41, 42 |
| BX-DC-16 | Universe filter: `contractType=PERPETUAL`, quote asset USDT, `status=TRADING`; exclude TradFi perpetuals; percent-encode non-ASCII symbols. Symbol states `TRADING_CANCEL_ONLY`, `TRADING_HALT`, `PRE_DELIVERING`, `DELIVERING`, `SETTLING`, `CLOSE`, or a reduce-only restriction (`-4105..-4107`, `-4400`, `-4401`, `-4189`) mean no new entries, reducing only. | BX-ENV-07, BX-ENV-08, BX-FLT-04, BX-ORD-06 | 38, 39, 41 |
| BX-DC-17 | Validate locally before sending (tick, step, min quantity, min notional, `PERCENT_PRICE`, `marketTakeBound`) from a cached `exchangeInfo` refreshed on `!contractInfo` events and periodically; round with `tickSize`/`stepSize`, never `pricePrecision`/`quantityPrecision`. Return precise reject reasons to the AI. `order/test` is optional: no test endpoint exists for algo orders and balance checks are not documented for it. | BX-FLT-01..03, BX-ORD-10 | 13, 20 |
| BX-DC-18 | Plan for API drift: in the last twelve months Binance moved conditional orders, removed response fields, split WebSocket URLs, merged COIN-M into the UM architecture and removed enum values. Keep an adapter-level contract test suite (run against demo at start-up and in CI), treat unknown enum values as UNKNOWN (never success), tolerate new fields (`st`, `ps`), and review the changelog on a schedule. | BX-ALG-01, BX-ORD-05, BX-ENV-02, BX-ACC-01, BX-ORD-09 | 30 |
| BX-DC-19 | Data layer: backfill klines at 1500 per call then follow the stream; `aggTrades` reach back only 48 hours, so store your own tape; open-interest history reaches back one month and has no stream, so poll `openInterest` and persist; long/short ratios 30 days; label liquidation-stream data as a sample (largest per 1000 ms). Rebuild order books by the official procedure with `pu` continuity checks. | Section 13 table | 4, 25, 39 |
| BX-DC-20 | Demo is for contract tests of the execution path (rejects, ids, statuses, events), not for calibrating fills or slippage; its fidelity is unknown. PAPER can be internal simulation on live market data; SHADOW sends nothing. | BX-ENV-04, BX-ENV-05 | 21 |
| BX-DC-21 | Accounting: fills may charge commission in BNB when the BNB fee discount is on; PnL records must carry `commissionAsset` and convert. Whether to turn the discount off for simpler accounting is a user setting (open question Q7), not an AI tool. | BX-ACC-11 | 27, 40 |
| BX-DC-22 | Margin-related reads feed spec 40: `balance`/`account` for wallet and available margin, `positionRisk` for unrealized PnL, notional, liquidation price, ADL rank; `income` for realized PnL, funding and commission; `MARGIN_CALL` is a hint only (positions may already be liquidated). | BX-ACC-06..11, BX-STR-05 | 40 |

### 15.3 Reconciliation matrix (what is authoritative, what pushes, what to poll)

| State | Authoritative read | Push | Notes |
|---|---|---|---|
| Normal open orders | `GET /fapi/v1/openOrders?symbol=` and `GET /fapi/v1/order` | `ORDER_TRADE_UPDATE` | Foreign orders recognised by client id prefix |
| Algo (conditional) orders | `GET /fapi/v1/openAlgoOrders?symbol=` and `GET /fapi/v1/algoOrder` | `ALGO_UPDATE` | Separate store; see BX-ALG-11 |
| Positions, liquidation price, ADL | `GET /fapi/v3/positionRisk` | `ACCOUNT_UPDATE` (`P`, no liquidation price), `MARGIN_CALL` (hint) | Poll for liquidation price |
| Balances | `GET /fapi/v3/balance` or `GET /fapi/v3/account` | `ACCOUNT_UPDATE` (`B`) | `bc` excludes PnL and commission |
| Fills and commission | `GET /fapi/v1/userTrades` | `ORDER_TRADE_UPDATE` (`l`, `L`, `n`, `N`, `t`) | 3 months; 7-day span per call |
| Leverage, margin type | `GET /fapi/v1/symbolConfig` | `ACCOUNT_CONFIG_UPDATE` (`ac`); margin type change appears as `ACCOUNT_UPDATE` reason `MARGIN_TYPE_CHANGE` | |
| Position mode, asset mode | `GET /fapi/v1/positionSide/dual`, `GET /fapi/v1/multiAssetsMargin` (weight 30 each) | `ACCOUNT_CONFIG_UPDATE` `ai` for asset mode only; no push for position mode found | Low cadence |
| Funding, income | `GET /fapi/v1/income` | `ACCOUNT_UPDATE` reason `FUNDING_FEE` | |
| Account restrictions | `GET /fapi/v1/accountConfig`, `GET /fapi/v1/apiTradingStatus` | none found | |
| Server time | `GET /fapi/v1/time` | none | |

### 15.4 Spec 26 event sources

| Spec 26 event | Binance source |
|---|---|
| ORDER_FILLED, ORDER_PARTIAL_FILL | `ORDER_TRADE_UPDATE` with `x=TRADE` and `X=FILLED` or `PARTIALLY_FILLED` |
| ORDER_REJECTED | REST reject outcome (the stream `X` set has no `REJECTED`); also `EXPIRED` with `er`, `ALGO_UPDATE` `REJECTED` |
| POSITION_OPENED, POSITION_CHANGED, POSITION_CLOSED | `ACCOUNT_UPDATE` `P` (`pa` transitions), confirmed by `positionRisk` |
| STOP_TRIGGERED | `ALGO_UPDATE` `TRIGGERING` or `TRIGGERED`, completion `FINISHED`, plus fills on the engine order id |
| EXCHANGE_DISCONNECTED | socket close, missing pings, `listenKeyExpired`, REST 5XX rate |
| MARKET_UPDATE, BREAKOUT_DETECTED, VOLATILITY_SPIKE | computed locally from kline and mark price streams (not Binance events) |
| RECONCILIATION_FAILED | internal (BX-DC-05) |
| NEWS_EVENT | not a Binance source |

### 15.5 Illustrative INDETERMINATE result (shape only)

```json
{
  "success": null,
  "outcome_class": "INDETERMINATE",
  "execution_known": false,
  "client_order_id": "ent-01J9ZK6V8M3Q5R7T2W4X6Y8Z0A",
  "exchange_order_id": null,
  "status": null,
  "filled_quantity": null,
  "remaining_quantity": null,
  "average_price": null,
  "symbol_state": "FROZEN_PENDING_RESOLUTION",
  "resolution": {"running": true, "next_check_in_ms": 1000, "do_not_resend": true},
  "instruction_to_ai": "Call get_order_status with this client_order_id; do not place again."
}
```

## 16. Probes that close the REQUIRES_VERIFICATION items

Run by the built program's contract-test suite on the user's demo key (UD-07: the assistant never touches credentials or places orders). Read-only probes first. Results are stored as evidence and decide the BX-DC behaviour named in the last column.

| ID | Question | Method | Decides |
|---|---|---|---|
| BX-PROBE-01 | Which REST and WebSocket hosts accept the demo key (`demo-fapi.binance.com` / `demo-fstream.binance.com` versus `testnet.binancefuture.com`)? Does the user stream work on `/private` there? | `time`, `exchangeInfo`, listenKey, one stream per routed path | BX-ENV-04, BX-CFG-01 |
| BX-PROBE-02 | Is a client id reusable after its order filled or was canceled? Does `-4116` appear only while open? What does `GET order` by that id return after reuse? | place far limit with id X, cancel, reuse X; MARKET fill with id Y, reuse Y | BX-DC-03 |
| BX-PROBE-03 | How long after a successful POST can `GET order` by client id return `-2013`? Same under burst load. | query at 0, 10, 50, 100, 250, 1000 ms | BX-CFG-04 |
| BX-PROBE-04 | Does `openOrders` list untriggered algo orders? Does `DELETE allOpenOrders` cancel them? Does `DELETE algoOpenOrders` touch reduce-only limit orders? | rest one algo stop and one reduce-only limit; list; cancel; list | BX-DC-06, BX-DC-09 |
| BX-PROBE-05 | Does a `countdownCancelAll` expiry cancel resting algo orders? Is the endpoint available for USDⓈ-M now? | short countdown with one limit and one algo stop | BX-DC-15 |
| BX-PROBE-06 | Can two protective orders (two `closePosition` stops, or stop plus reduce-only stop) coexist on one position? Which error appears (`-2022`, `-4118`)? | place sequentially | BX-DC-08 |
| BX-PROBE-07 | `closePosition` with and without `quantity`/`reduceOnly` (pages say never, errors `-4137`/`-4138` say required). | four combinations | BX-ALG-06 |
| BX-PROBE-08 | Mandatory parameters per algo type; allowed `timeInForce` (including `GTE_GTC`); `workingType` effect; trailing `callbackRate` unit. | matrix of requests, read replies | BX-ALG-03, BX-ALG-15 |
| BX-PROBE-09 | REST `algoStatus` value set versus stream set; `actualOrderId`, `actualQty` after trigger. | query through each lifecycle stage | BX-ALG-08 |
| BX-PROBE-10 | Trigger path on demo: event order (`ALGO_UPDATE` versus `ORDER_TRADE_UPDATE`), client id of the engine order, `REJECTED` path (margin shortage at trigger). | force a trigger with a near stop | BX-ALG-10, BX-DC-07 |
| BX-PROBE-11 | Final REST and stream status of a MARKET or IOC order that fills partially; value of `er`. | thin-book symbol or oversized order if the demo allows | BX-LIF-05 |
| BX-PROBE-12 | User stream `events=` filter: behaviour when omitted; whether `ALGO_UPDATE`, `ACCOUNT_CONFIG_UPDATE`, `MARGIN_CALL` need explicit listing; does the same listenKey survive reconnects. | subscribe with and without the filter | BX-ENV-03, BX-STR |
| BX-PROBE-13 | Is `n` per fill or cumulative? Does it match `userTrades` including a BNB commission case? | compare stream and REST for a multi-fill order | BX-LIF-03, BX-DC-21 |
| BX-PROBE-14 | Does `fapi` REST accept Ed25519 signatures? Can a read-only key create a listenKey? | one signed read with each key type | BX-SEC-03, Q1 |
| BX-PROBE-15 | Is `GET /sapi/v1/account/apiRestrictions` callable by a futures-trade key, and what do `enableWithdrawals`, `enableInternalTransfer`, `permitsUniversalTransfer` mean in practice? What does `canWithdraw` on `accountConfig` reflect? | live read-only calls with the user's own keys, run locally by the program | BX-SEC-05, BX-SEC-06, BX-DC-14 |
| BX-PROBE-16 | Clock rules: result of requests skewed +1.2 s and -6 s; `-1021` versus `-5028`; whether `-5028` guarantees no order. | skewed signed `order/test` and cancel calls | BX-DC-10 |
| BX-PROBE-17 | Does `marginType` change fail when only algo orders rest (`-4047`)? Does changing leverage alter resting algo orders? | stage and attempt | BX-ACC-03 |
| BX-PROBE-18 | Does `order/test` accept algo types? Does it check balance and margin? | send both | BX-ORD-10 |
| BX-PROBE-19 | Not-found windows (3 days, 90 days) and `allOrders`/`userTrades` span rules. | query old ids on a seasoned demo account | BX-LIF-08 |
| BX-PROBE-20 | `positionRisk` v3: does it return rows for symbols with only open orders; sign of `positionAmt` in one-way; `liquidationPrice` before and after margin changes. | stage positions and orders | BX-ACC-06, BX-ACC-08 |
| BX-PROBE-21 | Demo versus live differences: `exchangeInfo` diff (filters, symbols, `rateLimits`), fee tier, algo service present, stream events complete. | diff live public data against demo | BX-ENV-05, BX-DC-20 |
| BX-PROBE-22 | Stream silence and rotation: behaviour of the server at the 24-hour mark; ping cadence seen by the client library. | long soak test | BX-CFG-09, BX-CFG-10 |
| BX-PROBE-23 | Does the COIN-M host (`dapi`) answer a signed read made with the user's key, i.e. does Enable Futures cover COIN-M reads (`GET /dapi/v1/openOrders`, `GET /dapi/v1/positionRisk`)? Keyless 2026-10-10: one used-weight counter runs across `fapi` and `dapi` (fact 9); `positionRisk` weighs 5 (the connector says 1), `openOrders` 40 without a symbol, 1 with one. | the two signed reads of `BX-DC-13.coinm_flat` in `exchange status`; the report prints ACCEPTED, REFUSED with the code, or NOT_RUN | BX-ACC-01, BX-DC-13 |

## 17. Configuration keys (all values: proposed default - to be calibrated by evidence)

| Key | Proposed default - to be calibrated by evidence | Note |
|---|---|---|
| BX-CFG-01 `exchange.rest_base`, `exchange.ws_public`, `exchange.ws_market`, `exchange.ws_private`, `exchange.ws_api` | live: `https://fapi.binance.com`, `wss://fstream.binance.com/public`, `/market`, `/private`; demo: set by BX-PROBE-01 | Never hard-coded |
| BX-CFG-02 `exec.recv_window_ms` | 5000 | Binance recommends 5000 or less |
| BX-CFG-03 `time.offset_alarm_ms`, `time.resync_interval_s` | 500, 300 | Offset above the alarm blocks new intents. Alarm amended from 300 to 500 on 2026-10-10: on the user's 291 ms round trip to `fapi` a 300 ms alarm reads OK only while the PC clock is within about 150 ms, and the PC was further off then (it has since converged to about 50 ms, so 300 can be revisited). 500 is safe: the signed timestamp is offset-corrected and never ahead, and a raw clock inside the allowed region is at most 500 ms ahead against the exchange's 1000 ms limit |
| BX-CFG-04 `exec.settle_window_ms`, `exec.indeterminate.recheck_ms`, `exec.indeterminate.max_wait_s` | 5000, 1000, 60 | After max wait the symbol stays frozen and the user is alerted |
| BX-CFG-05 `exec.client_id.format` | 3-letter role, hyphen, 26-character time-ordered token (30 characters, limit 36) | Charset per BX-ORD-03 |
| BX-CFG-06 `exec.resp_type.market_ioc_fok` | `RESULT` | Others `ACK`; never the sole evidence |
| BX-CFG-07 `exec.retry.entry_attempts`, `exec.retry.reduce_only_attempts`, `exec.retry.backoff_ms` | 0, 3, [200, 400, 800] | Only for RETRYABLE_FAILURE; the backoff list is Binance's own example |
| BX-CFG-08 `stream.listenkey_keepalive_s` | 1500 | Validity is 60 minutes |
| BX-CFG-09 `stream.rotate_after_h` | 23 | Limit is 24 hours |
| BX-CFG-10 `stream.silence_timeout_s` | 200 | Server pings every 3 minutes |
| BX-CFG-11 `recon.poll_s.positions`, `.open_orders`, `.algo_orders`, `.balance`, `.symbol_config`, `.mode_flags`, `.api_trading_status` | 30, 30, 30, 60, 600, 900, 300 | Per symbol with a position or order; weights in section 4.2 |
| BX-CFG-12 `protect.verify_deadline_ms`, `protect.backstop.enabled`, `protect.backstop.breach_hold_s` | 3000, true, 5 | Backstop sends a reduce-only market close if mark breaches the stop trigger and no `ALGO_UPDATE` progress arrives |
| BX-CFG-13 `deadman.enabled`, `deadman.countdown_ms`, `deadman.heartbeat_s` | false, 120000, 30 | Gated by BX-PROBE-05; numbers copied from Binance's example |
| BX-CFG-14 `rate.ip_weight_fraction`, `rate.order_fraction` | 0.5, 0.5 | Share of the live pool the governor may spend |
| BX-CFG-15 `book.snapshot_limit`, `book.max_resyncs_per_hour` | 1000, 6 | Snapshot weight 20 |
| BX-CFG-16 `universe.contract_types`, `universe.quote_assets`, `universe.require_status` | [PERPETUAL], [USDT], TRADING | Allowlist of symbols is a separate user setting |
| BX-CFG-17 `exchange_info.refresh_s` | 900 | Also refreshed on `!contractInfo` events |

## Spec coverage

| Spec section | Where addressed |
|---|---|
| 1, 3, 5-12, 22-24, 28-29, 33-34, 37, 43, 45-47 | Not exchange-specific; no content in this note |
| 27 (journal), 36 (example session) | BX-DC-04 and BX-DC-21 (fill, commission and PnL data for the journal); the sequence in section 12 is the Binance-call form of the spec 36 session |
| 2 (desktop, no VPS) | BX-TIME-04, BX-DC-10, BX-DC-11, BX-DC-15 (sleep, clock, stream rotation) |
| 4 (tools) | Section 13 (data tools), 15.1 (execution tools), 15.3 (state reads) |
| 13 (no blind automation) | BX-DC-01, BX-DC-04, BX-DC-05 |
| 14 (exchange is source of truth) | Section 6, 15.3, BX-DC-04, BX-DC-05 |
| 15 (execution tools, result shape) | Sections 5, 8, 9, 15.1, 15.5 |
| 16 (reconciliation) | 7.3, 15.3, BX-DC-05, BX-DC-11 |
| 17 (timeout rule) | Section 7, BX-DC-02, BX-DC-03, 15.5 |
| 18 (position safety) | Section 9, BX-DC-06, BX-DC-07, BX-DC-08 |
| 19 (AI cannot change hard limits) | BX-DC-13 (no AI tool for mode, margin type, permissions) |
| 20 (risk engine inputs) | BX-ACC-05..08, BX-FLT, BX-DC-17 |
| 21 (modes) | BX-ENV-04, BX-ENV-05, BX-DC-20 |
| 25, 26 (events) | Sections 12, 13, 15.4 |
| 30 (adapters) | Whole note is the Binance adapter fact base; BX-DC-18 |
| 31, 32 (keys, secrets) | Section 3, BX-DC-14 |
| 35 (Python tools) | Sections 13, 15 |
| 38, 39 (multi-market, scanning) | BX-DC-16, section 13, BX-RL weights |
| 40 (portfolio awareness) | BX-ACC-06..11, BX-DC-22 |
| 41 (no-trade conditions) | BX-ACC-10, BX-FLT-04, BX-ERR, BX-DC-05, BX-DC-06, BX-DC-10, BX-DC-11, BX-DC-16 |
| 42 (human override) | BX-DC-09, BX-CXL-06, BX-DC-15 |
| 44 (audit) | BX-DC-02 (journal) |

## Assumptions and REQUIRES_VERIFICATION

| ID | Item | How it closes |
|---|---|---|
| A-01 | FETCH-class facts (S11 to S14, S16, S18 to S22, S24) passed through a summarising tool; numbers and names were cross-checked where two sources exist but wording is paraphrased. | Re-read the live pages in a browser before the implementation phase; probes confirm behaviour |
| A-02 | CONN-class facts (S17) come from Binance's own connector comments and models, which may lag the site. They carry: weights of `openOrders`, `openAlgoOrders`, `positionRisk`, `commissionRate`, `symbolConfig`, `adlQuantile`; the `newClientOrderId` uniqueness wording; stream payload keys. | Probes 04, 12, 13, 20 |
| A-03 | Per-endpoint pages for Cancel Order, Current All Open Orders, Position Information, Test Order, Change Initial Leverage, Change Margin Type could not be read; response fields for leverage and margin-type changes are unknown. | Probes 04, 17, 18 |
| A-04 | The REJECTED outcome class ("no order exists after a 4XX with a Binance code") is derived from "4XX = sender side", not stated for each code. | Probes 02, 03, 16 |
| A-05 | Which demo host and key type work, and how faithfully demo reproduces live Futures. | Probes 01, 21 |
| A-06 | Scope of the client-id duplicate check beyond open orders; `-2013` latency right after placement. | Probes 02, 03 |
| A-07 | Whether `openOrders` includes algo orders; whether `allOpenOrders` and `countdownCancelAll` touch algo orders. | Probes 04, 05 |
| A-08 | REST support for Ed25519; callable scope of `apiRestrictions`; meaning of `canWithdraw`. | Probes 14, 15 |
| A-09 | `closePosition` parameter conflict between the algo pages and error text; per-type mandatory algo parameters; `GTE_GTC`. | Probes 07, 08 |
| A-10 | REST `algoStatus` set; ids and order of events after a trigger. | Probes 09, 10 |
| A-11 | Commission field `n` semantics; status of partially filled MARKET orders. | Probes 11, 13 |
| A-12 | Liquidation price formula; ADL details beyond the rank fields. | Probe 20; use the exchange value |
| A-13 | Absence of an open-interest stream and of a futures system-status endpoint is based on the stream pages and the endpoint inventory read, not on a full-text search of all pages. | Review of the full stream index |
| A-14 | Third-party material was not used. Search-result summaries were used only to find pages. | n/a |
| A-15 | The assistant did not call any Binance endpoint with credentials and did not place orders (UD-07); all behaviour claims come from documentation. | Probes run by the built program |

## Open questions for the user

| # | Question | Recommended default |
|---|---|---|
| Q1 | Which API key type for the trade key? HMAC keys need a fixed IPv4 allowlist to trade; a home connection may change IP. | Self-generated Ed25519 key (fallback RSA); use HMAC plus allowlist only if your IPv4 is static. Subject to probe 14 |
| Q2 | May the built software use a Binance Futures Demo Trading account and API key for contract tests? Keys are entered by you locally, never in chat. | Yes |
| Q3 | Confirm the tradable universe: USDT-margined PERPETUAL symbols from your allowlist (for example BTC, ETH, SOL, BNB, XRP), no TradFi perpetuals, no non-ASCII symbols. | Yes, fixed allowlist |
| Q4 | Does the account hold any COIN-M or Portfolio Margin positions or orders? Position mode is now shared with COIN-M. | None; preflight refuses to run otherwise |
| Q5 | What if the main account already has open orders or positions at start-up (including on traded symbols)? | Do not touch them; freeze trading on those symbols and report |
| Q6 | Enable the heartbeat dead-man switch (cancels resting entries if the PC sleeps or goes offline) once it is proven to spare protective orders? | Off until probe 05 passes, then on |
| Q7 | Keep the BNB fee discount on (commission in BNB) or turn it off for simpler accounting? | Leave as is; the software records `commissionAsset` and converts |
| Q8 | May the tool server send an emergency reduce-only market close when protection is lost, rejected or cannot be verified? | Yes (matches your kill-switch rule: close only what cannot be verified as protected) |


## Amendments 2026-10-09

Added by review finding DA-12. This is an annotation of a static research note, not new research: the facts above are unchanged. The user decided on 2026-10-09 (`spec/readme-answers.md`, RD-Q-29) that no Binance Demo Trading account or key exists anywhere in the program, and chose real money from the first run (RD-Q-29 clarification). Every passage of this note that prescribes demo use is therefore superseded, for gating and implementation, by ARCHITECTURE AR-DEMO-01 and AR-DEMO-02 (classes SIM, LIVE_READ and NOT_APPLICABLE; DECIDED 2026-10-09 when the user accepted README RD-Q-53, `spec/readme-answers.md`, closing answers: it was PROPOSED when this note was annotated) and by the EXECUTION RV preface (the decisions on BX-PROBE-16, BX-PROBE-18 and EX-PRB-01 of 2026-10-09). An implementer follows the right-hand column, not the demo wording above. Closing note 2026-10-09: the facts that the demo probes would have established (the armed stop, the dead-man switch, client id reuse and the other order behaviours of the NOT_APPLICABLE rows below) stay UNPROVEN and the GO LIVE package lists them; nothing is probed with real orders to close them.

| Item of this note | Status 2026-10-09 |
|---|---|
| Section 16 introduction ("run ... on the user's demo key") | SUPERSEDED: no demo key exists. Probes run as the next rows say |
| BX-DC-18 ("run against demo at start-up and in CI") | SUPERSEDED in that clause: the adapter contract suite runs on `SimExchange` and the loopback fault-injecting server in CI, and at start-up only the read-only preflight BX-DC-13 runs, on the production host; no demo contract check exists. The rest of BX-DC-18 stands (unknown enum values are UNKNOWN, tolerate new fields, review the changelog) |
| BX-DC-20 | Its first sentence (demo is for contract tests of the execution path) is SUPERSEDED; its second sentence (PAPER is internal simulation, SHADOW sends nothing) stands |
| BX-PROBE-01, BX-PROBE-21 | NOT_APPLICABLE: they ask about a demo host that does not exist for this project |
| BX-PROBE-02, 03, 04, 06, 09, 10, 11, 13 | NOT_APPLICABLE as gates; `SimExchange` cases cover our handling (AR-DEMO-02); the question about the exchange stays REQUIRES_VERIFICATION with the conservative branch of the BX-DC rule |
| BX-PROBE-05, 07, 08, 17, 19, 20 | NOT_APPLICABLE |
| BX-PROBE-12, 14, 15, 22 | LIVE_READ: public data, or signed reads with the user's own read-only key on the production host; no order and no position |
| BX-PROBE-16 | SIM plus NOT_APPLICABLE: the `-1021` handling is a SIM case; "whether `-5028` guarantees no order" needs an order |
| BX-PROBE-18 | Not a gate and optional: `order/test` creates no order, but needs the trade key; earliest Phase 13 (EXECUTION RV preface) |
| BX-CFG-01 ("demo: set by BX-PROBE-01"), assumption A-05, question Q2 | Void; Q2 is answered NO (RD-Q-29) |

## Amendments 2026-10-11 (Phase 3, market data: LIVE readings of 2026-10-10 and 2026-10-11, public GET and read-only streams only)

- Local order book, first event (BX-DC-19): the Futures rule is `U <= lastUpdateId <= u` OR `pu == lastUpdateId`, never the Spot form `U <= lastUpdateId + 1 <= u` (update ids are one global, non-contiguous counter: `U` equalled the previous `u` plus 1 in about 1 of 2000 events; the snapshot id equalled an event's `u` in 5 of 8 snapshots); the `pu == lastUpdateId` branch is for a quiet symbol with no covering event (LIVE: one case, LGELECTRONICSUSDT). After the join every event needs `pu` equal to the previous `u`.
- `GET /fapi/v1/ticker/bookTicker` and the `dapi` twin: every row carries `lastUpdateId`, the same counter as the `u` of the `bookTicker` stream (equal in every case where the stream had emitted before the REST read: 28 of 28 in one capture); the all-symbol answer keeps expired delivery contracts (zero bid) and its used-weight header is unreliable, so the budget charges its own estimate (5 without a symbol, 2 with one).
- `klines` weight: DOC limit below 100 costs 1, below 500 costs 2, up to 1000 costs 5, above costs 10; LIVE clean first-call readings 99 = 1, 100 = 1, 101 = 2, 500 = 2, 501 = 5, so the two tables differ at 100 and 500. The governor charges the DOC table and every Phase 3 page asks for `limit=499` (2 under both tables); `endTime = firstOpenTime - 1` pages backwards without overlap (LIVE 2026-10-11, 1m, both hosts).
- On every `bookTicker` stream `E` is `T` or `T` plus 1 ms (a maximum of 23 ms in 19,378 rows of the aggregate stream); for `depth` `E - T` is at least 1 ms (median a few ms, maximum 300 ms), so a lag measured from `E` leaves out the matching engine delay.
