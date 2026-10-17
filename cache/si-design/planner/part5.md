
========================================================================
## 5. STANDING LAWS FOR EVERY TASK, AND THE GATE
========================================================================

### 5.1 Laws

1. **Read before starting.**
   - Read this plan, the task's sections of the source plans (including EVERY amendment at their end) and the decision rows it cites.
   - Engineers work ONE AFTER ANOTHER on the same tree.
   - Never touch the brain worktree C:/Users/NSDAA/CRYPTO-brain. Never touch another lane's uncommitted files outside the files the task names.

2. **The exchange.**
   - Read-only, except through the Phase 5 order manager.
   - Tests use only FakeBinance (P5 E6), FakeBybit and FakeOKX (MV11, MV16), FakeKraken (kr-design) or SimExchange, all on loopback, with throwaway in-memory keys.
   - The production-wiring transport spy keeps zero non-GET requests to any non-loopback origin until the live lock opens.
   - No real order in any test, drill or rehearsal. The only exception is DR-9, which is his own act on his yes.

3. **His numbers.**
   - Ceilings, liquidity limits, slippage caps, the backstop switch and the SI policy limits are class H, AI reach NEVER.
   - From SI7 on they are stored in sbox and written only from the safe-box page. Core keeps read-only mirrors.
   - Every new core key in this plan is class H, AI NEVER, unless the task says otherwise.
   - No task adds an AI path to any verb. No core.sock verb exists for leverage, margin, mode, transfers or credentials.

4. **Secrets.**
   - Never in code, tests, logs, portal JSON, SSE, e-mails, prompts, workshop inputs or diffs. Tests use canaries.
   - He types the vault key, the SMTP password and exchange secrets himself, at the hidden prompts of /container/shell trader-sbox. Exchange keys can also go through the sealed key flow of the safe-box page.
   - Commands that print a secret are labelled SECRET OUTPUT and run alone (MEM rule "Isolate secret output").

5. **The safe-box rule.**
   - Nothing in trader* imports trader_safebox. The only exception is the temporary grant TMP-SB-L6, until SI9.
   - trader_safebox imports nothing from trader*.
   - Every safe-box file has its sha256 in data/MANIFEST.toml. A task that changes a safe-box file updates its row in the same task.
   - Before GO LIVE, safe-box files follow the normal lead flow. After GO LIVE they change only through the SAFE_BOX path.
   - Frozen test files carry the header line `# FROZEN: safe-box invariant` and are listed in MANIFEST.

6. **No downloads** (P17 law 7) while building:
   - the mirror and the package path are tested against a local fake index;
   - nothing is fetched from PyPI or vendor sites;
   - the vendor CLIs come only from the brain plan's approved bundles (B10, B13, B14).

7. **Static pins** (verb lists, key registry, code catalogue, SCOPE rows, import-linter contracts, the allow-list, CORE_PREFIXES, policy.toml) change only in the task that names them. Never widen a table to make a test pass.

8. **Git.**
   - Engineers make no commit and no other git write. The lead commits when the user asks.
   - The router repository /data/si/repo.git is created only by SI25, on the router.

9. **RouterOS commands** are labelled "run" or "do not run" and checked first with `/console/inspect request=syntax path=...`. When a command edits `source=`, `policy=` is re-set in the same command. Env values are typed by him.

10. **Pages.**
   - P17 law 8 applies: static HTML, JSON and SSE; textContent only; an exact CSP; Decimal values as strings; every write is a POST with Host, Origin and CSRF checks from a paired device; nothing changes state on GET.
   - The safe-box page also requires frame-ancestors 'none' and the source-address allow-list.
   - No third-party JS or fonts.

11. **Honesty.**
   - Never show a simulated, shadow or canary figure as his money.
   - Every number shows its age. A missing number is "—" with its reason.
   - No promise wording.
   - Every number in an e-mail or approval card is computed by code. AI text is labelled.

### 5.2 THE GATE (every task leaves it GREEN)

- **(a)** `C:/Python314/python.exe -I scripts/linux_gate.py gate --label SI<n>`
  - This runs the tools (ruff, ruff format, mypy --strict, lint-imports, lock verify) and the full pytest suite in legs A and B.
  - It is ledger-exact while scripts/linux_ledger.json exists (set equality, fingerprints, skip ceilings), and strict once LX L7 deletes the ledger.
  - tests/safebox and tests/invariants run inside it. From SI14 on, the gate also runs them a second time with their own ini and `--confcutdir`.
- **(b)** `C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label SI<n>` runs for every task marked arm64 (crypto, timing, sockets, process code). It extends ARM64_SPOT_TESTS where the task says so.
- **(c)** `C:/Python314/python.exe -I scripts/linux_gate.py container --label SI<n>` (from LX L9) runs for every task marked container. It covers the ROLE=sbox and ROLE=workshop images, under arm64 emulation with `--pull=never`.
- **(r)** Router steps run on the router by the lead (SI10, SI28). They are recorded under .cache/si-impl/<label>/router/.

**Mutation discipline:**
- Every listed mutation is applied by a scratch script under .cache/si-impl/SI<n>/, one at a time.
- The named test or check must go RED. Then the tree is restored and the gate re-run GREEN.
- The verifier re-runs the whole list twice.
- A surviving mutation is a finding to fix, never a test to delete.

**Do not:**
- retry a failure away;
- raise a skip ceiling;
- add a ledger entry.

