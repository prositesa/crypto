# Phase 20 and the path to "deployed on the router and trading": read-only map

Author: Claude 85437152 (win-naji), 2026-10-29 ~17:15 +0300. Read-only. No git write, no router
contact, no gate run, no credential file opened. Only this file was written (git-ignored .cache).

Scope: Phase 20 (Linux router deployment and updates, FN30-FN35, the hardening round HX1-HX6 + VX)
and every step from today to (A) the product image running on trader-vps, (B) PAPER running there,
(C) LIVE armed by the user.

Dependency classes used below:
- CODE: needs a component that is not on origin/main (named, with its branch or PR, or "none").
- MERGED: already on origin/main; not a blocker.
- FORMAL-ONLY: needs only an earlier phase's formal exit; no longer a blocker (readme-answers
  2026-10-29, "Phases close as soon as they do not depend on 5/6").
- CALENDAR: wall-clock soak or observation time.
- USER-ACT: router command, sign-in, key entry, approval, purchase or paid step. His alone.

UNVERIFIED means I could not check it from files.

---------------------------------------------------------------------------------------------------

## 0. Sources read (all at origin/main = 49bafc04c unless named)

- `git fetch origin` at ~17:05. origin/main moved during the read: 568a33b1a (user gives Claude
  phases 5-20), then 49bafc04c (17:00, Codex "stop ROOT and hand off all unfinished work to
  Claude"). The local main checkout is also at 49bafc04c, clean.
- docs/HANDOFF.md (9488 lines): Arabic summary, Now (lines 26-124), work board (125-288).
- docs/spec/readme-answers.md: 2026-10-15 rows (Linux D1-D5 row 132, row 160 fixed IP, row 181
  "Phase 17-20 plan and its defaults"), 2026-10-26/27 router sections, the three 2026-10-29
  sections and Codex's 49bafc04c note.
- .cache/p17-design/PLAN.md: section 3.4 (C24-C36), 4.1, Phase 19 FN23-FN29 (:1377-1503),
  Phase 20 FN30-FN35 (:1505-1611), hardening round (:1614-1675), Q1-Q22 (:1754-1843),
  AMENDMENT 3 SAFE BOX lines (:1938-1951).
- .cache/linux-design/PLAN.md: L9-L12, H1-H3, V (:425-631), user decisions/acts (:632-648),
  router commands R0-R7 (:650-725), amendments 3, 5, 6, FV, verification 2026-10-23, C3
  reconciliation 2026-10-26, L10 contract v1, L9/L10 GID clarification (:917-928).
- .cache/ROADMAP.md: S3 (:271-293), S6 (:328-369), S7, S10, S12 (:460-491), S13 (:493-497),
  "not on the GO LIVE path" (:499-506), section 3 (:526-532), section 6 (:665-695), LA-FV1 (:709-716).
- .cache/brain-design/PLAN.md: BR0-BR7 and P0 (:208-298).
- .cache/si-design/PLAN.md: "All his touchpoints" (:864-887), SI9 (:2091+).
- docs/DEPLOYMENT_DESKTOP.md (current target, decisions, wizard DP-W1..W10, section 9).
- docs/README.md phase rows 15-20 (:228-233) and RD-S-06 (:19).
- Code on origin/main: deploy/router/** (8 files), scripts/sync_state.py deploy (:3239-3360),
  src/trader/sys/service/*, src/trader/config/keys.py (:119-147), src/trader/config/phase_gate.py.
- .cache/sync-router/manifest.json and inventory.json (files only).
- PR25 (codex/p6-supervisor-runtime 101593c92), PR30 (kimi/p20-first-run-wizard 87d3b4415),
  PR34 (kimi/p20-release-model 806143dd0) with `gh pr view` and `git diff/merge-tree`.
- PR25 evidence: .cache/continuation-20261024/p6-supervisor-runtime/image-integration-v1/
  (couplings-and-unmet.json, container-controls-v1/couplings-and-unmet.json,
  core-real-runtime-v1/assessment.json and native-fixture-current-state.json).
- Worktree status (porcelain) and sync-wip refs of the PR25, PR30, PR34 and phase-19 lanes.
- Claude memory project_ai-trader-desktop.md (router state lines 440, 4535, 4717, 6018).

Not read (UNVERIFIED): the P17 "deployment report" that defines RS1-RS12 in full (RS7's content is
not in any file I found); the SI plan's full visit-1 block text; P12/P13 paper campaign lengths.

---------------------------------------------------------------------------------------------------

## 1. Where things stand now (facts)

### 1.1 Owners

- User, 2026-10-29 (readme-answers "Claude takes every phase from 5 to 20", 568a33b1a): Claude owns
  phases 5-20, including PR20, PR25, PR41 and Kimi's PR26/27/29/30/33/34/36. Goal: every phase closed,
  product deployed through `scripts/sync_state.py deploy`, PAPER first, then trading. Claude asks
  only for his acts: router commands, sign-ins, his exchange keys, unapproved paid steps, GO LIVE.
- Codex ROOT 01a18144 stopped at 17:00 (49bafc04c). Its handover covers P5/P6 only (PR41 PAPER
  bridge: last failure "sim.order fixes SIMULATION while profile is PAPER"; an UNAPPLIED cached
  patch; file .cache/continuation-20261024/p5-e15-paper-venue-v1/root-user-directed-claude-handoff-20261029.json).
  It says nothing about PR25, L9/L10 or the router, and it states the handover "is not ... deployment
  on the router". PR25's last commit is 2026-10-27 04:07 (ROOT Codex 01a16a93 rows).
- Kimi Code idle since 2026-10-29 03:03 (provider HTTP 429). PR30/PR34 untouched since 10-27.

### 1.2 The router today

- Container trader-vps runs image 0.1.2 on nvme1 (memory 2026-10-15 13:10, line 4535; deploy/router
  README on main). It has start-on-boot=yes and restart-policy on-failure. P17 C24 wants
  start-on-boot=no plus a start script; LA-5 "RS3-lite" was to be given to him: status UNVERIFIED.
- What runs inside: the temporary tape recorder, venue recorders and archive scripts as trader 1000.
  `.cache/sync-router/manifest.json` has 12 entries (recorder, venues, kraken key check, xv replay),
  all files under /home/trader, /data/recorder, /data/archive. `auto_deploy` is false.
- inventory.json (2026-10-24) lists 47 files: those 12, AI probe captures, ai-setup scripts,
  binance/okx/kraken key-check scripts, ollama metadata.
- HANDOFF Now line 93 ("Runtime / router"), decoded: on 2026-10-26 the user was home; SSH from
  Windows reached the router (Linux 5.6.3 aarch64); all 12 registered files matched the router byte
  for byte at 16:40:48 UTC; nothing was re-copied; 5 inventory differences are not pending source;
  a manual sync hit LOCK_BUSY and was respected; 7701 refused cache deletions were not pushed;
  PR23 (core service), L9 (image) and E3 were "not release eligible"; router writes only via
  `sync_state.py deploy`; no LIVE, no paid calls. Board row "Router synchronization deferral" is the
  older 04:51 check of the same day.
- No trading product (core, portal, release) is installed. trader-brain, trader-sbox and
  trader-workshop do not exist yet (memory lines 440 and 6018 call trader-brain "future"; no record
  of BR0-BR5, P0 or SI9 visit 1 being run). Six AI CLI sign-ins were done inside trader-vps as
  trader (HANDOFF Now line 106), as trials.

### 1.3 What the deploy tool can and cannot do

`scripts/sync_state.py deploy` (main, :3239-3360): for each manifest entry it runs the entry's test
locally, `scp`s ONE file to `trader@172.31.0.2:<dst>.sync-new`, moves it in place keeping
`.sync-prev`, runs the `after` self-check, rolls back on failure, then runs `restart`.

It cannot: import a container image, change RouterOS envs or mounts, create containers, or write
`/data/releases` in the new image (owned by deploy 1003:1004; container check C4 says trader 1000
must NOT be able to write releases). The L10 design pushes release bundles over
`ssh deploy@172.31.0.2` (ForceCommand trader-release), a different account and key. So the user's
rule "deploy through sync_state.py deploy" (readme-answers 2026-10-27 and 2026-10-29) needs a CODE
change: a release-bundle path in sync_state.py (or a recorded exception). Image imports stay his
RouterOS act.

### 1.4 What is on origin/main for deployment

- deploy/router: Dockerfile, entrypoint.sh, profile.sh, sshd_config, to_docker_archive.py,
  .dockerignore, README.md (image 0.1.2, single user trader) and brain_spawn_helper.py (269ed3c64).
  No supervisor, wrappers, health script, trader_release, bootstrap.toml. No RouterOS kit
  (.rsc files: none on any ref).
- src/trader/sys/service (L8 core service, PR23 merged 3c7258f7): one writer, vault STATE, public
  MarketHub, read-only market verbs; "no core schema or settings-row repository yet" (app.py:1-6).
- src/trader_dash: empty package (only __init__.py, py.typed). No portal app on any branch.
- scripts/linux_gate.py: subcommands image, gate, pytest, tool, arm64, lock, run. No `container`,
  `bundle` or `deploy` subcommand (L9/L10 plan asks for them; PR25 also lacks them).
- src/trader/config/keys.py:119 `LIVE_LOCK_PHASE = 19`, :121 `PHASE_COUNT = 20`; :142-147
  `PHASE_EXIT_NAMES` registers phases 1 and 4 ONLY. Same on PR41, PR31, PR45, PR28.
- The phase_gate table exists only on PR41 (`src/trader/store/migrations/0001_core.sql:871`). No
  writer of phase_gate rows found on main or PR41 (grep only; UNVERIFIED beyond that).

### 1.5 PR25: Linux image 0.2.0 and the release channel (L9 + L10)

Branch codex/p6-supervisor-runtime, head 101593c92 (2026-10-27 04:07), draft, 32 files, +11038/-61,
86 commits ahead and 404 behind main. `git merge-tree` against main: conflicts in AGENTS.md,
docs/HANDOFF.md and pyproject.toml only (pyproject: one package-data block for trader_safebox).

Files: deploy/router/{Dockerfile, entrypoint.sh, sshd_config, bootstrap.toml, health.sh,
wrappers.sh, supervisor.py (1101 lines), supervisor_image.py, release_manifest.py (795),
trader_release.py (883)}, scripts/container_checks.py (2026), scripts/deploy/build_bundle.py (556),
src/trader_domain/brain_work.py, src/trader/config/bootstrap.py, tests/unit/deploy/* (7 files).

What it really is (decoded from HANDOFF Now lines 84, 85, 90, 91 and the evidence files):
- L9 source "0.2.0 (not built or accepted)" (its own README). Accounts trader 1000, core 1001,
  portal 1002, deploy 1003; groups coresock 1004, supctl 1005. PID 1 stays the 0.1.2 sh; it starts
  a stdlib supervisor; the vault key goes on fd 3; root-only wrappers trader-vault/trader-ctl.
- Default state is "SSH only, HELD_RELEASE_DECLARATION_UNAVAILABLE": core and portal are not started
  until L10 declares them.
- L10: bundle builder and release manifest exist; the receiver can `install`, `status`, `list`,
  `have`. `activate`, `rollback`, `logs`, `backup`, `pair` all return
  `{"state":"HOLD","reason":"NATIVE_RUNTIME_VERB_UNAVAILABLE"}` (trader_release.py:854-883). The
  receiver is built with facts=None and broker=None.
- Proven on a real ARM image on the laptop (not the router): a one-integer fix f5eadf05f made
  /data/releases owned 1003:1004 mode 0755 (image id 1c551e40, review 8257eb82 closed with 0
  findings); the real L8 core ran under uid 1001 with NoNewPrivs 1 and zero capabilities; 4 key
  cases, C6 (kill -9 during vault writes, 50 times) and C7 (key rotation with NEXT, 3 states) passed.
- Decoding the dense HANDOFF tokens: "11PASS28ecbfd1" = 11 tests passed, result hash 28ecbfd1;
  "CLOSED0" = an independent review closed with 0 open findings; "NNP1/caps0" = no-new-privileges on,
  zero capabilities; "A61distinct = R5A59+R6A1+R7A1" = 61 distinct cases counted across three runs,
  not one fresh run of 61; "NOTRUN" = not run; "UNQUALIFIED" = a result that may not be counted.
- Still open (couplings-and-unmet.json 2026-10-26 20:23, partly overtaken by the 10-27 HANDOFF):
  L10_SERVICE_DECLARATION (no schema for core/portal argv in the manifest),
  VERIFIED_RELEASE_WRAPPER_COUPLING, WATCHDOG_REGISTRY_DELIVERY, PORTAL_LISTENER_BOOTSTRAP_CONSUMER,
  C3 (key may remain in RouterOS/Docker Config.Env; scoped C3 rows were reconciled in the Linux plan
  2026-10-26 but not measured), C4 ptrace check "FAIL" not diagnosed (assessment.json), C5 calm
  restart on missing/wrong key "awaits real producer", full C1-C7 and image signals, SI9 roles,
  data migration of the existing /data, router release. Release schema facts: E4 store gives
  core v1 / paper v2 (on PR20/PR41, not main); "market None, never invent 0/1".
- Worktree: C:/Users/NSDAA/.codex/worktrees/p6-supervisor-runtime holds only `.codex-worktree-name`
  (the checkout is gone). sync-wip/win-naji/codex/p6-supervisor-runtime 1eec13b59 (10-27 00:46) is
  superseded: every line it added is in the branch head.

### 1.6 PR30 and PR34: the two Phase 20 pure models

- PR30 kimi/p20-first-run-wizard 87d3b4415, draft, 3 files: src/trader_domain/wizard_model.py
  (150 lines) + test (149) + HANDOFF. HANDOFF Now 74 decoded: 21 tests pass on both pytest legs,
  105 architecture tests pass, Ruff/format (1095 files), mypy (1070), 32 import contracts and locks
  green. No secrets, UI, provider calls, router or mode switch. "Bounded preparation, not FN34 or
  Phase 20 acceptance; full gate, review, deploy open." Merge-tree: only HANDOFF conflicts.
  Worktree .claude/worktrees/kimi-p20-first-run-wizard clean; sync-wip 832c7604f equals the head.
  Gap (PLAUSIBLE): the model has the 10 steps plus email_ready and safety_ready, but no state for
  P17 AMENDMENT 3's added steps ("pair your phone with the safe box", "install the new safe-box root
  certificate"); check against FN34 as amended (P17 :1950) before merge.
- PR34 kimi/p20-release-model 806143dd0 (source 4ed9cd1d4 + one HANDOFF commit), draft, 3 files:
  src/trader_domain/release_model.py (216) + test (189). HANDOFF Now 76 decoded: first 23 tests
  passed per leg; a "before" test showed a release could jump straight to ACTIVE; ordered G1-G8
  history, ACTIVE and brain-disarm rules were added; final 24 pass per leg, tools green; the
  complexity and line-length REDs on the way are kept as history. No activation, deploy or router.
  "Not FN31 or Phase 20 acceptance." Merge-tree: only HANDOFF conflicts. Worktree clean; sync-wip
  ffe861f35 differs from head only in one HANDOFF line.
- Arabic summary line 22 says the same for both.
- Work board rows 36/38 still say "phase 20 itself is not taken over"; 568a33b1a's readme section
  replaces that ("This replaces ... the 'phase 20 is not taken' line"). The rows need updating.

### 1.7 Live lock: 19 or 20 (conflict to record)

- Code on main: `phase.live_requires` default 19, range 19..20; `live_lock_open` needs passed
  phase_gate rows for 1..live_requires (phase_gate.py:60-80). README RD-S-06 and row 19: "a pass
  unlocks GO LIVE (AR-D-04)".
- P17 plan C8/Q3 (:353-357, :1768) and readme-answers row 181 (2026-10-16, defaults taken):
  "Q3 real money only after all 20 phases and the hardening round"; FN0 is to set the default to 20;
  "After VX the live lock opens (phase.live_requires 20)" (:1675).
- readme-answers 2026-10-29 (568a33b1a) point 3: "The software live lock stays (RD-Q-03: phases 1
  to 19 passed before GO LIVE)".
- ROADMAP :505 (2026-10-15, before the P17 plan) put Phase 20 "not on the GO LIVE path".
- Reading: the 2026-10-16 Q3 decision is the more specific and stricter one, and FN31/FN32/FN35
  (rollback, backups, router drills) are what makes LIVE safe on the router. Recommended: keep 20 as
  the target and record a one-line clarification in readme-answers. Either way it gates only his
  GO LIVE press, not deployment or PAPER.

---------------------------------------------------------------------------------------------------

## 2. Phase 20 parts: status and real dependencies

Phase 20 definition: P17 PLAN :1505-1611 ("needs V19 and his approval"), README row 20
("Clean Linux deployment, upgrade keeps the database, removal. Keys: clean_installs = 3;
upgrade_preserves_data = true"), DEPLOYMENT_DESKTOP "Current deployment target" (Phase 20 delivers
Linux service deployment, updates and the ten-step wizard; no Windows installer).

Under the 2026-10-29 rule, "needs V19" is FORMAL-ONLY wherever a part uses no Phase 19 component.

| Part | What exists | Real dependencies (class) | Can start now |
|---|---|---|---|
| Base: L9 image 0.2.0 | PR25 source, partly proven on laptop ARM | CODE: finish PR25 (rows in 1.5). MERGED: L6 vault, L8 core (PR23), L1-L7 (PR18). Release schema facts: CODE PR20/PR41 (E4 core v1/paper v2) for a bundle that carries a schema; the L8-only core has no schema (LX-01) | Yes (Claude owns PR25) |
| Base: L10 release channel | install/status/list/have work; activate/rollback/logs/backup/pair HOLD | CODE: PR25 continuation; `linux_gate.py bundle/deploy/container` (none anywhere); sync_state.py release path (none) | Yes |
| FN30 Image 0.3.0 | nothing | CODE: L9/L10 (PR25); FN26 Phase 19 supervisor watchdog, PID 1 rule, start order, tape/archive services uid 1006 (no branch); image-receive verb + C15-C17 (none); SI roles ROLE=sbox/workshop and the exit-78 on TRADER_VAULT_KEY in trader-vps (LX AMENDMENT 6, SI9: none); ROLE=brain image 0.2.1 (BR-B10: none). Q11 decided: no snapshot.debian.org pins (readme row 181). Two identical --no-cache builds: UNVERIFIED (P17-07) | Only after L9/L10 settle (same files as PR25) |
| FN31 Activation pipeline | PR34 release_model (pure L0) | PR34: no real dependency -> close now. Runtime part CODE: trader_release activate with G1-G8 (PR25 is HOLD); admin/api/release.py needs P5-E17 AdminApi (none); UPDATE_HOLD needs P5-E16 LiveGate (none) and P19 FN25 (PR33 is L0 only); G3 store schema (PR20/PR41); G5 protection verified (P5 E12/E13: none on main); G6 hub READY (MERGED, Phase 3); G7 portal /healthz (L12/P17: none); pre-activation snapshot (P19 FN27: none) | L0 now; runtime later |
| FN32 Off-router backups (.tbk1) | nothing | Format layer: MERGED inputs only (L6 vault, cryptography) -> can start now. Contents: daily snapshot (FN27, none), portal CA/leaf (FN17 P18 / SI9 tls.portal_leaf, none); P17 AMENDMENT 3: encrypt to the sbox X25519 key and a separate sbox export (SI9, none); backup.export verb (P5-E17, none); `backup-pull` (PR25 "backup" verb is HOLD); weekly reminder e-mail (FN12 sender in SI7, none) | Format layer only |
| FN33 RouterOS kit and monitoring | nothing (no .rsc on any ref) | Static kit: no dependency -> can start now (start-trader, watch, alert, upgrade, stop-trader, ups .rsc; README Arabic/English; tests/unit/deploy/test_routeros_static.py), with the AMENDMENT 3 order (sbox first, then vps, brain +20 s, workshop +60 s) and LA-5 RS3-lite. Monitoring page: CODE P17 FN13 (none). Syntax facts: USER-ACT RS0 /console/inspect output (P17 :1855-1875) | Static part now |
| FN34 First-run wizard | PR30 wizard_model (pure L0) | PR30: no real dependency -> close now (after the AMENDMENT 3 check). Runtime: CODE admin/api/wizard.py (P5-E17 AdminApi), static/wizard.* (P17 portal), e-mail step `trader-safebox mail set` (SI7/SI9), phone pairing and new root certificate (SI8/SI9), provider steps (P7-P9, BR-B11 portal sign-in), exchange key step (SI4 merged pieces + SI9 sbox wrappers). USER-ACT at run time (every key, sign-in and mail entry) | L0 now |
| FN35 Rehearsal, rollout, drills, V20 | nothing | CODE: FN30-FN34, P19 FN29 drill kit (none); SI28 runs with it. USER-ACT: RS0, RS1, RS3, RS4, RS5 dry run, RS7 (content UNVERIFIED), RS8, RS9 (needs a UPS), e-mail setup, DR-1..DR-8, D1-D6, phone CA pairing test. CALENDAR: DR-3 12 power cuts, G8 10-minute stability per activation | No |
| Hardening HX1-HX6 + VX | nothing | after FN35/V20; SI28, HSI1-HSI7, HSI-FIX, SI-V2 (ROADMAP :481-491) run with or after it. VX writes the phase_gate row 20 evidence | No |
| Phase 20 exit | nothing | CODE: register phase-20 exit names (clean_installs, upgrade_preserves_data, ...) in keys.PHASE_EXIT_NAMES (only 1 and 4 exist); a phase_gate row writer (none found). Evidence: 3 clean installs, an upgrade that keeps core.db, a removal. USER-ACT: his approval row | No |

---------------------------------------------------------------------------------------------------

## 3. The path, step by step

Ordered. "Claude" steps are code and laptop work. "HIS" steps are his.

### A. Product image running on trader-vps (Linux port L9-L12 = the base of Phase 20)

A1. Claude. Re-claim PR25 on the HANDOFF board (rows "P6 L9 ...", "P6 L10 ..."), merge main into
    codex/p6-supervisor-runtime (resolve AGENTS.md, HANDOFF, pyproject), keep every earlier result.
    CODE inside PR25 only.
A2. Claude. Close the open L9 rows: service declaration schema for core/portal in the L10 manifest;
    wrapper coupling to a verified release; watchdog registry delivery; diagnose the C4 ptrace "FAIL"
    (record errno, never relabel); measure the scoped C3 rows; C5 calm restart with the real core;
    C1-C7 and image signals natively on the arm64 image (laptop Docker). MERGED inputs (L6, L8).
A3. Claude. Finish L10: activate (control.sock restart, 120 s health wait, auto rollback after a
    failure or 3 crashes in 10 min), rollback (refused across a newer schema), prune, logs; add
    `linux_gate.py container|bundle|deploy`; two identical bundle builds. CODE PR25.
A4. Claude. Add a release-bundle path to scripts/sync_state.py (push to `ssh deploy@172.31.0.2
    install`, then `activate`, with its own tests, self-check and rollback), so the "only through
    sync_state.py deploy" rule holds. CODE new (no branch). Record it in AGENTS.md/HANDOFF.
A5. Claude. Data adoption plan for the existing /data (0.1.2 made /data trader:trader 0750; 0.2.0
    wants root:root 0755 with per-service folders and never re-owns recursively). Keep the tape
    recorder running across the swap: the FN26 "legacy-tape" supervisor row (uid 1000 while
    /data/recorder/ENABLED exists) or an interim RouterOS start line (HIS). CODE (FN26 piece, none).
A6. Claude. LX-H1 (vault and key-flow adversary, 25+ mutations), LX-H2 (scope tripwires), LX-H3
    (gate twice on x86_64 and arm64; router_selftest kit). CODE, none started.
A7. Claude. Authoritative gate (`C:/Python314/python.exe -I scripts/linux_gate.py gate --label ...`),
    independent integrated review, verified merge of PR25 into main.
A8. Claude. L11 dress rehearsal under arm64 emulation with the RouterOS layout (no key, then key,
    bundle over ssh deploy@, activate, stop within budget, rollback). Build the 0.2.0 image tar and
    record its sha256.
A9. HIS (USER-ACT), given as labelled Arabic blocks, each checked with /console/inspect:
    - make the laptop deploy key `C:\Users\NSDAA\.ssh\trader_deploy_ed25519` (Linux PLAN :656) and
      load it into the Windows ssh-agent like the trader key;
    - copy the image tar to nvme1 (WinBox drag, or scp as his RouterOS admin);
    - R0 read-only prints, plus `/container/config print` and `/ip/dns print` (LX-03, LX-06);
    - optional P0 two-container probe before any vault key exists (brain PLAN :286-298);
    - sign out the trial AI CLIs in trader-vps before the vault key (brain Q12, ROADMAP :681);
    - R1 stop and remove the 0.1.2 container (mounts stay); R2 DEPLOY_KEY env; R3 container add
      on nvme1 with memory 5/6 GiB (P17 C25) and start-on-boot per C24;
    - then (Claude) push the release bundle through the sync_state path from A4;
    - R4 `trader-vault vault new-key` at /container/shell, save tvk1 in his phone's password
      manager, add TRADER_VAULT_KEY env, restart, `vault init`, `vault status`;
    - the Phase 3 market checks with `trader-ctl market ...`.
    Acceptance (Linux PLAN :579-584): stop/start without "not caught, kill immediately";
    `ssh deploy@172.31.0.2 status` shows sshd and core RUNNING, the release, vault state and hub
    readiness; the RouterOS log shows only transitions; market checks exit 0 (or 3, explained).
    -> MILESTONE A: product image 0.2.0 with the L8 core running on trader-vps.
A10. Claude + HIS. L12 early portal (trader_dash app, pairing, TLS from L9): CODE none on any branch;
    overlaps P17 FN0 (PR26 portal_view.py) and FN13. HIS: R5 firewall rule for 192.168.0.100 ->
    172.31.0.2:8443, open https://172.31.0.2:8443, compare the fingerprint, pair.

### B. PAPER running on the router

B1. Claude. Phase 5 code to completion: PR20 (foundation) and PR41 (keyless PaperVenue, PAPER
    financial root; Codex's exact next step is in its 49bafc04c row), then E12-E14, E16 (LiveGate,
    GO LIVE package, STOP LIVE), E17 (AdminApi on core.sock, service composition), E18 (PAPER
    intake), E19, H1-H5, V. CODE: PR20/PR41 open; E12-E19 have no branch (UNVERIFIED whether parts
    sit inside PR20/PR41 under other names; HANDOFF lists "Engine/Guard/Recon/S9" as open).
B2. Claude. Phase 6 runtime: SI5 listener/sign/send, SI6, SI6A, SI7 (mail sender), SI8 (safe-box
    page), SI9 (trader-sbox image and switch-over). PR32/35/37/38/39/40 pieces are MERGED; the rest
    is CODE with no branch. SI9 needs HIS router visit 1 (V0-V8) and the P0 result.
    Note: a keyless PaperVenue does not itself need the exchange key; the plan order still puts SI9
    before P5-E19 (ROADMAP :360).
B3. Claude + HIS. Brain container: BR-B10 image 0.2.1 ROLE=brain (CODE none); CLI bundle downloads
    (approved in advance, readme-answers 2026-10-29 point 4); HIS: BR0-BR5 and every sign-in; then
    BR-B17 "decisions flow to PAPER orders" (CODE none).
B4. Claude. A release bundle with the PAPER-capable core, deployed through A4's path (install,
    activate, health gates, rollback). Schema facts from E4 (core v1, paper v2, market None).
    -> MILESTONE B: PAPER runs on the router, shown as PAPER, never as his balance (readme rows
       "Live account like Binance, no simulated balance shown"; wizard step 9).
B5. CALENDAR + CODE. Phase 12-13 paper engine and evidence (BT-17..BT-22, BT-BH*; PR28 holds part
    of 11-16): campaign lengths UNVERIFIED here.

### C. LIVE armed by the user

C1. Claude. Close phases 5-19 (and 20 under the 20 reading) with phase_gate rows: register exit
    names for phases 2, 3, 5-20 (only 1 and 4 exist), build the phase_gate row writer, record each
    verifier's evidence. CODE.
C2. Claude. Phase 17 (portal, GO LIVE page FN4, e-mail FN12), Phase 18 (FN15-FN22), Phase 19
    (FN23-FN29), Phase 20 (FN30-FN35, HX1-HX6, VX), SI28/HSI/SI-V2. CODE + HIS (drills).
C3. CALENDAR. B18: the FINAL brain must be CALIBRATED (n_eff >= 150) or NO_TRADE
    BRAIN_UNCALIBRATED (ROADMAP :532). Weeks of forecasts after trader-brain runs.
C4. HIS acts before GO LIVE (section 4), then the GO LIVE checklist of FN35 (P17 :1603-1610):
    0.3.x in both containers; router scripts installed and test e-mails received from router and
    core; one off-router export downloaded and one restore drill passed; RS8 done or declined; RS7
    taken; NTP synchronized; the active release hash equals the approved one.
C5. HIS. One press of GO LIVE (P5 AMENDMENT 3; it also binds the safe-box baseline, SI plan :879).
    -> MILESTONE C: LIVE armed by him. Later ladder steps are automatic (readme row 178).

---------------------------------------------------------------------------------------------------

## 4. Every USER-ACT on this path (his alone)

Router (RouterOS, WinBox, /container/shell):
1. RS0 / R0 / BR0 read-only prints and /console/inspect outputs (settle the UNVERIFIED syntax).
2. LA-5 "RS3-lite" interim start script with the NTP wait (P17 :749); later start-trader.rsc (FN33).
3. Image tar copies to nvme1 (0.2.0, then 0.2.1 brain, sbox image, 0.3.0) and each /container/add.
4. R1-R4 (L11), R5 (portal firewall), R6 only if DNS fails, R7 WireGuard later.
5. P0 two-container probe (brain plan; precondition of the SI9 and SI14 kits).
6. BR0-BR5 trader-brain (network, filters, mounts, envs, container).
7. Router visit 1 (SI9): V0-V8 in order, `trader-safebox init`, `trader-vault import-legacy`,
   `trader-vps-check-nokey`; later `trader-vps-retire-vault` after recon MATCH.
8. Router visit 2 (SI14): workshop.rsc, together with the FN30 0.3.0 image import.
9. RS8: re-create the phone WireGuard peer (its keys were pasted in chat; Q2); phone AllowedIPs
   172.31.0.2/32 and 172.31.2.2/32.
10. RS9 with a UPS (Q13, a purchase); RS10 healthchecks.io (Q9, optional free account).
11. RS7 (named in the GO LIVE checklist; content UNVERIFIED).
12. Drills DR-1..DR-8 (DR-3 = 12 power cuts) and D1-D6; DR-9 is automatic after GO LIVE (readme
    row 181, Q5 amended).

Keys, mail, sign-ins (never typed in chat; hidden prompts or sealed forms only):
13. Deploy SSH key on the laptop (ssh-keygen; into the ssh-agent).
14. tvk1 vault key: `trader-vault vault new-key`, saved in his phone's password manager.
15. Binance: revoke the old laptop key; new key made inside the container/safe box
    (`trader-vault key generate binance`), public key pasted at Binance with Reading + Futures,
    withdrawals OFF; Spot/Options only when that product is switched ON (LA-FV1); `key set-id`.
16. Bybit (RSA-2048 made inside), OKX (sealed portal form; "Futures mode" account level), Kraken
    (FV): each key is his act.
17. Static IP decision: Oracle Jeddah relay (needs his card and Pay As You Go) or allow-list the
    PPPoE IP with an e-mail on change (readme row 160; the IP-change measurement started 2026-10-16).
18. Sender mailbox: a Gmail with 2-step verification; two app passwords (program via
    `trader-safebox mail set`, router `/tool/e-mail`, Q8); test mails.
19. Q25: the safe-box page address, decided before visit 1.
20. Phone and laptop: install the new safe-box root certificate (and turn on full trust on iOS);
    pair the phone ("اقتران هذا الجهاز", approve at /container/shell trader-sbox, set the phrase).
21. AI sign-ins: brain CLIs from the portal into trader-brain; one coding CLI by ssh signin@ from the
    laptop after SI14. Q22: a separate Google account for Gemini (recommended).
22. Fund the USDⓈ-M futures wallet; sign the TradFi-Perps agreement only if he wants TradFi.
23. Commit when asked; approve each phase exit (user_approval rows, readme 2026-10-29).
24. GO LIVE: one press.

---------------------------------------------------------------------------------------------------

## 5. Risks and things to settle (found while reading)

- R1 (CODE, real): sync_state.py deploy cannot carry images or release bundles (1.3). Without A4,
  the user's "deploy through sync_state.py" rule and the L10 design contradict each other.
- R2 (PLAUSIBLE): id clash. P17 C26 gives uid 1004 to scout and 1005 to lab; PR25 uses gid 1004
  for coresock and gid 1005 for supctl, and the release root depends on gid 1004
  (linux PLAN :917-928). FN26/FN30 must pick distinct ids before any scout/lab account exists.
- R3: the tape recorder has run since 2026-10-15 inside 0.1.2 as trader. R1 (stop and remove the
  old container) stops it unless A5 keeps it running. A gap in RECORDED data is permanent (DP-13).
- R4: C3 stays OPEN_NOT_WAIVED: a key set as a RouterOS env stays readable to the router admin and
  in PID 1's first environ block. The 2026-10-26 reconciliation scopes it; it must be measured, and
  SI9 later moves the key to trader-sbox.
- R5: Live lock 19 vs 20 (1.7). Record his reading.
- R6: Only phases 1 and 4 have exit names; there is no phase_gate writer. GO LIVE cannot open
  until this exists, whatever the number.
- R7: PR30 may lack the AMENDMENT 3 wizard steps (1.6).
- R8: the router still has start-on-boot=yes from 2026-10-15; the NVMe latches after a dirty power
  restore (memory line 4717), which is why C24 wants start-on-boot=no plus the start script.
- R9: AI CLI sign-ins live in trader-vps /home/trader today; the plan wants them signed out before
  the vault key and re-done in trader-brain.

---------------------------------------------------------------------------------------------------

## 6. Unpublished or loose work found (nothing to discard)

- PR25 Codex worktree folder C:/Users/NSDAA/.codex/worktrees/p6-supervisor-runtime: empty except
  `.codex-worktree-name`. Its sync-wip 1eec13b59 is fully contained in the branch head 101593c92.
- .claude/worktrees/kimi-p19-outage-model: 2 uncommitted files (outage_model.py +4,
  test_outage_model.py +20). Identical to sync-wip/win-naji/kimi/p19-outage-model 7feaca3d7
  (same diff hash f96b5b43). Phase 19, but FN30 needs FN26/FN27 from that phase.
- kimi/p20-release-model: sync-wip ffe861f35 differs from head only in one HANDOFF line.
- kimi/p20-first-run-wizard: sync-wip 832c7604f equals the head's source.
- Codex's UNAPPLIED cached patch for PR41 (P5 scope; see its 49bafc04c row).
- Evidence for L9/L10 lives in .cache/continuation-20261024/p6-supervisor-runtime/ (not in git).

---------------------------------------------------------------------------------------------------

## 7. Exit criteria for Phase 20 (from the plans)

1. FN30-FN34 each leave the authoritative gate GREEN with the letters the plan names (a, b, c) and
   their mutations killed (FN30: layout check skipped, image-receive without a hash; FN31: skip G5,
   activate with LIVE RUNNING, rollback across a schema, lva_ voided by UPDATE_HOLD; FN32: AAD
   without the last-flag, nonce reused).
2. FN35/V20: the gate twice; arm64; container; every mutation of FN30-FN34 twice; the GO LIVE
   deployment checklist (C4 above); his Arabic report.
3. README row 20 keys: clean_installs = 3; upgrade_preserves_data = true; removal works.
4. Hardening round HX1-HX6 with every finding fixed by a test, never by weakening one; VX: gate
   twice, arm64, container, every mutation of FN0-FN35 and HX twice, scope scan, phase_gate row 20.
5. Phase-20 exit names registered and a passed phase_gate row written; independent integrated
   review; verified merges; HANDOFF and shared memory current; his approval row.

---------------------------------------------------------------------------------------------------

## 8. Can Phase 20 close fully now?

No. Phase 20 is the deployment of the finished product. FN31 runtime, FN32 contents, FN34 runtime,
FN35 and the hardening round need Phase 5 (PR20/PR41 and E12-E19), Phase 6 SI runtime and SI9,
the Phase 17 portal, Phase 19 FN25-FN29, his router visits and drills. Only bounded parts can close
now: PR34 (release_model), PR30 (wizard_model, after the AMENDMENT 3 check), the FN33 static
RouterOS kit, the FN32 .tbk1 format layer, and the Linux base (PR25 L9/L10, H1-H3, the sync_state
release path), which leads to MILESTONE A (product image running) without waiting for Phase 5/6.

---------------------------------------------------------------------------------------------------

## 9. Proposed slices (in order; one branch/PR each, disjoint files)

1. PR34 release_model: merge main (HANDOFF only), full gate, independent review, verified merge.
2. PR30 wizard_model: AMENDMENT 3 check (add the two steps if missing), gate, review, merge.
3. PR25 L9: merge main, close the L9 rows (A1-A2), native C1-C7 on arm64; gate; review; merge.
4. PR25 L10 (same PR or a follow-up): activate/rollback/prune/logs + linux_gate container/bundle/
   deploy (A3).
5. sync_state.py release-bundle deploy path + tests + AGENTS/HANDOFF note (A4). New branch.
6. FN26 legacy-tape row and the /data adoption plan (A5), so the recorder survives the swap.
7. LX-H1/H2/H3 hardening and the router_selftest kit (A6), then the L11 rehearsal (A8).
8. Hand him A9 (Arabic blocks) for MILESTONE A; then the L12 early portal with R5 (A10).
9. FN33 static RouterOS kit (incl. the AMENDMENT 3 order and LA-5) and the FN32 .tbk1 format, in
   parallel with 3-8 (new files only).
10. Then the Phase 5 / Phase 6 / brain lanes for MILESTONE B, and FN30/FN31/FN34 runtime, FN35 and
    the hardening round for MILESTONE C.
