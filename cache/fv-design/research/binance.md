# Binance: every trading product an API bot can use, and what the plans already cover

Researcher run, 2026-10-23 (Asia/Riyadh morning; LIVE reads at 2026-10-23 02:14 UTC). Input to `.cache/fv-design/PLAN.md`.
Scope: the user's decision of 2026-10-23 (readme-answers "2026-10-23 — Every product on Binance, Bybit, OKX and Kraken" and its
clarification; RULES-PRECEDENCE "User amendment of the product scope (2026-10-23)"): every Binance trading product is BUILT, the bot
TRADES FUTURES ONLY by default, every other product stays OFF behind a per-exchange, per-product HUMAN switch in the portal.
Regional availability was deliberately NOT researched (the user states all four exchanges are allowed for him).

Method and rules of evidence:
- DOC = an official Binance page (developers.binance.com, binance.com support/announcements) with its URL. The developer site is a
  client-rendered app; its full text is published by Binance itself as `https://developers.binance.com/en/docs/llms.txt` (index of
  every REST/WS endpoint, method, path and security type) and `https://developers.binance.com/en/docs/llms-full.txt` (8.3 MB, every
  product guide, enum page and change log). Facts quoted from llms-full are cited with the page URL they carry
  (`https://developers.binance.com/en/docs/products/...`). Endpoint deep links (`.../en/docs/catalog/...#anchor`) were taken from
  Binance's official Python connector (github.com/binance/binance-connector-python, generated from Binance's OpenAPI specs), which
  prints the canonical catalog URL in each endpoint's docstring.
