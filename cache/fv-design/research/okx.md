# OKX: every trading product a bot can reach through the API, and what the plans already cover

Researcher run, 2026-10-23. Read-only: this file is the only write. No login, no account, no signed
request, no tracked file touched. Regional availability was NOT researched (the user states all four
exchanges are allowed for him, readme-answers "2026-10-23 — Every product on Binance, Bybit, OKX and
Kraken").

ملخص قصير بالعربي:
- OKX فيه حساب تداول واحد موحّد لكل المنتجات (سبوت، هامش، دائم، آجل، أوبشن، عقود الأحداث)، ومحفظة
  "تمويل" منفصلة فقط للإيداع والسحب. في "وضع العقود" (Futures mode) كل المنتجات متاحة بلا تحويل بينها.
- المنتجات القابلة للتداول عبر الـ API: سبوت، هامش، دائم USDT (عملات + أسهم/سلع)، دائم بالعملة
  (inverse)، آجل بالعملة، آجل بالدولار (USD/USDC/USDG)، X-Perps (آجل مدته 5 سنوات بتمويل مثل الدائم)،
  ما قبل الإدراج، أوبشن (بالعملة وبالدولار)، عقود الأحداث (نعم/لا بـ 1 USDT)، تداول الفروق (Nitro
  Spreads)، والصفقات الكبيرة RFQ (تحتاج إيداع 100,000 دولار، غير ممكنة لحسابه).
- الخطة الحالية (MV) تغطي فقط الدائم الخطي بـ USDT للعملات الرقمية. كل الباقي يحتاج مهام جديدة.
- أهم خطر جديد: OKX أضاف صلاحية "Transfer" منفصلة، والمفاتيح القديمة اللي فيها Trade أخذتها تلقائياً
  مع Loan وEarn. لازم مفتاح جديد بـ Read + Trade فقط.

Evidence tags (same as the MV plan):
- DOC Lnnnn: a line of the saved official API page copy
  `C:/Users/NSDAA/CRYPTO/.cache/mv-design/okx-v5/okx-docs-v5-en.txt` (source URL
  https://www.okx.com/docs-v5/en/ , server last-modified 2026-10-13, fetched 2026-10-15). I re-read
  the live page and the live changelog today (WebFetch): account modes, key permissions, demo and
  production URLs match the copy; the changelog has no dated entry after 2026-09-30, and only the
  port-8443 notice changed (now "Last update: October 16, 2026", Colo cut-over 2026-11-16).
- CHG Lnnnn: a line of the saved changelog copy `.../okx-v5/okx-changelog-en.txt`
  (source https://www.okx.com/docs-v5/log_en/).
- HELP: an official OKX help-centre page, URL given, read today with WebFetch.
- LIVE: a keyless PUBLIC endpoint read today (2026-10-23) with WebFetch, or the saved
  2026-10-15 capture `.cache/mv-design/okx-v5/live/instruments_swap.json`.
- REPO: a path in this worktree or in `.cache`.
- UNVERIFIED: not confirmed on an official page; the reason is given.

=====================================================================================================
## 1. THE CATALOG AT A GLANCE
=====================================================================================================

instType values of the V5 API: SPOT, MARGIN, SWAP, FUTURES, OPTION, EVENTS (DOC L2699, public
instruments DOC L37946; EVENTS added 2026-04-15, CHG L3354-3375). Spreads and block trades have
their own APIs (`/api/v5/sprd/*`, `/api/v5/rfq/*`) on top of these instruments.

| # | Product | instType / API | Kind | Trading | Settlement / margin asset | In the plans today |
|---|---|---|---|---|---|---|
| P1 | Spot | SPOT | spot | yes | the pair's quote (USDT, USDC, EUR, ...; Crypto-USD pairs merged into Crypto-USDC with tradeQuoteCcy) | No. MV law 5 forbids OKX `tdMode cash` by a static test |
| P2 | Spot margin | MARGIN | margin | yes | isolated (base or quote as collateral) or cross; borrowed coin, hourly interest | No |
| P3 | USDT-margined linear perpetual, crypto | SWAP, settleCcy USDT, ctType linear, instCategory 1 | perpetual-linear | yes | USDT, isolated or cross | YES: MV0-MV29 (ContractVenue.OKX_SWAP) |
| P4 | USDT-margined linear perpetual, TradFi (stocks, commodities, forex, bonds) | SWAP, instCategory 3/4/5/6 | perpetual-linear | yes | USDT | Watched only: family UNKNOWN (MV Q1, REPO coin_map.py:305-323) |
| P5 | Coin-margined inverse perpetual | SWAP, ctType inverse (BTC-USD-SWAP ...) | perpetual-inverse | yes | the coin (BTC, ETH, ...) | No |
| P6 | Coin-margined inverse dated futures | FUTURES, BTC-USD-YYMMDD, ETH-USD-YYMMDD | dated-future | yes | the coin; delivery is cash at the settlement price | No |
| P7 | USD-margined linear dated futures | FUTURES, *-USD_UM-YYMMDD (BTC, ETH, SOL, XAU) | dated-future | yes | USDⓈ: USD, USDC or USDG (the account's settle currency) | No |
| P8 | X-Perps (perpetual-style expiry futures) | FUTURES, ruleType xperp, *-USD_UM_XPERP-YYMMDD | dated-future (perpetual-style, 5-year expiry, funding) | yes | USDⓈ | No |
| P9 | Pre-market contracts | SWAP ruleType pre_market / rebase_contract; FUTURES pre-market X-Perp | perpetual-linear / dated-future | yes | USDT (SWAP) or USDⓈ (X-Perp) | Refused on purpose (MV8 mutation M8-2 "a pre_market rule admitted") |
| P10 | Coin-margined options | OPTION, instFamily BTC-USD / ETH-USD (inverse) | option | yes | the coin; European, cash, auto-exercise | No |
| P11 | USD-margined options | OPTION, instFamily *-USD_UM (BTC, ETH, SOL, XAU, HYPE) | option | yes | USDⓈ; European, cash, auto-exercise | No |
| P12 | Event contracts (prediction markets) | EVENTS, seriesId, outcome yes/no | other (binary event contract) | yes | 1 USDT per share or 0, fully paid, no leverage | No |
| P13 | Spread trading (Nitro Spreads) | `/api/v5/sprd/*` | spread | yes | the two legs land as ordinary positions | No (MV23 builds its own two-leg coordinator; not this API) |
| P14 | Block trading / RFQ (Liquid Marketplace) | `/api/v5/rfq/*` | other (RFQ, multi-leg) | yes, but needs 100,000 USD in the trading account | per leg | No |
| P15 | Convert (quote-based crypto-to-crypto swap) | `/api/v5/asset/convert/*` | other (RFQ conversion) | yes (a trade, not an order book) | trading account | No |
| N1-N16 | Earn, staking, loans, P2P, fiat, copy trading, bots, Jumpstart, on-chain products, affiliate, broker | see section 8 | - | no | - | No |

LIVE universe today (2026-10-23, keyless public reads):
- SWAP (capture 2026-10-15, 505 rows): 286 USDT linear crypto (instCategory 1), 190 USDT linear stocks
  (3), 9 USDT linear commodities (4: BZ, CL, H100, NG, XAG, XAU, XCU, XPT, XPD), 4 pre_market
  (ANTHROPIC, MOONSHOT, OPENAI, OURA, all category 3), 15 inverse coin-margined (BTC, ETH, SOL,
  DOGE, XRP, BCH, ADA, DOT, ETC, FIL, HYPE, LINK, LTC, SUI, UNI), 1 preopen. No USDC-margined or
  USD_UM perpetual exists: `instType=SWAP&instFamily=BTC-USDC` and `...BTC-USD_UM` both return
  HTTP 400 today.
- FUTURES (today, about 275 rows read in three pages): coin-margined BTC-USD and ETH-USD dated
  (weekly to 2027-09), USD_UM dated BTC/ETH/SOL/XAU, about 240 X-Perps (crypto 1, stocks 3,
  commodities 4), pre-market X-Perps ANTHROPIC, OPENAI, OURA. No USDT-margined dated futures:
  `instType=FUTURES&instFamily=BTC-USDT` returns an empty list.
- OPTION underlyings (`/api/v5/public/underlying?instType=OPTION`): SOL-USD, BTC-USD, ETH-USD,
  XAU-USD, HYPE-USD; each has a coin-margined family (BTC-USD: settleCcy BTC, inverse, ctMult 0.01)
  and/or a USD_UM family (BTC-USD_UM: settleCcy USD, linear, ctMult 0.01); dailies are listed.
- EVENTS: 20 series (`/api/v5/public/event-contract/series`): BTC, ETH, SOL ABOVE-DAILY,
  UPDOWN-5MIN and -15MIN, BETWEEN-DAILY, HIT-DAILY and -MONTHLY; XAU UPDOWN-DAILY, BETWEEN-DAILY,
  HIT-DAILY and -MONTHLY, ABOVE-DAILY.
- Spreads (`/api/v5/sprd/spreads?state=live`): 49 live: 42 inverse (coin-margined swap vs
  dated and dated vs dated, BTC and ETH), 7 linear spot vs USDT swap (BTC, ETH, SOL, XRP, DOGE, LTC,
  BCH). This replaces the help page's older "BTC/ETH USDT futures" description.
- MARGIN: USDT-quoted pairs, max lever 10 (BETH 5) in the first 92 rows read.
- SPOT: not counted (UNMEASURED). It includes tokenized-stock tokens: the public
  `/api/v5/public/delta-hedge-currencies` returns 95 pairs such as AAPL to XAAPL (DOC L40770-40772).

=====================================================================================================
## 2. ACCOUNT MODES AND THE UNIFIED TRADING ACCOUNT
=====================================================================================================

Facts:
- Four account modes in the trading account: Spot mode, Futures mode, Multi-currency margin mode,
  Portfolio margin mode. "You need to set on the Web/App for the first set of every account mode."
  (DOC L2223-2229; live page today.)
- `acctLv` 1 Spot, 2 Futures, 3 Multi-currency margin, 4 Portfolio margin
  (GET /api/v5/account/config, DOC L4418-4553). Switching by API: POST
  /api/v5/account/set-account-level, with preset (/account-level-switch-preset) and precheck
  (/set-account-switch-precheck) for switches with positions; 51070 means "upgrade on the website or
  App first" (DOC L7206-7555).
- The help centre now groups them as "spot mode, futures mode, and advanced mode", advanced being
  multi-currency plus portfolio margin (HELP https://www.okx.com/help/comparing-futures-mode-and-multi-currency-margin-mode,
  updated 2026-08-11).
- What each mode trades (HELP https://www.okx.com/help/i-introduction-to-unified-account, updated
  2026-08-11):
  - Simple/Spot mode: spot and long options only; no margin (borrowing can be enabled:
    `enableSpotBorrow`, manual borrow/repay only in Spot mode, DOC L6067-6142);
  - Spot and Futures (Futures mode): spot, margin, perpetual, futures, options; isolated and
    single-currency cross; quiz to activate; no equity minimum;
  - Multi-currency margin: same products, collateral valued in USD; account equity at least
    10,000 USD and a quiz;
  - Portfolio margin: same products, risk-based margin across spot, margin, perps, futures and
    options; at least 10,000 USD and a quiz.
  - Switching needs all orders cancelled and all positions closed (same page).
- Isolated margin via the API is NOT available in multi-currency or portfolio margin mode since
  2025-07-30 (error 50072, CHG L5563-5583, DOC L54233). The help page above still lists isolated for
  those modes: contradiction, the API docs win for the bot.
- Futures mode: "cross-margin positions and trades with the same margin currency will share
  margin"; liquidation per margin currency at maintenance margin ratio 100%; warning at 300%
  (HELP https://www.okx.com/help/what-is-a-single-currency-margin-model, updated 2026-08-11).
- tdMode per mode (WebSocket text, the complete table, DOC L15354-15390): Spot mode: SPOT and OPTION
  buyer `cash`. Futures mode: isolated MARGIN `isolated`, cross MARGIN `cross`, SPOT `cash`, cross
  FUTURES/SWAP/OPTION `cross`, isolated FUTURES/SWAP/OPTION `isolated`. The REST text omits the
  isolated derivatives row and says "isolated is only applicable to spot margin isolated" (DOC L10773,
  L10895-10920): that is the K9/U-1 contradiction of the MV plan. New evidence today: the help page
  (comparing futures mode..., updated 2026-08-11) says perpetual and expiry futures and options are
  supported "with cross and isolated margin" in Futures mode. U-1 is now strongly supported but still
  settled only by the first isolated order of the drill.
- EVENTS symbols "only support isolated" (DOC L10773).
- Position mode: net_mode or long_short_mode for FUTURES/SWAP in Futures and Multi-currency mode;
  portfolio margin is net only (DOC L4555-4562). reduceOnly works only for MARGIN and for FUTURES/SWAP
  in net mode, only in Futures and Multi-currency mode (DOC L10797).
- Contract isolated margin transfer setting `ctIsoMode` automatic (autonomy was removed,
  CHG L9157); margin isolated setting `mgnIsoMode` automatic / auto_transfers_ccy (base or quote as
  collateral, CHG L6623-6647); set by POST /api/v5/account/set-isolated-mode, refused while positions
  or orders exist (DOC L5741-5790).
- Options must be activated per account: `opAuth` in account/config; POST
  /api/v5/account/activate-option (DOC L7092-7124). USDC order-book trading may need POST
  /api/v5/account/activate-feature {feature 1} after error 54109 (DOC L7126-7160, CHG L1920-1924).
- USD-margined (USDⓈ) contracts: the account's `settleCcy` and `settleCcyList` (["USD","USDC","USDG"])
  in account/config; POST /api/v5/account/set-settle-currency; refused with positions, bots or orders
  in USD contracts (54074); 54073 "at risk of depegging. Switch settlement currencies" (DOC L4418-4553,
  L8297; CHG L4779-4881).
- Delta-neutral strategy flag `stgyType` (set-trading-config); isolated cannot be combined with it
  (59523, CHG L4657).
- One help FAQ says "Account mode must be configured before use and cannot be changed via API"
  (HELP https://www.okx.com/help/subaccounts-account-mode-and-api-connections-faq, updated 2026-08-27).
  The API docs have the switch endpoint; both agree the FIRST set of a mode is on the Web/App.

Unified versus separate wallets:
- Unified: every product of the active mode trades from the ONE trading account (account type 18).
  There is no per-product wallet inside it. Only the Funding account (type 6) is separate; it holds
  deposits, withdrawals, P2P, fiat and Earn (HELP https://www.okx.com/help/assets-transfer-app-web-based,
  updated 2026-08-26: "To trade on spot, futures, or other markets, you'll need to transfer the assets
  to your Trading account first"; "Internal transfers between OKX accounts are free of charge and are
  credited instantly"). Deposits can be routed straight into the Trading account (same page).
- Inside the trading account, isolated positions take margin by automatic transfer from the
  account's balance (ctIsoMode automatic); this is not a wallet transfer and needs no Transfer
  permission. UNVERIFIED that no Transfer permission is needed for isolated margin moves: the docs
  put "Increase/decrease margin" (POST /api/v5/account/position/margin-balance, DOC L4984) under the
  account API, not the asset API.
- Consequence for the design: staying in Futures mode (acctLv 2, as MV2 already demands) makes EVERY
  product of the catalog reachable from one balance with no internal transfer at all. Multi-currency
  and portfolio margin bring nothing the bot needs, require 10,000 USD, and remove isolated margin
  through the API. Recommendation: Futures mode only; every product switch of the portal stays inside
  it.

=====================================================================================================
## 3. PRODUCT BY PRODUCT
=====================================================================================================

Common API surface (all instTypes; DOC page sections "Trading Account", "Order Book Trading",
"Public Data", "Market Data"):
- Instruments: GET /api/v5/public/instruments?instType= (20 per 2 s, IP + instType, DOC L37914-37930),
  GET /api/v5/account/instruments (per account, includes remaining position quotas, DOC L2665-2880);
  WS `instruments` on /ws/v5/public (now incremental pushes, CHG L1884-1890).
- Important instrument fields: ctVal, ctMult, ctValCcy, ctType, settleCcy, lotSz, minSz, tickSz,
  lever, state (live, suspend, rebase, post_only, preopen, test, settling), ruleType (normal,
  pre_market, rebase_contract, xperp), instCategory (1 crypto, 3 stocks, 4 commodities, 5 forex,
  6 bonds), price-limit bands (initPxLmtPct, floatPxLmtPct, maxPxLmtPct), posLmtAmt / posLmtPct and
  platform OI caps maxPlatOILmt / maxPlatOICoinLmt, upcChg, instIdCode, tradeQuoteCcyList
  (DOC L2780-2880). Commodities moved from instCategory 1 to 4 on 2026-04-22 (CHG L3322-3352): the
  crypto test must stay fail-closed.
- Market data: GET /api/v5/market/tickers (20/2 s), books (40/2 s), books-full, books-rpi, candles,
  history-candles, trades (DOC L27908-28700); WS public tickers, books/books5/bbo-tbt, trades;
  business candles and trades-all (WS path map in DOC per channel). books-l2-tbt, books50-l2-tbt and
  the fills channel need VIP4 (CHG L3737-3753).
- Orders: POST /api/v5/trade/order (60/2 s per instId; per instFamily for options), batch-orders
  (300 orders/2 s), cancel-order, amend-order, close-position, order-precheck; GET order,
  orders-pending, orders-history, fills, fills-history (DOC L10711-14466). WS /ws/v5/private ops
  order, batch-orders, cancel-order, amend-order, mass-cancel; WS `orders` and `fills`.
- Algo orders: POST /api/v5/trade/order-algo with ordType conditional (TP/SL), oco, chase
  (FUTURES/SWAP only), trigger, move_order_stop (trailing), twap, smart_iceberg (DOC L16527-16670);
  WS orders-algo and algo-advance on /ws/v5/business with login.
- Positions and account: GET /api/v5/account/balance, positions, positions-history,
  account-position-risk, bills, config, max-size, max-avail-size, trade-fee, leverage-info; POST
  set-leverage, set-position-mode, position/margin-balance (DOC L2896-5100); WS account, positions,
  balance_and_position, liquidation-warning, account-greeks on /ws/v5/private (DOC L9017-10700).
- Order types (DOC L10785): market (SPOT/MARGIN/FUTURES/SWAP; derivatives market orders are placed at
  the price-limit band; options have no market order; SPOT/MARGIN market orders freeze 5% extra quote,
  DOC L10957), limit, post_only, fok, ioc, optimal_limit_ioc (FUTURES/SWAP), mmp and
  mmp_and_post_only (OPTION in portfolio margin only), rpi (Retail Price Improvement maker; taker
  access by rpiTakerAccess; elp accepted until 2026-10-31). Attached TP/SL/trailing via
  attachAlgoOrds. Self-trade prevention stpMode cancel_maker/cancel_taker/cancel_both. Request
  deadline header/field expTime (DOC L2383-2460).
- clOrdId: up to 32 case-sensitive alphanumerics, unique only among PENDING orders (reuse allowed
  after a terminal state; GET returns only the latest match) (DOC L10777, L10930-10935).

### P1 Spot (SPOT) - spot
- What: crypto pairs quoted in USDT, USDC, EUR and other currencies, plus tokenized-stock tokens
  (delta-hedge list, DOC L40770). Since 2026-09-30 the Crypto-USD books are merged into Crypto-USDC:
  use the USDC instId and `tradeQuoteCcy` "USD" to keep trading with USD; old USD instIds fail
  (CHG L1892-1918).
- Margin/settlement: none, `tdMode cash` in Spot and Futures mode (DOC L15358-15365). Settles
  immediately into the trading account.
- Orders: market (tgtCcy base_ccy/quote_ccy, banAmend, slippagePct 0-5%), limit, post_only, fok, ioc,
  rpi; algo conditional, oco, trigger, move_order_stop, twap, smart_iceberg (DOC L10785-10830,
  L16670). Call-auction / pre-quote openings for new listings (openType, contTdSwTime, DOC L2810-2830;
  GET /api/v5/market/call-auction-details).
- Limits: 4,000 pending orders per account, 500 per symbol (DOC L2279-2310). Spot and margin orders
  are exempt from the 1,000/2 s sub-account limit (DOC L2581).
- Plans: NOT covered. MV law 5 "No spot orders, ever ... A static test forbids ... OKX tdMode cash"
  (REPO .cache/mv-design/PLAN.md:716) is superseded by the 2026-10-23 decision; the scope.py
  default-deny venue path rule (MV0, PLAN.md:823) lets no new write path through without a grant.

### P2 Spot margin (MARGIN) - margin
- What: borrow and trade spot pairs long or short, up to 10x (MARGIN list today lever 10, BETH 5)
  (HELP https://www.okx.com/help/ii-introduction-of-margin, updated 2026-09-04).
- Margin/settlement: `tdMode isolated` (pair-level; with auto_transfers_ccy the collateral may be base
  or quote, `ccy` required) or `cross` (Futures mode: `ccy` required); interest "recorded and deducted
  hourly" and compounding; borrowing limit = min(user limit, tier limit, loan pool supplied by
  Simple Earn); warning at margin level 300%, liquidation and forced repayment at 100% (same HELP;
  DOC L10773-10777, CHG L6623-6647). Leverage set per pair (isolated) or per currency/pair (cross)
  through set-leverage scenarios 1-5 (DOC L4618-4636). reduceOnly allowed (DOC L10797).
- Borrowing is implicit in the order in Futures mode (UNVERIFIED wording: the help page says
  borrowing occurs when you trade on margin but not explicitly that it is automatic). Manual
  borrow/repay and auto-repay endpoints apply only to Spot mode with borrowing enabled
  (DOC L6067-6142). Interest data: GET /api/v5/account/interest-accrued, interest-rate,
  /public/interest-rate-loan-quota.
- Orders: as spot plus reduceOnly.
- Plans: NOT covered. The 2026-10-23 decision note says how margin borrowing is bounded is a default
  to be written in .cache/fv-design/PLAN.md.

### P3 USDT-margined linear perpetual, crypto (SWAP) - perpetual-linear
- What: BTC-USDT-SWAP style, sized in contracts of ctVal x ctMult coin (ctMult 1 on all rows,
  REPO contract_family.py:43). 286 crypto rows (LIVE 2026-10-15); leverage up to 100x on a few.
- Margin/settlement: USDT, isolated or cross (Futures mode). Funding exchanged between users; default
  every 8 h (00:00, 08:00, 16:00 UTC), some contracts 1/2/4 h; the interval escalates automatically
  when the rate hits its cap or floor and reverts later; no funding if closed before the assessment
  (HELP https://www.okx.com/help/perps-funding-fee-mechanism, updated 2026-08-27). Funding interval
  is read as nextFundingTime − fundingTime (MV8). Liquidation at maintenance margin ratio <= 100%:
  open orders cancelled, tiered partial reduction (tier 3 and above), then full; liquidation fee at
  the taker rate; ADL when the risk reserve falls sharply (30% from peak in 8 h), matched at mark
  price (HELP https://www.okx.com/help/frequently-issues-of-contracts-for-compulsory-liquidation,
  updated 2026-08-05). Price-limit bands (51006); optimal_limit_ioc uses the band edge.
- Orders: market (at band), limit, post_only, fok, ioc, optimal_limit_ioc, rpi; reduceOnly in net
  mode; close-position; algo conditional/oco/trigger (with chase limit since 2026-07-23, CHG
  L2576-2640)/chase/move_order_stop/twap; attachAlgoOrds TP/SL/trailing.
- Plans: COVERED by the MV plan (REPO .cache/mv-design/PLAN.md): MV0 vocabulary
  (ContractVenue.OKX_SWAP), MV1 risk keys, MV2 key verdict (acctLv 2, net_mode, ctIsoMode automatic),
  MV3 venue state, MV4 routing, MV5-MV6 transport and book sync, MV8 public adapter, MV10 signing and
  key reads, MV11/MV16 FakeOKX, MV13 announcements, MV14 aggregate risk, MV18 trade face (IOC capped in
  the band, tdMode isolated, SL as order-algo conditional on mark, never TP+SL in one net conditional,
  move_order_stop trailing, optimal_limit_ioc reduce-only emergency close), MV19 private streams, MV20
  venue profiles, MV21-MV22 composition and connect (mode setup set-position-mode and
  set-isolated-mode once while flat; key keepalive), MV24-MV29 campaign, scout, lab, portal, drill.
  Built in code so far: VenueId.OKX, ContractVenue.OKX_SWAP, OKX MarginModel rows, coin map,
  OKX isolated liquidation estimate (REPO src/trader_domain/venues.py:95-111, :279-287;
  coin_map.py:305-323; venue_liquidation.py; risk_money.py:35-56); src/trader/adapters/okx/ is an
  empty package.

### P4 USDT-margined linear perpetual, TradFi (SWAP, instCategory 3/4/5/6) - perpetual-linear
- What: stock perps (190, e.g. AAPL-USDT-SWAP, AMZN-USDT-SWAP, BRKB-USDT-SWAP), commodity perps
  (9: XAU, XAG, XPT, XPD, XCU, CL, BZ, NG, H100), forex (5) and bonds (6) categories (LIVE 2026-10-15;
  DOC L2870). Same API as P3.
- Differences: funding auto-escalation "doesn't apply to perpetuals on traditional assets like
  equities, ETFs, or commodities" (HELP perps-funding-fee-mechanism); trading hours, corporate
  actions and gaps are UNVERIFIED (not researched on an official page); separate fee groups
  "SWAP RWA group" (DOC L2786).
- Plans: watched only. MV Q1 "Crypto only on Bybit and OKX" (PLAN.md:2015) and the coin map gives
  non-crypto categories family UNKNOWN (REPO coin_map.py:305-323). Under the new decision this
  becomes a separately switchable product (OFF by default), not a permanent refusal.

### P5 Coin-margined inverse perpetual (SWAP, ctType inverse) - perpetual-inverse
- What: BTC-USD-SWAP, ETH-USD-SWAP and 13 more (LIVE 2026-10-15). Contract value in USD
  (ctValCcy USD), margin and PnL in the coin (DOC L2355-2379 table: "Coin-margined contract ...
  settleCcy BTC ... BTC-USD-SWAP").
- Margin/settlement: the coin; isolated or cross; funding as P3 (position value / mark price for
  crypto-margined, HELP perps-funding-fee-mechanism formula). Collateral value moves with the coin.
- Orders: as P3.
- Plans: NOT covered (MV covers USDT linear only; the Binance COIN-M design in P4/MV is the nearest
  model: COIN-M pools valued at the index, REPO .cache/kr-design/PLAN.md:337).

### P6 Coin-margined inverse dated futures (FUTURES BTC-USD-YYMMDD, ETH-USD-YYMMDD) - dated-future
- What: weekly, bi-weekly, monthly, quarterly and next-quarters (LIVE today: BTC-USD-261030 ...
  BTC-USD-270924; ETH the same).
- Margin/settlement: the coin. At expiry positions close at the settlement price (index average over
  the final 30 minutes; the example in the same page says one hour: inconsistent), pending orders
  are cancelled, negative balances covered by the security fund with a "delivery clawback" bill
  (HELP https://www.okx.com/help/iv-expiry-futures-settlement-rules, updated 2026-08-05). Cross
  positions have DAILY settlement (futureSettlement true): the entry price resets to the last
  settlement price (nonSettleAvgPx and settledPnl kept), bill type 34 subType 355 (CHG L6475-6520,
  the 2025-03-12 entry; DOC L38510-38560 estimated-settlement-info and
  settlement-history). Delivery fee rate in trade-fee (DOC L5465). Cross leverage is set per
  UNDERLYING (shared by all expiries), isolated per contract (DOC L4618-4636 scenarios 6-8).
- APIs: GET /api/v5/public/estimated-price (30 min before), delivery-exercise-history,
  estimated-settlement-info, settlement-history; WS estimated-price on /ws/v5/public.
- Plans: NOT covered for OKX. (MV's SL-C2 "perpetual against quarterly" uses Binance only,
  PLAN.md:1761.)

### P7 USD-margined linear dated futures (FUTURES *-USD_UM-YYMMDD) - dated-future
- What: BTC-USD_UM, ETH-USD_UM, SOL-USD_UM and XAU-USD_UM dated (LIVE today), linear, margined and
  settled in USDⓈ ("USD and multiple USD stable coins, like USDC, USDG", DOC L2379; introduced
  2025-09-26, CHG L4779-4881).
- Margin/settlement: the account's settle currency (USD, USDC or USDG; set-settle-currency); depeg
  guard 54073; "view-only" contracts 54072. Same expiry mechanics as P6.
- Plans: NOT covered. This adds a new pool asset (USDⓈ) to the risk engine's pools.

### P8 X-Perps (FUTURES ruleType xperp) - dated-future (perpetual-style)
- What: "perpetual-style futures" launched 2026-03-31 (CHG L3805-3830): FUTURES with a funding rate
  and a settlement date 60 months after issuance; "behave functionally like perpetuals"; up to 10x
  ("subject to eligibility"); funding "every 8 hours"; cash settlement at expiry
  (HELP https://www.okx.com/help/okx-x-perps-eea-what-are-expiry-perps, updated 2026-09-04; listing
  notice HELP https://www.okx.com/help/okx-to-list-usd-expiry-perpetuals-x-perp, 2026-04-15). LIVE
  today about 240 X-Perps (crypto, stocks, commodities), instId like BTC-USD_UM_XPERP-310404, lever
  10/20/50 seen.
- Margin/settlement: USDⓈ. Funding read through the normal funding endpoints with instType FUTURES
  ("ANY returns funding rates for all X-Perps futures and perpetual contracts", DOC L38658, L38691).
- Plans: NOT covered. Note for the coin map: X-Perps and P3 perps on the same coin are the same bet
  (one underlying, two instruments).

### P9 Pre-market contracts (ruleType pre_market, rebase_contract) - perpetual-linear / dated-future
- What: perpetuals (SWAP) and X-Perps (FUTURES) that trade before the underlying is listed
  (LIVE: ANTHROPIC, MOONSHOT, OPENAI, OURA SWAP; ANTHROPIC, OPENAI, OURA X-Perps). Index = OKX's own
  last price before conversion; mark = clamped moving average of the mid; premium index 0 (flat
  funding every 4 or 8 h); price limits every 5 s before conversion; converts to a standard contract
  at OKX's discretion; may be delisted (for example "no listing plan announced within six months")
  and settled at "a final settlement price determined by the exchange", possibly a nominal value
  such as the tick size; subject to ADL (HELP https://www.okx.com/help/pre-market-product-rule,
  updated 2026-10-06). Pre-market rebase contracts: state `rebase` cannot trade
  (CHG L3963-3982). Pre-market expiry futures require isolated margin (error 54005, CHG L8183).
- Plans: REFUSED (MV8 parser admits ruleType normal only; mutation M8-2, PLAN.md:1190-1196). Under the
  new decision it is a product the user may switch on; its delisting-at-nominal-price risk needs its
  own guard.

### P10 Coin-margined options (OPTION, BTC-USD, ETH-USD families) - option
- What: European options; "ITM options are automatically exercised and settled at expiration";
  expiry 08:00 UTC; settlement = TWAP of the index over the last 30 minutes (200 ms samples); 1-4
  dailies, 1-3 weeklies, 1-3 monthlies, 1-4 quarterlies; contract multiplier 0.01 BTC / 0.1 ETH;
  premium tick 0.0001 or 0.0005 (HELP https://www.okx.com/help/i-okx-options-introduction, updated
  2026-08-05). LIVE today: BTC-USD-261023-72000-C style, settleCcy BTC, ctType inverse.
- Margin/settlement: the coin. Buyer pays the premium only; seller posts margin in the coin (same
  HELP). tdMode: Spot mode buyer `cash`; Futures mode `cross` or `isolated` (DOC L15358-15372);
  default for buying options in Futures and Multi-currency mode is isolated (CHG L11784). Leverage is
  "not applicable to OPTION seller" (DOC L9971). Exercise fee rate in trade-fee (DOC L5429); bill
  subtypes 170 exercised, 171 counterparty exercised, 172 expired OTM (DOC L3951).
- Orders: limit, post_only, fok, ioc; NO market; price as px, pxUsd or pxVol (implied volatility,
  1 = 100%) (DOC L10785-10795, L10957); mmp types only in portfolio margin. Rate limits per
  instFamily (DOC L2492-2496).
- APIs: GET /api/v5/public/opt-summary (greeks, IV, per instFamily), /market/option/instrument-family-trades,
  /public/option-trades, /public/estimated-price, delivery-exercise-history; WS opt-summary,
  option-trades, estimated-price; account greeks (GET /api/v5/account/greeks, WS account-greeks,
  set-greeks PA/BS) (DOC L6936-7020, L28768-28940, L38950-39080, L41711-41890).
- Activation: POST /api/v5/account/activate-option (DOC L7092). Whether the first activation also
  needs the Web/App quiz is UNVERIFIED.
- Plans: NOT covered.

### P11 USD-margined options (OPTION, *-USD_UM families) - option
- What: linear options on BTC, ETH, SOL, XAU (help) and HYPE (LIVE underlying list today), contract
  size 1 coin with multiplier 0.01 BTC / 0.01 ETH / 0.1 SOL / 0.01 XAU; BTC/ETH 1-3 dailies, weeklies,
  monthlies and 1-2 quarterlies; SOL/XAU 1-3 dailies and 1 weekly; margined and settled in USD, USDC
  or USDG (HELP i-okx-options-introduction). LIVE: BTC-USD_UM-261023-72000-C, settleCcy USD, linear.
- Same exercise, order and API facts as P10.
- Plans: NOT covered.

### P12 Event contracts (EVENTS) - other (binary event contract)
- What: plain-language yes/no events on an OKX index; "Each share has a face value of 1 USDT"; a
  correct share redeems for up to 1 USDT, a wrong one is worthless; "No leverage, no margin calls";
  maximum loss = what was paid; may be sold before expiry
  (HELP https://www.okx.com/help/what-are-event-contracts, updated 2026-08-05). Settlement methods
  price_up_down, price_above, hit (settles immediately on touch), between; frequencies five_min,
  fifteen_min, hourly, daily, monthly; markets can be `disputed` (DOC L38144-38356; CHG L2676-2708).
  20 live series today (section 1).
- API: GET /api/v5/public/event-contract/series, events, markets (public since 2026-05-19, 10/2 s per
  IP, CHG L2962-2970); instruments with instType EVENTS and seriesId; WS event-contract markets
  channel on /ws/v5/public (no snapshot, DOC L41113-41115); orders through the normal
  /api/v5/trade/order with `outcome` yes/no and tdMode isolated (DOC L10773, L10791); market data
  returns only the YES side (DOC L27906). speedBump was removed 2026-07-24 (CHG L2322-2336).
- Fees: taker K1 x C x P x (1 − P), maker K2 x C x P x (1 − P), plus a settlement fee on winning
  positions only (DOC L5415-5459).
- Account-mode support beyond Futures mode is UNVERIFIED (isolated is not available in multi-currency
  and portfolio margin, so EVENTS there is doubtful).
- Plans: NOT covered.

### P13 Spread trading, Nitro Spreads (`/api/v5/sprd/*`) - spread
- What: a central order book of two-leg spreads with guaranteed atomic execution (both legs or none)
  (DOC L34534-34580; HELP https://www.okx.com/help/what-is-nitro-spreads-and-how-can-i-trade-on-okx-nitro-spreads,
  updated 2026-08-11). Live today: 49 spreads (42 inverse calendar/basis, 7 linear spot vs USDT swap).
  Filled legs become ordinary positions in the order-book account (HELP above).
- API: POST /api/v5/sprd/order (ordType market, limit, post_only, ioc; sz in USD for inverse, base coin
  for linear), cancel-order, amend-order, mass-cancel, cancel-all-after; GET order, orders-pending,
  orders-history, orders-history-archive, trades; public spreads, books, sprd-ticker, public-trades,
  sprd-candles (DOC L34680-36210); WS sprd-order, sprd-cancel-order, sprd-amend-order,
  sprd-mass-cancel and the sprd-orders, sprd-trades private channels plus public book, trades,
  tickers, candles, all on /ws/v5/business (DOC L36209-37908). 20 orders/2 s per user; 500 pending
  spread orders in total (DOC L2319).
- Lifecycle: matching and settlement are asynchronous; a matched order shows pendingSettleSz > 0 and
  a trade can end `rejected` at clearing (DOC L34636-34670).
- Fees: VIP customers 50% lower than two legs; regular customers the normal per-leg fee (HELP above).
- Plans: NOT covered. MV15/MV23 build the program's own two-leg primitive across venues
  (PLAN.md:1411-1440, :1745-1770); Nitro Spreads would be the OKX-native, leg-risk-free alternative for
  the OKX-only pairs.

### P14 Block trading / RFQ, Liquid Marketplace (`/api/v5/rfq/*`) - other (RFQ)
- What: privately negotiated large trades of spot, perpetuals, futures, options and multi-leg
  structures, cleared by OKX; taker creates an RFQ to chosen makers, executes the best quote
  (DOC L30598-30660). "To trade as either Taker or Maker, users need to deposit at least 100,000 USD
  into their trading account" (DOC L30614). Not supported in Spot mode (DOC L30662).
- API: rfq/counterparties, create-rfq (5/2 s and 80 per 12 h), cancel-rfq, execute-quote (2/3 s),
  create-quote, MMP, get rfqs/quotes/trades, public block trades and tickers; WS rfqs, quotes,
  struc-block-trades (private) and public block channels on /ws/v5/business.
- Plans: NOT covered. At 200 USD per venue it is unreachable; build as a disabled stub at most.

### P15 Convert (`/api/v5/asset/convert/*`) - other (RFQ conversion)
- What: quote-then-trade conversion between two currencies (estimate-quote 1/5 s, convert/trade
  10/s, history) (DOC L46197-46580). Related utilities: easy convert of small balances and one-click
  repay of margin debt (DOC L13354-14130).
- It changes exposure like a spot trade but has no order book, no stop and no client order id path
  like orders. Recommendation: never a separate product; if ever used, it sits behind the SPOT
  switch. Plans: NOT covered.

=====================================================================================================
## 4. API KEY PERMISSIONS
=====================================================================================================

- The API docs list three permissions: "Read: Can request and view account info such as bills and
  order history"; "Trade: Can place and cancel orders, funding transfer, make settings which need
  write permission"; "Withdraw: Can make withdrawals" (DOC L1798-1806; live page today).
  account/config returns `perm` as a comma list of read_only, trade, withdraw (DOC L4541).
- The CURRENT help FAQ adds three more: "Transfer: Allows the key to transfer funds between your
  accounts" (available to all accounts); "Loan: Allows the key to borrow, repay, and manage loans"
  and "Earn: Allows the key to subscribe to and redeem Earn products" (only with eligibility); and
  "If your API Key previously had Trade permissions enabled ... all three permissions will be
  automatically activated upon this update" (HELP https://www.okx.com/help/api-faq, updated
  2026-09-28). The funds-transfer endpoint says "Only API keys with Transfer privilege can call this
  endpoint" (DOC L44547, L49106).
- POST /api/v5/asset/transfer moves funding (6) to trading (18) AND master to sub-account (type 1)
  (DOC L44545-44600). A Transfer-capable master key can therefore move the trading balance to a
  sub-account: not a withdrawal, but funds leave the bot's account.
- Per-product needs (trading WITHOUT any withdrawal permission):
  - All order-book products P1-P13 and the account settings the bot writes (set-leverage,
    set-position-mode, set-isolated-mode, activate-option, set-settle-currency) need Read + Trade
    ("make settings which need write permission").
  - P2 margin: borrowing is part of the margin order in Futures mode (Trade). Whether the new Loan
    permission is needed for auto-borrow is UNVERIFIED; it is needed for loan-management endpoints by
    its own description. Default: Loan OFF, and margin auto-borrow is tested in demo first.
  - P14 block trading and P13 spreads: Trade (UNVERIFIED separately; no per-endpoint permission label
    exists in the docs except four "Permission: Read" lines, DOC L8757, L8864, L8953, L52290).
  - Transfer: NOT needed when deposits go straight into the trading account (HELP
    assets-transfer-app-web-based) and funding stays empty (MV Q20). Withdraw, Earn, Loan: never.
- Required action for the design (amends MV2): the user creates a NEW key with only Read + Trade and
  explicitly untick Transfer, Loan, Earn, Withdraw. Whether account/config `perm` reports the new
  transfer/loan/earn flags, and with which token strings, is UNVERIFIED (the docs still list only
  three). MV2 already makes an unknown token FAIL; if the flags are NOT reported, the program cannot
  see a Transfer grant and must rely on the user's confirmation at connect plus an alarm on any
  transfer bill (asset bills).
- Key hygiene: up to 20 bound IPs; keys with trade or withdraw permission and no IP are deleted after
  14 days of inactivity (only authenticated private calls count; a WebSocket login counts, later
  operations on that connection do not) (DOC L1808-1822; HELP api-faq). Demo keys do not expire.
  Passphrase cannot be recovered (DOC L1786-1796). OKX offers HMAC keys only (MV 4.6).
- KYC level 2 is required to place orders by API (59113) on live trading, not on demo
  (CHG L3777-3803).
- Continued API use "constitutes acceptance" of the OKX API Agreement (DOC L1744-1748): a human item
  for the user, not for the program.

=====================================================================================================
## 5. DEMO / TESTNET PER PRODUCT
=====================================================================================================

- One demo environment for the whole API: REST https://openapi.okx.com with header
  `x-simulated-trading: 1`; WebSocket wss://wspap.okx.com/ws/v5/public, /private, /business; demo key
  created under Trade > Demo Trading > Personal Center > Demo Trading API; "some functions are not
  supported, such as withdraw, deposit, purchase/redemption" (DOC L2243-2277; live page today).
- Demo balance: POST /api/v5/account/demo-adjust-balance for BTC, ETH, USDT, OKB (increase 3 times a
  day) (DOC L8448-8470); the app can reset it (HELP https://www.okx.com/help/how-to-use-demo-trading,
  updated 2026-09-04).
- Per product:
  - Spot, margin, perpetual and expiry futures, options: supported ("spot, margin, futures and options
    trading", HELP how-to-use-demo-trading). Options IV fitting often fails in demo for lack of quotes
    (DOC L38988).
  - Spread trading: demo URL wss://wspap.okx.com/ws/v5/business listed (DOC L36651, L37159).
  - Block trading: demo with the bot counterparty "WAGMI" (DOC L30727).
  - Event contracts, X-Perps, pre-market, TradFi perps, USD-margined contracts: UNVERIFIED in demo.
  - Earn, deposits, withdrawals: not supported.
- Caveats: demo prices and books differ from live ("market data can't be used as a reference across
  the two", HELP how-to-use-demo-trading); instIdCode differs between demo and live (DOC L2868); the
  KYC-2 rule (59113) and the key-expiry rule cannot be tested in demo; sub-accounts are created only on
  live (HELP above).

=====================================================================================================
## 6. RATE LIMITS
=====================================================================================================

Rules (DOC L2462-2621): 50011 on breach; public REST by IP; private REST by user id (each sub-account
its own); WS login/subscribe by connection; trading limits shared by REST and WS, per instrument id
(options per instrument family), place/amend/cancel independent; at most 3 amends in flight per order
(51513); sub-account cap 1,000 new+amend orders per 2 s (50061), raised by fill ratio only from VIP5;
spot/margin, spread, block and MMP orders are exempt from that cap.

| Endpoint | Limit | Rule |
|---|---|---|
| POST trade/order, cancel-order, amend-order; GET trade/order, orders-pending, fills | 60 / 2 s | user + instId (options: instFamily) |
| POST trade/batch-orders | 300 orders / 2 s | same |
| POST trade/order-algo, cancel-algos; GET algo lists | 20 / 2 s | same |
| POST trade/close-position | 20 / 2 s | same |
| GET orders-history 40 / 2 s; orders-history-archive 20 / 2 s; fills-history 10 / 2 s | | user |
| GET account/balance, positions | 10 / 2 s | user |
| GET account/config, trade-fee; POST set-position-mode, set-isolated-mode, activate-option, set-account-level | 5 / 2 s | user |
| POST account/set-leverage, position/margin-balance; GET max-size | 20 / 2 s | user |
| POST asset/transfer | 2 / s | user + currency |
| POST trade/cancel-all-after | 1 / s | user + tag |
| sprd/order, cancel, amend | 20 / 2 s | user |
| rfq/create-rfq | 5 / 2 s and 80 / 12 h | user |
| market/tickers 20 / 2 s; books 40 / 2 s; candles 40 / 2 s; trades 100 / 2 s | | IP |
| public/instruments 20 / 2 s (IP + instType); funding-rate 10 / 2 s; opt-summary 20 / 2 s; event-contract/* 10 / 2 s | | IP |
| WebSocket connect | 3 / s | IP |
| WebSocket subscribe + unsubscribe + login | 480 / hour | connection |
| Private channels orders, account, positions, balance_and_position, liquidation-warning, account-greeks | 30 connections per channel | sub-account |

Exchange-level order caps (DOC L2279-2330): 4,000 pending orders per account; 500 per symbol; 500
pending spread orders; algo: TP/SL 100 per instrument, trigger 500, trailing 50, iceberg 100, TWAP 20.
Keepalive: send "ping" when nothing arrived for under 30 s (DOC L1892-1912). Port 8443 stops on
2026-10-31 (Colo 2026-11-16); use port 443 (live changelog today; MV8 already forbids 8443).
Full endpoint list with limits, extracted from the saved docs: 395 rows in okx-endpoints.txt next to this file (format "DOC line: section | METHOD path | limit | rule"; every row
cites a DOC line).

=====================================================================================================
## 7. MOVING FUNDS BETWEEN PRODUCT WALLETS
=====================================================================================================

- There are only two wallets per (sub-)account: Funding (6) and Trading (18). All trading products of
  the active mode share the Trading account; no transfer is ever needed between spot, margin, swaps,
  futures, options or event contracts (HELP i-introduction-to-unified-account; HELP
  assets-transfer-app-web-based). Isolated margin is fed automatically from the same balance
  (ctIsoMode / mgnIsoMode automatic).
- Funding to Trading: POST /api/v5/asset/transfer {from 6, to 18}; result must be confirmed with GET
  /api/v5/asset/transfer-state (DOC L44545-44700). Free and instant (HELP).
- Deposits can land directly in the Trading account by choosing it as the deposit account (HELP
  assets-transfer-app-web-based): this removes the need for Transfer permission entirely.
- Sub-accounts: master to sub (type 1), sub to master by default, sub to sub only after
  set-transfer-out (DOC L44549-44551, L49102-49210). Move positions between master and sub-accounts
  exists only from VIP6 (DOC L8060-8080).
- Funding-account-only products (Earn, P2P, fiat, Pay) are outside the bot (section 8).
- Answer to "does a unified mode avoid transfers": yes. Futures mode already is unified for all
  products; multi-currency and portfolio margin only change how collateral is counted, not the
  wallet layout.

=====================================================================================================
## 8. NON-TRADING PRODUCTS (trading_product = false)
=====================================================================================================

| # | Product | One line | Source |
|---|---|---|---|
| N1 | Simple Earn flexible (savings / lending) and auto-earn | lend idle coins to the margin loan pool; `/api/v5/finance/savings/*`, set-auto-earn | DOC L51486-51840, L8237 |
| N2 | On-chain earn (staking-defi offers) | stake into OKX-run on-chain products; `/api/v5/finance/staking-defi/*` | DOC L49321-49970 |
| N3 | ETH staking (BETH) and SOL staking | liquid staking; purchase/redeem | DOC L49970-50735 |
| N4 | Stable Rewards and OKUSD | stablecoin yield; quote/trade endpoints decommissioned 2026-07-14 | DOC L50736-51485; CHG L2668-2672 |
| N5 | Dual investment | structured yield product with RFQ and redeem | DOC L52584-53128 |
| N6 | Flexible loan | crypto-collateral loans (borrow, repay, adjust collateral) | DOC L51843-52583 |
| N7 | Fiat buy/sell and fiat deposit/withdrawal | fiat ramps through payment methods (HUMAN) | DOC L46582-47715 |
| N8 | P2P trading | escrowed user-to-user fiat trades | HELP https://www.okx.com/help/what-is-p2p-trading |
| N9 | Copy trading (lead and copy) and Signal Clone | follow or lead other traders; `/api/v5/copytrading/*`; Signal Clone link for USDT perps | DOC L25805-27900; CHG L1825-1880 |
| N10 | Trading bots: grid (spot and contract), DCA, signal bot, recurring buy | OKX-run strategies; `/api/v5/tradingBot/*` | DOC L18671-25805 |
| N11 | Jumpstart | launchpad (mining by staking, token sales) | HELP https://www.okx.com/help/what-is-jumpstart-how-do-i-get-involved |
| N12 | OKX Outcomes | points-based yes/no event game, on-chain settlement, needs DEX trading | HELP https://www.okx.com/help/okx-outcomes-faq (updated 2026-10-15) |
| N13 | On-chain perpetual futures (OKX DEX) | on-chain perps under "Onchain trading"; excluded by "no DeFi" | HELP https://www.okx.com/help/what-are-the-trading-rules-for-on-chain-perpetual-futures-trading (updated 2026-10-15) |
| N14 | Affiliate and Broker programs | referral and broker rebates | DOC L53129-53710, L2645-2657 |
| N15 | Market-maker programs (MM, GLP, RPI maker) | programs with obligations; RPI maker permission per symbol (rpi field) | DOC L2625-2643; CHG L1928-1938, L2162-2320 |
| N16 | Agent Trade Kit | OKX's AI-agent connector to the API | https://www.okx.com/docs-v5/agent_en/ ; DOC L1746 |

=====================================================================================================
## 9. WHAT THE EXISTING PLANS ALREADY DESIGN, AND THE GAPS
=====================================================================================================

Covered (MV plan, REPO .cache/mv-design/PLAN.md):
- P3 completely: vocabulary, risk keys and aggregate layer, key verdict, routing, transport, book
  sync, public adapter, signing, Fakes, announcements, trade face, private streams, connect, mode
  setup, drill, portal card and switches (section 3, P3).
- Account rules reused by every product: acctLv 2 (Futures mode), net_mode, ctIsoMode automatic,
  sealed HMAC intake, 14-day keepalive, 8443 forbidden, clOrdId 32 alphanumerics, ABSENT by fills,
  default-deny venue path rule with read/write grants (scope.py VENUE_READ_GROUPS / VENUE_READS).

Kraken plan (REPO .cache/kr-design/PLAN.md): nothing OKX-specific beyond appending KRAKEN after OKX in
routing and day-key order (KC24, :283, :287).

Gaps (none of these exist in any plan):
- P1 spot and P2 margin: order path (`tdMode cash`, MARGIN with ccy), borrowing bounds, interest
  accrual into the ledger, forced-repayment detection, the static test of MV law 5 turned into a
  product-switch guard.
- P4 TradFi perps: today family UNKNOWN; needs a switchable family with its own data rules.
- P5/P6 inverse products: coin-denominated margin and PnL (like Binance COIN-M), contract value in
  USD, a coin pool per settle coin.
- P6/P7/P8 dated futures: expiry, delivery, daily settlement, cross leverage per underlying, the
  delivery fee, roll handling, X-Perp funding through FUTURES.
- P7/P8/P11 USDⓈ settle currency (USD, USDC, USDG): a new pool asset and the depeg guard (54073).
- P9 pre-market: delisting at nominal price, OKX-made index, flat funding, isolated-only futures.
- P10/P11 options: activation, px/pxUsd/pxVol, no market orders, greeks, auto-exercise at 08:00 UTC,
  seller margin and the readme note "how short options ... are bounded".
- P12 event contracts: outcome yes/no, binary payoff, settlement fee, disputes, YES-only market data.
- P13 Nitro Spreads: async settlement, rejected trades, sprd channels on the business socket.
- P14 block trading: 100,000 USD minimum (unreachable at 200 USD).
- Key verdict MV2: the new Transfer/Loan/Earn permissions (section 4).
- Product switches: a per-venue, per-product HUMAN switch (venue.okx.product.<p>.enabled) next to
  venue.okx.trading_enabled (MV14 key, PLAN.md:1381), default ON only for futures (P3; P6-P8 are also
  futures but the default list is the user's decision: UNVERIFIED which of P5-P9 count as "futures"
  for his default).

=====================================================================================================
## 10. MAIN OPERATIONAL RISKS
=====================================================================================================

1. Permission drift: Transfer, Loan and Earn were auto-granted to every key that had Trade; a Transfer
   key can move the balance to a sub-account. A NEW Read + Trade key is required (section 4).
2. Account mode: the first set of each mode is Web/App only; switching needs a flat account;
   multi-currency/portfolio margin need 10,000 USD and drop API isolated margin (50072). Stay in
   Futures mode.
3. Isolated derivatives in Futures mode: REST text and WS text disagree (U-1); help now confirms.
   Settled by the drill.
4. Options: auto-exercise at 08:00 UTC; short options carry unbounded loss; no market orders; thin
   demo quotes; activation required.
5. Expiry: pending orders cancelled at delivery; daily settlement rewrites the entry price in cross;
   X-Perps expire after 5 years; pre-market contracts may settle at a nominal price.
6. Event contracts: binary all-or-nothing payoff; hit markets settle instantly; disputes suspend
   settlement; settlement fee on winners.
7. Spreads: a matched spread can still be rejected at clearing; legs become ordinary positions.
8. Price-limit bands (51006) and market orders filled at the band edge; 5% extra quote frozen on
   spot/margin market orders.
9. Limits: platform OI caps and per-user position caps (54031, posLmtAmt), shared across master and
   sub-accounts; cool-off period blocks non-reduce-only SWAP/FUTURES orders (54094,
   CHG L2710-2720); KYC level 2 for API orders (59113).
10. Instrument churn: Crypto-USD spot pairs delisted 2026-09-30 (use USDC + tradeQuoteCcy); USD_UM
    perps replaced by X-Perps; commodities reclassified 2026-04-22; instruments channel now pushes
    increments only; elp alias ends 2026-10-31.
11. Transport: port 8443 ends 2026-10-31; 30-connection cap per private channel; 480 subscribe
    operations per hour per connection; 3 connects per second per IP.
12. Margin borrowing: compounding hourly interest, loan-pool limits, forced repayment.
13. Inverse products: collateral value falls with the coin while the position loses.
14. Order identity: clOrdId unique only among pending orders; unfilled cancelled orders retained
    about 2 h (MV18), so ABSENT is decided by fills.
15. Demo differs from live (prices, instIdCode, KYC rule, key expiry).
16. Legal: continued API use accepts the OKX API Agreement (human decision).

=====================================================================================================
## 11. UNVERIFIED (and what would settle each)
=====================================================================================================

- U-OKX-1 Whether account/config `perm` reports the new Transfer/Loan/Earn flags and their token
  strings. Settled by the first signed read of a key created with known ticks (connect step).
- U-OKX-2 Whether margin auto-borrow in Futures mode needs the Loan permission. Demo order with a
  Read+Trade demo key.
- U-OKX-3 Isolated FUTURES/SWAP/OPTION in Futures mode by REST (MV U-1). First isolated drill order.
- U-OKX-4 Whether first option activation also needs the Web/App quiz. activate-option on demo, then
  live.
- U-OKX-5 Demo availability of EVENTS, X-Perps, pre-market, TradFi and USD-margined contracts.
  Public demo instruments read (wspap / x-simulated-trading).
- U-OKX-6 EVENTS support outside Futures mode; EVENTS order types (limit/market/ioc) beyond `outcome`.
  Demo order matrix.
- U-OKX-7 Trading hours, gaps and corporate-action handling of stock/ETF perps (P4, X-Perps on
  stocks). Official contract-spec pages per instrument.
- U-OKX-8 Expiry settlement window: 30 min (rule text) versus one hour (example) on the same help
  page. Compare with /public/settlement-history and delivery-exercise-history values.
- U-OKX-9 Help page lists isolated margin in multi-currency mode, API says 50072. Irrelevant if the
  design stays in Futures mode.
- U-OKX-10 Spot universe size and which tokenized-stock tokens are SPOT pairs for this account.
  Public SPOT instruments read.
- U-OKX-11 The X-Perp settlement currency at expiry (help says "USD-equivalent", not which of USD,
  USDC, USDG). Contract specification page.
- U-OKX-12 Which of P5-P9 the user counts as "futures" for the default-ON set. His answer.
- U-OKX-13 USDT-margined dated futures: none listed today (empty BTC-USDT FUTURES family); whether
  OKX will list them again is unknown. Re-read the instrument list at build time.
