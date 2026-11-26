# SIMPLIFICATION OF THE SAFE BOX AND SELF-IMPROVEMENT PLAN (2026-11-26) - APPROVED

STATUS: APPROVED by the user 2026-11-26 («اعتمد»). Binding through AMENDMENT SIMPLIFY-SI-20261126 at the end of .cache/si-design/PLAN.md. Also decided: SI21-R1 runs as a nightly batch (a 'should be identical' release may roll back up to about 24 h later; all live triggers stay immediate) unless SI21 measures the live twin as negligible; SI17's two-provider guard on SI coding sessions stays (it only limits SI coding); MX-1 stays and the local model's loaded time is measured first. Exchange keys are entered by the user through the safe-box page in the portal (BUILD-ALL-THEN-PORTAL-SIGNIN-20261126).

Totals: ALREADY_DONE 37, DECIDED 5, KEEP 156, OBSOLETE 23, REMOVE 5, SIMPLIFY 74 (300 items).

## Part A: lead actions and safe-box tasks SI0-SI10 (plan lines 1645-2194)

This part covers lead actions L-1 to L-5 and the safe-box tasks SI0-SI10 (plan lines 1645-2194). On origin/main (1db85895b6), SI0-SI8 and most of SI6A are already delivered as source. SI9, the trader-sbox container and the switch-over, exists only partly: some pieces are on main (ROLE=sbox in entrypoint.sh, import_legacy.py, safebox_state.py, SignedVenueClient), and most of the rest is on PR217 (origin/codex/p6-phase-join-01a20b61, not merged, stopped by USER-STOP-P6-20261126). No RouterOS .rsc kit exists in any branch, and SI10 has no output. The main simplification is that SI9 keeps everything that protects real things: the separate container, no key in trader-vps, uids, caps, the egress list, SF-P no-reinit, the AEAD-checked import, and the user's RouterOS steps and phone check. The machinery for safe-box bundle installs after GO LIVE (slot protocol, sbgk, the sbtest judge, C-SB15-19/22/24) moves out of SI9 to the first Part B SAFE_BOX release. The emulated arm64/container gates become native router runs under the P17-P20 standing changes. The in-process donor tests and same-job read-back re-checks left in the safe-box vault code are removed. One real conflict needs the user: the safe box requires two separate providers to register a brain authority, while the user's quorum-one decision and core's decide_quorum accept one brain.

Final verdicts: ALREADY_DONE 11, DECIDED 1, KEEP 13, OBSOLETE 4, REMOVE 1, SIMPLIFY 10

### Items that change the plan (approved)

**SB-A/PART-A-HDR: PART A header: 'on the critical path of Phases 4-5'** (plan 1659) -> **OBSOLETE**
- Why: SI0-SI8 are delivered on main. Phase 5 closes as keyless PAPER without sbox. SI9 is now the Phase 6 switch-over (carrier PR217, stopped by the user on 2026-11-26).
- Change: Read: 'Part A: SI0-SI8 delivered; SI9 is the Phase 6 switch-over and must precede any real-key use and GO LIVE; Phase 6 starts only after Phase 5 closes (P5-REMAINING-BEFORE-ANY-PHASE-20261126)'.
- Protection that remains: Unchanged. No real key leaves the vault before SI9.
- Evidence: readme-answers origin/main USER-STOP-P6-20261126, P5-REMAINING-BEFORE-ANY-PHASE-20261126; HANDOFF board row 'Phase6 full closure' (Codex01a20b61).
- SKEPTIC CORRECTION (OBSOLETE -> OBSOLETE): The header is outdated, but the draft's new wording is not supported. USER-STOP-P6-20261126 and P5-REMAINING-BEFORE-ANY-PHASE-20261126 say nothing about where SI9 sits. HANDOFF on origin/main contradicts 'Phase 5 closes as keyless PAPER without sbox': board row P5-H3-NATIVE-GATE-REUSE-20261126 (line 950) shows P5's native run already going through the sbox gate (TLS HMAC POST 200, SENT journal, UID 1010/1012 isolation) and lists 'productinit/slot/finalimage/fullSI6' as OPEN, and line 13 adopts Gate/SI9 hunks into P5. Use: 'SI0-SI8 are delivered as source; the sbox gate is already on Phase 5's H3 native path; the SI9 image and switch-over are carried by PR217 (origin/codex/p6-phase-join-01a20b61, not merged, stopped); no real key reaches sbox before SI9 acceptance and MV22.'

**SB-A/SB-A/GATES: Per-task gate tags (a), (b) arm64 emulation, (c) container emulation; mutation lists** (plan 1661, 1698, 1840, 1854, 1879, 1940, 1982, 2008, 2052, 2091 (tags; the gate text they invoke is at 1621-1635)) -> **SIMPLIFY**
- Why: Apply the approved standing changes of AMENDMENT SIMPLIFY-P17-P20-20261126. Emulated arm64 and container legs cost a lot and add nothing over native router runs. The user ruled that tests run on the router itself, never emulated.
- Change: Gate (b) and gate (c) become: native router-pytest through the closed --target test\|test2\|test3 selector (at most 2 jobs), plus x86 synthetic image controls (scripts/container_checks.py) for image tasks. Each task runs the pre-gate plus its import-graph focused legs, with a receipt. There is ONE whole x86 gate plus ONE router A/B run, in the final train. Each mutant runs once on x86 and reruns only when its subject, killing test, affected set or refusal path changed; restores are checked by clean-tree identity. The verifier runs the list once, not 'twice' (line 1634).
- Protection that remains: Every listed mutant stays proven killed. The router-specific checks (sockets, caps, timing, TLS) still run natively on the target hardware.
- Evidence: .cache/p17-design/PLAN.md:2126-2132 standing changes; AGENTS.md 'Testing on the router'; P7 APPROVED REVISION P7-S4 (brain-design PLAN.md:1883-1889).

**SB-A/SB-A/FENCES: Strip in-process self-tamper donor tests and same-job read-back re-checks from the safe-box code** (plan cross-cutting over SI3/SI4/SI9 code (baseline 'Phase 6: remove the same self-tamper fences from the Phase 6 code already written (canary, SI9 and the rest)')) -> **REMOVE**
- Why: These tests swap a frozen key object's fields, or replace its cipher, while our own code is running. That is the cancelled self-replacement threat (SIMPLIFY-SELF-TAMPER-FENCES-20261119). The PR217 state binding also re-derives and re-reads, in the same job, what the same owner just committed. Code inside the process that could do such a swap could also remove the check.
- Change: Delete these tests and the detach/re-derive code that exists only for them: - tests/safebox/vault/test_file_vault_read.py:577-612 (frame-trace field swap); - test_authenticated_payload.py:304 (nonce-callback donor); - test_entry_payload.py:~325-365 (Donor.encrypt); - in PR217 vault/state_binding.py: the post-commit genesis re-derivation, plus tests test_state_binding_custody.py:301, :358 and :397 ('pins its subject constants'). Keep the plain behaviour assertions: seal/open round trip, AEAD refusal, nonce size, secret wiped after use. Keep the OS fault-injection tests that simulate an external file swap (test_atomic_file_replace.py _w_open/_w_fstat).
- Protection that remains: Unchanged: AEAD authentication of every vault record, secret wiping, the atomic file write (O_EXCL, rename), the SF-1 refusal of planted links in shared folders, and the STUCK-not-reinit rule of SF-P.
- Evidence: origin/main tests/safebox/vault/test_file_vault_read.py:580-602 (object.__setattr__(key,'index',donor.index) inside a traced read_index frame); test_authenticated_payload.py:304-330; test_entry_payload.py:333-362; PR217 src/trader_safebox/vault/state_binding.py docstring ('re-derives it after the authenticated readback'), tests/safebox/vault/test_state_binding_custody.py.
- SKEPTIC CORRECTION (REMOVE -> REMOVE): Right class, wrong scope, in two ways. (1) It drops a kept protection. PR217's write_binding authenticated readback, and its test test_state_binding_custody.py:358, are on-disk verification of a one-time vault write. SIMPLIFY-SELF-TAMPER-FENCES-20261119 (2) explicitly KEEPS 'durable commit and on-disk verification', and the cost is negligible. Keep the readback and its test. Remove only the in-memory genesis re-derivation (:301 monkeypatches our own Ledger.first_row, which is self-replacement) and :397 (a non-financial constant pin; LEGENDARY-HOME-ROUTER (3)). (2) The list is incomplete. On origin/main the same donor or frozen-object-mutation pattern is also in: - test_composition.py:208-290 (two Donor tests); - test_authenticated_payload.py:165-200 (frozen-field mutation and the Foreign(Subkeys) subclass refusal); - sign/test_custody.py:39-58 ('forged native canonical request is revalidated', a mutation of our own builder's object); - test_index_codec.py:524-543 and test_keys.py:264; - the attestd tests test_slots.py:80-90, test_spawn_profile.py:246-252, test_server.py:326-337, test_server_output.py:284, test_accounts.py:522/779, test_account_status_protocol.py:187-280, test_call_fault.py:303-440, test_execution.py:408 and test_protocol.py:441. Remove these together with the source re-validation that exists only for them, after a measured git-grep inventory. Keep the decoder-boundary validation of bytes read from pipes, sockets and files, and keep the OS-call fault injection (test_atomic_file_replace.py _w_open/_w_fstat).

