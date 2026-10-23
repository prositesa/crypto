# KRAKEN: every trading product an automated bot can reach, and what the plans already cover

Researcher run, 2026-10-23 (about 02:00-02:30 UTC, 05:00-05:30 Riyadh). Input to `.cache/fv-design/PLAN.md`
(user decision 2026-10-23, readme-answers "Every product on Binance, Bybit, OKX and Kraken" and its
clarification; RULES-PRECEDENCE "User amendment of the product scope (2026-10-23)").

Rules of this run:
- Official sources only: docs.kraken.com, support.kraken.com, www.kraken.com, blog.kraken.com, and keyless
  public GETs of Kraken's own API (futures.kraken.com, api.kraken.com). Every fact carries its URL.
- No login, no account, no key, no signed request, no download to disk. Regional availability was NOT
  researched (user: «مسموح بالسعوديه»).
- No tracked file was edited. This file is the only write.

Evidence tags: DOC (official page, URL given), LIVE (keyless public GET today, with its serverTime),
REPO (path:line in this repository or `.cache`), UNVERIFIED (not confirmed on an official page; the step that
settles it is named in section 10).

---------------------------------------------------------------------------------------------------
## 0. ملخص قصير للمستخدم (عربي)

- Kraken فيها نظامان منفصلان تماماً: نظام "السبوت" (سبوت، هامش السبوت، xStocks) على api.kraken.com،
  ونظام "المشتقات" (العقود الدائمة، العقود ذات التاريخ، الأوبشن) على futures.kraken.com. لكل نظام مفتاح API
  مستقل وطريقة توقيع مستقلة وحدود طلبات مستقلة.
- الموجود في خطة Kraken الحالية: العقود الدائمة الخطية متعددة الضمانات للعملات الرقمية فقط (PF_). هذه هي
  "الفيوتشر" التي تبقى شغّالة افتراضياً.
- الجديد الذي لم تصممه الخطة: السبوت، وهامش السبوت، وxStocks، والعقود ذات التاريخ FF_ (أسبوعي وشهري وربع
  سنوي ونصف سنوي على BTC وETH وSOL)، والأوبشن (BTC وETH، أوروبية، تسوية نقدية بالدولار، ومتاحة اليوم عبر
  طلب عرض سعر RFQ فقط، ودفتر الأوامر فارغ).
- العقود العكسية (PI_ وFI_) تُشطب وتُسوّى في 30 أكتوبر 2026، فلا تُبنى.
- لا توجد بيئة تجريبية للمشتقات (أُغلقت)، وبيئة السبوت التجريبية لا تُعطى إلا عبر مدير حساب.
- صلاحيات المفاتيح لا تفصل بين المنتجات: مفتاح المشتقات "Full Access" يفتح الدائمة وذات التاريخ والأوبشن
  معاً، ومفتاح السبوت يفتح السبوت والهامش معاً. لذلك مفاتيح التشغيل/الإيقاف لكل منتج في البوابة يجب أن
  يفرضها "الصندوق الآمن"، لا المفتاح.

---------------------------------------------------------------------------------------------------
## 1. Kraken's API landscape in one table

| Interface | Host | Products | Auth | Source |
|---|---|---|---|---|
| Spot REST | https://api.kraken.com (/0/public/*, /0/private/*) | spot, spot margin, xStocks, funding, Earn, subaccounts | API-Key + API-Sign (HMAC-SHA512), nonce | DOC https://docs.kraken.com/llms.txt ; https://docs.kraken.com/exchange/guides/general/api-comparison |
| Spot WebSocket v2 | wss://ws.kraken.com/v2 (public), wss://ws-auth.kraken.com/v2 (private), wss://ws-l3.kraken.com/v2 (L3) | spot market data, order entry, executions, balances | token from REST GetWebSocketsToken | DOC https://docs.kraken.com/exchange/guides/websockets/introduction ; changelog 2025-12-02 https://docs.kraken.com/exchange/changelog/ |
| Spot WebSocket v1 | wss://ws.kraken.com | legacy | token | DOC https://docs.kraken.com/llms.txt |
| Derivatives REST | https://futures.kraken.com/derivatives/api/v3 (+ /api/history/v3, /api/charts/v1, /api/auth/v1) | perpetuals, fixed maturity, options (RFQ), transfers, subaccounts | APIKey + Authent (+ optional Nonce) | DOC https://docs.kraken.com/exchange/guides/futures/introduction ; https://docs.kraken.com/exchange/guides/futures/rest |
| Derivatives WebSocket | wss://futures.kraken.com/ws/v1 | market data and account streams; NO order entry | challenge signed with the futures key | DOC https://docs.kraken.com/exchange/guides/general/api-comparison |
| Unified FIX 4.4 | fix.kraken.com (UAT fix.uat.kraken.com) | spot and derivatives order entry, L2/L3, cancel-on-disconnect | "Spot FIX API Key", via Account Manager, IP whitelisted | DOC https://docs.kraken.com/exchange/guides/fix/introduction |
| Kraken US Perps | FIX 4.4 order entry + SBE market data; no REST | US equity and crypto perps (separate product) | FIX API key, HMAC-SHA512 logon | DOC https://docs.kraken.com/exchange/guides/us-perps/overview ; https://docs.kraken.com/exchange/guides/us-perps/api |
| Institutional (OTC REST, Prime FIX/WS, Custody) | via Account Manager | OTC block trades (spot, options) | onboarding | DOC https://docs.kraken.com/llms.txt ; https://docs.kraken.com/api-reference/trades/get-otc-options-trade-history |
| Embed / Ramp / Pay / OAuth | B2B partners only | white-label | partner approval | DOC https://docs.kraken.com/llms.txt |

Spot and futures keys are separate and not interchangeable: "There are separate APIs for derivative and spot
trading" (DOC https://support.kraken.com/articles/360022839451-how-to-create-an-api-key-for-kraken-derivatives,
updated 2026-10-07).

---------------------------------------------------------------------------------------------------
## 2. LIVE census of derivatives listings today

Keyless GETs, 2026-10-23 about 02:08-02:20 UTC (serverTime quoted):

| Group | Count | Evidence |
|---|---|---|
| PF_ multi-collateral linear perpetuals (type flexible_futures) | about 209 (156 + 53 in the two pages of /tickers) | LIVE https://futures.kraken.com/derivatives/api/v3/tickers serverTime 2026-10-23T02:13:34.622Z |
| FF_ multi-collateral linear fixed maturity (type flexible_futures, NOT futures_vanilla) | 10: FF_XBTUSD_261023 (week), _261030 (month), _261225 (quarter), _270326 (semiannual); FF_ETHUSD the same four; FF_SOLUSD_261030, _261225 | LIVE /tickers (tags week, month, quarter, semiannual) |
| PI_ inverse perpetuals | 4: PI_XBTUSD, PI_ETHUSD, PI_LTCUSD, PI_XRPUSD | LIVE https://futures.kraken.com/derivatives/api/v3/instruments?contractType=futures_inverse serverTime 2026-10-23T02:08:21.623Z |
| FI_ inverse fixed maturity | 8: XBT/ETH/LTC/XRP for 261030 and 261225 (lastTradingTime 16:00Z); volumeQuote 0 on all visible rows | same |
| futures_vanilla | 0 | LIVE ...instruments?contractType=futures_vanilla serverTime 2026-10-23T02:08:20.68Z |
| OF_ options (type options) | about 152: BTC and ETH; expiries 2026-10-23 (48+), 2026-10-30 (44), 2026-12-25 (32), 2027-03-26 (24); each option's underlyingFuture is the FF_ of the same expiry | LIVE https://futures.kraken.com/derivatives/api/v3/instruments?contractType=options serverTime 2026-10-23T02:08:06.941Z |

