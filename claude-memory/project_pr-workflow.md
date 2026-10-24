---
name: pr-workflow
description: Since 2026-10-23 the user wants new work reviewed through GitHub pull requests; where the open PR is and how Claude/Codex continue it
metadata:
  node_type: memory
  type: project
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-10-22T22:36:09.371Z
---

2026-10-23: the user asked (three times, app button "Create PR") for a pull request of the
session's work. GitHub CLI 2.103.0 is installed (`C:\Program Files\GitHub CLI\gh.exe`, not on old
terminals' PATH) and the user signed in himself (`gh auth login`, account prositesa).

Rule since then: new work goes to the session branch and a PR into main; main is NOT
fast-forwarded past the work until the user merges the PR. Batches that were already GREEN before
the rule (R11 batch 1, gate P4-R11-B1) are on main.

Open PR (check it, do not assume it is still open): https://github.com/prositesa/crypto/pull/4,
branch `claude/project-status-remaining-dd262f`, "R11 batch 2". Any assistant (Claude, Codex or
Kimi Code — Kimi joined the balance 2026-10-23) continuing R11 works ON THAT BRANCH (fetch it; it is pushed), pushes to it so the PR updates,
and records each step in docs/HANDOFF.md on the branch AND a one-line pointer on main. The exact
next step is in HANDOFF "Now". Merge only after the batch's whole gate is GREEN and ledger-exact,
and only when the user says so.

**Why:** he wants to review the work on GitHub before it reaches main.
**How to apply:** check `gh pr list --repo prositesa/crypto --state open` at session start; if a
PR is open for the current task, continue its branch instead of committing to main. See
[[continue-without-asking]] and [[codex-claude-cross-memory]].


2026-10-24, Codex 01a16a93-42c6-70e2-b1fe-e906acd06b6e accepted Claude 85437152's stopped
handover. The SAME PR #4 branch is now checked out in the ORIGINAL C:/Users/NSDAA/CRYPTO;
the old .claude/worktrees/project-status-remaining-dd262f checkout is detached, preserved,
and must not be edited as an active lane. Its84 uncommitted source/test files were archived,
hashed and restored byte-exact into the canonical checkout. Evidence:
.cache/continuation-20261024/{recovery,restore,evidence-map}.json.

PR #4 remains OPEN/unmerged; title now explicitly says final verification pending.
Published source checkpoints: KR4 598201443, MV14c 1cdbe35b6, MV7/public-bracket provenance
14d760171; current handoff claim4c245aed. The previous full gate on26e5f6157 ended RED:
layout saw the old launcher's stray gate-run.log, and one loopback run had an extra public
reconnect. All1110 tracked snapshot files were independently matched to that commit;
original raw RED preserved in .cache/continuation-20261024/r11-original-final-red.
The failed-only Linux diagnostic passed2; this is not whole acceptance. Existing successful
work/mutation evidence was reused; no blanket redo. Current-source focused results and open
Linux/ARM debt are in HANDOFF. R12 check/architecture/public native composition and the
loopback diagnosis are continuing in claimed disjoint files. Read HANDOFF's newest Now first;
do not recreate completed adapters or claims, do not merge to main without the user.


2026-10-24, latest user override: parallel task BRANCHES, like Claude, explicitly requested.
AGENTS section3/readme-answers2026-10-24 supersede earlier single-checkout continuation only
for claimed isolated tasks. Original CRYPTO still owns coordination/cache/sync/shared memory.
Canonical PR4 remains claude/project-status-remaining-dd262f; R12 source28f6db052 and docs
7c4ac0515 are published there, remaining exact5Linuxfailure repairs continue IN PLACE.
Temporary review copies under .claude/worktrees/codex-{kr1-risk,mv8-public,kr5-book} share
this SAME memory; none is a second canonical project. All branches published, user merges main.

PR5 KR5: sourcebf377c03f,174Windows+174Linux B PASS,3mutants killed and source review closed;
full gate/ARM/original46960raw-frame replay remain OPEN, no captured whole replay credit.
PR6 MV8: sourcec41430baf, closed sole peerfinding (bare interval without candle prefix).
Before8FAIL/after36Windows+36LinuxPASS,139distinctOKXcases union, originalLinux1199PASS on
deb3ae4bd reused as bounded evidence. Old gate deliberately stopped afterfinding (143/INFRA3);
repaired immutable gate RUNNING PID21556/exec31832 in linux-archives/MV8-REPAIRED.
PR7 KR1: source336f8432f, financial review closed, six typed-flow scanner repairs proven.
First20mutants +second independent20causal kills complete; second220baseline and1091file
identity proof. Empty aggregate-manifest report was corrected WITHOUT rerunning tests and
original retained. Full gate RUNNING PID46756/launcher37648/exec69186, gate-336f8432f.
PR5/6/7 dependPR4 and targetmain; none merged. Do not launch duplicate running gates.

