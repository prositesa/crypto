
========================================================================
## 4. ARCHITECTURE
========================================================================

### 4.1 Where everything runs (router CCR2116, RouterOS containers, nvme1 only)

**Containers.** The sum of the memory maxima is 13.0 GiB: P17's rule is at most 13 of 16 with the local model off.

| Container | Address | Memory high/max | Secrets it holds | Processes (uid) |
|---|---|---|---|---|
| trader-vps (existing) | 172.31.0.2 | 5 / 6 GiB | NONE after SI9 (no TRADER_VAULT_KEY env, no fd 3, no key id, no SMTP password, no CA key) | supervisor 0; trader 1000; core 1001; portal 1002; deploy 1003 (trader-release); scout 1004; lab 1005; tape 1006; **sictl 1007 (NEW, the SI controller)** |
| trader-brain (existing) | 172.31.1.2 | 3 / 4 GiB (6/7 with the local model) | the decision CLIs' sign-ins only | runner@<id> 1101-1109 (unchanged lockdown; two new call kinds and attest frames) |
| **trader-sbox (NEW, ROLE=sbox)** | 172.31.2.2/24, gw 172.31.2.1 | 0.375 / 0.5 GiB | tvk1 (RouterOS env, only here); every exchange secret; SMTP app password; private CA key; approval key; backup secret | supervisor 0; **sbox 1010** (vault, signers, gate, guard, relays, mailer, consent); **sbgk 1011** (classifier, tripwires, policy, release tokens); **sbweb 1012** (the safe-box page on tcp/844) |
| **trader-workshop (NEW, ROLE=workshop)** | 172.31.3.2/24, gw 172.31.3.1 | 2 / 2.5 GiB | the coding CLIs' sign-ins; the bench verdict key | supervisor 0; coder@claude 1201, @codex 1202, @gemini 1203, @copilot 1204, @grok 1205, @kimi 1206; **bench 1210** (the judge); mirror 1211 (package fetcher); shadow-inc 1212; shadow-cand 1213; testrun-1..6 1221-1226 |

- Rule MX-1 for the local model. With the local model enabled (trader-brain 6/7), the maxima would exceed 16 GiB, so:
  - sictl starts no workshop job while the local model is loaded;
  - the brain supervisor does not load the model while a workshop job runs.
  - Real use then stays within budget. How RouterOS treats over-committed maxima is UNVERIFIED (U3).
- uids are unique across all containers. Cross-container sockets need identical uid maps (brain P0); mutual TLS is the fallback.

**Networks** (per-veth RouterOS rules; one ready block in the kit; his act):
- **trader-sbox:**
  - egress: tcp/443 to address-list `exch` (the hosts of the four venues), the SMTP host of FN12, and DNS through the router;
  - when the fixed-IP relay is used, its policy route covers 172.31.2.2. That replaces the MV addendum's second address 172.31.0.3: signed traffic leaves only from here;
  - ingress: tcp/844 only from 10.77.0.2 (phone over WireGuard) and 192.168.0.100 (laptop);
  - no route to the LAN, 172.31.0.0/24, 172.31.1.0/24 or 172.31.3.0/24.
- **trader-workshop:**
  - egress: tcp/443 only to address-list `vendor-api` (captured in SI19), plus pypi.org and files.pythonhosted.org;
  - dropped: the LAN, WireGuard, router input, the other containers and every exchange host;
  - ingress: tcp/22 from 192.168.0.100 (deploy, ForceCommand).
- **trader-vps and trader-brain:** unchanged (FN22, brain 3.1). trader-vps keeps keyless public market data on the home line.

**Shared NVMe folders** (the brain.sock pattern). Modes are set by each side's entrypoint. Read-only mounts are UNVERIFIED (U3), so file modes and groups enforce access in any case.