Option instrument fields seen live: symbol, type, underlyingFuture, lastTradingTime (08:00:00Z), tickSize (1 BTC,
0.1 ETH), contractSize 1, maxPositionSize (25 BTC, 500 ETH), contractValueTradePrecision (2 BTC, 1 ETH),
platformsPermitted [europa_crypto, mtf, payward_digital_solutions], optionType, strikePrice, mtf true, tradfi false.
An option ticker carries markPrice, markIv, extrinsicValue, greeks {iv, delta, gamma, vega, theta, rho},
openInterest, and NO bid, ask or last; its order book is empty (0 bids, 0 asks):
LIVE https://futures.kraken.com/derivatives/api/v3/tickers/OF_XBTUSD_261225_100000_C (serverTime
2026-10-23T02:20:13.543Z, OI 0.56, vol24h 0) and .../orderbook?symbol=OF_XBTUSD_261225_100000_C.
Options do NOT appear in the default instruments list or in /tickers (only with contractType=options or by symbol).
This is why the 2026-10-16 census in the Kraken plan (229 instruments: 207 PF_, 10 FF_, 4 PI_, 8 FI_;
REPO .cache/kr-design/harden/exchange-facts/instruments.json, recomputed today) never saw options.

Public RFQ board: GET https://futures.kraken.com/derivatives/api/v3/rfqs answered result success with 0 open RFQs
(LIVE serverTime 2026-10-23T02:13:32.6Z).

---------------------------------------------------------------------------------------------------
## 3. PRODUCT CATALOG (trading products)

