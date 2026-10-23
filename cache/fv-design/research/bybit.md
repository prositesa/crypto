# Bybit: every trading product an automated bot can reach via API, and what the plans already cover

Researcher run, 2026-10-23 (laptop, Claude subagent of the fv-design workflow). Read-only for tracked files; this file is
the only project write. No login, no account, no key, no signed request. No regional-availability research (the user
states all four exchanges are allowed for him, readme-answers 2026-10-23).

## 0. Method and evidence tags

- `DOC:<path>` = official Bybit V5 API documentation, full URL `https://bybit-exchange.github.io/docs/<path>`
  (fetched 2026-10-23; the doc set was enumerated from the official sitemap `https://bybit-exchange.github.io/docs/sitemap.xml`,
  540 English V5 pages).
- `HC:<slug>` = official Bybit Help Center article, full URL `https://www.bybit.com/en/help-center/article/<slug>`.
- `LEARN:<path>` = official Bybit Learn page, full URL `https://www.bybit.com/en/learn/<path>` (Bybit's own site; used only
  where no doc or help-center page says the same, and marked).
- `CHANGELOG <date>` = `https://bybit-exchange.github.io/docs/changelog/v5`, entry of that date.
- `LIVE` = my own keyless public GETs to `https://api.bybit.com` on 2026-10-23, server time 02:17:56 UTC, 20 requests at
  about 1 per second, no key, no account: `/v5/market/instruments-info` (spot; linear and inverse with and without
  `status=PreLaunch`; option `baseCoin=All`), `/v5/market/option-base-coins`, `/v5/spread/instrument`,
  `/v5/event/instruments-info?status=Trading`, `/v5/market/time`. Counts are one snapshot.
- `PLAN-MV` = `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md`; `PLAN-KR` = `.cache/kr-design/PLAN.md`;
  `PLAN-SI` = `.cache/si-design/PLAN.md`; `REPO` = the worktree `src/`.
- `UNVERIFIED` = not confirmed on an official page (or official pages conflict). Never treated as fact.

## 1. Answer in one paragraph

