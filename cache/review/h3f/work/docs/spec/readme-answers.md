> **PRECEDENCE (2026-10-10):** `docs/spec/master-prompt.md` (M§1-M§87) is the SOLE product specification. Anything in this file that conflicts with it, or adds a product rule beyond it, is VOID. See `docs/spec/RULES-PRECEDENCE.md`.

# User answers to the README open questions (RD-Q-nn)

Date: 2026-10-09. Source: the user's answers in chat. Rows not listed here are still open; "accept defaults" has NOT been given. The user asked that questions be asked in English from this point on.

| ID | Question (short) | Answer | Note |
|---|---|---|---|
| RD-Q-22 | Terms gate for Claude and ChatGPT before scheduled use | The user accepts the risk from the start and wants both providers to run without waiting for a vendor reply | Recorded as the user's risk decision. Constraints that remain in the design (AP-40): the acceptance is entered in the application with a second factor; for Codex/ChatGPT an acceptance is refused while OpenAI's terms are unread, so the user reads them first (PRB-10); if a vendor later answers that the use is not permitted, that provider is DISABLED and no acceptance overrides it; the GO LIVE package keeps printing "no per-decision human review exists in this design" |
| RD-Q-17 | GO LIVE isolation | Require L2 (second Windows user) or L3 (WSL2) with a passing attestation | Default adopted. If neither works on this PC the system stays at SHADOW |
| RD-Q-03 | Software live lock | Yes: GO LIVE and live writes stay refused until the build's own phase gates 1 to 19 have passed | Default adopted |
| RD-Q-06, RD-Q-10 | Procedural guardrails on AI-owned limits | Yes, procedural guardrails only (changes in dedicated cycles with rationale and evidence; loosening waits a short delay with notification); no numeric cap on the AI's authority | Default adopted; the optional per-step slew cap stays OFF |
| RD-Q-25 | Plans held | Claude: Max (5x or 20x; the exact tier to be recorded in the setup wizard). ChatGPT: Plus | Claude budgets at the Max class; Codex at the Plus class (5-hour allowance, smaller budget) |
| RD-Q-24 | Gemini in v1 | Accept: DISABLED in v1, adapter interface kept | PRB-12 (ask Google) not requested |
| RD-Q-21 | Money data sent to external providers | No: only fractions of equity and R-multiples to Claude/ChatGPT; the local model may see absolute equity | Default adopted |
| RD-Q-28 | Trade-key type | Self-generated Ed25519 (fallback RSA) | Default adopted; acceptance on REST/demo hosts still to be probed (BX-PROBE-01, 14) |
| RD-Q-29 | Binance Futures Demo account for contract tests | NO demo account | CONFLICT to resolve: the Phase 2 and Phase 5 exit gates (required BX probes, EX-PRB-01 armed stop on demo) are written to run on a demo account; without one they cannot pass as written, so the live lock of RD-Q-03 cannot open. Follow-up asked |
| RD-Q-33 | Resting limit entries | Allowed from the start | Recorded departure from the recommended default: a resting limit can fill while the PC is offline before a stop exists; the entry-to-stop window is printed in the GO LIVE package; the armed stop stays optional until proven |
| RD-Q-42 | Power | Real entries only on AC power; lid-close/sleep counts as an outage; PC kept awake on AC in non-live modes | Default adopted |
| RD-Q-29 follow-up | Demo gap | User (Arabic): "remove the demo completely from the program, we go live directly" | AMBIGUOUS and consequential: either (a) remove only the Binance Demo Trading account usage, or (b) remove every non-live stage and trade real money from the first run. (b) contradicts M§52 ("never learn by gambling"), M§53 (progression with CONTROLLED LIVE small allocation), A§21 and the user's own answer RD-Q-03 (live lock until phase gates pass). Clarification asked |
| RD-Q-40 | Dashboard | Local web UI on 127.0.0.1, English now, Arabic (right-to-left) later; PySide6 only an optional shell from Phase 17 | Default adopted (departure DEP-03 from M§60 PySide6) |
| RD-Q-44 | Off-PC alerts | NONE; the user records the acceptance | Alerts reach the user only at the PC; silence is never evidence of health; the GO LIVE package prints this line |
| RD-Q-37 | Universe | User (Arabic): "everything on futures" | Recorded as: every Binance USD-M crypto perpetual with status TRADING that passes the fixed, code-owned eligibility gates (spread, depth, status, listing age); TradFi perpetuals, SETTLING symbols, quarterlies and non-USDT quotes excluded unless the user says otherwise. The AI cannot loosen the gates |
| RD-Q-29 clarification | Go live how | Real money from the first run, no staged allocation (explicit choice after the warning) | RECORDED DEPARTURE from M§52, M§53, A§21 and from the staged CONTROLLED_LIVE path of UD-17 item 6. Consequences kept in the design: the amount the user funds is the cap on loss; the GO LIVE package prints "real money from the first run, no staged allocation, code never ran against a real exchange"; the software live lock of RD-Q-03 (phase gates 1 to 19 of the build) still applies unless the user says otherwise; no Binance demo account anywhere |
| RD-Q-18 | Second Windows user (L2) | "Neither; stay below GO LIVE" | CONFLICT with RD-Q-17 (GO LIVE requires L2 or L3) and with the wish to trade real money: with neither level the system never passes the isolation requirement and stays at SHADOW. Follow-up asked |
| RD-Q-19 | Second factor | User (Arabic): "remove this feature" | No second factor anywhere. GO LIVE is confirmed by the typed phrase LIVE TRADING CONFIRMATION only (M§77 requires that, not a second factor). Consequence to print in the GO LIVE package: anything running as the user's Windows account can reach the local admin API, so without isolation or a second factor nothing separates a malicious local program from GO LIVE and from the exchange keys. The provider risk acceptance of RD-Q-22 is likewise recorded without a second factor |
| RD-Q-23 | Claude pool | Same account, shared pool | Default adopted |
| RD-Q-17/18/19 resolution | GO LIVE gate | User chose: drop the isolation requirement, GO LIVE at the lowest level (L1), no second factor | RECORDED DEPARTURE from SECURITY and GL revision 2 (which withdrew the L1 path). The GO LIVE package must print: "isolation level L1: code running as your Windows account can read the exchange trade key and can call GO LIVE; no second factor". RD-Q-17 and RD-Q-18 answers above are superseded by this row |
| RD-Q-14 | Open positions with no AI available | HOLD_PROTECTED (hold under exchange-side protection) and alert on the first missed management cycle; optional FLATTEN_AFTER stays a setting | Default adopted |
| RD-Q-36 | External data sources | User (Arabic): "everything available" together with all three listed groups: Binance announcements + static FOMC calendar; CoinGecko, DefiLlama, alternative.me; Coin Metrics and a FRED macro key | The keyed sources (Coin Metrics, FRED) need keys the user enters locally; each source keeps its reliability label; rumors and unverified news never trigger trades (M§74) |
| ALL OTHER RD-Q | Remaining ~25 questions | Accept the recommended default of README for every question not listed above | Wherever a row above differs from a README default, the row above wins |
| RD-Q-01 | Approve Step 1b | YES, 2026-10-09. Scope: project skeleton only (packages, hash-pinned lock file, configuration schema, `Store` opener with the single-writer guard). No trading, no provider sign-in, no exchange connection. No later phase starts without a separate approval | Downloads allowed for Step 1b: Python packages from PyPI (wheels only, hash-pinned) into a project-local virtual environment. Anything else to download (for example a SQLite DLL for AR-VP-02, installers, Docker images) is NOT allowed without a new explicit yes |