R12 actual native PAPER/SIMULATION Windows approvals and4position collector exercised.
Linux on28f6db052 RED291PASS5FAIL: SIMULATIONmissingnativespec,3wrongstring-vsDecimal
fixture assertions, cold probe imports signing through HEAVY TEST helper rest_support->rig.
Root proved this testfixture import chain; kr4_review owns risk_support/test_risk_command
repairs, root owns architecturefile and any nativewiring fix. Publication concurrency finding:
RISK_LISTING root changes across HTTPawait, publicationSTALE; realHTTPalsoyields, so do not
silently hide it by making all fake calls atomic. Causal reviewer investigating exact native
retry/adoption contract; production availability debt stays open until addressed. Preserve
the291passes; next Linux only failed/affectednodes, not fullrepeat. Production3missing public
observations (24hvolume,lasttrade,independentfunding) remainUNKNOWN. Actualsuccessfulweight178,
not <40 claim. Public extractionb043d54b6 has47focusedLinux passes. OriginalR11RED preserved.

User questioned slow/repeated work. Existing ROADMAP top now has dated2026-10-24 status and
marks old2026-10-15R2/5%/ETA/single-lane figures HISTORICAL. No new ETA/percentage inferred.
Do not rebuild accepted stages or repeat known successful campaigns on assistant takeover.
No allow-deletions. Read newest HANDOFF Now before taking over; don't recreate successful work.


LATEST 2026-10-24, canonical source0525a5d58 (R12 repaired + R14 preparation) publishedPR4.
R12Linux GREEN8repaired/new cases, reused291priorvalidpasses =299distinct; actualcoldpublic
command loads no vault/signing/cryptography. Bounded freshread repair reviewed+causallyproven:
transientclockwinner2reads approves, persistent3reads refuses, missingrow1read refuses.
Production3missing observations remainOPEN; actualuserpubliccheck/weighttarget not accepted.
R14registeredphase4exitnames(no default/acceptance/userapproval), ARMappend3existingpaths,
reportdocs/evidence/phase-4/report.md +missingglossarylines.10targetedcontrolsPASS, static4files
PASS.5actualMVdecorators thorough2500->10000, dev/ci/gate unchanged,0examplesexecutedbyprobe.
Source0525immutable1185files ZIP72d53ae9014edda4975c058de6e6e17122c1926a37227cbaeef5a4d3f8d8aab1.
R14wholegate24696/exec95598, ARM46084/exec11785, thorough22320/exec80035 queued6slotbound.
Original3wholegates stillactive: KR1 46756/exec69186 source336f; MV8 21556/exec31832 sourcec414;
KR5 39176/exec90055 sourcebf377. Read resultJSONs in canonicalcache beforepolling/restarting.
No duplicatejob/repeatedsuccessfulcohort. HANDOFFNow has exactpaths+NEXT, branchdocsupdated.
H1/H2savedpartial recovery now CLAIMED before edits in f6424c666, separate branch
codex/p4-hardening-recovery under canonical .claude/worktrees/codex-p4-hardening.
Root owns shared evaluate/verify; handoff_audit owns state+bypass test, kr4_review owns
book/money/sizing+arithmetic test. Frozen baselines H1 44PASS15actualFAIL, H2 1PASS10actualFAIL,
zero collection/import errors. Selective fixes now H1 64distinctPASS + H2 11PASS. H1cleanup
20affected rechecks no new unique credit, Ruff/format/strictmypyPASS. Shared compatibility
300PASS5FAIL + owned368PASS1FAIL expose saved unconditional moneyquantum reservation bug;
inverse100/3asset-per-contract counterexample also causally reproduced (2 allowed,3 valid).
Native PoolCost whole-order rounded-margin+exact-fee inversion under implementation/review,
no limit/default relaxation. Read newest HANDOFF/actual source pins before continuing;
6oldboundaryFAIL and originalINFRA/staticRED preserved, full Linux hardening acceptanceOPEN.
Canonical docs checkpoint4e124f10d publishedPR4; gate sources/archives unchanged.
SI1frozenguardfileexistsinsavedpartialandneedsadoption; don'tinventoraddmissingARMpath.
All PR4/5/6/7 unmerged; user'smainmerge. Existingsharedmemory ONLY. No allow-deletions.
