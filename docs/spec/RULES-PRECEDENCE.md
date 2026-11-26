# Rules precedence (declared by the user on 2026-10-10)

**`docs/spec/master-prompt.md` (M§1 to M§87) is the SOLE product specification.** The user declared: everything that conflicts with it, and every product rule that is an addition beyond it, is cancelled.

Precedence from now on: master prompt, then the user's explicit later answers that do not conflict with it, then the code. The architecture documents in `docs/*.md`, `docs/spec/ai-native-spec.md`, `docs/spec/user-decisions.md` and `docs/spec/readme-answers.md` are reference notes: where they conflict with the master prompt, the master prompt wins and the passage is void.

## Void because it conflicts with the master prompt

| Void rule (where it was recorded) | Master prompt that replaces it |
|---|---|
| The AI owns its risk limits and the promotion policy; "AI authors and may loosen its own limits" (UD-17, RD-Q-06, RD-Q-10) | M§10, M§25, M§38: hard limits are configurable by the user, the Risk Engine is authoritative, the AI cannot override or modify them, research never modifies live risk limits |
| Real money from the first run, no staged allocation (RD-Q-29 clarification) | M§52, M§53: BACKTEST, SIMULATION, PAPER, CONTROLLED LIVE, FULL LIVE with configurable validation criteria; never learn by gambling with real money |
| Modes OBSERVE and SHADOW (A§21) | M§53: BACKTEST, SIMULATION, PAPER, LIVE (controlled, then full) |
| "The human performs exactly GO LIVE and STOP LIVE; the AI approves the promotion policy" (UD-17) | M§53 (promotion needs configurable validation criteria), M§77 (explicit user confirmation and LIVE TRADING CONFIRMATION before LIVE), M§54 (emergency controls) |

## Void because it is an addition beyond the master prompt (no longer a product rule)

- Isolation levels L1/L2/L3 for the AI process and any GO LIVE condition on them; a second factor, TOTP or passkey.
- The long GO LIVE "package" lines beyond the items M§77 lists (exchange, account, balance, risk per trade, maximum exposure, leverage, daily loss limit, withdrawal permission) and the typed phrase LIVE TRADING CONFIRMATION.
- Provider terms gate AP-40 (written vendor replies, recorded risk acceptance); providers follow M§4 and M§80 only: officially supported mechanisms, honest status, the sentence "Subscription integration unavailable through an officially supported mechanism." when a provider does not permit it.
- Soak requirements (24 h, 48 h, 7-day) and demo-account probe gates as product rules. M§84 and M§85 (do not continue until the previous phase passes its tests) remain the development method.
- Provider-specific lockdown probes, the probe plan PRB-nn, and every other gate in the architecture documents that the master prompt does not state.

## Still in force (stated by the master prompt)

Withdrawal permission disabled (M§56); the AI never receives secrets (M§56, M§57); exchange is the source of truth and reconciliation (M§20, M§65, M§66); idempotency (M§21); protective exchange-side orders (M§24); no martingale (M§26); the daily $3,000 and the $1,000,000 as benchmarks only (M§27, M§46, M§83); only the Execution Engine submits orders (M§58); structured JSON only (M§11); NO TRADE and fail-safe (M§15, M§55); no hallucinated data (M§73); the 20 phases and the development rule (M§84, M§85).

## Resolved on 2026-10-10

1. The software live lock "no live writes until the build's own phase gates 1 to 19 pass" (RD-Q-03) is kept as a DEVELOPMENT SAFETY only: it is not a user-facing feature and adds no product rule beyond the master prompt (M§84, M§85).
2. Hard limits (M§25) are not AI-owned and the AI cannot change them (M§10, M§38). The user delegated the choice of the STARTING numeric values to the assistant ("you are responsible"). Handling: at Phase 4 (risk engine) the assistant proposes conservative engineering defaults for SIMULATION and PAPER, labelled "proposed default, not financial advice, to be calibrated"; they carry no real money; before any CONTROLLED LIVE the limits are shown on the M§77 confirmation screen and take effect for real money only after the user's explicit LIVE TRADING CONFIRMATION; the user may change any value at any time in settings (M§81).

