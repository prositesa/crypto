PHASE 4 RISK ENGINE: IMPLEMENTATION PLAN
Planner, 2026-10-15, HEAD f3d76a2. This was a read-only run: nothing edited, no git write, no network request.

========================================================================
0. WHAT I CHECKED MYSELF BEFORE MERGING (LIVE reads of the tree today)
========================================================================

Linux gate state:
- scripts/linux_gate.py now exists but is UNTRACKED (git status "?? scripts/linux_gate.py", 1589 lines).
- scripts/linux_ledger.json and .cache/linux-gate/ do not exist yet.
- So port task L1 is still running (port chunk A) and no Linux gate run has been accepted.

What linux_gate.py does:
- `gate --label L` runs the tools and the full pytest suite in two legs:
  - leg A: PYTHONUTF8=0, LC_ALL=C;
  - leg B: PYTHONUTF8=1, LANG=C.UTF-8, TZ=UTC.
- Other subcommands: `pytest [--leg] [-- args]`, `arm64`, and `run -- CMD` (network on, no secret).
- A label such as P4-R3 is accepted (regex ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$). While a ledger exists it is judged ledger-exact; the owner order is skipped for non-L labels (:655-680).
- No HYPOTHESIS_PROFILE is passed to the container, so both legs run the dev profile (tests/conftest.py:65).
- ARM64_SPOT_TESTS holds only tests/unit/scaffold/test_lock.py (:161). The port plan makes that list append-only.

Specification read:
- master-prompt M§10, M§24-M§27, M§43-M§45, M§54, M§55, M§77, M§84.
- RULES-PRECEDENCE: void rows 1-3, resolved item 2, and the 2026-10-15 risk tools (line 49).
- readme-answers rows 93-95: the program sets margin type and leverage; the ISOLATED requirement is void.

Configuration code:
- registry.py:209-218 still makes risk.limits.* class A with AI WRITE (tool set_risk_limits, role RISK_GOVERNOR). This is the void rule.
- registry.py:52-55 FORBIDDEN_NAME_RE refuses a key SEGMENT exactly equal to margin_type, position_mode or asset_mode:
  - `risk.limits.asset_mode` is therefore impossible;
  - `risk.limits.allowed_margin_types` is fine.
- Namespaces with class H and AI NEVER exist for data., recon., exec., paper., sim. and bench.
  - No `risk.data.` prefix exists, so the name risk.data.depth_snapshot_max_age_ms cannot be used.
  - data.max_age_ms.* is the existing family (keys.py:645-678).
- keys.py key builders:
  - decimal_key has `ge` and no upper bound (:171-195);
  - fraction_key is a float in (0, 1] (:216);
  - int_key, enum_key and bool_key also exist.

L0 types already in trader_domain:
- InstrumentSpec (exchange_models.py:741-768) carries LOT_SIZE, MARKET_LOT_SIZE, MIN_NOTIONAL, PERCENT_PRICE, marketTakeBound, triggerProtect and liquidationFee. It is USD-M only: the Phase 2 parse requires MIN_NOTIONAL.
- ContractRecord covers both venues but has NO quantity limits (contract_family.py:375-393; parse_market_rest.py:244-275).
- DepthSnapshot (order_book.py:324), Candle and Timeframe (candles.py) and TradingSchedule (market_models.py:447).
- MarkPriceTick carries mark, index, funding_rate and next_funding_ms (market_models.py:336-344).
- SeriesCoverage (candle_store.py:319) and DepthRead (session.py:246-257) are NOT L0: they live in trader.marketdata.

Phase 3 plan law G3: ExchangeAdapter, READ_METHODS and the BinanceAdapter public surface are PINNED (add nothing). The signed leverageBracket read therefore cannot be added to BinanceAdapter.

Phase 2 preflight: check_leverage_cap (sys/preflight/checks.py:640-700) judges the CURRENT leverage setting of every symbol in scope. Its FAIL text says "Lower the leverage in the Binance app; the program has no tool for it", which contradicts readme-answers row 93.

Store: no schema, migration or audit chain (store/__init__.py:1-10).

GLOSSARY:
- 2.12 already has the RISK codes LIMIT_*, LIMIT_STAGE_ALLOCATION, INSUFFICIENT_MARGIN, POSITION_CONFLICT, STOP_* and NO_STOP, REDUCE_ONLY_REQUIRED, SYMBOL_NOT_ACTIVE, SIZE_BELOW_MINIMUM, SIZE_CLIPPED, INV_NO_MARTINGALE, INV_LOSS_CHASING, DUPLICATE_INTENT, STALE_INTENT and CALC_FAILURE.
- INV-20 (GLOSSARY:363) exempts risk-reducing safety exits from the audit refusal.

Captured public data ready as fixture sources:
- .cache/p4-design/techniques/raw/kl_<sym>_1h.json and _1d.json for BTC, ETH, SOL, AVAX, XRP, DOGE, BNB, LINK, XAU, TSLA and BTCUSD_PERP:
  - about 498 1h bars and 499 1d bars each;
  - 2.8 MB in total.
- .cache/p4-design/binance-risk-mechanics/: fapi and dapi exchangeInfo, fundingInfo, tradingSchedule and premiumIndex.

========================================================================
1. CONFLICTS BETWEEN THE FIVE REPORTS AND HOW THEY ARE RESOLVED
========================================================================

D-01 Persistence
- The positions:
  - requirements report and the architect's option (a): add the first Store migration in Phase 4;
  - the architect's option (b): in-memory sinks.
- DECISION: (b), with records ready for a durable store.
- Reasons:
  - the Store has no migration framework or audit chain at all;
  - the first migration belongs with Phase 5's order journal and audit_log (M§64, M§65), so designing it twice risks a rewrite;
  - nothing trades in Phase 4;
  - it avoids the arm64 leg and the Store files the port edits.
- Fail-closed rule that keeps this honest:
  - a book whose account is DURABLE (a real exchange account, or the Phase 13 paper ledger) starts UNRESTORED, and every risk-increasing intent is REJECTED with RISK.STATE_NOT_RESTORED until Phase 5 restores it;
  - only an EPHEMERAL virtual account created by the same process starts fresh (ctl dry runs, SIMULATION, BACKTEST).
- Every state object round-trips through hashed, chained records now, so Phase 5 adds only a repository.
- This is labelled in code and in the phase report (M§85).

D-02 AI reach
- Requirements and techniques reports: READ. Architect, tester and the computed task: NEVER.
- DECISION: config reach NEVER for every risk.limits.* key (no tool, no role).
- What the engine itself returns to the AI (AiRiskView through calculate_risk, Phase 6) MAY carry:
  - the verdict, the codes and the binding constraint;
  - the approved risk fraction and the worst-case R;
  - the headroom of each limit as a fraction of equity.
- It never carries a balance, a key name or a benchmark.
- Reason: M§57 makes calculate_risk the AI's way to size inside the limits. The limits are not secret; they are only unchangeable by the AI.

D-03 Verdict names
- DECISION: APPROVED, APPROVED_CLIPPED, REJECTED. These are the existing GLOSSARY and TOOLS names (append-only); REDUCED is dropped.

D-04 Leverage rule
- The positions:
  - techniques: the smallest integer leverage that satisfies BOTH the margin fit AND the isolated stress share N x min(s, 1/L) <= g_pos x E, never above L_hi;
  - the literal reading (tester mutation M14): the lowest leverage that fits the margin only.
- DECISION: the techniques rule.
  - N comes first, from the risk caps; leverage is chosen after.
  - When even L_hi cannot keep the isolated worst case within g_pos x E, N is clipped (binding LIMIT_STRESS_LOSS).
- Monotonicity after a loss: leverage is NOT required to be monotone. Quantity, notional, planned risk fraction and worst-case loss fraction ARE.
- Reason: under ISOLATED margin the posted margin is the loss bound (DOC Binance Academy glossary "Isolated Margin", updated 2026-10-13). The lowest leverage therefore maximises the loss in a wick the stop misses. Liquidation still stays at least 3 stop distances, 4 daily sigmas and 8% away.
- The user can push it towards the literal rule by lowering max_leverage.

D-05 Numbers where the reports differ (all paper-only, section 5)

| Item | Requirements | Other report | Decision | Reason |
|---|---|---|---|---|
| Open risk | 0.02 | 0.015 (techniques) | 0.015 | Stays below the 2% daily limit, so stops filling as planned cannot trip the latch |
| Position notional | 0.5 | 0.25 (techniques) | 0.25 | Smaller of the two |
| Underlying notional | 0.5 | none | 0.25 | One underlying = one position |
| Open positions | 5 | 6 (techniques) | 6 | Open risk / bootstrap risk |
| Leverage | global 3 | 5 (techniques) | global 5; family caps crypto 5, quarterly 5, TradFi 3, COIN-M 3 | TradFi reopen gaps and the closed-session EWMA mark; the COIN-M inverse liquidation is nearer and its formula is derived |
| CVaR budget | 0.03 | 0.04 (techniques) | 0.04 | Techniques derived the binding order; requirements gave no derivation. R9 recomputes the order and accepts CVaR binding first |
| Delivery cutoff | 86400 s | 48 h (binance-risk) | 172800 s | The longer cutoff |
| Cluster rho | 0.7 | 0.60 (techniques) | 0.60 | LIVE AVAX-BTC 0.66 would fall outside 0.7 |
| Correlation windows | 168 h and 720 h | 720 1h bars and 180 1d bars (techniques) | techniques | Two time scales; 168 h is noisy |
| Liquidation buffer | ratio 3 | max(3 x d_x, 4 sigma_d, 8%) (techniques) | techniques | A superset of the ratio |

D-06 Daily-loss release
- The positions: techniques want a user-only resume; requirements want a latch until 00:00 UTC.
- DECISION:
  - daily loss is a LATCH that clears itself at the next 00:00 UTC of the exchange-corrected clock;
  - drawdown, loss velocity, consecutive losses, data outage, AI fault, exchange fault, engine fault and user stop are TRIPS that only the user's RESUME clears.
- Reason: M§25 makes daily loss a per-day limit; the user chose fully automatic; a user-only daily resume would idle the system for days while he is away.
- After any release, m_resume 0.5 applies to the next 5 closed trades.

D-07 Evidence ladder
- The requirements' f_cert ladder and the techniques' Kelly cap are merged into one state machine (BOOTSTRAP, NO_EDGE, ACTIVE). It IS the M§44 evidence path.

D-08 Multipliers that have no producer yet
- Not in Phase 4: m_regime (needs the M§14 code classifier), m_conf (needs M§72 calibration), m_aal, and Kelly form B.
- Raw confidence is recorded only.
- Kelly buckets are pooled per book and strategy version.
- A later phase adds each as a downward-only factor.

D-09 Extra caps
- Position-volatility, portfolio-volatility and beta-net caps become METRICS only (M§43 says "track"). At the defaults the stress, cluster and CVaR caps bind first: portfolio vol 1.5% is looser than 4% / (1.4 x 2.3378) = 1.22% per day.
- Weekly loss (beyond M§25) and per-symbol caps (they would need dynamic key names) are not in Phase 4.

D-10 Asset and position mode
- No key, because the name is impossible.
- The engine requires multiAssetsMargin false and dualSidePosition false; otherwise RISK.ACCOUNT_MODE_UNSUPPORTED.

D-11 Bracket data
- The signed leverageBracket reads move to Phase 5:
  - the BinanceAdapter surface is pinned (G3);
  - LIVE is unreachable in Phase 4;
  - new signed reads need the user's approval.
- Phase 4 defines a BracketTable port with ranked sources and a labelled SYNTHETIC_PAPER table (section 5), accepted only for BACKTEST, SIMULATION and PAPER.
- A synthetic or missing bracket on LIVE gives CALC_FAILURE.
- maintMarginPercent and requiredMarginPercent are never read: DOC says "ignore"; LIVE shows 2.5 and 5.0 everywhere.

D-12 Instrument filters for both venues
- A NEW L0 model, InstrumentRiskSpec.
- A NEW pure parser file, plus ONE additive method MarketClient.fetch_instrument_risk(venue) that reuses the existing exchangeInfo endpoint rows.
- No Phase 2 or Phase 3 model or parser changes.

D-13 The architect's type moves
- No move of DepthRead or CommissionRate.
- L0 gets its own DepthSample and SeriesCompleteness; the composition root adapts the hub's types.

D-14 Preflight leverage cap
- R13 is CONDITIONAL on the user's yes:
  - wire the cap from the limit set;
  - judge OPEN positions only;
  - report flat symbols' leverage settings as information;
  - this is like the margin-type change of 2026-10-10.
- Without his yes, the item goes to Phase 5.
- Reason: today the check fails flat symbols at Binance's default leverage and tells the user to change the app, which contradicts readme-answers row 93.

D-15 LIVE in Phase 4
- A LIVE risk-increasing intent is REJECTED with NTC.LIVE_NOT_AUTHORIZED unless BOTH hold:
  - (a) the software live lock (phase.live_requires = 19) has passed;
  - (b) a LiveAuthorization binds the hash of a LIVE_CONFIRMED set, and the current set is tighter_or_equal to it on every key.
- Neither exists in Phase 4.
- Later the user may confirm these same numbers or change them first (RULES-PRECEDENCE resolved 2).

D-16 Data quality
- Keep Phase 3's entry rule (DEGRADED still allows entries), but RECOMPUTE entry_gate_open(state, global) rather than trusting gate_open. In addition require:
  - not excluded and not provisional;
  - verdict age <= risk.inv.verdict_max_age_ms (3000);
  - when book_judged is False, a depth sample younger than data.max_age_ms.depth_snapshot.
- These checks apply to the candidate AND every held symbol.

D-17 TradFi schedule as a risk input
- Phase 3 D18 covers data quality only. Phase 4 uses the schedule as a RISK input:
  - no new TradFi entries while the underlying is NO_TRADING or its session is unknown;
  - no new entries within tradfi_pre_close_cutoff_s of the next NO_TRADING segment;
  - m_session 0.5 within 3600 s of any session transition;
  - gap risk enters through the stress floors.

D-18 Short-history symbols in CVaR
- No proxy leader table.
- A symbol with fewer than 250 aligned days adds 1.4 x 2.3378 x |N| x sigma_d,now on top of the FHS CVaR of the rest (rho = 1, no diversification).
- With fewer than 720 complete 1h bars there is no sigma: STATS_UNAVAILABLE.

D-19 Inconsistency inside the techniques report
- Its stress rule sets the crypto floor at 0.30, but its BTC worked example implies s = 0.165.
- The RULE stands. Goldens are computed from the rule; the worked example is not a golden.

D-20 Quiet-tape replay
- Under the adopted stop-sanity rule, tester case RP1 is REJECTED with RISK.STOP_TOO_TIGHT (stop distance 22.60 against 82.76 of costs).
- A variant with a sane stop proves the notional clip (binding LIMIT_POSITION_NOTIONAL).

D-21 Number types
- Hard limits are Decimal keys (decimal_key with a new optional `le`), because they are compared exactly in the clip chain.
- Statistics are floats using only + - * / sqrt fsum, crossed into Decimal by one quantize_ratio at 1E-12.
- NaN or inf gives CALC_FAILURE.

D-22 Stale documents and configuration
- Engineers follow THIS plan where it differs from:
  - RISK_PORTFOLIO (AI-owned limits, RK-22..30, RK-40 c=1, RK-73, RK-T09/T12);
  - GLOSSARY INV-14 and OBSERVE/SHADOW;
  - sec.gov.* and universe.eligible (USDT PERPETUAL only);
  - the Rung members OBSERVE and SHADOW.
- Phase 4 touches none of these except the risk.limits row and its GLOSSARY 2.14 line.
- The engine never reads universe.eligible.*; it reads risk.limits.allowed_families.
- Phase 4 defines its own RiskBook {BACKTEST, SIMULATION, PAPER, LIVE} and LiveStage {CONTROLLED, FULL}.

D-23 Who may write a hard limit
- risk.limits.* rows are accepted from HUMAN only.
- AI and SYSTEM rows are CLASS_VIOLATION. This is stricter than other class H keys, where settings.py:103 accepts SYSTEM rows.

D-24 Day boundary
- 00:00 UTC of the exchange-corrected clock (GL 0.5). Never the host clock.

D-25 Kill-switch code
- RISK.KILL_SWITCH_ACTIVE (with the trip id in the detail), plus the trip's own limit code.
- NTC.EMERGENCY_ACTIVE stays the Sys emergency procedure's code (Phase 5).

D-26 Intent numbers
- Decimal strings for every price, quantity and fraction in TradeIntent (GL 0.5).
- JSON is parsed with parse_float=Decimal.
- A JSON number in a money field is refused.

========================================================================
2. ARCHITECTURE
========================================================================

Pure L0 modules in trader_domain:
- risk_codes, risk_intent, risk_limits, risk_verdict, risk_records, risk_inputs, risk_ports, risk_money, risk_stats, risk_sizing, risk_book, risk_state, risk_evaluate, risk_verify.
- Rules: no I/O, no clock read, Decimal money.
- Reason: trader_lab (Phase 12) and PaperBroker (Phase 13) may import only trader_domain (AR-R-01), and they must use the same evaluate (M§75, M§76).

evaluate works in two stages:
- Stage A, derive_inputs: closed bars become DerivedInputs (quantised statistics, and the scenario set referenced by its hash).
- Stage B, decide: everything else.
- A verdict replays from its record (M§47). Scenario sets are stored once per hash.

Thin application layer trader.risk (imports trader_domain only; contract AR-P-04-RISK):
- engine.py: class RiskEngine (the RiskGate);
- portfolio.py: class Portfolio;
- reservations.py, inputs.py, virtual_account.py, memory_store.py.

Composition root: the trader.admin.ctl risk commands now, and later the core service package (port task L8).

Path of an intent:
1. AI JSON becomes a strict TradeIntent.
2. RiskEngine.evaluate takes the per-book lock and gathers the inputs with their ages.
3. The L0 evaluate runs.
4. The audit record is written first.
5. A reservation is made.
6. The result is a RiskVerdict plus an ApprovedOrderIntent, which is Phase 5's input.

Risk-reducing intents take a branch that reads only the position and reduce-only validity.

========================================================================
3. STANDING LAWS AND THE GATE (every engineer, every task)
========================================================================

Start conditions:
- S1: the user approves STARTING the Phase 4 implementation (his request so far is the design).
- S2: port chunk A (L1-L5) is accepted GREEN by the lead.
- S3: no port task runs at the same time.
  - Recommended slot: after chunk A, before chunk B.
  - L7, L8 and L12 cite line numbers in scope.py, contracts.py, test_tripwires.py, pyproject.toml and keys.py. Phase 4 appends will shift them, so those engineers match by content. Phase 4 only appends.

Gate:
- Each task ends with `C:/Python314/python.exe -I scripts/linux_gate.py gate --label P4-R<n>` GREEN. Hardening tasks use P4-H<n>; the verifier uses P4-V.
- If linux_gate.py is missing, `image` fails, or the gate exits 3: STOP and return complete=false with the reason.
  - Never fall back to the retired Windows gate.
  - A laptop .venv pytest run is a smoke check only and never counts as acceptance.
