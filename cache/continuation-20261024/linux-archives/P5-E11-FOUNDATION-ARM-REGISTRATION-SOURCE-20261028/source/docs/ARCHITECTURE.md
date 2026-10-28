# ARCHITECTURE - system architecture

Document ID: AR. Date: 2026-10-08; revised 2026-10-09 (review round: SQLite grading, transport seam, table registry, entry-to-stop window, adopted requirements of SC, RK and DP; second pass: registry names in 11.4, SHADOW wording note; Step 1b close-out 2026-10-09: README RD-Q-53 accepted so AR-DEMO-01 and AR-DEMO-02 are DECIDED, AR-VP-02 result, pins moved by the release-age cooldown D2). Role: principal architect. Phase 1 of 20 (M§84): architecture only. Amended 2026-10-09 to the user's recorded answers (`spec/readme-answers.md`, RD-Q-nn): every changed passage is labelled USER DEPARTURE 2026-10-09 with the answer row id, and the list is in "Amendments 2026-10-09" at the end. Vocabulary: `GLOSSARY.md` (GL), binding; enumerations (states, events, NTC codes, tools, ids, configuration classes) are normative there and cited, not repeated. Ids: `AR-<group>-<nn>`. Tags: VERIFIED (research id), REQUIRES_VERIFICATION (RV), DECIDED (UD-01..07, UD-17, GL row), PROPOSED. Every number is a configuration key, "proposed default - to be calibrated by evidence". No profit promise (M§83); $3,000 per day and $1,000,000 are dashboard benchmarks only (INV-17).

> **Current runtime placement (user 2026-10-15, reaffirmed 2026-10-25):** all product runtime - core, risk, execution, storage, portal and brain coordination - belongs on the CCR2116's Linux containers. Preserve the existing separate trader-vps, trader-brain, trader-sbox and trader-workshop boundaries. The laptop is only for development, builds, tests, synchronization and browser access; the server must not depend on Windows or laptop uptime. The diagram is logical, not an instruction to merge containers. Q-SI3-1 permits the temporary CORE vault/KeyManager plus the separate safe-box vault until SI9; no shim, invariant or cross-import exception is implied. Dated Windows measurements/disclosures below are historical evidence only. This placement requirement does not claim deployment or acceptance is already complete.

## 1. System in one page (M§1, M§2, M§87)

AR-S-01. An autonomous trading, research, execution and learning platform running as Linux services on the user's MikroTik CCR2116 router (the Linux/router amendment supersedes UD-04's old Windows/no-VPS placement). The laptop is only a development/build/test/sync/browser client; server continuity does not depend on its uptime. Direction (M§2): long-term risk-adjusted compounded return subject to survival, which wins every conflict (INV-01..INV-10); a direction, not a promise. The human performs GO LIVE and STOP LIVE only; the AI decides everything else inside code-enforced limits that it authors itself (UD-17, D-09; residual risk in 11.3; the risks added by the user's departures of 2026-10-09 are in 11.5).

AR-S-02. M§2's 22 objectives are covered by the loop table in section 4. M§87's goals have one owner each: decision quality (AI roles, Evidence Pack, grounding check), robust risk (`RiskEngine`, invariants, exchange constraints), continuous learning (`Learn`, `LabCtl`, `Promo`), statistical edge (E-01..E-07), reliable execution (`ExecEngine`, `OMS`, `Recon`), compounding (sizing function, RISK_PORTFOLIO.md).

## 2. Process model and trust boundaries (M§1, A§2, A§22, A§34, A§35)

Process table, identities, lifetimes: GL 1.1 (DECIDED, D-01, D-02).

```mermaid
flowchart LR
  subgraph Z0["Z0 external exchanges and provider backends"]
    EX["Binance USD-M"]
    PB["Provider backends"]
    NW["News and data"]
  end
  subgraph Z1["Z1 trusted Linux product services on CCR2116"]
    CORE["core: engines, services, AdminApi"]
    DB[("core.db, market.db")]
    VAULT["Approved Linux vaults (Q-SI3-1)"]
    DASH["dash"]
    CTL["ctl"]
    LAB["lab workers"]
  end
  subgraph Z2["Z2 isolated Linux brain/harness in trader-brain"]
    GW["harness: Gateway"]
    CLI["claude or codex CLI"]
    SHIM["shim, no secrets"]
  end
  OLL["Ollama"]
  CORE <-->|"B1 signed REST, streams"| EX
  CORE <-->|"B8 sole writer"| DB
  DASH -.->|"B8 read-only"| DB
  CORE --- VAULT
  CORE -->|"B2 episode bundle"| GW
  GW -->|"spawn, lockdown"| CLI
  CLI <-->|"stdio MCP"| SHIM
  SHIM -->|"B3 TOOL"| CORE
  CLI -->|"B5 CLI login"| PB
  GW -->|"B6 loopback"| OLL
  DASH -->|"B4 ADMIN"| CORE
  CTL -->|"B4 ADMIN"| CORE
  CORE -->|"B7 job"| LAB
  NW -->|"B9 untrusted"| CORE
```

| ID | Boundary | Gate | Never crosses |
|---|---|---|---|
| AR-B-01 | B1 `core` to Binance | keys only inside the approved Linux CORE/KeyManager and safe-box custody boundaries (Q-SI3-1 temporary CORE vault until SI9) | keys out; withdrawals, transfers (INV-15) |
| AR-B-02 | B2 `core` to `harness` | local IPC | secrets; absolute balances toward an external provider (D-28). User answer RD-Q-21 (default adopted 2026-10-09): only fractions of equity and R multiples go to Claude and ChatGPT; a LOCAL (Ollama) episode, which stays on 127.0.0.1 (B6), may see absolute equity |
| AR-B-03 | B3 `shim` to `core` (TOOL) | episode token: role, tools, budgets, expiry | resume, enable LIVE, class H writes, credentials (TC-13) |
| AR-B-04 | B4 `dash`, `ctl` to `core` (ADMIN) | the operator's authorized ADMIN identity only; loosening needs a second typed confirmation and no second factor exists (USER DEPARTURE 2026-10-09, RD-Q-19) | any AI path by design; under the historical same-identity L1 layout this separation is policy, not an OS boundary; current Linux custody/container requirements remain binding (11.5, AR-UR-01) |
| AR-B-05 | B5 CLI to provider backend | the CLI's own login (PRV-02) | tokens, API keys |
| AR-B-06 | B6 `harness` to Ollama | 127.0.0.1 only (OL-06) | non-loopback traffic |
| AR-B-07 | B7 `core` to `lab` | spawned job | keys, order authority |
| AR-B-08 | B8 `core` and DB | one writer, others read-only (DB-01) | writes from `dash`, `shim`, `harness` |
| AR-B-09 | B9 data sources to `core` | untrusted data (D-29). USER DEPARTURE 2026-10-09 (RD-Q-36): every listed source may be contacted, including the keyed ones (Coin Metrics, a FRED macro key); the user enters such a key locally through `ctl secret set`, it lives only in `Vault` and goes only to that source (PROPOSED; the `sec.target.*` names are an alignment request to SC) | control flow (INV-11); rumors and unverified news never trigger a trade (M§74); a key into any log, prompt or AI-visible text |

AR-C-01 Continuity on the Linux router (M§1, A§2). Three layers, none needs the AI: (1) a stop on the exchange for every verified-protected position (INV-01) survives router/container outage, crash and network loss, though it is not a guaranteed exit (BX-DC-07); (2) while `core` runs, `Guard`, `Recon` and Linux service-supervision restarts, and while the router runtime runs but `core` is dead, the sweep of `ctl watch` (EX-66: `core --emergency STOP` when the heartbeat is stale and the last known state was non-flat); (3) every start or resume re-derives state from the exchange and protects first, before any entry, and LIVE is never auto-resumed (D-15). Layer 1 does not cover the entry-to-stop window (EX-60, register EX 9.6): entry and stop are separate exchange calls, so a crash, container stop, router restart, network loss or exchange outage between the first fill and the accepted, verified stop leaves a real position with no exchange-side stop until `core` runs again (AR-FM-16). `protect.verify_deadline_ms` bounds the window only while `core`, the router and the network run. Until the armed stop of EX-63 is proven (EX-PRB-01) and enabled, the window is OPEN and the GO LIVE package says so (EX-65); no software path exists while the router is down or the required runtime containers are stopped. A§2's four conditions (runtime host, internet, AI session, exchange) map to AR-FM-13, 14, 02, 11, 01, and AR-FM-16 for the window. USER DEPARTURE 2026-10-09 (RD-Q-29, RD-Q-33): EX-PRB-01 was written to run on a demo account and the user allows no demo account anywhere, so the armed stop cannot be proven that way; it stays UNPROVEN, disabled and optional (RD-Q-33), and only supervised live use could show it clean (EX-RV-06). The user also allows resting limit entries from the start, which opens window W5 (AR-FM-16). The window is therefore OPEN in the first GO LIVE package, which prints it (EX-65); the new residual risk is stated in 11.5 (AR-UR-03, AR-UR-04).

AR-C-02 Code is the tool layer (A§34, A§35): data, indicators, risk arithmetic, execution, persistence, reconciliation, notification. It never picks a trade, side, exit reason or limit value.

AR-D-01 (PROPOSED). `core` runs one asyncio loop (ProactorEventLoop, VERIFIED RT S76), SQLite with one read-write connection per database file in one writer thread plus a read-only pool (AR-D-07), CPU-bound work in `lab`. Layers (domain, engines, services, adapters, app) import downwards only. Exchange specifics (M§18) live only under `adapters/`, behind `ExchangeAdapter` (data face, trade face, capability flags; EXECUTION.md). Binance USD-M first (UD-05); SPOT and `BybitAdapter` are interface commitments, not built (UD-13).

## 3. Event-driven services and the Bus (M§61, A§25, A§26)

| ID | Rule |
|---|---|
| AR-E-01 | Progress only by awaiting exchange pushes, TOOL/ADMIN calls, Bus events and `Timers` deadlines. `Timers` is one monotonic deadline heap with one waiting task serving scans, reviews, REST reads, keepalives, heartbeats and anchors. No module owns a sleep loop (M§61). |
| AR-E-02 | A wake needs a `C` event passing `Trigger` rules, a coarse `SCAN_DUE` or `MANAGE_DUE` (`trigger.scan_interval_s`, `trigger.manage_interval_s`, class H, MI-W1) or a P0 event (A§25, D-21). `Scheduler` coalesces (`episode.coalesce_ms`), prioritises P0..P4, drops events older than `episode.event_ttl_s`, enforces budgets. |
| AR-E-03 | At-least-once delivery, consumers idempotent by `event_id`. Events accelerate, timers and exchange reads guarantee: `Guard` and `Recon` also verify on their own timers (BX-CFG-11, `protect.verify_deadline_ms`), so a lost event delays a safety check and never removes it. |
| AR-E-04 | After RECOVERING, stale wakes are dropped and one `STATE_REFRESH` wake replaces the backlog (GL 1.3). Exchange-derived events are re-derived by `Recon`, never replayed from the outbox (INV-09). The Risk Engine verdict returns synchronously to the tool call; events only record it. |
| AR-E-05 | `SECURITY_EVENT` (GL 2.10, SC-14.1, SC-R05, adopted; severity, kind, refs) is DURABLE and wakes no AI: one transaction writes its `event_outbox` and `security_event` rows, then `Audit` and `Notify` consume it. While `core.db` is unwritable no event can be committed; a safety exit then proceeds through the `EmergencyJournal` (AR-DB-01, SC 9.2), `Notify` still sends its notification, and (PROPOSED) the event rows are written when the database is writable again. |

| Class | Events | Mechanism |
|---|---|---|
| EPHEMERAL | `MARKET_UPDATE` | latest-wins per symbol, throttled (`runtime.bus.ephemeral_throttle_ms` = 250), oldest dropped at `runtime.bus.queue_max_depth` = 10000 |
| DURABLE | all other GL 2.10 events | `event_outbox` row in `core.db` committed with the state change; dispatched after commit; per-consumer cursor, so lag reads the table and never drops; redelivered after restart; kept `runtime.bus.outbox_retention_d` = 30 |

Defaults: proposed default - to be calibrated by evidence. Producer and consumer lists per event: GL 2.10 (normative).

```mermaid
flowchart LR
  SRC["MarketData, Intel, OppEngine, Adapter streams"] -->|"market and exchange events"| BUS(("Bus"))
  BUS --> TRG["Trigger"]
  TRG -->|"WATCH_TRIGGERED, SCAN_DUE, MANAGE_DUE"| BUS
  BUS --> SCH["Scheduler"]
  SCH ==>|"episode bundle"| GW["Gateway"]
  GW -->|"AI_ANALYSIS_COMPLETED, EPISODE_FAILED"| BUS
  TG["ToolGateway"] -->|"DECISION_RECORDED, TRADE_INTENT_CREATED"| BUS
  BUS --> RK["RiskEngine"]
  RK -->|"TRADE_APPROVED, TRADE_REJECTED"| BUS
  BUS --> EXE["ExecEngine, OMS"]
  EXE -->|"ORDER_*, POSITION_*, PROTECTION_*, TRADE_COMPLETED"| BUS
  BUS --> OBS["Learn, Promo, ProvPerf, Sys, Guard, Recon, Notify, dash feed"]
```

AR-D-02 (PROPOSED). `dash` receives pushes through an `AdminApi` feed on the ADMIN channel, with read-only DB polling as fallback; the feed carries no secrets.

## 4. The final system loop on components and processes (M§86, A§45)

| ID | M§86 steps | Component (process core unless stated) | Code or AI |
|---|---|---|---|
| AR-L-01 | MARKET, MARKET DATA | `MarketData` over the `Adapter` data face | code |
| AR-L-02 | MARKET INTELLIGENCE, REGIME | `Intel`; MARKET_ANALYST and NEWS_ANALYST interpret (harness) | code, AI |
| AR-L-03 | OPPORTUNITY SCANNER | `OppEngine` candidates; a `SCAN_DUE` cycle lets the AI find what the scanner missed | code proposes, AI adds |
| AR-L-04 | BULL, BEAR, RISK, PORTFOLIO ANALYST | independent advisor episodes, Form A, one Evidence Pack hash (harness) | AI |
| AR-L-05 | CONSENSUS / DEBATE | `Scheduler` cycle plan (`ensemble_mode`); agreement is evidence, never a vote | AI plus arithmetic |
| AR-L-06 | FINAL DECISION | FINAL_DECISION, Form T, `Shim` to `ToolGateway` | AI |
| AR-L-07 | RISK ENGINE | `RiskEngine`, `Portfolio` apply the current `RiskLimitSet` to every intent | code |
| AR-L-08 | EXECUTION ENGINE, EXCHANGE | `ExecEngine`, `OMS`, `Adapter`: the only order path (INV-03) | code |
| AR-L-09 | POSITION MANAGER, EXIT MANAGEMENT | POSITION_MANAGER in MANAGE cycles; `Guard` backstop independent of the AI (M§23) | AI decides, code protects |
| AR-L-10 | TRADE COMPLETED, AUTOPSY | `OMS` event; TRADE_REVIEWER; `Learn` | code, AI |
| AR-L-11 | LEARNING, PATTERN DISCOVERY | `Learn` statistics; RESEARCH_ANALYST | code computes, AI interprets |
| AR-L-12 | LAB, BACKTEST, OUT-OF-SAMPLE | `LabCtl`, `LabWorker` (lab); deterministic specs only (D-12) | code |
| AR-L-13 | PAPER, VALIDATION, CHAMPION / CHALLENGER | `PaperBroker`; `Promo` applies the AI-authored policy to code-computed evidence | code |
| AR-L-14 | MEMORY, FUTURE DECISIONS | `Store`; `query_journal`, `get_lessons`, `get_playbook`; `Evidence` | code stores, AI reads |

AR-L-15. The fast ring (L-01..10) runs in seconds to hours; the slow ring (L-10..14) reaches it only through `Promo` and the audited governance tools (M§28, INV-13). RESEARCH_ANALYST cannot edit a limit; it may only `request_limit_review`, queueing a GOVERN cycle.

## 5. Modes and system states (M§53, M§54, M§55, A§21, A§41)

AR-M-01. Ladder = union of M§53 and A§21 (D-06, PROPOSED). Effective rung = min(stage, ceiling); the ceiling is SHADOW unless `live_authorized`. RUN starts OBSERVE and never enables LIVE (D-14); `live_authorized` is false after every restart (D-15); STOP LIVE lowers the ceiling, not the stage (D-16); the AI acts identically in every online book and is told the book (D-37). Only CONTROLLED_LIVE and FULL_LIVE touch real money. USER DEPARTURE 2026-10-09 (RD-Q-29 clarification): the user chose real money from the first run, with no staged allocation, a recorded departure from M§52, M§53, A§21 and the staged CONTROLLED_LIVE path of UD-17 item 6. Consequence kept in the design: the amount the user funds is the cap on loss. Unchanged by the user: the software live lock of AR-D-04 (RD-Q-03), GO LIVE and STOP LIVE as the human's two actions, withdrawals disabled and the emergency kill; the rule of exchange-side protection also stands, but its guarantee is weakened for offline fills and an unprovable armed stop (AR-UR-04, review finding DA-05). UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether the rung ladder (OBSERVE, PAPER, SHADOW under the policy gates) still precedes the first real order is not decided; this paragraph states neither choice (GL 0.2). The enumeration of rungs stays GL-owned and is not edited here.

| Rung | Trade Intents go to |
|---|---|
| BACKTEST | `LabWorker` fill model, Strategy Specs only, no AI |
| SIMULATION | `SimExchange` driving the real Risk, Execution, OMS, Recon code; scripted agent (M§78) |
| OBSERVE | recorded HYPOTHETICAL after a Risk Engine dry run; counterfactual |
| PAPER | `PaperBroker`, virtual account |
| SHADOW | `PaperBroker` with real account context, validated through the real adapter (symbol rules; `order/test` where its coverage is proven, G-RV-03); no order-creating or order-modifying request is sent (AR-P-13) |
| CONTROLLED_LIVE | real orders. USER DEPARTURE 2026-10-09 (RD-Q-29): no staged small allocation, so `promo.alloc.CONTROLLED_LIVE.cap_fraction` is not a first stage; the real-money bound is the current AI-authored `RiskLimitSet` and the funded capital. How the promotion keys express this is an alignment request to LR (Amendments, U-2); UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49) |
| FULL_LIVE | real orders per policy within the current limits |

