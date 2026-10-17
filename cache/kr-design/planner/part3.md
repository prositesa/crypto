
### 6.3 Amendment texts, ready to append (LA-KR4; minutes each; no gate)

**[A] Append to .cache/mv-design/PLAN.md:**

ADDENDUM 2026-10-16 (the lead): KRAKEN IS THE FOURTH VENUE
Source: readme row "Kraken added as a fourth exchange, the same as the others" (:174); design .cache/kr-design/PLAN.md, tasks KR0-KR25. Binds MV2-MV29 and HX-MV1..7.

- Members:
  - VenueId.KRAKEN and ContractVenue.KRAKEN_PF are appended by KR0 (after the MUT-MV round, before MV2 and P4 R5).
  - Every total table, iteration and pin includes them. "Three venues" reads "four venues" in every task not yet run: the MV12 hubs, the MV21 registry, the MV24 campaign, the MV28 page, the MV29 drill and HX-MV1..7.
  - An MV task that meets a total table before its KR twin has run adds a fail-closed Kraken row (UNKNOWN, NoRoute(KRAKEN, NOT_BUILT), CALC_FAILURE, قيد البناء) with a test that it refuses (Kraken plan KC31).
- MV2: EVERY cross-venue match, not only a multiplier match, is price-confirmed on FX-adjusted marks within map.max_price_dev. Goldens:
  - OKX QNT (36.82 against 203.96 elsewhere) gives CONFLICT;
  - OKX BB (about 1,022x the others) gives CONFLICT;
  - Kraken XBT is BTC (instruments.base).
- MV4 and 4.5:
  - E3 and the premium term measure the baseline-relative, FX-converted deviation z (Kraken plan 4.9, KR2), with the KC13 fallback;
  - route.max_cross_venue_dev_bps applies to |z|;
  - a TWO_LEG plan is not routed, so E3 does not apply to it;
  - venue.routing.order is [BINANCE, BYBIT, OKX, KRAKEN];
  - new NoRoute codes SETTLEMENT_FX_UNKNOWN and SETTLEMENT_BASIS_EXTREME.
- 4.4: "USDT valued at 1" is amended by Kraken plan 4.4 (KR1, KR12). The aggregate unit stays USDT. USD pools convert conservatively with p = the Kraken PF_USDTUSD index. BasisState latches.
- 4.7, MV15 and MV23 (before MV15 is coded):
  - two_leg.max_divergence (parity) is REPLACED by two_leg.max_adverse_widening: class H, default 0.01, the adverse change of the FX-converted ln(P_L/P_S) since entry, smaller is tighter; no lineage may exceed it;
  - legs carry SettlementAsset;
  - a Kraken leg re-evaluates funding every hour;
  - σ_1s comes from the thinner venue;
  - a mixed USD/USDT plan needs BasisState OK.
- C4 for Kraken:
  - isolation is per symbol, by PUT leveragepreferences in the trade face before the first entry and only while that symbol is flat;
  - a symbol without a preference is refused (never cross);
  - the PnL currency USD is written by mode_setup only if it is not USD, once, while flat;
  - the position mode is net by design (no write).
- C14 and MV22:
  - Kraken keys have no documented expiry: no countdown, no keepalive;
  - the key check is GET /api/auth/v1/api-keys/v3/check (general, transfer, allowedCidrBlocks).
- C23 is superseded for the slower forms by readme :174 (RULES-PRECEDENCE already says so). The millisecond form stays not adopted.
- MV27:
  - its "SL-C7 XV-CARRY" spec is renamed SL-C8 (P12 :1534 owns the registry);
  - the references to "SL-C7" for the cross-venue carry in 4.7 and 4.10 read "SL-C8";
  - the new Kraken candidates are SL-C10..SL-C12 (P12 AMENDMENT 2).
- Fees: Kraken's fee endpoints are deprecated since 2026-06-22. Kraken fees come from the fill ledger, with the published 2.0 / 5.0 bps until measured.
- 4.8 and MV13: Kraken announcements are keyless instrument diffs plus the signed /notifications after connect.
- Portal (the eight-button addendum): TEN buttons, START and STOP for Binance, Bybit, OKX, Kraken and ALL.
- LX egress: futures.kraken.com:443 only. Core makes keyless reads on the home line; signed traffic leaves from sbox through the relay. trader-brain blocks *.kraken.com and *.cryptofacilities.com.
- Section 8 costs: Kraken plan section 8. Slots: Kraken plan 6.0.

**[B] Append to .cache/p4-design/PLAN.md:**

AMENDMENT 9 2026-10-16 (the user): KRAKEN, A FOURTH EXCHANGE SETTLED IN USD
Source: readme :174; .cache/kr-design/PLAN.md 4.4, KR0, KR1, KR12. Binds R5-R14, MV14 and H1-H4.

- RiskScope VENUE(KRAKEN) is the P4 design on Kraken's multi-collateral account:
  - one pool (KRAKEN_PF, "USD");
  - wallet := collateralValue (after haircuts); margin := marginEquity; E = the smaller of the two (the R7 rule);
  - available = availableMargin, which is the "full available balance".
  - There is no conversion inside the venue layer: fractions are unit-free, and each exchange stops alone (AMENDMENT 7).
- R4:
  - MarginModel.KRAKEN_PF;
  - kraken_isolated_line: C = isolated margin + extra; m = mmr_band + taker fee; USD NOTIONAL tiers from retailMarginLevels; no deduction. ESTIMATE until P5 H5-07 compares it with the open_positions liquidation_threshold within 0.5 %;
  - funding model CONTINUOUS_HOURLY (pro rata, no timestamp).
- R5: statistics per CoinKey, unchanged; the Kraken coin comes from instruments.base (BTC for XBT).
- R7 and MV14: every aggregate sum passes through trader_domain.settlement.to_aggregate_unit:
  - USD equity × min(1, 1/p); USD exposure and loss × max(1, 1/p);
  - p = USD per USDT, from Kraken's PF_USDTUSD index;
  - stale (older than risk.inv.settlement.quote_max_age_ms, 120000) gives the worst case within risk.limits.settlement.max_usdt_usd_basis;
  - the 40 % total-loss stop sums R the same way;
  - display uses p with its age.
