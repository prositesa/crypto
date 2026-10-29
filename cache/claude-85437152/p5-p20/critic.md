# Completeness critic: p5_map, p6_map, p20_map, wip_inventory

Claude 85437152 (win-naji), read-only critic, 2026-10-29 about 17:30 +0300. Only this file was written.
Base: `git fetch origin` at 17:29. origin/main is still `49bafc04c` (17:00). No codex/* or kimi/* ref moved
after `28eeee8c7` (PR41, 17:01). origin/sync-state is still `ef46f5116` (16:12).

Classes: CODE (not on origin/main; named), MERGED (on origin/main), FORMAL-ONLY, CALENDAR, USER-ACT.
UNVERIFIED = could not check from files.

## 0. Ranked findings (most serious first)

1. The multi-venue, Kraken and full-venue (FV) programmes are missing from the path to GO LIVE. The p5 map
   even calls the scope "UNVERIFIED / USER-ACT". The user already decided it.
2. SI6A is not optional. It gates SI9, and SI9 gates P5-E19. So Phase 5 depends on the Phase 6 brain
   image role (B10) and on PR25. Neither the p5 nor the p6 map says so.
3. The sync-state mirror is broken, not just behind. Every sync round since about 16:12 fails. "One normal
   sync" will not publish Codex's PR41 evidence (or Claude's own new evidence).
4. SafeBox SI10-SI27 and SI-V are missing. SI-V2 must be GREEN before GO LIVE.
5. The PAPER-to-real-money calendar is missing (at least 14 days and 100 trades per lineage; 60 days for
   brain lineages that have no history).
6. phase_gate rows for phases 1-4, exit names for phases 2 and 3, and the per-venue licence rows are not on
   any list. The live lock cannot open without them.
7. PR43 and five orphaned board rows are in no map.

## 1. DONE claims that are not really done

| Map | Claim | What is true | Fix |
|---|---|---|---|
| p5 (summary) | "E10 ... P-file1 8 PASS in 1.95 s" | P-file 1 belongs to E2, not E10 (board row 147 "P5 E2 timing attribution successor"; the p5 map's own table puts it under E2) | Move the P-file 1 fact to E2 |
| p5 | "E1 L0 vocabulary DONE" | E1 is merged (PR15 `2ece3f739`, verified ancestor of main). But its consumer fix `a7e1b8f5b` is only in PR20/PR41 (verified not on main), and 4 mutation IDs need replacements in H5 | Say "merged; one follow-up fix rides with PR20" in the summary too |
| p5 | E2 "QUALIFIED-NOT-MERGED" | The 8-fault campaign ran on the OLD source; OP1/OP2 were not re-run on the final source (the p5 table says so) | Call E2 "partly qualified" in the summary |
| p6 | "Already on main: ... SI1 guard kernel" | The files are on main (`src/trader_safebox/guard/*`). No accepted SI1 row was found; ROADMAP row 245 status is blank; the p6 map's own section 8 says so | Mark SI1 "on main, acceptance UNVERIFIED" |
| p20 | "CLI bundle downloads ... approved in advance (readme-answers 2026-10-29)" | readme-answers "Phases 7-10: order, PR28 ..." point 4 approves only the Claude CLI (about 251 MB) and agy. Codex, Grok, Copilot, Kimi and local-model bundles still need his yes (download rule). The p6 map is right | Narrow the claim; keep a USER-ACT for each other bundle |
| p20 | PR41 head `92b5628c5` | Head is `28eeee8c7` (17:01) | Update |
| wip | "SYNC-CACHE: one normal sync mirrors them" | Wrong. See section 4 item 1 | Reclassify as a sync repair |
| wip | "Board row 158 says PR35 where it means PR36" | On main the typo "PR35DRAFT" is in Now line 72, not board row 158 | Fix the line reference |

Checked and correct (no change): every MERGED commit the maps cite is an ancestor of main (32df6e5ed,
2ece3f739, 83587ae7d, 4d8fa9420, 8a0e631d1, 78ad0db99, 3c7258f76, b2299675f, 49565bb6a, 111bdd569, 005a7bf50,
b5e76355a, b7ec52711, 1b4bd733, f5e474cf6, 269ed3c64). a7e1b8f5b, 54f4fa35d, cfef307ea are in PR20 and PR41
only; e92e715ef and 5d7017f1c are in PR41 only; f5eadf05f, 4ed9cd1d4, c702e0075, 1780e1987 are on no P5 branch.
No ExecEngine, timers, guard, recon, user_stream, recon_reads, sys/control, admin/api, admin_wire, tool_wire,
crash-kill or P-file 2 file exists on main, PR41, PR31, PR28 or PR25. The candidate patch hashes are consistent:
the patch file is `7d5ccf3e...`; the receipt's `candidate_sha256` `7d1f3c65...` is the PATCHED test file; the
"before" copy (`55cbfd19...`) equals `tests/unit/risk/test_paper_native_context.py` at the PR41 head, so the patch
still applies to the head. PR25 is 86 ahead / 404 behind and conflicts only in AGENTS.md, HANDOFF, pyproject.toml.

## 2. Remaining scope the maps missed

### 2.1 Multi-venue (MV), Kraken (KR) and full-venue products (FV): on the GO LIVE path

- readme-answers :157 (2026-10-16, "All three exchanges launch together"): GO LIVE opens only when the program
  is complete for Binance, Bybit and OKX. :174: Kraken is added "the same as the others in everything".
- `.cache/mv-design/PLAN.md` :2078: "GO LIVE needs the multi-venue tasks complete for Bybit and OKX too".
  Slot table :665-684 puts MV16 (after E6), MV17/MV18 (after E8), MV19 (after E9), MV20 (after E10),
  MV21-MV23 (after E17), MV24 (after E19, feeds H1-H5) INSIDE Phase 5, and MV25-MV29, HX-MV1..7, MV-V-* later.
- `.cache/kr-design/PLAN.md` :901: "Kraken launches with the others (KC32), so every task must be done before
  GO LIVE"; :905-930 slot KR14-KR20 into Phase 5 (KR15 needs SI6/SI7, KR19 needs SI8, KR20 feeds P5 H1).
  :2847: MV-V-KR writes the KRAKEN phase_gate row that mints VenueLicence(KRAKEN). Q-KR16 (:2901) is his
  only choice, and only if Kraken alone is late.
- `.cache/fv-design/PLAN.md` :1385: Q-FV-29 = A (default, taken by readme-answers 2026-10-23 "FV plan
  accepted with the recommended defaults"): FV waves 1-3 land before GO LIVE (FV0-FV32, HX-FV1..7, FV-V).
  P5 AMENDMENT FV binds E0, E1, E8, E12, E13, E15; H-FV1 (Special funding) binds E13; H-FV6 (COIN-M stops
  move to algoOrder) binds the P5 owner (P5 PLAN :2329-2350).
- HANDOFF board row 279 (main): "MV and KR continuation (MV2...MV16, KR1...KR25)": owner ROOT Codex 01a16a93,
  "other MV/KR task slots/runtime remain individually OPEN until proved". Codex is stopped, so this is
  Claude's now.
- Fix: P5-MULTIVENUE-SCOPE is CODE, not USER-ACT. Add MV16-MV24, KR14-KR20 and the FV bindings to the Phase 5
  rows; add MV25-MV29, KR21-KR25, HX-MV, HX-KR, HX-FV and the MV-V-*/FV-V verifiers to the GO LIVE path.