```mermaid
stateDiagram-v2
  [*] --> LAB
  LAB --> OBSERVE: bootstrap only
  LAB --> PAPER: lab gate
  LAB --> REJECTED: lab gate failed
  OBSERVE --> PAPER: observe gate
  PAPER --> SHADOW: paper gate
  SHADOW --> CONTROLLED_LIVE: shadow gate and live authorized
  CONTROLLED_LIVE --> FULL_LIVE: live gate
  FULL_LIVE --> CONTROLLED_LIVE: demotion
  CONTROLLED_LIVE --> SHADOW: demotion
  SHADOW --> PAPER: demotion
  FULL_LIVE --> PAPER: severe demotion
  CONTROLLED_LIVE --> PAPER: severe demotion
  PAPER --> RETIRED: retire
  SHADOW --> RETIRED: retire
  CONTROLLED_LIVE --> RETIRED: retire
  FULL_LIVE --> RETIRED: retire
  RETIRED --> [*]
  REJECTED --> [*]
```

Stage lifecycle of a Strategy Version; gates are `promo.gate.*` (GL 1.7) applied by `Promo`; no upward skip (INV-13). USER DEPARTURE 2026-10-09 (RD-Q-29 clarification) removes the small-allocation stage only as far as the answers say. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether "real money from the first run" also removes the evidence gates before the first real order (observe, paper and shadow gate, INV-13, the GL 1.4 precondition "a version at SHADOW") is not decided; the earlier text of this paragraph said those gates "stay as written", which is no longer asserted (the question is open item U-1 in the Amendments; the two choices are in GL 0.2).

AR-M-02. System states (full transition table: GL 2.4). DEGRADED and HALTED take the same exits to HALTED, EMERGENCY and SHUTTING_DOWN as RUNNING.

```mermaid
stateDiagram-v2
  [*] --> STOPPED
  STOPPED --> STARTING: logon task or RUN
  STARTING --> RECOVERING: preflight passed
  STARTING --> HALTED: integrity failure
  RECOVERING --> RUNNING: reconciled and protected
  RECOVERING --> DEGRADED: reconciled with failure mode
  RECOVERING --> HALTED: unresolved mismatch
  RUNNING --> DEGRADED: failure mode raised
  DEGRADED --> RUNNING: failure modes cleared
  RUNNING --> RECOVERING: resync trigger
  DEGRADED --> RECOVERING: resync trigger
  RUNNING --> HALTED: critical inconsistency
  HALTED --> RECOVERING: resolution attempt
  RUNNING --> EMERGENCY: emergency control or Guard
  EMERGENCY --> RECOVERING: procedure complete
  RUNNING --> SHUTTING_DOWN: quit or OS shutdown
  SHUTTING_DOWN --> STOPPED: flushed
```

AR-M-03 Entry gate (GL 2.4, binding). A new entry needs: state RUNNING or DEGRADED; no global or symbol NTC; symbol TRADABLE; AAL AI_SINGLE or AI_FULL; a `RiskLimitSet`; for book LIVE, `live_authorized` and no STOP LIVE or EMERGENCY; no SELF_PAUSE. `Sys` evaluates it; `RiskEngine` and `ExecEngine` re-check, so no component is the only barrier. Pre-check (RK-80, adopted): before scheduling an ENTRY episode `Sys` also evaluates the gates G01-G09 of RISK_PORTFOLIO.md section 10, so no provider budget is spent while one holds; for G08 (daily, weekly, drawdown latches, RK-90) it reads the latch state from `RiskEngine` through a read-only query interface and never writes it. A latch is a `RISK.*` condition, not an `NTC.*` code, so the GL 2.4 formula is unchanged; `RiskEngine` re-evaluates G01-G07 and G09 at RK-S0b and G08 at RK-S3 (against the effective limits of RK-28). Entries only: protection, reduction, wind-down and MANAGE cycles are never blocked by a latch (RK-81).

AR-M-04 Fail-safe (M§55, INV-10). Every M§55 condition (stale data, invalid price, missing book, exchange inconsistency, reconciliation failure, abnormal latency, corrupt database, malformed AI response) maps to an `NTC.*` code; a risk calculation failure rejects the intent (`RISK.CALC_FAILURE`). All yield NO_TRADE, never a guess.

AR-M-05 Emergency (M§54). Emergency Stop and Close All are EMERGENCY variants STOP and CLOSE_ALL (entry orders cancelled by id, never blanket, BX-DC-09); Disable New Orders is STOP LIVE or the gate. With no provider READY the AAL is AI_NONE: no entries, `Guard` only, `ai_outage.position_policy` applies, no decision is invented (O-04). Confirmed by the user 2026-10-09 (RD-Q-14): the policy is HOLD_PROTECTED (hold under exchange-side protection) with an alert on the first missed management cycle; FLATTEN_AFTER stays an optional setting. With no off-PC alert (RD-Q-44) that alert reaches the user only at the PC. Safety exits run with an unwritable database or audit log under the INV-20 exemption of AR-DB-01.

AR-M-06 Setup context (DP-RV15, adopted; DP section 2). Not a ninth state: `core` stays in STARTING with class H `setup.complete=false` and the single-instance lock held. Allowed: `AdminApi`, `Vault` setup operations, `Config`, `Audit`, `ProvMgr` status probes, and `Store` once the database part of the preflight has passed (SQLite grade of AR-D-07, integrity, audit-chain tail). Forbidden: exchange connection and streams, `Trigger`, `Scheduler`, episodes and any order. The entry gate is closed because the state is neither RUNNING nor DEGRADED, and `live_authorized` is false. Exit: RUN sets `setup.complete=true`, the remaining preflight items (clock, power, network, configuration) and RUN steps 3 to 10 of GL 1.4 follow, and STARTING goes to RECOVERING as in AR-M-02. A database-guarding preflight failure in setup context still gives STARTING to HALTED. The state diagram is unchanged; whether the heartbeat is written in setup context so that `ctl watch` does not alarm is a DP decision (AR-RV-05).

## 6. Repository layout

Package names are placeholders (Q-AR-04).

```text
C:/Users/NSDAA/CRYPTO/
  docs/                   spec/, research/, evidence/ (Step 1b gate reports), GLOSSARY.md, the 11 architecture documents
  pyproject.toml  bootstrap.example.toml (paths, ports)
  requirements.lock  requirements-dev.lock   hash-pinned, wheels only; the second adds the test and lint tooling (AR-R-02)
  deps/                   per-process lock files (locks/), lock manifest, release ages: lock evidence (AR-R-02)
  config/settings/        defaults.export.toml: generated documentation of the registry defaults; the application never reads it (AR-R-02)
  AGENTS.md  CLAUDE.md    what every AI session reads first: the sync rules, where things live, the work board in docs/HANDOFF.md (2026-10-17; not product)
  scripts/                lock.py (resolve, merge and verify the locks), vp08_import_check.py, linux_gate.py with linux-runner.Dockerfile and linux_ledger.json (the Linux gate), sync_state.py with sync_hook.sh (the laptop, GitHub and router sync, 2026-10-17): project tooling (AR-R-02)
  deploy/                 router/: the linux/arm64 container image (Dockerfile, entrypoint, sshd_config) of the SSH box on the user's MikroTik router, and to_docker_archive.py (fallback archive layout); the program itself is not deployed yet
  src/trader_domain/      L0: ids, Decimal money, events, reason codes, schemas, state enums, table metadata
  src/trader/             process core
    store/ bus/ sys/      Store, migrations, audit chain; Bus, Timers; Sys, Power, preflight
    config/               Config: key registry, strict loader, bootstrap file, start posture, phase gate (AR-R-02)
    marketdata/ intel/    MarketData; Intel, OppEngine
    risk/ execution/ recon/ adapters/   RiskEngine, Portfolio; ExecEngine, OMS, Guard; Recon; base, binance, paper, sim
    agent/ tools/         Scheduler, Evidence, Budget, Router, ProvMgr, ProvPerf; ToolGateway
    learn/ admin/         Learn, LabCtl, Promo; AdminApi, Notify, Vault, Audit
  src/trader_harness/     Gateway, providers/{claude,chatgpt,gemini,local}, supervisor, Ollama bridge
  src/trader_shim/  src/trader_ctl/  src/trader_dash/  src/trader_lab/
  src/trader_safebox/     the SAFE BOX (signing layer and ceiling guard, own container trader-sbox, own lock deps/locks/safebox.lock): AR-R-02 (e)
  tests/{unit,contract,integration,sim,probes,security,soak,architecture}/    tools/ (probe runners, document checks)
```

AR-R-02 (review finding F5, 2026-10-09; Step 1b departures from the tree above, entered here so that the layout test checks the document and not a private list). (a) `Config` lives in its own package `src/trader/config/` and not in `sys/`: the schema, registry and loader are 13 modules with their own lifecycle and `Sys` (Phases 2 and 19) imports them; `sys/` is an empty placeholder until then. Package placement is the placeholder level of Q-AR-04 and changes no process boundary: `config` belongs to `core` (AR-R-01 applies unchanged). (b) Directories and files the first listing did not carry: `scripts/` (project tooling that is not a probe runner: `lock.py` generates and verifies the lock files offline, `vp08_import_check.py` is the VP-08 import report), `deps/` (the per-process locks of the groups `core`, `dash`, `shim`, `harness`, `ctl` and `lab`, `lock-manifest.json`, `release-ages.json`; the optional `ui-shell` lock left on 2026-10-15 with the `ui-shell` group), `config/settings/` (generated defaults, never a settings file: DP-05), `requirements-dev.lock` (the union lock with the tooling; `requirements.lock` stays the runtime union) and `tests/architecture/` (the boundary test of AR-P-01: import contracts, process boundaries, tripwires). `tools/` stays the home of probe runners and document checks and is empty in Step 1b (the first runners arrive with Phase 2). `tests/unit/scaffold/test_layout.py` reads this section and fails when the tree and this listing disagree.

AR-R-02 (c) (Phase 2 read side, 2026-10-09; placement departures, entered here so that the document and the tree agree). (1) The `HttpTransport` seam of AR-D-06, its two implementations, the read-request signer and the secret and scrubber types live in `src/trader/adapters/base/transport/`, not in `adapters/binance` as AR-D-06 words it: the interface knows no Binance path, `adapters/base` is where the skeleton named it, and `BinanceAdapter` only imports it (contract AR-D-06-SEAM; the scope tripwire allows sockets, TLS and `httpx2` in that package alone). (2) The exchange read models and the outcome taxonomy are `src/trader_domain/exchange_models.py` and `outcomes.py` (L0), because engines must consume them and AR-R-01-ENG forbids engines to import `trader.adapters`; the `ExchangeAdapter` Protocol stays in `trader.adapters.base`, so whether an engine may import it is still open (NOT_YET_ENFORCED "AR-R-01-ENG scope", Phase 5). (3) The Vault and the key and secret commands are `src/trader/admin/vault/`; the `exchange` commands are `src/trader/admin/ctl/` with the interim in-process entry `python -m trader.admin.ctl`, because `trader_ctl` may import neither `trader` (AR-R-01) nor a credential library (AR-B-01-NOCRED) and the AdminApi is Phase 5; the read-side preflight is `src/trader/sys/preflight/` (section 6 places the preflight in `Sys`). No `tools/` probe runner was written: the `ctl` commands are the runners of Phase 2. (4) The Step 1b scope tripwires were narrowed by exact, documented grants (`tests/architecture/rules/scope.py`, `PHASE_2_GRANTS`), not by widening a table.

AR-R-02 (d) (Phase 3 market data, read side only, 2026-10-11; placement departures, entered here so that the document and the tree agree). (1) The vocabulary and the ports of the market data layer are pure L0 modules of `src/trader_domain/` (`stream_seam.py` with the stream types, the `StreamTransport` and `StreamSession` Protocols and the control-frame encoder, `market_ports.py`, `market_models.py`, `contract_family.py`, `order_book.py`, `candles.py`, `market_quality.py`): no I/O, no clock read, so an engine can consume them without importing `trader.adapters` (AR-R-01-ENG). (2) `src/trader/marketdata/` (the hub: subscriptions, connection supervisor, local books, reconciler, candle keeper, `MarketSession`) imports `trader_domain` and itself only, never `trader.adapters`, `trader.admin`, `trader.config` or any other core package (contract AR-D-08-MD, indirect imports checked); it holds no default value: `MarketSettings` and `QualityPolicy` are filled by the composition root from the registry. (3) The Binance side is `src/trader/adapters/binance/` (`stream_names.py`, `parse_stream.py`, `market_endpoints.py`, `parse_market_rest.py`, `market_client.py`, all pure or over the existing read pipeline), the WebSocket implementation is `src/trader/adapters/base/transport/ws_transport.py`, the only module that imports `websockets` (contract AR-D-06-WS, one exact scope grant), and `src/trader/sys/marketcheck/` turns the facts of the hub into the PASS, WARN, FAIL, UNKNOWN report of Phase 2. (4) The ctl `market` group (`src/trader/admin/ctl/market*.py`) holds diagnostic clients that compose the same hub and print; the composition root `market_real_wiring.py` holds the two production stream host literals and imports the REST hosts from `real_wiring.py`. (5) The hub is a long-lived component with an idempotent async start and stop that the application supervisor owns; GO LIVE and STOP LIVE never start or stop it (user amendment of 2026-10-10, M§53, M§54). (6) The Phase 3 scope grants are three exact rows (`PHASE_3_GRANTS`): the `websockets` import and the two `wss` literals; the rule SCOPE-STREAM refuses the private side of the exchange in all of `src/` and has no grant.