- While scripts/linux_ledger.json exists (until L7), GREEN means ledger-exact:
  - never edit the ledger;
  - never touch a failure the ledger owns;
  - a Phase 4 test that fails on Linux is RED.
- No windows_only marker. Text I/O is explicit utf-8. ctl output is ASCII (leg A).

Laws:
- Git and the tree:
  - no git writes; the lead commits only when the user asks;
  - never revert, stash, reset or clean;
  - the port's uncommitted edits (pyproject.toml, scripts/lock.py, ...) stay exactly as found; append only.
- Scratch, downloads and dependencies:
  - scratch only under .cache/p4-impl/<task>/;
  - no downloads;
  - no new dependency (numpy stays lab-only; no scipy, no pandas in core); no version bump.
- Read-only towards the exchange:
  - no order, cancel, leverage, margin-type, position-mode, asset-mode, transfer, withdraw or listenKey code;
  - no new signed endpoint and no private stream;
  - the network only through `linux_gate.py run` for the user's public check.
- AI and benchmarks:
  - no AI provider call;
  - no free text drives logic;
  - no bench.* import, field or string.
- Names:
  - never verb+noun (noun one of order(s), position(s), trade(s), intent) for a def, class, call or import name (scope.py:150-171);
  - use evaluate, decide, recheck, assess, reserve, choose_leverage, position_count, TradeIntent, ApprovedOrderIntent;
  - never a function named max_open_positions, close_position, submit_intent or set_leverage;
  - fields and key strings are not scanned.
- Arithmetic and determinism:
  - Decimal with explicit Context objects, never the global context;
  - quantities ROUND_DOWN to step; stops rounded toward the entry;
  - floats only for statistics, through quantize_ratio;
  - no math.exp, math.log, math.pow, statistics.correlation or math.sumprod in the decision path;
  - no random, no uuid;
  - time only from the injected clock state.
- Fail closed:
  - a missing, stale, NaN or unknown input on the risk-increasing path gives REJECTED with a code;
  - no exception escapes evaluate;
  - never a default value;
  - UNKNOWN is never PASS.
- Tests:
  - Linux-native;
  - exactly THREE property files in the whole phase, each holding property tests only and each under about 3 s at the dev profile:
    - tests/unit/risk/test_risk_math_properties.py
    - tests/unit/risk/test_engine_limit_properties.py
    - tests/unit/risk/test_engine_gate_properties.py
  - no @settings(max_examples); use @example for edges;
  - consistent limit sets are built by construction (never filtered);
  - oracles use fractions.Fraction and never call engine helpers;
  - fixtures are captured public data, trimmed, with a README line naming the .cache/p4-design source; tests never read .cache.
- Mutations (the procedure is laid out separately below).
- Handoff: honest counts; complete=false with not_done when anything is left.

Mutation procedure:
- Use a host-side driver, .cache/p4-impl/mutate.py. For each mutation it:
  1. backs up the file;
  2. replaces the exact text;
  3. runs `C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <named ids>`;
  4. restores the file and checks its hash.
- At the start of every run, the driver restores any file left mutated by a power cut.
- Report one line per mutation: the edit and the failing test id.
- A surviving mutation means the tests are weak: fix the tests, not the mutation list.

Must not change in the whole phase:
- Phase 1-3 behaviour and tests. The only exception: the test lines named in R1 that pin the void AI-owned limits.
- Tripwire tables. They grow only by PHASE_4_PACKAGES = {"trader.risk"} and the two SCOPE-LATER grants of R11. No SCOPE-TRADE, CRED, PROC, NET, URL or STREAM grant.
- ContractRecord, InstrumentSpec, MarketHub, BinanceAdapter and ExchangeAdapter.
- universe.eligible.*, sec.gov.*, Rung and FORBIDDEN_NAME_RE.

========================================================================
4. TASKS (sequential; each leaves the gate GREEN)
========================================================================

------------------------------------------------------------------------
R0  Guardrails before any risk code (size S)
------------------------------------------------------------------------
Goal: the scanners and contracts that keep Phase 4 honest exist before the first risk line.

Files:
- tests/architecture/rules/money.py
- tests/architecture/rules/scope.py
- tests/architecture/test_tripwires.py
- pyproject.toml
- tests/architecture/rules/contracts.py
- tests/architecture/test_import_contracts.py
- new tests/architecture/test_risk_static.py

Behaviour:
- MONEY_TOKENS += stop, entry, exit, liq, liquidation, exposure, loss, losses, profit, mark, bid, ask, upnl, drawdown, hwm, risk.
  - Tester LIVE: 0 findings at f3d76a2.
  - Re-measure after chunk A. If a port file is hit, do not edit port code: drop that token and record it.
- scope.py:
  - PHASE_4_PACKAGES = frozenset({"trader.risk"});
  - PHASE_4_GRANTS: tuple[Grant, ...] = (). The rows arrive in R11, with the classes; a grant for a missing file fails the stale-grant test.
- test_tripwires.py:
  - CODE_PACKAGES |= PHASE_4_PACKAGES; ALL_GRANTS += PHASE_4_GRANTS;
  - new tests:
    1. every Phase 4 grant names an existing file and "AR-P-04";
    2. new_restricted_grants(PHASE_2_GRANTS + PHASE_3_GRANTS, PHASE_4_GRANTS) equals exactly PHASE_4_LATER_ROWS (empty now);
    3. names_phase(docstring, 4) for trader.risk;
    4. the Phase 4 package set is disjoint from earlier phases.
- pyproject.toml, contract AR-P-04-RISK:
  - type forbidden; source_modules ["trader.risk"];
  - forbidden_modules = every other core package of tests/unit/scaffold/test_layout.py EXPECTED_PACKAGES, plus trader_harness, trader_shim, trader_ctl, trader_dash and trader_lab;
  - allow_indirect_imports = false.
- contracts.py:
  - ContractSpec("AR-P-04-RISK") with the fixture {"trader/risk/leak.py": "import trader.config\n"};
  - NOT_YET_ENFORCED changes:
    - narrow "RK-76 / INV-17" to Evidence, ToolGateway, Scheduler and Trigger (Phase 6);
    - mark "AR-R-01-ENG scope" answered for risk (L0 ports) and still open for execution (Phase 5);
    - add "Guard never imports trader.risk" (Phase 5, RK-17).