- R8: the risk state per scope is unchanged. Day key: Binance, else Bybit, else OKX, else Kraken (Kraken's clock from serverTime).
- R9:
  - the Kraken minimum is the size step 10^(−contractValueTradePrecision) (BTC 0.0001, about 8.2 USD, LIVE 2026-10-16); no minimum notional;
  - maxPositionSize and maxOpenInterestUsd cap the quantity (RISK.VENUE_POSITION_CAP);
  - available = availableMargin minus the funding reserve over venue.kraken.funding_reserve_h, because isolated funding is paid from the general wallet.
- R10, codes appended:
  - RISK.SETTLEMENT_BASIS_EXTREME;
  - NTC.SETTLEMENT_FX_UNKNOWN;
  - NTC.SETTLEMENT_BASIS_TWO_LEG;
  - RISK.INSTRUMENT_DISLOCATED (instruments/status experiencingDislocation; entries only);
  - RISK.VENUE_POSITION_CAP.
  - RISK.ACCOUNT_MODE_UNSUPPORTED also covers: a Kraken symbol without a leverage preference; a non-USD PnL currency; collateral other than USD, USDT or USDC in the wallet.
  - extremeVolatilityInitialMarginMultiplier can only lower leverage.
- BasisState:
  - TWO_LEG_BLOCKED at |1 − p| ≥ risk.limits.settlement.two_leg_max_basis (0.01, H);
  - EXTREME at |1 − p| ≥ max_usdt_usd_basis (0.02, H): no new Kraken entry, protection on, an e-mail;
  - each clears automatically after risk.inv.settlement.clear_s (3600) below half of its threshold;
  - it never blocks the USDT venues and never blocks a risk reduction.
- New keys (proposed defaults, not financial advice):
  - risk.limits.settlement.max_usdt_usd_basis 0.02 (H);
  - risk.limits.settlement.two_leg_max_basis 0.01 (H);
  - risk.inv.settlement.quote_max_age_ms 120000 (C);
  - risk.inv.settlement.clear_s 3600 (C);
  - venue.kraken.fee_max_taker_bps 10 (H);
  - venue.kraken.funding_reserve_h 24 (C).
- Tests: the KR1 settlement properties; MVP-8 and MVP-9 (KR12); Binance, Bybit and OKX outputs byte-identical without a USD pool.
- TwoLegIntent risk stays gross per leg (no hedge credit) unless he decides otherwise (Kraken plan Q-KR7).

**[C] Append to .cache/p5-design/PLAN.md:**

P5 AMENDMENT 6 2026-10-16 (the user): KRAKEN
Source: .cache/kr-design/PLAN.md 4.6, KR14-KR20, KR24.

- E1: VenueCapabilities(KRAKEN) as Kraken plan 4.6.
  - OWN_CLIENT_ID_RE is unchanged.
  - Kraken's acceptance of cliOrdId is settled by DR-9-V D1 (U-KR-5). clientOrderIdInvalid means HALT for Kraken and NEEDS_YOU, and the plan then gets a per-venue encoding.
- E2: SYNC_STATE, so no ACCEPTED_PENDING. The outcome is sendStatus.status; result "success" never means placed. Outcome table: Kraken plan 4.6.
- E3: recon keyed by KRAKEN:
  - accounts, openpositions, openorders (orders AND triggers), fills;
  - orders/status by cliOrdId;
  - history executions and triggers;
  - account-log, on the history pool of 100 per 10 min: at most every 300 s and after fills.
  - Exchange-generated ownership comes from fillType liquidation, partialLiquidation, assignor, assignee, unwindBankrupt and unwindCounterparty, and from the order types Liquidation, PartialLiquidation, CoveredLiquidation, Assignment, Unwind, Termination and Block.
- E7: signing in the SAFE BOX (sign/kraken.py): HMAC-SHA512 over SHA-256 of postData + nonce + the path without /derivatives, with a nonce high-water mark. POST bodies are form-encoded (flag U-KR-3).
- E8: WRITE_TABLE(KRAKEN):
  - POST sendorder, editorder and cancelorder;
  - PUT leveragepreferences (trade face; symbol flat);
  - PUT pnlpreferences (mode_setup only; USD only);
  - exact grants for POST orders/status and for GET leveragepreferences and pnlpreferences;
  - pinned as a subset of sbox kraken.json.
- E9: the Kraken private WS (the challenge signed in sbox, frames relayed): open_orders, fills, open_positions, balances, account_log, notifications_auth.
- E10 and E15: VenueProfile(KRAKEN) and PaperVenue(KRAKEN).
- E11: RateGovernor(KRAKEN): 500 cost per 10 s documented; product 250; 75 reserved for reduce, cancel and stop (SAFE BOX G13); history 50 per 10 min.
- U9: cancelallorders and cancelallordersafter are never wired.
- U10, amended for Kraken: the leverage preference per symbol before each first entry; PnL USD at activation.
- U11: the 15 bps entry slippage cap applies. Entries are ioc with limitPrice inside the 20 % collar.
- U2: resting entries on Kraken only after DR-9-V D1 proves that a reduce-only trigger rests while flat.
- H5-07: compare kraken_isolated_line with the open_positions liquidation_threshold.
- DR-9-V: the Kraken row (KR24).
- Fees: the fill ledger. A taker above venue.kraken.fee_max_taker_bps gives BLOCKED_FEES.

**[D] Append to .cache/brain-design/PLAN.md:**

Brain AMENDMENT 6 2026-10-16 (the user): KRAKEN, AND PRICE DIFFERENCES AS INFORMATION
Source: .cache/kr-design/PLAN.md 4.9, KR25.

- The charter line becomes, as a human-owned version bump: "Binance, Bybit and OKX (USDT-settled) and Kraken (USD-settled) futures. Prices on different exchanges differ by a normal, stable basis; only gaps beyond each pair's own baseline AND beyond about 20-33 bps of two-leg cost matter. A move seen on one exchange only is weaker evidence. You decide WHAT and WHEN on a coin; code chooses the venue."
- The pack's per-venue quotes section gains Kraken.
- A cross-venue block per coin. Numbers with their age, built by code, never instructions:
  - deviation per venue against its baseline;
  - funding per hour per venue and Kraken's next hourly rate;
  - the lead venue on the last move;
  - USDT/USD in bps;
  - liquidation USD per venue over 5 min;
  - the cascade flag;
  - the fixed line "Kraken alone never confirms a move".
- exclude_venues may name KRAKEN. TWO_LEG covers Kraken legs. The DRILL consent template is unchanged.
- The brains arm SL-C10 arm B and gate SL-C12 like any fast lineage (AMENDMENT 4).
- B10 egress blocks *.kraken.com and *.cryptofacilities.com.

**[E] Append to .cache/p10-design/PLAN.md:**

P10 AMENDMENT 3 2026-10-16 (the user): KRAKEN, AND THE CROSS-VENUE LAYER
Source: .cache/kr-design/PLAN.md 4.9-4.11, KR10, KR21.

- MV25 routing includes KRAKEN:
  - E3 and the premium come from the XvSnapshot;
  - the FAST latency term comes from the measured Kraken acknowledgement;
  - PreparedEntries include KRAKEN.
- The rule "avoid paying funding just before its time" is per funding model:
  - on Kraken (CONTINUOUS_HOURLY) there is nothing to dodge; the cost is pro rata over the planned hold;
  - SL-C11 is the only lineage that deliberately holds through a discrete timestamp, and only under its own Lab gates.
- OP7 features add the XV block (information only; it never opens a trade).
- OP8: the scout covers four venues; the Kraken scan poller moves by configuration (MV26).
- SL-C12 XV-CONFIRM is an ablation arm of FAST and INTRABAR lineages (KR21):
  - MissedLedger code XV_UNCONFIRMED;
  - Δc is counted in L_dec;
  - Kraken never confirms alone.
- SL-C10 arm B is a FAST lineage under arming (the cascade family of brain AMENDMENT 4).
- Kraken trade-feed liquidations (all of them, sided) feed the liquidation-cluster features (SL-C6) for Kraken coins, and the XV cascade flag.
- P10-M0: the Kraken keyless RTT and clock probe (LA-KR3).

**[F] Append to .cache/p12-design/PLAN.md:**

AMENDMENT 2 2026-10-16 (the user): KRAKEN DATA, FOUR-VENUE CONFIRMATION AND THE CROSS-EXCHANGE CANDIDATES
Source: readme :174; .cache/kr-design/PLAN.md 4.5, 4.10, 4.11, KR22; research .cache/kr-design/quant-xarb/.

- BT-5 and BT-6 import /data/archive/kraken (RC-KR2):
  - 1m trade candles of every crypto PF_ (live and delisted, each delisted series cut at its true end);
  - mark and index 1m for the top 40, plus the PF_USDTUSD and PF_USDCUSD index;
  - hourly funding (from 2025-10-15);
  - OI at 5m (from 2023-03-07);
  - liquidation volume at 1m for the top 40 and 1h for the rest;
  - daily instrument snapshots.
- BT-9: Kraken costs are maker 2.0 and taker 5.0 bps (DOC; replaced by the fill ledger once measured); spreads from recorded tops; funding continuous hourly.
- FM2: the funding of a Kraken leg = −side × |Q| × P_mark × relativeFundingRate per hour, pro rata over the hold.
- BT-10: LabVenue(KRAKEN).
- BT-13: the crash suite adds CROSS-VENUE replays at T0 of 2025-10-10, 2024-08-05, 2022-11-08..10 and 2022-06-13 on all four venues, frozen in the hashed list, run before any SL-C10 arm B trial.
- BT-16: cross-venue confirmation runs over four venues. Kraken (about 0.9 % of the volume, a follower venue) never confirms alone.
- Numbering (this plan owns the registry):
  - SL-C7 = lead-lag, with a Kraken arm (KR-FOLLOW);
  - SL-C8 = the cross-venue funding carry (the spec the MV plan called "SL-C7 XV-CARRY"), with a Kraken arm;
  - new: SL-C10 XV-DISLOC (arms A, A-M, B), SL-C11 KR-STAMP and SL-C12 XV-CONFIRM, with the exact rules, costs, sizes, kill criteria and data of .cache/kr-design/PLAN.md 4.11;
  - the USD-USDT basis is NOT a candidate (a risk input, latch and feature).
- Honest priors:
  - SL-C10 arm A: NO_EDGE (calm gaps never exceeded about 20 bps of cost at minute scale);
  - SL-C10 arm B: positive but descriptive (two events);
  - SL-C11: weak; SL-C12: unknown;
  - SL-C8 Kraken arm: small (4 trades in 94 days);
  - SL-C7 Kraken arm: weak.
- LE:
  - TrainingExample.venue_id KRAKEN;
  - L8 COST_MODEL rows for KRAKEN seeded from Kraken plan 4.5;
  - the routing formula is never learned.

**[G] Append to .cache/learning-design/PLAN.md:**

AMENDMENT 2026-10-16 (the user): KRAKEN AND THE CROSS-VENUE FEATURES
Source: .cache/kr-design/PLAN.md KR22, KR25.

- Every learning record keyed by venue gains KRAKEN: TrainingExample.venue_id, L7 throttles per (venue_id, symbol), and L8 COST_MODEL per (venue_id, family, tercile), seeded from the measured Kraken costs.
- LE12 cross-venue confirmation includes Kraken under the rule "a follower venue never confirms alone".
- The XV features (deviation, executable gap, lead venue, funding per hour per venue, USDT/USD, cascade flag) are recorded with every decision and every missed opportunity, for attribution.
- No learning layer writes a settlement threshold (risk.limits.settlement.*), the routing order or a venue switch.

**[H] Append to .cache/p17-design/PLAN.md:**

P17 AMENDMENT 3 2026-10-16 (the user): KRAKEN, TEN BUTTONS
Source: readme :174; .cache/kr-design/PLAN.md KR23.

- The Exchanges page and the controls page show TEN buttons: START and STOP for Binance, Bybit, OKX, Kraken and All ("بدء التداول لـ Kraken", "إيقاف التداول لـ Kraken").
- The Kraken card shows USD balances, with the USDT/USD line and its age, and the haircut line.
- A read-only panel, "فروق الأسعار", on the Exchanges page.
- The connect wizard for Kraken is the sealed two-field form on the safe-box page, with the KR23 checklist.
- FN rows:
  - FN4: four venue sub-rows;
  - FN12: Kraken events, with subjects starting "Kraken";
  - FN15: canaries for the Kraken secret shape (base64, 88 characters);
  - FN16: the Kraken key gate (v3/check: general, transfer, CIDR);
  - FN22: threats T-KR-01 (an unbound key), T-KR-02 (transfer permission), T-KR-03 (the consumer fee schedule), T-KR-04 (nonce reuse) and T-KR-05 (a USDT depeg);
  - FN28: the guard table row;
  - FN29: DR-9-V for Kraken;
  - FN34: the wizard step;
  - FN35: the rehearsal with four venues.

**[I] Append to .cache/linux-design/PLAN.md:**

LX AMENDMENT 6 2026-10-16 (the user): KRAKEN
Source: .cache/kr-design/PLAN.md 4.3, LA-KR2.

- L9 egress:
  - trader-vps adds futures.kraken.com:443 (keyless public REST and WS, home line);
  - trader-sbox adds futures.kraken.com:443 (signed traffic, through the fixed-IP relay);
  - api.kraken.com, demo-futures.kraken.com, api.futures.kraken.com and FIX hosts are NOT allowed.
- The wrapper `trader-vault venue connect kraken` runs in trader-sbox.
- trader-brain blocks *.kraken.com and *.cryptofacilities.com.
- L12 early portal: four venue cards, read-only.
- The recorder and archive (RC-KR2 to RC-KR4) stay keyless on the home line.

**[J] Hand-off to .cache/si-design/PLAN.md (fills U10; append as "6.C KRAKEN ROWS"; KR15 builds it, SI4 writes the signer to it):**

Host: futures.kraken.com:443 only, for REST and wss /ws/v1.
- api.futures.kraken.com (direct access) would be a new host, which is a safe-box change and is not requested.
- api.kraken.com and demo-futures.kraken.com are refused by name.

Signer (sign/kraken.py):
- Authent = base64(HMAC-SHA512(base64decode(secret), SHA256(postData + nonce + endpointPath))).
- endpointPath is the request path with the leading "/derivatives" removed (DOC example "/api/v3/orderbook").
  - For /api/history/v3/... and /api/auth/v1/... the form is flag KRAKEN_AUTH_PATH_FORM (U-KR-2): FULL by default, settled by RC-KR1.
- postData is the exact URL-encoded string sent: the query for GET, the form body for POST and PUT (flag POST_BODY_FORM, U-KR-3).
- Headers: APIKey, Nonce, Authent.
- The nonce is strictly increasing per key: max(hwm + 1, Kraken-corrected now in ms). The hwm is persisted every 10 s; after a restart the counter resumes at the persisted hwm + 10,000.
- WS challenge: signed_challenge = base64(HMAC-SHA512(base64decode(secret), SHA256(challenge))). The DOC vector c100b894-1729-464d-ace1-52dbce11db42 gives 4JEpF3ix...lMb3A== (known-answer test; reproduced in .cache/kr-design/integration/kraken_key_check.py --selftest).
- Never returns key bytes, a signature or a signed request.

Write rows (EXACT; closed parameter schemas; an unknown parameter is refused):

| Row | Method and path | Rules |
|---|---|---|
| KR-W1 | POST /derivatives/api/v3/sendorder | symbol in the guard's own admitted crypto PF_ set; side buy or sell; size > 0, a multiple of the step; cliOrdId matches OWN_CLIENT_ID_RE (with gps, gfl); RISK_INCREASING only when orderType ∈ {lmt, post, ioc, fok} WITH limitPrice and reduceOnly absent or false; orderType ∈ {stp, take_profit, trailing_stop, mkt} ONLY with reduceOnly=true; stp and take_profit need triggerSignal=mark and stopPrice; limitPriceOffsetValue and limitPriceOffsetUnit only on a reduce-only stp or take_profit; trailingStopMaxDeviation and trailingStopDeviationUnit only on a reduce-only trailing_stop; processBefore allowed; broker absent |
| KR-W2 | POST /derivatives/api/v3/editorder | by cliOrdId (or orderId) of an OWN order; editing an entry is re-checked as risk-increasing; a stop may move only to at or tighter than its declared stop (G14); qtyMode absent |
| KR-W3 | POST /derivatives/api/v3/cancelorder | by cliOrdId (or orderId) of an OWN order; G14 protects the only acknowledged stop |
| KR-W4 | PUT /derivatives/api/v3/leveragepreferences | symbol admitted; maxLeverage REQUIRED (absence would set CROSS), an integer 1..50 within G7; only while the guard's own read shows no position and no open order on that symbol; SETTING |
| KR-W5 | PUT /derivatives/api/v3/pnlpreferences | pnlPreference=USD only (symbol optional); only while the account is flat by the guard's own read; SETTING (a mode toward USD, G15) |

Signed reads:
- free for GET under /derivatives/api/v3 and /api/history/v3 (every write there is POST or PUT);
- the exact row POST /derivatives/api/v3/orders/status (a read);
- GET /api/auth/v1/api-keys/v3/check (exact).

Refused by name (pinned by a frozen test):
- /derivatives/api/v3/{batchorder, cancelallorders, cancelallordersafter, withdrawal, transfer, transfer/subaccount, subaccount/*, unwindqueue, assignmentprogram/*, rfqs/*, rfq-assignment/*, options-mm-*, portfolio-margining/*};
- the withdrawal to the spot wallet;
- PUT self-trade-strategy; DELETE pnlpreferences;
- every /derivatives/api/v4 write;
- every other /api/auth/v1 path;
- every api.kraken.com path; FIX.

Private WS, relay only: the outbound frames are {"event":"challenge","api_key"}, subscribe and unsubscribe for feed ∈ {open_orders, open_orders_verbose, fills, open_positions, balances, account_log, notifications_auth} with api_key, original_challenge and signed_challenge, and pings. (Kraken has no order entry on WS.)

Guard notation and rules for KRAKEN:
- E_kr = min(collateralValue, marginEquity) in USD from the guard's own GET /accounts.
- Over all venues (G8, G9 T, G10, G11), a USD amount enters the sum through the conservative factors with the guard's OWN keyless read of PF_USDTUSD indexPrice (at most every 60 s; older than 120 s gives the worst case within 0.02). This replaces "USDT and USDC count 1:1" for USD pools only.
- W for Kraken uses the linear formula with f_v = 0.0006 and a = 0.002 (the defaults).
- RISK_REDUCING: a cancel of an own id; sendorder with reduceOnly=true; editorder tightening a reduce-only stop.
- G2: from v3/check. general must be FULL_ACCESS; transfer must be NO_ACCESS on every venue's key or ALL venues block (SG5); allowedCidrBlocks must contain the fixed IP /32, else KRAKEN is blocked until his act.
- G4: entries only as KR-W1 risk-increasing forms (LIMIT with a price).
- G13: Kraken buckets: 250 cost per 10 s for the product, 75 reserved for risk-reducing; history 50 per 10 min.
- G15: KR-W4 and KR-W5 only. No KR-W4 within 150 ms after an own taker request on that symbol (maker protection refuses settings writes while a request is held).
- B1 (PROTECT_MISSING): sendorder stp, reduceOnly=true, triggerSignal=mark, stopPrice = the declared stop, no limitPrice, role gps. If the mark is already through the stop: an ioc reduceOnly at the collar side.
- B2 (FLATTEN): ioc reduceOnly with limitPrice = mark × (1 ∓ min(0.20, his emergency band)), role gfl, largest notional first.

### 6.4 Router changes (lead actions LA-KR5 to LA-KR7; Docker tests first, as for venues.py)

**RC-KR1. kraken_key_check.py.** Draft: .cache/kr-design/integration/kraken_key_check.py, reviewed in full (K13).

Two changes before deploying:
1. The PnL lines. When the PnL currency is not USD, print "the program sets it to USD once while the account is flat; or set it yourself in Kraken Pro" and do NOT mark NOT READY (KC6). Also print which signed path form worked, as it does now (it settles U-KR-2).
2. Print the nonce note "run this before connecting the key in the portal; afterwards it may report one nonce refusal, which is harmless", and keep "run alone in its own window".

Deploy as /home/trader/kraken_key_check.py with --selftest. It sends signed GETs only, uses hidden prompts and prints nothing secret.

**RC-KR2. .cache/venues/venues.py: Kraken added (governed by /data/archive/venues.enabled).**

Code:
- VENUES = ("bybit", "okx", "kraken");
- KRAKEN_API = "https://futures.kraken.com";
- KRAKEN_RPS = float(env VENUES_KRAKEN_RPS, "2"); KRAKEN_WORKERS = 1;
- an Api object for Kraken with a wrapper, because three answer shapes exist:
  - charts {candles, more_candles};
  - analytics {result: {timestamp, data, more}, errors};
  - REST {result, ...} with the four error shapes;
- strikes: 2 consecutive answers of 429, 1015 or 403 stop Kraken until the next run, and apiLimitExceeded is treated the same;
- KRAKEN_SYMBOL_RE = r"PF_[A-Z0-9]{1,30}USD";
- safe_path, parse_args and USAGE accept kraken;
- start-venues.sh: `case bybit|okx|kraken`.

Universe:
- GET /derivatives/api/v3/instruments, plus ?expired=true (delisted PF_ kept);
- daily snapshots to kraken/instruments/ALL/;
- crypto by the 13-category allow-list.

Datasets (gzip CSV per symbol, with the Bybit month and day sealing rules):

| Dataset | Source | Scope | Columns |
|---|---|---|---|
| klines_1m | /api/charts/v1/trade/{sym}/1m?from&to (2,000 a call; follow more_candles) | every crypto PF_, live from openingDate; delisted ones in stage 2, cut at the last funding row + 1 h, else the last minute with volume > 0 | open_time_ms, open, high, low, close, volume |
| mark_1m, index_1m | /api/charts/v1/{mark,spot}/{sym}/1m | top 40 by 24 h volume, plus the index of PF_USDTUSD and PF_USDCUSD | open_time_ms, open, high, low, close |
| funding_1h | /derivatives/api/v3/historical-funding-rates?symbol= (all rows in one call; then only new rows) | every PF_ | funding_time_ms, funding_rate_abs, funding_rate_rel |
| oi_5m | /api/charts/v1/analytics/{sym}/open-interest?since&interval=300 (2,000 buckets a call; an empty window with more=true steps since forward by 2,000 × interval) | every crypto PF_, from 2023-03-07 | timestamp_ms, oi_open, oi_high, oi_low, oi_close |
| liqvol_1m, liqvol_1h | /api/charts/v1/analytics/{sym}/liquidation-volume, intervals 60 and 3600 | 1m for the top 40, 1h for the rest; every crypto PF_ at 1m from the first sync on | timestamp_ms, liquidation_volume |

Time units: analytics timestamps are SECONDS except funding (ms). The fetcher writes ms everywhere.

- Optional, off by default: public executions for the top 5 inside hours whose liquidation volume is in the top 1 % (sided liquidation history). A few thousand calls.
- Schedule: the daily 16:00 UTC loop, with the others (Kraken days are UTC).
- Size (COMPUTED or ESTIMATE):
  - stage 1 (live): about 250k calls (klines about 125k, mark and index about 65k, liqvol 1m about 32k, oi about 25k), about 35 h at 2 req/s;
  - stage 2 (delisted): up to about 115k calls, about 16 h;
  - about 8-11 GB of gzip on disk;
  - daily: about 740 calls (about 6 min) and about 25-35 MB.
- Terms: Kraken's Global Terms §8 allow use "for your own benefit"; §9 forbids bots and scrapers on "Our Content". Kraken's own API docs publish a historical-data guide for paginated collection "for backtesting and research". This is the same class of risk he accepted for Bybit: personal research only, no redistribution, a gentle pace. The switch is venues.enabled.
- Tests: tests/test_kraken.py with fakes. Cases: the three answer shapes, paging, the empty-window step, the time units, the delisted cut, strikes, safe_path.

**RC-KR3. .cache/recorder/tape_recorder.py: Kraken streams.**
- One WebSocket to wss://futures.kraken.com/ws/v1:
  - feed trade for every live PF_ (all 207, so non-crypto liquidations are recorded too), the list refreshed hourly from /instruments, new listings subscribed;
  - ping every 30 s;
  - on reconnect: resubscribe and write a gap row.
  - Stored as /data/tape/kraken/trades/YYYY-MM-DD.jsonl, one {"rt", "m"} row per message, gzipped daily by the existing DayFiles path.
  - Every trade type is kept. Types other than fill (liquidation, partialLiquidation, "partial liquidation", assignment, termination, block) are the Kraken counterpart of !forceOrder@arr, with the taker side and EVERY print, not one a second.
- REST /derivatives/api/v3/tickers every 60 s to /data/tape/kraken/tickers/: mark, index, bid and ask, funding absolute, relative and predicted, OI, 24 h volume, and the PF_USDTUSD index (the USDT/USD history).
- REST /instruments/status every 5 min, writing changes only, to /data/tape/kraken/status/.
- REST /orderbook (full depth, trimmed to 20 levels per side) for the 13 Kraken-floor coins every 30 min, evenly spaced, to /data/tape/kraken/depth/.
- record_stream gains an optional subscribe-message argument; the Binance streams stay byte-identical.
- Funding snapshots of the other venues every 5 min, for SL-C8 and SL-C11 evidence, to /data/tape/funding/{bn,by,ok}/:
  - Binance /fapi/v1/premiumIndex (weight 10);
  - Bybit /v5/market/tickers?category=linear;
  - OKX /api/v5/public/funding-rate?instId=ANY.
- ESTIMATE: trades 25-60 MB a day gzip; tickers about 46 MB a day; depth about 5 MB; funding about 60 MB.

**RC-KR4. .cache/recorder/xv_tops.py: the cross-venue top-of-book recorder (new, in the recorder process family, own flock /data/tape/.xv.lock, started by start-recorder.sh).**
- Coins: the 13 Kraken-floor coins (BTC, ETH, ZEC, SOL, XRP, NEAR, HYPE, DOGE, STRK, LINK, BNB, TAO, ADA), mapped by an FX-free name table with a price check at start (ratios within 2 % after the 1000x units).
- Streams:
  - Binance <sym>@bookTicker on fstream's routed /market/ws path;
  - Bybit orderbook.1.<sym> on wss://stream.bybit.com/v5/public/linear;
  - OKX bbo-tbt on wss://ws.okx.com:443/ws/v5/public (never 8443);
  - Kraken book for the 13 PF_ (a local book with seq checks; top extracted).
- Rows (venue, symbol, bid, ask, bid_qty, ask_qty, exchange_ts, rt_ns), written on change, conflated to at most one row per 100 ms per (venue, symbol), to /data/tape/xv/YYYY-MM-DD.jsonl, gzipped daily, with a 90-day prune.
- Plus a 1 s row of Kraken's PF_USDTUSD index from the RC-KR3 poll, joined in later analysis (no extra request).
- ESTIMATE:
  - stored about 0.3-0.5 GB a day gzip (about 30-45 GB at the 90-day prune);
  - CPU about 0.1-0.2 core (about 1,500-3,000 messages a second at about 60 µs each, P10 AMENDMENT 1);
  - INBOUND traffic about 20-30 GB a day, mostly Kraken's full-depth book deltas (LIVE: 194 KB/s for two Kraken books plus trades).
  - If his internet plan is capped (Q-KR10), the Kraken books are cut to BTC, ETH, SOL, XRP, DOGE and LINK.
- Tests: in .cache/recorder/tests: fakes for the four venues, a book seq gap leading to a resubscribe, conflation, the flock, the prune.

=====================================================================================================
## 7. HARDENING ROUND (independent adversaries after KR24, with or after the HX-MV round; each writes findings, then a fix round)
=====================================================================================================

- HX-KR1, settlement and identity adversary:
  - FX misuse (a USD amount summed as USDT through any path);
  - a stale or poisoned quote (p from the mark, a frozen index);
  - a depeg path from 0.9986 to 0.95 and back (latch flapping, hysteresis);
  - XBT against BTC;
  - the QNT and BB aliases; 1000x units;
  - a stablecoin, RWA or tradfi contract admitted;
  - delisted flat candles in the Lab.
- HX-KR2, write-containment and outcome adversary on FakeKraken:
  - rejects carried under result "success";
  - the four error shapes; WS alerts;
  - every NEVER path of [J] (FORBIDDEN_CALLED);
  - an entry on a cross (no preference) symbol;
  - PnL writes while not flat;
  - cancelallorders, batchorder and transfer;
  - the api.kraken.com and demo hosts;
  - an editorder that loosens a stop;
  - a leverage PUT without maxLeverage.
- HX-KR3, signing, nonce and clock adversary:
  - nonce regression after a restart or a clock step;
  - duplicate nonces across two sbox instances (the flock);
  - endpointPath with /derivatives; decoded against encoded postData;
  - a forged challenge;
  - a key swap mid-flight;
  - CIDR removed at Kraken mid-LIVE (the poll finds it).
- HX-KR4, two-leg and XV adversary:
  - mixed legs during a depeg;
  - Kraken's synchronous acknowledgement against Bybit's asynchronous one;
  - a maker-protection hold;
  - baseline poisoning (a slow drift absorbed by b while a two-leg is open; the entry-relative exit must still hold);
  - SL-C12 adding latency to the fast path beyond K6;
  - a Kraken-alone confirmation.
- HX-KR5, data-fidelity adversary:
  - all 13 doc/live discrepancies in FakeKraken and the parsers;
  - book seq gaps under load; a full-depth snapshot of more than 3,000 levels;
  - Cloudflare 429, 1015 and 403;
  - recorder gap rows; archive strikes;
  - analytics time units.
- HX-KR6, mutation round: every KR mutation and meta-mutation, twice, then the fix round.
- Verifier MV-V-KR: runs after HX-KR1..6 and the HX-MV round. It writes the KRAKEN phase_gate row from which VenueLicence(KRAKEN) is minted. Under "launch together" (KC32), GO LIVE waits for it unless he answers Q-KR16 otherwise.

=====================================================================================================
## 8. RUNTIME AND RESOURCE COST ON THE ROUTER
=====================================================================================================

| Item | Cost | Basis |
|---|---|---|
| Kraken hub (core) | WS ticker for at most 40 symbols at about 1-1.6 Hz (≤ 65 msg/s) plus books for at most 10 armed or held symbols (BTC alone about 600 deltas/s); worst case about 1,500 msg/s, about 0.1-0.15 core at 55-60 µs per message | LIVE ws-probe rates; P10 AMENDMENT 1 per-message cost; ESTIMATE |
| Kraken scan poller | 2 requests a minute: /tickers 136 KB (about 32 KB gzip) and /instruments/status; about 0.2 GB a day raw | LIVE sizes |
| XV monitor | 40 coins × up to 6 pairs at 1 Hz (4 Hz for 13): about 0.01 core | ESTIMATE; KR2 arm64 check |
| Memory | about +80-150 MB in core (full-depth books of 3,000+ levels for BTC, the instrument table of 229 rows, XV windows of 3,600 samples per pair) | ESTIMATE |
| Safe box | HMAC-SHA512 sign 3.3 / 5.9 µs p50 / p99 on the laptop (SAFE BOX E22), at most about 40 µs on the router | LIVE laptop × 5-6.3 |
| Kraken private budget | product at most 250 cost per 10 s; recon polls about 8 cost a minute; account-log at most 10 per 10 min | DOC costs |
| Binance request weight | nothing new from the product. The recorder adds premiumIndex weight 10 every 5 min | DOC weights |
| Bybit and OKX budget | the recorder adds 1 Bybit tickers call (678 KB) and 1 OKX funding call every 5 min | LIVE sizes |
| Recorder (RC-KR3) | trades 25-60 MB a day gzip; tickers about 46 MB a day; depth about 5 MB; funding snapshots about 60 MB | ESTIMATE; LIVE gzip size |
| XV tops (RC-KR4) | stored 0.3-0.5 GB a day gzip, 90-day prune (about 30-45 GB); CPU about 0.1-0.2 core; INBOUND about 20-30 GB a day | ESTIMATE from LIVE 194 KB/s for two Kraken books |
| Archive (RC-KR2) | first fetch about 365k calls (about 51 h at 2 req/s, over 2-3 days), about 8-11 GB; daily about 740 calls (about 6 min), about 25-35 MB | COMPUTED or ESTIMATE |
| Disk total | about 0.5 GB a day new tape plus about 11 GB once; NVMe 869 GB free; the 10 % reserve rule of readme :169 is untouched | ESTIMATE |
| Gate time | about +40-80 s per leg after all KR tasks (a fourth Fake with about 170 fidelity rows, fixtures, three property files); container leg +2-4 min | ESTIMATE |
| Agent time | 26 tasks plus 6 adversaries, the verifier and the fix round: about 25-35 h. On the main tree: KR0 and KR1 now (about 2 h); KR12, KR15, KR18, KR19, KR21, KR23 and KR24 on the critical path (about 6-8 h). The rest runs in the parallel lane | ESTIMATE at 45-60 min per task |

Honest notes:
- Because Kraken launches together with the others, GO LIVE now waits for the Kraken lane too. Its tasks mirror the Bybit and OKX ones, so most of them can run beside them.
- What cannot work from the router, plainly:
  - millisecond cross-venue arbitrage;
  - cross-venue market making;
  - simultaneous fills of two legs;
  - moving collateral between exchanges;
  - co-location or the direct-access host;
  - thousands of taker trades a day (costs about 10 bps per Kraken round trip on BTC and about 20-33 bps per two-leg round trip).

=====================================================================================================
## 9. OPEN QUESTIONS FOR THE USER (the recommended default is taken unless he says otherwise)
=====================================================================================================

| # | Question | Recommended default |
|---|---|---|
| Q-KR1 | Which Kraken contracts to trade? | Crypto PF_ perpetuals only (163 today, of which 13 pass his liquidity floor). The xStocks, equities, commodities, pre-IPO, FX, index, stablecoin and RWA perpetuals are watched and recorded, never traded. The inverse PI_ and FI_ contracts (delisted on October 30) and the dated FF_ contracts are never used |
| Q-KR2 | Collateral in the Kraken derivatives wallet | USDT, like the other exchanges (0 % conversion fee; a 0.5 % haircut, about 1 USD of margin on 200). Option: USD, which he converts himself once (no haircut and no USDT exposure on that account). Never other coins |
| Q-KR3 | PnL currency | USD on every market. The program sets it once while the account is flat if it is not USD |
| Q-KR4 | Routing tie order | Binance > Bybit > OKX > Kraken |
| Q-KR5 | A separate Kraken SPOT read key only to read the fee tier | No. Fees are learned from fills; the first drill fill proves the rate |
| Q-KR6 | Kraken demo keys or a sub-account | No and no. The demo no longer exists (K2) |
| Q-KR7 | Two-leg risk: count each leg in full (no hedge credit), or as one pair risk (about 5-15 times larger useful size) | Gross per leg until a two-leg strategy passes the Lab; then the bot may propose the change to him by e-mail (it touches the SAFE BOX ceiling guard) |
| Q-KR8 | The two-leg adverse-widening limit | 1 % (class H). The cascade arm is tested within it; widening it is his decision |
| Q-KR9 | USDT/USD latches | Mixed USD/USDT two-legs stop at 1 %; new Kraken entries stop at 2 %; each clears by itself after 60 min below half its threshold |
| Q-KR10 | Start recording now: all Kraken trades and liquidations, Kraken tickers every 60 s, other venues' funding every 5 min, and the four-venue top of book for 13 coins (about 20-30 GB a day of internet traffic, 0.3-0.5 GB a day of disk, 90-day prune) | Yes. If his internet plan has a data cap: the top of book for 6 coins only |
| Q-KR11 | The Kraken history archive (about 8-11 GB, about 2 days to fetch, then about 6 min a day), for personal research only, the same class of terms risk he accepted for Bybit | Yes |
| Q-KR12 | If the Kraken key form offers no IP restriction, or the bound key fails on futures.kraken.com | He asks Kraken support (or an account manager) for an IP-restricted key. Meanwhile no unbound key is used without his explicit yes |
| Q-KR13 | Kraken coins below his 5 M USD floor as carry legs (for example BAT, the largest funding gap) | No. The liquidity limits stay unchanged |
| Q-KR14 | If his account is on Kraken's 0.25 % "consumer" fee schedule | Kraken stays blocked and he is asked to trade through Kraken Pro's futures schedule (0.02 / 0.05 %) |
| Q-KR15 | Kraken's own notices | Instrument-list changes always (keyless); Kraken's maintenance notifications after the key is connected |
| Q-KR16 | If only Kraken is late at GO LIVE time | Wait for all four (his decision to launch together). Alternative he may choose: launch three, and Kraken joins by itself when its checks pass |

=====================================================================================================
## 10. UNVERIFIED ITEMS AND THE STEP THAT SETTLES EACH
=====================================================================================================

| # | Item | Settled by |
|---|---|---|
| U-KR-1 | The Futures key form has an IP-restriction field, and a key bound to 84.8.101.215 works on futures.kraken.com behind Cloudflare | RC-KR1 through the relay (200) and from the home line (401) |
| U-KR-2 | The signed path form for /api/auth/v1/api-keys/v3/check and /api/history/v3 (full or short) | RC-KR1 prints the form that worked; flag KRAKEN_AUTH_PATH_FORM |
| U-KR-3 | POST parameters as a form body or as a query, and postData for each | DR-9-V D1 (the first signed write); FakeKraken accepts both behind POST_BODY_FORM |
| U-KR-4 | The key-check field "transfer" equals the UI's "Withdrawal API" | RC-KR1 output against what he set. The rule is conservative either way |
| U-KR-5 | Kraken accepts our 32-character dash-free cliOrdId (the WS docs say UUID) | DR-9-V D1 (clientOrderIdInvalid otherwise) |
| U-KR-6 | His real fee schedule (0.02 / 0.05 % or the 0.25 % consumer schedule) | DR-9-V D6 |
| U-KR-7 | His platform (payward_digital_solutions expected) and its margin schedule | GET accounts and /trading/instruments at connect; fixedLeverageTooHigh in D2 |
| U-KR-8 | No key expiry or inactivity deletion; the USDT haircut (0.5 %) and the conversion spread | FakeKraken switch KEY_EXPIRES; the connect read and D6 |
| U-KR-9 | Triggers appear in /openorders and in history/triggers; a reduce-only stp rests while flat; whether cancelallorders cancels triggers (irrelevant: never wired) | DR-9-V D1 and D3 |
| U-KR-10 | Exact private feed names and snapshot shapes (open_positions or open_position) | the A7 shape fingerprint at connect; FakeKraken |
| U-KR-11 | Rate-limit scope: per key, per account or per IP (the spec text says "the calling IP address") | the campaign logs after launch; the governor assumes per IP |
| U-KR-12 | Cloudflare limits on the public charts, analytics and history endpoints at 2 requests a second | RC-KR2's first fetch, with strikes |
| U-KR-13 | Router RTT and clock offset to Kraken, through the relay and on the home line (laptop: 95-105 ms) | LA-KR3; DR-9-V D8 for the order RTT |
| U-KR-14 | The funding history start (2025-10-15T08:00Z): a fixed cutover or a daily rolling window (K3 shows it does not roll hourly) | LA-KR3 re-reads it the next day |
| U-KR-15 | The official Kraken page URL for Futures API keys (support article 360022839451) | KR3 reads the official page |
| U-KR-16 | The liquidation fee details for Multi-M (full: 50 % of the minimum MM; partial: price distance) | KR18 profile; the first liquidation sample, if any |
| U-KR-17 | The complete set of live trade types on the WS feed (both partial-liquidation spellings already seen) | RC-KR3's first-day log |
| U-KR-18 | The location of Kraken's matching engine (London, Equinix, per the colocation guide) and the Cloudflare path | honesty only; not needed by the design |
| U-KR-19 | The legal reading of Kraken's terms (§8 own benefit, §9 no bots) for the archive | his accepted risk class (Bybit precedent); the lead re-reads the terms at RC-KR2 |
| U-KR-20 | Saudi residence: whether Kraken Pro shows a non-EEA client a questionnaire | his verification in the app |
| U-KR-21 | A maker-protection hold on our taker orders (74 thin crypto markets; none of the 13 tradable today) | FakeKraken switch; measured if a held coin ever passes the floor |
| U-KR-22 | Whether WS permessage-deflate is negotiated with Kraken (CPU against traffic) | RC-KR4's first day: traffic and CPU recorded |
| U-KR-23 | The seconds-scale behaviour of cross-venue gaps and lead-lag (only minute-scale was measured) | 60 days of RC-KR4 data (SL-C10 A, SL-C7 Kraken arm, SL-C12) |
| U-KR-24 | The cascade edge (two events at 1-minute resolution, without crash spreads or outages) | the BT-13 cross-venue replays, then forward evidence (SL-C10 B) |
