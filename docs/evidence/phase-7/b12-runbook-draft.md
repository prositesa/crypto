# Phase 7 B12: dress rehearsal and rollout runbook (DRAFT)

Status: **DRAFT, not executable, authorizes nothing.** Written 2026-11-12 by Claude lane p07
round 2 on base `a4f6a98b7a7c513fc056a50cda0bfb471fdc2f8c`. Its final home is a runbook section in
`deploy/router/README.md` (PLAN.md:1214); that file is changed on several open Codex Phase 5 branches,
so it is not edited here (one writer per file, AGENTS.md PARALLEL WORK LAW rule 1). This draft moves
there only after those branches merge.

Nothing in this document authorizes a run, a deploy, a download, a sign-in, LIVE, or any RouterOS
act. It only orders and reconciles what the plans already say. No secret is quoted.

## Sources and citation form

- Tracked files are cited as `path:line` at the base commit above.
- `.cache/brain-design/PLAN.md` and `.cache/ROADMAP.md` are git-ignored shared-cache files
  (AGENTS.md:112, mirrored through `sync-state`); their line numbers were read in the canonical
  checkout on 2026-11-12 and may drift when those files change.
- `report.md` means `docs/evidence/phase-7/report.md`.

## (a) The B12 steps as planned, reconciled with current binding rules

### As planned

B12 is "Dress rehearsal and router rollout; the EARLY BRAIN goes live, read-only" (PLAN.md:1202;
ROADMAP.md:313, depends on HB5 and a user commit). The engineers' part (PLAN.md:1204-1214):

1. A dress rehearsal "under arm64 emulation" with the RouterOS layout of both containers: the shared
   link folder; the vps without the vault key, then with it; the brain started with a fake CLI bundle;
   a portal sign-in with the fake login; one cycle with fake runners; stop and start within budget;
   rollback of the brain only (PLAN.md:1205-1212).
2. Measure VmHWM and the memory of both containers and fix the BR5 numbers (PLAN.md:1213; the BR5
   numbers are `memory-high=3221225472 memory-max=4294967296`, PLAN.md:272).
3. A runbook section in `deploy/router/README.md` (PLAN.md:1214).

The lead's part: ask the user to commit before bundles are built, and give him BR0-BR5 plus the CLI
bundle download list with per-download approval (PLAN.md:1216-1218).

### Superseded: emulation is forbidden

- The user decided on 2026-10-29: "Tests on the router itself, never emulated"
  (docs/spec/readme-answers.md:1455-1468). The laptop never runs emulated arm64 checks again
  (readme-answers.md:1460-1461).
- AGENTS.md:292-306 makes this binding for every assistant: "NEVER run emulated arm64 tests on the
  laptop"; target-hardware tests run natively in the throwaway container `trader-test` (172.31.0.3)
  only through `scripts/linux_gate.py router-pytest --leg A|B -- <paths>` and `router-gate`;
  `trader-vps` is never a test target and the runner refuses it (AGENTS.md:302-304).
- readme-answers.md:1462-1463 still names `trader-vps` as the place of the native runs; the later
  AGENTS.md rule (trader-test since 2026-10-30, AGENTS.md:322-326) wins, and the runner's fixed host
  is `ROUTER_TEST_HOST = "root@172.31.0.3"` with hostname `trader-test` (scripts/linux_gate.py:358-359).

So PLAN.md:1205 "under arm64 emulation" is replaced; nothing of the rehearsal runs under QEMU or any
arm64 emulation on the laptop.

### The native replacement, as far as tools exist today

| Rehearsal item (PLAN.md) | Native route today | State |
|---|---|---|
| pytest legs / container-check tests of the brain role | `scripts/linux_gate.py router-pytest --leg A\|B -- <paths>` and `router-gate --label L` (parser at scripts/linux_gate.py:5551-5561) on `trader-test` | tool exists; one run at a time (AGENTS.md:296-297) |
| use of `trader-test2` / `trader-test3` | needs "the closed target selector (test/test2/test3)" (AGENTS.md:331-333, 446-450) | **does not exist yet**: `router-pytest` has only `--leg`, `--label`, `--root-control` and the remainder (scripts/linux_gate.py:5551-5559), and the host is fixed (scripts/linux_gate.py:358). Until the selector and its measured parallel probe are accepted, only `trader-test` is a target. |
| parallel native jobs | at most 2 simultaneous native jobs until the measured parallel probe is accepted (AGENTS.md:332-333, 449-450) | binding |
| router capacity for Phase 7-20 lanes | lanes run **no native job until Root releases router capacity**; Root's Phase 5/6 work keeps priority on every shared resource (PARALLEL-PHASES-7-20-20261112: AGENTS.md:93; docs/spec/readme-answers.md:1954) | binding; today no B12 native route may be used by this lane, whatever the tool or selector state |
| two-container RouterOS layout (shared link folder, brain + vps, rollback of the brain only, stop/start budget, VmHWM for BR5) | none. `trader-test*` run the TEST-ONLY image 0.1.3 (AGENTS.md:322-326), not the B10 brain image; creating any container from a brain image is a RouterOS act of the user (AGENTS.md:284-285; readme-answers.md:1666-1667) | **OPEN, no route.** A native layout rehearsal needs either a user-created throwaway pair from the B10 image or a later recorded decision. This draft does not invent one. |
| fake CLI bundle, fake login, fake runners, one cycle | as native tests inside `router-pytest` scope, once B6-B11 producers exist on main (report.md:101-105) | blocked by the producers below |