## User amendments to the master prompt (2026-10-15; each overrides the quoted master-prompt text)

The later2026-10-19 numbered decision-quality request is recorded in
`readme-answers.md` and reconciled in `decision-quality-requirements-2026-10-19.md`.
It adds implementation and validation obligations; repeated ideas share one mechanism.
It does not waive hard risk limits, mandatory source sufficiency, phase gates, or the
explicit LIVE authorization. Traceability distinguishes working code from future plans.

The user explicitly changed his own specification on 2026-10-15 (answers recorded in `readme-answers.md`, section "Linux VPS and added techniques, 2026-10-15"). Where these amendments and the master prompt differ, the amendment wins.

| Original supplied master text (superseded where amended) | Binding amendment |
|---|---|
| "desktop application for Windows ... Runs directly on the user's Windows PC. HARD REQUIREMENT: NO VPS" (M§1 preamble) | The program runs on **Linux only**, as an unattended service; the runtime host is the user's MikroTik CCR2116 (a container that works as a private VPS). The laptop is only the screen for development sessions; nothing of the product runs on or depends on Windows. Everything else in that paragraph stays: connection monitoring, crash recovery, automatic restart, exchange reconciliation, persistent state, safe recovery after a restart or an internet interruption |
| "use Windows Credential Manager, DPAPI, encrypted local vault" (M§56) | The **encrypted local vault** option of the same sentence is used. Windows is dropped entirely (user, 2026-10-15: "I do not want Windows at all any more"): the Windows Credential Manager vault and every other Windows-only part are replaced by Linux ones, not kept beside them. The AI still never receives secrets; withdrawals stay disabled |
| "Professional Windows dashboard" (M§62) | A dashboard served by the program on the VPS and reached securely from the user's own devices (not exposed to the internet); same content as M§62 |
| "Windows installer" and the first-run wizard (M§79) | A Linux deployment (service, update, first-run wizard with the same ten steps) instead of a Windows installer |
| "Python 3.12+, ... PySide6 ..." (M§61) | Python stays; the GUI toolkit follows the dashboard decision above |
| "Before LIVE: explicit user confirmation. Display exchange, account, balance, risk per trade, maximum exposure, leverage, daily loss limit, withdrawal permission. Require \"LIVE TRADING CONFIRMATION\"" (M§77) | User amendment of 2026-10-15 ("I do not want anything, just launch"): the explicit confirmation is ONE press of the GO LIVE button, once; no typed phrase. The listed facts stay DISPLAYED on the GO LIVE page next to the button (display only, nothing to fill in). The press is audited and binds the displayed package; it survives restarts (P5 AMENDMENT 3) |

Techniques the user ADDED to the product on 2026-10-15 (no longer void as additions); each must pass statistical validation and the Risk Engine before any real-money use (M§52, M§53), and none may weaken a hard limit (M§25):
- liquidity-quality and spoofing filters (order book versus trades, resting time, cancel ratio) and order-flow measures (CVD, OFI, VPIN, footprint, liquidation clusters, iceberg detection): market intelligence and opportunity phases (4, 10);
- statistical models (Hurst exponent, Kalman filter, z-score mean reversion, entropy) as features and Strategy Lab candidates (10, 15);
- futures-only spreads: perpetual versus quarterly basis, cointegrated pairs (10, 15); spot, other exchanges and DeFi/MEV stay out of scope;
- risk tools: kill-switch, volatility targeting, fractional Kelly capped by the hard limits, CVaR budgeting (4);
- execution tools: post-only (GTX), IOC/FOK, maximum-slippage protection, TWAP slicing, connection failover (5);
- shadow trading (PAPER in parallel), walk-forward optimisation, Monte Carlo stress, an independent watchdog (12, 13, 16, 19).
Not adopted, with the reason recorded for the user: FPGA, kernel bypass, PTP, RDMA, SIMD and C++/Rust rewrites (decisions take seconds, the language is Python by M§61), Level 3 queue position (Binance publishes no L3 data), cross-exchange, spot-futures and triangular arbitrage (Binance futures only), DeFi and MEV.

