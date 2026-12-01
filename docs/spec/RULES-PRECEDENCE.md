# Rules precedence (declared by the user on 2026-10-10)

**`docs/spec/master-prompt.md` (M§1 to M§87) is the base product specification.** An addition is valid only when the user decided it explicitly (recorded in `docs/spec/readme-answers.md`); additions found only in plans, architecture notes or code are void.

Precedence, highest first:
1. The user's explicit decisions, in `docs/spec/readme-answers.md` and in this file's void tables and amendments, the latest dated one winning. Answers voided here stay void unless a later explicit decision revives them.
2. The master prompt.
3. A plan's closing AMENDMENT blocks; they win over that plan's body.
4. Plans and architecture notes (`docs/*.md`, `docs/spec/ai-native-spec.md`, `docs/spec/user-decisions.md`): where they conflict with the master prompt, the passage is void.
5. Code.

Where an earlier passage conflicts with a later user decision, the later decision wins. Full texts stay in readme-answers. This file keeps the precedence order, the void tables, the still-in-force list, the amendments of the master text and short index lines for some later product decisions (RULES-SIMPLIFY-ALL-APPROVED-20261126). The index is not a complete list: every other decision, including later ones that qualify a line here, is in readme-answers, which ranks first.

## Void because it conflicts with the master prompt

| Void rule (where it was recorded) | Master prompt that replaces it |
|---|---|
| The AI owns its risk limits and the promotion policy; "AI authors and may loosen its own limits" (UD-17, RD-Q-06, RD-Q-10) | M§10, M§25, M§38: hard limits are configurable by the user, the Risk Engine is authoritative, the AI cannot override or modify them, research never modifies live risk limits |
| Real money from the first run, no staged allocation (RD-Q-29 clarification) | M§52, M§53: BACKTEST, SIMULATION, PAPER, CONTROLLED LIVE, FULL LIVE with configurable validation criteria; never learn by gambling with real money. Current form: LIVE-CAPITAL-LADDER-AUTO-20261126 (index below) |
| Modes OBSERVE and SHADOW (A§21) | M§53: BACKTEST, SIMULATION, PAPER, LIVE (controlled, then full). OBSERVE and SHADOW as operating modes stay void; shadow trading (PAPER in parallel) and the FIRST-LIVE-EVIDENCE-20261113 per-version gates are valid user decisions |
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
2. Hard limits (M§25) are not AI-owned and the AI cannot change them (M§10, M§38). The user delegated the choice of the STARTING numeric values to the assistant ("you are responsible"). Handling: at Phase 4 (risk engine) the assistant proposes conservative engineering defaults for SIMULATION and PAPER, labelled "proposed default, not financial advice, to be calibrated"; they carry no real money; before any CONTROLLED LIVE the limits are shown on the M§77 confirmation screen and take effect for real money only after the one GO LIVE press (M§77 amendment below); the user may change any value at any time in settings (M§81).

## User amendments to the master prompt (2026-10-15; each overrides the quoted master-prompt text)

The later 2026-10-19 numbered decision-quality request is recorded in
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
- futures-only spreads: perpetual versus quarterly basis, cointegrated pairs (10, 15); spot, other exchanges and DeFi/MEV stay out of scope (spot and other exchanges superseded: four venues and every product, scope amendment below);
- risk tools: kill-switch, volatility targeting, fractional Kelly capped by the hard limits, CVaR budgeting (4);
- execution tools: post-only (GTX), IOC/FOK, maximum-slippage protection, TWAP slicing, connection failover (5);
- shadow trading (PAPER in parallel), walk-forward optimisation, Monte Carlo stress, an independent watchdog (12, 13, 16, 19).
Not adopted, with the reason recorded for the user: FPGA, kernel bypass, PTP, RDMA, SIMD and C++/Rust rewrites (decisions take seconds, the language is Python by M§61), Level 3 queue position (Binance publishes no L3 data), cross-exchange, spot-futures and triangular arbitrage (Binance futures only; superseded: four venues and every product, scope amendment below), DeFi and MEV.