AR-R-02 (e) (the SAFE BOX, task SI0 of .cache/si-design/PLAN.md, 2026-10-18; a new top-level package, entered here so that the document and the tree agree). `src/trader_safebox/` is the signing layer and the independent ceiling guard of the user's decisions "What 'isolated' means for the bot's own code" and "SAFE BOX" (docs/spec/readme-answers.md). It runs in its own container (trader-sbox) from its own venv, whose lock `deps/locks/safebox.lock` holds only `cryptography` (with `cffi` and `pycparser`) and `websockets`, copied with their hashes from `requirements.lock` (no resolution, no download). It imports no `trader*` package and no `trader*` package imports it (import contracts AR-SB-01 and AR-SB-02); outside it nothing imports `cryptography` or `smtplib` (AR-SB-03, with the legacy signer and vault of the core deferred until Phase 5 and LX L6 move them). Core codes against the L0 mirror `src/trader_domain/guard_wire.py`, kept equal to `trader_safebox.wire` by `tests/safebox/test_wire_parity.py`; the safe box's own tests are `tests/safebox/` (with its own `pytest.ini`) and the frozen core invariants `tests/invariants/`. E4 registers the new `trader.admin.audit` package as an exact source of AR-SB-03: it receives no signing or mail exception, and its Store-backed audit facade stays subject to the same ban.

AR-R-01. `trader_shim`, `trader_harness`, `trader_ctl`, `trader_dash`, `trader_lab` import `trader_domain` and third-party packages only, never `trader`; the shim runs in a smaller environment without `trader` (RT-R03). Engines never import `adapters/` (M§18). SQL lives in `store/` and in read-only `dash` queries. A CI test walks the import graph.

## 7. Technology stack (M§60, D-35, D-17)