### 2.2 SafeBox SI tasks the maps skipped (ROADMAP :290, :340-360, :465-491)

- SI6A is required, not optional (p6 P6-R10 says "only if the exit names include attested kinds"). ROADMAP
  :343 "SI6A ... before SI9"; :360 SI9 needs "P5-E17, LX-L6, LX-L9, LX-L10, SI6A; before MV21, MV22 and
  P5-E19; his RouterOS act; the P0 result (BR-O1)". SI6A needs BR-B10 (#51). Chain:
  PR25 (L9/L10) -> B10 brain role (P6-R6) -> SI6A (P6-R10) -> SI9 -> P5-E19.
- SI7 needs FV1 (the product_switch record) (ROADMAP :356).
- SI8 needs the LX-L12 light style (#43) (ROADMAP :358) and sits between E16 and E17. So the L12 early-portal
  code (p20 P20-09, "no trader_dash app on any branch") is a Phase 5 prerequisite, not only a post-rollout step.
- SI10 (router baseline measurements, gate r, "run by the lead") and SI11-SI27 (SI L0 vocabulary, classifier,
  import audit, workshop container SI14 with his router visit 2, mutation runner, bundle builder, sictl,
  proposal intake, coder sessions, CODE_REVIEW, shadow harness SI21, release integration SI22, canary/rollback,
  portal page, repository sync, nightly, learning loop), then SI28, SI-V, HSI1-HSI7, HSI-FIX and SI-V2.
  ROADMAP :491: "GO LIVE opens only after SI-V2 is GREEN". No code for SI11+ exists on main (no sictl, no
  workshop). p20 names only SI28/HSI/SI-V2; nobody names SI10-SI27 or SI-V.

### 2.3 Phase 5 items

- E9 needs SI5 for sure (p5 says "possibly, UNVERIFIED"): sbox owns the Binance listenKey and relays every
  private stream through `stream.attach`; core never receives a listenKey (si PLAN :179, :500, :2878).
- P5 PLAN section 17 ("UNVERIFIED facts carried to the GO LIVE package") is not mapped as an E16 input.

### 2.4 Phase 20 / path items

- LX-V (the Linux plan's verifier) is not listed; p20 lists only LX-H1..H3.
- Hardening rounds gate GO LIVE even under the "phases 1-19" reading: SI-V2 (ROADMAP :491), HX-MV1, HX-MV2 and
  MV-V-BN (mv PLAN :683), MV-V-KR (kr PLAN :2847). So "19 vs 20" changes less than p20 section 1.7 suggests.

## 3. Wrong dependency classes

| Map / item | Map says | Should be | Evidence |
|---|---|---|---|
| p5 P5-MULTIVENUE-SCOPE | USER-ACT or lead decision; UNVERIFIED | CODE (MV/KR/FV tasks); the scope is a recorded user decision | readme-answers :157, :174, 2026-10-23 FV rows; mv PLAN :2078; kr PLAN :901 |
| p5 P5-E9 | "SI5 possibly (UNVERIFIED)" | CODE: SI5 (stream.attach relay, sbox listenKey) | si PLAN :179, :500, :2878 |
| p5 P5-E15-BRIDGE | "MERGED: PR20 is already inside PR41" | No external dependency (same branch). PR20 is NOT on origin/main | `git merge-base --is-ancestor` |
| p5 P5-E19 / P5-SAFEBOX-RUNTIME | SI9 deps listed without SI6A, BR-B10, LX-L12, P0 | add CODE: SI6A, BR-B10 (via PR25), LX-L12 style (for SI8), FV1 (for SI7); USER-ACT: P0 result | ROADMAP :343, :356, :358, :360 |
| p6 P6-R10 (SI6A) | needed only if exit includes attested kinds | CODE on the Phase 5 and GO LIVE path | ROADMAP :343, :360 |
| p6 P6-R11 (SI5) | CODE: MV11/MV16 Bybit/OKX fakes | Not needed: SI5 builds minimal loopback fakes until MV11/MV16 land. Only FakeBinance (P5-E6, PR20) blocks. (SI6 does need MV11/MV16) | si PLAN :1879, :1886, :1940 |
| p20 USER-ACT list | "Optional P0 two-container probe" | Required USER-ACT: SI9 needs "the P0 result (BR-O1, E24)"; SI14 too | ROADMAP :360, :467 |
| p20 PATH-B B3 | CLI bundles approved in advance | Only Claude CLI and agy are approved; other bundles stay USER-ACT | readme-answers "Phases 7-10 ..." point 4 |
| p5 P5-ARM-DECISION | USER-ACT | Keep it (readme-answers 2026-10-28 "Report decision blockers before additional test cycles"), but ask ONCE, batched with the other real decisions; the "native arm64 run on the router" option is itself a router act. The arm64 time-out may also hit other phases' arm64 legs (UNVERIFIED) | readme-answers 2026-10-28 row and the 2026-10-29 «بدون ماترجعلي» row |
| p6 P6-R15, p20 P20-17 | "USER-ACT: approval of the exit names" | Questionable under 2026-10-29 point 2 (he is asked only for router commands, sign-ins, keys, unapproved paid steps, GO LIVE). No readme row ever asked him to approve exit names. Recommend: Claude drafts, records the reading in readme-answers, and his `user_approval` row at each exit covers it | readme-answers 2026-10-29 last section, point 2 |
| p6 auth_soak_days | VOID | Claude's reading, not explicit: RULES-PRECEDENCE voids "Soak requirements (24 h, 48 h, 7-day)"; the 10-day (P6) and 14-day (P7) sign-in soaks are not named, and README RD-Q-04 says he accepted soaks. Record the reading, or carry a possible CALENDAR 10/14 days | RULES-PRECEDENCE void list; README :208 |
| p5 / p20 "laptop on home network" | USER-ACT blocker | Satisfied right now: every sync round (latest about 17:30) logs "router: reachable, drift 5 files" | `.git/sync-state/watch.log` |

## 4. Unpublished or unmerged work the inventory missed

1. **The state mirror is broken.** `.git/sync-state/watch.log`: since about 16:12 (after round 1347 uploaded
   2,622 files) every round ends `failed: state: refused an unsafe state path under cache` with `state: up 0`
   (8 rounds logged so far, still at main `49bafc04`). The check is `Folder.local` (scripts/sync_state.py:1083),
   which refuses a component matching `UNSAFE_PART` (:322): empty, ".", "..", ".git", "git~N", or a name with
   "\", ":" or NUL. Which path trips it: UNVERIFIED. Effect: Codex's post-16:12 PR41 evidence (receipt,
   candidate.patch, v7/v8/v9 results) AND Claude's own new evidence (`.cache/claude-85437152/p7-p10/P78-3`,
   `P78-3-r2`, `P78-3-review`, `P9-1-B7`, `P10-2-OP2`, `pt`, `p11-p19/*`, `p5-p20/*`) exist only on this laptop.
   Also two watcher round counters (12xx and 13xx) interleave, each blocked by `LockBusyError` every other
   round: maybe two watchers run at once (UNVERIFIED). Class: CODE/ops repair, then one sync.