## Summary of departures recorded by the user (all from the recommended design), 2026-10-09

1. Provider terms gate: the user accepts the risk from the start (RD-Q-22), no second factor.
2. GO LIVE at isolation level L1, no second factor (RD-Q-17/18/19 resolution).
3. Real money from the first run, no staged allocation, no Binance demo account anywhere (RD-Q-29 clarification).
4. Resting limit entries allowed from the start (RD-Q-33).
5. No off-PC alerts (RD-Q-44).
6. Web UI, not PySide6 (RD-Q-40, DEP-03). Gemini disabled in v1 (RD-Q-24, DEP-04).
7. Universe: all eligible Binance USD-M crypto perpetuals (RD-Q-37).
Unchanged by the user and still in force: the software live lock until the build's own phase gates 1 to 19 pass (RD-Q-03), AI-owned limits with procedural guardrails (RD-Q-06/10), withdrawals disabled, exchange-side protection, STOP LIVE and the emergency kill.

## Step 1b closing answers, 2026-10-09 (asked in Arabic at the user's request)

| ID | Question | Answer | Note |
|---|---|---|---|
| D1 | One-off read of the PyPI index (65 requests, release dates only) | RATIFIED; keep deps/release-ages.json | Exception to the scope law, ratified by the user; the label NOT RATIFIED becomes RATIFIED 2026-10-09 |
| D2 | Release-age cooldown | 3 days | About 6 runtime pins named by the documents move to older releases; the pin changes must be recorded in the documents. release-policy.json: accepted_by_user true, cutoff 3 days |
| AR-VP-02 | Download the official sqlite3.dll from sqlite.org | YES, this one download only | Official site over HTTPS; verify the published hash; keep it inside the project; try a private runtime for SQLite grade PASS; if the experiment needs any other download it is NOT RUN |
| RD-Q-53 | Gates that need a Binance demo account | User (Arabic): "we said remove the demo, trading will be direct" | Accepted: demo-based gates (AR-DEMO-01/02) stop being gates; the facts they would prove (armed stop, dead-man switch, key acceptance) stay UNPROVEN and are printed in the GO LIVE package; the software live lock of RD-Q-03 stays |