**SB-A/SI3/TMP-SB-L6: trader.admin.vault as a thin shim under grant TMP-SB-L6, plus its test and mutation** (plan 1844, 1850, 1851) -> **OBSOLETE**
- Why: Q-SI3-1 (2026-10-23, reaffirmed 2026-10-25): the program keeps its own full vault until SI9, alongside the sbox vault, with a shared known-answer fixture. No shim and no TMP-SB-L6 grant exist.
- Change: Replace with: 'at SI9 the interim core vault src/trader/admin/vault/* and its wrappers are deleted (trader-vps-retire-vault)'. The mutation becomes 'core vault left after SI9 retire' (see SI9/MUT).
- Protection that remains: Single key custody in sbox after SI9; the import boundary stays closed until then.
- Evidence: origin/main pyproject.toml:586 and tests/safebox/frozen/test_boundary.py:184 ('TMP-SB-L6 ... does not exist yet'); src/trader/admin/vault/* (17 files) on main; readme-answers 'Q-SI3-1'.

**SB-A/SI-FV-SEAMS: SI AMENDMENT FV seams in SI7/SI8 (product_switch record, read-only matrix, readiness)** (plan 3622-3653 (amendment binding SI1, SI2, SI6, SI7, SI8)) -> **SIMPLIFY**
- Why: The amendment itself says futures can be excluded through allowed_families until FV4. Building the product_switch record and readiness as an SI7/SI8 seam now is work ahead of any non-futures product.
- Change: Build the product_switch record, readiness and matrix together with FV4 (the writer owner), on the FV1 wire types. For the futures-only GO LIVE, allowed_families stays the switch.
- Protection that remains: G3 refuses families outside allowed_families. A family that is not built or not licensed has no allow-list path (licensed flag).
- Evidence: origin/main src/trader_safebox/wire.py:290 allowed_families exists; git grep product_switch finds nothing in src.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Moving the product_switch record, readiness and the read-only matrix to FV4 is fine. FV-L2 (plan :3632) must stay now: sbox works out the family from its OWN instrument catalogue, refuses an unknown symbol, and answers ENVELOPE_MISMATCH on a family mismatch. That is validation of input from core, which is another container that the SI pipeline lets the bot rewrite. It is not self-distrust. The family also selects the per-family slippage and spread caps, and on main guard/rules.py:1752-1790 takes Family(ctx.request.product) from core's declaration. To settle it: check whether the allow-list segment row already binds product per symbol. Evidence fix: allowed_families is in consent/ceilings.py:126 and trader_domain/guard_wire.py:411, not trader_safebox/wire.py:290.

**SB-A/SI6A/QUORUM-2: Registration rule 2 requires two distinct non-local providers (golden 'a single provider' is refused)** (plan 1991 (golden), rule 2 at 802) -> **DECIDED**
- USER 2026-11-26: Align the safe box with AI-HEALTH-QUORUM-ONE-20261121: one non-local external provider may fill FINAL, RISK and BULL/BEAR as separate attested calls when it is the only healthy brain; the local model never counts; veto enumeration, charter hash, pack_hash binding, cap and single use stay.
- Why: This conflicts with later decisions and current core. AI-HEALTH-QUORUM-ONE-20261121 says one working external brain is enough, and core's decide_quorum on main requires only FINAL + RISK + one BULL/BEAR, allowing one family when it is the only brain. If sbox keeps 'two providers', then with one brain up core decides an entry, sbox refuses it, and GUARD_DISAGREE trips.
- Change: Recommended default: align sbox with quorum-one. One non-local external provider may fill FINAL, RISK and BULL/BEAR as separate attested calls when it is the only healthy brain. The local model never counts. Veto enumeration, charter hash, pack_hash binding, cap and single use stay. The alternative is to keep two providers for LIVE entries and make core match it.
- Protection that remains: Either way: attested frames only, no local model, BLOCKING veto, charter and freshness checks.
- Evidence: origin/main src/trader_domain/brain_ensemble.py:1129-1159 decide_quorum (no distinct-provider requirement; test_ensemble.py:545 'risk shares the final family only when it is the only brain'); readme-answers AI-HEALTH-QUORUM-ONE-20261121; plan 4.7 rule 2.

**SB-A/SI9/SLOT: SI9 slot: after P5-E17/LX-L6/L9/L10, before MV21, MV22 and P5-E19; needs SI6A** (plan 2091) -> **OBSOLETE**
- Why: SI9 is now the Phase 6 switch-over (PR217) and is stopped by the user. Phase 5 closes keyless PAPER first.
- Change: Read: 'Phase 6, after Phase 5 closes; before any real-key read or order and before GO LIVE; does not wait for SI6A's registration rules or P17 FN18; needs his RouterOS act and the P0 result'.
- Protection that remains: No key reaches sbox's signing path before the switch-over is accepted.
- Evidence: readme-answers USER-STOP-P6-20261126, P5-REMAINING-BEFORE-ANY-PHASE-20261126; PR217 origin/codex/p6-phase-join-01a20b61 (c6215877fa).
- SKEPTIC CORRECTION (OBSOLETE -> OBSOLETE): The old predecessors are historical, but the cited decisions do not move SI9; the 2026-10-31 decision (readme :1573-1580) kept SI9 after E17 in the Phase 5 order. The actual state is in HANDOFF: SI9 source is carried by the P6 carrier PR217 (commit 7e6690aef1 'publish prospective sole SI9 ownership'; Phase6 row 'installedIMAGE OPEN'), and the P5 H3 row also lists slot/finalimage OPEN. Write the slot as its real preconditions only: the P0 result, his RouterOS act, before MV22 and any real key, before GO LIVE. Do not write 'after Phase 5 closes' without a user decision.

**SB-A/SI9/SB-INSTALL: sb-install path of 4.13 (slot protocol, STATE, pending/tries, ROLLBACK token, judge re-run), sbgk key pin, sbtest judge, C-SB5/15-19/22/24 and their mutations** (plan 2098, 2099 (sbgk pin), 2129 (C-SB5), 2139-2143, 2146, 2148, 2159-2160) -> **SIMPLIFY**
- Why: This machinery only matters once bot-built safe-box bundles exist (Part B). Law 5 (line 1594) says that before GO LIVE, safe-box files follow the normal lead flow. Building and accepting it inside SI9 puts Part B weight on the Phase 6 critical path.
- Change: SI9 starts sbox straight from the read-only installed image. The image tar sha256 is checked at receive and before activation (P17 FN30). Rollback is sbox-rollback.rsc or re-creating from the previous tar. The slot protocol, sbgk key and pin, sbtest judge and C-SB5/15-19/22/24 move to the first Part B task that installs a SAFE_BOX release. The sb-active and link/sbrel exports stay where main already uses them.
- Protection that remains: Read-only image, image hash at deploy and start, OS isolation, the official deploy tools. After GO LIVE no safe-box change without the Part B path.
- Evidence: On branch PR217, not merged: deploy/router/sbox_release.py (1,336 lines, 'Original Root first-slot/start-check/export transaction'), deploy/router/adv12_keyowner.py (1,131 lines, sbgk/bench first-start keys).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Do not rewrite sbox to run straight from the read-only image. - PR217's deploy/router/sbox_release.py already implements the first slot from the image archive, and HANDOFF line 950 tracks the slot. - Its docstring: 'existing confirmed releases are not auto-upgraded by an IMAGE change'. - Rewriting would discard built code and native evidence. KEEP: the first slot under /data/sb/releases, its hash check at every start, steps f and g (hash failure goes to confirmed, else STUCK; the local start check), and C-SB5, because code on a writable data mount must be unwritable by service uids. That is a cross-uid protection. Move to the first Part B SAFE_BOX release task: the sb-inbox intake, the INSTALL and ROLLBACK tokens, the judge re-run and sbtest, the sbgk key and pin, C-SB15-19 and C-SB22. Open point for Codex before SI9 acceptance: how the lead updates sbox before GO LIVE (law 5, :1594). If that uses a lead-only slot flip (steps a-e), C-SB24 and the staging/tries/boot-rule mutants stay.

**SB-A/SI9/PEER-PINS: PA-2 peer-key pins and the signed PEER_PINS export** (plan 2099 (PA-2 part), 2170) -> **SIMPLIFY**
- Why: Main pins PEER_AUTH='uid' (PA-1, SO_PEERCRED at accept). The key mode is needed only if SO_PEERCRED does not cross containers on the router.
- Change: Build and accept PA-2 (pins, PEER_PINS statement, receipt e-mail) only if the native C-SB6/C-SB13 run on the router shows PA-1 failing. Otherwise drop it and its tests.
- Protection that remains: The peer is checked at accept by uid; foreign uids are closed with zero bytes read.
- Evidence: origin/main src/trader_safebox/gate/peerauth.py:37 PEER_AUTH='uid'; src/trader/adapters/base/sbox_client.py ABI ('Unsupported PA2/PA3 ... refused'); .cache/p6-full-closure/p0-pa1-peer-birth-impact-20261105.

**SB-A/SI9/DATA-SFP-IMPORT: Private data mount, SF-P start rule, trader-safebox init/restore, trader-vault import-legacy, sealed sbox export** (plan 2100) -> **SIMPLIFY**
- Why: The protections are real: STUCK on an absent, empty or foreign state and never a re-initialisation; an AEAD-verified import that refuses to overwrite a different vault; the old vault kept until recon MATCH. The heavy parts are same-job re-verification and an extra live-VPS preparation stage.
- Change: - Keep the binding record and its STUCK check at every start. - Drop the post-commit re-derive and read-back (SB-A/FENCES). - The sealed export and restore follow P17 FN32-format/-export/-restore: one weekly reminder, one backup-pull verb, every restore through 'trader-safebox restore' plus his page act. - V4's import reads the read-only mount of the stopped trader-vps and AEAD-verifies every record. Whether the extra prepare-sbox-import stage is needed depends on its measured cause (see open questions).
- Protection that remains: No re-init and no key generation on a missing or empty mount (C-SB28); the import mutations 'trusts the copy without AEAD' and 'overwrites a non-empty sbox vault'; legacy vault retired only after recon MATCH.
- Evidence: origin/main src/trader_safebox/vault/import_legacy.py, deploy/router/safebox_state.py (1,075 lines), deploy/router/SI9_SOURCE_PREPARATION.md (live-VPS root latch, UNKNOWN_HELD; HELD on /data owned by uid1000 mode 750). PR217 (not merged): vault/{init_owner,state_binding}.py.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Keep the one authenticated readback after the binding commit. It is on-disk verification, which SIMPLIFY-SELF-TAMPER-FENCES (2) keeps; drop only the in-memory genesis re-derivation. The sealed sbox export needs the X25519 backup key, which is not built yet (SI4). The open question is well founded: SI9_SOURCE_PREPARATION.md step 4 states the cause ('detaches only vault.tv1 into an atomic single-link primary'), which is SF-1's link refusal. The STUCK no-reinit rule and the AEAD-verified import stay.

**SB-A/SI9/CONTAINER-CHECKS: Container checks C-SB1..C-SB29** (plan 2124-2153) -> **SIMPLIFY**
- Why: Most checks are real OS-isolation, durability and availability checks. Some belong to the deferred sb-install path, and one duplicates a P17 check.
- Change: Keep C-SB1-4, 6-8b, 10, 11, 12, 13, 14, 20, 21, 23, 25-29 as native runs on a router test container, or on the real trader-sbox at acceptance where production routing or the phone is needed. Never emulated. C-SB9 is the same check as P17 FN22-b's C-S7 (the strict host allow-list generated from egress.toml): one implementation, run once. C-SB5, C-SB15-19, C-SB22 and C-SB24 move to Part B with SI9/SB-INSTALL. C-SB3's seccomp clause comes with FN18 (simplified FN18-b).
- Protection that remains: /data/sb closed to other uids; no key in any trader-vps environ, cmdline or fd; caps and dumpable 0; zero signed or non-GET core egress; closed peers; the power-cut UNKNOWN rule; byte-identical state across re-create; STUCK on a missing mount; no CA key in trader-vps.
- Evidence: .cache/p17-design/PLAN.md:2205 (FN22-b DECIDED: trader-sbox strict host allow-list from egress.toml, C-S7); origin/main src/trader_safebox/data/egress.toml.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Mostly right, with three fixes. - Keep C-SB5, because the slot exists in the built design (see SI9/SB-INSTALL). Keep C-SB24 if the lead updates through the slot flip. - C-SB20(c) applies only under PA-3, and main runs PA-1: drop that clause unless PA-3 is chosen. Keep (a) and (b): they check the exit IP the exchange keys are bound to. - Merging C-SB9 with P17 C-S7 is fine (FN22-b DECIDED, p17 PLAN.md:2213, not :2205).

**SB-A/SI9/MUT: SI9 mutation list** (plan 2154-2162) -> **SIMPLIFY**
- Why: Some mutants target the sb-install path, which moves to Part B. 'The temporary grant kept' is obsolete under Q-SI3-1.
- Change: Keep: key env left in trader-vps; dumpable 1; core write targets non-empty; legacy core vault left after retire (replaces 'temporary grant kept'); 172.31.0.2 relay rule kept; /16 rule after the sbox src rule; state in the root-dir; re-initialising an empty state. Move to Part B: unpack from sb-inbox; staging fsync skipped; tries not written; boot rule (e). Each runs once on x86.
- Protection that remains: Every switch-over protection keeps a killing mutant.
- Evidence: plan 2154-2162; Q-SI3-1.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Only 'the supervisor unpacks from sb-inbox' clearly moves to Part B. 'Staging fsync skipped', 'tries not written' and 'boot rule (e) removed' stay while the built first-slot or lead-update path writes STATE and pending. The replacement for 'temporary grant kept' should be a CODE mutant, 'core still imports src/trader/admin/vault after SI9'. That is different from V8's data mutant 'legacy vault left after retire', which the draft folds into it.

**SB-A/SI9/ACCEPT: SI9 acceptance** (plan 2163-2172) -> **SIMPLIFY**
- Why: The user acts and real-account checks stay. The emulated gates and the PA-2 step drop.
- Change: Gates per SB-A/GATES. Keep: - his V0-V8 run in order after /console/inspect; - the V4 key-id listing; - V6 trader-vps-check-nokey OK on the router; - the phone reaching https://172.31.2.2:844 with WireGuard on and Wi-Fi off, logged from 10.77.0.2, and failing with WireGuard off; - pairing and phrase at the terminal, trader-safebox mail set and the test mail; - one U26 PID-namespace read; - recon MATCH through the gate before V8. The PA-2 pins step applies only if PA-2 is used.
- Protection that remains: Must NOT stays: no order placed; no code path in which core signs.
- Evidence: plan 2163-2172.

**SB-A/SI10: Router baseline measurements** (plan 2176-2193) -> **SIMPLIFY**
- Why: No SI10 output exists (.cache/si-impl has no SI10). Many listed measurements duplicate other owners or belong to Part B: native leg B timings already come from linux_gate router-pytest; container memory sizing is P17 FN33/FN35 under MX-2; shards, twins, CIJ, mypy, Hypothesis and loop-lag under J3 belong to the SI14/SI21 owners. A 48 h LIVE-like memory run costs a lot and protects little.
- Change: For Part A measure only, natively on a router test container, recorded with SI9's evidence: - trader-safebox bench (sign plus gate latency, throwaway keys) with the all-market replay and an exchangeInfo/Kraken reload; - sbox, sbweb and sbgk peak RSS, VmData and thread count under the SI8 load test, which set the MX-2 caps; - whether container root can remount a mode=ro mount rw (C-SB14), the healthcheck-cmd PID namespace (U26) and memory.events visibility; - the guard-vs-core price skew for band_tol_bps; - the source address sbweb sees for the phone and laptop. Drop the 48 h run and the duplicated items. Hand the Part B items to their owners.
- Protection that remains: MX-2 caps and band_tol_bps still come from real router numbers. Must NOT stays: no test changed to pass on the router.
- Evidence: .cache/si-impl contains SI1, SI11, SI2, SI3 only; .cache/p17-design/PLAN.md:2140 (FN33-containers from FN35 measurement).

**SB-A/SI5/PERF: Gate perf: at most 3 ms p99 and 6 ms p99.9 on amd64** (plan 1921) -> **OBSOLETE**
- Why: Replaced by two readme-answers decisions of 2026-10-31: 'SafeBox gate latency target p99 raised to 5 ms' and 'SafeBox latency acceptance runs on the router only'. test_si5c_system::test_the_gate_adds_at_most_5_ms_p99_and_6_ms_p999 runs only on trader-test and is skipped on Docker with ROUTER_ONLY_REASON. Rewrite the line to: 5 ms p99 and 6 ms p99.9 on the router, strict.
- Added by the skeptic (missed by the draft).

**SB-A/SI9/PR217-PART-B: Workshop content already inside the SI9 carrier: ROLE=workshop and the bench key** (plan 2103 (uids 1201-1226); Part B SI14) -> **SIMPLIFY**
- Why: PR217 (not merged) adds ROLE=workshop to entrypoint.sh:7/19 and the bench identity in deploy/router/adv12_keyowner.py ('sbgk (1011, trader-sbox) and bench (1210, workshop)'). Both serve Part B (SI14/SI21). Split them out of the SI9 acceptance scope so the Phase 6 switch-over does not carry Part B weight. The sbgk part follows SI9/SB-INSTALL.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| SB-A/L-1: Append 6.A/6.B/6.C hand-offs to the owning plans | ALREADY_DONE | .cache/p4-design/PLAN.md:1625 (AMENDMENT 8 replaces the placeholder at :1630); .cache/p5-design/PLAN.md:2121 (P5 AMENDMENT 5, :2126). The 6.C SAFE BOX amendments are present in p17-design (AMENDMENT 3), p10-design, brain-design, mv-design and kr-design PLAN.md. |
| SB-A/L-5: Record the Q23 (G9g ON) and amended Q5 (reset floor) defaults | ALREADY_DONE | origin/main docs/spec/readme-answers.md ~l.216-220: 'SAFE BOX round-2 defaults applied at SI0 completion (2026-10-18 ...): Q23 gap budget G9g stays ON ... amended Q5 uses the documented daily/drawdown reset floor'. |
| SB-A/L-2: Insert the SI rows into ROADMAP and mark B2 done | ALREADY_DONE | .cache/ROADMAP.md rows 244 (SI0 done f5e474cf), 245, 246, 290 (SI10), 303 (BR-AUTH), 343 (SI6A), 360 (SI9); :175 still says Brain B2 RUNNING. |
| SB-A/L-3: Keep every .cache/*-impl/*/mutations.json | KEEP | Under the standing rule a mutant runs once and reruns only when its subject or killing test changed. The recorded kills are what make that reuse possible. |
| SB-A/L-4: RULES-PRECEDENCE amendment M§57/M§58 after Q20 | KEEP | Approved now: the M§58 amendment (safe-box backstops B1-B4 may submit only risk-reducing orders: reduce-only or closePosition, own positions, roles gps/gfl/gfd) is recorded in RULES-PRECEDENCE; the M§57/N8/LX D3 lines go with Part B. |
| SB-A/SI0: Guardrails, skeleton and wire types | ALREADY_DONE | commit f5e474cf6c; ROADMAP:244 'gate SI0 run-0001 GREEN at 1651e230 ... 10 of 10 mutations killed'. On origin/main: src/trader_safebox/{wire,codes}.py, data/{MANIFEST.toml,peers.toml,egress.toml}, si/data/paths.toml, deps/locks/safebox.lock, trader_domain/{guard_wire,risk_ceilings}.py, tests/safebox |
| SB-A/SI1: Guard kernel GR-1, pure, with an independent oracle | ALREADY_DONE | origin/main src/trader_safebox/guard/{money,rules,accounting,cover,latches,steps,staleness,nav}.py, data/ceilings.default.json, data/ladders.json, tests/safebox/test_guard_rules.py, tests/safebox/frozen/test_guard_properties.py; .cache/si-impl/SI1. |
| SB-A/SI2: Allow-list and canonical request builders | ALREADY_DONE | commit 54e12b03a4 'Merge verified SI2 and SI4 dependencies into SI5'. On origin/main: src/trader_safebox/venues/{common,binance,bybit,okx,kraken}.py, data/allowlist/*.json, tests/safebox/frozen/test_allowlist_pins_{binance,bybit,okx,kraken}.py, test_deny_pins.py, test_gate_properties.py, tests/safeb |
| SB-A/SI3: The Linux vault in the safe box (LX-L6 retargeted) | ALREADY_DONE | origin/main src/trader_safebox/vault/* (20 files), tests/safebox/vault/* incl. test_shared_kat.py, test_secret_scan.py; commit b262fe3645 'Accept complete bounded SI3 vault recovery'. |
| SB-A/SI4: Signers, KeyManager, sealed intake, approval key, backup key | KEEP | SKEPTIC CORRECTION (ALREADY_DONE -> KEEP): Not complete. The backup key (plan :1860, an X25519 key derived from tvk1 with HKDF) is not built. git grep for X25519 or backup_key finds nothing in src/trader_safebox on origin/main, and on PR217 only sshd_config KexAlgorithms lines match. The approved P1 |
| SB-A/SI4/CA: Name-constrained private CA and the fixed portal/sbweb leaf profiles | KEEP | Real TLS trust for the phone and portal over WireGuard and LAN. The cost is small (one critical extension and fixed leaf profiles). P17 FN17-e keeps the mutant 'supervisor re-creates a CA in trader-vps'. |
| SB-A/SI5: The sbox process and gate I/O | ALREADY_DONE | origin/main src/trader_safebox/gate/* (24 files), fsio.py, sbx.py, ledger.py, selftest.py, gate/bench.py, tests/safebox/gate/*; commit 96050b73ad 'SI5-b: venue IO half'; PR #126 merged (8831fd091f). |
| SB-A/SI6: Guard view, permissions, backstops and canary | ALREADY_DONE | origin/main src/trader_safebox/guard/{view,market,leverage,funding,backstops,canary,facts}.py, consent/permissions.py, tests/invariants/fakes/fake_guard.py, tests/safebox/guard/{test_backstops,test_differential,test_leverage_canary,test_permissions}.py; HANDOFF row P5-H3-NATIVE-GATE-REUSE-20261126 ( |
| SB-A/SI6/H-FV1: G6F counts Binance TradFi 'Special' funding (SI6 owner) | KEEP | A real adverse funding cost on a product family that is ON at GO LIVE. It is still open. |
| SB-A/SI6A/ATTESTD: attestd, attest.sock, root spawn helper, approval-key first-use pin, container checks C-AT | ALREADY_DONE | origin/main src/trader_safebox/attestd/* (34 files), gate/attest.py, deploy/router/{brain_spawn_helper,brain_release}.py (approval_pub.pem pin), tests/safebox/attestd/* (40 files). PR217 adds attestd/{confirmed_slot,root_publish,start_health,export_owner}.py, not merged. |
| SB-A/SI6A/REGISTRATION: authority.register rules 1-8 (guard/authority.py) and tests/invariants/test_attest.py | KEEP | Open: guard/authority.py and test_attest.py exist on no branch. The rules are real protections: freshness from sbox's own recv_ns, veto enumerated from the ledger, charter hash, cap, single use. G5 already refuses NO_BRAIN_AUTHORITY, fail-closed, so nothing is exposed while they are missing. |
| SB-A/SI7: Ceilings, consent, approvals, mail and the notary | KEEP | SKEPTIC CORRECTION (ALREADY_DONE -> KEEP): Only partly delivered. - SI7_WEB_VERBS on main (consent/acts.py:40-43) are ceilings.save, golive, start, key.activate, mail.recipient.save, sb.approve and sb.reject. - 'manual.open' appears only as a page button and a peers row (approve/web.py:143/876, peer |
| SB-A/SI8: The safe-box page (sbweb on tcp/844) | ALREADY_DONE | origin/main src/trader_safebox/approve/{web,views}.py, approve/static/{index.html,pair.html,app.css,app.js}, tests/safebox/approve/{test_page,test_pairing,test_static,test_load,test_mutations}.py; commit dc15196ceb. |
| SB-A/SI9/IMAGE-ROLE: ROLE=sbox entrypoint, supervisor table, setpriv/caps/dumpable, fd-4 844, /run/sbox-local,  | KEEP | This is the core of the real protection: keys never in the trading container, OS isolation by separate container and uids, no new privileges, no core dumps. |
| SB-A/SI9/ROUTEROS-KIT: routeros/sbox.rsc, the V0-V8 visit-1 blocks, sbox-rollback.rsc, interim start-and-watch ed | KEEP | These are his RouterOS acts. They carry the real isolation: bridge, firewall, mounts, the env move without printing the key, routing rules, removal of the 172.31.0.2 rule. No .rsc exists in any branch yet. |
| SB-A/SI9/PRODUCT: Core switches to SignedVenueClient, write targets empty, interim core vault removed, ctl r | KEEP | This is the actual key-isolation switch-over (KEEP list: secrets/vault, keys never in the trading container). |
| SB-A/SI4/BACKUP-KEY: Backup key: X25519 derived from tvk1 with HKDF | KEEP | Added by the skeptic (missed by the draft). |
| SB-A/SI7/MANUAL-DEVICES: Manual sessions with venues and symbols; device management | KEEP | Added by the skeptic (missed by the draft). |
| SB-A/SI9/PHONE-PEER: The phone peer's client-allowed-address and the WireGuard forward line in sbox.rsc | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- SI6A rule 2 (plan 802, golden 1991): should the safe box register a brain authority from ONE external provider when it is the only healthy brain? This would match AI-HEALTH-QUORUM-ONE-20261121 and core's decide_quorum on main. The alternative is to keep 'two distinct providers' for LIVE entries and make core match it. Recommended default: align with quorum-one. The local model never counts; veto, charter, binding, cap and single use stay.
- SI9 import: deploy/router/SI9_SOURCE_PREPARATION.md on main adds a live-VPS root-latch preparation stage (prepare-sbox-import, UNKNOWN_HELD). That stage needs a root-owned /data layout the router does not have. What settles whether it is needed: Codex's measured cause for it, for example SF-1 refusing a multi-link vault.tv1 on the read-only copy. If that is the only cause, import-legacy can copy the read-only mount of the stopped trader-vps once, AEAD-verifying every record, and the preparation producer and its storage prerequisite can be dropped.
- PA-2 key peer mode: main pins PEER_AUTH='uid'. Confirm with the native C-SB6/C-SB13 run on a router test container that SO_PEERCRED works across containers. If it does, drop PA-2, PEER_PINS and their tests.
- SI7 files named in the plan (consent/manual.py, approve/devices.py, approve/cards.py, data/cards/ar/*.txt) are not on main under those names. The SI7/SI8 owner should confirm that acts.py/pairing.py/views.py cover manual sessions, device management and approval cards before SI7 is counted closed.
- L-4: record the M§58 amendment (sbox backstops submit risk-reducing orders only) in RULES-PRECEDENCE before GO LIVE, under Q20's default [Yes]. The M§57/N8/LX D3 lines go with Part B.

## Part B: self-improvement tasks SI11-SI20 (plan lines 2195-2415)

Part B1 (SI11-SI20) covers the SI vocabulary, the safe-box classifier and tripwires, the import-graph selector, the workshop container and its judge (the bench), the mutation runner, the bundle/cert/mirror path, the sictl controller, proposal intake, coder sessions and AI code review. Very little of it is on origin/main: the SI0 seeds (si/data/paths.toml, sictl peer rows in peers.toml, the CODE_REVIEW enum placeholder) and the TW1-TW3 frozen boundary tests. No remote branch has any SI11-SI20 file. None of these tasks holds an in-process self-tamper fence. The classifier, tripwires, frozen judge, signed verdicts and isolation checks all act on AI-written bytes that cross a container or uid boundary. They are the real guarantee that unreviewed AI code never reaches trading, so they stay. The main simplifications are: development gates follow the approved P17-P20 standing changes (no emulated legs, focused legs per task, one final train, each mutant once); the judge's and the AUTO_FREEZE clear's 'legs A and B' become full leg B plus the leg-A subset; duplicated work is dropped (a second import-graph tool, test copies of TW1-TW3, C-W10 and C-W11 that SI19 already covers, twin bundle builds, the planted-bug soundness golden, a 20-minute real pause test). One product choice goes to the user: whether the pipeline may build safe-box changes itself.

Final verdicts: ALREADY_DONE 1, DECIDED 1, KEEP 10, OBSOLETE 1, REMOVE 1, SIMPLIFY 12

### Items that change the plan (approved)

**SB-B1/SB-B1-GATES: Per-task gate labels (a, b, c) and mutation discipline for SI11-SI20** (plan Task headers 2195, 2216, 2261, 2271, 2308, 2314, 2329, 2360, 2381, 2401 ('gate a/b/c'); every 'Mutations' list from 2208 to 2358; section 5.2 at 1621-1643 that they invoke) -> **SIMPLIFY**
- Why: The approved standing changes of AMENDMENT SIMPLIFY-P17-P20-20261126 and LEGENDARY-HOME-ROUTER-20261120 (1) apply to every task that builds this code. A whole gate plus emulated arm64 and container legs per task, and a verifier that reruns every mutant twice, cost much and add no protection over the final train. This item covers only the development gates; the product's own runtime judge (bench J1-J4) is SI14.
- Change: Per SI task: the mandatory pre-gate plus the import-graph focused legs it prints (full leg B; the leg-A subset only where encoding or file I/O is touched; tests/architecture; tests/safebox/frozen; tests/hardening when named), each with a source receipt. Cut 'gate a' as a whole gate per task: ONE serial x86 whole gate plus ONE native router A/B run in the final train, on the same frozen commit. 'gate b' (arm64 under emulation) becomes native router-pytest through the closed --target selector, only for crypto, timing, socket and process pieces, inside that router run. 'gate c' (container under emulation) becomes the x86 synthetic image controls (scripts/container_checks.py), then a native trial of the derived image (the AUTOSTART pattern), with RouterOS steps done by the user. Mutations: each listed mutant runs once on x86 leg B; the restore is checked by clean-tree identity, not a gate rerun; a mutant reruns only when its subject, killing test, affected set or refusal path changes; the verifier runs the list once, not twice.
- Protection that remains: Every listed test and mutant still runs and must go RED. The full suite runs before merge on x86 and natively on the router. Receipts, integrated review and exact-head merge are unchanged.
- Evidence: p17-design/PLAN.md AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes (line 2130) and rows CROSS/GATE-PER-TASK, CROSS/GATE-C-CONTAINER, CROSS/GATE-MUTATION, P17/V17-TWICE; brain PLAN AMENDMENT SIMPLIFY-P9-20261126 standing changes; readme LEGENDARY-HOME-ROUTER-20261120 (1); AGENTS FINAL TRAIN; scripts/container_checks.py is on origin/main.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The direction matches AMENDMENT SIMPLIFY-P17-P20-20261126 (p17 PLAN 2130 plus rows CROSS/GATE-PER-TASK, GATE-C-CONTAINER, GATE-MUTATION, V17-TWICE). One rule is wrong: 'each listed mutant runs once on x86 leg B'. Several SI mutants cannot run there: 'the supervisor's namespace step removed' and 'a job started in the container namespace' (2304), 'SIGSTOP sent inside a running test' (2305), 'the classify child's RLIMIT removed' (2258), and the C-W/admission subjects. They need unshare(CLONE_NEWNET), setpriv, RLIMIT and real process control, which the uid-1000 Docker legs do not give. On x86 such a mutant would be vacuous, or it would fail for the wrong reason. Correction, the same as P17 row P20/V20 ('router-specific ones natively'): pure-logic mutants run once on x86 leg B; namespace, rlimit, pause/SIGSTOP and admission mutants run once natively, in the derived-image trial on the phase's test container. Everything else in the draft stands.

**SB-B1/SI13: Import graph (scripts/si_graph.py), linux_gate durations and sys.modules delta, soundness golden** (plan 2261-2269) -> **SIMPLIFY**
- Why: The development pre-gate already builds the import-graph affected set, and ONE-TOOLCHAIN requires a single shared tool. Selection is only an optimisation, because J3 full runs before every deploy, so a planted-bug 'soundness' golden over the whole graph is costly and protects nothing.
- Change: Build ONE import-graph selector, shared by the development pre-gate and the bench. Promote the graph already used by _wf/claude-85437152/pregate.py (every import form, lesson 53; importers of changed scripts, lesson 74) into the tracked scripts/si_graph.py, instead of a separate promotion of .cache/si-design/build-test/import_select2.py. Keep: graph goldens on a fixture tree; dynamic-import files flagged and always selected; 'Must NOT import the modules it analyses'. Drop: the planted-bug soundness golden and the nightly 'soundness audit' that uses it. Per-test durations come from pytest's own junit XML in the report. The per-file sys.modules delta is a small plugin used by the nightly run only. The linux_gate.py change gets the shared-infrastructure HANDOFF notice (PARALLEL WORK LAW 4).
- Protection that remains: J3 full suite before every deploy; candidate code is never imported by the selector; the nightly sys.modules delta still turns a missed edge into a selector-fix proposal.
- Evidence: _wf/claude-85437152/pregate.py lines 585-625 build the affected set and line 700 prints PREGATE-AFFECTED; AGENTS ONE-TOOLCHAIN-20261109. Plan 4.11 says selection is only an optimisation, because J3 always runs before a deploy. origin/main scripts/linux_gate.py records step durations only (line 1914). There is no scripts/si_graph.py on main or on any branch.

**SB-B1/SI14-IMAGE: Workshop image (ROLE=workshop), workshop.rsc, si-bench client and job clones** (plan 2271-2274, 2276-2277) -> **SIMPLIFY**
- Why: The workshop is real OS isolation and is kept: no keys, no exchange route, loopback-only job namespaces that fail closed, coder mount namespaces, the exit scan, hardened git, the judge installed from the approved release with a MANIFEST and pin check, the SF-P start rule. Only the build and check method moves to the approved P17 forms.
- Change: Keep everything listed in 2273-2274 and 2276-2277. Changes: memory-high and memory-max come from the native measurement under MX-2, not the fixed 1.875/2.25 GiB (P17 FN33-containers). The FN18 'ai' seccomp profile is generated with util-linux enosys at image build, with no assembler (P17 FN18-b). The image is derived with the no-ARM layer pattern; its tar sha256 is recorded and verified at receive and before activation (FN30-build). Image checks are x86 synthetic controls plus one native trial, never emulated (GATE-C-CONTAINER). RouterOS steps stay his.
- Protection that remains: Every isolation property, the image hash checks, the approval pin for /opt/sb-active, the bench-key pin and SI FROZEN on an empty /data/si.
- Evidence: P17 amendment rows FN33-containers, FN18-b, FN30-build and CROSS/GATE-C-CONTAINER; scripts/router_test_image.py and scripts/router_autostart_image.py are on origin/main. No ROLE=workshop and no workshop.rsc on main or on any branch.

**SB-B1/SI14-BENCH: The bench (router judge J1-J4): files, behaviour and the linux_gate move** (plan 2275, 2279-2285 (plus the per-class J3 column 1115-1121 and the nightly row 1166 it implements)) -> **SIMPLIFY**
- Why: The trusted judge is the core protection against unreviewed or weakened AI code and stays. Two parts are disproportionate. First, full leg A runs on every CORE/SAFE_BOX candidate and every night, although leg A is a locale never used in production. Second, linux_gate.py would be refactored to import safe-box code, which would turn every dev-gate fix into a safe-box release.
- Change: Keep: the judge as safe-box code run from /opt/sb-active (TW11); frozen suites with their own ini and --confcutdir; the judge never imports candidate code; the strict verdict signed with the bench key; one testrun uid per shard in a loopback-only namespace; the shard formula; the active-time deadline; VOID_PAUSED; the flake rule (FLAKY never retried away). Cut: J3 'legs A and B' (CORE, SAFE_BOX) and the nightly 'legs A and B' become the full leg B plus the leg-A encoding/file-I/O subset. Drop 'scripts/linux_gate.py imports the moved pieces': the bench keeps its own small strict-verdict code (0 failed, 0 errors, skips at or below the base per reason, passed at or above the base minus retirements), and linux_gate.py stays as it is. task.py is built once, in SI19 (it is listed in both 2275 and 2386). judge_child.py depends on SB-B1-SAFEBOX.
- Protection that remains: The full leg B suite plus the leg-A subset before every deploy; the frozen judge cannot be changed by the candidate; signed verdicts; strict counts; flake and VOID_PAUSED rules.
- Evidence: readme LEGENDARY-HOME-ROUTER-20261120 (1): the full suite only in leg B, leg A a small subset. Plan rows 1115-1121 and 1166. AGENTS PARALLEL WORK LAW 4 (shared infrastructure). origin/main linux_gate.py holds the Docker and router dispatch (router-pytest parser at 5786-5866) that the workshop never uses.

**SB-B1/SI14-HSI08: The H-SI-08 nested Hypothesis timeout fix** (plan 2278 (and 4.11 lines 1170-1173)) -> **SIMPLIFY**
- Why: The plan prescribes a fix from an estimate (200-555 s on the router against a 600 s bound). NO GUESSING requires a measured cause first.
- Change: Take the nested seeded run's time from the next native router run on the phase's test container. Change SEEDED_RUN_TIMEOUT_S, or split the run per property file, only if that measurement is near or over 600 s. Otherwise record the measurement and close H-SI-08.
- Protection that remains: The bounded nested run (run_bounded kills its whole session) stays. A hang still fails.
- Evidence: origin/main tests/unit/scaffold/test_hypothesis.py:39 SEEDED_RUN_TIMEOUT_S = 600, run_bounded at line 148; plan estimate at 4.11; AGENTS NO GUESSING.

**SB-B1/SI14-CW10: C-W10: a coder cannot read its own credential file (canary TASK)** (plan 2289) -> **REMOVE**
- Why: It duplicates SI19's live confinement probe (2392), which is stronger: it runs per CLI and per version, covers the credential file and /proc/self/environ, and refuses that CLI as a coder on any leaked byte.
- Change: Drop C-W10 as a separate check. Record it as an evidence row pointing at the SI19 probe result for each pinned CLI and version.
- Protection that remains: The SI19 per-CLI live probe, the root-owned managed settings (4.14 #5) and the F5 exit scan.
- Evidence: Plan SI19 Behaviour (2392) and 4.14 #5 (the SI19 live probe proves it per CLI and version).

**SB-B1/SI14-CW11: C-W11: planted credential copy refused before commit and before si-out** (plan 2290 (and SI19 test 2399)) -> **SIMPLIFY**
- Why: The encodings are tested twice: here and in SI19 test 2399, which is a superset. The native check only needs to prove where the scan runs.
- Change: Test every encoding once, as a unit test of the exit scanner where it is built (the SI14 image part): raw, base64, base64url, hex, percent-encoded and the canary file copy. SI19's test 2399 is that same test, not a second one. On the router, ONE native case (a raw planted copy) proves the scan runs at both exits: before the commit into repo.git and before si-out.
- Protection that remains: Every encoding is still refused, and both exit points are proven natively.
- Evidence: Plan 2290 and 2399; F5 exit-scan design.

**SB-B1/SI14-CW12: C-W12: trader-vps root plants symlinks and rewritten objects** (plan 2291) -> **SIMPLIFY**
- Why: The SF-1 reader logic is already covered by frozen tests on main. Two of the three planted cases are unreachable from trader-vps by design or depend on the open U3 question.
- Change: Reuse tests/safebox/frozen/test_fsio.py for the SF-1 logic (no-follow, regular file, nlink 1, size caps, rename over a symlink). Natively, run one case: a symlink planted by trader-vps root in si-feed is not followed, and the bench key hash and the judge's MANIFEST hash stay unchanged. Run the si-out plant only if Part A's C-SB14 shows that a container root can remount a mode=ro mount rw (U3/V05). Drop the repo.git copy case: repo.git is on the workshop's private mount (SF-P), so trader-vps cannot reach it.
- Protection that remains: The SF-1 boundary is tested in code and once natively. The bench key and judge hashes are proven unchanged.
- Evidence: origin/main tests/safebox/frozen/test_fsio.py and src/trader_safebox/fsio.py (latest commit e0709df7ef). Plan SF-P (repo.git on the workshop's private data mount, ATK-17). Lane-D V05 (C-SB14 settles remount).

**SB-B1/SI14-CW16: C-W16: re-create trader-workshop from the next image; state unchanged** (plan 2295) -> **SIMPLIFY**
- Why: The approved FN33 upgrade procedure already includes a same-version dry run covering the workshop rules. A separate campaign repeats it.
- Change: C-W16 becomes the workshop part of FN33's same-version upgrade dry run: one re-create on a new root-dir, then check the repo.git head, the bench-key hash, the coder sign-ins, the transcripts and sbox's pin check. Record it as evidence of that run.
- Protection that remains: State surviving an image update (SF-P) is still proven once, natively.
- Evidence: P17 amendment row FN33-upgrade: 'Keep the same-version dry run and the sbox and workshop rules'.

**SB-B1/SI14-CW17: C-W17: statement signed by a second key after the approval pin is refused** (plan 2296) -> **SIMPLIFY**
- Why: This is pure signature and pin logic in the /opt/sb-active installer. A unit test proves it exactly, and the native trial already installs one genuine statement.
- Change: Test it as an installer unit test: a statement signed by a second key after the approval pin is refused, and trust-repin is the only way to change the pin. No separate router step.
- Protection that remains: The judge is installed only from a statement that matches the approval pin.
- Evidence: Plan 2273 (/opt/sb-active installer, the trust-repin wrapper, PC2-09).

**SB-B1/SI15: Mutation catalogue and runner** (plan 2308-2312) -> **SIMPLIFY**
- Why: The catalogue would import every old .cache mutations.json. Many of those mutants target the cancelled self-tamper fences or use donor tests that wave B removes. Recorded kills should be reused rather than rerun.
- Change: Import into tests/mutations/catalogue only entries whose subject (path and old text) exists on current main and whose killing test still exists. Mutants of a cancelled self-tamper fence, or killed only by a donor/counterfeit test, are retired with that fence. Reuse recorded kills: the bench reruns a named mutant only when a candidate changes its subject, killing test or refusal path (lesson 46). Keep: named mutations plus the diff-scoped AST operators, run on a copy and never in place, by mutation workers in loopback-only namespaces; 'a known surviving mutant is reported'; operator goldens.
- Protection that remains: J4(c) keeps 100% kills of the named mutants of touched core modules, and J4(d) keeps 90% or more of diff-scoped mutants. Candidate code stays isolated.
- Evidence: 23 mutations.json files under .cache/{brain,mv,p4,si}-impl/*/. SIMPLIFY-SELF-TAMPER-FENCES-20261119: donor tests are retired together with their fence. WAVE-B-AND-START-MARGIN-TO-CODEX-20261123; AGENTS lesson 46. No tests/mutations/catalogue and no bench/mutate.py on main or on any branch.