2. **PR43 `claude/preserve-lanes-20261023`** (open, NOT draft, CONFLICTING; head `667104328`, pushed): the
   2026-10-23 KR4/MV7/MV14c lane edits. 84 files, +14,173: Bybit public market client
   (`src/trader/adapters/bybit/*`), Kraken stream dialect and scrub tests, stream policy, risk property tests.
   It is on the MV/KR path (section 2.1) and is in no map.
3. **Orphaned board rows** (main HANDOFF), not in any map, now Claude's after ROOT stopped and Kimi went idle:
   - row 279 MV and KR continuation (ROOT Codex 01a16a93): MV/KR slots individually OPEN.
   - row 269 provider account/subscription audit B13/B14/B15 (Codex 01a16039): "ACTIVE SAME ... v6 FAILED/15s
     /noinstall/cause UNKNOWN". Phase 9 needs every provider (readme-answers 2026-10-29 point 3).
   - row 270 decision-quality uplift (B2/B3/B6/B8/LE owners): "HANDED TO CODEX 2026-10-23 ~23:55".
   - row 168 specialist hierarchy and audit acceptance (Codex01a16a93): "worker identity/runtime judge/UI and
     quality acceptance OPEN".
   - row 285 Kimi: verify the 28 STILL UNVERIFIED facts of `.cache/verify-20261023/` (cache/docs only).