- LIVE = a keyless public GET made today from the laptop (no key, no login, no account): `https://api.binance.com/api/v3/exchangeInfo`,
  `https://fapi.binance.com/fapi/v1/exchangeInfo`, `https://dapi.binance.com/dapi/v1/exchangeInfo`,
  `https://eapi.binance.com/eapi/v1/exchangeInfo` (copies in this session's scratchpad only; not committed).
- REPO = a path in this tree or in `C:/Users/NSDAA/CRYPTO/.cache` (read-only).
- UNVERIFIED = not confirmed on an official page; the reason is given. No third-party site is used as a fact.
Nothing was written outside `.cache/fv-design/`. No tracked file was edited. No secret appears here.

---------------------------------------------------------------------------------------------------------------------------
## 0. ملخص قصير للمستخدم

1. بايننس فيها اليوم عبر الـ API هذه المنتجات التداولية: السبوت، والهامش (متقاطع ومعزول مع الاقتراض والسداد)، وعقود USDⓈ-M (دائمة
   بـ USDT وUSDC وUSD1 وU وعقد ETHBTC بهامش BTC، وربعية BTC/ETH، وعقود TradFi للأسهم والسلع والعملات، وعقود ما قبل الطرح مثل OPENAI
   وANTHROPIC)، وعقود COIN-M (دائمة وربعية بالعملة)، والأوبشن الأوروبي (8 أصول منها ذهب وفضة)، والهامش الموحّد Portfolio Margin،
   والتحويل Convert، وأوامر TWAP/VP، وتداول الأسهم الأمريكية الجديد، وأسواق التوقعات (Web3).
2. خططنا الحالية تغطي العقود فقط (USDⓈ-M وCOIN-M والربعية وTradFi). السبوت والهامش والأوبشن والهامش الموحّد والباقي غير مصمّمة،
   والصندوق الآمن (SAFE BOX) يمنعها الآن بالاسم.
3. كل منتج له محفظة منفصلة في بايننس. البرنامج لا يحوّل فلوس بين المحافظ (هذا قرار أمان قائم)، فكل منتج تشغّله لازم تموّل محفظته
   بيدك. الهامش الموحّد يلغي التحويلات لكنه يحتاج 50,000 USDT أو VIP 1 ويغيّر طريقة التصفية، فالمقترح يبقى مقفلاً.
4. بيع الأوبشن (الكتابة) في بايننس محصور بمن عنده VIP 1 أو 100,000 USDT وبطلب، ومسموح حالياً على BTC وETH فقط. الشراء متاح.
5. صلاحيات المفتاح المطلوبة للتداول الكامل بدون سحب: القراءة، والسبوت والهامش، وقرض الهامش، والعقود، والأوبشن الأوروبي. السحب
   والتحويل الداخلي يبقيان مقفلين.

---------------------------------------------------------------------------------------------------------------------------
## 1. Catalog at a glance

Default switch column = the proposed portal default under the user's 2026-10-23 rule (futures ON, everything else OFF; HUMAN switch).

| # | Product | Kind | Trading via API? | REST host / prefix | In current plans? | Proposed default |
|---|---|---|---|---|---|---|
| P1 | Spot | spot | yes | api.binance.com `/api/v3` | listing read only (MV13); no order path (P5, SAFE BOX forbid) | OFF |
| P2 | Cross Margin (Classic / Pro) | margin | yes | api.binance.com `/sapi/v1/margin` | no | OFF |
| P3 | Isolated Margin | margin | yes | api.binance.com `/sapi/v1/margin` (isIsolated) | no | OFF |
| P4 | USDⓈ-M perpetual, crypto (USDT, USDC, USD1, U, ETHBTC in BTC) | perpetual-linear | yes | fapi.binance.com `/fapi` | yes (P4, P5, MV, SAFE BOX) | ON (futures) |
| P5 | USDⓈ-M quarterly delivery (BTC, ETH) | dated-future | yes | `/fapi` | yes (P4 family, P5 U8, MV SL-C2 two-leg) | ON (futures) |
| P6 | USDⓈ-M TradFi perpetuals (equity, HK/KR/CN equity, commodity, index, FX) | perpetual-linear | yes (agreement first) | `/fapi` | yes (P4 D-17, P5 agreement HUMAN) | ON (futures), entries blocked until he signs |
| P7 | USDⓈ-M Pre-IPO / pre-market perpetuals | perpetual-linear | yes | `/fapi` | partly (P4 PREMARKET stress floor) | ON (futures) subject to liquidity gates |
| P8 | COIN-M perpetual and quarterly (inverse) | perpetual-inverse, dated-future | yes | dapi.binance.com `/dapi` | yes (P4, P5, MV) | ON (futures), needs coin funding |
| P9 | European Options, crypto (BTC, ETH, BNB, SOL, XRP, DOGE) | option | yes (buy; write only if approved) | eapi.binance.com `/eapi` | no (only the key flag) | OFF |
| P10 | European Options, TradFi (XAU, XAG; CL, BZ contracts listed) | option | yes (agreement first) | `/eapi` | no | OFF |
| P11 | Options block trades (RFQ, maker/taker) | option (block) | yes (market makers / block users) | `/eapi/v1/block/...` | no | OFF (not proposed) |
| P12 | Portfolio Margin (unified account mode) and its PAPI | account mode (unifies P2, P4-P8) | yes, if the account is PM | papi.binance.com `/papi` | refused (preflight FAIL; P5) | OFF (account mode) |
| P13 | Portfolio Margin Pro (incl. SPAN, options in PM) | account mode | yes, if approved | `/sapi/v1/portfolio`, `/papi` | no | OFF |
| P14 | Convert (spot RFQ, market and limit) | other (RFQ swap) | yes | `/sapi/v1/convert` | no (P5 refuses /sapi writes) | OFF |
| P15 | Futures Convert (inside USDⓈ-M wallet) | other (RFQ swap) | yes | `/fapi/v1/convert` | no | OFF |
| P16 | Algo orders TWAP / VP (spot and USDⓈ-M) | other (execution algo) | yes | `/sapi/v1/algo` | no | OFF |
| P17 | Stocks Trading (US equities and ETFs, tokenized mint/redeem) | spot (equity) | yes (disclaimer first) | `/sapi/v1/equity` | no | OFF |
| P18 | Spot Block Matching | spot (block) | yes, whitelist only | `/sapi/v1/block-match` | no | OFF (not proposed) |
| P19 | Prediction Trading (Binance Web3 wallet) | other (event outcome) | yes | `/sapi/v1/w3w/wallet/prediction` | no | OFF; recommend OUT (Web3/DeFi rule) |
| P20 | Alpha Trading | spot (on-chain tokens) | NO order API (public market data only) | `/bapi/defi/v1/public/alpha-trade` | no | not buildable |
| — | Copy trading, grid/arbitrage bots, earn, staking, loans, P2P, launchpool, etc. | non-trading | no | various | — | — (section 4) |

Counts (LIVE 2026-10-23 02:14 UTC): spot 3,736 symbols, 1,387 TRADING (800 of them margin-enabled); USDⓈ-M 931 symbols (567 crypto
perpetuals TRADING, 225 TradFi perpetuals TRADING, 4 quarterlies, 134 SETTLING, 1 PENDING_TRADING); COIN-M 30 symbols (20 perpetuals,
10 quarterlies); options 1,716 symbols on 8 underlyings (1,624 crypto, 92 TradFi).

---------------------------------------------------------------------------------------------------------------------------
## 2. Account structure (what "a Binance account" is to a bot)

- Separate wallets per product: Spot, Funding, Cross Margin, one Isolated Margin account per pair, USDⓈ-M Futures, COIN-M Futures,
  Options, and (only when activated) Portfolio Margin. The universal-transfer enum lists exactly these wallet pairs (MAIN, FUNDING,
  MARGIN, ISOLATEDMARGIN, UMFUTURE, CMFUTURE, OPTION, PORTFOLIO_MARGIN).
  DOC https://developers.binance.com/en/docs/catalog/core-trading-wallet/api/rest-api/asset#user-universal-transfer
- "Binance keeps Spot (exchange wallet) and Margin wallets separate. For cross margin, you have to transfer assets to the cross margin
  account; for isolated margin, you have to transfer to the specific isolated account for the trading pair."
  DOC https://developers.binance.com/en/docs/products/margin-trading/best-practice
- The only unified mode is Portfolio Margin: "Your funds in Futures and Margin Wallets will be moved to your Portfolio Margin Account"
  (Cross Margin, USDⓈ-M and COIN-M). Options stay a separate, non-PM wallet in standard PM.
  DOC https://www.binance.com/en/support/faq/how-to-activate-the-portfolio-margin-mode-on-binance-7ee6b3f65d5a421491c0a5588223fd14 (updated 2026-02-20)
  DOC https://www.binance.com/en/support/faq/portfolio-margin-pro-and-portfolio-margin-similarities-and-differences-ee2d73ec5efc4cd6b75c28a9f5a31026 (updated 2026-01-02)
- Account-wide futures settings now shared between USDⓈ-M and COIN-M (CM/UM integration, rolled out 2026-06-24..30): one
  `dualSidePosition` for both (flipping either flips both; rejected if either side has an order or position), STP taken from UM, ONE
  IP weight pool of 2400/min and ONE order pool of 1200/min and 300/10 s across fapi and dapi.
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice
- USDⓈ-M asset mode: single-asset (default) or Multi-Assets mode (`POST /fapi/v1/multiAssetsMargin`); margin assets accepted LIVE:
  USDT, BTC, BNB, ETH, USDC, FDUSD, BNFCR, BFUSD, LDUSDT, RWUSD, USD1, U (fapi exchangeInfo `assets`).
- Cross margin sub-modes: Cross Margin Classic and Cross Margin Pro (collateral haircuts; in Pro the collateral margin level also
  triggers margin call and liquidation). DOC https://developers.binance.com/en/docs/products/margin-trading/best-practice
- Opening a product is a HUMAN act on the website/app: futures account (key must be created AFTER futures is enabled), margin
  account ("complete the margin quiz and agree to the margin terms"), options account (Option Trading Guide).
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/quick-start ;
  DOC https://developers.binance.com/en/docs/products/margin-trading/best-practice ;
  DOC https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072 (updated 2025-03-20)

---------------------------------------------------------------------------------------------------------------------------
## 3. Products in detail

### P1. Spot
- What: order-book spot trading of 1,387 TRADING pairs (LIVE); quote assets led by USDT 516, TRY 310, USDC 256, U 48, BTC 38, FDUSD 32,
  USD1 31, EUR 29 (LIVE). Trading product: yes. Kind: spot.
- API:
  - Instruments: `GET /api/v3/exchangeInfo` (also on keyless `https://data-api.binance.vision`), `GET /api/v3/executionRules`,
    `GET /sapi/v1/spot/delist-schedule`, `GET /sapi/v1/spot/open-symbol-list`.
  - Market data: depth, trades, aggTrades, klines, uiKlines, ticker (rolling, 24hr, tradingDay, bookTicker, price), avgPrice,
    referencePrice, historicalBlockTrades. WS streams `wss://stream.binance.com:9443` (ws/stream) and `wss://data-stream.binance.vision`;
    SBE streams `wss://stream-sbe.binance.com`.
  - Orders: `POST /api/v3/order`, `/order/test`, `/order/cancelReplace`, `PUT /api/v3/order/amend/keepPriority`, order lists
    `/orderList/oco`, `/oto`, `/otoco`, `/opo`, `/opoco`, SOR `/sor/order`; cancel `DELETE /api/v3/order`, `/openOrders`, `/orderList`.
    WebSocket API `wss://ws-api.binance.com:443/ws-api/v3` (order.place, order.cancel, orderList.place.*, sor.order.place, ...).
    FIX order entry `tcp+tls://fix-oe.binance.com:9000` (Ed25519 keys only, key permission FIX_API).
  - Account: `GET /api/v3/account`, `/myTrades`, `/allOrders`, `/openOrders`, `/account/commission`, `/rateLimit/order`,
    `/myPreventedMatches`, `/myAllocations`, `/order/amendments`.
  - User data: subscribe on the WebSocket API (`userDataStream.subscribe`, `userDataStream.subscribe.signature`); events
    outboundAccountPosition, balanceUpdate, executionReport. The REST listenKey path is no longer in the Spot REST list.
  DOC https://developers.binance.com/en/docs/llms.txt (Spot REST API, Spot WebSocket API, Spot WebSocket Market Streams) ;
  DOC https://developers.binance.com/en/docs/products/spot/user-data-stream ; DOC https://developers.binance.com/en/docs/products/spot/fix-api ;
  DOC https://developers.binance.com/en/docs/catalog/core-trading-spot-trading/api/rest-api/trade#new-order
- Order types: LIMIT, MARKET (quantity or quoteOrderQty), STOP_LOSS, STOP_LOSS_LIMIT, TAKE_PROFIT, TAKE_PROFIT_LIMIT, LIMIT_MAKER
  (post-only); trailingDelta trailing stops; iceberg; pegged orders (PRIMARY_PEG, MARKET_PEG); TIF GTC/IOC/FOK; order lists OCO,
  OTO, OTOCO, OPO, OPOCO; SOR; amend-keep-priority; STP modes NONE, EXPIRE_MAKER, EXPIRE_TAKER, EXPIRE_BOTH, DECREMENT, TRANSFER.
  DOC https://developers.binance.com/en/docs/products/spot/enums ; LIVE (all 3,736 symbols list the seven order types).
- Margin and settlement: none (fully funded, immediate settlement into the Spot wallet; no liquidation, no funding, no expiry).
  Shorting is only possible through margin (P2/P3).
- Permission: `enableSpotAndMarginTrading`. "By default, an API key cannot TRADE."
  DOC https://developers.binance.com/en/docs/products/spot/rest-api (Endpoint security)
- Already in plans: MV13 builds a KEYLESS spot exchangeInfo listing-diff reader for announcements (REPO `.cache/mv-design/PLAN.md:540`,
  `:1334`, `:1342`); MV law 5 "No spot orders, ever" (`:716`) is SUPERSEDED by the 2026-10-23 decision. P5 "No ... Spot ... code"
  (REPO `.cache/p5-design/PLAN.md:438`) and SAFE BOX "every spot path or category" refused (REPO `.cache/si-design/PLAN.md:774`, `:2820`)
  must be amended per product. No spot order code exists in src (REPO grep `/api/v3/order`: 0 files).

### P2/P3. Margin: Cross (Classic/Pro) and Isolated
- What: spot pairs traded on borrowed funds; long by borrowing quote, short by borrowing base and selling. 800 TRADING pairs are
  margin-enabled (LIVE `isMarginTradingAllowed`). Trading product: yes. Kind: margin.
- API (all on api.binance.com):
  - Instruments: `GET /sapi/v1/margin/allPairs`, `/isolated/allPairs`, `/allAssets`, `/delist-schedule`, `/list-schedule`,
    `/restricted-asset`, `/limit-price-pairs`, `/isolatedMarginTier`, `/leverageBracket` (Cross Margin Pro), `/priceIndex`,
    `/risk-based-liquidation-ratio`, `/crossMarginCollateralRatio`, `/available-inventory`.
  - Borrow/repay: `POST /sapi/v1/margin/borrow-repay` (type BORROW or REPAY, isIsolated, symbol), `GET .../borrow-repay`,
    `/maxBorrowable`, `/interestHistory`, `/next-hourly-interest-rate`, `/interestRateHistory`.
  - Orders: `POST /sapi/v1/margin/order` (isIsolated, sideEffectType NO_SIDE_EFFECT / MARGIN_BUY / AUTO_REPAY / AUTO_BORROW_REPAY,
    autoRepayAtCancel), `/order/oco`, `/order/oto`, `/order/otoco`, cancels, `POST /sapi/v1/margin/manual-liquidation`.
  - Account: `GET /sapi/v1/margin/account` (marginLevel, liabilities), `/isolated/account`, enable/disable isolated account
    (`POST|DELETE /sapi/v1/margin/isolated/account`), `/tradeCoeff`, `/capital-flow`, `/forceLiquidationRec`, `/maxTransferable`.
  - User data: listen token `POST /sapi/v1/userListenToken` (24 h max) then `userDataStream.subscribe.listenToken` on
    `wss://ws-api.binance.com:443/ws-api/v3` (successor of the deprecated listenKey stream); old `/sapi/v1|v2/margin/listen-key` still listed.
  - Special low-latency key (`/sapi/v1/margin/apiKey`), VIP 4 and above.
  DOC https://developers.binance.com/en/docs/llms.txt (Margin REST API) ; DOC https://developers.binance.com/en/docs/products/margin-trading/best-practice ;
  DOC https://developers.binance.com/en/docs/products/margin-trading/listen-token-data-stream ;
  DOC https://developers.binance.com/en/docs/catalog/core-trading-margin-trading/api/rest-api/trade#margin-account-new-order ;
  DOC https://developers.binance.com/en/docs/catalog/core-trading-margin-trading/api/rest-api/borrow-repay#margin-account-borrow-repay
- Order types: as spot (LIMIT, MARKET, STOP_LOSS, STOP_LOSS_LIMIT, TAKE_PROFIT, TAKE_PROFIT_LIMIT, LIMIT_MAKER; GTC/IOC/FOK; OCO, OTO,
  OTOCO). Margin order weight is 6 (UID), or 1500 (UID) with MARGIN_BUY or AUTO_BORROW_REPAY.
  DOC https://developers.binance.com/en/docs/products/margin-trading/common-definition ; DOC catalog margin-account-new-order (above)
- Margin, liquidation, settlement: interest accrues hourly from the moment of borrowing; repayment covers interest first; borrow can
  fail for lack of inventory (-3045); some pairs have a limit-price band of ±15% of index (-3064).
  Liquidation margin levels (DOC FAQ updated 2026-07-21): Cross Margin Classic ≤ 1.1 (margin call 1.3 at 3x, 1.16 at 5x); Isolated
  ≤ 1.18 at 3x, ≤ 1.15 at 5x, ≤ 1.05 at 10x (margin calls 1.22 / 1.19 / 1.1); liquidation fee 2% of debt repaid (Classic and Isolated).
  Cross Margin Pro thresholds and fee: UNVERIFIED (not on that page).
  DOC https://www.binance.com/en/support/faq/how-are-liquidations-triggered-on-binance-margin-c08f0ef718214f40b651a2018ce1f71b
  marginLevelStatus values EXCESSIVE, NORMAL, MARGIN_CALL, PRE_LIQUIDATION, FORCE_LIQUIDATION (DOC best-practice above).
- Permission: "Enable Spot & Margin Trading, and Enable Margin Loan, Repay & Transfer, otherwise margin API calls will be rejected"
  (`enableSpotAndMarginTrading` + `enableMargin`). NOTE: the margin flag is labelled "Loan, Repay & Transfer"; whether it also
  enables cross/isolated transfers without `permitsUniversalTransfer` is UNVERIFIED (the funding path documented is
  `POST /sapi/v1/asset/transfer`, which needs Permits Universal Transfer). DOC best-practice above; DOC catalog user-universal-transfer.
- Already in plans: none. Existing preflight treats `enableMargin` / `enableSpotAndMarginTrading` as WARN (held) under
  SINGLE_KEY_FULL_TRADING (REPO `src/trader/sys/preflight/checks.py:44-56`). SAFE BOX refuses every /sapi path except apiRestrictions.

### P4. USDⓈ-M perpetuals (crypto)
- What: linear perpetuals. LIVE TRADING: USDT-margined 524, USDC-margined 38, USD1-margined 2 (BTCUSD1, ETHUSD1), U-margined 2
  (BTCU, ETHU), and one BTC-margined linear perpetual ETHBTC; `futuresType` U_MARGINED. Trading product: yes. Kind: perpetual-linear.
- API: base `https://fapi.binance.com`.
  - Instruments: `GET /fapi/v1/exchangeInfo` (contractType, underlyingType, underlyingSubType, marginAsset, filters, orderTypes,
    timeInForce), `/fundingInfo`, `/leverageBracket`, `/symbolConfig`, `/accountConfig`, `/indexInfo`, `/constituents`.
  - Market data: depth, rpiDepth, trades, aggTrades, klines (mark/index/premium/continuous), premiumIndex (mark price, funding),
    fundingRate (rateType Regular/Special), openInterest, `/futures/data/*` statistics, symbolAdlRisk, insuranceBalance.
    WS streams `wss://fstream.binance.com/public` (book) , `/market` (mark, kline, ticker, liquidations), `/private` (user data);
    legacy `wss://fstream.binance.com/ws|stream` was decommissioned 2026-04-23.
  - Orders: `POST /fapi/v1/order` (LIMIT/MARKET; stop types rejected with -4120), conditional orders `POST|GET|DELETE /fapi/v1/algoOrder`
    (algo service since 2025-12-09), `PUT /fapi/v1/order` (modify, modifyId), batchOrders, `POST /fapi/v1/leverage`, `/marginType`,
    `/positionMargin`, `/positionSide/dual`, `/multiAssetsMargin`, `countdownCancelAll`. WebSocket API `wss://ws-fapi.binance.com/ws-fapi/v1`
    (order.place, order.modify, order.cancel, algoOrder.place, algoOrder.cancel).
  - Account: `GET /fapi/v3/account`, `/fapi/v3/balance`, `/fapi/v3/positionRisk`, `/income`, `/userTrades` (3 months), `/allOrders`,
    `/forceOrders` (90 days), `/commissionRate`, `/apiTradingStatus`, `/rateLimit/order`, `/adlQuantile`.
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info ;
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/Important-WebSocket-Change-Notice ;
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/change-log (2025-11-06 algo migration; 2026-07-23 rateType) ;
  DOC https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade#new-order ;
  DOC https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade#new-algo-order
- Order types: LIMIT, MARKET, STOP, STOP_MARKET, TAKE_PROFIT, TAKE_PROFIT_MARKET, TRAILING_STOP_MARKET (the last five only through
  algoOrder); TIF GTC, IOC, FOK, GTX (post-only), GTD, RPI (retail price improvement, post-only); priceMatch OPPONENT/QUEUE variants
  (OPPONENT_10/20 temporarily removed 2025-10-23); STP EXPIRE_TAKER/MAKER/BOTH; workingType MARK_PRICE/CONTRACT_PRICE; reduceOnly,
  closePosition. Algo-service caveats: no margin check before a conditional order triggers; untriggered conditional orders cannot be
  modified; conditional-order limit 200 across all symbols.
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/common-definition ; DOC change-log 2025-11-06, 2025-12-29.
- Margin and settlement: cross or isolated per symbol (`marginType`), one-way or hedge (account-wide, shared with COIN-M), funding at
  per-symbol intervals (`/fapi/v1/fundingInfo`), liquidation into the insurance fund and ADL. Max leverage is per symbol (bracket 1;
  e.g. 150 for BTCUSDT) since the 2026-10-09 doc correction. DOC change-log 2026-10-09.
- Permission: `enableFutures` (cannot be enabled on keys created before the futures account, or while Portfolio Margin is active).
  DOC https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072
- Already in plans: fully. P4 families and caps (REPO `.cache/p4-design/PLAN.md:1298`, USDC pool `:879`, `:1085`; one-way and
  single-asset required `:145`); P5 order paths, algoOrder, U10 never write modes (REPO `.cache/p5-design/PLAN.md:628`, `:880`, `:1943`);
  MV segment USD_M and MarginModel BINANCE_USDM (REPO `.cache/mv-design/PLAN.md:256-274`); SAFE BOX Binance rows (REPO
  `.cache/si-design/PLAN.md:723-728`). Market/account READ code exists (REPO `src/trader/adapters/binance/`).

### P5. USDⓈ-M quarterly delivery
- What: BTCUSDT_261225, ETHUSDT_261225, BTCUSDT_270326, ETHUSDT_270326 (LIVE; contractType CURRENT_QUARTER / NEXT_QUARTER, delivery
  2026-12-25 08:00 UTC and 2027-03-26 08:00 UTC). The enum also has CURRENT_MONTH / NEXT_MONTH (none listed LIVE) and
  PERPETUAL_DELIVERING. Kind: dated-future.
- API: as P4; settlement price `GET /futures/data/delivery-price`; statuses PRE_DELIVERING, DELIVERING, DELIVERED.
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/common-definition ; DOC llms.txt (USDⓈ-M REST list)
- Settlement: cash delivery at the delivery price at expiry (USDT). Whether delivery cancels open orders: UNVERIFIED (P5 D15 notes it).
- Already in plans: yes (P4 family quarterly_delivery, BTC and ETH only, `:1291`, `:1298`; P5 U8 settle at delivery with entries
  blocked 48 h before (readme row "Phase 5 plan"); MV two-leg SL-C2 perpetual-vs-quarterly, MV15/MV23).

### P6. USDⓈ-M TradFi perpetuals
- What: 225 TRADING (LIVE) USDT-, USDC/USD1-margined perpetuals on EQUITY (187), HK_EQUITY (15), KR_EQUITY (8), CN_EQUITY (2),
  COMMODITY (8), INDEX (3), FX (1) underlyings; contractType TRADIFI_PERPETUAL. Kind: perpetual-linear.
- API: as P4, plus `GET /fapi/v1/tradingSchedule` and the WS `tradingSession` stream (US, HK, KR, CN equity and FX sessions REGULAR /
  NO_TRADING), and the agreement endpoint `POST /fapi/v1/stock/contract` (also `/papi/v1/um/stock/contract`).
  DOC change-log 2025-12-11, 2026-06-02, 2026-07-16, 2026-08-17, 2026-09-21 ;
  DOC https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade#futures-tradfi-perps-contract
- Funding: equity dividends produce an extra "Special" funding rate (`GET /fapi/v1/fundingRate` field `rateType`, 2026-07-23) booked
  as income type `SPECIAL_FUNDING_FEE` ("Tradfi Dividend funding fee", 2026-09-10). DOC change-log.
- Already in plans: yes (P4 D-17 TradFi schedule, caps 3, stress floors; P5: he signs the TradFi-Perps agreement himself, the program
  never calls `/stock/contract`, REPO `.cache/p5-design/PLAN.md:1956`; ROADMAP human step 6). GAP: the dividend "Special" funding
  (rateType Special / SPECIAL_FUNDING_FEE) appears in no plan (REPO grep p4/p5/mv/si: 0 hits).

### P7. USDⓈ-M Pre-IPO / pre-market perpetuals
- What: OPENAIUSDT, ANTHROPICUSDT, MOONSHOTUSDT, OURAUSDT with underlyingType PREMARKET; 3 TRADIFI_PERPETUAL rows carry
  underlyingSubType "Pre-IPO" (LIVE). Kind: perpetual-linear on a private-company reference.
- API: as P4. Index method, agreement requirement and listing rules for these: UNVERIFIED (no official page read in this run).
- Already in plans: partly (P4 stress floor "PREMARKET 0.30", REPO `.cache/p4-design/PLAN.md:1345`).
- Spot "Pre-Market" (tokens traded before official spot listing, Launchpool rewards) exists as a Binance product, but API support for
  pre-market spot pairs is UNVERIFIED (no API mention found). DOC
  https://www.binance.com/en/support/announcement/binance-launches-pre-market-exclusive-offering-for-users-to-acquire-tokens-before-official-spot-listing-e6db38d921e4416384546dcf94cbf06a

### P8. COIN-M perpetual and quarterly (inverse)
- What: 20 inverse perpetuals (BTCUSD_PERP and 19 others) and 10 quarterlies (BTC, ETH, BNB, SOL, XRP; 261225 and 270326), margined
  and settled in the base coin; contractSize 100 USD for BTC, 10 USD for the others (LIVE). Kind: perpetual-inverse and dated-future.
- API: base `https://dapi.binance.com`; WS `wss://dstream.binance.com`; WS API `wss://ws-dapi.binance.com/ws-dapi/v1`. Same shape as
  fapi. Since the integration: stop-type orders move to `POST /dapi/v1/algoOrder` (plain `/dapi/v1/order` rejects them with -4120
  after a separately announced date), `PUT /dapi/v1/order` needs both price and quantity, shared weight/order pools and position mode
  with UM. DOC https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/general-info ;
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice
- Order types: LIMIT, MARKET, STOP, STOP_MARKET, TAKE_PROFIT, TAKE_PROFIT_MARKET, TRAILING_STOP_MARKET; TIF GTC/IOC/FOK/GTX (no GTD
  LIVE).
- Margin and settlement: coin collateral (BTC for BTCUSD), PnL in coin, cross/isolated, funding on perpetuals, cash delivery on
  quarterlies.
- Already in plans: yes (P4 coin_m families and inverse math; P5 COIN-M stops via /dapi/v1/algoOrder, REPO `.cache/p5-design/PLAN.md:160-161`,
  shared pools `:286-287`; MV segment COIN_M). Needs coin funding of the COIN-M wallet by the user (ROADMAP human step 7).

### P9/P10. European Options (EAPI): crypto and TradFi
- What: European-style vanilla CALL/PUT options, quoted, margined and settled in USDT (`optionAssets` = USDT only). LIVE: 1,716 symbols
  (format `BTC-261225-85000-C`); underlyings BTCUSDT 684, ETHUSDT 570, BNBUSDT 154, SOLUSDT 102, XRPUSDT 66, DOGEUSDT 48 (contractType
  CRYPTO_OPTIONS) and XAUUSDT 48, XAGUSDT 44 (TRADFI_OPTIONS, underlyingType COMMODITY; contracts for CLUSDT and BZUSDT are listed but have
  no live symbols); unit 1, 100 or 1000; expiries daily/weekly/monthly/quarterly to 2027-09-24, crypto at 08:00 UTC, TradFi at 21:00 UTC.
  Kind: option. Trading product: yes.
- API: base `https://eapi.binance.com`.
  - Instruments: `GET /eapi/v1/exchangeInfo` (optionContracts with `nakedSell`, optionSymbols with strike, expiry, unit, initialMargin,
    maintenanceMargin, minInitialMargin, minMaintenanceMargin, liquidationFeeRate, filters).
  - Market data: depth, trades, blockTrades, klines, ticker, mark (`GET /eapi/v1/mark`, greeks/IV), index, openInterest,
    exerciseHistory. WS: `wss://fstream.binance.com/public/` and `/market/` (streams `<underlying>@optionMarkPrice`, `@optionTicker`,
    `@optionTrade`, depth, `!optionSymbol`, `!index@arr`, openInterest); 200 streams per connection, 10 msgs/s.
  - Orders: `POST /eapi/v1/order` (type LIMIT only; timeInForce GTC/IOC/FOK/GTX; reduceOnly, postOnly, isMmp, STP mode;
    weight IP 0), `POST|DELETE /eapi/v1/batchOrders`, `DELETE /eapi/v1/order`, `/allOpenOrders`, `/allOpenOrdersByUnderlying`.
    Market-maker tools: MMP (`/eapi/v1/mmpSet`, `/mmp`, `/mmpReset`), kill-switch (`/eapi/v1/countdownCancelAll` and heartbeat).
  - Account: `GET /eapi/v1/marginAccount` (Option Margin Account, riskLevel), `/position`, `/openOrders`, `/historyOrders`,
    `/userTrades`, `/exerciseRecord`, `/bill` (funding flow incl. EXERCISE_PNL, EXERCISE_FEE), `/commission`.
  - User data: `POST /eapi/v1/listenKey` (60 min) then `wss://fstream.binance.com/private/ws/<listenKey>` (ACCOUNT_UPDATE,
    BALANCE_POSITION_UPDATE, ORDER_TRADE_UPDATE).
  - TradFi options agreement: `POST /eapi/v1/stock/contract` (2026-07-09).
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-options/general-info ;
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-options/common-definition ;
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-options/websocket-market-streams/Connect ;
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-options/user-data-streams ;
  DOC https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-options/api/rest-api/trade#new-order ;
  DOC https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-options/api/rest-api/account#option-margin-account-information ;
  DOC https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-options/api/rest-api/trade#tradfi-options-contract
- Margin, exercise, settlement:
  - Buyers pay the premium only, no margin requirement, no liquidation (DOC
    https://www.binance.com/en/support/faq/introduction-to-binance-options-374321c9317c473480243365298b8706, updated 2026-01-12).
  - In-the-money options are exercised automatically at expiry; P/L settles into the Options account (DOC
    https://www.binance.com/en/support/faq/frequently-asked-questions-on-binance-options-rfq-6d3a80c6574f482eb45457eac64bbff6, updated 2026-05-06).
    Settlement price method and exercise fee are in the Clearing Procedures / Contract Specifications (the contract-spec page is
    client-rendered and could not be read: UNVERIFIED in this run).
  - Writing (selling to open) is restricted: short selling "currently available for certain Digital Assets" (RFQ FAQ above) and LIVE
    `nakedSell` is true only for BTCUSDT and ETHUSDT; writing access is by application, eligibility VIP 1 or ≥ 100,000 USDT in the master
    account (DOC https://www.binance.com/en/support/announcement/binance-options-expands-options-writing-access-eligibility-23b9d38c76804aa7bf3786e0188c5c44,
    2023-09-27; whether still current is UNVERIFIED). Short positions use the per-symbol initial/maintenance margin fields (LIVE) and
    can be liquidated (liquidationFeeRate, LIVE); the exact short-margin formula is UNVERIFIED.
  - Binance announced on 2025-11-12 that it is "rebuilding the Options system" and opened a new Options Demo API environment
    (DOC change-log 2025-11-12): expect API churn.
- Permission: `enableVanillaOptions`. The user keeps it ON (readme-answers row "Options and FIX permissions", REPO
  `docs/spec/readme-answers.md:103`). CONFLICT to settle in the plan: ROADMAP human step 3 still asks him to turn Vanilla Options and
  FIX OFF (REPO `.cache/ROADMAP.md:28`, `:503`); the readme row and the 2026-10-23 scope decision win.
- Already in plans: none beyond the key flag (preflight WARN "held by the user's decision"; no options code, readme row 103). SAFE BOX
  has no /eapi row (reads only /fapi and /dapi, REPO `.cache/si-design/PLAN.md:728`). KR-design refuses Kraken options paths only.

### P11. Options block trades
- `POST|PUT|DELETE /eapi/v1/block/order/create`, `GET /eapi/v1/block/order/orders`, `POST|GET /eapi/v1/block/order/execute`,
  `GET /eapi/v1/block/user-trades` (maker creates, taker executes; liquidity MAKER/TAKER). Trading product: yes (option, block/RFQ).
  Intended for block/market-maker users; eligibility UNVERIFIED. DOC llms.txt (Options REST API); DOC change-log 2024-11 entries.
  Not in plans. Not proposed for the bot at his size.

### P12/P13. Portfolio Margin (PAPI) and Portfolio Margin Pro
- What: an ACCOUNT MODE, not an instrument. PM merges Cross Margin, USDⓈ-M and COIN-M wallets into one account with one risk number
  uniMMR = Σ adjusted equity / Σ MM; "keep a uniMMR above 1.05 (105%) to avoid liquidation"; below it triggers full liquidation; negative
  balances allowed above 105% with daily interest; auto-repay attempts. PM Pro adds SPAN (options inside PM: `futureType OPTION` "for
  SPAN only"), bankruptcy loan, delta mode, margin-call level, uniMMR drop notifications.
  DOC https://www.binance.com/en/support/faq/binance-portfolio-margin-trading-rules-174861644e7049aaa64845f1db2e4376 (updated 2026-05-19) ;
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/change-log (2026-10-15, 2026-10-22, 2026-01-09)
- Eligibility: PM = VIP 1-9 or total assets above 50,000 USDT; PM Pro = VIP 7-9 or above 10,000,000 USDT plus application and legal
  agreement (DOC similarities page, updated 2026-01-02). Activation requires Cross Margin with no loans/orders/positions, futures with no
  orders/positions, NOT Isolated Margin and NOT Multi-Assets mode; mode switch up to 10 times in 24 h; recreate the API key after
  switching; futures permission cannot be enabled while PM is active (DOC activation page; DOC API-key FAQ).
- API: base `https://papi.binance.com`: `POST|PUT|DELETE /papi/v1/um/order`, `/papi/v1/cm/order`, `/papi/v1/margin/order` (+OCO),
  UM conditional orders through `/papi/v1/um/algo/order` (since 2026-04-28; the old `/um/conditional/*` deprecated), CM conditional
  `/papi/v1/cm/conditional/order`, borrow `POST /papi/v1/marginLoan`, repay `POST /papi/v1/repayLoan`, `/margin/repay-debt`, account
  `GET /papi/v1/account`, `/balance`, `/um/account`, `/cm/account`, positionRisk, leverage, position mode; user data
  `wss://fstream.binance.com/pm/ws/<listenKey>`. Limits: IP 6000/min, orders 1200/min. PM Pro adds `/sapi/v1/portfolio/*`.
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-portfolio-margin/general-info ;
  DOC https://developers.binance.com/en/docs/products/derivatives-trading-portfolio-margin/common-definition ;
  DOC https://developers.binance.com/en/docs/catalog/advanced-trading-derivatives-trading-portfolio-margin/api/rest-api/trade#new-um-order
- Order types: LIMIT, MARKET; conditional STOP, STOP_MARKET, LIMIT_MAKER, TAKE_PROFIT, TAKE_PROFIT_MARKET, TRAILING_STOP_MARKET;
  margin sideEffectType NO_SIDE_EFFECT / MARGIN_BUY / AUTO_REPAY (DOC PM common-definition).
- Permission: `enablePortfolioMarginTrading`.
- Already in plans: REFUSED. "Kept regardless ... portfolio margin OFF" (readme row "Key model (supersedes...)", REPO
  `docs/spec/readme-answers.md:78`); preflight FAIL under every key model (REPO `src/trader/sys/preflight/checks.py:44-56`); P5 refuses
  it. Recommendation for fv-design: keep PM as an account-mode switch that stays OFF and FAIL (not reachable at his size, removes
  isolated margin, replaces per-position liquidation with account-wide full liquidation, needs a new key after each switch). If the user
  ever wants it, it is a separate account-mode project, not a product toggle.

### P14/P15. Convert and Futures Convert
- Convert (spot wallets): `GET /sapi/v1/convert/exchangeInfo`, `/assetInfo`, `POST /sapi/v1/convert/getQuote`, `/acceptQuote`,
  limit orders `POST /sapi/v1/convert/limit/placeOrder`, `/limit/cancelOrder`, `GET /limit/queryOpenOrders`, `/orderStatus`,
  `/tradeFlow`. Binance: API use "is not suitable for purposes including price arbitrage, high frequency trading, or price
  exploitation". Kind: other (RFQ swap); trading product: yes.
  DOC https://developers.binance.com/en/docs/products/convert/Introduction ; DOC llms.txt (Convert REST API)
- Futures Convert (inside the USDⓈ-M wallet): `GET /fapi/v1/convert/exchangeInfo` (weight 20), `POST /fapi/v1/convert/getQuote`
  (50), `/acceptQuote` (200), `GET /fapi/v1/convert/orderStatus` (50).
  DOC https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/convert#send-quote-request
- Which key flag Convert needs: UNVERIFIED (security type TRADE; presumably spot trading for /sapi convert and futures for /fapi convert).
- Already in plans: no (P5 refuses /sapi writes; MV saved OKX "convert" paths as refused writes).

### P16. Algo orders (TWAP / Volume Participation)
- Spot: `POST /sapi/v1/algo/spot/newOrderTwap`, `/newOrderVp`; futures: `POST /sapi/v1/algo/futures/newOrderTwap`, `/newOrderVp`;
  query/cancel/sub-orders endpoints. Execution service that slices a parent order into child orders. Kind: other; trading product: yes.
  DOC https://developers.binance.com/en/docs/products/algo/Introduction ; DOC llms.txt (Algo Trading REST API)
- Minimum sizes / eligibility: UNVERIFIED. Not in plans. Low value at 200 USD.

### P17. Stocks Trading (US equities and ETFs)
- What (live since 2026-07-20): buy and sell US-listed stocks and ETFs (`AAPL`, `SPY`, ...) with crypto through an upstream broker;
  optional tokenized mint/redeem. Kind: spot (equity), long only (BUY/SELL of shares; no short or leverage documented). Trading: yes.
- API: `/sapi/v1/equity/*` on api.binance.com: market exchangeInfo, tokenized-assets, quote; `POST /sapi/v1/equity/order/place`
  (orderType MARKET/LIMIT, timeInForce DAY/GTC, tradingSession RTH/EXTENDED/24H, walletType CARD=Funding (default) or MAIN=Spot,
  price 2 decimals, 200 req/min UID), cancel, cancel-all, open-orders, history, detail, trade history; tokenized mint/redeem;
  disclaimer `POST /sapi/v1/equity/account/disclaimer`; listenKey and `wss://nbstream.binance.com/equity` streams (price, quote,
  kline, calendar, tradingStatus incl. halts/LULD, tradability, orderReport).
  DOC https://developers.binance.com/en/docs/products/stocks/introduction ; DOC https://developers.binance.com/en/docs/products/stocks/general-info ;
  DOC https://developers.binance.com/en/docs/products/stocks/common-definition ; DOC https://developers.binance.com/en/docs/products/stocks/change-log
- Settlement: in the Funding wallet (SELL always settles to CARD). Orders before the disclaimer is accepted are rejected (486410).
- Permission: "Enable Trading" (quick-start); which apiRestrictions flag that is: UNVERIFIED.
  DOC https://developers.binance.com/en/docs/products/stocks/quick-start
- Already in plans: no. The disclaimer endpoint is a terms acceptance: HUMAN only (same rule as the TradFi agreements).

### P18. Spot Block Matching
- Off-book block trades between whitelisted master accounts: `POST /sapi/v1/block-match/order/place|take|cancel|extend`, queries.
  Whitelist via Sales/VIP. Trading product: yes, but not accessible to him. Not in plans; not proposed.
  DOC https://developers.binance.com/en/docs/products/spot-block-matching/Introduction

### P19. Prediction Trading (Binance Web3 wallet)
- Binary/multi-outcome event markets traded from Binance Web3 wallet addresses: `/sapi/v1/w3w/wallet/prediction/*` (market list,
  order book, get-quote, place-order-bundle MARKET/LIMIT, batch-cancel, positions, PnL, redeem, inbound/outbound transfers, MM
  deposit/withdraw, OTC blocktrades); events on `wss://api.binance.com/sapi/wss`; security type PREDICTION_TRADE.
  DOC https://developers.binance.com/en/docs/llms.txt (Prediction Trading REST API and Streams) ;
  DOC https://developers.binance.com/en/docs/products/w3w-prediction/change-log ;
  DOC https://developers.binance.com/en/docs/products/w3w-prediction/websocket-streams/integration-guide
- Kind: other (event contract). It runs through Web3 wallet addresses and has outbound transfer and withdraw endpoints. Under the
  standing rules (no DeFi/MEV; withdrawals HUMAN) it is recommended OUT of the build unless the user decides otherwise; flagged for
  the lead as a decision, not built by default.

### P20. Alpha Trading
- Only public market-data endpoints exist (`/bapi/defi/v1/public/alpha-trade/*` exchange info, klines, ticker, depth, agg-trades,
  token list, WS streams). "All endpoints use HTTP GET ... No authentication is required." No order endpoint: not tradable by API.
  DOC https://developers.binance.com/en/docs/products/alpha/general-info

### Interfaces (not products)
- FIX (spot only; Ed25519 keys; permission FIX_API = `enableFixApiTrade`, read-only FIX = `enableFixReadOnly`), SBE binary market data
  (spot), WebSocket APIs (spot ws-api, ws-fapi, ws-dapi). DOC https://developers.binance.com/en/docs/products/spot/fix-api ;
  DOC https://developers.binance.com/en/docs/products/spot/faqs/api_key_types (HMAC keys "deprecated"; Ed25519 recommended).

---------------------------------------------------------------------------------------------------------------------------
## 4. Non-trading products (trading_product = false; one line each)

| Product | One line | Source |
|---|---|---|
| Copy Trading | Lead-trader status and symbol whitelist only (2 GET endpoints); following others is not exposed. | DOC llms.txt (Copy Trading REST API); DOC https://developers.binance.com/en/docs/products/copy-trading/Introduction |
| Trading bots (spot/futures grid, arbitrage bots) | App strategy products; no public API in the reference (CM grid/arbitrage named only in the CM migration notice). | DOC CM-UM Integration Notice (section B) |
| Simple Earn (flexible/locked, BFUSD, RWUSD) | Yield subscriptions/redemptions (`/sapi/v1/simple-earn/*`, `/bfusd/*`, `/rwusd/*`). | DOC llms.txt (Simple Earn REST API) |
| Advanced Earn: Dual Investment, Discount Buy | Structured yield products (option-like payoff) by subscription; not order-book trading. | DOC llms.txt (Dual Investment, Discount Buy) |
| Staking (ETH/WBETH, SOL, on-chain yields) | Stake/redeem/wrap endpoints. | DOC llms.txt (Staking REST API) |
| Mining | Pool mining and hashrate resale. | DOC llms.txt (Mining REST API) |
| Crypto Loan (flexible) | Collateralised borrowing outside margin (`/sapi/v2/loan/flexible/*`). | DOC llms.txt (Crypto Loan REST API) |
| VIP Loan, Institutional Loan | Institutional over-collateralised loans and risk units. | DOC llms.txt |
| C2C (P2P) | Order history read only. | DOC llms.txt (C2C REST API) |
| Fiat, Gift Card, Binance Pay, Pay Onchain | Payments and fiat rails. | DOC llms.txt |
| Sub-account, Binance Link, Fund Account, VIP Service, Rebate, Link Plus | Account administration, brokers, funds. | DOC llms.txt |
| Launchpool / Launchpad / airdrops, BAB token, NFT | No trading API in the reference. | DOC https://developers.binance.com/en/docs/llms.txt (absent) |
| Web3 wallet, DApps, Agentic wallet, Mini programs, OAuth | Web3/DeFi and developer platforms (out of scope: no DeFi/MEV). | DOC llms.txt |
| Leveraged tokens (BLVT) | No endpoint in the current reference; current status UNVERIFIED. | DOC llms.txt (absent) |

---------------------------------------------------------------------------------------------------------------------------
## 5. API key permission flags

`GET /sapi/v1/account/apiRestrictions` (weight IP 1) returns: ipRestrict, createTime, enableReading, enableSpotAndMarginTrading,
enableMargin, enableFutures, enableVanillaOptions, enablePortfolioMarginTrading, enableFixApiTrade, enableFixReadOnly,
permitsUniversalTransfer, enableInternalTransfer, enableWithdrawals (official connector model of the documented response).
DOC https://developers.binance.com/en/docs/catalog/core-trading-wallet/api/rest-api/account#get-api-key-permission

| Product | Flag(s) needed to trade | Source |
|---|---|---|
| Spot (P1), Convert (P14, UNVERIFIED), Stocks (P17, UNVERIFIED), spot algo (P16, UNVERIFIED) | enableSpotAndMarginTrading | DOC spot rest-api security; stocks quick-start |
| Margin cross/isolated (P2/P3) | enableSpotAndMarginTrading + enableMargin ("Margin Loan, Repay & Transfer") | DOC margin best-practice |
| USDⓈ-M, COIN-M, quarterlies, TradFi, pre-IPO, futures convert, futures algo (UNVERIFIED) | enableFutures | DOC API-key FAQ |
| Options (P9-P11) | enableVanillaOptions | DOC llms.txt; REPO parse_account.py:360 |
| Portfolio Margin (P12/P13) | enablePortfolioMarginTrading (and futures permission behaves differently under PM) | DOC API-key FAQ |
| FIX (spot) | enableFixApiTrade / enableFixReadOnly | DOC spot fix-api |
| Funding a product wallet by API | permitsUniversalTransfer | DOC catalog user-universal-transfer ("You need to enable Permits Universal Transfer") |
| Withdrawals | enableWithdrawals (needs an IPv4 allow-list) | DOC API-key FAQ |

Set needed to trade EVERY product WITHOUT any withdrawal: enableReading + enableSpotAndMarginTrading + enableMargin + enableFutures +
enableVanillaOptions; enableWithdrawals OFF; enableInternalTransfer OFF; enablePortfolioMarginTrading OFF (account mode refused);
enableFixApiTrade not needed (the user keeps it ON by his decision, readme row 103: stays WARN); permitsUniversalTransfer OFF if funding
stays a HUMAN act (recommended, section 7). Key-creation rules: a system-generated HMAC key with no IP restriction can only have
Reading; trading permissions need an IPv4 allow-list or a self-generated Ed25519/RSA key (the project uses Ed25519, REPO readme
"Real run 2026-10-10"); futures permission cannot be added to a key created before the futures account was enabled.
DOC https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072
The exact scope of enableInternalTransfer (transfers to other Binance accounts/sub-accounts) and whether enableMargin alone permits
margin-wallet transfers are UNVERIFIED; both stay OFF/FAIL in the preflight anyway.

---------------------------------------------------------------------------------------------------------------------------
## 6. Demo / testnet per product

| Product | Environment | Hosts | Source |
|---|---|---|---|
| Spot | Spot Testnet (own login and keys at testnet.binance.vision) | REST https://testnet.binance.vision/api; WS API wss://ws-api.testnet.binance.vision/ws-api/v3; streams wss://stream.testnet.binance.vision; FIX testnet | DOC https://developers.binance.com/en/docs/products/spot/testnet/general-info |
| Spot | Demo Mode (keys from demo.binance.com, virtual funds) | REST https://demo-api.binance.com/api; WS API wss://demo-ws-api.binance.com/ws-api/v3; streams wss://demo-stream.binance.com | DOC https://developers.binance.com/en/docs/products/spot/demo-mode/general-info |
| USDⓈ-M | Futures Demo Trading | REST https://demo-fapi.binance.com; WS wss://demo-fstream.binance.com | DOC usds-futures general-info |
| COIN-M | Futures Demo Trading | REST https://demo-dapi.binance.com; WS wss://demo-dstream.binance.com | DOC coin-futures general-info |
| Options | "Options Demo Trading" (new environment, 2025-11-12; keys from demo.binance.com) | the options general-info page names REST https://demo-fapi.binance.com and WS wss://demo-fstream.binance.com/{public,market,private}/ — a dedicated options demo REST host is UNVERIFIED (doc looks copied from futures) | DOC options general-info; change-log 2025-11-12 |
| Margin, Portfolio Margin, Convert, Algo, Stocks, Prediction | none documented. Demo Trading FAQ lists only Spot and Futures (USDⓈ-M, COIN-M) | — | DOC https://www.binance.com/en/support/faq/detail/9be58f73e5e14338809e3b705b9687dd (updated 2025-10-15) |

Plan context: MV Q21 default "Demo-trading keys for a rehearsal before real keys: No (the automatic minimum drill replaces it)"
(REPO `.cache/mv-design/PLAN.md:2035`). For products with NO demo (margin, PM) the per-product drill on the real account at minimum size
is the only end-to-end proof.

---------------------------------------------------------------------------------------------------------------------------
## 7. Rate limits

| Surface | Limits | Source |
|---|---|---|
| Spot `/api/*` | REQUEST_WEIGHT 6000/min per IP; ORDERS 100/10 s and 200,000/day per account; RAW_REQUESTS 300,000/5 min (LIVE values; the enum page shows different example numbers) | LIVE api/v3/exchangeInfo; DOC spot enums |
| `/sapi/*` (margin, wallet, convert, algo, stocks, prediction) | each IP-limited endpoint has its own 12,000/min; each UID-limited endpoint its own 180,000/min; margin order 6 UID (1500 with auto-borrow); universal transfer 300 UID; stocks place order 200/min UID | DOC margin general-info; DOC catalog margin order; DOC stocks general-info |
| USDⓈ-M + COIN-M | ONE shared pool since the integration: 2400 weight/min per IP; orders 1200/min and 300/10 s per account; algoOrder costs 1 on both order counters, IP weight 0; historicalTrades weight 200; income asyn 100/month shared UM+CM and web | DOC CM-UM notice A.3; DOC change-log 2026-06-20, 2026-07-29, 2026-10-20; LIVE fapi/dapi exchangeInfo |
| Options | LIVE: 400 weight/min per IP; orders 100/min and 30/10 s (the docs' enum example says 2400/1200 — LIVE wins); WS 10 incoming msgs/s, 200 streams per connection | LIVE eapi/v1/exchangeInfo; DOC options websocket Connect |
| Portfolio Margin | 6000/min per IP; orders 1200/min | DOC PM general-info |
| All | 429 then 418 bans from 2 minutes to 3 days; limits are per IP, not per key; 503 "Unknown error" = execution status UNKNOWN; -1008 overload exempts reduce-only/close-position orders | DOC usds-futures general-info |

---------------------------------------------------------------------------------------------------------------------------
## 8. Moving funds between product wallets

- The only API path is `POST /sapi/v1/asset/transfer` (User Universal Transfer) with a typed direction (MAIN_UMFUTURE, UMFUTURE_MAIN,
  MAIN_CMFUTURE, MAIN_MARGIN, MARGIN_ISOLATEDMARGIN, MAIN_OPTION, UMFUTURE_OPTION, OPTION_MARGIN, MAIN_FUNDING, MAIN_PORTFOLIO_MARGIN ...),
  weight 300 (UID), requiring `permitsUniversalTransfer`. Transfers stay inside the same account (no external destination).
  DOC https://developers.binance.com/en/docs/catalog/core-trading-wallet/api/rest-api/asset#user-universal-transfer
- Stocks BUY can debit the Funding wallet (default) or Spot; SELL settles to Funding (DOC stocks common-definition). Options P/L and
  exercise settle into the Options account (DOC RFQ FAQ). Margin needs collateral moved INTO the cross or the specific isolated account.
- A unified mode (Portfolio Margin) removes transfers between Cross Margin, USDⓈ-M and COIN-M only; options stay separate (except PM Pro
  SPAN), and PM is out of reach and refused (section 3, P12). So unified mode does not solve it for him.
- Existing law: no transfer path anywhere (MV law 6, REPO `.cache/mv-design/PLAN.md:717`; P5 `:439`, `:566`; SAFE BOX SG2). Under that
  law every product the user switches ON needs its wallet funded BY HIM (like ROADMAP human step 7 "Fund the USDⓈ-M futures wallet").
  Options for fv-design: (a) keep transfers HUMAN (recommended; zero new attack surface; the switch-ON screen states "fund wallet X");
  (b) a bounded, audited universal-transfer verb limited to same-account wallet pairs and to amounts under his ceilings — this needs his
  explicit decision because it reopens `permitsUniversalTransfer` (currently WARN at best) and touches the withdrawal-adjacent surface.

---------------------------------------------------------------------------------------------------------------------------
## 9. Main operational risks (Binance-specific)

1. Wallet fragmentation: capital in one product wallet cannot rescue a position in another; a margin call in options or margin is not
   covered by futures equity. The Risk Engine must size per wallet and the portal must show per-wallet funding.
2. Account-wide settings shared across products: one position mode for UM and CM; STP from UM; multi-assets mode affects every USDⓈ-M
   symbol; PM switching invalidates keys. A mode write for one product changes another (CM-UM notice A.1-A.2).
3. Shared and low rate pools: UM+CM share 2400/min and 1200 orders/min; options allow only 100 orders/min and 30/10 s (LIVE).
4. Conditional orders live in a separate algo service: no margin check before trigger, cannot be modified, 200 open across all symbols;
   COIN-M stop migration to algoOrder (-4120). Protective stops must be re-verified after placement (existing P5 rule).
5. Unknown execution status on 503 "Unknown error"; never retry blindly (DOC usds-futures general-info).
6. Margin: hourly interest, borrow inventory failures (-3045), ±15% limit-price bands (-3064), liquidation at margin level 1.05-1.18 with
   2% fee, auto-borrow side effects (MARGIN_BUY / AUTO_BORROW_REPAY leave debt after cancel unless autoRepayAtCancel), short spot via
   margin has unbounded loss. Margin borrow is a lending act: needs its own ceilings (max borrow, max interest) in the SAFE BOX.
7. Options: LIMIT only, wide spreads, auto-exercise at 08:00 UTC (crypto) / 21:00 UTC (TradFi), writing restricted and short margin
   formula UNVERIFIED, the system is being rebuilt (API churn), TradFi options need a signed agreement. Buying only (long premium)
   bounds loss to premium paid; any short option must be capped explicitly (user ceiling) if he ever gets writing access.
8. Terms and agreements are HUMAN-only and must be refused by name in the SAFE BOX: `POST /fapi/v1/stock/contract`,
   `POST /papi/v1/um/stock/contract`, `POST /eapi/v1/stock/contract`, `POST /sapi/v1/equity/account/disclaimer`, margin quiz, options
   account opening.
9. TradFi perpetuals: market sessions (US/HK/KR/CN equity, FX), closed-session marks, dividend "Special" funding (new, not in P4/P5).
10. Stocks: broker-routed with NEW/ACCEPTED lifecycle, DAY expiry, halts/LULD/SSR events, 2-decimal prices, settlement to Funding wallet.
11. Delisting/settling: 134 USDⓈ-M symbols are SETTLING (LIVE); margin and spot delist schedules exist (`/sapi/v1/margin/delist-schedule`,
    `/sapi/v1/spot/delist-schedule`) and must feed the scanner.
12. Non-ASCII (Chinese) futures symbols must be URL-encoded (DOC change-log 2025-10-09); already an MV addendum.
13. Web3 products (Prediction, Alpha) touch on-chain wallets and transfers: out of scope under the no-DeFi/MEV rule unless he decides.
14. Convert API is explicitly "not suitable for ... price arbitrage, high frequency trading"; Binance may cut API access at its discretion.
15. History limits: userTrades 3 months, forceOrders 90 days, historicalTrades 1 month (DOC change-log 2026-03-19, 2026-04-06, 2026-08-26):
    the local store, not the exchange, must be the record.

---------------------------------------------------------------------------------------------------------------------------
## 10. What the existing plans cover, and the gaps

| Plan | Binance coverage | Gaps vs the 2026-10-23 scope |
|---|---|---|
| `.cache/mv-design/PLAN.md` | Segments USD_M and COIN_M, MarginModel BINANCE_USDM/BINANCE_COINM (`:256-274`); require_binance_segment guards (MV0); judge_binance wraps ExchangeKeyModel (MV2, `:963-964`); keyless spot exchangeInfo listing reader (MV13, `:540`, `:1334`); two-leg SL-C2 perp-vs-quarterly (MV15/MV23); Q1 "Binance TradFi stays as decided" (`:2015`) | No spot/margin/options/PM/convert/stocks; law 5 "no spot orders" and law 6 "no transfers" (`:716-717`) need amending (law 5 superseded) |
| `.cache/kr-design/PLAN.md` | Kraken only; no Binance product design | — |
| `.cache/p4-design/PLAN.md` | Families crypto_perpetual, quarterly_delivery, tradifi_perpetual, coin_m_perpetual, coin_m_delivery with caps (`:1298`); TradFi D-17; PREMARKET stress floor (`:1345`); USDC/USD1/U pools 1:1 (`:860`); multiAssets false and one-way required (`:145`) | No spot inventory risk, margin debt/interest/liquidation, option greeks/premium/exercise; dividend Special funding |
| `.cache/p5-design/PLAN.md` | USD-M and COIN-M order paths; COIN-M stops via /dapi/v1/algoOrder (`:160-161`); shared UM/CM pools (`:286-287`); TradFi agreement HUMAN (`:1956`); quarterly settle at delivery (U8) | "No ... Spot, Margin or Options code" (`:438`) and /sapi refusal need per-product exceptions |
| `.cache/si-design/PLAN.md` (SAFE BOX) | Binance signed reads only /fapi and /dapi, one /sapi row (apiRestrictions); refuses every spot path and /sapi write (`:728`, `:773-774`) | Needs per-product allow-list rows (api/v3, /sapi/v1/margin, /eapi, optionally /sapi/v1/convert, /sapi/v1/equity), per-product ceilings (borrow, option premium/short), and refusals by name for the agreement/disclaimer endpoints |
| `.cache/ROADMAP.md` | Human steps: TradFi agreement, fund USD-M wallet, key with Reading + Futures (`:503-507`) | Step 3 "Vanilla Options and FIX OFF" conflicts with readme row 103 and the new scope; new human steps per product (open margin/options accounts, fund wallets, accept terms) |
| src (REPO) | Binance futures market/account READ adapters, apiRestrictions parse of all flags (parse_account.py:353-362), preflight flag stances | No order code for any product yet (P5 not coded); no eapi/papi/api-v3 code |

---------------------------------------------------------------------------------------------------------------------------
## 11. UNVERIFIED items (and what would settle each)

| # | Item | Why unverified / how to settle |
|---|---|---|
| U-BN-1 | Options settlement-price method and exercise fee | Contract-spec page is client-rendered; read the Clearing Procedures / contract specs in a browser (DOC https://www.binance.com/en/about-legal/contractspecs-options) |
| U-BN-2 | Current options writing eligibility (2023 announcement: VIP 1 or 100k USDT) and short-margin formula | Re-read announcements; LIVE `nakedSell` shows BTC/ETH only |
| U-BN-3 | Dedicated Options Demo REST host | Options general-info lists demo-fapi (looks copied); check the "Options Demo Trading" tab |
| U-BN-4 | Which apiRestrictions flag covers Convert, Stocks, spot/futures Algo and Prediction (PREDICTION_TRADE) | First signed read with the permission off returns the error naming it |
| U-BN-5 | Whether enableMargin alone permits margin transfers; exact scope of enableInternalTransfer | Binance API-management page; both stay OFF/FAIL anyway |
| U-BN-6 | Cross Margin Pro liquidation thresholds and fee | Not on the margin liquidation FAQ (updated 2026-07-21) |
| U-BN-7 | Pre-IPO/PREMARKET perpetual rules (index, agreement, listing) | Official product page not read in this run |
| U-BN-8 | API access to spot Pre-Market pairs | No API mention found |
| U-BN-9 | Leveraged tokens (BLVT) status | Absent from the API reference |
| U-BN-10 | Effective date of the COIN-M `/dapi/v1/order` stop-type rejection | "announced separately" (CM-UM notice C.6) |
| U-BN-11 | Whether quarterly delivery cancels open orders | P5 D15 already tracks it |
| U-BN-12 | Spot ORDERS limits are account-specific (LIVE 100/10 s, 200,000/day) | `GET /api/v3/rateLimit/order` on his key |

---------------------------------------------------------------------------------------------------------------------------
## 12. Sources (all official)

- Binance developer docs index: https://developers.binance.com/en/docs/llms.txt ; full text: https://developers.binance.com/en/docs/llms-full.txt
- Product guides (each cited above): .../products/spot/{rest-api,enums,user-data-stream,fix-api,faqs/api_key_types,testnet/general-info,demo-mode/general-info};
  .../products/margin-trading/{general-info,common-definition,best-practice,listen-token-data-stream};
  .../products/derivatives-trading-usds-futures/{general-info,common-definition,change-log,quick-start,websocket-market-streams/Important-WebSocket-Change-Notice};
  .../products/derivatives-trading-coin-futures/{general-info,Important-CM-UM-Integration-Notice};
  .../products/derivatives-trading-options/{general-info,common-definition,user-data-streams,websocket-market-streams/Connect};
  .../products/derivatives-trading-portfolio-margin/{general-info,common-definition};
  .../products/{convert/Introduction,algo/Introduction,stocks/introduction,stocks/general-info,stocks/common-definition,stocks/change-log,stocks/quick-start,
  spot-block-matching/Introduction,alpha/general-info,copy-trading/Introduction,w3w-prediction/change-log,w3w-prediction/websocket-streams/integration-guide}
  (prefix https://developers.binance.com/en/docs)
- Endpoint pages (catalog anchors, as printed by Binance's official connector): .../catalog/core-trading-spot-trading/api/rest-api/trade#new-order;
  .../catalog/core-trading-margin-trading/api/rest-api/trade#margin-account-new-order; .../borrow-repay#margin-account-borrow-repay;
  .../catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade#new-order, #new-algo-order, #futures-tradfi-perps-contract; .../convert#send-quote-request;
  .../catalog/core-trading-derivatives-trading-coin-m-futures/api/rest-api/trade#new-order;
  .../catalog/core-trading-derivatives-trading-options/api/rest-api/trade#new-order, #tradfi-options-contract, account#option-margin-account-information;
  .../catalog/advanced-trading-derivatives-trading-portfolio-margin/api/rest-api/trade#new-um-order;
  .../catalog/core-trading-wallet/api/rest-api/account#get-api-key-permission; .../asset#user-universal-transfer (prefix https://developers.binance.com/en/docs)
- Official connector (OpenAPI-generated, Binance GitHub org): https://github.com/binance/binance-connector-python
- Help center / announcements: https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072 ;
  https://www.binance.com/en/support/faq/binance-portfolio-margin-trading-rules-174861644e7049aaa64845f1db2e4376 ;
  https://www.binance.com/en/support/faq/how-to-activate-the-portfolio-margin-mode-on-binance-7ee6b3f65d5a421491c0a5588223fd14 ;
  https://www.binance.com/en/support/faq/portfolio-margin-pro-and-portfolio-margin-similarities-and-differences-ee2d73ec5efc4cd6b75c28a9f5a31026 ;
  https://www.binance.com/en/support/faq/how-are-liquidations-triggered-on-binance-margin-c08f0ef718214f40b651a2018ce1f71b ;
  https://www.binance.com/en/support/faq/introduction-to-binance-options-374321c9317c473480243365298b8706 ;
  https://www.binance.com/en/support/faq/frequently-asked-questions-on-binance-options-rfq-6d3a80c6574f482eb45457eac64bbff6 ;
  https://www.binance.com/en/support/announcement/binance-options-expands-options-writing-access-eligibility-23b9d38c76804aa7bf3786e0188c5c44 ;
  https://www.binance.com/en/support/faq/detail/9be58f73e5e14338809e3b705b9687dd ;
  https://www.binance.com/en/support/announcement/binance-launches-pre-market-exclusive-offering-for-users-to-acquire-tokens-before-official-spot-listing-e6db38d921e4416384546dcf94cbf06a
- LIVE keyless reads 2026-10-23 02:14 UTC: https://api.binance.com/api/v3/exchangeInfo ; https://fapi.binance.com/fapi/v1/exchangeInfo ;
  https://dapi.binance.com/dapi/v1/exchangeInfo ; https://eapi.binance.com/eapi/v1/exchangeInfo