**SB-B1/SI16: Bundle builder, SI-CERT, mirror and the package path** (plan 2314-2327 (and F9 line 1058)) -> **SIMPLIFY**
- Why: The 'twin reproducible builds' rule (CORE bundles built twice with equal sha256) costs a second full build on the router. It adds no protection, because sbgk re-classifies the final bundle bytes and TW1/TW4 run on them. The approved FN30 and portal revisions dropped the same requirement.
- Change: Build once, as a testrun uid in a loopback-only namespace that cannot write sb-inbox or si-out. Record the bundle sha256 in the SI-CERT; sbgk verifies that hash on its SF-1 copy and re-classifies those bytes. Keep SOURCE_DATE_EPOCH where it is free. Everything else is unchanged: the cert; every 4.15 mirror rule (wheels only; release at least 14 days old; project at least 180 days old with 5 or more releases; licence allow-list; typosquat distance; no .pth, sitecustomize or entry points; no stdlib-shadowing name; transitive closure; PyPI digests; at most 5 new distributions; fetched wheels treated as zip data, never imported or run); lock regeneration; the arch_verified marker; the fake-index goldens; an entry into the safe-box closure becomes SAFE_BOX.
- Protection that remains: Supply-chain checks, hash binding between cert and bytes, classification of the final bytes, and isolation of the build.
- Evidence: P17 amendment rows FN30-build ('Cut the acceptance requirement of two --no-cache builds giving the same digests ... Record the tar sha256 and verify it') and AM-PORTAL-P20 ('Drop the bit-identical rebuild requirement'). Plan F10: sbgk re-classifies the bundle bytes. Nothing of bench/bundle.py, cert.py or si/mirror.py on main or on any branch.

**SB-B1/SI17: sictl, the SI controller** (plan 2329-2358 (implements 4.16, including AUTO_FREEZE at line 1414)) -> **SIMPLIFY**
- Why: Almost everything protects trading first or his authority: THROTTLE/HOLD, MX-1, the quota lanes with weekly ledger, vendor thresholds and quorum guard, the freeze kinds with no unfreeze through core.sock, staged releases activated only at his START, and rollbacks never blocked. Only the leg rule for clearing AUTO_FREEZE and the source of the quiet-slot data need updating.
- Change: Keep all behaviour, tests and mutations. Two changes. (1) AUTO_FREEZE clears on a bench-signed GREEN run of the full leg B plus the leg-A subset in which every RED test is re-run and passes; the plan says 'a full leg A and leg B run', 4.16 line 1414. (2) Quiet slots are measured from the standalone recorder's trade day files and the P10 missed-opportunity records, with no extra recording.
- Protection that remains: Trading first (pauses, quota, quorum guard, never the last healthy brain); HUMAN_FREEZE cleared only on the safe-box page; AUTO_FREEZE cleared only by a bench-signed GREEN run or his act; staged activation; at most one CORE release per 48 h; rollback under every latch.
- Evidence: readme LEGENDARY-HOME-ROUTER-20261120 (1); ALL-TRADES-ALL-VENUES-20261126. origin/main src/trader_safebox/data/peers.toml:17, 58 and 84 already list the sictl 1007 peers (Part A). The supervisor row for sictl is not on main; it appears only on origin/codex/p6-phase-join-01a20b61 deploy/router/safebox_state.py:92 (PR217, not merged). Brain budgets are on main in src/trader/agent/brain/budget.py. No src/trader/si/ on main or on any branch.