Other rules that bind every step: the official deploy tool is the only way router files change
(AGENTS.md:280-285); the one final train and the strict delta rule govern whole gates (AGENTS.md:439);
every receipt/native run uses its own detached frozen worktree (AGENTS.md lesson 73); the end-to-end
PAPER path stays the axis of acceptance until phases 5 and 6 close (AGENTS.md:440-445), but its rule
that off-path work waits is lifted for development work by PARALLEL-PHASES-7-20-20261112
(AGENTS.md:93; readme-answers.md:1954). That same decision keeps the router's test capacity with
Root's 5/6 closure: a Phase 7 lane runs no native job until Root releases capacity, and Root's 5/6
work keeps priority on every shared resource; lanes use at most Claude's 2 laptop Docker slots and
none while a full gate runs.

### Plan text superseded by later source

- The ai uid set of PLAN.md:1106 (1101-1109) is superseded by AMENDMENT6 as recorded in
  deploy/router/README.md:72-74 (ai1101-1107/1109, attestd 1120, brn1131-1137/1139; 1108/1138 unused).
- Brain services stay `HELD_SIGNED_SAFEBOX_RELEASE_UNAVAILABLE` until the signed SAFE_BOX release
  producers and qualified CLI pins exist (deploy/router/README.md:83-95).

## (b) Ordered user acts

These are the user's own acts. Assistants prepare and check; they never perform them. RouterOS
changes (containers, network, start/stop) are always his (AGENTS.md:284-285;
readme-answers.md:1666-1667), and so are provider sign-ins, paid requests and credential entry
(readme-answers.md:1668; AGENTS.md:249-250).

Order, from PLAN.md:1220-1228 and ROADMAP.md:679-693:

0. **P0 probe** (BR-O1, "needed before B10/B12", ROADMAP.md:224; steps PLAN.md:286-300), and
   **sign-out of the trial CLIs in trader-vps** (Q12, PLAN.md:1221, 1465; ROADMAP.md:681).
   Q12 says this is done before the vault key exists (PLAN.md:1465); whether it already happened is
   not recorded in the sources read here, so it is an open item to check, not assumed.
1. **BR0**, read-only inventory (PLAN.md:214-226).
2. **BR1** network (PLAN.md:228-234), **BR2** filters with `N` taken from BR0 (PLAN.md:236-254),
   **BR3** mounts (PLAN.md:256-262), **BR4** envs with no vault key and no AUTHORIZED_KEY
   (PLAN.md:264-267), **BR5** the container from the B10 tar (PLAN.md:269-278). PLAN.md:210-212 and
   1646 mark parameter names and value formats as to be checked with `/console/inspect` first.
   BR7 is the rollback (PLAN.md:284). BR6 only after the local model is approved and measured
   (PLAN.md:280-282).
3. **Per-download approval** of the CLI bundles (Q6, PLAN.md:1459; PLAN.md:1113, 1218;
   ROADMAP.md:590, 691). For Claude this is already done as data: Codex downloaded the approved vendor
   manifest (2093 B, SHA256 `64f5abe0...`) and the pinned native binary, 250,798,072 B, SHA256
   `24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0`, into the shared cache; nothing
   was executed (report.md:125-127, 141-144). The same bytes are also present on the router, checked
   read-only (report.md:92-97). agy (59,259,554 B) and the others still need their own approval
   (PLAN.md:1218; ROADMAP.md:590).
4. **Commit when the lead asks**, before the B12 bundles are built (PLAN.md:1217; ROADMAP.md:679).
5. **Push the release and CLI bundles** (PLAN.md:1223). Under the 2026-11-05 delegation the assistants
   may deploy source whose required gates are GREEN on that exact source, only through the official
   tools (readme-answers.md:1652, 1659-1661; AGENTS.md:246-249). Creating or starting `trader-brain` stays
   the user's RouterOS act.
6. **Sign in to Claude from the portal**: Brains, then Claude, then add account, then sign in, then
   test (PLAN.md:1224; the portal never asks for a password, PLAN.md:1157-1161).
7. **Enable Claude**; the chip shows its plan's status; he confirms (PLAN.md:1225).
8. **Set the models** (PLAN.md:1226).
9. **Enable the early brain at the ramp (C33)** (PLAN.md:1227): 3600 s for 24 h, then 1800 s for 24 h,
   then the configured `ai.early.cadence_s = 900`, stepping back one stage for 24 h on a QUOTA; never
   faster than configured; `budget.<id>.ramp` (default true) can switch it off (PLAN.md:140, 501, 1456).
