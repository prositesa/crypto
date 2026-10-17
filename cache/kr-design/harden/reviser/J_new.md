**[J] Hand-off to .cache/si-design/PLAN.md (fills U10; insert as "### 6.D KRAKEN ROWS" directly after section 6.C OTHER HAND-OFFS and before section 7; KR15 builds it, SI4 writes the signer to it):**

Notes for the SAFE BOX reviser (they change si-design text outside 6.D; apply them with the insert):
- 6.C's "KR hand-off" bullet (:2317) points at "6.D KRAKEN ROWS". L-1 (:1265) adds: "replace any SAFE BOX placeholder that LA-KR4 left, in place; never renumber" (Kraken plan LA-KR4).
- SI5 (:1441) "exchange clock estimators from the keyless time endpoints" adds "(Kraken: serverTime of the keyless tickers read and of signed responses; 6.D Clock)".
- The fail-closed row "Clock offset unknown: nothing is signed" (:479) gets one exception: for KRAKEN an unknown offset refuses RISK_INCREASING only, because the Kraken signature carries no timestamp (6.D Clock).
- G7 for EVERY venue (closes U11 for all venues, not only Kraken): replace "m = 0.005" (:445, :1313, :1960, :1970) with the per-symbol rule m(v,s) = the maintenance rate of the tier that contains the position notional after the fill (open notional + q·P), plus f_v. Long: L ≤ min(50, venue max, floor(1/((B+1)·d·(1−m) + m))); short: L ≤ min(50, venue max, floor(1/((B+1)·d·(1+m) + m))). Each venue's tier source is the guard's OWN read: Binance its signed leverageBracket read; Bybit public risk-limit; OKX public position-tiers; Kraken as below. A stale or missing tier table is a RACE-PRONE refusal (G3 class), never categorical, so the guard's own fetch failure never marks a correct core release SUSPECT. PF1 stays as the second check.
- 6.A (P4 AMENDMENT 8) mirror: CeilingView (or GuardFacts) carries guard_mmr {venue:symbol → tiers, as_of_ns, sha256}; core's verify_approval and the P9 oracle use exactly that m and the per-side line, so a correct core release never draws a categorical G7 refusal.
- U22 / SI9 note: until the split-egress decision is applied, trader-vps (core keyless reads, the recorder, the archive) and trader-sbox share 84.8.101.215 (RECOMMENDATION R4: src-address=172.31.0.2/32 lookup via-exit covers the whole trader-vps container). si :2451's "the two pools are separate" holds only after that, so the Kraken governor and the SI Binance weight estimate count the shared IP.

Host: futures.kraken.com:443 only, for REST and wss /ws/v1.
- api.futures.kraken.com (direct access) would be a new host, which is a safe-box change and is not requested.
- api.kraken.com and demo-futures.kraken.com are refused by name.