4. **Active Claude lane with local-only commits** (not Codex/Kimi, but the takeover must not collide):
   worktree `.claude/worktrees/wf_2d4b76c0-7a4-36` (locked) on branch `p78-3-r2` at `c4038d2a7` (17:28).
   Its 6+ new commits are on no remote ref (sync-backup holds `4f06a5b3d`). A Docker gate slot
   (`trader-linux-slot-0`) was running at 17:30. Leave it to its own workflow; mind the one-gate rule.
5. **The inventory file itself** is not at the canonical path: it exists only in
   `C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/p5-p20/wip_inventory.md`.
   A worktree's `.cache` is not the shared cache that sync mirrors. Copy it beside this file.

Checked and correct: all Codex/Kimi worktrees are pushed; the only dirty ones are kimi-p17-portal-view (3 files),
kimi-p18-secret-sinks (1) and kimi-p19-outage-model (2), as the inventory says. `C:/Users/NSDAA/.kimi-work` holds
only `bin` (10-21). `continuation-20261024` has no other folder changed after 16:12 at depth 2.

## 5. Steps on the path to the router and trading that nobody listed

| Step | Class | Source |
|---|---|---|
| Repair the sync-state mirror (section 4 item 1) before more evidence piles up | CODE/ops | watch.log |
| MV16-MV29, KR14-KR25, FV0-FV32 and their HX rounds and verifiers | CODE | section 2.1 |
| SI6A (after B10) before SI9; SI10-SI27, SI-V | CODE | section 2.2 |
| LX-L12 light style before SI8 (Phase 5); LX-V | CODE | ROADMAP :358; Linux PLAN |
| Exit names for phases 2 and 3 (their README keys use voided soaks and LIVE_READ probes) and passed phase_gate rows for phases 1-4, written in the router's core.db once the E4 store runs there (table only on PR41 `0001_core.sql:871`; `live_lock_open` needs rows 1..19, phase_gate.py:72-80) | CODE + USER-ACT (his approvals) | keys.py:142-147; README phase table |
| Phase 3 closure approval: no "Phase 3 closed" row found in readme-answers (only "Phase 3 approved" to start, :104) | USER-ACT, UNVERIFIED | readme-answers :98-104 |
| Per-venue licence rows: MV-V-BN/BY/OK/KR write the phase_gate rows that mint VenueLicence | CODE | kr PLAN :2847 |
| PAPER forward per strategy lineage: at least 100 trades, n_eff >= 80, 14 days, 2 regimes, zero protection incidents; FORWARD_ONLY (brain families): shadow n_eff >= 300, 60 days, 3 regimes, then PAPER; LAB_to_PAPER: 365 days of history, 200 trades. Plus B18 FINAL CALIBRATED n_eff >= 150. How these bind the FIRST GO LIVE is UNVERIFIED (README :208 still marks RD-Q-48/49 open; RULES-PRECEDENCE voids "real money from the first run") | CALENDAR | p12-design PLAN :552, :556-566 |
| His Binance account in one-way position mode and single-asset mode (U10; amended for Bybit/OKX by C4), or entries are refused | USER-ACT | readme-answers :182 (U10) |
| The key check before save lists: futures on, symbol whitelist off, IP allow-list contains the fixed IP, account and position modes, readable balance | USER-ACT | mv PLAN :2079 |
| Fund the COIN-M and USDC wallets (if those families trade) and the Bybit, OKX and Kraken futures accounts; p20 lists only the USDⓈ-M wallet | USER-ACT | ROADMAP section 6 act 7 |
| Q6: two Arabic fonts, about 2 MB, download needs his yes | USER-ACT | readme-answers :181 |
| SI10 router baseline measurements (gate r) after LX-H3 | CODE + router run under the sync_state rules | ROADMAP :290 |

## 6. UNVERIFIED (could not check)

- Which `.cache` path trips "refused an unsafe state path"; whether two sync watchers really run at once.
- Whether the arm64 time-out affects arm64 legs outside Phase 5.
- How the P12 PAPER gates bind the first GO LIVE (RD-Q-48/49).
- Phase 3's formal closure approval.
- The router's running image (no router contact allowed); what the 5-file drift is beyond HANDOFF Now line 93.
- Whether PR43's content duplicates code already merged through PR9/PR10 (not diffed per file).