### User amendment of the exchange scope (2026-10-16): Binance, Bybit, OKX and Kraken futures
The user decided on 2026-10-16 (readme-answers rows "All three exchanges built now; he only connects each key in the portal", "Per-exchange trading switches and easy key connect and renewal in the portal", "Multi-venue plan and its defaults"): the program trades FUTURES on three exchanges, Binance (USD-M and COIN-M, as designed), Bybit and OKX (USDT linear perpetuals, crypto only). This overrides "Binance futures only" and "other exchanges ... stay out of scope" above (line 49 and the not-adopted list), and fits M§3 (BinanceAdapter, BybitAdapter, FutureExchangeAdapter: no exchange logic hard-coded). Still out of scope: SPOT trading (he confirmed "no spot, only futures"), DeFi/MEV and moving money between exchanges. Later the same day the user added KRAKEN (readme row "Kraken added as a fourth exchange, the same as the others"): Kraken Derivatives perpetual futures, built and launched exactly like the other three, and he asked that the bot benefit from price differences between the exchanges: the millisecond form of cross-exchange price arbitrage stays unwinnable from a home router (co-located firms take it first), but its slower forms (a spread or basis gap between exchanges that lasts seconds to minutes, funding-rate differences, and one exchange leading the others as information for every brain) are Strategy Lab candidates under every gate, traded through the two-leg order primitive. One Risk Engine over all four (one bet per coin across exchanges; his limits per exchange and on the total); nothing trades without the brains; each exchange starts trading when he connects its key in the portal and its checks pass. Design: .cache/mv-design/PLAN.md (MV0-MV29) and its amendments to the P4, P5, brain, P10, P17 and Linux plans; Kraken: .cache/kr-design/PLAN.md.

### User amendment of the product scope (2026-10-23): every product on all four exchanges
The user decided on 2026-10-23 (readme-answers section "2026-10-23 — Every product on Binance, Bybit, OKX and Kraken"): we formally amend the plan and add phases and tasks for OKX, Kraken, Bybit and Binance, each added completely, with every product, not only futures, because the bot may decide to trade options and others. This OVERRIDES the product limits of the amendment above ("the program trades FUTURES", "Still out of scope: SPOT trading") and the earlier scope row "Trading ONLY on Binance futures: no spot trading and no margin trading" and the multi-venue law "no spot orders, ever" (.cache/mv-design/PLAN.md law 5): spot, margin, perpetual and dated futures (linear and inverse), options and every other trading product each venue offers are in scope on Binance, Bybit, OKX and Kraken, built through the same Risk Engine, SAFE BOX ceilings, brains and gates. Still out of scope unless he decides otherwise: moving money OUT of an exchange (withdrawals stay HUMAN), DeFi/MEV. The plan amendment, its order and its safety defaults: .cache/fv-design/PLAN.md (being written 2026-10-23). Clarified the same day: the bot TRADES FUTURES ONLY by default; every other product is built completely but stays OFF, and only the user switches a product on or off per exchange in the portal (a HUMAN switch the AI can never change). Clarified the same day: the bot TRADES FUTURES ONLY by default; every other product is built completely but stays OFF, and only the user switches a product on or off per exchange in the portal (a HUMAN switch the AI can never change).

### User amendment of M§4 and M§80 for AI providers (2026-10-15)
After being told which vendors' terms forbid or question this use (Anthropic Consumer Terms s.3 for Claude Free/Pro/Max; Google's Antigravity consumer FAQ; Kimi's guidelines; ChatGPT's and xAI's human-review clauses), the user decided: "The decision is mine, connect them all, Claude too; if the accounts are stopped I am responsible." The program therefore connects every provider that has an official sign-in, whatever its terms say, on his explicit responsibility. Conditions kept: only the vendors' own unmodified tools; no spoofing of client identity, no evasion of rate limits, no rotation of accounts, nothing hidden; the portal shows each provider's terms status (ALLOWED, UNCLEAR, NOT ALLOWED) next to its switch; when a provider stops answering or is suspended the program falls back by policy and never invents a decision (M§54, M§55). A provider with no sign-in route at all (Qwen, which needs an API key) stays unavailable because the user refuses API keys.


### User amendment of portal secret entry (2026-10-25)