### User amendment of M§4 and M§80 for AI providers (2026-10-15)
After being told which vendors' terms forbid or question this use (Anthropic Consumer Terms s.3 for Claude Free/Pro/Max; Google's Antigravity consumer FAQ; Kimi's guidelines; ChatGPT's and xAI's human-review clauses), the user decided: "The decision is mine, connect them all, Claude too; if the accounts are stopped I am responsible." The program therefore connects every provider that has an official sign-in, whatever its terms say, on his explicit responsibility. Conditions kept: only the vendors' own unmodified tools; no spoofing of client identity, no evasion of rate limits, no rotation of accounts, nothing hidden; the portal shows each provider's terms status (ALLOWED, UNCLEAR, NOT ALLOWED) next to its switch; when a provider stops answering or is suspended the program falls back by policy and never invents a decision (M§54, M§55). A provider with no sign-in route at all (Qwen, which needs an API key) stays unavailable because the user refuses API keys.
Clarification (PLAN-SIMPLIFY-P9-APPROVED-20261126): the local Qwen model under Ollama is not the Qwen API and needs no key.

### User amendment of the exchange and product scope (2026-10-16 and 2026-10-23): four venues, every product
The user decided on 2026-10-16 (readme-answers rows "All three exchanges built now; he only connects each key in the portal", "Per-exchange trading switches and easy key connect and renewal in the portal", "Multi-venue plan and its defaults", "Kraken added as a fourth exchange, the same as the others") and on 2026-10-23 (readme-answers section "2026-10-23 — Every product on Binance, Bybit, OKX and Kraken"). This overrides "Binance futures only" and "other exchanges ... stay out of scope" above, the earlier scope row "Trading ONLY on Binance futures: no spot trading and no margin trading" and the multi-venue law "no spot orders, ever" (.cache/mv-design/PLAN.md law 5), and fits M§3 (no exchange logic hard-coded). Four venues: Binance (USD-M and COIN-M), Bybit, OKX and Kraken (Kraken Derivatives). Every crypto product each venue offers (spot, margin, perpetual and dated futures, linear and inverse, options and the rest) is built through the same Risk Engine, SAFE BOX ceilings, brains and gates; the bot trades futures by default, and every other product stays OFF until the user switches it on per venue in the portal (a HUMAN switch the AI can never change). Withdrawals and moving money out of an exchange stay HUMAN; DeFi/MEV stays out of scope. The millisecond form of cross-exchange arbitrage stays unwinnable from a home router; its slower forms (a spread or basis gap between venues lasting seconds to minutes, funding-rate differences, one venue leading the others as information for every brain) are Strategy Lab candidates under every gate, traded through the two-leg order primitive. One Risk Engine and SAFE BOX ceilings over all venues: one bet per coin across venues, the user's limits per venue and in total; nothing trades without the brains; a venue trades only after the user connects its key in the portal and its checks pass. Plans: .cache/mv-design/PLAN.md (MV0-MV29), .cache/kr-design/PLAN.md, .cache/fv-design/PLAN.md.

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

## User amendment: selective external-component reuse (2026-11-07 and 2026-11-08)

EXTERNAL-COMPONENTS-20261107, HUMMINGBOT-20261108, JESSE-20261108 and AGENT-ENGINE-REFERENCES-20261108 (full texts in readme-answers): the seventeen external candidates may be reused selectively, only for a measured gap, under the existing phase owners and phase order, with one financial/order/risk authority (one OMS, Store, risk and SafeBox owner) and a compatible license disposition before incorporation (HKUDS copying stays blocked until its actual license is verified; NautilusTrader's LGPL needs a compatible disposition; Jesse's MIT source does not grant its premium features). No full-framework or Rust/product-engine rewrite, Phase 6 rewrite, second financial/execution/risk engine, paid feature or external platform, no new LIVE, paid-request, deployment or router-change authority, and no gate pass is implied. No install (runtime or otherwise) is implied by the allocation; no brain tools or MCP, no credential import, no DEX/wallet or copy-trading. SafeBox/SI9 and the no-tools brain rule remain, and the original acceptance contracts (FM2, PAPER, OOS, statistical, point-in-time, risk, learning and promotion) prevail over external backtest, report, library-score or marketing output. Within P17 only, C18's blanket rejection of Lightweight Charts/own-Canvas-only candles is superseded: selected assets may be packaged locally with hashes, NOTICE and TradingView attribution/link; other branding, local-serving and security restrictions remain, and this allocation approves no React/Electron wholesale migration (the React+TypeScript decision is below). Per-phase use is set by each plan's closing AMENDMENT.