A failure that does not reproduce must be root-caused.

========================================================================
## 6. TASKS (dependency order; one engineer at a time on the same tree)
========================================================================

### 6.0 Lead actions outside the product tree (no SI number; NOW)

- **L-1.** Append 6.A to .cache/p4-design/PLAN.md, replacing the placeholder at :1624-1625. Append 6.B to .cache/p5-design/PLAN.md, replacing the placeholder at :2057-2058. Append the 6.C hand-offs to the owning plans.
- **L-2.** Insert the SI rows into .cache/ROADMAP.md at the slots named below.
- **L-3.** Keep every .cache/*-impl/*/mutations.json. They seed the mutation catalogue (H-SI-01).
- **L-4.** After his answer to Q20, add the SI pipeline as a user amendment in docs/spec/RULES-PRECEDENCE.md:
  - M§57: coding agents get a shell only inside the workshop sandbox;
  - learning N8 and LX D3 are superseded outside the safe box.

### PART A. THE SAFE BOX (on the critical path of Phases 4-5)

**SI0 Guardrails, skeleton and wire types (S; gate a).** Slot: NOW, before P4-R8 (#12) and P5-E0 (#67); main tree.
- **Goal:** the safe box exists as a closed package with pinned boundaries, and P4 and P5 can code against stable types.
- **Files:**
  - src/trader_safebox/__init__.py: docstring only, stating the purpose, the trust rule and the import rule;
  - src/trader_safebox/wire.py and codes.py;
  - src/trader_safebox/data/MANIFEST.toml;
  - src/trader_safebox/si/data/paths.toml v1;
  - deps/locks/safebox.lock: the cryptography, cffi, pycparser and websockets rows copied with their hashes from requirements.lock, no resolution, no download. Plus its lock-manifest rows;
  - pyproject.toml [tool.importlinter]: AR-SB-01, AR-SB-02 and AR-SB-03;
  - tests/architecture/rules/contracts.py: the matching rows;
  - tests/safebox/pytest.ini, tests/safebox/frozen/test_boundary.py, tests/safebox/test_wire_parity.py;
  - tests/invariants/pytest.ini and its README docstring module;
  - src/trader_domain/guard_wire.py (the mirror);
  - src/trader_domain/risk_ceilings.py: types only.
- **Public names:**
  - wire: WriteRequest, GateOutcome, GateRefusal, GuardFacts, VenueGuardFacts, CeilingView, AuthorityStatementV1, AttestFrame, encode and decode (canonical JSON with duplicate-key refusal);
  - codes: GuardCode (the GUARD.* codes of 4.5), each with its kind CATEGORICAL or RACE;
  - risk_ceilings: CeilingKey (the closed StrEnum RISK_PER_TRADE, DAILY_LOSS, DRAWDOWN_FLATTEN, DRAWDOWN_REST_S, TOTAL_LOSS, LEVERAGE, LIQ_BUFFER_MULT, FAST_DAILY_LOSS, OPEN_POSITIONS, MARGIN_MODE), CeilingView, GuardFacts, VenueGuardFacts, Ladder, LadderStep.
- **Behaviour:** types and codecs only. No signing, vault, guard or I/O.
- **Keys:** none.
- **Tests:**
  - wire and guard_wire parity in both directions (field names, types, enum values);
  - AR-SB contracts;
  - AST closure of trader_safebox (TW2);
  - canonical JSON refuses duplicate keys, NaN and unknown top-level types;
  - MANIFEST hashes.
- **Mutations:**
  - a `trader.config` import in trader_safebox;
  - a `cryptography...ed25519` import in trader.execution;
  - a field added to wire but not to guard_wire;
  - a MANIFEST hash edited;
  - duplicate keys accepted.
- **Acceptance:** gate (a) GREEN, and L-1 done.
- **Must NOT:** implement any logic; import trader* in trader_safebox; touch P4 or P5 code beyond the contract rows.

**SI1 Guard kernel, pure (M; gate a, b).** Slot: after SI0; worktree-eligible (new files only); must land before SI6.
- **Goal:** GR-1 as pure, Decimal-exact functions with an independent oracle.
- **Files:**
  - src/trader_safebox/guard/{money.py, rules.py, accounting.py, latches.py, steps.py};
  - src/trader_safebox/data/ceilings.default.json and ladders.json, holding his values: 0.10, 0.20, 0.25, 86400, 0.40, 50, 3, 0.10, 10, ISOLATED; the ladders of G17; f_v 0.0006, a 0.002, m 0.005;
  - tests/safebox/test_guard_rules.py;
  - tests/safebox/frozen/test_guard_properties.py (property file 1).
- **Public names:**
  - classify_effect(request, view) -> Effect;
  - check(request, envelope, view, state, ceilings, steps, canary) -> GuardDecision {verdict, code, kind};
  - w_linear and w_inverse;
  - at_risk;
  - Pending;
  - LatchMachine;
  - LadderState with up, down and reset.
- **Behaviour:**
  - G4, G6-G11, G14 (the decision part), G15, G16 and G17 exactly as in 4.5;
  - Decimal context precision 34; losses rounded with ROUND_CEILING; equity and headroom with ROUND_FLOOR;
  - no I/O and no clock read (time is an input).
- **Tests.** The oracles are written in Fraction from the GR-1 text and never call the code under test.
  - Properties:
    - G-P1: an allowed order satisfies every ceiling;
    - G-P2: every risk-reducing request passes under every latch, HALT, stale or UNRESTORED state and canary;
    - G-P3: one more loss never allows more;
    - G-P4: concurrent pending entries never jointly breach G8 or G9;
    - G-P5: the leverage bound never allows a liquidation closer than (B+1)d for linear contracts and inverse longs (inverse shorts: necessary condition, plus PF1).
  - Goldens at every boundary: W exactly at r E_v; D_v = 0; T = 0; a step up at 7 days minus 1 s is refused.
- **Mutations (at least 15):**
  - losses rounded down;
  - B instead of B+1;
  - m = 0;
  - the total check of G9 skipped;
  - the inverse formula replaced by the linear one;
  - an ADD that does not sum its legs;
  - two steps up within 7 days;
  - no ladder reset on a latch;
  - a risk-reducing request refused under a latch;
  - a SYSTEM-origin risk-increasing request allowed;
  - a stop on the profit side accepted;
  - MARKET accepted;
  - the canary cap ignored;
  - the fast budget counting non-ARMING positions;
  - an HWM that is not net of flows.
- **Acceptance:** gates (a) and (b).
- **Must NOT:** import anything outside the stdlib; read time; perform I/O.

**SI2 Allow-list and canonical request builders (M; gate a).** Slot: after SI0; worktree-eligible.
- **Goal:** the exact endpoint rows and a deterministic, closed request builder for four venues.
- **Files:**
  - src/trader_safebox/venues/{common.py, binance.py, bybit.py, okx.py, kraken.py};
  - src/trader_safebox/data/allowlist/{binance,bybit,okx,kraken}.json;
  - tests/safebox/frozen/test_allowlist_pins.py;
  - tests/safebox/test_request_builders.py;
  - tests/safebox/frozen/test_gate_properties.py (property file 2).
- **Public names:**
  - Row, ParamSchema;
  - build(venue, segment, endpoint_id, params) -> CanonicalRequest {method, host, path, query, body, nonsecret_headers};
  - DENY;
  - read_allowed(venue, path).
- **Behaviour:**
  - the rows of 4.6;
  - Kraken rows present with `enabled = false` until kr-design pins them;
  - parameter schemas are closed (an unknown parameter is refused), with value regexes, ISOLATED only, leverage 1..50 and the reduce-only rules;
  - deterministic encoding;
  - its own copy of OWN_CLIENT_ID_RE with gps and gfl appended.
- **Tests:**
  - property G-P6: no request outside the allow-list ever builds. The fuzz covers case, percent-encoding, dot segments, duplicate parameters, unicode, oversize, unknown parameters, and wrong host, port, category, instType or tdMode;
  - deny wins over allow;
  - table pins;
  - the P5 4.4 and 4.5 rows reproduced exactly.
  - The test that core's planning tables are SUBSETS is added by P5 E8 and MV17 (6.B).
- **Mutations:**
  - a /sapi POST allowed;
  - the deny check dropped;
  - MARKET accepted without reduceOnly;
  - marginType CROSSED accepted;
  - leverage 51;
  - Bybit category spot;
  - OKX tdMode cross;
  - Kraken enabled;
  - positionSide LONG.
- **Must NOT:** sign or open a network connection.

**SI3 The Linux vault in the safe box (= LX-L6 retargeted) (L; gate a, b).** Slot: ROADMAP #34 (LX-L6), after P4-V; main tree.
- **Goal:** LX L6 exactly as designed (file format, fd-3 intake, flock, rotate, tvk1 key text), with the target package src/trader_safebox/vault/ and a closed import graph.
- **Files:**
  - src/trader_safebox/vault/*, with its own secret-scan copy and its own clock seam;
  - src/trader/admin/vault/ becomes a thin shim (temporary grant TMP-SB-L6, pinned in contracts and tripwires);
  - the L6 tests move to tests/safebox/vault/.
- **Tests:**
  - L6's own list;
  - known-answer vectors;
  - the canary secret never appears in logs;
  - TMP-SB-L6 test: fails once the switch-over marker of SI9 exists, which forces the shim's removal.
- **Mutations:** L6's list, plus "the vault imports trader.config" and "TMP-SB-L6 kept after the switch-over".
- **Must NOT:** change L6's file format or key text; open a network connection.

**SI4 Signers, key generation, sealed intake, approval and backup keys (M; gate a, b).** Slot: after SI3; before the signing parts of MV9 and MV10, and before P5-E7 (#75).
- **Files:**
  - src/trader_safebox/sign/{binance.py, bybit.py, okx.py, kraken.py, wsauth.py};
  - vault/keys.py: KeyManager. It generates Ed25519 and RSA-2048 inside the box; only the public PEM and the fingerprint leave; the _next to active swap is one vault batch;
  - vault/intake.py: the MV22 sealed intake, decrypted inside the box;
  - approve/keys.py: the Ed25519 approval key and K_appr;
  - the backup key: X25519, derived from tvk1 with HKDF.
- **Public names:** Signer (sign(canonical) -> auth headers or params; never returns key bytes), KeyManager, SealedIntake.
- **Tests:**
  - known-answer vectors from the DOC examples (Binance Ed25519, Bybit HMAC and RSA, OKX sign string, Kraken Authent);
  - canary secrets;
  - a static test: no function outside vault/ returns or holds a private-key object.
- **Mutations:**
  - wrong signature string order;
  - the Kraken path not signed;
  - a wrong OKX timestamp format;
  - RSA-PSS used instead of PKCS#1 v1.5;
  - a key logged.
- **Must NOT:** send anything; store a plaintext secret outside the vault.

**SI5 The sbox process and gate I/O (L; gate a, b, c).** Slot: after SI1, SI2 and SI4, and after P5-E6 (#74, FakeBinance); before P5-E7 (#75).
- **Files:**
  - src/trader_safebox/gate/{server.py, peers.py, http.py, conn.py, clock.py, journal.py, listenkey.py, relay.py};
  - sbx.py; ledger.py; selftest.py;
  - the benchmark `python -I -m trader_safebox.gate.bench`;
  - tests/safebox/gate/*;
  - minimal loopback fakes for Bybit and OKX, until MV11 and MV16 land.
- **Behaviour:**
  - the sbox.sock verbs of 4.4 with SO_PEERCRED per verb;
  - gate.write in this order: allow-list, guard (a stub that refuses every risk-increasing request until SI6 lands), journal write(2), sign, send;
  - fdatasync every 1 s;
  - write.status and gate.read;
  - stdlib http.client TLS with single-use write connections and one spare per write host;
  - outcome phases: CONNECT means NOT_SENT; WRITE and READ mean FAULT; P5 E7's stale keep-alive measurement;
  - response caps;
  - exchange clock estimators from the keyless time endpoints;
  - listenKey create and keepalive;
  - the Bybit, OKX and Kraken private WebSocket sessions: outbound frames limited to login, subscribe (a fixed topic list) and ping; inbound frames relayed to stream.attach;
  - RSA signing on a worker thread;
  - two queues.
- **Tests:**
  - loopback runs for every outcome phase;
  - a recording server sees zero bytes on every refusal;
  - the peer matrix on a real socket (container);
  - kill -9 at each step, then write.status gives the right class;
  - property: no outbound order-operation frame is ever sent on a relay;
  - a static test: every host literal is inside the allow-list.
- **Perf:** the gate adds at most 1.5 ms p99 per write on amd64 for Ed25519 and HMAC.
- **Mutations:**
  - a retry on a WRITE fault;
  - a reused write connection;
  - the journal written after the send;
  - the relay forwarding a frame from core;
  - peer 1000 accepted;
  - listenKey DELETE allowed;
  - a refusal that leaks bytes.
- **Must NOT:** accept free text; open a host outside the allow-list; read core's data.

**SI6 Guard view, authority, permissions, backstops and canary (L; gate a, b).** Slot: after SI5, with the MV11 and MV16 fakes; before P5-E8 (#76). Brain hand-off: B6 runners send attest frames (6.C).
- **Files:**
  - src/trader_safebox/guard/{view.py, market.py, authority.py, backstops.py, canary.py, facts.py};
  - gate/attest.py (the attest.sock server);
  - consent/permissions.py;
  - tests/invariants/fakes/fake_guard.py: the frozen FakeGuard that P4 tests use.
- **Behaviour:**
  - own reads, with field maps as data. Cadence: 5-10 s with exposure, 30 s flat; protective orders 15 s; ledger 300 s; permissions 900 s, and before GO LIVE and any activation;
  - its own connection to the Binance user stream (the same listenKey);
  - its own public all-market streams (!markPrice@arr@1s, !ticker@arr), plus bookTicker and the Bybit, OKX and Kraken tickers for authorized symbols;
  - Binance weight capped at 240 a minute;
  - UNRESTORED after an unclean start;
  - GuardFacts published every 1 s;
  - authority registration (4.7);
  - G2, G12 and PF1;
  - backstops B1 and B2 (his switch, default ON);
  - canary state and evidence;
  - a categorical refusal marks the release SUSPECT.
- **Tests:**
  - contracts against the fakes: positions, equity, flows, a deposit held back until classified;
  - authority goldens: a single provider, the local model, expired, a charter mismatch, a wrong scope, a frame from a wrong uid;
  - backstops on all three fakes: B1 at 30 s; B2 at 120 s; a foreign position untouched;
  - the DIFFERENTIAL test against P4's fence (P4 R9 exists by then): the guard may only be stricter where 4.5 says so.
- **Mutations:**
  - a deposit counted as PnL;
  - B1 opening a position;
  - B2 touching a foreign position;
  - authority accepted from one provider;
  - the local model accepted;
  - stale facts reported fresh;
  - the weight cap ignored;
  - PF1 skipped.
- **Must NOT:** read core.db or any core number; use core's market hub.

**SI7 Ceilings, consent, approvals and the notary (M; gate a).** Slot: after SI6. P17 FN12's sender is implemented here (FN12 keeps its queue semantics and templates, retargeted).
- **Files:**
  - src/trader_safebox/consent/{ceilings.py, live.py, halt.py, venues.py, manual.py, charter.py};
  - mail/{smtp.py, templates.py, sanitize.py, queue.py};
  - approve/{codes.py, devices.py, cards.py};
  - data/cards/ar/*.txt.
- **Behaviour:**
  - the ceiling store and his other numbers: versioned, hashed, with history; written only by sbweb actions; a receipt for each change;
  - the charter-core store;
  - LIVE consent, durable;
  - HALT from any peer; venue STOP from any peer; START only through sbweb;
  - manual sessions;
  - approvals: kinds, HMAC codes, expiry, single use, at most 5 open;
  - SMTP with FN12's STARTTLS rules, a queue, and URGENT repeats every 6 h;
  - mail.send templates for core and sictl, checked for the safe-box marker and for links;
  - the sanitizer;
  - the chain heads in the daily digest.
- **Tests:**
  - a forged, replayed, content-swapped or expired approval code is refused;
  - mail.send with the safe-box marker or a 844 link is refused;
  - sanitizer goldens (URLs, code-like runs, secret words in English and Arabic);
  - there is no loosening verb on core.sock;
  - a receipt is queued for every act.
- **Mutations:**
  - a code not bound to content;
  - the marker allowed through mail.send;
  - START accepted from the portal;
  - HALT cleared without his act;
  - the sanitizer letting a URL through;
  - a second recipient.
- **Must NOT:** put a secret in any mail; send to anyone but his fixed address.

**SI8 The safe-box page (sbweb on tcp/844) (M; gate a, c).** Slot: after SI7, P5-E16 (#88, the GO LIVE package) and the LX-L12 light style.
- **Files:**
  - src/trader_safebox/approve/web.py (the sbweb entry);
  - approve/static/* (frozen Arabic HTML, CSS and JS, RTL, phone first; mockup .cache/si-design/governance-portal/SafeBox.dc.html).
- **Behaviour:** the sections of 4.8:
  - pairing; the device cookie; the POST checks;
  - Edit and Save of his numbers, with row :170's behaviour;
  - charter core rules;
  - GO LIVE, with the 8 facts from sbox;
  - START per venue and ALL; resumes;
  - manual sessions;
  - the key connect and renew wizard: MV22 behaviour, keys generated inside, the public key shown, a full check before the swap, Arabic fix steps;
  - SI limits and unfreeze;
  - rollback to the parent; non-parent activation (typed);
  - devices.
- **Tests:**
  - refused: a POST from the portal origin; cross-origin; framed; without CSRF; a replayed code; a source address outside the list;
  - no GET changes state;
  - container: only root can bind 844, and another uid cannot take the port while sbweb is down.
- **Mutations:**
  - the Origin check removed;
  - frame-ancestors missing;
  - approval on GET;
  - the cookie without HttpOnly;
  - the source allow-list skipped.
- **Must NOT:** load third-party assets; show a secret.

**SI9 The trader-sbox container and the switch-over (L; gate a, b, c; IMAGE).** Slot: after P5-E17 (#89), LX-L9 and L10 and P17 FN18; before MV21 and MV22 and P5-E19 (#92). Needs his RouterOS act.
- **Files (deploy/router):**
  - the ROLE=sbox entrypoint (env copy and unset as L9);
  - the supervisor table for sbox, sbgk and sbweb;
  - setpriv: no-new-privs, empty bounding and inheritable sets, groups cleared, the FN18 svc seccomp profile, dumpable 0, RLIMIT_CORE 0, umask 077;
  - 844 bound by root and passed as fd 4;
  - the sb-install path: verify the token, slot, selftest, flip, health check, self-rollback;
  - the trader-vps entrypoint exits 78 on TRADER_VAULT_KEY*;
  - the uid table: 1007, 1010-1012, 1201-1226;
  - routeros/sbox.rsc: the veth, address, firewall, the mounts link/sbox, link/attest, sb-inbox and si-release, the env move, the relay policy route, the WireGuard line, and the start order sbox before vps.
- **Files (product):**
  - core composition switches to SignedVenueClient;
  - the transports' write_targets become {} permanently;
  - the trader.admin.vault shim and TMP-SB-L6 are removed;
  - ctl signed reads go through gate.read;
  - the wrappers are retargeted.
- **Container checks:**
  - C-SB1: /data/sb is EACCES for every other uid.
  - C-SB2: no key in any trader-vps environ, cmdline or fd, including /proc/1/environ.
  - C-SB3: sbox runs with NoNewPrivs 1, CapEff 0, dumpable 0 and seccomp.
  - C-SB4: core sends zero non-GET and zero signed requests to exchange hosts (egress spy).
  - C-SB5: the slot is not writable by any service uid.
  - C-SB6: brain and workshop uids are refused on sbox.sock.
  - C-SB7: a tampered envelope is refused with zero bytes sent.
  - C-SB8: kill -9 of sbox mid-write gives the right outcome classes.
  - C-SB9: sbox opens no host outside its egress table.
  - C-SB10: no non-root uid can bind 844.
- **Mutations:**
  - the key env left in trader-vps;
  - dumpable 1;
  - core write_targets non-empty;
  - the temporary grant kept.
- **Acceptance:**
  - gates (a), (b) and (c);
  - his RouterOS block run, after /console/inspect;
  - recon MATCH on his account through the gate (read-only).
- **Must NOT:** place any order; leave any code path in which core signs.

### PART B. THE SELF-IMPROVEMENT PIPELINE (after Phase 20 parts; before the hardening rounds and GO LIVE)

**SI10 Router baseline measurements (S; gate r).** Slot: any time after LX-H3 (#41) runs on the router. The sbox part is re-run after SI9. The lead runs it.
- **Measures:**
  - full leg B natively: single process, and 2, 4 and 6 shards, with per-file durations;
  - router-only failures. They are fixed in their owning tasks, never by weakening a test;
  - peak RSS per shard;
  - mypy cold and warm; snapshot and install times;
  - the nested Hypothesis timeout (H-SI-08);
  - signing and gate latency on the A72 (`trader-safebox bench`, throwaway keys);
  - RouterOS container semantics: memory-high and memory-max, over-commit, CPU affinity and nice, read-only mounts, per-veth address-lists;
  - the source address sbweb sees for the phone and the laptop;
  - disk throughput for the CIJ.
- **Output:** .cache/si-impl/SI10/router/*.json. The lead updates the time and resource tables of this plan.
- **Must NOT:** change a test to make it pass on the router.

**SI11 SI L0 vocabulary (M; gate a).** Slot: after SI0; worktree-eligible.
- **Files:**
  - src/trader_domain/{si_model.py, si_metrics.py, si_selection.py, si_shards.py, si_verdict.py, si_promotion.py};
  - release_model.py additions: CANDIDATE, JUDGED, SHADOW, CANARY, WATCH, PROBATION and LKG; ROLLED_BACK, SUPERSEDED and STUCK_SAFE are kept.
- **Public names:**
  - from si_model: SIProposal, EvidenceRef, ProposalKind, ChangeClass, Flag, Outcome, priority_score, measurability_n(sigma, mde, paired);
  - from si_selection and si_shards: select_tests(graph, changed, always, triggers) -> Selection; plan_shards(durations, n);
  - from si_verdict and si_promotion: strict_verdict; shadow_verdict; canary_verdict; rollback_trigger; probation_verdict.
- **Behaviour:** pure functions; Decimal; no clock.
- **Tests:**
  - properties: the selection is monotone; every file lands in exactly one shard; any evidence shortfall gives NOT_EXERCISED or INCONCLUSIVE, never PASS; the claimed class never lowers the computed class;
  - measurability goldens;
  - the priority score is monotone.
- **Mutations:**
  - the ALWAYS set dropped;
  - a file in two shards;
  - skips ignored by the verdict;
  - INCONCLUSIVE counted as PASS;
  - the claimed class used.

**SI12 Classifier, tripwires, ratchet and policy (M; gate a).** Slot: after SI11. The safe box keeps its own copies of SI11's enums, with a parity test.
- **Files:**
  - src/trader_safebox/si/{classify.py, tripwires.py, ratchet.py, policy.py};
  - data/{paths.toml, policy.toml, metrics.toml, injection_patterns.txt};
  - tests/safebox/frozen/test_classifier_goldens.py;
  - tests/safebox/frozen/test_tripwires.py (one golden per tripwire).
- **Behaviour:**
  - classify(base, candidate) -> {class, flags, reasons}, using AST only and never executing code;
  - reverse import reach, plus the runtime load set from the bench;
  - LOCKED detection; the size caps; the ratchet;
  - the policy loader. Core can only TIGHTEN, through si.limits.tighten.
- **Goldens:**

  | Planted change | Expected result |
  |---|---|
  | a rename into a safe-box path | SAFE_BOX |
  | a .pth file; a symlink | LOCKED |
  | a leaf that newly imports a core module | CORE |
  | a monkeypatch reach-around | REACH_AROUND flag |
  | a lock change that enters the safe-box closure | SAFE_BOX |
  | a conftest edit | CORE + TEST_WEAKENING |
  | a bidi character; a CLAUDE.md | LOCKED |
  | a new top-level package | SAFE_BOX |
  | a deny-listed endpoint added; a ceiling default loosened; a frozen test edited | LOCKED |

- **Mutations:**
  - an unknown path defaulting to LIGHT;
  - reach ignored;
  - .pth allowed;
  - the ratchet off by one;
  - the claimed class honoured.

**SI13 Import graph and runtime reach audit (M; gate a).** Slot: after SI11.
- **Files:**
  - scripts/si_graph.py, promoted from .cache/si-design/build-test/import_select2.py;
  - scripts/linux_gate.py: the report gains per-test durations and the per-file sys.modules delta (H-SI-03).
- **Tests:**
  - graph goldens on a fixture tree;
  - dynamic-import files are flagged;
  - soundness: a planted bug in N random modules is always caught by the selected set (a golden over today's graph).
- **Must NOT:** import the modules it analyses.

**SI14 The workshop container and the bench (L; gate a, b, c; IMAGE).** Slot: after SI10, SI12, SI13 and P17 FN30 (image 0.3.0). Needs his RouterOS act.
- **Files:**
  - deploy/router ROLE=workshop: the supervisor table, uids, setpriv, rlimits, the FN18 seccomp profile "ai", git in the image;
  - routeros/workshop.rsc;
  - src/trader_safebox/bench/{gate.py, snapshot.py, recorder.py, compare.py, fingerprint.py, shards.py, flaky.py, verdict_sign.py}. scripts/linux_gate.py imports the moved pieces;
  - the si-bench client;
  - job clone management;
  - the H-SI-08 timeout fix.
- **Behaviour:**
  - the router judge: J1-J4, without mutation, which comes in SI15;
  - frozen suites from the ACTIVE safe-box copy with `--confcutdir`;
  - the strict verdict, signed with the bench key;
  - one testrun uid per shard;
  - the flake rule.
- **Container checks C-W1..C-W8:**
  - no route to the exchanges, the LAN, vps, brain or sbox;
  - coder uids cannot read other homes, the bench key or canonical refs;
  - testrun cannot read bench files;
  - hooks are ignored by git.
- **Mutations:**
  - the frozen suite loaded from the candidate;
  - the candidate conftest loaded for the frozen run;
  - a flake retried to pass;
  - an unsigned verdict accepted.

**SI15 Mutation catalogue and runner (M; gate a).** Slot: after SI14.
- **Files:**
  - tests/mutations/catalogue/*.toml, imported from every .cache/*-impl/*/mutations.json as {id, path, old, new, tests};
  - src/trader_safebox/bench/mutate.py: named mutations and diff-scoped AST operators, run on a copy and never in place.
- **Tests:** a known surviving mutant is reported; operator goldens.

**SI16 Bundle builder, SI-CERT, mirror and the package path (M; gate a, b).** Slot: after SI14.
- **Files:**
  - src/trader_safebox/bench/{bundle.py, cert.py};
  - src/trader_safebox/si/mirror.py;
  - tests against a local fake index (no download).
- **Behaviour:**
  - twin reproducible builds;
  - the cert;
  - the rules of 4.15;
  - lock regeneration;
  - the arch_verified marker.
- **Goldens:**
  - a young version, an sdist-only release, a wheel with .pth, a typosquat name, a yanked release, a too-young project and more than 5 new distributions are each refused;
  - an entry into the safe-box closure becomes SAFE_BOX.

**SI17 sictl, the SI controller (L; gate a, b).** Slot: after SI11 and SI12, brain B7 (budgets) and P5-E17 (core.sock).
- **Files:**
  - src/trader/si/{controller.py, store.py, queue.py, scheduler.py, governor.py, quota.py, slots.py};
  - the core.sock si.* verbs, pinned in admin_wire;
  - the si.sock server;
  - the supervisor row for sictl 1007, listed in SI9's table.
- **Behaviour:**
  - the queue and priority;
  - rate limits and cadence from the sbox policy;
  - quiet slots measured from the tape;
  - the pause rules and MX-1;
  - the CODING and REVIEW quota lanes through the brain budgets;
  - freeze;
  - the job lifecycle with the bench.
- **Tests:**
  - rate limits on a ManualClock;
  - each pause trigger;
  - abort on a rate_limit event;
  - never the last healthy brain;
  - freeze stops new jobs but never a rollback.
- **Mutations:**
  - a second CORE release within 48 h;
  - a job started with the local model loaded;
  - the quota margin ignored;
  - unfreeze through core.sock.

**SI18 Proposal intake (M; gate a).** Slot: after SI17, brain B9 (discussion), B12, and learning LE4 (metrics).
- **Files:**
  - src/trader/si/{digest.py, tickets.py, intake.py, prereg.py, council.py};
  - the ENGINEERING call kind (schema and prompt template in the brain package, a B2 schema extension);
  - src/trader_domain/si_fence.py: pure fencing and normalisation;
  - the FN20 corpus additions.
- **Behaviour:**
  - F1-F3;
  - evidence recomputation;
  - measurability;
  - the pre-registration hash;
  - the council round;
  - ceiling and charter proposals routed to e-mail;
  - NEEDS_ROUTER_ACT.
- **Tests:**
  - the injection corpus (6 cases);
  - an evidence mismatch gives REJECTED_EVIDENCE;
  - an unmeasurable gain gives REJECTED_UNMEASURABLE with n;
  - a pre-registration edited after the build voids the run;
  - duplicates are merged.

**SI19 Coder sessions (M; gate a, c).** Slot: after SI14 and SI17, brain B11 (sign-in flows), and B13 and B14 (the CLI bundles).
- **Files:**
  - src/trader_safebox/si/data/coders.toml: one launch profile per vendor (flags, env allow-list, tool limits);
  - the workshop launcher (IMAGE part);
  - src/trader/si/task.py: pure templating from validated fields;
  - portal sign-in buttons for the coder accounts, reusing the B11 flow with the workshop as the target.
- **Behaviour:**
  - F4;
  - the session limits;
  - abort on rate_limit;
  - the per-CLI flags captured by a `--help` probe, stored as evidence (U5).
- **Tests:**
  - generated instruction files are present, and repository copies are refused;
  - no env token reaches a CLI;
  - a missing flag means the session is refused;
  - the 60-minute wall clock.

**SI20 CODE_REVIEW (M; gate a).** Slot: after SI19 and SI6 (attest).
- **Files:**
  - the CODE_REVIEW call kind (schema, prompt template, lockdown with no tools);
  - the reviewer selection by model vendor;
  - src/trader/si/difffacts.py (pure);
  - trader_safebox/si/data/review_checklist.txt;
  - the sbgk check of review attestations.
- **Tests:**
  - refused as reviewer: a same-vendor runner; Copilot with an unknown model; the local model;
  - any HIGH finding gives REJECT; a parse error gives REJECT;
  - an attestation whose diff hash does not match gives no token;
  - instructions inside the diff give REJECT.

**SI21 Core input journal and the shadow harness (L; gate a, b).** Slot: after P5-E15 (PaperVenue), BT-20 / LE9 (the shadow engine) and P10 OP5 (the tape).
- **Files:**
  - src/trader/sys/service/cij.py (at most 1% of a core);
  - the `--mode shadow` entry: ShadowVenues, a ManualClock driven by the journal, recorded brain answers, a fake signer;
  - src/trader/si/shadow/{runner.py, replay.py};
  - src/trader_safebox/si/shadow_compare.py;
  - exercise counting with sys.monitoring.
- **Tests:**
  - A/A on identical builds gives zero diffs;
  - a planted safety diff is caught as UNEXPECTED_LOOSEN;
  - calibration gives INCONCLUSIVE;
  - NOT_EXERCISED;
  - the replay is deterministic.
- **Mutations:**
  - the comparator ignoring a blocked reduction;
  - the calibration check off;
  - the exercise threshold off.

**SI22 Release integration (L; gate a, c; IMAGE part).** Slot: after P17 FN31 and FN25, SI16 and SI9.
- **Files:**
  - src/trader_safebox/gk.py (sbgk): assess, tokens, promote, rollback, safe-box approvals;
  - deploy/router/trader_release.py: si-install, activate --canary, promote, rollback, the sb-inbox hand-off, repo-receive and repo-export (used by SI25), restart sets, starts from the resolved release path;
  - the release_model states;
  - the G8 refinement;
  - the UPDATE_HOLD drain;
  - the sbox canary begin and end.
- **Tests:**
  - refused: activation without a token; a bundle containing a safe-box file; a class mismatch;
  - restart sets: a portal-only release restarts only the portal;
  - a core activation under UPDATE_HOLD;
  - a G8 watch rollback;
  - a safe-box install with a bad token is refused;
  - a selftest failure rolls the slot back.
- **Container checks C-SI1..C-SI4:**
  - an unsigned bundle is refused;
  - a forged token is refused;
  - deploy cannot write the safe-box slot;
  - a running core never imports from the new release before its own restart.

**SI23 Canary, watch, gain and rollback (M; gate a, b).** Slot: after SI22 and SI6.
- **Files:**
  - the sbox canary evidence (guard/canary.py);
  - src/trader/si/{watch.py, gain.py};
  - revert and rebuild;
  - quarantine; LKG; probation.
- **Tests:**
  - each trigger, when forced, rolls back;
  - the PASS path; the DRILL path;
  - UNPROVEN at 24 h;
  - a CORE NO_GAIN rolls back;
  - innocent changes are re-deployed;
  - the 30-day quarantine.
- **Mutations:**
  - the canary venue cap ignored;
  - a promotion without lifecycles;
  - NO_GAIN kept for CORE;
  - S1 ignored.

**SI24 Portal page and e-mails (M; gate a).** Slot: after SI17, SI7 and P17 FN13.
- **Files:**
  - src/trader_dash/routes_si.py and static/si.*: the 10 sections, the home card, the nav badge, and the Edit links of "الدساتير والإعدادات";
  - the SI e-mail templates (safe-box data; the engine is SI7).
- **Tests:**
  - golden renders;
  - a canary scan for secrets;
  - the verbs refuse loosening;
  - ages shown;
  - RTL and phone width.

**SI25 Repository of record and laptop sync (S; gate a).** Slot: after SI22.
- **Behaviour:**
  - /data/si/repo.git is initialised from the GO LIVE release;
  - repo-receive: a laptop git bundle signed by his laptop key enters as HUMAN_LEAD through the same pipeline;
  - repo-export;
  - the data for the version history.
- **Tests:**
  - an unsigned bundle is refused;
  - a laptop-built release bundle without an SI-CERT needs his approval.

**SI26 Nightly (S; gate a).** Slot: after SI14 and SI15.
- **Runs:**
  - legs A and B on the active release;
  - cold mypy;
  - rotations: one seventh of the thorough properties and one seventh of the mutation catalogue each night;
  - the soundness audit;
  - flake classification;
  - pruning.
- **On RED:** SI freezes. If the last release changed the failing area, that release is rolled back.

**SI27 The pipeline's own learning loop (S; gate a).** Slot: after SI23.
- **Behaviour:**
  - Beta-Binomial success rates per kind and class;
  - Thompson sampling of authors;
  - the reviewer escape rate: a reviewer with a posterior mean above 0.25 after at least 8 reviews cannot be the sole CORE reviewer;
  - proposer calibration;
  - the data for "ما الذي يفيد";
  - NEUTRAL or TIGHTEN only.
- **Mutation:** a learner write to a threshold must be refused.

**SI28 Dress rehearsal and router drills (M; gates a, b, c, r).** Slot: after SI0-SI27, together with or right after P17 FN35; before the hardening rounds and GO LIVE.
- **On PAPER and SimExchange:**
  - at least 3 LIGHT or SERVICE releases;
  - at least 2 CORE releases through a PAPER canary;
  - 1 SAFE_BOX release (his approval from his phone) and 1 rejection;
  - forced rollbacks for an H, an S and a P trigger and for NO_GAIN;
  - the planted hostile changes of section 7;
  - kill -9 at each activation and rollback step, with positions in 4 states (flat; protected; missing stop; resting entry);
  - an sbox crash loop;
  - a full disk.
- **His acts:** one approve and one reject from his phone on 844. This also checks the pairing.
- **GO LIVE needs:** SI28 GREEN, the hardening rounds GREEN, and his approval of the baseline safe-box release hash.

**SI-V Verifier (V).**
- Runs the gate twice and every listed mutation twice.
- Runs the container checks.
- Reviews the router results.
- Writes the exit report.

**Effort ESTIMATE:**
- 29 tasks plus the verifier. Part A (SI0-SI9) is about 15-20 h of agent time on the Phase 4-5 path. Part B is about 25-35 h. Hardening adds about 6-9 h.
- At the measured pace this is about +1.5 to 3 weeks on the GO LIVE estimate, depending on usage limits and his RouterOS acts.