The explicit [portal-entry decision](user-decision-2026-10-25-portal-secrets.md), confirmed by
the user and indexed in readme-answers, supersedes DP-03's blanket browser-entry prohibition:
provider subscriptions and trading/exchange credentials may be entered and updated through
the project portal. Key rotation still occurs on the exchange website. Local HTTPS, access
control, existing encrypted-vault protections, official mechanisms, no AI-visible secrets and
the phase gates remain; no LIVE or paid calls are authorized before their required gates.


### Existing automatic-unlock bootstrap decision: implementation reconciliation (2026-10-26)

The explicit Linux port approval in readme-answers (2026-10-15) chooses automatic vault unlock from the router-owned container environment after a power cut. This specific decision was not revoked by the later portal secret-entry amendment. It permits the vault master current/NEXT bootstrap values in trusted RouterOS/runtime-container configuration and original root PID1 metadata; it does not permit plaintext exchange/provider secrets, baked image environment/build artifacts, AI-readable values, child environment/argv or logs. Root/router administrators remain trusted and can access their configuration; that exposure is an architectural consequence, not an additional user acknowledgment invented here.

The conflicting derived Linux-plan C3 phrase that required all runtime Config.Env to be empty is scoped accordingly in the existing plan, with its previous bytes/failures retained. This is not a SafeBox LOCKED/boundary exception, a new vault design or a passing test. Independent native image/UID/proc/capability/access checks remain required. Q-SI3-1/A3 and the separate SI9 migration remain unchanged.

## User amendment: selective external-component integration (2026-11-07)

EXTERNAL-COMPONENTS-20261107: the readme-answers section "2026-11-07 - Selective external-component integration by phase" governs the eleven-project allocation and the matching additive amendments in the existing ROADMAP/P5/brain/P10/P12/learning/P17/MV/FV plans. It permits measured-gap adapters and selective component reuse under the existing phase owners, with one financial/order/risk authority; phase order, actual acceptance, file leases, SafeBox/SI9 and no-tools brain rules remain. No install, LIVE/paid request, deployment or gate pass is implied.

Within P17 only, it supersedes C18's blanket rejection of Lightweight Charts/own-Canvas-only candles and permits qualified local packaging of selected assets with hashes/NOTICE/TradingView attribution/link. Other branding, local-serving and security restrictions remain. React/Electron wholesale migration is not approved by this allocation. The project-specific license dispositions in the decision are required before incorporation; later phase acceptance is not satisfied by external backtest/report output.

## User amendment: Hummingbot selective integration (2026-11-08)

HUMMINGBOT-20261108 in readme-answers supplements EXTERNAL-COMPONENTS-20261107 with Hummingbot as the twelfth candidate: P5 order/connector/throttle comparisons, P10-11 execution methods, P12-13 fill/paper/recovery comparisons and P15-16 strategy research/promotion. Scope is selective measured-gap reuse under existing phase owners; current5/6 priority and all source leases/acceptance remain. No P6 rewrite, second financial/order/risk authority, runtime install, DEX/wallet, LIVE/paid call, credential import or router deployment is authorized. Existing reference passes are reused; no completed gate is rerun without a changed/failed/concretely affected input.

## User amendment: selective Jesse research integration (2026-11-08)

JESSE-20261108 in readme-answers adds the thirteenth selective candidate to existing P12/P13 validation/PAPER outcome analysis, P14-16 learning/research/promotion and P17 research/replay views. Current5/6 source/scope/priority, leases and all product acceptance remain. Selected source MIT license does not grant every advertised premium feature. No full-framework or second financial/execution/risk engine, paid feature, unrestricted MCP/brain tools, new live authority or router change is approved. Original FM2/PAPER/statistical/point-in-time/risk/learning contracts prevail over library scores or marketing claims.

## User amendment: four agent/execution research references (2026-11-08)

AGENT-ENGINE-REFERENCES-20261108 in readme-answers adds TradingAgents, AI Hedge Fund, NautilusTrader and HKUDS AI-Trader as candidates14-17 at existing P5, P9, P12-17 seams. Selective measured-gap reuse only; current5/6 priority/leases/gates and one OMS/Store/risk/SafeBox owner prevail. HKUDS copying remains blocked pending verified actual license; Nautilus LGPL and all other selected-source licenses require compatible dispositions. No Rust/product-engine rewrite, new paid/external platform/copy-trading/MCP/brain-tool authority, Phase6 rewrite or live/deploy permission is created. Original FM2/PAPER/OOS/promotion acceptance remains authoritative.