## Step 1b approval and Phase 2 start, 2026-10-09

| ID | Question | Answer | Note |
|---|---|---|---|
| user_approval Step 1b | Approve Step 1b as reported (incl. the second PyPI metadata read of 11 requests) | YES | Step 1b closed. Commits: ffc73fb (docs), f1abe98 (skeleton) |
| RD-Q-01 Phase 2 | Start Phase 2 | YES: exchange connectivity, READ SIDE ONLY. First deliverable: local Ed25519 key generation (prints the PUBLIC key only); then a read-only connection that shows balance, positions and open orders. Code only, no trading, short report | The user creates the Binance read-only key themselves with the printed public key and types any secret only into the local hidden prompt |
| RD-Q-58 | Adopt the private SQLite 3.53.4 runtime (PASS) or stay on 3.50.4 (WARN) | Decide before Phase 19 | Stay WARN for now |
| Commit | Local git commit | YES, done | Local only, nothing pushed |
| Working style | Documents vs code | Code only from now on, no new large documents; each phase ends with a short report (about 2 pages) and something real the user can run | Chosen by the user on 2026-10-09 |

## Phase 2 decisions, 2026-10-10

| ID | Question | Answer | Note |
|---|---|---|---|
| Commit | Commit the Phase 2 work locally | YES | Local only |
| G4 | 48-hour stream soak (no stream code in Phase 2 scope) | Moved to Phase 3 | Recorded as a plan change to the Phase 2 exit gates |
| Phase 3 | Start now or wait | WAIT for the user's real read-only check (BX-PROBE-14/15) first | The user runs the key steps from docs/evidence/phase-2/report.md section 6 |

## Binance key model, 2026-10-10