- test_import_contracts.py EXTRA_BREAKS: trader.risk importing trader.marketdata, trader.store, trader.admin, trader.adapters or trader_dash.
- test_risk_static.py: fixture self-tests first, then applied to src/trader/risk/** and src/trader_domain/risk_*.py. It forbids:
  - importing socket, ssl, HTTP libraries, asyncio subprocess, os.environ, random, uuid or numpy;
  - using statistics.correlation, math.sumprod, math.exp, math.log* or math.pow;
  - calling time.time, time.monotonic or datetime.now/utcnow;
  - any string containing "bench";
  - any exchange host.

Tests: a fixture break for every rule; a vacuous pass on the empty package.

Mutations:
- drop "stop" from MONEY_TOKENS;
- delete the contract;
- add `import trader.config` to trader/risk/__init__.py;
- add `import random` in a risk fixture;
- add a SCOPE-TRADE row to PHASE_4_GRANTS.

Acceptance: P4-R0 GREEN.

Must not: write product code or any grant row.

------------------------------------------------------------------------
R1  The hard limits become the user's (size M)
------------------------------------------------------------------------
Goal: risk.limits.* is class H, AI NEVER and HUMAN rows only, with the proposed paper defaults and consistency rules.

Files:
- registry.py:209-218 becomes NamespaceRule("risk.limits.", KeyClass.H, AiReach.NEVER, "RISK_PORTFOLIO", note="user-owned hard limits: M§10, M§25, M§38; RULES-PRECEDENCE resolved 2"), with no write_tool, write_roles or read_tools.
- settings.py: a risk.limits.* row whose actor is not HUMAN gives CLASS_VIOLATION.
- keys.py:
  - decimal_key gains `le` and `gt` (both optional, default None);
  - new PHASE_4_KEYS, registered in default_registry().
- deferred.py: remove exec.intent.ttl_s and exec.risk.max_verdict_age_ms; they are registered with the same defaults.
- consistency.py.
- config/settings/defaults.export.toml, regenerated with the command L5 established.
- docs/GLOSSARY.md 2.14: the risk.limits row, and any one-liners that test_documented_names requires.
- Tests to re-point:
  - tests/unit/config/test_registry.py:44, :145, :259 (the seed test moves to promo.*) and :412;
  - test_key_model_config.py:147;
  - test_secret_names_and_depth.py:148;
  - test_loader_fail_closed.py:81;
  - the type table of test_properties.py.
- New tests/unit/config/test_risk_keys.py.

Keys: section 5. Every default's source text is "proposed default, not financial advice, to be calibrated; SIMULATION and PAPER only (RULES-PRECEDENCE resolved 2)". It stays lower case, because test_documented_names.py:137 refuses an upper-case PROPOSED.

Technical ranges only (the user owns the values):
- fractions in (0, 1];
- exposure fractions in (0, 125];
- leverage an integer from 1 to 125;
- counts and seconds integers >= 1;
- kelly_fraction in (0, 0.5] (full Kelly is forbidden);
- min_liq_buffer_ratio > 1;
- lists are non-empty subsets.

Consistency rules (each violation gives one CONTRADICTION naming the key; each rule runs only when all its keys exist):
1. probe <= initial <= max_risk_per_trade.
2. max_risk_per_trade <= max_cluster_risk <= max_open_risk.
3. max_risk_per_trade <= daily_loss <= max_drawdown.
4. max_risk_per_trade <= each family max_risk_fraction.
5. max_risk_per_trade <= max_position_stress <= max_stress_loss.
6. max_risk_per_trade <= max_portfolio_cvar.
7. max_position_notional <= max_gross_exposure, and net <= gross.
8. gross <= max_leverage x max_margin_fraction.
9. each family max_leverage <= max_leverage.
10. data.max_age_ms.depth_snapshot <= exec.risk.max_verdict_age_ms.
check_consistency(defaults) must be [], and the Phase 3 rules stay true.

Tests K1-K12:
- K1: the row is H/NEVER with no tools.
- K2: check_ai_read and check_ai_write refuse every risk.limits key for the tools {set_risk_limits, get_risk_limits, ""} crossed with the roles {RISK_GOVERNOR, FINAL_DECISION, ""}.
- K3: AI and SYSTEM rows are refused; a HUMAN row is accepted.
- K4: the label text and the class.
- K5: range edges; a bool or 1.0 given for an int; NaN and Infinity; a JSON number given for a decimal.
- K6: each consistency rule.
- K7: the defaults are consistent.
- K9: the export is regenerated.
- K11: no set_risk_limits or get_risk_limits remains in NAMESPACE_RULES.
- K12: FORBIDDEN_NAME_RE still refuses the margin_type and asset_mode segments.
- K8 (every key is read) lands in R11.

Mutations:
- the row back to A/WRITE;
- `le` removed from one key;
- one consistency rule removed;
- a SYSTEM row accepted;
- a default without the label.

Acceptance: GREEN. The export diff shows only the Phase 4 keys added and the two deferred keys moved.

Must not: change any other row, name or default.

------------------------------------------------------------------------
R2  L0 decision vocabulary (size M)
------------------------------------------------------------------------
Files:
- src/trader_domain/risk_codes.py, risk_intent.py, risk_limits.py, risk_verdict.py, risk_records.py;
- docs/GLOSSARY.md 2.12: one line per new code, and the APPROVED_CLIPPED name;
- tests/unit/risk/__init__.py, strategies.py, support.py (builders from registry defaults and quality_support.py; never typed-in thresholds);
- test_reason_codes.py, test_intent_schema.py, test_limit_set.py, test_records.py.

risk_codes:
- RiskCode: a closed StrEnum in catalogue order.
- CodeKind {R, C, I} and code_kind().
- New RISK codes, each with its kind (the closed set and the codes it reuses are listed after this):

| Code | Kind |
|---|---|
| LIMIT_CVAR | R/C |
| LIMIT_STRESS_LOSS | R/C |
| LIMIT_FAMILY | R/C |
| LIMIT_SECTOR | R/C |
| LIMIT_UNDERLYING | R/C |
| LIMIT_MARGIN_BUDGET | R/C |
| LIMIT_LOSS_VELOCITY | R |
| LIMIT_CONSECUTIVE_LOSSES | R |
| STOP_TOO_TIGHT | R |
| STATS_UNAVAILABLE | R |
| KELLY_NO_EDGE | R in LIVE, I in PAPER |
| KILL_SWITCH_ACTIVE | R |
| DELIVERY_TOO_CLOSE | R |
| SESSION_CLOSED | R |
| FAMILY_NOT_ALLOWED | R |
| ACCOUNT_MODE_UNSUPPORTED | R |
| STATE_NOT_RESTORED | R |
| PRICE_OUT_OF_BAND | R |
| TAKE_PROFIT_WRONG_SIDE | R |

- What the closed set also holds:
  - the GL 2.12 RISK codes it uses;
  - NTC members: the four market-data codes take their VALUES from NoTradeCode (single definition); then EXCHANGE_INCONSISTENT, EXCHANGE_DEGRADED, NETWORK_DOWN, RECONCILIATION_PENDING, RECONCILIATION_FAILED, UNKNOWN_POSITION_STATE, SYMBOL_REDUCE_ONLY, CLOCK_SKEW, DB_CORRUPTION, AUDIT_UNWRITABLE, WITHDRAWAL_PERMISSION_DETECTED, AI_UNAVAILABLE, MALFORMED_AI_RESPONSE and LIVE_NOT_AUTHORIZED;
  - MODE.STAGE_NOT_ELIGIBLE and MODE.BOOK_DISABLED;
  - SYS.INTERNAL_FAULT, SYS.CONFIG_INVALID, SYS.CLASS_VIOLATION and SYS.AUDIT_WRITE_FAILED.

risk_intent:
- Enums:
  - RiskBook, LiveStage;
  - IntentAction {ENTER_LONG, ENTER_SHORT, ADD, REDUCE, CLOSE, MOVE_PROTECTION, CANCEL_ENTRY, REPLACE_ENTRY};
  - IntentEffect {RISK_INCREASING, RISK_REDUCING};
  - OrderKind, TimeInForce {GTC, IOC, FOK, GTX}, SizingBasis {RISK_FRACTION, NOTIONAL_FRACTION}, WorkingType.
- Specs: StopSpec, TakeProfitSpec (at most 3), TrailingSpec.
- TradeIntent: frozen, strict, extra fields forbidden. Fields:
  - book, strategy_version_id, decision_id, opportunity_id;
  - symbol, action, trade_ref;
  - order_kind, entry_price, time_in_force;
  - sizing, leverage_request, margin_type_pref;
  - protection, invalidation_price, timeframe (15m, 1h or 4h);
  - raw_confidence, risk_reward and expected_value_r (recorded only);
  - evidence_refs, created_utc_ns.
- trade_intent_id(): GL 2.13, "ti_" + 26 Crockford base32 characters of the SHA-256 of canonical {v:1, strategy_version_id, book, symbol, action, trade_ref, target_ref, trigger_ref, leg}.
- parse_intent_json(): uses parse_float=Decimal.

risk_limits:
- LIMIT_LABEL = "proposed default, not financial advice, to be calibrated".
- LimitSetStatus {REGISTRY_DEFAULT, USER_SET, LIVE_CONFIRMED}.
- FamilyLimits; RiskLimitSet (frozen, no defaults); LIMIT_KEYS; from_values(); content_hash.
- live_summary() returns: risk per trade, maximum exposure (the gross cap), leverage cap, daily loss limit, the hash, the status and the label. Withdrawal permission comes from the Phase 2 preflight.
- tighter_or_equal(a, b), with a direction table that covers every key:
  - smaller is tighter for caps and counts;
  - larger is tighter for min_liq_*, min_time_to_delivery_s and tradfi_pre_close_cutoff_s;
  - a subset is tighter for allowed_*;
  - false is tighter for tradfi_closed_session_entries;
  - FLATTEN is tighter than BLOCK_ONLY.
- RiskMethod.from_values() for the risk.inv.* constants. It computes the EWMA lambda once with decimal arithmetic in an explicit context and stores it as a float.

risk_verdict:
- VerdictDecision; LimitUse(code, used, limit, headroom_after).
- RiskVerdict fields:
  - decision, reason_codes, binding_constraint;
  - approved_quantity (a decimal string), approved_notional_usd and its fraction;
  - effective_leverage, margin_type, margin_asset;
  - max_loss_fraction, worst_case_loss_r, risk_reward_net;
  - liq_price_estimate, liq_distance_fraction, liq_required_fraction;
  - cvar_contribution_fraction, utilization;
  - limit_set_hash and status, book, valid_until_utc_ns;
  - inputs_hash, derived_hash, engine_version, dry_run, reservation_id.
- ApprovedOrderIntent (frozen and hashed):
  - intent and verdict ids; book, symbol, venue, family, side;
  - step-aligned quantity; order kind; tick-aligned entry; time in force;
  - stop plan: STOP_MARKET, trigger tick-aligned toward the entry, working type, close-position or quantity;
  - take-profit plan; reduce_only false for entries;
  - target_leverage, target_margin_type, margin asset;
  - preconditions: flat on the symbol to change margin type; isolated leverage cannot be lowered with a position open (-4161);
  - limit_set_hash, inputs_hash, reservation_id, valid_until;
  - verify() refuses a hand-built approval whose hash does not match.
- AiRiskView (fractions and R only) and FeasibilityAnswer.

risk_records:
- canonical_json: sorted keys, ASCII, Decimal as canonical text.
- record_hash and prev_hash chains.
- Records: RiskCheckRecord, RiskLimitSetRecord, RiskEventRecord, ScenarioSetRecord.
- Event payloads: TradeApproved, TradeRejected, LimitBreached, LimitsChanged, KillSwitchEngaged, KillSwitchReleased.

Tests:
- C1-C10:
  - values match ^(RISK|NTC|MODE|SYS)\.[A-Z][A-Z0-9_]*$;
  - the list is pinned and append-only;
  - NTC values equal NoTradeCode;
  - the order is deterministic;
  - GLOSSARY 2.12 matches in both directions;
  - messages carry no value.
- Schema strictness: unknown key, NaN, inf, a JSON number in a money field, a float, confidence outside [0, 1], more than 3 take profits.
- trade_intent_id golden vector.
- content_hash is independent of key order and changes with any value.
- A direction exists for EVERY key.
- ApprovedOrderIntent.verify.
- AiRiskView has no money-named or bench field.
- Record round trip and chain tamper detection.

Mutations:
- a code removed;
- an NTC value re-spelled;
- one direction flipped;
- the hash computed over unsorted keys;
- a balance field added to AiRiskView;
- parse_float omitted.

Must not: edit NoTradeCode or market_quality.py.

------------------------------------------------------------------------
R3  L0 inputs, ports and instrument filters for both venues (size M)
------------------------------------------------------------------------
Files:
- src/trader_domain/risk_inputs.py, risk_ports.py;
- new src/trader/adapters/binance/parse_instrument_risk.py;
- market_client.py: ONE added method, fetch_instrument_risk(venue), that reuses the existing exchangeInfo endpoint row, budget and error mapping;
- tests/unit/risk/test_inputs.py;
- tests/unit/adapters/binance/test_parse_instrument_risk.py, with trimmed captured rows (README line) from binance-risk-mechanics fapi_exchangeInfo.json and dapi_exchangeInfo.json: BTCUSDT, ETHUSDT, BTCUSDC, BTCUSDT_261225, TSLAUSDT, XAUUSDT, USDBRLUSDT, BTCUSD_PERP, ETHUSD_PERP, BTCUSD_261225.

Public names, value types:
- InstrumentRiskSpec: symbol, venue, family, margin_asset, contract_size, tick, step, min_qty, max_qty, market_step, market_min_qty, market_max_qty, min_notional (None for COIN-M), percent_price_up and _down, market_take_bound, trigger_protect, liquidation_fee, underlying_type, underlying_sub_types, delivery_ms, position_control_side, status_raw, as_of.
- Brackets: BracketBasis {NOTIONAL, QUANTITY}; BracketSource {SIGNED_READ, CONTRACT_INFO_PUSH, SYNTHETIC_PAPER}; BracketTier; BracketTable; SYNTHETIC_PAPER_BRACKETS; bracket_admissible(book, table).
- FeeRates.
- Account: PoolBalance; HeldPosition (exchange liquidation price, margin type, leverage, isolated wallet, known stop or None, trade_ref); WorkingEntry; ReservationView.
- AccountState: as_of, durable, reconciled, pools, positions, working entries, multi_assets, dual_side, api_trading_locked.
- OperatingFacts: ai_available, exchange_degraded, network_down, reconciliation, clock_usable, db_ok, audit_ok, withdrawal_permission_detected, unknown_position_symbols.
- Others: SeriesCompleteness, DepthSample, SessionSegment, TradeOutcome, MarketFacts, RiskInputs, LiveAuthorization.

Public names, Protocols:
- AccountReader, InstrumentSource, BracketSource, FeeSource, CandleReader, DepthSource, SessionCalendar, OutcomeReader, RiskStore, AuditSink, RiskGate.

Behaviour:
- Everything is frozen, strict and Decimal, and carries its as_of. Unknown is None, never a default.
- The parser never reads maintMarginPercent or requiredMarginPercent; the model has no such field.
- positionControlSide (LIVE: NONE on all 905 symbols). Any other value blocks entries on that side; the semantics are UNVERIFIED.
- COIN-M without MIN_NOTIONAL is valid.

Tests:
- Goldens: BTCUSDT tick 0.10, step 0.001, min_qty 0.001, max_qty 1000, market max 120, min notional 50, PERCENT_PRICE 1.05/0.95, liquidation fee 0.0125.
- COIN-M: step 1, contract size 100 (BTC) and 10 (ETH), no minimum notional.
- TSLAUSDT and XAUUSDT filters; the quarterlies' delivery_ms.
- Malformed rows refused.
- fetch_instrument_risk through the existing fake transport.
- The bracket admissibility matrix.
- Protocol conformance of the fakes.

Mutations:
- maintMarginPercent read;
- MIN_NOTIONAL required on COIN-M;
- contract size defaulted to 100;
- market max qty taken from LOT_SIZE;
- SYNTHETIC admitted on LIVE.

Must not: change ContractRecord, InstrumentSpec, the existing parse functions, MarketHub, BinanceAdapter or ExchangeAdapter; add an endpoint row or a signed read.

------------------------------------------------------------------------
R4  Money and margin math (size M)
------------------------------------------------------------------------
Files:
- src/trader_domain/risk_money.py;
- tests/unit/risk/test_risk_math_golden.py;
- property file 1, part one.

Public names:
- Rounding: floor_to_step, stop_toward_entry, price_on_tick.
- Notional and PnL: linear_notional; inverse_notional_usd (contracts x contract size); coin_value (the existing cut at 1E-8); linear_pnl; inverse_pnl.
- combined_entry: weighted arithmetic for linear, contract-weighted HARMONIC for inverse.
- Brackets: bracket_for, maintenance_margin, cum_continuity_report (WARN only).
- LiquidationEstimate (price or NONE, tier, iterations).
- liquidation_price, for linear and inverse, isolated and cross:
  - iterate on the tier that contains the notional AT the liquidation price, at most 8 times, else CALC_FAILURE;
  - a non-positive denominator or a negative price gives NONE.
- cost_to_open, with Binance's assumed price:
  - market: last x 1.0015;
  - limit long: the order price;
  - limit short: max(last x 1.0015, mark, order price);
  - plus the open loss.
- fee_estimate, funding_estimate.
- loss_per_unit:
  - L_u = |P_e - S_x| + c_e P_e + c_x S_x + P_e max(0, adverse funding) n_fund, where S_x is S moved by k_s x stop slippage to the loss side;
  - inverse: the USD loss per contract is CS x |P_e - S_x| / P_e.

Formulas:
- USD-M, VERIFIED (LIVE reproduction of the Binance FAQ: 1153.2565 and 26316.8933):
  LP = (WB - TMM1 + UPNL1 + cum - side x |Q| x EP) / (|Q| x MMR - side x |Q|)
  Isolated: WB = isolated wallet, TMM1 = UPNL1 = 0.
- COIN-M, DERIVED and UNVERIFIED until Phase 5 compares positionRisk:
  LP = |N| x (MMR + side) / ((WB - TMM1 + UPNL1 + cum) / CS + side x |N| / EP)

Tests:
- Goldens G1-G14, ids naming the source. G6's add-at-45,000 value (35,857.67) is excluded.
- binance-risk worked examples L1-L4, C1-C5 and both cross examples, each with plug-back residual 0.
- The liquidation identity at the Fraction LP.
- A hostile global decimal context (prec 5, ROUND_UP) changes nothing.
- Properties:
  - P5: COIN-M exactness and harmonic additivity;
  - P6: bracket lookup total and monotone; maintenance margin continuous at every floor;
  - liquidation ordering: an inverse long is nearer than a linear long at the same leverage.

Mutations:
- M10 MMR term dropped; M11 cum sign; M12 short sign; M13 tier off by one;
- M17 linear formula for COIN-M; M18 zero denominator; M20 coin value rounded;
- M21 COIN-M notional = price x qty; M22 global context; M23 contract size 100 for all;
- M24 arithmetic VWAP for inverse; M25 loss rounded toward zero;
- HALF_UP rounding;
- the tier taken at the entry notional.

------------------------------------------------------------------------
R5  Statistics (size M/L)
------------------------------------------------------------------------
Files:
- src/trader_domain/risk_stats.py;
- tests/unit/risk/test_stats.py;
- property file 1, part two;
- tests/integration/risk/test_replay_volatility.py;
- new fixtures tests/unit/risk/data/klines_1h.json.gz and klines_1d.json.gz:
  - [open_ms, open, high, low, close] text rows for BTCUSDT, ETHUSDT, SOLUSDT, AVAXUSDT, XAUUSDT, TSLAUSDT and BTCUSD_PERP;
  - from techniques/raw, captured 2026-10-15; README line;
- the existing Phase 3 kline fixtures.

Public names:
- Kernels: simple_returns, fsum mean, variance and covariance.
- Volatility:
  - seasonal_profile (n0 = 30 shrinkage); VolQuality {OK, INSUFFICIENT, INCOMPLETE, STALE, UNRELIABLE}; VolEstimate;
  - vol_estimate: EWMA of deseasonalised 1h simple returns:
    - half-life 24, seeded on 24 bars, at least 168 warm-up bars;
    - sigma_d = sqrt(v x the sum of S_h^2 over the next 24 hours);
    - sigma_now = max(the 1h-based value, the EWMA 0.94 of 1d returns);
    - sigma_ref = the median of the last 30 daily readings;
    - floors: 0.5% crypto, 0.3% TradFi.
  - wilder_atr(n = 14) on the intent's timeframe, used for stop sanity only.
- Correlation and clusters:
  - pair_correlation;
  - rho_used = max(|rho| on 720 1h bars (min 500), |rho| on 180 1d bars (min 120));
  - clusters: union-find in a deterministic order, an edge at rho_used >= 0.60;
  - the same base asset is forced to rho 1;
  - a missing rho is 1 within the same group (crypto families together; TradFi by underlyingType) and 0.5 across groups;
  - beta (a metric only).
- Scenarios and CVaR:
  - ScenarioSet;
  - fhs_scenarios on 1d bars: W = all aligned days up to 499, at least 250; z uses sigma known at t-1; scenario = max(-0.99, z x sigma_now);
  - portfolio_cvar: the mean of the k = ceil(W(1 - alpha)) worst losses, ties broken by date; Euler components;
  - cvar_used = max(FHS, 1.4 x 2.3378 x sigma_p), plus the D-18 add-on;
  - max_add_under_cvar: 40 deterministic bisection steps, then floor to step.
- Stress:
  - stress_move = max of three:
    - the worst 1-day adverse move in the window;
    - the 2025-10-10 crash, as a CONSTANT table (LIVE): BTC -16.5%, ETH -22.1%, BNB -34.4%, SOL -36.0%, XRP -57.9%, LINK -62.9%, DOGE -66.2%, AVAX -70.3%;
    - the family floor;
  - stress_loss: W_i = min(|N| x s_i, |N| / L) + fees under ISOLATED; |N| x s_i under CROSSED.
- quantize_ratio.

Series gates:
- the 1h series is complete with at least min_1h_bars;
- the newest bar is the last closed bar;
- at most 20% zero-range bars in the last 168;
- never the forming bar.

Tests:
- VT-01 goldens and kernel hash; VT-05 gates; VT-07 forming-bar spy.
- VT-09 replay of the captured sigmas at 1E-9. The fixtures hold about 498 1h bars, so these tests build RiskMethod with min_1h_bars 480 and say why.
- CV-01 FHS golden with k = ceil; CV-02 bisection maximal within one step; CV-04 crash constant always present; CV-06 add-on; CV-07 positive homogeneity.
- Golden CVaR on [-5..4]: alpha 0.8 gives 4.5, alpha 0.95 gives 5.
- CR-01 order independence; CR-02 same base asset; CR-05 missing rho = 1.
- RP1-RP7 replays:
  - Wilder ATR14 = 11.3450008853 on BTCUSDT 1m and 6.2929886222 on XAUUSDT 1h;
  - flat series: the floor or INSUFFICIENT;
  - premium klines are refused as prices;
  - the forming bar changes ATR;
  - too few bars give INSUFFICIENT.

Mutations:
- M62 upper tail; M63 too few samples; M64 NaN propagates;
- M70 forming bar read; M71 no floor; M72 premium series accepted; M73 default sigma;
- |rho| changed to rho; ceil changed to floor;
- shrinkage removed; crash constant dropped; wrong lambda.

------------------------------------------------------------------------
R6  Sizing components (size M)
------------------------------------------------------------------------
Files:
- src/trader_domain/risk_sizing.py;
- tests/unit/risk/test_sizing.py;
- property file 1, part three.

kelly_cap:
- Expectancy form: mu_LB = mu - t x s / sqrt(n).
  - t is the 90% Student quantile from the first-order Cornish-Fisher expansion around z = 1.2816 (deterministic).
  - f = kappa x max(0, mu_LB) / (s^2 + mu^2).
- States:
  - BOOTSTRAP (n < 50): initial_risk_fraction. A new bucket gets min(initial, pooled cap).
  - NO_EDGE: the probe fraction in SIMULATION and PAPER; 0 in LIVE (KELLY_NO_EDGE).
  - ACTIVE: clamp(f, probe, max_risk_per_trade).
- Decay: min(the LCB of the last 100 trades, the LCB of all).
- CLAMP at every update: f_new = min(computed, f_old).
- An increase happens only when all hold:
  - it is the weekly tick;
  - the book is at a new closed-equity high;
  - the last closed trade was not a loss;
  - the step is at most +25% per 7 days;
  - the result stays within max_risk_per_trade.
- Decreases apply at once.

Multipliers, each in [0, 1]:
- vol_multiplier = clamp(sigma_ref / sigma_now, floor, 1);
- drawdown_multiplier: 1 up to 3% drawdown, then linear down to 0.25 at the limit;
- day_multiplier: 0.5 from half of the daily limit;
- streak_multiplier: 0.5 after 5 losses;
- resume_multiplier: 0.5 for 5 trades;
- session_multiplier: 0.5 within 3600 s of a TradFi transition.

Other functions:
- effective_risk_fraction.
- stop_sanity: STOP_TOO_TIGHT when d_stop < max(0.5 x ATR14 / P, 4 x the round-trip cost).
- liquidation_requirement = max(3 x d_x, 4 x sigma_d, 0.08, the TradFi open move).
- choose_leverage, per D-04:
  - L_hi = the largest integer <= min(global cap, family cap, bracket max at N, leverage_request) whose liquidation distance meets the requirement (searched downward);
  - L* = the smallest integer satisfying both N/L <= M_max x E - M_used and |N| x min(s, 1/L) <= g_pos x E;
  - if L* > L_hi, N is clipped.
- reentry_clip (RK-54, INV_LOSS_CHASING): after a loss on the same symbol within the martingale window, quantity and risk fraction are at most the earlier trade's.
- add_on_loss_side (RK-55, INV_NO_MARTINGALE).

Tests:
- KL-01..07, including the LIVE counterexample (R = 50 x 0, 5 x +5, 10 x -1, then -0.001: the cap must not rise).
- VT-02/03 monotonicity.
- LQ-03..06:
  - L* is the smallest feasible integer;
  - an unknown MMR or cum rejects;
  - leverage never changes the N computed by the risk caps;
  - an ADD keeps leverage at least the existing one.
- KS-07: the brakes only reduce.

Mutations:
- M40 a factor above 1;
- M41 the cold-start switch takes the larger Kelly after a loss;
- the clamp removed;
- t changed to 0;
- a step up without a new high;
- the leverage search ignoring the stress share;
- the inverse requirement treated as linear.

------------------------------------------------------------------------
R7  Book metrics and cap headroom (size M)
------------------------------------------------------------------------
Files:
- src/trader_domain/risk_book.py;
- tests/unit/risk/test_portfolio_correlation.py and test_book.py.

Public names:
- ExposureKind {POSITION, WORKING_ENTRY, RESERVATION, COLLATERAL, CANDIDATE}.
- Exposure: signed USD notional, r_i, W_i, cluster, family, underlying, sectors, margin asset, margin used.
- BookMetrics.
- Equity:
  - equity_for_sizing: E_size = the sum over pools of min(wallet, margin balance) in USD. USDT, USDC, USD1 and U count 1:1 (a stated assumption); coin pools are valued at the hub index; stale data gives CALC_FAILURE.
  - equity_marked: E_mark, with flows excluded.
  - base_equity: min(E, the controlled cap) for CONTROLLED LIVE.
- book_metrics; cap_headroom (per cap: the largest candidate quantity and its code).
- position_count (RK-S4b): distinct symbols with a position, a working or UNKNOWN entry, or a reservation.

Rules:
- COIN-M collateral delta, in coin = W + sum(side x N x CS / EP). It is valued in USD and counts as LONG exposure in net, underlying, cluster, CVaR and stress, and in E_mark.
- A position with no known stop counts r_i = |N| x s_i / E.
- No hedge credit anywhere.
- BTCUSDT, BTCUSDC, BTCUSDT_261225, BTCUSD_PERP and BTCUSD_261225 are one underlying bucket.
- Sectors come from underlyingSubType (every label other than "Crypto"); for TradFi from underlyingType.

Tests:
- CR-03: LONG BTC, ETH, SOL and AVAX at 0.25% each fill the 1% cluster; a fifth crypto long is clipped or rejected with LIMIT_CORRELATION.
- CR-04: an opposite position frees no cluster risk.
- The same-underlying bucket.
- Collateral: a 0.05 BTC wallet is 5,000 USD of delta; a short of 50 contracts brings it to 0.
- The count rule, including reservations and an ADD.
- A USDC-margined candidate on a USDT-only account gives INSUFFICIENT_MARGIN.

Mutations:
- M06 net computed as gross, or sign flipped;
- M07 reservations ignored;
- M60 correlation sign ignored;
- M61 cluster computed per symbol;
- collateral ignored;
- a missing stop counted as 0 risk.

------------------------------------------------------------------------
R8  Risk state and the kill switch (size M)
------------------------------------------------------------------------
Files:
- src/trader_domain/risk_state.py;
- additions to risk_records.py;
- tests/unit/risk/test_kill_switch.py and test_state.py.

Public names:
- DayLedger: the UTC day key from the exchange-corrected clock.
- RiskState per book:
  - status FRESH, RESTORED or UNRESTORED;
  - HWM_total and HWM_closed; the day ledger; the daily latch; trips;
  - counters; the Kelly state; the last loss per symbol; served intent ids.
- TripKind; Trip (deterministic id); KillCommand {CANCEL_ENTRIES, FLATTEN}. These are descriptions only; Phase 5 executes them.
- evaluate_trips; release_daily_latch.
- resume(state, actor, trip_id, reason, facts):
  - HUMAN only;
  - refused while the condition holds;
  - DRAWDOWN accepts a "rebase" with a typed reason.
- to_record and from_record.

Trips (each one: CANCEL_ENTRIES and block every risk-increasing intent, never a reduction):

| Trip | Condition | Extra effect |
|---|---|---|
| DRAWDOWN | 1 - E_mark / HWM_total >= max_drawdown | FLATTEN when drawdown_breach_action = FLATTEN |
| LOSS_VELOCITY | E_mark falls by loss_velocity_fraction within the window | |
| CONSECUTIVE_LOSSES | max_consecutive_losses closed trades with R_net < 0 | |
| DATA_OUTAGE | global NO_TRADE or UNKNOWN for data_outage_trip_s with positions open, or the episode count in 24 h | |
| AI_FAULT | technically invalid intents per hour (NO_STOP, STOP_WRONG_SIDE, STOP_BEYOND_LIQUIDATION, STOP_TOO_TIGHT, PRICE_OUT_OF_BAND, TAKE_PROFIT_WRONG_SIDE; limit rejections do not count), or malformed responses in a row | |
| EXCHANGE_FAULT | Phase 5 inputs | |
| ENGINE_FAULT | CALC_FAILURE or verifier failures per 600 s, or unreadable state | |
| USER_STOP | M§54 | |

Daily latch: (E_mark - day start - flows) / day start <= -daily_loss_fraction; it clears at the next 00:00 UTC.

Gates (auto-clearing, no state): data quality, AI unavailable, exchange degraded, network, reconciliation pending, clock unusable.

Tests:
- KS-01: every trip blocks ENTER, ADD, a widening stop and REPLACE_ENTRY, and never REDUCE, CLOSE, a tightening stop or CANCEL_ENTRY.
- KS-02: a fake-store round trip; unreadable state gives ENGINE_FAULT.
- KS-03: resume is refused while the condition holds; the audit record comes first.
- KS-04: the actor matrix.
- KS-05: gates clear by themselves, trips do not.
- KS-06: 23:59:59.999 is blocked and 00:00:00.000 is released on the ManualClock; a host-clock jump changes nothing.
- Loss-velocity edges; UNRESTORED on a durable book; tamper detection.

Mutations:
- M50 early release;
- M51 an AI or SYSTEM resume accepted;
- M52 a counter reset by a breakeven trade;
- M53 a trip blocks a reduction;
- persistence skipped;
- resume without the condition check;
- the day key taken from the host clock;
- a trip auto-clears.

------------------------------------------------------------------------
R9  decide(): sizing chain, caps, leverage, independent verifier (size L)
------------------------------------------------------------------------
Files:
- src/trader_domain/risk_evaluate.py: classify_effect, derive_inputs, decide, evaluate, reduce_only_valid, check_setting_change;
- src/trader_domain/risk_verify.py: verify_approval, a second implementation that imports only TYPES from the other risk modules (pinned by a static test);
- tests/unit/risk/test_engine_rules.py;
- property file 2 (test_engine_limit_properties.py);
- tests/unit/risk/test_families.py, sizing part.

Order for a risk-increasing intent. Every failure of steps 1-3 is collected, in catalogue order. The caps give one binding constraint; ties go by a fixed cap order.

1. Technical validity:
   - NO_STOP;
   - STOP_WRONG_SIDE (against mark and entry);
   - STOP_ALREADY_CROSSED;
   - TAKE_PROFIT_WRONG_SIDE;
   - PRICE_OUT_OF_BAND (a LIMIT outside PERCENT_PRICE from mark);
   - STALE_INTENT (older than exec.intent.ttl_s);
   - DUPLICATE_INTENT (returns the stored verdict);
   - POSITION_CONFLICT (one-way ENTER with a trade, working entry, reservation or position on the symbol; ADD or MOVE_PROTECTION without the trade);
   - INV_NO_MARTINGALE.
2. Book state: LIVE_NOT_AUTHORIZED, STATE_NOT_RESTORED, KILL_SWITCH_ACTIVE plus the trip's code, LIMIT_DAILY_LOSS, LIMIT_DRAWDOWN.
3. The gates of R10. Here they are one function, evaluate_gates; R9 tests feed open gates.
4. STATS_UNAVAILABLE for any book symbol or the candidate.
5. STOP_TOO_TIGHT.
6. f_req: NOTIONAL_FRACTION is converted with L_u. Then the Kelly cap, the multipliers and the RK-54 clip give f_eff.
7. q_risk = f_eff x E_base / L_u.
8. Caps, net of reservations:
   - position notional; underlying; family risk;
   - gross; net; open risk;
   - cluster (LIMIT_CORRELATION); sector; CVaR (bisection);
   - stress per position and in total;
   - margin budget and pool availability (INSUFFICIENT_MARGIN);
   - the LOT max qty, and the MARKET_LOT max qty for MARKET orders;
   - the bracket notional cap at the chosen leverage (-2027);
   - LIMIT_STAGE_ALLOCATION for CONTROLLED LIVE;
   - LIMIT_OPEN_POSITIONS.
9. Leverage and margin type:
   - choose_leverage;
   - ISOLATED when allowed, else CROSSED; the preference can only narrow;
   - LIMIT_LIQUIDATION_BUFFER or STOP_BEYOND_LIQUIDATION;
   - under CROSSED, the nearer of the isolated-equivalent and the full cross estimate, with the other positions at their marks.
10. Round down to min_qty + k x step. MIN_NOTIONAL applies on USD-M (mark for MARKET orders). Below the minimum: SIZE_BELOW_MINIMUM.
11. verify_approval. Any violation gives REJECTED CALC_FAILURE and an engine-fault count.
12. The verdict: APPROVED, or APPROVED_CLIPPED (SIZE_CLIPPED plus the binding code); valid_until = now + exec.risk.max_verdict_age_ms; the ApprovedOrderIntent.

Any exception on this path gives REJECTED CALC_FAILURE.

Risk-reducing branch:
- REDUCE, CLOSE, a tightening MOVE_PROTECTION and CANCEL_ENTRY read only the position and reduce_only_valid (quantity <= position, opposite side).
- REDUCE_ONLY_REQUIRED is the only possible rejection.
- Nothing else blocks them: no market data, limit, latch, trip, NTC, stage or audit failure (M§22, M§24, INV-04, INV-20).
- A widening MOVE_PROTECTION and every REPLACE_ENTRY are risk-increasing and run the full chain.

check_setting_change (for Phase 5):
- leverage within the caps and the bracket;
- the margin type allowed;
- a margin-type change only when flat (-4047, -4048);
- isolated leverage not lowered with a position open (-4161).

Tests:
- One example per step and per code (the CODE_EXAMPLES table).
- G15, recomputed from the final formula: E 10,000, f 0.5%, BTCUSDT long at 82,760.00, stop at 81,518.60, paper fee 0.05%.
- RP1, per D-20.
- P1: no approved intent violates any hard limit. The oracle checks:
  - every cap above;
  - leverage <= min(cap, bracket);
  - the loss at the stop, including fees, slippage and adverse funding, <= max_risk_per_trade x E;
  - step and tick alignment;
  - quantity <= the request;
  - the exchange minimums.
  A REJECTED verdict has a code and no quantity.
- P2: the stop is on the loss side of mark; the Fraction LP lies strictly beyond the stop; the distance meets the requirement; leverage is the smallest feasible.
- P4, metamorphic: one more realised loss never raises quantity, notional, planned risk fraction or worst-case loss for the same intent. Sequences of 1 to 8 losses are non-increasing. This includes the Kelly cold-start boundary and a same-symbol re-entry.
- @examples: exactly at each limit; one step above; tiny equity; BTCUSD_PERP and ETHUSD_PERP.
- INDEP-01: an injected 2x sizing defect gives CALC_FAILURE.
- NOMART-01.

Mutations:
- M01 each cap dropped from the min (one mutation per cap);
- M02 > against >= at each boundary;
- M03 verifier removed;
- M04 rounding up;
- M05 quantityPrecision instead of stepSize;
- M08 totalMarginBalance as equity;
- M14 highest leverage;
- M15 buffer comparison inverted;
- M16 last price instead of mark;
- M19 cross uses the whole wallet;
- M44 ADD on the loss side accepted;
- M96 approved intent without stop or reduce_only;
- the reduction branch reads market data;
- only the first code reported.

------------------------------------------------------------------------
R10  Gates, families, determinism, benchmark invariance (size M)
------------------------------------------------------------------------
Files:
- risk_evaluate.py: evaluate_gates;
- property file 3 (test_engine_gate_properties.py);
- test_families.py, gate part;
- tests/unit/risk/test_determinism.py;
- tests/integration/risk/test_replay_gate.py, which replays weekend.json.gz through tests/integration/marketdata/replay.py.

Gates (risk-increasing only):
- Account:
  - ACCOUNT_MODE_UNSUPPORTED;
  - apiTradingStatus lock gives NTC.EXCHANGE_DEGRADED;
  - not reconciled gives NTC.RECONCILIATION_PENDING;
  - age > recon.account_max_age_ms gives CALC_FAILURE.
- Operating facts, each to its NTC code: AI_UNAVAILABLE, NETWORK_DOWN, EXCHANGE_DEGRADED, EXCHANGE_INCONSISTENT, RECONCILIATION_FAILED, UNKNOWN_POSITION_STATE, CLOCK_SKEW, DB_CORRUPTION, AUDIT_UNWRITABLE, WITHDRAWAL_PERMISSION_DETECTED, MALFORMED_AI_RESPONSE.
- Instrument:
  - FAMILY_NOT_ALLOWED (an UNKNOWN family included);
  - SYMBOL_NOT_ACTIVE when the status is not TRADING;
  - position_control_side gives NTC.SYMBOL_REDUCE_ONLY;
  - DELIVERY_TOO_CLOSE within min_time_to_delivery_s;
  - SESSION_CLOSED per D-17 (an unknown session counts as closed);
  - CALC_FAILURE for a stale spec, a missing or inadmissible bracket, missing fees, or a missing mark, index or funding value.
- Data quality per D-16, for the candidate and every held symbol. The ntc_codes are passed through verbatim.

Determinism:
- D1: equal verdicts and byte-equal records.
- D2: permutations of positions, reservations and maps give the same record hash.
- D3: subprocess runs with PYTHONHASHSEED 0, 1 and 4242 (without -I) give the same hash.
- D4: a hostile global decimal context.
- D5: time only from the injected clock state; no uuid4, no random.
- D6: one pinned golden record (its full text and sha256).
- D7: replay from the stored DerivedInputs.

Properties:
- P3: verdicts are built through the real aggregate builders over every DataState and GlobalState, plus FORGED verdicts (gate_open True on STALE or UNKNOWN), excluded, provisional, old as_of, and book_judged False without a fresh sample. APPROVED implies the recomputed gate is open; failures carry the NTC codes verbatim.
- The inverse property: a valid REDUCE, CLOSE or tightening is APPROVED with every NTC active, every trip engaged, NaN marks and no statistics.
- P7: bench absent, 0, 3000 or 1e9, and daily PnL of +500, +3000 or +8000 at fixed equity, give identical verdicts and hashes. No input field may be named bench, target, goal or objective.
- P8: determinism and permutation.

Family examples:
- COIN-M margin comes from the coin pool, and USD exposure = contracts x size.
- A USDC perpetual uses the USDC pool.
- BTCUSDT_261225 inside 48 h of 2026-12-25 08:00 UTC is refused; outside it is allowed.
- TradFi on the captured Saturday schedule is refused.
- Hedge mode is refused.
- PRE_DELIVERING blocks entries and allows reductions.

CODE_EXAMPLES must equal the set of every emitted code.

Mutations:
- M30 gate_open trusted;
- M31 UNKNOWN passes;
- M32 verdict age ignored;
- M33 book_judged False accepted without a sample;
- M34 global verdict ignored;
- M35 an NTC code dropped;
- M36 session rule ignored;
- M37 a reduction blocked;
- M43 a benchmark input;
- M90 set iteration order;
- M91 host clock or uuid in the record;
- M92 a hash missing;
- M93 str(float) in money;
- only the candidate's verdict checked;
- the delivery cutoff computed on the host clock.

------------------------------------------------------------------------
R11  Application layer trader.risk (size M)
------------------------------------------------------------------------
Files:
- src/trader/risk/: __init__.py, engine.py (class RiskEngine), portfolio.py (class Portfolio), reservations.py, inputs.py, virtual_account.py, memory_store.py.
- scope.py: PHASE_4_GRANTS gets exactly two rows, each with the document "ARCHITECTURE AR-P-04", plus a pin test:
  - (src/trader/risk/engine.py, SCOPE-LATER, "class RiskEngine");
  - (src/trader/risk/portfolio.py, SCOPE-LATER, "class Portfolio").
- tests/unit/risk/test_engine_app.py.
- test_risk_keys.py K8: every Phase 4 key is read outside trader.config.

RiskEngine (RiskGate):
- async evaluate:
  - one asyncio.Lock per book for risk-increasing intents (RK-12);
  - gathers inputs for the candidate AND every book symbol;
  - calls the L0 evaluate;
  - writes the RiskCheckRecord BEFORE returning;
  - if the audit write fails, a risk-increasing verdict becomes REJECTED SYS.AUDIT_WRITE_FAILED and no reservation is made; a reducing verdict is still returned, and the failure is raised and counted (INV-20);
  - reserves on approval.
- async dry_run (calculate_risk, M§57): the same fields, with no reservation, no id consumed and no state change.
- async recheck (RK-13): re-evaluates when valid_until passed, or the limit hash, the kill state or the position changed.
- async feasibility (RK-64): a dry run at minimum size.

ReservationLedger:
- reserve, mark_dispatched, apply_fill;
- release on a terminal unfilled order;
- an UNKNOWN outcome keeps the whole reservation;
- an undispatched reservation expires at valid_until.

Portfolio builds the book and exposes metrics().

VirtualAccount: an EPHEMERAL AccountReader with paper.starting_equity_usd and an optional static book.

Memory sinks are labelled "Phase 4 memory sink; the durable store is Phase 5". They report UNRESTORED for durable accounts.

Tests:
- RK-T06: 20 concurrent intents never jointly breach.
- dry_run equals evaluate and leaves no trace.
- Duplicate id; stale intent; the recheck triggers.
- Audit order (spy) and both audit-failure rules.
- The reservation life cycle and expiry.
- UNRESTORED on a durable fake.
- The grant pin.

Mutations:
- M07 reservations not counted;
- the lock removed;
- the audit written after return;
- dry_run reserves;
- recheck ignores a limit change;
- UNRESTORED treated as fresh.

------------------------------------------------------------------------
R12  Runnable deliverable: ctl risk (size M)
------------------------------------------------------------------------
Files:
- src/trader/admin/ctl/risk.py, risk_wiring.py, risk_render.py, plus the command registration;
- tests/unit/ctl/test_risk_command.py;
- tests/integration/risk/data/: intent_btc_long.json, intent_tradfi_long.json, intent_coinm_long.json, book_four_longs.json, limits_user_example.json.

`python -m trader.admin.ctl risk limits [--limits FILE] [--json]` prints:
- the label, the status and the hash;
- every key, with fractions also shown as percent;
- the M§77 block: risk per trade, maximum exposure, leverage, daily loss limit, and withdrawal permission "from exchange status";
- the line "valid for SIMULATION and PAPER only".

`python -m trader.admin.ctl risk check --intent FILE [--limits FILE] [--book FILE] [--equity USD] [--mode PAPER|SIMULATION] [--wait-s N]`:
1. starts the Phase 3 hub on public data;
2. watches the intent and book symbols;
3. waits for verdicts and the candle bootstrap (if 1d history is short, it reads it once through MarketClient.fetch_klines);
4. fetches the filters (fetch_instrument_risk) and the schedule;
5. builds the virtual account;
6. calls dry_run;
7. prints the verdict, codes, binding constraint, quantity, notional, leverage, margin type, liquidation estimate and required distance, utilization, and the weight used.

--limits FILE:
- key -> decimal string, overlaid on the defaults;
- validated by the registry types and the consistency rules;
- status USER_SET;
- a refusal exits 2 and names the key.

Exit codes:
- 0: APPROVED or APPROVED_CLIPPED;
- 1: REJECTED by a limit or validity code;
- 3: REJECTED only because an input was unverifiable (NTC.*, STATS_UNAVAILABLE, CALC_FAILURE);
- 2: usage;
- 4: not run.

Output is ASCII. No vault, signed read or write verb anywhere.

Tests: offline with the Phase 3 fakes; golden renders; exit codes; bad limits files.

The user's check (public data, no key):
- `C:/Python314/python.exe -I scripts/linux_gate.py run -- python -m trader.admin.ctl risk check --intent tests/integration/risk/data/intent_btc_long.json`
- the same with `risk limits`.
- The engineer records the measured weight of one run. Expected below 40 of the 2,400-per-minute pool, which other processes on the IP share (LIVE).

------------------------------------------------------------------------
R13  CONDITIONAL (D-14): Phase 2 leverage cap from the limit set (size S)
------------------------------------------------------------------------
Runs only on the user's yes; otherwise it is handed to Phase 5.

Files:
- sys/preflight/checks.py check_leverage_cap;
- admin/ctl/exchange.py: the cap comes from the effective set when --max-leverage is absent; the flag still wins;
- their tests.

Behaviour:
- FAIL only for an OPEN position above min(global cap, family cap).
- Flat symbols' settings are shown as information.
- The app instruction is removed from the text.

Mutations: a flat symbol judged; the family cap ignored.

------------------------------------------------------------------------
R14  Phase exit (size S)
------------------------------------------------------------------------
Files:
- keys.py: PHASE_EXIT_NAMES {4: ("invariants_green", "property_cases", *COMMON_EXIT_NAMES)};
- linux_gate.py: ARM64_SPOT_TESTS += test_risk_math_golden.py, test_risk_math_properties.py, test_determinism.py (append only);
- docs/evidence/phase-4/report.md, about 2 pages:
  - what was built;
  - the limits table with the label;
  - how to run it;
  - what Phase 5 adds;
- the GLOSSARY one-liners still missing.

Runs:
- gate P4-R14;
- `arm64 --label P4-R14`;
- the AR-P-04 exit: `C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- --hypothesis-profile=thorough --hypothesis-show-statistics` on the three property files.
  - The statistics must show 10,000 examples per property.
  - The plugin option is applied in pytest_configure, after tests/conftest.py loaded dev. That is expected to work, but UNVERIFIED until this run. If it does not, the lead adds a profile pass-through to the port-owned linux_gate.py.
  - Expected duration: 5-12 minutes.

Exit keys:
- invariants_green = [INV-02 (P2), INV-05 (P4), INV-06 (P1), INV-17 (P7)];
- property_cases = 10000.

========================================================================
5. PROPOSED STARTING HARD LIMITS (paper only)
========================================================================

Every number in this section is a "proposed default, not financial advice, to be calibrated".
- Valid for BACKTEST, SIMULATION and PAPER only.
- Real money uses a set only after the user's M§77 LIVE TRADING CONFIRMATION binds its hash. He may confirm these numbers or change them first.
- E = equity for sizing; E_mark is used for loss and drawdown.

Per trade (risk.limits.*):

| Key | Value | Reason |
|---|---|---|
| max_risk_per_trade_fraction | 0.005 | Both analysts. 10 full losses cost about 5%, half the drawdown limit |
| initial_risk_fraction | 0.0025 | Bootstrap until 50 closed trades with a positive 90% lower-bound edge (M§44). The 10% drawdown is then 40R |
| probe_risk_fraction | 0.001 | NO_EDGE size in SIMULATION and PAPER only, so learning continues (M§52); LIVE uses 0 |
| kelly_fraction | 0.25 | Quarter Kelly on the lower bound; validation allows at most 0.5. LIVE simulation: naive full Kelly exceeded twice the true Kelly in 14-39% of samples (n = 30-400) |
| vol_multiplier_floor | 0.25 | Four times normal volatility cuts risk to a quarter; never lower |

Exposure:

| Key | Value | Reason |
|---|---|---|
| max_position_notional_fraction | 0.25 | |
| max_underlying_notional_fraction | 0.25 | One underlying across families is one position (M§43) |
| max_gross_exposure_fraction | 1.5 | Both analysts |
| max_net_exposure_fraction | 1.0 | Directional exposure never above equity |
| max_open_risk_fraction | 0.015 | Below the 2% daily limit; 6 bootstrap trades |
| max_cluster_risk_fraction | 0.010 | LIVE crypto correlations 0.66-0.91; four equal longs have N_eff 1.18 |
| max_sector_risk_fraction | 0.0075 | |
| allowed_families | all five | User decision 2026-10-10 |
| max_open_positions | 6 | |
| max_portfolio_cvar_fraction | 0.04 | alpha 0.975, 1 day, FHS over up to 499 days with the 1.4 x normal floor |
| max_stress_loss_fraction | 0.12 | If every stop failed on a 2025-10-10-type day the book loses at most 12%: beyond the drawdown trip, far from ruin |
| max_position_stress_fraction | 0.03 | One failed stop costs at most 6R at full size |
| max_margin_fraction | 0.60 | At least 40% of E stays free |

Family risk caps, risk.limits.family.<f>.max_risk_fraction:

| Family | Value | Reason |
|---|---|---|
| crypto_perpetual | 0.015 | Equals open risk |
| quarterly_delivery | 0.005 | BTC and ETH only; delivery mechanics |
| tradifi_perpetual | 0.0075 | 48 h weekend NO_TRADING; LIVE worst 1-day moves of 11.9-12.9% |
| coin_m_perpetual | 0.0075 | Inverse formula UNVERIFIED; the coin collateral is itself long |
| coin_m_delivery | 0.005 | |

Leverage and liquidation:
- max_leverage = 5.
- Family caps: crypto_perpetual 5, quarterly_delivery 5, tradifi_perpetual 3, coin_m_perpetual 3, coin_m_delivery 3.
- Why 5: a 5x linear long liquidates about 19.7% away (LIVE arithmetic at MMR 0.4%); M§45 asks for sustainable compounding, not maximum leverage; leverage is an engine output (D-04).

| Key | Value | Reason |
|---|---|---|
| min_liq_buffer_ratio | 3.0 | Liquidation at least 3 stop distances away, slippage included |
| min_liq_sigma_multiple | 4.0 | At least 4 daily sigmas (BTC about 7.2%) |
| min_liq_distance_fraction | 0.08 | |
| allowed_margin_types | [ISOLATED] | A liquidated isolated position loses only its margin (DOC Academy); CROSSED lets one wick drain the pool |

Loss limits and the kill switch:

| Key | Value | Reason |
|---|---|---|
| daily_loss_fraction | 0.02 | 4R at full size, 8R at bootstrap; a latch released at 00:00 UTC |
| max_drawdown_fraction | 0.10 | Measured from HWM_total |
| drawdown_breach_action | FLATTEN | Survival first; the user may choose BLOCK_ONLY |
| loss_velocity_fraction | 0.015 | Within 3600 s (loss_velocity_window_s); catches a cascade before the daily limit |
| max_consecutive_losses | 10 | P(a run of 10 or more in 100 trades) is 0.04-0.10 at 50-55% loss rate (LIVE simulation); 8 would trip falsely 31% of the time |
| data_outage_trip_s | 1800 | With positions open |
| data_outage_trip_episodes | 6 | Per 24 h |
| ai_invalid_trip_count | 5 | Per hour |
| ai_malformed_trip_count | 3 | In a row |
| engine_fault_trip_count | 20 | Per 600 s |

Families and time:

| Key | Value | Reason |
|---|---|---|
| min_time_to_delivery_s | 172800 | The last 10 minutes are reduce-only; settlement is the 07:30-08:00 UTC index average (DOC) |
| tradfi_closed_session_entries | false | |
| tradfi_pre_close_cutoff_s | 1800 | |
| controlled_live_capital_fraction | 0.10 | Used only after M§77: E_base = min(E, 10%) |

Other namespaces:
- paper.starting_equity_usd = 10000.
- paper.fee.taker_rate = 0.0005 and paper.fee.maker_rate = 0.0002. These are the FAQ example rates; the real tier comes from commissionRate in Phase 5; no BNB discount is assumed.
- data.max_age_ms.depth_snapshot = 5000 (not older than a verdict's life).
- data.max_age_ms.instrument_spec = 3600000.
- recon.account_max_age_ms = 10000.
- exec.risk.max_verdict_age_ms = 5000 and exec.intent.ttl_s = 60 (moved unchanged).

Method constants (risk.inv.*, class C, changed only by a software release):
- Statistics timeframe 1h.
- Volatility: half-life 24 bars; reference window 30 days; at least 720 1h bars; zero-range share at most 0.20; sigma floors 0.005 crypto and 0.003 TradFi.
- Correlation: 720 1h bars (minimum 500) and 180 1d bars (minimum 120); cluster rho 0.60.
- CVaR: alpha 0.975; 499 days at most, 250 at least; lambda_d 0.94; tail multiplier 1.4.
- Stress floors: crypto 0.30; TradFi equity (including HK, KR, CN) 0.12; commodity 0.10; FX 0.10 (UNVERIFIED, no measurement); PREMARKET 0.30.
- Costs: k_s 2.0; 3 funding intervals.
- Stop sanity: 0.5 ATR and 4 x round-trip cost.
- Kelly: n_min 50; confidence 0.90; step-up 0.25 per 604800 s; recent window 100 trades.
- Martingale window 86400 s.
- Verdict maximum age 3000 ms.
- Brakes: drawdown 0.03 start and 0.25 floor; day 0.5 at half the limit; streak 5 gives 0.5; resume 0.5 for 5 trades; session 0.5 within 3600 s.
- Trip windows: AI 3600 s; engine 600 s.

Synthetic paper brackets (a code constant, same label; BACKTEST, SIMULATION and PAPER only).

USD-M crypto (perpetual and quarterly), on a notional basis:

| Notional (USD) | MMR | cum | Max leverage |
|---|---|---|---|
| 0 to 50,000 | 0.010 | 0 | 20x |
| 50,000 to 250,000 | 0.020 | 500 | 10x |
| 250,000 to 1,000,000 | 0.050 | 8,000 | 5x |
| above 1,000,000 | not allowed | | |

- cum follows cum_n = cum_(n-1) + floor_n x (MMR_n - MMR_(n-1)) (DERIVED).
- Tier 1 is about 2.5 times Binance's BTC first-tier MMR of about 0.4% (fundingInfo hint, UNVERIFIED). A higher MMR moves the liquidation estimate toward the entry, which is the safe side.

TradFi:

| Notional (USD) | MMR | cum | Max leverage |
|---|---|---|---|
| 0 to 25,000 | 0.050 | 0 | 10x |
| 25,000 to 100,000 | 0.100 | 1,250 | 5x |
| above 100,000 | not allowed | | |

- Stock perpetuals have a 10x maximum (DOC Academy).

COIN-M:
- One tier: up to 50,000 USD of contract value, MMR 0.010, cum 0, max 20x.
- This is a paper approximation: the real COIN-M brackets are base-asset quantities, read signed in Phase 5.

========================================================================
6. HARDENING ROUND (after R14)
========================================================================

Rules for every adversary:
- Each is independent: it starts from this plan and the tree, never from the engineers' handoffs (H4 receives the mutation lists).
- It may add tests and fix defects at the root.
- It leaves gate P4-H<n> GREEN.
- It reports one line per finding: the attack, the failing test id before the fix, the fix.
- It adds no new property file.

H1  Limit bypass. Tries to obtain approvals that breach any limit, using:
- concurrency, and interleaved evaluate and recheck;
- ADD splitting;
- the same underlying across USD-M, USDC, quarterly and COIN-M;
- the NOTIONAL_FRACTION basis;
- leverage_request above the cap; a CROSSED preference;
- a widening stop disguised as MOVE_PROTECTION; a larger REPLACE_ENTRY; a CANCEL_ENTRY aimed at a protective order;
- dry_run reservation leaks; expired or never-counted reservations; replayed ids;
- a restart (UNRESTORED treated as fresh; a durable book after a midnight-spanning outage);
- an AI or SYSTEM resume; a host-clock jump across 00:00;
- LIVE with a default or loosened set;
- a partial, NaN, negative or contradictory limits file; a SYSTEM config row;
- hedge mode, multi-assets, an apiTradingStatus lock;
- omitted COIN-M collateral; an assumed USDC pool;
- benchmark paths.
Writes tests/unit/risk/test_hardening_bypass.py.

H2  Arithmetic. With Fraction oracles:
- extremes: equity 10 to 1e9; prices 1e-8 to 1e6; step 1e-8 to 1,000; contract sizes 10 and 100; leverage 1 to 125; multi-tier brackets;
- every rounding direction;
- inverse zero denominators and negative LPs;
- oscillating tier iteration;
- CVaR bisection edges (x_upper 0, budget 0, already over budget);
- the 1E-12 quantisation exactly at a limit;
- cross-architecture: the golden, math-property and determinism files under `linux_gate.py arm64`, with the pinned hashes compared.
Writes test_hardening_arithmetic.py.

H3  Data-quality gating. Every M§55 item must reach NO_TRADE:
- forged, aged, excluded and provisional verdicts;
- book_judged False with an old or missing sample;
- global DEGRADED, NO_TRADE and UNKNOWN;
- a held symbol in UNKNOWN;
- incomplete series, the forming bar, gaps, zero-range tapes;
- a stale account or spec; a missing bracket, fee or funding value;
- an unusable clock; an unknown TradFi session; the delivery date against a wrong host clock;
- NTC codes verbatim;
- the inverse: every reduction still approved under every failure.
Writes test_hardening_gates.py.

H4  Mutation testing.
- Re-applies every task's mutation list from scratch.
- Adds at least 20 mutations of its own on the risk-critical lines: comparisons, min/max, rounding modes, signs, clamps, each cap of the chain and the verifier.
- Every survivor gets a killing test.
- Reports the full kill table (about 100 lines).

V  Final verifier (read-only).
- Gate twice on the same tree.
- arm64.
- The thorough exit run.
- Scope scan:
  - no order, cancel, leverage or margin-type write code;
  - no new signed endpoint;
  - exactly two new restricted grants;
  - no SCOPE-TRADE row.
- git status and diff, read-only: no stray files, caches or secrets.
- The report matches the code.
- Then the lead asks the user to run `ctl risk limits` and `ctl risk check`, and to approve closing Phase 4.

========================================================================
7. HAND-OFF INTERFACES
========================================================================

To Phase 5 (execution and reconciliation):
- H5-01 Types: TradeIntent, RiskVerdict, ApprovedOrderIntent, RiskCode, the event payloads, AccountState, RiskInputs (all L0).
- H5-02 RiskGate:
  - evaluate, dry_run, feasibility;
  - recheck at dispatch whenever valid_until passed, or the limit hash, the kill state or the position changed.
- H5-03 ReservationLedger:
  - mark_dispatched, apply_fill, release;
  - UNKNOWN keeps the whole reservation;
  - rebuild from exchange state after a restart.
- H5-04 An AccountReader fed from reconciled state, carrying:
  - positions on both venues with liquidationPrice, marginType, leverage and isolatedWallet;
  - normal and algo orders;
  - per-asset balances;
  - multiAssetsMargin, dualSidePosition and apiTradingStatus;
  - as_of, reconciled, durable = true.
- H5-05 check_setting_change() before every POST leverage or marginType.
- H5-06 Guard executes KillCommand. Guard and Recon never call evaluate; they use reduce_only_valid. The contract "Guard never imports trader.risk" becomes enforced.
- H5-07 Protection and liquidation after a fill:
  - the stop is placed after the first fill and verified (INV-01);
  - positionRisk.liquidationPrice is compared with the estimate (tolerance 0.5% of price, proposed);
  - if the distance is short, Guard REDUCES and never adds margin;
  - isAutoAddMargin must be off.
- H5-08 The durable RiskStore and AuditSink:
  - the first migration, with the AR-S-19 tables risk_limit_set, risk_check, risk_event, risk_state and risk_reservation, plus scenario sets by hash;
  - day-start equity rebuilt from GET /fapi/v1/income after an outage across midnight.
- H5-09 Signed reads, in a separate class (the BinanceAdapter surface stays pinned):
  - GET /fapi/v1/leverageBracket (weight 1) and GET /dapi/v2/leverageBracket (weight 2), reloaded on every !contractInfo bks event and on a timer, with a cum-continuity WARN;
  - GET /dapi/v1/commissionRate.
- H5-10 Run-time limit changes:
  - config rows in core.db and the AdminApi path for the user (HUMAN only, audited before effect);
  - RESUME;
  - the M§77 LiveAuthorization.
- H5-11 The preflight leverage cap, if R13 was skipped.
- H5-12 Portfolio.metrics() for the dashboard (M§62) and Champion/Challenger (M§37).

To the AI phases 6-10:
- HA-01 Tools and limits:
  - read-only tools: calculate_risk (dry_run returning AiRiskView), get_portfolio_state, get_correlation_matrix (fractions only);
  - NO tool reads or writes risk.limits.*;
  - the AI may only RECOMMEND a limit change, as a record shown to the user.
- HA-02 The published TradeIntent schema (decimal strings) and the fixed AI wording of every code.
- HA-03 The early brain may dry-run its predictions through calculate_risk (no mode, no order).
- HA-04 The later downward-only factors: m_regime, m_conf, m_aal and Kelly form B.

========================================================================
8. RUNTIME COST
========================================================================

These are estimates from the tester's LIVE benchmark of about 2.5 ms per property example.
- Per gate leg: about +30-45 s.
  - The three property files take about 5.5 s at dev, and run three times because of the seeded reruns.
  - Plus 700-1,000 example tests, goldens, replays and the determinism subprocesses.
- Thorough exit: 5-12 minutes, once.
- arm64 spot check: +20-40 s.
- Mutations: about 100 container runs of about 1 minute each, spread over the tasks and H4.

========================================================================
9. DECIDED BY THE PLANNER (no user question needed)
========================================================================

- D-01 to D-26, including:
  - the leverage rule;
  - the daily-loss auto release;
  - APPROVED_CLIPPED;
  - AI reach NEVER, with the headroom fractions in AiRiskView;
  - persistence in Phase 5, with the fail-closed restore rule;
  - synthetic paper brackets;
  - UTC day;
  - HUMAN-only rows.

========================================================================
AMENDMENT 1 2026-10-15 (the user): THE BOT TRADES EVERY PAIR; PER-PAIR LIQUIDITY LIMITS
========================================================================
Source: docs/spec/readme-answers.md rows "The bot trades every pair", "A brain that is down must not cost the opportunity", "Live account like Binance, no simulated balance shown" and "Manual trading page and every Binance pair".
- The trading universe is EVERY tradable pair of the four families from exchangeInfo (823 on 2026-10-15). risk.limits.allowed_families defaults to all four families. No fixed symbol list exists anywhere in the engine.
- Because thin pairs and sudden pumps are now in scope, the Risk Engine gains per-pair LIQUIDITY hard limits. They are class H, AI reach NEVER, accepted from HUMAN only, part of the versioned, hashed limit set (R1), with these proposed defaults ("proposed default, not financial advice, to be calibrated"):
  - risk.limits.min_quote_volume_24h: 5,000,000 (quote currency of the pair; COIN-M converted to USD) below which no new entry is allowed;
  - risk.limits.max_notional_share_of_volume_24h: 0.001 (a position's notional may not exceed 0.1% of the pair's 24 h quote volume);
  - risk.limits.max_notional_share_of_depth: 0.10 (an entry's notional may not exceed 10% of the visible book depth on its side within 0.5% of the mid price);
  - risk.limits.max_spread_bps: 15 for crypto perpetuals, 25 quarterly, 30 TradFi, 20 COIN-M (no entry above it);
  - risk.limits.new_listing_cooldown_hours: 72 (from exchangeInfo onboardDate; no entry earlier).
- Inputs (R3): 24 h quote volume, best bid and ask, depth within 0.5% of mid and onboardDate come from the Phase 3 MarketView. A missing, stale or UNKNOWN input REJECTS the entry (an unknown never passes), with its own reason codes (for example RISK.LIQUIDITY_UNKNOWN, RISK.VOLUME_TOO_LOW, RISK.SPREAD_TOO_WIDE, RISK.DEPTH_TOO_THIN, RISK.LISTING_COOLDOWN).
- decide() (R9) applies the two liquidity caps in the clip chain like the other caps (the result can only get smaller); the gates (R10) apply the volume, spread and cooldown checks for entries only (reduce-only and protective exits are never blocked by them).
- Manual orders from the portal pass the SAME engine and limits as AI orders. Recommended default recorded for Phase 5: a symbol with a manual position or open order is locked for the AI.
- Tests: property tests that no approved entry violates any liquidity limit for random books and volumes; golden cases for each reason code; mutations on each comparison direction.

========================================================================
AMENDMENT 2 2026-10-15: ADDITIONS FROM THE TECHNIQUES TRIAGE (.cache/techniques/TRIAGE.md section 3, "Phase 4")
========================================================================
Recorded in docs/spec/readme-answers.md row "Techniques list triaged". Each item only tightens; none raises risk; user-owned limits are unchanged.
- m_event: a downward-only size multiplier (R6/R9 clip chain) from a static macro calendar (FOMC now; CPI and payrolls after a probe) plus the spread and depth inputs of AMENDMENT 1. It can only lower size; with no calendar row it is 1.
- Stress table (R5 crash constants): add the 2020-03-12 and 2021-05-19 crash days. Tightens only.
- A liquidity input from a price-impact coefficient (R3 input, R9 cap) that can only lower size; missing or stale means the AMENDMENT 1 liquidity rules decide (an unknown never passes for entries).
- A market-integrity gate (R10 "Gates" row) that blocks ENTRIES only, never REDUCE, CLOSE or protective moves. Its per-symbol verdict comes from a later Phase 3 extension; define the input port now; until that verdict exists the gate is inactive through a HUMAN-owned configuration row (default inactive), and the gate report says so.
- Perpetual-versus-quarterly legs count GROSS against the per-underlying cap; the D-05 48 h delivery cutoff stays.
- Unchanged by design: no hedge credit, no RMT cleaning and no Monte Carlo in the Risk Engine, EVT only as an offline report, no randomness and no numpy in the decision path.

========================================================================
AMENDMENT 3 2026-10-15 (the user): NOTHING OPENS OR ADDS TO A POSITION WITHOUT THE BRAINS
========================================================================
Source: docs/spec/readme-answers.md row "Nothing trades without the brains". His words: "nothing trades without the brains, not a pump and not anything else". Binds R2, R9, R10 and R11.
- R2 vocabulary: TradeIntent gains `authority_ref` (the id of the covering brain decision: a conditional plan `dec_...` or an arming `arm_...`), `authority_kind` (PLAN or ARMING), `authority_valid_until_utc_ns`, and `authority_scope` (symbols or clusters and allowed sides, as the brains wrote them). New reason code RISK.NO_BRAIN_AUTHORITY.
- R9/R10: for every intent of an AI book whose effect is ENTER_LONG, ENTER_SHORT, ADD, REPLACE_ENTRY or a widening MOVE_PROTECTION, decide() REJECTS with RISK.NO_BRAIN_AUTHORITY when authority_ref is missing or malformed, when the intent time is at or after authority_valid_until, or when the symbol or side is outside authority_scope. This holds for every source of entries: brain plans, fast rules (pump hunter, liquidation cascade), code rule plans, Strategy Lab and champion lineages; it holds in PAPER as in LIVE (so paper measures what live will do). The check sits in the entry gates, so it can only reject, never enlarge.
- NEVER blocked by it: REDUCE, CLOSE, a tightening MOVE_PROTECTION and CANCEL_ENTRY (their branch reads only the position and reduce_only_valid), the kill switch, FLATTEN on drawdown, exchange-side stops and take-profits, delivery and emergency closes: protection never waits for a brain.
- The MANUAL book (the user's own orders from the Trade page) is exempt: they are his decisions; they still pass every other gate and limit.
- R11 (application layer): the existence of the referenced decision in the brain journal is verified by core before the intent reaches decide(); decide() checks the fields it receives. Tests: a property that no AI-book entry without a valid authority is ever APPROVED; the inverse property that every risk-reducing intent stays APPROVED with no authority at all; goldens at the valid_until boundary; mutations "skip the authority gate" and "accept an expired authority" must be killed.

========================================================================
AMENDMENT 4 2026-10-15 (the user): ONE PRESS OF GO LIVE, THEN THE BOT RUNS EVERYTHING
========================================================================
Source: docs/spec/readme-answers.md row "One press of GO LIVE, then the bot runs everything". His words: "I do not even want to approve; I just press launch and the bot controls everything; why else did I set up the brains". Binds R8 (risk state and kill switch), R11 and the D-06 decision; the actor matrix KS-04 changes as below.
- AUTOMATIC RESUME (actor SYSTEM; the brains' discussion may DELAY a resume, never force one; every resume is audited, sends him a notice, and applies m_resume 0.5 to the next 5 closed trades):
  - transient trips DATA_OUTAGE, AI_FAULT (no brain available) and EXCHANGE_FAULT of the connectivity kind (API or stream degraded): clear by themselves once the condition has been false continuously for `risk.resume.transient_cool_s` (default 900 s) and the reconciliation is clean;
  - market-loss trips CONSECUTIVE_LOSSES and LOSS_VELOCITY: resume after `risk.resume.loss_cool_h` (default 24 h);
  - DRAWDOWN (after its FLATTEN): resume after `risk.resume.drawdown_cool_h` (default 48 h) with an automatic rebase of HWM_total to the equity at resume, and the real-money allocation restarts at the LOWEST ladder step (10%), climbing again only by the ladder criteria.
- A NEW HARD LIMIT protects the months he is away: `risk.limits.max_total_loss_fraction` (proposed default 0.30, not financial advice, to be calibrated; HUMAN-owned, AI reach NEVER): when the live equity falls 30% below the reference capital (the equity at GO LIVE plus his later deposits, minus his withdrawals), the bot FLATTENS and trades no more until HE resumes. Automatic rebases never reset this reference.
- STILL HUMAN ONLY, because they mean the machine or the account is not what it was and continuing could repeat the damage (he is alerted at once): STOP LIVE (his own command), ENGINE_FAULT (unreadable state or audit failure), an unresolved reconciliation mismatch or unknown order state, a liquidation of our position (P5 U7), withdrawals enabled on the key, a key or account change, and the max_total_loss_fraction stop.
- Tests: each automatic resume at its cool-off boundary on the ManualClock; a resume refused while the condition holds; the brains' delay holds a resume; the rebase never touches the total-loss reference; every HUMAN-only trip refuses a SYSTEM resume (mutation "allow SYSTEM to resume ENGINE_FAULT" must be killed).
- (2026-10-16) HAND-OFFS FROM THE PHASE 12-13 PLAN that bind chunk B (read .cache/p12-design/PLAN.md lines 570-585): H-1 the ReservationLedger arithmetic and VirtualAccount state transitions live in L0 as src/trader_domain/risk_reservations.py and the core classes become thin shells, so the lab runs the same reservation logic; H-5 `liquidity_input_admissible(book, source)` and `authority_admissible(book, kind)`: LIQUIDITY_PROXY and authority_kind LAB_ASSUMED_ARMED are admissible ONLY on the BACKTEST and SIMULATION books; on PAPER and LIVE they give RISK.LIQUIDITY_UNKNOWN and RISK.NO_BRAIN_AUTHORITY (mutations "proxy on PAPER" and "assumed authority on PAPER" must be killed).
- (2026-10-16) MULTI-VENUE (readme row "All three exchanges built now"): Bybit and OKX USDT linear perpetuals join Binance in this build. Chunk B must keep the venue dimension in every L0 type it adds (VenueId in intents, verdicts, book metrics and the risk state), sum exposure per coin and per correlation cluster over venues, and apply the daily-loss, drawdown and total-loss limits per venue AND in aggregate. The multi-venue design (.cache/mv-design/PLAN.md, being written) will name the exact additions; nothing Binance-specific may be added to L0 risk types.


========================================================================
P4 AMENDMENT 5 2026-10-16 (multi-venue: Binance + Bybit + OKX; source .cache/mv-design/PLAN.md section 4.11)
========================================================================
**P4 AMENDMENT 5 (binds R4-R14, H1-H4).** "ONE RISK ENGINE OVER THREE VENUES (readme :156-159; .cache/mv-design/PLAN.md 4.4, MV0, MV1, MV14)":
- MV0 and MV1 run between R3 and R4. From R4 on, nothing is keyed by a bare symbol.
- Every R4-R11 function that reads equity, positions, pools, reservations or the risk state takes a RiskScope (VENUE(v) or AGGREGATE) and its inputs explicitly. There is no module-level singleton state. The venue layer is the P4 design applied to one venue's account with E = E_v.
- R4:
  - liquidation_price, cost_to_open and funding_estimate take a MarginModel;
  - R4 implements the Binance rows as planned and the Bybit and OKX rows of 4.4, marked ESTIMATE;
  - CONTRACT_LINEAR notional = qty x contract_value x price;
  - the funding interval always comes from data, never a constant 8 h.
- R5: statistics per CoinKey from the reference instrument's bars. A venue-only coin uses its own venue's bars, and fewer than 720 complete 1 h bars gives STATS_UNAVAILABLE.
- R7: metrics are pure functions over a set of venues with a scope filter (per venue, and summed per CoinKey).
- R8:
  - the risk state per scope uses the NavLedger (units, NAV, HWM, day-start NAV, R) and flows never change NAV, drawdown or R − E;
  - Trip.scope;
  - the day key from one exchange-corrected clock (Binance, else Bybit, else OKX).
- R9:
  - sizing on E_v of the venue that pays;
  - venue minimums give SIZE_BELOW_MINIMUM (Binance min qty and notional; Bybit minOrderQty, qtyStep and minNotionalValue; OKX minSz x contract_value);
  - a margin pool per venue.
- R10:
  - gates RISK.VENUE_NOT_ACTIVE, RISK.VENUE_MISMATCH and RISK.INSTRUMENT_UNMAPPED;
  - authority is checked on reference_symbol;
  - the benchmark-invariance test is extended to venue_routing.
- R11: AccountReader and market sources come per venue through the VenueRegistry ports. RiskGate assembles RiskInputs from every connected venue, and stale venues follow rule MV-0.
- MV14 (between R11 and R12) adds the AGGREGATE layer.
- H1 adds split attacks across venues; H4 adds the MV mutation list.

========================================================================
AMENDMENT 6 2026-10-16 (the user): TWO-LAYER LIMITS; THE BOT MOVES ITS WORKING LIMITS UNDER HIS CEILINGS; WIDER ROOM FOR TRADES
========================================================================
Source: readme row "Self-adjusting limits under his ceilings, charter additions, sandboxed strategy code". His words: "OK, reasonable, but raise the numbers: a trade may dip a little and then rise, and the bot closes it" and "make the daily loss 10%". Binds R5-R7 (sizing, book metrics), chunk B (R8 risk state, R9 decide, R10 gates, R11 application layer, R12 ctl) and every later reader of the limit set.
- LAYER 1, CEILINGS (class H, HUMAN only, AI reach NEVER, as before): proposed defaults, not financial advice, to be calibrated, set by his decision: daily loss 10% (fixed: the daily latch at 10%, not adjustable by the bot); risk per trade ceiling 2%; drawdown-from-peak flatten ceiling 25% (automatic 48 h resume as in AMENDMENT 4); total-loss stop 40% of the reference capital (waits for him); maximum leverage ceiling 10 (TradFi and COIN-M 5); maximum open positions ceiling 10; fast-path daily loss cap ceiling 2%; the per-pair liquidity limits of AMENDMENT 1 unchanged.
- LAYER 2, WORKING LIMITS (new class W: written ONLY by the learning governance, never by a brain prompt or a setting tool, always <= the ceiling, every change audited with its evidence and undo): risk per trade starts at 0.5% and may move between 0.25% and the 2% ceiling; drawdown flatten starts at 15% and may move between 10% and the 25% ceiling; leverage cap starts at 5 and may move up to the ceiling; open positions start at 6 and may move up to 10; fast-path loss cap starts at 1% up to 2%. Rules: TIGHTEN at once on a loss or alarm, LOOSEN only one step at a time after n_eff >= 30 closed trades at the current step with a positive lower confidence bound of the net edge, at most one loosening step per 7 days, and every loosening first runs a shadow comparison; after any automatic resume (AMENDMENT 4) the working limits reset to their starting values. decide() uses min(working, ceiling) everywhere; a working value above its ceiling is refused at load (CLASS_VIOLATION) and in a property test.
- ROOM FOR TRADES (the dip-and-recover concern): the stop is ALWAYS exchange-side (never removed), but placed by volatility, not tight: at least max(1.5 x ATR14 of the plan's timeframe, beyond the recent swing, 4 x round-trip cost), and the size is computed from that distance so the risk per trade stays inside the working limit (a wider stop means a smaller position, not a bigger loss); the liquidation price must stay at least 3 x the stop distance beyond the stop; break-even only after +1R and trailing only after +1.5R; a brain review may close an open trade only when its plan is INVALIDATED (the thesis condition broke), never because of an ordinary dip inside the stop.
- Tests: no approved intent ever exceeds a ceiling whatever the working values; the working layer can only be written through the learning path (tripwire); loosening cadence and evidence floors on the ManualClock; stop distance and size goldens for the volatility rule.

========================================================================
AMENDMENT 7 2026-10-16 (the user): HIGHER CEILINGS, LEVERAGE CHOSEN BY THE BOT UP TO 50, EACH EXCHANGE STOPS ALONE
========================================================================
Source: readme row "Higher ceilings and full freedom inside them". Replaces the numbers of AMENDMENT 6 (its mechanism stays: ceilings are HUMAN-only; working limits are moved only by the learning governance, tighten at once, loosen one step after n_eff >= 30 closed trades at the step with a positive lower confidence bound of the net edge, at most one loosening step per 7 days, reset to start after any automatic resume).
- CEILINGS (his; proposed defaults, not financial advice): risk per trade at most 10%; daily loss at most 20%; drawdown-from-peak flatten at most 25% with the automatic resume after 24 h (was 48 h); total-loss stop 40% of the reference capital (waits for him, unchanged); leverage at most 50 on every family (the bot chooses it per trade by conditions); fast-path daily loss at most 10%; open positions at most 10 (unchanged); liquidity limits of AMENDMENT 1 unchanged.
- WORKING STARTS: risk per trade 0.5%, stepping 0.5 -> 0.75 -> 1 -> 1.5 -> 2 -> 3 -> 4 -> 5 -> 7 -> 10 (one step per rule above); daily loss 10%, may rise in 2-point steps to 20% only after proven net edge; drawdown flatten 15% up to 25%; fast-path loss 2% up to 10%; leverage: no working cap below 50, but the leverage of every trade is the LOWEST that fits its plan while the liquidation price stays at least 3 x the stop distance beyond the stop (isolated margin only), so a wide volatility stop keeps leverage low by itself and 30-50 is reachable only for very tight, very liquid setups.
- EXCHANGES STOP ALONE: daily-loss, drawdown, loss-streak and loss-velocity trips are evaluated PER EXCHANGE and stop only that exchange; the other exchanges keep trading. Only the total-loss stop (40% of the summed reference capital) and the human-only stops of AMENDMENT 4 stop all exchanges. The multi-venue plan's cross-exchange tighteners (Q9: two flattens within 7 days flatten all; a loss stop on one exchange halves size on the others) are REMOVED by this decision.
- Tests: ceilings never exceeded; per-exchange trips leave the other exchanges' entries approved; the leverage chooser never breaks the 3 x liquidation buffer; the working steps on the ManualClock.

========================================================================
AMENDMENT 8 2026-10-16 (the user): THE SAFE BOX. HIS CEILINGS ARE ALSO ENFORCED BY AN INDEPENDENT CEILING GUARD AT THE SIGNING GATE
========================================================================
Source: docs/spec/readme-answers.md rows "Full freedom for the bot and the brains" (:171), "What 'isolated' means for the bot's own code" (:172), "SAFE BOX: the bot deploys its own changes to the Risk Engine and order execution automatically" (:173) and "Kraken added as a fourth exchange" (:174). Design: .cache/si-design/PLAN.md sections 4.5-4.7 and 6 (hardened 2026-10-16, section 11 there).

Scope:
- This text REPLACES the placeholder "AMENDMENT 8 2026-10-16 (the user): THE SAFE BOX, PLACEHOLDER".
- It binds R8-R14, H1-H4 and V. R0-R7 are unchanged.
- R8 starts only after task SI0 of that plan has landed: trader_domain/guard_wire.py and risk_ceilings.py.
- New codes are appended to risk_codes.py under its append-only rule, each with its GLOSSARY 2.12 line.

**WHY.**
- The self-improvement pipeline may change and deploy trader.risk and trader_domain risk_* by itself; they become CORE-class code.
- decide() stays the complete and authoritative engine for everything adjustable, but it is no longer the LAST line for his ceilings.
- The CEILING GUARD runs inside the safe-box process sbox (uid 1010, container trader-sbox, package src/trader_safebox, changed only with his approval). It re-checks every signed exchange request from its OWN exchange reads and from the request it signs, never from a Risk Engine number.
- The engine is the precise inner optimiser; the guard is the coarse outer fence. The engine must always stay inside the fence. A categorical guard refusal therefore means a bug: it trips GUARD_DISAGREE (below) and marks the running release suspect, which triggers automatic rollback. A refusal that is only a timing race (the request passes against the facts it cites) is classified RACE and never counts.

**1. ROLES.**
- The guard never sizes, never enlarges or edits an order, and never refuses a risk-reducing request except for the endpoint allow-list, core's share of the reduce-only rate budget and of the Binance IP weight (CORE_REDUCE; retryable), a cancel of an id already terminal (CANCEL_TERMINAL) and the protection floor.
- It answers PASS or REFUSED(GUARD.*), and each refusal kind is CATEGORICAL or RACE.

**2. THE INTERFACE P4 CONSUMES** (read-only; P4 never calls the gate and never signs).
- **L0 types** in trader_domain/risk_ceilings.py, mirrored from the safe-box wire with a parity test:
  - CeilingKey: a closed StrEnum of RISK_PER_TRADE, DAILY_LOSS, DRAWDOWN_FLATTEN, DRAWDOWN_REST_S, TOTAL_LOSS, LEVERAGE, LIQ_BUFFER_MULT, FAST_DAILY_LOSS, OPEN_POSITIONS and MARGIN_MODE.
  - CeilingView: {values; his other class-H numbers held by the safe box (the AMENDMENT 1 liquidity limits, exec.entry.max_slippage_bps.<family>, allowed families); his policy flag guard.gap_budget (G9g, default true); guard constants f_v per venue (0.0006; KRAKEN 0.0010 from kraken.json F_V), a, m_min and band_tol_bps; version; sha256; as_of_ns}.
  - GuardFacts, per venue: entry_blocked, block_reasons, unrestored, stale, equity_guard_usd (Kraken: min(collateralValue, marginEquity)), day_start_equity_usd, hwm_nav and nav_units (the guard's own E_v-basis ledger, GR-1 HWM_v; never E_mark), open_at_risk_usd (A_v, with K_p for a coin pool under Q24 = USD), pending_entries, headroom_daily_usd, headroom_drawdown_usd, daily_latch, drawdown_rest_until_ns, fast_latch, headroom_fast_usd, withdrawal_permission {NOT_CONNECTED, OFF, ON, UNKNOWN}, permission_read_at_ns, venue_switch {state STARTED or STOPPED, reason}, steps {risk_per_trade, daily_loss, drawdown, last_up_ns}, steps_pending {daily, drawdown} (the reset floor), b3_steps (the steps B3 judges with), positions [{symbol, s_star, whole_cover, x_pos_usd, f_next_usd}] (f_next with φ_s, the larger adverse rate), funding_reserve_usd, leverage_in_force {symbol -> L_g}, canary {active, evidence_venue, risk_cap_fraction, max_positions_per_venue}, state_age_ms.
  - GuardFacts, global: live_on, halt, total_latch, headroom_total_usd, fast_latch_total, headroom_fast_total_usd, sbox_unstable, open_count (distinct venue-symbol pairs), open_count_max, steps {fast}, human_resumes [{resume_id, kind, scope, at_ns}], registered_authorities {ref -> (kind, symbols or families, excluded_symbols, exclude_venues, sides, size_factor, valid_until_utc_ns)}, gap_exposure_usd, headroom_gap_usd and gap_budget_on (unconditional; G9g, Q23 default ON), release_suspect, ceiling_set_sha256, consent_id, facts_seq, as_of_ns.
- **Protocols** in risk_ports.py: CeilingSource.ceilings() -> CeilingView, and GuardFactsSource.facts() -> GuardFacts. Each raises GuardUnavailable.
- **Production adapter:** trader.adapters.base.sbox_client, over sbox.sock (verbs ceilings.get, guard.facts and guard.leverage_bound). Tests use the frozen FakeGuard of tests/invariants.
- **PaperGuardFacts:** a pure function paper_guard_facts(virtual_account, ceilings, steps, canary) in trader_domain/risk_ceilings.py applies the GR-1 formulas (E_v, E_v^day, HWM on the E_v basis (never E_mark), A_v, D_v, H_v, T, F_used, the open count with pending entries, and gap_exposure_usd and headroom_gap_usd from the virtual account: posted isolated margin + 2 f_v × notional for each open leg and pending entry) to a PAPER, SIMULATION, BACKTEST or shadow-twin account (R10, R11). Otherwise PAPER and the twins would approve about 8 positions where live admits about 4 (QR2-14).
- Nothing in trader* imports trader_safebox (contract AR-SB-02).
- **The values** are his decisions (proposed defaults, not financial advice):
  - risk per trade 0.10 of the paying venue's equity;
  - daily loss 0.20 per venue;
  - drawdown flatten 0.25 per venue with a 86,400 s rest;
  - total loss 0.40 of the summed reference capital, which waits for him;
  - leverage at most 50;
  - liquidation at least 3 x the stop distance BEYOND the stop (AMENDMENT 7). The liquidation distance from the entry is therefore at least 4 stop distances;
  - fast-path daily loss 0.10 of each venue's day-start equity and of the summed day-start equity (readme :158 Q8);
  - at most 10 open positions (distinct venue-symbol pairs) over all venues;
  - ISOLATED margin only;
  - the guard constants f_v(v) per venue as CeilingView carries them (0.0006; KRAKEN 0.0010) and a 0.002, and m_eff = max(m_min 0.005, the tier maintenance rate + c_v), c_v = the taker-fee ceiling on OKX and on KRAKEN, 0 elsewhere, from the guard's tier read;
  - the gap budget G9g ON (his switch on the safe-box page; Q23 default).
- **The climb steps** (readme :168) are also enforced by the guard. Ladders: risk per trade 0.5 -> 10% in ten steps; daily loss 10 -> 20%; drawdown 15 -> 25%; fast path 2 -> 10%. The first three are kept per venue; the fast ladder is global. At most one step up per (venue, ladder) per 7 days; down at once; back to the start after any automatic stop, for the venues that stop covers.

**3. GR-1 AS P4 MIRRORS IT** (the full rule text is .cache/si-design/PLAN.md 4.5; the guard implements it separately, and SI6 compares the two).
- Inputs: LIMIT price P, declared stop S strictly on the loss side, quantity q in base units after the contract multiplier, or n contracts of size CS for inverse contracts. Then:
  - linear: u = |P − S| + f_v (P + S) + a S, and W = q u;
  - inverse: W = n CS (|P − S| / min(P, S) + 2 f_v + a), in USD (CS is USD per contract; no further conversion);
  - an ADD sums its legs under the position's one declared stop.
- **G4:** a risk-increasing order is a LIMIT with a price, never MARKET and never a conditional entry; ISOLATED; S on the loss side of P and of the mark; any attached stop at or tighter than S.
- **G6:** W ≤ r_eff × E_v, with r_eff = min(the ceiling, the venue's guard step, the canary cap).
- **G6F:** W + F_next ≤ r_eff × E_v, where F_next is the order's next single funding payment at φ_s of the guard's 4.5: the larger adverse of the predicted and last settled rates, each multiplied by side before the max (race). P4's own L_u funding term (n_fund = 3 intervals at its own rate) must be at least F_next; fence_funding uses the same φ_s.
- **G7:** L ≤ 50 and L ≤ floor((1 − (B + 1) d) / ((B + 1) d + m_eff)), refused when (B + 1) d ≥ 1, with d = |P − S| / P, B = 3 and m_eff from guard.leverage_bound (the guard's tier read and its bracket sha256; c_v on OKX and KRAKEN). The one bound covers linear and inverse, long and short; P4 never uses a per-side linear line, and fences with the L_max that guard.leverage_bound returns.
- **G9g** (Q23, ON by default; skipped only when GuardFacts.gap_budget_on is false): N/L_x + 2 f_v N + Σ(margin + 2 f_v N of P4's own undispatched reservations) ≤ GuardFacts.headroom_gap_usd × (1 − fence_margin). N is the USD notional (inverse: n CS); L_x is the target leverage for a new position, and leverage_in_force[symbol] for an ADD (an open position's leverage is never changed, G15). Margin depends on L, so G9g is applied in R9 step 9 (QR2-14).
- **G12** is not mirrored in decide(). Core prices every capped IOC or FOK at its reference ± entry_cap_bps; that lies inside the guard's one-sided band whenever the guard's reference trails core's by at most band_tol_bps. Resting LIMIT entries are bounded only by PRICE_OUT_OF_BAND (PERCENT_PRICE).
- **Account-level caps,** taken from GuardFacts and never recomputed by P4: G8 (open count), G9 (daily, drawdown and total headroom, with A_v as the worst E_v fall), G9g (the gap headroom), G10 (the fast budget, per venue and total), G16 (canary) and G17 (steps, with the reset floor).
- **The fence margin:** P4 applies risk.guard.fence_margin (default 0.02) to every guard figure it uses. P4 also subtracts its own reservations that are not yet dispatched.
- **Which refusals count.** The guard classifies a refusal of G5, G6, G7, G14's entry block or G15's flat state as CATEGORICAL only if (G6F is race only) the request also fails against the GuardFacts snapshot it cites (guard_facts_sha256 and facts_seq), at that snapshot's as_of_ns, with the guard's own mark at the cited mark_event_ms and the cited bracket table. Otherwise it is <CODE>_RACE. A cited hash the guard never published is ENVELOPE_MISMATCH (categorical); a cited snapshot older than risk.guard.facts_max_age_ms is ENVELOPE_STALE (race).
- **Arithmetic:** Decimal throughout. Losses are rounded up; equity and headroom are rounded down.

**4. WHAT MOVES OUT OF decide()** (the authority over values and the human paths; decide() keeps every check it has).
- **(M1) The VALUES of the CeilingKey items and of his other class-H numbers.**
  - The R1 keys keep their names and classes: risk.limits.max_risk_per_trade_fraction, daily_loss_fraction, max_drawdown_fraction, max_total_loss_fraction, max_leverage, max_open_positions, min_liq_buffer_ratio (now read as "beyond the stop"), allowed_margin_types, risk.limits.fast.daily_loss_fraction, risk.resume.drawdown_cool_h (24 h), the AMENDMENT 1 liquidity keys and P5's exec.entry.max_slippage_bps.*.
  - On LIVE, R11 loads them from CeilingSource and checks the sha256.
  - Core configuration keeps them only as an OFFLINE COPY. That copy is used by BACKTEST, SIMULATION, ctl dry runs and fixtures, and by PAPER when the mirror is unavailable.
  - A HUMAN row for these keys written through core.sock is refused with the message "edit on the safe-box page". He edits them only on the safe-box page: one confirmation, applied at once, with a receipt (readme :170).
- **(M2) The existence check of AMENDMENT 3** ("verified by core before the intent reaches decide()") becomes "registered and attested in the safe box". decide() receives GuardFacts.registered_authorities and keeps every field check it has.
- **(M3) withdrawal_permission_detected** gets the guard's own permission reads as a second source. Either source blocks: ON on any connected venue blocks every venue unless a human_resumes WITHDRAW_PERMISSION_OTHERS record covers the intent's venue (and that venue is not the one that read ON); UNKNOWN blocks only the intent's venue.
- **(M4) Clearing the HUMAN-only stops of AMENDMENT 4** (STOP LIVE, ENGINE_FAULT, an unresolved reconciliation, a liquidation of our position, withdrawals enabled, a key or account change, and the total-loss stop at 0.40 by AMENDMENT 7) happens only through his act on the safe-box page. R8 clears such a trip only when GuardFacts.human_resumes holds a matching record (actor HUMAN_SAFEBOX). The automatic resumes of AMENDMENTS 4 and 7 stay exactly as they are.
- **(M5) The LIVE consent** (lva_, P5 AMENDMENT 3) is backed by sbox's consent record. GuardFacts.live_on false blocks LIVE entries. LiveGate condition (3) and D-15(b) compare CeilingView.sha256 with GuardFacts.ceiling_set_sha256 and with the consent record's current ceiling_set_sha256, which his Save on the safe-box page rebinds in the same transaction (P5 AMENDMENT 5 section 4). Core working limits and guard steps never take part in the LIVE_CONFIRMED comparison.

**5. WHAT STAYS IN decide()** (automatically changeable):
- sizing: f_req, the evidence ladder, the Kelly cap, the multipliers (m_event, m_learn, m_resume) and the clip chain;
- every cap of R9 step 8: notional, underlying, family, gross and net, open risk, cluster, sector, CVaR, stress, margin, stage;
- the working limits of AMENDMENTS 6-7, under min(working, guard step, ceiling), kept per venue (the fast path global) and reset by the scope of the stop, so P4's own reset never brings a global reset back through min();
- the liquidity limits evaluation, including the depth share (the guard keeps no books);
- choose_leverage with the exact bracket liquidation (D-04), also bounded by guard.leverage_bound;
- the R10 gates;
- the R8 trips and automatic resumes at the WORKING values, per venue (AMENDMENT 7);
- the AMENDMENT 3 authority field checks (first line; the guard is the second, P5 AMENDMENT 2 the third);
- verify_approval, reservations and records.
- decide() must be at least as strict as the guard (G12 excepted, as stated in section 3). A risk-reducing intent needs nothing from the guard: no facts, no ceilings, no authority.

**6. TASKS TOUCHED.**
- **R8.**
  - The trip gains a source {ENGINE, GUARD}.
  - New trip GUARD_DISAGREE(v): a CATEGORICAL guard refusal (GUARD codes of kinds ALLOWLIST, ENVELOPE_MISMATCH, FORM, ISOLATED_ONLY, STOP_SIDE, NO_BRAIN_AUTHORITY, AUTHORITY_UNATTESTED, AUTHORITY_VETOED, RISK_PER_TRADE, LEVERAGE, LIQUIDATION_BUFFER, PROTECTION_FLOOR, SETTING, CANCEL_UNKNOWN), classified by the cited-snapshot rule of section 3, of an intent decide() APPROVED pauses entries on v.
    - It clears automatically after 900 s clean.
    - Three such trips within 24 h raise ENGINE_FAULT (HUMAN-only).
    - Race kinds never count: VIEW_STALE, UNRESTORED, RATE, WEIGHT, CANCEL_TERMINAL, FEE_ABOVE_CEILING, HEADROOM_* (HEADROOM_GAP included), FAST_BUDGET, FUNDING_RESERVE, LATCHED, OPEN_POSITIONS, PRICE_BAND, LIQUIDITY, CANARY, CLIMB_STEP, LIVE_OFF, HALT, VENUE_STOPPED, PERMISSION, STOP_SIDE_MARK, AUTHORITY_EXPIRED, SETTING_NOT_FLAT, LEVERAGE_UNKNOWN, LEVERAGE_CHANGED, BRACKET_CHANGED, ENVELOPE_STALE, NOT_READY and every <CODE>_RACE.
  - Guard latches (daily, drawdown, fast per venue; total, fast-total and SBOX_UNSTABLE across venues) are mirrored from GuardFacts as GUARD-source trips that core cannot clear. Automatic ones clear when the facts clear; total clears only with a human_resumes record.
  - resume() refuses a HUMAN resume of any AMENDMENT 4 HUMAN-only trip unless GuardFacts.human_resumes holds the matching record. The actor matrix KS-04 adds HUMAN_SAFEBOX.
  - A core automatic stop calls step.reset for its Trip.scope: VENUE(v) resets v's ladders; AGGREGATE or GLOBAL resets all ladders (readme :168 back to the start; AMENDMENT 7 each exchange stops alone). The guard applies its RESET FLOOR (si-design 4.5 G17): risk per trade and the fast ladder go to the start at once; a daily or drawdown ladder whose venue has already lost more than the start goes to the lowest step that keeps one step width of headroom and falls back to the start as the venue recovers (GuardFacts.steps_pending). P4's working daily and drawdown values follow the same floor on every automatic resume (AMENDMENTS 6 and 7), so min(working, guard step, ceiling) never flattens because of a reset (QR2-05). step.lower is a one-step tightening only.
  - Tests:
    - KS-10: a GUARD trip cannot be resumed through core.sock;
    - KS-11: inconsistency counting, categorical versus race, with goldens: a 2.1% E_v fall between snapshot and gate gives RISK_PER_TRADE_RACE; a ladder reset from 0.10 to 0.005 after the cited snapshot gives RISK_PER_TRADE_RACE; a mark crossing S after mark_event_ms gives STOP_SIDE_RACE; an authority expiring between as_of_ns and the gate gives AUTHORITY_EXPIRED; a fabricated hash gives ENVELOPE_MISMATCH (categorical); a predicted-rate rise between snapshot and gate gives FUNDING_RESERVE (race, QR2-17); a G9g refusal of an APPROVED intent gives HEADROOM_GAP (race) and counts toward the HEADROOM_* detector;
    - KS-13 (QR2-05): a VENUE feed-outage stop with the venue at a 20% drawdown on the 25% step resumes with the working drawdown at 22.5%, no DRAWDOWN trip and no flatten;
    - KS-12: a HUMAN-only resume without a safe-box record is refused;
    - a Kraken VENUE stop leaves Binance's steps unchanged.
  - Mutations:
    - M54: core clears a GUARD trip;
    - M55: a race code counted as a disagreement;
    - M55b: a snapshot-passing G6 refusal counted as GUARD_DISAGREE;
    - M56: a HUMAN resume of TOTAL_LOSS accepted with no safe-box record;
    - M57: a VENUE-scope stop resets another venue's ladder;
    - M57b: the working daily or drawdown value reset to the start whatever the venue's loss.
- **R9.**
  - Inputs: CeilingView (instead of reading the keys directly), GuardFacts, guard.leverage_bound, and entry_cap_bps (P5 exec.entry.max_slippage_bps.<family>, read by R11).
  - worst_entry_price = the intent's LIMIT price. MARKET intents are converted to a LIMIT at the reference price moved by entry_cap_bps against the trade, because the gate refuses MARKET entries. This price lies inside the guard's band whenever the guard's reference trails core's by at most band_tol_bps. Resting LIMIT entries are not subject to entry_cap_bps; they are bounded by PRICE_OUT_OF_BAND (PERCENT_PRICE).
  - Step 8 gains the fence caps. Each can only shrink the quantity. The binding codes:
    - G6 and G6F give RISK.LIMIT_RISK_PER_TRADE;
    - G8 gives RISK.LIMIT_OPEN_POSITIONS;
    - G9 and G10 give RISK.CEILING_HEADROOM (new);
    - the canary cap and G17 give RISK.LIMIT_RISK_PER_TRADE;
    - G9g is applied in step 9, because it depends on L; its clip gives RISK.CEILING_HEADROOM.
  - Step 9:
    - choose_leverage also requires L ≤ floor((1 − (B + 1) d) / ((B + 1) d + m_eff)) with m_eff from guard.leverage_bound (and L ≤ its L_max) [RISK.LIMIT_LIQUIDATION_BUFFER];
    - G9g (QR2-14; skipped when gap_budget_on is false): L* = the smallest integer that satisfies the margin fit, the stress share AND the G9g inequality of section 3. If L* > min(L_hi, the G7 bound), N is clipped until all three hold [RISK.CEILING_HEADROOM];
    - CROSSED is never chosen on any book; without ISOLATED the result is REJECTED [RISK.ACCOUNT_MODE_UNSUPPORTED];
    - min_liq_buffer_ratio is measured BEYOND the stop.
  - The ApprovedOrderIntent carries and hashes: origin, reference_symbol, authority_ref, authority_kind (null for MANUAL and SYSTEM), the declared stop, worst_entry_price, target_leverage, margin_type, ceiling_set_sha256, guard_facts_sha256, facts_seq, mark_event_ms and bracket_sha256. P5 builds the gate envelope from these fields.
  - verify_approval re-checks G4, G6, G6F, G7, G9g and the GuardFacts caps with its own second implementation.
  - The pure fence functions fence_form, fence_risk, fence_funding and fence_leverage are written in trader_domain/risk_ceilings.py from section 3 of this text, without importing the safe box.
  - Oracle P1 adds "APPROVED implies inside the fence".
  - INDEP-02: a decide() that omits a ceiling is caught by the frozen FakeGuard.
  - Mutations:
    - M97: the fence skipped;
    - M98: ceiling_set_sha256 missing;
    - M99: B instead of B + 1;
    - M100: the fence margin ignored;
    - M101: CROSSED chosen;
    - M102: m = 0;
    - M103: the (1 − (B + 1) d) numerator dropped;
    - M104: F_next omitted from the fence;
    - M105: the G9g term skipped in choose_leverage;
    - M106: paper_guard_facts without the gap headroom;
    - M107: fence_funding with the side applied after max(predicted, last).
- **R10.**
  - New entry-only gates. They read sbox's GuardFacts on the LIVE book only:
    - NTC.GUARD_UNAVAILABLE: GuardFacts missing or older than risk.guard.facts_max_age_ms (3,000);
    - NTC.GUARD_BLOCKED: facts show live_on false, halt, a latch, entry_blocked for the venue, withdrawal_permission ON on any connected venue (unless a WITHDRAW_PERMISSION_OTHERS record covers the intent's venue and that venue is not the one that read ON), or withdrawal_permission UNKNOWN on the intent's venue. Unknown never passes for its venue. During CANARY with canary.other_venues PAUSE, a non-evidence venue also blocks.
  - Book scope (guard_facts_admissible(book, source), in the style of H-5): LIVE uses only GuardFactsSource = sbox_client. PAPER uses PaperGuardFacts over the PAPER VirtualAccount, with the ceilings and steps from the mirror (the offline copy when the mirror is unavailable). On PAPER live_on, venue_switch, entry_blocked, the live latches, the live headroom and the live open count are never read; withdrawal_permission UNKNOWN does not block; P4's own NTC.WITHDRAWAL_PERMISSION_DETECTED still blocks. The canary block {active, evidence_venue, risk_cap_fraction, max_positions_per_venue} is copied from the last sbox GuardFacts, so that SI28's canary scopes paper entries the way G16 scopes live ones; with no sbox facts the canary is inactive and the record says "guard facts: PAPER (sbox unavailable)". BACKTEST, SIMULATION and the SI shadow twins use paper_guard_facts over their own account; the twins take the canary from the CIJ. NTC.GUARD_UNAVAILABLE never applies to PAPER, SIMULATION or BACKTEST.
  - An AI-book intent whose authority_ref is absent from registered_authorities, or whose scope, side, size factor or valid_until differs from the registered one, gets RISK.NO_BRAIN_AUTHORITY. An AI-book intent is also rejected when the intent time is at or after authority_valid_until minus risk.guard.authority_margin_ms.
  - The withdrawal gate reads the guard fact OR the P5 fact.
  - The inverse property is extended: reductions stay APPROVED with the guard unavailable.
  - Tests: PAPER and SIMULATION entries are APPROVED with live_on false, every venue STOPPED, a live latch and withdrawal_permission UNKNOWN; PAPER G9 is computed from the virtual account, not the live account.
  - Mutations: live_on read on PAPER; PAPER headroom taken from live GuardFacts; the canary ignored on PAPER.
  - CODE_EXAMPLES gains the new codes.
- **R11.**
  - RiskEngine takes CeilingSource and a GuardFactsSource chosen by book (sbox_client for LIVE; paper_guard_facts otherwise).
  - The limit set (R1) = the guard's ceilings and his class-H numbers + core working limits + the guard steps.
  - A ceilings-hash or steps change triggers recheck (H5-02).
  - RiskCheckRecord gains ceiling_set_sha256, guard_facts_sha256 and facts_seq.
  - Tests use FakeGuard. dry_run uses a pinned fixture.
- **R12.**
  - `ctl risk limits` prints the ceilings and steps from the mirror with their sha256 and the line "enforced by the safe box".
  - `ctl risk check` uses a pinned open GuardFacts fixture labelled "guard facts: OFFLINE (dry run)".
  - --limits may only tighten on top of the mirror.
  - No ctl command writes a ceiling.
- **R13.** The leverage ceiling value comes from the mirror.
- **R14.**
  - invariants_green gains GUARD-FENCE: property P9 in property file 2 (test_engine_limit_properties.py, so the phase keeps exactly three property files). P9: for generated books, ceilings, GuardFacts (live or PaperGuardFacts) and intents, every APPROVED verdict satisfies G4, G6, G6F, G7 and G9g and fits the GuardFacts caps. The oracle is in Fraction, written from section 3 of this text, and never calls engine helpers.
  - ARM64_SPOT_TESTS adds tests/safebox/frozen/test_guard_properties.py.
  - The report gains the section "ceiling guard split".
- **H1** adds these attacks: approvals outside the fence; a MARKET intent without worst_entry_price; a canary escape; a registered-authority mismatch; stale GuardFacts treated as open; a fake core sending an over-ceiling order straight to the gate; a loosening through core.sock or the portal; stale ceilings after his edit; a cited snapshot forged or replayed.
- **H2** adds the fence arithmetic: inverse W in USD, the unified leverage bound, rounding, m_eff from the tier read, φ_s per side, the G9g arithmetic for inverse margin in USD and for ADDs at L_g.
- **H3** adds: GuardFacts stale or UNRESTORED treated as closed; PAPER never reading live facts.
- **H4** adds M54-M57, M57b and M97-M107. The guard's own mutations are killed by the frozen tests/safebox suites.
- **V** adds: "no ceiling value is read from core configuration on a LIVE book; no live GuardFacts field other than canary is read on a non-LIVE book".

**7. NEW NAMES** (append-only):
- NTC.GUARD_UNAVAILABLE, NTC.GUARD_BLOCKED, RISK.CEILING_HEADROOM;
- the guard race codes GUARD.HEADROOM_GAP, GUARD.CANCEL_TERMINAL and GUARD.FEE_ABOVE_CEILING, recorded with their GLOSSARY lines (all within the race kinds of R8: HEADROOM_*, CANCEL_TERMINAL, FEE_ABOVE_CEILING);
- the trip GUARD_DISAGREE and the trip source GUARD;
- the actor HUMAN_SAFEBOX;
- keys risk.guard.facts_max_age_ms 3000, risk.guard.fence_margin 0.02 and risk.guard.authority_margin_ms 2000 (class H, AI NEVER, HUMAN rows only, "proposed default, to be calibrated").

**8. UNCHANGED.**
- R0-R7; D-01..D-26 except as stated;
- the values and mechanisms of AMENDMENTS 1-7, except where M1-M5 move the human paths;
- the rule that risk-reducing intents are never blocked;
- the three-property-file rule of the phase (the guard's properties live in tests/safebox, outside Phase 4's count).

========================================================================
AMENDMENT 9 2026-10-18 (the user): COIN-M COLLATERAL HAS ITS OWN ALLOWANCE
========================================================================
Source: docs/spec/readme-answers.md row "COIN-M collateral has its own allowance (2026-10-18)" (R7 design point F-R7-1). Binds R9, R10, R11, R12, R14, H1-H4 and V. Applied by the lead of chunk B on 2026-10-18 with these concrete choices (the planner's proposal in that row, adopted under the user's standing rule "take the recommended defaults"):
- R7 is unchanged as a MEASUREMENT: the collateral delta of a COIN-M coin pool, D_c = W + sum(side x N x CS / EP) in coin, valued in USD at the hub index, stays in BookMetrics (net, underlying, cluster, CVaR, stress figures), in E_mark and in every report and the risk page. ExposureKind.COLLATERAL rows stay where they are.
- What changes is which CAP it is held against. For a risk-increasing intent, R9 step 8 computes the net, underlying, family, cluster, sector, open-risk, CVaR and stress caps over the book WITHOUT the COLLATERAL rows (the hedge contracts of the coin pool stay in as ordinary positions). The collateral is held instead against its own cap:
  - new key risk.limits.max_coin_collateral_fraction: class H, AI reach NEVER, accepted from HUMAN only, part of the hashed limit set (R1 rules: registry row, consistency, GLOSSARY 2.14 line), proposed default 1.0 ("proposed default, not financial advice, to be calibrated"); valid range (0, 10];
  - the cap, per coin c: |D_c_usd + delta_candidate_usd| / E_size <= max_coin_collateral_fraction, where delta_candidate_usd is the candidate's signed USD delta ONLY when the candidate's underlying is coin c (COIN-M or USD-M, any family of that underlying) and its sign equals the sign of D_c_usd (it ADDS to that coin's exposure); otherwise the candidate is not constrained by it.
  - A candidate that adds to the coin's exposure is clipped to fit (binding code RISK.LIMIT_COIN_COLLATERAL, new, appended to risk_codes with its GLOSSARY 2.12 line); when the collateral alone is already above the allowance, such a candidate is REJECTED with that code. A candidate that reduces |D_c| (a hedge) or any other underlying is never limited by it.
  - verify_approval re-checks the same inequality with its own implementation; the P1 oracle adds it.
- Required tests (R9): a 0.05 BTC collateral wallet (5,000 USD at E 10,000) no longer blocks an unrelated crypto entry (an ETHUSDT long is APPROVED where the R7-literal book would reject it with LIMIT_CORRELATION or a stress code); a BTC long that would take |D_BTC| above the allowance is clipped or rejected with RISK.LIMIT_COIN_COLLATERAL; a BTCUSD_PERP short hedge is never limited by it; exactly at the allowance and one step above.
- Mutations (R9, re-applied by H4): collateral counted in the cluster cap again; the collateral cap dropped; the sign test inverted (a hedge limited); > against >=.
- The ceiling guard (AMENDMENT 8) is unaffected: it has no collateral figure; the guard's A_v already treats a coin pool by K_p (Q24).


========================================================================
P4 AMENDMENT FV 2026-10-23 (the user: every product on Binance, Bybit, OKX and Kraken; source .cache/fv-design/PLAN.md section 9.2)
========================================================================
Source: .cache/fv-design/PLAN.md section 9.2 (amendment texts), copied verbatim by the lead action LA-FV1 on 2026-10-23; decisions: docs/spec/readme-answers.md "2026-10-23 — Every product on Binance, Bybit, OKX and Kraken" and "2026-10-23 — FV plan accepted with the recommended defaults (Q-FV-1..Q-FV-33)".
**P4 AMENDMENT FV (binds FV1 and the later FV tasks; nothing in R12-R14 changes behaviour; H-FV1 lands in P4-H2).**
- FV1 lands AFTER P4-V (never inside chunk B). It pins LIMIT_FAMILIES and RISK_FAMILIES to the explicit five-family tuple (K-FV19)
  BEFORE appending the FV families; the limit-set tables and their hash keep exactly the five families; the default of
  `risk.limits.allowed_families` becomes the explicit is_futures tuple of those five (byte-identical value); decide() ANDs the
  product switch and sbox's readiness (RISK.PRODUCT_OFF, RISK.PRODUCT_NOT_READY). Futures goldens stay byte-identical.
- FV6, FV9 and FV10 each widen LIMIT_FAMILIES for their families with strict FamilyLimits, declaring the limit-set hash re-pin and
  its effect on stored limit sets, R11 records and paper configs, and add the dated, spot, margin and option models of section 7.
- risk_book's collateral rule (risk_book.py:36-44 "every pool whose asset is not a stable USD asset is such a holding") becomes:
  a coin pool is a holding for its BOT quantity only (bot_capital designation + bot lots); foreign quantity is neither equity nor
  exposure (FV-L12). Binance COIN-M pools keep their whole-wallet designation (goldens unchanged).
- H-FV1 (Special funding) is a P4-H2 row.


========================================================================
P4 AMENDMENT FV 2026-10-23: FUTURES HAND-OFF H-FV1 (source .cache/fv-design/PLAN.md section 9.1)
========================================================================
Source: .cache/fv-design/PLAN.md section 9.1 "Gaps that affect FUTURES now (found by the FV research and its review; hand to their owners before GO LIVE; LA-FV1)", copied verbatim by the lead action LA-FV1 on 2026-10-23. Owner in this plan: H-FV1: P4-H2. Its SI6 and P5-E13 parts are recorded in .cache/si-design/PLAN.md and .cache/p5-design/PLAN.md.
- H-FV1 (named owners): Binance TradFi perpetuals pay a dividend "Special" funding (GET /fapi/v1/fundingRate rateType Special;
  income SPECIAL_FUNDING_FEE, DOC BN P6). P4-H2 (arithmetic hardening) makes P4's funding estimate count Special prints as adverse
  funding when published (inside P4's own hardening and verifier, so P4 behaviour changes only there); the SI6 owner makes G6F
  count them; P5-E13 recon classifies the income type. TRADIFI_PERPETUAL is ON at GO LIVE, so this is a futures fix, not FV work.

========================================================================
AMENDMENT 10 2026-10-16 (appended 2026-10-23 by LA-KR4; written as "AMENDMENT 9" in .cache/kr-design/PLAN.md, renumbered because AMENDMENT 9 2026-10-18 already exists, decision D6) (the user): KRAKEN, A FOURTH EXCHANGE SETTLED IN USD
Source: readme :174; .cache/kr-design/PLAN.md 4.4, KR0, KR1, KR12. Binds R5-R14, MV14 and H1-H4.

- RiskScope VENUE(KRAKEN) is the P4 design on Kraken's multi-collateral account:
  - one pool (KRAKEN_PF, "USD");
  - wallet := collateralValue (after haircuts); margin := marginEquity; E = the smaller of the two (the R7 rule);
  - available = marginEquity − initialMarginWithOrders (equal to availableMargin while no order rests), which is the "full available balance".
  - There is no conversion inside the venue layer: fractions are unit-free, and each exchange stops alone (AMENDMENT 7).
  - Kraken's opt-in Unified Wallet is refused (AccountModes.unified_wallet; Kraken plan U-KR-27).
- R4:
  - MarginModel.KRAKEN_PF;
  - kraken_isolated_line: C = isolated margin + extra; m = mmr_band + taker fee; USD NOTIONAL tiers from marginSchedules[venue.kraken.platform].retail when present, else retailMarginLevels; no deduction. ESTIMATE until P5 H5-07 compares it with the open_positions liquidation_threshold within 0.5 %;
  - funding model CONTINUOUS_HOURLY (pro rata, no timestamp), worst case capped by the instrument's maxRelativeFundingRate and minRelativeFundingRate;
  - loss per unit on CONTINUOUS_HOURLY: R9 builds CostTerms with funding_rate = the larger adverse of relativeFundingRate and relativeFundingRatePrediction per hour (REST /tickers; WS relative_funding_rate and relative_funding_rate_prediction; the absolute fundingRate and fundingRatePrediction are a logged cross-check only, never a rate), and funding_intervals = venue.kraken.funding_risk_h (24, C), the wall-clock horizon of 3 × 8 h; risk.inv.funding_intervals applies to DISCRETE models only; loss_per_unit's code and the R0-R4 goldens are unchanged;
  - note to the P4 owners: DISCRETE n_fund counts intervals, so Binance 4 h symbols (STRK, TAO, HYPE, TIA, LIVE) get 12 h; a wall-clock horizon via funding_times_within over 24 h would align all venues (not decided here).
- R5: statistics per CoinKey, unchanged; the Kraken coin comes from instruments.base (BTC for XBT).
- R7 and MV14: every aggregate sum passes through trader_domain.settlement.to_aggregate_unit:
  - USD equity × min(1, 1/p); USD exposure and loss × max(1, 1/p) (conv);
  - Kraken's equity enters by component: E_kr_agg = A + conv(E_kr − C_usdt), where A = Σ over USDT rows of quantity × (collateral / value), the USDT amount after the live haircut, which needs no p; with USD collateral A = 0 (Kraken plan 4.4). A USDT depeg therefore moves no aggregate verdict;
  - R_kr_agg is booked in the aggregate unit at each Kraken flow and never revalued: F_agg = the change the flow makes in E_kr_agg at that instant (a USDT row: its quantity change × collateral/value; a USD flow: conv(F) at the EQUITY factor); the venue ledger keeps F and R_kr in USD, F measured as the change in collateralValue, so flows stay neutral (MV law, MVP-6);
  - p = USD per USDT, from Kraken's PF_USDTUSD index (WS ticker and REST poll);
  - stale (older than risk.inv.settlement.quote_max_age_ms, 120000) gives the worse of the worst case within risk.limits.settlement.max_usdt_usd_basis and the factor at the last fresh quote p_last, for approvals and new-risk headroom only;
  - the 40 % total-loss stop and any FLATTEN are judged at p_last (par if no fresh p since start), never on the stale worst case alone (MV :395, MVP-4 extended as MVP-10); a stale p is not a GV-0 estimate while E_kr itself is fresh, so a trip that holds at p_last fires;
  - display uses p with its age.
  - USDC pools (note to the P4 owners, not decided here): Binance USD-M USDC pools still count USDC as USDT; the free PF_USDCUSD index could convert them through q = PF_USDCUSD / PF_USDTUSD. Kraken never holds USDC (Q-KR2).
- R8: the risk state per scope is unchanged. Day key: Binance, else Bybit, else OKX, else Kraken (Kraken's clock from serverTime).
- R9:
  - the Kraken minimum is the size step 10^(−contractValueTradePrecision) (BTC 0.0001, about 8.2 USD, LIVE 2026-10-16); no minimum notional;
  - maxPositionSize and maxOpenInterestUsd cap the quantity (RISK.VENUE_POSITION_CAP);
  - available = the venue-layer available − Σ over open Kraken positions of max(0, side × r_h) × N_mark × venue.kraken.funding_reserve_h (24), with r_h the relative rate of R4 (a PF_XBTUSD long of N 49 USD reserves about 0.022 USD at the LIVE 2026-10-16 rates), because isolated funding is paid from the general wallet.
- R10, codes appended:
  - RISK.SETTLEMENT_BASIS_EXTREME;
  - NTC.SETTLEMENT_FX_UNKNOWN;
  - NTC.SETTLEMENT_BASIS_TWO_LEG;
  - RISK.INSTRUMENT_DISLOCATED (instruments/status experiencingDislocation; entries only);
  - RISK.VENUE_POSITION_CAP.
  - RISK.ACCOUNT_MODE_UNSUPPORTED also covers: a Kraken symbol without a leverage preference; a symbol whose effective PnL currency is not USD (the PnL currency is set per market, Kraken plan KC6); collateral other than USD or USDT in the wallet; a Unified Wallet account; an account platform that a read names as other than venue.kraken.platform, or that the KR24 D2 probe shows to be on a stricter schedule (no documented read names the platform; Kraken plan U-KR-7).
  - extremeVolatilityInitialMarginMultiplier can only lower leverage.
- BasisState:
  - TWO_LEG_BLOCKED at |1 − p| ≥ risk.limits.settlement.two_leg_max_basis (0.01, H);
  - EXTREME at |1 − p| ≥ max_usdt_usd_basis (0.02, H): no new Kraken entry, protection on, an e-mail (the SAFE BOX template KR_BASIS_EXTREME, sent whether Kraken trades or not; it lists each venue's USDT balance and its USD value at p);
  - an OPEN mixed USD/USDT two-leg closes both legs on entering TWO_LEG_BLOCKED or EXTREME;
  - each clears automatically, one level at a time: EXTREME to TWO_LEG_BLOCKED after risk.inv.settlement.clear_s (3600) with |1 − p| < 0.01, TWO_LEG_BLOCKED to OK after clear_s with |1 − p| < 0.005; the clock restarts whenever |1 − p| is at or above the half;
  - it never blocks the USDT venues and never blocks a risk reduction.
- New keys (proposed defaults, not financial advice):
  - risk.limits.settlement.max_usdt_usd_basis 0.02 (H; at most the guard's CeilingView basis b);
  - risk.limits.settlement.two_leg_max_basis 0.01 (H);
  - risk.inv.settlement.quote_max_age_ms 120000 (C);
  - risk.inv.settlement.clear_s 3600 (C);
  - venue.kraken.fee_max_taker_bps 10 (H; at most CeilingView f_v(KRAKEN) × 10,000, refused by the loader and by a start-up check otherwise);
  - venue.kraken.funding_reserve_h 24 (C);
  - venue.kraken.funding_risk_h 24 (C);
  - venue.kraken.collar_margin 0.02 (C);
  - venue.fixed_ip "84.8.101.215" (H).
- G7 (AMENDMENT 8 mirror): core's choose_leverage, verify_approval and the P9 oracle use guard.leverage_bound's m_eff, its bracket sha256, its L_max and the one bound of AMENDMENT 8 (L ≤ floor((1 − (B + 1) d) / ((B + 1) d + m_eff))) for KRAKEN too, never a per-side line; there is no guard_mmr field. For KRAKEN, m_eff = max(0.005, tier MM + F_V 0.0010), the tier taken at the USD notional Q × P × (1 + 1/L) (Kraken plan [J]), so a correct core release never draws a categorical G7 refusal.
- The fence and the W mirror: P4's fence and its W mirror use CeilingView f_v(v) per venue (KRAKEN 0.0010), never a constant 0.0006. At d 2 %, r_eff 0.5 % and E 200, an order sized at the 0.98 fence with f 0.0006 has guard W = 1.0135 r_eff·E, a categorical G6 refusal.
- Note to the P4 owners (not decided here; Q-KR19): Kraken's E_kr moves with USDT/USD and the haircut, so near the readme :164 threshold of 1,000 USD an FX move alone flips the size between the full balance and the 10 % ladder step (1,010 USDT is 1,003.58 USD at p 0.99864 and 999.93 at p 0.9950). The same flip exists on every venue for a trading gain or loss near 1,000. Q-KR19's default: the ladder starts at 1,000 and the full balance returns only below 950, on every venue.
- Tests: the KR1 settlement properties; MVP-6 extended to Kraken flows, MVP-8, MVP-9 and MVP-10 (KR12); Binance, Bybit and OKX outputs byte-identical without a USD pool.
- TwoLegIntent risk stays gross per leg (no hedge credit) unless he decides otherwise (Kraken plan Q-KR7).

### ADDENDUM HUMAN-WAITS-ONLY-20261127 (user 2026-11-27)

ADDENDUM HUMAN-WAITS-ONLY-20261127 (user 2026-11-27): the bot waits for the user ONLY in these cases: the per-exchange total-loss stop (40 percent from that exchange's highest equity), an exchange key that has withdrawal permission enabled (he removes it on the exchange site), a missing or changed exchange key (he enters the new one in the portal), and his own STOP. Everything else resumes automatically after its own checks: repeated ENGINE_FAULT (restart, self-check, resume), an unresolved reconciliation mismatch (adopt the exchange's records as the source of truth, correct the bot's records, resume), and a liquidation of the bot's position (record, review, resume at reduced size for a period). This replaces the longer human-only stop list of P4 AMENDMENT 4 and P17; the code change (risk trips and their resume classes, with their tests and mutants) lands with the risk-limit change right after PR216 merges.
