---
name: project_pr-workflow
description: "Where the PR/merge rules and the current claims live (AGENTS.md section 4 and docs/HANDOFF.md), plus merge and sync cautions not written elsewhere; no status in this note"
metadata:
  node_type: memory
  type: project
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-12-01T11:26:52.290050+00:00
---

This note holds NO status. Current claims, owners, PR heads, gate results, blockers and exact next steps are only on the `docs/HANDOFF.md` work board. The dated checkpoints that grew this note to 138 KB (2026-10-21 to 2026-11-06, by Claude, Codex and Kimi Code) were removed by the 2026-11-07 memory cleanup; their full text stays in git: `git show 11ce0b8fba:claude-memory/project_pr-workflow.md` (sync-state commit of 2026-11-06 23:50). A full copy of every memory file as it was before the cleanup is in `.cache/memory-archive/2026-11-07/` (mirrored through sync-state). They are historical. Do not append dated status here again: write it in HANDOFF in the same commit as the work.

Where the rules are:
- Actual contract preflight: AGENTS.md section 4, "Execution contract preflight" (user 2026-11-07). Before implementation and tests, inspect the real consumed path and concrete inputs; reuse valid preflight. This rule applies to every assistant and does not waive any gate.
- PR rules: AGENTS.md section 4 ("Pull requests", "One PR, one goal", "Independent review", "Parallel work", "Dependency integration checks"). Ownership: AGENTS.md section 2 plus the newest HANDOFF "Now" and readme-answers rows (the 2026-11-06/07 rows move DB_WRITE_FAILED, the integration trains of Codex PRs, Bybit B2/B3 and MV21/MV23/MV24 to Claude, and make Claude and Codex close phases 5 and 6 together).
- Integration trains (readme-answers 2026-11-06): Claude merges a Codex PR only with Codex's ACK for that exact head and never pushes to Codex branches. Example of a released conflict (Root, 2026-11-06): the PR98-vs-PR95 configuration conflict was released to Claude only on a `claude/*` follow-up branch that keeps both sides' keys, defaults and assertions.

- Final Phase5/6 integration (user 2026-11-09, ONE-FINAL-TRAIN-20261109 in readme-answers): all remaining 5/6 PRs go into ONE final carrier, ONE serial x86 whole gate, ONE router A/B and ONE integrated review when every piece is ready. Until then use only pre-gate and focused changed scopes; an earlier whole gate needs a measured blocking dependency or urgent-defect reason written in HANDOFF first. Claude owns carrier/order/conflicts; owners send READY FOR FINAL TRAIN with each exact final PR head. This does not waive scope, physical acceptance, exact-head or verified-merge rules.

- Repair of a RED final train (FINAL-TRAIN-DELTA-20261109): a delta may replace the next whole gate ONLY under ALL six conditions in the binding readme-answers decision. Require complete clean RED, measured failures, narrowly eligible Python-only repair/carrier delta, current pre-gate, failed+import-graph affected+architecture/hardening/safebox-frozen+whole-tree tools on BOTH x86 and BOTH native legs, and review of the repair. Shared infrastructure/data/config/fixture/path-read changes or any other unmet condition require the whole gate again. This exception never upgrades a focused component pass into whole-phase acceptance.

Cautions not written elsewhere:
- Merge with `gh pr merge <n> --merge --match-head-commit <sha>` (ordinary merge commit), then read `gh pr view <n> --json state,mergedAt,mergeCommit` and check the merged tree before HANDOFF says MERGED. `mergeable=true`, an empty CI list or a focused pass is never gate acceptance.
- `scripts/sync_state.py sync` on the canonical checkout refuses a large set of local deletions (about 18k on 2026-11-06) and can report LOCK_BUSY while the background `CRYPTO sync` task holds the lock. Never pass `--allow-deletions` and never break the lock to get a clean run; a run that refused deletions or skipped state does not prove that all cache/memory is mirrored.
- Persistent sync preference (user 2026-12-01, SYNC-UNTIL-PUBLISHED-20261201): do not end on a temporary LOCK_HELD result. Keep official retries and monitoring going until the requested eligible updates are verifiably published. Preserve current locks, ownership, conflicts, deletion refusals and protected-output rules; report official exclusions honestly. The full decision is in docs/spec/readme-answers.md.
- Planning maps for later phases already exist under `.cache/claude-85437152/p5-p20/`, `p11-p19/` and `p7-p10/`; reuse them instead of re-mapping.

- User reaffirmation DOCUMENT-EVERY-ACTION-20261113 / DOCUMENT-EVERY-STEP-20261113 («وثق كل شي تسويه»): record every meaningful source/edit/command/check/review/merge/deploy step with its actual outcome (including failures), exact source/evidence, owner, remaining work and next step. Existing HANDOFF Now/board/summary update in the same commit; detailed action logs stay at the existing logical project .cache evidence path and sync through sync-state. Never copy transcripts or credentials into these records.

Related: [[feedback_lean-agent-use]], [[feedback_fix-dont-just-record]], [[feedback_docker-slot-share]].

Phase8 offline bundle qualification: invoke the real isolated CLI path on Linux in addition to imported main(). A successful in-process test does not prove `python -I scripts/deploy/<builder>.py` can import sibling project scripts. Retain the original failed direct invocation and qualify its bounded own-session process control; no Windows product tests. Current status and source identity remain in HANDOFF.

