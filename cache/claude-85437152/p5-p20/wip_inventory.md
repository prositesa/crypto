# Codex and Kimi work: what is unpublished or unmerged (inventory for the Claude takeover)

Written by Claude 85437152 (win-naji), read-only, 2026-10-29 17:05-17:25 +0300.
Requested location was `C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p5-p20/wip_inventory.md`; the
Write tool refused a write into the base checkout from this session's worktree, so this copy is in the
worktree's (git-ignored) `.cache`. Move it to the canonical `.cache` path when convenient.

Sources: `git fetch origin` at 17:05 and again at 17:20, `git worktree list`, `git -C <wt> status --porcelain`,
`git rev-list` / `merge-base` / `merge-tree` / `diff --stat`, the `gh` PR list, `docs/HANDOFF.md` and
`docs/spec/readme-answers.md` read from origin/main `49bafc04c`, and Codex's receipt
`.cache/continuation-20261024/p5-e15-paper-venue-v1/root-user-directed-claude-handoff-20261029.json`
(sha256 9881e4f8...d18b2b). No checkout, commit, push, stash, clean or worktree change was made.

## 1. Short answer

- **No git commit of Codex or Kimi exists only on this laptop.** Every codex/* and kimi/* branch that has
  a worktree is pushed and equals origin. The one local-only branch, `kimi/p19-power-primitives`, has a
  `sync-backup` copy and its content is already on main.
- **Uncommitted files exist in 3 Kimi worktrees only** (6 files). Each one is in the newest sync-wip
  snapshot byte for byte (checked with `git hash-object` against the snapshot tree). Nothing would be lost.
- **One real local-only risk: Codex's newest `.cache` evidence.** `origin/sync-state` was last written at
  16:12:32. Codex's files written after that exist only in the laptop's `.cache` (git-ignored) until the
  next normal `sync` mirrors them. This includes the handoff receipt and the ready-but-unapplied PR41 patch.
  List in section 6.
- **Open work of Codex/Kimi sits in 12 open PRs plus 3 branches without a PR.** The 3 no-PR branches
  are fully contained in PR41 (and PR20), so they need no PR of their own.
- **Codex stopped.** Its last commits are `49bafc04c` on main (17:00, "stop ROOT and hand off all
  unfinished work to Claude") and `28eeee8c7` on PR41's branch (17:01). No codex/* or kimi/* ref moved
  between 17:01 and 17:20. Kimi's last ref is the PR26 WIP snapshot at 02:45.
- **Two Codex worktrees disappeared during this inventory** (between 17:06 and 17:20):
  `~/.codex/worktrees/46dd/CRYPTO` (codex/p6-si4-sealed-intake) and
  `~/.codex/worktrees/p6-si4-approval-key/CRYPTO` (codex/p6-si4-approval-key). Both were clean, pushed and
  merged (PR39, PR40); both local branches still exist. Who removed them is UNVERIFIED (not this session).

## 2. Worktrees of Codex and Kimi

"Not on main" = commits of HEAD that origin/main lacks. "Pushed" = HEAD equals origin/<branch>.
"WIP" = newest `origin/sync-wip/win-naji/<branch>`; "parent=HEAD" means it snapshots the current dirty files.

### 2a. Codex app worktrees (`C:/Users/NSDAA/.codex/worktrees/*/CRYPTO`)

| Folder | Branch | HEAD | Pushed | Not on main | Dirty | Newest WIP | Class |
|---|---|---|---|---|---|---|---|
| p5-dispatch-runtime | codex/p5-e15-paper-venue | 28eeee8c7 (17:01) | yes | 426 | 0 | 29016d393 (16:19), parent 2482a2a4c, absorbed | OPEN-PR #41 |
| p5-e2-cold-fixtures | codex/p5-e10-venue-core | b4190b5d7 (10-28 22:50) | yes | 209 | 0 | b94604884, absorbed | contained in PR41 (no own PR) |
| p6-safebox-vault-recovery | codex/p6-safebox-vault-recovery | b262fe364 | yes | 0 | 0 | 475113e71, absorbed | MERGED (PR32) |
| p6-si2-allowlist-recovery | codex/p6-si2-allowlist-recovery | d0888b8a3 | yes | 0 | 0 | 80d8af320 (HANDOFF draft only) | MERGED (PR35) |
| p6-si4-signing-keys | codex/p6-si4-signing-keys | 360a996cb | yes | 0 | 0 | 04976ebde (HANDOFF draft only) | MERGED (PR37) |
| 46dd (REMOVED ~17:10) | codex/p6-si4-sealed-intake | fd447e185 | yes | 0 | was 0 | bfcd59fd7, absorbed | MERGED (PR39) |
| p6-si4-approval-key (REMOVED ~17:10) | codex/p6-si4-approval-key | 9e8114219 | yes | 0 | was 0 | b9f3085aa, superseded drafts | MERGED (PR40) |

Empty leftover folders (only a `.codex-worktree-name` file, no checkout): linux-runtime-reconciliation,
p10-opportunity, p11-position-management, p6-sf1-read, p6-supervisor-runtime, p7-claude-provider,
p8-gemini-provider, p9-ensemble, and now 46dd and p6-si4-approval-key. Their branches are all on origin.

### 2b. Repo worktrees (`C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-*`, `kimi-*`)

| Folder | Branch | HEAD | Pushed | Not on main | Dirty | Newest WIP | Class |
|---|---|---|---|---|---|---|---|
| codex-p5-e2-order-state | codex/p5-e2-order-state | f3e0b7be3 (15:44) | yes | 345 | 0 | 5a4b8f957, absorbed | OPEN-PR #20 (inside PR41) |
| codex-kr1-risk | codex/kr1-risk-recovery | bf0451556 | yes | 0 | 0 | absorbed | MERGED (via PR9) |
| codex-kr12-aggregate | codex/p4-kr12-aggregate | 0691ca070 | yes | 0 | 0 | absorbed | MERGED (via PR9) |
| codex-kr5-book | codex/kr5-book-sync | ec8d8b5f7 | yes | 0 | 0 | absorbed | MERGED (via PR9) |
| codex-kr6-public-foundation | codex/kr6-public-foundation | 09f64e9f7 | yes | 0 | 0 | code absorbed; HANDOFF/readme drafts superseded | MERGED (PR10) |
| codex-mv8-public | codex/mv8-public-read | 335dfc5bc | yes | 0 | 0 | absorbed | MERGED (via PR9) |
| codex-p4-h3 | codex/p4-h3-recovery | 0e475029b | yes | 0 | 0 | absorbed | MERGED (via PR9) |
| codex-p4-hardening | codex/p4-hardening-recovery | 856dc85d0 | yes | 0 | 0 | absorbed | MERGED (via PR9) |
| codex-p5-e0-guardrails | codex/p5-e0-guardrails | 528abcecb | yes | 0 | 0 | absorbed | MERGED (PR14) |
| codex-p5-e1-vocabulary | codex/p5-e1-vocabulary | 8984f8625 | yes | 0 | 0 | doc drafts superseded | MERGED (PR15) |
| codex-p6-b6-link | codex/p6-b6-link | 1973fa0cd | yes | 0 | 0 | absorbed | MERGED (PR21) |
| codex-p6-b7-journal | codex/p6-b7-journal | c7cb82db1 | yes | 0 | 0 | HANDOFF draft only | MERGED (PR22) |
| codex-p6-core-service | codex/p6-core-service | e184efbb1 | yes | 0 | 0 | absorbed | MERGED (PR23) |
| codex-phase4-integration | codex/phase4-integration | c7533427e | yes | 0 | 0 | report draft superseded (2-line diff) | MERGED (PR9) |
| codex-r14-properties | codex/r14-property-domains | bdeb7d867 | yes | 0 | 0 | absorbed | MERGED (via PR9) |
| kimi-p17-history-boundary | kimi/p17-history-boundary | 1ae52788d | yes | 3 | 0 | 60b4d909a (HANDOFF draft only) | OPEN-PR #36 (inside PR26 branch) |
| kimi-p17-portal-view | kimi/p17-portal-view | 3bea2dcec (10-29 02:32) | yes | 6 | **3** | fae1e94ae (02:45), parent=HEAD, **all 3 files match** | OPEN-PR #26 + WIP-ONLY files |
| kimi-p18-secret-sinks | kimi/p18-secret-sinks | c702e0075 | yes | 3 | **1** | ee2c1c986, parent=HEAD, **matches** | OPEN-PR #27 + WIP-ONLY HANDOFF line |
| kimi-p19-outage-model | kimi/p19-outage-model | 1780e1987 | yes | 2 | **2** | 7feaca3d7, parent=HEAD, **both match** | OPEN-PR #29 + WIP-ONLY code |
| kimi-p19-power-primitives | kimi/p19-power-primitives | 9a9cbc4fd | **no origin branch** | 0 | 0 | none | MERGED content; sync-backup = HEAD |
| kimi-p19-resume-model | kimi/p19-resume-model | 88f60dc83 | yes | 1 | 0 | HANDOFF draft only | OPEN-PR #33 |
| kimi-p20-first-run-wizard | kimi/p20-first-run-wizard | 87d3b4415 | yes | 1 | 0 | absorbed | OPEN-PR #30 |
| kimi-p20-release-model | kimi/p20-release-model | 806143dd0 | yes | 4 | 0 | HANDOFF draft only | OPEN-PR #34 |
| kimi-p6-chatgpt | kimi/p6-chatgpt-provider | 5f2213c5f | yes | 0 | 0 | absorbed | MERGED (PR13) |

Also on a codex/ branch but a CLAUDE workflow worktree: `wf_2d4b76c0-7a4-1` holds `codex/p9-ensemble` at
3b8b5c24a, clean, 15 commits BEHIND origin (18bcba079, Claude's B7 commits of 16:08). Nothing to lose there.

### 2c. The uncommitted files (names only), all covered by sync-wip

| Worktree | File | In WIP snapshot | What it is |
|---|---|---|---|
| kimi-p17-portal-view | `docs/HANDOFF.md` (M) | yes, identical | Kimi's "Phase 17 full closure ACTIVE" Now/board text (claim `.cache/p17-full-closure/claim.json`) |
| kimi-p17-portal-view | `src/trader_domain/guard_view.py` (new, 118 lines) | yes, identical | NEW FN0 guard view; imports only `trader_domain.portal_view` and `trader_domain.venues` (both exist) |
| kimi-p17-portal-view | `tests/unit/domain/test_guard_view.py` (new, 109 lines) | yes, identical | its tests; Kimi wrote "7/7 pass" in the WIP HANDOFF (not re-run here: UNVERIFIED) |
| kimi-p18-secret-sinks | `docs/HANDOFF.md` (M) | yes, identical | one line: the new full gate ended INFRA (Docker stopped 10:50 on 10-27), no verdict |
| kimi-p19-outage-model | `src/trader_domain/outage_model.py` (M, +4) | yes, identical | new check: a position's `verified_at_ms` may not be after `recovered_ms` |
| kimi-p19-outage-model | `tests/unit/domain/test_outage_model.py` (M, +20) | yes, identical | test for that check; never recorded in HANDOFF, never gated (UNVERIFIED that it passes) |

## 3. Every remote codex/* and kimi/* branch (41)

"Merged" = branch tip is an ancestor of origin/main 49bafc04c.

| Branch | Tip | Last commit | Merged | Not on main | PR | Class |
|---|---|---|---|---|---|---|
| codex/kr1-risk-recovery | bf0451556 | 10-24 04:01 | yes | 0 | #7 closed (content via PR9) | MERGED |
| codex/kr5-book-sync | ec8d8b5f7 | 10-24 04:04 | yes | 0 | #5 closed (via PR9) | MERGED |
| codex/kr6-public-foundation | 09f64e9f7 | 10-25 17:35 | yes | 0 | #10 merged | MERGED |
| codex/linux-runtime-reconciliation | dd7a8e62f | 10-25 15:39 | yes | 0 | #17, #18 merged | MERGED |
| codex/mv8-public-read | 335dfc5bc | 10-24 04:04 | yes | 0 | #6 closed (via PR9) | MERGED |
| codex/p10-opportunity | 5fea14068 | 10-26 16:20 | yes | 0 | #24 merged | MERGED |
| codex/p11-position-management | a578b26f4 | 10-27 05:31 | no | 55 | **#28 open draft** | OPEN-PR |
| codex/p4-h3-recovery | 0e475029b | 10-24 06:06 | yes | 0 | #12 closed (via PR9) | MERGED |
| codex/p4-hardening-recovery | 856dc85d0 | 10-24 04:02 | yes | 0 | #8 closed (via PR9) | MERGED |
| codex/p4-kr12-aggregate | 0691ca070 | 10-24 16:11 | yes | 0 | none (via PR9) | MERGED |
| codex/p5-dispatch-runtime | 70946cc70 | 10-28 22:05 | no | 220 | **none** | UNMERGED-NO-PR, fully inside PR20 and PR41 |
| codex/p5-e0-guardrails | 528abcecb | 10-25 20:25 | yes | 0 | #14 merged | MERGED |
| codex/p5-e1-vocabulary | 8984f8625 | 10-26 00:49 | yes | 0 | #15 merged | MERGED |
| codex/p5-e10-venue-core | b4190b5d7 | 10-28 22:50 | no | 209 | **none** | UNMERGED-NO-PR, fully inside PR20 and PR41 |
| codex/p5-e15-paper-venue | 28eeee8c7 | 10-29 17:01 | no | 426 | **#41 open draft** | OPEN-PR (superset of the whole P5 stack) |
| codex/p5-e2-cold-fixtures | 11a37cfdc | 10-28 18:43 | no | 185 | **none** | UNMERGED-NO-PR, fully inside PR20, PR41 and the two above |
| codex/p5-e2-order-state | f3e0b7be3 | 10-29 15:44 | no | 345 | **#20 open draft** | OPEN-PR (fully inside PR41) |
| codex/p6-b6-link | 1973fa0cd | 10-26 09:11 | yes | 0 | #21 merged | MERGED |
| codex/p6-b7-journal | c7cb82db1 | 10-26 09:26 | yes | 0 | #22 merged | MERGED |
| codex/p6-core-service | e184efbb1 | 10-26 21:01 | yes | 0 | #23 merged | MERGED |
| codex/p6-safebox-vault-recovery | b262fe364 | 10-28 15:09 | yes | 0 | #32 merged | MERGED |
| codex/p6-sf1-read | ff9c30fc7 | 10-26 05:51 | yes | 0 | #19 merged | MERGED |
| codex/p6-si2-allowlist-recovery | d0888b8a3 | 10-28 19:26 | yes | 0 | #35 merged | MERGED |
| codex/p6-si4-approval-key | 9e8114219 | 10-29 06:19 | yes | 0 | #40 merged | MERGED |
| codex/p6-si4-sealed-intake | fd447e185 | 10-29 03:10 | yes | 0 | #39 merged | MERGED |
| codex/p6-si4-signing-keys | 360a996cb | 10-28 20:12 | yes | 0 | #37 merged | MERGED |
| codex/p6-si5-admission | aaa48a9dc | 10-28 22:19 | yes | 0 | #38 merged | MERGED |
| codex/p6-supervisor-runtime | 101593c92 | 10-27 04:07 | no | 86 | **#25 open draft** | OPEN-PR |
| codex/p7-claude-provider | 3eb84d381 | 10-26 14:24 | yes | 0 | none (via PR23) | MERGED |
| codex/p8-gemini-provider | 7e065044e | 10-26 17:17 | yes | 0 | none (via PR23) | MERGED |
| codex/p9-ensemble | 18bcba079 | 10-29 16:08 | no | 73 | **#31 open draft** (Claude-owned since 11:15) | OPEN-PR |
| codex/phase4-integration | c7533427e | 10-24 22:12 | yes | 0 | #9 merged | MERGED |
| codex/r14-property-domains | bdeb7d867 | 10-24 06:06 | yes | 0 | #11 closed (via PR9) | MERGED |
| kimi/p17-history-boundary | 1ae52788d | 10-27 10:13 | no | 3 | **#36 open draft** | OPEN-PR (fully inside kimi/p17-portal-view) |
| kimi/p17-portal-view | 3bea2dcec | 10-29 02:32 | no | 6 | **#26 open draft** | OPEN-PR (+ WIP-ONLY files) |
| kimi/p18-secret-sinks | c702e0075 | 10-27 05:48 | no | 3 | **#27 open draft** | OPEN-PR |
| kimi/p19-outage-model | 1780e1987 | 10-27 06:53 | no | 2 | **#29 open draft** | OPEN-PR (+ WIP-ONLY code) |
| kimi/p19-resume-model | 88f60dc83 | 10-27 05:16 | no | 1 | **#33 open draft** | OPEN-PR |
| kimi/p20-first-run-wizard | 87d3b4415 | 10-27 00:41 | no | 1 | **#30 open draft** | OPEN-PR |
| kimi/p20-release-model | 806143dd0 | 10-27 10:20 | no | 4 | **#34 open draft** | OPEN-PR |
| kimi/p6-chatgpt-provider | 5f2213c5f | 10-26 05:40 | yes | 0 | #13 merged | MERGED |

Totals: 26 MERGED, 12 OPEN-PR, 3 UNMERGED-NO-PR (all three contained in PR41). Every open PR's head equals
its origin branch tip (checked with `gh pr list --json headRefOid` at 17:20).

Local-only branch: `kimi/p19-power-primitives` 9a9cbc4fd (no origin branch). Backed up at
`origin/sync-backup/win-naji/kimi/p19-power-primitives` = 9a9cbc4fd, and 9a9cbc4fd is an ancestor of main.
Class: MERGED (retire later).

All 13 codex/kimi `sync-backup` refs hold zero commits that are missing from both their branch and main.

## 4. How the unmerged branches nest, and how they merge into main today

Containment (`git merge-base --is-ancestor`):

- `p5-e2-cold-fixtures` ⊂ `p5-dispatch-runtime` ⊂ `p5-e2-order-state` (PR20) ⊂ `p5-e15-paper-venue` (PR41)
- `p5-e2-cold-fixtures` ⊂ `p5-e10-venue-core` ⊂ PR20 ⊂ PR41
- `kimi/p17-history-boundary` (PR36) ⊂ `kimi/p17-portal-view` (PR26)
- PR25, PR28, PR31 and the other Kimi PRs are not inside any other branch.

Every P5 source commit that HANDOFF names (4cfc4da77 Bus, e7552341e, 54f4fa35d E10/E2 timing, e966c553
dispatch, 79cb9423 R7 supplier, 920249407 E8, 4c7297db5 CID) is in PR20 and PR41; 78cc8805, e92e715e and
5d7017f1 are in PR41 only. So **merging PR41 carries all of Codex's phase-5 work**; PR20 and the three no-PR
branches then become MERGED.

Dry-run merge into origin/main 49bafc04c (`git merge-tree --write-tree`, nothing written to refs):

| Branch (PR) | Conflicted files |
|---|---|
| codex/p5-e15-paper-venue (#41) | docs/HANDOFF.md, docs/spec/readme-answers.md |
| codex/p5-e2-order-state (#20) | docs/HANDOFF.md |
| codex/p6-supervisor-runtime (#25) | AGENTS.md, docs/HANDOFF.md, pyproject.toml |
| codex/p11-position-management (#28) | docs/HANDOFF.md, tests/architecture/test_tripwires.py |
| codex/p9-ensemble (#31) | none (clean) |
| kimi/p17-portal-view (#26) | docs/HANDOFF.md, docs/spec/readme-answers.md |
| kimi/p17-history-boundary (#36), p18 (#27), p19-outage (#29), p19-resume (#33), p20-wizard (#30), p20-release (#34) | docs/HANDOFF.md only |

## 5. sync-wip snapshots: is anything only in a snapshot?

For each codex/kimi WIP ref I compared every path the snapshot changed (vs its parent) with the branch tip,
origin/main and the branch's later commits.

- Snapshot code that matches nothing later, but where the branch tip holds a later version of the same
  file (small diffs, so these were drafts that got finished): p5-e2-cold-fixtures `src/trader/bus/outbox.py`
  and its test (tip differs by 4 and 12 lines); p6-si4-approval-key `approve/__init__.py`, `MANIFEST.toml`;
  p6-si5-admission `MANIFEST.toml`, `scope_sb.py`, `test_linux_gate.py`; p6-supervisor-runtime
  `tests/unit/deploy/test_release_tool.py` (tip has 102 more lines); phase4-integration report (2 lines).
  Not lost work.
- Only intermediate `docs/HANDOFF.md` / `readme-answers.md` text: kr6, p5-dispatch-runtime, p5-e1, p6-b7,
  p6-sf1, p6-si2, p6-si4-signing-keys, p6-si5, kimi p17-history-boundary, p18, p19-resume, p20-release.
  Superseded documentation states; keep the refs, no action needed.
- **Real WIP-ONLY content (not in any commit):** kimi/p17-portal-view (guard_view.py + test + HANDOFF) and
  kimi/p19-outage-model (the verified_at_ms check + test). Both are also still on disk in the worktrees.

## 6. Exists ONLY locally (flag)

1. **Codex's `.cache` evidence after 16:12:32** (sync-state's last commit `ef46f5116`). Missing from
   `origin/sync-state` at 17:20, present only under
   `C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/p5-e15-paper-venue-v1/`:
   - `root-user-directed-claude-handoff-20261029.json` (16:59, the handoff receipt)
   - `native-paper-context-h1-v1/two-instrument-canonical-financial-clone-repair-v1/` (16:53), including
     `candidate.patch` (sha256 7d5ccf3e..., the ready, UNAPPLIED fix), `cache-ready.json`,
     `cache-shadow-static.json`, `candidate-scope-and-map-retention.json`, `test_paper_native_context.before.py`
     and a 981 KB `HANDOFF-before-v8-doc-milestone.md`
   - `native-paper-context-h1-v1/` also: `partial-no-touch-book-fixture-repair-v1/`,
     `partial-fill-contract-readonly-preflight-v1.json`, `two-instrument-fixture-source-v1/`,
     `two-instrument-fixture-claim-publication-v1/`, `two-instrument-fixture-plan-v1.json`
   - `native-paper-joint-host-preflight-v7/`, `-v8/`, `-v9-independent14/` (the v9 failed result)
   - `native-paper-clone-validation-readonly-audit-v1.json`, `native-paper-two-instrument-fixture-ownership-v1.json`
   They are safe on the laptop disk, but no other machine has them. A normal
   `python -I scripts/sync_state.py sync` mirrors them (unless a file is over the size/suffix limits; the
   981 KB HANDOFF copy may be skipped: UNVERIFIED). Why the background sync has not mirrored them since
   16:12 is UNVERIFIED (Codex's rows mention earlier LOCK_BUSY results).
2. No git commit or uncommitted file of Codex/Kimi is local-only (sections 2-5).
3. A full scan of all `.cache` files newer than 16:12 was started and stopped (the tree is ~760k files);
   only the PR41 cache folder was checked entry by entry. Other Codex cache folders written after 16:12:
   UNVERIFIED (Codex's agents were all on PR41 at the end, per HANDOFF).

## 7. The dense Codex/Kimi HANDOFF rows, in plain words

### ROOT closure row (Now line 29, board line 149)
ROOT Codex 01a18144 and its three sub-agents stopped at the user's order; zero checks running. All of its
phase-5/6 claims pass to Claude 85437152. Phases 5 and 6 are both still open. PR41's source is at 5d7017f1,
its docs at 92b5628c (now 28eeee8c7 with the handoff text). PR20's client-id work is merged into PR41 at
e92e715e, not into main. 22 host checks passed and are kept. The last run (v9) failed: the PAPER test fixture
uses an id generator that stamps SIMULATION. A ready fix for copying the model maps is in `.cache`, not
applied. Do not re-run checks that already passed; continue on the same branches, cache and memory.

### P5 E15 native PAPER account and replay bridge (Now line 31, board line 143): the exact next step
- Branch codex/p5-e15-paper-venue = PR41, worktree `~/.codex/worktrees/p5-dispatch-runtime/CRYPTO`, clean.
- Frozen and accepted: PR35/37/38/39/40 (merged); the R7 checks (A61/B61, receipt 2a397fed) and D6 checks
  (A151/B114, receipt 258f0552); client-id checks A44/B44 (dcd8a3aa); architecture-only A16 on e92 (638a47a7).
- Last failure (Root session 51492, exit 1, run "v9-independent14"): the first boundary test
  (`test_paper_native_boundaries::test_priced_inverse_pending_preserves_exact403_available_cash_and_working_identity`)
  fails because `OrderRequest` client id and request name different books: the `sim.order` helper hard-codes
  SIMULATION while the profile is PAPER. Rule given: do not invent ids; read the original producer and every
  PAPER fixture that calls `order()`.
- 14 host cases still to run: the failed boundary test, 6 other boundary tests, 3 Root engine tests,
  2 legacy tests, 2 epoch/actual-owner tests.
- The 37-case Linux functional set (real StoreReader/RootStore) has NOT RUN.
- Ready patch (not applied): `candidate.patch` makes the second-source Policy/Inputs copy go through the
  original canonical JSON validators so the PaperSteps maps survive; it fixes the v8 failure 01f19694
  (copying a MappingProxy failed).
- Next, in order: read the v9 result and the patch evidence; fix the PAPER fixture id/book alignment; apply and
  review the patch; run only the 14; keep the 22 and the 16; then run the Linux 37 A/B once.
- Still open after that: runtime owner, config, Guard, S9, all venues including Kraken, gap matching,
  funding/FX, services, full gates, ARM, mutations, integrated review, verified merge, release and deploy.
- Warnings: do not widen the LIVE-only DurableRiskRepository / core.db / SQL0003 "book LIVE" check, and do
  not treat hash-only data as owner authority. Docs gained the user's 7-19 amendments (f87b6e9ce), so current
  inputs must be re-qualified before the next gate.

### Other P5 rows (Now lines 30-62, board 134-147, 150-157, 179-190)
Each is a bounded piece (E1, E2, E4, E5, E6, E7, E8, E10, E11, E15 sub-suppliers) with its own passed
checks and receipts. All their source is in PR20/PR41 (section 4). Each row's NEXT is the same family:
integrate into the native PAPER bridge, then Engine/Guard/Recon/S9, the full phase gate, ARM, mutations,
integrated review, verified merge, release. None of these is on main and none is a phase acceptance.

### Phases 11-16, PR28 (Now line 78, board line 151)
Frozen by Codex on 10-27 to let phases 5/6 go first. Contains BT7 (58 cases), BT9 (40), BT6 (27). No BT4
or BT11 source exists. Open: BT4 typed source hook (D19, first-seen), BT11 streaming codec and metadata gaps,
real Store/config wiring, ARM, thorough runs, mutations, full gates, review, merges, release. Two market
wiring parent files were never touched. LE1/LE2 learning code from PR28 was copied by Claude into PR44
(claude/le1-le2), so part of PR28 is duplicated there (e.g. `src/trader_domain/learn_records.py`).

### Phase 6 L9/L10 runtime, PR25 (Now lines 84, 85, 90, 91; board 165, 166, 169, 170)
Branch codex/p6-supervisor-runtime: a Linux service supervisor kernel (45 distinct cases), the image
release-root group fix (GID 1003 -> 1004, f5eadf05f), receiver recovery, wrappers, `deploy/router/*`
(Dockerfile, entrypoint, supervisor, release tool, health), `scripts/deploy/build_bundle.py`,
`src/trader_domain/brain_work.py`. Open: image caller, PID1, TLS, wrappers, health, registry, SSH forced
command, release producer, broker, activate, rollback, the full L9/L10 gates and the router deploy.

### Kimi phases 17-20 (Now lines 65, 72-76, 82-83; board 148, 158-164)
- **Phase 17 FN0 portal (PR26)**: full gate RED on 3aa28b5c (B leg: one test failed with "no sigma for BTC").
  The fix is PR36's history fixture (57a46738d), whose own full gate is GREEN (A/B 37886). Kimi merged PR36
  into PR26 (3bea2dcec) and then wrote `guard_view.py` (WIP only). Board row 158 says "PR35DRAFT" for the
  fixture; that is a typo, the PR is **#36** (PR35 is Codex's merged SI2).
- **Phase 18 FN15 secret sinks (PR27)**: original gate RED (trader.obs missing from import-contract lists);
  fixed in c702e0075 (241 affected checks pass, tools green). The re-run full gate ended INFRA (Docker stopped),
  no verdict. Needs one authoritative gate.
- **Phase 19 outage model (PR29)**: original gate GREEN on c79908a1; an end-point bug was then fixed in
  1780e1987 (14 checks pass); needs a new gate. Plus the WIP-only verified_at_ms check.
- **Phase 19 resume model (PR33)**, **Phase 20 wizard (PR30)**, **Phase 20 release model (PR34)**: bounded
  models, focused checks pass (17, 21, 24), tools green; need a full gate and review.
- All Kimi source files import only the Python standard library (guard_view also imports existing
  `trader_domain.portal_view` and `trader_domain.venues`). They do not need any P5/P6 code to merge.

## 8. Remaining items and their dependency classes

| Item | Dependency classes | Blocked now? |
|---|---|---|
| Mirror Codex's post-16:12 cache to sync-state | none (one normal sync) | no |
| PR41 (all of P5, incl. PR20 and 3 no-PR branches) | CODE inside PR41 itself only; MERGED: PR35/37/38/39/40; USER-ACT later: router RouterOS steps for deploy, GO LIVE | no (next step is fully specified) |
| PR25 (P6 L9/L10 runtime) | CODE: release producer/broker/activate/rollback not written on any branch (UNVERIFIED); MERGED: SI2/SI4/SI5 bounded producers; USER-ACT: router steps for the container deploy | no for code; deploy waits for user acts |
| PR28 (P11-16) | CODE: real Store from P5 E4 is in PR20/PR41, not main; MERGED: P10 bounded foundations (PR24); duplicate LE1/LE2 in Claude's PR44 | partly (Store wiring waits for PR41) |
| PR31 (P9) | Claude's active lane, not Codex/Kimi work any more; dependencies on PR42/PR46 UNVERIFIED here | no |
| PR26 + PR36 (P17 FN0) | FORMAL-ONLY for P5/P6; WIP-only guard_view to commit; full P17 exit needs portal wiring (UNVERIFIED) | no |
| PR27 (P18 FN15) | FORMAL-ONLY; needs one authoritative gate (laptop Docker) | no |
| PR29, PR33 (P19) | FORMAL-ONLY; PR29 has WIP-only code to commit; gates needed | no |
| PR30, PR34 (P20) | FORMAL-ONLY; gates needed; real release/deploy are later USER-ACT | no |
| Retire merged worktrees and empty `~/.codex/worktrees` folders | AGENTS consolidation rule (verified recovery first) | not now |

CALENDAR items (PAPER soak and observation periods) are not part of this inventory: UNVERIFIED here.

## 9. Retire later (MERGED, clean, nothing unique)

Worktrees: codex-kr1-risk, codex-kr12-aggregate, codex-kr5-book, codex-kr6-public-foundation, codex-mv8-public,
codex-p4-h3, codex-p4-hardening, codex-p5-e0-guardrails, codex-p5-e1-vocabulary, codex-p6-b6-link,
codex-p6-b7-journal, codex-p6-core-service, codex-phase4-integration, codex-r14-properties, kimi-p6-chatgpt,
kimi-p19-power-primitives, `~/.codex/worktrees/{p6-safebox-vault-recovery,p6-si2-allowlist-recovery,p6-si4-signing-keys}`
and the 10 empty `~/.codex/worktrees/*` folders. After PR41 merges: `~/.codex/worktrees/p5-e2-cold-fixtures`
(codex/p5-e10-venue-core) and `codex-p5-e2-order-state`. Keep every branch, sync-wip and sync-backup ref.

## 10. UNVERIFIED

- Who removed the two Codex worktrees at ~17:10.
- Whether Kimi's WIP-only tests (guard_view 7/7; outage verified_at_ms) pass.
- Why sync-state has not been written since 16:12, and whether the 981 KB cache file would be mirrored.
- Cache files outside the PR41 folder written after 16:12.
- Exact remaining CODE dependencies of PR25 (L10 producers) and PR31; CALENDAR periods for PAPER.