| nvme1 path | Mounted at, in | Contents |
|---|---|---|
| link/sbox | /run/trader-sbox in vps and sbox | sbox.sock (server sbox) and sbgk.sock (server sbgk). Sockets 0666, every verb gated by SO_PEERCRED |
| link/attest | /run/trader-attest in brain and sbox | attest.sock (server sbox; peers 1101-1109 only, one connection per uid) |
| link/si | /run/trader-si in vps and workshop | si.sock (server sictl; peer bench 1210 only) |
| si-feed | /data/si-feed (core writes; shadow uids read, group sifeed 0640) | the core input journal (CIJ), 7 days |
| si-out | /data/si-out (bench writes; deploy, sictl and sbgk read) | bundles, SI-CERTs, bench verdicts |
| si-release | /data/si-release (sbgk writes; deploy reads) | signed activation, promote and rollback tokens |
| sb-inbox | /data/sb-inbox (bench writes; the sbox supervisor reads) | safe-box bundles awaiting his approval |
| si-repo | /data/si/repo.git (bench writes; sictl and deploy read) | the repository of record |

**Key path.**
- RouterOS env TRADER_VAULT_KEY moves from trader-vps to trader-sbox (his act in the SI9 kit).
- The sbox entrypoint copies and unsets it exactly as LX L9 does, and the sbox supervisor passes it on fd 3 to sbox only.
- The root wrappers `trader-vault ...` run in trader-sbox (`/container/shell trader-sbox`).
- The trader-vps entrypoint exits 78 if TRADER_VAULT_KEY* is in its environment (the brain container's rule, E14).

### 4.2 Trust model

**Trust anchors.** They change only by his approval, his RouterOS act or an image he imports:
- the safe-box release (package trader_safebox, its venv and lock);
- the frozen suites (tests/safebox, tests/invariants);
- the SI policy, the classifier, the tripwires and the coder launch profiles;
- the images (supervisors, entrypoints, trader-release, seccomp);
- RouterOS;
- his mailbox and his paired phone.

Everything else is automatically changeable. It is treated as possibly buggy and, in the worst case, hostile: a prompt-injected coder whose code also passed another vendor's review.

**Guarantees that hold even if all non-safe-box code is hostile.** They are bounded by a kernel or container escape (see below).
- **SG1.** Core, portal, brains and workshop hold no secret. Signed bytes, signatures and logged-on exchange sessions never leave sbox.
- **SG2.** No request reaches an endpoint outside the allow-list. There is no spot path, no transfer, no withdrawal, no batch or cancel-all, and no account or position-mode change except toward the required modes while flat.
- **SG3.** No risk-increasing request breaks his ceilings, his liquidity floor or his slippage band, as computed by sbox from its own reads (GR-1). The residual is stop slippage beyond the allowance a.
- **SG4.** Without his act on the safe-box page, none of these can happen: loosening his numbers, starting or restarting LIVE, clearing a human-only stop, changing the safe box.
- **SG5.** Withdrawals stay locked. A withdrawal or transfer permission seen on any key blocks every risk-increasing request on every venue.
- **SG6.** No AI-book entry or increase happens without ATTESTED brain authority: FINAL and RISK answers from at least 2 distinct non-local runner uids, identified by the kernel, each carrying the current charter-core hash.

**Guarantees only against BUGS:**
- sizing below the ceilings, working limits, depth share, exact liquidation, reconciliation quality and trade quality;
- that the brains were given honest prompts. A hostile core could coerce the brains into a decision inside the authority scope.

**What cannot be guaranteed, stated plainly:**
- A bad change can lose up to his ceilings before the canary or rollback stops it.
- Tests cannot prove code safe, and code can detect a test or shadow run.
- Isolation is kernel-level (uids, namespaces, seccomp) on kernel 5.6.3, and every container's root holds every capability inside its user namespace. A kernel or container escape breaks it. No hardware key store is reachable (UNVERIFIED).

### 4.3 Packages and files

**Safe box: package src/trader_safebox (class SAFE_BOX).**
- It has its own lock, deps/locks/safebox.lock: the stdlib plus cryptography 50.0.2 (with cffi 2.1.1 and pycparser 3.0) and websockets 17.2.
- It runs from its own root-owned venv /data/sb/releases/<sv>/venv, hash-checked at every start and started with `python -I`.
- It imports nothing from trader*.
- Size ESTIMATE: 6,000-8,000 lines including bench and si; the hot path (sbox) is about 4,500.

| Path | Content |
|---|---|
| wire.py, codes.py | the sbox.sock and sbgk.sock frame schemas v1; GUARD.* codes |
| vault/ | the LX L6 file vault (format, fd-3 intake, flock, rotate); the sealed intake (ECDH P-256, HKDF, AES-GCM as MV 4.6); key generation (Binance Ed25519, Bybit RSA-2048) |
| sign/ | Binance Ed25519; Bybit RSA-2048 PKCS#1 v1.5 SHA-256 (HMAC fallback); OKX HMAC-SHA256 with the passphrase; Kraken HMAC-SHA512 over SHA-256 (the path is signed); WebSocket auth payloads |
| venues/ + data/allowlist/{binance,bybit,okx,kraken}.json | endpoint rows, parameter schemas, canonical request builders |
| gate/ | the sbox.sock server and peer matrix; a stdlib http.client TLS sender (single-use write connections, one spare per write host, no automatic retry); exchange clock estimators; the journal; listenKey; the private WebSocket relays |
| guard/ | rules.py (GR-1, pure, Decimal); view.py (its own signed reads and streams); market.py (its own public mark and ticker view); authority.py; latches.py; steps.py (climb ladders); backstops.py; canary.py |
| consent/ | LIVE consent, HALT, venue switches, manual sessions, the ceiling store, the charter-core store |
| mail/ | the SMTP sender (replaces P17 notify/smtp.py); Arabic templates; the sanitizer |
| approve/ | approval codes; devices and pairing; the sbweb server and its frozen static assets |
| si/ | classify.py, data/paths.toml, tripwires.py, ratchet.py, data/policy.toml, data/metrics.toml, mirror.py, data/coders.toml, shadow_compare.py, data/review_checklist.txt, data/injection_patterns.txt |
| bench/ | the router judge: snapshot, PytestRecorder, observe/compare and fingerprints (moved from scripts/linux_gate.py); shards; the flake rule; the mutation driver; the bundle builder; SI-CERT |
| ledger.py, selftest.py, sbx.py, gk.py, web.py | the sbox.db hash chain; the start self-test; the three entry points |
| data/MANIFEST.toml | the sha256 of every safe-box file, every frozen test file and every safe-box lock row |

- tests/safebox/ has its own pytest.ini. Its frozen files are listed in MANIFEST.
- tests/invariants/ holds the frozen core invariants, which run against candidate code (section 6).

**L0 (pure, automatic tier),** in src/trader_domain:
- guard_wire.py: the mirror of wire.py, with a parity test in tests/safebox;
- risk_ceilings.py: CeilingKey, CeilingView, GuardFacts and the pure fence functions fence_form, fence_risk and fence_leverage;
- si_model.py, si_metrics.py, si_selection.py, si_shards.py, si_verdict.py, si_promotion.py;
- release_model.py, extended with the SI states.

**Application layer (automatic tier):**
- src/trader/adapters/base/sbox_client.py: SignedVenueClient (VenueWrites and VenueReads over sbox.sock), GuardFactsSource, CeilingSource, and the AuthorityRegistry client;
- src/trader/sys/service/cij.py: the core input journal writer, plus the `--mode shadow` entry;
- src/trader/si/ (sictl);
- src/trader_dash/routes_si.py and static/si.*;
- scripts/si_graph.py.

**Image (class IMAGE: the lead builds it, he imports it):**
- the deploy/router entrypoint and supervisor tables for ROLE=sbox and ROLE=workshop;
- the trader_release.py SI verbs;
- routeros/sbox.rsc and workshop.rsc.

### 4.4 The signing gate and the sockets

**sbox.sock.** Frames are canonical JSON of at most 256 KiB, one request per frame, with per-peer rate caps. There are two queues; PROTECT and reductions go first.

| Verb | Peers | Effect |
|---|---|---|
| gate.write {venue, segment, endpoint_id, params, client_id, intent_id, envelope} | core 1001 | allow-list, guard, journal row (write(2)), sign, send on a single-use connection. Answers: SENT {status, rate headers, body}; REFUSED {GUARD code} with zero bytes sent; or FAULT {phase CONNECT, WRITE or READ} |
| write.status {client_id} | core | NEVER_SENT, SENT {status, body} or UNKNOWN, read from the journal (for crash recovery) |
| gate.read {venue, segment, endpoint_id, params} | core | an allow-listed signed read: status, rate headers, body |
| stream.listen_key {segment} | core | the Binance listenKey only (USER_STREAM: API-key header, no signature, read-only; DOC) |
| stream.attach {venue} | core | the inbound frames of the Bybit, OKX and Kraken private WebSockets that sbox owns |
| authority.register {ref, kind, call_ids, episode_id} | core | checked against the attestation ledger (4.7) |
| guard.facts (subscribe) | core, portal, sictl | GuardFacts, pushed every 1 s and on every change |
| ceilings.get, charter.get, status | core, portal, sictl, deploy | reads |
| step.request {ladder, evidence_sha256}, step.lower {ladder} | core | climb pace (G17): at most one step up per 7 days; down at once |
| halt, venue.stop {v or ALL} | core, portal, deploy, sictl, root | immediate, risk-reducing |
| mail.send {template_id, urgency, fields} | core, sictl | rendered by sbox from fixed templates. Never the safe-box subject marker or a link to tcp/844. Fixed recipient; at most 60 an hour |
| pair.request, approvals.list, link.open {kind} | portal | e-mails a pairing code; lists pending items; returns the safe-box page URL for an action |
| key.check, key.generate, key.begin, key.submit, key.activate | sbweb only | key connect and renewal (MV22 behaviour, served on the safe-box page) |
| backup.public_key | core | the X25519 public key used for FN32 .tbk1 exports |

- Peers trader 1000, ai-* 1101-1109 and every workshop uid are always refused, and each attempt is recorded as a SECURITY_EVENT.
- No verb signs arbitrary bytes or returns a secret, a signature, a signed query or a session.

**sbgk.sock** (same folder; peers deploy 1003 and sictl 1007):
- release.assess {bundle_id};
- token.request {bundle_id, stage CANARY or FULL};
- promote.request {release};
- rollback.token {release} (always granted);
- sb_approval.open {sb_bundle_id};
- canary.status.

**attest.sock** (peers 1101-1109): one verb, attest (4.7).

**Latency targets on the router:**
- The gate adds at most 1.5 ms at p99 per write for Ed25519 and HMAC venues, and at most 7 ms for Bybit RSA. Basis: about 0.1 ms of laptop work (E22) times 5-6.3; the socket round trip is UNVERIFIED (U13). Measured in SI5 on amd64 and in SI10 on the router.
- P10 K6 (a), "lookup + trigger + evaluate < 1 ms", is untouched: the gate comes after it.
- K6 (b), frame-to-bytes-out of at most 25 ms on the router, now includes the gate.

### 4.5 The ceiling guard: GR-1 (the authoritative text; P4 AMENDMENT 8 pins the parts the engine mirrors)

**Data.** The guard uses only these sources:
1. sbox's own signed reads (4.6), its own private streams and the responses to the requests it signs;
2. its own keyless public streams and reads (mark price, 24 h ticker, best bid and ask, exchangeInfo or instrument lists, onboard dates, brackets);
3. attestations from runner uids;
4. files written by his acts or by image code in its own container.

It never reads core.db, core configuration or any number core computes.

**Notation per venue v** (Decimal; losses rounded up, equity and headroom rounded down):
- **E_v**: the sum over pools of min(wallet, margin balance) in USD. USDT and USDC count 1:1; coin pools are valued at the index.
- **E_v^day**: E_v at the last 00:00 UTC of the exchange-corrected clock, plus flows since then.
- **HWM_v**: the high-water mark net of flows, rebased when a drawdown rest ends.
- **R** = the sum of R_v, where R_v = the equity at the venue's first activation plus deposits minus withdrawals. R is never rebased.
- A wallet rise that the ledger read has not yet explained is held back until it is classified as a deposit or as PnL.
- **Per-order risk W.** Inputs: LIMIT price P, declared stop S (strictly on the loss side), quantity q in base units after the contract multiplier (or n contracts of size CS for inverse contracts), the venue's taker-fee ceiling f_v (default 0.0006) and the stop-slippage allowance a (default 0.002).
  - Linear: u = |P − S| + f_v (P + S) + a S, and W = q u.
  - Inverse: W = n CS (|P − S| / min(P, S) + 2 f_v + a) in coin, valued at the index.
  - An ADD sums the position's legs under its one declared stop.
- **A_v**: the remaining loss of v's open positions from mark to the tighter of their declared and acknowledged stops, plus PENDING entries at W. With no known stop, the isolated margin plus the liquidation fee is used.

**Effect.** The guard classifies every request itself and never trusts a declared effect. A declaration that disagrees with the request is refused (GUARD.ENVELOPE_MISMATCH).
- **RISK_REDUCING:** a cancel of our own client id; an order or algo carrying the exchange-enforced reduceOnly or closePosition flag (Bybit reduceOnly or closeOnTrigger; OKX reduceOnly); a leverage decrease; a protective stop at or tighter than the declared stop.
- **SETTING:** a leverage increase; marginType ISOLATED; mode writes while flat.
- **RISK_INCREASING:** everything else that can create exposure, including a stop looser than the declared stop.
- A SYSTEM-origin request may never be RISK_INCREASING.

**Checks** (RI = risk-increasing requests only; ALL = every request):

| Id | Scope | Rule | Refusal kind |
|---|---|---|---|
| G1 ALLOWLIST | ALL | host, method, endpoint row and parameter schema (4.6) | categorical |
| G2 PERMISSIONS | RI | A withdraw, transfer or any non-futures write permission that is ON or UNKNOWN on ANY venue blocks all venues. A key or account fingerprint that differs from his approved baseline blocks that venue until he approves it on the safe-box page. Renewing the same account's key needs no approval | race-prone |
| G3 SWITCHES AND FRESHNESS | RI | LIVE consent on; HALT off; the venue STARTED. Freshness limits: equity and positions at most 10 s old with exposure, at most 120 s when flat; protective orders at most 30 s; mark price at most 3 s. Not UNRESTORED (after an unclean restart, two full reads at least 10 s apart are needed). The journal is writable and the exchange clock offset is known | race-prone |
| G4 FORM | RI | LIMIT with a price (any time-in-force; post-only allowed). Never MARKET and never a conditional entry. ISOLATED. S strictly on the loss side of the guard's own mark. Any attached stop at or tighter than S | categorical |
| G5 AUTHORITY | RI | AI book: a registered authority (4.7) whose scope covers the coin and side, with now < valid_until and size_factor at most 1. MANUAL book: an open manual session, at most 20 risk-increasing orders an hour. DRILL: an attested DRILL consent, venue minimum size, 15 min | categorical |
| G6 PER-TRADE | RI | W_pos ≤ r_eff E_v, where r_eff = min(RISK_PER_TRADE 0.10, the guard step, the canary cap while in CANARY) | categorical |
| G7 LEVERAGE | RI and SETTING | L ≤ 50 and L ≤ floor(1 / ((B + 1) d + m)), with B = LIQ_BUFFER_MULT 3, d = abs(P − S) / P and m = 0.005. A leverage increase is checked against the open positions' entries and stops. POST-FILL check PF1: the exchange's own liquidation price must lie at least B·abs(entry − S) beyond S; otherwise adds on that symbol are blocked, core is asked to reduce, and he gets an e-mail | categorical (PF1: suspect) |
| G8 COUNT | RI | open positions plus pending entries over ALL venues ≤ OPEN_POSITIONS 10 | race-prone |
| G9 HEADROOM | RI | Per venue: A_v + W ≤ min(D_v, H_v), where D_v = DAILY_step E_v^day − max(0, E_v^day − E_v) and H_v = E_v − (1 − DD_step) HWM_v. Over all venues: sum_v A_v + W ≤ T, where T = sum_v E_v − (1 − TOTAL_LOSS 0.40) R | race-prone |
| G10 FAST | RI with ARMING authority | F_used + W ≤ FAST_step × sum_v E_v^day. F_used = today's realised loss of ARMING-origin positions plus their open at-risk | race-prone |
| G11 LATCHES | RI | Daily (D_v ≤ 0): block v until 00:00 UTC. Drawdown (H_v ≤ 0): block v, backstop B2, clear after 86,400 s with an HWM rebase. Total (T ≤ 0): block all venues, B2 on all, cleared only by his act. Fast: ARMING entries blocked until 00:00 UTC | race-prone |
| G12 PRICE AND LIQUIDITY | RI | P within his exec.entry.max_slippage_bps.<family> of the guard's mark or best price. 24 h quote volume ≥ his min_quote_volume_24h. Position notional ≤ his max_notional_share_of_volume_24h. Listing age ≥ his new_listing_cooldown_hours. Spread ≤ his max_spread_bps.<family> | race-prone (more than 5 an hour is reported as suspect) |
| G13 RATE | ALL | per-venue buckets at most 50% of the documented order limit, with 30% of that reserved for risk-reducing requests | race-prone |
| G14 PROTECTION FLOOR | cancels and amends of stops | Never cancel or amend the only acknowledged stop of an open position, unless a full reduce-only close is in flight or another verified stop covers at least the whole position at an equal or tighter price. Entries on a venue are refused while any of our positions there has gone 10 s after its first fill without an acknowledged stop | categorical |
| G15 SETTINGS | SETTING | marginType ISOLATED only. Mode writes only toward one-way, net or ISOLATED_MARGIN, and only while flat according to its own read | categorical |
| G16 CANARY | RI | While a CORE release is in CANARY: risk-increasing requests only on the canary venue; at most 2 canary positions; r_eff = max(0.25 × step, the risk of the venue's minimum order), never above the step | race-prone |
| G17 CLIMB PACE | all ladders | Steps: risk per trade 0.5, 0.75, 1, 1.5, 2, 3, 4, 5, 7, 10 %; daily loss 10, 12, 14, 16, 18, 20 %; drawdown 15, 17.5, 20, 22.5, 25 %; fast path 2, 4, 6, 8, 10 %. Up: at most one step per ladder per 7 days, on core's step.request. Down: at once. Any guard latch or core-reported automatic stop resets every ladder to its start (readme :168) | n/a |

- Risk-reducing requests face only G1, the reduce-only part of G13, and G14. They are NEVER refused because of latches, authority, staleness, HALT or the canary.
- **Categorical refusals are bugs of the requesting release.** The categorical rules are G1, G4, G5, G6, G7, G14 and G15, plus envelope mismatches. On such a refusal:
  - sbox marks the active program release SUSPECT (rollback trigger S1, 4.13);
  - core trips GUARD_DISAGREE on that venue (P4 AMENDMENT 8);
  - he gets an e-mail.
- P4's fence uses a 2% margin on the guard's figures (risk.guard.fence_margin), so a categorical refusal never comes from timing.

**Backstops** (risk-reducing only; his switch, default ON, Q6):
- **B1 PROTECT_MISSING.** Trigger: one of our positions with a declared stop shows no acknowledged stop in two reads at least 30 s apart (core's own deadline is 5 s). Action: sbox places the declared stop itself, client-id role `gps`:
  - Binance: STOP_MARKET closePosition;
  - Bybit: a reduce-only conditional order;
  - OKX: a reduce-only conditional algo order;
  - if the mark is already through the stop: a reduce-only close instead.
- **B2 FLATTEN.** Trigger: our positions still remain 120 s after a drawdown or total latch. Action: reduce-only closes, largest notional first, client-id role `gfl`. Bybit and OKX use the band-edge IOC as in MV18.
- Foreign positions (his own app trades) are never touched (P5 N11). Recon adopts `gps` and `gfl` orders as OWN.
- Every firing sends an URGENT e-mail and counts as a safety failure of the active release.

**Fail closed:**

| Condition | Effect |
|---|---|
| Vault locked or key missing | nothing is signed (KEY_MISSING) |
| Clock offset unknown | nothing is signed |
| View stale or UNRESTORED | risk-increasing refused; reducing signed |
| Journal unwritable | risk-increasing refused; reducing signed |
| attest.sock down | no new authority; registered authorities live until valid_until |
| Mail down | approvals stay pending; the page still works |
| sbox down | nothing is signed. Exchange-side stops keep protecting, the supervisor restarts sbox first, and core reports NTC.GATE_DOWN. This is the main single point of failure, stated plainly |

### 4.6 Endpoint allow-list

The authoritative list lives in trader_safebox/data/allowlist. Core's tables are planning copies, pinned as SUBSETS.

**Binance USD-M** (fapi.binance.com), with the COIN-M twins on dapi.binance.com under /dapi/v1:
- POST /fapi/v1/order:
  - a risk-increasing order is type LIMIT with a price, and timeInForce is one of GTC, IOC, FOK, GTX, GTD;
  - MARKET only with reduceOnly=true;
  - newClientOrderId matches OWN_CLIENT_ID_RE, with gps and gfl appended;
  - selfTradePreventionMode present; no priceMatch on risk-increasing orders; positionSide absent or BOTH.
- DELETE /fapi/v1/order (by origClientOrderId).
- PUT /fapi/v1/order (an amend of an entry is re-checked).
- POST /fapi/v1/algoOrder: algoType CONDITIONAL; types STOP_MARKET, TAKE_PROFIT_MARKET, STOP, TAKE_PROFIT or TRAILING_STOP_MARKET; closePosition=true or reduceOnly=true ONLY.
- DELETE /fapi/v1/algoOrder (by clientAlgoId).
- POST /fapi/v1/leverage (1..50).
- POST /fapi/v1/marginType (ISOLATED only).
- POST and PUT /fapi/v1/listenKey.
- Signed reads: the P5 4.5 list, by prefix /fapi/v1, v2, v3 and /dapi/v1, v2. On api.binance.com only GET /sapi/v1/account/apiRestrictions, the only /sapi row.
- COIN-M risk-increasing writes stay refused until P5 C-11's COIN-M algo parameters are VERIFIED (Q22).

**Bybit** (api.bybit.com, api.bytick.com):
- POST /v5/order/create:
  - category linear only;
  - Limit for risk-increasing orders; Market only when reduce-only;
  - orderLinkId OWN; positionIdx 0; smpType present;
  - a triggerPrice implies reduceOnly;
  - any stopLoss at or tighter than the declared stop.
- POST /v5/order/amend and /v5/order/cancel (by orderLinkId).
- POST /v5/position/set-leverage (buy = sell, at most 50).
- POST /v5/position/trading-stop (at or tighter than the declared stop; trailing allowed).
- POST /v5/position/switch-mode (mode 0) and POST /v5/account/set-margin-mode (ISOLATED_MARGIN), both only while flat.
- Signed reads: by prefix /v5/order, /v5/position, /v5/execution, /v5/account and /v5/market, plus /v5/user/query-api.
- WebSocket /v5/private is relay-only. /v5/trade is never opened.

**OKX** (www.okx.com and openapi.okx.com; WebSocket ws.okx.com:443):
- POST /api/v5/trade/order:
  - instId *-USDT-SWAP; tdMode isolated;
  - ordType limit, post_only, ioc or fok for risk-increasing orders;
  - market and optimal_limit_ioc only with reduceOnly;
  - clOrdId OWN; stpMode present.
- POST /api/v5/trade/amend-order and /api/v5/trade/cancel-order.
- POST /api/v5/trade/order-algo: conditional, oco or move_order_stop, with reduceOnly ONLY.
- POST /api/v5/trade/cancel-algos.
- POST /api/v5/account/set-leverage: mgnMode isolated, at most 50.
- POST /api/v5/account/set-position-mode (net_mode) and /api/v5/account/set-isolated-mode, both only while flat.
- Signed reads: by prefix /api/v5/account, /api/v5/trade, /api/v5/public and /api/v5/market.
- WebSockets private and business: relay only. The only outbound frames are login, subscribe and ping, all sent by sbox.

**Kraken Derivatives** (futures.kraken.com/derivatives/api/v3):
- sendorder, editorder, cancelorder and the leverage preference (at most 50).
- The paths, parameter schemas, private WebSocket and permission read come from kr-design (U10).
- Until they are pinned, every Kraken WRITE is refused (fail closed).

**Refused by name, everywhere.** This check runs before the allow rows and is pinned by a frozen test:
- batch orders (create, amend, cancel);
- cancel-all, mass-cancel, cancel-all-after and countdownCancelAll (no dead-man switch: P5 and MV C24);
- priceMatch on entries;
- positionSide dual; multi-assets; positionMargin; add-margin and set-auto-add-margin;
- listenKey DELETE; /order/test;
- every /sapi path except the one GET;
- every spot path or category;
- every path containing withdraw, transfer, convert, sub-account, asset, lending, earn, loan, copytrading, tradingBot or sprd;
- Bybit /v5/user/* writes (update-api can change key permissions, DOC);
- OKX /api/v5/asset/*, /users/*, /finance/* and close-position;
- Kraken POST /derivatives/api/v3/withdrawal (DOC).

**Rule on the sets.** Writes are EXACT rows. Signed reads are free under their prefixes, so a new feature read never needs his approval. A new write row is a safe-box change.

### 4.7 Brain authority, attested

**Attest frames.** Every runner (trader-brain, uids 1101-1109) sends one frame to attest.sock for every FINAL, RISK, BULL, BEAR, ARMING, DRILL_CONSENT and CODE_REVIEW result. The frame carries:
- provider_id (must match the peer uid), call_id, episode_id, call_kind, role, model, cli_version;
- charter_core_sha256 (the runner hashes the system text it wrote);
- prompt_sha256, answer_sha256 and answer_bytes (at most 64 KiB);
- t_start_ns and t_end_ns.

The runner's attest module is CORE class, covered by frozen tests (tests/invariants/test_attest.py).

**Registration.** When core journals a plan or an arming, it calls authority.register(ref, kind, call_ids, episode_id). sbox then:
1. checks that the calls are attested, are less than 2 h old and belong to one episode;
2. checks roles FINAL and RISK (plus at least one BULL or BEAR for a PLAN, brain C22) from at least 2 distinct provider uids, none of them the local model (brain M43);
3. checks that every charter_core_sha256 equals the stored charter-core hash;
4. parses the frozen AuthorityStatement v1 sub-object from the FINAL answer bytes ITSELF: {kind PLAN, ARMING or TWO_LEG; symbols; families; excluded_symbols; exclude_venues; sides; size_factor; valid_until_utc_ms};
5. caps valid_until (ARMING 3,600 s; PLAN and TWO_LEG 86,400 s; DRILL 900 s);
6. stores the authority; the first write wins.

Armings are registered when they are made, so a fire costs one dictionary lookup.

**Honest limit.** Attestation proves that a real multi-brain call produced the authority, at uids core cannot impersonate. It does not prove that core's prompt was honest. A coordinated hostile change to both the runner and core could still forge an authority; that is why the runner's attest module is CORE class with frozen tests.