Phase8 compressed-artifact preparation: a bounded host DATA-only decode may establish a provisional digest and ELF header without executing or installing the vendor payload. Keep the decoder/runtime provenance and exact consumed-byte proof. It does not qualify Linux product behavior, an installed tree, provider readiness or a phase gate; the native bundle reader and eventual original installer still need their actual-source evidence. Keep original candidate-only bundle behavior intact while a measured optional payload is added.

Protected-source merge/adoption: preserve the exact expected PR head, actual GitHub merge parents and tree before recording MERGED. If an old tracked example is an opaque protected alias, preserve unknown local bytes by an atomic leaf rename into a scoped Git-internal recovery area without opening, statting or hashing that leaf; keep it outside mirrored cache. Install only independently qualified public bytes, adopt verified refs/index with compare-and-swap, and preserve all other WIP. An opaque recovery is not a hash-qualified archive.

A canonical checkout becoming safe does not qualify every linked worktree for synchronization. Inspect the synchronizer's actual readers and metadata of legacy worktree HEADs before an unlocked all-worktree status/WIP scan; an unsafe scan is refused explicitly, never reported as a successful sync or a LOCK_HELD CLI result that was not executed. Ordinary verified code/doc publication and complete cache/memory mirroring are separate facts.

For a replacement check, retain the original incomplete result and its identity/archives without upgrading it to GREEN. Distinguish the frozen project files and private tool/data pins from external delegated toolchain/config/cache/import paths. A Windows pre-gate record is not evidence of an uncaptured canonical-src fence; reuse a valid sealed Linux tool gate only within its actual source/input scope.

Windows evidence paths: preflight the longest full destination leaf, including run label, nested artifact directory and report filename, using UTF-16 length. A short-enough parent or worktree does not prove that its children fit. Preserve long-path failures and every original artifact; recover complete owned artifacts into a fresh short project-cache path with name/metadata and byte-hash fences. Never truncate an inventory or skip unreadable entries.

A successful authoritative receipt and its surrounding workflow are separate evidence. Never rewrite an origin-failed or archive-failed workflow as GREEN. A separately reviewed repair may recover complete original receipt/report bytes after all owned jobs drain, then qualify that package and its current inputs. Administrative doc-only carrier reuse requires exact complete source maps, explicit effective-scope/config/grant/reader qualification and current required checks; it never qualifies a failed source-identity receipt or closes a phase by itself.

A frozen Windows type-check worktree can still delegate through the existing virtual environment and its editable canonical src path. Capture the actual config/import/startup roles. Normal tagged stale/orphan caches need actual pinned SourceLoader/FileFinder semantics before being classified inactive; valid-header, legacy and hash modes retain their original authentication. Do not delete caches, install packages or assume that every cache is executed merely to obtain a pass.


- ROUTER-PHASE-DEDICATED-TARGETS-20261124 (final Root55406/P7bae79, replaces the concurrent initial171 mapping): P5 --target test3/trader-test3 (.5), P6 --target test/trader-test (.3), P7 --target test2/trader-test2 (.4). Use explicit dedicated targets; no cross-phase borrowing. Historical receipts keep actual targets. Measured three-way capacity main96f35732dd permits THREE concurrent native jobs, one per dedicated target; each phase starts independently. Official locks, x86-first, real deadlines, measured router load and owned cleanup remain; no RouterOS or production configuration change follows from allocation. Current jobs/evidence belong in HANDOFF.


Checked tool dependencies: a failed source proof must stop the dependent add/commit/push inside the same checked pipeline; separate tool calls need explicit successful terminal results before continuing. Bind the full40-hex expected HEAD, not an abbreviated display prefix. A static run whose source changed during its reads is not exact-head GREEN even if the process returned0; use the shared clean detached qualifier and preserve the original mixed-source observation.

Historical external-artifact pins: an incident disposer may need immutable original code whose hash differs from current code. Never replace that original hash with the current file, split the literal or add a generic waiver to silence pre-gate. Shared pre-gate5b permits only its closed reviewed archived-original policy: exact raw consumer bytes/path and historical path/value, both original Git objects verified once per job, auditable classification, every mismatch retaining the ordinary stale-pin refusal. Current-file pin checks and real image/OS custody remain authoritative.


Financial-oracle symbolic enum scope (P11-SYMBOLIC-ENUM-PREGATE-FIX-APPROVED-20261201): the financial-only fixture-pin rule distinguishes statically proved plain Enum/StrEnum symbolic text codes from amounts, even when tags live in risk modules or names contain STOP. Numeric members, numeric-looking strings, fees/hard limits, custom enum behavior and independent-oracle controls remain checked. Do not satisfy a valid-work false positive by reviving self-tamper tests or generic exemptions. Current exact source/control identities belong in HANDOFF and the canonical review packet. Reuse the official pre-gate added-line span for AST diagnostics; a whole-file added=None scan can multiply work without contributing qualification evidence.


- Grimp external imports are squashed to their package root, and pinned import-linter forbids naming external submodules as forbidden targets. A transitive pure urllib.parse codec edge can therefore be a false network-capability finding. Preserve the root prohibition: distinguish only complete positive import syntax in a private graph clone, retain ambiguous/mixed/network edges and native indirect checks, and prove the shared graph is unchanged. This is a tool-data distinction, never network permission or a source-path/hash waiver. Current owning source and qualification remain in HANDOFF.


- Programmatic import-linter checks need raw text field options and the complete real library application bootstrap. Use supported Settings.copy() (its mapping is independent), run configuration.configure on isolated captured settings bindings, and restore both bindings/maps with scoped cleanup. This library TIMER is tooling, separate from genuine UTC/monotonic operation deadlines. Reuse the existing native-contract fixture instead of guessing one adapter at a time.
