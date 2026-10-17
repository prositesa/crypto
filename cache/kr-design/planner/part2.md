
=====================================================================================================
## 5. STANDING LAWS FOR EVERY TASK, AND THE GATE
=====================================================================================================

### 5.1 Laws (the MV laws of .cache/mv-design/PLAN.md 5.1 apply unchanged; these add to them)

1. Read first:
   - this plan;
   - the MV plan with its addenda;
   - the task's sections of the owning plans with EVERY amendment at their end: P4 up to AMENDMENT 9, P5 up to AMENDMENT 6, brain up to AMENDMENT 6, P10 up to AMENDMENT 3, P12 up to AMENDMENT 2, P17 up to AMENDMENT 3, LX up to AMENDMENT 6, and the SAFE BOX plan with its Kraken hand-off;
   - the readme rows cited (:156-:174).
2. One engineer at a time on the same tree.
   - Never touch C:/Users/NSDAA/CRYPTO-brain. KR25 is done by the brain lane after MERGE-A.
   - Never touch another phase's uncommitted files except where the task names them.
   - A task marked parallel touches new files only. The lead MAY run it in a worktree seeded with a byte-identical copy of the main tree.
3. The exchange:
   - read-only for every task;
   - order flow only through the Phase 5 order manager and the safe box (ExecEngine after RiskEngine and LiveGate, then sbox gate.write), and only in KR16-KR20 and KR24;
   - tests use FakeKraken (and the other Fakes), SimExchange or recorded fixtures ONLY; no test sends a request to a non-loopback origin;
   - the production-wiring spy keeps zero non-GET requests to futures.kraken.com until the live lock AND VenueLicence(KRAKEN) exist;
   - Kraken has NO testnet (K2). Nothing is "tried on Kraken" before the drill.
4. Kraken hosts: futures.kraken.com:443 only, REST and wss /ws/v1. Never api.kraken.com (spot), demo-futures.kraken.com, api.futures.kraken.com (direct access) or a FIX host. Each is a static finding.
5. Hard limits:
   - every new key in this plan is class H (HUMAN-owned, AI reach NEVER), class C (code constant he may configure, AI reach NEVER) or a venue.* switch;
   - no learning layer writes a settlement threshold, a route rule, a venue switch, a key or a mode;
   - "proposed default, not financial advice, to be calibrated" is the label on every numeric limit.
6. Nothing trades without the brains (readme :151).
   - Every Kraken entry, add or two-leg entry carries a valid authority on its reference symbol.
   - The drill needs a brain DRILL consent.
   - Risk-reducing actions and his manual book are the only exceptions.
7. Forbidden: spot orders, ever; transfers; withdrawals; sub-account and account-level writes; cancel-all; cancel-all-after; batchorder. The only Kraken settings writes are:
   - PUT leveragepreferences, with maxLeverage, per symbol, while that symbol is flat;
   - PUT pnlpreferences, USD only, in mode_setup, while flat.
8. Settlement: no code may add a USD amount to a USDT amount except through trader_domain.settlement.to_aggregate_unit. Static rule SET-1 (KR1) enforces this in risk_*.py, venue*.py, two_leg.py and xv.py.
9. Secrets:
   - never in code, tests, logs, portal JSON, SSE, e-mail or prompts; tests use canaries (a base64 64-byte canary private key);
   - intake only through the sealed envelope on the safe-box page or the shell wrapper;
   - commands that print secret-adjacent material are labelled SECRET OUTPUT and run alone (MEM "Isolate secret output").
10. No downloads of packages, wheels, images, fonts or JS libraries. No new Python dependency: HMAC-SHA512 and base64 come from the stdlib.
11. Static pins change only in the task that names them: scope tables, KR_GRANTS, verb lists, the key registry, the code catalogue, import-linter contracts and the safe-box allow-list. Never widen a table to make a test pass.
12. Git: engineers make no git writes. The lead commits only when the user asks.
13. Docs against live: Kraken's docs disagree with the live service in at least 13 places (kraken-api report, section O). Parsers follow the LIVE fixtures. Each discrepancy is a named test in KR6 or KR8.
14. UNVERIFIED facts sit behind a capability flag that defaults to the conservative branch.
    - The flag names its U-KR item (section 10).
    - No task flips a flag without the evidence row.

### 5.2 THE GATE (every task leaves it GREEN)

- (a) `C:/Python314/python.exe -I scripts/linux_gate.py gate --label KR<n>`
  - tools: ruff check, ruff format --check, mypy --strict, lint-imports and lock verify;
  - plus the full pytest suite in legs A and B;
  - ledger-exact while scripts/linux_ledger.json exists (set equality, fingerprints, skip ceilings); strict once LX L7 deletes it.
- (b) `C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label KR<n>`, for tasks marked arm64: signing, book sync, hub perf, routing perf and the XV monitor. The task extends ARM64_SPOT_TESTS where it says so.
- (c) `C:/Python314/python.exe -I scripts/linux_gate.py container --label KR<n>` (from LX L9), for tasks marked container.
- The safe-box task (KR15) also runs the tests/safebox suite, as the SAFE BOX plan's gate says.

Mutation discipline:
- each listed mutation is applied by a scratch script under C:/Users/NSDAA/CRYPTO/.cache/kr-impl/KR<n>/, one at a time;
- the named test must go RED, then the tree is restored and the gate re-run GREEN;
- the verifiers re-run every list twice;
- a surviving mutation is a finding to fix, never a test to delete.

Do not:
- retry a failure away;
- raise a skip ceiling;
- add a ledger entry.

A failure that does not reproduce is root-caused. Run the full gate ONCE per task, with targeted leg-B runs while working.

### 5.3 User decisions bound (docs/spec/readme-answers.md line numbers)

| Row | Decision | Where bound |
|---|---|---|
| :174 | Kraken is the same as the others in everything: adapter, market data, recorder, archive, key check and atomic swap, five start and five stop buttons, per-exchange stops, fixed IP, SAFE BOX allow-list, brains and learning across four, launch together. Price differences are used as information and as slower-form Lab candidates; the millisecond form is not attempted | whole plan |
| :156, :157 | built now; his only act is connecting the key; one GO LIVE press; exchanges launch together | KR19, KR24; KC32 |
| :161, :162 | per-exchange buttons; key check before save, every problem listed in Arabic; atomic swap | KR19, KR23, RC-KR1 |
| :158, :159 | MV defaults: Q1 crypto only, Q6 modes once while flat, Q7 never cross, Q10 one bet, Q14 the C26 pause, Q16 drill consent, Q17 no dead man, Q18 two-leg strategies after the Lab, Q21 no demo keys | KC4, KC5, KC6; KR13, KR24 |
| :160 | fixed IP 84.8.101.215 through the relay | KC22; RC-KR1; LA-KR2 |
| :164 | full available balance | 4.4 (availableMargin) |
| :166 | liquidity limits; capacity per strategy | 4.4; 4.11 |
| :168 | his ceilings; each exchange stops alone | P4 AMENDMENT 9 |
| :169 | record everything; use the disk, keeping 10 % free | RC-KR3, RC-KR4, KR9, KR10 |
| :171-:173 | full freedom inside the box; SAFE BOX | KR15; KC20, KC21 |
| :147, :150, :151 | SL-C1..SL-C6; fast path armed by the brains; nothing trades without the brains | 4.11; KR21 |

=====================================================================================================
## 6. TASKS (dependency order; one engineer at a time on the same tree)
=====================================================================================================

Sizes: S = up to 1 day, M = 1-3 days, L = 3-6 days (plan convention; agents measured about 45-60 min per task).

Every task ends with:
- its gate legs;
- its mutations killed;
- a short note in .cache/kr-impl/KR<n>/;
- its "Must NOT" honoured.

### 6.0 Slotting (names of .cache/ROADMAP.md, the MV plan and the SAFE BOX plan)

Lanes:
- "main" is the sequential main tree.
- "parallel" means new files only, eligible for a worktree; started early, it does not lengthen the critical path.
- Kraken launches with the others (KC32), so every task must be done before GO LIVE.

