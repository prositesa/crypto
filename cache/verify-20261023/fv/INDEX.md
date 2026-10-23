# FV plan verification 2026-10-23 (lane D): index

Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md (every line containing UNVERIFIED, section 16 and the appended amendments).
Accessed 2026-10-23. Official sources and keyless LIVE reads of the exchanges' public APIs only; no login, key, router or account action.
Country availability not researched (user instruction).

Totals: CONTRADICTED 5, NOT WEB-VERIFIABLE 9, STILL UNVERIFIED 10, VERIFIED 28 (of 52 facts).

| Fact | Verdict | Plan line(s) | Finding | File |
|---|---|---|---|---|
| U-FV-01a | STILL UNVERIFIED | 2222 (U-FV-1), 814 | Spec page not readable (client-rendered); method not confirmed on the page. | U-FV-01a.md |
| U-FV-01b | VERIFIED | 2222 (U-FV-1), 901-903 | Trading 0.024 % capped 10 % of option value; exercise 0.015 % capped 10 %. | U-FV-01b.md |
| U-FV-02a | VERIFIED | 292-294 (C-FV17), 2223 (U-FV-2) | Writing by application: VIP 1 or 100,000 USDT (2023-09-27, newest rule found); short selling only for certain assets. | U-FV-02a.md |
| U-FV-02b | NOT WEB-VERIFIABLE (needs his signed Binance options account read showing writing access, and the Clearing Procedures margin text) | 294, 2223 (U-FV-2) | His access and the short-margin formula are account/Clearing-Procedures facts. | U-FV-02b.md |
| U-FV-03 | VERIFIED | 2224 (U-FV-3) | Options testnet REST base is demo-fapi.binance.com (documented on the options page). | U-FV-03.md |
| U-FV-04a | VERIFIED | 2225 (U-FV-4) | Spot algo needs the Spot Trading permission; futures algo needs Futures (or PM) Trading permission. | U-FV-04a.md |
| U-FV-04b | NOT WEB-VERIFIABLE (needs the first signed read with the flag off, FV5) | 2194-2195, 2225 (U-FV-4) | Stocks: 'Enable Trading' only; Convert: TRADE, flag not named. | U-FV-04b.md |
| U-FV-05a | STILL UNVERIFIED | 1637, 2194, 2226 (U-FV-5) | Margin transfer endpoints removed 2024-03-31, replaced by universal transfer (own 'Permits Universal Transfer' option); no page says enableMargin alone transfers nothing. | U-FV-05a.md |
| U-FV-05b | VERIFIED | 1637-1641, 2226 (U-FV-5) | enableInternalTransfer = master <-> sub-account transfers. | U-FV-05b.md |
| U-FV-06 | STILL UNVERIFIED | 2227 (U-FV-6) | Current FAQ omits Pro (Pro accounts moved to Classic 2025-01-15); isolated thresholds 1.18/1.15/1.05, fee 2 % of debt repaid. | U-FV-06.md |
| U-FV-07 | STILL UNVERIFIED | 2228 (U-FV-7) | No official Pre-IPO perpetual rule page found. | U-FV-07.md |
| U-FV-08a | VERIFIED | 1000, 2229 (U-FV-8) | Spot stops trigger on trades (last traded price). | U-FV-08a.md |
| U-FV-08b | VERIFIED | 1073, 2229 (U-FV-8) | BTCUSDT NOTIONAL minNotional 5 USDT, also for market orders (LIVE). | U-FV-08b.md |
| U-FV-09 | NOT WEB-VERIFIABLE (needs the FV14 signed read; the 10005 answer names the group) | 2198-2201, 2230 (U-FV-9) | Options group = 'USDC Contract', supports options and USDC perps; no group named for spot margin, spread, strategy. | U-FV-09.md |
| X-BY-USDCPERP | VERIFIED | 408, 2198 | USDC perps need OptionsTrade; that also opens options on the MAIN key (GUARD.SLOT_SCOPE must refuse option on MAIN). | X-BY-USDCPERP.md |
| U-FV-10 | VERIFIED | 410, 2231 (U-FV-10) | No new USDC options or expiry futures since 2025-02-26; LIVE 0 USDC dated futures, all options USDT. | U-FV-10.md |
| U-FV-11 | VERIFIED | 814, 2232 (U-FV-11) | LIVE deliveryFeeRate 0 on all USDT dated futures; 0.0005 on inverse. | U-FV-11.md |
| U-FV-12 | VERIFIED | 2233 (U-FV-12) | Inverse supports hedge mode since 2026-08-06 (plan stays one-way). | U-FV-12.md |
| U-FV-13 | CONTRADICTED | 420, 2234 (U-FV-13) | Spreads only in Cross or Portfolio margin; Isolated not supported, so not on MAIN (IM). | U-FV-13.md |
| U-FV-14 | VERIFIED | 1001, 2235 (U-FV-14) | Spot triggers on last traded price; triggerBy only for linear/inverse. | U-FV-14.md |
| U-FV-15 | NOT WEB-VERIFIABLE (needs the account/config read of a key created with known ticks) | 2236 (U-FV-15) | Docs perm lists read_only/trade/withdraw only; old Trade keys got Transfer/Loan/Earn switched ON. | U-FV-15.md |
| U-FV-16 | NOT WEB-VERIFIABLE (needs the D-MRG order on OKX) | 790, 2237 (U-FV-16) | Not documented; drill settles. | U-FV-16.md |
| U-FV-17 | STILL UNVERIFIED | 895, 2238 (U-FV-17) | REST text: isolated only for spot margin; help page: futures and options cross and isolated supported, long options not cross. | U-FV-17.md |
| U-FV-18 | STILL UNVERIFIED | 2239 (U-FV-18) | Current page lists no quiz; old Academy page did. | U-FV-18.md |
| U-FV-19 | VERIFIED | 813, 2240 (U-FV-19) | 30 minutes (200 ms samples) on the rules page; one stale 1-hour example remains. | U-FV-19.md |
| U-FV-20 | VERIFIED | 2241 (U-FV-20) | X-Perps are USD_UM: settle in USDⓈ = his settleCcy (USD, USDC or USDG); cash settled. | U-FV-20.md |
| U-FV-21 | NOT WEB-VERIFIABLE (needs the D-SPOT3 order) | 1002, 2242 (U-FV-21) | Docs list last/index/mark with no SPOT restriction; only an order shows it. | U-FV-21.md |
| X-OK-QUIZ | STILL UNVERIFIED | 2206 | Two help pages (both 2026-08-11) disagree. | X-OK-QUIZ.md |
| X-OK-TOKSTK | CONTRADICTED | 440 | SPOT stocks = 176 instCategory-3 pairs + 17 blank-category X* tokens; delta-hedge list (95 tokens, 124 pairs) is a subset. | X-OK-TOKSTK.md |
| U-FV-22a | VERIFIED | 2243 (U-FV-22) | RFQ-only (phase 1); order book planned; blog: spot, futures and options in one unified wallet. | U-FV-22a.md |
| U-FV-22b | NOT WEB-VERIFIABLE (needs the trading/instruments read with the SUB key) | 2243 (U-FV-22) | Account-specific (UK: professional only). | U-FV-22b.md |
| U-FV-23a | STILL UNVERIFIED | 901, 2244 (U-FV-23) | Support spec: 12.5 % of premium; product page: 12.5 % of mark, fees at settlement. | U-FV-23a.md |
| U-FV-23b | NOT WEB-VERIFIABLE (needs the SUB instruments read or Kraken support) | 2244 (U-FV-23) | Spec: 25 BTC / 100 ETH; API value differs (research). | U-FV-23b.md |
| U-FV-24 | STILL UNVERIFIED | 2245 (U-FV-24) | Conflict confirmed: WS v2 max 5; AssetPairs XBTUSD up to 10. | U-FV-24.md |
| U-FV-25 | VERIFIED | 2246 (U-FV-25) | Short UUID = 32 hex characters without dashes is accepted. | U-FV-25.md |
| U-FV-26 | VERIFIED | 724, 1074-1076, 2247 (U-FV-26) | Tier 1 maker 0.40 % / taker 0.80 % (current fee page). | U-FV-26.md |
| X-KR-FUTSETTLE | CONTRADICTED | 815 | FF_ settlement is charged a taker fee (0.05 % Tier 1), not 0. | X-KR-FUTSETTLE.md |
| X-OPT-SETTLEFEE | CONTRADICTED | 902-903 | Binance 0.015 % and OKX <= 0.02 % fit 0.0003; Kraken taker at settlement (0.05 %) does not. | X-OPT-SETTLEFEE.md |
| U-FV-27 | STILL UNVERIFIED | 834, 2248 (U-FV-27) | Only OKX states units (BS dollars, PA coins); Kraken greeks pre-prod only. | U-FV-27.md |
| U-FV-28a | VERIFIED | 2249 (U-FV-28) | Public records: one price per expiry on Bybit, OKX, Binance (LIVE). | U-FV-28a.md |
| U-FV-28b | NOT WEB-VERIFIABLE (needs D-OPT2 delivery records on the Kraken SUB) | 2249 (U-FV-28) | No public Kraken option settlement record. | U-FV-28b.md |
| U-FV-29 | CONTRADICTED | 1081-1082, 1142-1143, 2250 (U-FV-29) | OKX publishes option trades/candles/books (daily and monthly files); Binance EOHSummary to 2023-10-23; Bybit, Kraken none. | U-FV-29.md |
| U-FV-30 | VERIFIED | 2251 (U-FV-30), 171 (K-FV17) | dstream still documents /ws and /stream; no COIN-M routed-path or decommission entry. | U-FV-30.md |
| U-FV-31a | VERIFIED | 2252 (U-FV-31) | API users may trade Pre-Market after the disclosure; master account only. | U-FV-31a.md |
| U-FV-31b | VERIFIED | 425, 478, 2252 (U-FV-31) | Binance BLVT ended 2024-04-03; Bybit LT API ended 2025-07-04, LIVE 404. | U-FV-31b.md |
| U-FV-32 | VERIFIED | 688-692, 2194, 2253 (U-FV-32) | POST /sapi/v1/bnbBurn (spotBNBBurn, interestBNBBurn) and GET /sapi/v1/bnbBurn status exist. | U-FV-32.md |
| U-FV-33 | VERIFIED | 371-372, 1241-1243, 2254 (U-FV-33) | Signed futures WS balances feed: unified_balances flag and portfolio_margin_breakdown. | U-FV-33.md |
| U-FV-34 | VERIFIED | 2255 (U-FV-34) | Fee on liability + interest x (1 + mmr) x taker x mark; tier mmr public (BTC-USDT tier 1 0.02). | U-FV-34.md |
| U-FV-35a | VERIFIED | 1111, 1852, 2256 (U-FV-35) | Use within 15 min; no expiry while the private subscription is held. | U-FV-35a.md |
| U-FV-35b | VERIFIED | 1100, 1111, 2256 (U-FV-35) | Margin listenToken max 24 h (renew by new token); options listenKey 60 min keepalive. | U-FV-35b.md |
| X-BN-BORROWKEYLESS | VERIFIED | 1100 | All borrow-rate/inventory endpoints are USER_DATA (signed); none keyless. | X-BN-BORROWKEYLESS.md |
| X-KR-ROLLOVER | VERIFIED | 1100 | No pre-trade API field; OpenPositions terms/rollovertm after opening; fee page ranges. | X-KR-ROLLOVER.md |

Backup of the plan before the append: backup/PLAN.md (byte copy).