Bybit puts every Bybit-native trading product into ONE account type, the Unified Trading Account (UTA 2.0), and ONE API
family (V5) with four order categories: `spot`, `linear` (USDT perpetuals, USDT dated futures, USDC perpetuals, USDC
futures; also all TradFi perpetuals and pre-market perpetuals), `inverse` (coin-margined perpetuals and quarterly
futures) and `option` (all options are USDT-settled today: crypto options and "PerpOptions" on stocks/ETFs)
(DOC:v5/intro, DOC:v5/enum, DOC:v5/tradfi-integration, LIVE). Separate V5 sub-APIs add spot margin borrowing
(`/v5/spot-margin-trade/*`), spread combos (`/v5/spread/*`), RFQ block trading (`/v5/rfq/*`), algorithmic execution
(`/v5/strategy/*`), coin convert (`/v5/asset/exchange/*`), leveraged tokens (`/v5/spot-lever-token/*`, largely wound down),
and three market-maker-only products (event contracts `/v5/event/*`, direct US stocks `/v5/rwa/stocks/*`) plus Alpha
(on-chain token swaps and a prediction market, which Bybit's own docs say need explicit user confirmation per trade).
TradFi CFDs run on MT5 and are NOT reachable through V5. The margin mode (Isolated, Cross, Portfolio) is ACCOUNT-WIDE:
Isolated (the mode PLAN-MV picked for futures) supports spot and all futures but NOT options and NOT spot margin, so
switching those on for Bybit collides with the current "never cross margin" rule unless a separate sub-account is used.
A trading key needs only read-write plus the product's trade group (ContractTrade, Spot, Options, Exchange, BlockTrade);
the Wallet group (transfer, withdraw) is never needed for trading because every trading product shares the one unified
wallet in UTA 2.0. PLAN-MV designs only one of these products: Bybit USDT-margined crypto LINEAR PERPETUALS.

## 2. Account modes

| Mode | What it is | Source |
|---|---|---|
| Classic account | "now unavailable"; spot and contracts in separate accounts | DOC:v5/acct-mode |
| UTA 1.0 (`unifiedMarginStatus` 3, pro 4) | inverse contracts in a separate "inverse derivatives account" (`accountType=CONTRACT`), needing transfers; everything else unified | DOC:v5/acct-mode, DOC:v5/enum |
| UTA 2.0 (`unifiedMarginStatus` 5, pro 6) | "integrating inverse contracts, USDT perpetual, USDT Futures, USDC perpetual, USDC Futures, spot and options into a unified trading system"; accounts registered in 2025 or later are already UTA 2.0; pro has "a slight performance advantage when trading via API" | DOC:v5/acct-mode |
| Wallets that remain | `UNIFIED` (trading) and `FUND` (funding); other product accounts: Earn, TradingBot, CopyTrading, CryptoLoans, Launchpool, TradFi (MT5), Alpha, PayLater, MarginStakedSOL | DOC:v5/enum (accountType, assetAccountType), DOC:v5/user/wallet-type |
| Read the mode | `GET /v5/account/info` → `unifiedMarginStatus`, `marginMode` (ISOLATED_MARGIN, REGULAR_MARGIN, PORTFOLIO_MARGIN), `spotHedgingStatus`, `isMasterTrader` | DOC:v5/account/account-info |
| Upgrade | `POST /v5/account/upgrade-to-uta`; UTA PUBLIC→PRO upgrade is prohibited daily 07:55-08:05 UTC | DOC:v5/account/upgrade-unified-account, CHANGELOG 2026-08-04 |

Margin modes inside UTA (`POST /v5/account/set-margin-mode`, values ISOLATED_MARGIN, REGULAR_MARGIN = cross,
PORTFOLIO_MARGIN; "Default is regular margin mode") (DOC:v5/account/set-margin-mode). "The selected margin mode will
apply to your entire account ... you cannot choose different margin modes for individual trading pairs"
(HC:Differences-Between-the-Margin-Modes-Under-the-Unified-Trading-Account). Product support per mode, from that article:

| | Isolated (IM) | Cross (CM, default) | Portfolio (PM) |
|---|---|---|---|
| Spot | yes | yes | yes |
| Spot margin | NO | yes | yes |
| USDT perpetual and expiry | yes | yes | yes |
| USDC perpetual | yes | yes | yes |
| Inverse perpetual and expiry | yes | yes | yes |
| Options | NO | yes | yes |
| Position mode | one-way, hedge | one-way, hedge | one-way only |
| Asset mode | single asset (USDT only for USDT contracts, USDC for USDC, coin for inverse) | multi-asset collateral valued in USD | multi-asset |
| Liquidation trigger | mark price reaches the position's liquidation price | account maintenance-margin rate reaches 100% | account MMR reaches 100% (stress-test model) |
| Borrowing | NO | yes (auto-borrow) | yes |
| Auto Margin Replenishment | yes | no | no |

Switching rules (same article): to go to IM there must be no options orders or positions, no spot-margin orders, no
borrowings, spot margin disabled, enough assets; to go to CM or PM the initial-margin rate after the switch must be
≤ 100%; PM also requires no hedge-mode orders or positions. Pre-market perpetuals cannot be traded in PM (HC:FAQ-Pre-Market-Perpetual;
error 110096 in CHANGELOG). Portfolio-margin entry thresholds are not published on a current page; the doc only shows an
example error "Equity needs to be equal to or greater than 1000 USDC" (DOC:v5/account/set-margin-mode) — UNVERIFIED as a rule.
Other account switches: Spot Hedging in PM (`POST /v5/account/set-hedging-mode`, DOC:v5/account/set-spot-hedge), Delta
Neutral Mode (lower ADL rank, `POST /v5/account/set-delta-mode`, DOC:v5/account/set-delta-mode), collateral on/off per
coin (`POST /v5/account/set-collateral-switch`, DOC:v5/account/set-collateral), limit-price behaviour (spot rejects by
default, futures auto-adjust by default, `POST /v5/account/set-limit-px-action`, DOC:v5/account/set-price-limit).

## 3. Catalog of trading products (summary)

LIVE counts are from the 2026-10-23 snapshot. "Plans" = what PLAN-MV / PLAN-KR / PLAN-SI design for it.

| # | Product | Kind | V5 category / path | LIVE count | Plans |
|---|---|---|---|---|---|
| 1 | Spot (crypto, xStocks, RWA tokens, fiat pairs) | spot | `category=spot` | 527 pairs (375 /USDT, 82 /USDC, 18 /EUR, 11 xstocks, 3 adventure, ...) | none; PLAN-MV law 5 forbade spot orders (superseded); PLAN-SI refuses every spot path |
| 2 | Spot margin (UTA) | margin | `category=spot&isLeverage=1` + `/v5/spot-margin-trade/*` | 306 pairs `marginTrading=utaOnly` | none |
| 3 | USDT perpetual, crypto (incl. innovation zone, ST-tagged) | perpetual-linear | `category=linear`, `contractType=LinearPerpetual`, settleCoin USDT, symbolType "" or innovation | 407 + 115 innovation (50 linear symbols carry tag ST) | YES: MV0-MV29 (the only Bybit product designed) |
| 4 | TradFi perpetuals: stocks, ETFs, commodities, forex (USDT) | perpetual-linear | `category=linear`, symbolType stock / ETF / commodity / forex | 216 / 57 / 4 / 3 | read and record only (PLAN-MV Q1 "crypto only"; MV2 family UNKNOWN) |
| 5 | Pre-market perpetuals (crypto and pre-IPO stocks) | perpetual-linear | `category=linear&status=PreLaunch` | 6 (5 pre-IPO stock, 1 crypto) | excluded (MV7 M7-1 "PreLaunch admitted" is a mutation) |
| 6 | USDC perpetuals (`…PERP`) | perpetual-linear | `category=linear`, settleCoin USDC | 68 | excluded by MV7 parse rule |
| 7 | USDT dated futures (`BTCUSDT-25DEC26`) | dated-future | `category=linear`, `contractType=LinearFutures` | 40 | excluded by MV7 parse rule |
| 8 | USDC dated futures (`BTC-24MAR23` style) | dated-future | `category=linear`, LinearFutures, settleCoin USDC | 0 live (docs still describe them) | none |
| 9 | Inverse perpetuals (`BTCUSD`) | perpetual-inverse | `category=inverse`, InversePerpetual | 22 | none |
| 10 | Inverse quarterly futures (`BTCUSDZ26`) | dated-future (inverse) | `category=inverse`, InverseFutures | 4 | none |
| 11 | Crypto options, USDT-settled (BTC, ETH, SOL, XRP, DOGE, MNT, HYPE; XAUT gold) | option | `category=option` | about 3,400 of 8,010 option symbols | none |
| 12 | PerpOptions (options on TradFi perps: TSLA, NVDA, QQQ, SPCX, MU, SNDK, SOXL, SKHY) | option | `category=option`, underlyingType 2 | about 4,600 of 8,010 | none |
| 13 | Spread trading (funding-rate arb, carry, calendar, perp basis combos) | spread | `/v5/spread/*` | 105 combos | none (PLAN-SI default-deny) |
| 14 | RFQ / block trading | other (block RFQ, multi-leg) | `/v5/rfq/*` | n/a | none |
| 15 | Strategy orders (TWAP, Chase, Iceberg, POV) | other (execution algorithm over 1, 3-10) | `/v5/strategy/*` | n/a | none |
| 16 | Convert (coin-to-coin quote swap) | other (spot-like swap) | `/v5/asset/exchange/*` | n/a | none; PLAN-SI refuses paths containing "convert" |
| 17 | Leveraged tokens (BTC3L style) | other (spot token) | `/v5/spot-lever-token/*` | not queried | none; API largely terminated (section 4.17) |
| 18 | Event contracts ("Bybit Odds": Up/Down, Target, Range) | other (fixed-payout) | `/v5/event/*` — MARKET MAKERS ONLY | 172 trading | none |
| 19 | Direct US stocks (RWA) and mStocks mint/redeem | other (equities) | `/v5/rwa/stocks/*` — MARKET MAKERS ONLY | n/a | none |
| 20 | Alpha trade (on-chain DEX tokens) | other (on-chain swap) | `/v5/alpha/trade/*` | n/a | none (DeFi-adjacent, see 4.20) |
| 21 | Alpha prediction market (outcome tokens) | other (prediction) | `/v5/alpha/prediction/*` | n/a | none |
| 22 | TradFi CFDs (MT5) | other (CFD) | NOT in V5 (MetaTrader 5 only) | n/a | none |

Non-trading products are in section 5.

## 4. Product details

Common to every V5 order category unless stated (DOC:v5/order/create-order):
`POST /v5/order/create` (category spot, linear, inverse, option), `/v5/order/amend`, `/v5/order/cancel`,
`/v5/order/cancel-all` (by symbol, baseCoin or settleCoin), `/v5/order/create-batch` / `amend-batch` / `cancel-batch`
(max 20 linear, 20 inverse, 10 spot, 5 option per request, DOC:v5/order/batch-place), `/v5/order/pre-check` (IMR/MMR
impact; CM and PM only, DOC:v5/order/pre-check-order); reads `GET /v5/order/realtime`, `/v5/order/history`,
`/v5/execution/list`. The acknowledgement is ASYNCHRONOUS: "This request is asynchronous so please use the websocket to
confirm the order status." `orderType` Market or Limit; Market is turned into an IOC limit within a slippage band;
`timeInForce` GTC, IOC, FOK, PostOnly, RPI (RPI = market makers' post-only orders matched only against Web/App orders;
`rpiTakerAccess` lets a taker match RPI quotes). `orderLinkId` ≤ 36 characters, unique; REQUIRED for options. Open-order
caps: perps and futures 500 active per symbol plus 10 conditional per symbol; spot 500 in total with at most 30 TP/SL and
30 conditional per symbol; options 50 per coin. Bybit monitors a daily per-user order count (main plus sub-accounts) with an
unpublished upper limit. WebSocket order entry `wss://stream.bybit.com/v5/trade` supports spot, linear, inverse and
options but not demo and not spread (DOC:v5/websocket/trade/guideline).

Public market data, REST (all keyless; DOC:v5/market/*): `/v5/market/time`, `instruments-info`, `tickers`, `orderbook`,
`rpi_orderbook`, `full_orderbook` (spot and futures), `kline`, `mark-price-kline`, `index-price-kline`,
`premium-index-price-kline`, `recent-trade`, `funding/history`, `open-interest`, `historical-volatility` (options),
`insurance`, `risk-limit`, `delivery-price`, `new-delivery-price` (options), `account-ratio`, `index-price-components`,
`price-limit`, `adlAlert`, `fee-group-info`, `instrument-summary` (2026-10-14), `option-base-coins` (2026-09-22);
`/v5/system/status`; `/v5/announcements/index`.
Public WebSocket per category: `wss://stream.bybit.com/v5/public/{spot|linear|inverse|option|spread|rfq|event}`; topics
`orderbook.{depth}.{symbol}` (linear, inverse, spot depths 1/50/200/1000 at 10/20/100/200 ms; option 25/100),
`orderbook.full.{symbol}`, `tickers.{symbol}` (derivatives and options 100 ms, spot 50 ms), `publicTrade.{symbol}` (options
by baseCoin), `kline.{interval}.{symbol}`, `allLiquidation.{symbol}`, insurance pool, ADL alert, order-price-limit, RPI book
(DOC:v5/ws/connect, DOC:v5/websocket/public/orderbook, …/ticker, …/trade).
Private WebSocket `wss://stream.bybit.com/v5/private`: `order`, `execution`, `execution.fast`, `position`, `wallet`,
`greeks` (options), `dcp`, `strategy`, `spread.order`, `spread.execution`; per-category variants such as `order.spot`,
`position.linear` (DOC:v5/websocket/private/*). Positions `GET /v5/position/list` (linear, inverse, option); account
`GET /v5/account/wallet-balance` (accountType UNIFIED), `/v5/account/fee-rate`, `/v5/account/transaction-log`,
`/v5/account/instruments-info` (per-account instrument view) (DOC:v5/position, DOC:v5/account/*).

### 4.1 Spot (kind spot) — trading product

- What: crypto/crypto and crypto/fiat order-book pairs; plus xStocks (tokenized stocks, `symbolType=xstocks`, e.g.
  NVDAXUSDT, AAPLXUSDT; `xstockMultiplier`), tokenized gold XAUTUSDT (empty symbolType), "adventure" zone pairs, mStocks
  (`symbolType=mstocks`) (DOC:v5/market/instrument, DOC:v5/enum, DOC:v5/tradfi-integration). LIVE: 527 pairs; quote coins
  USDT 375+11 xstocks+3 adventure, USDC 82, EUR 18, BTC 7, BRL 5, USD1 4, AED 4, PLN 3, TRY 3, RLUSD 3, USD 3, USDE 3, ETH,
  SOL, XUSD 1 each; 9 pairs `stTag=1`; no mstocks pair was listed.
- API: instruments `GET /v5/market/instruments-info?category=spot` (no pagination); orders as above with `category=spot`;
  WS public `/v5/public/spot` (at most 10 args per subscribe request on spot, DOC:v5/ws/connect); FIX 4.4 also exists but
  for spot only and aimed at institutions (`fix-oe.bybit.com:9000`, DOC:fix-api/guide).
- Margin and settlement: fully funded; settles immediately into base/quote coin in the UNIFIED wallet; available in all
  three margin modes; fee currency rule in DOC:v5/enum ("Spot Fee Currency Instruction").
- Order types: Limit, Market (market buy is by quote value by default; `marketUnit` baseCoin/quoteCoin), GTC/IOC/FOK/PostOnly;
  `orderFilter` Order, `tpslOrder` (assets reserved before trigger), `StopOrder` (conditional, reserved after trigger);
  TP/SL attached to limit orders, market or limit TP/SL; stopOrderType also lists OcoOrder and BidirectionalTpslOrder;
  `slippageToleranceType` for market orders; price limit rule from `riskParameters` (DOC:v5/order/create-order, DOC:v5/enum,
  DOC:v5/account/set-price-limit). Rate: create 20/s, amend 10/s, cancel 20/s per UID (DOC:v5/rate-limit).
- Plans: NONE. PLAN-MV law 5 "No spot orders, ever" (now superseded by the user, 2026-10-23); PLAN-SI 4.6 "Refused by name,
  everywhere: every spot path or category"; PLAN-SI Bybit row allows `category linear only`.

### 4.2 Spot margin trading in UTA (kind margin) — trading product

- What: spot orders with borrowed funds; `isLeverage=1` on `POST /v5/order/create`, category spot (DOC:v5/order/create-order).
  Pair eligibility `marginTrading` none / both / utaOnly / normalSpotOnly (DOC:v5/enum); LIVE 306 of 527 pairs utaOnly.
- API: `POST /v5/spot-margin-trade/switch-mode` (on/off), `POST /v5/spot-margin-trade/set-leverage` (2-10, per currency),
  `GET /v5/spot-margin-trade/state`, `GET /v5/spot-margin-trade/data` (VIP margin data, keyless), `position-tiers`,
  `max-borrowable`, `coinstate`, `repayment-available-amount`, auto-repay mode, fixed-rate borrow
  (`POST /v5/spot-margin-trade/fixedborrow`, 7-180 days), liability info; `GET /v5/order/spot-borrow-check`; manual borrow and
  repay `POST /v5/account/borrow`, `/v5/account/repay`, `/v5/account/no-convert-repay` (DOC:v5/spot-margin-uta/*,
  DOC:v5/order/spot-borrow-quota, DOC:v5/account/borrow, DOC:v5/account/repay).
- Prerequisite that only the human can do: "Your account needs to activate spot margin first; i.e., you must have finished
  the quiz on web / app" (DOC:v5/spot-margin-uta/switch-mode).
- Margin and settlement: Cross or Portfolio margin only, NOT Isolated (HC:FAQ-Spot-Margin-Trading; error 182021 "Cannot
  enable spot margin while in isolated margin mode", CHANGELOG 2023-08-24). Up to 10x, set per ASSET not per pair; manual and
  auto borrow both always on; interest hourly, charged at 5 minutes past each hour; a resting limit order can borrow (and
  pay interest) before it fills; over 100% of the borrow limit → penalty interest; ≥ 24 h at 100% or 200% at any time →
  forced auto-repayment; account-level liquidation at MMR 100% (HC:FAQ-Spot-Margin-Trading,
  HC:Introduction-to-Bybit-Unified-Trading-Account).
- Order types: as spot. Rate limits: toggle and set-leverage 5/s; reads 50/s; fixed-rate borrow 1/s (DOC:v5/rate-limit).
- Plans: NONE.

### 4.3 USDT perpetual, crypto (kind perpetual-linear) — trading product

- What: USDT-margined, USDT-settled perpetual contracts (`contractType=LinearPerpetual`, settleCoin USDT, symbolType "" or
  innovation); symbol `BTCUSDT`, suffix multipliers such as SHIB1000USDT (PLAN-MV K8) (DOC:v5/enum,
  HC:Introduction-to-USDT-Perpetual-Expiry-Contract). LIVE: 407 plain + 115 innovation; 50 linear symbols tagged ST
  (`tags` field added 2026-09-29); max leverage up to 150 (BTCUSDT 150x, minOrderQty 0.001, qtyStep 0.001,
  minNotionalValue 5, maxMktOrderQty 150); all linear symbols `unifiedMarginTrade=true`; copyTrading both 758 / none 152.
- API: instruments `GET /v5/market/instruments-info?category=linear` (500 per page by default, cursor; more than 500 linear
  symbols exist); tickers, orderbook, funding history, risk-limit, open interest; WS `/v5/public/linear`; positions
  `GET /v5/position/list?category=linear&settleCoin=USDT`; settings `POST /v5/position/set-leverage`,
  `/v5/position/switch-mode`, `/v5/position/trading-stop`, `/v5/position/set-auto-add-margin`, `/v5/position/add-margin`,
  `/v5/position/confirm-pending-mmr`; account `GET /v5/account/wallet-balance`, `/v5/account/fee-rate`,
  `/v5/account/transaction-log` (type SETTLEMENT = funding) (DOC:v5/market/instrument, DOC:v5/position/*, DOC:v5/enum).
- Margin and settlement: IM (single asset USDT), CM or PM (any collateral valued in USD; auto-borrow if equity goes
  negative). Funding: interval per symbol (`fundingInterval` minutes; LIVE among 870 linear perpetuals: 448 at 480 min,
  418 at 240 min, 4 at 60 min); formula clamp[P + clamp(I − P, ±0.05%), cap] with I = 0.03%/(24/interval); cap = ±min((IMR −
  MMR) × 0.75, MMR) of the lowest tier; when the rate hits the cap at settlement the frequency switches to hourly "without
  separate announcements" (HC:Introduction-to-Funding-Rate). Tiered risk limit (dynamic leverage); liquidation by mark
  price (IM) or account MMR 100% (CM/PM); ADL; delisting closes positions with a 0.05% fee
  (HC:FAQ-USDT-Perpetual-and-Expiry-Contracts, HC:Perpetual-Futures-Contract-Fees-Explained). Position modes one-way and
  hedge (DOC:v5/position/position-mode).
- Order types: Limit, Market, GTC/IOC/FOK/PostOnly; conditional (`triggerPrice`, `triggerDirection` 1 up / 2 down,
  `triggerBy` LastPrice / IndexPrice / MarkPrice) that reserves NO margin and is cancelled at trigger if margin is short;
  attached TP/SL (`tpslMode` Full = market only, Partial = limit allowed); position TP/SL/trailing via trading-stop;
  `reduceOnly`, `closeOnTrigger`; `smpType`; BBO orders (`bboSideType` Queue/Counterparty, `bboLevel` 1-5); slippage
  tolerance for market orders; qty "0" with reduceOnly+closeOnTrigger closes up to the max order size
  (DOC:v5/order/create-order). Rates per UID: create, amend, cancel 10/s each; cancel-all 10/s; reads 50/s; set-leverage and
  trading-stop 10/s (DOC:v5/rate-limit).
- Plans: DESIGNED in PLAN-MV (MV0 types and segment `ContractVenue.BYBIT_LINEAR`; MV2 coin map and key verdict; MV5 signer and
  stream routes; MV6 book sync; MV7 public read adapter, admit LinearPerpetual + USDT + Trading, not PreLaunch, exclude USDC
  perpetuals and LinearFutures, innovation allowed, ST refused for entries; MV9 signing and key/account reads; MV11/MV16
  FakeBybit; MV13 announcements; MV17 trade face: entry Limit+IOC, PostOnly after drill, protective stop Market + triggerPrice
  + triggerBy MarkPrice + reduceOnly + closeOnTrigger, trailing via trading-stop, smpType, set-leverage buy = sell; MV19
  private streams; MV20 venue profile; MV21 composition; MV22 connect and the one-time mode write while flat: switch-mode 0 and
  set-margin-mode ISOLATED_MARGIN; MV25-MV29 routing, scout, history, portal, launch). PLAN-SI 4.6 Bybit allow-list rows
  (`category linear only`, Limit for risk-increasing, Market only reduce-only, triggerBy MarkPrice for stops, set-leverage ≤ 50
  flat-only, switch-mode 0 and ISOLATED_MARGIN flat-only). REPO: only `src/trader_domain/venues.py` (VenueId.BYBIT,
  ContractVenue.BYBIT_LINEAR, MarginModel.BYBIT_LINEAR), `venue_liquidation.py` and an empty `src/trader/adapters/bybit/`.

### 4.4 TradFi perpetuals (stocks, ETFs, commodities, forex) and RWA gold perpetuals (kind perpetual-linear) — trading product

- What: USDT-settled perpetuals on traditional assets, `category=linear` with `symbolType` stock (TSLAUSDT), ETF
  (QQQUSDT), commodity (XAUUSDT, XAGUSDT, CLUSDT, BZUSDT), forex (EURUSDUSDT); tokenized-gold perps XAUTUSDT, PAXGUSDT have an
  EMPTY symbolType (DOC:v5/tradfi-integration). Fields `fullName`, `marketRegion` (US, CN, HK, KR), `underlyingTicker`
  (DOC:v5/market/instrument). LIVE: 216 stock, 57 ETF, 4 commodity, 3 forex.
- API: same as 4.3 (`category=linear`), instrument discovery by symbolType (one per request), index components
  `GET /v5/market/index-price-components`. The master account must first sign a trading agreement (metals; stock perps share
  it; crude oil separate) on the Web UI or by `POST /v5/user/agreement`, and "The API key must have at least one of the
  following permissions: Account Transfer, Subaccount Transfer, or Withdrawal" — so for our no-transfer key this is a HUMAN
  act on the website (DOC:v5/tradfi-integration).
- Margin and settlement: as USDT perpetuals; "During weekends, some symbols may be subject to position risk control, and
  only reduce-only orders are allowed"; reduced liquidity outside the underlying's hours; stock splits settle and reopen
  positions (`execType` ForwardSplitSettle/Open, ReverseSplitSettle/Open, CHANGELOG 2026-10-13); dividends (transaction-log
  type DIVIDEND_SETTLEMENT, CHANGELOG 2026-08-11); during a split the status stays Trading while trading is suspended; index
  from weighted vendors/CEX/DEX oracles with stale feeds excluded when the market is closed; commodity indices roll their
  futures reference (DOC:v5/tradfi-integration, DOC:v5/market/instrument). Fee group G9 TradFi (DOC:v5/enum).
- Order types: as 4.3.
- Plans: watched and recorded only. PLAN-MV Q1 "Crypto only on Bybit and OKX; the others are watched and recorded"; MV2 maps
  stock, ETF, commodity, forex to family UNKNOWN (not tradable).

### 4.5 Pre-market perpetuals (kind perpetual-linear) — trading product

- What: perpetuals listed before the token (or company IPO) trades elsewhere: `status=PreLaunch`, `isPreListing=true`,
  `preListingInfo` (curAuctionPhase NotStarted, CallAuction, CallAuctionNoCancel, CrossMatching, ContinuousTrading, Finished;
  phase times; auction fee info; `skipCallAuction`) (DOC:v5/market/instrument, DOC:v5/enum). Pre-IPO: `symbolType=stock` +
  `status=PreLaunch` (OPENAIUSDT, ANTHROPICUSDT, MOONSHOTUSDT) (DOC:v5/tradfi-integration). LIVE: 6 (ANTHROPICUSDT,
  MOONSHOTUSDT, OPENAIUSDT, OURAUSDT, POLYMARKETUSDT as stock; BPUSDT crypto), all in ContinuousTrading.
- API: `category=linear` (default instrument queries omit PreLaunch; pass `status=PreLaunch`); orders as 4.3 with phase
  limits: call auction only GTC Limit, no TP/SL, no conditional, no amend; second phase no cancel; cross-matching no actions
  (DOC:v5/enum curAuctionPhase; errors 110095, 110097, 110099, 110100 in CHANGELOG).
- Margin and settlement: UTA only; Isolated or Cross only, NOT Portfolio; not available in demo trading; price band ±5% of
  last price; funding 0 during the call auction and fixed 0.005% every 4 h during continuous trading; an auction with fewer
  than 10 orders on either side fails and the contract is delisted; conversion to a standard perpetual "is not guaranteed"
  (HC:FAQ-Pre-Market-Perpetual, HC:Introduction-to-Funding-Rate, HC:Introduction-to-Pre-Market-Perpetual).
- Plans: EXCLUDED (PLAN-MV MV7 admits only non-PreLaunch; mutation M7-1 "PreLaunch admitted"; routing E2 "not pre-listing").

### 4.6 USDC perpetuals (kind perpetual-linear) — trading product

- What: USDC-margined and settled perpetuals, symbols `BTCPERP`, `ETHPERP`, `1000PEPEPERP` (DOC:v5/enum; LIVE 68).
- API: `category=linear`; positions `GET /v5/position/list?category=linear&settleCoin=USDC`; USDC session settlement records
  `GET /v5/asset/settlement-record` (DOC:v5/asset/settlement).
- Margin and settlement: IM (USDC only) or CM/PM; funding plus an 8-hour SESSION settlement of realised P&L at the session
  price (`sessionAvgPrice`; transaction-log SETTLEMENT = "USDC Perp funding settlement + USDC 8-hour session settlement")
  (DOC:v5/enum, DOC:v5/position). Hedge mode supported since 2026-08-06 (CHANGELOG; DOC:v5/position/position-mode).
- Key permission: the doc labels the `Options` group "Permission of USDC Contract. It supports trade option and USDC
  perpetual" (DOC:v5/user/apikey-info).
- Plans: EXCLUDED (MV7 "exclude: USDC perpetuals").

### 4.7 USDT dated futures (kind dated-future) — trading product

- What: `contractType=LinearFutures`, symbol `BTCUSDT-25DEC26`; tenors: BTC and ETH current/next/third week, current/next
  month, current/next quarter; other pairs weekly to current month; listed and settled Fridays 08:00 UTC
  (HC:Introduction-to-USDT-Perpetual-Expiry-Contract). LIVE 40: BTC and ETH up to 24SEP27; DOGE, HYPE, MNT, SOL, XAUT, XRP
  weekly to monthly. New status `PendingOpen` (cannot trade until Trading) since 2026-09-01 (CHANGELOG).
- API: `category=linear`; delivery price `GET /v5/market/delivery-price`; delivery records `GET /v5/asset/delivery-record`
  (DOC:v5/market/delivery-price, DOC:v5/asset/delivery).
- Margin and settlement: USDT; settled at 08:00 UTC at the average index price of the last 30 minutes; within 30 minutes of
  delivery the mark price becomes the estimated delivery price (HC:Introduction-to-USDT-Perpetual-Expiry-Contract;
  HC:Mark-Price-Calculation-Perpetual-Expiry-Contracts: "Within 30 minutes of delivery, the mark price is set to the estimated
  delivery price"). Settlement fee CONFLICT: "For USDT Expiry
  Contracts, no settlement fee will be charged" (HC:Perpetual-Futures-Contract-Fees-Explained) versus "a 0.05% settlement
  fee" (HC:FAQ-USDT-Perpetual-and-Expiry-Contracts) — UNVERIFIED; `deliveryFeeRate` in instruments-info is the machine source.
  Hedge mode supported (DOC:v5/position/position-mode).
- Plans: EXCLUDED (MV7 "exclude ... LinearFutures"); PLAN-MV's E2 eligibility already names "outside any delivery cutoff".

### 4.8 USDC dated futures (kind dated-future) — trading product per the docs, none live

- Docs still describe "USDC Futures: BTC-24MAR23" and PM covers them (DOC:v5/enum, DOC:v5/intro). LIVE: no linear USDC
  LinearFutures listed on 2026-10-23. Status (discontinued or temporarily empty) UNVERIFIED.
- Plans: none.

### 4.9 Inverse perpetuals (kind perpetual-inverse) — trading product

- What: coin-margined, coin-settled perpetuals `BTCUSD`, `ETHUSD` (DOC:v5/enum). LIVE 22 (AAVE, ADA, APT, AVAX, BCH, BTC,
  DOGE, DOT, ETC, ETH, FIL, HYPE, LINK, LTC, MNT, NEAR, OP, SOL, SUI, UNI, XLM, XRP).
- API: `category=inverse`; WS `/v5/public/inverse`; positions `GET /v5/position/list?category=inverse`.
- Margin and settlement: margin and P&L in the coin ("dual exposure": collateral and position both move with price)
  (HC:FAQ-USDT-Perpetual-and-Expiry-Contracts); in UTA 2.0 inside the unified wallet; in UTA 1.0 a separate CONTRACT wallet
  needing transfers (DOC:v5/acct-mode). IM = single asset (the coin); CM/PM = inverse settlement coins become collateral.
  Funding as perps. Pre-check is not supported for inverse in Cross mode (DOC:v5/order/pre-check-order).
- Order types: as 4.3; position-mode CONFLICT: DOC:v5/acct-mode says inverse in UTA 2.0 is one-way only, DOC:v5/position/position-mode
  and CHANGELOG 2026-08-06 say inverse perpetual and inverse futures now support hedge mode — newer page taken as current,
  UNVERIFIED.
- Plans: NONE. (PLAN-SI's leverage bound G7 is already written to cover inverse longs, the strictest case.)

### 4.10 Inverse quarterly futures (kind dated-future) — trading product

- What: `BTCUSDH27` (H, M, U, Z = quarter months) (DOC:v5/enum). LIVE: BTCUSDZ26, BTCUSDH27, ETHUSDZ26, ETHUSDH27.
- Margin and settlement: coin; held positions settled automatically on the settlement date with a 0.05% settlement fee (the
  help-center example settles at 08:00:00 UTC) (HC:Perpetual-Futures-Contract-Fees-Explained); execType Settle
  (DOC:v5/enum); delivery records via `GET /v5/asset/delivery-record?category=inverse` (DOC:v5/asset/delivery).
- Plans: NONE.

### 4.11 Crypto options, USDT-settled (kind option) — trading product

- What: European, cash-settled options; symbols `BTC-13FEB25-89000-P-USDT` (USDT option) and the older
  `ETH-28FEB25-2800-C` form for USDC options (DOC:v5/enum). "Bybit supports USDT Options, and the contracts will be settled in
  USDT" (HC:Bybit-Option-Fees-Explained). LIVE: every listed option is settleCoin USDT; crypto bases BTC (720 trading), ETH
  (626), HYPE (352), MNT (348), SOL (338), XRP (298), DOGE (274) and tokenized gold XAUT (418; underlyingType 0). BTC expiries
  LIVE: daily (23, 24, 25 Oct), weekly, monthly, quarterly to 24SEP27, all at 08:00 UTC. No USDC option is listed; whether USDC
  options are discontinued is UNVERIFIED (docs still allow `settleCoin` USDT or USDC on options cancel-all and delivery-price).
- API: `GET /v5/market/instruments-info?category=option&baseCoin=All` (cursor; default returns BTC only), `/v5/market/tickers`
  (mark price, mark IV, greeks), `/v5/market/historical-volatility`, `/v5/market/delivery-price`, `/v5/market/new-delivery-price`,
  `/v5/market/option-base-coins`; WS `/v5/public/option` (up to 2000 args per connection); positions `GET /v5/position/list?category=option`
  (delta, gamma, vega, theta); `GET /v5/asset/coin-greeks`, `GET /v5/account/option-asset-info`, `GET /v5/position/get-closed-positions`
  (6 months); private topic `greeks`; MMP `POST /v5/account/mmp-modify`, `mmp-reset`, `GET /v5/account/mmp-state` (market makers
  apply by e-mail) (DOC:v5/market/*, DOC:v5/position/close-position, DOC:v5/account/set-mmp).
- Margin and settlement: Cross or Portfolio margin only (not Isolated); buyers pay premium, sellers post margin; automatic
  exercise of in-the-money options at expiry, cash-settled in USDT; settlement price = 30-minute TWAP of the index before
  08:00 UTC (estimated delivery price computed 07:30-08:00 UTC); trading fee 0.02% maker / 0.03% taker of index, capped at 7% of
  the option price; delivery fee 0.015% (BTC, ETH) or 0.02% (SOL, MNT, XRP, DOGE), capped at 12.5% of option value; daily options
  have no delivery fee (HC:Bybit-Option-Fees-Explained, HC:FAQ-PerpOptions,
  HC:Differences-Between-the-Margin-Modes-Under-the-Unified-Trading-Account). Order caps 50 open per coin.
- Order types: Limit and Market (with slippage tolerance), `orderIv` (price by implied volatility), `reduceOnly`, full-size
  market TP/SL, `StopOrder` filter, `mmp`, `smpType`; `orderLinkId` required. Rates: create, amend, cancel 10/s; cancel-all 1/s;
  batch 5 per request (reduced 2026-08-25) (DOC:v5/order/create-order, DOC:v5/rate-limit, CHANGELOG 2026-08-25).
- Plans: NONE.

### 4.12 PerpOptions (options on TradFi perpetuals) (kind option) — trading product

- What: "options contracts written on Bybit's TradFi perpetual contracts" on equities, indices and ETFs, USDT-settled, 24/7
  (HC:FAQ-PerpOptions). Discovery: `GET /v5/market/option-base-coins?underlyingType=2`, then instruments-info by baseCoin
  (DOC:v5/tradfi-integration, DOC:v5/market/option-base-coins). LIVE bases: TSLA, NVDA, QQQ, SPCX, MU, SNDK, SOXL, SKHY
  (about 4,600 symbols with Delivering ones); TSLA expiries LIVE at 20:00 UTC (until 30 Oct) then 21:00 UTC. Launched about
  2026-09-22 (LEARN:options/what-are-perp-options-bybit).
- Margin and settlement: European; cash-settled in USDT at expiry; settlement 20:00 UTC (EDT) / 21:00 UTC (EST) at the 30-minute
  TWAP of the underlying index; contract multiplier 1, minimum 1 contract, no fractions; expiries next-day, 3-day, 4-day, weekly,
  next week, tri-weekly, monthly, skipping underlying holidays; Cross and Portfolio margin; naked selling allowed; splits adjust
  strike and quantity; special dividends adjust; delisting settles early; symbol names can change after corporate actions, so map
  by `symbolId` (HC:FAQ-PerpOptions, DOC:v5/market/instrument).
- Order types and rates: as 4.11.
- Plans: NONE.

### 4.13 Spread trading (kind spread) — trading product

- What: exchange-listed two-leg combinations traded as one instrument; `contractType` FundingRateArb (perpetual and spot),
  CarryTrade (futures and spot), FutureSpread (two expiries), PerpBasis (futures and perpetual); legs are LinearPerpetual,
  LinearFutures or Spot; symbol `SOLUSDT_SOL/USDT` (DOC:v5/spread/market/instrument). LIVE 105 combos, all USDT: 3 funding-arb,
  20 carry, 62 calendar, 20 perp-basis.
- API: `GET /v5/spread/instrument`, `/v5/spread/orderbook`, `/v5/spread/tickers`, `/v5/spread/recent-trade`;
  `POST /v5/spread/order/create`, `/amend`, `/cancel`, `/cancel-all`; `GET /v5/spread/order/realtime`, order history, trade
  history, `GET /v5/spread/max-qty`; WS public `/v5/public/spread` (`orderbook.25.<combo>`, ticker, trade), private
  `spread.order`, `spread.execution` on `/v5/private`; NOT on WS order entry (DOC:v5/spread/*, DOC:v5/ws/connect).
- Margin and settlement: executed in the UTA; each fill creates real leg executions (`execType` FutureSpread, `createType`
  CreateByFutureSpread), so a spot leg creates spot holdings and the perp/futures leg a normal position; legs can be cancelled
  by rebalance when a leg price leaves its band (`cancelType` CancelByRebalance) (DOC:v5/enum). Which margin modes allow spread
  orders: UNVERIFIED.
- Order types: Limit, Market; GTC, IOC, FOK, PostOnly; `orderLinkId` ≤ 45; at most 50 open orders per account; asynchronous
  ack (DOC:v5/spread/trade/create-order). Rates: create, amend, cancel 20/s; cancel-all 5/s; reads 50/s (DOC:v5/rate-limit).
- Plans: NONE (PLAN-SI default-deny for writes; its refused list names OKX "sprd", not Bybit "spread").

### 4.14 RFQ / block trading (kind other) — trading product

- What: request-for-quote block trades, multi-leg (spot, linear, option; same base and settle coin), optional delta-hedge leg on
  linear perpetual or delivery futures, anonymous mode; quotes from liquidity providers; public block-trade tape
  (DOC:v5/rfq/basic-workflow, DOC:v5/rfq/trade/create-rfq, CHANGELOG 2026-07-30).
- API: `POST /v5/rfq/create-rfq`, `cancel-rfq`, `cancel-all-rfq`, `create-quote`, `cancel-quote`, `cancel-all-quotes`,
  `execute-quote`, `accept-other-quote`; reads rfq-config, RFQ lists, quote lists, trade list, public trades; WS
  `/v5/public/rfq` and private topics `rfq.open.rfqs`, `rfq.open.quotes`, `rfq.open.trades`, `rfq.open.public.trades`.
- Margin and settlement: "Only supports UTA2.0 accounts; Only supports full position and combined margin mode; Not supported by
  demo users"; no inquiry in the last 30 minutes before a contract settles (DOC:v5/rfq/trade/create-rfq). Key group BlockTrade
  ("Not applicable to subaccount") (DOC:v5/user/apikey-info).
- Rates: 50/s per endpoint (DOC:v5/rate-limit).
- Plans: NONE.

### 4.15 Strategy orders: TWAP, Chase, Iceberg, POV (kind other: execution algorithm) — places real trades

- What: server-side execution algorithms over existing markets; `category` UTA_SPOT, UTA_USDT, UTA_USDC, UTA_INVERSE,
  UTA_INVERSE_FUTURE, UTA_USDT_FUTURE (no options); TWAP 5 min-24 h, at most 30 concurrent; Chase limit (post-only, re-priced
  every second); Iceberg (≤ 200 sub-orders); POV (participation 1-100%); `reduceOnly`, `positionIdx`, `leverageType` 1 = borrow
  to trade on spot (DOC:v5/strategy/create-strategy, CHANGELOG 2026-09-23).
- API: `POST /v5/strategy/create`, `POST /v5/strategy/stop`, `GET /v5/strategy/list`, `GET /v5/strategy/order-list`; private
  topic `strategy`. Rates: create and stop 100/s, reads 200/s (DOC:v5/rate-limit). Child orders carry createType CreateByTWAP,
  CreateByIceBerg, CreateByChaseOrder (DOC:v5/enum).
- Plans: NONE. Note for recon: child orders are not sent by our engine, so foreign-order detection must know these createTypes.

### 4.16 Convert (kind other: quote-based coin swap) — trading product

- What: instant coin-to-coin conversion at a quoted rate, from the Unified (`eb_convert_uta`) or Funding (`eb_convert_funding`)
  account (DOC:v5/enum, DOC:v5/asset/convert/guideline).
- API: `GET /v5/asset/exchange/query-coin-list`, `POST /v5/asset/exchange/quote-apply`, `POST /v5/asset/exchange/convert-execute`,
  `GET /v5/asset/exchange/convert-result-query`, `GET /v5/asset/exchange/query-convert-history`; key group "Exchange"; quote valid
  15 s; rejected if the confirm rate differs by more than 0.5% (32024); asynchronous (DOC:v5/asset/convert/guideline). Also small-
  balance convert (`/v5/asset/covert/*`) and fiat convert (`/v5/fiat/*`, fiat on/off-ramp, listed with non-trading products).
- Plans: NONE; PLAN-SI refuses every path containing "convert" (and "asset").

### 4.17 Leveraged tokens (kind other: spot token) — trading product, largely wound down

- API: `GET /v5/spot-lever-token/info`, `/reference`, `POST /v5/spot-lever-token/purchase`, `/redeem`, order record
  (DOC:v5/lt/purchase, DOC:v5/lt/leverage-token-info). CHANGELOG (2025-07 entry): "BTC and ETH leveraged tokens are delisted, and
  the API service will be terminated on 4 July, 2025". Whether any leveraged token or the API remains live: UNVERIFIED.
- Plans: NONE.

### 4.18 Event contracts — "Bybit Odds" (kind other: fixed-payout price-view contracts) — trading product, API for market makers only

- What: USDT contracts paying a fixed payout ratio if a price outcome happens: Up_Down (5- and 15-minute personal countdowns),
  Target (above/below a price), Range (in/out), BTC and ETH, 5 minutes to 7 days (DOC:v5/event/market/instrument-info,
  LEARN:derivatives/what-is-bybit-odds). LIVE 172 trading instruments (140 Target, 24 Range, 8 Up_Down).
- API: launched 2026-09-02 (CHANGELOG); "Only market makers are permitted to call the Event Contract OpenAPI endpoints ... Public
  access may be considered in the future" (DOC:v5/event/introduction). Endpoints `/v5/event/instruments-info`, `/v5/event/orderbook`,
  `POST /v5/event/quotes`, cancel quote, open orders, order list, positions, settlements; WS `/v5/public/event` and private
  position, execution, order.
- Settlement: Target and Range at the arithmetic mean of the index sampled every second in the 30 minutes before 08:00 UTC; Up/Down
  at the live index when the countdown ends; a tie loses (LEARN:derivatives/what-is-bybit-odds); transaction-log type DELIVERY
  (DOC:v5/enum).
- Plans: NONE. Not reachable by a retail API key today.

### 4.19 Direct US stocks (RWA) and mStocks (kind other: equities) — trading product, API for market makers only

- `POST /v5/rwa/stocks/order` (BUY quoted in USDC notional, SELL in shares; MARKET, LIMIT, STOP, STOP_LIMIT; DAY, GTC, IOC; RTH or
  24H session), positions, market session, convert MINT/REDEEM between underlying shares and mStocks tokens; "This endpoint is only
  available for Market Maker" (DOC:v5/stocks/place-order, DOC:v5/stocks/positions, DOC:v5/stocks/convert-submit,
  DOC:v5/stocks/market-session, DOC:v5/enum stocks-*).
- Plans: NONE. Not reachable by a retail key.

### 4.20 Alpha trade and Alpha prediction market (kind other) — trading products with mandatory human confirmation

- Alpha trade: buy/redeem ON-CHAIN DEX tokens with USDT/USDC through Bybit (`POST /v5/alpha/trade/quote`, `/purchase`, `/redeem`,
  order list, asset list), separate Alpha account, on-chain confirmation 10-60 s; the doc says "Must display quote details to the
  user and obtain explicit confirmation before calling this endpoint" (DOC:v5/alpha/trade/trade-purchase,
  DOC:v5/alpha/trade/trade-quote). This is an on-chain swap: likely inside the user's "no DeFi" exclusion — decision needed.
- Alpha prediction: buy/sell outcome tokens of events (enum names a FIFA 2026 market), USDC, FOK only in phase 1; same
  explicit-confirmation rule (DOC:v5/alpha/prediction/buy, DOC:v5/enum prediction*). Added 2026-07-02 (CHANGELOG).
- Alpha LP (liquidity provision staking) is an earn-type product (section 5).
- Plans: NONE. Both conflict with autonomous trading by Bybit's own doc text.

### 4.21 TradFi CFDs on MT5 (kind other: CFD) — trading product, NOT in V5

- "TradFi CFD products use MetaTrader 5 (MT5) and are not supported by the V5 API" (metals, stocks, indices, forex,
  commodities; e.g. XAUUSD.s) (DOC:v5/tradfi-integration); separate TradFi account (DOC:v5/enum assetAccountType).
- Plans: NONE. Outside any V5 integration; would need MT5 tooling.

## 5. Non-trading products (trading_product = false), one line each

| Product | One line | Source |
|---|---|---|
| Copy trading | A master trader's account trades USDT perpetuals with the normal V5 order endpoint ("Contract - Orders & Positions" permission); followers copy | DOC:v5/copytrade |
| Trading bots | Spot grid, futures grid, DCA, futures martingale, futures combo bots created via `/v5/grid/*`, `/v5/fgridbot/*`, `/v5/dca/*`, `/v5/fmartingalebot/*`, `/v5/fcombobot/*`, separate TradingBot account | DOC:v5/bot/*, DOC:v5/rate-limit |
| Earn | Flexible and fixed savings, Easy Earn on-chain, BYUSDT, hold-to-earn, airdrop; key group Earn | DOC:v5/finance/earn/* |
| Advanced Earn | Dual Asset, Double Win, Smart Leverage, Discount Buy, Liquidity Mining (structured products with quotes) | DOC:v5/finance/advanced-earn/* |
| RWA funds | Real-world-asset investment products (place order, NAV) | DOC:v5/finance/rwa/* |
| Private Wealth Management | Investment plans and funds | DOC:v5/finance/pwm/* |
| Spot-X | Launchpool, Puzzle, Token Splash campaign listings | DOC:v5/finance/spot-x/* |
| Crypto loans (legacy, flexible, fixed) | Collateralised loans paid to the Funding wallet; NOTE their doc permission is "Spot trade" | DOC:v5/crypto-loan/repay, DOC:v5/new-crypto-loan/flexible/borrow |
| Institutional loans (OTC) | LTV-based loans for institutions | DOC:v5/otc/loan-info |
| Alpha LP | Liquidity-pool staking of on-chain tokens | DOC:v5/alpha/lp/stake |
| P2P | Separate P2P API (ads, orders, chat) | https://bybit-exchange.github.io/docs/p2p/guide |
| Fiat convert | Fiat ⇄ crypto quote conversion (`/v5/fiat/*`) | DOC:v5/asset/fiat-convert/quote-apply |
| Bybit Card, Bybit Pay | Card points/records; Bybit Pay API | DOC:v5/bybit-card/*, https://bybit-exchange.github.io/pay-docs |
| Broker, affiliate, referral | Broker earnings and rate limits, affiliate users | DOC:v5/broker/*, DOC:v5/affiliate/* |
| Tax API, file upload, on-chain monitoring appeals | Reports and compliance | DOC:v5/tax/*, DOC:v5/tm-onchain/* |
| Move position | Block move of positions between own UIDs (no fee) — a tool, not a market | DOC:v5/position/move-position |
| NFT | Deprecated (permission always []) | DOC:v5/user/apikey-info |

## 6. API: hosts, signing, order-entry channels

- REST: `https://api.bybit.com` and `https://api.bytick.com` (both mainnet), testnet `https://api-testnet.bybit.com`, demo
  `https://api-demo.bybit.com` (DOC:v5/guide, DOC:v5/demo). (Regional hosts exist; not researched by instruction.)
- Signing: HMAC-SHA256 (system-generated key, lower-case hex) or RSA-SHA256 (self-generated key, only the public key goes to
  Bybit, base64); headers X-BAPI-API-KEY, X-BAPI-TIMESTAMP, X-BAPI-SIGN, X-BAPI-RECV-WINDOW (default 5000); payload
  timestamp+key+recv_window+query or JSON body; rule `server_time − recv_window ≤ timestamp < server_time + 1000`
  (DOC:v5/guide). WS auth `{"op":"auth","args":[key, expires, sign("GET/realtime"+expires)]}`; ping every 20 s; private alive
  time 30-600 s (`max_active_time`) (DOC:v5/ws/connect).
- Order entry channels: REST; WS order entry `/v5/trade` (spot, linear, inverse, option; not demo, not spread); SBE binary feeds
  and SBE order entry only via the Market Maker WebSocket/Gateway (DOC:v5/sbe/sbe-basic-info); FIX 4.4 for spot only
  (DOC:fix-api/guide).
- Dead-man switch (DCP, `POST /v5/order/disconnected-cancel-all`, 3-300 s, per product OPTIONS / DERIVATIVES / SPOT): "only available
  for Ins clients. VIP clients cannot access this feature" (DOC:v5/order/dcp) — confirms PLAN-MV C24.

## 7. API key permission flags and the no-withdrawal trading key

Flags returned by `GET /v5/user/query-api` (any permission may call it) (DOC:v5/user/apikey-info); settable groups in
DOC:v5/user/modify-master-apikey and DOC:v5/user/create-subuid-apikey:

| Group | Values | Covers | Needed for |
|---|---|---|---|
| readOnly | 0 read-write / 1 read-only | everything | must be 0 to trade |
| ContractTrade | Order, Position | "contract trade" (USDT linear, inverse; copy trading needs both) | USDT perps, USDT futures, TradFi perps, pre-market, inverse |
| Derivatives | DerivativesTrade | "Permission of Unified account"; the request parameter "has been deprecated due to auto identification by system" (CHANGELOG 2023-09-18) | set by Bybit, not by us |
| Options | OptionsTrade | "USDC Contract. It supports trade option and USDC perpetual" | options, USDC perps (USDT options: which group, UNVERIFIED) |
| Spot | SpotTrade | spot; ALSO crypto loans ("Permission: Spot trade" on borrow/repay, funds paid to the Funding wallet) | spot, spot margin (spot-margin endpoint group: UNVERIFIED), spread spot legs (UNVERIFIED) |
| Exchange | ExchangeHistory | convert | convert only |
| BlockTrade | BlockTrade | block trade / RFQ; master account only | RFQ |
| Earn | Earn | earn products | never for trading |
| Wallet | AccountTransfer, SubMemberTransfer (master), SubMemberTransferList (sub), Withdraw (master) | transfers and withdrawals | NEVER (withdrawals HUMAN; no transfer needed in UTA 2.0) |
| FiatP2P, FiatBitPay, FiatConvertBroker, BitCard, ByXPost, Affiliate | fiat, card, social, affiliate | — | never |
| CopyTrading, NFT | deprecated, always [] | — | — |
| Other key facts | `ips` (bound IPs), `deadlineDay`/`expiredAt` (no-IP keys expire after 90 days; 7 days after a password change), `uta` 1, `isFixApi`, `type` 1 personal / 2 third-party, `rsaPublicKey`, `isMaster`, `parentUid`, `kycLevel` | DOC:v5/user/apikey-info, DOC:v5/user/create-subuid-apikey, DOC:faq | — |

Minimal key per product, all with readOnly 0 and an empty Wallet group (no transfer, no withdraw):
futures-only default = ContractTrade{Order, Position} (exactly PLAN-MV MV2 `judge_bybit`); + USDC perps or options = Options
{OptionsTrade}; + spot or spot margin = Spot{SpotTrade} (then the SAFE BOX must deny every crypto-loan path, because the same
flag authorises loans); + convert = Exchange; + RFQ = BlockTrade (master key only). Bybit keys are created only on the website
(not the app), and new accounts may wait 48 hours (HC:How-to-create-your-API-key).

Acts that need a Wallet-permission key and therefore stay HUMAN on the website: signing the TradFi/commodity agreement
(`POST /v5/user/agreement`), creating a demo sub-account (`POST /v5/user/create-demo-member`), creating sub-account keys,
modifying or deleting the master key (`/v5/user/update-api`, `/v5/user/delete-api`) (DOC:v5/tradfi-integration, DOC:v5/demo,
DOC:v5/user/create-subuid-apikey, DOC:v5/user/modify-master-apikey). The spot-margin quiz is web/app only.

## 8. Demo and testnet per product

- Testnet: separate site and keys (`testnet.bybit.com`), REST `api-testnet.bybit.com`, WS `stream-testnet.bybit.com` with public
  streams for spot, linear, inverse, spread, RFQ, option and event, private and order entry; FIX testnet `fix-oe-testnet.bybit.com:9000`
  (DOC:v5/ws/connect, DOC:v5/guide, DOC:fix-api/guide). Liquidity is thin; Bybit itself suggests Demo Trading on production for
  realistic fills (DOC:faq).
- Demo trading (production): a separate UID created from the mainnet account in Demo mode; REST `api-demo.bybit.com`; WS
  `stream-demo.bybit.com` for PRIVATE streams only (public data = mainnet `stream.bybit.com`); no WS order entry; orders kept 7
  days; default rate limits, not upgradable; demo funds `POST /v5/account/demo-apply-money` (1 per minute; BTC 15, ETH 200, USDT and
  USDC 100,000 per request) (DOC:v5/demo).
  Endpoints listed for demo: all market data; place/amend/cancel/cancel-all/open/history/executions; batch for linear and option
  only; position list, set-leverage, switch-mode, trading-stop, auto-add-margin, add-margin, closed P&L; wallet balance, borrow
  history, collateral switch and info, coin greeks, account info, transaction log, set-margin-mode, set-hedging-mode; delivery and
  USDC settlement records; spot-margin toggle, leverage and state; private order, execution, position, wallet, greeks (DOC:v5/demo).
  NOT in demo: pre-market perpetuals (HC:FAQ-Pre-Market-Perpetual, error 110100), RFQ (DOC:v5/rfq/trade/create-rfq), WS order entry
  (DOC:v5/websocket/trade/guideline), event contracts (MM only). Not listed and so UNVERIFIED: spread, strategy orders, convert,
  TradFi perps and PerpOptions, inverse.

## 9. Rate limits

- IP: 600 requests per 5 s per IP across api.bybit.com/api.bytick.com; "403, access too frequent" → stop all sessions and wait at
  least 10 minutes. WS: no more than 500 connections per 5 minutes per domain, no more than 1,000 market-data connections per IP
  per market (spot, linear, inverse, options counted separately); public args at most 21,000 characters per connection (spot 10
  args per request, options 2000 args per connection) (DOC:v5/rate-limit, DOC:v5/ws/connect). WS order entry: 10403 above 3000
  requests per second per IP; shares the account limit (DOC:v5/websocket/trade/guideline).
- Per UID per second per endpoint (UTA 2.0 Pro defaults; headers X-Bapi-Limit, -Status, -Reset-Timestamp; 10006 on breach;
  "upgradable" Y for trade writes) (DOC:v5/rate-limit, raw table checked for colspans):

| Endpoint | linear + inverse | option | spot |
|---|---|---|---|
| order/create, cancel, batch create/amend/cancel, pre-check | 10/s | 10/s | 20/s |
| order/amend | 10/s | 10/s | 10/s |
| order/cancel-all | 10/s | 1/s | 20/s |
| disconnected-cancel-all | 5/s (all) | | |
| order/realtime, history, execution/list | 50/s (all) | | |
| position list 50/s; set-leverage, switch-mode, trading-stop, add-margin 10/s; move-positions 10/s | | | |
| account: wallet-balance 50/s, transaction-log 25/s (was 50, CHANGELOG 2026-05-21), fee-rate 5/s, set-margin-mode 5/s, borrow/repay 1/s | | | |
| spread: create/amend/cancel 20/s, cancel-all 5/s, reads 50/s; RFQ 50/s; strategy create/stop 100/s, reads 200/s | | | |
| asset: inter-transfer 60/min, universal transfer 5/s, withdraw 5/s, convert quote/execute 20/s | | | |

- Demo: defaults, not upgradable (DOC:v5/demo). Daily order-count monitoring with an unpublished limit (DOC:v5/order/create-order).

## 10. Moving funds between product wallets

- In UTA 2.0 spot, spot margin, USDT/USDC perpetuals and futures, inverse, options, pre-market, spread and RFQ all use the ONE
  `UNIFIED` wallet; no transfer is needed between them (DOC:v5/acct-mode, HC:Introduction-to-Bybit-Unified-Trading-Account).
  Event contracts also trade from the UTA USDT balance (LEARN:derivatives/what-is-bybit-odds).
- Transfers are needed only between UNIFIED and FUND (deposits land in FUND by default unless the main UID sets auto-routing
  `POST /v5/asset/deposit/deposit-to-account` to UNIFIED or EARN), and to the separate Earn, TradingBot, CopyTrading, CryptoLoans,
  Launchpool, TradFi (MT5) and Alpha accounts; between sub-accounts by universal transfer (DOC:v5/asset/deposit/set-deposit-acct,
  DOC:v5/enum, DOC:v5/asset/transfer/create-inter-transfer, DOC:v5/asset/transfer/unitransfer).
- `POST /v5/asset/transfer/inter-transfer` (same UID) and universal transfer need the Wallet group (AccountTransfer /
  SubMemberTransfer), which the trading key must not hold (PLAN-MV MV2 makes it FAIL). UTA 1.0 still needs `UNIFIED ⇄ CONTRACT`
  transfers for inverse, so UTA 2.0 (`unifiedMarginStatus` 5 or 6) must be a precondition (PLAN-MV MV9 already reads it).
- Consequence: a unified mode avoids all transfers between Bybit trading products; the only funding act is the human's deposit
  or transfer into UNIFIED (or a per-sub-account funding if section 12 uses sub-accounts).

## 11. Main operational risks

1. Account-wide margin mode. Options and spot margin need Cross or Portfolio; PLAN-MV/Q7 forbids cross on Bybit. Turning those on
   in the same account changes how every futures position is liquidated (account MMR 100% instead of per-position liquidation
   price) and enables auto-borrowing. Switching back to Isolated requires no options, no spot-margin orders and no borrowings
   (HC:Differences-Between-the-Margin-Modes-Under-the-Unified-Trading-Account).
2. Auto-borrow and interest in CM/PM: negative coin equity (losses, fees, option premium) becomes a liability with hourly interest;
   a resting spot-margin limit order borrows before it fills; penalty interest and forced auto-repay conversions with fees
   (HC:FAQ-Spot-Margin-Trading, HC:Introduction-to-Bybit-Unified-Trading-Account).
3. Liquidation price in CM is an estimate; PM shows none (DOC:v5/position). Per-position risk caps in the Risk Engine cannot rely on
   `liqPrice` outside IM.
4. Human-only prerequisites: spot-margin quiz; TradFi/commodity agreement (API path needs a transfer/withdraw key); key creation on
   web; IP binding (no-IP keys expire in 90 days).
5. Permission overreach: the Spot flag also authorises crypto-loan borrow/repay into the Funding wallet; `/v5/account/borrow`,
   `/v5/spot-margin-trade/fixedborrow` and loan paths must stay refused by the SAFE BOX unless the user enables margin.
6. Asynchronous acks everywhere (order/create, spread, strategy, convert, RWA) — state only via stream or query by orderLinkId.
7. Conditional orders reserve no margin and are cancelled at trigger if margin is short (protective stops need reduceOnly and
   closeOnTrigger) (DOC:v5/order/create-order); market orders become IOC limits inside a slippage band; limit-price behaviour
   differs (spot rejects, futures auto-adjust) (DOC:v5/account/set-price-limit).
8. Expiry and delivery: USDT futures and crypto options settle at 08:00 UTC (mark price switches to estimated delivery price in
   the last 30 minutes); PerpOptions at 20:00/21:00 UTC; inverse futures coin-settled with 0.05% fee; daily options expire every
   day; RFQ blocked in the last 30 minutes before settlement.
9. Funding variability: 8 h / 4 h / 1 h intervals per symbol and automatic switch to hourly at the cap; USDC perps' 8-hour session
   settlement changes avgPrice/realised P&L semantics.
10. Inverse products: collateral is the coin (dual exposure); the user's USDT would have to become coin through spot or convert.
11. Pre-market: no cancel in auction phase 2, ±5% band, failed-auction delisting, no PM, no demo, conversion not guaranteed.
12. TradFi perps and PerpOptions: weekend reduce-only risk control; split windows with status still "Trading"; symbol renames
    (map by symbolId); index built from mixed feeds; dividends and corporate-action adjustments.
13. ST-tagged symbols, delistings (0.05% fee), `PendingOpen` futures, bi-monthly changes of max order sizes (3rd and 17th)
    (DOC:v5/market/instrument).
14. IP ban (≥ 10 min) and daily order-count monitoring; options cancel-all 1/s and batch 5.
15. No dead-man switch for retail (DCP institutional only).
16. Orders our engine did not send: strategy children, bots, copy trading, move-position, Paradigm block trades (createType values in
    DOC:v5/enum) — foreign-order detection must cover them.
17. Spread fills create a spot leg (spot exposure) even if spot is switched off — spread must count as spot plus futures.
18. Doc conflicts to settle by a drill: hedge mode for inverse/USDT futures (acct-mode vs position-mode page), USDT expiry
    settlement fee (0.05% vs none), USDC options and USDC futures documented but not listed.

## 12. What the existing plans cover, and the gaps

| Product | PLAN-MV | PLAN-KR | PLAN-SI | REPO |
|---|---|---|---|---|
| USDT crypto perpetual | full design MV0-MV29 (section 4.3) | four-venue tables only | Bybit allow-list rows, category linear | domain types only |
| TradFi perps | read/record only (Q1, MV2 UNKNOWN) | — | category linear would technically pass; MV2 family UNKNOWN blocks entries | — |
| Pre-market, USDC perps, USDT futures | excluded by MV7 parse rules | — | — | — |
| Spot, spot margin | forbidden (law 5, superseded) | Kraken "no spot" (superseded) | refused by name | — |
| Inverse, options, PerpOptions, spread, RFQ, strategy, convert, LT, event, RWA, Alpha, MT5 | none | none | default-deny writes; "convert", "loan", "asset" refused by name | — |

Open items of PLAN-MV that the docs now answer:
- U-3 (which permission group): ContractTrade {Order, Position}; Derivatives is auto-identified and no longer a request parameter
  (DOC:v5/user/apikey-info, CHANGELOG 2023-09-18). For copy trading the doc names "Contract - Orders & Positions" (DOC:v5/copytrade).
- U-18 (batch size 20 or 10): the batch page now says 20 for linear and inverse, 10 spot, 5 option (DOC:v5/order/batch-place).
- K10 / U-4 (isolated needs 1000 USDC): still only an example error on the set-margin-mode page; the help center lists IM switching
  criteria without an equity threshold (HC:Differences-...). Still settled by the activation write.
- C24 (DCP institutions only): confirmed (DOC:v5/order/dcp).
- MV7 says "403 stops every call for 600 s": doc says wait "at least 10 minutes" (consistent).
- PLAN-SI's refused list does not name Bybit's spread or strategy paths, but its EXACT-row rule already denies every unlisted write.

Design implications for .cache/fv-design/PLAN.md (suggestions, not decisions):
- Segments: today one `ContractVenue.BYBIT_LINEAR`. Every other product needs its own listing segment and portal switch, at least
  BYBIT_SPOT, BYBIT_SPOT_MARGIN, BYBIT_LINEAR_USDC, BYBIT_LINEAR_FUTURES (USDT dated), BYBIT_INVERSE (perp and futures),
  BYBIT_OPTION (crypto and PerpOptions, maybe split), BYBIT_TRADFI_PERP, BYBIT_PREMARKET, BYBIT_SPREAD, BYBIT_RFQ, BYBIT_CONVERT.
- Decision for the user: does "futures ON by default" mean only the designed USDT crypto perpetuals, or also USDC perps, USDT and
  inverse dated futures, inverse perps, TradFi perps and pre-market? Their margin and settlement differ (sections 4.4-4.10).
- Options or spot margin on Bybit force Cross/Portfolio for the WHOLE account. Either the user accepts cross margin for that
  account, or those products run in a separate Bybit sub-UID (own key, own margin mode) that the user funds himself (transfers stay
  HUMAN). Spot without borrowing works under Isolated.
- Event contracts, direct stocks: MM-only — build the read side and keep the switch disabled until Bybit opens them. Alpha trade
  and prediction: Bybit requires a human confirmation per trade and Alpha trade is an on-chain swap (DeFi rule) — recommend
  "not buildable for the bot" unless the user decides otherwise. MT5 CFDs: outside V5.

## 13. UNVERIFIED (could not confirm on an official page, or official pages conflict)

1. Which key group USDT-settled options require (Options/OptionsTrade is documented as "USDC Contract"; ContractTrade is possible).
2. Which key group the spot-margin endpoints, spread orders, strategy orders and leveraged tokens require.
3. Whether USDC options and USDC dated futures are discontinued or only temporarily absent (none listed LIVE).
4. Whether any leveraged token or the LT API is still live after the 2025-07-04 termination notice.
5. USDT expiry settlement fee: 0.05% (FAQ) versus none (fee article).
6. Hedge mode for inverse perpetual/futures in UTA 2.0: no (acct-mode page) versus yes (position-mode page, changelog 2026-08-06).
7. Portfolio-margin entry requirements (only an example error mentions 1000 USDC equity).
8. Which margin modes allow spread orders.
9. Demo support for spread, strategy, convert, TradFi perps, PerpOptions and inverse (not in the demo endpoint list).
10. Exact settlement time of inverse quarterly futures (help-center example shows 08:00:00 UTC).
11. Bybit's daily order-count limit (unpublished).

## 14. Sources (full URLs)

Docs (all `https://bybit-exchange.github.io/docs/...`):
v5/intro, v5/guide, v5/acct-mode, v5/enum, v5/error, v5/rate-limit, v5/demo, v5/faq → https://bybit-exchange.github.io/docs/faq,
changelog/v5, sitemap.xml, v5/market/instrument, v5/market/tickers, v5/market/risk-limit, v5/market/delivery-price,
v5/market/new-delivery-price, v5/market/option-base-coins, v5/market/order-price-limit, v5/market/rpi-orderbook,
v5/market/adl-alert, v5/market/fee-group-info, v5/market/instrument-summary, v5/market/full-ob, v5/market/index-components,
v5/order/create-order, v5/order/batch-place, v5/order/cancel-all, v5/order/pre-check-order, v5/order/dcp,
v5/order/spot-borrow-quota, v5/position, v5/position/position-mode, v5/position/leverage, v5/position/trading-stop,
v5/position/close-position, v5/position/move-position, v5/position/auto-add-margin, v5/position/manual-add-margin,
v5/account/account-info, v5/account/wallet-balance, v5/account/set-margin-mode, v5/account/set-spot-hedge,
v5/account/set-delta-mode, v5/account/set-price-limit, v5/account/set-mmp, v5/account/set-collateral, v5/account/borrow,
v5/account/repay, v5/account/instrument, v5/account/upgrade-unified-account, v5/asset/delivery, v5/asset/settlement,
v5/asset/portfolio-margin, v5/asset/transfer/create-inter-transfer, v5/asset/transfer/unitransfer,
v5/asset/transfer/transferable-coin, v5/asset/deposit/set-deposit-acct, v5/asset/convert/guideline,
v5/asset/convert/apply-quote, v5/asset/fiat-convert/quote-apply, v5/user/apikey-info, v5/user/create-subuid-apikey,
v5/user/modify-master-apikey, v5/user/wallet-type, v5/spot-margin-uta/switch-mode, v5/spot-margin-uta/set-leverage,
v5/spot-margin-uta/status, v5/spot-margin-uta/vip-margin, v5/spot-margin-uta/fixedborrow, v5/spread/market/instrument,
v5/spread/trade/create-order, v5/spread/trade/max-qty, v5/spread/websocket/private/order, v5/rfq/basic-workflow,
v5/rfq/trade/create-rfq, v5/event/introduction, v5/event/market/instrument-info, v5/event/trade/submit-quote,
v5/event/trade/settlement, v5/stocks/place-order, v5/stocks/positions, v5/stocks/convert-submit, v5/stocks/market-session,
v5/strategy/create-strategy, v5/alpha/trade/trade-purchase, v5/alpha/trade/trade-quote, v5/alpha/prediction/buy,
v5/alpha/lp/stake, v5/lt/purchase, v5/lt/leverage-token-info, v5/tradfi-integration, v5/copytrade, v5/bot/futures-grid/create,
v5/bot/spot-grid/create, v5/bot/dca/create, v5/crypto-loan/repay, v5/new-crypto-loan/flexible/borrow,
v5/finance/earn/fixed-saving/place-order, v5/otc/loan-info, v5/ws/connect, v5/websocket/trade/guideline,
v5/websocket/public/orderbook, v5/websocket/public/ticker, v5/websocket/public/trade, v5/websocket/public/full-ob,
v5/websocket/private/order, v5/websocket/private/wallet, v5/websocket/private/greek, v5/rfq/websocket/private/inquiry,
v5/sbe/sbe-basic-info, v5/smp, fix-api/guide, p2p/guide.

Help Center (all `https://www.bybit.com/en/help-center/article/...`):
Introduction-to-Bybit-Unified-Trading-Account, Differences-Between-the-Margin-Modes-Under-the-Unified-Trading-Account,
FAQ-Spot-Margin-Trading, How-to-create-your-API-key, FAQ-USDT-Perpetual-and-Expiry-Contracts,
Introduction-to-USDT-Perpetual-Expiry-Contract, Introduction-to-Funding-Rate, Perpetual-Futures-Contract-Fees-Explained,
Auto-Margin-Replenishment, Introduction-to-Pre-Market-Perpetual, FAQ-Pre-Market-Perpetual, Bybit-Option-Fees-Explained,
FAQ-PerpOptions, Mark-Price-Calculation-Perpetual-Expiry-Contracts.

Learn (Bybit's own site, secondary): https://www.bybit.com/en/learn/derivatives/what-is-bybit-odds,
https://www.bybit.com/en/learn/options/what-are-perp-options-bybit.

LIVE (keyless, 2026-10-23 02:17 UTC): https://api.bybit.com/v5/market/instruments-info (spot; linear; linear PreLaunch; inverse;
inverse PreLaunch; option baseCoin=All), https://api.bybit.com/v5/market/option-base-coins, https://api.bybit.com/v5/spread/instrument,
https://api.bybit.com/v5/event/instruments-info?status=Trading, https://api.bybit.com/v5/market/time.