10. **Gemini the same way** (PLAN.md:1228) is Phase 8 work (AGENTS.md:83-84); Kimi's chip is NOT ALLOWED
    until his explicit enable (ROADMAP.md:693).

Not part of B12: GO LIVE and any LIVE money stay the user's own act (readme-answers.md:1666;
ROADMAP.md:676); B12 is read-only (PLAN.md:1202).

## (c) Acceptance checklist mapped to evidence and blockers

Acceptance is on the router (PLAN.md:1230-1236). Every row is OPEN.

| Acceptance item | Existing evidence | Open blockers |
|---|---|---|
| both containers RUNNING (PLAN.md:1231) | none; `trader-brain` does not exist (AGENTS.md:307-333 lists no brain container) | B10 image 0.2.1 build and its gates (ROADMAP.md:306); user's BR1-BR5 |
| C8-C14 subset runs on the router, read-only checks (PLAN.md:1232) | the witness catalogue names C8-C14 (scripts/container_checks.py:242-248; deploy/router/README.md:96-101); missing native observations stay UNQUALIFIED (README.md:96-98) | native run route for a brain-role container (see section a); Phase 6 runner/attestd chain |
| one cycle produces PREDICTION records from Claude, then Gemini (PLAN.md:1233) | none. Bundle producer, verifier and a host-only two-build proof exist (report.md:117-161, 219-241); host only, no native or cross-platform claim (report.md:239-241) | Phase 6 runner/attestd/helper/sign-in/image chain with real UID controls (report.md:101-102); PR31 B7/B8/B9 core-cycle integration (report.md:103); `trader-release cli-install` (below); tree pin publication (below); Gemini producer, Phase 8 (report.md:104-105) |
| portal shows tiles, pool, discussion room on the first candidate (PLAN.md:1234) | none | B11 portal: provider status/enable/sign-in views and audited human actions (report.md:103-104; PLAN.md:1140-1198) |
| RouterOS log shows transitions only (PLAN.md:1235) | none | needs the running pair |
| market data unaffected (PLAN.md:1236) | none for B12; `trader-vps` holds the production archive and tape (AGENTS.md:312-318) | needs the running pair; trader-vps is never a test target (AGENTS.md:302-304) |

Blockers in detail:

- **Phase 6 runner/attestd chain**: required before Phase 7 acceptance (report.md:101-102). Kimi is
  unavailable since 2026-11-09 and its claimed tasks pass to Codex (AGENTS.md:92).
- **B11 portal**: report.md:103-104.
- **`trader_release cli-install`**: B10 plans `cli-install`, `cli-activate`, `cli-list`
  (PLAN.md:1099, 1115-1117). The current command grammar of `deploy/router/trader_release.py:74-106`
  accepts `status`, `list`, `install`, `rollback`, `logs`, `backup`, `pair`, `have ...`,
  `activate <ver>` and `prune --keep N`; there is no `cli-install` or `cli-activate` yet. The lane
  verifier names it as a later consumer only (scripts/deploy/verify_claude_bundle.py:3-4).
- **Tree pin publication**: every profile in `src/trader_safebox/attestd/data/deciders.toml` has
  `tree_sha256 = ""` (lines 27, 51, 72, 93); the Claude profile is version 2.1.292 at
  `/data/bin/claude_cli/2.1.292/bin/claude` (deciders.toml:20-27). The host candidate digest is not
  the published pin (report.md:232-235, 240-241); a measured installed tree and Root-accepted
  publication are OPEN (report.md:243-248).
- **HB1-HB5**: the hardening round after B11 (PLAN.md:1200, 1336, 1378); B12 depends on HB5
  (ROADMAP.md:313).
- Also open: account custody, official sign-in and canary through the actual call path
  (report.md:106-107); authoritative phase gates, integrated review, verified merges, qualified
  release/deploy (report.md:110-112).

## (d) Dependency order

1. Phases 5 and 6 close first **for acceptance**: no Phase 7 or B12 piece is accepted, closed,
   merged as complete or deployed before 5 and 6 (and the tasks it depends on) are accepted
   (PARALLEL-PHASES-7-20-20261112: AGENTS.md:93; readme-answers.md:1954). Closure no longer gates
   development work: since 2026-11-12 Phase 7 runs as a parallel lane on its own claude/p07-* branch,
   and AGENTS.md:73-74 and 83-86 ("complete 5 and 6 fully before continuing ... 7") now describe
   acceptance order only (AGENTS.md:93). The lane still runs no native job until Root releases router
   capacity. A phase is complete only with its full gates, review, merges and release
   (AGENTS.md:100-104).
2. Then B6-B11 and HB1-HB5 (PLAN.md:566; ROADMAP.md:590), B10 with its bundle, tree pin and
   `cli-install` (ROADMAP.md:306), then B12 (ROADMAP.md:313).
3. Then the user acts of section (b), in that order.

This draft is preparation only. It authorizes no run, no native job, no deploy, no download, no
sign-in, no RouterOS change and no LIVE action, and it claims no gate, rehearsal or acceptance.