| ID | Question | Answer | Note |
|---|---|---|---|
| Key model | Separate READ key and TRADE key (SECURITY SC-D03) or one key | ONE key carrying Futures only. The user removes Spot and Margin trading, Margin and Universal Transfer at Binance; Enable Reading and Enable Futures stay on; withdrawals and internal/universal transfer stay off | RECORDED DEPARTURE from SC-D03 (two keys). Consequence to print: any process that can read the Vault can place futures orders at the exchange once an order path exists (Phase 5); the live lock of RD-Q-03 stays. The preflight accepts Futures ON under this model and still FAILS on spot/margin/portfolio trading, withdrawals and transfers; a WARN line states the consequence. The Phase 2 first real run found the key with Futures, Spot and Margin trading, Margin and Universal Transfer ON; the user is removing the last three |
| Real run 2026-10-10 | BX-PROBE-14 / 15 | ANSWERED by the user's own run: Ed25519 accepted on the futures host (signed read answered); apiRestrictions callable on the spot host. Account: one-way, single-asset, no positions/orders, margin CROSSED on BTCUSDT/ETHUSDT (user to switch to ISOLATED), clock offset -485 ms (PC ahead), uncertainty 173 ms | Clock still in alarm: Windows slews sub-second offsets; re-measure |
| Key model (supersedes the row above, same day) | One key, which permissions | User (Arabic): "no; the key is meant for everything: you are the trader and I gave you the permissions to use everything" | The user wants the key to keep ALL its trading permissions (Reading, Futures, Spot and Margin trading, Margin, Universal Transfer). RECORDED DEPARTURE from SECURITY SC-D03 (two keys, read-only first) and from the "Futures only" row above. The assistant never holds or uses this key; the permissions belong to the PROGRAM, whose private key sits in the Vault on the user's PC. Kept regardless (M§56, not changed by the user): withdrawals OFF, internal transfer OFF, portfolio margin OFF. Preflight: Spot/Margin trading, Margin, Universal Transfer and Futures become WARN under this model (never silent PASS) with the plain consequence; withdrawals, internal transfer and portfolio margin remain FAIL. The software live lock of RD-Q-03 still refuses every order |

## Trading scope, 2026-10-10

| ID | Decision | Note |
|---|---|---|
| Scope | Trading ONLY on Binance futures: no spot trading and no margin trading. Spot market data may still be READ as context (M§12, for example basis and dominance); it is never traded | A restriction of M§18 (which lists SPOT); the Spot/Margin permissions on the key are therefore unused capabilities |
| Symbol choice | The AI/opportunity engine chooses the symbols and where the opportunities are across the whole eligible futures universe; the user does not pick a list (M§15) | Eligibility comes from M§15 ranking (liquidity, execution quality, volatility), M§55 fail-safe and M§10 exchange restrictions; no separate user-facing eligibility rule |
| Contract types | "All types of pairs" (user, Arabic). Exact meaning asked on 2026-10-10 | See the next row once answered |
| Contract types (answer) | ALL four on Binance futures: (1) crypto perpetuals USDT- and USDC-margined, (2) quarterly delivery contracts, (3) TradFi perpetuals (equities, commodities, FX), (4) COIN-M (coin-margined) | Consequences, to be handled in the phases that own them (no new document): the instrument model carries contract type, margin currency and expiry; Phase 2 follow-up: a COIN-M READ side (separate endpoints, shared position mode and rate-limit pools; the preflight item coinm_flat becomes a real check); Phase 3: market data for all four families; Phase 4: risk engine aware of coin-margined PnL, quarterly expiry and settlement, TradFi trading hours and weekend behaviour; Phase 5: order paths per family. Whether one Binance API key covers COIN-M with the same Futures permission is REQUIRES_VERIFICATION |

## The system decides account setup, leverage, currency and symbols, 2026-10-10

| ID | Decision | Note |
|---|---|---|
| Account setup | The PROGRAM, not the user, sets the margin type and the leverage per symbol and chooses the margin currency and the pairs (user, Arabic: "you decide the leverage, the currency, everything") | Consistent with M§15 (AI finds opportunities), M§25 (dynamic risk inputs). The user does no manual Binance setup except funding the futures wallet |
| Bounds | The program decides INSIDE the hard limits of M§25 (maximum leverage, position size, exposure, daily loss, drawdown), which the Risk Engine enforces and the AI cannot change (M§10, M§38). Starting numeric values are proposed by the assistant at Phase 4 (paper only) and shown on the M§77 confirmation before real money | RULES-PRECEDENCE resolved item 2 |
| ISOLATED requirement | The requirement "margin type must be ISOLATED on every symbol" came from the deleted project and the architecture documents; it is an addition beyond the master prompt and is therefore VOID. The preflight item BX-DC-13.margin_type becomes informational: CROSSED is reported, not a FAIL. Which margin type is used per trade is a Risk Engine decision (Phase 4) executed at order time (Phase 5) | Phase 2 has no setting-write code by scope law: the writes for margin type and leverage (POST marginType / leverage) are built in Phase 5 with guards (only when flat on that symbol, read back and verified, within the maximum leverage, audited) |
| Funding | The futures wallet balance is 0 at the user's first real run; nothing can trade until the user funds it. The user funds it; the program does not move money between wallets | Withdrawals stay disabled (M§56) |