COMPONENT-PHASE-EXIT-20261108, as simplified by RULES-SIMPLIFY-ALL-APPROVED-20261126: Phases 5-8 (decision RULES-SIMPLIFY-ALL-APPROVED-20261126) and 10-13 (their plan AMENDMENTs) close with one row per allocated project: ADOPTED, REFERENCE_ONLY (one recorded comparison, the default unless a measured gap needs reuse) or NOT_SELECTED (the user's word only). Every other phase needs evidence-backed useful delivery as set by its plan's AMENDMENT: planning, download or reference reading alone is insufficient, and unfinished or license-blocked obligations stay explicit blockers (no silent drop, no forced unsafe install). Phases 14-16 keep their obligations, and each phase owner proposes NOT_SELECTED items to the user then. Phases 1-4 stay closed.

## User amendment: official React+TypeScript full portal, same design (2026-11-08)

PORTAL-REACT-TS-20261108 in readme-answers formally adopts React+TypeScript for full P17 as static router-served browser assets. It supersedes previous candidate-only/plain-JS/textContent-only full-portal implementation wording and permits necessary pinned build-time dependencies/static packaging. P18 security,P19 recovery,P20 release/deploy qualify the change. Earlier B11/L12 stays until accepted migration;5/6 unchanged. Original backend/API/SafeBox/HUMAN/no-tools/secret isolation/CSP/local-hosting/full-gate rules prevail. No runtime Node/Electron/SSR service, CDN/external hosting, arbitrary download or extra financial authority is approved.

PORTAL-DESIGN-CONTINUITY-20261108 in readme-answers binds PORTAL-REACT-TS-20261108 to the existing "Portal look, replaced (2026-10-15)"/LX PORTAL STYLE AMENDMENT2 design: light warm off-white/white cards, Arabic-first navigation, summary/limit rings/activity/provider tiles, original safety colors. React adoption does not authorize a redesign or imported template identity. Retain visual parity at P17 migration acceptance; earlier dark reference is optional only. Runtime/security/financial contracts and5/6 remain unchanged.

## Standalone public recorder receive time (2026-11-24)

PUBLIC-RECORDER-RAW-CLOCK-20261124 in readme-answers authorizes raw host receive-time/monotonic pacing only in the two standalone public recorder/history workers named there. These archival timestamps grant no trading freshness/readiness. Trading and safe-box clock rules remain unchanged; architecture retains every other clock finding.

## PAPER local operating evidence (2026-11-25)

PAPER-LOCAL-OPERATING-EVIDENCE-20261125 in readme-answers supersedes any general requirement that isolated internal PAPER establish actual exchange-account health or permissions. PAPER establishes its own readiness from actual local execution, storage/reconciliation and enforced absence of real-order/withdrawal paths. This evidence makes no statement about a real exchange account. Public-market quality/freshness, money/risk limits, actual quorum-one brain evidence including manual mode, and refusal on unknown facts remain mandatory. LIVE keeps its actual exchange-account health, permissions and authorization requirements and cannot consume PAPER-local evidence. The decision authorizes no fabricated healthy flags, paid requests, sign-ins, credentials, RouterOS acts or LIVE.

## Safe-box backstops (M§58 amendment, 2026-11-26)

SAFEBOX-BACKSTOPS-M58 (readme-answers PLAN-SIMPLIFY-P6-P7-P8-SI-APPROVED-20261126): besides the Execution Engine, the safe box's backstops B1-B4 may submit orders, but only risk-reducing ones (reduce-only or closePosition, on the bot's own positions, roles gps/gfl/gfd). Every other M§58 rule stands: no other component submits orders and no backstop may open or increase exposure.

