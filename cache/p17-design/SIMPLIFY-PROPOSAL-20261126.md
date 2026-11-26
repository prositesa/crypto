# SIMPLIFICATION OF THE PHASE 17-20 PLAN (2026-11-26) - APPROVED

STATUS: APPROVED by the user 2026-11-26 («موافق على الكل الا ... الغيها تماما»): every item below as written, the recommended defaults of the NEEDS_USER items (now DECIDED), and one exception, NO-UPS-20261126: the UPS (Q13), the on-battery state (FN24-e) and the DR-6 drill are cancelled entirely, with every UPS reference in the plan. Binding through AMENDMENT SIMPLIFY-P17-P20-20261126 at the end of PLAN.md. Decision records: readme-answers PLANS-TOP-DOWN-CLAUDE-20261126 and PLAN-SIMPLIFY-P17-P20-APPROVED-20261126.

Method: five readers (P20, P19, P18, P17 and the cross-cutting sections) gave every plan item a verdict from the plan, docs/spec/simplification-baseline.md, the user's later decisions and origin/main; five independent skeptics then tried to refute every verdict, corrected 24 and added 19 missed items (their corrected verdict is used, reason shown). Verdicts: KEEP, SIMPLIFY, REMOVE, ALREADY_DONE (on origin/main 2026-11-26), OBSOLETE (overtaken by a later decision), DECIDED (a user choice, answered).

Totals: ALREADY_DONE 41, DECIDED 9, KEEP 129, OBSOLETE 20, REMOVE 11, SIMPLIFY 78 (288 items).

## Phase 20: router deployment and updates (plan lines 1508-1616)

Phase 20 (plan lines 1508-1616) covers five things: image 0.3.0 with image-receive (FN30), a release pipeline with UPDATE_HOLD, health gates G1-G8 and automatic rollback (FN31), off-router encrypted backups (FN32), the RouterOS kit and monitoring (FN33), the ten-step wizard (FN34), and the dress rehearsal plus V20 (FN35). Almost everything here is real deployment safety: image hashes, uid isolation, durable data, restore, reconciliation and alerts. I found no in-process self-tamper fence to remove. On origin/main only the pure models are delivered (release_model, wizard_model, the pinned base digest, tini no longer PID 1, start-on-boot=no). The release receiver installs bundles, but activate, rollback and backup still return HOLD. No RouterOS kit, image-receive, layout check, portal verb or backup exporter is on main. About 11K lines of unmerged pure models sit on claude/p20-lane and its sibling branches; they can be reused, but none is ALREADY_DONE. The simplifications are: drop the emulated arm64 and container legs and the emulated dress rehearsal (the router-only test decision); run the gate and the mutation list once through the final train, not twice; drop the bit-identical double image build; replay only the Phase 19 drills whose path Phase 20 changed; reuse the AUTOSTART candidate-container swap instead of spare/park veths; reuse the MONITOR-ALERT-EARLY check. Plan text overtaken by later decisions is corrected: the legacy recorder line, CA keys in .tbk1, the three fixed AI providers, local-only AI counting as enough, and fixed memory sizes.

Final verdicts: ALREADY_DONE 3, DECIDED 1, KEEP 25, OBSOLETE 5, SIMPLIFY 15

### Items that change the plan (approved)

**P20/P20-HDR: Phase 20 entry condition: needs V19 and his approval** (plan 1508) -> **OBSOLETE**
- Why: The 'his approval' part was overtaken by readme-answers 2026-11-05 'Router deployment and phase-closure approval delegated to the assistants', item 2. An assistant records the user's approval once every acceptance item is verified with evidence. The dependency on V19 stays.
- Change: Change the header to: needs V19 GREEN and the Phase 19 closure recorded under the 2026-11-05 delegation (every acceptance item verified with evidence).
- Protection that remains: Phase order and the V19 dependency are kept. A RED or UNRUN item still blocks closure. LIVE stays the user's act.
- Evidence: readme-answers.md:1652-1668 (2026-11-05 delegation).

**P20/FN30-build: Build reproducibility: SOURCE_DATE_EPOCH, buildx arm64 with rewrite-timestamp, two --no-cache builds with the same config digest and diff_ids** (plan 1518; P17-07 1999; 1896) -> **SIMPLIFY**
- Why: On a single-user home router, bit-identical double builds cost two full arm64 builds per release and are still UNVERIFIED on Docker Desktop (P17-07). The protection they add over a pinned base, a recorded package list and a hash check at receive and startup is small (proportionate protection, LEGENDARY-HOME-ROUTER-20261120). When only files change, the project already derives images by appending layers with no ARM code run (router_test_image.py, router_autostart_image.py).
- Change: Cut the acceptance requirement of two --no-cache builds giving the same digests. Keep SOURCE_DATE_EPOCH where it is free. Record the tar sha256 and verify it at image-receive and before activation. Use the existing no-ARM layer derivation when only files change; a package change gets one real build, qualified natively on a router test container.
- Protection that remains: Pinned base digest, dpkg.lst with a reviewed diff, the tar sha256 checked at receive and activation, and a read-only installed image (all baseline KEEP items).
- Evidence: PLAN.md:1999 (P17-07 STILL UNVERIFIED); origin/main:deploy/router/AUTOSTART.md (no ARM code run); scripts/router_autostart_image.py and scripts/router_test_image.py on main.

**P20/P20-GATES: Acceptance GATE legs (a)/(b)/(c) for FN30-FN35 (arm64 and container legs under emulation; full suite in legs A and B)** (plan 1520, 1551, 1564, 1584, 1599, 1601; gate definition 693-697) -> **SIMPLIFY**
- Why: Leg (b) is an arm64 run and leg (c) runs the image 'under arm64 emulation' (line 697). The user's decisions since forbid that: 'Tests on the router itself, never emulated' (2026-10-29) and ROUTER-ONLY-IMAGE-QUALIFICATION-20261112. LEGENDARY-HOME-ROUTER-20261120 (1) runs the full suite only in leg B, with a small leg-A subset. FINAL TRAIN gives each piece only its pre-gate and focused legs. SPEEDUP-13 #3 and #4 move native runs to the test containers and mutation runs to x86.
- Change: For each FN: the pre-gate, then focused x86 leg B plus the leg-A subset, then native router-pytest on trader-test, trader-test2 or trader-test3 for the router-specific checks (C15-C17, release tool, backup speed). The whole gate runs only in the ONE final train, on laptop and router together.
- Protection that remains: Every test still runs on the real target hardware and under the router's real environment. The real container checks run natively.
- Evidence: readme-answers.md:1455-1469; :1977-1979; :2147-2149; :2190; HANDOFF archive SPEEDUP-13 #3/#4 (docs/handoff-archive/HANDOFF-history-20261118.md:2013).
- SKEPTIC CORRECTION (OBSOLETE -> SIMPLIFY): Part of the evidence is wrong. Leg (b) is not emulated any more: origin/main scripts/linux_gate.py documents 'arm64 --label L [--target T] the arm64 spot check, now native on the router'. Only leg (c), the image 'under arm64 emulation' (PLAN 697), is obsolete, and main has no container subcommand. Leg (a)'s 'full suite in legs A and B' is amended by LEGENDARY-HOME-ROUTER-20261120 (1). Collapsing the per-FN whole gates into one final train extends ONE-FINAL-TRAIN-20261109, which literally covers only the remaining Phase 5/6 PRs (readme-answers 1891-1893). Under golden rule 8 and the baseline that is a SIMPLIFY the user must approve, not an obsolescence. Also, router-pytest runs source snapshots inside the TEST-ONLY 0.1.3 image. The real container checks (C15 layout refusal and C17 /data/images permissions) therefore need the user to create a trial container from the candidate image on trader-test2 or trader-test3, as in the AUTOSTART-TRIAL precedent (deploy/router/AUTOSTART-TRIAL.md). The laptop never runs the arm64 image.

**P20/FN32-format: .tbk1 format: 64-byte header AAD, HKDF-SHA256(tvk1, salt), sorted fixed-mtime tar, lzma or zstd, 4 MiB chunks, AES-256-GCM counter nonce, AAD binds header+index+last-flag** (plan 1556; AMENDMENT 3 1946; P17-08 1983) -> **SIMPLIFY**
- Why: The chunked AEAD with a last-flag is a real control: it detects truncation and reordering of a file coming back from off the router. Two parts are overtaken. AMENDMENT 3 encrypts .tbk1 to sbox's X25519 public key, so HKDF(tvk1) no longer applies to .tbk1. P17-08 verified that compression.zstd is present, so the lzma branch is dead weight.
- Change: Specify sealing to sbox's X25519 key: an ephemeral key per file, HKDF of the shared secret, AES-256-GCM, with the header, index and last-flag in the AAD as now. Use zstd only, with a one-line build check 'import compression.zstd'; drop the lzma fallback. Use the same framing for sbox's own export (one format, two keys) instead of two container formats. A pure framing exists on the unmerged claude/p20-backup-container-r3b.
- Protection that remains: Authenticated encryption, truncation, reorder and wrong-key refusal, and per-file keys. The private key never leaves sbox.
- Evidence: PLAN.md:1946 (AMENDMENT 3 FN32), :1983 (P17-08 VERIFIED); origin/claude/p20-backup-container-r3b src/trader_domain/backup_container.py (unmerged).

**P20/FN32-contents: Backup contents: daily snapshot, vault.tv1, portal CA and leaf keys; files fileformat.py + trader-vault backup restore wrapper** (plan 1554, 1557; AMENDMENT 3 1942, 1946) -> **OBSOLETE**
- Why: Overtaken by P17 AMENDMENT 3. A .tbk1 never contains a CA key (the CA lives in sbox; the leaf is re-issued through tls.portal_leaf). The vault travels only in sbox's own sealed export. Restores run through 'trader-safebox restore'. admin/vault/fileformat.py stays under vault custody until SI9 (Q-SI3-1/A3).
- Change: Core .tbk1 holds the daily snapshot plus the archive manifests. sbox's sealed export holds the vault, sbox.db, the journal heads, STATE, the pins, the high-water mark and the consumed ids. No CA key in either.
- Protection that remains: Both exports exist off the router. Secrets never leave the safe box unencrypted.
- Evidence: PLAN.md:1942, 1946; AGENTS.md Q-SI3-1/A3 note.