## User amendment: component evidence is a phase-exit condition (2026-11-08)

COMPONENT-PHASE-EXIT-20261108 in readme-answers requires closing all allocated per-project/per-phase obligations for the seventeen candidates before claiming that phase accepted/complete. Evidence-backed actual useful delivery is mandatory; planning/download/reference reading alone is insufficient. Pending/unmeasured/license-blocked/unimplemented/unqualified obligations remain explicit blockers; no silent drop or forced unsafe install. Existing evidence is reused, phases1-4 remain closed, and full gates/review/verified merge/release and original financial/brain/license boundaries remain. The same amendment is appended to all nine existing owning plans.

## User amendment: official React+TypeScript full portal (2026-11-08)

PORTAL-REACT-TS-20261108 in readme-answers formally adopts React+TypeScript for full P17 as static router-served browser assets. It supersedes previous candidate-only/plain-JS/textContent-only full-portal implementation wording and permits necessary pinned build-time dependencies/static packaging. P18 security,P19 recovery,P20 release/deploy qualify the change. Earlier B11/L12 stays until accepted migration;5/6 unchanged. Original backend/API/SafeBox/HUMAN/no-tools/secret isolation/CSP/local-hosting/full-gate rules prevail. No runtime Node/Electron/SSR service, CDN/external hosting, arbitrary download or extra financial authority is approved.

## User reaffirmation: preserve selected portal design (2026-11-08)

PORTAL-DESIGN-CONTINUITY-20261108 in readme-answers binds PORTAL-REACT-TS-20261108 to the existing "Portal look, replaced (2026-10-15)"/LX PORTAL STYLE AMENDMENT2 design: light warm off-white/white cards, Arabic-first navigation, summary/limit rings/activity/provider tiles, original safety colors. React adoption does not authorize a redesign or imported template identity. Retain visual parity at P17 migration acceptance; earlier dark reference is optional only. Runtime/security/financial contracts and5/6 remain unchanged.


## Standalone public recorder receive time (2026-11-24)

PUBLIC-RECORDER-RAW-CLOCK-20261124 in readme-answers authorizes raw host receive-time/monotonic pacing only in the two standalone public recorder/history workers named there. These archival timestamps grant no trading freshness/readiness. Trading and safe-box clock rules remain unchanged; architecture retains every other clock finding.


## Dedicated router test targets (2026-11-24)

ROUTER-PHASE-DEDICATED-TARGETS-20261124 in readme-answers assigns Phase5 to test3, Phase6 to test, Phase7 to test2. It replaces older borrowing/reservations; official runner locks, production isolation and the measured parallel-capacity requirement remain.

## PAPER local operating evidence (2026-11-25)

PAPER-LOCAL-OPERATING-EVIDENCE-20261125 in readme-answers supersedes any general requirement that isolated internal PAPER establish actual exchange-account health or permissions. PAPER establishes its own readiness from actual local execution, storage/reconciliation and enforced absence of real-order/withdrawal paths. This evidence makes no statement about a real exchange account. Public-market quality/freshness, money/risk limits, actual quorum-one brain evidence including manual mode, and refusal on unknown facts remain mandatory. LIVE keeps its actual exchange-account health, permissions and authorization requirements and cannot consume PAPER-local evidence. The decision authorizes no fabricated healthy flags, paid requests, sign-ins, credentials, RouterOS acts or LIVE.

## Safe-box backstops (M§58 amendment, 2026-11-26)

SAFEBOX-BACKSTOPS-M58 (readme-answers PLAN-SIMPLIFY-P6-P7-P8-SI-APPROVED-20261126): besides the Execution Engine, the safe box's backstops B1-B4 may submit orders, but only risk-reducing ones (reduce-only or closePosition, on the bot's own positions, roles gps/gfl/gfd). Every other M§58 rule stands: no other component submits orders and no backstop may open or increase exposure.