Status column "plans": what .cache/kr-design/PLAN.md (Kraken) and .cache/mv-design/PLAN.md (MV, Binance/Bybit/OKX)
already design. MV has no Kraken text at all (grep "kraken" in .cache/mv-design/PLAN.md: no hit); its law 5
"No spot orders, ever" (REPO .cache/mv-design/PLAN.md:716) is superseded by the 2026-10-23 decision. The Kraken
plan's laws 4 and 7 (REPO .cache/kr-design/PLAN.md:817, :826) forbid api.kraken.com, spot orders, transfers,
withdrawals, sub-account writes, cancel-all, cancel-all-after and batchorder; its write allow-list KR-W1 admits
only `^PF_[A-Z0-9]{1,30}USD$` ("no PI_, FI_ or FF_", REPO :2539) and its deny list refuses rfqs/*,
rfq-assignment/*, options-mm-*, portfolio-margining/*, assignmentprogram/*, unwindqueue, transfer, withdrawal and
subaccount/* (REPO :2552). The SAFE BOX egress file already refuses api.kraken.com
(REPO src/trader_safebox/data/egress.toml:35-42).

### P1. Multi-collateral linear perpetuals, crypto (PF_*USD, crypto categories) - DEFAULT ON (futures)
- Kind: perpetual-linear. Trading product: yes.
- What: USD-margined/settled perpetuals in the Multi-M ("flex") wallet; 13 crypto categories give 163 crypto PF_
  (2026-10-16 count, REPO .cache/kr-design/PLAN.md:115, KC4 :149-153).
- API: instruments GET /derivatives/api/v3/instruments, /instruments/status, /tickers, /orderbook, /history;
  charts /api/charts/v1; orders POST /sendorder, /editorder, /cancelorder, /batchorder, /cancelallorders,
  /cancelallordersafter, POST /orders/status; account GET /accounts, /openpositions, /openorders, /fills,
  GET/PUT /leveragepreferences, GET/PUT /pnlpreferences, GET /trading/instruments; history /api/history/v3/*;
  WS ticker, ticker_lite, book, trade, heartbeat; private open_orders, open_orders_verbose, fills, open_position(s),
  balances, account_log, notifications_auth. DOC https://docs.kraken.com/api-reference/order-management/send-order ;
  https://docs.kraken.com/api-reference/instrument-details/get-instruments ;
  https://docs.kraken.com/api-reference/instrument-details/get-trading-instruments ;
  https://docs.kraken.com/exchange/api-reference/futures-websocket/ticker .
- Margin and settlement: USD margin/settlement, collateral BTC, ETH, ADA, DOT, LTC, SOL, XRP, USDT, USDC, EUR, GBP
  with haircuts; funding hourly, cap [-0.5 %, +0.5 %] per hour, n = 8; IM as low as 1 %, MM half of IM; up to 100x
  (class A: PF_XBTUSD, PF_ETHUSD, PF_SOLUSD) down to class F 5x; mark premium capped 1 %
  (DOC https://support.kraken.com/articles/4844359082772-linear-multi-collateral-derivatives-contract-specifications ,
  updated 2026-10-22). Per-symbol margin mode: PUT leveragepreferences with maxLeverage = isolated, without = cross
  (DOC https://docs.kraken.com/api-reference/multi-collateral/set-leverage-settings). Partial liquidation since
  2026-03-26; "All collateral in the Multi-M wallet is at risk in an account-wide liquidation"
  (DOC https://support.kraken.com/hc/en-us/articles/4402283092244-Liquidation-FAQ). ADL: unwind queue
  (DOC https://docs.kraken.com/api-reference/account-information/get-position-percentile-of-unwind-queue).
- Order types: lmt, post, ioc, mkt (IOC with 1 % protection), stp, take_profit, trailing_stop, fok; triggerSignal
  mark/index/last; reduceOnly; limitPriceOffset*; processBefore; cliOrdId up to 100 chars (DOC send-order).
- Plans: FULLY DESIGNED in the Kraken plan (KR0-KR25: adapter, FakeKraken, SAFE BOX rows [J], USD/USDT money
  math 4.4, funding 4.5, orders 4.6, keys 4.7, recorder, drill). Only isolated mode is used (cross refused).
- New facts since that plan: maker-protection concurrent-hold cap raised from 250 to 500 (changelog 2026-10-19);
  Phase 3 adds 51 markets on 2026-10-29 08:00 UTC; the ten most liquid linear perpetuals are excluded at every
  phase; from 2026-10-29 leverage and margin-mode changes are allowed while requests are held (checked against held
  orders) and only the repricing part of a held edit waits; new error editAlreadyHeld
  (DOC https://docs.kraken.com/exchange/guides/futures/maker-protection ; https://docs.kraken.com/exchange/changelog/).
  This relaxes the Kraken plan's 4.6 rule "no leverage write while any own request is held" (REPO :502) from that
  date; the plan's own cap of 200 held requests stays inside 500.

### P2. Multi-collateral linear perpetuals, non-crypto (xStocks/equities, indices, commodities, FX, pre-IPO, stablecoin, RWA)
- Kind: perpetual-linear. Trading product: yes.
- What: same PF_ engine and wallet; e.g. AAPLx, NVDAx, SPYx perps, "24/7 Pyth Index" products (US Tech 100, Gold,
  Natural Gas), FX perps PF_EURUSD, PF_GBPUSD, PF_JPYUSD; pre-IPO perps have minRelativeFundingRate (may be fixed)
  (DOC https://support.kraken.com/articles/4844359082772-linear-multi-collateral-derivatives-contract-specifications ;
  https://docs.kraken.com/api-reference/instrument-details/get-instruments ; https://www.kraken.com/pro/perps).
  xStocks perps up to 20x (DOC https://blog.kraken.com/product/xstocks/tokenized-equity-perpetual-futures).
- API, margin, order types: as P1. tradfi=true marks only some non-crypto markets (FX), so category is the filter
  (REPO .cache/kr-design/PLAN.md:115).
- Plans: watched and recorded, never traded (Q-KR1, REPO :2886; KC4 :149-153; family UNKNOWN fail-closed). Same
  as the MV default Q1 "crypto only" on Bybit and OKX (readme :158). Recommended: its own portal switch, OFF.

### P3. Multi-collateral linear fixed-maturity futures (FF_)
- Kind: dated-future (linear, USD). Trading product: yes.
- What: FF_XBTUSD and FF_ETHUSD weekly, monthly, quarterly, semiannual; FF_SOLUSD monthly and quarterly. Last
  trading 08:00 UTC (week: every Friday; month: last Friday; quarter/semiannual: last Friday of Mar/Jun/Sep/Dec);
  settlement to the average of Real Time Index observations 07:30-08:00 UTC in 1-minute partitions (indices
  BTCOPTRR, ETHOPTRR, SOLOPTRR), within 15 minutes of last trading; up to 50x, IM as low as 1 %; min order 0.0001
  BTC / 0.001 ETH / 0.01 SOL; max position 600 BTC / 8,000 ETH / 80,000 SOL; a contract that reaches another's
  days-to-maturity rolls into it
  (DOC https://support.kraken.com/articles/4844359082772-linear-multi-collateral-derivatives-contract-specifications).
  They are the underlyingFuture of the options (LIVE section 2). Liquidity is thin: volumeQuote per 24 h from 0 to
  about 0.78 M USD per contract today (LIVE /tickers).
- API: identical to P1 (same sendorder, same flex wallet); instruments carry lastTradingTime and isExpired;
  expired listings via ?expired=true (DOC get-instruments). The contractType filter futures_vanilla does NOT
  return them (LIVE: 0); they are type flexible_futures.
- Margin and settlement: flex wallet, USD; no funding; cash settlement at expiry; isolated/cross per symbol as P1.
- Order types: as P1.
- Plans: NOT designed. Q-KR1 says "the dated FF_ contracts are never used" (REPO :2886); KR-W1 refuses FF_
  (REPO :2539). Needs: expiry calendar, settlement and roll handling, no-entry window before expiry, FakeKraken
  settlement events, a separate portal switch (OFF; it is a futures product, so the user may want it with P1).

### P4. Inverse perpetuals (PI_) - BEING DELISTED
- Kind: perpetual-inverse. Trading product: yes, until delisting.
- What: PI_XBTUSD, PI_ETHUSD, PI_LTCUSD, PI_XRPUSD; coin-margined per-asset Coin-M wallets; hourly funding capped
  ±0.25 %/h; up to 50x BTC/ETH. Notice: "Inverse futures are being delisted on October 30"; all BTC, ETH, LTC and
  XRP inverse contracts settle at 16:00 UTC against CME CF reference rates; leftover collateral moves to spot
  automatically after November 15, 08:00 UTC; "Linear contracts unaffected"
  (DOC https://support.kraken.com/hc/en-us/articles/360022835911 , updated 2026-09-29).
- API: same REST/WS; collateral accounts such as fi_xbtusd (DOC https://docs.kraken.com/api-reference/transfers/initiate-wallet-transfer).
- Plans: never mapped (K6, REPO :117). Recommendation: do NOT build; record "delisted 2026-10-30" only.

### P5. Inverse fixed-maturity futures (FI_) - BEING DELISTED
- Kind: dated-future (inverse). Trading product: yes, until 2026-10-30.
- What: FI_XBTUSD, FI_ETHUSD (monthly, quarterly, semiannual), FI_LTCUSD, FI_XRPUSD (monthly, quarterly); last
  trading 16:00 London on the last Friday; CME CF reference rates (DOC
  https://support.kraken.com/hc/en-us/articles/360022835911). Live volume 0 on every FI_ row today (LIVE /tickers).
- Plans: never mapped. Recommendation: do NOT build.

### P6. Options (OF_*), BTC and ETH, via RFQ
- Kind: option. Trading product: yes (eligibility gated, see below).
- What: European, cash-settled in USD, linear; XBT/USD and ETH/USD; weekly, monthly, quarterly, semi-annual
  expiries; symbol OF_{PAIR}_{YYMMDD}_{STRIKE}_{C,P}; settlement reference BTCOPTRR / ETHOPTRR, 30-minute window
  before 08:00 UTC; tick 1 USD (BTC) / 0.1 USD (ETH); min order 0.01 / 0.1 contracts; max position 25 BTC / 100 ETH
  (spec) while the live instruments say maxPositionSize 25 / 500; mark price from a SABR volatility model;
  collateral = the multi-collateral set (30+ currencies with haircuts); fee "based on notional but capped at 12.5 %
  of the premium paid" (DOC https://support.kraken.com/articles/options-contract-specifications , updated
  2026-07-27). Launched 2026-07-16 for "eligible professional and institutional clients", RFQ-only at launch, a
  public order book "in future phases", portfolio margin on by default, "Spot, futures, and options sit in a single
  unified wallet" (DOC https://blog.kraken.com/product/options/new-contracts-btc-eth). FAQ: no early exercise,
  close by selling; positions "margined like futures" (no full premium upfront); taker fee applied at settlement,
  capped at 12.5 % of the option's MARK price (conflicts with the spec's "premium paid"); daily expiries planned
  (DOC https://www.kraken.com/pro/options).
- API (derivatives REST; no options-specific WS channel, greeks ride on ticker and open_position):
  - listing: GET /derivatives/api/v3/instruments?contractType=options; private GET /trading/instruments?contractType=options
    (adds `restricted`, account margin levels) (DOC get-instruments ; get-trading-instruments);
  - market data: GET /tickers/{symbol} (mark, markIv, greeks; no bid/ask today), WS ticker `greeks`
    {iv, delta, theta, gamma, vega, rho}, dtm, maturityTime (DOC https://docs.kraken.com/exchange/api-reference/futures-websocket/ticker);
  - RFQ (Phase 1 order path): public GET /rfqs; POST /rfqs/open-rfqs (create; json {legs: up to 100 {tradeable,
    size}, expiry}; reasons include noOptionLegs, tooManyNonOptionLegs, mixedCurrencyPairs, insufficientMargin,
    tooManyOpenRfqs); POST /rfqs/open-rfqs/accept-offer/{rfqUid} (bidAccepted or askAccepted; reasons include
    deltaLimitExceeded, vegaLimitExceeded, priceTooFarFromMarket); plus cancel RFQ, list own RFQs, list offers,
    place/cancel an offer on another's RFQ (maker side). Both need a General API key with FULL access. 404 means
    "RFQ feature is not enabled"; 403 code 95 means not permitted
    (DOC https://docs.kraken.com/api-reference/rfqs/create-a-new-rfq ;
    https://docs.kraken.com/api-reference/rfqs/accept-an-offer-on-an-open-rfq ;
    https://docs.kraken.com/api-reference/rfqs/list-all-open-rfqs ; sibling list in https://docs.kraken.com/sitemap.xml);
  - portfolio margin: GET /portfolio-margining/parameters (options limits maxNetPositionDelta,
    limitsPerBaseCurrency) and POST /portfolio-margining/simulate (margin, PnL, greeks of a hypothetical
    portfolio); both say "currently available exclusively in the Kraken pre-prod environments"
    (DOC https://docs.kraken.com/api-reference/account-information/get-portfolio-margin-parameters ;
    https://docs.kraken.com/api-reference/account-information/calculate-portfolio-margin-pnl-and-greeks);
  - positions: /openpositions and WS open_position (per-position greeks)
    (DOC https://docs.kraken.com/api/docs/futures-api/websocket/open_position/).
- Margin and settlement: portfolio margin on net risk (offsets reduce margin); losses taken from collateral as the
  market moves; automatic cash settlement in USD at expiry; no physical delivery, no early exercise, so no
  assignment beyond the cash payment; the Assignment Program never assigns options
  (DOC https://docs.kraken.com/exchange/guides/futures/assignment-program).
- Order types: RFQ create / accept / cancel only today. Whether sendorder accepts OF_ symbols is UNVERIFIED
  (empty live books; FAQ "Phase 1 ... RFQ-only").
- Plans: NOT designed. The Kraken plan refuses rfqs/*, options-mm-*, portfolio-margining/* by name (REPO :2552)
  and classes an "options trade" account-log row as schema drift (REPO :2569). Needs: option instrument model
  (strike, expiry, call/put, underlyingFuture), greeks and IV inputs, a short-option bound (max loss), RFQ
  primitive (requester only; never quote), expiry/settlement handling, delta/vega limits, portal switch OFF.

### P7. RFQ multi-leg blocks (combos, spreads) and the RFQ maker side
- Kind: spread (multi-leg) / other. Trading product: yes.
- What: an RFQ may carry up to 100 legs of derivatives symbols with sizes; reasons noOptionLegs and
  tooManyNonOptionLegs suggest at least one option leg is required (UNVERIFIED); mixedCurrencyPairs refuses legs on
  different pairs. The same section has "place new offer on an open RFQ" (answer others' RFQs = market making)
  (DOC create-a-new-rfq ; sitemap above). Kraken lists no exchange spread instruments (no spread type in
  contractType, DOC get-instruments).
- Plans: NOT designed (refused by name). Recommended: requester side only, inside the options product; the maker
  side never.

### P8. Spot (crypto pairs) on Kraken's order book
- Kind: spot. Trading product: yes.
- What: Kraken Pro spot, "640+ assets" (DOC https://www.kraken.com/pro/trading-api); pairs carry execution_venue
  `international` or `bitnomial_exchange` (DOC https://docs.kraken.com/api-reference/market-data/get-tradable-asset-pairs).
- API: REST public /0/public/{Time, SystemStatus, Assets, AssetPairs, Ticker, OHLC, Depth, Trades, Spread,
  Level3, GroupedBook}, maintenance schedule; private /0/private/{Balance, BalanceEx, TradeBalance, OpenOrders,
  ClosedOrders, QueryOrders, TradesHistory, QueryTrades, Ledgers, QueryLedgers, TradeVolume, AddOrder,
  AddOrderBatch, AmendOrder, EditOrder, CancelOrder, CancelOrderBatch, CancelAll, CancelAllOrdersAfter,
  GetWebSocketsToken, GetApiKeyInfo, ListWalletAccounts}; WS v2 channels book (CRC32 checksum), ticker, trade,
  ohlc, instrument, level3, executions, balances, status, heartbeat; WS v2 methods add_order, amend_order,
  edit_order, cancel_order, cancel_all, cancel_after, batch_add, batch_cancel
  (DOC https://docs.kraken.com/sitemap.xml list of /api-reference/market-data/*, /trading/*, /account-data/*
  and /exchange/api-reference/spot-websocket-v2/* ; https://docs.kraken.com/api-reference/trading/add-order ;
  https://docs.kraken.com/api-reference/trading/amend-order ; https://docs.kraken.com/exchange/api-reference/spot-websocket-v2/add_order).
- Margin and settlement: cash spot in the Main (Spot) wallet; immediate settlement; per-pair ordermin, costmin,
  tick_size (LIVE AssetPairs: XBTUSD ordermin 0.00006, costmin 0.5, tick 0.1;
  https://api.kraken.com/0/public/AssetPairs?pair=XBTUSD,ETHUSD,SOLUSD,XBTUSDT,ETHUSDT,USDTUSD read 2026-10-23).
  Pair status values online, cancel_only, post_only, limit_only, reduce_only (DOC AssetPairs).
- Order types (REST AddOrder): market, limit, iceberg, stop-loss, take-profit, stop-loss-limit, take-profit-limit,
  trailing-stop, trailing-stop-limit, settle-position; TIF GTC, IOC, GTD, FOK (FOK since 2026-05-12); oflags post,
  fcib, fciq, viqc; reduce_only; conditional close (OTO) close[ordertype/price/price2]; trigger last|index;
  stptype cancel-newest (default) / cancel-oldest / cancel-both; displayvol; deadline 2-60 s; validate; cl_ord_id
  "long UUID, short UUID, or free text up to 18 characters"; userref; broker (DOC add-order). AmendOrder changes
  qty, display qty, limit and trigger price in place, queue priority kept "where possible" (DOC amend-order).
- Fees: spot Tier 1 (0 volume) 0.40 % maker / 0.80 % taker; stablecoin/FX pairs 0.20/0.20 %, as read today on
  https://www.kraken.com/features/fee-schedule (page undated: UNVERIFIED as current). Account fee rates come from
  POST /0/private/TradeVolume (Query Funds), which also accepts aclass derivatives / futures_contract pairs
  (DOC https://docs.kraken.com/api-reference/account-data/get-trade-volume); AssetPairs fees fields are empty since
  2026-09-08 (changelog).
- Plans: NOT designed and explicitly forbidden today (Kraken law 4 "Never api.kraken.com", law 7 "spot orders,
  ever", Q-KR5 "no spot read key", REPO :817, :826, :2890; SAFE BOX egress refuses api.kraken.com,
  REPO src/trader_safebox/data/egress.toml:42). Needs: a new SAFE BOX host and allow-list, a second Kraken key,
  a spot adapter and signer, WS v2 token flow, a spot FakeKraken, spot settlement/inventory accounting.

### P9. xStocks spot (tokenized equities)
- Kind: spot. Trading product: yes.
- What: tokenized US equities backed 1:1, not issued by Kraken; 24/7 trading rolling out on Kraken Pro
  (DOC https://blog.kraken.com/product/xstocks/24-7-on-kraken-pro ; https://support.kraken.com/articles/xstocks-availability).
  Fees 0.000 % maker / 0.080 % taker at Tier 1 (fee page above).
- API: same spot REST/WS; AssetPairs aclass_base=tokenized_asset; AddOrder asset_class=tokenized_asset required for
  non-crypto pairs; rebase_multiplier on balance/position reads; FIX Tag 5051 / SecurityType TS (changelog
  2025-08-15; DOC add-order ; get-tradable-asset-pairs). Partners may offer xStocks spot and futures through the
  APIs (DOC https://blog.kraken.com/product/api/kraken-api-partner-program-xstocks).
- Margin and settlement: spot (cash); rebasing for corporate actions (rebase_multiplier).
- Plans: NOT designed. Recommended: its own switch, OFF (non-crypto, like P2).

### P10. Spot margin (leveraged spot, long and short)
- Kind: margin. Trading product: yes.
- What: borrowing from the Kraken Margin Pool; used margin = position size / leverage; margin level =
  equity / used margin × 100; below 100 % no new positions; liquidation "at Kraken's discretion" between about 40 %
  and 80 % and certain at about 40 %; no direct hedging within one pair; FIFO settlement; leverage 2x-20x on the
  page, 20x only for BTC/USD "in eligible regions" (DOC
  https://support.kraken.com/articles/203053116-how-leverage-works-in-spot-transactions-on-margin , updated
  2026-08-11). LIVE AssetPairs today: leverage_buy/sell [2..10], margin_call 80, margin_stop 40 on XBTUSD, ETHUSD,
  SOLUSD, XBTUSDT, ETHUSDT, USDTUSD; position limits e.g. XBTUSD long 350 / short 250 BTC, XBTUSDT 80/80
  (https://api.kraken.com/0/public/AssetPairs?pair=... read 2026-10-23). Opening fee 0.01-0.05 % and rollover every
  4 hours at the rate locked at execution (DOC https://www.kraken.com/pro/margin); fee page ranges e.g. BTC
  0.01-0.02 % opening and per 4 h (fee page above); liquidation at index price with a 2 % fee (DOC
  https://support.kraken.com/articles/206161568-what-are-the-fees-opening-and-rollover-for-trading-using-margin- ,
  updated 2026-07-28).
- API: same spot REST/WS as P8: AddOrder leverage=N (volume 0 closes a margin position), reduce_only,
  settle-position order type; WS v2 add_order margin=true "using the maximum leverage for the pair (maximum is
  leverage of 5)" (conflicts with REST leverage up to 10, UNVERIFIED); positions POST /0/private/OpenPositions
  (cost, fee, vol, margin, value, net, terms, rollovertm; docalcs, consolidation=market); TradeBalance (eb, tb, m,
  n, c, v, e, mf, mfo, ml margin level, uv); CreditLines for VIP credit lines (DOC
  https://docs.kraken.com/api-reference/account-data/get-open-positions ;
  https://docs.kraken.com/api-reference/account-data/get-trade-balance ;
  https://docs.kraken.com/api-reference/account-data/get-credit-lines).
- Margin and settlement: account-level (one trade balance) in separate-wallet mode; cross margin with Multi-M
  futures only under the Unified Wallet (section 4).
- Order types: spot set (P8) with leverage; reduce_only; settle-position.
- Plans: NOT designed. In the Kraken SAFE BOX rows, account-log "margin trade", "margin position settlement" and
  "loan transfer" are SPOT-SIDE classes that refuse Kraken risk-increasing requests as a Unified Wallet signal
  (REPO .cache/kr-design/PLAN.md:2568). Needs: borrow-cost model (rollover), liquidation line from margin_stop,
  borrow bound for shorts, switch OFF.

### P11. Kraken Assignment Program (receiving liquidated futures positions)
- Kind: other. Trading product: yes (positions are booked into the account).
- What: pre-registered preferences; the engine assigns liquidated futures positions "at a price better than the
  mark" (min edge 75 bps default, capped 250 bps); cannot decline an assignment; positions arrive unattended;
  options never assigned. Endpoints GET /assignmentprogram/current, POST /add, POST /delete, GET /history,
  GET/PUT/DELETE /rfq-assignment/max-leverage, GET /derivatives/api/v4/liquidity-pool
  (DOC https://docs.kraken.com/exchange/guides/futures/assignment-program ; changelog 2026-08-20).
- Plans: refused by name (REPO :2552). Recommended: never (not a product the user asked to trade; it breaks
  "nothing trades without the brains").

### P12. Kraken US Perps and US futures (separate US products)
- Kind: perpetual-linear (US Perps, equity and crypto) and dated-future (US futures). Trading product: yes, but a
  separate venue.
- What: US Perps use FIX 4.4 order entry and drop copy and SBE market data, no REST (DOC
  https://docs.kraken.com/exchange/guides/us-perps/api). The "Futures wallet" is "Used for NinjaTrader contract
  trading, US only" (DOC https://support.kraken.com/articles/understanding-wallets-kraken-pro). US futures are not
  part of the Unified Wallet (DOC https://support.kraken.com/articles/introduction-unified-wallet).
- Plans: none. Out of reach of an international Kraken Pro account by Kraken's own product structure; not built.

### P13. Kraken stocks and ETFs (brokerage)
- Kind: other (equities). Trading product: yes, in the apps.
- What: "Trade stocks" on Kraken Pro and the app (DOC https://www.kraken.com/pro). The Kraken API page lists spot,
  margin, futures and xStocks as API-tradable and does NOT list stocks (DOC https://www.kraken.com/pro/trading-api).
- API: none documented (UNVERIFIED). Not buildable.

### P14. OTC desk (spot and options OTC, block trades)
- Kind: other. Trading product: yes, institutional.
- What: OTC REST (quotes, RFQs, exposures, trade history incl. "Get OTC options trade history"), access through an
  Account Manager (DOC https://docs.kraken.com/llms.txt ; https://docs.kraken.com/api-reference/trades/get-otc-options-trade-history ;
  https://support.kraken.com/articles/360021967711-introducing-the-kraken-otc-desk).
- Plans: none. Not pursued (institutional onboarding; not an exchange order book).

### Non-trading products (trading_product = false; one line each)
- Earn (staking, opt-in rewards, Auto Earn, bonded strategies): API Strategies/Allocations/Allocate/Deallocate,
  permission "Earn Funds" (DOC https://docs.kraken.com/exchange/guides/rest/earn ; https://support.kraken.com/articles/overview-of-auto-earn-on-kraken).
- Dual Investments (fixed-yield structured product on BTC, ETH, ADA, DOGE, HYPE, SOL, XRP, NEAR, SUI, UNI; locks
  Spot balance; no early exit; no API documented) (DOC https://support.kraken.com/articles/kraken-pro-dual-investments , updated 2026-10-16).
- Flexline (fixed-rate crypto-secured term loan, 2 days-2 years, interest every 4 h) (DOC https://support.kraken.com/articles/introducing-flexline ; https://support.kraken.com/articles/flexline-faq).
- Kraken Borrow (separate lending/credit product) (DOC https://support.kraken.com/articles/borrow).
- Kraken Prop / Kraken Funded / Breakout (prop programs: simulated evaluation, then a funded account; wallet types
  prop_paper and prop_real in ListWalletAccounts) (DOC https://support.kraken.com/articles/what-is-kraken-prop ;
  https://support.kraken.com/articles/funded ; https://docs.kraken.com/api-reference/account-data/list-wallet-accounts).
- Kraken Launch (token sales with Legion) (DOC https://blog.kraken.com/product/launch/introducing-launch ; https://support.kraken.com/articles/kraken-launch-faq).
- Krak, Kraken Pay, Kraken Card, Kraken Wallet (self-custody) (DOC https://www.kraken.com/pro).
- Custody, Prime, Embed, Ramp, Pay, OAuth (institutional/B2B) (DOC https://docs.kraken.com/llms.txt).
- Affiliate and API Partner/broker program (broker param on orders) (DOC https://docs.kraken.com/llms.txt ; changelog 2026-05-07).
- App convenience trading (Buy/Convert, auto-invest DCA, bundles): app features, not API products (DOC https://www.kraken.com/pro).
- Copy trading: none found on official pages (Kraken Prop multi-account trading is described as not copy trading:
  https://blog.kraken.com/product/desktop/multi-account-trading-for-kraken-prop).
- Native trading bots: none; kraken-cli/MCP is developer tooling with a local paper engine (DOC https://docs.kraken.com/home/cli/).
- P2P: none found on official pages.

---------------------------------------------------------------------------------------------------
## 4. ACCOUNT MODES (wallets)

Default ("specialized wallet setup"; DOC https://support.kraken.com/articles/understanding-wallets-kraken-pro ,
updated 2025-12-11):
- Main wallet: deposits, withdrawals, spot, spot margin, xStocks, stocks; Earn funds sit in an Earn wallet
  (Auto Earn stays in Main).
- Derivatives Multi-M wallet ("flex", type multiCollateralMarginAccount in GET /accounts): PF_ and FF_ (and the
  options, per Kraken's options pages; see UNVERIFIED).
- Derivatives Coin-M wallets (one per asset, isolated; fi_xbtusd style margin accounts) for inverse contracts:
  ending with the 2026-10-30 delisting.
- Futures wallet: NinjaTrader, US only.
- Futures REST account structure: `cash` (cashAccount) and `flex` plus margin accounts
  (DOC https://docs.kraken.com/api-reference/account-information/get-wallets).
- Spot wallet accounts API: ListWalletAccounts types main, spot, pay, prop_paper, prop_real; `account_id` selects a
  wallet on Balance, Ledgers, TradeBalance, OpenPositions (DOC https://docs.kraken.com/api-reference/account-data/list-wallet-accounts ; changelog 2026-08-19, 2026-09-30).

Unified Wallet (opt-in; DOC https://support.kraken.com/articles/introduction-unified-wallet , updated 2026-10-07):
- Merges Spot, Spot margin, Futures (Multi-M), Options and their unrealised PnL into one balance; inverse futures,
  Coin-M and US futures stay separate.
- Enable from Account Settings, the Portfolio page or the Derivatives order form (Options > Wallet type); disable
  only after closing all derivatives positions and orders; balances stay in Main afterwards.
- Cross margin by default (account level, spot margin + Multi-M), isolated only for Multi-M contracts; 40+
  collateral assets with value ratios (USD/EUR 100 %, BTC/ETH 99 % examples); liquidation when maintenance margin
  to equity reaches 100 % (cross) or mark reaches the liquidation price (isolated).
- Interest on net negative equity above 30,000 USD; below -250,000 USD other collateral is auto-converted.
- The FAQ (updated 2026-09-02) gives different haircuts (USDT 2 %, BTC/ETH 2-3 %), hourly 0.01 % interest on
  uncovered losses and auto-conversion triggers (DOC https://support.kraken.com/articles/unified-wallet-faq):
  conflicting figures, see UNVERIFIED.
- API: neither page says how the REST/WS views change; the futures WS balances feed has a unified_balances flag
  (REPO .cache/kr-design/PLAN.md:583, U-KR-27).

Other modes:
- Futures margin mode per symbol: isolated (leverage preference) or cross (none) (DOC set-leverage-settings).
- Options: portfolio margin on by default for options users (DOC https://www.kraken.com/pro/options).
- Spot margin in separate-wallet mode: account-level margin level from TradeBalance; no isolated spot margin.
- Subaccounts: derivatives subaccounts for eligible clients via a support ticket; spot subaccounts institutional
  only (DOC https://blog.kraken.com/product/api/unlocked-6-multi-strategy-operations-subaccounts-api-keys ,
  2026-05-15); APIs spot CreateSubaccount/AccountTransfer, futures GET /subaccounts, PUT .../trading-enabled,
  POST /transfer/subaccount (DOC https://docs.kraken.com/exchange/guides/general/subaccounts).

Kraken plan today: separate wallets only; Unified Wallet refused (KC8 :190, 4.4 :405, A5 :583, [J] :2606).
The full-product scope must choose: (a) keep separate wallets (spot and margin in Main, futures and options in
flex; the user funds each wallet himself, because the bot moves no money), or (b) allow the Unified Wallet (no
transfers; but one cross-margined pool where a spot-margin or option loss can consume futures collateral, plus
interest and auto-conversion rules, and undocumented API behaviour). Recommended default: (a).

---------------------------------------------------------------------------------------------------
## 5. API KEY PERMISSIONS (trading WITHOUT any withdrawal permission)

Spot key (Kraken Pro > Settings > API > Create API key; DOC
https://support.kraken.com/articles/how-to-create-an-api-key-on-kraken-pro , updated 2025-03-31;
https://docs.kraken.com/exchange/guides/rest/api-keys):
- Flags (GetApiKeyInfo names): query-funds, add-funds (Deposit), withdraw-funds, earn-funds, query-open-trades,
  query-closed-trades, modify-trades (Create & modify orders), close-trades (Cancel & close orders), query-ledger,
  export-data, create-ws-token (WebSocket interface), add-withdraw-address, update-withdraw-address
  (DOC https://docs.kraken.com/api-reference/account-data/get-api-key-info , endpoint since 2026-03-11).
- Options on the key: IP Address Restriction, Key Expiration, Query start/end, Custom Nonce Window, optional 2FA.
- For spot + margin + xStocks trading: ON query-funds, query-open-trades, query-closed-trades, modify-trades,
  close-trades, query-ledger, create-ws-token. OFF withdraw-funds, add-withdraw-address, update-withdraw-address,
  add-funds, earn-funds, export-data. IP restricted to the relay IP alone.
- Proof without a write: POST /0/private/GetApiKeyInfo (no permission needed) returns permissions, ip_allowlist,
  valid_until, nonce_window; a spot twin of judge_kraken can PASS only on the exact set above.
- There is NO separate margin flag: margin is modify-trades plus the `leverage` parameter, so the portal's margin
  switch can only be enforced by the SAFE BOX allow-list (refuse leverage/margin/settle-position unless ON).
- Caution (DOC): WalletTransfer Spot -> Futures needs only "Funds permissions - Query"
  (https://docs.kraken.com/api-reference/funding/request-wallet-transfer), and Query Funds also reads withdrawal
  addresses and history in the new funding API (https://support.kraken.com/cz/articles/funding-api-v1). A spot key
  can therefore move money between Kraken wallets with a "read" flag: the allow-list must refuse that path.
- Fee tier: TradeVolume (Query Funds) is now the only documented fee read, for spot AND derivatives
  (changelog 2026-06-22), which changes the Kraken plan's Q-KR5 ("no spot key") once a spot key exists.

Futures key (Kraken Derivatives > Settings > API > Create Key; DOC
https://support.kraken.com/articles/360022839451-how-to-create-an-api-key-for-kraken-derivatives , updated
2026-10-07; https://docs.kraken.com/exchange/guides/futures/introduction):
- General API: No Access / Read Only / Full Access ("excludes withdrawals"); Withdrawal API: No Access / Full
  Access; up to 50 keys per account.
- v3/check returns permissions.general and permissions.transfer (NO_ACCESS, READ_ONLY, FULL_ACCESS),
  allowedCidrBlocks, allowedCidrBlock, createdAt, accountUid
  (DOC https://docs.kraken.com/api-reference/api-keys/check-v3-api-key).
- For PF_, FF_ and options RFQ: General Full Access, Withdrawal No Access, IP = relay IP alone (Kraken plan 4.7,
  REPO :557-591). The same key covers every derivatives product, intra-futures /transfer (General Full Access,
  DOC https://docs.kraken.com/api-reference/transfers/initiate-wallet-transfer), subaccount transfers, the
  Assignment Program and cancel-all: product separation must be done by the SAFE BOX, not by the key.
  Futures -> Spot /withdrawal needs the Withdrawal API key with full access
  (DOC https://docs.kraken.com/api-reference/transfers/initiate-withdrawal-to-spot-wallet).
- IP restriction: allowedCidrBlocks exists in the official check schema; the key form field is shown only in
  vendor guides, not in Kraken's own article (U-KR-1 stays open).

FIX key: a separate "Spot FIX API Key" through the Account Manager (DOC fix/introduction). Not used.

---------------------------------------------------------------------------------------------------
## 6. DEMO / TESTNET per product

| Product | Environment | Evidence |
|---|---|---|
| Derivatives (PF_, FF_, options) | demo-futures.kraken.com is GONE: support "will be decommissioned at 13 UTC on Monday, 14 July" (page updated 2026-07-07; 14 July was a Monday in 2025); LIVE 301 to https://www.kraken.com/gb/features/futures on 2026-10-16 and again today. The docs still describe it (futures introduction; quickstart "resets periodically"): stale | DOC https://support.kraken.com/articles/360024809011-api-testing-environment-derivatives ; LIVE https://demo-futures.kraken.com/derivatives/api/v3/instruments?contractType=options (301, today) ; REPO .cache/kr-design/PLAN.md:113 |
| Options / portfolio margin endpoints | spec says "available exclusively in the Kraken pre-prod environments" (no public access) | DOC get-portfolio-margin-parameters |
| Spot, margin, xStocks | Spot UAT "available on request" from the Account Manager, not self-service | DOC https://docs.kraken.com/home/guides/quickstart |
| FIX | fix.uat.kraken.com, onboarding only | DOC https://docs.kraken.com/exchange/guides/fix/introduction |
| Any | kraken-cli paper trading: a local simulator against live prices, no auth, not exchange-side | DOC https://docs.kraken.com/home/cli/ |
| Spot WS v2 | beta-ws.kraken.com / beta-ws-auth.kraken.com are production beta endpoints, not a sandbox | DOC https://docs.kraken.com/exchange/guides/websockets/introduction |

Consequence: every Kraken product is proven on FakeKraken plus a brain-consented minimum-size live drill, as the
Kraken plan already does for PF_ (KC2 :140-143, KR24). Options and margin need their own fakes and drills.

---------------------------------------------------------------------------------------------------
## 7. RATE LIMITS

Spot REST (DOC https://docs.kraken.com/exchange/guides/rest/ratelimits):
- Counter per API key: Starter max 15, decay -0.33/s; Intermediate 20, -0.5/s; Pro 20, -1/s. Ledger and trade
  history +2, other calls +1; AddOrder and CancelOrder use the trading-engine limiter instead.
- Errors "EAPI:Rate limit exceeded", "EService: Throttled: [UNIX timestamp]". Master and subaccounts share the
  master tier's trading limits.

Spot trading engine, per pair, shared by REST, WS and FIX (DOC https://docs.kraken.com/exchange/guides/general/ratelimits):
- Threshold Starter 60 / Intermediate 125 / Pro 180; decay -1 / -2.34 / -3.75 per s.
- Add +1, amend +1, edit +1, batch add +n/2; by order age (<5/<10/<15/<45/<90/<300 s): amend +3/+2/+1, edit
  +6/+5/+4/+2/+1, cancel +8/+6/+5/+4/+2/+1, batch cancel the same × n.
- Open orders per pair 60 / 80 / 225. Errors "EOrder:Rate limit exceeded", "EOrder:Orders limit exceeded".
- Domain (master + subaccounts) limit 5× (DOC subaccounts guide).

Spot WS: Cloudflare about 150 connection attempts per rolling 10 min per IP, else a 10-minute IP ban; idle close
after about 1 minute (DOC websockets/introduction).

Derivatives (DOC https://docs.kraken.com/exchange/guides/futures/ratelimits):
- 500 cost per 10 s: sendorder/editorder/cancelorder 10; batchorder 9 + n; accounts/openpositions/openorders 2;
  fills 2 (25 with lastFillTime); cancelallorders and cancelallordersafter 25; withdrawaltospotwallet 100;
  orders/status 1; unwindqueue 200; leverage and pnl preferences GET 2 / PUT 10; transfer 10;
  transfer/subaccount 10; subaccount trading-enabled 2; self-trade-strategy 2. Public endpoints free.
- History pool 100 tokens per 10 min (orders/triggers/executions/positions 1; accountlog 1-10 by count; csv 6).
- WS: 100 connections, 100 requests per second per connection. Error apiLimitExceeded. RFQ costs and the limit
  scope (key, account or IP) are not stated.
- Maker protection: at most 500 held requests per member (subaccounts share) (DOC maker-protection guide).
- The Kraken plan's governor (product 250, of which 75 reserved for reducing) applies (REPO :552-555).

---------------------------------------------------------------------------------------------------
## 8. INTERNAL TRANSFERS (how funds move between product wallets)

| From -> To | API | Permission | Evidence |
|---|---|---|---|
| Spot -> Futures (Derivatives) | POST https://api.kraken.com/0/private/WalletTransfer, from "Spot Wallet" to "Futures Wallet" only; deprecated but active | Funds Query (!) | DOC https://docs.kraken.com/api-reference/funding/request-wallet-transfer |
| Futures -> Spot | POST https://futures.kraken.com/derivatives/api/v3/withdrawal (sourceWallet cash or flex), cost 100 | Withdrawal API key, full | DOC https://docs.kraken.com/api-reference/transfers/initiate-withdrawal-to-spot-wallet |
| Within futures (cash, flex, margin accounts) | POST /derivatives/api/v3/transfer (fromAccount, toAccount, unit, amount), cost 10 | General Full Access | DOC https://docs.kraken.com/api-reference/transfers/initiate-wallet-transfer |
| Master <-> subaccount | spot POST /0/private/AccountTransfer; futures POST /derivatives/api/v3/transfer/subaccount | master key (permission not stated for futures) | DOC https://docs.kraken.com/exchange/guides/general/subaccounts ; https://docs.kraken.com/api-reference/transfers/initiate-sub-account-transfer |
| Spot <-> Earn | Earn Allocate / Deallocate | Earn Funds | DOC https://docs.kraken.com/exchange/guides/rest/earn |
| Any Kraken wallet (UI) | Kraken Pro Portfolio > Transfer, "instant and fee-free" | the user | DOC https://support.kraken.com/articles/understanding-wallets-kraken-pro |
| Inverse leftovers -> Spot | automatic after 2026-11-15 08:00 UTC | Kraken | DOC https://support.kraken.com/hc/en-us/articles/360022835911 |

Unified Wallet avoids spot <-> derivatives transfers ("immediately combined", no transfer needed to trade futures),
except for inverse/Coin-M and US futures (DOC introduction-unified-wallet). The Kraken plan and the SAFE BOX keep
the bot without any transfer path (law 7 :826; [J] :2552-2553; KC7 :182 "no spot, convert or transfer path"),
and the 2026-10-23 decision keeps withdrawals HUMAN. Recommended: keep every transfer HUMAN; the user funds each
wallet (Main for spot/margin, flex for futures/options) from Kraken Pro.

---------------------------------------------------------------------------------------------------
## 9. MAIN OPERATIONAL RISKS

1. Two separate Kraken systems: two hosts (api.kraken.com is refused by the SAFE BOX today), two keys, two signing
   schemes (spot API-Sign = HMAC-SHA512 over the URI path plus SHA256(nonce + POST data), strictly increasing
   64-bit nonce per key, DOC https://docs.kraken.com/exchange/guides/rest/authentication; futures Authent), two nonce counters, two rate-limit
   models, two wallets. Adding spot/margin/xStocks is a SAFE BOX change (host, allow-list, signer, guard view).
2. No derivatives testnet (decommissioned; docs stale) and spot UAT only via an Account Manager; options
   portfolio-margin endpoints are documented as pre-prod only. Every new product's first real order is a live
   minimum-size drill; fake-venue fidelity carries the burden.
3. Keys do not separate products: one futures Full Access key trades PF_, FF_ and options and can move money
   between futures sub-wallets and subaccounts; one spot key trades spot, margin and xStocks, and its Query Funds
   flag can move Spot -> Futures. The per-product portal switches must be enforced in the SAFE BOX allow-list.
4. Unified Wallet (if ever allowed): spot margin, futures and options share one cross-margined pool; one product's
   loss can liquidate collateral of all; interest and auto-conversion; API views undocumented (U-KR-27).
5. Spot margin: borrow and rollover cost every 4 h; liquidation at index with a 2 % fee anywhere between about 80 %
   and 40 % margin level at Kraken's discretion; per-pair short limits; no direct hedging in a pair; FIFO closes.
6. Options: RFQ-only, empty books, BTC/ETH only, tiny open interest; short options carry unbounded (call) or large
   (put) loss; delta/vega limits; SABR marks; fee cap basis disputed (premium vs mark); weekly 08:00 UTC
   settlements; eligibility stated as professional/institutional; quotes expire fast.
7. FF_ dated futures: thin books, settlement to a 30-minute TWAP at 08:00 UTC, contract roll rules, expiry handling
   (a held position is cash-settled at expiry).
8. Inverse PI_/FI_: delisted 2026-10-30; building them is wasted work.
9. Maker protection: taker orders held up to 100 ms; a cancel of a held order becomes IOC and can still fill; rules
   change again on 2026-10-29 (edits, leverage writes).
10. Fees: futures fee endpoints deprecated; the consumer "Perps" schedule (0.25 %) vs Kraken Pro futures
    (0.02/0.05 %); spot Tier-1 fees read today 0.40/0.80 %, far above futures, so spot strategies need hard cost
    gates.
11. Identifier formats differ: spot cl_ord_id is a UUID (long or short) or free text of at most 18 characters; the
    P5 32-character dash-free grammar fits only if Kraken accepts it as a "short UUID" (UNVERIFIED); futures
    cliOrdId up to 100 characters.
12. Settlement currencies multiply: futures and options in USD (the Kraken plan's USD/USDT math, 4.4), spot pairs
    quoted in USD, USDT, EUR and others, xStocks with rebasing.
13. Docs vs live: at least 13 known discrepancies (REPO :837) plus today's: demo still documented, futures_vanilla
    filter returns nothing while FF_ exist as flexible_futures, options absent from default lists and /tickers,
    option tickers without bid/ask.
14. Cloudflare bans: about 150 WS connects per 10 min per IP on spot; futures public REST strikes (REPO :601).
15. ADL/unwind queue and liquidation assignment on futures; Equity Protection Process on Coin-M.

---------------------------------------------------------------------------------------------------
## 10. UNVERIFIED (and the step that settles each)

| # | Item | Settled by |
|---|---|---|
| FV-KR-U1 | Whether sendorder accepts OF_ option symbols (order book) or options are RFQ-only via API | a read of GET /trading/instruments?contractType=options with his key (restricted flag) and Kraken's docs when the order book launches; until then RFQ-only |
| FV-KR-U2 | Whether options need the Unified Wallet or trade from the separate flex wallet | his Kraken Pro options enablement screen; a signed read after enabling |
| FV-KR-U3 | His account's options eligibility (blog: "eligible professional and institutional clients") | the in-app enablement; RFQ create answering 404/403 vs success on a dry check is NOT allowed (it is a write); use the trading/instruments read |
| FV-KR-U4 | Portfolio-margin endpoints in production (spec: pre-prod only) | a signed GET /portfolio-margining/parameters with a read key |
| FV-KR-U5 | RFQ leg rules (at least one option leg?) and RFQ rate-limit costs | Kraken docs update or first RFQ drill |
| FV-KR-U6 | Options fee cap basis: 12.5 % of premium (spec) or of mark (FAQ); options max position 100 ETH (spec) vs 500 (API) | first option fill; Kraken support |
| FV-KR-U7 | Futures key form IP field (U-KR-1); transfer = Withdrawal API (U-KR-4); rate-limit scope (U-KR-11); API views under the Unified Wallet (U-KR-27) | the Kraken plan's RC-KR1 and A5 steps |
| FV-KR-U8 | Spot WS v2 `margin` flag "maximum is leverage of 5" vs REST leverage up to 10 | first spot-margin drill, REST path only |
| FV-KR-U9 | Spot margin borrow limits by verification tier; the 40-80 % discretionary liquidation band in practice | his account's AssetPairs/TradeBalance reads |
| FV-KR-U10 | Spot cl_ord_id acceptance of the 32-character dash-free id ("short UUID") | AddOrder with validate=true in the spot drill |
| FV-KR-U11 | Stocks and ETFs through the API | none documented: treat as not available |
| FV-KR-U12 | Unified Wallet haircut/interest figures (intro 99 % BTC/ETH; FAQ 2-3 %, USDT 2 %, 0.01 %/h) | only if the Unified Wallet is ever chosen |
| FV-KR-U13 | Derivatives subaccount transfer permission | not needed (refused) |
| FV-KR-U14 | Current spot fee schedule numbers (fee page undated) | TradeVolume with his spot key |
| FV-KR-U15 | Spot pair count, margin-enabled pair count, xStocks count | a keyless AssetPairs census in the build task |
| FV-KR-U16 | "Order groups" named on the maker-protection page (not in send-order) | Kraken docs |
| FV-KR-U17 | Meaning of execution_venue bitnomial_exchange for his account | AssetPairs country_code read; treat non-international venues as not admitted |
| FV-KR-U18 | Full PF_ count today (about 209; the /tickers pages were read by a summarizer) | the build task's keyless instruments census |