## Phase 2 closed, key permissions, Phase 3 approved, 2026-10-10

| ID | Decision | Note |
|---|---|---|
| Phase 2 closed | The user approved closing Phase 2 after his real `exchange status` (exit 3, 0 FAIL; the only UNKNOWN is `leverage_cap`, a Phase 4 item). Committed locally as 40994ec | docs/evidence/phase-2/report.md sections 7 and 7.1 |
| Options and FIX permissions | The user keeps `enableVanillaOptions` and `enableFixApiTrade` ON on his key ("leave them, we may evolve", Arabic) | They stay a WARN, now "held by the user's decision"; the software has no code for either capability |
| Phase 3 | Approved: market data for all four contract families (REST and public WebSocket streams, local order books, data-quality verdicts, a runnable `market` command). Public data only: no listenKey, no user stream, no order code before Phase 5 | `websockets` 17.2 is already in the lock and the venv: nothing new is downloaded |

## Linux VPS and added techniques, 2026-10-15

| ID | Decision | Note |
|---|---|---|
| Deployment | The user no longer wants the program on the laptop: it moves to a **Linux VPS** (asked between Windows Server and Linux; he chose Linux). This overrides the master prompt's "HARD REQUIREMENT: NO VPS" | Amendment table in RULES-PRECEDENCE.md. Recommended region near Binance's servers (to be measured); Binance access from the VPS country must be verified first with a keyless test |
| Techniques | The user asked to add the applicable techniques of a ten-layer trading architecture he pasted (option "add the suitable ones") | The adopted list, the phases and the rejected items with reasons are in RULES-PRECEDENCE.md |
| Deployment (later the same day) | The user wants to run the program on **his own MikroTik router** (a Linux container on RouterOS 7) instead of a VPS: "I want to prepare my MikroTik itself and install the code on it" | Advised against (home latency and outages stay, small CPU/RAM, exchange key on the internet gateway); the user decided. Feasibility depends on the model, architecture, RAM and external storage (asked). The Linux port of the code is needed for both targets |
| Router facts (2026-10-15, from the user's terminal) | MikroTik CCR2116-12G-4S+ r2: ARM64, 16 cores at 2 GHz, 16 GiB RAM, internal NAND 128 MiB (71 MiB free, 0.1 percent bad blocks); RouterOS 7.22.1 stable with the `container` package installed; device-mode `container: no`; `/disk print` empty (no external disk); RouterBOOT firmware 7.18.2 with 7.22.1 available; the log shows four unclean reboots ("probably power outage") between 2026-09-10 and 2026-10-10, each followed by a large NTP time jump | Feasible on CPU and RAM. Needed: an external SSD (USB 3.0, or NVMe if the slot exists), device-mode container enabled by the user with a physical confirmation, an isolated container network, a UPS, and the Linux arm64 port of the code |
| Router prepared (2026-10-15, by the user) | RouterOS and RouterBOOT 7.24.5, `container` package 7.24.5, device-mode `container: yes`; the WD My Passport 2 TB (USB 3.0, an HDD) formatted ext4 with label `trader`, mounted at `usb1` (1.97 TB free) | Next on the router: the isolated container network and the container itself, given together with the image after the Linux arm64 port |
| Local mini-VPS on the router (2026-10-15) | The user approved: (1) starting Docker Desktop on the laptop and downloading the official python:3.14-slim-trixie image for linux/arm64 plus the Debian packages for SSH, Node.js and tools, to build the container image; (2) WireGuard on the router for access from outside the home. He asked to put the container on the router NOW, before the program's Linux port | One container that works like a private VPS: Debian 13, Python 3.14, SSH by key only, persistent storage on usb1, start on boot. The AI tools (official Claude and ChatGPT CLIs) run inside it later as the program's decision makers; the user installs and logs in to them himself |