## Later product decisions (not a complete list; one line each; full texts in readme-answers)

- PRICE-MOVES-LIMIT-ORDERS-20261119: a decision is never invalidated merely because data moved after it was judged; at its commit it needs only facts within their maximum age, nothing that now forbids trading (data-quality verdicts, clock usability, kill switch and every hard limit, judged by content on the current state, not by pointer identity) and a limit price within the slippage cap of the current price, otherwise it is refused as Stale, and no hard limit, freshness bound, slippage cap or LIVE boundary changes.
- SIMPLIFY-SELF-TAMPER-FENCES-20261119 with LEGENDARY-HOME-ROUTER-20261120: protection is proportionate to real risk on a home router (money, positions, durable data, secrets, real races, external data) and router performance is a first-class requirement, so in-process self-tamper fences, their donor tests and duplicated checks are removed while every real protection stays (simplification-baseline.md, AGENTS rule 5).
- AI-HEALTH-PRODUCER-20261121 with AI-HEALTH-QUORUM-ONE-20261121: every risk-increasing order, manual included, stays blocked while no brain is available (G07/RK-81 unchanged), and a real producer reports ai_available from the brains' measured state as true only when at least one external brain is healthy on fresh evidence (a local model never counts, a malformed answer counts against that brain only, unknown stays blocked).
- LIVE-CAPITAL-LADDER-AUTO-20261126 (supersedes the full-share reading of ONE-LIVE-RUNG-20261113): an account of 1,000 USD or more starts real money at 10% of capital (P4 risk.limits.controlled_live_capital_fraction 0.10), rises to 25/50/100% automatically on the code criteria with no brain objection and steps down at once, restarting at 10%, after a drawdown; below 1,000 USD the full balance is traded; the AI policy may set a smaller share, never a larger one; the FIRST-LIVE-EVIDENCE-20261113 OBSERVE, PAPER and SHADOW per-version gates stay.
- NO-UPS-20261126: no UPS is bought or supported, and every UPS check, notice and verification row is removed; the known NVMe power-cut behaviour stays recorded.
- BUILD-ALL-THEN-PORTAL-SIGNIN-20261126: the assistants build everything first, every provider adapter included, and afterwards the user enters every AI subscription and every exchange key himself through the portal; no build waits on a subscription renewal.
- Plan simplifications of 2026-11-26 (PLAN-SIMPLIFY-P6-P7-P8-SI-APPROVED, PLAN-SIMPLIFY-P9-APPROVED, PLAN-SIMPLIFY-P10-P11-APPROVED with HOT-TAPE-KEPT, PLAN-SIMPLIFY-P12-P16-APPROVED and PLAN-SIMPLIFY-P17-P20-APPROVED, all -20261126): the approved items are applied as the AMENDMENT SIMPLIFY-* block at the end of each plan, which wins over that plan's body.
- LOCAL-BRAINS-ADD-20261201: three local, free, router-run brains. Gemma 4 E4B (Ollama, Apache-2.0) joins Phase 8 as a third local LLM beside the installed Qwen and Llama 3.2 3B; it never counts toward ai_available and cannot alone approve a new real entry. FinBERT joins Phase 10 as a local financial-sentiment classifier (a crypto-tuned variant when its licence allows); it pre-filters and labels news and posts positive, negative or neutral with a score before the LLM brains, and that output is data and evidence, not a vote. Chronos-Bolt Small (Amazon, Apache-2.0) is built in Phase 10 and evaluated in Phase 12: a probabilistic price-move forecast per symbol per cycle, a numeric input to the debate, dropped if it does not beat no-change/persistence and seasonal-naive baselines on out-of-sample data with no leakage. That check is an evaluation item on AR-P-12, not a phase-exit key. All three run on the router CPU (Cortex-A72), and the memory budget is measured before enabling. Weights follow the measured-brain rule already planned in Phases 12 and 16. None of them sends an order.