**P20/FN32-export: Export: portal download or ssh backup-pull; weekly e-mail reminder when the last export is older than 7 days** (plan 1559) -> **SIMPLIFY**
- Why: An off-router export is a real protection against disk loss. After AMENDMENT 3 there are two exports (core .tbk1 and sbox's sealed export) and the sender is sbox. Two separate reminders, plus the unresolved owner question Q3 on the unmerged branch, are needless duplication.
- Change: One weekly reminder covering both exports, sent by the sbox mailer, which is the only sender under AMENDMENT 3. One backup-pull verb returns both files. Keep the 7-day threshold.
- Protection that remains: He is reminded weekly until both exports are fresh. Downloads stay authenticated.
- Evidence: PLAN.md:1938 (sender in sbox), :1946; origin/claude/p20-fn32-owner-questions-r4b ops_alerts.py Q3 (unmerged).

**P20/FN32-restore: Restore: verify every chunk, show a diff, typed confirmation, core restarts and reconciles before any entry** (plan 1560; AMENDMENT 3 1946) -> **SIMPLIFY**
- Why: Chunk verification, the diff, the confirmation, and reconciliation before any entry all stay; they cover durability, external-data validation and reconciliation. The only simplification is the routing. AMENDMENT 3 says literally that a restore runs only through 'trader-safebox restore' and his act on the safe-box page, so the existing text settles owner question Q2 (rule 66). One restore path for both files avoids keeping a second root wrapper.
- Change: Every restore (.tbk1 and the sbox export) goes through 'trader-safebox restore' plus his act on the safe-box page. STUCK_SAFE's 'restore pre-update snapshot' links there.
- Protection that remains: Full chunk authentication, a typed human confirmation, and no entry before reconciliation.
- Evidence: PLAN.md:1946; origin/claude/p20-fn32-owner-questions-r4b restore_plan.py Q2 (unmerged).

**P20/FN33-legacy-recorder: start-trader.rsc step 4: the legacy recorder line until image 0.3.0** (plan 1578) -> **OBSOLETE**
- Why: Overtaken by AUTOSTART-SERVICES-20261123: the trader-vps image entrypoint starts the recorder and the history mirrors as trader on every container start. A RouterOS-side recorder line is no longer the mechanism.
- Change: Drop step 4. The recorder and mirrors start from the image entrypoint (autostart-services.sh).
- Protection that remains: The recorder and mirrors still start on every container start, with less privilege.
- Evidence: readme-answers.md AUTOSTART-SERVICES-20261123 (:2242-2244); origin/main:deploy/router/autostart-services.sh, AUTOSTART-PRODUCTION.md (fc96a2e255).

**P20/FN33-watch: watch.rsc every minute: nvme1, containers running, /healthz, brain, UPS; CRITICAL after 3 bad minutes, repeat every 15 min, then RECOVERED; AMENDMENT 3 sbox healthy (CRITICAL) and workshop running (daily WARN)** (plan 1579; 1951) -> **SIMPLIFY**
- USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. watch.rsc keeps nvme1, containers, /healthz and brain; the UPS check is removed.
- Why: It sees what no in-container check can: the container or disk is gone. MONITOR-ALERT-EARLY-20261124 covers stalls of the bot, recorder and mirrors inside the system; it does not cover these router-level facts.
- Change: Keep watch.rsc to router-level facts only. Do not add recorder or mirror stall logic here; that comes from the MONITOR-ALERT-EARLY check.
- Protection that remains: Container, disk and safe-box outages are alerted within about 3 minutes.
- Evidence: readme-answers.md MONITOR-ALERT-EARLY-20261124 (:2266-2268).

**P20/FN33-upgrade: upgrade.rsc: blue/green with spare and park veths (RS1); first real use a same-version dry run** (plan 1580; 1950) -> **SIMPLIFY**
- Why: Main already has a user-run image swap: a candidate container on the SAME interface, never run together, with the old definition and root kept for rollback. That gives the same rollback without spare or park veth machinery. AMENDMENT 3's 'two trader-sbox never at once, new root-dir, same data mount' is a real protection against two writers and is kept.
- Change: Make upgrade.rsc the general form of AUTOSTART-PRODUCTION.md's candidate and rollback-definition procedure. Drop the spare/park veths and RS1. Keep the same-version dry run and the sbox and workshop rules (UPDATE_HOLD, no write in flight, old stopped before new starts).
- Protection that remains: Rollback to the retained old container, never two containers on one data mount, image size and hash checks in the block.
- Evidence: origin/main:deploy/router/AUTOSTART-PRODUCTION.md ('Both definitions may refer to the same interface; never run them together'; 'Retain the old root/layers and container definition for rollback').

**P20/FN33-containers: Containers start-on-boot=no, memory 5/6 and 3/4 GiB** (plan 1581) -> **OBSOLETE**
- Why: start-on-boot=no is already the actual configuration, started by the RouterOS script. The fixed memory sizes are overtaken: trader-vps actually runs at memory-high 12 GiB / max 14 GiB; AMENDMENT 3 adds sbox and workshop and replaces the trigger with 'UM above 85% of memory-high' (MX-2).
- Change: Keep start-on-boot=no. Set each container's memory-high and memory-max from the FN35 native measurement under the MX-2 rule, not from fixed numbers.
- Protection that remains: Bounded memory per container. The bot still starts only through the nvme and NTP-waiting script.
- Evidence: origin/main:deploy/router/AUTOSTART-PRODUCTION.md (memory-high 12GiB/max 14GiB, start-on-boot no); PLAN.md:1955.

**P20/FN33-stop-ups: stop-trader.rsc (AMENDMENT 3 order: workshop, brain, vps, sbox last) and ups.rsc** (plan 1568; 1949) -> **SIMPLIFY**
- USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. stop-trader.rsc stays as written; ups.rsc is not written.
- Why: A clean stop order protects durable writes, with sbox last. ups.rsc is a real power-loss protection but only matters once a UPS exists (Q13 is a purchase, his act).
- Change: Write ups.rsc only when the UPS exists (RS9). It is not a blocker before that.
- Protection that remains: Ordered clean shutdown; a UPS-driven stop when present.
- Evidence: PLAN.md:1949, 1812-1815.

**P20/FN33-monitor: Portal monitoring page: extends FN13 health with weight per minute, loop lag, brain quota, disk alarms (AMENDMENT 3: disk alarms re-based on the reserve)** (plan 1571; 1956) -> **SIMPLIFY**
- Why: MONITOR-ALERT-EARLY-20261124 moved the in-system health and stall alert (bot, recorder, mirrors) earlier than Phase 19 as one lightweight check. Building a second monitor here would duplicate it.
- Change: The page displays the MONITOR-ALERT-EARLY check's state plus the listed metrics. Do not build a separate alerting monitor. Keep disk alarms re-based on the reserve.
- Protection that remains: The same alerts, produced once; disk alarms kept.
- Evidence: readme-answers.md:2266-2268.

**P20/FN34-ai: Steps 4-6 test ChatGPT, Claude, Gemini; step 7 local AI (model lets step 7 finish with only a local model)** (plan 1591-1593) -> **OBSOLETE**
- Why: Later decisions overtake both parts. P8-CODEX-COPILOT-LLAMA-20261112 brings the providers to Gemini, Grok, Kimi, Codex, Copilot plus local Qwen and Llama. AI-HEALTH-QUORUM-ONE-20261121 says one healthy external brain is enough. AI-HEALTH-LOCAL-NOT-COUNTED-20261122 says the local model never makes ai_available true. A wizard that finishes with only a local model would show a setup under which every entry is blocked.
- Change: Keep the ten-step frame (RULES-PRECEDENCE). Steps 4-6 test each enabled external brain from the P8 list. Step 7 configures the local model for its helper roles. The wizard states plainly that entries stay blocked until at least one external brain is healthy. Update wizard_model.py to match.
- Protection that remains: The AI-health guard (G07/RK-81) is unchanged. There is no false readiness.
- Evidence: readme-answers.md:1985-1987, 2169-2177.

**P20/FN35-blocks: Arabic RouterOS run blocks for him: RS0, RS1, RS3, RS4, RS5 dry run, RS7, RS8, RS9 when a UPS exists, e-mail setup** (plan 1603) -> **SIMPLIFY**
- USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. The run blocks drop RS9.
- Why: RouterOS acts are his (2026-11-05 item 3). RS0 (/console/inspect) settles the UNVERIFIED syntax rows.
- Change: RS1 shrinks to the AUTOSTART-style candidate swap (see FN33-upgrade). The rest is unchanged.
- Protection that remains: Every RouterOS change is checked with inspect and run by him.
- Evidence: PLAN.md:1603, 1859; readme-answers.md:1666-1667.

**P20/FN35-drills: He runs DR-1..DR-8 and the D1-D6 deployment drills** (plan 1604; DR list 1492-1500) -> **SIMPLIFY**
- USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. DR-6 is not added to the rerun list (no UPS); DR-1 and the other skeptic additions stay.
- Why: V19 already requires all of DR-1..DR-8 with drill_pass_fraction 1.0 on the same router (line 1504). Replaying unchanged drills breaks golden rule 8 (no replay without a changed input). DR-3 alone is 12 physical power cuts on an NVMe without power-loss protection, which costs the user effort and risks the hardware. D1-D6 are not defined in this plan; D1-D3 are FN29 container checks already run in Phase 19.
- Change: Reuse the V19 drill results. Re-run in Phase 20 only the drills whose path Phase 20 changed: DR-7 restore through the new export and restore, DR-4 and DR-5 through the new start-trader.rsc, DR-8 through watch.rsc and alert.rsc. Re-run DR-3 as ONE power cut on the final release. Name the source of D1-D6 or drop them.
- Protection that remains: Every recovery path that Phase 20 changes is proven once on the real router; the rest keeps its Phase 19 proof.
- Evidence: PLAN.md:1476-1505 (FN29 drills, V19), :1489 (D1-D3), :1497 (DR-3 12 power cuts); AGENTS.md golden rule 8.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Reusing V19 is right, but the rerun list drops two drills whose path Phase 20 changes, which weakens recovery-after-restart. Add DR-1 (power restore to RUNNING, PLAN 1494): it changes with start-trader.rsc's nvme1, NTP, exit-route (90 s) and sbox (60 s) waits and the new order. Add DR-6 (UPS, PLAN 1499): ups.rsc is new in FN33, so rerun it once the UPS exists. The single DR-3 power cut on the final release can also serve as the DR-1 measurement. D1-D6 are undefined (only D1-D3 at 1489).

**P20/V20: V20: the gate twice; arm64; container; every mutation of FN30-FN34 twice; the checklist; his Arabic report** (plan 1605) -> **SIMPLIFY**
- Why: Running the gate and the mutation list twice replays passed checks with no changed input (golden rule 8, FINAL TRAIN, ONE-FINAL-TRAIN). 'arm64' and 'container' are the emulated legs now forbidden (P20-GATES). SPEEDUP-13 #4 runs mutations on x86, with the router only for router-specific checks.
- Change: Run ONE final-train whole gate (x86 full leg B plus the leg-A subset) together with ONE native router run on the same frozen commit (ROUTER-AND-LAPTOP-TOGETHER-20261121). Run the FN30-FN34 mutation list once on x86, with router-specific ones (C15-C17, release tool) natively. Keep the checklist and the Arabic report.
- Protection that remains: Every mutation still has to turn RED once, and every test runs on x86 and the real router.
- Evidence: AGENTS.md golden rule 8 and FINAL TRAIN; readme-answers.md:2190 (ROUTER-AND-LAPTOP-TOGETHER), :2147-2149; HANDOFF archive SPEEDUP-13 #4.

**P20/FN35-checklist: GO LIVE deployment checklist: 0.3.x in both containers; router scripts installed and test e-mails from router and core; one off-router export plus one restore drill; RS8 done or declined (Q2); RS7 taken; NTP synchronized; active release hash equals the approved one** (plan 1606-1613) -> **SIMPLIFY**
- Why: Each check protects something real: release identity and image hash, alert paths, a proven off-router restore, secret hygiene (RS8), clock freshness. Two items are overtaken. 'Both containers' became the product containers of AMENDMENT 3, and core no longer mails (AMENDMENT 3 FN12: sbox mail.send). The unmerged implementation (deploy_checklist.py 431-467 lines with 905-1517 test lines) is disproportionate for seven recorded facts.
- Change: Wording: every product container runs the approved release; test e-mails come from the router and from sbox; 'approved' means GREEN-gated source under the 2026-11-05 delegation. Record the checklist as evidence rows of phase_gate row 20. Keep only the 'active release hash equals approved' check in code at GO LIVE, not a separate fail-closed checklist model.
- Protection that remains: All seven checks stay mandatory before GO LIVE. The release hash is checked by code.
- Evidence: PLAN.md:1938 (sbox sender), 1945; origin/claude/p20-deploy-checklist-r5a (unmerged); readme-answers.md:1659-1661.

**P20/AM-PORTAL-P20: PORTAL-REACT-TS duties assigned to P20: reproducible immutable build/asset hashes, version manifest, cache policy, compatible frontend/API rollout, cleanup-free rollback to a complete release, deployment via the governed path, no production npm install** (plan 2106) -> **SIMPLIFY**
- Why: Hash-pinned static assets, a version manifest, rollback to a complete release, the governed deploy path and no runtime npm are real supply-chain and rollback protections. The release manifest with per-file sha256 already exists on main. Bit-for-bit 'reproducible' frontend rebuilds add cost with little benefit, as in FN30-build.
- Change: Ship the built React assets inside the release bundle, with each file's sha256 in release_manifest. Use immutable hashed filenames with long cache and a no-cache index. Roll back by activating the parent release (FN31). Drop the bit-identical rebuild requirement.
- Protection that remains: Every served asset is hash-pinned and rolled back as part of a complete release. No npm or CDN at runtime.
- Evidence: PLAN.md:2106; origin/main:deploy/router/release_manifest.py (5bd36d4c67, 46d94e805f), scripts/deploy/build_bundle.py (SOURCE_DATE_EPOCH).

**P20/FN32-files: FN32 file placement contradicts AR-SB-03** (plan 1554 (src/trader/admin/vault/fileformat.py, src/trader/sys/recovery/export.py, trader-vault backup restore)) -> **SIMPLIFY**
- Why: AR-SB-03 in origin/main pyproject.toml:592-601 forbids cryptography in trader.sys and trader_domain ('only the safe box signs, seals and sends mail'). trader.admin.vault is a legacy holder that LX L6 moves into the safe box. Put .tbk1 sealing and opening once in trader_safebox, the private key holder. core's export.py only produces the plain snapshot and hands it over through the sbox peer verb. The trader-vault wrapper is replaced by trader-safebox restore. No trader_domain framing mirror or parity test. Settled by an existing contract, not a user question.
- Added by the skeptic (missed by the draft).

**P20/C9-D3-LIVE-activation: Deploy approval in chat (C9 'Each deploy is still approved by him in chat (D3)') used by FN31's LIVE-to-UPDATE_HOLD path** (plan 1526 (refers to C9 at 367)) -> **DECIDED**
- USER 2026-11-26 approved the recommended default: Yes, only through FN31 (UPDATE_HOLD, G1-G8, automatic rollback, resume only via the FN25 predicate); STUCK_SAFE, every human-only stop and GO LIVE itself stay his.
- Why: The 2026-11-05 delegation (readme-answers 1659-1661) overtakes chat approval for deploying GREEN source through the official tools with automatic rollback. Item 3 keeps 'any LIVE money' as his act, so whether an activation during LIVE may resume entries by itself is a genuine choice. Recommended default: yes, but only through FN31 (UPDATE_HOLD, G1-G8, automatic rollback, resume only via the FN25 predicate). STUCK_SAFE, any human-only stop and GO LIVE itself stay his. The draft raised this only as an open question, without a verdict.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P20/FN30-base: Dockerfile base pinned by digest | ALREADY_DONE | origin/main:deploy/router/Dockerfile line 'FROM python:3.14-slim-trixie@sha256:7f47c8ff...'; last touched 0520c803b2. |
| P20/FN30-tini: tini dropped | ALREADY_DONE | origin/main:deploy/router/Dockerfile comment 'tini is no longer used (0.1.2) but stays in this line on purpose'. |
| P20/FN30-dpkg: dpkg.lst + BUILD.json; snapshot.debian.org pins only if Q11 is yes | KEEP | A recorded package list with a reviewed diff on every rebuild is the C31 and Q11 default and a real supply-chain control. Snapshot pins would add a new download host, which needs his explicit yes (still 'not now'). Not on main yet: the Dockerfile has no dpkg list or BUILD.json. |
| P20/FN30-layout: entrypoint /data/.layout check (exit 78 if newer) + container check C15 + mutation 'layout | KEEP | This is real durability protection: an older image, for example after a rollback, never runs on a data layout it does not support. It costs almost nothing. Not on main: entrypoint.sh has no .layout check. |
| P20/FN30-receive: trader_release image-receive <ver> <sha256> (1 GiB cap, .part, verify, rename into /data/i | KEEP | The image-hash check at deploy is on the baseline KEEP list, and C17 (trader cannot write /data/images) is OS isolation. Main's trader_release.py already has a bundle 'install' receiver with hash-checked files. It has no image-receive verb, and activate, rollback and backup answer HOLD 'NATIVE_RUNTI |
| P20/FN30-healthz-brain: /healthz/brain answered by the portal from core's link state | KEEP | watch.rsc and the router watchdog need it, and it is cheap. Main has only container liveness (health.sh and health-brain.sh say 'liveness only'). No portal is serving on the router yet (PLAN.md:2052). |
| P20/FN31-model: Pure release activation/health-gate/rollback model (release_model.py) | ALREADY_DONE | origin/main:src/trader_domain/release_model.py (90c6f865ae, 7bc6460eb0, 9eb981346a, d6c3d0146a); tests/unit/domain/test_release_model.py; .cache/p20-release-model/current-input-native.json. |
| P20/FN31-pre: Activation preconditions: LIVE to UPDATE_HOLD first, no SENT/UNKNOWN order, every position | KEEP | These are real money and durability protections: no update while an order is uncertain or a position is unprotected, a restore point before every change, and no activation of an unverified release. |
| P20/FN31-gates: Health gates G1-G8 with deadlines (G4 clock offset < 1000 ms; G5 M§65 sequence/protection; | KEEP | These are cheap runtime checks of a new release, which is new code and not the same owner re-checking itself. G4 is a clock-freshness check and G5 is a protection check. A pure G1-G8 judge exists on the unmerged branch claude/p20-release-gates-r5c (not on main). |
| P20/FN31-rollback: Automatic rollback, STUCK_SAFE across an unsupported schema, typed 'restore pre-update sna | KEEP | These are real durability and safety protections: no data loss across a schema change, a human decision after an unsafe rollback, and no false watchdog alarm during a planned activation. |
| P20/FN31-wiring: trader_release activate/rollback wiring, control.sock peer core (1001) only for release.ac | KEEP | This is the missing product path. The peer-uid restriction is OS isolation (KEEP list). On main the verbs answer HOLD 'NATIVE_RUNTIME_VERB_UNAVAILABLE', and admin/api/release.py does not exist. A release_status view exists only on an unmerged branch. |
| P20/FN31-tests: FN31 tests (forced failure at each gate, schema refusal to STUCK_SAFE, refusal with SENT/U | KEEP | These are behaviour tests of real protections, not donor or counterfeit tests. |
| P20/FN32-excluded: Not backed up: brain logins (Q14), archive (re-downloadable, manifests inside), tape (90-d | KEEP | This is already proportionate. The user accepted the Q14 default, and the archive can be fetched again. |
| P20/FN32-rotate: After vault rotate: fresh export, old key kept 30 days | KEEP | This is real secret and recovery hygiene: older exports stay restorable during the overlap. |
| P20/FN32-tests: Tests: truncation/reorder/wrong-key refusal, kill -9 mid-export, canary scan of every back | KEEP | These are real crypto, durability and secret-leak tests. |
| P20/FN33-alert: alert.rsc: /tool/e-mail tls=yes (STARTTLS), cert verification per RS0, second app password | KEEP | This is the only alert path for events the containers cannot see, such as a missing NVMe or a dead container. TLS behaviour is verified (P17-09), and Q8 was taken by default. Not on main (no .rsc files). |
| P20/FN33-start: start-trader.rsc: wait 180 s for nvme1 (CRITICAL 'unplug all power'), wait 120 s for NTP s | KEEP | These are real protections. No start on a missing disk; no trading on an unsynchronized clock (freshness depends on the clock); sbox is ready before core. The nvme1 wait already exists in the user's own RouterOS script start-trader-vps (not in the repo). The NTP wait (LA-5 RS3-lite, line 750) is not |
| P20/FN33-readme: routeros/README.md with Arabic and English blocks labelled run / do not run | KEEP | RouterOS changes are the user's own act (2026-11-05 item 3), so clear labelled blocks are the deliverable. |
| P20/FN33-static: tests/unit/deploy/test_routeros_static.py: policy= on every set with source, no show-sensi | KEEP | These are cheap static checks against secret leaks and destructive RouterOS commands, and the plan item is not heavy. The unmerged version (claude/p20-routeros-static-r5d, 1686 test lines) is far heavier than these rules need. The kit it checks does not exist on main yet. |
| P20/FN33-deadman: External dead-man heartbeat (Q9): RS10 as an option | KEEP | It is the only way to learn that power or internet is down. It is optional and his act (the account and the ping URL). The free plan supports e-mail (P17-37). |
| P20/FN34-model: Pure ten-step first-run wizard model (wizard_model.py) with the AMENDMENT 3 safe-box items | KEEP | SKEPTIC CORRECTION (ALREADY_DONE -> KEEP): Delivered but not done. origin/main src/trader_domain/wizard_model.py hard-codes TEST_CHATGPT/TEST_CLAUDE/TEST_GEMINI, and its docstring lets step 7 finish with 'a local model CONFIGURED'. The six-provider list and AI-HEALTH-LOCAL-NOT-COUNTED-20261122 overt |
| P20/FN34-steps: Steps 1 vault key, 2 exchange keys (Q1 permissions; AMENDMENT 2 'exchanges'; keys only on  | KEEP | These cover secrets and vault, trading keys without withdrawal, money limits, LIVE only on his word, and secret hygiene, all on the KEEP list. |
| P20/FN34-api: admin/api/wizard.py (wizard.status), static/wizard.*; tests: state-machine goldens, no sec | KEEP | This is the missing product surface. 'No secret input on a portal page' is a real secrets rule. Not on main; a wizard_status payload model exists on the unmerged claude/p20-wizard-status-r1c and claude/p20-lane. |
| P20/FN35-rehearsal: Dress rehearsal under arm64 emulation with the RouterOS layout (containers, nvme paths, en | KEEP | SKEPTIC CORRECTION (OBSOLETE -> KEEP): Only the clause 'under arm64 emulation' is obsolete. The rehearsal itself proves every deployment and recovery path before production, which is real protection, and labelling it OBSOLETE invites dropping it. Run it natively: the user creates trial containers fr |
| P20/FN35-phone: Phone pairing test with the CA (iOS trust of the private root, __Host- cookie, SSE over Wi | KEEP | It can be checked only on his phone, and TLS trust is real protection for the portal and the safe box. |
| P20/FN35-measure: Native measurements at FN35: trader-vps UM above 85% of memory-high (MX-2), portal CPU and | KEEP | Measure before changing. These settle the remaining UNVERIFIED rows and size the containers (see FN33-containers). |
| P20/FN35-accept: Acceptance: V20 GREEN, then the hardening round (section 7) | KEEP | Phase order. GO LIVE needs all 20 phases (Q3, phase.live_requires 20) plus the hardening round. |
| P20/FN30-autostart: Image 0.3.0 entrypoint must carry the AUTOSTART-SERVICES block | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (for the phase owner; none blocks approval)

- C9 (PLAN.md:367, used by FN31) still says 'Each deploy is still approved by him in chat (D3)'. The 2026-11-05 delegation lets assistants deploy GREEN source through the official tools. Does that also cover an FN31 activation while LIVE (UPDATE_HOLD, then automatic resume)? Recommended default: yes, through FN31 with its gates and automatic rollback only. GO LIVE itself and any LIVE money act stay his.
- FN35 'D1-D6 deployment drills' (line 1604) are not defined anywhere in PLAN.md; only D1-D3 (container checks of FN29) are. The source deployment report should name them, or the item is dropped.
- The unmerged owner questions Q1 and Q3 on origin/claude/p20-fn32-owner-questions-r4b (where .tbk1 sealing runs; who owns the export reminders) are architecture debt, not user decisions (lesson 66). Proposed answers: seal inside sbox with the shared framing mirrored there (parity test); sbox sends one reminder for both exports. Q2 is settled by the literal AMENDMENT 3 FN32 text (every restore through the safe-box page).
- Roughly 11K lines of unmerged pure Phase 20 models and tests sit on origin/claude/p20-lane and its sibling branches (release_gates, release_status, restore_plan, ops_alerts, wizard_status, deploy_checklist, backup_container, test_routeros_static). None is on main. When Phase 20 coding starts, the owner should reuse what still matches this revision and trim the oversized parts (deploy_checklist, routeros static parser), rather than merge them as they are.
- Is the NTP wait of LA-5 (RS3-lite, line 750) already in the user's start-trader-vps script on the router? The repo records only the nvme1 wait (agent-working-rules.md:320). Settle it by reading the script with him (RS0) before FN33.

## Phase 19: crash recovery (plan lines 1380-1507)

Phase 19 (plan lines 1380-1507) asks for data-volume and disk-durability rules (FN23), power and outage facts (FN24), resume after a restart with the outage record and the plan/arming gap rules (FN25), the supervisor's emergency auto-trigger and service start order (FN26), local snapshots and restore (FN27), the protection page and recovery e-mails (FN28), and a large kill-test and router-drill campaign (FN29/V19). This part has almost no self-tamper fences. Most of the saving comes from duplication. Phase 5 (E13 S0-S11, the durable lva_, EmergencyJournal, E19 real-kill tests, H2 power-cut, kill-loop and lying-flush tests) already owns most of the restart recovery, so Phase 19 must not build a second clock-skew state, resume predicate, S7 ordering, EJ/emergency, kill-loop or clock-jump campaign. Several pieces are already on origin/main: the FN24 power primitives, the outage/resume/backup/guard_view models, the PID-1 rule, recorder AUTOSTART and the volume file-system check. The rest is trimmed: the arm64/container legs are obsolete because nothing is ever emulated (tests run natively on the router), a drill runs once and its result is reused, the gate and mutation list run once in the final train, and the 60-case kill matrix shrinks to Phase 19's own new writes. Every real protection stays: never starting fresh on a missing volume, the fsync-EIO exit, the auto emergency STOP, CRASH_LOOP as a HUMAN-only stop, snapshots, the restore drill, the external heartbeat, and the global exit keys.

Final verdicts: ALREADY_DONE 6, DECIDED 2, KEEP 20, OBSOLETE 4, REMOVE 8, SIMPLIFY 30

### Items that change the plan (approved)

**P19/FN23-a: install.json anchor and DATA_VOLUME_MISSING** (plan 1384, 1386-1389) -> **SIMPLIFY**
- Why: The real risk is a fresh empty core.db created on a missing or empty /data, which would silently reset the loss latches, drawdown and history. The HKDF(vault key) install_id and the WRONG_VOLUME_OR_KEY branch guard a near-impossible case on one router with one NVMe. They also tie Core to a vault key that moves to the safe box (P17 AMENDMENT 3; Q-SI3-1 keeps it in the program only until SI9).
- Change: Store opens core.db with create=False everywhere except `trader-ctl init` (today store.py:176 still uses create=True). If core.db or the vault is absent and there is no first-run token: exit 78 DATA_VOLUME_MISSING and create nothing. Drop install.json, its HKDF id, WRONG_VOLUME_OR_KEY and the legacy write-once.
- Protection that remains: No silent fresh start. store/volume.py already refuses overlay, tmpfs, network and USB volumes. An old or foreign core.db is caught at start by P5 reconciliation (S5/S6) and the D14 durability sentinel; a different key is caught by the P5 E16 key-fingerprint check that voids the lva_.
- Evidence: origin/main src/trader/store/store.py:176 resolve_database_file(create=True); store.py:212 and writer_thread.py:103 use create=False; src/trader/store/volume.py (f1abe98bfd, 6ef8fe1408); P17 AMENDMENT 3 FN32 (vault held by sbox).

**P19/FN23-b: /data mount type and options; read-only means HALTED** (plan 1390) -> **SIMPLIFY**
- Why: The ext4/xfs/btrfs local-disk check is already delivered. Not yet checked: ro, nobarrier, barrier=0 and data=writeback. Those do threaten durable commits across power cuts, so the check is a real durability protection, and it is cheap.
- Change: Add the ro / nobarrier / barrier=0 / data=writeback flag check to the existing volume.py mountinfo parser (read once at start), with no new sys/preflight/data_volume.py module. Read-only means HALTED STORE_READONLY; safety exits use the existing P5 VolatileJournal/EmergencyJournal, not new code.
- Protection that remains: Committed rows stay durable after a power cut; writes are refused on a read-only volume; the emergency path still works.
- Evidence: origin/main src/trader/store/volume.py accepts only ext4/xfs/btrfs and refuses other types; no src hit for nobarrier/writeback; src/trader/execution/volatile.py and ejournal.py (P5). Settles plan section 10 line 1879.

**P19/FN24-b: Boot class PROCESS_RESTART / HOST_REBOOT from boot_id** (plan 1403) -> **SIMPLIFY**
- Why: Delivered: boot_id read, equality check, and classification that never claims a power cut.
- Change: None.
- Protection that remains: Unchanged.
- Evidence: origin/main src/trader/sys/power/boot.py; src/trader_domain/outage_model.py classify_boot (7277d62d98, 1780e19873); tests/unit/sys/power/test_boot.py.
- SKEPTIC CORRECTION (ALREADY_DONE -> SIMPLIFY): Only the pure primitives are delivered. classify_boot and read_boot_id have no product caller: git grep finds none outside outage_model.py and sys/power. CoreHealth (health_wire.py:72-79) has no boot_id field, so the previous boot cannot be compared at start. Remaining work is wiring only: store boot_id with the heartbeat or in the S12 record, call classify_boot once at start and feed S12. No new module.

**P19/FN24-c: Outage window [alive.ts, now], 10 s precision** (plan 1404) -> **SIMPLIFY**
- Why: Delivered, including the clock-jump refusal.
- Change: None.
- Protection that remains: Unchanged.
- Evidence: origin/main src/trader/sys/power/outage.py outage_bounds (OUTAGE_PRECISION_S 10, ClockJumpError); outage_model.OutageWindow; tests/unit/sys/power/test_outage.py.
- SKEPTIC CORRECTION (ALREADY_DONE -> SIMPLIFY): outage_bounds (with ClockJumpError) is delivered and tested in test_outage.py, but nothing calls it. The remaining work is to call it once at start, together with FN24-b, and put its window into the S12 OutageRecord.

**P19/FN24-d: NTC.CLOCK_SKEW owned by Power** (plan 1405) -> **REMOVE**
- Why: Duplicates Phase 5. The P5 start sequence S2 sets NTC.CLOCK_SKEW, RecoveryConfig.clock_skew_now is the live state ('it clears itself'), ExecEngine K3 refuses every entry while clock uncertainty is above the cap, and signed requests already use the exchange-corrected clock. A Power copy would be a second owner of the same state.
- Change: No Phase 19 module. If PR 216 leaves clock_skew_now unwired, wire the existing ClockOffsetEstimator into it on the P5 branch; do not build it in Phase 19.
- Protection that remains: Entries stay blocked on a bad clock (P5 S2, the live hook, engine K3); protective writes continue.
- Evidence: origin/main src/trader/recon/recovery.py:15, 392-393, 457, 556; src/trader/execution/engine.py:882-888 (RiskCode.CLOCK_SKEW); src/trader/marketdata/clock_sync.py:28.

**P19/FN24-e: NTC.ON_BATTERY via `trader-ctl power on-battery\|on-mains` (RS9)** (plan 1406) -> **REMOVE**
- USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. No NTC.ON_BATTERY, no `trader-ctl power on-battery\|on-mains` wrapper and no power.on_battery.* keys.
- Why: Only meaningful once the user buys and connects a UPS (Q13, his purchase, still open; asked 'at the step that needs it').
- Change: Recommended default: build the wrapper and the 30-minute entry block only after he confirms the UPS is connected by USB. Until then, nothing.
- Protection that remains: Without a UPS: the exchange-side stops plus restart recovery (P5) and the FN26 auto-trigger.
- Evidence: Plan Q13 (line ~1811); readme-answers row 'Phase 17-20 plan and its defaults (2026-10-16)', which asks Q13 at its step.

**P19/FN24-f: FN24 tests: goldens, heartbeat kill -9 loop, clock-jump variant** (plan 1407) -> **SIMPLIFY**
- Why: The goldens and the clock-jump variant are already delivered. A dedicated kill -9 loop on the heartbeat file adds nothing: the file is written tmp then rename, and the real core that writes it is already killed repeatedly by the P5 H2 kill loop.
- Change: Drop the heartbeat kill -9 loop. New writers are covered by the FN23 atomic-write static rule.
- Protection that remains: Atomic heartbeat writes; existing unit tests.
- Evidence: origin/main tests/unit/sys/power/test_boot.py, test_heartbeat.py, test_outage.py; tests/unit/domain/test_outage_model.py; tests/hardening/h2/test_kill_loop.py.

**P19/FN25-S13b: Plan reload only if invalidation not crossed (REST 1m + mark klines of the gap); gap over 900 s invalidates all** (plan 1417, 1419) -> **DECIDED**
- USER 2026-11-26 approved the recommended default: Invalidate all pre-gap plans after any restart gap over 120 s; drop the kline gap read.
- Why: A product trade-off. The kline gap check (up to 40 symbols x 1500 bars, plan line 1740) and its crossing/UNKNOWN logic keep plans alive through 2-15 minute outages. The simpler rule (invalidate every pre-restart plan after a gap over 120 s, like armings) is strictly more conservative; its only cost is that the brains re-plan after an outage.
- Change: Recommended default: invalidate all pre-gap plans after any restart gap over 120 s and drop the kline gap read. Alternative: keep the plan text (evaluate_plan_gap is already on main; only the kline wiring would be new).
- Protection that remains: Either way an invalidated or stale plan never fires; the fresh-transition rule stays.
- Evidence: origin/main src/trader_domain/resume_model.py PLAN_MAX_GAP_S 900, evaluate_plan_gap; plan line 1740 (S13 kline cost).

**P19/FN25-S14: S14 resume predicate (C1); otherwise WAITING_FOR_YOU with an urgent e-mail every 6 h** (plan 1420 (C1 at 289-303)) -> **SIMPLIFY**
- Why: Phase 5 already computes live_resumes after S0-S11 (reconciliation clean, S7 protected, clock, quick_check, EJ merged), authority.restore re-checks the hash-bound lva_ and its fingerprints (AMENDMENT 3), and P4 AMENDMENT 4 resume rules live in risk/resume.py. A second independent predicate would be a duplicate gate.
- Change: Keep ONE predicate, owned by P5. resume_model.evaluate_resume (main) is either that predicate as P5 consumes it, or a pure reason mapper for WAITING_FOR_YOU, never a second gate. Phase 19 adds only the WAITING_FOR_YOU display with its reason and the 6-hourly urgent e-mail, reusing the human-only-stop cadence (AMENDMENT 1 line 1918, FN12).
- Protection that remains: Every input still blocks LIVE (P5/P4); HUMAN-only stops still need him.
- Evidence: origin/main src/trader/recon/recovery.py (live_resumes, S0-S11); src/trader/sys/control/authority.py (durable hash-bound lva_); src/trader/risk/resume.py (AMD4); src/trader_domain/resume_model.py.

**P19/FN25-UH: UPDATE_HOLD state handling (C9)** (plan 1422) -> **SIMPLIFY**
- Why: The state machine is the Phase 20 release model, already on main, and FN31 wires it. Handling it again in FN25 would build it twice.
- Change: No separate FN25 work. UPDATE_HOLD lives in release_model and FN31; it leaves through the same single resume predicate (FN25-S14).
- Protection that remains: UPDATE_HOLD never resumes after a HUMAN-only stop (release_model HX3); the lva_ is kept.
- Evidence: origin/main src/trader_domain/release_model.py:7-22, 102, 291-314.

**P19/FN25-T3: kill -9 at every step SP-S0a..SP-S14 in 4 states (60 cases)** (plan 1429) -> **SIMPLIFY**
- Why: S0-S11 kill safety belongs to Phase 5: the E19 CP set, the H2 200-iteration kill loop and the power-cut tests. The states 'missing stop' and 'resting entry' exercise S7/S8, which are also P5. Re-running them here builds recovery testing twice.
- Change: Keep kills only around Phase 19's own new writes (S12 record, S13 invalidation write, ENGINE_FAULT/WAITING_FOR_YOU) in 2 states (flat; 1 protected position): about 6 cases instead of 60.
- Protection that remains: P5 kill campaigns for S0-S11 plus the Phase 19 cases; the global exit keys (FN29-ACC).
- Evidence: origin/main tests/hardening/h2/test_kill_loop.py, test_power_cut.py, cp_pwr_child.py; .cache/p5-design/PLAN.md E19 (lines 1742-1765) and H2 (1783-1790).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The 6-case cut drops real recovery coverage, because P5 does not kill at the recovery steps. The H2 test_kill_loop.py docstring says the real SIGKILL child loop 'does not exist yet (reported UNCOVERED)' and crashes only at dispatch points CP-1..CP-C, in-process. E19's test_crash_kill.py and child_core.py are not on origin/main. Crash loops happen during recovery, and AR-P-19 (ARCHITECTURE.md:369) requires kill -9 at every journal state. Keep one kill at each recovery step that writes to the store or the exchange (S3 settle, S7 protect, S8 cancel, S9 restore, S11, S12, S13, ENGINE_FAULT/WAITING_FOR_YOU), only in the states where that step acts: S7 with a missing stop and with a protected position, S8 with a resting entry, the rest flat and protected. That is about 12-16 cases instead of 60, on the E11 in-process crash harness plus one native router run. Reuse any case P5 E19 delivers.

**P19/FN25-T4: Test: S7 precedes any other write** (plan 1430) -> **REMOVE**
- Why: Duplicate of Phase 5: S7 PROTECT FIRST ordering is part of the P5 E13 sequence and its tests.
- Change: Drop from Phase 19.
- Protection that remains: P5 recovery tests keep the ordering.
- Evidence: origin/main src/trader/recon/recovery.py docstring S7; tests/unit/recon/test_recovery.py; tests/hardening/h2/test_power_cut.py.

**P19/FN26-c: Start order after the clock gate and REST priority** (plan 1439-1444) -> **SIMPLIFY**
- Why: The real need is that core's reconciliation and protection REST weight is never starved at start (a 418 ban would block protection). Inside core, P5's RateGovernor lanes and rate.ip_weight_fraction 0.5 already enforce this. A multi-service order golden adds little; websocket tape streams carry no REST weight.
- Change: Measure the recorder/mirror REST weight at container start on the router first. If it competes, delay only their REST-polling jobs until core-ready or 120 s; streams start at once; lab and scout start after S11 by their own scheduling. Drop the order golden.
- Protection that remains: Recon/protection REST priority (P5 RateGovernor plus the recorder delay); 418 handling.
- Evidence: .cache/p5-design/PLAN.md line 2254 (E11 lanes, ip_weight_fraction 0.5); deploy/router/autostart-services.sh (recorder starts at container start).

**P19/FN26-d: Services: tape/archive under uid 1006, legacy-tape ENABLED flag, `trader-ctl data adopt-tape`** (plan 1445 (C36 at 468)) -> **OBSOLETE**
- Why: AUTOSTART-SERVICES-20261123 decided that the image entrypoint starts the recorder and history mirrors on every start as the trader user (uid 1000). It was delivered and adopted in production, which replaced the /container/shell line.
- Change: Drop the uid-1006 move, adopt-tape chown, the ENABLED flag and C-S6, unless the user re-opens the uid choice (see open questions).
- Protection that remains: trader 1000 holds no key and no core.sock (C27); core.db is owned by core's uid.
- Evidence: readme-answers AUTOSTART-SERVICES-20261123, AUTOSTART-TO-CODEX-20261123; origin/main deploy/router/AUTOSTART.md, autostart-services.sh (f0d2fa8b1e, fc96a2e255); HANDOFF 'AUTOSTART existing recorder/history COMPLETE: PR214 MERGED 846ace5955'.

**P19/FN26-e: FN26 tests: K6, K9, order golden, C-S6** (plan 1446) -> **SIMPLIFY**
- Why: K9 tests the new auto-trigger; K6 tests behaviour that already exists. The order golden goes with FN26-c and C-S6 with FN26-d.
- Change: Keep K9 (exactly one emergency STOP per 300 s; verified protection kept) and one small K6 test; drop the order golden and C-S6.
- Protection that remains: Auto-trigger and PID-1 behaviour are tested.
- Evidence: See FN26-a..d.

**P19/FN27-a: quick_check: core.db at S1 (HALTED on failure); market.db with a 60 s budget, renamed and rebuilt on failure** (plan 1452) -> **SIMPLIFY**
- Why: The core.db quick_check at S1 with HALTED is already the Phase 5 E13 S1 step. market.db is a rebuildable cache, so auto-rebuild is a cheap availability gain.
- Change: Do not rebuild the core.db check. Phase 19 adds only the market.db quick_check, the rename to market.db.corrupt-<utc> and the rebuild.
- Protection that remains: core.db is never touched automatically; a corrupt core.db means a HALTED start (P5).
- Evidence: origin/main src/trader/recon/recovery.py:14 ('S1 the store (single writer, quick_check, migrations); on failure a HALTED start').

**P19/FN27-b: checkpoint(TRUNCATE) on graceful stop and hourly at idle** (plan 1453) -> **SIMPLIFY**
- Why: wal_autocheckpoint (1000 pages) is already on, and the writer-only checkpoint call exists. An hourly job without measured WAL growth is guessing.
- Change: Run TRUNCATE at graceful stop only. Add the hourly idle TRUNCATE only if WAL growth is measured on the router.
- Protection that remains: Bounded WAL; writer-only checkpoints.
- Evidence: origin/main src/trader/store/connection.py:141, 199, 548-552; src/trader/store/constants.py:76 DEFAULT_WAL_AUTOCHECKPOINT_PAGES 1000.

**P19/FN27-e: Restore only while core is stopped; it converges (entries cancelled by id, protection adopted, DURABILITY_VIOLATION, no duplicate)** (plan 1456) -> **SIMPLIFY**
- Why: The convergence is exactly the normal Phase 5 start sequence: S3 journal scan, S5/S6 reconciliation adopting orphans and cancelling by id, S7 protect, the D14 sentinel recording DURABILITY_VIOLATION, RC-FT18 in the P5 gate set. New convergence code would duplicate it.
- Change: `trader-ctl store restore` only swaps the snapshot into place while core is stopped (atomic rename, current file kept aside). The next start converges through P5.
- Protection that remains: Unchanged: no duplicate orders and protection adopted, through P5.
- Evidence: .cache/p5-design/PLAN.md E19 (RC-FT01..FT15, FT17..FT26 include FT18); origin/main tests/hardening/h2/test_lying_flush.py; src/trader/recon/recovery.py.

**P19/FN27-f: Monthly drill: newest snapshot opened read-only (integrity_check, schema, row counts); urgent e-mail on failure** (plan 1457) -> **SIMPLIFY**
- Why: The newest snapshot is at most about 24 h old and was checked when it was made, so a monthly re-check of it is mostly re-verification. The phase's real restore exercise is DR-7, and the off-router copy is FN32's.
- Change: In the snapshot job itself, before COMPLETE, run integrity_check (instead of quick_check), the schema check and row counts on the copy, with the urgent e-mail on failure. Drop the separate monthly job and its drills.status row.
- Protection that remains: Every snapshot is fully checked before it counts; DR-7 restore drill once.
- Evidence: Plan lines 1454, 1457, 1500; ARCHITECTURE.md:369.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The draft's mechanism adds cost: integrity_check on a 1-7 GB copy every 6 h is much heavier than the plan's monthly check (the 10-60 s estimate is for VACUUM INTO alone). Instead: quick_check on every copy as planned; integrity_check, schema check and row counts on the daily 00:30 snapshot only, with its router time measured first; urgent e-mail on failure. Drop the separate monthly job and its drills.status row.

**P19/FN27-g: FN27 tests: kill mid-snapshot never COMPLETE; retention property; N-hour-old restore converges** (plan 1458) -> **SIMPLIFY**
- Why: The retention test is done and convergence is P5's (RC-FT18/D14 fixtures).
- Change: Keep the kill-mid-snapshot test; retention is ALREADY_DONE; for restore, test only the swap and its refusal while core runs, and reuse the P5 convergence fixtures.
- Protection that remains: Unchanged.
- Evidence: origin/main tests/unit/domain/test_backup_model.py; tests/hardening/h2/test_lying_flush.py.

**P19/FN28-a: Guard page 'الحارس' (core state, the 'if the router stops now' table, outage history, components, fixed text)** (plan 1463, 1465-1470) -> **SIMPLIFY**
- Why: The typed view is already on main. The portal is now React+TS, so 'static/guard.*' plain files are out of date. MONITOR-ALERT-EARLY (claimed by Codex) builds the recorder/mirror/bot health facts, so a second monitor would duplicate it.
- Change: Build the page as a React+TS screen on the existing guard_view types. The components row reads MONITOR-ALERT-EARLY's health facts; the drills row shows the single recorded DR result.
- Protection that remains: Honest per-position protection view with ages, and the fixed silence-is-not-safety text.
- Evidence: origin/main src/trader_domain/guard_view.py (b8bd25c0c9, 85fcd55fcc); PLAN AMENDMENT PORTAL-REACT-TS-20261108 (line 2096); readme-answers MONITOR-ALERT-EARLY-20261124; HANDOFF row MONITOR-ALERT-EARLY (Root Codex01a20925).

**P19/FN29-a: Container leg under arm64 emulation** (plan 1479 (gate legs b/c at 696-697)) -> **OBSOLETE**
- Why: The user ruled that target-hardware tests run natively on the router and never under emulation.
- Change: Native router runs via linux_gate router-pytest on the trader-test containers, plus the x86 Docker legs.
- Protection that remains: Real arm64 coverage, now native.
- Evidence: readme-answers 'Tests on the router itself, never emulated' (2026-10-29/30); AGENTS.md 'Testing on the router'.

**P19/FN29-K1: K1: P5 CP set re-run on the router image with no P5 code change (HO19-03)** (plan 1480) -> **SIMPLIFY**
- Why: The P5 kill tests are part of the suite that already runs natively on the router in every router run, so HO19-03 is met by those runs. A separate re-run is a replay without a changed input (golden rule 8).
- Change: Reuse the P5 E19/H2 native router evidence on the final-train head.
- Protection that remains: P5 CP kill tests, run natively in the final train.
- Evidence: .cache/p5-design/PLAN.md line 1880 (HO19-03); origin/main tests/hardening/h2/*; AGENTS.md golden rule 8.
- SKEPTIC CORRECTION (REMOVE -> SIMPLIFY): K1 carries HO19-03 (p5 PLAN 1880) and AR-P-19 'kill -9 at every journal state' (ARCHITECTURE.md:369), so it cannot be dropped. Keep it as an evidence row met by P5 E19's real-kill CP set in the final train's native run, with no separate rerun. Those tests are not on origin/main: there is no tests/integration/execution/test_crash_kill.py or child_core.py, and H2 reports the real child loop UNCOVERED. If P5 closes without them, Phase 19 builds the real-kill CP child.

**P19/FN29-K2: K2 is FN25's 60 cases** (plan 1481) -> **SIMPLIFY**
- Why: Same as FN25-T3.
- Change: About 6 Phase-19-only cases (see FN25-T3).
- Protection that remains: See FN25-T3.
- Evidence: See FN25-T3.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Same as FN25-T3: keep the kills at the recovery steps that write, in the states where those steps act (about 12-16 cases), not 6.

**P19/FN29-K3: K3: kills in checkpoint, migration, snapshot and restore** (plan 1482) -> **SIMPLIFY**
- Why: A crash-safe WAL checkpoint is SQLite's own guarantee, and the Store already has SIGKILL fault tests. Migrations run inside one FULL BEGIN IMMEDIATE transaction with their own tests. Snapshot and restore are new Phase 19 code.
- Change: Keep the snapshot and restore kills (FN27); drop the checkpoint and migration kills.
- Protection that remains: Atomic migrations and checkpoints by SQLite design; snapshot and restore kills.
- Evidence: origin/main src/trader/store/migrate.py:5; tests/unit/store/test_fault_kill.py; tests/unit/store/test_e4_migrate.py.

**P19/FN29-K4: K4: EJ append and replay** (plan 1483) -> **REMOVE**
- Why: Duplicate of Phase 5 (HO19-02 EmergencyJournal, EJ_REPLAY).
- Change: Drop from Phase 19.
- Protection that remains: P5 tests.
- Evidence: origin/main tests/hardening/h2/test_ejournal_tail.py; src/trader/execution/ejournal.py; .cache/p5-design/PLAN.md line 1879.

**P19/FN29-K5: K5: emergency steps** (plan 1484) -> **REMOVE**
- Why: Duplicate of the Phase 5 E16 emergency-mode tests. The only new emergency behaviour (the auto-trigger) is covered by K9.
- Change: Drop from Phase 19.
- Protection that remains: P5 emergency tests plus K9.
- Evidence: origin/main tests/unit/control/test_emergency_mode.py, test_emergency_sim.py; tests/hardening/h2/test_emergency_store.py; tests/integration/service/test_emergency_entry.py.

**P19/FN29-K7: K7: portal kill; core unaffected** (plan 1486) -> **SIMPLIFY**
- Why: Process independence is a supervisor property; a container kill campaign for it costs much and adds nothing.
- Change: One supervisor unit test: the portal child is killed, the core child is untouched and the portal restarts with backoff.
- Protection that remains: Unchanged.
- Evidence: origin/main deploy/router/supervisor.py (per-service backoff/CRASH_LOOP); tests/unit/deploy/test_supervisor.py.

**P19/FN29-K8: K8: 200-iteration whole-container SIGKILL loop with clock jumps over a SimExchange session** (plan 1487) -> **SIMPLIFY**
- Why: Duplicate of P5 H2 (the 200-iteration kill -9 loop on the real child core, and the power-cut model with clock jumps). The container version under emulation costs +15-25 min per run (plan line 1754) and protects nothing new.
- Change: Drop; reuse the P5 H2 evidence.
- Protection that remains: P5 H2 kill loop and power-cut tests, run natively.
- Evidence: origin/main tests/hardening/h2/test_kill_loop.py, test_power_cut.py; plan line 1754.
- SKEPTIC CORRECTION (REMOVE -> SIMPLIFY): P5 H2's 200-iteration loop is an in-process SimulatedCrash at dispatch points, and the real SIGKILL child loop is UNCOVERED on main (H2 docstring). Drop the 200-iteration whole-container loop: a container stop is a RouterOS act, emulation is banned and it costs 15-25 min (plan 1693). Still require one real child-process SIGKILL loop, P5 E19's 'kill-9 loop of 20 at random points', natively on trader-test. Reuse P5's if it is delivered; otherwise Phase 19 builds it.

**P19/FN29-K10: K10: fsync EIO** (plan 1488) -> **SIMPLIFY**
- Why: The rule is FN23-c; a unit test with an injected error proves it.
- Change: Unit test of FN23-c with injected EIO/ENOSPC (exit 75, no retry, no further write), not a container run.
- Protection that remains: Unchanged.
- Evidence: See FN23-c.

**P19/FN29-D: D1-D3: no volume, read-only volume, disk full** (plan 1489) -> **SIMPLIFY**
- Why: volume.py already has a MountSource seam where tests inject a mount table, and EJ already handles ENOSPC (P5).
- Change: Unit tests through the MountSource seam (missing /data, ro flag) plus injected ENOSPC, not container runs.
- Protection that remains: Unchanged.
- Evidence: origin/main src/trader/store/volume.py MountSource; tests/unit/store/test_volume.py; src/trader/execution/ejournal.py:380.

**P19/FN29-C: C1-C2: clock 3 h behind; an NTP step while running** (plan 1490) -> **REMOVE**
- Why: Duplicate of P5 H2 (wall clock behind its last heartbeat, NTP step, the K1 boot clock gate) and of the estimator's step invalidation.
- Change: Drop from Phase 19.
- Protection that remains: P5 H2 and marketdata clock tests.
- Evidence: origin/main tests/hardening/h2/test_power_cut.py docstring; src/trader/marketdata/clock_sync.py; tests/unit/marketdata/test_clock_sync.py.

**P19/FN29-G1: G1: S13** (plan 1491) -> **SIMPLIFY**
- Why: The S13 model tests already exist.
- Change: The FN25 S13 tests plus one integration through the real trigger/arming hook.
- Protection that remains: Unchanged.
- Evidence: origin/main tests/unit/domain/test_resume_model.py.

**P19/FN29-REC: REC1/MIR1: product tape and archive services killed at every write point** (plan 1492) -> **SIMPLIFY**
- Why: Public market data only, no money. The protections are resume at start, the atomic manifest, the atomic day rollover and the gap row (Q12 fixes). Killing at every write point is disproportionate.
- Change: One kill-and-restart test per tool (recorder, mirror) checking resume, no torn file and the gap row.
- Protection that remains: Recorder and mirror crash safety.
- Evidence: Plan Q12 (lines ~1803-1810); origin/main deploy/router/tape_recorder.py, venues.py.

**P19/FN29-DR1: DR-1 timeline measurements** (plan 1494) -> **SIMPLIFY**
- Why: The S12 OutageRecord already records container_start, t_protected and t_recovered for every restart.
- Change: Read the timeline from the OutageRecords of the drill restarts; no separate measurement tool.
- Protection that remains: Same measurement.
- Evidence: origin/main src/trader_domain/outage_model.py (protected_ms, recovered_ms).

**P19/FN29-DR23: DR-2 flush honesty over LAN; DR-3 12 power cuts at chosen moments** (plan 1495-1496) -> **DECIDED**
- USER 2026-11-26 approved the recommended default: One deliberate power cut with a flat PAPER account, plus evidence from the next natural outages (OutageRecord duplicate_orders 0, unprotected 0, sentinel clean); no 12 cuts and no LAN flush rig.
- Why: These are his physical acts on the production router. The NVMe already has a known problem of not returning after a power cut unless unplugged for a full minute (line 75), so twelve deliberate cuts are costly and risky. The software reaction to a lying flush is already proven by P5 H2 test_lying_flush (the D14 sentinel).
- Change: Recommended default: one deliberate cut with a flat PAPER account, plus evidence from the next natural outages (OutageRecord with duplicate_orders 0, unprotected 0, sentinel clean), instead of 12 cuts and the LAN flush rig.
- Protection that remains: D14 durability sentinel, P5 power-cut tests, exchange reconciliation.
- Evidence: Plan line 75; origin/main tests/hardening/h2/test_lying_flush.py.

**P19/FN29-DR4: DR-4 disk missing** (plan 1497) -> **SIMPLIFY**
- Why: The software side is the FN23 DATA_VOLUME_MISSING unit test. The RouterOS side (the start script waits for nvme1, router e-mail) is Phase 20 FN33, and FN35 lists DR-4 again.
- Change: Unit test here; the physical DR-4 runs once, in FN35, and its result is reused.
- Protection that remains: Unchanged.
- Evidence: Plan line 1604 (FN35 runs DR-1..DR-8), line 1651; AGENTS.md (start-trader-vps waits for nvme1).

**P19/FN29-DR5: DR-5 NTP late** (plan 1498) -> **REMOVE**
- Why: The software reaction is proven by the P5 H2 boot clock gate test, and the RouterOS NTP wait is FN33 (Phase 20).
- Change: Drop from Phase 19.
- Protection that remains: P5 K1 boot clock gate; FN33 NTP wait.
- Evidence: origin/main tests/hardening/h2/test_power_cut.py; P17 AMENDMENT 3 FN33 (line 1948) and verification P17-11 (line 1986).

**P19/FN29-DR6: DR-6 UPS** (plan 1499) -> **REMOVE**
- USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. No DR-6 UPS drill.
- Why: Exists only if he buys and connects the UPS (Q13).
- Change: Default: run it only after the UPS is connected, together with FN24-e.
- Protection that remains: See FN24-e.
- Evidence: Plan Q13.

**P19/FN29-DR9: DR-9 closePosition stop while flat / minimal live order, his act on his yes** (plan 1502) -> **OBSOLETE**
- Why: Changed by later decisions: DR-9 runs automatically after GO LIVE at minimum size (AMENDMENT 1 line 1919; Q5 in the user's 2026-10-16 defaults row), and P17 AMENDMENT 2 replaced it with DR-9-V (MV29). It is not a Phase 19 acceptance item.
- Change: Drop from FN29; MV29 and post-GO-LIVE own it.
- Protection that remains: LIVE resting entries stay capped/IOC/FOK until DR-9-V passes.
- Evidence: PLAN.md lines 1919, 1933; readme-answers line 199.

**P19/V19: V19: the gate twice; arm64; container; the mutation list twice; drill_pass_fraction 1.0; Arabic report; his approval** (plan 1504-1505 (mutation rule at 702)) -> **SIMPLIFY**
- Why: The final-train rule allows one serial x86 whole gate and one router run, and passed checks are not replayed (golden rule 8). Full suite runs in leg B only (LEGENDARY-HOME-ROUTER-20261120). Emulated legs are banned. The drills are listed again in FN35, so running them in both places is a replay.
- Change: Run once: one final train (x86 full leg B plus the leg-A subset, one native router run on the same frozen commit). Each task's mutation evidence is recorded once and reused; there are no arm64 or container emulation legs. Each DR runs once and FN35 reuses the result unless its inputs change. Keep drill_pass_fraction 1.0 as phase_gate row 19 evidence, the Arabic report and his approval.
- Protection that remains: All gates, mutants, drills and his approval, each run once.
- Evidence: AGENTS.md FINAL TRAIN and golden rule 8; readme-answers ROUTER-AND-LAPTOP-TOGETHER-20261121, LEGENDARY-HOME-ROUTER-20261120 (1); 'Tests on the router itself, never emulated'; PLAN.md line 1604.

**P19/P19-GATE: Per-task acceptance 'GATE (a), (b), (c)'** (plan 1397, 1408, 1432, 1447, 1460, 1474 (gate definition 690-710)) -> **SIMPLIFY**
- Why: Legs (b) arm64 and (c) container 'under arm64 emulation' contradict the native-router rule. A full gate per task contradicts the final-train rule (each piece gets only its pre-gate and focused legs until the final train).
- Change: Each task: pre-gate plus import-graph focused legs on x86 Docker, plus native router-pytest for timing, store or supervisor tasks. The whole gate runs only in the one final train.
- Protection that remains: Same tests on real hardware; ruff, mypy and architecture checks through the pre-gate.
- Evidence: AGENTS.md PRE-GATE, FINAL TRAIN, 'Testing on the router'; readme-answers LEGENDARY-HOME-ROUTER-20261120.

**P19/P19-PORTAL-RECOVERY: PORTAL-REACT-TS duties of Phase 19: refresh, reconnect and backoff, stale stream ordering, epoch mismatch, retry and idempotency of accepted user actions with no duplicate effects, no persistent service-worker mutation** (plan 2106) -> **SIMPLIFY**
- Why: Keep the no-duplicate-effect rule for accepted user actions (a real race) and the stale/epoch display. Test them once inside the P17 portal suite plus one portal-reconnect case across a core restart in FN29, with no separate campaign. The service-worker rule is already met by C19.
- Added by the skeptic (missed by the draft).

**P19/AR-P-19-VP: AR-P-19 rows VP-05, VP-06, VP-12 (and 'ctl watch' as a Task Scheduler job)** (plan docs/ARCHITECTURE.md:369; docs/README.md:234) -> **OBSOLETE**
- Why: These are retired Windows-laptop probes (Modern Standby, Windows Time, Task Scheduler autostart): DEPLOYMENT_DESKTOP.md:287, 293, 370 and GLOSSARY G-RV-08/09. The product runs on the Linux router only. 'ctl watch' is now the FN26-a supervisor auto-trigger.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P19/FN23-c: fsync EIO/ENOSPC or SQLite IOERR on core.db: log, exit 75, never retry | KEEP | After a failed fsync the page-cache state is unknown, and a retry can report a lost write as durable. This is a real durability rule and is not on main: a DB write failure only raises SinkFailureError DB_WRITE_FAILED. |
| P19/FN23-d: Static rules: no fsync retry, no *-wal/*-shm names outside database_file, atomic writes on | KEEP | Cheap AST/grep scans with no runtime cost. They guard real durability failures (deleting a WAL loses committed rows; a torn state file after a power cut; an fsync retry). They are development checks, not runtime self-distrust. |
| P19/FN23-e: FN23 mutations | KEEP | One mutant per change matches the baseline ('each change gets a causal control and one mutant'). |
| P19/FN24-a: Heartbeat record every runtime.heartbeat.interval_s, atomic | ALREADY_DONE | origin/main src/trader/sys/service/app.py:55,274 (HEARTBEAT_NAME core.alive); src/trader/sys/power/heartbeat.py (7277d62d98, 4388a22304); src/trader/config/keys.py:667 runtime.heartbeat.interval_s. |
| P19/FN25-S12: S12 OutageRecord written to core.db and the outbox (recovery-done e-mail) | KEEP | Useful honest record of each outage plus a notice to him. The pure model is already on main; only the producer is missing. |
| P19/FN25-S13a: Arming survives only a gap of 120 s or less; a reloaded trigger fires only on a fresh fals | KEEP | Real money protection: a stale arming, or a level already crossed, must not fire after an outage. The model is already on main. |
| P19/FN25-CRASH: CRASH_LOOP (more than 10 crashes in 1 h) is ENGINE_FAULT (HUMAN) | KEEP | Real: a crash loop must never auto-resume LIVE. The supervisor's CRASH_LOOP state and the model mapping exist; the latched trip does not. |
| P19/FN25-T1: Tests: predicate truth table, HUMAN-only trips block, crossed invalidation, already-beyond | ALREADY_DONE | origin/main tests/unit/domain/test_resume_model.py (88f60dc839, 1861e5d5a9, ebffb577e6). |
| P19/FN25-T2: Test: a forged lva_ fails its hash | ALREADY_DONE | origin/main tests/unit/control/test_authority.py:475 test_a_forged_or_edited_lva_record_fails_its_hash. |
| P19/FN25-M: FN25 mutations: resume while recon DIRTY; S13 skipped; CRASH_LOOP resumed by SYSTEM | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): The code that consumes the predicate at S14 is new Phase 19 code. A mutant 'S14 resumes LIVE while P5 live_resumes is false (recon DIRTY)' is Phase 19's own causal mutant (the baseline asks for one mutant per change), not a replay of P5's predicate mutants. Kee |
| P19/FN26-a: Supervisor auto-trigger `core --emergency STOP` (C-16, HO19-01) | KEEP | Real money protection: a position whose stop is not verified while core crash-loops or cannot reach S7. Not on main; `core --emergency` and the heartbeat non_flat / last_protect_verified_ns fields exist from P5. |
| P19/FN26-b: PID 1 exits when the supervisor dies, so RouterOS restarts the container | ALREADY_DONE | origin/main deploy/router/entrypoint.sh ~lines 724-766 ('supervisor ended on its own ... stopping the container', exit_code=1); since image 0.1.2 f3d76a2109, current 7f3aada9eb. |
| P19/FN27-c: Snapshots: VACUUM INTO on a read connection every 6 h, daily 00:30, before activation/migr | KEEP | Real durability: a restore point for disk corruption, which the restore path and the FN32 off-router export depend on. |
| P19/FN27-d: Retention 4/14/8/5 with a 50 GiB cap, never the newest of a kind | ALREADY_DONE | origin/main src/trader_domain/backup_model.py (d72dbbf1fd); tests/unit/domain/test_backup_model.py. |
| P19/FN27-h: FN27 mutations: COMPLETE written first; restore while core runs; snapshot without quick_ch | KEEP | One mutant per real protection. |
| P19/FN28-b: The same table in the recovery and daily e-mails (C19) | KEEP | His offline copy when the router is dead (C19 replaced a service worker with this). |
| P19/FN28-c: External heartbeat GET every 60 s only while RUNNING/DEGRADED with every position VERIFIED | KEEP | The only way he learns that power or internet is down. readme-answers treats this independent path as mandatory, needing configuration and verification. |
| P19/FN28-d: FN28 tests: view goldens, e-mail contains the table, no ping while a position is unverifie | KEEP | Small, behaviour-level tests. |
| P19/FN29-K6K9: K6, K9 (FN26) | KEEP | These are the FN26 tests; keep a single copy. |
| P19/FN29-DR7: DR-7 restore | KEEP | AR-P-19 requires a DB restore drill for phase acceptance. |
| P19/FN29-DR8: DR-8 brain container stop | KEEP | Proves the AI-health rule on the real router: with no healthy external brain, risk-increasing entries are blocked while protection continues. |
| P19/FN29-ACC: Global acceptance per case: duplicate_orders 0; unprotected_after_recovery 0; no entry bef | KEEP | These are the real exit keys (the same as P5 E19). |
| P19/FN23-SQLITE-GRADE: FN23 records the SQLite version and grade (RD-Q-58) | ALREADY_DONE | Added by the skeptic (missed by the draft). |
| P19/AR-P-19-NETCUT: AR-P-19 acceptance 'network cut' is not mapped to any FN29 case | KEEP | Added by the skeptic (missed by the draft). |
| P19/FN25-STUCK-SAFE: FN25 wiring counts the release STUCK_SAFE state as a HUMAN-only trip | KEEP | Added by the skeptic (missed by the draft). |
| P19/P19-COMPONENT-EXIT: COMPONENT-PHASE-EXIT checklist for Phase 19 | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (for the phase owner; none blocks approval)

- S13 plans (FN25-S13b): after a restart, should all pre-restart plans be invalidated once the gap is over 120 s, with the brains re-planning (recommended; drops the REST kline gap check), or should plans be kept through gaps up to 900 s using the kline invalidation check as the plan says?
- Physical drills DR-2/DR-3: should the 12 deliberate power cuts and the LAN flush-honesty rig be replaced by one deliberate cut with a flat PAPER account plus OutageRecord evidence from the next natural outages (recommended, given the NVMe latch problem)?
- UPS (Q13): is a UPS bought or planned? Default: build NTC.ON_BATTERY (FN24-e) and DR-6 only after it is connected by USB.
- Recorder uid: AUTOSTART-SERVICES-20261123 runs the recorder and mirrors as trader 1000. Is the plan's separate uid 1006 (C26/C36, adopt-tape) dropped for good? Default: yes, stay with AUTOSTART; trader 1000 already has no key and no core.sock.
- Coordination with Codex on PR 216 (not a user choice): confirm that Phase 5 wires RecoveryConfig.clock_skew_now to the ClockOffsetEstimator and that P5's live_resumes is the single resume predicate, so Phase 19 consumes it and resume_model.evaluate_resume never becomes a second gate.

## Phase 18: security hardening (plan lines 1262-1379)

Phase 18 (PLAN.md 1262-1377) hardens a router-only Linux product: it covers secret sinks, exchange key permissions, portal attacks and TLS, container isolation (seccomp, noexec, uids), supply chain, prompt injection, audit and archive integrity, and RouterOS hygiene. None of its items is an in-process self-tamper fence, and most protect real risks on the KEEP list, so most stay. A good part is already on origin/main. That covers the FN15 scanner and its canaries, the prompt guard, the key-permission truth table, the sbox portal-leaf signer, the setpriv/dumpable/core-0 service hardening, hash-locked installs and CLI tree-digest pins. The safe-box amendment moved the key poll, key rotation and the CA into sbox. Lane D verification removed the 90-day key-expiry basis, and the AUTOSTART decision keeps the recorder running as trader. The main simplifications: no second core copy of what sbox SI6 already does, no custom seccomp assembler, an incremental daily audit verify from the last anchor, a smaller threat table, and V18 run once (one x86 whole gate plus one native router run, each mutation once on x86) instead of 'twice' and arm64 emulation.

Final verdicts: ALREADY_DONE 6, DECIDED 1, KEEP 27, OBSOLETE 4, SIMPLIFY 11

### Items that change the plan (approved)

**P18/FN16-b: Re-read apiRestrictions every 900 s; a flip voids the live authorization (lva_) and blocks entries while protection continues; per-venue key gate; 'mid-LIVE flip ignored' mutant** (plan 1288, 1293, 1297, AMENDMENT 2 1931, AMENDMENT 3 1940) -> **SIMPLIFY**
- Why: AMENDMENT 3 says the key-gate facts come from sbox. Phase 6 SI6 already built that book: 900 s cadence, ON blocks every venue, UNKNOWN blocks that venue, a fingerprint change blocks until account.approve, GO LIVE needs a fresh OFF read, and Kraken uses v3/check. On main the core's apiRestrictions read is display only. A second core-side poll would duplicate it.
- Change: Cut the core-side poll and lva_ voiding from FN16. FN16 only checks the sbox permission states end to end: one real flip through FakeBinance and the sim PERMISSION_FLIP fault blocks entries while protection keeps running, plus the mid-LIVE-flip mutant. The Binance apiRestrictions read is not yet admitted in sbox guard/shell.py; that wiring remains Phase 6 debt and must be done there.
- Protection that remains: A permission flip still blocks entries within one cadence, protection keeps running, GO LIVE still needs a fresh OFF read, and the per-venue gates stay.
- Evidence: origin/main src/trader_safebox/consent/permissions.py lines 1-60 (NORMAL_NS 900 s, fingerprint baseline, Kraken 6.D); src/trader/adapters/binance/recon_reads.py:1100 ('core's copy is a display'); src/trader_safebox/guard/shell.py:191 ('not admitted yet'); src/trader/adapters/sim/exchange.py:102 (PERMISSION_FLIP).

**P18/FN16-c: Key rotation via `trader-vault key generate binance` plus set-id; a fingerprint change voids lva_** (plan 1294) -> **SIMPLIFY**
- Why: After SI9 the venue keys live in the safe box (AMENDMENT 3, Q-SI3-1/A3), so a core-side root wrapper is the wrong place. The sbox book already blocks a venue whose fingerprint differs from his baseline until account.approve.
- Change: Drop the core `trader-vault key generate binance` wrapper from FN16. Rotation is the safe-box key flow, which prints only the public half. FN16 adds only a test that a new fingerprint blocks entries until his approval.
- Protection that remains: Rotation creates a new pair whose private half never leaves the vault, and a changed key cannot trade without his approval.
- Evidence: PLAN.md AMENDMENT 3 lines 1936-1946; origin/main src/trader_safebox/consent/permissions.py docstring ('a fingerprint that differs from his baseline blocks that venue until account.approve').

**P18/FN16-d: Key-age countdown from createTime; read the official docs for an expiry field and wire it** (plan 1295, 1296, 1298; Q18 1830-1832) -> **OBSOLETE**
- Why: Lane D verification CONTRADICTED the 90-day expiry: none has been documented since 2023. It also found no expiry field in apiRestrictions; createTime is the only time field. sbox pins the key's IP allow-list to the relay (RELAY_IPS), and lane D notes an allow-listed key is not deleted for inactivity. Nothing is left for a countdown to count.
- Change: Remove the countdown and the documentation-read step; the read is already settled. Show createTime only as the key's age. Key-health notices come from the sbox permission states: ON, UNKNOWN, KEY_REJECTED after 3,600 s. Keep the FN34 key-creation step where he confirms on his API page that the key holds the futures permission and shows no validity date.
- Protection that remains: A rejected, missing or changed key is still alerted and blocks entries.
- Evidence: PLAN.md lane D lines 1977-1982 and review corrections 2033-2035; origin/main src/trader_safebox/consent/permissions.py (RELAY_IPS, KEY_REJECTED_NS).

**P18/FN17-a: Full verb x peer matrix on a real socketpair (every 4.4 verb; trader 1000 and ai-* have zero verbs; deploy has only the six stop/freeze/status verbs); 'verb widened' and 'peer widened' mutants** (plan 1303, 1309; AMENDMENT 2 1931; AMENDMENT 3 1941) -> **SIMPLIFY**
- Why: This tests authorization between real uids (OS isolation and least privilege), not the program distrusting itself. It is cheap, and it is the only proof that AI uids cannot reach core verbs.
- Change: Keep, using the AMENDMENT 3 matrix (core.sock drops venue.key.*, venue.account.confirm_change, venue.disconnect and venue.trading.set ON). Reuse the existing sbox peer tests rather than duplicating them. Run the matrix natively on the router test container.
- Protection that remains: All of it.
- Evidence: origin/main tests/safebox/gate/test_peers.py and test_verbs.py (sbox side exists); there is no core AdminApi peer-matrix test yet.
- SKEPTIC CORRECTION (KEEP -> SIMPLIFY): The draft's evidence is wrong: a core peer-matrix test is already on main. tests/unit/service/test_admin_wire.py:106-129 has test_the_peer_matrix_is_exact (every verb {0,1002}; LIVE_STOP and EMERGENCY_STOP also 1003), a check that 1000 is never admitted (uids 0, 1000-1004, 1010, 65534), and a check that the deploy uid only stops. tests/unit/service/test_admin_api.py:119 refuses a peer outside the matrix before any port. The exact-table test already kills the 'verb widened' and 'peer widened' mutants. Simplify: reuse these tests and add only the new P17/4.4 verbs to the exact table as they land. Add one plain real-socketpair SO_PEERCRED check run natively. The existing tests/unit/service/test_admin_native.py is unregistered and UNEXECUTED (its own docstring says so); replace it with a plain test rather than reviving its heavy witness. The protection stays: an exact pinned matrix plus the kernel's peer-credential check.

**P18/FN17-c: XSS and bidi corpus rendered on every page that shows untrusted text; bidi and zero-width characters stripped** (plan 1307, 1308) -> **SIMPLIFY**
- Why: The full portal escapes text by construction: React text nodes, no raw HTML, no inline script, an exact CSP (Law 8, PORTAL-REACT-TS). Rendering the corpus on every page repeats one guarantee many times.
- Change: Cut the per-page corpus rendering. Keep: (1) a static check that refuses dangerouslySetInnerHTML, innerHTML and unsafe-eval in the portal source; (2) the corpus run once through the shared component(s) that render untrusted text; (3) an exact-CSP header test; (4) server-side bidi and zero-width stripping with its corpus test.
- Protection that remains: No script injection or Arabic bidi spoofing from untrusted text; CSP stays exact.
- Evidence: PLAN.md Law 8 lines 672-678; AMENDMENT PORTAL-REACT-TS lines 2104, 2106.

**P18/FN17-e: ECDSA P-256 root CA created by the trader-vps supervisor and kept in /etc/trader/ca or /data/state/ca** (plan 1301; C21 416) -> **OBSOLETE**
- Why: AMENDMENT 3 (PC2-08) replaced it: the CA is generated inside sbox at SI9 with nameConstraints, the old trader-vps CA files are shredded, and the supervisor must never re-create a CA.
- Change: Remove CA issuance from FN17. Keep the AMENDMENT 3 mutant 'supervisor re-creates a CA in trader-vps' as a cheap check.
- Protection that remains: The CA key stays in the safe box.
- Evidence: PLAN.md AMENDMENT 3 line 1942.

**P18/FN18-b: seccomp deny-list (svc and ai profiles, aarch64 and x86_64) via --seccomp-filter; Q15: a CLI that fails its canary under the filter stays DISABLED** (plan 1316, 1320, 1321, 1325; Q15 1820) -> **SIMPLIFY**
- Why: Kernel attack-surface reduction for third-party AI CLIs and runners that read untrusted text is real OS isolation. The heavy part is the fallback: a home-made BPF assembler, scripts/seccomp_asm.py, with golden bytes. It is only needed if trixie lacks enosys, and trixie's util-linux 2.41 is expected to include both enosys and setpriv --seccomp-filter.
- Change: Cut scripts/seccomp_asm.py and its golden-byte tests. Generate the filters with util-linux enosys at image build and add one build check that the tool exists. If it is missing, stop and report instead of writing an assembler (measure first). Keep both profiles, the deny-list as written, and Q15.
- Protection that remains: Same syscall deny-list for every service and AI process. A failing CLI stays disabled and the filter is never widened silently.
- Evidence: origin/main deploy/router/supervisor.py has no seccomp yet; PLAN.md Q15 1820-1821; P17-32 2020.

**P18/FN18-e: uid 1006 tape: recorder and archive sync moved off trader 1000 (C36 resolution, with FN26 adoption and C-S6)** (plan 1323; C36 468; uid table 437, 493) -> **OBSOLETE**
- Why: The later user decision AUTOSTART-SERVICES-20261123 keeps the recorder and history mirrors starting on every container start as the trader user through the image entrypoint, and that is deployed. They handle public data only, hold no key, and already run apart from core (uid 1001).
- Change: Drop uid 1006 and the tape part of FN18; the C-S6 adoption step is in Phase 19 FN26. Keep the recorder as trader 1000 per AUTOSTART.
- Protection that remains: Core data stays out of the recorder's uid, and the recorder holds no secrets.
- Evidence: readme-answers AUTOSTART-SERVICES-20261123; origin/main deploy/router/autostart-services.sh (as_trader, umask 077).

**P18/FN18-g: Retire the E18 tool.sock server and its tests (C27); mutant 'tool.sock left listening'** (plan 1318, 1327; C27 439) -> **SIMPLIFY**
- Why: origin/main has no tool.sock server, only a comment, so there may be nothing to remove when FN18 starts.
- Change: Remove a tool.sock server only if one is on main by then. Otherwise drop the removal step and keep the check that trader 1000 reaches no core socket and nothing listens on tool.sock.
- Protection that remains: trader 1000 ends with zero socket access.
- Evidence: origin/main: tool.sock appears only in src/trader/config/keys.py:171 (comment); there is no server file.

**P18/FN19-a: --require-hashes --only-binary=:all: --no-deps everywhere, including any recorder venv; SI package path automatic outside the safe box (AMENDMENT 3)** (plan 1331, 1333; AMENDMENT 3 1944) -> **SIMPLIFY**
- Why: This is already in force for the lock files, the image, the trader and brain releases and the gate runner. The trader-vps public recorder/history environment (websockets) still needs it.
- Change: Cut it to the remaining piece: put the standalone recorder/history worker environment on trader-vps under a hash-locked file installed the same way.
- Protection that remains: Every installed Python package is pinned by hash.
- Evidence: origin/main scripts/lock.py:157 (GLOBAL_OPTIONS); deploy/router/Dockerfile:114; deploy/router/trader_release.py:676; deploy/router/brain_release.py:1023; readme-answers PUBLIC-RECORDER-RAW-CLOCK-20261124 (recorder env has websockets 17.2).

**P18/FN21-b: Daily self-verify job at 00:30 UTC; verification time bounded for 365 days** (plan 1357, 1360) -> **SIMPLIFY**
- Why: The baseline says to use verified checkpoints, not whole-history replays. Re-verifying the whole chain every night grows without bound on the router. Incremental verification (verify_new) already exists.
- Change: Cut the nightly full-chain replay and the 365-day acceptance bound. The daily job verifies only the rows since the last verified anchor or checkpoint. A full verify runs only on `audit verify` (his request) or after a restore, and its time is measured on the router once.
- Protection that remains: Every new row is verified daily against the chain and anchor, and a full verify is still available on demand.
- Evidence: simplification-baseline.md 'Verified checkpoints instead of whole-history replays'; origin/main src/trader/store/audit_db.py:222 verify_new.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The draft's form loses a real KEEP protection. SIMPLIFY-SELF-TAMPER-FENCES (2) keeps 'durable commit and on-disk verification'. Incremental verify_new (audit_db.py:222-257) only chains new rows to the last head. It never re-reads old rows, so bit-flips, deletions or reorders of months-old rows would go unseen. Startup full verify (audit_db.py:357) is itself due to become checkpointed (SPEEDUP-PATH (d), WAVE-B). Safer simplification: the daily 00:30 job verifies new rows against the anchor, and a full-chain verify still runs periodically off the trading path, at night, under the existing key sec.audit.full_verify_interval_h (default 24, keys.py:444, SC 9.1). It also runs on demand and after a restore. Cut the formal '365-day bound' acceptance and measure the full verify once on the router at real size. Only if that is too slow, switch to a rolling slice so every row is still re-checked within N days.

**P18/FN21-f: BT6 applies the LA-1 rules (LastModified, pruning) in product form** (plan 1365) -> **SIMPLIFY**
- Why: A reviewed history worker now runs on the router daily at full speed (HISTORY-DAILY-FULLSPEED-20261125 superseded the night-only and 1 MB/s policy). A second product copy of the same sync would duplicate it.
- Change: Cut the separate product reimplementation. Apply the LA-1 rules (re-fetch by LastModified, prune daily files only after the monthly file verifies) to the deployed worker, at its daily full-speed schedule.
- Protection that remains: Archive files are re-fetched when changed, and old files are pruned only after the replacement verifies.
- Evidence: origin/main scripts/public_market_history.py; readme-answers HISTORY-DAILY-FULLSPEED-20261125.

**P18/FN22-b: Egress address-lists for trader-vps (Binance, data.binance.vision, the S3 host, smtp.gmail.com, DNS) and container check C-S7 (an off-list host fails)** (plan 1372, 1374; AMENDMENT 2 1932) -> **DECIDED**
- USER 2026-11-26 approved the recommended default: trader-sbox gets a strict host allow-list generated from src/trader_safebox/data/egress.toml, checked by C-S7; trader-vps gets a port-only list (tcp/443, DNS, NTP); smtp.gmail.com is dropped from trader-vps because mail moved to sbox.
- Why: The list as written no longer matches the architecture. Mail moved into sbox (AMENDMENT 3). Signed venue traffic goes through the sbox relay, which has its own egress list. trader-vps now records public data 24/7 from Binance, Bybit, OKX, Kraken, Deribit and S3 (MORE-MARKET-DATA, LIQUIDATIONS-FOUR-VENUES). Any list is his RouterOS act.
- Change: Recommended default: a RouterOS egress allow-list only for trader-sbox, generated from src/trader_safebox/data/egress.toml, with C-S7 checking that container. No allow-list for trader-vps, which holds no trading key after SI9 and reaches many changing public hosts.
- Protection that remains: The container that holds keys and the mail identity can reach only its allowed hosts.
- Evidence: origin/main src/trader_safebox/data/egress.toml; PLAN.md AMENDMENT 3 1938, 1940; readme-answers MORE-MARKET-DATA-20261124, LIQUIDATIONS-FOUR-VENUES-20261125.
- SKEPTIC CORRECTION (NEEDS_USER -> NEEDS_USER): NEEDS_USER is right, since it is his RouterOS act and the architecture changed. But the recommended default weakens OS-level isolation. With no list for trader-vps, the container running core, the portal and the vault key env (entrypoint.sh:74-76) could reach any host on any port: today the router only drops container-to-LAN. Safer default, recommended: trader-sbox gets a strict host allow-list generated from src/trader_safebox/data/egress.toml, checked by C-S7. trader-vps gets a port-only list (tcp/443, DNS, NTP), which is robust to S3/CDN IP churn for the many public-data hosts. smtp.gmail.com is dropped from trader-vps because mail moved to sbox.

**P18/FN22-c: tests/security/test_threat_model.py: an actor x asset table mapping to check ids, where a row without a check is RED; threat rows T-MV-01..19** (plan 1373, 1376; AMENDMENT 2 1932) -> **SIMPLIFY**
- Why: A full actor x asset matrix enforced by pytest is a heavy meta-check that adds no protection of its own on a single-user home router. The value is in knowing which check covers each real asset.
- Change: Cut the exhaustive actor x asset matrix and the separate T-MV-01..19 rows. Keep one short table, one row per real asset (exchange keys and the vault, money and positions, portal control, durable data, AI provider accounts, router admin), each naming its covering check id. Keep a small test that each named check id exists.
- Protection that remains: Every real asset still maps to a check, and a missing check id is still RED.
- Evidence: LEGENDARY-HOME-ROUTER-20261120 (proportionate protection); simplification-baseline.md 'over-heavy acceptance items'.

**P18/V18: V18 verifier: the gate twice; arm64; container; the MS list twice; the threat-model table complete; his Arabic report; his approval closes Phase 18** (plan 1376, 1377) -> **SIMPLIFY**
- Why: FINAL TRAIN and the reuse rules forbid replaying a passed check with no changed input. LEGENDARY-HOME-ROUTER runs the full suite in leg B only, plus a leg-A subset. ROUTER-AND-LAPTOP-TOGETHER runs the x86 gate and the router run on the same frozen commit. SPEEDUP-13 #4 runs mutations on x86. Emulated arm64 is forbidden.
- Change: Cut 'the gate twice' to ONE whole x86 gate (full leg B, leg-A subset, tools) plus ONE native router run on the phase's dedicated test container, started together on the same frozen commit with receipts. Cut 'arm64; container' under emulation and replace it with the native container checks (C-S*, C-SB3 seccomp, noexec, peer matrix, canary sweep). Cut 'MS list twice' to each mutation once on x86, with router-specific mutants (MS-13, MS-14, sbox without filter) once natively. The threat table is the FN22-c form.
- Protection that remains: Every mutant must still be killed. Native target-hardware acceptance, the Arabic report and his approval to close Phase 18 all stay.
- Evidence: AGENTS.md FINAL TRAIN, TEST CAPACITY and 'Testing on the router ... never emulated'; readme-answers LEGENDARY-HOME-ROUTER-20261120, ROUTER-AND-LAPTOP-TOGETHER-20261121, SPEEDUP-13 item 4, ROUTER-PHASE-DEDICATED-TARGETS-20261124.

**P18/P18-GATES: Per-task acceptance 'GATE (a), (b), (c)' for FN15-FN22 (b = arm64, c = container under arm64 emulation with --pull=never)** (plan 1285, 1298, 1311, 1328, 1339, 1354, 1368 (legs defined at 692-702)) -> **OBSOLETE**
- Why: Arm64 emulation on the laptop is forbidden; target tests run natively through linux_gate router-pytest on the dedicated test containers. FINAL TRAIN gives each piece only its pre-gate and focused import-graph legs; the whole gate runs once (V18).
- Change: Each FN gets the pre-gate plus focused x86 leg B (and the leg-A subset where encoding or file I/O is touched), plus native router legs only for router-specific checks (seccomp, noexec, /proc, sockets, TLS renewal). No whole gate per task.
- Protection that remains: Every task is still qualified by its affected tests on x86 and, where it matters, on the real arm64 router.
- Evidence: AGENTS.md 'Testing on the router (never emulated)', FINAL TRAIN, PRE-GATE; readme-answers ROUTER-PHASE-DEDICATED-TARGETS-20261124.

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P18/FN15-a: Secret-shape sink scanner (sink_scanner.py) and the FN15 and multi-venue canaries | ALREADY_DONE | origin/main src/trader/obs/sink_scanner.py and tests/security/test_secret_sinks.py (commits c1ca310ba4, 85f4e62683, ffd2eccc4c). .cache/p18-secret-sinks/current-input-native.json says: scanner only, no sink wiring, prompt guard, DB or bundle work. |
| P18/FN15-b: Wire the scanner at every outbound sink; plant and search canaries; container check C-S1 | KEEP | Secrets are on the KEEP list. The vault key really does arrive through the container env (entrypoint.sh reads and unsets TRADER_VAULT_KEY), so searching /proc/*/environ, cmdline, logs, journals, db bytes, portal JSON/SSE, e-mails, brain.sock frames, faulthandler output and bundles covers real leak p |
| P18/FN15-c: Core-side prompt guard (SECRET_IN_PROMPT, PROMPT_REFUSED) | ALREADY_DONE | origin/main src/trader/agent/brain/runtime.py:1991-1998; src/trader/sys/service/brain.py:521 (prompt_guard=looks_like_secret); src/trader_harness/supervisor/runner.py:122-126. |
| P18/FN15-d: Packs carry account data only as fractions and R; an absolute balance is refused (MS-04) | KEEP | This is the user's RD-Q-21 privacy decision: external providers see no absolute equity, while the local model may. On main only the key privacy.external_absolute_values exists. pack.py does not enforce it. |
| P18/FN15-e: FN15 mutations MS-01 (scanner removed), MS-02 (unmasked key id in the portal), MS-03 (repr | KEEP | Cheap kill checks of a real secrets protection. |
| P18/FN16-a: Key-permission truth table: flag x model; withdrawals and internal transfer FAIL under eve | ALREADY_DONE | origin/main src/trader/admin/ctl/preflight/checks.py, _stances/_STANCES around lines 1355-1415 and the docstring at lines 43-60; tests/unit/ctl/test_key_model_checks.py lines 11-12. |
| P18/FN17-b: Portal attacks: DNS rebinding (foreign Host), clickjacking (frame-ancestors), cross-origin | KEEP | The portal is the human control surface: STOP, manual orders, closing positions. These are cheap request-level tests of real browser attack paths, and PORTAL-REACT-TS asks P18 to qualify them. |
| P18/FN17-d: Portal TLS leaf signed by the safe-box CA (sbox tls.portal_leaf verb, notAfter watch) | ALREADY_DONE | origin/main src/trader_safebox/gate/portal.py; src/trader_safebox/data/peers.toml:70; src/trader_safebox/sbx.py:364; src/trader_safebox/ledger.py:78-79. |
| P18/FN17-f: trader-vps leaf renewal client (new P-256 key and CSR 30 days before expiry, atomic swap,  | KEEP | The portal needs TLS from the phone and laptop. Q10 chose the private CA. This is the small remaining piece after the move to sbox. |
| P18/FN18-a: Non-root services under setpriv --no-new-privs with empty bounding/inheritable/ambient set | ALREADY_DONE | origin/main deploy/router/supervisor.py:296-315 (setpriv args), 892 (umask 0o077), 1778-1780 (RLIMIT_CORE, PR_SET_DUMPABLE). |
| P18/FN18-c: AMENDMENT 3: seccomp (svc profile) on the trader-sbox supervisor table; uid coverage 1007, | KEEP | sbox holds the venue keys and the mail identity, so OS isolation of that container matters most. |
| P18/FN18-d: uids 1004 scout and 1005 lab created | KEEP | Separate uids per service is OS isolation, which the baseline keeps. Lab jobs and SIMULATION, and the scout warm-up, are separate workloads from core (uid 1001). The cost is a supervisor row each. |
| P18/FN18-f: Writable homes mounted rw,noexec (his RouterOS step); C-S5: an ai uid cannot exec a file i | KEEP | This stops third-party CLIs from writing and running new binaries: real OS isolation, and cheap. |
| P18/FN18-h: Container checks C-S3 (NoNewPrivs 1, CapBnd 0, CapEff 0), C-S4 (unshare, mount, bpf and io | KEEP | These are cheap /proc and syscall probes that show the isolation is really applied on the target kernel. |
| P18/FN19-b: pip freeze of every venv equals its lock (tests/unit/deploy/test_freeze_equals_lock.py) | KEEP | It is a cheap check that catches supply-chain drift. |
| P18/FN19-c: cli-install refuses a wrong hash; runners refuse tree-digest drift | ALREADY_DONE | origin/main deploy/router/brain_root_policy.py:1381-1386; deploy/router/brain_startup.py:616-633; deploy/router/README.md (HELD on unqualified CLI pins). |
| P18/FN19-d: deps/ai-tools.lock: Grok npm integrity and Ollama weights sha256 made MANDATORY; mutants ' | KEEP | Third-party AI code and model weights run on the router; Grok stays a provider (Phase 8 decision). |
| P18/FN19-e: Knowledge-card batches pinned by sha256 in the bundle (used by FN20); nothing auto-updates | KEEP | These are cheap provenance pins. The dpkg manifest is Q11's chosen default: a recorded package list and a reviewed diff on rebuild. |
| P18/FN19-f: PORTAL-REACT-TS: P18 qualifies the frontend build dependency surface (pinned Node tooling, | KEEP | The React decision adds a new supply-chain input, and P18 is where it is qualified. |
| P18/FN20-a: One prompt-injection corpus (about 120 items); properties P1-P5 as gates; P6 real-model mo | KEEP | The brains read untrusted external text (news, cards), and the bot trades real money. These deterministic properties with fake CLIs are external-data validation and are cheap. |
| P18/FN20-b: Card loader lint (refuses URLs, code fences, control and bidi characters; flags phrases ad | KEEP | AI-written cards come back into prompts, so this validates content at its boundary. |
| P18/FN20-c: Authority resolution (SH16): core resolves authority_ref in ArmingBook/PlanBook and applie | KEEP | An AI intent must not widen its own scope. This is validation of AI output (external data), not self-distrust. Part of it is on main: the risk evaluate authority check and the guard's REGISTERED_KIND match. |
| P18/FN21-a: `trader-ctl audit verify` plus root wrapper; tamper matrix (bit flip, delete, insert, reor | KEEP | On-disk verification of the durable record is on the KEEP list. The chain, the per-database anchor and the audit.verify verb already exist; the command, wrapper and tamper tests remain. |
| P18/FN21-c: CHAIN_ANCHOR stdout line and the daily e-mail anchor block (FN12 template) | KEEP | An off-box anchor is the only thing that catches a consistently re-chained day, and it costs one line in an existing daily e-mail. |
| P18/FN21-d: BT5 re-verifies every zip against a FRESH .CHECKSUM; exactly one member with the expected  | KEEP | This validates external archive data and blocks zip bombs and path traversal. The deployed history worker already checks the fresh .CHECKSUM; the product importer should reuse that. |
| P18/FN21-e: Every backtest records the dataset manifest hash | KEEP | It is cheap, and it makes backtests reproducible and honest. |
| P18/FN21-g: Tape days sha256-journaled | KEEP | It is cheap integrity of recorded data, used by backtests and by the daily archive comparison (AGGTRADES-LIVE-STREAM). |
| P18/FN22-a: hygiene.rsc labelled blocks: envs printed only with proplist=list,key; encrypted backups;  | KEEP | It is a user-run script that closes real router-side exposure (admin access, secrets in exports and backups). The vault key travels in the container env. |
| P18/FN22-d: WAN negative checks as a user-run list | KEEP | It is a cheap check that nothing on the router or containers is exposed to the internet. |
| P18/FN22-e: User-run canary probes with a THROWAWAY env: V1 (nothing on nvme1), V2 (/export with and w | KEEP | The vault key (TRADER_VAULT_KEY) really is delivered through the RouterOS container env, so whether RouterOS writes env values into exports, history or logs is a real secret-exposure question. The probes cost him a few minutes and never use the real key. |
| P18/FN15-f: Registered-value Masker wired at every sink beside the pattern scanner (bare short venue s | KEEP | Added by the skeptic (missed by the draft). |
| P18/FN18-image: FN18 builds image 0.2.2; needs B12 rollout (brains on brain.sock) | KEEP | Added by the skeptic (missed by the draft). |
| P18/FN18-C-S4-positive: C-S4 positive control: the core gate passes under the svc filter | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (for the phase owner; none blocks approval)

- FN22-b: should the RouterOS egress allow-list apply only to trader-sbox, generated from src/trader_safebox/data/egress.toml (recommended), rather than to trader-vps as the plan wrote? trader-vps now records public data from many venues and, after SI9, sends neither mail nor signed requests.
- Law 5 (PLAN.md 660) says the vault key is typed at the /container/shell hidden prompts, but origin/main entrypoint.sh reads TRADER_VAULT_KEY from the container env. This is why FN22-e (the V1/V2/V6 probes) and the env part of FN15-b stay. Should Law 5's wording follow the implementation, or the implementation follow Law 5?
- FN18-g: whether a tool.sock server ever reaches main depends on how Codex's Phase 5 E18 closes. If none lands, FN18 keeps only the 'trader 1000 reaches no socket' check.
- FN16-b: the Binance apiRestrictions read is still 'not admitted yet' in src/trader_safebox/guard/shell.py:191. It must be wired in Phase 6 (sbox) before FN16 can check the flip end to end. That is Codex's Phase 6 item, not new Phase 18 code.

## Phase 17: the portal (plan lines 755-1261)

Phase 17 (PLAN.md 755-1261) builds the portal: an L0 display contract (FN0), Core read verbs (FN1), the shell, security and SSE (FN2), the account, authority, market, manual-order, brains, opportunities, learning, lab, notification, system and phone pages (FN3-FN14), and the V17 exit. Much of it is already delivered or has moved. FN0's L0 kernel, code catalogue, notify/guard view types and 34 verb pins are on origin/main. GO LIVE, ceiling edits, HUMAN-only resumes and START moved to the safe-box page (P5 AMENDMENT 5, P17 AMENDMENT 3, SI C14/C15). FN12's SMTP sender is built inside the safe box (src/trader_safebox/mail). Headers, Host/Origin/CSRF checks and pairing are being built by L12 on Phase 6 PR 217. The plan text has no explicit in-process self-tamper fence, but the PR 217 code it would reuse does (for example trader_dash/security.py PortalSecurity._check). FN2 must take that code with those checks stripped, not inherit them. The main cuts are on the process side: one full gate per task, emulated arm64/container legs, and V17 running the gate and every mutation twice. These give way to pre-gate plus focused legs, ONE final train (laptop x86 together with the router's own test container), and each mutation run once on x86. Every real protection stays.

Final verdicts: ALREADY_DONE 2, KEEP 18, OBSOLETE 3, REMOVE 1, SIMPLIFY 10

### Items that change the plan (approved)

**P17/FN0-KEYS: FN0 configuration keys (runtime.dash.*, ui.*, exec.manual.*, notify.*), deferred registrations and retirements** (plan 784-823) -> **SIMPLIFY**
- Why: Most keys are not registered yet; only notify.email.enabled, notify.toast/telegram, ui.locale and exec.manual.symbol_lock exist. Part of the table is overtaken. notify.email.to/from and notify.smtp.* now live in the safe box's mail_identity (AMENDMENT 3, PLAN 1938). notify.key_age.* rests on a 90-day Binance expiry that the lane D check found CONTRADICTED. runtime.heartbeat.interval_s is already registered at 5 s by L8.
- Change: Register the runtime.dash.*, ui.* and exec.manual.max_per_min rows as listed, class H, AI reach NEVER. Drop notify.email.to, notify.email.from and notify.smtp.host/port/tls from core configuration. Replace notify.key_age.notice_days/expiry_days with key-health notices (from FN16: permission flip, key rejected or missing) plus an inactivity warning (no signed request for 21 days), worded as his own reminder. Keep the remaining notify.* keys, the retirements, the C30 VOID mark and the registration of runtime.power.gap_detect_s and protect.watch.*. Skip runtime.heartbeat (done).
- Protection that remains: Every new key is HUMAN-only, AI reach NEVER, and no hard-limit default is added.
- Evidence: origin/main src/trader/config/keys.py:549-563, 667 (heartbeat default 5), 2596; deferred.py:115-204; registry.py:287; PLAN 1938 (AMENDMENT 3 FN12), 1977-1979 and 2033-2034 (lane D P17-01).

**P17/FN2-SEC: FN2 headers, request integrity, pairing and devices, container isolation check** (plan 865-890, 916-918) -> **SIMPLIFY**
- Why: These rules are owned and being built by L12 on Phase 6 PR 217: exact CSP and headers, Host 172.31.0.2:8443, allowed_clients, Origin/Sec-Fetch/CSRF checks, pairing lockout and device custody. FN2 should consume them, not build or test them again. That code carries in-process self-tamper checks which the baseline removes, e.g. trader_dash/security.py PortalSecurity._check ('type(self) is not PortalSecurity', '_custody is not _original_custody'), plus similar checks in pairing.py, devices.py and app.py.
- Change: FN2 adopts the L12 portal from PR 217 once Phase 6 merges it, with the self-tamper checks and their donor tests stripped. FN2 only adds what L12 lacks (SSE revoke within 1 s, SECURITY_EVENT on refusal) and does not repeat tests L12 already has. The netns/core.sock isolation check runs natively on the router's test container, not in an emulated container.
- Protection that remains: Every header; Host/Origin/Sec-Fetch/CSRF/JSON-only/no-CORS/client allow-list; pairing code 8 chars, single use, 600 s, hashed, constant-time compare; lockout after 5 failures; __Host- cookie HttpOnly/Secure/SameSite=Strict; device idle 30 days / max 180 days; revoke. All nine FN2 security mutations kept.
- Evidence: origin/claude/p6-portal: src/trader_domain/portal_security.py:98-153, 222-223; src/trader_dash/security.py:125-151; git show of pairing.py/devices.py/app.py ('_original' counts 16/6/27); docs/spec/simplification-baseline.md 'Remove'.

**P17/FN2-SHELL: FN2 shell, file list, asset rules, fonts, safety bar** (plan 858-864, 898-915) -> **SIMPLIFY**
- Why: The plain-JS file list (shell.html, core.js, el.js, ...) and the textContent/innerHTML scans are overtaken by PORTAL-REACT-TS. 'System fonts until Q6' is overtaken by PORTAL-DESIGN-CONTINUITY: bundled local Arabic font (PR 217 ships ArabicSans.woff2 with its OFL licence). The GO LIVE button can no longer press anything on the portal (SI C15).
- Change: Build the shell as React+TS static assets in the selected light design. Asset rule becomes: no dangerouslySetInnerHTML, eval or new Function in source; no inline script/style; a built-bundle scan plus the exact CSP. GO LIVE in the safety bar becomes a link to the safe-box page. Keep the Ctrl K palette without authority verbs, i18n/RTL with bdi numbers, Riyadh time and Latin digits.
- Protection that remains: No third-party URL or CDN; manifest equals files (sha256, size, licence); no password field; no demo dataset; no number without its age.
- Evidence: PLAN 2100-2104, 2114-2116; origin/claude/p6-portal src/trader_dash/static/fonts/{ArabicSans.woff2,OFL.txt}, static/PROVENANCE.json; .cache/si-design/PLAN.md:219-223 (C15).

**P17/FN4-GOLIVE: FN4 GO LIVE page with the press, package hash, runtime.golive.package_max_age_s, its tests and mutations** (plan 959-966, 983-984, 990 (9th line / press without hash / GO LIVE from uid 1000)) -> **OBSOLETE**
- Why: The press moved to the safe-box page served by sbweb (P5 AMENDMENT 5, P17 AMENDMENT 3, SI C15). live.go was removed from core.sock. Core's display copy of the eight-line package, with the phase lock and press_blockers, is already on main.
- Change: The portal shows the package read-only (with the FV switch matrix) and a link to the safe-box page. Drop the press verb, the new runtime.golive key, the hash-freshness tests and the three press mutations from P17; the eight-line parity lives in P5 golive_package and SI8.
- Protection that remains: One press only on the safe-box page from a paired device, a fresh package hash, the live lock until the phase rows, withdrawals OFF from a fresh read: all enforced by the safe box and P5.
- Evidence: origin/main src/trader/sys/control/golive_package.py:1-16; src/trader_domain/admin_wire.py:7-12 ('AMENDMENT 5 removed live.go'); PLAN 1937, 1965; .cache/si-design/PLAN.md:219-223.

**P17/FN4-PRELIVE: FN4 pre-live page (informational WARNs, never a gate)** (plan 967-972) -> **SIMPLIFY**
- USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. The GO LIVE checklist drops the 'UPS absent' WARN; everything else stays.
- Why: Cheap read-only display of phase rows, reconciliation, withdrawals, key-permission and WireGuard WARNs, and his limits against the defaults.
- Change: None. Per-venue rows (AMENDMENT 2) and the P5 verification results once that lane adds them (P17-04).
- Protection that remains: It is information only: no readiness item is placed on the package.
- Evidence: PLAN 967-972, 1930, 1998.

**P17/FN4-LIMITS: FN4 risk and limits page, limits.set, risk.resume / recon.resolve, 'a loosening voids the lva_'** (plan 975-977, 988) -> **SIMPLIFY**
- Why: Edits to his numbers and resumes of HUMAN-only trips moved to the safe-box page (AMENDMENT 3, PLAN 1937; SI C14). Core answers EDIT_ON_SAFE_BOX_PAGE. 'A loosening voids the lva_' is overtaken: his Save rebinds the LIVE consent and never voids it (AMENDMENT 2, PLAN 1934; SI C14).
- Change: The portal keeps the full display (every risk.limits key with value, hash, range, gauges, kill-switch trips, 'ينتظرك' waits) and links the Edit to the safe-box page. risk.resume for non-HUMAN trips and recon.resolve stay as core verbs with a typed reason (core's REASON_MIN is 8; the plan's 10 follows core). Drop the 'loosening voids lva_' warning and its test.
- Protection that remains: Ceilings are changed only on the safe-box page with old→new values, one confirmation and an e-mail receipt; HUMAN-only stops resume only there; 'refused while the condition holds' stays.
- Evidence: origin/main admin_wire.py:7-12, 255-283 (REASON_MIN 8, LimitsSetRequest); .cache/si-design/PLAN.md:214-217.

**P17/FN12-SENDER: FN12 core-side SMTP sender, STARTTLS, worker thread, vault password, 'trader-vault notify set-smtp', SCOPE-NET smtplib grant and their tests** (plan 1167-1175, 1205-1214) -> **OBSOLETE**
- Why: The sender moved into the safe box (AMENDMENT 3, PLAN 1938; SI C18). AR-SB-03 forbids smtplib outside the safe box. The replacement is built on main in src/trader_safebox/mail: STARTTLS-only on 587, TLS 1.2+, 20 s timeout, persistent queue, closed templates, sanitizer, budgets.
- Change: Drop the core SMTP files, the set-smtp wrapper, the notify/smtp_password vault entry, the smtplib grant, the EARLY SLOT, and the core tests for STARTTLS refusal, kill -9 queue persistence and loop lag while SMTP hangs. Those protections are tested in the safe box.
- Protection that remains: STARTTLS required with no plaintext fallback, one recipient from mail_identity, password only in the safe-box vault, queue that survives restarts: all in the safe box.
- Evidence: origin/main src/trader_safebox/mail/__init__.py:1-14 ('P17 FN12's sender is implemented here'), smtp.py:1-60; docs/ARCHITECTURE.md:232 (AR-SB-03); .cache/si-design/PLAN.md:231, 434.

**P17/FN12-EVENTS: FN12 event classes, repeat cadence, summaries, content rules, notify.test, portal notification centre** (plan 1176-1204) -> **SIMPLIFY**
- Why: The catalogue and rules stay, but delivery is the safe box's mail.send with its closed templates (HUMAN_ONLY_STOP, TRADE_SUMMARY, WEEKLY_REPORT, DAILY_DIGEST and CORE_BATCH already exist). The KEY COUNTDOWN rests on a contradicted 90-day expiry, and notify_model on main still carries KEY_COUNTDOWN 30/14/7/3/1.
- Change: Core only emits typed events (notify_model, on main) to sbox mail.send. Replace KEY_COUNTDOWN with key-health notices (from FN16) plus a 21-day inactivity warning (lane D). Add the stall events of MONITOR-ALERT-EARLY (bot, recorder, history mirrors) to the same channel, with no second alert path. Keep the portal centre (notify.list/ack/test). The secret-canary test runs once, at the safe-box boundary.
- Protection that remains: URGENT every 6 h until cleared for each HUMAN-only stop, brains down, key invalid, recovery failed, unprotected position and low disk; amounts switch removes every money field; fixed Arabic templates; untrusted text never interpolated; one recipient; never a secret.
- Evidence: origin/main src/trader_domain/notify_model.py:12-35, 151-159; src/trader_safebox/mail/data/templates.toml (CORE templates); PLAN 1979, 2033-2034; readme-answers MONITOR-ALERT-EARLY-20261124.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The draft's evidence is wrong and it drops real alert protections. (1) Only 6 CORE templates exist on main: CORE_PROMOTION, AUTO_ROLLBACK, AUTO_FREEZE, HUMAN_ONLY_STOP, TRADE_SUMMARY, WEEKLY_REPORT. DAILY_DIGEST, CORE_BATCH and TEST_MAIL are source SBOX (templates.toml:15-200), so core cannot send them. The URGENT and IMMEDIATE events (all brains down, key invalid, recovery FAILED, unprotected position, disk low, brain sign-in, large loss) and the daily summary have NO template. HUMAN_ONLY_STOP's reason enum also lacks the total-loss stop (AMENDMENT 1, PLAN 1918). These must be added through the safe-box data change path (MANIFEST row plus frozen template test, SI owner). (2) Core retains each event in its outbox until mail.send accepts it, surviving a core restart, with the 'تعذّر إرسال البريد' banner on failure. The core loop never blocks on sbox.sock; retarget the 'queue dropped on restart' and loop-lag tests to this handoff. (3) notify.test has no CORE test template: add one, or link to the safe-box test mail. (4) 'No second alert path' means inside the program only; the independent router watchdog/alert.rsc and the Q9 heartbeat stay. (5) One canary test at the boundary is fine because FN15 (PLAN 1265-1284) sweeps portal JSON, SSE, e-mails and logs.

**P17/FN13: System pages: health, data and archive, security, audit, settings, updates, help** (plan 1216-1244) -> **SIMPLIFY**
- Why: Three parts are overtaken. The Updates page becomes 'النسخ المنشورة' inside 'التطوير الذاتي' (AMENDMENT 3, PLAN 1939). Editing his numbers and the e-mail recipient opens the safe-box page (SI C14, SI :1464). notify.email.* and notify.smtp.* are no longer core keys, so settings.set covers only the remaining notify.*, ui.*, bench.* and runtime.dash.* keys.
- Change: Keep Health, Data and archive (adding the early monitor's status and the new data sources: aggTrades top 50, Deribit, Bybit/OKX ratios), Security read (TLS fingerprint from the safe-box-issued portal leaf), Audit and Help (adding the safe-box page STOP as an emergency path). No separate Updates page; no limits or ceilings editing here.
- Protection that remains: settings.set refuses every namespace outside the pin, loosening needs typing, no input shaped like a secret, every age and reason shown; mutations risk.limits accepted / untyped loosening.
- Evidence: PLAN 1938-1939, 1958; .cache/si-design/PLAN.md:216, 1464; admin_wire.py:597-600; readme-answers MORE-MARKET-DATA-20261124, AGGTRADES-TOP50-20261124.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The direction is right (Updates moves into التطوير الذاتي per PLAN 1939; Edit of his numbers and the recipient goes to the safe-box page per si-design :1464). But the draft says settings.set covers 'the remaining ... runtime.dash.* keys'. That widens the pin. On main SETTINGS_SET_NAMESPACES admits only runtime.dash.sse. and runtime.dash.stale_ms. (admin_wire.py:596-598), and PLAN 603 says the same. runtime.dash.allowed_clients, pairing and device keys must never be portal-settable, because a portal could then widen its own client allow-list. Keep the exact pin. The Security page's 'key-age countdown' (PLAN 1232) must also follow lane D; see missed items.

**P17/V17-TWICE: V17 runs the gate twice and every FN0-FN13 mutation twice** (plan 1255-1256) -> **REMOVE**
- Why: Repeating passed checks with unchanged input adds cost and no protection (golden rule 8; user 2026-11-25 'reuse GREEN; repeat only on changed input, failure or a specific unresolved fact'). Mutation runs belong on laptop x86 legs (SPEEDUP-13 #4).
- Change: Each mutation runs once on x86 against the final source. The whole gate runs once, inside the final train.
- Protection that remains: Every mutation must still turn its test RED once on the final source; any survivor is a finding to fix.
- Evidence: AGENTS.md golden rule 8 and FINAL TRAIN; readme-answers 2026-11-25 'Reaffirmed reuse...'; HANDOFF archive line 2013 (SPEEDUP-13 #4).

**P17/V17: V17 Phase 17 exit (arm64, container, scope scan, Arabic report, his approval)** (plan 1254-1259) -> **SIMPLIFY**
- Why: The emulated arm64 and container legs are overtaken by 'never emulated arm64 on the laptop; native runs on the router test containers' and by ONE FINAL TRAIN. The user's phase-closure approval is delegated (2026-11-05).
- Change: V17 = one final train: one serial x86 whole gate (full leg B plus the leg-A subset) together with one native router run on the phase's own test container. Plus the scope scan, the Arabic report, and the real measurements PORTAL-REACT-TS requires (portal CPU, memory and loop lag on the router, P17-12; bundle, large-table and chart rendering). The assistant records closure once every item has evidence. COMPONENT-PHASE-EXIT obligations stay, but any removal needs the user's word per item (SPEEDUP-13 #11).
- Protection that remains: Integrated review, scope scan (no order code outside P5 paths, no secret, no external URL), real router budget measurement, component evidence.
- Evidence: AGENTS.md 'Testing on the router' and FINAL TRAIN; readme-answers 2026-11-05 (delegated closure), ROUTER-AND-LAPTOP-TOGETHER-20261121, PHASE-DEDICATED-NATIVE-TARGETS-20261124; PLAN 2005 (P17-12), 2084-2094, 2106.

**P17/ACCEPT: Per-task 'Acceptance: GATE (a), (b), (c)' lines and per-task mutation runs, FN0-FN13** (plan 835, 855, 919, 952, 991, 1019, 1081, 1098, 1126, 1143, 1164, 1213, 1244) -> **SIMPLIFY**
- Why: A full gate per task, plus laptop arm64 and container emulation, is overtaken by the pre-gate rule (import-graph focused legs per piece), ONE final train and the never-emulated rule. Independent review is needed only for real source changes (SPEEDUP-13 #8).
- Change: Each FN piece gets the pre-gate plus its focused legs (affected set from the import graph, tests/architecture, tests/hardening), each with a source receipt. Router-specific checks (TLS from another netns, emergency path with core.db unwritable, evaluate latency, 823-row list timing) run natively on the phase's test container. Mutations run once on x86. One integrated review in the final train.
- Protection that remains: Every listed mutation stays and must bite once. Router-specific behaviour is still proven on real hardware.
- Evidence: AGENTS.md PRE-GATE, FINAL TRAIN and 'Testing on the router'; readme-answers LEGENDARY-HOME-ROUTER-20261120 (1); HANDOFF archive line 2013 (SPEEDUP-13 #4, #8).

**P17/FN13-KEYAGE: Security page 'key-age countdown'** (plan 1232) -> **SIMPLIFY**
- Why: Lane D P17-01/P17-02 (PLAN 1977-1982, 2033-2034): there is no 90-day expiry and no documented expiry field. Show the key age from createTime, key-health (permission flip, key rejected or missing) and the 21-day inactivity warning, never 'the key expires'. The draft fixed FN0 and FN12 but not this FN13 line.
- Added by the skeptic (missed by the draft).

**P17/FN2-BUNDLE: scripts/deploy/build_bundle.py (content-hashed plain-JS asset names)** (plan 863) -> **OBSOLETE**
- Why: PORTAL-REACT-TS (PLAN 2100, 2106): the pinned React build produces the content-hashed static assets, and P20 owns reproducible immutable builds and asset hashes. A separate plain-JS bundler would be a second build pipeline. Asset hashes and manifest equality stay.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P17/P17-NEEDS: Phase 17 prerequisites (Phase 16 V, P5 E16/E17, B11/B16/B17, LE13/LE14a, OP14, BT21, L12) | KEEP | Phase order is a standing user rule. The portal only displays producers that already exist and never makes up data or READY (coordination packet, PLAN 2050). |
| P17/FN0-L0: FN0 L0 display kernel, code catalogue, notify/guard view types | ALREADY_DONE | src/trader_domain/portal_view.py (3aa28b5c03, 85fcd55fcc), portal_codes.py (eea60c035a, eaaf831075, eeba037aa2), notify_model.py (8dfce5bf70), guard_view.py (b8bd25c0c9, 8d868a4dad); tests/unit/domain/test_portal_view.py, test_portal_codes.py, test_notify_model.py, test_guard_view.py; .cache/p17-ful |
| P17/FN0-VERBS: FN0 admin_wire schemas and static pins for every 4.4 verb | ALREADY_DONE | src/trader_domain/admin_wire.py:439-472, 525, 597-600; tests/unit/domain/test_admin_wire_portal.py; merges 5e810c1bf6 (PR #26) and 3df4375dbd (PR #118). |
| P17/FN0-LIVE-REQUIRES: phase.live_requires default 20, read by LiveGate (C8, Q3) | KEEP | This is a real money protection: LIVE only after all 20 phases (Q3, accepted in readme 'Phase 17-20 plan and its defaults'). Main still uses the old default. |
| P17/FN0-REACT: FN0 React+TypeScript package boundary, typed API/SSE adapters, runtime validation, pinned  | KEEP | Added by the user's PORTAL-REACT-TS-20261108 decision. TypeScript types never replace server-side validation. |
| P17/FN1: Core read verbs and leases (market.watch/candles, account.income/equity_series, settings.v | KEEP | Real protections: the request-weight governor with RATE_CAPPED and no unbounded queue protects the exchange IP budget; at most 2 portal symbols, with held and planned symbols never evicted; no direct exchange access; no write verb; uid peers checked. Handlers are not on main yet (no portal_reads.py) |
| P17/FN2-SSE: FN2 one multiplexed SSE stream, seq/as_of_ms, resume, coalescing, heartbeat and disconnect | KEEP | Real freshness honesty: a stale figure is greyed and a dead stream raises a red banner. One stream fits HTTP/1.1 connection limits and router CPU. |
| P17/FN3: Account pages: Home, Trading Center, PnL and costs, benchmark | KEEP | Real honesty protections: no paper, sim, lab or hypothetical figure as his money; a stale balance greyed; exact fees, funding and net; no money calculated in JS beyond display; the bench taint check is a cheap static test protecting 'benchmark is display only'. |
| P17/FN4-STOP: FN4 STOP LIVE (one click), Emergency Stop / Close All / Cancel Orders dialogs | KEEP | Kill switch and emergency paths are real protections. The core verbs are already on main (P5 E17 VERB_RULES); P17 adds only the buttons and dialogs. |
| P17/FN4-LADDER: FN4 ladder page and verbs live.ladder.freeze / step_down / unfreeze | KEEP | freeze and step_down reduce risk; unfreeze is authority (typed). The deploy peer can freeze but cannot unfreeze, and the audit row is written before the effect. These are real controls. |
| P17/FN5: Markets list and Trade page, read side | KEEP | Product scope plus real exchange-weight protection (depth and trades only for the open symbol; chart requests through the governor) and honesty (funding countdown from T, never a fixed 8 h). |
| P17/FN6: Manual order path in core (already SIMPLIFIED by RULES-REVIEW #44) | KEEP | Every gate is a real protection: same RiskEngine and limits, required stop, no resting entry in LIVE, symbol lock, idempotency key, leverage/margin only when flat, slippage cap never on a close, foreign orders untouched. #44 already trims the first version. |
| P17/FN7: Trade page, order side (already SIMPLIFIED by RULES-REVIEW #44) | KEEP | Real honesty and authority protections: only verified states (never 'filled' before the exchange confirms), confirmation sheet, slider based on the maximum approvable size, disabled before GO LIVE. |
| P17/FN8: Brains pages (project page, plans and armings, fast-path switch, discussion room, decision | KEEP | fastpath.on typed and fastpath.off in one click are real authority controls. Rendering AI/peer text inert against the HB2 corpus guards against untrusted external AI text. |
| P17/FN9: Opportunities pages: scanner, pump hunter, missed | KEEP | Honesty protection: hypothetical R is never added to real results and the ESTIMATE label is present. Small page. |
| P17/FN10: Learning Center (= learning plan LE14b section 13) | KEEP | Scope and tests are owned by the learning plan LE14b; P17 only hosts the page under its asset and field rules. |
| P17/FN11: Strategy Lab, Champion/Challenger, Library, Reports | KEEP | Honesty protection: never a balance or USD/equity field in lab and paper routes; SL-C1 shown exactly as recorded; no source text copied. |
| P17/FN14: Phone and accessibility pass | KEEP | Cheap and useful on his phone: a sticky STOP LIVE strip, no single-key authority shortcut, colour never used alone, 44 px targets, 2 Hz streams. Contrast tokens are pinned once. |
| P17/FN6-AIHEALTH: Manual risk-increasing orders wait for AI health (later user decision) | KEEP | Added by the skeptic (missed by the draft). |
| P17/FN12-CORE-TEMPLATES: Core alert templates missing from the safe box's closed table | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (for the phase owner; none blocks approval)

- Credential entry surface: the 2026-10-25 decision lets provider subscriptions and exchange keys be entered 'from the project portal', while FN2 bans password inputs on the 8443 portal and the SI design puts key connect on the safe-box page (MV22 wizard, sealed intake). Recommended default: the safe-box page, reached from the portal, is the only place secrets are typed; provider sign-in uses the official CLI flow from the portal; 8443 keeps no password field. Confirm this reading.
- Staged delivery like #44 (a product choice; nothing is cut): recommended default is to keep every Phase 17 page but build the money and safety pages first (FN0-FN7, FN12-FN14), then FN8-FN11 (brains detail, opportunities analytics, Learning Center, Strategy Lab/Library/Reports). Alternatively, should any of FN9-FN11 move to a later version?
- Phase 17 component obligations (Lightweight Charts ADOPT; OpenMausBot, Jesse and HKUDS AI-Trader as REFERENCE_ONLY for the research and brain views): SPEEDUP-13 #11 needs the user's word for each removal. Recommended default: keep Lightweight Charts as ADOPTED and close the other three as REFERENCE_ONLY with one short recorded comparison each, with no code import.
- FN4 ladder vs the safe box's own G17 climb ladders: FN4's live.ladder.* verbs (the 10/25/50/100% real-money ladder) are kept as core verbs here. If the user considers the safe-box G17 ladders a replacement, FN4-LADDER would shrink to display only. Recommended default: keep both; they are different ladders.

## Cross-cutting: section 5 laws and gate, 6.0, 7 hardening round, 9 questions, 10 unverified items

This part holds the standing laws and the gate (section 5), the lead actions LA-1..LA-5 (6.0), the hardening round HX1-HX6/VX (7), the open questions Q1-Q22 (9), the unverified items (10) and the amendment and verification blocks that sit in the line range. It has almost no in-process self-tamper rules. Its weight is in the gate and verifier rules, which later decisions have already overtaken: every FN task must leave the full gate GREEN, legs A and B both run the full suite, arm64 and container legs run under emulation, every mutation runs twice, the gate runs twice, and six separate adversary agents attack. The main cut: one pre-gate plus import-graph focused legs per task; one x86 whole gate plus one native router A/B run per phase verifier, on the same frozen commit; mutations once, on x86 only, reusing kills whose inputs did not change; one independent adversarial reviewer working through the six HX checklists. Every real protection stays: the exchange read-only rule, hard limits, secrets, the LIVE lock and its single press, honest money display, portal web security, durability, crash and kill testing, and image hashes. LA-1 and LA-2 are already delivered. Most questions are answered: 14 by the recorded defaults (readme-answers row 203, the 2026-10-16 plan-defaults entry), Q22 by a later decision and Q18 is obsolete. Q1, Q2, Q6, Q8, Q9 and Q13 stay for his act at their step. Many section 10 items are settled by the 2026-10-23 verification or by later router work, and the RouterOS 'same-version' checks must target 7.25, not 7.24.5.

Final verdicts: ALREADY_DONE 24, DECIDED 5, KEEP 39, OBSOLETE 4, REMOVE 2, SIMPLIFY 12

### Items that change the plan (approved)

**CROSS/LAW-1: Read before starting; engineers one after another on the same tree; never touch C:/Users/NSDAA/CRYPTO-brain** (plan 634-639) -> **SIMPLIFY**
- Why: The reading duty is cheap and useful. The serial-same-tree rule was replaced by parallel task branches with disjoint file leases and one owner per phase. CRYPTO-brain no longer exists (retired by the 2026-10-19 consolidation).
- Change: Keep: read this plan, the task's source-plan sections with all amendments, and the cited decision rows. Replace the serial rule with: one owner per phase, one writer per file (PARALLEL WORK LAW 1, SPEEDUP-13 #12). Drop the CRYPTO-brain sentence.
- Protection that remains: Same reading duty; file-lease law prevents concurrent edits to one file.
- Evidence: readme-answers 2026-10-24 'Continue parallel task branches' (l.847); SPEEDUP-13 #12 (handoff-archive HANDOFF-history-20261118.md l.2013); ls C:/Users/NSDAA/CRYPTO-brain: no such directory.

**CROSS/LAW-10: Git: no commit by engineers; the lead commits only when the user asks** (plan 682) -> **OBSOLETE**
- Why: Superseded by the PR workflow: assistants commit small and often on their branch, and a ready PR merges with exact-head verification.
- Change: Replace with: work goes to a branch and PR; merge only after its gates, review and exact head are verified (AGENTS section 4 'Pull requests').
- Protection that remains: Review, exact-head merge and verified merge rules.
- Evidence: readme-answers 2026-10-24 'Automatically merge completed, verified pull requests' (l.903); AGENTS section 4.

**CROSS/GATE-PER-TASK: Every FN task leaves the full gate GREEN (gate --label FN<n>); every task ends with its gate legs** (plan 690, 718-721) -> **SIMPLIFY**
- Why: About 36 FN tasks, each with a full gate (~890 s per leg plus tools), repeat the same checks without a changed input (golden rule 8). FINAL-TRAIN already proved one whole gate per train is enough when each piece passes pre-gate and focused legs.
- Change: Per FN task: the mandatory pre-gate plus the import-graph focused legs it prints (plus tests/architecture, tests/hardening when named), with a receipt. Once per phase verifier (V17-V20, VX): ONE x86 whole gate and ONE native router A/B run on the same frozen commit (ROUTER-AND-LAPTOP-TOGETHER-20261121); a RED is requalified by the strict delta rule.
- Protection that remains: Static tools on every change, every affected test per change, full suite once per phase on x86 and on router hardware.
- Evidence: readme-answers ONE-FINAL-TRAIN-20261109 (l.1895), FINAL-TRAIN-DELTA (l.1899), pre-gate mandatory until P20 (l.1732), SPEEDUP-13 #6, l.2192.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The cut is right (golden rule 8, ONE-FINAL-TRAIN, the pre-gate rule). But the draft never says how FN pieces reach main. If each FN PR merged on focused legs alone, main would take source that no whole gate ever ran on. That breaks AGENTS 'Pull requests' (all required gates GREEN on the merged source) and PARALLEL WORK LAW 3. Safer form: per FN task, the pre-gate plus import-graph focused legs with a receipt. FN branches merge to main only through the phase's train carrier, which gets ONE x86 whole gate and ONE native router A/B run on the same frozen commit. A RED is requalified only by the FINAL-TRAIN-DELTA conditions, and a focused leg never qualifies a merge.

**CROSS/GATE-C-CONTAINER: Gate leg (c): linux_gate.py container runs the image under arm64 emulation with --pull=never** (plan 697) -> **OBSOLETE**
- Why: The user banned emulated arm64 runs, naming the arm64 image under emulation explicitly (2026-10-29), and reaffirmed router-only image qualification. main has no container subcommand.
- Change: Replace with: tasks that change the image run the x86 synthetic image controls (scripts/container_checks.py), then a native trial of the derived image on a throwaway router test container (the AUTOSTART pattern), with RouterOS steps by the user.
- Protection that remains: Image hashes and a real image trial on target hardware.
- Evidence: readme-answers l.1459-1473, ROUTER-ONLY-IMAGE-QUALIFICATION-20261112 (l.1981), NO-WINDOWS-TESTS (l.1985); origin/main scripts/linux_gate.py subparsers l.5766-5812; deploy/router/AUTOSTART-TRIAL.md.

**CROSS/GATE-MUTATION: Mutation discipline: one scratch mutant at a time, named test RED, restore, gate re-run GREEN; verifier re-runs the whole list twice; survivors are findings** (plan 699-703 (propagates to V17 l.1255-1256, V18 l.1376, V19 l.1504, V20 l.1605, VX l.1673)) -> **SIMPLIFY**
- Why: Running every mutant twice, and re-running the full gate after each restore, costs a lot and adds no protection. SPEEDUP-13 #4 moves mutation runs to x86 only.
- Change: Mutants run on x86 legs only, once. After each mutant, verify the restore by clean-tree identity (lock-free git status/tree hash), not a gate re-run. The verifier re-runs only mutants whose subject file or killing test changed since their recorded kill, and reuses the rest. Keep 'a surviving mutant is a finding, never a deleted test'.
- Protection that remains: Every mutation still has to turn its test RED; regressions caught at the verifier for changed code.
- Evidence: SPEEDUP-13 #4; golden rule 8 (AGENTS 1b); readme-answers l.2250-2252.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Running each mutant once, on x86, with the restore checked by clean-tree identity is fine (SPEEDUP-13 #4, golden rule 8). But the reuse rule 'rerun only if the subject file or killing test changed' is too narrow. Lesson 46: a new guard elsewhere on the same refusal path can make an old mutant equivalent, so the mutant 'passes' because another guard refuses. The test then silently stops protecting. Safer form: the verifier reruns every mutant whose subject, killing test, or any module in the pre-gate import-graph affected set changed since its recorded kill, plus every mutant on a refusal path that gained a guard. Keep 'a survivor is a finding'.

**CROSS/T6-HEADER: Section 6 header: one engineer at a time on the same tree; each task ends with gate legs, acceptance and a short note in its run folder** (plan 712-721) -> **SIMPLIFY**
- Why: Same overtaken serial rule as LAW-1. The gate part follows GATE-PER-TASK.
- Change: One owner per phase and file leases. Close each task with its focused legs and acceptance, plus one short HANDOFF line naming the receipt (SPEEDUP-13 #9).
- Protection that remains: Acceptance per task and traceable receipts.
- Evidence: SPEEDUP-13 #9, #12.

**CROSS/LA-3: Correct the decision text: readme row 'old months never change', MEM line 44 (USB port), mirror.py docstring** (plan 743-746) -> **SIMPLIFY**
- Why: The mirror.py docstring already describes the LastModified re-fetch. The memory files no longer mention USB. Only the readme sentence remains.
- Change: Add one correction note to readme-answers row 'Archive downloads approved' (l.175): 'rarely re-published; re-fetched by LastModified; nightly sync 15:30 UTC'. Drop the MEM and docstring parts.
- Protection that remains: Accurate decision record.
- Evidence: readme-answers l.175 still says 'old months never change' and '02:30 UTC'; .cache/archive/mirror.py l.28-34; grep of memory/*.md finds no 'usb'.

**CROSS/HX-ROUND: Hardening round run by six adversaries, each a separate engineer agent that did not build the area; read-only findings with repro; HX-fix tasks add the repro as a test or a RED mutation** (plan 1620-1624) -> **SIMPLIFY**
- Why: An independent pre-LIVE adversarial review is a real protection before real money. Six separate agents is disproportionate under the Lean-agent rule (one independent review per substantial change) and SPEEDUP-13 #8. Many HX cases repeat FN acceptance tests.
- Change: One independent reviewer who built none of the areas walks the six HX checklists. It first maps each case to an existing FN test, then attacks only the cases with no test. Each finding gets an HX-fix with its reproduction test (one causal control and one mutant) and focused legs. One whole gate at VX. 'No finding closed by weakening a test or widening a table' stays.
- Protection that remains: Same six threat areas covered, independent reviewer, repro tests for every finding.
- Evidence: AGENTS 'Lean agent use' (2026-10-29); SPEEDUP-13 #8; readme-answers 2026-11-05 'Fix the defects the hardening finds' (l.1674).

**CROSS/HX4: Crash and power: random kills in every journal state/snapshot/export/activation, clock 3 h wrong, disk RO/full, NVMe missing (CHR image if approved, else text review + DR-4), power cut in entry-to-stop window, old snapshot restore, liquidation in the gap** (plan 1647-1654) -> **SIMPLIFY**
- Why: Durability and recovery are KEEP. But the CHR path is a download plus a non-router virtual RouterOS run (against router-only qualification and no Windows tests), and the 'random kills' largely duplicate the FN kill matrix (K8 loop).
- Change: Drop the CHR option and keep the text review plus DR-4 on the real router. For kills, check that the FN kill matrix covers every journal/snapshot/export/activation state and add only the missing ones (deterministic kill points), with no second 200-iteration loop. Keep clock-3h, disk RO/full, power cut in the entry-to-stop window (SimExchange), old snapshot restore and liquidation in the gap.
- Protection that remains: Full crash/recovery coverage of every state, on target hardware for drills.
- Evidence: PLAN.md l.1487 (K8), l.1651; readme-answers l.1981, l.1985; LAW-7.

**CROSS/VX: Final verifier: gate twice, arm64, container; every mutation of FN0-FN35 and HX twice; scope scan; phase_gate row 20 evidence; Arabic report** (plan 1671-1676) -> **SIMPLIFY**
- Why: Running the gate twice and every mutant twice replays passed checks. The container leg is banned emulation.
- Change: One x86 whole gate and one native router A/B run on the same frozen commit. Mutants run once on x86, only those whose subject or test changed since their recorded kill. No container emulation (image trial per GATE-C). Keep the scope scan, phase_gate row 20 evidence and the Arabic report.
- Protection that remains: Full suite on x86 and on router hardware, current mutation kills, scope scan, documented evidence.
- Evidence: readme-answers l.2192 (ROUTER-AND-LAPTOP-TOGETHER), l.1459; SPEEDUP-13 #4; golden rule 8.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): One x86 whole gate plus one router A/B run on the same frozen commit, with no container emulation, is correct. The mutant reuse has the same flaw as GATE-MUTATION: rerun every mutant whose subject, killing test or import-graph affected set changed, or whose refusal path gained a guard (lesson 46), not only subject/test changes. Keep the scope scan, phase_gate row 20 evidence and the Arabic report.

**CROSS/Q1: (SAFETY) Permissions of the new exchange key** (plan 1762-1765) -> **DECIDED**
- USER 2026-11-26 approved the recommended default: Reading + Futures only per venue (SINGLE_KEY_FUTURES), asked at the FN16 key step; if he keeps 'everything', FULL_TRADING with WARN lines.
- Why: Still his act at key creation (asked at the step, AMENDMENT 1). His 2026-10-10 'everything' answer stands unless he changes it. Withdrawals, internal transfer and portfolio margin stay OFF.
- Change: Ask at the FN16 key-creation step. Recommended default: Reading + Futures only per venue (SINGLE_KEY_FUTURES). If he keeps 'everything', FULL_TRADING with WARN lines.
- Protection that remains: Keys without withdrawal (KEEP list) either way.
- Evidence: readme-answers 'Binance key model' l.94-100, row 203.

**CROSS/Q2: (SAFETY) Re-create the phone WireGuard peer before GO LIVE; drop phone tcp/22** (plan 1767-1769) -> **DECIDED**
- USER 2026-11-26 approved the recommended default: Yes: re-create the phone WireGuard peer before GO LIVE (RS8 one block, QR to the phone), drop phone tcp/22, keep only 8443.
- Why: Open. On 2026-10-15 he chose not to rotate ('change nothing'). The plan asks again at GO LIVE because the keys were pasted in chat.
- Change: Ask once at the GO LIVE step. Recommended: yes (RS8 one block, QR straight to the phone, keep only 8443).
- Protection that remains: Portal reachable only through WireGuard.
- Evidence: readme-answers row 212, row 203.

**CROSS/Q6: (DOWNLOAD) Two Arabic fonts for the portal** (plan 1783-1784) -> **DECIDED**
- USER 2026-11-26 approved the recommended default: Yes: IBM Plex Sans Arabic + Noto Naskh Arabic (SIL OFL), pinned with sha256 and licences; system fonts until then.
- Why: The design decisions (2026-10-15 and the 2026-11-08 reaffirmation) require 'bundled local Arabic fonts', but law 7 still needs an explicit download yes recorded.
- Change: Ask at the FN font step. Recommended: yes (IBM Plex Sans Arabic + Noto Naskh Arabic, SIL OFL, pinned with sha256 and licences). System fonts until then.
- Protection that remains: Pinned, hashed, locally served assets.
- Evidence: readme-answers row 213, l.1873, row 203.

**CROSS/Q8: Router-side e-mail with a second app password in RouterOS /tool/e-mail** (plan 1789-1792) -> **DECIDED**
- USER 2026-11-26 approved the recommended default: Yes: router-side e-mail with a second app password in RouterOS /tool/e-mail (FN33/FN34 step).
- Why: Still his act (asked at the step). FN33 alert.rsc assumes it. An in-system monitor (MONITOR-ALERT-EARLY) cannot report a dead container or a missing NVMe.
- Change: Ask at the FN33/FN34 setup step. Recommended: yes.
- Protection that remains: Alerts when the container or the disk is down.
- Evidence: readme-answers row 203, l.2270-2272; PLAN.md l.1951-1952.

**CROSS/Q9: External heartbeat (healthchecks.io free, e-mail alert)** (plan 1794-1795) -> **DECIDED**
- USER 2026-11-26 approved the recommended default: Required: external heartbeat on healthchecks.io (free, e-mail alert); he creates the account at the RS10 step.
- Why: The 2026-10-21 decision made the independent heartbeat path a required part of the product. Creating the account and typing the ping URL remain his act.
- Change: Treat it as required, not optional. Ask him to create the account at the RS10 step.
- Protection that remains: Alert when power or internet is down.
- Evidence: readme-answers l.534-550; PLAN.md l.1995 (P17-37 verified).

**CROSS/Q13: (SAFETY, purchase) A UPS (APC, USB smart signalling)** (plan 1813-1815) -> **REMOVE**
- USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. No UPS purchase; Q13 is closed as NO.
- Why: A purchase is his act. Still open.
- Change: Keep strongly recommended. When buying, pick an APC model with smart signalling over USB (P17-27). RS9, DR-6 and the UPS rows of section 10 depend on it.
- Protection that remains: Clean shutdown on power loss once bought.
- Evidence: readme-answers row 203; PLAN.md l.1991.

**CROSS/Q18: The key and its 90-day expiry: e-mail countdown 30/14/7/3/1 days** (plan 1830-1832) -> **SIMPLIFY**
- Why: The 90-day basis was CONTRADICTED by the 2026-10-23 verification, and no expiry field is documented.
- Change: Replace with the lane-D wording: FN16 key-health notices (permission flip, key rejected or missing) plus a warning after 21 days without a signed request, before the 30-day inactivity deletion. Any 90-day reminder is worded only as his own rotation reminder. A static-IP allow-list stays optional hardening.
- Protection that remains: Key failures and inactivity deletion still alert him.
- Evidence: PLAN.md l.1977-1979, l.2033-2034.
- SKEPTIC CORRECTION (OBSOLETE -> SIMPLIFY): OBSOLETE needs a later user decision or an architecture change. What overtook the 90-day basis is a verification finding (lane D P17-01, l.1977-1979), and he accepted 'the key countdown by e-mail' in row 203. The goal (warn him before the key stops working) stays. Cut the exchange-expiry countdown. Keep FN16 key-health notices plus the 21-day inactivity warning, and keep any 90-day mail only as his own rotation reminder worded as such (l.1979). The static-IP allow-list stays optional.

**CROSS/U10-ROS-SETTLED: RouterOS items now settled: running/stopped flags, ntp status values, e-mail trust store, /container/set name= and interface=, /container/remove root-dir** (plan 1859-1866) -> **SIMPLIFY**
- Why: Flags, NTP values and the trust-store mechanism were VERIFIED 2026-10-23. Renaming a stopped container and two definitions sharing an interface are used by the AUTOSTART production procedure, which the user executed. Root-dir removal is moot because practice keeps a new root-dir per image and deletes old ones explicitly.
- Change: Close these. Retarget the remaining 'same-version' checks to the router's actual RouterOS 7.25 (not 7.24.5).
- Protection that remains: n/a
- Evidence: PLAN.md l.1985-1986, l.1990, l.2012; origin/main deploy/router/AUTOSTART-PRODUCTION.md l.1-30, l.80-91; .cache/claude-85437152/router-test-containers/KIT-EXECUTED.md (RouterOS 7.25).
- SKEPTIC CORRECTION (ALREADY_DONE -> SIMPLIFY): Partly true. Renaming a stopped container, two definitions sharing an interface and a new root-dir per image were exercised by the executed AUTOSTART-PRODUCTION swap (HANDOFF l.787: 'user adopted production candidate'), so close those. The flags and NTP values were verified against the 7.24 manual while the router runs 7.25: confirm them with the cheap RS0 /console/inspect when FN33 is written. The trust store is verified only as a mechanism (P17-10). RS0 must still read /certificate/builtin for the smtp.gmail.com root and do a test send, so that item is not closed.

**CROSS/U10-HW-NVME-BOOT: start-on-boot=yes when the NVMe is missing** (plan 1873) -> **OBSOLETE**
- Why: Moot. Production uses start-on-boot=no, and the RouterOS startup script starts trader-vps only after the NVMe is available (and C24 already marked it moot).
- Change: Close. DR-4 covers the missing-disk behaviour.
- Protection that remains: Start script waits for the NVMe.
- Evidence: origin/main deploy/router/AUTOSTART-PRODUCTION.md l.9-12; PLAN.md l.1873.

**CROSS/U10-HW-UPS: APC UPS smart protocol and /system/ups/monitor fields; UPS-empty cold start latches the NVMe** (plan 1875, 1878) -> **REMOVE**
- USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. The APC protocol and UPS-empty cold-start rows (P17-27, P17-30) are no longer to be verified.
- Why: The mechanism was verified. The model-specific checks wait for the purchase (Q13).
- Change: Only if he buys the UPS (RS9, DR-6).
- Protection that remains: n/a until purchased.
- Evidence: PLAN.md l.1991, l.2018.

**CROSS/U10-REPRO: rewrite-timestamp with Docker Desktop and bit-identical rebuilds** (plan 1896) -> **SIMPLIFY**
- Why: Partly moot. main derives router images without Docker and without running ARM code, with fixed times, owners and gzip headers, so the same input gives the same sha256.
- Change: FN30 adopts the deterministic derivation pattern of scripts/router_test_image.py and router_autostart_image.py. Two no-cache Docker builds are needed only if a full base rebuild is unavoidable.
- Protection that remains: Bit-identical, hash-pinned images.
- Evidence: origin/main scripts/router_test_image.py docstring ('Times, owners and the gzip header are fixed...'), scripts/router_autostart_image.py l.1-6, l.92, l.159-161.

**CROSS/U10-SQLITE: SQLite version linked by Python; RD-Q-58 grade decision** (plan 1898) -> **OBSOLETE**
- Why: The decision was REMOVED by RULES-REVIEW #24. The project stays on its current SQLite.
- Change: FN23 only records the version and grade.
- Protection that remains: Version recorded.
- Evidence: readme-answers l.2157-2161 (#24); PLAN.md l.2123.

**CROSS/U10-ARCHIVE-COPY: Router copy of mirror.py and start-recorder.sh equals the local copies** (plan 1911) -> **SIMPLIFY**
- Why: start-recorder.sh, tape_recorder.py and venues.py are now tracked on main and deployed through the manifest with tests and self-check, which enforces equality. Only mirror.py is still outside the manifest.
- Change: Add mirror.py to the deploy manifest instead of a one-off SSH diff.
- Protection that remains: Governed deploy with rollback.
- Evidence: .cache/sync-router/manifest.json entries (start_recorder, tape_recorder, venues; no mirror).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| CROSS/LAW-2: Phase order; V17-V20 GREEN plus user approval; EARLY SLOT tasks only, read-only to the exc | KEEP | Phase order (M§84/85) is a binding user rule. Two later decisions only change the wording. |
| CROSS/LAW-3: Exchange read-only except via the Phase 5 order manager; FakeBinance/SimExchange in tests; | KEEP | LIVE boundary and no real order in tests are on the KEEP list. |
| CROSS/LAW-4: Hard limits class H, AI reach NEVER, HUMAN only via limits.set; no AI path to core.sock ve | KEEP | Money limits and AI authority boundary are core KEEP items (amended for multi-venue by C13, P17 AMENDMENT 2). |
| CROSS/LAW-5: Secrets never in code/tests/logs/portal/SSE/e-mail/prompts; canaries; keys typed by him at | KEEP | Secrets/vault is on the KEEP list. |
| CROSS/LAW-6: Honesty in the portal: no simulated figure as his money, every number has an age, stale gr | KEEP | Cheap. It protects him from being misled about real money (M§55, M§73, M§83). |
| CROSS/LAW-7: No downloads without his explicit yes; pinned assets carry a sha256 manifest | KEEP | Supply chain and image hashes are KEEP items. Two later decisions already narrowed this rule. |
| CROSS/LAW-8: Portal code rules: static React+TS assets, escaped text, exact CSP, Decimal strings, POST  | KEEP | These are real web-boundary protections for GO LIVE, Close All and settings actions. PORTAL-REACT-TS has already updated them. |
| CROSS/LAW-9: Static pins (verb lists, key registry, code catalogue, SCOPE rows, import-linter contracts | KEEP | These pins encode the real authority surface (which verbs exist, AI reach). They are architecture contracts, not in-process self-tamper checks. |
| CROSS/LAW-11: RouterOS commands labelled run/do-not-run, syntax-checked with /console/inspect, policy re | KEEP | RouterOS acts are the user's own. The checks are cheap and prevent a broken boot script. |
| CROSS/GATE-A-LEGS: Gate leg (a): tools plus the full pytest suite in legs A and B; ledger-exact while scripts | ALREADY_DONE | origin/main scripts/linux_gate.py l.18, l.260-271, l.5770-5771; git ls-tree origin/main scripts/ has no linux_ledger.json; readme-answers l.2151-2153. |
| CROSS/GATE-B-ARM64: Gate leg (b): linux_gate.py arm64 for every task marked arm64; extends ARM64_SPOT_TESTS | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): Nothing is cut. The draft's 'router-specific' list (CPU/timing, store, signing, supervisor, release tool) is exactly the plan's own arm64 marking (l.696), and main's arm64 command already runs natively (linux_gate.py l.5784). So this is KEEP with a text update: |
| CROSS/GATE-DONT: Do not retry a failure away, raise a skip ceiling or add a ledger entry; a non-reproducing | KEEP | This is the NO GUESSING rule. The ledger clause is moot now that the ledger is gone. |
| CROSS/LA-1: Archive mirror fixes on the router (resume at start, atomic manifest, stage complete only  | ALREADY_DONE | .cache/archive/mirror.py l.28-36, l.95, l.120-127, l.365-420; origin/main deploy/router/start-recorder.sh l.43-58; handoff-archive HANDOFF-history-20261118.md l.2015; manifest entries list (no mirror). |
| CROSS/LA-2: Recorder fixes R-1 atomic gzip rollover, R-2 torn-tail cut + fsync per second, R-3 gap row | ALREADY_DONE | origin/main deploy/router/tape_recorder.py l.66-77, l.203-264; commit 45892c1f57; .cache/sync-router/manifest.json entry 'tape_recorder'. |
| CROSS/LA-4: Before the vault key exists (R4): sign out and remove the trial AI CLIs and logins under / | KEEP | Real OS-isolation SAFETY item. AI CLIs with network and logins must not share a container with the vault or trading key. The six CLIs and their sign-ins are still in trader-vps (preserved by AUTOSTART). |
| CROSS/LA-5: Interim RouterOS start script (RS3-lite) with NTP wait; e-mail line deferred to FN33 | KEEP | Starting the bot with a wrong clock is a real trading risk. The script is cheap and the user runs it. |
| CROSS/LA-NOTICE: Every LA step that touches the router is told to him in Arabic before it runs | KEEP | Session rule, and cheap. |
| CROSS/HX1: Secrets and exfiltration: canaries through every sink; SMTP password and heartbeat URL onl | KEEP | Secrets and external (AI-process) input validation are KEEP items. Socket attacks come from a separate process, not from in-process self-tamper. |
| CROSS/HX2: Web adversary: XSS via AI/peer/card/news/exchange text, bidi/homoglyph, CSRF, DNS rebindin | KEEP | Real external attack surface on the money controls. SSE exhaustion guards the router's real CPU budget. Each case is cheap. |
| CROSS/HX3: Order path and authority: manual bypasses, forged arm_/dec_ or widened/expired authority ( | KEEP | Money and authority. Forged authority_ref comes from external brains via brain.sock (resolved in core's ArmingBook/PlanBook, l.1352), so it is external validation, not self-tamper. |
| CROSS/HX5: Deployment and supply chain: tampered bundle/image tar, rollback across schema, old image  | KEEP | Image hashes, durable data across versions and alert-path failure are real risks on his router. |
| CROSS/HX6: Honesty: no simulated figure as money (pages, e-mails, CSV), benchmark never reaches a req | KEEP | Cheap static checks of LAW-6. The latency facts behind the 'from home' sentences are still true (readme row 166). |
| CROSS/LIVE-LOCK: After VX the live lock opens (phase.live_requires 20); GO LIVE waits only for his ONE pres | KEEP | LIVE only with the user's word. |
| CROSS/Q-HEADER: Defaults taken unless he objects; SAFETY/DOWNLOAD items need his own act or explicit yes | KEEP | Matches the standing instruction and AMENDMENT 1 (ask at the step that needs it). |
| CROSS/Q3: Live lock: real money only after all 20 phases and the hardening round | ALREADY_DONE | readme-answers row 203; l.512 (real money at first GO LIVE); l.2040. |
| CROSS/Q4: Updates while LIVE: UPDATE_HOLD, resume after health gates, no new press | ALREADY_DONE | readme-answers row 203. |
| CROSS/Q5: (SAFETY) Resting entries in LIVE only after the exchange-side stop is proven | ALREADY_DONE | PLAN.md l.1919, l.1933; readme-answers row 203, l.2143-2145, l.2187-2190. |
| CROSS/Q7: His manual orders follow the same staged allocation (ladder step) and limits | ALREADY_DONE | readme-answers row 203, l.2157 (#44), l.2041. |
| CROSS/Q10: Portal TLS by a small private CA | ALREADY_DONE | readme-answers row 203; PLAN.md l.1942. |
| CROSS/Q11: (DOWNLOAD) snapshot.debian.org pins | ALREADY_DONE | readme-answers row 203. |
| CROSS/Q12: Apply the archive-mirror and recorder fixes now (LA-1, LA-2) | ALREADY_DONE | readme-answers row 203; origin/main deploy/router/tape_recorder.py; .cache/archive/mirror.py. |
| CROSS/Q14: Do not back up the AI login folders | ALREADY_DONE | readme-answers row 203. |
| CROSS/Q15: A brain CLI that breaks under the seccomp filter stays DISABLED | ALREADY_DONE | readme-answers row 203. |
| CROSS/Q16: His conditional manual entries are held by the program | ALREADY_DONE | readme-answers row 203, l.2157; PLAN.md l.1824. |
| CROSS/Q17: He may close a brain-managed position; widening its stop stays impossible | ALREADY_DONE | readme-answers row 203; PLAN.md l.2124. |
| CROSS/Q19: Paired-device cookies 30 days idle, 180 days max | ALREADY_DONE | readme-answers row 203. |
| CROSS/Q20: Display: Riyadh time, UTC reset shown as 03:00, Latin digits, Trade dark/others light | ALREADY_DONE | readme-answers row 203, l.1867-1876. |
| CROSS/Q21: Off-router backups: daily encrypted file downloaded from the portal, weekly reminder | ALREADY_DONE | readme-answers row 203. |
| CROSS/Q22: Dedicated vendor accounts for the brains | ALREADY_DONE | readme-answers 2026-10-24 'One dedicated account per provider' (l.960); PLAN.md l.2037-2038. |
| CROSS/U10-BIN-STOP: closePosition STOP_MARKET algo while flat; auto-cancel after a TP closes the position | KEEP | Still unverifiable without a live order. Settled by DR-9-V, which runs automatically after GO LIVE. S6 orphan cancel stays meanwhile. |
| CROSS/U10-BIN-KEY: 90-day expiry and a documented expiry field | ALREADY_DONE | PLAN.md l.1977-1982, l.2033-2036. |
| CROSS/U10-ROS-OPEN: RouterOS items still open: container add file= needs ftp policy in a script; :execute surv | KEEP | These only matter if FN33's upgrade.rsc runs as a script; the user adds containers by hand at the terminal without trouble. The e-mail log check protects secrets. |
| CROSS/U10-HW-ENV: Container env values in /export, binary backup, /system/history | KEEP | The vault key lives as a container env value (Linux port approval), so exposure matters for secrets. |
| CROSS/U10-HW-DRILLS: Flush honesty of the SanDisk SSD Plus (DR-2, 12 cuts); time from power restore to RUNNING  | KEEP | Durability on the real disk and recovery time are KEEP items and need the real hardware. |
| CROSS/U10-HW-MOUNT: Mount options RouterOS uses for nvme1 (barrier, data mode) | KEEP | It bears on durability, and settling it costs one read-only line. |
| CROSS/U10-HW-KERNEL: Kernel backports and seccomp/io_uring behaviour of Bun, Node and Codex under ENOSYS | KEEP | Partly settled: all six CLIs answered real headless canaries on the router (2026-10-24) without the ai filter. Behaviour under the filter is still open. |
| CROSS/U10-PHONE: iOS Safari trust of a private CA with IP SAN; __Host- cookie on an IP host; SSE through Wi | KEEP | Only his phone test at FN35 settles these. |
| CROSS/U10-PORTAL-CPU: Portal CPU, memory and loop lag on the CCR2116 | KEEP | Router performance is a first-class requirement (LEGENDARY-HOME-ROUTER-20261120). |
| CROSS/U10-RISK-LATENCY: arm64 latency of RiskEngine.evaluate for a manual intent (FN6 arm64 probe) | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): Nothing is cut: the FN6 arm64 probe simply runs natively, as main's arm64 command already does. It is still needed. The manual-intent path to commit must fit the 30 s approval window (APPROVAL-VALIDITY-30S), and the PAPER-path figure does not measure a manual i |
| CROSS/U10-ACCT-UPDATE: ACCOUNT_UPDATE field list (no liquidation price) | ALREADY_DONE | PLAN.md l.1992. |
| CROSS/U10-STARLETTE: Starlette TestClient with httpx2 | ALREADY_DONE | PLAN.md l.1993. |
| CROSS/U10-ZSTD: compression.zstd in the Python 3.14 base | ALREADY_DONE | PLAN.md l.1983, l.2041. |
| CROSS/U10-GMAIL: Gmail app-password availability and consumer sending limit | KEEP | The rules and the limit are VERIFIED. Whether his own account qualifies is checked at the FN34 setup. |
| CROSS/U10-HEALTHCHECKS: healthchecks.io e-mail alerts on the free plan | ALREADY_DONE | PLAN.md l.1995. |
| CROSS/U10-ARCHIVE-REPUB: Re-published archive files: content or only upload time changed | KEEP | Low cost. mirror.py already keeps both sha256 values and quarantines. |
| CROSS/AM1: AMENDMENT 1: max_total_loss_fraction display and human-only stops with 6-hourly e-mail; DR | KEEP | Loss limits, kill/stop states, mandatory alerts and LIVE boundaries are KEEP items. |
| CROSS/AM2: P17 AMENDMENT 2: multi-venue (Exchanges page, per-venue rows/keys/egress/guards, DR-9-V) a | KEEP | These are FN-level scope changes reviewed with each FN in the other parts. Nothing here is self-tamper. |
| CROSS/AM3: P17 AMENDMENT 3 SAFE BOX: GO LIVE/settings move to safe box, sender in sbox, CA in sbox wi | KEEP | OS isolation, secrets, the safe box and its MANIFEST are KEEP items. The details belong to FN12/16/17/18/31-35 in the other parts. |
| CROSS/AM-FV: P17/LX AMENDMENT FV: GO LIVE package shows the product switch matrix read-only; FV egress  | KEEP | Display and egress scope from a user decision. |
| CROSS/VERIFY-LANE-D: Verification 2026-10-23 (lane D) and its review corrections: 39 facts checked | ALREADY_DONE | .cache/verify-20261023/p17-linux/INDEX.md (cited at PLAN.md l.1973, l.2029). |
| CROSS/P17-13: Core memory baseline on the router (lane D NOT WEB-VERIFIABLE, B12 measurement) | KEEP | Added by the skeptic (missed by the draft). |
| CROSS/P17-04: Pre-live page shows the P5 verification results (lane D STILL UNVERIFIED pointer) | KEEP | Added by the skeptic (missed by the draft). |
| CROSS/OPEN-Q-REDUNDANT: Draft open questions on HX3/Q7 (ladder) and LA-4 (CLI removal) ask what is already recorde | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (for the phase owner; none blocks approval)

- Apply the FINAL-TRAIN scheme to Phases 17-20 (per task: pre-gate plus focused import-graph legs; per phase verifier: one x86 whole gate plus one native router A/B run; mutants once on x86, rerun only when their inputs changed)? Recommended: yes. The ONE-FINAL-TRAIN decision named only the Phase 5/6 PRs, so this needs his approval.
- Replace the six separate adversary agents of the hardening round with one independent reviewer who walks all six HX checklists and attacks only the cases no FN test covers? Recommended: yes (Lean agent use, SPEEDUP-13 #8).
- Q2: re-create the phone WireGuard peer before GO LIVE, even though on 2026-10-15 he chose not to rotate? Recommended: yes, asked once at the GO LIVE step.
- Q6: download the two Arabic fonts? The 2026-11-08 design reaffirmation requires bundled local fonts, but law 7 still needs his explicit yes. Recommended: yes.
- HX3/Q7: confirm that ONE-LIVE-RUNG-20261113 removes the capital ladder of step-ups, so 'ladder unfreeze' becomes 'nothing raises the live share above the one rung'. Recommended: yes.
- LA-4: confirm that the six CLIs and his dedicated-account sign-ins leave trader-vps before any vault or trading key enters it, with the brains re-signed through the portal into trader-brain. Recommended: yes (brain plan Q12).
- LA-5: does the current start-trader-vps script already wait for NTP? He prints it once (a read-only RouterOS act).