Evidence: PyPI and python.org metadata read 2026-10-08 (RT section 12); "listed" = classifier or wheel tag seen. Nothing was installed in this step. Three read-only measurements were added on 2026-10-09: `python -I` printed the stdlib SQLite version of this PC's Python, the `PCbuild/get_externals.bat` of CPython's 3.14 branch and the sqlite.org pages `wal.html` and `download.html` were read, and the PyPI pages of `httpx2` and `apsw` were read. VP-08 installs and imports in Phase 1b. Package versions are pinned in one place only, DEPLOYMENT_DESKTOP.md section 2 (GL 4.1); this table names the choice and the evidence and never repeats a pin, so a bump touches one document. PIN MOVED 2026-10-09 per D2 (the user's release-age cooldown of 3 days): Pydantic, SQLAlchemy Core, FastAPI and PySide6 moved to older releases (7 transitive pins moved with them and 2 left the optional ui-shell lock; 11 moves and 2 departures in all); no pin is named in this table, so no row below changes, and the evidence cells below stay valid for the pinned versions (Pydantic 3.14 support since 2.12 is met by the pin; `docs/evidence/step-1b/pin-moves.md` lists every move). VP-08 passed for the pinned set on 2026-10-09.

| ID | Need | Choice (pin: DP section 2) | Evidence on CPython 3.14, tag | Fallback |
|---|---|---|---|---|
| AR-T-01 | Runtime | CPython 3.14.x (this PC: 3.14.6, measured), install manager, venv, hash-pinned wheels-only lock; asyncio | PKG-01, RT S76 VERIFIED; `--only-binary` spelling RV (VP-08) | embeddable package |
| AR-T-02 | Validation | Pydantic 2 | 3.14 support since 2.12 (release notes); wheels unseen (PKG-03) RV | newest resolvable |
| AR-T-03 | Persistence | stdlib `sqlite3`, SQLAlchemy Core, stdlib `json` for hashed payloads, Alembic if VP-08 passes | SQLAlchemy lists 3.14 (D-17) VERIFIED; install, Alembic RV (G-RV-01; the VP-08 install and import check passed for the pinned versions on 2026-10-09); RFC 8785 RV-14 | `sqlite3` behind repositories, numbered SQL scripts |
| AR-T-04 | SQLite release | stdlib engine; the preflight grades the measured release PASS, WARN or BLOCKER (AR-D-07) | Historical laptop measurement (2026-10-09, not the Linux product runtime): this PC reports 3.50.4 (`python -I`, CPython 3.14.6 built 2026-06-10) and CPython's 3.14 branch pins `sqlite-3.50.4.0` in `PCbuild/get_externals.bat`: both VERIFIED, read 2026-10-09. Fixed set: 3.51.3 or later, 3.50.7, 3.44.6 (DB-04, sqlite.org `wal.html` section 11, VERIFIED). Stock CPython 3.14 on Windows is therefore an affected release. RV-13 is closed for this PC and stays open for later 3.14.x builds. AR-VP-02 RAN 2026-10-09 (the one allowed download): a private runtime with the sqlite.org `sqlite3.dll` reports 3.53.4 and the Store grades it PASS; the project `.venv` and `C:/Python314` still report 3.50.4 (WARN); NOT adopted (`docs/evidence/step-1b/ar-vp02-result.md`) | WARN under the single-writer invariants (default); historical laptop-only routes to PASS (not current Linux deployment routes): private runtime with a hash-pinned `sqlite3.dll` (demonstrated on this PC, not adopted), or `apsw` (AR-D-07; measured earlier, not adopted) |
| AR-T-05 | HTTP, streams | `httpx2` behind the `HttpTransport` seam (AR-D-06); `websockets` | 3.14 classifiers (PKG-09, 07) VERIFIED. PyPI, read 2026-10-09: `httpx2` first release 2026-05-11, 18 releases to 2026-09-23, a continuation of httpx maintained by Pydantic Services Inc.: young and fast-moving | stdlib `http.client` implementation of the same seam (AR-D-06); `httpx2` stays the only third-party HTTP client (D-35) |
| AR-T-06 | Dashboard | FastAPI, Starlette (floor in DP), plain `uvicorn` | PKG-04..06 VERIFIED; historical Windows comparison only: uvloop on Windows unverified, no `standard` extra | Starlette alone |
| AR-T-07 | Shim | `mcp`, exact pin | SDK-01 VERIFIED; stdio dual-era behaviour RV (VP-01..03, 14). `mcp` 2.x requires `httpx2` (PKG-02), the reason `httpx2` is in the shim environment; that says nothing about its fitness for signed writes | `mcp` 1.x, or a hand-written stdio loop |
| AR-T-08 | Windows APIs (historical, withdrawn 2026-10-15) | no Linux runtime dependency; historical `pywin32` choice | cp314 wheel (PKG-12) VERIFIED | historical Windows-only `ctypes` fallback; not a product runtime path |
| AR-T-09 | Signing | `cryptography`; HMAC is stdlib. Trade key: self-generated Ed25519 with RSA as fallback (user answer RD-Q-28, default adopted 2026-10-09) | abi3 and cp314t wheels listed (PKG-13), install RV; whether `fapi` REST accepts Ed25519 is still to be probed by BX-PROBE-14, now a signed read on the production host with the user's own read-only key (AR-DEMO-02), because no demo host exists (RD-Q-29) | RSA; HMAC trade key needs a fixed IPv4 allowlist (BX finding 8) |
| AR-T-10 | Lab, tests | `numpy`, no pandas in core; `pytest`, `hypothesis` | numpy cp314 wheel (PKG-10) VERIFIED; pandas (PKG-11), pytest, hypothesis RV; DP section 2 held no pin for numpy, pytest, hypothesis or Alembic when this row was written (AR-A-06, CLOSED 2026-10-09: the row "Step 1b additions" of DP section 2 holds them) | stdlib `statistics`, `unittest` |
| AR-T-11 | Local model, portal | Ollama (router-side service); web portal, no native tray shell | OL-06 VERIFIED; historical withdrawn UI evidence: PySide6 classifier and abi3 wheel (D-03 extract), install RV | web dashboard is primary |

AR-T-08 amendment (2026-10-15): withdrawn. The user dropped Windows entirely (readme-answers "Windows dropped"; RULES-PRECEDENCE.md amendments of M§1 and M§56); `pywin32` left `pyproject.toml` and the locks in task L1 of the Linux port, and the Windows-only code it served is replaced by Linux code in tasks L2 to L7.

AR-T-11 amendment (2026-10-15): the PySide6 tray shell is dropped; the GUI toolkit follows the dashboard decision (RULES-PRECEDENCE.md, amendment of M§61), now a web portal served from the router container (readme-answers "Early portal page"); the `ui-shell` group and its lock left in task L1 of the Linux port. Ollama is unchanged.

Not used: `keyring` (CRED-04), Redis, Docker as a dependency, PySide6 as a product UI. Historical choice (D-03, M§60, GL Q-01; RD-Q-40/DEP-03, 2026-10-09): local web UI on 127.0.0.1, English then Arabic right-to-left, with a proposed optional shell from Phase 17. The 2026-10-15 amendment withdrew that shell; the current UI is the router-served web portal.

AR-D-06 (PROPOSED) `HttpTransport` seam for the exchange REST path. `BinanceAdapter` reaches HTTP only through a thin interface owned by `adapters/binance`: a request plus deadlines in, a response or a fault out. A fault names the phase reached (CONNECT: DNS, TCP or TLS before any request byte left; WRITE: some request bytes may have left; READ: request fully written, no complete response) and a class (TIMEOUT, RESET, PROTOCOL, TLS). EX-41 maps phase to outcome: CONNECT is NOT_SENT (inference), WRITE or READ on a state-changing call is INDETERMINATE (BX-ERR-02, BX-ERR-06). INV-08 therefore depends on this seam and not on the exception classes of a young library. Two implementations: `httpx2` (default) and stdlib `http.client` on a worker thread (fallback; adds no dependency; phase fidelity and adequacy at REST rates are RV, AR-RV-06). One contract suite runs against both on a loopback fault-injecting server: refused connect, drop after connect, drop mid-body, silence until timeout, reset after a full write, TLS failure, HTTP 4XX, 418, 429, 5XX with and without the "unknown" wording, 503 "Service Unavailable" (BX-ERR-01..06). The expected class of each case is fixed in the suite and never derived from the library under test. Hash-pinned lock (DP); a bump of `httpx2` or `websockets` is human-approved maintenance (SC section 11) and re-runs the suite. WebSocket streams are outside the seam: their close and error classes only trigger the REST resync of AR-FM-02, which re-derives state.

Amendment 2026-10-11 (Phase 3, AR-P-03): the PUBLIC market streams are now inside a seam of their own, `StreamTransport` / `StreamSession` in `trader_domain.stream_seam`: a target is an allow-listed origin plus a `StreamRoute` member (`PUBLIC` or `MARKET`; there is no free path, so `/private`, the order WebSocket API and the legacy `/ws` cannot be written), the only control messages are SUBSCRIBE, UNSUBSCRIBE and LIST_SUBSCRIPTIONS (at most 4 a second, 50 names a frame), and a failure is a `StreamFault` with a phase, a class and a reason. `websockets` is imported by `ws_transport.py` alone (contract AR-D-06-WS; a bump of the library is human-approved maintenance as for `httpx2`). The sentence above stays true for the PRIVATE stream (Phase 5): it will be a second access (`StreamAccess.PRIVATE`) with its own settings, scope grant and contract case, and its close and error classes then trigger the REST resync of AR-FM-02.

AR-D-07 (PROPOSED; amends GL 1.10 "Version" and DP-HC01) SQLite release grading. Facts (VERIFIED, `wal.html` section 11, read 2026-10-09): the WAL-reset bug is likely present in 3.7.0 through 3.51.2 and is fixed in 3.51.3, with backports 3.50.7 and 3.44.6; it affects only WAL databases with two or more connections open on one file, in separate threads or processes, that attempt to write or checkpoint at the same instant; the page calls it rare with serious consequences, unlikely in common use and not an emergency. Historical rationale from 2026-10-09: the laptop ran 3.50.4 (AR-T-04), and an unconditional refusal would leave RUN disabled there with no remedy, so the check was graded. This laptop measurement is not the Linux runtime's measured SQLite version. Design reading, an inference from that page and tested by AR-VP-01: the bug cannot be reached while exactly one connection per database file ever writes or checkpoints.

| ID | Single-writer invariant |
|---|---|
| SW-1 | Only `store/` opens `core.db` and `market.db` read-write: one connection per file, inside `core`, or inside `core --emergency`, which takes the same single-instance lock (D-01) |
| SW-2 | Every other opener (the `core` read pool, `dash`, `ctl`, `lab`) uses `mode=ro` plus `query_only` and never calls `wal_checkpoint`; the page names a "writable" connection as the one that can checkpoint (section 3.2), whether a read-only handle can change the main file is RV (AR-VP-01) |
| SW-3 | Backups and `VACUUM INTO` read the source through the writer connection or a read-only one, never a second read-write one |
| SW-4 | `shim`, `harness` and `lab` workers never open a database; `lab` returns hashed result files and `core` ingests them (LR-19) |
| SW-5 | Maintenance tools (`ctl restore`, migrations by hand) run only while `core` is stopped (RT 9.2) |

Enforcement: a CI test over every connection opener and the import graph; a start-time check of `core`'s own handles; a test that a read-write open from `dash` fails.

| Measured release | Invariants | Grade | Effect |
|---|---|---|---|
| 3.51.3 or later, 3.50.7 or later in the 3.50 line, 3.44.6 or later in the 3.44 line | not needed | PASS | RUN allowed |
| any other release | all verified at start | WARN `WAL_RESET_EXPOSURE` | RUN allowed; each start writes the measured version and the grade to `audit_log`; shown in DP-HC01 output, `ctl doctor` and the System page |
| any other release | any unverified or violated, or a second writer or checkpointer planned (several writers is the PostgreSQL trigger, AR-DB-02) | BLOCKER | STARTING to HALTED, no exchange writes (GL 2.4) |
| version unreadable | | BLOCKER | as above |

Routes to PASS without a design change, both RV: (b) a private runtime whose `sqlite3.dll` is replaced by the sqlite.org build (the download page lists `sqlite-dll-win-x64-*.zip` with a published SHA3-256, read 2026-10-09; fit with CPython's `_sqlite3` and the install-manager layout is untested, AR-VP-02); (a) `apsw` behind the repository interface (PyPI lists a cp314 win_amd64 wheel, version 3.53.4.0 of 2026-07-26; whether the wheel bundles SQLite, SQLAlchemy Core use and the authorizer and DBCONFIG calls are untested, AR-VP-03). The grade above is the default; Q-AR-06 asks whether PASS is required before GO LIVE. AR-VP-02 result (RAN 2026-10-09, `docs/evidence/step-1b/ar-vp02-result.md`): route (b) works on this PC. The official `sqlite-dll-win-x64-3530400.zip` (SQLite 3.53.4, 1,370,147 bytes) matched its published SHA3-256; a private runtime copied from the installed Python 3.14.6, with only `DLLs\sqlite3.dll` replaced, imports `sqlite3` 3.53.4 and the Store grades it PASS (`fixed_release` true, no label), with no change to Store code, `pyproject.toml` or any PyPI lock file, and the whole test suite passes on it (2463 passed, 1 skipped). Not tested: the embeddable package and the install-manager layouts, Smart App Control ON, WDAC or antivirus, mixed engine releases under stress. The DLL is unsigned and has other compile options than CPython's build. Route (b) is NOT adopted in Step 1b: adoption adds a project-owned runtime, one pin that is not a PyPI wheel (outside `scripts/lock.py`) and a runtime rebuild at each CPython update (README follow-up RD-Q-58). Route (a) was measured earlier (AR-VP-03) and is not adopted.

## 8. Database architecture (M§59, D-17)

Conventions: GL 0.5 and 1.10 (UTC `ts_utc_ns`, decimal strings, ULIDs, STRICT tables, foreign keys ON, one writer, backup API or `VACUUM INTO`). Two files: `core.db` (`synchronous=FULL`) and `market.db` (`synchronous=NORMAL`) with two table classes, REBUILDABLE and RECORDED (AR-S-14, AR-S-15); this refines GL 1.10 and D-17 ("rebuildable `market.db`") exactly as MI 12 and DP-13 do, pending Q-MI-4.

AR-DB-01. A state change, its `event_outbox` row and, for governance changes and order dispatch, its `audit_log` row commit in one transaction before the effect (INV-20, INV-07). The `order` row in state SENT is the write-ahead journal. Authority (the `RiskLimitSet`, `PromotionPolicy`, active set, `live_authorized` and the `sec.*` values) is read from `AuthorityState` in `core` memory at every evaluation; the rows below are durable records for restart, history and `dash`, never an input to an evaluation (SC-D09, SC-R09, adopted).

Exemption for safety exits (GL INV-20 and D-18, SC-D05, SC-R05, EX-R02, adopted; Q-SC-05 asks the user to confirm). A risk-reducing safety exit is never refused because `audit_log` or `core.db` cannot be written. Covered: EMERGENCY STOP and CLOSE_ALL steps, STOP LIVE cancels by id, `Guard` protective actions and emergency closes, `core --emergency` runs. Sink order (EX-15, EX-16): the `DbJournal` with `exec.journal.db_timeout_ms`, then the `EmergencyJournal` (SC 9.2: append-only JSON lines outside `core.db`, own hash chain, one fsynced record before the exchange call, the audit row embedded), which is the primary sink during an open EMERGENCY procedure and in `core --emergency`. It stands in for both the `audit_log` row and the `order` SENT row. If both durable sinks fail, a reduce-only or protective exit may use a memory-only `VolatileJournal` after a best-effort alert, a recorded exception to the durability wording of INV-07 (EX-19). `Audit` merges the journal into the chain (kind `EJ_REPLAY`, idempotent on file and `ej_seq`, EX-18) at every start before RECOVERING completes and when `NTC.AUDIT_UNWRITABLE` clears; fills, positions and protection are always re-derived from the exchange, never from the journal (INV-09). Never covered: entries, ADD, size-increasing REPLACE_ORDER, loosening MOVE_PROTECTION and every governance or class H change, which stay refused while audit is unwritable (INV-20). Residual: consumer SSDs may misreport sync (DB-10), and until merged and anchored the journal is tamper-evident only by its own chain (SC 9.2).

AR-D-03 (PROPOSED). Real and hypothetical results live in physically separate tables (INV-16). `trade_intent` holds intents of every book and carries `book`; `order`, `order_event`, `fill`, `protection_check`, `position`, `trade`, `trade_leg`, `account_snapshot` and `income` hold LIVE-book rows only (CHECK book = LIVE); PAPER and SHADOW live in `paper_*`; OBSERVE and NO_TRADE outcomes live in `cf_case` and `cf_mark`. Learning copies (`training_example`, `autopsy`, `memory_record`) are keyed by `(book, trade_id)`, and `Learn` exposes no query without a `book` argument, so no aggregate pools books (LR-03).

AR-DB-03 Registry rules (normative; GL 4.1 single-definition rule). (1) The rows below are the only definition of table names, files and their class; other documents define columns and semantics of their entities and cite the name. An entity written in CamelCase elsewhere (`MarketSnapshot`) is the snake_case table on its row; a new table is added here first and used afterwards. (2) Names are singular snake_case; prefixes `prov_` (AP), `cf_` (LR counterfactual ledger), `paper_` (`PaperBroker`). (3) Kinds: [A] insert-only (a correction is a new row or version; `audit_log` is also protected by trigger and authorizer, DB-05..DB-07); [M] mutable current state, each change also recorded in an [A] table or the audit chain; [D] derived and recomputable from [A] rows, not authoritative; [V] view. (4) Retention keys belong to the owner document (`intel.retention_d.<class>` for `market.db`). PROPOSED for `core.db`: only `detector_hit`, `opportunity` and `scan_result` rows are ever pruned, and never one referenced from an `ai_decision_log`, `cf_case`, `audit_log` or `promotion_record` row; every other `core.db` table is kept. (5) REBUILDABLE tables are refilled from REST or dumps and are not backed up; RECORDED tables cannot be rebuilt (sampled streams, rolling windows the exchange does not keep, what the system believed) and are backed up at every backup by an export through `Store` (DP section 9, DP-13).

| ID | Domain (M§59 item) | Tables, `core.db` unless noted | Entities and owner section |
|---|---|---|---|
| AR-S-11 | Settings and system state (users/settings; single user) | `config` [A], `config_current` [V], `phase_gate` [A], `schema_migrations` [A] (per-file in `core.db` and `paper.db`), `system_state_log` [A], `ntc_window` [A] | `config`: one row per key version, class-tagged, audited first (DP 6); class A keys such as `universe.active_set` (MI-D12) are rows here, while `risk_limit_set` and `promotion_policy` have their own [A] tables (AR-S-19, AR-S-20). `system_state_log`: states, ceiling, AAL. `ntc_window`: activation intervals of `NTC.*`, the source of `quality_flags` (LR 2) and of incident gates (DP 8.2). `phase_gate`: AR-P-00 results |
| AR-S-12 | Providers, episodes | `provider_registry` [M], `prov_state_log` [A], `prov_episode` [A], `prov_route_log` [A], `prov_budget_ledger` [A], `tool_call_log` [A] | AP 5, 9.2, 11 and PRV-13 (provider and model entries, probe results, `terms_checked_at`); TOOLS (`tcl_` rows with argument and result hashes, reconciled by `Gateway` against the CLI stream) |
| AR-S-13 | AI decisions, evidence | `cycle` [M], `advisor_output` [A], `ai_decision_log` [A], `watch` [M], `evidence_pack` [A] | `ai_decision_log` is the M§63 decision log (AG-12), written before the intent exists (INV-20); `evidence_pack`: immutable, hashed, the facts a decision saw |
| AR-S-14 | Raw market series, `market.db` REBUILDABLE | `candle` [M] (kind TRADE, MARK, INDEX, PREMIUM), `funding_rate` [M], `open_interest` [M] | MI 3.2, 5.1: refilled from REST and `data.binance.vision` dumps; mutable because a REST bar replaces a mismatching stream bar (MI-Q05) |
| AR-S-15 | Recorded market data, `market.db` RECORDED | `book_snapshot` [A], `liquidation_sample` [A], `agg_trade` [A], `crowd_ratio` [A], `context_series` [A], `exchange_info_snapshot` [A], `news_item` [A], `admission_record` [A], `market_snapshot_sample` [A] | MI 12 (book samples every `intel.snapshot.book_s`, liquidation SAMPLE, tape for A and Held), MI-F05, MI-F13, MI 10 `NewsItem`, MI-F14 admission samples, MI 12 kinds DETECTOR and PERIODIC; daily `exchangeInfo` for the point-in-time universe (LR 6.4). Rows an audit row cites as admission evidence are exempt from pruning. MI 12 is silent on where DETECTOR and PERIODIC snapshots live; volume decides `market.db` (AR-A-07) |
| AR-S-16 | Signals, opportunities, snapshots | `detector_hit` [A], `opportunity` [A], `scan_result` [A], `regime_state` [A], `market_snapshot` [A] | MI 6, 8, 9, 12. "Signal" never means Trade Intent (GL 0.6). `market_snapshot`: kinds DECISION and POSITION, compact hashed JSON, never pruned for size. `scan_result`: MI 9, written when nothing passes |
| AR-S-17 | Orders, fills (LIVE) | `trade_intent` [M], `dispatch` [M], `order` [M], `order_event` [A], `fill` [A], `protection_check` [A], `guard_job` [M] | EX 4, 8.1, 9; `order_event` is append-only REST, STREAM or RECON evidence; `fill` keyed `(symbol, exchange trade id)` (EX-31); `order` carries `journal_source` (DB or EMERGENCY, EX 2); `guard_job` is the EX-70 job record of `Guard` (BREACH_ACTION, DEMOTION_FLATTEN, OUTAGE_POLICY), not a `LabCtl` `job` |
| AR-S-18 | Positions, trades (LIVE) | `position` [M], `trade` [M], `trade_leg` [A], `account_snapshot` [A], `income` [A] | EX 4.3; `account_snapshot` carries fee tier and `commissionRate` (LR 6.4) |
| AR-S-19 | Risk | `risk_limit_set` [A], `risk_check` [A], `risk_reservation` [M], `risk_state` [M], `risk_event` [A], `portfolio_snapshot` [A], `scenario_set` [A], `risk_publication` [A] | RK 2, 6, 7, 11. `risk_publication`: E4/E11 complete versioned native financial decision state (receipts, request identity, H1 ledger, cash holds, context anchors and audit records), appended by the actual single Store writer before native publication; it restores no ephemeral clock/market producer or LIVE authority. `risk_check`: the verdict store (verdict, `inputs_hash`, `limit_set_version`). `risk_reservation`: RK-12, rebuilt from the exchange on restart. `risk_state`: HWMs, `f_cert`, latches, loss-event flags and lock pins (RK-28), rebuildable from the audit chain. E4 SQL materialization pairs the full canonical state with the latest sealed and audited R8 record of the same book/scope before one native validation; it writes a separate FULL SQL effect audit and keeps the original R8 record/head/status. The exact WLW-3 restore registration in `SqlRiskStore.save.write` is count 1; it grants no working-limit mutation or runtime authority. `risk_event`: `LIMIT_BREACHED`, `LIMIT_BREACH_CLEARED`, `LIMIT_LOCK_RELEASED`, `f_cert` steps |
| AR-S-20 | Strategies, promotion | `strategy` [M], `strategy_version` [A], `playbook` [A], `promotion_policy` [A], `stage_history` [A], `promotion_record` [A], `evidence_snapshot` [A], `demotion_pin` [A], `live_authorization` [A] | LR 7, 8.2, 8.5, 9. `stage_history` = `StageRecord`; `promotion_record` = `PromotionRecord` (`prm_`); `evidence_snapshot` = `EvidenceSnapshot` (`evs_`); `demotion_pin`: LR-44 pins; `promotion_policy` rows are `ppol_` versions; `live_authorization` is the `lva_` record (SC 7.2) |
| AR-S-21 | Backtests, paper trades | `job` [M], `backtest_run` [A], `backtest_trade` [A], `sim_run` [A]; `paper_order` [M], `paper_fill` [A], `paper_trade` [M] in separate `paper.db` | LR 6.4, LR-19 (core ingests the hashed result file); EX 11 (`PaperBroker`, PAPER and SHADOW) |
| AR-S-22 | Learning records, autopsies, missed opportunities | `training_example` [A], `autopsy` [A], `cf_case` [A], `cf_mark` [A], `pattern` [M], `memory_record` [A], `lesson` [M], `hypothesis` [M], `trial_ledger` [A], `report` [A] | LR 2 to 12. `training_example` is the A§27 journal; `autopsy` has one record shape with `outcome` WIN or LOSS and a `pass` column (two-pass, LR 3); `cf_case` (construction fixed at record time) and `cf_mark` (marks after the horizon) are the CF ledger of M§31 and M§32; `trial_ledger` is hash-chained and receives every run, failed ones included (LR 6.3) |
| AR-S-23 | AI performance | `outcome_label` [A], `prov_claim` [A], `prov_cell_stat` [D], `prov_pair_stat` [D], `prov_calibration_map` [D] | AP 9, 10 and LR 11.3. Labels come from code only (R-02): `Learn` writes `outcome_label` (`lbl_`), the source of a label (LR 11.3); `prov_claim` holds the prediction and confidences, and `ProvPerf` copies `label`, `correct` and `brier_term` into it together with the `outcome_label` id, so the copies are derived (AP 9.2). `prov_calibration_map`: AP-28, AP-29 |
| AR-S-24 | Audit logs, events | `event_outbox` [A], `event_cursor` [M], `audit_log` [A], `audit_anchor` [A] (per-file in `core.db` and `paper.db`), `security_event` [A], `notification_log` [A], `incident` [A], `reconciliation_run` [A], `recon_finding` [A], `quarantine` [M], `exchange_cursor` [M] | `audit_log`: hash chain, triggers and authorizer block UPDATE and DELETE inside `core` (SC 9.1); `event_cursor`: per-consumer cursor of AR-E-03; `reconciliation_run`: `ReconReport` (RC). E4 audit/outbox/cursor/anchor carry database and book identity: each database has its own gap-free audit sequence, chain and anchors; no global sequence or cross-file transaction is claimed |
| AR-S-25 | Not tables | `EmergencyJournal` (outside `core.db`, SC 9.2); EC, the two emergency-config slots `emergency.a.json` and `emergency.b.json` (RC-C02); audit-anchor files; JSON logs; `bootstrap.toml`; backups | Files are not rows: logs are never tables (DP 9); the `EmergencyJournal` and EC must work with `core.db` absent (RC-14) |
| AR-S-26 | Aliases | names used by the first AR draft or by an owner document, resolved to the rows above | `config_kv` and `config_history` are `config` and `config_current`; `runtime_log` is dropped (`system_state_log`, `ntc_window`, log files); `provider_state_log` is `prov_state_log`; `episode` is `prov_episode`; `routing_decision` is `prov_route_log`; `ai_task_outcome` is `outcome_label` plus `prov_claim`; `ai_cell_stat` is `prov_cell_stat` and `prov_pair_stat`; `calibration_bin` is `prov_calibration_map`; `decision` is `ai_decision_log`; `journal_entry` is `training_example`; `autopsy_loss` and `autopsy_win` are `autopsy`; `missed_opportunity` and `counterfactual` are `cf_case` and `cf_mark`; `AuditFallback` is the `EmergencyJournal` |

AR-DB-02 PostgreSQL path (M§59). Only on a concrete need: several writers or role-enforced append-only. Several writers also turn the SQLite grade of AR-D-07 on an affected release into BLOCKER. SQL stays behind repositories whose tests run on both dialects. Steps: stop `core`; export in dependency order; import; verify row counts, per-table hashes and a full audit-chain re-verification (canonical payload bytes stored unchanged); switch `db.url`; use a migration-owner role and a runtime role with INSERT and SELECT on append-only tables (DB-11 VERIFIED). SQLite works with Docker absent (RT-D14).

## 9. Roadmap: the 20 phases of M§84 (M§84, M§85, D-36)

AR-P-00. Sequential; a phase starts only with the user's explicit approval after the previous exit gate and runs Design, Implement, Test, Run, Validate, Document, Continue (M§85). Exit keys are `phase.<nn>.exit.<name>` (class H, never AI-reachable), plus `regression_green`, `docs_updated`, `user_approval` = true; results go to `phase_gate`. Values: proposed default - to be calibrated by evidence. Probe ids come from providers.md, binance.md, runtime.md.

AR-D-04 (PROPOSED; confirmed by the user 2026-10-09, RD-Q-03 "Yes", unchanged by any departure). `Sys` refuses GO LIVE, and live writes of `BinanceAdapter` stay disabled, until `phase_gate` holds passed rows for phases 1 to `phase.live_requires` = 19. With no demo account (RD-Q-29) the exit gates of phases 2 and 5 were re-expressed (AR-DEMO-01, AR-DEMO-02), and the CONTENT of those gates changed and is weaker (review finding DA-03, 2026-10-09): the six required probes of Phase 2 became three live read probes whose pass condition is a recorded answer (a NOT RUN of BX-PROBE-14 or BX-PROBE-15 does not pass unless a `user_approval` row names the waiver), and the pass keys of Phases 2 and 5 are SIM cases whose expected outcomes the same team writes from documentation. The rule of the lock (passed rows for phases 1 to `phase.live_requires` before GO LIVE) is unchanged; what a pass of Phases 2 and 5 proves is less than before. ANSWERED 2026-10-09 (README RD-Q-53, Step 1b closing answers): the user accepted this handling ("we said remove the demo, trading will be direct"), so AR-DEMO-01, AR-DEMO-02, AR-P-02 and AR-P-05 are DECIDED; they were PROPOSED until then (review finding DA-03). The facts the demo-based gates would have proven (the armed stop, the dead-man switch, client id reuse and the other order behaviours, key acceptance on a demo host) stay UNPROVEN and the GO LIVE package prints them (GL 1.4, line 7); the software live lock above stands.

AR-D-05 (PROPOSED). Phase 6 builds the shared harness (first consumer). Phase 8 adds the local model (M§84 has no phase for it) and keeps Gemini as an interface plus an honest DISABLED state (D-05, M§85; accepted by the user for v1 on 2026-10-09, RD-Q-24, DEP-04: PRB-12 is not requested). Phase 1 = 1a (the eleven documents) and 1b (skeleton, after approval of 1a). Step 1b was approved on 2026-10-09 (RD-Q-01) with the scope packages, hash-pinned lock file, configuration schema and the `Store` opener only: no trading, no provider sign-in, no exchange connection; the only download allowed is Python wheels from PyPI. Closing record 2026-10-09: Step 1b is BUILT and its verification passed as reported in `docs/evidence/step-1b/report.md`; it awaits the user's approval (exit key `user_approval`), and Phase 2 needs its own separate approval. The closing answers added two recorded exceptions to the download rule, both the user's: the one-off read of PyPI index metadata behind `deps/release-ages.json` (D1, ratified) and one download from sqlite.org for AR-VP-02 (allowed once); everything else to download stayed NOT RUN.

AR-DEMO-01 (USER DEPARTURE 2026-10-09, RD-Q-29; DECIDED 2026-10-09, README RD-Q-53 accepted by the user; the wording was PROPOSED until then). The user allows no Binance Demo Trading account anywhere (no demo key, no demo host, no demo contract test) and chose real money from the first run. Every exit gate or test that this document, EXECUTION.md or binance.md writes to run on a demo account is therefore re-expressed in one of three classes, fixed per item in AR-DEMO-02:

- SIM. A statement about OUR code (journal first, never resend, protect first, id minting, reconciliation, clock-error handling, transport faults) becomes a contract case in `SimExchange` and in the loopback fault-injecting server of AR-D-06. The scripted exchange behaviour is taken from the documented facts of binance.md; the expected outcome of each case is fixed in the suite and never derived from the code under test. A pass means the code handles the documented behaviour. It does not measure the exchange.
- LIVE_READ. A question that needs only public endpoints or signed reads with the user's own read-only key on the production host (no order, no position, no account write) stays a probe, run by the built program in Phase 2 after the user has entered the key locally (BX-PROBE-15 is already specified this way). Its pass condition is that the answer is recorded. With no key entered the item is NOT RUN, with the reason.
- NOT_APPLICABLE. A question about how the exchange behaves that only an order, a position, a trigger or a demo host can answer. It is not a gate. It stays REQUIRES_VERIFICATION, the conservative branch of each BX-DC rule that names the probe applies (for example BX-DC-08 cancel, place, verify; BX-DC-15 dead-man switch off), and the GO LIVE package lists it as UNPROVEN. Nothing is probed with real orders to close it.

AR-DEMO-02 (USER DEPARTURE 2026-10-09, RD-Q-29; the classification is DECIDED since the user accepted README RD-Q-53 on 2026-10-09: demo-based gates stop being gates, the facts they would prove stay UNPROVEN and are printed in the GO LIVE package, the software live lock of RD-Q-03 stays). What the acceptance covers and what it does not: a demo-based gate is now either a SIM case, a gate expressed with the simulator (it proves the code and not the exchange), or NOT_APPLICABLE, which is not a gate; the LIVE_READ rows are not demo-based and are unchanged, so BX-PROBE-14 and BX-PROBE-15 keep the recorded-answer rule of AR-P-02 (a waiver only by a `user_approval` row that names it, SC-T13), which is the consequence the question RD-Q-53 itself named when the user accepted it; if the user meant that these two probes also stop being gates, that is a one-row change to AR-P-02, EXECUTION EX-76 and SECURITY SC-T13 and needs the user's word. EXECUTION, the owner of how the probes are used, confirmed or changed the rows for BX-PROBE-16, BX-PROBE-18 and EX-PRB-01 on 2026-10-09 (EXECUTION RV preface; review finding DA-08), and the rows below carry that result. binance.md (BX) is a static research note with no confirmation process: for gating purposes this table REPLACES the demo wording of its section 16 (BX-PROBE-01 and the other demo probes) and of BX-DC-18, BX-DC-20, BX-PROBE-21, and binance.md now carries an Amendments note saying so (review finding DA-12).

| Item | Class | Re-expression |
|---|---|---|
| Demo-key contract tests (AR-P-02), the BX-DC-18 suite "run against demo at start-up and in CI" | SIM | The adapter-level contract suite runs on the loopback server in CI; unknown enum values are UNKNOWN, never success; at start-up only the read-only preflight BX-DC-13 runs, on the production host |
| BX-PROBE-01 (which demo hosts accept the demo key), BX-PROBE-21 (demo versus live differences) | NOT_APPLICABLE | They ask about a demo host that does not exist for this project |
| BX-PROBE-14 (Ed25519 on `fapi` REST; can a read-only key create a listenKey), BX-PROBE-15 (`apiRestrictions`) | LIVE_READ | Signed reads on the production host with the user's own read-only key; no order |
| BX-PROBE-12 (user-stream `events=` filter, listenKey across reconnects), BX-PROBE-22 (stream silence and rotation) | LIVE_READ (public routed streams; the user stream only when a listenKey can be created with a read-only key) plus SIM | The stream handler cases of AR-FM-02 and BX-DC-11 (disconnect, silence, `listenKeyExpired`, unconditional REST resync). Whether `ALGO_UPDATE` or `ACCOUNT_CONFIG_UPDATE` need explicit listing needs algo-order activity: NOT_APPLICABLE |
| BX-PROBE-16 (clock rules; confirmed by EXECUTION) | SIM plus NOT_APPLICABLE | The `-1021` handling of BX-DC-10 is a SIM case; "whether `-5028` guarantees no order" needs orders and is NOT_APPLICABLE |
| BX-PROBE-02, 03 (client-id reuse, `-2013` window) | SIM plus NOT_APPLICABLE | SIM: ids are minted by Core and never reused (BX-DC-03, EX-11); a timeout is queried, never resent (INV-08, BX-DC-02) |
| BX-PROBE-04 (`openOrders` and algo orders, cancel scope), BX-PROBE-06 (two protective orders on one position) | NOT_APPLICABLE; SIM for the handling | SIM: the three-way join with UNKNOWN on a failed query (BX-DC-06), cancel by id and never blanket (BX-DC-09), the replace-gap campaign with the cancel-place-verify branch of BX-DC-08 |
| BX-PROBE-09, 10 (`algoStatus` set, trigger path and `REJECTED`) | NOT_APPLICABLE; SIM for the handling | SIM: the escalation of BX-DC-07 on `REJECTED`, `EXPIRED` or `TRIGGERING` without progress |
| BX-PROBE-11, 13 (partial-fill final status, `n` per fill or cumulative) | NOT_APPLICABLE; SIM for the handling | SIM: a fill report assembled from stream fills and confirmed by REST `executedQty` and `userTrades` (BX-DC-04), commission asset carried (BX-DC-21) |
| BX-PROBE-05, 07, 08, 17, 19, 20 (no phase gate names them) | NOT_APPLICABLE | Each needs an order, a position or a seasoned demo account; the dead-man switch stays off (BX-DC-15) |
| BX-PROBE-18 (`order/test` coverage, G-RV-03) | NOT_APPLICABLE as a gate (confirmed by EXECUTION: it creates no order, so the missing demo account does not exclude it; it is optional and not a gate) | It needs the trade key, which Step 1b and Phase 2 do not handle: it may be run at the earliest in Phase 13 after the user has entered that key and the transport spy of AR-P-13 shows that the one request is exactly `POST /fapi/v1/order/test`. Until it has run, `order/test` coverage is UNPROVEN (BX-DC-17) and SHADOW validation relies on the local checks; AR-P-13 permits the one call |
| EX-PRB-01 (armed stop on a flat demo symbol, EX-63) | NOT_APPLICABLE | `preplaced_stop` stays UNPROVEN; `protect.preplace.enabled` is inert; the entry-protection window stays OPEN (AR-C-01, AR-FM-16); the PROVEN_DEMO value of EX-65 cannot be reached; LIVE_OBSERVED_CLEAN is a reserved value that no v1 code path sets (EXECUTION RV preface and EX-64 (d); review finding DA-08), so the window line reads OPEN in every v1 package |

| ID | Phase | Deliverables | Tests | Exit `<name>` = value |
|---|---|---|---|---|
| AR-P-01 | 1 Architecture, skeleton | 1a documents; 1b packages, lock file, configuration schema, helpers, `Store` opener with the single-writer guard (AR-D-07) | cross-check; VP-07 read as a measurement that is recorded and graded (AR-D-07), AR-VP-01, AR-VP-02 (it needed the sqlite.org DLL, a download that RD-Q-01 did not allow without a new explicit yes; NOT RUN until the user gave that yes in the closing answers of 2026-10-09; RAN 2026-10-09: PASS on a private runtime with SQLite 3.53.4, NOT adopted; the stock Python and the project `.venv` stay at SQLite 3.50.4, grade WARN; `docs/evidence/step-1b/ar-vp02-result.md`), VP-08; boundary test; single-writer test | `vp07_recorded`, `ar_vp01_pass`, `vp08_pass`, `boundary_test`, `single_writer_test` = true |
| AR-P-02 | 2 Exchange connectivity | `ExchangeAdapter`, `BinanceAdapter` read side, `HttpTransport` with both implementations (AR-D-06), `Vault`, graded SQLite preflight | DECIDED 2026-10-09: the user accepted README RD-Q-53 (the row was PROPOSED, review finding DA-03). USER DEPARTURE 2026-10-09 (RD-Q-29, no demo account): the demo-based gates are SIM cases or NOT_APPLICABLE and are no longer gates; the demo-key contract tests become the SIM contract suite of AR-DEMO-01; transport contract suite on both implementations; probes by class (AR-DEMO-02): BX-PROBE-12, 14, 15 and 22 LIVE_READ, BX-PROBE-16 SIM, BX-PROBE-01 and 21 NOT_APPLICABLE | `required_live_read_probes` = [BX-PROBE-12, 14, 15]: for BX-PROBE-14 (the Ed25519 trade-key type, RD-Q-28) and BX-PROBE-15 (`apiRestrictions`, the only automated withdrawal check) the answer must be recorded, and NOT RUN does not satisfy the key unless a `user_approval` row names the waiver of that probe; for BX-PROBE-12 the answer is recorded, or NOT RUN with the reason when no listenKey can be created (review finding DA-03); `required_sim_contracts` = all SIM cases of AR-DEMO-02 for this phase; `stream_soak_h` = 48 (public streams of the production host); `transport_contract_pass` = true |
| AR-P-03 | 3 Market data | `MarketData`, `market.db`, `Intel` v1 | recorded-diff replay; `pu` breaks; idempotent backfill | `undetected_book_desync` = 0; `soak_h` = 24 (void as a product rule since 2026-10-10: RULES-PRECEDENCE voids the soak requirements; `pu` breaks = 0 and the recorded-diff replay stay as the test of the property) |
| AR-P-04 | 4 Risk engine | `RiskEngine`, `Portfolio`, sizing, `RiskLimitSet` versions, `calculate_risk` | property tests: no violating intent approved; no size rise after losses (INV-05); no `bench.*` read (INV-17) | `invariants_green` = [INV-02, 05, 06, 17]; `property_cases` = 10000 |
| AR-P-05 | 5 OMS, reconciliation | `ExecEngine`, `OMS`, journal-first, three-way join, `Guard`, `Recon`, `SimExchange`, `Audit`, `EmergencyJournal` (AR-DB-01), minimal `AdminApi` and `Ctl` | M§78 crash test; crash at every journal state; emergency close with `core.db` full (RC-FT23); DECIDED 2026-10-09 (README RD-Q-53 accepted; the row was PROPOSED, review finding DA-03); USER DEPARTURE 2026-10-09 (RD-Q-29, no demo account): EX-PRB-01 (armed stop, EX-63) is NOT_APPLICABLE as a gate, so it can no longer decide that the window of AR-FM-16 closes, and BX-PROBE-02, 03, 04, 06, 09, 10, 11, 13 become `SimExchange` campaigns with fixed expected outcomes (AR-DEMO-02) | `duplicate_orders` = 0; `unprotected_after_recovery` = 0; `live_writes_enabled` = false; `required_sim_contracts` = all SIM cases of AR-DEMO-02 for this phase |
| AR-P-06 | 6 ChatGPT provider, shared harness | `Gateway`, Job Object supervisor, environment allow-list, init-report assertion, `Shim`, `ToolGateway`, Evidence Pack v1 | PRB-06, 08, 09, 18; stub-MCP lockdown probe; VP-02, 04, 14; injection fixtures | `lockdown_violations` = 0; `auth_soak_days` = 10 |
| AR-P-07 | 7 Claude provider | `providers/claude`; flag sets for Form A and T | PRB-01..07, 18; VP-01 | `lockdown_violations` = 0; `auth_soak_days` = 14 |
| AR-P-08 | 8 Gemini slot, local model | `providers/gemini` (DISABLED, M§4 text); `providers/local`, bridge, D-33 limits | PRB-14, 15, 16; AI_LOCAL_ONLY drops risk-increasing tools | `prb15_thresholds_met` = true; `gemini_enabled_without_prb12` = false (the user accepted Gemini DISABLED in v1 on 2026-10-09, RD-Q-24; PRB-12 is not requested, so the slot stays a stub) |
| AR-P-09 | 9 Routing, ensemble | `Router`, `Budget`, `ProvMgr`, AAL, ensemble modes, `ProvPerf` recording, first GOVERN cycle | AAL outage scenarios; no decision under AI_NONE; coalescing, TTL | `aal_scenarios_pass` = all; `invented_decisions` = 0 |
| AR-P-10 | 10 AI opportunity detection | Pure L0 scanning and predicates; Intel candidates; PlanBook, ArmingBook, TriggerEngine and FastLane under brain authority | OP0 pure-package contracts and PLN-1..10; deterministic ids, replay, fail-closed authority and risk checks | Full OP0-OP14 and V10 evidence required; Phase 11 and shared hardening remain separately tracked |
| AR-P-11 | 11 Position management | ExitEngine and ReviewDue; risk-reducing management, protection and wind-down | MANAGE validation, deterministic exit reasons, deadlines, replacement safety and held-position reviews | Full Phase 11 acceptance remains separate from Phase 10 package reservation |
| AR-P-12 | 12 Backtesting | `LabWorker`, Strategy Spec format, fill model | known answers; rerun hash; look-ahead probe; `LEAKY_REPLAY` excluded | `leakage_flags` = 0 |
| AR-P-13 | 13 Paper trading | `PaperBroker`; books OBSERVE, PAPER, SHADOW; separate tables (AR-D-03); SHADOW validation path (local checks, `order/test` where proven) | SHADOW creates no order. A transport spy at the HTTP layer (AR-D-06) over a scenario with `live_authorized` false and no real position or protection permits only `GET` reads, `POST`, `PUT` and `DELETE` on `/fapi/v1/listenKey` (BX-STR-01) and `POST /fapi/v1/order/test` (BX-ORD-10, counted apart), and fails on any other method and path: an allow-list, so a new order endpoint cannot slip through API drift (BX-DC-18). The test names the forbidden set: `POST` and `PUT /fapi/v1/order`, `POST /fapi/v1/batchOrders`, `POST /fapi/v1/algoOrder` (BX-RL-04) and the WebSocket API methods `order.place`, `order.modify`, `algoOrder.place` (BX-ENV-06). A second scenario with a real position (STOP LIVE wind-down, D-16) asserts every request outside the allow-list is a close or protective placement with a reduce-only or protective role (`red`, `cls`, `stp`, `tkp`, `trl`, `emg`, `bkp`, and `brc`, `dmt` of EX-11), or a cancel by id of our own order, and none has role `ent`, `add` or `rpl`. No `paper_*` path to real PnL | `shadow_order_creating_requests` = 0; `shadow_non_allowlisted_requests` = 0; `paper_soak_days` = 7 |
| AR-P-14 | 14 Learning engine | `Learn`: journal, autopsies, counterfactuals, patterns, reports, outcome labels, calibration | one autopsy per closed trade; INSUFFICIENT_DATA floor (E-06); no write path to live parameters (M§28) | `autopsy_coverage` = 1.0; `live_parameter_write_paths` = 0 |
| AR-P-15 | 15 Strategy Lab | `LabCtl`, lab tools, walk-forward, Monte Carlo, parameter stability, versions | pipeline refuses to skip a step; noise strategies fail gates | `required_steps` = [OOS, WALK_FORWARD, MONTE_CARLO, COSTS, REGIME_SPLIT, PARAM_STABILITY]; `noise_false_pass_fraction_max` = 0.05 |
| AR-P-16 | 16 Champion/Challenger | `Promo`, `PromotionPolicy` via GOVERN, vs-champion gate (M§37), rollback | stage skips fail (INV-13); `SYS.POLICY_INCOMPLETE` blocks; better return with worse drawdown not promoted | `stage_skips_succeeded` = 0 |
| AR-P-17 | 17 Dashboard | `Dash`, `AdminApi`, `Notify`, M§62 pages, GO LIVE and STOP LIVE UI (typed `LIVE TRADING CONFIRMATION` only; no second factor, USER DEPARTURE 2026-10-09, RD-Q-19). Local web UI in English with all strings in a catalogue so that an Arabic right-to-left locale can follow (RD-Q-40); no Arabic locale is built in this phase. No off-PC alert channel is required (RD-Q-44) | VP-10; XSS fixtures; `dash` writes refused | `vp10_pass` = true |
| AR-P-18 | 18 Security hardening | IPC ACLs, log scrubbing, audit anchors, GO LIVE package (with the L1 line and the other lines of 11.5), PRB-19 check. L2 and L3 are OPTIONAL hardening, no longer required for GO LIVE (USER DEPARTURE 2026-10-09, RD-Q-17/18/19 resolution: GO LIVE at the lowest isolation level L1, no second factor, no TOTP, no passkey) | VP-09 only when the user chooses L2 or L3; PRB-18; secret scan; audit tamper test | `vp09_level_passed` ≥ `sec.isolation.level`, which is vacuous at the default L1 (L1 is policy and has nothing to attest; PROPOSED reading, SC owns the key); `secrets_found` = 0 |
| AR-P-19 | 19 Crash recovery | resume protocol, `Power`, restart policy, restore drill, `ctl watch` | kill -9 at every journal state; VP-05, 06, 12; network cut; DB restore | `drill_pass_fraction` = 1.0; a pass unlocks GO LIVE (AR-D-04) |
| AR-P-20 | 20 Linux router deployment | Linux service deployment and update package, web wizard (M§79 as amended by RULES-PRECEDENCE.md), provider setup (M§80), configuration (M§81), notifications (M§82); all product runtime on CCR2116, no Windows installer | clean Linux deployment, upgrade keeps DB, removal | `clean_installs` = 3; `upgrade_preserves_data` = true |

## 10. Component failure-mode matrix (M§1, M§54, M§55, M§65, M§66)

Linux router/container-event view (power interruption, restart, network loss, login expiry): GL 1.9. Effects use GL 2.4 states and GL 2.12 codes.

| ID | Component | Failure | Detected by | Effect | Recovery |
|---|---|---|---|---|---|
| AR-FM-01 | `Adapter` REST | write times out, 503 "unknown", `-1006`, `-1007` (BX finding 4) | transport class | order UNKNOWN, symbol FROZEN, no resend (INV-08) | `Recon` queries by client id, open and algo orders, positions; unresolved after `recon.max_resolve_s`: HALTED |
| AR-FM-02 | `Adapter` user stream | disconnect, 24 h limit, `listenKeyExpired`, silence | `stream.silence_timeout_s` | STALE, RECOVERING | unconditional REST resync: no sequence numbers (BX-STR-04) |
| AR-FM-03 | `MarketData` | stale or invalid data, book desync | `data.max_age_ms`; `pu` check | symbol NTC | rebuild by the official procedure, capped (`book.max_resyncs_per_hour`) |
| AR-FM-04 | `ExecEngine` | dies between journal SENT and response | restart finds SENT | intents UNKNOWN, no new intent (BX-DC-02) | `Recon` resolves first |
| AR-FM-05 | `Guard` | protection missing or rejected at trigger (BX-ALG-02) | three-way join; `ALGO_UPDATE` REJECTED | OPEN_UNPROTECTED up to `protect.verify_deadline_ms` | re-place; else reduce-only close; EMERGENCY |
| AR-FM-06 | `RiskEngine` | calculation fault, no limit set | exception; `NTC.NO_LIMIT_SET` | `RISK.CALC_FAILURE`, no entry | the AI authors a limit set in GOVERN |
| AR-FM-07 | `Store`, `Audit` | corruption, disk full, `audit_log` unwritable, affected SQLite release with an unverified or violated single-writer invariant (AR-D-07), chain break | preflight grade, periodic verification | HALTED; entries and governance refused (INV-20); risk-reducing safety exits continue through the `EmergencyJournal` (AR-DB-01) | restore last verified backup; rebuild trading state from the exchange; merge the journal |
| AR-FM-08 | `Bus` | consumer lag, crash with undelivered events | cursors, outbox scan | observers delayed, safety unaffected (AR-E-03) | redelivery |
| AR-FM-09 | `Gateway`, CLI | hang, crash, SIGTERM exit 143 with unfinished turn (CLI-13), orphans | deadline, Job Object | FAULT or TIMEOUT; writes UNKNOWN_OUTCOME | kill the tree; reconcile before the next ENTRY cycle |
| AR-FM-10 | `Shim` | crash or write deadline | `runtime.shim.deadline_s.write` | `UNKNOWN_OUTCOME` plus `client_order_id`, no retry (TC-04) | the AI calls `get_order_status` |
| AR-FM-11 | `ProvMgr` | login expiry, exhaustion, terms change, Ollama off GPU | classifier, `terms_checked_at`, `size_vram` (OL-04) | NEEDS_LOGIN, EXHAUSTED, DISABLED; AAL recomputed; low classes dropped first, user reserve untouched (O-05) | user signs in; only the human re-enables |
| AR-FM-12 | `Gateway` | malformed, ungrounded or injected output | schema, grounding, allow-list | cycle ends NO_TRADE; security event | one repair attempt |
| AR-FM-13 | `Power` | router power interruption, container suspension/restart, battery/UPS condition where observed, clock skew; Linux time synchronization was lost | gap above `runtime.power.gap_detect_s`; offset against exchange time | STALE, RECOVERING; `NTC.POWER_ON_BATTERY`, `NTC.CLOCK_SKEW` | resume protocol (GL 1.9); the old laptop hold-awake/lid-close probe (PWR-01) is historical, not a Linux runtime mechanism |
| AR-FM-14 | `core` | crash, kill, reboot | Linux service supervision, `ctl watch` | STOPPED; exchange-side protection only | STARTING, RECOVERING; no LIVE resume (D-15) |
| AR-FM-15 | `Dash` | rebinding, CSRF, XSS from AI or news text | Host and Origin checks, CSP, second typed confirmation for loosening (no second factor, RD-Q-19) | request refused | VP-10; `dash` is keyless and read-only |
| AR-FM-16 | `ExecEngine`, `core`, Linux router (entry-to-stop window, EX 9.6 W2 to W5) | crash, kill, container stop, router restart, network loss or exchange outage between the first fill of an entry or ADD and an accepted, verified stop (EX-60, EX-TT-01..03); also a resting entry LIMIT filling while the router runtime is down (W5). USER DEPARTURE 2026-10-09 (RD-Q-33): resting limit entries are allowed from the start, so `exec.entry.resting_allowed` is set true by the user and W5 is OPEN; the default false written in EX-34 and EX 9.5 is for EX to align | a stale heartbeat while the router runtime runs but `core` is dead (`ctl watch`); nothing while the router runtime is stopped; after the restart the journal scan (RC-R03) and the three-way join (RC-R08) find a position whose protection is MISSING or UNKNOWN | a real position with no exchange-side stop for the length of the outage; the loss is bounded by the position's isolated margin and the funded capital, not by a stop (GL 1.5 items 3 and 4) | Armed stop when proven (EX-63): it rests on the exchange before the fill and closes W1 to W6. With no demo account (RD-Q-29) it cannot be proven on demo, so it stays UNPROVEN, disabled and optional (RD-Q-33) and the recovery below is the one in force. Otherwise protect-first at the next start (the stop is placed if its trigger is valid, INV-02, else a reduce-only close, INV-01, EX-TT-04) and, while the router runtime runs, the `ctl watch` sweep (EX-66). The window (first fill to `PROTECTION_VERIFIED`) is measured and reported, and the GO LIVE package carries the entry-protection window line (EX-65). Narrowed only by MARKET or marketable IOC entries when the AI chooses them (no longer enforced since RD-Q-33) and by the `protect.verify_deadline_ms` escalation. Bounded and escalated where software runs, not removed: no cover exists while the router is down or the required runtime containers are stopped, no attach-on-fill facility was found (EX-60, RV), and the dead-man switch is no remedy |

A `LabWorker` crash fails its job only; `Notify` falls back to a portal/browser notification plus a router-local file (D-38).

## 11. An AI-driven platform, not a bot with AI features (A§1, A§45, A§47, M§87)

### 11.1 Decision rights

| ID | Question | Decider | Constrained by |
|---|---|---|---|
| AR-AI-01 | Trade or NO_TRADE, symbol, direction, entry type, size as risk fraction, stop, exits | AI (FINAL_DECISION, POSITION_MANAGER) | the Risk Engine and gate may refuse, never originate; INV-01, 02, 04, 05 |
| AR-AI-02 | What to investigate, watches, when to look again | AI (Form T) | per-role tool allow-list |
| AR-AI-03 | Limits, promotion policy, universe, hypotheses, autopsies, lessons, proposals | AI (RISK_GOVERNOR, RESEARCH_ANALYST, TRADE_REVIEWER) | audited tools; the Risk Engine applies the current limit version (INV-06); `Promo` promotes on code-computed evidence (INV-13). USER DEPARTURE 2026-10-09 (RD-Q-37): the universe is every Binance USD-M crypto perpetual with status TRADING that passes fixed, code-owned eligibility gates (spread, depth, status, listing age); TradFi perpetuals, SETTLING symbols, quarterlies and non-USDT quotes are excluded unless the user says otherwise; the AI cannot loosen the gates. Procedural guardrails only on limits and policy, no numeric cap on the AI's authority (RD-Q-06, RD-Q-10) |
| AR-AI-04 | Wakes, order validity and transport, protection, reconciliation, evidence arithmetic | code | INV-01..INV-20 |
| AR-AI-05 | Capital, GO LIVE, STOP LIVE, emergency kill; withdrawals off, isolated margin, leverage brackets, symbol filters, exchange-side stops | human, exchange | exchange; `AdminApi` |

### 11.2 Structural tests

Phase 10 amendment K30: code rule plans exist, but are DISARMED by default and require valid, expiring authority issued by the brains. Removal: with every provider disabled no new authority is invented; arming expiry fails closed. Authorship: `OppEngine` output is advisory. The single `TriggerEngine` fire path turns a valid conditional plan or armed rule into an intent through PlanIntake, and every intent passes the Risk Engine. `FastLane` coordinates and never dispatches. Only the Execution Engine submits orders to an exchange (M§58). Structural enforcement: AR-P-10-INTEL and AR-P-10-PLANS keep both homes on their own package and L0 ports; AR-P-10-ROOT-ONLY admits composition only from `trader.sys.service`, with no ignored imports. Their fixtures and PLN-1..10 guards must pass before OP0 is accepted. Orchestration: in Form T the AI chooses tools, symbols, timeframes and watches, verifies exchange state after each action and may stop at NO_TRADE (A§5-A§7). Governance and learning: AI roles propose policy, universe, autopsies, lessons and strategies through scoped tools; human-owned hard limits remain authoritative and deterministic code evaluates and gates changes (M§10, M§25, M§38; RULES-PRECEDENCE).

### 11.3 Residual risk and honest limits (UD-17)

The AI that proposes a trade also authors the limits that bound it. A hallucination, an instruction injected through news or tool output, a provider-side model change or miscalibrated confidence can lead it to author limits or a promotion policy that allow a larger loss, or weaker evidence, than the user would accept; the Risk Engine will enforce them faithfully. The worst case is bounded only by what the AI does not control: funded capital, exchange constraints, exchange-side stops (not a guaranteed exit, BX-DC-07), withdrawals disabled, GO LIVE, STOP LIVE, the emergency kill. GOVERN-only changes, rationale and evidence references, versioning, notification, code-computed evidence and INV-01..INV-20 reduce the risk and do not remove it (D-09, GL 1.5). GL 1.5 items 6 and 7 (unattended use of consumer subscriptions, and provider usage rules on financial use that may not permit autonomous own-account trading, REQUIRES_VERIFICATION) are not repeated here; AP owns them in its rules register and the provider rules gate (AP-40). Limits of the claim: the AI is woken, not continuous (A§25); memory lives in the database (PRV-01); `OppEngine` candidates can anchor its attention, which `SCAN_DUE` scans and counterfactuals measure. Confirmed by the user 2026-10-09 (RD-Q-06, RD-Q-10): the guardrails on the AI-owned limits are procedural only (changes in dedicated GOVERN cycles with rationale and evidence; a loosening waits a short delay with notification); there is no numeric cap on the AI's authority and the optional per-step slew cap stays OFF. The risks added by the user's other departures of 2026-10-09 are in 11.5.

### 11.4 One opportunity from detection to autopsy

| ID | Step | Code or AI | Records |
|---|---|---|---|
| AR-TR-01 | A 15m candle closes; `Intel` updates the regime; `OppEngine` scores a breakout candidate (deterministic `opp_` id) | code | `detector_hit`, `opportunity` |
| AR-TR-02 | `Trigger` passes it; `Scheduler` coalesces, checks AAL and budget, opens an ENTRY cycle; `Evidence` freezes a hashed Evidence Pack | code | `cycle`, `evidence_pack`, `market_snapshot` (kind DECISION, MI 12) |
| AR-TR-03 | MARKET, BULL, BEAR analysts answer independently (different providers when two are READY), then RISK and PORTFOLIO analysts | AI, Form A | `prov_episode`, `advisor_output` |
| AR-TR-04 | FINAL_DECISION (Form T) investigates through tools, calls `calculate_risk`, answers the M§17 self-critique, decides NO_TRADE (counterfactual recorded) or ENTER_LONG with a protection block | AI | `ai_decision_log`, `tool_call_log`, `cf_case` (NO_TRADE) |
| AR-TR-05 | `submit_order` becomes a Trade Intent (`ti_`); the Risk Engine applies the current limit set, may clip | code | `trade_intent`, `risk_check` |
| AR-TR-06 | Order row SENT, audit and outbox rows commit, then the signed request goes out; a timeout means query, never resend | code | `order`, `audit_log` |
| AR-TR-07 | Fill confirmed by stream and REST; stop placed as an algo order; the three-way join verifies protection within `protect.verify_deadline_ms`; the AI receives exchange-verified state | code | `fill`, `protection_check` |
| AR-TR-08 | Fills, `MANAGE_DUE`, `REGIME_CHANGED` wake POSITION_MANAGER: hold, move protection, reduce or close with an exit reason; `Guard` backs it up | AI | `ai_decision_log` |
| AR-TR-09 | Stop, target or AI close; `Recon` confirms flat; `TRADE_COMPLETED` | code | `trade`, `trade_leg`, `market_snapshot` (kind POSITION, at open and close, MI 12) |
| AR-TR-10 | REVIEW cycle: autopsy (`loss_class`, causes); MFE, MAE, hypothetical R by code | AI, code | `autopsy`, `lesson` (candidate) |
| AR-TR-11 | Pattern statistics update (INSUFFICIENT_DATA below the floor); advisor outcomes labelled by code | code | `pattern`, `outcome_label`, `prov_claim` |
| AR-TR-12 | A RESEARCH cycle proposes; `LabWorker` tests the spec; `Promo` moves a version up only on evidence under the AI-authored policy; later ENTRY cycles read lessons and statistics | AI proposes, code evaluates | `strategy_version`, `evidence_snapshot`, `promotion_record`, `stage_history` |

Judgement steps: TR-03, 04, 08, 10, 12; every other step is deterministic. One trade cannot change live behaviour (M§28).

### 11.5 Residual risk added by the user's departures of 2026-10-09 (USER DEPARTURE, `spec/readme-answers.md`)

Each row names a safeguard the user removed or weakened and says plainly what is left. These are the user's decisions; the design records them and does not hide them. They add to 11.3 and to GL 1.5; none of them lifts the bound that holds in the worst case (funded capital, isolated margin, exchange constraints, withdrawals disabled, STOP LIVE, the emergency kill). Where a GO LIVE package line is named, DP-CT2 prints it.

| ID | Answer row | Safeguard removed or weakened | What is left, plainly |
|---|---|---|---|
| AR-UR-01 (historical Windows-era disclosure; platform superseded 2026-10-15) | RD-Q-17, RD-Q-18, RD-Q-19, and the resolution row "GO LIVE gate" | The second Windows user (L2) or WSL2 (L3) boundary with a passing attestation, TOTP, passkey, and the second factor on loosening | In the historical Windows L1 design, code running as the user's Windows account can read the exchange trade key held for `core` (no same-user secrecy exists on Windows: CRED-02, CRED-03, CRED-05) and can call the local admin API, including GO LIVE. With no isolation and no second factor nothing separates a malicious local program, or a compromised harness or provider CLI that runs as user A, from GO LIVE and from the exchange keys. GO LIVE is confirmed by the typed phrase LIVE TRADING CONFIRMATION only (M§77). The historical Windows package wording was (not a current Linux runtime requirement): "isolation level L1: code running as your Windows account can read the exchange trade key and can call GO LIVE; no second factor" |
| AR-UR-02 | RD-Q-29 clarification | The staged CONTROLLED_LIVE allocation: a first period of small real exposure in which defects can be found with little money | The first contact of this code with a real exchange is with real money, at the limits the AI authored. The amount the user funds is the cap on loss. The package prints: "real money from the first run, no staged allocation, code never ran against a real exchange" |
| AR-UR-03 | RD-Q-29 (no demo account anywhere) | Contract tests and the armed-stop proof against an exchange environment | The exit gates of phases 2 and 5 pass on SIM cases built from documented behaviour (AR-DEMO-01), not on a measurement. Exchange behaviours classed NOT_APPLICABLE in AR-DEMO-02 stay UNPROVEN until live use shows them (the user accepted this on 2026-10-09, README RD-Q-53), the GO LIVE package lists them (GL 1.4, line 7), and the conservative default branches apply meanwhile. Documentation can differ from the exchange (BX-DC-18 lists drift in the last twelve months). The software live lock (AR-D-04) is not weakened, so the phase gates 1 to 19 still decide when GO LIVE can open |
| AR-UR-04 | RD-Q-33 | The rule that no entry rests on the exchange while the router runtime may be offline (EX-34) | A resting limit can fill while the router is down, the required containers are stopped or the network is offline, before any stop exists; the position then has no exchange-side stop until `core` runs again (AR-FM-16, W5). The loss is bounded by the position's isolated margin and the funded capital, not by a stop. The entry-to-stop window is printed in the package (EX-65); the armed stop stays optional until proven, and it cannot be proven on demo (AR-UR-03) |
| AR-UR-05 | RD-Q-44 | The verified off-PC alert channel before GO LIVE | HALTED, `core` down, AI_NONE with positions open and `PROTECTION_MISSING` are seen only when the user is at the PC. Silence is never evidence of health. STOP LIVE and the emergency controls exist only at the PC; the exchange's own app is the only remote path. The package prints this line |
| AR-UR-06 | RD-Q-22, RD-Q-23, RD-Q-25 | Waiting for a vendor's written reply (and a second factor on the acceptance) before the first scheduled episode | Anthropic or OpenAI may limit or suspend the account while positions are open; for Claude it is the account that also builds this software (RD-Q-23). The acceptance records the user's risk decision; it does not make the use permitted. "No per-decision human review exists in this design" (RG-03) stays in the package. Kept: a vendor's written no disables that provider and no acceptance overrides it; for Codex an acceptance is refused while OpenAI's terms are unread (AP-40) |
| AR-UR-07 | RD-Q-37 | The short monitored list proposed as the README default | A larger universe includes less liquid and newer symbols, bounded only by the fixed code-owned gates the AI cannot loosen. Stream and rate-limit load grows with the symbol count (a sizing question for MI and BX that the answers do not settle) |
| AR-UR-08 | RD-Q-24 | The third provider family | At most two external families are READY, so family separation (AP-39) has one alternative at most and an outage of one family leaves a single family (AP-A5) |
| AR-UR-09 | RD-Q-36 | none removed | More sources of untrusted text reach the Evidence Pack, which widens the prompt-injection surface (INV-11, D-29). Keys for keyed sources live only in `Vault`; rumors and unverified news never trigger a trade (M§74) |

Unchanged by the user and still in force: the software live lock until phase gates 1 to 19 pass (RD-Q-03), AI-owned limits with procedural guardrails (RD-Q-06, RD-Q-10), withdrawals disabled, STOP LIVE and the emergency kill, HOLD_PROTECTED with no AI (RD-Q-14), and the RULE of exchange-side protection (its guarantee is weakened for offline fills by RD-Q-33 and for the unprovable armed stop by RD-Q-29: AR-UR-03, AR-UR-04, review finding DA-05), real entries only on AC power (RD-Q-42), money data to external providers only as fractions of equity and R multiples (RD-Q-21), the same Claude account (RD-Q-23) and the other recommended defaults of the README.

## Spec coverage

| M§ | A§ | Section |
|---|---|---|
| 1 | 2, 22 | 1, 2 (AR-C-01), 10 (AR-FM-13, 14, 16) |
| 2, 87 | 47 | 1, 4, 11 |
| 18 (adapter boundary) | 30 | 2 (AR-D-01), 6 (AR-R-01), 7 (AR-D-06 transport seam); interface in EXECUTION.md |
| 24 (owner EX) | 18 | 2 (AR-C-01), 10 (AR-FM-16) |
| 53 | 21 | 5 (AR-M-01) |
| 54, 55 | 41 | 5 (AR-M-03..06), 10 |
| 59 | | 8 (AR-S-11..26, AR-DB-01..03, AR-D-03) |
| 60 | | 7 (AR-T-01..11, AR-D-06, AR-D-07); pins and installer in DEPLOYMENT_DESKTOP.md |
| 61 | 25, 26 | 3 (AR-E-01..05) |
| 63, 64 (owners AG, SC) | 27, 44 | 8 (AR-S-13, AR-S-24, AR-DB-01 exemption) |
| 31, 32, 47, 74 (owners LR, MI) | 27 | 8 (AR-S-15, AR-S-22) |
| 76 (owner EX) | | 9 (AR-P-13) |
| 84, 85 | 46 | 9 (AR-P-00..20) |
| 86 | 45 | 4 (AR-L-01..15), 11.4 |
| 10, 25, 38 (UD-17 departure) | 19 | 11.3; detail in SECURITY.md, RISK_PORTFOLIO.md |
| 52, 53, 57, 77, 82 (user departures of 2026-10-09) | 21 | 5 (AR-M-01), 9 (AR-DEMO-01, AR-DEMO-02, AR-P-02, 05, 18), 10 (AR-FM-16), 11.5 (AR-UR-01..09) |
| | 1, 34, 35 | 2 (AR-C-02), 11 |

## Assumptions and REQUIRES_VERIFICATION

| ID | Item | Closes by |
|---|---|---|
| AR-A-01 | Scope conflict: the task names M§18, M§60, A§22 as primary here and omits M§54, M§55, A§21, A§25, A§26, A§41, A§46, which GL 4.2 and 4.3 assign to AR. All are covered; EX (M§18) and DP (M§60, A§22) keep the detail. GL wins | lead architect |
| AR-A-02 | Package names, the MCP server name `trader` and the data directory `<app>` are placeholders | Q-AR-04 |
| AR-A-03 | Package evidence is metadata read on 2026-10-08; nothing was installed. The only runtime reading is the stdlib SQLite version of this PC (3.50.4, read 2026-10-09 with `python -I`). No throughput or latency figure is asserted | VP-08, Phase 3 and 5 soaks |
| AR-A-04 | GL D-02, D-03, D-06, D-24 are PROPOSED and carried unchanged | GL Q-01, Q-02, Q-10 |
| AR-A-05 | Registry names (section 8): AR adopts the names the owner documents already use (AP `prov_*`, AG `ai_decision_log`, DP `config`, RK `risk_state`, MI and LR entities in snake_case). Where an owner gave no name, the name here is proposed and the owner adopts it: `prov_budget_ledger`, `prov_calibration_map`, `demotion_pin`, `ntc_window`, `system_state_log`, `event_cursor`, `crowd_ratio`, `context_series`, `exchange_info_snapshot`, `agg_trade`, `trial_ledger`, `config_current`. The other documents were revised in parallel on 2026-10-09; the registry was compared with them at the end of this pass and AR-S-26 resolves every earlier alias, but a later rename in any owner document must be added to the registry first | lead architect, final cross-check |
| AR-A-06 | CLOSED 2026-10-09 (Step 1b verification pass): DP section 2 now holds the pins of numpy, `pytest`, `hypothesis`, Alembic and the other Step 1b tools in its row "Step 1b additions", and `tests/unit/scaffold/test_lock.py` compares them with the lock. The earlier note followed: DP section 2 pins no version for numpy, `pytest`, `hypothesis` or Alembic (AR-T-03, AR-T-10), so the single pin location is incomplete there | DP |
| AR-A-07 | MI 12 does not say where the DETECTOR and PERIODIC snapshots live; AR puts them in `market.db` RECORDED (`market_snapshot_sample`) because of volume, and keeps DECISION and POSITION in `core.db` (`market_snapshot`). `market.db` carrying two classes is Q-MI-4's recommended default and DP-13 follows it | MI, Q-MI-4 |
| AR-A-08 | CLOSED 2026-10-09 (review finding DA-04): GL D-17 and 1.10 now carry the two-class wording of AR-DB-03 rule 5 (RD-Q-38, default adopted), and DP-13 is DECIDED. The earlier note followed: GL D-17 and 1.10 still say "rebuildable `market.db`" (two classes since MI 12, DP-13, Q-MI-4). GL INV-20, D-18 and the `EmergencyJournal` component already carry the safety-exit exemption (read 2026-10-09 during this pass). This pass amended only the SQLite "Version" row of GL 1.10 (AR-D-07). DP-HC01 in DP is still an unconditional BLOCKER and must follow AR-D-07 (PT-05, owner DP); GL 2.13 does not yet list the roles `brc` and `dmt` of EX-11. The GL 2.3 SHADOW row and EX 11 say "nothing is sent"; AR reads that as "no order is created or modified on the exchange" because `order/test` is a signed POST that those same documents rely on (AR-P-13 permits exactly that one call); the owners should align the wording | lead architect, DP |
| AR-A-09 | MI-U9 and A-MI-06 ask ARCHITECTURE for an event name for the notification of an active-set change. GL 2.10 has none (only `LIMITS_CHANGED`, `POLICY_CHANGED`); this review round does not decide it, so until the lead adds one the change is an `audit_log` row plus a `Notify` message, as MI assumes | lead architect, SC, MI |
| AR-RV-01 | Historical laptop install/import record (2026-10-09; current Linux evidence is separate): Pydantic, SQLAlchemy, `cryptography`, Alembic, `pytest`, `hypothesis` install and import on 3.14.6 wheels-only (G-RV-01). RV-13 is closed for this PC by measurement (3.50.4, an affected release) and stays open for later 3.14.x builds; VP-07 as written in RT (pass only on a fixed release) is read here as a recorded and graded measurement. PIN MOVED 2026-10-09 per D2: the pinned versions are Pydantic 2.13.5 and SQLAlchemy 2.1.3 (DP section 2); the VP-08 install and import check passed for them on 3.14.6 on 2026-10-09 (clean venv per lock, `docs/evidence/step-1b/vp08-d2/`) | VP-08, VP-07 |
| AR-RV-02 | MCP stdio dual-era behaviour with each CLI (G-RV-06) | VP-01..03, VP-14 |
| AR-RV-03 | Linux router/container restart, clock-gap and recovery behavior; old laptop Modern Standby (G-RV-09), Task Scheduler and Credential Manager under `InteractiveToken` (G-RV-08) are superseded historical targets, not Windows runtime requirements; `order/test` coverage for SHADOW (G-RV-03; the AR-P-13 test does not depend on it, it only permits the call) | VP-05, VP-12; BX-PROBE-18 is not a gate and is optional (it needs the trade key, earliest Phase 13: AR-DEMO-02), so `order/test` coverage stays unproven until it has run |
| AR-RV-04 | `AdminApi` feed for `dash` (AR-D-02): transport and IPC type | SECURITY.md, Phase 17 |
| AR-RV-05 | Setup context (AR-M-06): whether the heartbeat is written there so that `ctl watch` stays quiet; order of the database part of the preflight before `Store` opens | DP, Phase 2 |
| AR-RV-06 | stdlib `http.client` as the fallback of the `HttpTransport` seam: it separates the CONNECT, WRITE and READ phases as EX-41 needs, and suffices at REST rates (no figure asserted); the loopback fault-injecting server reproduces the BX-ERR cases | Phase 2 contract suite |
| AR-RV-07 | Historical 2026-10-09 host experiments (not current Linux deployment routes): AR-VP-01: a `mode=ro` plus `query_only` connection on a WAL database cannot checkpoint or change the main file (hash before and after a `wal_checkpoint` attempt), and still reads while the writer commits (the read-only conditions of `wal.html` section 5); sqlite.org names a "writable" connection for checkpoints (section 3.2) and does not say more, so SW-2 rests on this probe. AR-VP-02: private runtime with the sqlite.org `sqlite3.dll` (SHA3-256 checked, `import sqlite3`, WAL, STRICT, authorizer, `setconfig`, SQLAlchemy Core smoke test; install-manager layout against the embeddable package). AR-VP-03: `apsw` route (does the cp314 wheel bundle SQLite, which version, authorizer and DBCONFIG calls, SQLAlchemy Core through its DB-API module) | Phase 1b. STATUS 2026-10-09: AR-VP-01 PASSED. AR-VP-02 RAN after the user's one allowed download: every listed condition held on a private runtime (SHA3-256 equal to the published value, `import sqlite3` 3.53.4, WAL, STRICT, authorizer, `setconfig`, SQLAlchemy Core 2.1.3 smoke test), the Store graded PASS, and the "install-manager layout against the embeddable package" part is NOT RUN (a second download; this PC has the traditional installer layout), so AR-VP-02 is PASSED for the layout tested and not for the embeddable or install-manager layouts. AR-VP-03 was measured earlier and is not adopted. `docs/evidence/step-1b/ar-vp02-result.md`, `ar-vp-experiments.md` |

## Open questions for the user

GL Q-01..Q-10 are not repeated. Status 2026-10-09 (`spec/readme-answers.md`): Q-AR-01 and Q-AR-02 answered by RD-Q-02 (recommended default), Q-AR-03 by RD-Q-03 ("Yes", stated explicitly by the user), Q-AR-04 by RD-Q-05 (default), Q-AR-05 by RD-Q-04 (default), Q-AR-06 by RD-Q-47 (default) with the limit of RD-Q-01: AR-VP-02 needed a download that Step 1b did not allow without a new explicit yes. Closing answers 2026-10-09: the user gave that yes for this one download; AR-VP-02 RAN and PASSED on a private runtime (grade PASS there, WARN on the stock Python and the `.venv`). The default's branch "if it passes, adopt it and require PASS before Phase 19 unlocks GO LIVE" is therefore reached; adoption is NOT done in Step 1b (see AR-D-07) and is asked in English as README RD-Q-58; the requirement "PASS before Phase 19 unlocks GO LIVE" stands as the default the user accepted and is Phase 19 work, not enforced by any Step 1b code. The text below is the question as asked.

| ID | Question | Recommended default |
|---|---|---|
| Q-AR-01 | Keep M§84's order (ChatGPT provider Phase 6, Claude Phase 7) or build Claude first as the runtime research suggests (RT OQ-09)? | Keep the order; the shared harness is proven first against a stub MCP server (PRB-03 shape); swap only if PRB-08 blocks Codex |
| Q-AR-02 | Put the local model in Phase 8 beside the Gemini slot, since M§84 has no phase for it (AR-D-05)? | Yes |
| Q-AR-03 | Software-enforced live lock: GO LIVE and live writes stay refused until the build's own `phase_gate` rows 1 to 19 exist (AR-D-04)? | Yes |
| Q-AR-04 | Product name for packages, data directory and MCP server? | Keep placeholders until Phase 20 |
| Q-AR-05 | Exit gates contain soaks (OBSERVE 7 days, PAPER 7 days, sign-in 10 and 14 days) that lengthen the calendar. Accept? | Accept; shorten a soak only with a recorded reason |
| Q-AR-06 | This PC's Python bundles SQLite 3.50.4, an affected release (AR-T-04). Run on it as grade WARN, with the single-writer invariants enforced and tested (AR-D-07), or require grade PASS (a private runtime with a fixed `sqlite3.dll`, or `apsw`) before GO LIVE unlocks? GL 1.10 and DP-HC01 said refuse to start, which would leave RUN disabled here | WARN through Phases 1 to 18. In Phase 1b try AR-VP-02; if it passes, adopt it and require PASS before Phase 19 unlocks GO LIVE; if it fails, keep WARN and show it on the System page. STATUS 2026-10-09: AR-VP-02 passed; adoption open (README RD-Q-58) |

## Amendments 2026-10-09 (alignment to the user's recorded answers)

Source: `spec/readme-answers.md` (the user's answers of 2026-10-09; "accept the recommended default" applies to every README question not listed there). This was an alignment pass, not a redesign: each changed passage is labelled USER DEPARTURE 2026-10-09 or names the answer row, and every non-negotiable the user did not change was kept. Format: answer row -> section changed.

| Answer row | Section changed | Change |
|---|---|---|
| RD-Q-01 | 9 (AR-D-05, AR-P-01), Open questions | Step 1b scope recorded (packages, lock file, configuration schema, `Store` opener; PyPI wheels are the only download); AR-VP-02 marked NOT RUN in Step 1b because it needs the sqlite.org DLL; status of Q-AR-01..06 |
| RD-Q-03 | 9 (AR-D-04) | Software live lock confirmed; stated that it is not weakened by the re-expression of the demo gates |
| RD-Q-06, RD-Q-10 | 11.1 (AR-AI-03), 11.3 | Procedural guardrails confirmed, no numeric cap, slew cap OFF |
| RD-Q-14 | 5 (AR-M-05) | HOLD_PROTECTED confirmed; the alert reaches the user only at the PC |
| RD-Q-17, RD-Q-18, RD-Q-19 and the resolution row "GO LIVE gate" | 2 (AR-B-04), 9 (AR-P-17, AR-P-18), 10 (AR-FM-15), 11.5 (AR-UR-01) | GO LIVE at isolation level L1, no second factor anywhere; L2, L3, attestation, TOTP and passkey are no longer required for GO LIVE (L2 and L3 stay as optional hardening); loosening needs a second typed confirmation; new residual risk stated |
| RD-Q-21 | 2 (AR-B-02) | Absolute equity may reach the LOCAL model only; external providers get fractions and R multiples |
| RD-Q-22, RD-Q-23, RD-Q-25 | 11.5 (AR-UR-06) | Provider terms gate accepted from the start without a second factor; constraints that remain (a vendor's written no disables the provider, Codex acceptance refused while OpenAI terms are unread); detail in AI_PROVIDERS.md |
| RD-Q-24 | 9 (AR-D-05, AR-P-08), 11.5 (AR-UR-08) | Gemini DISABLED in v1 accepted; PRB-12 not requested |
| RD-Q-28 | 7 (AR-T-09) | Trade key: self-generated Ed25519, RSA fallback; REST acceptance still to be probed (BX-PROBE-14, now LIVE_READ) |
| RD-Q-29 (no demo account) | 2 (AR-C-01), 9 (AR-DEMO-01, AR-DEMO-02, AR-P-02, AR-P-05), 10 (AR-FM-16), Assumptions (AR-RV-03), 11.5 (AR-UR-03) | Demo-based gates re-expressed as SIM, LIVE_READ or NOT_APPLICABLE; armed-stop proof NOT_APPLICABLE; window stays OPEN |
| RD-Q-29 clarification | 5 (AR-M-01, rung table, lifecycle note), 11.5 (AR-UR-02) | Real money from the first run, no staged allocation; recorded departure from M§52, M§53, A§21, UD-17 item 6 |
| RD-Q-33 | 2 (AR-C-01), 10 (AR-FM-16), 11.5 (AR-UR-04) | Resting limit entries allowed from the start; window W5 open; armed stop optional |
| RD-Q-36 | 2 (AR-B-09), 11.5 (AR-UR-09) | All listed external data sources allowed, keyed ones with keys entered locally into `Vault` |
| RD-Q-37 | 11.1 (AR-AI-03), 11.5 (AR-UR-07) | Universe = every eligible USD-M crypto perpetual under fixed, code-owned gates |
| RD-Q-40 | 7 ("Not used"), 9 (AR-P-17) | Web UI confirmed (DEP-03); English now, Arabic right-to-left later |
| RD-Q-42 | none | Default adopted; AR-FM-13 and DP already say it |
| RD-Q-44 | 5 (AR-M-05), 9 (AR-P-17), 11.5 (AR-UR-05) | No off-PC alerts; the user accepts; the package prints the line |
| Review DA-01 (2026-10-09; no user answer) | 5 (AR-M-01, rung table, lifecycle note), Amendments (U-1) | UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): the text no longer says the evidence gates "stay as written" |
| Review DA-03 (2026-10-09) | 9 (AR-D-04, AR-P-02, AR-P-05) | The content of the Phase 2 and Phase 5 gates is stated as changed and weaker; BX-PROBE-14 and -15 are not satisfiable by NOT RUN without a named `user_approval` waiver; the rows are PROPOSED until README RD-Q-53 is answered |
| Review DA-04 (2026-10-09) | Assumptions (AR-A-08) | Closed: GL D-17 and 1.10 aligned to the two table classes |
| Review DA-08 and DA-12 (2026-10-09) | 9 (AR-DEMO-02 heading and rows for BX-PROBE-16, BX-PROBE-18, EX-PRB-01), Assumptions (AR-RV-03) | EXECUTION's decision copied; LIVE_OBSERVED_CLEAN reserved; this table replaces binance.md section 16 for gating |
| Review F5 (2026-10-09; no user answer) | 6 (layout listing and new AR-R-02) | `Config` is recorded in `src/trader/config/` (not `sys/`); `scripts/`, `deps/`, `config/settings/`, `requirements-dev.lock` and `tests/architecture/` are added to the listing. `tests/unit/scaffold/test_layout.py` now reads section 6 and fails when the tree and the listing disagree |
| Review F4 (2026-10-09; no user answer) | none here | AR-P-00 already makes the `phase.*` exit keys class H and never AI-reachable; the namespace rows `phase.*` and `setup.*` and the session filter keys (MI-W8) are entered in GL 2.14 and MARKET_INTELLIGENCE, and `tests/unit/config/test_documented_names.py` compares the registry with them |
| RD-Q-53 (ANSWERED 2026-10-09, Step 1b closing answers: accepted) | 9 (AR-D-04, AR-DEMO-01, AR-DEMO-02, AR-P-02, AR-P-05), 11.5 (AR-UR-03) | "PROPOSED until README RD-Q-53" becomes DECIDED in all five places: demo-based gates stop being gates (SIM cases or NOT_APPLICABLE), the facts they would prove stay UNPROVEN and are printed in the GO LIVE package (GL 1.4 line 7, SECURITY 7.2 line 7), the software live lock of RD-Q-03 stays. Read as asked: BX-PROBE-14 and BX-PROBE-15 keep the recorded-answer rule (a waiver needs a named `user_approval` row), because the question named that consequence and the user accepted it; AR-DEMO-02 says what to change if the user meant otherwise. Nothing was removed from the live lock, the invariants or the non-negotiables |
| Step 1b close-out D2 (2026-10-09; user answer: release-age cooldown of 3 days) | 7 (intro note), Assumptions (AR-A-06, AR-RV-01), AR-T-03, AR-T-10 | PIN MOVED 2026-10-09 per D2. This document names no pin; the note records that four pins moved (DP section 2) and that VP-08 passed for the pinned set; AR-A-06 is closed |
| Step 1b close-out AR-VP-02 (2026-10-09; user answer: this one download allowed) and D1 (PyPI index read ratified) | 7 (AR-T-04, AR-D-07), 9 (AR-D-05, AR-P-01), Assumptions (AR-RV-07), Open questions (status line, Q-AR-06) | AR-VP-02 RAN and PASSED on a private runtime (SQLite 3.53.4, grade PASS), NOT adopted; the embeddable and install-manager layouts are NOT RUN; adoption and the default "require PASS before Phase 19 unlocks GO LIVE" are carried to README RD-Q-58. Step 1b is recorded as BUILT, verification passed as reported, awaiting the user's approval; D1 and the sqlite.org download are recorded as the two exceptions to the download rule |

Open items this pass did not decide (answers do not settle them; owners decide):

| ID | Item | Why it is open |
|---|---|---|
| U-1 | Whether "real money from the first run" also removes the evidence gates before the first real order (observe, paper and shadow gate, INV-13, the GL 1.4 precondition "a version at SHADOW") | UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49). The answer text names A§21 and M§52 as departed from, but the answers do not say that INV-13 or the shadow precondition go; this pass first left those gates "as written" and the review (finding DA-01) showed that this and the GL 1.4 text that drops the precondition cannot both be built, so no reading is adopted now. Owners: GL, LR; the user decides |
| U-2 | How the promotion keys (`promo.alloc.*`, the live gate of `Promo`) express "no staged allocation" | LR and RK own the keys; the rung enumeration is GL-owned |
| U-3 | Alignment of documents this pass did not own: GL (D-27, Q-05, 1.4 package lines, DEP rows, step-up), SC (5, SC-D10, TOTP, step-up, `sec.target.*` for data-source keys), EX (EX-34, EX 9.5, EX-PRB-01, EX-65 values, Q-EX-02, Q-EX-07), BX (probe section 16 demo wording, BX-DC-18, BX-DC-20), LR, RK, MI (all-eligible universe versus stream load), AG (`ai.plan_class` mapping of Max and Plus) | Not edited here by scope. CLOSED 2026-10-09 (review finding DA-07) except the `ai.plan_class` mapping (AI_PROVIDERS P-1): GL, SC, EX, LR, RK and MI carry their Amendments sections, and `research/binance.md` carries an Amendments note (finding DA-12) |


AR-P-05 E7 / P5 AMENDMENT 5 (keyless client registration). Core's
`src/trader/adapters/base/sbox_client.py` carries only framed `gate.write` over the fixed
`/run/trader-sbox/sbox.sock`, using public L0 `guard_wire` and canonical codecs. The image-owned
PA-1 expected UID is verified with actual `SO_PEERCRED` before sending bytes; unavailable
producer/pin/limits and unsupported PA variants refuse locally. The exact v1 outer is
`{v:1, verb:"gate.write", payload:<existing record>}`; its inner request ID is matched on reply.
The 64 KiB request and one-second frame bounds come from SI4.4. A reply cap must come from the
trusted producer; the initial 64 KiB client allocation ceiling is not an SI5 endpoint guarantee.
`base/license.py` checks a fresh phase-data snapshot without minting a capability.
`binance/license.py` alone mints `LiveLockOpen` from the native `phase_gate.live_lock_open`
result and required actual `Settings` key, preserving the E0 constructor guard. Both producers
are reread for every call. This authenticates no HUMAN, peer or trading authority. A local transport/protocol/deadline
failure after bytes may have reached the gate remains unknown and requires reconciliation by ID;
it never becomes a fabricated remote `GateOutcome` or a blind retry. The HTTP transports remain
GET-only. Credentials, signing, exchange writes and private sessions belong to SafeBox. SI5's
actual producer, P0/PA interoperability, full E7/E8 runtime and authoritative acceptance remain
open; synthetic codec/framing fixtures establish none of those facts.

The base client imports no Binance trade-face or licence module. Its required
`SoftwareAdmission` port is dependency inversion: the producer checks its native licence
internally and the allowed service composition supplies that port. Missing, failed or
non-native-true admission refuses before connection. The port itself is no authentication
or runtime-authority proof. Actual production service binding remains unimplemented here.


AR-P-05 E8 / AMENDMENT 5 (bounded Core trade-face construction). `binance/trade_endpoints.py`
retains exactly fourteen builder ID/method/path rows from SI2 candidate vocabulary, matched to
P5 4.4, without promoting its activation flags or vendor parameter assumptions. Core's stream
session table is empty. `trade_face.py` builds only existing L0 `WriteRequest` values and calls
the keyless gate port; it imports no HTTP client or signer. Native Python mapping revalidation,
explicit caller deadlines, per-role STP and response policy, whole-position conditional omissions,
exact scope/key/client/envelope bindings and a complete request SHA are checked before RPC.
A required pinned registry source, actual durable dispatch context and shared rate source must
come from the allowed service composition. Their DATA records alone prove no commit, registry
approval, peer or runtime authority. Place replies use the accepted write classifier and provide
no fill/average-price snapshot. Local after-RPC errors remain unknown, with no blind retry.
Amendment facts/modify contract, COIN-M unverified algo parameters, gate.read/reconciliation,
configuration-key promotion, actual suppliers/service wiring and full E8/ARM/phase acceptance
remain open. The original read adapter and HTTP GET-only surface remain unchanged.

E8's same `WriteOperation`/`WriteRow` definitions live as pure DATA in
`trader_domain/venue_write_binding.py`. The face imports no private endpoint module;
service supplies the table explicitly, and missing/ambiguous rows refuse. This preserves
the original private-face import frontier and introduces no exception or producer proof.