Safe-box constants for KRAKEN (the constants block of kraken.json; edited only on the safe-box page; sbox never reads core configuration, si :415):
- FIXED_IP "84.8.101.215" (G2);
- NONCE_HWM_FLUSH_S 10;
- USDT_USD_BASIS_B 0.02 (the worst-case basis and the guard's FX latch; core's risk.limits.settlement.max_usdt_usd_basis must be at most it);
- F_V 0.0010 (the taker-fee ceiling, equal to core's venue.kraken.fee_max_taker_bps 10, which must be at most F_V × 10,000);
- A 0.002 (the slippage allowance in W);
- COLLAR_MARGIN 0.02 (B2's limit stays 18 % from mark at most);
- KRAKEN_CLOCK_MAX_UNCERTAINTY_MS 500 and KRAKEN_CLOCK_MAX_AGE_S 180;
- KRAKEN_AUTH_PATH_FORM FULL (U-KR-2, settled by RC-KR1);
- PERMISSION_FRESH_S 1800; MARGIN_VIEW_MAX_AGE_S 30; INSTRUMENTS_MAX_AGE_S 10800.

Signer (sign/kraken.py):
- Authent = base64(HMAC-SHA512(base64decode(secret), SHA256(postData + nonce + endpointPath))).
- endpointPath is the request path with the leading "/derivatives" removed (DOC example "/api/v3/orderbook").
  - For /api/history/v3/... and /api/auth/v1/... the form is the constant KRAKEN_AUTH_PATH_FORM (U-KR-2): FULL by default, settled by RC-KR1.
- postData is the exact URL-encoded string sent: the query for GET, the form body for POST and PUT (flag POST_BODY_FORM, U-KR-3).
- Headers: APIKey, Nonce, Authent.
- The nonce is strictly increasing per key: max(hwm + 1, the Kraken-corrected now in ms; the host now if the newest clock sample has aged out). The nonce never needs the exchange clock. The hwm is persisted every NONCE_HWM_FLUSH_S; after a restart the counter resumes at the persisted hwm + 10,000.
- WS challenge: signed_challenge = base64(HMAC-SHA512(base64decode(secret), SHA256(challenge))). The DOC vector c100b894-1729-464d-ace1-52dbce11db42 gives 4JEpF3ix...lMb3A== (known-answer test; reproduced in .cache/kr-design/integration/kraken_key_check.py --selftest). The DOC secret is 88 base64 characters with no padding (66 bytes); the signer never assumes 64 bytes.
- Never returns key bytes, a signature or a signed request.

Clock (gate/clock.py, Kraken row; Kraken has no time endpoint):
- Samples come from the serverTime (ISO, ms) of sbox's own keyless GET /derivatives/api/v3/tickers/PF_USDTUSD, the same poll that gives p, at most every 60 s, through the relay, and from the serverTime of every response to a request sbox signs.
- offset = serverTime − (t_send + t_recv)/2; uncertainty = RTT/2 + 1 ms. Keep the lowest-uncertainty sample of the last 10.
- The offset is KNOWN (G3) while the newest accepted sample is at most KRAKEN_CLOCK_MAX_AGE_S old and its uncertainty is at most KRAKEN_CLOCK_MAX_UNCERTAINTY_MS.
- At start the first keyless read must succeed before any Kraken RISK_INCREASING request is signed: signed-response samples alone cannot bootstrap the clock.
- An unknown or stale Kraken offset refuses Kraken RISK_INCREASING only. RISK_REDUCING requests and B1/B2 are signed with the host clock.
- E_v^day and the G9/G11 00:00 UTC boundaries for KRAKEN use this clock.

Write rows (EXACT; closed parameter schemas; an unknown parameter is refused):

| Row | Method and path | Rules |
|---|---|---|
| KR-W1 | POST /derivatives/api/v3/sendorder | symbol in the guard's own admitted crypto PF_ set (market view); side buy or sell; size > 0, a multiple of the step; cliOrdId matches OWN_CLIENT_ID_RE (with gps, gfl); RISK_INCREASING only when orderType ∈ {lmt, post, ioc, fok} WITH limitPrice and reduceOnly absent or false; orderType ∈ {stp, take_profit, trailing_stop, mkt} ONLY with reduceOnly=true; stp and take_profit need triggerSignal=mark and stopPrice; limitPrice, limitPriceOffsetValue and limitPriceOffsetUnit are REFUSED on stp (the protective stop is market on trigger) and allowed only on a reduce-only take_profit; trailingStopMaxDeviation and trailingStopDeviationUnit only on a reduce-only trailing_stop; processBefore allowed, at least makerProtectionMillis + 100 ms ahead; broker absent |
| KR-W2 | POST /derivatives/api/v3/editorder | by cliOrdId (or orderId) of an OWN order whose orderType is lmt or post (re-checked as risk-increasing), or trailing_stop (trailingStopMaxDeviation and trailingStopDeviationUnit only). Any editorder on an stp or take_profit is REFUSED: protection moves by KR-W1 plus KR-W3, under G14. limitPrice on a trailing_stop is refused. qtyMode absent |
| KR-W3 | POST /derivatives/api/v3/cancelorder | by cliOrdId (or orderId) of an OWN order; G14 as written: the only acknowledged stop of an open position is cancelled only while a full reduce-only close is in flight or another verified stop covers at least the whole position at an equal or tighter price |
| KR-W4 | PUT /derivatives/api/v3/leveragepreferences | symbol admitted; maxLeverage REQUIRED (absence would set CROSS), an integer 1..50 within G7; only while the guard's own read shows no position and no open order on that symbol; not while any own request or trigger on ANY maker-protected market is unresolved, nor within 150 ms of one (G15); SETTING |
| KR-W5 | PUT /derivatives/api/v3/pnlpreferences | pnlPreference=USD only (symbol optional); only while the account is flat by the guard's own read; SETTING (a mode toward USD, G15) |

Signed reads:
- GET only, free under /derivatives/api/v3 and /api/history/v3. Any other method (DELETE included, for example /derivatives/api/v3/rfq-assignment/max-leverage) is a write and needs an exact row;
- the exact row POST /derivatives/api/v3/orders/status (a read);
- GET /api/auth/v1/api-keys/v3/check (exact).

Refused by name (pinned by a frozen test):
- /derivatives/api/v3/{batchorder, cancelallorders, cancelallordersafter, withdrawal, transfer, transfer/subaccount, subaccount/*, unwindqueue, assignmentprogram/*, rfqs/*, rfq-assignment/*, options-mm-*, portfolio-margining/*}, with every method;
- the withdrawal to the spot wallet;
- PUT self-trade-strategy; DELETE pnlpreferences;
- every /derivatives/api/v4 write;
- every other /api/auth/v1 path;
- every api.kraken.com path; FIX.

Private WS, relay only: the outbound frames are {"event":"challenge","api_key"} (Kraken's form of login), subscribe for feed ∈ {open_orders, open_orders_verbose, fills, open_positions, balances, account_log, notifications_auth} with api_key, original_challenge and signed_challenge, and pings. A feed is dropped by closing and reopening the session, never by unsubscribe (si :532). (Kraken has no order entry on WS.)

Guard notation and rules for KRAKEN:
- E_kr = min(collateralValue, marginEquity) in USD from the guard's own GET /accounts, exactly as Kraken reports it.
- Flow classification on Kraken (the si 4.5 held-back rule) runs on per-currency QUANTITY, never on the USD figures:
  - between two consecutive guard reads A and B of GET /accounts, for each currency c in flex.currencies: ΔQ_c = quantity_c^B − quantity_c^A; the flow part of the change is ΔQ_c × collateral_c^B / quantity_c^B, the USD collateral of the new quantity at B's rate and haircut; the rest of Δcollateral_c is revaluation;
  - only a positive ΔQ_c with no matching account-log row is held back, by its flow part. Matching rows are: deposit, transfer, futures trade with realized_pnl, funding rate change, fee, conversion, settlement, interest payment;
  - revaluation is mark-to-market PnL, counted at once in both directions. It covers USDT/USD and haircut changes at unchanged quantity, and every change in totalUnrealizedAsMargin. It is never a flow and never changes E_kr^day flows, HWM_kr flows or R_kr;
  - the ledger source is the guard's own GET /api/history/v3/account-log (from the last booking id, count ≤ 25, at most every 300 s and after its own fills, on the history pool), with the relayed account_log feed as a second source;
  - a flex currency other than USD or USDT with quantity > 0 blocks Kraken RISK_INCREASING with GUARD.VIEW_UNEXPECTED_COLLATERAL (race kind) and sends an e-mail (Q-KR2: never other coins).
- Margin view: the guard's own signed GET /derivatives/api/v3/leveragepreferences (cost 2), refreshed right after every KR-W4 response it signs, every 15 s while any Kraken position or pending entry exists, and every 60 s when flat. A symbol absent from the list is CROSS. A failed read leaves the view stale.
- Market view: the SI6 guard/market.py Kraken ticker for authorized symbols (mark at most 3 s old; no new connection), plus its own keyless GET /derivatives/api/v3/instruments (about 818 kB) every 60 min and at start, and GET instruments/status, giving: the admitted crypto PF_ set (the 13-category allow-list) for KR-W1; contractValueTradePrecision (step) for KR-W1; openingDate for G12 listing age; the margin tiers (marginSchedules[platform].retail when present, else retailMarginLevels; USD notional, no deduction); extremeVolatilityInitialMarginMultiplier.
- G3 for KRAKEN: the margin view is at most MARGIN_VIEW_MAX_AGE_S (30 s) old and the Kraken clock is KNOWN for a risk-increasing request (race-prone).
- Over all venues (G8, G9 T, G10, G11), a USD amount enters the sum through the conservative factors with the guard's OWN read of PF_USDTUSD indexPrice (at most every 60 s): E_kr × min(1, 1/p); exposure and loss × max(1, 1/p); R_kr × max(1, 1/p) (the LOSS factor), so T is never above its value at par, even when Kraken is below 0.6 R_kr. The guard is a backstop, not a NAV ledger. This replaces "USDT and USDC count 1:1" for USD pools only.
  - p older than 120 s: the worse of the worst case within USDT_USD_BASIS_B and the factor at the last fresh p (p_last), for G9's headroom only;
  - G11 Total (T ≤ 0) and its B2 are judged at p_last (par if no fresh p since start), never on the stale worst case alone (the MV :395 rule).
- FX latch: Kraken RISK_INCREASING is refused while the guard's own |1 − p| ≥ USDT_USD_BASIS_B or its p is older than 120 s (race-prone).
- W for Kraken uses the linear formula with f_v = F_V (0.0010) and a = A (0.002).
- A_v for KRAKEN with no known stop: notional / maxLeverage (from the margin view) + the liquidation fee.
- RISK_REDUCING: a cancel of an own id (G14 applies to the only stop); sendorder with reduceOnly=true. The replacement stp of a stop move is a reduce-only sendorder; the old one's cancel passes G14 once the replacement is verified.
- G2: from v3/check. general must be FULL_ACCESS; transfer must be NO_ACCESS on every venue's key or ALL venues block (SG5); allowedCidrBlocks must contain FIXED_IP/32, else KRAKEN is blocked until his act; the legacy allowedCidrBlock, when non-null and outside that set, is UNKNOWN, so blocked.
  - Kraken permission freshness: the last successful v3/check stays valid for PERMISSION_FRESH_S (1,800 s, two polls); a failed poll is retried every 60 s; only after 1,800 s with no success is Kraken's transfer state UNKNOWN. A transfer value other than NO_ACCESS is ON at once. One failed v3/check never blocks another venue.
- G4: entries only as KR-W1 risk-increasing forms (LIMIT with a price) AND the symbol carries a maxLeverage in the guard's own margin view; otherwise refuse with GUARD.ISOLATED_ONLY (categorical). The envelope's margin_type is compared with the view, never trusted.
- G7 for KRAKEN:
  - L = that symbol's maxLeverage from the margin view; the envelope's target_leverage must equal it, else ENVELOPE_MISMATCH;
  - m = the maintenanceMargin of the market view's tier that contains the notional after the fill, plus F_V;
  - venue max = floor(1 / (IM_tier × extremeVolatilityInitialMarginMultiplier));
  - long L ≤ min(50, venue max, floor(1/(4·d·(1−m) + m))); short L ≤ min(50, venue max, floor(1/(4·d·(1+m) + m))) (B = 3);
  - the global m = 0.005 is never used for KRAKEN;
  - a tier table older than INSTRUMENTS_MAX_AGE_S (3 h) uses m = the largest first-tier maintenanceMargin among admitted PF_ plus F_V (0.051 today: 0.05 on several thin crypto PF_, LIVE harden/exchange-facts/instruments.json);
  - no table read since the guard started, or a tier table that changed in the last 120 s: refuse Kraken RISK_INCREASING as RACE-PRONE, never categorical;
  - golden table and property in KR15; PF1 stays as the second check.
- G13: Kraken buckets: 250 cost per 10 s for the product, 75 reserved for risk-reducing; history 50 per 10 min (fills without lastFillTime cost 2; account-log with count ≤ 25 costs 1).
- G15: KR-W4 and KR-W5 only. No KR-W4 while any own non-post-only request or own trigger on ANY maker-protected market (makerProtectionMillis > 0) is unresolved, nor within 150 ms of one: Kraken refuses leverage and margin-mode writes while the ACCOUNT has any request held (DOC maker-protection guide).
- Unified Wallet: sbox's own Kraken balances stream showing flex_futures.unified_balances true, or never showing the field without his recorded separate-wallet confirmation (KR19 A5), refuses every Kraken RISK_INCREASING request (race kind). Basis: si C-row :137 (the guard's own private streams).
- Shared-IP hold: while sbox's checkip equals the trader-vps egress (ipwatch hash), a Cloudflare 429, 1015 or 403 on a signed Kraken call starts a 600 s refusal of Kraken RISK_INCREASING; reducing requests, cancels and stop replacements stay allowed.
- B1 (PROTECT_MISSING): sendorder stp, reduceOnly=true, triggerSignal=mark, stopPrice = the declared stop, no limitPrice, role gps. If the mark is already through the stop, or a trigger event was seen and the position is still open (a triggered market order is a 1 %-protected IOC, U-KR-28): an ioc reduceOnly at the collar side, at most 0.20 − COLLAR_MARGIN from mark.
- B2 (FLATTEN): ioc reduceOnly with limitPrice = mark × (1 ∓ min(0.20 − COLLAR_MARGIN, his emergency band)), role gfl, largest notional first; on outsidePriceCollar it re-prices from a fresh mark once, then the next tick.