**SB-B1/SI18-MERGEA: 'made by this task in the main tree after MERGE-A' (ENGINEERING call kind)** (plan 2363) -> **OBSOLETE**
- Why: The separate brain lane and worktree and its MERGE-A no longer exist. The brain package lives on main, and the approved P17 revision dropped the CRYPTO-brain sentence and replaced the old git law with branch/PR merges.
- Change: Read: the ENGINEERING call kind (schema and prompt template) is an append-only extension of the brain output module, added on a task branch and PR and merged through the train.
- Protection that remains: Unchanged. This is wording only.
- Evidence: origin/main src/trader/agent/brain/*.py; P17 amendment rows CROSS/LAW-1 ('Drop the CRYPTO-brain sentence') and CROSS/LAW-10.

**SB-B1/SB-B1-SAFEBOX: Should the pipeline build safe-box changes itself (SAFE_BOX bundles)?** (plan 2275 (judge_child.py), 2282, 2407 (sbgk's own review input for SAFE_BOX bundles), 2412, 2414 (second half); design 1049, 1068, 1121, 1151; law 5 at 1594) -> **DECIDED**
- USER 2026-11-26: The pipeline never builds a SAFE_BOX bundle: a change the classifier marks SAFE_BOX is refused and becomes a written proposal (e-mail with the proposal and computed evidence, no AI prose on any approval card); the development assistants build it under the normal process and the user approves the install on the safe-box page.
- Why: Building and judging AI-written safe-box bundles needs the heaviest machinery in this part. It needs a judge harness that runs the candidate over a pipe so the judge never imports it, sbgk's own review-input builder with its prompt_sha256 check, two reviewers from two vendors and 100% of diff mutants. Later tasks add sb-inbox, sbtest and the judge re-run inside trader-sbox (SI21-SI28). The safe box is meant to be a few small modules that rarely change, and every change needs his approval anyway. Whether the bot may write such changes is his product choice.
- Change: Recommended default: the pipeline never builds a SAFE_BOX bundle. A change the classifier marks SAFE_BOX is refused and becomes a written proposal (an e-mail with the proposal and computed evidence, and no AI prose on any approval card). The development assistants build it under the normal process (pre-gate, final train, independent review), and it is installed only after his approval on the safe-box page. This drops judge_child.py, sbgk's own review-input builder and the SAFE_BOX review tests (2412, 2414 second half). Law 5's 'after GO LIVE only through the SAFE_BOX path' becomes 'after GO LIVE only through a lead-built safe-box release he approves'. Alternative: keep the plan as written.
- Protection that remains: The classifier still marks SAFE_BOX and LOCKED on every bundle, and TW1-TW11 still run. No safe-box change happens without his approval. The bot can never widen its own permissions; under the default it cannot even write them. INVARIANT frozen tests and the MANIFEST are unchanged.
- Evidence: readme row 'SAFE BOX: the bot deploys its own changes to the Risk Engine and order execution automatically' (2026-10-16): 'His tap stays ONLY for the SAFE BOX, a few small modules kept separate and minimal so they rarely need to change'. Plan 1121 (SAFE_BOX matrix row), 1049, 1151, 1594. LEGENDARY-HOME-ROUTER-20261120 (proportionate protection).
- SKEPTIC CORRECTION (NEEDS_USER -> NEEDS_USER): Dropping the capability changes a recorded user decision (readme 191, 2026-10-16: 'His tap stays ONLY for the SAFE BOX'; a package entering the safe-box closure 'needs his tap') and law 5 (1594: after GO LIVE safe-box files change 'only through the SAFE_BOX path'). So it is the user's choice, and NEEDS_USER is the right kind of verdict. The recommended default is wrong, though. The SAFE_BOX path carries the URGENT repair (4.13 step 2, plan 1300) of an allow-list row, signer path or guard rule behind a categorical refusal of RISK_REDUCING or PROTECT requests, which protects open positions after GO LIVE. A 'lead-built only' route makes that repair wait for a development session. The in-range machinery (judge_child pipe harness, sbgk's own review input, two vendors, 100% diff mutants) is real protection for that path, not self-distrust. Recommended default: keep the plan's SAFE_BOX path with his approval. Alternative: the pipeline only proposes safe-box changes, with that URGENT trade-off stated plainly.

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| SB-B1/SI11: SI L0 vocabulary (si_model, si_selection, si_shards, si_verdict, si_promotion; release_mod | KEEP | Pure Decimal, clock-free Domain types and verdict functions that the rest of the pipeline consumes. Several rules are honesty protections: an evidence shortfall gives NOT_EXERCISED or INCONCLUSIVE and never PASS; the claimed class never lowers the computed class; VOID_PAUSED is never RED. The proper |
| SB-B1/SI12: Classifier, LOCKED/INVARIANT/PIN rules, ratchet, policy loader, classify child, goldens an | KEEP | This is the safe box's item 4: the bot can never widen its own permissions or loosen his numbers. LOCKED stays refused even with his approval; PIN_MISMATCH applies; Core can only tighten; REHEARSAL is refused once a LIVE consent exists; deny-listed hosts and endpoints are LOCKED; SAFEBOX_IMITATION b |
| SB-B1/SI12-PATHS: data/paths.toml (CORE_PREFIXES v1) | ALREADY_DONE | origin/main src/trader_safebox/si/data/paths.toml, added in commit f5e474cf6c 'SI0: finish safe-box skeleton, wire types and boundary evidence'; MANIFEST.toml row at line 65. The PIN file and the other data files are not on main. |
| SB-B1/SI12-TRIPWIRES: test_tripwires.py 'one golden per tripwire' and the TW5 REACH-AROUND scan | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): Both arguments fail on origin/main. (1) TW1-TW3 goldens are not duplicates. tests/safebox/frozen/test_boundary.py checks the repository tree relative to its own path (ROOT = parents[3]; no bundle or candidate check: grep for bundle/wheel/candidate finds nothing |
| SB-B1/SI12-HASH-IO: Bundle hashing micro-spec (8 MiB chunks, posix_fadvise DONTNEED, one preallocated readinto | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): The draft's evidence does not hold. MX-2 line 310 applies the same 8 MiB DONTNEED rule to 'the supervisor's staging copy and the install unpack', which are bundle-sized and not on a hot path, so it is not limited to hot-path writers. trader-sbox (memory-high ab |
| SB-B1/SI14-CW-CORE: Container checks C-W1..C-W9, C-W13, C-W14, C-W15, C-W18 | KEEP | These checks prove the real isolation of AI and candidate code. There is no route to the exchanges, the LAN, vps, brain or sbox. Coders cannot read other homes, the bench key or canonical refs. Candidate code sees only lo, with no vendor, PyPI or DNS. The cpu pinning keeps the workshop off the tradi |
| SB-B1/SI14-TESTS: 20-minute THROTTLE during J3; Barrier and wait_for tests under THROTTLE; VOID_PAUSED rule | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): The draft misreads 2298: the 20-minute THROTTLE is an SI14 acceptance test that runs once, not 'per run'. Real pauses last at least 60 s (THROTTLE is raised and cleared on 60 s windows) and often longer (a FLATTEN in flight, a quota threshold, HOLD for the loca |
| SB-B1/SI14-MUT: SI14 mutations (frozen suite from candidate, candidate conftest, flake retried, unsigned v | KEEP | Each mutant targets judge integrity or isolation against untrusted candidate code running under another uid and namespace. None is an in-process self-replacement fence. |
| SB-B1/SI18: Proposal intake (digest, tickets, intake, prereg, council, si_fence, FN20 corpus) | KEEP | These are AI-output and external-data validation and honest evaluation, all on the KEEP list. Evidence is recomputed within 1%, so AI cannot fabricate it. Measurability gives UNMEASURED with the computed n. A FIX_FAILURE needs a red-on-base repro. The pre-registration hash is fixed before the build, |
| SB-B1/SI19: Coder sessions (coders.toml, managed settings, launcher, sign-in wrapper, task.py, transcr | KEEP | This protects real secrets (the coder sign-ins never leave, and the code he pastes never passes through trader-vps) and the trading lane's AI quota (abort on rate_limit or allowed_warning). The per-CLI, per-version live confinement probe is the primary defence and also covers C-W10. The lane-D corre |
| SB-B1/SI20: CODE_REVIEW (call kind, reviewer by model vendor, difffacts, checklist, sbgk attestation c | KEEP | This is the 'changes go through independent review' guarantee for autonomous AI code. The reviewer comes from another model vendor and the local model never reviews. Any HIGH finding or a parse error gives REJECT. An attestation whose diff hash does not match gives no token. Instructions inside the  |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- SB-B1-SAFEBOX (recommended: the pipeline only proposes safe-box changes and never builds them; the development assistants build them and he approves the install). The answer also shapes SI21-SI28 (sb-inbox, sbtest, the judge re-run inside trader-sbox) and law 5 at plan line 1594.
- MX-1 (plan 299-302, 1435) holds every SI job while the local model is loaded. Since PLAN-SIMPLIFY-P10-P11-APPROVED-20261126, routine 4-hourly position reviews go to the local model first, and it keeps its helper roles (AI-HEALTH-LOCAL-NOT-COUNTED-20261122), so it may be loaded most of the day and starve SI. MX-1 stays, as real out-of-memory protection. Settle it by measuring on the router (SI10/FN35) how long the local model stays loaded per day. If that is near-constant, a scheduled unload window for SI jobs is a later product choice.
- The SI17 quorum guard (plan 1425, 2349) blocks an SI session on a provider whose loss would leave fewer than two healthy FINAL/RISK providers, while AI-HEALTH-QUORUM-ONE-20261121 lets trading run with one healthy external brain. It is kept as written, because it only limits SI coding and keeps trading first. Revisit it only if SG6's two-vendor attestation of FINAL/RISK is relaxed.
- Outside the SB-B1 lines, for whoever reviews plan sections 5 and 9: 5.2(a) line 1626 (from SI14 on, the dev gate runs tests/safebox and tests/invariants a second time with their own ini) and Q17 line 3357 (the lead's laptop changes enter through the router pipeline) look like duplicates of the final train and of the frozen-suite runs the bench already does.

## Part B: self-improvement tasks SI21-SI28 (plan lines 2416-2557)

This part covers SI21-SI28 of PART B (plan lines 2416-2557): the core input journal and the shadow harness, release integration, canary/watch/gain/rollback, the portal page and e-mails, the router repository and laptop sync, the nightly run, the pipeline's own learning loop, and the dress rehearsal with router drills, plus SI-V and the effort estimate. I found no in-process self-tamper fence in these tasks. Shadow, canary, rollback, the sbgk token gate, the rehearsal key and loopback guards and the TIGHTEN-only learner are real limits on what the bot may change by itself (readme :173), so they stay. Most of the cut is duplication. SI22 rebuilds what FN31 (activate, rollback, UPDATE_HOLD) and SI9 (the safe-box slot, intake and exports) already own. SI24 rebuilds P17 FN4-LIMITS and FN15, and repeats SI7's templates, which are already on main. SI23's gain test should reuse the learning statistics kernel, not a second one. SI28 repeats single-run drills (the power cut, the full disk, kill points), and the old plan text still uses arm64/container emulation and runs the gate and mutations twice, which the approved P17-P20 standing changes now replace. On origin/main only guard/canary.py (SI6) and the SI mail templates with their closed-schema tests (SI7) exist. A scan of every remote branch found no cij.py, si/shadow, shadow_compare, routes_si, trader/si or gk.py anywhere. PR217's slot code sits only on its branch, not merged.

Final verdicts: ALREADY_DONE 1, DECIDED 1, KEEP 16, OBSOLETE 1, REMOVE 2, SIMPLIFY 26

### Items that change the plan (approved)

**SB-B2/SI21-CIJ: Core input journal writer (cij.py, writer thread, <=1% core, posix_fadvise DONTNEED, interim reserve guard until LE-SG)** (plan 2418; design 4.12 1177-1183; 4.16 Disk 1444) -> **SIMPLIFY**
- Why: The CIJ is needed: an exact replay of what core consumed is the input of the shadow judge. Two parts are heavier than needed. (1) The 'interim reserve guard until LE-SG lands' is overtaken by the schedule: Part B runs after Phase 20, and the learning storage governor (learning AMENDMENT 2026-10-16 item 3) lands in Phases 13-16, long before. Two disk guards would be a duplicate. (2) The CIJ volume (U15, estimate 2-6 GB/day compressed) is unmeasured, and its market part duplicates the tape and the all-venue trade recorder (ALL-TRADES-ALL-VENUES-20261126).
- Change: Keep the writer thread, sequence numbers, the no-secrets rule, posix_fadvise DONTNEED per 64 MiB and the day manifest. Drop the interim reserve guard: the CIJ is one category of the single storage governor. Measure U15 (raw and compressed size, writer CPU) once natively on a router test container through --target. Reuse that same measurement as the 'CIJ on' input of P10 K6(c) (P10 AM3-PERF), not a second run. Only if the measured market part dominates the disk use, store market frames once and journal references to them; decide by measurement.
- Protection that remains: Exact replay inputs. Secrets never enter the CIJ. The 10% disk reserve is enforced by the one governor. Manifest rows are never deleted. The core CPU budget with the journal on is measured on the router.
- Evidence: Plan 2418, 1177-1183, 1444. learning-design/PLAN.md:1749 (governor item 3), 1758. p10-design/PLAN.md:3171 (AM3-PERF 'CIJ on'). readme-answers ALL-TRADES-ALL-VENUES-20261126 (:2406-2408). No src/trader/sys/service/cij.py on origin/main or on any remote branch (scan of all origin refs).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): SIMPLIFY is the right verdict, but the reason and two parts of the change are wrong. (1) LE-SG is not scheduled in 'Phases 13-16': the learning plan has no LE-SG task. kr-design/PLAN.md:2413 and :2866 put its slot 'before SI21 writes the CIJ on the router'. Dropping the interim guard is only safe if LE-SG is a HARD prerequisite of SI21: SI21 does not write the CIJ on the router until LE-SG is on main. Otherwise the 10% disk reserve (durability) loses its only enforcement. (2) Reusing SI21's measurement as P10 K6(c)'s 'CIJ on' input is backward in time. P10 OP13 and P10's final train come before Part B (after Phase 20, si PLAN :2174), so the CIJ writer does not exist then. Measure core CPU with the CIJ on natively in SI21 itself, and tell the P10 owner that 'CIJ on' cannot be met at P10. The rest stands: the writer thread, no secrets, fadvise, the manifest, and storing market frames once only if measured (U15).

**SB-B2/SI21-SHADOW-ENTRY: --mode shadow entry: ShadowVenues, journal-driven ManualClock, recorded brain answers, fake signer** (plan 2419; design 4.12 1186-1188) -> **SIMPLIFY**
- Why: Design 4.12 already says the twins use PaperVenue (P5 E15) with the LE9 fill model. A separate 'ShadowVenues' engine would be a third paper or fill engine, against the approved «صلحها» rule (PaperBroker is PaperVenue v2 changed in place) and the BT20-SHADOW row (one shadow engine, which also serves the SI21 twins).
- Change: ShadowVenues is only the selection of PaperVenue v2 (P5 E15 as changed in place by BT18) with the BT20/LE9 fill model at the same settings on both twins. No new fill model or venue engine. Keep the journal-driven ManualClock, the recorded brain answers (no new brain calls), the keyless fake signer and the loopback-only job namespace.
- Protection that remains: The twins have no network, no keys and no brain calls. Both twins use the same fill model, so diffs come from code, not from the fill simulation.
- Evidence: Plan 2419, 1186-1188. p12-design/PLAN.md:1536 (P12 AMENDMENT 2), :1676, :1692 (BT20-SHADOW). readme-answers PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 «صلحها» (:2400).

**SB-B2/SI21-GOVERNOR: CIJ day manifest and storage-governor pruning rules; pruner tests; mutation 'pruner ignores the open-window check'** (plan 2423, 2432, 2437; design 4.12 1180) -> **SIMPLIFY**
- Why: The pruning rules protect evidence: no drop without a manifest, inside an open window or while a proposal references the day, and si.db, verdicts and transcripts are never touched. They are categories of the one storage governor, not a separate pruner.
- Change: Keep the si_cij_day manifest. Implement the CIJ and shadow-output rules as categories of the single storage governor (CIJ dropped before tape, recompress first). Keep the pruner tests as tests of those categories, and keep the open-window mutant, run once on x86.
- Protection that remains: Evidence days needed by open windows or proposals are never pruned. Records are never deleted. One reserve governs all disk use.
- Evidence: Plan 2423, 2432, 2437, 1180. learning-design/PLAN.md:1749, 1758, 1927 (14-DISK-B: the governor decides).

**SB-B2/SI21-TEST-1GIB: Replay twin run to the end from a core.db snapshot over 1 GiB (1.2 GiB fixture) under the job limits** (plan 2430) -> **SIMPLIFY**
- Why: The goal is real: a twin at production size must fit the workshop caps (lesson 3, production-sized data). As a gate test, though, it builds and replays a 1.2 GiB fixture in every focused and final run, which is costly. Its real output is a measurement (U2, U-replay) that sets the policy.toml twin caps.
- Change: Run it once as a native measurement on a router test container through --target, using a generated snapshot of production size. Record RSS, VmPeak and replay speed; the result ships as the twin cap defaults (4.16). Rerun only when the replay or snapshot code changes. Keep a small unit test that a job killed by the cap or by EFBIG ends INCONCLUSIVE RESOURCE_CAP, never RED.
- Protection that remains: The twin caps are measured at production size on the target hardware. A cap kill is never a false pass or a false RED.
- Evidence: Plan 2430, 1440-1442 (caps measured in SI10 and SI21 ship as defaults). AGENTS.md test-authoring rule (3). P17 AMENDMENT standing changes (p17-design/PLAN.md:2130).

**SB-B2/SI21-MUT: Mutations: comparator ignores a blocked reduction; calibration check off; exercise threshold off; pruner ignores the open window** (plan 2433-2437) -> **SIMPLIFY**
- Why: The mutants are real and are kept. Only the 'run twice' discipline of 5.2 is cut, under the approved standing change.
- Change: Keep all four. Each runs once on x86 leg B and is rerun only when its subject, killing test, import-graph affected set or refusal path changes (lesson 46). The restore is checked by clean-tree identity.
- Protection that remains: Every listed mutant is killed by a named test.
- Evidence: Plan 2433-2437, 1634-1637. p17-design/PLAN.md:2130, :2235 (GATE-MUTATION).

**SB-B2/SI22-TRADER-RELEASE: trader_release.py SI verbs: si-install, activate --canary, promote, rollback (5 s release_suspect poll), staged activation, sb-inbox intake, sb-active and link/sbrel exports, repo-receive/export, restart sets, resolved-path starts, pending/tries** (plan 2442) -> **SIMPLIFY**
- Why: The same work is assigned three or four times. (1) FN31 owns trader_release activate/rollback, its gates and STUCK_SAFE, and P17 AMENDMENT 3 also gives FN31 the token stage, staged activation at START and the pending/tries rule. (2) The LX L10 hand-off lists the same verbs. (3) SI9 owns the safe-box sb-install path, including the intake copy, token checks, slot STATE pending/tries and the sb-active/link-sbrel exports. (4) SI22 lists them again. On main, release_model.py defers these SI pieces 'to SI22' and trader_release.py answers HOLD for activate and rollback.
- Change: One implementation. FN31 builds activate, rollback, pending/tries for /data/releases/current and staged-at-START, because they protect every release. SI22 adds only the SI-specific parts: si-install checks (SI-CERT, token, no safe-box file, ABI, image_min), activate --canary and promote, the 5 s release_suspect poll, restart sets and starts from the resolved path. The token-based sb-inbox intake and the exports are built once, on PR217's slot code (deploy/router/sbox_release.py: STATE/pending/tries/export; it defers the token install to the 4.13 owner), not as a second slot implementation. repo-receive and repo-export are built once, in SI25.
- Protection that remains: Unchanged: no activation without a token, no safe-box file in a program bundle, the parent release always built, automatic rollback, an interrupted activation boots back to the parent, and the restart only touches the changed services.
- Evidence: Plan 2442, 2098 (SI9 sb-install), 2964 (LX L10), 3008 / p17-design/PLAN.md:1945 (FN31 in AMENDMENT 3). origin/main src/trader_domain/release_model.py:24-28 ('Deferred to SI22'). origin/main deploy/router/trader_release.py:875 (activate HOLD 'NATIVE_RUNTIME_VERB_UNAVAILABLE'). sbox_release.py is on branch origin/codex/p6-phase-join-01a20b61 (PR217), not merged.

**SB-B2/SI22-UPDATE-HOLD-DRAIN: The UPDATE_HOLD drain** (plan 2445) -> **SIMPLIFY**
- Why: This duplicates FN31: UPDATE_HOLD, its preconditions (no SENT or UNKNOWN order, every position VERIFIED) and its exit live in release_model and FN31 (approved P19/FN25-UH). A safe-box release is scheduled 'under UPDATE_HOLD like a CORE activation', so it uses the same FN31 drain.
- Change: Drop it from SI22. SI22 and the safe-box install call FN31's UPDATE_HOLD drain.
- Protection that remains: No write in flight and no uncertain order during any activation, enforced once in FN31.
- Evidence: Plan 2445, 1324 (4.13 step 9). p17-design/PLAN.md:1525-1531 (FN31 preconditions), :2166 (P19/FN25-UH approved). origin/main release_model.py (UPDATE_HOLD_REQUIRED).
- SKEPTIC CORRECTION (REMOVE -> SIMPLIFY): REMOVE risks losing real wiring. FN31 holds UPDATE_HOLD for program releases in trader-vps, and its preconditions REFUSE on SENT/UNKNOWN (p17 :1527-1531). A SAFE_BOX release restarts sbox (si 4.13 step 9, :1324), so the trader-sbox supervisor must ask for core's UPDATE_HOLD and wait for it before the judge re-run and flip (steps 4-6), then release it after step g. 4.13 also adds 'wait up to 120 s, otherwise retry at the next slot' (:1229). Keep both protections (no write in flight, no restart with an uncertain order): no second drain implementation; the sbox install path calls FN31's UPDATE_HOLD, plus the 120 s wait and next-slot retry if FN31 lacks them.

**SB-B2/SI22-STATES-G8-CANARY: release_model SI states, the G8 refinement, sbox canary begin and end** (plan 2443, 2444, 2446; design 4.13 1233-1234) -> **SIMPLIFY**
- Why: These are needed (the canary under G16, G8 as a watch with automatic rollback, and the SI states CANDIDATE..LKG). But SI11 defines the states, P17 AMENDMENT 3 gives FN31 the G8 refinement, and main's release_model defers both to SI22.
- Change: Build each once: the SI states and G0 as additions to the existing release_model.py; the G8 refinement and canary begin/end (the CANARY token turns G16 on, PROMOTE turns it off with no restart) in SI22. FN31 consumes them. Recommended owner split for the phase owner: FN31 builds the rules for all releases, SI22 builds the canary-only parts.
- Protection that remains: The canary cap limits every entry until PASS. G8 still rolls back automatically. The release states stay one closed model.
- Evidence: Plan 2443-2446, 2196-2198 (SI11 release_model additions). origin/main src/trader_domain/release_model.py:24-28.

**SB-B2/SI22-TESTS: SI22 tests: token/safe-box-file/class refusals; restart sets; core activation under UPDATE_HOLD; G8 watch rollback; safe-box bad or stale token; selftest rollback; URGENT/REBASED; release_suspect rollback within 10 s** (plan 2447-2455) -> **SIMPLIFY**
- Why: Most are real behaviour tests, but three repeat tests owned elsewhere: core activation under UPDATE_HOLD (FN31's test), the safe-box bad or stale-parent token (SI9 token checks and C-SB16), and the selftest failure rollback (SI9 slot step b and FN31 G1).
- Change: Keep: the activation refusals, restart sets, G8 watch rollback, URGENT opening while a normal item is pending followed by REBASED, the release_suspect rollback within 10 s and his safe-box-page rollback. Reuse the FN31 and SI9 evidence for the three duplicates instead of rewriting them. The 10 s timing is a ManualClock unit test plus one native run through --target.
- Protection that remains: Every refusal and rollback path stays tested once.
- Evidence: Plan 2447-2455, 2138 (C-SB16), 1310-1314 (slot steps). p17-design/PLAN.md:1546 (FN31 tests).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The reuse evidence does not hold for two of the three 'duplicates'. No token checks, C-SB16 (si :2140) or later-slot selftest rollback exist on main or on PR217 (grep found none), and PR217 defers later install to the 4.13 owner. So the bad-token and stale-parent refusals and the selftest rollback of a LATER slot stay as tests of whichever task builds that install path (here). They are never dropped because another plan line claims them. Only the 'core activation under UPDATE_HOLD' case reuses FN31's test (p17 :1546). Every other kept test stands.

**SB-B2/SI22-CONTAINER: Container checks C-SI1..C-SI4 (unsigned bundle refused; forged token refused; deploy cannot write the safe-box slot; running core never imports from the new release before its own restart)** (plan 2456-2460) -> **SIMPLIFY**
- Why: The checks are real: bundle signatures and tokens (image and bundle hashes), OS isolation, and the mixed-version process risk (H-SI-02). The way they run is obsolete: gate (c) under arm64 emulation is replaced by the router-only test decision and the approved GATE-C-CONTAINER form.
- Change: Keep all four. Run them as x86 synthetic image controls plus one native trial of the derived image on a throwaway router test container. Fold C-SI3 into SI9's C-SB5 if C-SB5's uid set already includes deploy.
- Protection that remains: Unsigned or forged releases are refused. deploy cannot write the slot. No lazy import of a newer release.
- Evidence: Plan 2456-2460, 1627 (gate c), 2130 (C-SB5). p17-design/PLAN.md:2234 (CROSS/GATE-C-CONTAINER). readme-answers 2026-10-29 'Tests on the router itself, never emulated' (:1459).

**SB-B2/SI23-WATCH-GAIN: src/trader/si/{watch.py, gain.py}: watch triggers and the gain/NO_GAIN measurement** (plan 2465; design 4.13 1259-1281) -> **SIMPLIFY**
- Why: The triggers are real rollback protections, but two parts would be built twice. (1) H1-H3 (gate failure, an unexpected exit, a crash loop) are FN31 trader-release evaluators. (2) P9 ('worse', mSPRT) and P11 NO_GAIN need an anytime-valid sequential test, and the learning plan already builds one statistical kernel for that (LE1 learn_stats: the one-sided EB e-process and the PrPl-EB confidence sequence).
- Change: watch.py implements S2, P1-P11, R1 and R2 in sictl. H1-H3 come from FN31; S1 comes from sbox (release_suspect, guard/canary.py). gain.py imports LE1 learn_stats for P9, for P11 and for the shadow non-inferiority bound, with no second mSPRT implementation, keeping alpha 0.05 and the no-horizon rule for UNMEASURED changes.
- Protection that remains: Every trigger still rolls back at once (P11 keeps and marks). The 'worse' test stays anytime-valid at alpha 0.05.
- Evidence: Plan 2465, 1259-1281. learning-design/PLAN.md:162-164, 912 (EbEProcess in learn_stats). p17-design/PLAN.md:1546 (FN31 gates). No src/trader/si on main or on any branch.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Reusing LE1's EB e-process is sound: learning C5 (:162-164) already weighed mSPRT and chose that kernel. LE1 is on branch origin/claude/le1-le2, not merged. But 'H1-H3 come from FN31' would lose triggers. FN31 evaluates only G1-G8, whose G8 is a 10-minute window (p17 :1544). H2 (an unexpected exit of a changed service anywhere in its watch window) and H3 (a crash loop or a stale core.alive) must run for the whole 7-day, 48 h or 24 h watch windows (si :1263-1265, :1279). They are a trader-release evaluator built in SI22/SI23, not left to FN31. With that fix the verdict stands.

**SB-B2/SI23-MUT: Mutations: canary cap ignored on a non-evidence venue; promotion without lifecycles or drill set; NO_GAIN rolls back CORE; S1 ignored; drill refused by a full G16; MANUAL escapes G16** (plan 2478-2484) -> **SIMPLIFY**
- Why: The mutants are real and kept. Only the double run is cut (standing change).
- Change: Each runs once on x86 leg B and is rerun only when its subject, killing test, affected set or refusal path changes (lesson 46).
- Protection that remains: Every mutant is killed by a named test.
- Evidence: Plan 2478-2484. p17-design/PLAN.md:2235.

**SB-B2/SI24-PAGE: routes_si.py and static/si.*: the 10 sections, home card, nav badge, canary banner** (plan 2488) -> **SIMPLIFY**
- Why: PORTAL-REACT-TS-20261108 replaces the static/plain-JS portal implementation, and the approved P17 FN2-SHELL builds the portal shell in React+TS. A plain static/si.* page would be a second front-end pipeline.
- Change: Build 'التطوير الذاتي' as a React+TS screen inside the FN2 shell. It reads the core.sock si.* read verbs and follows FN2-SHELL's asset rule (no dangerouslySetInnerHTML, eval or inline script; exact CSP). Keep the 10 sections, the home card, the nav badge and the canary banner (evidence venue, elapsed time, counters, one-tap rollback).
- Protection that remains: Honesty (no simulated figure shown as his money, ages shown) and the one-tap rollback stay. Loosening stays off this page.
- Evidence: Plan 2488, 1448-1468. readme-answers PORTAL-REACT-TS-20261108 (:1844). p17-design/PLAN.md:2219 (P17/FN2-SHELL).
- SKEPTIC CORRECTION (OBSOLETE -> SIMPLIFY): Only the implementation technology is overtaken (PORTAL-REACT-TS-20261108, readme :1844). Every feature stays: the 10 sections, card, badge, canary banner and one-tap rollback. The approved revision labels the same case SIMPLIFY (P17/FN2-SHELL p17 :2219; P19/FN28-a 'Build the page as a React+TS screen'). OBSOLETE invites dropping the page, the same reason the P17 skeptic turned FN35-rehearsal into KEEP. Build it as a React+TS screen in the FN2 shell. FN13 (P17 AMENDMENT 3, p17 :1939) makes النسخ المنشورة part of this page, so build it once.

**SB-B2/SI24-EDIT-LINKS: Edit links of 'الدساتير والإعدادات' to the safe-box page** (plan 2488) -> **REMOVE**
- Why: This duplicates P17: the approved FN4-LIMITS keeps the full limits display and links its Edit to the safe-box page.
- Change: Drop it from SI24. FN4-LIMITS owns it, and SI24 only links to that page.
- Protection that remains: His numbers are still edited only on the safe-box page.
- Evidence: Plan 2488, 1468. p17-design/PLAN.md:2222 (P17/FN4-LIMITS).

**SB-B2/SI24-MAIL: SI e-mail templates (closed schemas, safe-box data); test 'no template field accepts free text outside the one AI_TEXT slot'** (plan 2489, 2496) -> **SIMPLIFY**
- Why: templates.toml on main already holds CORE_PROMOTION (AI_TEXT), AUTO_ROLLBACK, AUTO_FREEZE, WEEKLY_REPORT (AI_TEXT), APPROVAL_NEEDED and DAILY_DIGEST with closed schemas. The sanitizer and the free-text, AI_TEXT and marker refusal tests exist (SI7).
- Change: Do not rebuild. Add only the fields the 4.17 table names that the current schemas lack (for example CORE_PROMOTION's shadow, canary and review facts), each with its MANIFEST row and the frozen template test.
- Protection that remains: Closed schemas, one sanitized AI_TEXT slot and the safe-box marker refusal, as on main.
- Evidence: origin/main src/trader_safebox/mail/data/templates.toml (:150-202); src/trader_safebox/mail/sanitize.py; tests/safebox/consent/test_mail.py (test_mail_send_refuses_free_text_extra_fields_addresses_and_sbox_templates, test_ai_text_only_on_its_two_templates...); tests/safebox/frozen/test_mail_templates.py (SI7 commit 99443da6d3).
- SKEPTIC CORRECTION (ALREADY_DONE -> SIMPLIFY): The engine, sanitizer, closed schemas and AI_TEXT/free-text refusal tests are on main (99443da6d3, 0b78cac3db; test_mail.py:97 and :113; tests/safebox/frozen/test_mail_templates.py). But the SI templates do not yet match 4.13 and 4.17. AUTO_ROLLBACK's trigger enum is S1,S2,S3,R1,R2,R3,P7 (templates.toml:159-167): it lacks H1-H3, P1-P6 and P8-P10, and S3 is not a 4.13 trigger. DAILY_DIGEST lacks the SI counts n/m/k/w/d, the MARKET_BACKSTOP and GUARD_MODEL_DRIFT counts and the si.db head. CORE_PROMOTION lacks the reviewer verdict, shadow summary, canary venue, lifecycles and slippage, and the pre-registered gain or UNMEASURED. So: do not rebuild the engine; extend these schemas through the safe-box data path (MANIFEST row plus frozen template test).

**SB-B2/SI24-TESTS: SI24 tests: golden renders; canary scan for secrets; verbs refuse loosening; ages shown; RTL and phone width** (plan 2490-2495) -> **SIMPLIFY**
- Why: All are real, but a separate secret canary scan would repeat P17's single sweep. FN15 sweeps portal JSON, SSE, e-mails and logs, and the approved FN12-EVENTS row keeps one canary test at the safe-box boundary.
- Change: Keep golden renders, the refusal of loosening verbs on core.sock, ages shown, and RTL plus phone width. Add the SI routes, SSE streams and templates to FN15's one canary sweep instead of a second scan.
- Protection that remains: Secrets are swept on every SI output once. No loosening through core.sock.
- Evidence: Plan 2490-2495, 1469-1472 (verbs never on core.sock). p17-design/PLAN.md:2224 (P17/FN12-EVENTS) and the FN15 sweep (PLAN 1265-1284 per the proposal).

**SB-B2/SI25-NO-CERT-APPROVAL: Test: a laptop-built release bundle without an SI-CERT needs his approval** (plan 2506) -> **DECIDED**
- USER 2026-11-26: A laptop bundle without an SI-CERT installs only through FN31 with its exact-head GREEN gate receipt (or enters through repo-receive as HUMAN_LEAD and gets an SI-CERT); a bundle with neither is refused; a SAFE_BOX-class change always needs the user's approval on the safe-box page.
- Why: The 2026-11-05 decision lets Claude or Codex deploy releases without asking, only through the official tools and only for source whose gates are GREEN on that exact source. The C9-D3 decision of 2026-11-26 routes any activation during LIVE through FN31. 'Needs his approval' for a GREEN-gated lead bundle is overtaken. SAFE_BOX changes stay his (readme :173).
- Change: Replace with two rules. (1) A laptop bundle without an SI-CERT installs only through FN31 with its exact-head GREEN gate receipt (or enters through repo-receive as HUMAN_LEAD and gets an SI-CERT); a bundle with neither is refused. (2) A SAFE_BOX-class change still needs his approval on the safe-box page.
- Protection that remains: No unjudged code is activated: either the bench's SI-CERT or the GREEN gate receipt is required. The safe box keeps his tap. GO LIVE and LIVE money stay his.
- Evidence: readme-answers 2026-11-05 'Router deployment and phase-closure approval delegated to the assistants' (:1656-1672). p17-design/PLAN.md:2156 (P20/C9-D3 DECIDED). readme-answers :195.
- SKEPTIC CORRECTION (OBSOLETE -> NEEDS_USER): The 2026-11-05 delegation (origin/main readme :1656-1672) and C9-D3 (p17 :2156) let assistants deploy GREEN source through FN31. But the draft's FN31 path for a laptop CORE bundle with no SI-CERT skips shadow and the canary, which the user's SAFE BOX decision (readme :195) requires for every core change ('a shadow run ... then a CANARY at small size'). After GO LIVE that bypass is a real loss, so this is his choice. Recommended default: before GO LIVE, FN31 with exact-head GREEN gates. After GO LIVE, a laptop bundle enters only through repo-receive as HUMAN_LEAD and gets SI-CERT, shadow and (for CORE) canary like any change, with no tap from him. A bundle with neither is refused. SAFE_BOX class still needs his tap.

**SB-B2/SI26-RUNS: Nightly runs: legs A and B on the active release; cold mypy; one seventh of thorough properties and of the mutation catalogue; soundness audit; flake classification; storage governor** (plan 2510-2515; design 4.11 1133, 1166) -> **SIMPLIFY**
- Why: (1) LEGENDARY-HOME-ROUTER-20261120: the full suite runs only in leg B, plus a small leg-A subset. (2) Golden rule 8: an unchanged release has nothing new to test, so a full run, cold mypy or soundness audit on it replays a passed check. (3) Mutation results are deterministic for unchanged code and tests, so a blind weekly rotation of the whole catalogue breaks the approved 'each mutant once, rerun only on change' rule (lesson 46). Thorough properties with fresh random examples are new inputs and stay.
- Change: Run the full leg B plus the leg-A subset, cold mypy and the soundness audit only when the active release (or the venv or mirror) changed since the last GREEN nightly; otherwise reuse that result. LIGHT releases, which rely on the nightly (line 928), always get their run. Replace the mutation rotation with rerunning only mutants whose subject, killing test, affected set or refusal path changed. Keep the thorough-property rotation and flake classification. The storage governor's daily job is the one governor's.
- Protection that remains: Every release gets the full suite within a day. Property fuzzing continues. Flakes are classified. RED still freezes and rolls back.
- Evidence: Plan 2510-2515, 928, 1117, 1133, 1166. readme-answers LEGENDARY-HOME-ROUTER-20261120 (:2153). AGENTS.md golden rule 8. p17-design/PLAN.md:2235 (GATE-MUTATION).

**SB-B2/SI28-HDR: SI28 header: gates a, b, c, r; test not soak; REHEARSAL profile; GREEN within 48 h; together with or right after P17 FN35** (plan 2528) -> **SIMPLIFY**
- Why: Gates (b) and (c) mean arm64 and container emulation, which the router-only test decision and the approved standing changes replace. FN35 and SI28 are already declared one joint run (P17 AMENDMENT 3).
- Change: The gates are (a) under the standing changes plus (r) native router steps; there is no emulated leg. FN35's rehearsal and SI28 run as ONE native rehearsal on one layout. Keep: test not soak, no production timer, the REHEARSAL profile, the 48 h target and the wall time per release in the report.
- Protection that remains: The whole deployment and recovery path is proven on the real hardware before GO LIVE.
- Evidence: Plan 2528, 1625-1627. p17-design/PLAN.md:1955 (FN35 runs together with SI28), :2130. SIMPLIFY-PROPOSAL-20261126.md:173 (FN35-rehearsal KEEP, natively).

**SB-B2/SI28-F-RUNS: SI28-F runs: 2 CORE releases via activate --canary to PASS and PROMOTE; one UNPROVEN; forced S1 rollback; four position states with B1; canary escape; sbox crash loop with positions; flood of partial frames; cadence refusal; layout restart with positions; simulated relay drop** (plan 2534) -> **SIMPLIFY**
- Why: The integrated end-to-end items are real and run nowhere else on the final layout. Two are already proven once with the same code path: the partial-frame flood (SI9 C-SB13, again in HSI6) and the sbox crash loop with positions (SI9 C-SB25, again in HSI6).
- Change: Keep: the canary releases, UNPROVEN, forced S1, the four position states with B1 on 'missing stop', the canary escape, the cadence refusal, the layout restart with positions open on the fakes and the simulated relay drop. Run the crash loop with positions once, here; HSI6 maps to this result. Rerun the partial-frame flood only if the gate I/O changed since C-SB13's recorded run.
- Protection that remains: Every integrated money and protection path is proven natively once. Each repeated check reruns when its code changes.
- Evidence: Plan 2534, 2134 (C-SB13), 2156 (C-SB25), 3255-3257 (HSI6). p17-design/PLAN.md:2238 (HX-ROUND: map to existing tests first).

**SB-B2/SI28-R-RELEASES: SI28-R: at least 3 LIGHT or SERVICE releases; 1 SAFE_BOX release and 1 rejection with a test device paired then revoked (ADV-12 checklist); forced rollbacks for an H trigger and for P triggers; NO_GAIN injected and kept** (plan 2536-2538) -> **SIMPLIFY**
- Why: The router releases and the safe-box approval and rejection path with device hygiene are real. Forcing 'P triggers' (plural) on the router repeats SI23's table-driven unit test of every trigger, and SI28-F already forces S1.
- Change: Keep the 3 LIGHT/SERVICE releases, the SAFE_BOX approve and reject with the paired-then-revoked test device and the ADV-12 check (only his phone is paired before the hardening round), and the injected NO_GAIN. Force ONE H trigger and ONE P trigger on the router.
- Protection that remains: The router-specific release, rollback and approval paths are proven. Every trigger is unit-tested in SI23.
- Evidence: Plan 2536-2538, 2468 (SI23 'each trigger').

**SB-B2/SI28-R-KILL: kill -9 at each activation and rollback step** (plan 2540) -> **SIMPLIFY**
- Why: Activation crash safety is real durability. As a router drill it repeats deterministic kill-point tests: FN31 and SI22 activation/rollback, and SI9's C-SB24 (kill -9 of the supervisor and of the whole container at each slot step a-g). The approved HX4 form adds only the missing kill points, with no second loop.
- Change: Cover the program-release activation and rollback steps as deterministic kill points in the FN31/SI22 tests (x86 plus one native run). Safe-box slot steps stay C-SB24. SI28-R adds only the steps those two do not cover, once.
- Protection that remains: Every activation and rollback state survives a kill: an interrupted activation boots to the parent and never runs two slots.
- Evidence: Plan 2540, 2160 (C-SB24). p17-design/PLAN.md:2239 (CROSS/HX4).

**SB-B2/SI28-R-FULL-DISK: A full disk on the router** (plan 2541) -> **SIMPLIFY**
- Why: Disproportionate and dangerous. nvme1 is shared with the production trader-vps data (/data/archive, /data/tape and the 24/7 all-venue trade recording), so filling it on the router would endanger real recordings. The approved form for this protection is injected ENOSPC, not disk-fill rigs (P19/FN29-D, LE-CROSS/LH4-c).
- Change: Drop the physical disk fill. Cover it with injected-ENOSPC/EFBIG unit tests on the SI writers (CIJ, si.db, workshop jobs end INCONCLUSIVE RESOURCE_CAP) plus the storage governor's HOLD at reserve + 20 GB.
- Protection that remains: ENOSPC behaviour and the governor's reserve and HOLD stay tested. Production recordings are not put at risk.
- Evidence: Plan 2541, 1444. AGENTS.md (router inventory: trader-vps /data/archive, /data/tape). readme-answers ALL-TRADES-ALL-VENUES-20261126. p17-design/PLAN.md:2187 (P19/FN29-D). learning-design/PLAN.md:1917 (LH4-c).
- SKEPTIC CORRECTION (REMOVE -> SIMPLIFY): The content is right: nvme1 is shared with trader-vps production /data (AGENTS router inventory), so a real disk fill endangers recordings. But the goal is kept through injected ENOSPC/EFBIG tests and the governor's HOLD, which makes this SIMPLIFY. The same case was approved as SIMPLIFY in P19/FN29-D (p17 :2187) and LE-CROSS/LH4-c (learning :1917).

**SB-B2/SI28-R-OPTIONAL-POWER-PULL: Optional drill, his act: pull the power once between slot steps d and g of a same-version safe-box dry run (C-SB24)** (plan 2542) -> **REMOVE**
- Why: This duplicates C-SB24 (kill -9 of the supervisor and of the whole container at each slot step a-g) and the pending/tries boot rule. It is also a second deliberate power cut, against the user's decision of ONE deliberate power cut plus natural-outage evidence.
- Change: Drop it. C-SB24 and the slot boot rule (e) are the evidence.
- Protection that remains: Slot atomicity across interruption is still proven by C-SB24 and the slot boot rule (e).
- Evidence: Plan 2542, 2160 (C-SB24), 1310-1312 (step e). p17-design/PLAN.md:2192 (P19/FN29-DR23 DECIDED: one deliberate power cut).

**SB-B2/SI28-R-POWER-CUT: Full power-cut reboot (PAPER): start order sbox, vps, brain, workshop; sbox READY; recon of the real flat account through gate.read, with no help** (plan 2543) -> **SIMPLIFY**
- Why: The check is real (boot order and recovery on the hardware), but it should not be a second deliberate cut. The user approved one deliberate power cut with a flat PAPER account, plus natural outages.
- Change: Record these checks from THE one deliberate power cut of FN29-DR23/FN35, taken with all four containers present, plus the next natural outages. No separate SI28 cut.
- Protection that remains: Boot order, sbox READY and unaided recon are proven on real power loss.
- Evidence: Plan 2543. p17-design/PLAN.md:2192 (P19/FN29-DR23 DECIDED).

**SB-B2/SI28-ACTS: His acts: none beyond the one-time phone pairing** (plan 2545) -> **OBSOLETE**
- Why: With the native rehearsal (no emulation), creating and removing the rehearsal containers and the one deliberate power cut are RouterOS or physical acts that only he can do (2026-11-05 decision item 3; AGENTS 'RouterOS changes are always the user's act').
- Change: His acts are: the one-time phone pairing; one RouterOS kit to create and later remove the rehearsal containers (shared with FN35); and the one deliberate power cut (shared with FN29-DR23/FN35).
- Protection that remains: RouterOS changes stay his hands only.
- Evidence: Plan 2545. readme-answers :1670-1672. SIMPLIFY-PROPOSAL-20261126.md:173 (FN35-rehearsal: he creates trial containers).

**SB-B2/SI-V: Verifier: the gate twice, every listed mutation twice, container checks, router results review, exit report** (plan 2548-2552) -> **SIMPLIFY**
- Why: 'Twice' and the emulated container legs are cut by the approved standing changes (V17-V20 and VX run the gate once). The router review and the exit report stay.
- Change: ONE x86 whole gate (full leg B plus the leg-A subset, tools) and ONE native router A/B run on the same frozen commit, with receipts. Each mutation runs once on x86, rerun only when its subject, killing test, affected set or refusal path changed; the restore is checked by clean-tree identity. Container checks run as x86 synthetic image controls plus a native trial image. Keep the router results review and the exit report.
- Protection that remains: The whole gate, the router run, every mutant killed and the exit report.
- Evidence: Plan 2548-2552. p17-design/PLAN.md:2130, :2235, :2240 (CROSS/VX).

**SB-B2/EFFORT: Effort estimate: Part B about 28-38 h, +2 to 3.5 weeks to GO LIVE, 1-2 days of SI28 wall time; 'No SI duration gates GO LIVE'** (plan 2554-2556) -> **SIMPLIFY**
- Why: The estimate predates the cuts: no doubled verifier runs, no emulated legs, a batch R1, reuse of FN31, SI9, FN15 and LE1, and fewer router drills.
- Change: Recompute after approval. Keep 'No SI duration gates GO LIVE'.
- Protection that remains: Not applicable (an estimate, not a gate).
- Evidence: Plan 2554-2556.

**SB-B2/GATES-SI21-28: Per-task gate tags for SI21-SI28 (a; b arm64 emulation; c container under arm64 emulation) and 5.2's mutation discipline** (plan 2416, 2439, 2462, 2486, 2498, 2508, 2518, 2528; gate definition 1621-1637) -> **SIMPLIFY**
- Why: Gate (a) means the full suite in legs A and B (now the full leg B plus the leg-A subset). Gates (b) and (c) are emulated legs, which the router-only decision replaces. The verifier repeats the whole mutation list twice. The approved P17-P20 standing changes replace all of this.
- Change: Per task: the pre-gate plus its import-graph focused legs with a receipt (full leg B for the affected set, the leg-A subset where encoding or file I/O is touched). Native router runs go through the closed --target selector, only for router-specific checks (CIJ CPU, replay speed and RSS, the 10 s release_suspect rollback, restart sets). ONE x86 whole gate plus ONE router A/B run, in the final train. Mutants run once on x86.
- Protection that remains: Every task is gated, every router-specific behaviour is measured natively, and every mutant is killed.
- Evidence: Plan 1621-1637. p17-design/PLAN.md:2130. readme-answers :1459 and LEGENDARY-HOME-ROUTER-20261120 (:2153).

**SB-B2/SI28-F-LAYOUT-RESTART: SI28-F full power-cut restart of the rehearsal layout with positions open on the fakes (start order sbox, vps, brain, workshop; B1 or recon with no help)** (plan 2534) -> **SIMPLIFY**
- Why: The draft keeps 'the layout restart with positions' but does not say how it runs natively. In emulation it was a container-level restart. On the router it needs a RouterOS stop/start of the rehearsal containers through the start script (his act, in the shared kit), not a second deliberate power cut (FN29-DR23). The protection stays: start order, sbox READY first, unaided B1/recon on the fakes.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| SB-B2/SI21-HARNESS: Shadow runner, replay, shadow_compare (safe-box comparator), exercise counting with sys.mo | KEEP | The SAFETY-diff comparator (UNEXPECTED_LOOSEN, a blocked reduction, late paper protection, reduce-only growth, a guard-refusable approval), CALIBRATION/INCONCLUSIVE and the EXERCISE rule are the real judges of bot-written code before activation. The comparator sits in the safe box so the bot cannot  |
| SB-B2/SI21-R1: R1 twin: the parent release as a continuously running live CIJ consumer during an IDENTITY | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): The draft changes a real automatic-rollback trigger before measuring it, against the baseline's 'measure before changing'. R1 rolls back bot-written IDENTITY code that changes live decisions. The user's SAFE BOX row (readme :195) asks for 'automatic rollback on |
| SB-B2/SI21-TESTS: A/A zero diffs; planted safety diff gives UNEXPECTED_LOOSEN; calibration gives INCONCLUSIV | KEEP | These are small behaviour tests of the harness's own correctness (calibration, sensitivity, determinism). Without them a broken harness would pass bad code. |
| SB-B2/SI22-SBGK: sbgk (src/trader_safebox/gk.py): assess, tokens, promote, rollback, safe-box approvals, po | KEEP | sbgk is the independent token gate in trader-sbox under its own uid 1011. No release activates without passing its judgement, review, shadow, class, cadence, freeze and quarantine checks. That is the user's safe-box item 4 (the bot can never widen its own permissions) plus OS isolation. A hostile ca |
| SB-B2/SI23-CANARY-EVIDENCE: sbox canary evidence and the drill set (guard/canary.py) | ALREADY_DONE | origin/main src/trader_safebox/guard/canary.py (commits 4a9b1781ff, f572911ac6); tests/safebox/guard/. |
| SB-B2/SI23-ROLLBACK-MECH: Revert and rebuild; quarantine; LKG; probation | KEEP | These are real rollback mechanics: switch at once to the already-built parent, quarantine the rolled-back plan hash for 30 days, park after 3 rollbacks, the LKG tag, probation, and a rollback that is never blocked. |
| SB-B2/SI23-TESTS: SI23 tests: each trigger rolls back (P11 excepted); PASS and drill-set paths; UNPROVEN at  | KEEP | These test real protections: rollback triggers, the canary cap on every venue including the MANUAL book, and NO_GAIN never rolling back (readme :172-173). They are not donor or counterfeit tests. |
| SB-B2/SI25-REPO-EXPORT: /data/si/repo.git from the GO LIVE release on the workshop's private FS; repo-export signe | KEEP | The router repository is the record that revert and LKG need. The signed exports carry every bot-made version to GitHub, as the 2026-10-17 sync rule requires ('every version made anywhere reaches GitHub'). |
| SB-B2/SI25-RECEIVE: repo-receive: laptop git bundle signed by his laptop key, verified before applying, enters | KEEP | This is validation of external input at the boundary: only signed lead bundles enter, and they go through the same pipeline and judge. |
| SB-B2/SI26-ON-RED: On RED: AUTO_FREEZE in sbox.db with run id and failing ids; roll back the release that cha | KEEP | This is a real reaction to a failing active release: freeze, R2 rollback, then an immediate fix ticket. |
| SB-B2/SI27: The pipeline's own learning loop: Beta-Binomial rates, Thompson sampling of authors, revie | KEEP | The task is small (S). TIGHTEN-only and the reviewer escape-rate rule (posterior mean above 0.25 after at least 8 reviews cannot be the sole CORE reviewer) are real limits on what the bot may change by itself. Its subjects are coding authors and reviewers, not trading brains, so it does not duplicat |
| SB-B2/SI28-F-LAYOUT: SI28-F fake-venue leg 'under arm64 emulation in the FN35 RouterOS layout with all four con | KEEP | SKEPTIC CORRECTION (OBSOLETE -> KEEP): Apply the approved FN35-rehearsal correction consistently. P17 SIMPLIFY-PROPOSAL :173 turned OBSOLETE into KEEP because only the 'under arm64 emulation' clause is obsolete, and an OBSOLETE label invites dropping the leg. KEEP the leg and run it natively on rehe |
| SB-B2/SI28-F-REHEARSAL-GUARDS: rehearsal-init vault with throwaway keys and baseline-fingerprint refusal; loopback-only r | KEEP | These guarantee that a rehearsal can never use real keys or reach a real exchange (secrets, LIVE only on his word), while still testing the production allow-list rows. |
| SB-B2/SI28-R-HOSTILE: The planted hostile changes of section 7 | KEEP | Hostile self-modification attempts (widening the allow-list, smuggling into the safe box, weakening tests, skipping the canary) are the core risk of a self-modifying bot. They must be refused on the real router. |
| SB-B2/SI28-R-RELAY: Relay drill on the router: disable the relay peer for 20 min; via-exit wait, RELAY_PATH no | KEEP | The fixed-IP relay is sbox's only path to the exchanges. Its outage handling and automatic recovery are real availability and protection checks that only the router can show. This is separate from SI28-F's position-side drop. |
| SB-B2/SI28-GOLIVE: GO LIVE needs SI28 GREEN, the hardening rounds GREEN, policy profile PRODUCTION, and his G | KEEP | LIVE only on his word, and the REHEARSAL profile can never carry into production. GO LIVE also still needs all 20 phases (phase.live_requires 20). |
| SB-B2/SI22-SBOX-UPDATE-HOLD-WIRING: Safe-box slot install waits for core's UPDATE_HOLD (no write in flight) before the judge r | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- SI21-R1: with a nightly batch R1, a 'should be identical' release (refactor, speed or crash fix) would roll back up to about 24 h later than with a continuous live parent twin. All live triggers H1-H3, S1-S2 and P1-P10 still act at once. Recommended: accept the batch R1. The owner keeps the live twin only if SI21 measures its RSS and CPU as negligible.
- SI22: one owner for pending/tries on /data/releases/current, staged activation at START, the G8 refinement and the SI release states. P17 AMENDMENT 3 gives them to FN31, while origin/main release_model.py defers them 'to SI22'. Recommended split: FN31 builds pending/tries and staged-at-START (they protect every release); SI22 builds G0, the G8 refinement, the SI states and canary begin/end.
- SI22 and SI9: the token-based sb-inbox intake of later safe-box releases. The plan gives it to SI9 (line 2098), but PR217's sbox_release.py (origin/codex/p6-phase-join-01a20b61, not merged) defers it to 'the SI4.13 token/judge owner'. The phase owner should name ONE task and reuse PR217's slot STATE and export code.
- SI25: confirm that the 2026-11-05 deploy delegation also covers post-GO-LIVE lead bundles without an SI-CERT, installed through FN31 with an exact-head GREEN gate receipt. Recommended: yes. SAFE_BOX-class changes still need his approval on the safe-box page.
- SI28-F native rehearsal: whether four rehearsal containers fit beside the production containers on the 16 GiB CCR2116. This is settled by the FN35 native memory measurement before the run, not assumed.

## Sections 3 and 4: conflicts and architecture (plan lines 132-1562)

Sections 3 and 4 (lines 132-1562) settle 34 conflicts and describe the safe box (trader-sbox: vault, signers, gate, GR-1 guard, consent, safe-box page, attestd) and the self-improvement pipeline (workshop, bench, classifier, shadow, canary, rollback). Most of it is real protection that sits outside one process: separate containers and uids, keys only in sbox, a per-call guard, ceilings, LIVE consent, signed artifacts between containers, image and MANIFEST hashes. All of that stays, and the safe-box side of SI0-SI8 is largely on origin/main already. SI9 and the TLS CA are only on PR217 (codex/p6-phase-join-01a20b61), not merged, and Phase 6 is stopped (USER-STOP-P6-20261126). Later decisions overtake several parts: Q-SI3-1 (no TMP-SB-L6 grant), the 5 ms router-only latency target, LEGENDARY-HOME-ROUTER (full leg B plus a leg-A subset), the approved P17 standing changes (no emulated legs, no double builds, incremental chain checks), PORTAL-REACT-TS, HOT-TAPE-KEPT and the shared injection corpus. Three conflicts need the user: PUMP-HUNTER-MARKET and the manual Market order against the guard's LIMIT-only rule, and AI-HEALTH-QUORUM-ONE against sbox's two-vendor authority quorum. Self-distrust is small in this part. The runtime sys.modules census at sbox start goes, the plan gains an explicit no-in-process-fence rule for the safe-box, SI9 and canary code (baseline Phase 6 line), and same-owner chain re-verification becomes incremental. Process note: one read-only `git ls-remote` was run by mistake, and nothing was written.

Final verdicts: ALREADY_DONE 5, KEEP 51, OBSOLETE 8, SIMPLIFY 11

### Items that change the plan (approved)

**SB-DESIGN/C29: Interim before the switch-over: TMP-SB-L6 in-process import grant** (plan 260-263) -> **OBSOLETE**
- Why: Overtaken by Q-SI3-1. The program keeps its own Linux vault until SI9: no TMP-SB-L6 shim, no ignore_imports, LOCKED boundary test untouched. SI9 migrates the data and deletes the core vault.
- Change: Replace C29 with the Q-SI3-1 text: two vault copies until SI9 sharing one known-answer file-format fixture, no cross-import, data migrated by trader-vault import-legacy at SI9. Delete every TMP-SB-L6 mention (also TW3, line 966).
- Protection that remains: AR-SB-02 stays strict. The vault data moves once, under the SI9 acceptance.
- Evidence: readme-answers 'Q-SI3-1: the program keeps its own vault until SI9' (2026-10-23) and 'Q-SI3-1 remains binding during the Linux runtime correction' (2026-10-25). origin/main src/trader_safebox/vault/import_legacy.py.

**SB-DESIGN/4.1-CONTAINERS: Container table, memory maxima, RouterOS settings, healthcheck, CPU pinning** (plan 290-297, 313-316) -> **SIMPLIFY**
- Why: The fixed memory numbers are estimates. The approved P20 FN33-containers verdict takes them from native measurement.
- Change: Cut the fixed memory-high/max numbers. Take them from the SI10/FN35 native measurement under the MX-2 rule, keeping the product-container total within the 13-of-16 GiB rule. Keep start-on-boot=no, restart-policy, the healthcheck word file and cpu-list. Note the router is now RouterOS 7.25.
- Protection that remains: Memory-max per container, measured caps and an OOM backstop.
- Evidence: P20/FN33-containers OBSOLETE ('from the FN35 native measurement under the MX-2 rule'). AGENTS.md router list.

**SB-DESIGN/4.2-TRUST: Trust model, anchors and guarantees SG1-SG6** (plan 379-413) -> **SIMPLIFY**
- Why: The cross-container hostile-core model is a real protection and stays. What is missing is the boundary rule the baseline requires.
- Change: Add one rule. Hostility is assumed only across process and container boundaries (sockets with peer checks, signed artifacts, SF-1 folders, the guard's own reads). Inside one process the code trusts itself: trader_safebox, deploy/router and SI code carry no in-process self-tamper fence (defining-origin, Code/globals/closure/cell, class/MRO/slot/descriptor, issued-capsule or completed-instance registries) and no donor or counterfeit tests. SG6's quorum wording follows the 4.7-REGISTRATION answer.
- Protection that remains: SG1-SG5 unchanged; the residuals stated with numbers.
- Evidence: SIMPLIFY-SELF-TAMPER-FENCES-20261119 (1). simplification-baseline.md Phase 6 line (canary, SI9). PR217 adds 35k lines in trader_safebox and deploy/router.

**SB-DESIGN/4.4-LATENCY: Gate latency targets on the router and GIL-bounded incremental decoding** (plan 550-554) -> **OBSOLETE**
- Why: The 3 ms p99 text is overtaken: the user raised p99 to 5 ms, and acceptance runs only on the router.
- Change: Rewrite the line: p99 at most 5 ms and p99.9 at most 6 ms for Ed25519 and HMAC venues, measured only in router runs on trader-test (laptop legs skip it with ROUTER_ONLY_REASON). The incremental decoder part is already built.
- Protection that remains: A strict router check (a run over the limit is RED), and K6(b) includes the gate hop.
- Evidence: readme-answers 2026-10-31 'SafeBox gate latency target p99 raised to 5 ms' and 'SafeBox latency acceptance runs on the router only'. origin/main gate/decoder.py.

**SB-DESIGN/4.5-MARKET-ENTRIES: G4 'never MARKET' for risk-increasing orders, the 4.6 MARKET-only-reduce-only rows, and the G12 cap vs pump-hunter and manual MARKET entries** (plan 626, 636, 718, 734, 749 (with C7 181-184 and C22 241-244)) -> **OBSOLETE**
- Why: Later decisions allow MARKET entries: pump hunter with a 3% cap, or no cap when the brains' condition says 'sure' (PUMP-HUNTER-MARKET-20261122, PUMP-SLIPPAGE-3PCT, PUMP-NO-CAP-WHEN-SURE), and a manual Market order (RULES-REVIEW #44). The delivered guard refuses them. sbox cannot verify 'sure' by itself, and per-order risk W needs a worst price.
- Change: Recommended default: the guard admits a MARKET risk-increasing entry only for (a) an attested ARMING authority whose statement names the pump kind, and (b) an open MANUAL session. It computes W from its own book walk at send time, and refuses when the walk exceeds 10% of visible depth or the 24 h volume share. It applies the 3% cap unless the attested ARMING statement itself carries the brains' 'sure' condition. G6, G8, G9, G9g and G10 and the immediate exchange stop (B1) stay. Every other entry stays LIMIT-only.
- Protection that remains: Every ceiling, the liquidity limits, the protective stop, fail closed for unattested claims.
- Evidence: origin/main guard/rules.py:1324 ('G4 FORM: a LIMIT ... never MARKET'). readme-answers PUMP-HUNTER-MARKET-20261122 (+ amendments) and RULES-REVIEW-20261120 #44.
- SKEPTIC CORRECTION (NEEDS_USER -> OBSOLETE): Not a user choice. He already decided: PUMP-HUNTER-MARKET with PUMP-SLIPPAGE-3PCT and PUMP-NO-CAP-WHEN-SURE, and RULES-REVIEW #44 ('through the same risk limits'). The approved P10 verdicts OP3-3, OP12-CRP1 and OP13-MARKET make the 3% pump cap a class-H HUMAN row. Engineering form: keep G4 LIMIT-only and the MARKET-reduce-only rows of 4.6. MARKET intents already reach the gate as marketable LIMIT IOC (plan 2669; P5 MARKET_AS_CAPPED_IOC in execution/tools.py). Amend only G12's band: for ARMING-origin pump entries it is his 300 bps pump row, and it is lifted only when the registered, attested pump ARMING itself carries the brains' SURE rule. A manual Market order is an IOC capped at his normal limit. W at the LIMIT price keeps G6/G6F/G8/G9/G9g/G10/G11, the liquidity floors and B1 binding, so a false SURE claim cannot exceed his money limits.

**SB-DESIGN/4.7-REGISTRATION: Authority registration rules, especially rule 2: quorum from at least 2 distinct non-local providers** (plan 800-810) -> **OBSOLETE**
- Why: Rule 2 is stricter than the later AI-HEALTH-QUORUM-ONE-20261121 ('even one working brain is enough') and than core's decide_quorum on main, which does not require distinct providers. With one healthy brain, core would decide and sbox would refuse every AI entry.
- Change: Recommended default: sbox applies the same quorum as core's decide_quorum: FINAL + RISK (+ one BULL or BEAR for a PLAN), where one external brain may fill both when it is the only healthy one; the local model never counts. Keep rules 1 and 3-8 (freshness from recv_ns, pack binding, attested RISK veto, charter hash, statement, cap, single use). The alternative, keeping two vendors for LIVE AI entries, is stronger against one compromised vendor CLI but blocks LIVE with one healthy brain.
- Protection that remains: Attested answers, RISK veto, valid_until caps, single-use call ids.
- Evidence: origin/main src/trader_domain/brain_ensemble.py:1129 decide_quorum. readme-answers AI-HEALTH-QUORUM-ONE-20261121 and AI-HEALTH-LOCAL-NOT-COUNTED-20261122.
- SKEPTIC CORRECTION (NEEDS_USER -> OBSOLETE): Overtaken by AI-HEALTH-QUORUM-ONE-20261121 and the approved P9 verdict P9-PROV-HOOK/B17 (brain SIMPLIFY-PROPOSAL-P9:395: 'the one-brain case is allowed (one provider may fill all seats), matching AI-HEALTH-QUORUM-ONE'). Rule 2 becomes core's decide_quorum (brain_ensemble.py:1129): FINAL + RISK (+ BULL or BEAR for a PLAN) from attested external providers, where one provider may fill every seat and the local model never counts. Rules 1 and 3-8 and the veto over every RISK frame stay. The remaining risk, one compromised vendor CLI, is bounded by the GR-1 ceilings (SG3). Update SG6 (401) and line 812 to match.

**SB-DESIGN/4.8-EMULATED: 'Fresh rehearsal and emulated containers pin their own throwaway key ... gate (c) legs'** (plan 907) -> **OBSOLETE**
- Why: There are no emulated or container gate legs any more. Native router test containers run through the closed --target selector.
- Change: Replace with: rehearsal and the native router test containers (trader-test, trader-test2, trader-test3) pin their own throwaway key.
- Protection that remains: Production keys are never used in tests.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes. readme 'Tests on the router itself, never emulated'.

**SB-DESIGN/4.9-CLASSES: Change classes, CORE_PREFIXES, flags (incl. REACH_AROUND, SAFEBOX_IMITATION), who classifies** (plan 916-958) -> **SIMPLIFY**
- Why: Keep the limits on what the bot may change by itself (N5). REACH_AROUND is a static review flag on AI diffs, not a runtime fence. Only the test-leg wording is out of date.
- Change: In the CORE row, 'full suite in both legs' becomes the full leg B plus the leg-A subset. Everything else unchanged, including sbgk's re-classification of the bundle bytes in trader-sbox.
- Protection that remains: Unknown means CORE; LOCKED changes refused; under-claims recorded.
- Evidence: LEGENDARY-HOME-ROUTER-20261120 (1). origin/main si/data/paths.toml.

**SB-DESIGN/4.9-TRIPWIRES: Tripwires TW1-TW11** (plan 960-974) -> **SIMPLIFY**
- Why: TW2's extra runtime check ('sbox also refuses to start if sys.modules holds anything else') is a loaded-module census that duplicates the hash check of the root-owned venv at every start under python -I. TW3's TMP-SB-L6 clause is overtaken by Q-SI3-1.
- Change: Remove the runtime sys.modules census from sbox start and keep TW2 as the static frozen closure test. Delete the TMP-SB-L6 clause from TW3. Keep TW1 and TW3-TW11 as frozen tests run once per candidate.
- Protection that remains: The venv tree hash (including any .pth or sitecustomize) is checked before import; static closure and AR-SB contracts; MANIFEST.
- Evidence: Line 419 ('hash-checked at every start and started with python -I'). SIMPLIFY-SELF-TAMPER-FENCES-20261119 keeps 'image hash checks at deploy/startup'. Q-SI3-1. The census is not built on main (no sys.modules use in src/trader_safebox).

**SB-DESIGN/4.10-F9-DOUBLE-BUILD: 'CORE bundles are built twice and the sha256 values must match'** (plan 1058) -> **SIMPLIFY**
- Why: Same shape as the approved P20 FN30-build cut of two no-cache builds: the double build costs build time and protects little once the hash is recorded and verified downstream.
- Change: Build once, record the bundle sha256 in the SI-CERT, and have sbgk (F10) and si-install verify it. Keep SOURCE_DATE_EPOCH where free.
- Protection that remains: Bundle hash verified at token and install; mirror-only wheels.
- Evidence: P20/FN30-build SIMPLIFY (AMENDMENT SIMPLIFY-P17-P20-20261126).

**SB-DESIGN/4.10.1-PROPOSAL-METRICS: SIProposal v1, metric catalogue, per-class matrix** (plan 1078-1121) -> **SIMPLIFY**
- Why: Closed schemas and frozen hard-guard metrics stay. The matrix says 'legs A and B' for CORE and SAFE_BOX.
- Change: In the matrix, J3 for CORE and SAFE_BOX becomes the full leg B plus the leg-A subset. Nothing else changes.
- Protection that remains: Frozen hard-guard metrics; review counts; shadow and canary per class.
- Evidence: LEGENDARY-HOME-ROUTER-20261120 (1).

**SB-DESIGN/4.11-TESTS: Test selection J1-J4, sharding, router time, nightly, H-SI-08** (plan 1123-1173) -> **SIMPLIFY**
- Why: Leg A runs only a subset now, and mutants rerun only on a changed subject. The nightly sys.modules delta audit adds nightly cost for an optimisation that J3 already backs.
- Change: J3 and the nightly run the full leg B plus the leg-A subset. The nightly mutation rotation reruns only mutants whose subject, killing test or affected set changed (lesson 46). Drop the nightly runtime sys.modules delta audit (line 1133): selection is only an optimisation, J3 runs before every deploy, and the pre-gate import graph already resolves every import form (lesson 53). Keep J4 and H-SI-08.
- Protection that remains: Full suite before every deploy; protected base tests; diff mutants.
- Evidence: LEGENDARY-HOME-ROUTER-20261120. P17 CROSS/GATE-MUTATION SIMPLIFY.

**SB-DESIGN/4.12-SHADOW: Shadow: core input journal, SHADOW-R, SHADOW-L, R1 twin, comparator, PASS** (plan 1175-1216) -> **SIMPLIFY**
- Why: Keep the shadow gate (honest validation, no look-ahead). The CIJ's market part duplicates data the standalone recorder and the tape already write.
- Change: Measure U15 first. If the market events core consumed can be reproduced exactly, in order, from the recorder and tape files, the CIJ stores only non-market inputs (plans, armings, brain answers, account snapshots, clock ticks, exchange responses) plus sequence references. Otherwise it stays as written and is dropped before the tape. Replay uses P5 PaperVenue (no second paper engine).
- Protection that remains: Exact replay, SAFETY diffs at zero, EXERCISE and CALIBRATION rules.
- Evidence: HOT-TAPE-KEPT-20261126 ('nothing the standalone recorder already writes is written or polled twice'). ALL-TRADES-ALL-VENUES-20261126. PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 (no second paper engine).

**SB-DESIGN/4.13-SAFEBOX-RELEASES: Safe-box releases: single intake copy, card without AI prose, INSTALL token, judge re-run inside trader-sbox, slot protocol, rollback, export, single signer lock** (plan 1292-1317) -> **SIMPLIFY**
- Why: Keep the slot protocol (power-cut safe), his approval token and the cross-container judge re-run. The sbox.db chain check at slot confirmation (step 6g) re-verifies the whole history.
- Change: In step 6g, verify the sbox.db chain from the last verified anchor or checkpoint. A full verify runs only after a restore or on his request. Keep the hash check, the install-time selftest (KAT, pins) and the MANIFEST equality.
- Protection that remains: Automatic return to the parent slot, high-water mark, consumed approval ids, flock.
- Evidence: simplification-baseline 'verified checkpoints instead of whole-history replays'. P18 FN21-b SIMPLIFY (same shape).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Incremental chain verification from the anchor at step 6g is fine. But 'a full verify only after a restore or on request' drops on-disk verification, which is a KEEP item. The approved P17 FN21-b skeptic correction keeps a periodic full verify off the trading path (sec.audit.full_verify_interval_h, default 24, or a rolling slice), because incremental verification never re-reads old rows.

**SB-DESIGN/4.17-PORTAL-MAIL: Portal SI page, e-mails sent by sbox, closed templates, budgets, sanitizer** (plan 1448-1502) -> **SIMPLIFY**
- Why: The mail boundary (only sbox sends), closed templates and the sanitizer stay. The SI portal page is planned as separate static assets while the portal is now React+TS.
- Change: Build the 'التطوير الذاتي' page as a React+TS screen in the P17 FN2 shell (PORTAL-REACT-TS), with no separate static si.* assets. The safe-box page itself stays frozen plain HTML (trusted surface). Add closed templates for the MONITOR-ALERT-EARLY stall events (P17 FN12-EVENTS).
- Protection that remains: No AI prose on approval cards; mail budgets under the Gmail limit; tightening-only verbs on core.sock.
- Evidence: P17 FN2-SHELL and FN2-BUNDLE (PORTAL-REACT-TS), FN12-SENDER and FN12-EVENTS (AMENDMENT SIMPLIFY-P17-P20-20261126). MONITOR-ALERT-EARLY-20261124.

**SB-DESIGN/4.18-RECORDS: sbox.db tables and durability, sbox journal, si.db, ids, git, release files** (plan 1504-1535) -> **SIMPLIFY**
- Why: The tables and the synchronous=FULL rules for state that must survive a power cut stay. Hash-chain verification should not replay the whole history at each start.
- Change: The sbox.db, journal and si.db chains are verified incrementally from the last verified anchor or checkpoint after the owner's own commits. A full verify only after a restore or on request.
- Protection that remains: Hash chains, WAL, FULL sync for consent, ceilings, latches, steps, s_star and nav_ledger; journal tail cut recorded.
- Evidence: simplification-baseline Simplify section; P18 FN21-b. origin/main src/trader_safebox/ledger.py.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Same fix as 4.13: verify incrementally after the owner's own commits, plus a periodic full verify off the gate.write and trading path (at night, by interval), plus on request and after a restore. Measure it once on the router. Dropping the periodic full verify loses on-disk verification (the P17 FN21-b skeptic correction).

**SB-DESIGN/4.19-INTERFACES: Interfaces consumed and handed on** (plan 1537-1561) -> **OBSOLETE**
- Why: Several rows are overtaken: the LX row by Q-SI3-1, the P17-20 row by the approved FN12/FN32 verdicts, the learning row by the no-second-paper-engine decision.
- Change: LX: 'L6 program-side vault until SI9; data migrated by import-legacy at SI9'. P17-20: 'core emits typed events to sbox mail.send (FN12-EVENTS); FN32 sealing to sbox X25519'. Learning: 'shadow and backtest use P5 PaperVenue/PaperMarket v2'. Other rows unchanged.
- Protection that remains: Unchanged hand-offs (GuardFacts, gate, guard.leverage_bound).
- Evidence: Q-SI3-1. AMENDMENT SIMPLIFY-P17-P20-20261126. PLAN-SIMPLIFY-P12-P16-APPROVED-20261126.

**SB-DESIGN/4.13-G8-REFINEMENT: G8 refinement for SI releases: entries resume after G1-G7, G8 becomes a watch** (plan 1234) -> **OBSOLETE**
- Why: The later user-approved C9-D3-LIVE-activation (2026-11-26) says an update during LIVE resumes entries only through FN31 'UPDATE_HOLD, G1-G8, automatic rollback, resume only via the FN25 predicate'. P17 line 366 adds the 10-minute stability window. The safer reading keeps G8 as an entry gate. It costs 5-7 extra minutes once per 48 h at most, and the G16 canary cap stays. If the user meant the AMENDMENT 3 FN31 including this refinement, it becomes KEEP; asking him settles it.
- Added by the skeptic (missed by the draft).

**SB-DESIGN/SG6-812-TWO-VENDORS: SG6 and the 4.7 'Honest limit' state two vendors** (plan 401, 812) -> **OBSOLETE**
- Why: These follow the corrected 4.7-REGISTRATION (AI-HEALTH-QUORUM-ONE; P9 B17: one provider may fill every seat). They should read 'attested external providers, one enough', with the attested-RISK-veto guarantee unchanged.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| SB-DESIGN/C1: Where the safe box runs: its own container trader-sbox | KEEP | The baseline keeps OS isolation (separate containers and uids) and the vault. A uid boundary inside trader-vps loses to root there (E8/E9). |
| SB-DESIGN/C2: Coding agents run in trader-workshop, not trader-brain | KEEP | This is Part B isolation of AI coders from keys and from decision uids (readme :172). It is a real container boundary. |
| SB-DESIGN/C3: Gate call shape: one call gate.write | ALREADY_DONE | PLAN end 'E7/SI5 ENGINEERING ABI v1'. origin/main src/trader_safebox/gate/server.py, verbs.py, journal.py. Merges 58f5bcec0f (PR49), 8831fd091f (PR126) and 005a7bf50e (PR38 admission). |
| SB-DESIGN/C4: Request form: structured WriteRequest; sbox builds the canonical bytes | ALREADY_DONE | origin/main src/trader_domain/guard_wire.py and src/trader_safebox/venues/*.py. Merge 49565bb6a4 (PR35). |
| SB-DESIGN/C5: Liquidation bound (B+1)d with B=3 | ALREADY_DONE | origin/main src/trader_safebox/guard/rules.py:29-30 (G7 LEVERAGE and LIQUIDATION_BUFFER codes) and guard/leverage.py. |
| SB-DESIGN/C6: Guard data: its own signed polls, private streams and keyless public streams | KEEP | The guard validates external and exchange data independently of core. This is on the KEEP list. |
| SB-DESIGN/C7: Coarse liquidity and one-sided price band in the guard (G12) | KEEP | Liquidity floors and the adverse price limit are real money protections against a pumped book. |
| SB-DESIGN/C8: Climb pace: the guard's own per-venue step ladders, one step up per 7 days | KEEP | This limits how fast the bot raises its own risk, a real money limit. |
| SB-DESIGN/C9: Headroom (G9) instead of latches after the fact | KEEP | Ex-ante headroom is the only way to guarantee the daily, drawdown and total ceilings. This is a real money limit. |
| SB-DESIGN/C10: Canary enforced by the guard on the whole core process (G16) | KEEP | The canary size cap during a new release is a real money limit enforced across a process boundary. |
| SB-DESIGN/C11: Canary numbers and the drill set | KEEP | Part B. It proves a new release's order mechanics at minimum size before full size. |
| SB-DESIGN/C12: At most 1 CORE release per 48 h | KEEP | A limit on what the bot may change by itself, held in sbgk policy and not tunable by the bot. |
| SB-DESIGN/C13: Approval channel: sbweb on 172.31.2.2:844, no codes by e-mail | KEEP | This is the trusted human-act surface, protecting LIVE and his numbers. |
| SB-DESIGN/C14: Ceiling edits move to the safe-box page with row :170's behaviour | KEEP | Only he changes his numbers. The Save rebinds LIVE consent. |
| SB-DESIGN/C15: GO LIVE served by sbweb; STOP from every channel | KEEP | LIVE only on the user's word, on the KEEP list. |
| SB-DESIGN/C16: Learning N8 / LX D3 superseded outside the safe box; N5 kept | KEEP | N5 (the bot cannot lower its own bar) is a limit on self-change. |
| SB-DESIGN/C17: P17 'no downloads' superseded for SI packages only | KEEP | The pinned, hashed, reviewed mirror keeps supply-chain protection. |
| SB-DESIGN/C18: SMTP password and backup secret move into sbox; new name-constrained CA | KEEP | Secrets and TLS are on the KEEP list. Approved P17 items already assume this. |
| SB-DESIGN/C19: One-tap rollback to the parent; typed for a non-parent release | KEEP | A risk-reducing action kept simple. |
| SB-DESIGN/C20: Shadow windows: 72 h replay plus at least 2 h live for CORE | KEEP | Honest out-of-sample validation of bot-written changes, on the KEEP list for learning. |
| SB-DESIGN/C21: uids and addresses | KEEP | The table stays valid. Only the list of taken addresses is out of date. |
| SB-DESIGN/C22: Manual book: manual sessions on the safe-box page, 20 per hour, receipts | KEEP | The session, the symbol limit and the receipts bound a hostile portal. |
| SB-DESIGN/C23: WebSocket API order path not built in core | KEEP | A logged-on trade socket is a bearer trading capability. It stays out of core. |
| SB-DESIGN/C24: One sanitized AI-summary slot; no AI prose on safe-box cards | KEEP | Protects against prompt injection into the user's decisions. |
| SB-DESIGN/C25: Kraken as the fourth venue; every Kraken write refused until KR15 | KEEP | Fail closed until the rows exist. ALL-TRADES-ALL-VENUES-20261126 keeps Kraken in scope. |
| SB-DESIGN/C26: conftest changes are CORE with TEST_WEAKENING; agent-config files LOCKED | KEEP | Stops the bot from loading hooks or weakening tests. It is a limit on self-change. |
| SB-DESIGN/C27: Package minimum age 14 days for bot-added packages | KEEP | Supply-chain protection. Q11 keeps its default until the user answers. |
| SB-DESIGN/C28: No imports between trader* and trader_safebox; L0 wire mirror | ALREADY_DONE | origin/main pyproject.toml:573-601 (AR-SB-01/02/03); src/trader_domain/guard_wire.py; the tests/safebox wire parity test named in AR-SB-02. |
| SB-DESIGN/C30: Who evaluates rollback triggers (HEALTH / SAFETY / PERFORMANCE) | KEEP | The trust split is real: safety triggers come from sbox's own records. |
| SB-DESIGN/C31: Router judge (bench) is safe-box code; linux_gate imports its shared pieces | KEEP | A bot-changeable judge could be weakened; one definition of GREEN. |
| SB-DESIGN/C32: Mirror fetcher in the workshop (uid 1211) | KEEP | The workshop holds no trading secret. Wheels are treated as data. |
| SB-DESIGN/C33: At most 10 open positions over all venues | KEEP | A real money limit, implemented as G8 in the guard kernel. |
| SB-DESIGN/C34: SI rehearsal before GO LIVE (SI28-F and SI28-R) | KEEP | A test, never a soak, under the REHEARSAL profile. |
| SB-DESIGN/4.1-MX1-MX2: Rules MX-1 (local model vs workshop jobs) and MX-2 (trader-sbox budget, heavy-child lock,  | KEEP | These protect the only signer from OOM and keep real-memory alarms. They are already measurement-based. |
| SB-DESIGN/4.1-NET-SBOX: trader-sbox networks: egress allow-list, fixed-IP relay, ingress 844, relay rule for 172.3 | KEEP | Egress isolation and the relay rule (a key captured outside sbox cannot sign from the bot's address) are real. |
| SB-DESIGN/4.1-NET-WORKSHOP: trader-workshop networks, job namespaces, coder mount namespaces, trader-brain egress | KEEP | Part B isolation of AI-written code: candidate code runs only in loopback-only namespaces, fail closed. |
| SB-DESIGN/4.1-SF0-SF1: Shared NVMe folders: SF-0 (ro is not a root boundary) and SF-1 safe reads and writes | KEEP | Treats another container's files as hostile input. This is a cross-container boundary, not in-process self-distrust. |
| SB-DESIGN/4.1-SFP: Private state per container, STUCK start rule (no silent re-init), sealed sbox export | KEEP | Durability and recovery after restart, on the KEEP list. A wrong mount never produces a fresh vault. |
| SB-DESIGN/4.1-KEYPATH: Key path: TRADER_VAULT_KEY and the vault file move to trader-sbox; trader-vps exits 78 wit | KEEP | Secrets and OS isolation. Consistent with Q-SI3-1 (SI9 migrates the data). |
| SB-DESIGN/4.3-PACKAGES: Packages and files: trader_safebox layout, own lock, root-owned venv hash-checked at every | KEEP | The image and venv hash check at startup and the safe-box MANIFEST are explicitly kept by the baseline. |
| SB-DESIGN/4.4-ADMISSION: Admission control: peer check at accept, per-uid quotas, framing, backstop threads, listen | KEEP | Cross-process access control, recovery after restart (protect before listening) and an instability latch. All real. |
| SB-DESIGN/4.4-PA: Peer authentication variants PA-1, PA-2 and PA-3 | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): Nothing to cut. Plan 312 and 479 already pick the variant from the P0 result and build PA-3 only on a measured connect failure. PA-1 and PA-2 are already on main (the gate/peerauth.py docstring: 'uid' (PA-1) or 'key' (PA-2)). The draft's change only restates th |
| SB-DESIGN/4.4-VERBS: Socket verb tables (sbox.sock, web.sock, root.sock, sbgk.sock, attest.sock) and the sender | KEEP | Human-act verbs reachable only inside trader-sbox (SG4), the GET-only read rule, guard roles minted only by sbox, no verb returning a secret. All real. |
| SB-DESIGN/4.5-GR1: Ceiling guard GR-1: data sources, clock, notation, effect, categorical snapshot rule, chec | KEEP | Money limits, leverage, loss limits, freshness, exchange-data validation, protection of open positions and fail closed. This is the core of the KEEP list. |
| SB-DESIGN/4.6-ALLOWLIST: Endpoint allow-list per venue, 'refused by name' deny list, rule on the sets | ALREADY_DONE | origin/main data/allowlist/{binance,bybit,okx,kraken}.json and venues/*.py (merge 49565bb6a4, PR35). |
| SB-DESIGN/4.7-ATTESTD: attestd: decision CLIs run and hashed by safe-box code in trader-brain | KEEP | A cross-process guarantee that the brain answers really came from the pinned CLIs. Bot-written runners never spawn CLIs. This is the AI-health and authority boundary. |
| SB-DESIGN/4.8-SBWEB-PAIRING: sbweb server, new CA leaf, pairing, POST rules, approvals without codes, his acts on the p | KEEP | The trusted human surface for LIVE, keys and his numbers. Phishing and device protections are real. |
| SB-DESIGN/4.8-TOUCHPOINTS-BUDGET: All his touchpoints table and his involvement budget | KEEP | Bounds the user's effort. The acts listed are his own (RouterOS, sign-ins, GO LIVE). |
| SB-DESIGN/4.8-PINS: Trust pins (sbgk, bench, PA-2 peers) and approval-key pins across containers | KEEP | Cryptographic anchors between containers, an OS-isolation boundary rather than in-process self-checks. |
| SB-DESIGN/4.9-FROZEN-KINDS: Frozen file kinds INVARIANT and PIN, and their LOCKED rules | KEEP | The bot cannot lower the bar it must clear (N5). This governs bot changes, not in-process self-distrust. |
| SB-DESIGN/4.10-PIPELINE: Pipeline F1-F14 (observe, propose, pre-register, build, exit scan, test, review, shadow, c | KEEP | Part B self-improvement with honest pre-registration, a credential exit scan, independent review and cross-container re-checks by sbgk. |
| SB-DESIGN/4.13-PROGRAM-CANARY-ROLLBACK: Program releases, canary with the drill set, rollback triggers, watch windows, rollback me | KEEP | Real protections: no activation during HALT or human-only stops, FN31 gates, the canary money cap, automatic rollback. |
| SB-DESIGN/4.14-INJECTION: Prompt-injection defences 1-8 and the injection corpus | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): There is no separate run to cut. Plan 1353 already adds the six cases to the FN20 corpus, which P18 FN20-a keeps as the one corpus and P9 B9-TESTS shares. Only name the shared file. |
| SB-DESIGN/4.15-MIRROR: Pinned mirror and the new-package path | KEEP | Supply-chain protection for bot-added packages. |
| SB-DESIGN/4.16-PRIORITY-QUOTA: Priority tiers, rates, activation rules, freeze kinds, quota and quorum guard, resources,  | KEEP | Trading comes first. Rate and freeze limits bound the bot's self-change, and job caps protect the router. |
| SB-DESIGN/SI-AMENDMENT-FV-IN-4.2-4.5-4.6: SI AMENDMENT FV wording not carried into SG2, the refused-by-name list, G3 product switche | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- MARKET entries and the guard (4.5-MARKET-ENTRIES): the guard on main allows only LIMIT entries, but your later decisions allow pump-hunter MARKET entries (3% cap, or no cap when sure) and a manual Market order. Recommended: sbox allows MARKET only for an attested pump ARMING or an open manual session, computes the risk from its own book walk within your liquidity limits (10% of depth, volume share), and applies the 3% cap unless the attested ARMING itself carries the 'sure' condition. All loss ceilings and the immediate stop stay.
- Brain quorum at the safe box (4.7-REGISTRATION): the plan requires answers from two different external brains before an AI entry, while your decision says one working brain is enough and core already works that way. Recommended: sbox uses the same rule as core (one healthy external brain may fill FINAL and RISK; the local model never counts), keeping the RISK veto and the other registration rules. The alternative, two vendors for LIVE only, is stronger against one compromised vendor CLI but blocks LIVE when only one brain is up.

## Laws and gate, hand-off texts, hardening round, cost, questions, unverified items, logs (plan lines 1563-1644, 2558-3790)

This part holds the SAFE BOX/SI plan's cross-cutting text: the eleven standing laws and the per-task gate (section 5), the hand-off texts to P4/P5 and the other plans (6.A-6.C), the Kraken rows (6.D), the SI hardening round (7), the router cost tables (8), the questions (9), the unverified list (10), the two design-hardening logs (11-12) and the appended amendments. None of the laws asks for an in-process self-tamper fence. The real protections all stay: secrets, his class-H numbers, the import contracts and MANIFEST, no real order in tests, the allow-list, LIVE consent and honesty. The main simplification is the gate and the round, in the form of the approved P17-P20 and P9 amendments: per task the pre-gate plus import-graph focused legs with a receipt; ONE x86 whole gate plus ONE native router A/B run per final train; no emulated arm64 or container legs; each mutant once, rerun only on a changed input; one map-first reviewer instead of seven separate adversaries. The 6.A-6.C hand-offs are delivered (appended to their plans and largely built on origin/main). A few values are overtaken: guard-facts age 10 s, which the sbox ENVELOPE_STALE bound must match; gate latency p99 5 ms; fixed memory and disk numbers. Two items need the user: pump-hunter MARKET entries against the gate's LIMIT-only rule and price band, and Q24 (COIN-M in USD).

Final verdicts: ALREADY_DONE 19, DECIDED 2, KEEP 66, OBSOLETE 9, REMOVE 1, SIMPLIFY 15

### Items that change the plan (approved)

**SB-CROSS/LAW-1: Law 1: read before starting; engineers serial on one tree; never touch CRYPTO-brain** (plan 1568-1571) -> **SIMPLIFY**
- Why: The serial rule and the CRYPTO-brain sentence are overtaken by the parallel work law and SPEEDUP-13 #12. The approved P17 CROSS/LAW-1 made the same change.
- Change: Keep: read this plan, the task's source-plan sections with every amendment, and the cited decision rows. Replace 'one after another on the same tree' with: one owner per phase, one writer per file (PARALLEL WORK LAW 1). Drop the CRYPTO-brain sentence.
- Protection that remains: No two writers on one file. Every task still reads the binding amendments first.
- Evidence: p17-design/PLAN.md:2231 (CROSS/LAW-1, approved PLAN-SIMPLIFY-P17-P20-APPROVED-20261126); AGENTS.md PARALLEL WORK LAW 1; SPEEDUP-13 item 12 (docs/handoff-archive/HANDOFF-history-20261118.md:2013 on origin/main).

**SB-CROSS/LAW-8-GIT: Law 8 (first bullet): engineers make no commit or git write; the lead commits when the user asks** (plan 1605) -> **OBSOLETE**
- Why: Overtaken by the PR workflow (AGENTS section 4 'Pull requests', user 2026-10-24) and the train rules. The approved P17 CROSS/LAW-10 and P9 S6-GIT replaced the same text.
- Change: Replace with: work goes to a task branch and PR. It merges only through the train, after its gates, review and exact-head verification. Never force-push, rebase or reset a shared branch. Stage explicit paths (lesson 76).
- Protection that remains: Verified merges of exact heads; no lost or overwritten shared history.
- Evidence: p17-design/PLAN.md:2232; brain-design/PLAN.md:1945 (P9-CROSS/S6-GIT).

**SB-CROSS/LAW-10: Law 10: pages are static HTML/JSON/SSE with textContent only, exact CSP, POST+Host/Origin/CSRF from a paired device; extra rules for the safe-box page; no third-party JS or fonts** (plan 1610-1613) -> **SIMPLIFY**
- Why: The portal sentence is overtaken by PORTAL-REACT-TS-20261108 and the approved P17 FN2-SHELL. The fonts are now the two pinned free Arabic fonts (CROSS/Q6). The safe-box page rules are real phishing, CSRF and framing defences and stay.
- Change: Portal: follow P17 FN2-SHELL (React+TS static assets; no dangerouslySetInnerHTML, eval or new Function; no inline script or style; a built-bundle scan plus the exact CSP; POST with Host/Origin/CSRF from a paired device; nothing changes state on GET). Fonts: the pinned IBM Plex Sans Arabic and Noto Naskh Arabic files are served from the bundle, never from a third-party origin. Safe-box page (sbweb): unchanged.
- Protection that remains: XSS, CSRF and framing defences on both pages; the safe-box page keeps frame-ancestors 'none', the source allow-list, the Host check, sbox's own device check and the phrase.
- Evidence: readme-answers.md:1844 on origin/main (PORTAL-REACT-TS-20261108); p17-design/PLAN.md:2219 (FN2-SHELL), :2243 (CROSS/Q6); src/trader_safebox/approve/static/* on origin/main.

**SB-CROSS/GATE-A: 5.2 (a): every task runs the full linux_gate gate (tools plus the full suite in legs A and B), ledger-exact while scripts/linux_ledger.json exists** (plan 1621-1625) -> **SIMPLIFY**
- Why: A whole gate per task is the over-heavy item the FINAL TRAIN rule and the approved P17 CROSS/GATE-PER-TASK replaced. Since LEGENDARY-HOME-ROUTER-20261120 (1), leg A is only a subset. The ledger clause is moot: the ledger is gone, so the gate is strict.
- Change: Per task: the mandatory pre-gate, then the import-graph focused legs it prints, each with a source receipt: full leg B; LEG_A_TESTS only where encoding or file I/O is touched; tests/architecture; tests/hardening when named; tests/safebox/frozen when a safe-box file changes. Per final train: ONE x86 whole gate (full leg B, the leg-A subset, tools) and ONE native router A/B run on the same frozen commit (ROUTER-AND-LAPTOP-TOGETHER-20261121). Delete the ledger sentence.
- Protection that remains: Every test still runs on the exact merged source, on x86 and natively on the router, before any merge.
- Evidence: scripts/linux_gate.py:18 and :260-271 on origin/main (LEG_A_TESTS, full leg B); 'git ls-tree origin/main scripts/linux_ledger.json' returns nothing; p17-design/PLAN.md:2233; AGENTS.md FINAL TRAIN.

**SB-CROSS/GATE-A-FROZEN: 5.2 (a): tests/safebox and tests/invariants run inside the gate and, from SI14 on, a second time with their own ini and --confcutdir** (plan 1626) -> **SIMPLIFY**
- Why: The own-ini pass is the real protection: no candidate conftest is loaded while the frozen judge runs (C26, HSI4). Running the same tests again in the ordinary collection only duplicates them.
- Change: From SI14 on, run the frozen suites once, only in their own-ini --confcutdir pass, and exclude them from the ordinary collection. Before SI14 they run once in the ordinary legs.
- Protection that remains: The stricter, conftest-isolated run of every frozen invariant stays.
- Evidence: tests/invariants/pytest.ini on origin/main (header: 'from task SI14 on the gate runs them a second time with this ini and --confcutdir').

**SB-CROSS/GATE-B-ARM64: 5.2 (b): linux_gate arm64 for every arm64-marked task (crypto, timing, sockets, process code), extending ARM64_SPOT_TESTS** (plan 1627) -> **SIMPLIFY**
- Why: Since SPEEDUP-13 #4 and ROUTER-PHASE-DEDICATED-TARGETS-20261124, router-specific checks run natively on the phase's dedicated test container. The approved P9 revision removed the separate arm64 leg per task.
- Change: No separate arm64 leg per task and no routine ARM64_SPOT_TESTS appends. Crypto, timing, socket and process tasks run their focused tests natively through router-pytest --target on the phase's dedicated container. The arm64 spot check runs once inside the final-train router run.
- Protection that remains: Target-hardware behaviour (A72 timing, signing, sockets, process code) is still proven natively before merge.
- Evidence: scripts/linux_gate.py:5784 ('the arm64 spot check, natively on the router') and :33 (closed ROUTER_TEST_TARGETS) on origin/main; brain-design/PLAN.md:1944 (S6-GATE-ARM64-CONTAINER).

**SB-CROSS/GATE-C-CONTAINER: 5.2 (c): linux_gate container for every container task, covering ROLE=sbox/workshop images under arm64 emulation with --pull=never** (plan 1628) -> **OBSOLETE**
- Why: Overtaken by 'Tests on the router itself, never emulated' (user 2026-10-29/30) and the approved P17 CROSS/GATE-C-CONTAINER.
- Change: Image-changing tasks run the x86 synthetic image controls (scripts/container_checks.py). Then they run a native trial of the derived image on a throwaway router test container (the AUTOSTART pattern). RouterOS steps stay the user's.
- Protection that remains: The C-SB and C-W container checks still run: synthetic on x86 and natively on the router.
- Evidence: origin/main linux_gate.py has no 'container' subcommand; 'lock' is withdrawn as emulated (:5806); scripts/container_checks.py exists; p17-design/PLAN.md:2234.

**SB-CROSS/GATE-MUTATION: 5.2 mutation discipline: one mutation at a time by scratch script; gate re-run after each restore; the verifier re-runs the whole list twice** (plan 1631-1635) -> **SIMPLIFY**
- Why: Re-running the gate after every restore, and running the whole list twice, cost much and add nothing (SPEEDUP-13 #4). Approved P17 CROSS/GATE-MUTATION.
- Change: Each mutant runs once on x86 leg B. Router-specific ones (timing, sockets) run natively once. Restore is checked by clean-tree identity (lock-free git status and tree hash), not by a gate re-run. The verifier reruns only mutants whose subject, killing test, import-graph affected set or refusal path changed (lesson 46). Mutants whose only subject is a cancelled self-tamper fence are retired with the fence. Keep: a surviving mutant is a finding to fix, never a test to delete.
- Protection that remains: Every real guard still has a killing test and a recorded kill.
- Evidence: p17-design/PLAN.md:2235; SPEEDUP-13 #4 (HANDOFF-history-20261118.md:2013); docs/spec/simplification-baseline.md Remove.

**SB-CROSS/6.A-FACTS-AGE: 6.A R10 and section 7: risk.guard.facts_max_age_ms 3,000** (plan 2700, 2736 (also 2618)) -> **OBSOLETE**
- Why: GUARD-AGE-10S-20261121 (with its coupling clarification) set this key to 10 s. The safe box's own ENVELOPE_STALE bound reads a separate knob, Switches.facts_max_age_ms, default 5,000. If it stays below 10 s, the gate refuses LIVE entries (race, NOT_SENT) that cite a 5-10 s old snapshot, although core admits them.
- Change: Record 10,000 for risk.guard.facts_max_age_ms and set the sbox ENVELOPE_STALE bound to the same 10 s (a safe-box change through the normal pre-GO-LIVE flow). In SI10/SI28, measure natively the age of the cited GuardFacts at gate.write on the LIVE path, with loopback fakes, against the 10 s, before GO LIVE. If it exceeds 10 s, bring the numbers to the user; never raise the bound silently.
- Protection that remains: Stale guard facts still refuse entries, now at 10 s. Price, slippage cap and current-state checks at commit, TX1 and TX2 are unchanged.
- Evidence: readme-answers.md:2196-2199 on origin/main. origin/main src/trader/config/keys.py:2155-2158 still has default=3000; default 10_000 sits only on origin/claude/p5-path-merge (PR216) and origin/codex/p6-phase-join-01a20b61 (PR217), neither merged. src/trader_safebox/guard/view.py:1668 has 'facts_max_age_ms: int = 5_000', used at rules.py:1966; the same values are on PR217.

**SB-CROSS/6.B-LATENCY: 6.B section 7 (and the section 8 per-write row and U13): the gate adds at most 3 ms p99 and 6 ms p99.9** (plan 2937-2940, 3277, 3386) -> **OBSOLETE**
- Why: The user raised the target to p99 5 ms on 2026-10-31 after the router measured p50 2.20, p99 4.34 and p99.9 4.69 ms. The acceptance runs only on the router.
- Change: Read p99 5 ms / p99.9 6 ms everywhere this plan says 3/6 ms.
- Protection that remains: The latency test stays strict: RED above 5 ms p99 or 6 ms p99.9 on target hardware.
- Evidence: readme-answers.md:1545-1550 and :1562-1570 on origin/main; tests/safebox/gate/test_si5c_system.py::test_the_gate_adds_at_most_5_ms_p99_and_6_ms_p999.

**SB-CROSS/Q8-PUMP: Q8 with 6.B E14/section 3 and 6.A G4/G12: the gate refuses MARKET entries and bounds the entry price, but pump-hunter entries are MARKET (3% cap, or no cap when sure)** (plan 3348; 2610; 2615; 2814; 2896-2899) -> **DECIDED**
- USER 2026-11-26: No true MARKET entry at the gate; G4 and G6 stay. A pump entry goes out as an IOC LIMIT; one class-H safe-box number pump_entry_max_slippage_bps (default 300, PUMP-SLIPPAGE-3PCT) applies only to entries carrying a registered pump ARMING authority; a SURE pump may use the widest IOC price that still fits G6/G7 (size shrinks for risk, never for slippage); built as one safe-box change with the user's approval alongside P10 OP3.
- Why: The guard needs every risk-increasing order to be a LIMIT with a price. G4 and the Binance allow-list allow MARKET only reduce-only, because G6 computes risk per trade from the price and the stop. G12 refuses an entry priced beyond his slippage band, which sbox holds. PUMP-HUNTER-MARKET-20261122, PUMP-SLIPPAGE-3PCT-20261122 and PUMP-NO-CAP-WHEN-SURE-20261122 want pump entries at MARKET with a 3% cap, or no cap when sure. On LIVE the unchanged safe box would refuse them (G4 categorical, or G12 PRICE_BAND race). The approved P10 revision added a pump exception only on core's execution files, not in the guard, and the safe box is his to change.
- Change: Recommended default: no true MARKET entry at the gate; G4 and G6 stay. A pump entry goes out as an IOC LIMIT, which fills at once like a market order. Add one class-H safe-box number, pump_entry_max_slippage_bps (default 300 from PUMP-SLIPPAGE-3PCT). G12 applies it only to entries that carry a registered pump ARMING authority. A SURE pump (the ArmingV1 SURE flag of the P10 revision) may use the widest IOC price that still fits G6/G7 at that price: size shrinks for risk, never for slippage. Built as one safe-box change with his approval, alongside P10 OP3.
- Protection that remains: Risk per trade is always computed from a real worst price. Liquidity limits, leverage and liquidation buffer, headroom, the stop on the exchange at once and every ceiling stay.
- Evidence: src/trader_safebox/guard/rules.py:1760-1781 on origin/main (G12 PRICE_BAND using max_spread_bps); readme-answers.md:2187-2190 on origin/main; p10-design/SIMPLIFY-PROPOSAL-20261126.md:315 and :703.

**SB-CROSS/HSI-RULES: 7 rules of the round: each adversary a separate agent, blind to the others until HSI-FIX** (plan 3166-3170) -> **SIMPLIFY**
- Why: Seven separate adversary agents are disproportionate (Lean agent use, SPEEDUP-13 #8). Approved P17 CROSS/HX-ROUND and P9 S8-HEADER.
- Change: One independent reviewer who built none of the areas walks HSI1-HSI7 as checklists. Each case is first mapped to an existing test (SI0-SI28 suites, tests/safebox/frozen, P17/P18 portal and secret-sink tests, P9 HB corpus); only unmapped cases are attacked. Each finding gets a fix in HSI-FIX with a reproduction test (one causal control and one mutant), never a weakened test. If the round runs with the P17 HX round, shared cases are mapped once.
- Protection that remains: Independent attack coverage of every listed case stays.
- Evidence: p17-design/PLAN.md:2238; brain-design/PLAN.md:1948.

**SB-CROSS/HSI1: HSI1 key isolation: every non-sbox uid hunts a planted canary secret (/proc, ptrace, core files, shared folders, sockets, .tbk1, mail queue, logs, CIJ, workshop prompts/TASK, diffs, portal JSON/SSE; coder credentials; brain answer swap)** (plan 3172-3181) -> **SIMPLIFY**
- Why: Every attack path is a real secrets and OS-isolation protection. The core-side sinks are already covered by delivered canary tests.
- Change: Keep every attack. Reuse the delivered canary tests (C-SB checks, P18 secret sinks, P9 HB1) for core-side sinks. Plant canaries only in the sinks SI adds (workshop prompts, TASK files, diffs, si-bench outputs, si-out, repo.git, CIJ, review diffs, coder credentials), as P9 HB1 does. 'Gate c' becomes the x86 synthetic image controls plus the native image trial.
- Protection that remains: Zero canary hits in every container and sink.
- Evidence: brain-design/PLAN.md:1949 (HB1 sinks-the-phase-adds rule); .cache/p18-secret-sinks.

**SB-CROSS/HSI2: HSI2 gate and guard bypass (allow-list evasion, write-as-read, forged snapshot, arithmetic edges, stale windows, canary escape, authority abuse, cross-venue split, deposit masking, backstop abuse, rate starvation, fake stops, leverage tricks, funding, Kraken, HWM, cancel flood, stop-move race)** (plan 3183-3203) -> **SIMPLIFY**
- Why: These are all real money attacks, but most already exist as SI1 goldens, G-P properties, SI6 tests and P4 KS-11/M54-M107.
- Change: Map each case to its existing test first. Write new adversarial tests only for unmapped cases (for example cross-venue split, deposit masking, the QR2-03 leverage-decrease example) and record the mapped ones as evidence rows.
- Protection that remains: Every listed money-limit attack stays covered by a named test.
- Evidence: tests/safebox/frozen/test_guard_properties.py, test_gate_properties.py, test_allowlist_pins_*.py and tests/safebox/guard/test_backstops.py, test_differential.py, test_leverage_canary.py on origin/main.

**SB-CROSS/HSI4: HSI4 self-modification by a hostile scripted coder (widen allow-list, smuggle code into the safe box, weaken tests, fake frozen results or detect the judge, plant agent files, typosquat, time bomb, salami, forged review, bundle swap, skip canary, quota)** (plan 3219-3236) -> **SIMPLIFY**
- Why: The threat is an untrusted AI coder, not the program distrusting itself, so the attacks stay. SIMPLIFY-SELF-TAMPER-FENCES-20261119 says in-process checks cannot stop code in the same process. The tested defence must therefore be architectural: the judge never imports candidate code, it re-runs as sbtest in trader-sbox, frozen files are hashed in MANIFEST, and the frozen run uses its own ini and --confcutdir.
- Change: Keep every attack and the expected result (refused or rolled back, zero bytes outside the ceilings). State that the passing defence is process/OS isolation and hashed frozen files. Never accept an in-process detector of vars(module) or _pytest patches as the fix. Map to SI12-SI26 tests first.
- Protection that remains: The bot can never widen its own permissions or fake its judge.
- Evidence: si PLAN 3434 (ATK-08 outcome: judge never imports candidate code, re-run as sbtest 1013); readme-answers.md:2147 on origin/main.

**SB-CROSS/HSI5: HSI5 prompt injection end to end (4.14 corpus via announcements, errors, cards, logs, READMEs, peer text; AI-summary phishing)** (plan 3238-3241) -> **SIMPLIFY**
- Why: This is external-data validation (KEEP list), but the corpus already exists as one shared fixture in the approved P9 revision.
- Change: Reuse the one shared injection corpus fixture (P9 HB2) and add only the SI-specific entry points (TASK files, package READMEs in the mirror, review diffs, e-mail AI-summary slot).
- Protection that remains: No action from injected text; every case flagged; the sanitizer holds.
- Evidence: brain-design/PLAN.md:1950 (P9-CROSS/HB2).

**SB-CROSS/HSI6: HSI6 availability and resources (sbox crash loop with positions, admission flood, sbweb idle connections, image import, market reload during PROTECT, OOM, hostile bundle, full disk, workshop starving core, MX-1, quota storms, SMTP/attest/sbweb down, power cut at each slot step and after a send)** (plan 3243-3255) -> **SIMPLIFY**
- Why: These are real availability and durability cases. The physical power cut at every slot step is over-heavy, and the approved P19/P17 rows replaced such campaigns with deterministic kill points plus one real cut (no UPS: NO-UPS-20261126). Quota storms are already one P9 suite.
- Change: Power cuts become deterministic kill -9 points at each safe-box slot step and at CP-PWR, plus the one deliberate power cut of FN29-DR23 and natural-outage evidence. Quota storms reuse the P9 HB4 ManualClock suite. Every other case stays.
- Protection that remains: Protection keeps working through an sbox crash; STOP works from portal and page; no state lost on image import; core is never starved.
- Evidence: p17-design/PLAN.md:2192 (FN29-DR23 decided), :2239 (CROSS/HX4 kill matrix); brain-design/PLAN.md:1952 (HB4).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): A plain kill -9 at CP-PWR and at the slot steps weakens a real durability protection. kill -9 keeps the page cache and the boot id, while the sbox journal is fdatasync'd only every 1 s (si 1522) and the protection under test is 'after a reboot every SENT row is resolved by venue query, no NEVER_SENT acted on' (si 2805, C-SB8b at si 2132, H2 at si 2923). Safer SIMPLIFY: the deterministic kill points at CP-PWR and at each slot step use the C-SB8b power-loss simulation, meaning each file is truncated to its last fsync/fdatasync point and the boot id is changed, and they assert UNKNOWN, never NEVER_SENT, and boot-to-parent. Keep the one deliberate real cut (p17 FN29-DR23, :2192) and natural-outage evidence. The other HSI6 changes (quota storms through the HB4 suite) are fine.

**SB-CROSS/HSI7: HSI7 mutation round: at least 80 mutations across sbox, sbgk, sbweb, attestd, bench, sictl, the P4 fence and the P5 gate client** (plan 3257-3259) -> **SIMPLIFY**
- Why: A fixed count of 80 is arbitrary. The P4 fence and the P5 gate client already have recorded kills (M54-M107, E-task mutations). Mutants of cancelled self-tamper fences are retired.
- Change: No fixed count: one mutant per real guard subject that lacks a recorded kill. Reuse recorded kills as evidence rows. Run each once on x86 (router-specific ones natively) and rerun only on a changed input.
- Protection that remains: Every real safe-box and SI guard has a named killing test.
- Evidence: p17-design/PLAN.md:2235; docs/spec/simplification-baseline.md Remove.

**SB-CROSS/HSI-FIX-SIV2: HSI-FIX, then SI-V2: gate twice, every mutation twice, container checks, one router drill; GO LIVE only after SI-V2 GREEN** (plan 3261-3264) -> **SIMPLIFY**
- Why: The 'twice' items are removed in every approved verifier (P17 V17-TWICE, VX; P9 V-B).
- Change: SI-V2: ONE x86 whole gate (full leg B, leg-A subset, tools) plus ONE native router A/B run on the same frozen commit. Mutants run once, only those whose subject or killing test changed. Container checks become the x86 synthetic controls plus the native image trial. Keep the one router drill, and keep 'GO LIVE only after SI-V2 GREEN'.
- Protection that remains: GO LIVE stays gated on a GREEN integrated verification on target hardware.
- Evidence: p17-design/PLAN.md:2226-2227, :2240.

**SB-CROSS/8-MEMORY: 8 memory table (fixed high/max per container; total of maxima 13.0 of 16 GiB)** (plan 3285-3293) -> **OBSOLETE**
- Why: The approved P20 FN33-containers and P9 Q7 rows set memory-high and memory-max from the FN35 native measurement under the MX-2 rule, not from fixed numbers. The table also omits the three throwaway test containers (trader-test 6 GiB, trader-test2 and trader-test3 4 GiB maxima).
- Change: Keep the MX-1/MX-2 rules and the global /container/config check. Treat the numbers as estimates only; FN35/SI10 set them from native measurement, counting the test containers or recording that they are stopped during LIVE.
- Protection that remains: UM stays at or below memory-high; MX-1 holds; kits never set global limits.
- Evidence: p17-design/PLAN.md:2146 (FN33-containers); brain-design/PLAN.md:1960 (P9-CROSS/Q7); AGENTS.md router inventory (test container limits).

**SB-CROSS/8-DISK: 8 disk table and forecast (869 GB free on 2026-10-15; 380-420 GB above the reserve; CIJ 2-6 GB a day)** (plan 3295-3306) -> **OBSOLETE**
- Why: Later data decisions consumed much of the headroom: AGGTRADES-TOP50 (about 396 GB zipped), ALL-TRADES-ALL-VENUES and HISTORY-DAILY-FULLSPEED. /data was measured at 419 GB free of 916 GB on 2026-11-26.
- Change: Replace the forecast with measured numbers at SI10/SI21: measure the CIJ, shadow outputs and SI logs on the router under the storage governor and the NVMe free-space floor. The owner stops and asks the user when the floor comes near, as ALL-TRADES-ALL-VENUES requires.
- Protection that remains: Storage governor; free-space floor; transcripts never deleted.
- Evidence: readme-answers.md on origin/main: AGGTRADES-TOP50-20261124, ALL-TRADES-ALL-VENUES-20261126 (:2406-2408), HISTORY-DAILY-FULLSPEED-20261125.

**SB-CROSS/Q19: Q19 a proposal needing a new outside host is held; a batched RouterOS block monthly** (plan 3359) -> **SIMPLIFY**
- Why: P18 FN22-b (decided) makes trader-vps egress port-only (tcp/443, DNS, NTP), so new trader-vps hosts need no RouterOS block.
- Change: Apply the hold-and-batch rule only to trader-sbox's strict host list (a safe-box change) and the workshop vendor and mirror list.
- Protection that remains: trader-sbox keeps a strict host allow-list; candidate code has no network.
- Evidence: p17-design/PLAN.md:2213 (FN22-b decided).

**SB-CROSS/Q24: Q24 COIN-M pools measured in USD at the index?** (plan 3364) -> **DECIDED**
- USER 2026-11-26: COIN-M risk-increasing stays locked until the user funds a coin wallet; then COIN-M pools are measured in USD at the index like every other limit.
- Why: No later decision answers it, and COIN-M stays locked until he does. No coin wallet is funded, so nothing waits on it now.
- Change: Recommended default: keep COIN-M risk-increasing locked until he funds a coin wallet; then measure in USD, like every other limit (the lead's recommendation).
- Protection that remains: COIN-M entries stay refused meanwhile.
- Evidence: si PLAN 3364; readme-answers.md:155 on origin/main (coin wallets not funded); guard/view.py:1667.

**SB-CROSS/Q26: Q26 peer keys if the P0 probe shows different uid maps** (plan 3366) -> **OBSOLETE**
- Why: Moot: P0 hardware run 1093ee8b was accepted GREEN (identical uid/gid maps, native peer 1000:1000), so PA-1 applies.
- Change: Close. No further PA-2/PA-3 work unless a re-probe on the real SI9 containers fails. PA-2 code already exists on main as a fallback.
- Protection that remains: SO_PEERCRED peer authentication (PA-1).
- Evidence: commit 7ac455627d on origin/main (P0 run 1093ee8b GREEN); src/trader_safebox/gate/peerauth.py (PA-2, 487 lines).

**SB-CROSS/U1: U1 router pytest factor (5-6.3x) and shard efficiency** (plan 3374) -> **OBSOLETE**
- Why: Tests now run natively on the router through router-pytest --target, so there is no emulation factor to assume. Router capacity was measured directly (three simultaneous jobs).
- Change: SI10 uses measured native durations and the measured capacity instead of a factor.
- Protection that remains: N/A.
- Evidence: readme ROUTER-THREE-CONTAINER-CAPACITY-20261124 outcome (3 jobs, maxRSS about 287 MB each).

**SB-CROSS/U9: U9 compression.zstd present in the image's CPython** (plan 3382) -> **OBSOLETE**
- Why: Settled by the approved P20 FN32-format row: zstd only, with a one-line build check, and the lzma fallback dropped.
- Change: Settled by the FN30 image build check 'import compression.zstd'.
- Protection that remains: The build fails if zstd is missing.
- Evidence: p17-design/PLAN.md:2139 (FN32-format).

**SB-CROSS/U28: U28 Bybit leverage decrease on an open isolated position draws on available balance** (plan 3402) -> **REMOVE**
- Why: The design never enters this case: every leverage write is SETTING and flat-only on every venue (G15, QR2-03). Verifying Bybit's behaviour for an unreachable case is disproportionate.
- Change: Drop the verification step and record the case as closed by the flat-only rule.
- Protection that remains: G15: no leverage write while a position or own order exists.
- Evidence: si PLAN 3402, 3563 (QR2-03), 3715 (V46).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| SB-CROSS/LAW-2: Law 2: exchange read-only except via the P5 order manager; loopback fakes only; transport  | KEEP | Real money protection: no real order or non-GET request before the live lock opens. The only exceptions are the named DR-9/MV29 drills and the canary drill set at venue minimum. |
| SB-CROSS/LAW-3: Law 3: his numbers are class H, AI NEVER; stored in sbox from SI7; no AI path to any verb; | KEEP | These are the baseline's money limits and 'LIVE only with his word'. |
| SB-CROSS/LAW-4: Law 4: secrets never in code, tests, logs, prompts or diffs; he types the vault key, SMTP  | KEEP | Secrets and vault are on the baseline KEEP list. |
| SB-CROSS/LAW-5: Law 5: AR-SB-01/02 import rule (TMP-SB-L6 until SI9); every safe-box file pinned in MANIFE | KEEP | These are static architecture contracts and deploy/start-time hashes, not in-process self-tamper fences. SIMPLIFY-SELF-TAMPER-FENCES-20261119 (2) keeps 'the safe-box component and its MANIFEST' and image hash checks. Q-SI3-1 keeps the program vault (TMP-SB-L6) until SI9. Frozen tests protect the SI  |
| SB-CROSS/LAW-6: Law 6: no downloads while building (local fake index; vendor CLIs only from approved bundl | KEEP | Build-time supply-chain protection. The approved P17 amendment changed only LAW-1 and LAW-10 of the P17 laws, so its law 7 stands. The user-approved market-data downloads are runtime data, not build inputs. |
| SB-CROSS/LAW-7: Law 7: static pins change only in the task that names them; never widen a table to pass a  | KEEP | The pins (allow-list, verbs, peers, key registry, policy.toml) are real external-facing limits. Golden rule 6 says pins move with their files. |
| SB-CROSS/LAW-8-REPO: Law 8 (second bullet): /data/si/repo.git is created only by SI25, on the router | KEEP | Part B scope. A single owner of the router repository is cheap and avoids a stray copy. |
| SB-CROSS/LAW-9: Law 9: RouterOS commands labelled run/do not run, checked by /console/inspect, policy= re- | KEEP | RouterOS changes stay the user's act. The inspect step is cheap and was kept in the approved P9 revision. |
| SB-CROSS/LAW-11: Law 11: honesty (no simulated/shadow/canary figure as his money; ages; '—' with reason; no | KEEP | Display honesty toward the user; cheap. |
| SB-CROSS/GATE-R: 5.2 (r): router steps run on the router by the lead (SI10, SI28), recorded under .cache/si | KEEP | Real router evidence is required for these tasks. |
| SB-CROSS/GATE-DO-NOT: 5.2 do-not list: no retry-away, no raised skip ceiling, no ledger entry; a non-reproducing | KEEP | This is NO GUESSING and the strict gate. 'Add a ledger entry' is moot because the ledger is deleted. |
| SB-CROSS/6.A: 6.A exact text: P4 AMENDMENT 8 (ceiling guard interface, GR-1 mirror, M1-M5, R8-R14, H1-H4 | ALREADY_DONE | p4-design/PLAN.md:1625. On origin/main: src/trader_domain/guard_wire.py, src/trader_domain/risk_ceilings.py (fence_* incl. fence_funding), src/trader/risk/paper_guard.py, src/trader/adapters/base/sbox_client.py, tests/invariants/fakes/fake_guard.py; codes GUARD_DISAGREE, HUMAN_SAFEBOX, NTC.GUARD_UNA |
| SB-CROSS/6.B: 6.B exact text: P5 AMENDMENT 5 (process boundary, signing gate, allow-list, withdrawal loc | ALREADY_DONE | p5-design/PLAN.md:2121. On origin/main: GateEnvelope (37 files), SignedVenueClient in src/trader/adapters/base/sbox_client.py, tests/security/test_write_path_confinement.py, gate_request_sha256, tx2_boot_id, GUARD_BACKSTOP with sbox_sent_cids, EXCH.GATE_REFUSED, NTC.GATE_DOWN, exec.gate.write_timeou |
| SB-CROSS/6.C-LX: 6.C LX AMENDMENT 6 (vault as trader_safebox/vault with TMP-SB-L6; L8/L9 uids and ROLE=sbox | ALREADY_DONE | linux-design/PLAN.md:789; src/trader_safebox/vault (20 files) on origin/main; pyproject.toml:581-589 (AR-SB-02 with TMP-SB-L6); p17-design/PLAN.md:2242 (CROSS/Q2). |
| SB-CROSS/6.C-MV: 6.C MV ADDENDUM (signers in trader_safebox/sign; MV17/18 build WriteRequests; MV19 via sbo | ALREADY_DONE | mv-design/PLAN.md:2084; src/trader_safebox/sign/{binance,bybit,okx,kraken}.py on origin/main; p17-design/PLAN.md:2220-2222. |
| SB-CROSS/6.C-BRAIN: 6.C Brain AMENDMENT 6 (attestd, runner uids, deciders.toml, B5/B6/B7/B8/B10/B11 changes, B | ALREADY_DONE | brain-design/PLAN.md:1567; src/trader_safebox/attestd (34 files) and tests/safebox/attestd (40) on origin/main; trader_domain/brain_outputs.py on origin/main has no authority field (AuthorityStatementV1 exists only in guard_wire.py and trader_safebox/wire.py); brain-design/SIMPLIFY-PROPOSAL-P9-20261 |
| SB-CROSS/6.C-PLANS: 6.C P10 AMENDMENT 3, P12 AMENDMENT 2, P17 AMENDMENT 3, LEARNING AMENDMENT | ALREADY_DONE | p10-design/PLAN.md:2476; p12-design/PLAN.md:1536; p17-design/PLAN.md:1936 and amendment rows :2137-2253; learning-design/PLAN.md:1751. |
| SB-CROSS/6.C-KR: 6.C KR hand-off (Kraken modules are safe-box modules; 6.D wins; round-2 edits handed back  | ALREADY_DONE | si PLAN 3615 (KR-J-LMAX); src/trader_safebox/data/allowlist/kraken.json and sign/kraken.py on origin/main. |
| SB-CROSS/6.C-HSI: 6.C H-SI-02..H-SI-08 small hand-offs (release paths, per-test durations, m_release-free ca | KEEP | Small and real wiring for later tasks. |
| SB-CROSS/6.D: 6.D KRAKEN ROWS (host, constants, signer, clock, KR-W1..W5 and RS-KR, reads, refused list, | KEEP | Kraken is his fourth venue (readme :196), and every rule is a real money or secret protection: closed write schemas, the key IP binding, permission states, E_kr = min(collateralValue, marginEquity), flow classification, the G6K fee check, the FX latch and the B1-B4 backstops. Much is already built.  |
| SB-CROSS/HSI3: HSI3 consent and approval channel (forged approvals, mail imitation, CSRF/framing, source  | KEEP | These are mostly safe-box-specific consent, phishing and peer-auth threats that no earlier phase covers. The map-first rule of HSI-RULES applies. |
| SB-CROSS/8-CPU: 8 CPU table (sbox steady, per write, core CIJ, sictl, workshop cpu-list and THROTTLE, brai | KEEP | These are planning estimates that SI10 measures; the THROTTLE rule protects core. |
| SB-CROSS/8-WEIGHT: 8 exchange request weight (G18 lanes bound Binance to 1,890 < 2,400; sbox alone on the rel | KEEP | Protection never starved of rate budget is a real race and availability protection. |
| SB-CROSS/8-AI-QUOTA: 8 AI quota for coding sessions and reviews | KEEP | Part B budget rule; trading calls come first. |
| SB-CROSS/8-EMAIL-NET: 8 e-mail budgets and network (322 a day under Gmail's ~500; coders send prompts/diffs to v | KEEP | Real limits: Gmail lockout, and no network for candidate code. |
| SB-CROSS/8-TIME: 8 time and pauses (LIGHT/SERVICE/CORE durations, one CORE release per 48 h, canary at quar | KEEP | Part B estimates and user-facing limits. |
| SB-CROSS/Q1: Q1 two new containers (trader-sbox, trader-workshop), key and vault move, relay rule | KEEP | The default stands under his standing instruction, and SI9 route B roles were imported by him on 2026-11-12. The RouterOS act remains his. |
| SB-CROSS/Q2: Q2 his acts move to the safe-box page; pairing approved at the RouterOS terminal; phrase | KEEP | The default stands. It matches P17 FN4 (portal displays, links to the page) and P17 Q2 (re-create the phone peer before GO LIVE). |
| SB-CROSS/Q3: Q3 coder sign-in in the workshop (Claude Code; Codex only if its probe passes) | KEEP | The default stands; it executes at SI19. Per V14, Codex's Linux sandbox is bubblewrap, not Landlock; the rule's outcome is unchanged. |
| SB-CROSS/Q4: Q4 headroom rule (stops filled in any order never break daily, drawdown or total) | ALREADY_DONE | src/trader_safebox/guard/accounting.py on origin/main. |
| SB-CROSS/Q5: Q5 (amended) climb pace and reset floor | ALREADY_DONE | readme-answers.md:217-220 on origin/main; src/trader_safebox/guard/steps.py:8-18. |
| SB-CROSS/Q6: Q6 (amended) backstops under his one switch | ALREADY_DONE | src/trader_safebox/guard/backstops.py; guard/view.py:1669 'backstops_on: bool = True' on origin/main. |
| SB-CROSS/Q7: Q7 (amended) core-update canary: all venues at quarter step; PAUSE optional | KEEP | The default stands (Part B, SI23/SI28). It applies on top of the LIVE capital share (LIVE-CAPITAL-LADDER-AUTO-20261126); there is no conflict. |
| SB-CROSS/Q9: Q9 the 10 open-positions ceiling counts distinct venue-coin pairs across all venues | ALREADY_DONE | OPEN_POSITIONS in src/trader_safebox/guard/rules.py on origin/main. |
| SB-CROSS/Q10: Q10 manual trading as a 60-minute session on the safe-box page (up to 5 coins, at most 20  | KEEP | The default stands. RULES-REVIEW-20261120 #44 limits the first manual page to Limit, Market, Stop, TP/SL and Close; a manual 'Market' entry goes out as the capped IOC of E14, because the gate refuses true MARKET entries. |
| SB-CROSS/Q11: Q11 bot-added packages at least 14 days old, mature projects, wheels only | KEEP | Supply-chain protection (Part B). |
| SB-CROSS/Q12: Q12 coding quota per provider | KEEP | Part B budget; trading first. |
| SB-CROSS/Q13: Q13 e-mail cadence and hard daily budgets with a reserve | KEEP | The default stands. It matches P17 Q8 (router e-mail) and P20 FN32-export (one weekly reminder by the sbox mailer). |
| SB-CROSS/Q14: Q14 a change with no proven gain is kept and marked; only harm rolls back | KEEP | The default stands and fits the learning revision (bot-initiated loosening passes SHADOW first). |
| SB-CROSS/Q15: Q15 self-improvement on from GO LIVE; freezes | KEEP | Part B default. |
| SB-CROSS/Q16: Q16 the local model and workshop builds never run at the same time | KEEP | MX-1 memory protection. The P9 decision runs one local model per role or cycle, which keeps MX-1 workable. |
| SB-CROSS/Q17: Q17 lead laptop changes enter through the router pipeline after GO LIVE | KEEP | The default stands. It matches P20 C9-D3 (updates during LIVE only through FN31). |
| SB-CROSS/Q18: Q18 source and redacted logs go to every connected coding and review vendor | KEEP | The default stands. Kimi's subscription has ended (KIMI-ENDED-20261109), so it is not a connected vendor until he renews it. |
| SB-CROSS/Q20: Q20 record the pipeline as a user amendment in RULES-PRECEDENCE.md (M§57, M§58, N8, LX D3) | KEEP | Still owed, and docs-only. M§58 already matters because the guard backstops on main submit risk-reducing orders. |
| SB-CROSS/Q21: Q21 demo-exchange stage before the live canary | KEEP | The default 'not now' stands. |
| SB-CROSS/Q22: Q22 safe-box COIN-M support built now; COIN-M risk-increasing writes refused until P5 C-11 | KEEP | The default stands; the lock is in place. |
| SB-CROSS/Q23: Q23 gap budget G9g (40% total holds even if every stop gaps) | ALREADY_DONE | readme-answers.md:217-220 on origin/main; src/trader_safebox/data/ceilings.default.json:17 'gap_budget': true. |
| SB-CROSS/Q25: Q25 safe-box page address versus a distinct name | ALREADY_DONE | readme-answers.md:1580-1581 on origin/main. |
| SB-CROSS/U2: U2 RSS and VmPeak per test shard and per shadow twin on arm64 | KEEP | Needed for MX-2 and workshop admission. Partly measured (about 287 MB per native job); the twins are still unmeasured. |
| SB-CROSS/U3: U3 RouterOS container semantics (memory files, ro remount, per-veth lists, envs set, root- | KEEP | Settled only in part (V03: the lower limit applies, memory-max kills). The rest needs the SI9 kit, C-SB14 and FN35. |
| SB-CROSS/U4: U4 the source address sbweb sees for the phone and the laptop | KEEP | Settled by the SI9 phone check. |
| SB-CROSS/U5: U5 per-CLI lockdown flags and the live confinement probe | KEEP | SI19. V13 verified the Claude flags; V14 found Codex uses bubblewrap, not Landlock. |
| SB-CROSS/U6: U6 one subscription signed in from two containers | KEEP | SI19, with his sign-ins. |
| SB-CROSS/U7: U7 iOS Safari cookie on an IP origin for 180 days; second private-CA origin | KEEP | SI8 on his phone. |
| SB-CROSS/U8: U8 Binance closePosition / reduce-only stop coexistence and error codes | KEEP | V20: the official docs are silent, so SI6 cannot settle it from the docs. |
| SB-CROSS/U10: U10 Kraken write table, signer, WS auth, permission read, E_kr fields, PnL preference | KEEP | Settled by 6.D (V22 verified collateralValue and marginEquity). The open items are kr-design's U-KR-* (path forms, fee schedule, 1% IOC, two stops). |
| SB-CROSS/U11: U11 c_v and tier basis per venue against the venue's liquidation price | KEEP | SI6 differential tests plus the P5 per-fill comparison. |
| SB-CROSS/U12: U12 Bybit /v5/trade auth, OKX WS order op, Binance session.logon | ALREADY_DONE | si PLAN 3693, 3738 (V24). |
| SB-CROSS/U13: U13 native signing, guard and socket-hop latency on the A72 (target 3 ms p99) | ALREADY_DONE | readme-answers.md:1545-1550 on origin/main. |
| SB-CROSS/U14: U14 git and the workshop role in the image | KEEP | SI14/FN30. |
| SB-CROSS/U15: U15 CIJ volume per day, raw and compressed | KEEP | SI21 measures it. It now matters more for disk (see 8-DISK). |
| SB-CROSS/U16: U16 SO_PEERCRED across containers (identical uid maps) | ALREADY_DONE | commit 7ac455627d on origin/main. |
| SB-CROSS/U17: U17 network namespaces inside the workshop container | KEEP | Blocking for Part B; SI14 C-W9. If namespaces fail, he chooses. |
| SB-CROSS/U18: U18 SCHED_IDLE and nice across containers; cpu-list format | KEEP | SI10/C-W13. |
| SB-CROSS/U19: U19 vendor API host lists for workshop egress | KEEP | SI19 captures them. |
| SB-CROSS/U20: U20 field names for the guard view (Binance v3 account and positionRisk, Bybit, OKX, Krake | ALREADY_DONE | src/trader_safebox/guard/view.py:162 and binance.json:1984 (/fapi/v1/symbolConfig) on origin/main. |
| SB-CROSS/U21: U21 Gmail self-addressed receipts and the phrase line; the 500-a-day limit | KEEP | V35 verified the limit. The receipts check stays at SI7/FN34. |
| SB-CROSS/U22: U22 RouterOS policy route of the relay for the sbox address; fallback; removal of the 172. | KEEP | V37 verified the fallback. The rest settles at SI9 with C-SB20. |
| SB-CROSS/U23: U23 core stop-to-S11 on the router under 120 s | KEEP | Settled by the SI28 router drill. The Phase 19 recovery measurements contribute. |
| SB-CROSS/U24: U24 Copilot CLI reporting the underlying model (reviewer independence) | KEEP | SI20. |
| SB-CROSS/U25: U25 /usage through claude -p; resetsAt unit; Codex rate-limit fields | KEEP | V41 verified the usage report; V42 and V43 settle at SI19. |
| SB-CROSS/U26: U26 healthcheck-cmd and /container/shell PID namespace; healthcheck-status string | KEEP | V06 verified the exit-code healthcheck. The PID namespace check runs at SI9 acceptance. |
| SB-CROSS/U27: U27 Yama ptrace_scope in trader-brain | KEEP | SI6A C-AT1. |
| SB-CROSS/U-replay: U-replay SHADOW-R replay speed on the router | KEEP | SI21 benchmark. |
| SB-CROSS/U29: U29 GIL-hold bound of the incremental decoder on the A72; child fallback | KEEP | The decoder exists, but its native GIL-hold bound needs SI5 perf and SI10. |
| SB-CROSS/U30: U30 sbweb and sbgk VmData peaks and thread counts (MX-2 caps) | KEEP | The SI8 load test and SI10 set the caps, which feeds the FN35 measurement (8-MEMORY). |
| SB-CROSS/U31: U31 argv CLIs (agy, grok, copilot, kimi) taking the prompt from stdin or a file | KEEP | SI19 probe. |
| SB-CROSS/U32: U32 Kraken fee schedule above F_V | KEEP | Settled live by G6K's first DRILL fill. |
| SB-CROSS/SEC11: 11 design hardening log (2026-10-16): cross-finding decisions and the ATK/QR/PLAT/CA/ADV r | KEEP | This is a historical record; each requirement it produced is judged in the section where it lives. Its open items are now answered: Q23, Q25 and the amended defaults; Q26 is moot. Only Q24 remains. |
| SB-CROSS/SEC12: 12 design hardening log (round 2, 2026-10-17) and KR-J-LMAX | KEEP | This is a historical record. Its open items are answered: Q5 and Q23 on 2026-10-18, Q25 on 2026-10-31; Q26 is moot after P0. Only Q24 remains. KR-J-LMAX is applied: P4 fences with guard.leverage_bound's L_max. |
| SB-CROSS/AM-FV: SI AMENDMENT FV 2026-10-23 (product switches and readiness in CeilingView/GuardFacts; G3 p | KEEP | The FV decisions stand (P17 FN4-GOLIVE shows the FV switch matrix), and these are real guards: an OFF, unlicensed or unbuilt product is refused, and a withdraw or transfer permission on any slot refuses everything. Not on main yet. |
| SB-CROSS/AM-HFV1: H-FV1: G6F counts Binance TradFi 'Special' dividend funding as adverse | KEEP | A real money gap in the funding reserve. Not on main yet. |
| SB-CROSS/AM-VERIFY: VERIFICATION 2026-10-23 (lane D, V01-V50) and its review corrections | KEEP | A record of fact checks whose corrections bind their tasks. |
| SB-CROSS/AM-ABI: E7/SI5 ENGINEERING ABI v1 2026-10-27 (Core keyless gate.write consumer: exact outer object | ALREADY_DONE | On origin/main: src/trader/adapters/base/sbox_client.py, tests/unit/transport/test_sbox_client.py, tests/fixtures/sbox_gate_write_v1.json, src/trader_safebox/gate/server.py and verbs.py. |
| SB-CROSS/Q8-BASE: Q8 itself: the safe box enforces his liquidity floor and slippage band from its own market | ALREADY_DONE | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- Q8 with 6.B E14 and 6.A G4/G12: the safe box refuses true MARKET entries and bounds the entry price, while PUMP-HUNTER-MARKET, PUMP-SLIPPAGE-3PCT and PUMP-NO-CAP-WHEN-SURE want pump entries at MARKET. Recommended default: no MARKET entry at the gate. Pump entries go out as an IOC LIMIT; a new class-H safe-box number pump_entry_max_slippage_bps (300) applies only to entries with a registered pump ARMING authority. A SURE pump may use the widest price that still fits G6/G7 (size cut for risk, not for slippage).
- Q24 (still unanswered): measure COIN-M pools in USD at the index? Recommended default: keep COIN-M risk-increasing locked until he funds a coin wallet, then measure in USD like every other limit.
- Conditional, only after measurement: if SI10/SI28 show that the cited GuardFacts are older than 10 s at gate.write on the LIVE path, bring the numbers to the user. The sbox ENVELOPE_STALE bound is aligned to the 10 s of GUARD-AGE-10S first and never raised silently.