| KR | Runs after | Must land before | Lane |
|---|---|---|---|
| KR0 | MV1 and the MUT-MV fix round (done, uncommitted) | MV2 and #6 P4-R5 | main (NOW) |
| KR1 | KR0 | #6 P4-R5 | main (NOW) |
| KR2 | KR1 | MV4 | parallel |
| KR3 | MV4, KR2 | MV25 | parallel |
| KR4 | MV5 | KR6 | main |
| KR5 | MV6 | KR6 | parallel |
| KR6 | MV8, KR4, KR5, LA-KR1 | KR7 | parallel |
| KR7 | SI4 (sign/kraken.py per [J]), MV10, KR6 | KR8 | main |
| KR8 | MV11, KR7 | KR9 | main (tests only) |
| KR9 | MV12, KR8 | KR10 | main |
| KR10 | KR9, KR2 | MV25 if possible (E3 has a fallback) | main |
| KR11 | MV13, KR7 | OP-9 | main |
| KR12 | MV14 | #18 P4-R12 | main |
| KR13 | MV15 (built with the [A] widening rule) | MV23 | main |
| KR14 | MV16, KR8 | KR16 | main (tests only) |
| KR15 | SI6, KR14 | KR16 | main (safe box) |
| KR16 | MV18, KR15 | KR17 | main |
| KR17 | MV19, KR16 | KR19 | main |
| KR18 | MV20, MV21 | KR19 | main |
| KR19 | MV22, SI8, KR17, KR18 | KR20 | main |
| KR20 | MV23, MV24, KR13, KR19 | P5 H1 (#93) | main |
| KR21 | MV25, OP-13 (#121), KR10 | OP-V | main |
| KR22 | MV27 | BT-16 (#137) | main |
| KR23 | MV28 | FN35 | main |
| KR24 | MV29, KR19 | the HX-KR round | main |
| KR25 | MERGE-A plus brain B8, KR10 | B-V | brain lane |

Fail-closed placeholders (KC31). From KR0 on, an MV task that meets a total table keyed by VenueId or ContractVenue BEFORE its KR twin has run adds the Kraken row as a refusal, and tests that it refuses:
- verdict UNKNOWN;
- NoRoute(KRAKEN, NOT_BUILT);
- CALC_FAILURE;
- the card قيد البناء.
The KR twin replaces the placeholder. An MV task that runs after its KR prerequisites covers Kraken natively, with tests parametrized over VenueId.

### 6.1 Lead actions (no gate)

- LA-KR1. Router fixture capture, keyless, at most 1 request a second and 300 KB:
  - /tickers and /instruments/status;
  - 60 s of WS: book PF_XBTUSD (snapshot and deltas), trade for 20 PF_ (keeping a liquidation row if one occurs within 10 min), ticker PF_XBTUSD, heartbeat, and one alert for an invalid product.
  The laptop set (.cache/kr-design/kraken-api/fixtures, 31 files) covers the rest. The files go to KR6's test data folder with a README in the Phase 3 T8 style.
- LA-KR2. RouterOS rows, labelled "run" or "do not run" and syntax-checked with /console/inspect; he runs them:
  - trader-sbox egress address-list `exch` adds futures.kraken.com (tcp/443, through the relay policy route);
  - trader-vps keyless egress adds futures.kraken.com:443 on the home line;
  - trader-brain blocks *.kraken.com and *.cryptofacilities.com.
  - Honest note: futures.kraken.com resolves to shared Cloudflare anycast addresses (104.17.185-189.205, LIVE), so an IP address-list also admits other Cloudflare sites on those addresses. The real control is the safe-box allow-list (G1) and the SCOPE-URL grants.
- LA-KR3. P10-M0 extension, keyless:
  - 6 kept-alive GETs of /derivatives/api/v3/tickers/PF_XBTUSD from the router, once through the relay and once on the home line, recording RTT and the serverTime offset (U-KR-13);
  - the next day, re-read the first row of /historical-funding-rates?symbol=PF_XBTUSD (U-KR-14).
- LA-KR4. Append the texts [A]-[J] of 6.3 to the owning plans, and insert the KR rows into .cache/ROADMAP.md at the 6.0 slots.
- LA-KR5. RC-KR1, the key check:
  - apply the two changes of 6.4;
  - run its Docker test and --selftest;
  - deploy it to /home/trader/kraken_key_check.py.
  He runs it ALONE in its own window once his key exists (secret-adjacent prompts).
- LA-KR6. RC-KR2, venues.py for Kraken: Docker tests first (fakes, no network), then deploy. "kraken" is added to /data/archive/venues.enabled (Q-KR11 default).
- LA-KR7. RC-KR3 and RC-KR4, the recorder:
  - Docker tests first, then deploy and restart the recorder through start-recorder.sh;
  - check the first day's logs for every Kraken trade type seen (U-KR-17) and for the inbound traffic (section 8).
- LA-KR8. Send him his steps, in Arabic, plainly:
  - full verification on kraken.com;
  - Kraken Pro, Portfolio, Derivatives; accept its terms if shown;
  - deposit USDT to the spot wallet;
  - transfer Spot to Derivatives (the multi-collateral wallet): free, at least 1 USDT, usually under 10 s (DOC 360022627692);
  - keep only USDT or USD there (other coins block Kraken trading under KR1's AccountModes rule);
  - create a Futures key: General API Full Access, Withdrawal API No Access, IP restriction ON with exactly 84.8.101.215;
  - run the check alone, in its own window;
  - never trade through the app's "Perps" product (0.25 % per side, DOC fee schedule).

### 6.2 Tasks

---------------------------------------------------------------------------------------------------
### KR0 Kraken vocabulary, tables, tripwires and contracts (M; gate a; main tree)
Slot: NOW. After the MUT-MV fix round, before MV2 and #6 P4-R5. The lead pauses chunk A at that boundary, as LA-MV6 did.

Goal: Kraken is a member of every venue table, and every path that could reach it is either a refusal or a static finding. Binance, Bybit and OKX behaviour stays byte-identical.

Files:
- src/trader_domain/venues.py:
  - VenueId.KRAKEN (appended);
  - the venue_of and SEGMENTS_OF rows;
  - MarginModel.KRAKEN_PF and its margin_model_of row;
  - CredentialKind.HMAC_SHA512 (appended), docstring: "a Kraken Derivatives API key and its base64 private key; Authent = base64(HMAC-SHA512(b64decode(secret), SHA256(postData + nonce + endpointPath)))";
  - the VENUE_DESCRIPTORS row ("Kraken", (KRAKEN_PF,), (HMAC_SHA512,)).
- src/trader_domain/contract_family.py:
  - ContractVenue.KRAKEN_PF appended, with its docstring line;
  - the _RULES row (PERPETUAL on COIN);
  - the _SEGMENT_SIZES row (neither size);
  - quantity_unit_of gives BASE.
- src/trader_domain/risk_money.py: the _CONTRACT_TERMS row (linear, no contract value), plus a placeholder liquidation entry that answers CALC_FAILURE until KR1.
- src/trader_domain/risk_inputs.py: the _SEGMENT_RULES row as a placeholder with families {UNKNOWN} (entries refused) until KR1.
- NEW src/trader/adapters/kraken/__init__.py, docstring only, naming this plan.
- tests/architecture/rules/scope.py:
  - _PROVIDER_HOST adds `kraken|cryptofacilities`;
  - a Kraken DEFAULT-DENY path rule, kraken_path_denied(text), wired into _stream_literal_hit (SCOPE-STREAM), with the same shape as venue_path_denied (the MUT-MV-01 lesson: never an enumerated write list):
    - every whitespace-free constant matching `(?i)(?<![\w.-])(?:derivatives/api/v[0-9]+|api/history/v[0-9]+|api/auth/v[0-9]+|api/charts/v[0-9]+)(?:/[\w.-]*)*` is a finding unless listed, whether bare, inside a URL, in upper case or with a query;
    - KRAKEN_READ_GROUPS (read-only MappingProxyType): "api/charts/v1" (all), "api/history/v3/market" (all), "derivatives/api/v3/tickers" and "derivatives/api/v3/instruments";
    - KRAKEN_READS (exact): derivatives/api/v3/{orderbook, history, historical-funding-rates, accounts, openpositions, openorders, fills, notifications, self-trade-strategy}; api/history/v3/{executions, orders, triggers, positions, account-log}; api/auth/v1/api-keys/v3/check;
    - leveragepreferences and pnlpreferences (a GET read and a PUT write on one path) and orders/status (a read sent by POST) stay flagged and need exact grants (KR7, KR16, KR19);
    - every derivatives/api/v4 path, a bare base, a `..` segment and every other api/auth/v1 path is a finding;
  - _STREAM_STRING adds `\b(?:original_challenge|signed_challenge|open_orders_verbose|open_orders|open_positions|account_log|notifications_auth)\b` and `"event"\s*:\s*"challenge"`;
  - _STREAM_WRITE_NAME adds `sendorder|editorder|cancelorder|batchorder|cancelallorders(?:after)?|withdrawaltospotwallet|unwindqueue|assignmentprogram`;
  - LATER_PHASE_CLASSES adds KrakenTradeFace and KrakenUserStream.
- NEW tests/architecture/rules/scope_kr.py:
  - KR_PLAN = ".cache/kr-design/PLAN.md";
  - KR_PACKAGES = {"trader.adapters.kraken"};
  - KR_GRANTS = ();
  - PINNED_KR_RESTRICTED = ().
- tests/architecture/test_tripwires.py:
  - CODE_PACKAGES |= KR_PACKAGES; ALL_GRANTS += KR_GRANTS;
  - the restricted pin;
  - KR_PACKAGES disjoint from every earlier set;
  - every KR grant names an existing file and ".cache/kr-design".
- pyproject.toml plus tests/architecture/rules/contracts.py (a ContractSpec and a breaking fixture each):
  - AR-D-06-SEAM-KR and AR-D-06-WS-KR (source trader.adapters.kraken; forbidden lists equal to the pinned AR-D-06-SEAM's and AR-D-06-WS's);
  - AR-MV-INDEP modules += trader.adapters.kraken;
  - tests/architecture/test_import_contracts_mv.py: the VENUE_ADAPTERS pin becomes four.
- tests/architecture/test_venue_static.py: "kraken", "xbt" and "futures.kraken" join the forbidden words in risk_*.py, venue*.py, coin_map.py, two_leg.py, settlement.py and xv.py.
- NEW tests/unit/boundary/test_scope_kr_rule.py, with tests/unit/boundary/data/kraken_paths.txt and a README there:
  - it lists every write and deny path named in [J] and in the saved DOC copies under account-costs-history/evidence/docs (send-order, initiate-wallet-transfer, initiate-withdrawal-to-spot-wallet, set-leverage-settings and the others);
  - each must be a finding, and each listed read must be clean;
  - a hypothesis property: any unlisted derivatives/api/v3/<name> is denied.
- tests/unit/domain/test_venues.py, test_contract_segments.py, test_contract_family.py (member pin 5). The guard tests are parametrized over EVERY non-Binance segment: KRAKEN_PF raises ValueError on each Binance-only site of MV K1.
- docs/GLOSSARY.md rows: KRAKEN_PF, HMAC_SHA512, XBT is BTC.

Public names: VenueId.KRAKEN, ContractVenue.KRAKEN_PF, MarginModel.KRAKEN_PF, CredentialKind.HMAC_SHA512, kraken_path_denied, KRAKEN_READ_GROUPS, KRAKEN_READS.

Behaviour:
- Every existing result and golden is unchanged.
- KRAKEN_PF passed to any Binance-only function raises ValueError before any I/O.

Keys: none.

Mutations, each killed:
- K0-1 venue_of(KRAKEN_PF) = BINANCE;
- K0-2 KRAKEN_PF unit CONTRACT_LINEAR;
- K0-3 `kraken` dropped from _PROVIDER_HOST;
- K0-4 sendorder put on KRAKEN_READS;
- K0-5 kraken missing from AR-MV-INDEP;
- K0-6 the descriptor uses CredentialKind.HMAC;
- K0-7 a guarded Binance site rewritten as `!= ContractVenue.COIN_M`;
- K0-8 derivatives/api/v4/sendorder not flagged;
- K0-9 api/auth/v1/api-keys/v3/create not flagged;
- K0-10 the placeholder _SEGMENT_RULES row admits CRYPTO_PERPETUAL.

Acceptance: GATE (a) GREEN; no Binance, Bybit or OKX golden changed; KR_GRANTS empty.

Must NOT:
- add a grant or a key;
- touch the brain worktree;
- rename any member;
- change MV_GRANTS or scope_mv.py.

---------------------------------------------------------------------------------------------------
### KR1 Settlement in L0 and the Kraken risk rows (M; gate a; main tree)
Slot: right after KR0, before #6 P4-R5. LA-KR4 appends P4 AMENDMENT 9 at the same time.

Files:
- NEW src/trader_domain/settlement.py (no venue words):
  - SettlementAsset {USDT, USDC, USD};
  - SettlementQuote {usdt_usd: Decimal, source: str, as_of_ms: int};
  - FxRole {EQUITY, EXPOSURE, LOSS};
  - to_aggregate_unit(amount, asset, role, quote | None, now_ms, limits) -> Decimal, rounded down for EQUITY and up for EXPOSURE and LOSS;
  - BasisState {OK, TWO_LEG_BLOCKED, EXTREME, UNKNOWN};
  - basis_state(quote, now_ms, limits, previous, since_ms), with hysteresis: a state clears after risk.inv.settlement.clear_s below half of its threshold.
- src/trader_domain/risk_inputs.py:
  - the KRAKEN_PF _SEGMENT_RULES row: families {CRYPTO_PERPETUAL, UNKNOWN}, BASE, minimum quantity = the step, no minimum notional;
  - PoolBalance asset "USD", admitted only for KRAKEN_PF;
  - AccountModes for KRAKEN:
    - one_way: True (net only, DOC S-FAQ);
    - single_asset_ok: True only when the flex wallet holds no collateral other than USD, USDT or USDC, else None, which refuses with RISK.ACCOUNT_MODE_UNSUPPORTED and the fix line "keep only USDT or USD in the Kraken derivatives wallet";
    - trading_locked: general != FULL_ACCESS;
  - RiskInputs gains settlement: SettlementQuote | None, and basis: BasisState.
- src/trader_domain/venue_liquidation.py: kraken_isolated_line, as in 4.4.
- src/trader_domain/risk_money.py: the KRAKEN_PF row wired to the line; funding_estimate gains the CONTINUOUS_HOURLY model (pro rata).
- src/trader_domain/risk_codes.py, appended (the regex is unchanged):
  - RISK.SETTLEMENT_BASIS_EXTREME;
  - NTC.SETTLEMENT_FX_UNKNOWN;
  - NTC.SETTLEMENT_BASIS_TWO_LEG;
  - RISK.INSTRUMENT_DISLOCATED;
  - RISK.VENUE_POSITION_CAP.
- Config (src/trader/config/keys.py, registry, defaults.export.toml, tests/unit/config/*):
  - risk.limits.settlement.max_usdt_usd_basis 0.02 (H; range 0.005..0.05; smaller is tighter);
  - risk.limits.settlement.two_leg_max_basis 0.01 (H; at most the first; smaller is tighter);
  - risk.inv.settlement.quote_max_age_ms 120000 (C);
  - risk.inv.settlement.clear_s 3600 (C);
  - venue.kraken.fee_max_taker_bps 10 (H; smaller is tighter);
  - venue.kraken.funding_reserve_h 24 (C);
  - tighter_or_equal direction rows (P4 R2 law).
- tests/architecture/test_risk_static.py, rule SET-1: no `+` and no sum() over amounts of two different SettlementAsset values outside settlement.py. It is an AST check on typed helpers; the engineer records the exact rule.

Tests:
- Fraction oracles: for every p in [0.90, 1.10], the equity factor ≤ 1 ≤ the exposure factor; an unknown or stale quote gives the worst case within b.
- Byte-identity: with no USD pool, every P4 R0-R4 golden and output is unchanged (the MVP-7 precursor).
- Goldens:
  - LP 65,859;
  - the NOTIONAL tier basis;
  - the hysteresis table on the ManualClock;
  - the AccountModes truth table;
  - RISK.VENUE_POSITION_CAP at maxPositionSize.

Mutations:
- K1-1 equity with max(1, 1/p);
- K1-2 exposure with min(1, 1/p);
- K1-3 a stale quote treated as fresh;
- K1-4 the basis state never leaves OK;
- K1-5 the Kraken line without the fee term;
- K1-6 the QUANTITY tier basis;
- K1-7 a BTC-collateral wallet accepted as single_asset_ok;
- K1-8 funding_estimate for KRAKEN_PF as 8-hour discrete;
- K1-9 SET-1 blind to a USD + USDT sum through a helper.

Acceptance: GATE (a). P4 R0-R4 goldens unchanged.

Must NOT:
- change the meaning of an existing code;
- put a venue name in settlement.py;
- implement the aggregate layer (KR12).

---------------------------------------------------------------------------------------------------
### KR2 XV kernels in L0 (M; gate a, b; new files; parallel)
Slot: after KR1, before MV4.

Files:
- NEW src/trader_domain/xv.py;
- NEW tests/unit/xv/test_xv_properties.py (one property file, at most about 3 s at the dev profile);
- NEW tests/unit/xv/test_xv_goldens.py.

Public names:
- fx_factor(asset, quote, role);
- fx_log_ratio(mid_a, asset_a, mid_b, asset_b, quote);
- Baseline (an immutable window of (t_ms, d) samples) and baseline_value(window, now_ms, limits) -> Decimal | None;
- deviation(d, b);
- executable_gap(bid_a, ask_b, assets, quote, b);
- RoundTripCost and round_trip_cost(fees, spreads, impacts, latency_drift);
- burst_flag(events, quote_volume_1h, now_ms, limits);
- leader(moves) -> LeadResult {venue | UNKNOWN, lag_ms};
- funding_per_hour(rate, interval_s, model);
- XvSnapshot (frozen; every field carries its as_of).

Behaviour:
- d = ln(mid_a·fx_a / mid_b·fx_b), with fx = 1 for USDT and USDC and 1/p for USD.
- b = the median over xv.baseline_s; None below xv.min_baseline_s of samples.
- z = d − b; g = ln(bid_a·fx_a / ask_b·fx_b) − b.
- A burst is at least xv.burst_forceorders forceOrder events in 60 s, or a liquidation notional of at least xv.burst_share_1h × the venue's 1 h quote volume.
- leader orders the venues by EXCHANGE event time corrected by each venue's clock offset. Our receive time alone is never used; receive-time order is a flagged fallback.
- Decimal with an explicit context.

Keys (class C): xv.baseline_s 3600, xv.min_baseline_s 1800, xv.sample_ms 1000, xv.armed_ms 250, xv.burst_forceorders 3, xv.burst_share_1h 0.001, xv.move_sigma 3.

Tests:
- Properties:
  - a constant level L in d gives z → 0 (a stable basis is never a gap);
  - swapping a and b negates z and d;
  - g ≤ z when bid ≤ mid ≤ ask;
  - fx symmetry;
  - funding_per_hour of an 8-hour rate equals rate/8.
- Goldens from quant-xarb F15 and F16: BTC raw level −4.95 bps; z max 5.4 bps.

Mutations:
- X-1 b fixed at 0 (parity);
- X-2 fx ignored;
- X-3 g computed from mids;
- X-4 a single liquidation counted as a burst;
- X-5 the leader by receive time;
- X-6 an 8-hour rate passed through unscaled.

Acceptance: GATE (a), (b). The arm64 perf check: 40 coins × 6 pairs × 1 Hz in ≤ 2 ms of CPU per second.

Must NOT: perform I/O; read a clock; name a venue.

---------------------------------------------------------------------------------------------------
### KR3 Kraken rows in the coin map, key verdicts, venue links and routing (S; gate a; parallel)
Slot: after MV4 and KR2. It replaces the placeholders that MV2-MV4 added.

Files: coin_map.py, venue_keys.py, venue_status.py and venue_routing.py (Kraken rows only), their tests, and trimmed fixtures (Kraken instruments under 100 KB).

Behaviour:
- Coin map:
  - the Kraken coin comes from instruments.base, never from the symbol stem, the ticker pair or the /accounts currency; multiplier 1;
  - every Kraken match is price-confirmed on FX-adjusted marks within map.max_price_dev (0.02), on map.confirm_reads (2) reads at least map.confirm_gap_s apart (MV2 now confirms EVERY cross-venue match, per [A]);
  - goldens: Kraken PEPE against Binance 1000PEPE gives MATCHED (multiplier 1000 on the Binance side); OKX QNT 36.82 against Kraken QNT 203.96 gives CONFLICT; Kraken XBT gives BTC.
- judge_kraken: the truth table of 4.7, exhaustive over general × transfer × CIDR {exact /32, it plus others, absent, empty} × UNKNOWN.
- VENUE_LINKS: Kraken's official help page "How to create an API key for Kraken Derivatives" (support article 360022839451), read from the official page IN THIS TASK.
- Routing:
  - E3 and the premium term use xv.deviation (KC13);
  - with p unknown: NoRoute(KRAKEN, SETTLEMENT_FX_UNKNOWN); with BasisState EXTREME: NoRoute(KRAKEN, SETTLEMENT_BASIS_EXTREME);
  - funding_paid for KRAKEN uses the CONTINUOUS_HOURLY model;
  - venue.routing.order gains KRAKEN, last (H);
  - goldens: BTC at 200 USD gives Binance and Bybit SIZE_BELOW_MINIMUM, OKX 0.06 contracts (0.0006 BTC) and Kraken 0.0006 BTC. OKX wins by the tie rule (spread 0.01 against 0.12 bps); with OKX excluded, Kraken is chosen.

Mutations:
- K3-1 the coin from the ticker pair (XBT);
- K3-2 transfer READ_ONLY passes;
- K3-3 an empty CIDR list passes;
- K3-4 the premium at par (no fx);
- K3-5 a name match without price confirmation;
- K3-6 Kraken first in the tie order.

Acceptance: GATE (a).

Must NOT: perform I/O; re-implement a P4 limit.

---------------------------------------------------------------------------------------------------
### KR4 Transport and stream seam rows for Kraken (S; gate a, b; main tree)
Slot: after MV5.

Files: stream_seam.py, scrub.py, tests/unit/transport/*, tests/unit/stream/*.

Behaviour:
- ControlDialect.KRAKEN: a WebSocket protocol ping every venue.kraken.ws_ping_s (30), with the heartbeat feed as the proof of liveness.
- StreamRoute.KRAKEN_PUBLIC (/ws/v1).
- Per-dialect bounds: subscribe frames are {"event":"subscribe","feed":F,"product_ids":[...]}; at most 100 requests a second per connection; at most 100 connections.
- scrub redacts the APIKey, Authent and Nonce headers and the JSON fields api_key, original_challenge and signed_challenge.
- Binance, Bybit and OKX control frames stay byte-identical.

Keys (class C): venue.kraken.ws_ping_s 30.

Mutations:
- K4-1 Authent not redacted;
- K4-2 a ping interval above 60 s;
- K4-3 a raw-send method added (static test).

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR5 KrakenBookSync (S; gate a, b; parallel)
Slot: after MV6.

Files: src/trader_domain/ws_book.py (KrakenBookSync appended); tests with the kraken-api ws-probe frames.

Behaviour:
- book_snapshot replaces the book (full depth);
- a delta with qty 0 deletes the level;
- seq must equal last + 1 PER PRODUCT, else GAP and a Resync (unsubscribe, then subscribe for a fresh snapshot);
- prices and sizes are exact Decimals from the frame;
- side buy goes to bids and sell to asks;
- last_confirmed_ms is the last frame with continuity proven; routing freshness uses it.
- No checksum exists. The 60 s cross-check against REST /tickers happens in KR9.

Tests:
- a replay of the 46,960 captured deltas (zero gaps, uncrossed at the end);
- a property: random delta sequences against a dict oracle;
- a gap fixture.

Mutations:
- K5-1 a gap accepted;
- K5-2 qty 0 ignored;
- K5-3 seq tracked per connection instead of per product.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR6 Kraken public read adapter (L; gate a, b; new package files; parallel)
Slot: after MV8, KR4, KR5 and LA-KR1.

Files, src/trader/adapters/kraken/:
- settings.py: https://futures.kraken.com and wss://futures.kraken.com/ws/v1 are the ONLY SCOPE-URL grants, added to KR_GRANTS.
- endpoints.py, the public READ table (GET):
  - /derivatives/api/v3/{instruments, instruments/status, tickers, tickers/<PF>, orderbook, history, historical-funding-rates};
  - /api/charts/v1/{trade, mark, spot}/<PF>/<res>;
  - /api/charts/v1/analytics/<PF>/<type>;
  - /api/history/v3/market/<PF>/{executions, price}.
- budget.py: venue.kraken.public_rps (2). A Cloudflare 429, 1015 or 403 stops every Kraken public REST call for 600 s and raises VENUE_DOWN for data.
- outcomes.py: the read error table (the four REST shapes, WS "alert", plain-text charts errors), mapped to the L0 OutcomeClass.
- parse_instruments.py:
  - output: ContractRecord(KRAKEN_PF) plus InstrumentRiskSpec;
  - admitted only when all of these hold (4.1, KC4): type flexible_futures; ^PF_; tradeable; not suspended; not isExpired; a category in the 13-category allow-list (other categories give family UNKNOWN); tradfi false; countriesBanned without "SA"; platformsPermitted contains venue.kraken.platform (H, default payward_digital_solutions);
  - postOnly markets are watched, never entered;
  - step = 10^(−contractValueTradePrecision); tick = tickSize;
  - retailMarginLevels give BracketTable(NOTIONAL); max leverage = 1/IM0;
  - maxPositionSize, maxOpenInterestUsd, maxOpenInterestShare and makerProtectionMillis are kept; openingDate gives onboard_ms.
- parse_market.py:
  - tickers: volumeQuote = 24 h USD; bid, ask, mark and index; relativeFundingRate per hour; fundingRatePrediction; openInterest in coins; the PF_USDTUSD index;
  - the full-depth orderbook (no seq);
  - history trades with their type;
  - historical funding;
  - instruments/status.
- history_reads.py, for the lab importer only:
  - decimal strings;
  - time units per analytics type (seconds, except funding in ms);
  - paging: more_candles, and more with an empty window means step forward;
  - at most 2,000 rows per call.
- stream_catalog.py and stream_codec.py:
  - feeds ticker, ticker_lite, book, trade and heartbeat; events info, subscribed and alert;
  - trade types {fill, liquidation, partialLiquidation, "partial liquidation", assignment, termination, block};
  - next_funding_rate_time is an absolute time in ms.

Tests:
- tests/unit/adapters/kraken/ with the fixtures (README);
- the admission count of 163 on the 2026-10-16 capture;
- one test per doc/live discrepancy (O1-O13 of the kraken-api report);
- the negative-precision lots (PEPE 1,000, PUMP 100).

Mutations:
- K6-1 xStocks admitted;
- K6-2 PI_ admitted;
- K6-3 the step taken from tickSize;
- K6-4 the coin taken from the ticker pair;
- K6-5 a 429 does not stop the pool;
- K6-6 funding assumed 8-hourly;
- K6-7 liquidation trades dropped;
- K6-8 only one partial-liquidation spelling accepted;
- K6-9 the analytics funding time read as seconds;
- K6-10 a Stablecoin-category contract admitted.

Acceptance: GATE (a), (b). KR_GRANTS gains exactly the settings.py SCOPE-URL rows, pinned.

Must NOT:
- sign anything;
- name a write path;
- open a private feed;
- contact api.kraken.com or demo-futures.kraken.com.

---------------------------------------------------------------------------------------------------
### KR7 Kraken key, account and preference reads (M; gate a, b; arm64; main tree)
Slot: after SI4 (sign/kraken.py, written to [J]), MV10 and KR6.

Files: src/trader/adapters/kraken/key_reads.py and account_reads.py, with exact grants for the GET reads of leveragepreferences and pnlpreferences; tests.

Public names: read_key_permissions, read_account, read_account_modes, read_notifications.

Behaviour. These are signed reads through the SAFE BOX's SignedVenueClient port; until SI5 lands, tests use the SI4 signer behind the same port.
- GET /api/auth/v1/api-keys/v3/check gives KeyPermissions through judge_kraken. The signed path form is a capability flag, KRAKEN_AUTH_PATH_FORM {FULL, SHORT}, default FULL, settled by RC-KR1 (U-KR-2).
- GET accounts: the flex values give the USD pool and AccountModes.single_asset_ok. Fields: collateralValue, marginEquity, availableMargin, initialMargin, maintenanceMargin, unrealizedFunding, and currencies {quantity, value, collateral, available}.
- GET pnlpreferences, leveragepreferences and self-trade-strategy.
- GET notifications.

Tests:
- the DOC challenge vector and the Authent input order (a known-answer test through the SI4 signer);
- endpointPath without "/derivatives";
- postData equal to the encoded query exactly as sent;
- shape fixtures for each read;
- the MV2 verdict wiring.

Mutations:
- K7-1 "/derivatives" included in the signed path;
- K7-2 decoded postData signed;
- K7-3 the secret not base64-decoded;
- K7-4 balanceValue used as equity;
- K7-5 a wallet holding BTC collateral accepted as single-asset.

Acceptance: GATE (a), (b).

Must NOT: hold a secret in core; add a write path.

---------------------------------------------------------------------------------------------------
### KR8 FakeKraken, read side (L; gate a; tests only)
Slot: after MV11 and KR7.

Files:
- NEW tests/contract/venue/kraken_venue.py, kraken_server.py and kraken_wire_facts.py;
- NEW test_fake_fidelity_kraken.py: each row cites a DOC URL and section, a LIVE fixture, or a named switch;
- faults.py and test_fake_determinism.py extended.

Behaviour: an independent wire truth model (loopback HTTP and TLS, plus WS) sharing no code with src except the transport seam types and the L0 models.
- Authent verification, with both path forms behind AUTH_PATH_FORM.
- Nonce rules: nonceBelowThreshold, nonceDuplicate and a short out-of-order tolerance.
- v3/check, with the CIDR enforced against the configured loopback source.
- flex accounts and preferences.
- Public endpoints, including the four error shapes.
- Cloudflare 429 and 1015 (plain body).
- WS: info, subscribe, alert, the challenge flow, book seq, the ticker at about 1.6 Hz, heartbeat, and trades with every liquidation type.
- FORBIDDEN_CALLED on every NEVER path of [J].
- Switches: AUTH_PATH_FORM, KEY_EXPIRES (U-KR-8), RATE_SCOPE_IP (U-KR-11), CF_BLOCK, MAINTENANCE.

Meta-mutations, killed by the fidelity file:
- FK-01 nonce reuse accepted;
- FK-02 CIDR not enforced;
- FK-03 the transfer level ignored;
- FK-04 a book delta that skips seq accepted;
- FK-05 every error answered in one shape only.

Acceptance: GATE (a). About 80 read rows.

---------------------------------------------------------------------------------------------------
### KR9 Kraken hub, scan poller and the settlement quote (L; gate a, b; arm64, perf; main tree)
Slot: after MV12 and KR8.

Files:
- the Kraken rows in trader/marketdata/venue/{session, state, scan, verdicts, markets}.py (the MV12 components, configured for Kraken);
- NEW trader/marketdata/venue/settlement_quote.py;
- `ctl market --venue kraken`;
- the early portal card hook.

Behaviour (4.8):
- the hub instance with watch_max, depth_set_max and 5 Hz conflation;
- the scan poller: /tickers and /instruments/status every venue.kraken.scan_poll_s (60);
- the SettlementQuote is published from the PF_USDTUSD indexPrice of the same poll (never the mark), with its age;
- BasisState is computed on each poll;
- a book-top cross-check against /tickers every 60 s; a mismatch beyond 2 ticks forces a Resync;
- instruments daily and on events;
- the clock estimator from serverTime and the heartbeat;
- the watch set's tops, funding, marks and liquidation prints recorded at 1 Hz, gzip JSONL, 90-day prune.

Keys (class C): venue.kraken.watch_max 40, depth_set_max 10, conflate_hz 5, scan_poll_s 60, public_rps 2.

Tests:
- the hub with FakeKraken streams; reconnect; coin-map integration;
- arm64 perf: a replay at the LIVE BTC rate (600 deltas/s) plus 40 tickers for 60 s, with core loop lag p99 ≤ 20 ms and the CPU recorded.

Mutations:
- K9-1 a stale quote published as fresh;
- K9-2 the mark used for p;
- K9-3 the dislocation flag ignored;
- K9-4 no top cross-check;
- K9-5 the scan poller over its budget.

Acceptance: GATE (a), (b). He runs `ctl market --venue kraken` on the router (public data). The CPU and memory numbers go into the note.

Must NOT: change the Binance MarketHub; subscribe books for the whole universe.

---------------------------------------------------------------------------------------------------
### KR10 The XV monitor at runtime (M; gate a, b; arm64; main tree)
Slot: after KR9 and KR2; before MV25 if possible (E3 has the KC13 fallback).

Files: NEW src/trader/intel/xv_monitor.py; core wiring; tests.

Public names: XvMonitor, xv_snapshot(coin), the XvSnapshot stream.

Behaviour:
- Inputs: the VenueMarkets tops of all four venues, the SettlementQuote, liquidation events per venue and funding per venue.
- Output: an XvSnapshot per coin listed on two or more venues, every xv.sample_ms (every xv.armed_ms for armed coins), with the 4.9 fields.
- Consumers: the precomputed routing scores (E3, premium), the brain pack builder, the SL-C12 gate and the recording.
- Recording: /data/state/xv/, gzip JSONL at 1 Hz (4 Hz for the 13 Kraken-floor coins), 90-day prune.
- After a restart the baselines rebuild within xv.min_baseline_s; meanwhile E3 uses its fallback.

Tests:
- Fakes for the four venues;
- a stale venue is excluded;
- a USDT shock on FakeKraken moves p, not z;
- Kraken alone never produces a "confirmed" flag;
- arm64 CPU for 40 coins.

Mutations:
- K10-1 z from the raw ratio;
- K10-2 a stale venue included;
- K10-3 Kraken alone confirms;
- K10-4 the baseline not rebuilt after a restart (a stale b used).

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR11 Kraken announcements and maintenance notices (S; gate a, b; main tree)
Slot: after MV13 and KR7.

Files: src/trader/adapters/kraken/announcements.py; the VenueEvent kinds mapping; tests.

Behaviour:
- Keyless instrument diffs every venue.events.kraken_instruments_poll_s (900):
  - a new PF_ gives PERP_NEW;
  - isExpired gives DELISTING;
  - postOnly or suspended flips, and changes of margin level or maxPositionSize, give OTHER, shown to the brains;
  - an openingDate in the future gives LISTING_NEW.
- After connect, a signed GET /notifications every 300 s. Type maintenance with priority high and expectedDowntimeMinutes gives MAINTENANCE and an IMMEDIATE e-mail.
- Events are deduped, mapped by the coin map, and given to the pack and OP9.
- URLs are never fetched.

Keys (class C): venue.events.kraken_instruments_poll_s 900.

Mutations:
- K11-1 notifications polled without a key (refused by a static test);
- K11-2 a URL fetched;
- K11-3 a margin-level change not emitted.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR12 The aggregate layer across USD and USDT (M; gate a, b; main tree)
Slot: right after MV14, before #18 P4-R12.

Files: src/trader_domain/risk_aggregate.py; the decide() composition; the P4 property files (properties APPENDED, no new file).

Behaviour (4.4):
- every aggregate sum of equity, exposure, loss, reference capital R and flows goes through to_aggregate_unit;
- the BasisState gates apply to Kraken entries and mixed two-legs;
- an UNKNOWN quote gives the worst case and refuses Kraken entries (NTC.SETTLEMENT_FX_UNKNOWN); risk reductions always pass;
- a deposit on Kraken (USD) changes units by F/NAV, with F converted at p (flow neutrality);
- the 40 % total-loss stop uses the conversion;
- Kraken's own venue-layer trips are unit-free (P4 AMENDMENT 7: it stops alone).

Tests:
- MVP-7 with Kraken absent: byte-identical;
- MVP-8 (new): for p in [0.95, 1.05], the converted aggregate equity is at most the sum at p, and the exposure at least it;
- MVP-9 (new): a USDT shock changes no verdict on a USDT venue, only Kraken's and the mixed two-legs';
- goldens: p 0.975 (EXTREME), p 0.995 (TWO_LEG_BLOCKED), a stale quote.

Mutations:
- K12-1 a USD pool summed 1:1;
- K12-2 R summed without conversion;
- K12-3 EXTREME blocks the USDT venues;
- K12-4 UNKNOWN treated as OK;
- K12-5 a risk reduction refused under EXTREME;
- K12-6 hysteresis removed (flapping).

Acceptance: GATE (a), (b). P4 goldens unchanged without Kraken.

Must NOT: size on E_agg; give hedge credit; add a knob beyond KR1's keys.

---------------------------------------------------------------------------------------------------
### KR13 Two-leg across settlement assets (S; gate a; main tree)
Slot: after MV15, which is built with the [A] rule two_leg.max_adverse_widening. If MV15 already shipped with parity, KR13 replaces it and re-pins MV15's goldens once, recording the old vectors in its note.

Files: src/trader_domain/two_leg.py; the risk engine's decide_two_leg; tests.

Behaviour:
- LegSpec gains asset: SettlementAsset;
- the divergence measure is entry-relative and FX-converted (KC12);
- a mixed USD/USDT TwoLegIntent is refused unless BasisState is OK (NTC.SETTLEMENT_BASIS_TWO_LEG);
- LeggingRisk uses σ_1s of the thinner venue;
- a Kraken leg's funding re-evaluation runs hourly (the MV rule "re-evaluate on a funding interval change" fires every hour on Kraken).

Tests:
- the depeg path: p from 0.9986 to 0.98 with constant coin prices closes nothing by divergence, but blocks new mixed plans;
- entry-relative widening goldens;
- BTC legs on Kraken and OKX at 200 USD.

Mutations:
- K13-1 parity divergence;
- K13-2 a mixed plan allowed while TWO_LEG_BLOCKED;
- K13-3 an 8-hour re-evaluation for a Kraken leg;
- K13-4 σ_1s from the thicker venue.

Acceptance: GATE (a).

---------------------------------------------------------------------------------------------------
### KR14 FakeKraken, write side (L; gate a; tests only)
Slot: after MV16 and KR8.

Behaviour, appended to the KR8 model:
- sendorder answers result "success" with sendStatus.status for EVERY outcome, rejects included (the full status enum of 4.6), plus orderEvents (PLACE, EXECUTION, REJECT, CANCEL, EDIT and the trigger events);
- an ioc remainder is cancelled;
- post is rejected with postWouldExecute;
- reduceOnly never grows a position (wouldNotReducePosition);
- stp, take_profit and trailing_stop trigger on mark, index or last; an stp without limitPrice fills as a market order;
- leverage preference:
  - absent means cross;
  - with maxLeverage, isolated with fixed leverage;
  - a change while a position exists is refused (switch);
  - fixedLeverageTooHigh;
- cliOrdId: uniqueness (clientOrderIdAlreadyExist); more than 100 characters (clientOrderIdTooBig); the switch CLIORDID_UUID_ONLY (clientOrderIdInvalid);
- processBefore gives wouldProcessAfterSpecifiedTime;
- the 20 % collar gives outsidePriceCollar;
- the maker-protection hold, switch MAKER_PROTECTION_MS: editAlreadyHeld, and settings writes refused while held;
- selfFill under REJECT_TAKER;
- partial liquidation, assignment and unwind fills;
- private feeds:
  - open_orders and open_orders_verbose with reasons;
  - fills with fee_paid;
  - open_positions with liquidation_threshold;
  - balances;
  - account_log;
- the 500-per-10-s cost pool (apiLimitExceeded) and the history pool of 100 per 10 min;
- switches TRIGGERS_IN_OPENORDERS (U-KR-9), INSUFFICIENT_CLOSING_MARGIN_AT_TRIGGER and POST_BODY_FORM {FORM, QUERY} (U-KR-3).

Meta-mutations, killed:
- FK-06 a duplicate cliOrdId accepted;
- FK-07 reduceOnly grows the position;
- FK-08 cross margin ignored when no preference exists;
- FK-09 a reject answered with result "error" (the fake must mimic "success");
- FK-10 a trigger fired on last when mark was asked.

Acceptance: GATE (a). About 90 more rows.

---------------------------------------------------------------------------------------------------
### KR15 The SAFE BOX rows for Kraken (M; gate a, b; main tree, safe box)
Slot: after SI6 and KR14; before KR16. It fills the SAFE BOX plan's U10 with [J].

Files:
- src/trader_safebox/data/allowlist/kraken.json: the rows of [J], enabled = true;
- venues/kraken.py: canonical builders with closed parameter schemas;
- sign/kraken.py: confirmed against [J] (written in SI4), with the persisted nonce counter in the sbox state directory;
- guard/view.py, Kraken rows: the guard's own signed reads of v3/check, accounts, openpositions and openorders, and its own keyless read of PF_USDTUSD;
- guard/rules.py, Kraken rows: E_v, the converted totals in G9, G4 forms, G13 buckets, G15 settings, G2 with CIDR;
- guard/backstops.py: the Kraken B1 and B2 forms;
- gate/relay.py: the Kraken private WS. The challenge is signed inside sbox; the only outbound frames are subscribe, unsubscribe, challenge and ping;
- the tests/safebox frozen pins, updated (this is the plan-named change of those pins).

Tests:
- property G-P6 over the Kraken rows: case, percent-encoding, dot segments, duplicate parameters, unknown parameters, the wrong host;
- known-answer tests;
- the guard's conversion property: its T never exceeds the sum at par;
- B1 and B2 on FakeKraken.

Mutations:
- KB-1 cancelallordersafter allowed;
- KB-2 PUT leveragepreferences without maxLeverage;
- KB-3 pnlPreference USDT allowed;
- KB-4 an stp without reduceOnly;
- KB-5 a mkt entry;
- KB-6 /transfer allowed;
- KB-7 the host api.kraken.com allowed;
- KB-8 E_v from balanceValue;
- KB-9 USD summed 1:1 in T;
- KB-10 the nonce counter not persisted (reuse after a restart);
- KB-11 a missing CIDR passes G2.

Acceptance: GATE (a), (b), and the tests/safebox suite.

Must NOT:
- add a host other than futures.kraken.com;
- allow any deny-listed path;
- return a signature or a key.

---------------------------------------------------------------------------------------------------
### KR16 Kraken trade face, write table, recon reads, licence row (L; gate a, b; arm64; main tree)
Slot: after MV18 and KR15.

Files, src/trader/adapters/kraken/:
- trade_endpoints.py: the WRITE_TABLE, pinned as a SUBSET of sbox kraken.json;
- trade_face.py (VenueWrites);
- recon_reads.py (VenueReads);
- parse_trade.py;
- the write outcomes (the 4.6 table);
- the licence row.

Behaviour (4.6):
- the leverage preference goes first (a SETTING through gate.write) and is read back;
- an entry on a symbol without a preference is refused;
- ioc entries capped inside the collar and his 15 bps cap;
- the stop as an stp, reduceOnly, on mark; the TP as take_profit; trailing additional;
- tightening by editorder; cancel by cliOrdId;
- the emergency close as an ioc reduceOnly at the band edge;
- outcomes come from sendStatus.status, never from result;
- timeouts and 5xx are INDETERMINATE: then POST orders/status by cliOrdId within 5 s, else the open-orders and fills reads;
- recon reads as 4.6: open orders AND triggers are both read, or the read fails.
- KR_GRANTS: SCOPE-TRADE "defines" in trade_face.py; SCOPE-STREAM literals in trade_endpoints.py and recon_reads.py; exact rows for POST orders/status. All pinned.
- Every write is NOT_SENT without VenueLicence(KRAKEN).

Tests:
- the VenueContractSuite on FakeKraken;
- the outcome table;
- a storm of rejects carried under result "success";
- the INDETERMINATE path.

Mutations:
- K16-1 an entry without a preference;
- K16-2 a stop without reduceOnly;
- K16-3 triggerSignal last;
- K16-4 the trailing stop replaces the fixed stop;
- K16-5 result "success" read as placed;
- K16-6 a timeout classed as rejected;
- K16-7 cancelallorders granted;
- K16-8 a leverage PUT while a position exists.

Acceptance: GATE (a), (b).

Must NOT: grant any mode, transfer or account path (KR19 owns PUT pnlpreferences); widen another venue's WRITE_TABLE.

---------------------------------------------------------------------------------------------------
### KR17 Kraken private stream (M; gate a, b; arm64; main tree)
Slot: after MV19 and KR16.

Files: src/trader/adapters/kraken/user_stream.py; a private StreamRoute member relayed by sbox (stream.attach), with its SCOPE-STREAM rows.

Behaviour:
- feeds: open_orders (or open_orders_verbose), fills, open_positions, balances, account_log and notifications_auth;
- events are buffered, then the start-sequence REST reads run (the P5 E9 rule);
- fills are deduped by fill id;
- open_positions liquidation_threshold feeds H5-07;
- fee_paid feeds the fee ledger;
- resubscribe on reconnect (sbox re-runs the challenge);
- the exact feed names and snapshot shapes are pinned by the A7 shape fingerprint at connect (U-KR-10).

Mutations:
- K17-1 events applied before the REST read;
- K17-2 a duplicate fill applied twice;
- K17-3 the balances snapshot ignored;
- K17-4 fee_paid not booked.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR18 VenueProfile, PaperVenue, registry and start rows for Kraken (M; gate a, b; main tree)
Slot: after MV20 and MV21.

Behaviour:
- VenueProfile(KRAKEN):
  - fee source FILL_LEDGER (the published tier until measured);
  - funding CONTINUOUS_HOURLY;
  - BASE unit;
  - the KRAKEN_PF liquidation model, with partial liquidation;
  - the 20 % collar; no GTD; post-only "post"; SYNC_STATE;
  - the maker-protection hold per symbol.
- PaperVenue(KRAKEN): keyless.
- VenueRegistry: the KRAKEN bundle with its own RateGovernor (the G13 numbers) and ClockOffsetEstimator. The K3 clock gate alarms at venue.kraken.clock_alarm_ms (2000, C).
- Start sequence: Kraken's S5-S8 run in parallel with the other venues'.

Mutations:
- K18-1 GTD accepted;
- K18-2 discrete funding;
- K18-3 a serial start;
- K18-4 a governor shared with another venue.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR19 Kraken connect, core side, and mode setup (M; gate a, b, c; arm64, container; main tree)
Slot: after MV22, SI8, KR17 and KR18.

Files:
- src/trader/adapters/kraken/mode_setup.py, with one exact grant: PUT /derivatives/api/v3/pnlpreferences, value USD only;
- the Kraken rows of the VenueSupervisor and of the safe-box page key verbs;
- the wrapper `trader-vault venue connect kraken`;
- the Arabic fix lines.

Behaviour:
- the sealed two-value intake (4.7);
- CHECKING A1-A7 lists EVERY problem at once, each with a plain Arabic fix (readme :162), for example:
  - "General API ليست Full Access: أنشئ مفتاحاً جديداً بصلاحية Full Access";
  - "Withdrawal API ليست No Access: احذف المفتاح وأنشئ مفتاحاً بلا سحب";
  - "المفتاح غير مقيد بالعنوان 84.8.101.215";
  - "المحفظة متعددة الضمانات فارغة";
  - "في المحفظة عملات غير USDT أو الدولار";
- mode_setup writes pnlpreferences USD only if the read differs, only while flat, once, audited and read back;
- the atomic swap;
- no countdown and no keepalive; KEY_INVALID on authenticationError;
- C26 when transfer is not NO_ACCESS.

Mutations:
- K19-1 transfer READ_ONLY accepted;
- K19-2 the key stored before the check passes;
- K19-3 the PnL preference written while not flat;
- K19-4 the old key retired before the new one passes;
- K19-5 a missing CIDR accepted without Q-KR12's answer.

Acceptance: GATE (a), (b), (c).

Must NOT:
- return a secret from any verb;
- write anything but USD to pnlpreferences;
- write a leverage preference here (that is the trade face's per-symbol act).

---------------------------------------------------------------------------------------------------
### KR20 Four-venue campaign (M; gate a, b, c; container; main tree)
Slot: after MV23, MV24, KR13 and KR19; before P5 H1. The P5 H1-H5 adversaries then cover four Fakes.

Files: tests/sim/test_four_venue_campaign.py (or MV24's file, extended); exit keys.

Scenarios:
- C-KR-01: Kraken connected after GO LIVE: drill, TRADING, the lva_ unchanged.
- C-KR-02: a Cloudflare 429 storm on Kraken: the other venues keep trading; VENUE_DOWN after 300 s.
- C-KR-03: the transfer permission flips: entries paused on every venue (C26).
- C-KR-04: USDT/USD at 0.975: Kraken entries and mixed two-legs blocked, protection on, an e-mail; clears after 60 min below 0.01.
- C-KR-05: kill -9 with positions on four venues.
- C-KR-06: a partial liquidation reconciled as exchange-generated.
- C-KR-07: a symbol without a leverage preference is refused.
- C-KR-08: a Kraken–OKX BTC two-leg with Kraken going UNKNOWN mid-legging.
- C-KR-09: a clock step back by 5 s; the nonce never repeats.
- C-KR-10: BTC longs on Kraken and on OKX refused as two bets.
- C-KR-11: a storm of rejects carried under result "success" (no phantom orders).
- C-KR-12: a maker-protection hold delays a leverage write.
- C-KR-13: a Kraken leg (synchronous acknowledgement) against a Bybit leg (asynchronous) in one two-leg.

Exit keys: MV24's, plus cross_margin_entries 0, fx_misuse 0, nonce_reuse 0 and phantom_orders 0.

Acceptance: GATE (a), (b), (c).

---------------------------------------------------------------------------------------------------
### KR21 Routing at FIRE with four venues, and the SL-C12 gate arm (M; gate a, b; arm64, perf; main tree)
Slot: after MV25, OP-13 and KR10.

Behaviour:
- MV25's candidates include KRAKEN; PreparedEntries per (reference symbol, KRAKEN).
- E3 and the premium come from the precomputed XvSnapshot.
- The FAST latency term uses the measured Kraken acknowledgement time.
- SL-C12 XV-CONFIRM is an ablation ARM of FAST and INTRABAR lineages:
  - it applies only where a lineage version enables it; the default is the ungated champion until the Lab passes it;
  - unconfirmed fires go to the MissedLedger as XV_UNCONFIRMED;
  - Δc is counted in L_dec.

Tests:
- the fire path p99 < 1 ms with four venues (readme :150);
- exactly 2 fsyncs from trigger to dispatch;
- single-venue equivalence.

Mutations:
- K21-1 the gate applied to a lineage that did not enable it;
- K21-2 Kraken alone confirms;
- K21-3 a stale XvSnapshot used at fire.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR22 Lab and learning with Kraken (L; gate a, b; main tree)
Slot: after MV27; before BT-16.

Behaviour:
- BT-5 and BT-6 import /data/archive/kraken (the RC-KR2 layout) with survivorship. Each delisted series is cut at its true end: the last historical-funding-rates row + 1 h, else the last minute with volume above 0. The API keeps serving flat zero-volume candles after delisting (LIVE PF_BLURUSD).
- BT-9: the Kraken cost model (2.0 / 5.0 bps until the ledger has fills; spreads from recorded tops; CONTINUOUS_HOURLY funding).
- BT-10: LabVenue(KRAKEN).
- BT-13: the four cross-venue crash replays (2025-10-10, 2024-08-05, 2022-11-08..10 and 2022-06-13), frozen in the hashed list.
- BT-16: four-venue confirmation; Kraken alone never confirms.
- SL-C10, SL-C11 and SL-C12, and the Kraken arms of SL-C7 and SL-C8, as data (4.11).
- LE:
  - TrainingExample.venue_id KRAKEN;
  - L8 COST_MODEL rows seeded from 4.5;
  - XV features recorded with every decision.

Mutations:
- K22-1 Kraken funding at 8 h;
- K22-2 USD/USDT ignored in a cross-venue backtest;
- K22-3 Binance costs used for Kraken;
- K22-4 a delisted flat tail admitted;
- K22-5 the USD-USDT basis registered as a candidate (a registry test refuses it).

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR23 Portal: ten buttons, the Kraken card and the price-differences panel (M; gate a, c; main tree)
Slot: with MV28 or right after it.

Behaviour:
- Ten buttons on the Exchanges page and on the controls page: "بدء التداول لـ Kraken" and "إيقاف التداول لـ Kraken" beside the existing eight. Stopping never waits.
- The Kraken card:
  - USD balances, with "USDT/USD = p (age)" and the haircut line;
  - available margin, "used in full by the bot";
  - today's net PnL after fees and funding;
  - positions and per-venue limit use;
  - the key: masked id, created, CIDR;
  - permissions with their age, the drill status, write latency p50.
- A read-only panel, "فروق الأسعار". Per coin: the deviation per venue (bps against its baseline), funding per hour per venue, USDT/USD, and the last cascade with what the bot did. No exchange branding.
- The safe-box page wizard step for Kraken: two fields plus the LA-KR8 checklist.
- E-mail subjects start with "Kraken".

Mutations:
- K23-1 a Kraken button missing;
- K23-2 "stop all" skips Kraken;
- K23-3 the Kraken balance labelled USDT;
- K23-4 a number without its age.

Acceptance: GATE (a), (c).

---------------------------------------------------------------------------------------------------
### KR24 The Kraken drill and the licence row (S; gate a, b, c; container; main tree)
Slot: with MV29, after KR19.

DR-9-V, the Kraken row:
- D0 preflight:
  - A1-A8;
  - flat on the drill symbol;
  - spread at most the cap;
  - estimated cost at most drill.v.max_fee_usd (0.5);
  - a brain DRILL consent.
- D1 flat-protect probe: a reduce-only stp far from the market while flat, with our 32-character cliOrdId, then cancelled by cliOrdId. Before any entry, it settles:
  - whether the cliOrdId is accepted (U-KR-5);
  - the POST body form (U-KR-3);
  - whether a reduce-only trigger rests while flat (U2: resting entries);
  - whether triggers appear in /openorders and in history/triggers (U-KR-9).
- D2: the leverage preference on PF_XBTUSD (a refusal names the platform's schedule, U-KR-7), then an ioc of 0.0001 BTC (about 8.2 USD), role drl.
- D3 protect-first: the stp and the take_profit are verified within protect.verify_deadline_ms (5000), on the stream and by REST; otherwise emergency close and FAIL.
- D4: tighten the stop by editorder; cancel the TP by cliOrdId.
- D5: reduce-only close; two flat reads; leftovers cancelled.
- D6: fills, fees, funding accrual and PnL equal the ledger exactly. This is:
  - the first real fee sample (U-KR-6): 5.0 bps taker expected; above venue.kraken.fee_max_taker_bps gives BLOCKED_FEES;
  - the first USDT haircut and conversion sample (U-KR-8).
- D7: every transition seen on the stream.
- D8: recon clean; the first router order RTT recorded (U-KR-13).
- One automatic retry after 900 s for transient failures; otherwise NEEDS_YOU. Cost ESTIMATE: under 0.02 USD of fees, plus the spread.
- The MV-V-KR verifier row gives VenueLicence(KRAKEN).

Mutations:
- K24-1 the drill without brain consent;
- K24-2 D2 before D1;
- K24-3 PASS with a failed step;
- K24-4 more than one automatic retry;
- K24-5 a fee above the cap accepted.

Acceptance: GATE (a), (b), (c).

---------------------------------------------------------------------------------------------------
### KR25 The brain pack XV block and the charter bump (S; brain lane)
Slot: in the brain lane, after MERGE-A, with B8, after KR10. It never touches the worktree before MERGE-A.

Behaviour:
- The pack's per-venue quotes section gains Kraken.
- A cross-venue block per coin. Numbers only, each with its age, built by code, never instructions:
  - the per-venue deviation against the baseline, in bps;
  - funding per hour per venue;
  - the next Kraken hourly rate;
  - the lead venue on the last move;
  - USDT/USD in bps;
  - liquidation USD per venue over 5 min;
  - the cascade flag;
  - the fixed line "Kraken alone never confirms a move".
- The charter line bump (a human-owned version): "Binance, Bybit and OKX (USDT-settled) and Kraken (USD-settled) futures. Prices on different exchanges differ by a normal, stable basis; only gaps beyond each pair's own baseline AND beyond about 20-33 bps of two-leg cost matter. A move seen on one exchange only is weaker evidence. You decide WHAT and WHEN on a coin; code chooses the venue."
- exclude_venues may name KRAKEN. TWO_LEG covers Kraken legs.
- B10 egress blocks *.kraken.com and *.cryptofacilities.com.

Mutations:
- K25-1 a value without its age;
- K25-2 a free-text field reaches the pack;
- K25-3 Kraken alone marked as confirmation.

Acceptance: the brain lane's gate.
