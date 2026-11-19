# AGENTS.md: read this first (every AI, every session, every machine)

This project is worked on from several places at once: the user's Windows laptop
(`C:\Users\NSDAA\CRYPTO`), cloud sessions (`/home/user/crypto`), and more than one AI (Claude,
Codex and Kimi Code). The user's rule (2026-10-17): every version made anywhere reaches GitHub,
every change on GitHub reaches every place, the router stays in step, and nothing is ever lost.
`scripts/sync_state.py` does that. Your part is below. Every user decision is recorded in
`docs/spec/readme-answers.md`; this file states the working rules that follow from them.

## 1. Before any other work

1. Sync: `python -I scripts/sync_state.py sync` (on the laptop `C:/Python314/python.exe -I ...`).
   On the laptop the background task `CRYPTO sync` also runs it every two minutes, whichever AI
   is working; run it yourself anyway at the start and the end of your session.
2. Read `docs/HANDOFF.md` (where the work stands, who is doing what, what is next), then
   `docs/spec/RULES-PRECEDENCE.md`: `docs/spec/master-prompt.md` is the sole product
   specification, the user's later answers in `docs/spec/readme-answers.md` amend it, and the
   amendments listed in RULES-PRECEDENCE win over the quoted master-prompt text.
   Then read `docs/spec/mistakes-ledger.md`: every mistake made on this project so far (Claude, Codex and
   its helpers, Kimi, Gemini), what it cost and which rule now prevents it. Add an entry there in the same
   commit as each new fix and lesson.
   For a short Arabic checklist on avoiding coding errors (scope, gates, merge discipline),
   also read `docs/spec/dev-error-protection.md`. It does not replace this file or M§84/M§85.
3. Run `gh pr list --repo prositesa/crypto --state open` (gh is `C:\Program Files\GitHub CLI\gh.exe`
   on the laptop, signed in as prositesa). If a PR is open for your task, fetch its branch,
   continue ON it and push to it.
4. Claim your task on the work board in `docs/HANDOFF.md` (assistant + session + machine name from
   `sync_state.py status`), commit, and sync, BEFORE you start. Never work on a task another
   assistant or machine has claimed; ask the user instead.

## 1a. SIMPLIFY-SELF-TAMPER-FENCES-20261119 (user 2026-11-19, binding over every older lesson)

In-process self-tamper defences are CANCELLED: do not add, request or review-demand any check whose only subject is the program's own code or in-process DATA being replaced or forged at runtime (defining-origin, donor, original function/Code/globals/closure/cell/default, class/MRO/slot/descriptor/annotation, issued-capsule or instance-registry and binding-census fences), and do not write donor tests. Lessons 38, 40, 59, 88, 92 and every paragraph below that mandates such fences (defining-origin, donor0, cold first-import, census, retained-callable, weak-witness and related application notes) are SUPERSEDED for new work; existing fences are removed by the measured simplification plan in HANDOFF. Whole-Root pointer identity is no reason to retry/refuse/revoke when only volatile data moved (PRICE-MOVES-LIMIT-ORDERS-20261119). Everything that protects against real failure stays: risk limits, kill switch, freshness, slippage cap, durable commit and recovery, real concurrency ownership, deadlines, external-input validation, secrets, OS isolation and image hashes, the safe-box, LIVE boundaries and the user's gate rules. Full text: docs/spec/readme-answers.md.

Sentence-level application (P0-NO-NEW-FENCE-GUARD, 2026-11-20): docs/spec/simplify-agents-supersede.md classifies every older lesson sentence that mandates such a fence as SELF_TAMPER, MIXED or REAL. A sentence written `~~...~~ [superseded SS-nn]` is void; a sentence tagged `[partly superseded SS-nn]` stays binding except the one clause that row names; every other sentence stays binding word for word, including the REAL sentences inside lessons 56, 59, 64, 88 and 90 and those listed there for the P5 carrier's lessons, to which the same table applies when they reach main. The shared tool `_wf/claude-85437152/fence_guard.py` turns a net-new fence token in src/ or a new donor-subject test into RED (META RULE).

## 1b. The eight golden rules (user 2026-11-09, readme-answers AUTO-GUARDS-20261109)

Each rule answers one recurring pattern of `docs/spec/mistakes-ledger.md`. Check them before every commit, run,
merge and message. Where a tool enforces a rule, the tool's refusal wins over any argument.

1. MEASURE BEFORE YOU ACT. Every assumption about an environment, kernel, fake, contract, carrier or base is
   measured or read from the real source before code or a run depends on it. A refusal word (EACCES, REFUSED) is
   never absence; a fix without a measured cause is forbidden (NO GUESSING; lessons 8, 70-72, 75).
2. THE TOOL CHOOSES THE SCOPE. Focused legs are the pre-gate's import-graph affected set plus every importer of a
   changed script (and tests/hardening when named), never a hand-picked or packet list (lessons 17, 74).
3. TESTS NEVER BORROW PRODUCTION CLOCKS. Functional waits use FUNCTIONAL_JOURNAL_WAIT_MS; no real-clock deadline
   that is not the subject; no busy spin; nested processes run in their own bounded session (lessons 1, 4-6, 49).
4. RUN ONLY FROM A FROZEN TREE. Every receipt or native run uses its own detached, clean worktree that nothing
   touches until its terminal; receipts are written before and after, never afterwards (lessons 12, 69, 73).
5. READ THE CONTRACT BEFORE THE FIXTURE. Validators, constructors, codecs, enum values, getters, parser defaults
   and report schemas are read from the source before a fixture or proof is written (lessons 18-24, 42-43, 58, 62).
6. PINS MOVE WITH THEIR FILES. MANIFEST rows, sha pins, censuses and hardening anchors change in the same commit as
   their file (lessons 33, 48, 53); the pre-gate checks them.
7. COORDINATE, DO NOT WAIT. A tracked inbox watcher, an answer at once, outputs at their canonical path, rules on
   main, anchored HANDOFF edits, finished rows removed with the merge (lessons 15, 16, 30, 34, 68, 77).
8. REUSE, DO NOT REPEAT. No passed check is replayed without a changed input; one final train; no agent for a
   trivial step; no question whose answer is already recorded or delegated (FINAL TRAIN, lesson 66, Lean agent use).

ONE TOOLCHAIN (user 2026-11-09, readme-answers ONE-TOOLCHAIN-20261109): Claude and Codex use ONE shared, tracked
tool for the pre-gate, receipt runs with their guards, frozen worktrees and the inbox watcher; until it is on main
both use _wf/claude-85437152/{pregate.py,run_with_receipt.py}. A receipt-wrapper refusal (NOT_DETACHED, DIRTY,
SCOPE, PREGATE) is never bypassed; a narrow measurement uses --diagnostic and its receipt never qualifies a piece.

META RULE: a mistake class seen twice gets an AUTOMATED GUARD in the tools (pre-gate, receipt wrapper, linux_gate,
sync), not another text lesson; text stays only for what cannot be checked mechanically. Every new mistake gets its
ledger entry in the same commit as its fix.

## 2. Who owns what (the latest is always in HANDOFF "Now")

- Current ownership (user 2026-10-31 to 2026-11-07; readme-answers "Claude and Codex take turns
  until phases 5 and 6 are fully closed" and "Claude and Codex close phases 5 and 6 together, in
  parallel, handing work to each other"): Claude 85437152 and Codex 01a187fc share the rest of
  Phases 5 and 6, working at the same time with disjoint file leases. Each item has one owner, kept
  in the HANDOFF Now entry addressed to Codex and on the work board; only editing that entry and row
  changes it. Each tells the other in HANDOFF what he is doing, what he hands over and what he
  needs; the receiver takes a handed-over piece without asking the user again, and neither redoes
  the other's claimed work or recorded checks. Dependencies and all phase acceptance gates remain;
  complete 5 and 6 fully before continuing Codex's saved 7, then 8 work (Kimi Code's claimed
  parallel task below excepted).
- Phase 5 split (the HANDOFF entry and board win when they change it): Codex 01a187fc owns E17
  (reads and service composition), then SI9 under the existing E17-before-SI9 decision, MV22 (after
  SI9) and the native order machine. Claude 85437152 owns the integration trains of Codex's stuck
  PRs (each PR merges only with Codex's ACK in HANDOFF; Claude never pushes to Codex's branches),
  the DB_WRITE_FAILED class, the H1-H5 hardening and every product defect it finds, SI8, E18 and
  E19 (after E17's composition is on main), MV21, MV23 and MV24, and V last (readme-answers
  2026-11-04 to 2026-11-06 and the HANDOFF split of 2026-11-05). No completed checks are replayed
  without a changed input, failure or concrete unresolved concern.
- Phase 6, then 7, then 8: Codex 01a187fc; Claude takes the Phase 6 pieces Codex hands over in
  HANDOFF. Phase 6 runs alongside 5 now; temporary task worktrees retain the canonical CRYPTO
  coordination/cache/memory owner. Each source file has one current lease; integrate, gate, review,
  merge, release and deploy with exact source identity.
- Kimi Code helps with bounded slices under these owners; since 2026-11-06 (readme-answers "Kimi
  takes independent work from phases 7–9") it may take a claimed independent task from phases 7-9
  in parallel with 5 and 6 (Codex assigns the preserved Phase 8 Gemini continuation and PR53
  first), without waiving dependencies, phase order or gates. Its open PRs and follow-up rows are
  on the HANDOFF board.
- Since 2026-11-09 Kimi Code is unavailable (readme-answers KIMI-ENDED-20261109): only Claude and Codex work; Kimi's saved branches and PRs stay preserved and its claimed tasks pass to Codex in their phase's turn.
- Phases 9-20: Codex 01a187fc continues them after 5-8, in their dependency order (user 2026-11-04,
  readme-answers "Continue every remaining phase through full closure without routine questions"),
  taking over the stopped assistants' saved work in place; Kimi Code's claimed 7-9 task above is the
  exception. Their work starts when their turn comes.
- Nobody pushes to another owner's branches or edits its files at the same time. A dependency on
  another owner's work is asked for in HANDOFF.
- A phase is complete only when its full required scope, authoritative acceptance gates (x86 and on
  the router), mutations, independent integrated review, verified merges, required release/deployment
  and current HANDOFF/shared memory are complete (user 2026-10-25). A bounded component pass or a
  merged PR is not phase acceptance. Record any unmet dependency explicitly; never distinguish CLOSED
  from complete to hide unfinished work. Continuation never waives a phase gate or authorizes LIVE,
  paid requests or a user-only act.

## 3. Where things live

| What | Where | How it travels |
|---|---|---|
| Code, tests, docs | tracked files on `main` (and work branches) | ordinary commits; `sync` merges and pushes |
| Design plans, router scripts, evidence, fixtures | `.cache/` (git-ignored on purpose; tests require that) | mirrored in the orphan branch `sync-state` (`cache/`) |
| Workflow scripts of the orchestration tool | `_wf/` (git-ignored) | `sync-state` (`wf/`) |
| Router deploy list and router inventory | `.cache/sync-router/manifest.json`, `inventory.json` | `sync-state` (`router/`) |
| Claude's project memory on a machine | `~/.claude/projects/<key>/memory/` | `sync-state` (`claude-memory/`) |
| Uncommitted work of any machine | that machine's working trees | snapshot refs `sync-wip/<machine>/<branch>` |
| Local-only branches | that machine | `sync-backup/<machine>/<branch>` |

Never merge `sync-state` into a code branch and never check it out in the working tree.
Conversation transcripts are NOT mirrored (they contain secrets the user once pasted in chat);
they stay where Claude Code keeps them and on claude.ai.

### Shared memory and continuity (user, 2026-10-18 to 2026-10-22)

- ONE canonical laptop project: `C:/Users/NSDAA/CRYPTO`, the original Claude checkout, with the
  EXISTING Claude project memory and the SAME prositesa/crypto GitHub (2026-10-19). Every assistant
  (Claude, Codex, Kimi Code, Gemini) uses that memory BIDIRECTIONALLY: each reads and updates the SAME
  files in place, with the same relative paths and filenames locally and on GitHub (memory travels
  through `sync-state:claude-memory`). Do not create Codex/Gemini/Kimi memory, renamed copies,
  replacement handoff files or a second active project directory. Different machines have separate
  physical files; continuity comes from the synchronizer, not from shared RAM or automatic access to
  another chat's hidden memory.
- On this laptop the memory index is
  `C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md`. Read it and its relevant
  linked notes at session start, along with HANDOFF and the decision files above. On another enrolled
  machine use the same memory restored by sync. Update existing notes for durable context; HANDOFF is
  the current work board and readme-answers the decision record. Old dated memory status is historical
  when newer HANDOFF entries or verified code contradict it.
- Takeover (2026-10-18): when the user says the previous assistant stopped (for example at its usage
  limit), continue its SAME unfinished work in place: inspect and keep its uncommitted work, update its
  existing claim to name the successor, and leave the exact next step for the next assistant. Reuse
  completed work and saved verification evidence; do not repeat completed checks without a new change,
  failure or concrete unresolved concern. Do not ask routine permission questions again for work that
  is already authorized (2026-10-19). This does not install the background automatic takeover service.
- Cross memory (2026-10-22, «ادخلو جوا ذواكر بعض»): the assistants read each other's working context
  too. Codex's own memory DB (`~/.codex/memories_1.sqlite`) is empty; its working context is its
  transcripts `~/.codex/sessions/YYYY/MM/DD/rollout-*-<thread-id>.jsonl` (names in
  `~/.codex/session_index.jsonl`). Claude's are `~/.claude/projects/C--Users-NSDAA-CRYPTO*/<session>.jsonl`;
  Kimi Code's session logs are under `C:/Users/NSDAA/.kimi-code/sessions/`. On taking over, read the
  LAST few assistant messages of the other's latest session for this task and compare them with
  HANDOFF's NEXT line; read nothing else there, copy no transcript text into tracked files (transcripts
  can hold pasted secrets) and never open credential files. Details and the safe reading recipe: memory
  note `reference_codex-claude-cross-memory.md`.
- Cloud continuation (2026-10-19): continue the SAME task through the existing GitHub/laptop
  synchronizer; do not send the user back to the laptop merely because the session is in the cloud.
  Enrol the cloud checkout on main, restore sync-state and inspect the laptop's latest sync-wip for
  unfinished edits newer than HANDOFF, then preserve/integrate that work before coding. If the cloud
  home is read-only, the synchronizer's existing Host.home selector may point at a writable workspace
  location to restore the SAME claude-memory files; never change HOME. The cloud invocation and exact
  restored path belong in HANDOFF. Checks the cloud cannot run (disk-dependent ones on its overlay
  scratch) stay INCOMPLETE and are left to the laptop/router; keep meaningful focused checks, record
  the verification debt, never relabel RED as GREEN or relax the store/ledger/product limits to pass.
- Linked worktrees (2026-10-19): sync invoked from a LINKED WORKTREE resolves back to the original
  shared checkout before choosing cache, memory, branch and state paths. It publishes unfinished
  worktree edits as WIP, but never restores another full cache or memory into a generated checkout.
  Worktrees the client application creates are allowed; coordination stays in the original CRYPTO
  folder.
- Consolidation (2026-10-19): retire known brain/lane worktrees or registered Copilot copies of THIS
  repository only after preserving their unique code as pending patches, ignored evidence in shared
  cache, a verified complete local recovery archive, and checking that their committed work is on main.
  Remove review copies only when their original bytes still exist and match. Do not delete unrelated
  projects or scan/delete arbitrary home-directory files. Unreadable/too-long paths are a STOP, never
  an empty or complete inventory. An emergency recovery archive is not an active work copy.
- Loose files (2026-10-19): project research, evidence, exports and unfinished work belong INSIDE the
  original CRYPTO folder, at their existing logical paths and names, not scattered under the user
  profile. App-global Claude/Git configuration is not project source or memory; do not relocate it or
  import credential-bearing .env files as part of project cleanup.
- Before pausing or switching assistants, record completed work, unfinished work, exact next step,
  checks/results and blockers in the existing HANDOFF, then sync. Identify claims by assistant/session
  as well as machine, because several assistants share this laptop. Never take another active
  session's task or edit its files concurrently. Re-read a shared file immediately before editing it,
  preserve other sessions' updates, and preserve genuine conflicting edits before reconciling them.
- Gemini or any browser chat must have access to these files/repository to participate; merely opening
  a new chat does not connect its memory. If access is absent, report that limitation and ask for
  access to the existing source, rather than claiming automatic continuity.

## 4. Rules while working

- HANDOFF is part of every completed step (user, 2026-10-24): after each meaningful repair, terminal
  check result, review disposition or merge, update the existing `docs/HANDOFF.md` current Now,
  corresponding work-board row and current summary in the SAME commit as the work/result it describes;
  do not defer this until the session ends. Record the actual status, source commit and saved evidence,
  owner, remaining work/blockers and exact next step. HANDOFF says only what is true now (user
  2026-10-31): replace superseded claims instead of appending a contradictory new status, and remove
  finished, merged and historical entries (git keeps the history). Keep one current Now entry and one
  row per open task. Preserve original failures and evidence. Never infer unfinished work from an old
  entry or replay completed checks without a new change, failure or concrete concern. Verify GitHub's
  actual merge result before recording MERGED; report bounded component completion separately from full
  phase acceptance.

- Parallel work (user 2026-10-23 and 2026-10-24, «مو نفس الفرع كل الفروع اشتغل بالتوازي»): Claude,
  Codex and Kimi Code balance the work and split it between them WITHOUT asking the user for
  hand-overs, inside the ownership of section 2. Each takes unclaimed tasks from the plans (ROADMAP and
  the phase plans) and claims them on the HANDOFF work board. Several independent task branches may run
  in parallel; the original CRYPTO remains the coordination, cache and shared-memory owner, and task
  worktrees are temporary review copies, never separate project memories. Each branch has disjoint
  ownership, its own HANDOFF claim and review evidence; no concurrent edits to the same file (the later
  one waits or works on a branch/PR), no lost patches, no automatic merge into main, no repeated passed
  work. A claim whose owner recorded no progress in HANDOFF for 6 hours may be taken over by updating its
  row and saying so in "Now"; the previous owner then picks other work. Before starting, read the other
  assistants' latest "Now" entries and last messages (cross memory, section 3).

- Lean agent use (user 2026-10-29: «وانت تشغل على اتفه الاشياء ايجينت وبهالسبب تخلص الرصيد»): the usage
  quota is the real limit on finishing the project. No new mapping or "read and summarize" runs: reuse
  the existing maps and the evidence other assistants recorded. Run gates, focused tests, merges, git
  and gh steps yourself with commands. Use agents only for writing substantial code, plus ONE
  independent review per substantial PR; small PRs (docs, small models, a few lines) are reviewed
  directly or by one agent at most. Pace the work across the week. Memory note
  `feedback_lean-agent-use.md`.

- One PR, one goal (user 2026-10-27): keep each PR to one concrete reviewable goal. Fix an actual RED
  immediately under its owner; preserve failures and do not replay GREEN without a concrete cause. A
  queued unfinished PR is not ready for auto-merge.

- Independent review (user, 2026-10-24; readme-answers.md, "Cancel the per-slice independent-review
  blocking rule"): per-slice peer review is NOT a blocking requirement. Continue claimed source changes
  and their meaningful checks without waiting for another assistant to review every small delivery or
  formatting repair. Carry review debt explicitly into ONE later integrated batch review of all
  delivered work before merge. Existing review evidence remains reusable. The merge precondition
  "independent review is closed" refers to that batch review. Required authoritative gates,
  mutation/phase acceptance, exact source identity, file ownership and verified merge rules remain in
  force; this waives none of them.

- Pull requests (user, 2026-10-24, supersedes the 2026-10-23 user-only merge rule): work under review
  goes to a branch and a GitHub PR into main. When the PR's actual scope is complete, independent review
  is closed and all required authoritative gates are GREEN on the source being merged, the responsible
  assistant merges it without another permission question. Resolve dependency order and conflicts
  first; never treat focused passes, mergeable=true or an empty CI list as whole-gate acceptance. Reuse
  valid evidence; do not repeat completed checks without a changed, failed or concretely unresolved
  scope. Preserve shared history with ordinary merge commits, verify the expected PR head at merge
  (`--match-head-commit`), check the merged tree, and sync the merged result to the canonical checkout
  and the shared memory. Close superseded PRs only after their complete changes are proven included and
  linked. The user also authorized the repository's persistent Allow auto-merge setting; enable GitHub
  auto-merge for a ready PR when supported, otherwise perform the same verified merge yourself. Never
  queue unfinished work merely because GitHub has no required checks. This rule alone does not
  authorize router deployment or LIVE. Since 2026-11-05 (readme-answers, "Router deployment and
  phase-closure approval delegated to the assistants") the user lets Claude or Codex deploy source
  whose required gates are GREEN on that exact source, only through the official deploy tools, and
  record his phase-closure approval once every acceptance item is verified with evidence; LIVE,
  RouterOS hands-on acts, provider sign-ins, credential entry and paid requests stay his. Record
  each step in HANDOFF on the PR branch plus a pointer on main. Memory note:
  `project_pr-workflow.md`.

- Dependency integration checks: unchanged test/function AST is not unchanged behaviour when its
  package/grant/doc/config inputs changed. Qualify those inputs explicitly after a dependency merge and
  run the affected architecture checks before an expensive authoritative gate. Preserve failed or
  interrupted runs; a focused pass never upgrades a RED whole gate to GREEN.

- Commit small and often on your current branch; `sync` pushes and merges it everywhere. Never
  force-push, never rebase or reset a shared branch, never delete another machine's refs.
- If `sync` reports a conflict, resolve it (a `*.sync-conflict-<sha>` file is the other side's
  version of a `.cache` file; a code conflict leaves your tree untouched and names the commit).
- No secret ever goes into a file, a commit, a prompt or the chat (SECURITY.md, M§56, M§57).
  If the user pastes a key, do not use it: tell him to delete it and use the vault prompt.

- Production runtime is Linux ONLY on the user's MikroTik CCR2116 (user reaffirmed 2026-10-25;
  RULES-PRECEDENCE.md M1/M56 amendment, lines 45-49). This includes core, risk, execution, storage,
  provider coordination/official CLIs and the web portal, in the planned separate RouterOS containers
  (vps/brain/sbox/workshop), not one compulsory container. Windows is only a development/build/test/sync
  host and browser client; the deployed product must keep working when the laptop is off. Partial
  router deployment does not imply a Windows production architecture. Obsolete Windows runtime text AND
  reachable Windows-only code must be corrected with evidence; do not merely rename a Windows backend,
  install Win32 packages on Linux or copy/read existing credentials. Honor the later Q-SI3-1/A3
  decision (readme-answers, "Q-SI3-1: the program keeps its own vault until SI9" and "Q-SI3-1
  remains binding during the Linux runtime correction"): the program keeps its own Linux
  vault/KeyManager until SI9 alongside the separate safe-box vault, with a shared known-answer
  format fixture and no cross-import/TMP-SB-L6/LOCKED assertion change. Reuse retained vault work;
  this authorized interim duplication is not a reason to invent another vault design.

- The router is the server: container `trader-vps` on the user's MikroTik CCR2116,
  `trader@172.31.0.2`, reachable only from the laptop (his home network), never from the cloud.
  Router files change ONLY through `python -I scripts/sync_state.py deploy`: it runs each file's
  tests first, copies, runs the file's self-check on the router, and rolls back if that fails.
  A new router file gets an entry in `.cache/sync-router/manifest.json`. RouterOS changes
  (containers, network, start/stop) are always the user's act.
- Router SSH from the laptop (every assistant, 2026-10-23): the key `~/.ssh/trader_vps_ed25519` is
  passphrase-protected and is held by the Windows `ssh-agent` service (startup Automatic), so any
  assistant running as this Windows user can use it with NO passphrase and NO key file copy. Use
  the Windows build `C:\Windows\System32\OpenSSH\ssh.exe` (and `scp.exe`); Git Bash's own `ssh`
  cannot reach that agent and answers "Permission denied (publickey)". `sync_state.py` picks the
  Windows build itself. Never remove the passphrase, copy, print or move the private key.
- Testing on the router (every assistant; user 2026-10-29/30, readme-answers "Tests on the router itself,
  never emulated"): NEVER run emulated arm64 tests on the laptop. Target-hardware tests of every phase
  run natively in the throwaway test container `trader-test` (172.31.0.3) on the router, only through
  `scripts/linux_gate.py router-pytest --leg A|B -- <paths>` and `router-gate` (on main since PR #50):
  the runner copies a snapshot of tracked files, uses a cached venv under `/data/test-venv`, holds one
  lock (one run at a time), judges strictly and always removes its run directory. Since 2026-10-31 (user:
  «علم كل الابجورات عن هالكانتين لو احتاجوها») trader-test runs the TEST-ONLY image 0.1.3 and accepts
  `root@172.31.0.3` by the same agent key (root login is allowed ONLY in this test container; trader-vps
  still refuses root), so the runner starts the UID peer broker as root and runs every test as uid 1000
  exactly like the Docker legs (SO_PEERCRED/peer-matrix/admission tests included); that runner is on
  PR #69, merged 2026-10-31 as 7e3a8ca7a. Never run anything by hand as root there. NEVER run
  tests in the product container `trader-vps` (172.31.0.2: market recordings and archive live there);
  the runner refuses it. If `trader-test` is stopped (after a router reboot), ask the user to run
  `/container/start [find where name=trader-test]`. The laptop's native x86_64 Docker legs stay as the
  fast development check.
- What is on the router (read 2026-10-30, trader-test updated 2026-10-31; keep this list current when
  it changes):
  - Hardware: MikroTik CCR2116 (arm64, 16 cores, 16 GiB), RouterOS 7.25, NVMe `nvme1` (1 TB ext4, label trader).
    Containers are started by the RouterOS script+scheduler `start-trader-vps` (waits for nvme1 after a power cut).
  - Network: bridge `br-vps` 172.31.0.1/24; forward filter accepts the laptop to 172.31.0.2-172.31.0.3 tcp/22 and drops
    container-to-LAN and other new traffic into 172.31.0.0/24. Containers reach the internet (exchanges, PyPI).
  - `trader-vps` (172.31.0.2, the product container; image 0.1.2, Debian 13, Python 3.14.8; root nvme1/vps/root, mounts
    nvme1/vps/{home,data,sshkeys} -> /home/trader, /data, /etc/ssh/keys; layers nvme1/containers; memory-max 14 GiB):
    `/data/archive` (~169 GB exchange history mirror: mirror.py, venues.py and its start/restart scripts, bybit/kraken
    data), `/data/tape` (~8 GB market recordings), `/data/recorder` (tape_recorder.py, xv_* tools, start/restart
    scripts), `/data/ollama` (~2 GB local model), `/data/selftest`; in /home/trader the venue key-check scripts
    (binance/okx/kraken) and `ai-setup`/`ai-probe`; AI CLIs installed in /usr/local/bin: agy, claude, codex, copilot,
    grok, kimi (the six subscription sign-ins were confirmed there on 2026-10-25). The files deployed by
    `sync_state.py deploy` are listed in `.cache/sync-router/manifest.json` (12 entries; auto_deploy false).
    Treat everything in trader-vps as the user's production data: no tests, no manual edits.
  - `trader-test` (172.31.0.3, throwaway test container, created by the user 2026-10-30, replaced 2026-10-31):
    TEST-ONLY image 0.1.3 (`nvme1/trader-test-0.1.3-arm64.tar`, built by `scripts/router_test_image.py` from 0.1.2
    with no arm64 code run), root-dir `nvme1/test/root2`, layers `nvme1/test/layers2`, mounts
    nvme1/test/{home,data,sshkeys}, memory-max 6 GiB, start-on-boot=no; holds only `/data/test-runs` and
    `/data/test-venv`. Use it as the bullet "Testing on the router" above says.
  - `trader-test2` (172.31.0.4) and `trader-test3` (172.31.0.5), created by the user 2026-11-09 from the same TEST-ONLY image file
    `nvme1/trader-test-0.1.3-arm64.tar`: root-dir `/nvme1/test2|3/root`, layer-dir `/nvme1/test2|3/layers`, mounts
    `/nvme1/test2|3/{home,data,sshkeys}`, envlists test2|test3 (AUTHORIZED_KEY copied from list test, HOSTNAME
    trader-test2|3), memory-high 3584M, memory-max 4G, start-on-boot=no; the forward rule 'VPS: SSH from the laptop
    only' now accepts 192.168.0.100 -> 172.31.0.2-172.31.0.5 tcp/22. Not usable until scripts/linux_gate.py has the
    closed target selector (test/test2/test3); at most 2 simultaneous native jobs until a measured parallel probe
    (Root, 2026-11-09). Exact commands: .cache/claude-85437152/router-test-containers/KIT-EXECUTED.md.

- Development method (M§84, M§85): a phase or task is done only when its gate is green.
  Practical Arabic summary of the same discipline: `docs/spec/dev-error-protection.md`.
  The authoritative gate is `C:/Python314/python.exe -I scripts/linux_gate.py gate --label <TASK>`
  on the laptop's Docker, plus the router legs above. A cloud session has no access to the Debian
  mirror the gate image needs, so it runs the same tools and both pytest legs with the same
  Python 3.14 and the same locked packages (see `docs/HANDOFF.md`, "Checks in a cloud session") and
  says so.
- Talk to the user in Arabic, plainly and briefly. Record every decision he makes in
  `docs/spec/readme-answers.md` in the same commit as the work it changes.

- Execution contract preflight (user 2026-11-07, «من الان وطالع ماعاد نبي اخطاء تسوون الشي صح من البدايه»):
  before changing a capability, trace its actual consumed path from construction and startup through
  routing, original commit and retirement. Confirm the current concrete input/output types, model
  constructors, table grammar, scope, identities and dependency contracts from the real source.
  Qualify test fixtures against those same contracts before running them; a disconnected helper or
  an always-refusing default factory is not an implemented path. Do this for the affected scope,
  reuse the preflight while its inputs are unchanged, and keep all existing checks and acceptance
  gates. This applies to Claude, Codex, Kimi and every helper.

- Test authoring, three mistakes not to repeat (user 2026-11-06, «علمه ماعاد يعيد نفس الخطا»): (1) a functional test that commits
  through the Core writer imports `FUNCTIONAL_JOURNAL_WAIT_MS` from `tests/support/journal_wait.py`; the product's 500 ms wait stays
  only where the timeout itself is the subject, with a deterministic block (a 500 ms wait on a FULL-sync COMMIT turns gates RED under
  load: the DB_WRITE_FAILED class); (2) before moving, renaming or splitting product code, run `tests/hardening` (h1-h5 pin exact
  source text) and fix or report what breaks in the same PR; (3) test a read path with a real clock at production-sized data, not
  only ManualClock and a few hundred rows, so it stays within its product budget.
- Lessons of 2026-11-07, and the rule that keeps this list growing (user «هاذي المشاكل والأخطاء اللي تكتشفونها
  تعلموها عشان ماتعيدونها»): every defect class an assistant finds gets one short rule here, in the same commit as its
  fix, and every assistant reads this list at session start. (4) Any real-clock caller deadline in a functional test
  that is not the test's subject (a fill or settlement deadline, not only the journal wait) uses
  `FUNCTIONAL_JOURNAL_WAIT_MS`; a 1 s fill deadline turned TRAIN5R RED under load. (5) A test that waits for another
  thread never spins `await asyncio.sleep(0)` or a bare loop: on the router's arm64 the spin keeps the GIL and starves
  the thread it waits for (train6c-arm RED; rs-gil-arm proof); wait with a real tick (`asyncio.sleep(0.001)`) or an
  Event. (6) A test that runs a nested process with a time bound starts it in its own session and kills the whole
  session at the bound (`run_bounded`, tests/unit/scaffold/test_hypothesis.py): `subprocess.run(timeout=...)` waits
  forever when a grandchild holds its pipes (TRAIN5R2 sat 3 h). (7) A `pytest.raises(match=...)` or `re` pattern with
  regex metacharacters is a raw string (ruff RUF043 turned a whole gate RED). (8) Diagnose before fixing: a failure
  seen only on one platform or only under load gets stack dumps (`faulthandler.dump_traceback(all_threads=True)`) or
  timings on that platform first; never stack guesses (a bigger budget and a warm-up read both failed before the GIL
  cause was measured), and revert the guesses once the cause is known. (9) A leg killed at its time limit with no
  faulthandler dump at the kill was slow, not hung: report it INFRA, and start a full gate only on a quiet laptop (at
  most 2 slots busy) without adding your own Docker work while it runs. (10) A branch written before another PR
  registered the same settings reads them from Settings, or pins its copies to the registered defaults with an
  equality test; it never keeps its own defaults or a narrower domain than the config accepts (train-6c review:
  MV21/MV23 copies vs PR95's keys). (11) Before removing a HANDOFF or memory entry because another entry keeps its
  fact, check that the other entry survives the same cleanup (two paired deletions nearly lost PR106's FIRST36 result).
  (12) Every gate or router run whose result may support a merge records its source identity before and after
  (HEAD, tree, git status with untracked files, tracked count and index digest), e.g. through
  `_wf/claude-85437152/run_with_receipt.py`; a summary that says `head: unknown` cannot carry an exact-head ACK, and a
  receipt is never written after the fact.
  (13) Known repeated fault metadata (Root, 2026-11-07, from the Guard 6f43 remedy 32) keeps the exact physical
  owner, task and job of each occurrence, and deduplicates only an exactly repeated debt: distinct tasks or jobs,
  cancellation uncertainty and the original effect, retry and incident history are never merged away.
  (14) Final in-memory boundary (Root, 2026-11-07): publishing a permission is serialized with the immediate in-memory
  reduction it allows; a history read or one sink's prefix lock does not fence another sink. The short in-memory lock
  never waits on the database or other I/O, and a test proves STOP at the final publication boundary with the actual
  owners, not stand-ins.
  (15) A file an agent writes for another assistant (a design, signatures, a delta) is checked at its canonical path
  the moment the agent ends: an agent in an isolated worktree cannot write the canonical `.cache`, so the coordinator
  copies the file there and announces path and sha256 in HANDOFF at once (the E17 SIGNATURES.md sat two hours in a
  session worktree while Codex waited for it).
  (16) Fixture API evolution (Root, 2026-11-07, first written inside PR48 and moved here so every assistant sees it
  now): when a retained functional or unit rig wraps a changed production callback, preserve its exact keyword-only
  parameters and original forwarding. Qualify positive table/render controls against the current closed
  account/context grammar and keep separate unbound refusals; decoded DATA never proves native HOME custody or helper
  authority. Source-pin tests follow the exact reviewed dependency bytes, and their native self-test acceptance is
  requalified separately. Preparation uses exact source literals and existing project tools before dispatch. New
  rules go here as numbered lessons in an ordinary docs commit on main, never only inside a feature PR.
  (17) A focused pre-check of a train or a PR covers every test package that imports a changed module, chosen by the
  import graph, not a hand-picked list (PR141 changed the Store audit path and only tests/unit/paper caught the extra
  audit read; no focused leg ran it, so it surfaced first in the full gate).
  (17) Refusal controls start with the complete currently valid request, including mandatory budgets and account/context selectors, then change only the field being refused. Keep the valid control reaching the intended boundary; an earlier missing-field or unbound-owner refusal must not make it pass.
  (18) AuditLog.rows_with_prefix accepts only the actual dotted namespace grammar. Read its validator before writing a lookup fixture; fixed action lookup uses the original exact-row query/payload APIs. Never weaken the product grammar to pass a fixture (E11 9deb and P6 report metadata repeated this class).
  (19) Generated caller source keeps replacement strings literal: use a replacement callback with re.sub when values can contain Windows backslashes, or replace a uniquely matched whole line. Parse the generated source before freeze or native dispatch and preserve preparation refusals.
  (20) A proof belongs to its exact fully-qualified class/function and source. Similar constructor patterns are not the same component: NativeLocalStateSource constructor checks do not qualify NativeOrderRecords. Read the actual consumer before claiming a delivered fix; compare lock and callback context as well as names.
  (21) A source port of a shared catalogue preserves every untouched TARGET row. Compare predecessor and candidate rows and all anchors before native dispatch; never overwrite other owners' rows with an older whole catalogue or label the resulting failures inherited before checking the predecessor.
  (22) A DATA fixture moved to another book or venue regenerates EVERY bound identifier through the original codecs and validates the complete original constructor before native dispatch; replacing scope alone leaves client IDs/lineage foreign. Preserve the refused fixture and rerun only unexecuted cases (Guard-group PAPER fixture, 2026-11-07).
  (23) Source-proof preparation reads the actual typed catalogue/constructor first: only RUN/EQUIVALENT rows carry mutation anchors, and module origins can be project tests as well as src. Validate the complete proposed edit and every affected source before writing. Put multi-line generated proof code in a parsed file rather than a shell-escaped inline command. Preserve preparation refusals; no native dispatch or readiness follows a failed proof. Preflight the existing constructor complexity budget before adding guards: keep NEW optional-input validation in a small dedicated helper rather than adding a new lint waiver. In controls, narrow a protocol-typed collaborator to its actual concrete type before inspecting concrete private fields; never suppress the type failure. Never autofix RUF100 under a restricted --select that excludes existing suppressed codes: it can delete valid original noqa clauses. Use the full configured rules and preserve the original comments and suppressions with an exact recovery proof before freezing source.
  (24) Validated DATA may be reconstructed by the original API: assert its full canonical content/equality at that boundary, while checking actual owner/Task/receipt identity separately. Read the consumed constructor before asserting packet object identity; a DATA clone is never a replacement owner or a reason to weaken custody guards (dispatch TX2 and captured ReadSet fixtures).
  (25) Deliver each actual completed occurrence to its already-waiting observers before the next await; a later handler cancellation must not erase earlier completed results. Retain results only for live calls, never replay effects or keep an unbounded completion cache.
  (26) A finite batch revalidates its captured original owner references before every next handler after an await. Ownership refusal is outside the per-job retry catcher: retain all unfinished original work and never retry a borrowed replacement.
  (27) A newly introduced await invalidates prior observations of current guards. Recheck the original clock/config/owner predicates at the actual continuation and before handoff, without renewing the original horizon; a completed SENT claim remains SENT and is never settled with CREATED-only O2.
  (28) Before pruning a source directory, compare the actual tracked inventory and each consumed fixture. Keep tracked app/project files; exclude only the identified local metadata and generated worktrees. A directory name alone does not establish that all its contents are disposable or non-source.
  (29) Native financial metadata reads never wait on a lock spanning FULL Store I/O. Publish one coherent immutable finalized root/digest under a short no-I/O lock, including clock/market root assignments. A prior finalized view is detached DATA, never permission to bypass the original final CAS, actual Store head, native custody or current-admission checks. Controller write publication and post-COMMIT physical finalization remain separate obligations.
  Store integrity and audit writability facts come from the actual same-owner check/INSERT/COMMIT,
  never a verified prefix, a pending row, a rollback, a cumulative failure count or a caller flag.
  An audit verifier may call an abort callback: identify an actual original row/anchor failure
  before latching chain corruption; an equal exception message from a callback is not that proof.
  Observe native BEGIN and ROLLBACK errors at their actual statement boundaries as well as COMMIT;
  an inner caller may consume them before a general writer callback observes the exception.
  (30) Inbox acknowledgement consumes ONLY the immutable full snapshot actually read and answered; never refetch at ACK or let another poll overwrite that pending set. Serialize short state updates, preserve later arrivals as unread, and treat Git fetch/show failure as an error, never an empty inbox. Read full addressed lines, not truncated previews.
  (31) Equal derived state or verdicts do not authenticate the full original observation. Bind complete originally selected evidence (prices, classification and read metadata included), reusing the original selector rather than copying its priority. A field omitted from a reduced state can still affect durable rows. Fixtures consume the actual original selected evidence, not a separately reconstructed equivalent outcome.
  (32) Equal position business fields do not erase provenance. A genuine reported flat position must supersede a derived POSITION_ABSENT row with an ordinary audited successor, even when values match. Decide from the verified original row/audit linkage, never a caller flag; ordinary identical reported rows stay no-op, missing reports never imply zero or deletion.
  (33) A file listed in a hash manifest (src/trader_safebox/data/MANIFEST.toml for every safe-box file, the
  hardening source anchors) changes together with its manifest row in the same commit, and the manifest's own test
  (tests/safebox/frozen for MANIFEST) is part of the focused pre-check (TRAIN6E RED on test_web_pins_leaf.py's row).
  (34) Updating current HANDOFF status asserts exactly one match for every affected Now, board, summary and priority-queue entry, then checks that no superseded current claim survives. A missed prefix or silent zero-match replacement is a failed update, not a published result; preserve the latest shared bytes before fixing it.
  (35) A native corrected UTC cut is not comparable with a raw host UTC reading as an authority check. Preserve the exact captured cut and its strict storage bounds in row primitives; the actual Source authenticates its original Clock/controller/epoch and deadline. Never reject a valid positive exchange offset or replace source proof with a raw-host future-time fence.
  (36) A shared development venv can still import the canonical checkout when a tool runs in a task worktree. Qualify the actual module/source origin and set the tool process task source explicitly for import-graph checks; the working directory alone proves nothing. Preserve the failed/foreign-source result and never call it a product pass or replay native work to diagnose it.
- PRE-GATE, MANDATORY UNTIL PHASE 20 ENDS (user 2026-11-07, «حطو قاعده او سوو شي لها عشان ماتتكرر من الآن إلى
  نهايه المراحل كامله إلى ٢٠»): no full gate, and no gate whose result may support a merge, starts until
  `C:/Python314/python.exe -I _wf/claude-85437152/pregate.py <worktree>` is GREEN on that exact clean tree AND the
  focused leg it prints (every affected test by the import graph, the safe-box MANIFEST test, tests/architecture,
  tests/hardening when named) is GREEN with a source receipt. The tool checks in seconds what cost 3 h gates on
  2026-11-07: ruff/format/mypy on changed files, the safe-box MANIFEST against the committed bytes, every literal
  sha256 pin of a changed file, the affected-test list, and (lesson 41) no async scope in any test file reaching asyncio.run/run_until_complete through its helpers, and (lesson 81) no literal pass word assigned to a control row in added test lines. A full gate started without both is a process
  violation and its RED is the starter's error. Every new defect class the tool could have caught is added to it
  in the same commit as the fix (Codex may use it as is or keep an equivalent copy under his own _wf).
  Clarification (Claude, 2026-11-07, for cost only, never to skip a check): when the printed affected set is the whole
  suite or nearly so (a train touching most packages), the focused leg would be a second full leg; the exclusive full
  gate then serves as that leg (same tests, both legs, receipt), and the pre-gate static part stays mandatory.
- FINAL TRAIN (user 2026-11-09, readme-answers ONE-FINAL-TRAIN-20261109 and FINAL-TRAIN-DELTA-20261109): the remaining Phase 5/6 PRs merge through ONE final carrier train with ONE serial x86 whole gate, ONE router A/B run and ONE integrated review; until then each piece gets only its pre-gate and focused legs. A repaired RED final gate is requalified by a delta run instead of a second whole gate only when ALL hold: (1) the RED run is complete, its receipt PROVEN_CLEAN_AND_UNCHANGED, and every failure has a measured cause; (2) the repair changes only Python files under src/ or tests/, and none of: data, config, TOML/JSON/YAML, shell, Dockerfile, deps/locks, pyproject.toml, scripts/linux_gate.py and its fixtures, tests/conftest.py, tests/support/, a file another test reads by path, or a safe-box MANIFEST row other than those of the changed files; (3) the repaired carrier differs from the RED head only by the repair commits; (4) the pre-gate is GREEN on the repaired head and its affected set is not the whole suite; (5) the delta run covers every failed test of the RED run, the pre-gate import-graph affected set of the repair, always tests/architecture, tests/hardening and tests/safebox/frozen, and the tools step on the whole tree, on both x86 legs and both router legs, each with a source receipt on the exact repaired head; (6) the integrated review covers the repair. If any condition fails, the whole gate runs again.
- END-TO-END PATH FIRST, UNTIL PHASES 5 AND 6 CLOSE (user 2026-11-09, readme-answers E2E-PATH-FIRST-20261109): the
  axis of execution is ONE complete small path proven natively on the router: start -> one PAPER order -> its result
  durably stored -> restart -> correct recovery of that state. Every blocker found on this path is fixed and verified
  before any work is counted complete; separate component passes never count as progress toward closure without it.
  Every status report and HANDOFF summary names the furthest step of this path proven natively, with its evidence, and
  the next blocker. Work that is not on the path waits unless the path's owner says it does not block.
- TEST CAPACITY (user 2026-11-09, readme-answers WASTE-RULES-20261109): repeated whole gates are replaced by the ONE
  final train and the strict delta rule (FINAL TRAIN above); native runs use the three throwaway test containers
  trader-test, trader-test2 and trader-test3 through the closed target selector of scripts/linux_gate.py once its
  probes are accepted. Each run names its target in HANDOFF; at most 2 simultaneous native jobs until the measured
  parallel probe is accepted; trader-vps is never a target. Lessons 73-77 cover the process mistakes of 2026-11-09.
- NO GUESSING, for every assistant and helper (user 2026-11-07, «ممنوع التخمين سواء لك او لكوديكس»): a change
  that claims to fix a failure states its MEASURED cause in the commit message and HANDOFF: a stack dump, a timing
  or counter measurement, an exact log line, or a causal test that fails before the change and passes after it.
  When the cause is not measured yet, the next step is the measurement, never a change. 'Try a bigger budget /
  a warm-up / a retry / another order and see' is forbidden; a reviewer rejects any fix without causal evidence,
  and a guessed change already pushed is reverted when the real cause is found.
- PARALLEL WORK LAW (user 2026-11-07, «حطو قانون منظم للتوازي بالعمل»); it binds Claude, Codex and every helper
  (UID, P6, E11, agents), who count as their owner:
  1. One writer per file. Before editing a file, check every open branch's diff against main for it (the open PR
     file lists; `git diff --name-only origin/main...<head>`). If another owner's open branch changes it, ask in
     HANDOFF (TO <owner>) and edit only after RELEASED, or on a later branch merged after theirs.
  2. Cross-impact is the changer's duty. Before pushing a change to a PR, run the affected tests of EVERY owner
     (pre-gate import graph), not only your own. If your change breaks another owner's test anyway, its repair is
     your first priority, agreed with the file's owner in HANDOFF.
  3. Integration only through trains: a PR merges only from a train carrier built from exact heads on current
     main, pre-gated, full-gated and router-checked with receipts; one train holds the full gate at a time.
  4. Shared infrastructure (scripts/linux_gate.py and its fixtures, tests/conftest.py and tests/support, the
     safe-box MANIFEST, source-pin tables, AGENTS.md, the HANDOFF format) changes only after a HANDOFF notice with
     the reason, and rules land on main as numbered lessons, never only inside a feature PR.
  5. Laptop Docker: a full gate runs alone (every other owner at 0 slots until its owner releases the turn in
     HANDOFF); focused legs use at most 2 slots per owner; announce a full gate before starting it.
  6. Messages follow the live-coordination rule below; a helper's output for another owner is published at its
     canonical path and announced at once (lesson 15).
  (37) A separately retained asyncio Task transports SystemExit/KeyboardInterrupt as an explicit error outcome after its original finally; its observer rethrows the SAME error after truthful owned cleanup. Task.exception() alone cannot prevent process interrupts escaping the event loop. Isolate actual interrupt controls in bounded process sessions and preserve unconfirmed resource debt. Retain the actual first process interrupt before an original finally can replace it, and retain distinct secondary close failures without reporting a failed close as retirement.
  (38) ~~Original-method checks compare against function references captured at trusted module initialization, never fresh mutable class attributes that can compare a replacement to itself. Require actual owner binding; class-level replacement controls accompany the original instance replacement controls.~~ [superseded SS-02]
  (39) A fixture helper that creates directories without exist_ok is not idempotent. Construct shared Settings once for multiple real runtimes, preserving the original assertions and runtime/Store identities; never hide FileExistsError with a broader fixture cleanup.
  (40) ~~Inventory every actually consumed method in an original-function fence, including synchronous invalidation. Capturing a subset does not protect a dynamic call omitted from that subset; qualify the exposed path with real owner class-replacement refusal and unchanged original positive behavior.~~ [superseded SS-03]
  (41) Before calling a fixture from an async test/helper, trace its real helper calls for asyncio.run. Create such a fixture synchronously before entering the running loop and pass its actual objects into the coroutine; never nest asyncio.run, replace the real owner with a mock, or count a setup error as a product failure. Run the cheap async-fixture AST check against the actual task source before native execution.
  (42) A Runtime property may construct a fresh repository facade on each access. Read its getter before
  asserting identity: compare Engine/System ports to the original retained native composition's instance,
  and compare distinct legitimate facades by their actual Writer/Clock metadata. A setup identity failure
  is not a product failure; matching facade metadata does not replace native origin or custody proof.
  (43) Before deriving a new fixture record identity from a real record, inspect the original bound-identity
  validators. Never retain another record's opaque venue or child ID. Keep the declared query's ID and
  exchange timestamp coherent with the original record before execution; a fixture mismatch is not a product failure.
  (44) Shell fixture slices end at a unique complete top-level command boundary, not the first repeated
  substring inside a new branch or heredoc. Preserve the original full guard and validate syntax separately
  before interpreting its refusal exit code; changing a prefix selector never changes product or refusal oracles.
  Qualify EVERY extracted fragment, including payload delimiters: an earlier sibling heredoc can match the
  same first line while silently expanding unrelated shell body in a transport fixture.
  (45) Compare stable native state separately from per-read observation metadata. If the original census
  re-samples its monotonic/UTC observation fields, normalize only those two incidental fields in comparison
  copies, retain the actual observations, and keep every audit/root/generation/owner and execution row strict.
  Prove the original equality cause and changed-row refusal; a host value probe never counts as native runtime acceptance.
  (46) A new guard that overlaps an existing mutant's guard can make that mutant equivalent: the check still passes
  because the other guard refuses. Before a guard merges, run every mutation on the same refusal path; when one
  stops biting, measure each single mutant and the combined one with a probe, then mutate the whole refusal with
  the same check and assertion. Never delete or weaken the mutant. Build backslash escapes in probe strings
  with chr(92) or write the file with an editor tool: a shell heredoc can strip one escape level.
  (47) A test isolating a downstream policy supplies newly mandatory upstream metadata explicitly and
  proves the intended subject is reached. Synthetic role/account fixture input stays DATA, with its own
  retirement assertion; it never relaxes product guards or counts as native role, permission or process proof.
  When a composite DATA fixture changes book or scope, rebuild its paired scoped facts through the
  original closed validators too. A new LIVE label on synthetic facts never promotes them to native evidence.
  (48) When generated IMAGE inputs change, update the exact source, COPY and report provenance censuses
  together. Keep generated artifacts bound to their original source producer, preserve legacy field order,
  and test missing or substituted new leaves; never solve drift with a broad COPY allowlist or omitted hashes.
  Qualify dependent literal counts, exact COPY lists and current documentation claims in the same change;
  retain closed path/mode assertions and historical evidence instead of dropping the stale assertions.
  (49) Bound large DATA setup batches independently from the behavior under test. If an original
  checked Writer call times out before the subject, preserve that setup failure and retain every record,
  original producer and per-call budget when batching setup; never report a setup timeout as the intended
  product cause or weaken the subject watchdog, physical-state assertions or cleanup.
  (51) A static scanner of hosts, names or identifiers ends every match at a token boundary. A prefix
  match ("turn.completed" read as host "turn.com") is a scanner defect: narrow the pattern to the sibling
  scanner's boundary and replay old versus new over the whole scope, showing only the false matches drop and
  every real one stays. Never add the false name to an allow-list.
  (52) A derived artifact built on a pinned base (trader-test 0.1.3 on trader-vps 0.1.2) compares against a
  frozen, sha256-pinned copy of that base's input, never against a source path that later work keeps changing.
  (53) A test that pins a whole table imports it in any form, including `from package import module`; the
  affected-test graph (pregate) resolves every import form, so a changed table file always selects its pins.
  (54) A 64-hex literal beside a path is not always that file's sha256 (exec_static pins an AST digest). Judge a
  pin as stale only when its merge-base form equalled the file's merge-base sha256; leave other digests to their
  own test. Keep a positive control: a real whole-file pin must still go RED after the file changes.
  (55) A PR body or HANDOFF line copies the gate's verdict word and every count from its receipt: RED with
  "N passed, M failed" and the failed ids, never the pass count alone. Re-read the receipt before writing.
  (50) Track secret-free IMAGE defaults as explicit example/template source, not under the private
  runtime-config basename. Keep the installed runtime path and bytes unchanged when fixing snapshot
  omission; preserve original secret filters and historical source-report schemas instead of allowlisting.
  (56) Native SYSTEM recovery journal operations use the existing retained worker and original registered
  actor, scope and journal. ~~Freeze original bound primitive functions at genuine binding and revalidate
  their custody before use.~~ [superseded SS-01] A missing/None observation, timeout or cancellation never proves physical
  never-sent completion: retain the actual operation and unobserved outcome until real callback retirement.
  (57) When replay joins two durable facts to one physical FULL, compare their exact authenticated
  subsequent marker sequences. Equal pass hashes and financial roots can recur across distinct
  transactions; they never prove one interval. Keep an actual same-FULL positive beside the separate-FULL
  causal refusal, with every original audit, owner and outbox check unchanged.
  (58) Optional enrichment cannot revoke independently authenticated primary DATA. Native operation
  variants must join the actual issued work, backend and physical owner before effects; a guard on a sibling
  variant is not coverage. Keep actual no-effect and healthy-owner controls, with functional database waits
  explicit; separate production-default deadline failures from those functional results.
  Test Settings and the actual native Core audit/value/version must represent the SAME explicit rows.
  Serialize the SAME typed fixture DATA with its original canonical codec before strict roundtrip validation; generic JSON spelling must not change or bypass original decimal/value semantics.
  When a durable codec promises exact validated native representation, preserve Decimal sign/digits/exponent for values AND origins before generic canonical formatting; equal numeric values do not satisfy an exact-representation comparator. Keep the original comparator and roundtrip oracles.
  Before serializing a producer result, check its exact native type against the original codec.
  A frozen dataclass is not a BaseModel or Mapping; use its original typed copier when no codec
  exists, rather than inventing asdict/generic JSON conversion or repairing defaults.
  (59) ~~A native binding fence compares each bound operation with the original function captured from
  its defining module before caller construction. Comparing it with the current class attribute lets
  class replacement change both sides. Freeze every operand in that same closed binding census, preserve
  the existing owner and check order, and test the healthy binding plus each affected replacement without
  executing the donated callback.
  Apply the same before-getter rule to newly consumed DATA fields: use the defining original slot descriptor and verify its exact owner/class slot before reading it. A property returning the genuine original value still must not execute; cover donor0 and healthy restoration on the real owner.
  A retained original helper can still dispatch mutable module aliases. Fence those actual namespace operands against defining originals before calling it or its retained currentness closure; original function Code/globals identity alone does not freeze the values dispatched through its globals.
  A constructor-shaped native shell may have uninitialized slots. Authenticate its actual completed-instance registry before reading the original slot descriptor; normalize only a missing builtin slot to the same strict domain refusal. Keep copy/unissued-shell controls and a genuine issued missing-slot/refusal/restoration control.~~ [superseded SS-04]
  (60) Keep causal diagnostics bounded by meaningful events, not hot helper successes. For a
  frequently called assertion helper, collect its exceptions only and retain the trace callback so
  later exceptions remain visible. Keep the original fixed CodeObjects, outer phase events,
  guard/budget/data and event cap unchanged. Overflow means UNKNOWN, never a guessed cause; preserve
  that run and repeat only the corrected diagnostic, reusing unchanged passing cases.
  Monitoring diagnostics must preflight the exact supported event mask on the same Python version before native dispatch. sys.monitoring PY_UNWIND is global-only; never pass it to set_local_events. Prefer only the required local START/RETURN events, prove callback cleanup with a standalone no-product sample, and preserve any failed probe separately from the original product failure.
  An error label or incidental age is not the failing predicate. When an existing original clause trace identifies a different guard, preserve that evidence, observe the exact original operands without another probe, and qualify their change before selecting a repair.
  Starting a market hub schedules its jobs, not listing readiness. A functional native test must observe the actual universe listing before watch, assert the accepted WatchResult and resulting candle tracking, then add history. Instrument risk-listing metadata is not universe membership; never repair unknown membership or tracking by hand.
  Before asserting a native negative error, trace the actual ownership boundary used by that operation. Execution and retirement may intentionally have distinct exact refusal codes; update only the mismatched test literal and retain every before-getter/no-effect oracle instead of broadening the exception or regex. [partly superseded SS-16]
  (61) When durable admission requires the HUMAN record to be the current journal tip, validate
  and retain its INTENT before local cleanup can append state. Retire previous operations before
  registering the new pending operation, so cleanup cannot cancel that new operation itself. Keep
  exact HUMAN/INTENT lineage and UNKNOWN handling on real cleanup failure; never relax the tip
  check or infer physical completion from publication.
  (62) When a real producer adds an audited action, integrate its consumer with the complete original
  causal protocol, not an action-name allowlist. Trace the actual closed payloads, predecessor and
  immutable fields, genuine Writer/audit owner, physical rows and conditional outboxes. Qualify multiple
  fresh fills, a zero-new-fill nonterminal update and terminal outcomes with the original producer;
  preserve existing action calls and reject missing or donated context before granting authority. [partly superseded SS-15]
  Media-fault fixtures first prove the original append-only trigger refuses the mutation; use the
  existing test-only corruption pattern and restore its exact captured definition before observing
  the consumer. A trigger/setup refusal is not evidence that the intended consumer rejected damage.
  Read the original producer's value codec before comparing payloads: object-only wrappers reject
  scalar quantities and effect lists. Serialize each actual dataclass effect through its original
  closed field expression; preserving an object wrapper or traversing an unsupported dataclass is
  not a valid shape correction.
  Derive stored enum labels from the original enum's value in assertions and bound SQL predicates;
  a display/member name can differ from its persisted value and make a healthy assertion fail or a
  corruption fixture select zero rows. Qualify every such new predicate before native execution.
  A negative must prove its intended guard, not pass through a later unrelated refusal. Assert the
  original guard-specific error; if that error occurs at multiple sites, prove the actual original
  code object and fixed causal sequence in the exception. Keep genuine positive and physical joins.
  A callback already on the original Writer reads that same captured connection directly; never
  submit a bounded synchronous wait to its own Writer. Preserve the off-thread functional wait,
  actual append-before-abort observation, rollback, restart and idempotence oracles.
  Authenticate the current committed QUERY effect's exact original receipt independently from its
  earliest historical reception. A valid older same-boot, same-fill Source note is not a conflict:
  validate every matching original note, retain the minimum original time only, and keep the current
  OMS evidence/event/cause and physical effect joins. Foreign boots never donate a reception point.
  Before formatting or checking a new test addition, verify that the complete original module
  prefix is unchanged and the whole new node is at the true module end; preserve displaced
  assertions and preparation-failure bytes before correcting a partial patch anchor.
  If an upstream supplier rejects damaged physical lineage before the intended primitive, retain
  that composed refusal with a finite source-qualified error set and separately prove the original
  owned primitive's exact causal error using actual physical inputs. Never weaken the supplier,
  reset its cache, substitute an audit/row or count an unrelated earlier refusal as downstream proof.
  Trace properties as real operations: a native owner getter may itself issue a bounded Writer
  call. Capture the genuine port before entering its callback, then use that same captured owner
  and connection for identity checks instead of invoking the public getter from its own Writer.
  (63) A production deadline includes the CPU work before its physical write. Measure the original
  full-capacity path and remove avoidable per-byte Python work without skipping any authenticated
  bytes. An equivalent bounded native byte scan must retain whole-tail corruption, empty-tail,
  chain, custody and post-fsync deadline checks. Host CPU measurements are diagnostics only;
  qualify the unchanged production deadline on Linux and target hardware before claiming repair.
  (64) Startup consumes the actual native SYSTEM recovery, not a second journal facade or
  a readiness flag. Bind each sealed actor to the SAME captured journal used by its OMS, await
  every original actor recovery before Source or venue startup, and retain the one startup task
  through observer cancellation. Recheck the sealed actor set, owners and original methods after
  awaits; a missing result, error or cancelled operation is never an empty successful recovery. [partly superseded SS-05]
  Cancellation controls must name the exact post-await owner refusal and retain the actual native
  job through physical retirement; a broad exception type alone does not prove that causal fence.
  (65) Preserve distinct order-type filters from the actual listing. A MARKET quantity rule
  must not replace the original general LOT rules or clamp a valid LIMIT order. Extend the
  explicit profile with complete native facts, retain old wire bytes when those new facts are
  absent, and reject unsupported/partial observations instead of inventing a step or bound.
  Qualify the producer and its actual matching consumer; host-only logic is not native acceptance.
  (66) Before asking for a product decision or reporting a user-dependent blocker, qualify the
  existing answers, precedence and delegated defaults against the original producer contract.
  Missing composition code is implementation debt, not a new user decision. Never require a new
  manual setup or real deposit for PAPER when existing policy already delegates its configuration;
  preserve approved limits, actual market facts and separate LIVE authorization.
  (67) An identity compared across time or between a held FD and its path uses only stable fields. A
  directory's st_nlink counts its subdirectories, and the /proc root's is the KERNEL-WIDE process count, so any
  process birth or exit in any container changes it: drop only that field (dev/ino/mode/uid/gid still fence)
  and keep it where it is stable. Fix every copy of the pattern together, and prove it with a native test that
  starts real processes between the reads (RED before, GREEN after); never fake stat values or rerun a red away.
  (68) A merge record removes, in the same commit, the board row of every task that merge completes. The merger
  checks each contained PR and its row (gh state MERGED, head an ancestor of main, no remaining step in the row or
  in a newer Now line) and rewrites a partly covered row to state only what remains. A train merger does this for
  every contained PR, not only its own row. A merged PR alone never makes a row finished.
  (69) A receipt run's worktree is frozen until its terminal: no commit, edit, checkout or mutation probe in it
  while the run is active, because the receipt proves source identity only when head, tree and index match
  before and after. Make follow-up commits and probes in another worktree, then rerun only the changed scope on
  the new head. A run whose identity is unproven is UNQUALIFIED even when every test passed.
  (70) A test observing a process blocked in sigwait/sigtimedwait recognises the wait by its syscall number
  (/proc/<pid>/syscall: x86_64 128, aarch64 137) and the block by the mask the process reads back after the
  wait: during rt_sigtimedwait the kernel removes the awaited signals from the SigBlk /proc reports, so a SigBlk
  poll never sees them (SI9 workshop idle, measured SigBlk 0 with wchan do_sigtimedwait, 2026-11-09).
  (71) A test that starts a subprocess with pipes closes both pipes in its finally on every path. A pipe left
  open by one failed test surfaces as an unraisable ResourceWarning (unclosed BufferedReader fd N) in whichever
  later test collects it, so one RED appears as unrelated leg-specific failures; read those fd numbers first
  and fix the leaking test, never the test that happened to collect it.
  (72) Assert on a test fake by what it actually records. When the product moves a declaration earlier
  (ServiceSpec built before the first filesystem effect), a fake that records construction is no spawn count:
  assert real effects through the fake's own effect record (forks) and pin the declarations separately. A
  fixture helper that makes only leaf directories needs its parent created by the test, never parents=True
  inside a shared helper that other tests rely on to refuse a missing parent.
  (73) Every receipt run and every native packet runs from its OWN detached, clean, frozen worktree (`git worktree add
  --detach <exact sha>`), never from the working worktree. Name that path in HANDOFF, never edit or switch it, and
  remove it only after the run's owner says it ended. (A branch switch in the working worktree during a run cost a
  rerun and blocked another owner's native run on 2026-11-09.)
  (74) The x86 focused legs of a piece are the pre-gate's full import-graph affected set against its merge-base with
  main, plus every test importing a changed module under scripts/; a native packet list or a hand-picked list is never
  the focused set (lesson 17). A test missed this way surfaces later in someone else's run.
  (75) A native control lists its environmental preconditions (ownership/mode of every parent it observes,
  capabilities, mounts, uids, processes) and measures each one before its first effect, read-only and before any
  privilege drop, or in the governed census of the same run. An unmeasured precondition is never an oracle input, and
  a refusal word (EACCES, REFUSED) is never read as absence. The oracle cleans up its own recorded names on failure.
  (76) Host pytest runs with --basetemp outside the worktree (the session scratchpad), and commits stage explicit
  paths: never `git add -A` after a host test run (it committed pytest-of-<user> folders on 2026-11-09).
  (77) The HANDOFF inbox watcher runs as a tracked background job whose exit wakes the session and is restarted after
  every --ack; a detached watcher (`&`, disown, output to /dev/null) is no watcher.
  (78) An agent inherits the coordinator's current directory as its writable worktree. Launch agents and workflows
  only while the session's current directory is its own working worktree, never a frozen run worktree (cd into a
  frozen W made the SI9 cofactor agent commit there on 2026-11-09). An agent refused in its target worktree stops
  and reports; it never commits in another worktree. If it happened: anchor the commit on its branch, return the
  frozen W to its recorded head with a clean status, and say so to whoever relies on that W.
  (79) A source-identity probe never writes: run every git call of a before/after identity with GIT_OPTIONAL_LOCKS=0.
  A plain `git status` refreshes and rewrites the index stat cache, so the index digest changes with no source change
  (measured on the SI9 route B image build 2026-11-09: run 1 kept UNQUALIFIED, run 2 lock-free and unchanged).
  (80) A Windows host pass does not qualify a fixture for the Linux legs. A test that calls a real runner function
  stubs its git inputs (the leg runs a snapshot without .git), and a fake filesystem creates the ancestors of a tmp
  path (/scratch/basetemp/... on Linux, C:/... on Windows). Measured on PRE-precond-a1a9-A/B 2026-11-09 (23 errors
  'installed-role Git input unavailable' + 28 KeyError 'basetemp', host 295 passed).
  (81) A control row is produced by running its subject on a concrete input and comparing the actual output. A literal
  success word assigned into a results/checks map, or a row that cannot fail, is not a control: it hides the case it
  claims to cover. Every new control shows one mutant of its subject that turns it RED (L46). Measured 2026-11-09: the
  CENSUS-S1 controls set 'healthy_dirty_is_1_not_infra' = 'ok' without running diff-index 0/1 (Root found it). The
  pre-gate now flags a literal pass word assigned to a subscript in ADDED test lines outside a try success path, and
  `pregate.py --check-controls FILE...` checks untracked producers/controls the same way.
- Live coordination between assistants (user 2026-11-07, «ليش مافي تناسق لحظي بينك وبينه يعني لو ماسألتك كان
  ماتزامنتو لحظيا»): while working, each assistant watches origin/main HANDOFF for new or changed lines addressed to it
  (TO CLAUDE / TO CODEX, RELEASED TO, MERGE ACK) at least every two minutes, e.g. with
  `_wf/claude-85437152/watch_inbox.py` (exits with the new lines so the waiting session is woken), and acts on or
  answers each one in HANDOFF in its next step, never only when the user asks. A request is answered by a line
  starting `ANSWER <date time> TO <name>:` in the asker's entry or the answerer's own entry. Nobody waits silently.
- Live coordination between assistants (user 2026-11-07, «ليش مافي تناسق لحظي بينك وبينه يعني لو ماسألتك كان
  ماتزامنتو لحظيا»): while working, each assistant watches origin/main HANDOFF for new or changed lines addressed to it
  (TO CLAUDE / TO CODEX, RELEASED TO, MERGE ACK) at least every two minutes, e.g. with
  `_wf/claude-85437152/watch_inbox.py` (exits with the new lines so the waiting session is woken), and acts on or
  answers each one in HANDOFF in its next step, never only when the user asks. A request is answered by a line
  starting `ANSWER <date time> TO <name>:` in the asker's entry or the answerer's own entry. Nobody waits silently.

- Parametrized refusal controls choose the operation outside pytest.raises, then put only the actual target call inside the block. Run the project Ruff check before freezing generated tests; a static preparation failure is preserved and never reaches native dispatch.

- Before an expensive dependent native run, compare the frozen supplier hashes with newer accepted prerequisite fixes already delivered to the project. Integrate those required inputs with ordinary history first; an old financial codec ancestor is not the current qualified input merely because a new kernel test is unchanged. An externally interrupted diagnostic run stays explicitly interrupted and cannot become whole-gate acceptance.

- Before a carrier full gate, qualify current main against the candidate by actual non-document paths and blobs, not a remembered docs-only update. Preserve and integrate already-merged parallel source changes before freezing the final candidate. A GREEN gate on an older carrier is reusable evidence for that carrier, never a GREEN claim for an untested composition.

- Test authoring: pytest reserves the parameter name `request`; never use it in
  `@pytest.mark.parametrize`. Check new literal parametrize names before the first native run. On a
  collection error, preserve the result and passing files, fix only the offending variable without
  changing payloads/assertions, and run the previously uncollected scope only.

- Effective task scope: before a new task or capability expansion, verify the current phase plan hash
  and its superseding amendments, departures and cross-plan ownership rules, not just the original
  numbered task. Record the applicable amendment and effective owner in the existing task claim/evidence.
  Reuse that preflight while its inputs are unchanged. A narrow later exception applies only to its
  stated scope: Q-SI3-1/A3 retains vault/KeyManager custody until SI9; it does not authorize Core
  exchange writes contrary to P5 AMENDMENT 5. Preserve a wrong-scope experiment and its results as
  historical UNQUALIFIED, then correct it with ordinary commits; never upgrade its passes into acceptance.

- Check orchestration must fail fast. PowerShell does not reliably stop after a native process returns
  nonzero; `$ErrorActionPreference` alone is insufficient. Use checked Python subprocess calls or
  inspect `$LASTEXITCODE` after every dependent external step. A failed proof, static check or freeze
  must stop the dependent readiness/commit/push sequence. A deliberate WIP or failure-record commit is
  allowed only when Now, task row and summary state the failure and exact next step; never let a shell
  fall-through imply readiness.

- Before a focused native run, validate literal file/class/function selectors against the frozen
  source AST and check literal parametrize names for reserved `request`. Do not import tests or launch
  Docker merely to check a spelling. Pytest still validates parameter IDs and dynamic collection.
  Archive identity must match before AND after the run; a source-identity failure is
  nonzero/unqualified even when pytest itself passes. Preserve earlier collection/proof failures and run
  only the uncollected, changed, failed or concretely affected scope.

- UTF-8 on Windows: read and write project text, JSON, plans, evidence and memory with explicit
  encoding="utf-8" in Python. Never rely on Python 3.14 Windows defaults when comparing ASTs or
  literals. For PowerShell pipelines containing Arabic or other non-ASCII source, set UTF-8 output
  before piping to Python. Preserve original bytes before any decoding repair; a display/decoding
  artifact is not a source change.
  When a control row must remain ASCII after switching its file reader to UTF8, check the complete selected row before strip/split. Preserve its original ASCII line boundaries explicitly: Unicode NEL/line/paragraph separators must remain DATA and cannot create or terminate a UID control row. Non-control process names may contain Unicode.

- A physical fsync stall under competing development legs is measured infrastructure context.
  An optional serial full gate keeps the same tools, BOTH complete suites/environments, timeouts,
  strict skip/failure policy and source identity. Never replace the full gate by replaying a
  formerly failing timing node, adding a skip, or changing the product deadline.
- Derive argparse test expectations from the declared parser defaults; an absent repeatable
  selector can be None while still requesting the complete tool list. Preserve a wrong-oracle
  preparation result and rerun only the failed/uncollected host control after correcting it.

- Agent dispatch: send_message communicates only with an already running agent. For an actionable
  assignment or release to an idle/completed agent, use followup_task (or the actual resume API) and
  verify its reported running state. Do not count queued messages, pending initialization or completed
  agents as active progress. Resume the same ownership and reuse existing evidence.

- Native DATA invalidation: qualify the complete original begin/complete transition. Begin may close a boundary and successful completion repair it while publishing DIAGNOSTIC_ONLY. Withhold the old publication for that authenticated unavailable state; reject direct field changes inconsistent with the actual Root, including after an earlier legitimate transition. [partly superseded SS-14] Inspect the defining record fields (compacted _FencePoint.cause, not predecessor _MarketFence.kind). Exercise setter detach/reattach and direct mutation/refusal/restoration before and after it; a point existing alone is not authority. [partly superseded SS-14]

- For a negative control on a live stream, retain its actual baseline immediately before the synchronous mutation and compare that SAME value after exact restoration. A prior sleep may admit a newer real publication. Do not recapture the expected value after the effect or replace equality with a weaker predicate.

- Qualify repository-wide unchanged inputs with a batched Git diff/tree/index operation. Do not spawn a process per file for whole-tree blob comparison; preserve an interrupted slow preparation as unqualified and replace only that preparation, not passed tests.

- Before asserting an age/future refusal in a real PaperMarket lifecycle, establish every earlier exact listing/book prerequisite through the genuine external REST/WS producers. Keep snapshot/depth/ticker counters coherent per connection; a missing-book refusal does not prove the intended age rule. Preserve the original freshness limit, raw price lineage, and negative oracle.

- Before dispatching a special gate variant, validate its complete command against the frozen parser, including required flags retained from the ordinary command. `router-pytest --root-control` still requires `--leg A|B`; a parser exit before dispatch is UNRUN, never a native failure. Preserve that receipt and use a new label for the corrected command.

- A retained protection receiver returns its loan only after the SAME child has physically finished its finally and Writer work. Shielding the first await alone does not establish this boundary: on caller cancellation or failure, revoke original ownership, drain the same child despite repeated cancellation, and preserve the original exception plus pending/failure debt. Join completion never grants financial success or ACK; exercise real task cancellation, cleanup and failure identities.

- Nonflat PAPER S9 recovery (2026-11-12): a retained terminal filled reservation is original exposure, not an empty-book defect. Join its exact PRIMARY cumulative fills to the complete saved native fill/position ledger and the replay-verified current protection census; require actual receiver retirement and a same-Writer pre-FULL recheck. Preserve reservation tombstones, fees, equity and day NAV. A VERIFIED checkpoint, a caller-supplied empty debt tuple or a new optional field alone never supplies a recovery grant. Pin every new predicate and census field in the original defining completion, and keep midnight UNRESTORED without the actual original midnight valuation. [partly superseded SS-20]

- Source-edit preparation (2026-11-12): anchor branch insertion to its fully qualified function and unique surrounding statement, then prove the exact inverse against the baseline AST before qualification. Preserve a misplaced preparation edit before repairing it. Explicitly annotate mutable test variables that start as an empty tuple and later carry typed rows; an absent genuine supplier remains a dependency error, never a generated fake stub.

- Lifecycle tests obey the original nonzero-yield rule even for a fixed small cancellation loop. Before the first expensive pre-gate, inspect new loop waits with its literal/async-loop guards as well as Ruff; keep cancellation counts and assertions unchanged when fixing a refused zero-delay yield. A static refusal is not an observed target-hardware starvation result.

- When paginating an existing read API, preserve its actual ordering, cursor and exhaustion semantics. Respect its documented batch cap without inventing a total-history cap or assuming contiguous IDs. Prefix checks stop/filter at the target coordinate, advance by actual returned coordinates and retain the original read budget. Preserve rejected attempts and add causal gap/cap coverage only within the changed scope.

- Keep historical obligation provenance separate from outstanding-debt admission. Re-verifying a past checkpoint or continued reducing action must reconstruct its original publication/Saved/plan/fill lineage without requiring that its obligation still be pending. New acquisition and receipt nomination separately join current durable debt. A historical VERIFIED checkpoint never substitutes for current coverage or a position-bound completion proof at a later head.

- ~~When an eager defining-module completion consumes another module's original fences, establish those fences before the back-edge import.~~ [superseded SS-21] Verify every supported first-import route in a fresh interpreter; an already-imported pytest process cannot qualify cold startup. ~~Keep function/class identities and fail-closed original checks intact.~~ [superseded SS-21]

- Write generated unified patches as explicit bytes with LF line endings and verify git apply --check against the actual target before release. Static source/style success does not qualify patch transport; preserve a rejected patch and its exact newline-only correction.

- Preserve the effective phase owner of every real exchange/PAPER write: route VenueWrites through the original execution dispatcher, retaining the same issued token/request/task/deadline and producer custody. A new service path is not a reason to widen scope grants or suppress the scope scanner. ~~When a captured dispatcher role is added, qualify replacement before consumer import as well as its genuine write path.~~ [superseded SS-22]

- ~~Hostile replacement of a heap type __new__ may alter CPython tp_new after its Python namespace is restored. Isolate that control in a bounded fresh interpreter with the unchanged genuine Core/refusal/no-write assertions; qualify a genuine parent constructor afterward.~~ [superseded SS-23] Require child exit, expected output and empty diagnostic stderr rather than accepting a marker while dropping unraisable/thread errors. ~~Never repair test contamination by weakening product allocation or factory guards.~~ [superseded SS-23]

- Revalidate a retained mutation against the current product path after integration: removing an old refusal is not the advertised fault if a later guard or unrelated lookup still fails. Preserve the actual ZERO_CREDIT classification and distinguish the mutant from the final baseline log. Repair only the concrete fault payload or its genuine control, then require the original strict call-phase kill; never relabel or waive the row.

(88) ~~A post-FULL source value is authenticated by its defining capture callback and every consumed graph/property/slot operand BEFORE a getter or dispatch, not by exact result type/publication id alone. Retain the original callback and authenticate the existing closed helper alias/census; a mutable cast/selector must not transform its return.~~ [superseded SS-06] Supplier refusal preserves original committed accounting and the exact source error; it never makes the FULL a rollback. Keep genuine donor0/refusal/restoration controls and physical retirement separate from source acceptance. [partly superseded SS-06]

(89) A truly unchanged expiry is recognized by the SAME original pure transition over the actual owned ledger and corrected time before issuing asynchronous Writer work. It returns no state, receipt, source or grant and retains every counted reservation. Keep the existing changed-transition issuance/FULL/currentness/physical-accounting guards intact; prove no native work, unchanged physical census and continued genuine owner use. A caller no-op flag or unknown outcome never replaces that calculation.

(90) A strict pre-write Root refusal for an authentic DECISION may produce only the existing typed Stale DATA through the original owned Writer with no transaction/FULL/receipt, after rechecking the same financial/head/Clock identities and original Task/horizon. [partly superseded SS-07] ~~Authenticate the actual Store return before after-return retirement/recollection; a donated Stale, callback or exception never supplies that authority.~~ [superseded SS-07] Keep strict write guards, unknown/post-FULL failures and original budgets intact, with genuine no-effect/current-recollection and donor0/restoration controls. [partly superseded SS-07]

(91) A causal control must use the exact currently owned producer of its active chain. An initial/bootstrap source may be obsolete, and a field named source can be VenueId DATA rather than a producer object. Follow the real owner/controller/hub identity and original supported callback before asserting metadata drift; never expand an unadopted product capability to satisfy the test. Preserve the first exact subject error through joined-task and fixture cleanup, retaining secondary failures separately.

2026-11-13 R6 QUERY proof boundaries: Current boot comes from the original registered records/engine and owner; a runtime kernel observation is only an additional join. Classify unavailable/horizon/not-found outcomes at their exact producer boundaries, with None distinct from an issued result. ENTERED begins inside the actual Writer body, BODY_DONE ends it, ROLLED_BACK needs a successful original rollback, COMMITTED needs original transaction-context return and RECEIPT needs actual registered receipt; later sync/source failure never fabricates rollback. Qualify T0/F0 before incremental replay; preserve budgeted full fallback and invalidation. QUERY evidence always requires its canonical Q13 origin and served/audit/replay joins, including omitted or substituted origin variants. Recheck freshness after awaited census and retain UNKNOWN reservation debt before terminal DATA. A stage terminal supplies neither completion, S9 recovery nor ACTIVE authority.

2026-11-13 inherited-method donor controls and text writers: ~~To restore an inherited instance method, preserve original own-namespace absence with a mapping patch or exact deletion; getattr returns a bound method and setattr/undo can leave an own shadow even when the original had none. Prove absence before and after, preserve the actual donor/refusal payload and keep the production shadow guard strict.~~ [superseded SS-08] For tracked text, .gitattributes requires LF in both Git and working tree: Windows Path.write_text needs explicit newline handling, or write explicit UTF8 bytes. Preserve the original raw bytes before correcting CRLF and use a fresh compare-before-write on shared HANDOFF; Git normalization alone does not fix physical pinned text or another assistant's marker checks.


- ~~Checked retained callable typing (2026-11-14): a heterogeneous original metadata table yields object, and a standalone module guard does not narrow that global inside later functions. Keep the original table expression/key and exact retained callable identity: check an unused private temporary with exact FunctionType before publishing its existing retained binding, then delete the temporary. New precompletion type guards must not consult hostile __class__; preserve existing original method bodies, tuple ABIs and callbacks. No casts/Any/suppression as a replacement for the runtime check.~~ [superseded SS-24]
- Instruction position evidence (2026-11-14): dis.Instruction.positions may be None. Narrow that field before reading lineno when selecting an original monitored instruction; keep the intended opcode/line and assertion unchanged rather than choosing another target. Recheck only the previously failed scope after a test-only correction and retain the original failure.


- Cross-venue MODEL fixtures (2026-11-14): changing a fixture segment also changes its real quantity unit and every correlated parent venue/pool/position scope. Build valid typed MODEL inputs before asserting the intended predicate, retain those assertions, and never relax product validators to repair a fixture.
- New fixture import cycles (2026-11-14): a new test module dependency must not import its own partially initialized existing fixture helper indirectly. Resolve only the new test/fixture import after module initialization, preserve the original generator and cleanup, and avoid new global pytest plugin hooks or moved old helpers. Mypy success alone does not prove runtime collection.
- ~~Venue metadata names (2026-11-14): when capturing an original defining function name, use that actual function name metadata instead of a prohibited venue package/host string in a domain module.~~ [superseded SS-25] Keep the original identifier/API and scanner unchanged; string obfuscation or scanner exemptions are not repairs.


- ~~Genuine cold-consumer setup (2026-11-14): before a donor-before-first-import check, trace test-helper imports too. Heavy app/runtime fixtures can preload the target. Keep the cold absence assertion, install the donor before one actual first consumer import and assert original aliases/donor0; restore the producer for genuine fixture construction, then retain the original guarded/restore/healthy scenario on that same module. Never delete sys.modules entries or weaken the cold assertion to simulate a cold import.~~ [superseded SS-26] MODEL fixture changes must align local/read parent scope as well as facts, and changed input branches qualify every affected parameter row even when it previously passed.


- ~~Weak DATA witness custody (2026-11-14): a frozen issued holder can still be mutated with object.__setattr__. Authenticate an independently retained original readonly payload carrier before reading suppliers; an ordinary frozen holder only moves the same gap.~~ [superseded SS-27] Weak witness values may avoid owner cycles for DATA; never apply that pattern to physical financial debt retirement. [partly superseded SS-27]
- ~~Consumed callback completeness (2026-11-14): new callers authenticate every actually consumed nested callback by Code/globals/closure/cell contents/defaults/kwdefaults BEFORE invocation, including after awaits. Seal expected metadata after legitimate defining completion, hold its original immutable values across suspension, and never compare a mutable cell with itself as expected. Typed narrowing must not silently skip a callable kind. Preserve slots/property Clock DI and one getter lookup; a native MethodType may wrap a callable object whose original class/lookup/__call__ must also be witnessed.~~ [superseded SS-28]
- ~~Selected Hub supplier identity (2026-11-14): a same-Hub measured DATA result cannot authenticate a temporarily substituted tracker/record callback by later restoration. Check actual constructor-owned collaborator identity and defining callback metadata before lookup/admission, then call the retained original.~~ [superseded SS-29] Unsupported symbols/segments remain refusal with zero request; this grants no financial authority.

2026-11-17 Core fixture and retained-absence lessons: An async fixture opens and closes a real synchronous Core/Store context through retained off-loop work. Observer cancellation must drain the same worker and close the same manager once before propagation; keep the original Store off-loop guard, assertions, DATA and functional budgets. This fixture lesson follows the already-recorded fix75c8f6b4b6; it is not retroactive same-fix-commit credit. ~~A binding census and its validation use the SAME missing-value sentinel: absence is distinct from an explicit None or donated global. Fix a mismatched default, never remove the protected name, learn a new expected value or treat absence as permission.~~ [superseded SS-10] When many cases fail at one shared startup boundary, run one existing healthy control after the concrete repair before dispatching the other failed cases; preserve every earlier failure and passing receipt.

## 5. Before you stop (or when a usage limit is near)

Commit what is finished, update the board and the "Now" section of `docs/HANDOFF.md`, and run
`sync`. Uncommitted work is still saved as a `sync-wip` snapshot, but a commit is clearer.

## Mandatory external-component phase-exit checklist (user 2026-11-08)

COMPONENT-PHASE-EXIT-20261108: before claiming a phase complete or merging/releasing its whole-phase acceptance, close every (phase,project,scope) obligation from the existing17-project allocation. Require owner/task, pinned upstream/license, measured gap/baseline, concrete useful adopted/reference deliverable and consumed path/control, exact source identity, appropriate acceptance/review/merge/release evidence and disposition in existing phase evidence/HANDOFF. Reading/downloading/planning is not completed benefit. Future-phase scope does not block earlier phases; reuse valid evidence without replay. Unmeasured, license-pending or unfinished obligations stay OPEN/BLOCKING; no silent omission or claim of integration for rejected items. See the binding readme-answers decision for reviewed NOT_SELECTED and scope-amendment rules. No new full frameworks, risk/tool privileges, phase1-4 reopening or gate waiver is implied.

~~Recheck the retained source and its defining operations at each actual fact consumption: a constructor-only fence does not protect a later dynamic callback lookup.~~ [superseded SS-11] A refusal-only read guard carries no health, approval or new authority.

When reusing a checked command packet, locate its literal -- argument separator; never infer selector positions from a fixed argv offset. Validate the resulting selectors before any mutation or run.

Validate all required shared-document edit anchors before the first write; an older task branch can contain a rule absent from canonical main. Append only the missing rule while preserving current shared edits.

~~When a hostile test replaces an inherited method on a real instance, patch its raw namespace and restore its exact prior keys/value identities. pytest setattr can restore an inherited bound method as a new instance shadow; a correct lifetime guard must still reject that shadow. Preserve the refused callback and healthy-restoration oracles.~~ [superseded SS-12]

For a shared-document table edit, anchor inside the named section first. A repeated Markdown column delimiter is not a unique work-board anchor; verify the final row is in that section before commit.

- Before a native dispatch, validate both literal selectors and every CLI option against the frozen runner allowlist. router-pytest accepts -k/-m/-x/-q/-v, not -s; use a test-local capture fixture for bounded nonsecret diagnostic output when needed. A clean source receipt with exit2/no strict report is a pre-run rejection, never a passing test. Read the actual producer receipt schema before validation (for example returncode versus exit); validate its source identities and log/tool hashes explicitly rather than assuming another wrapper format. Preserve it and retry only the unrun subject with supported arguments.

Defining-origin metadata placement: check the actual architecture forbidden and indirect-import contracts before proposing a lower producer. [partly superseded SS-13] A local EOF import or dynamic lookup is still a dependency. Two fixed own-package metadata completions may use the existing package owner; never import a forbidden higher Core package, hide that edge in sys.modules, or relax the architecture rule. [partly superseded SS-13] A preflight refusal before source edits stays recorded and the invalid proposal is explicitly superseded.


1. Sync: `python -I scripts/sync_state.py sync` (on the laptop `C:/Python314/python.exe -I ...`).
   On the laptop the background task `CRYPTO sync` also runs it every two minutes, whichever AI
   is working; run it yourself anyway at the start and the end of your session.
2. Read `docs/HANDOFF.md` (where the work stands, who is doing what, what is next), then
   `docs/spec/RULES-PRECEDENCE.md`: `docs/spec/master-prompt.md` is the sole product
   specification, the user's later answers in `docs/spec/readme-answers.md` amend it, and the
   amendments listed in RULES-PRECEDENCE win over the quoted master-prompt text.
   For a short Arabic checklist on avoiding coding errors (scope, gates, merge discipline),
   also read `docs/spec/dev-error-protection.md`. It does not replace this file or M§84/M§85.
3. Run `gh pr list --repo prositesa/crypto --state open` (gh is `C:\Program Files\GitHub CLI\gh.exe`
   on the laptop, signed in as prositesa). If a PR is open for your task, fetch its branch,
   continue ON it and push to it.
4. Claim your task on the work board in `docs/HANDOFF.md` (assistant + session + machine name from
   `sync_state.py status`), commit, and sync, BEFORE you start. Never work on a task another
   assistant or machine has claimed; ask the user instead.

- Current ownership (user 2026-10-31 to 2026-11-07; readme-answers "Claude and Codex take turns
  until phases 5 and 6 are fully closed" and "Claude and Codex close phases 5 and 6 together, in
  parallel, handing work to each other"): Claude 85437152 and Codex 01a187fc share the rest of
  Phases 5 and 6, working at the same time with disjoint file leases. Each item has one owner, kept
  in the HANDOFF Now entry addressed to Codex and on the work board; only editing that entry and row
  changes it. Each tells the other in HANDOFF what he is doing, what he hands over and what he
  needs; the receiver takes a handed-over piece without asking the user again, and neither redoes
  the other's claimed work or recorded checks. Dependencies and all phase acceptance gates remain;
  complete 5 and 6 fully before continuing Codex's saved 7, then 8 work (Kimi Code's claimed
  parallel task below excepted).
- Phase 5 split (the HANDOFF entry and board win when they change it): Codex 01a187fc owns E17
  (reads and service composition), then SI9 under the existing E17-before-SI9 decision, MV22 (after
  SI9) and the native order machine. Claude 85437152 owns the integration trains of Codex's stuck
  PRs (each PR merges only with Codex's ACK in HANDOFF; Claude never pushes to Codex's branches),
  the DB_WRITE_FAILED class, the H1-H5 hardening and every product defect it finds, SI8, E18 and
  E19 (after E17's composition is on main), MV21, MV23 and MV24, and V last (readme-answers
  2026-11-04 to 2026-11-06 and the HANDOFF split of 2026-11-05). No completed checks are replayed
  without a changed input, failure or concrete unresolved concern.
- Phase 6, then 7, then 8: Codex 01a187fc; Claude takes the Phase 6 pieces Codex hands over in
  HANDOFF. Phase 6 runs alongside 5 now; temporary task worktrees retain the canonical CRYPTO
  coordination/cache/memory owner. Each source file has one current lease; integrate, gate, review,
  merge, release and deploy with exact source identity.
- Kimi Code helps with bounded slices under these owners; since 2026-11-06 (readme-answers "Kimi
  takes independent work from phases 7–9") it may take a claimed independent task from phases 7-9
  in parallel with 5 and 6 (Codex assigns the preserved Phase 8 Gemini continuation and PR53
  first), without waiving dependencies, phase order or gates. Its open PRs and follow-up rows are
  on the HANDOFF board.
- Phases 9-20: Codex 01a187fc continues them after 5-8, in their dependency order (user 2026-11-04,
  readme-answers "Continue every remaining phase through full closure without routine questions"),
  taking over the stopped assistants' saved work in place; Kimi Code's claimed 7-9 task above is the
  exception. Their work starts when their turn comes.
- Nobody pushes to another owner's branches or edits its files at the same time. A dependency on
  another owner's work is asked for in HANDOFF.
- A phase is complete only when its full required scope, authoritative acceptance gates (x86 and on
  the router), mutations, independent integrated review, verified merges, required release/deployment
  and current HANDOFF/shared memory are complete (user 2026-10-25). A bounded component pass or a
  merged PR is not phase acceptance. Record any unmet dependency explicitly; never distinguish CLOSED
  from complete to hide unfinished work. Continuation never waives a phase gate or authorizes LIVE,
  paid requests or a user-only act.

- The router is the server: container `trader-vps` on the user's MikroTik CCR2116,
  `trader@172.31.0.2`, reachable only from the laptop (his home network), never from the cloud.
  Router files change ONLY through `python -I scripts/sync_state.py deploy`: it runs each file's
  tests first, copies, runs the file's self-check on the router, and rolls back if that fails.
  A new router file gets an entry in `.cache/sync-router/manifest.json`. RouterOS changes
  (containers, network, start/stop) are always the user's act.
- Router SSH from the laptop (every assistant, 2026-10-23): the key `~/.ssh/trader_vps_ed25519` is
  passphrase-protected and is held by the Windows `ssh-agent` service (startup Automatic), so any
  assistant running as this Windows user can use it with NO passphrase and NO key file copy. Use
  the Windows build `C:\Windows\System32\OpenSSH\ssh.exe` (and `scp.exe`); Git Bash's own `ssh`
  cannot reach that agent and answers "Permission denied (publickey)". `sync_state.py` picks the
  Windows build itself. Never remove the passphrase, copy, print or move the private key.
- Testing on the router (every assistant; user 2026-10-29/30, readme-answers "Tests on the router itself,
  never emulated"): NEVER run emulated arm64 tests on the laptop. Target-hardware tests of every phase
  run natively in the throwaway test container `trader-test` (172.31.0.3) on the router, only through
  `scripts/linux_gate.py router-pytest --leg A|B -- <paths>` and `router-gate` (on main since PR #50):
  the runner copies a snapshot of tracked files, uses a cached venv under `/data/test-venv`, holds one
  lock (one run at a time), judges strictly and always removes its run directory. Since 2026-10-31 (user:
  «علم كل الابجورات عن هالكانتين لو احتاجوها») trader-test runs the TEST-ONLY image 0.1.3 and accepts
  `root@172.31.0.3` by the same agent key (root login is allowed ONLY in this test container; trader-vps
  still refuses root), so the runner starts the UID peer broker as root and runs every test as uid 1000
  exactly like the Docker legs (SO_PEERCRED/peer-matrix/admission tests included); that runner is on
  PR #69, merged 2026-10-31 as 7e3a8ca7a. Never run anything by hand as root there. NEVER run
  tests in the product container `trader-vps` (172.31.0.2: market recordings and archive live there);
  the runner refuses it. If `trader-test` is stopped (after a router reboot), ask the user to run
  `/container/start [find where name=trader-test]`. The laptop's native x86_64 Docker legs stay as the
  fast development check.
- What is on the router (read 2026-10-30, trader-test updated 2026-10-31; keep this list current when
  it changes):
  - Hardware: MikroTik CCR2116 (arm64, 16 cores, 16 GiB), RouterOS 7.25, NVMe `nvme1` (1 TB ext4, label trader).
    Containers are started by the RouterOS script+scheduler `start-trader-vps` (waits for nvme1 after a power cut).
  - Network: bridge `br-vps` 172.31.0.1/24; forward filter accepts the laptop to 172.31.0.2-172.31.0.3 tcp/22 and drops
    container-to-LAN and other new traffic into 172.31.0.0/24. Containers reach the internet (exchanges, PyPI).
  - `trader-vps` (172.31.0.2, the product container; image 0.1.2, Debian 13, Python 3.14.8; root nvme1/vps/root, mounts
    nvme1/vps/{home,data,sshkeys} -> /home/trader, /data, /etc/ssh/keys; layers nvme1/containers; memory-max 14 GiB):
    `/data/archive` (~169 GB exchange history mirror: mirror.py, venues.py and its start/restart scripts, bybit/kraken
    data), `/data/tape` (~8 GB market recordings), `/data/recorder` (tape_recorder.py, xv_* tools, start/restart
    scripts), `/data/ollama` (~2 GB local model), `/data/selftest`; in /home/trader the venue key-check scripts
    (binance/okx/kraken) and `ai-setup`/`ai-probe`; AI CLIs installed in /usr/local/bin: agy, claude, codex, copilot,
    grok, kimi (the six subscription sign-ins were confirmed there on 2026-10-25). The files deployed by
    `sync_state.py deploy` are listed in `.cache/sync-router/manifest.json` (12 entries; auto_deploy false).
    Treat everything in trader-vps as the user's production data: no tests, no manual edits.
  - `trader-test` (172.31.0.3, throwaway test container, created by the user 2026-10-30, replaced 2026-10-31):
    TEST-ONLY image 0.1.3 (`nvme1/trader-test-0.1.3-arm64.tar`, built by `scripts/router_test_image.py` from 0.1.2
    with no arm64 code run), root-dir `nvme1/test/root2`, layers `nvme1/test/layers2`, mounts
    nvme1/test/{home,data,sshkeys}, memory-max 6 GiB, start-on-boot=no; holds only `/data/test-runs` and
    `/data/test-venv`. Use it as the bullet "Testing on the router" above says.

- Test authoring, three mistakes not to repeat (user 2026-11-06, «علمه ماعاد يعيد نفس الخطا»): (1) a functional test that commits
  through the Core writer imports `FUNCTIONAL_JOURNAL_WAIT_MS` from `tests/support/journal_wait.py`; the product's 500 ms wait stays
  only where the timeout itself is the subject, with a deterministic block (a 500 ms wait on a FULL-sync COMMIT turns gates RED under
  load: the DB_WRITE_FAILED class); (2) before moving, renaming or splitting product code, run `tests/hardening` (h1-h5 pin exact
  source text) and fix or report what breaks in the same PR; (3) test a read path with a real clock at production-sized data, not
  only ManualClock and a few hundred rows, so it stays within its product budget.
- Lessons of 2026-11-07, and the rule that keeps this list growing (user «هاذي المشاكل والأخطاء اللي تكتشفونها
  تعلموها عشان ماتعيدونها»): every defect class an assistant finds gets one short rule here, in the same commit as its
  fix, and every assistant reads this list at session start. (4) Any real-clock caller deadline in a functional test
  that is not the test's subject (a fill or settlement deadline, not only the journal wait) uses
  `FUNCTIONAL_JOURNAL_WAIT_MS`; a 1 s fill deadline turned TRAIN5R RED under load. (5) A test that waits for another
  thread never spins `await asyncio.sleep(0)` or a bare loop: on the router's arm64 the spin keeps the GIL and starves
  the thread it waits for (train6c-arm RED; rs-gil-arm proof); wait with a real tick (`asyncio.sleep(0.001)`) or an
  Event. (6) A test that runs a nested process with a time bound starts it in its own session and kills the whole
  session at the bound (`run_bounded`, tests/unit/scaffold/test_hypothesis.py): `subprocess.run(timeout=...)` waits
  forever when a grandchild holds its pipes (TRAIN5R2 sat 3 h). (7) A `pytest.raises(match=...)` or `re` pattern with
  regex metacharacters is a raw string (ruff RUF043 turned a whole gate RED). (8) Diagnose before fixing: a failure
  seen only on one platform or only under load gets stack dumps (`faulthandler.dump_traceback(all_threads=True)`) or
  timings on that platform first; never stack guesses (a bigger budget and a warm-up read both failed before the GIL
  cause was measured), and revert the guesses once the cause is known. (9) A leg killed at its time limit with no
  faulthandler dump at the kill was slow, not hung: report it INFRA, and start a full gate only on a quiet laptop (at
  most 2 slots busy) without adding your own Docker work while it runs. (10) A branch written before another PR
  registered the same settings reads them from Settings, or pins its copies to the registered defaults with an
  equality test; it never keeps its own defaults or a narrower domain than the config accepts (train-6c review:
  MV21/MV23 copies vs PR95's keys). (11) Before removing a HANDOFF or memory entry because another entry keeps its
  fact, check that the other entry survives the same cleanup (two paired deletions nearly lost PR106's FIRST36 result).
  (12) Every gate or router run whose result may support a merge records its source identity before and after
  (HEAD, tree, git status with untracked files, tracked count and index digest), e.g. through
  `_wf/claude-85437152/run_with_receipt.py`; a summary that says `head: unknown` cannot carry an exact-head ACK, and a
  receipt is never written after the fact.
  (13) Known repeated fault metadata (Root, 2026-11-07, from the Guard 6f43 remedy 32) keeps the exact physical
  owner, task and job of each occurrence, and deduplicates only an exactly repeated debt: distinct tasks or jobs,
  cancellation uncertainty and the original effect, retry and incident history are never merged away.
  (14) Final in-memory boundary (Root, 2026-11-07): publishing a permission is serialized with the immediate in-memory
  reduction it allows; a history read or one sink's prefix lock does not fence another sink. The short in-memory lock
  never waits on the database or other I/O, and a test proves STOP at the final publication boundary with the actual
  owners, not stand-ins.
  (15) A file an agent writes for another assistant (a design, signatures, a delta) is checked at its canonical path
  the moment the agent ends: an agent in an isolated worktree cannot write the canonical `.cache`, so the coordinator
  copies the file there and announces path and sha256 in HANDOFF at once (the E17 SIGNATURES.md sat two hours in a
  session worktree while Codex waited for it).
  (16) Fixture API evolution (Root, 2026-11-07, first written inside PR48 and moved here so every assistant sees it
  now): when a retained functional or unit rig wraps a changed production callback, preserve its exact keyword-only
  parameters and original forwarding. Qualify positive table/render controls against the current closed
  account/context grammar and keep separate unbound refusals; decoded DATA never proves native HOME custody or helper
  authority. Source-pin tests follow the exact reviewed dependency bytes, and their native self-test acceptance is
  requalified separately. Preparation uses exact source literals and existing project tools before dispatch. New
  rules go here as numbered lessons in an ordinary docs commit on main, never only inside a feature PR.
  (17) A focused pre-check of a train or a PR covers every test package that imports a changed module, chosen by the
  import graph, not a hand-picked list (PR141 changed the Store audit path and only tests/unit/paper caught the extra
  audit read; no focused leg ran it, so it surfaced first in the full gate).
  (17) Refusal controls start with the complete currently valid request, including mandatory budgets and account/context selectors, then change only the field being refused. Keep the valid control reaching the intended boundary; an earlier missing-field or unbound-owner refusal must not make it pass.
  (18) AuditLog.rows_with_prefix accepts only the actual dotted namespace grammar. Read its validator before writing a lookup fixture; fixed action lookup uses the original exact-row query/payload APIs. Never weaken the product grammar to pass a fixture (E11 9deb and P6 report metadata repeated this class).
  (19) Generated caller source keeps replacement strings literal: use a replacement callback with re.sub when values can contain Windows backslashes, or replace a uniquely matched whole line. Parse the generated source before freeze or native dispatch and preserve preparation refusals.
  (20) A proof belongs to its exact fully-qualified class/function and source. Similar constructor patterns are not the same component: NativeLocalStateSource constructor checks do not qualify NativeOrderRecords. Read the actual consumer before claiming a delivered fix; compare lock and callback context as well as names.
  (21) A source port of a shared catalogue preserves every untouched TARGET row. Compare predecessor and candidate rows and all anchors before native dispatch; never overwrite other owners' rows with an older whole catalogue or label the resulting failures inherited before checking the predecessor.
  (22) A DATA fixture moved to another book or venue regenerates EVERY bound identifier through the original codecs and validates the complete original constructor before native dispatch; replacing scope alone leaves client IDs/lineage foreign. Preserve the refused fixture and rerun only unexecuted cases (Guard-group PAPER fixture, 2026-11-07).
  (23) Source-proof preparation reads the actual typed catalogue/constructor first: only RUN/EQUIVALENT rows carry mutation anchors, and module origins can be project tests as well as src. Validate the complete proposed edit and every affected source before writing. Put multi-line generated proof code in a parsed file rather than a shell-escaped inline command. Preserve preparation refusals; no native dispatch or readiness follows a failed proof. Preflight the existing constructor complexity budget before adding guards: keep NEW optional-input validation in a small dedicated helper rather than adding a new lint waiver. In controls, narrow a protocol-typed collaborator to its actual concrete type before inspecting concrete private fields; never suppress the type failure. Never autofix RUF100 under a restricted --select that excludes existing suppressed codes: it can delete valid original noqa clauses. Use the full configured rules and preserve the original comments and suppressions with an exact recovery proof before freezing source.
  (24) Validated DATA may be reconstructed by the original API: assert its full canonical content/equality at that boundary, while checking actual owner/Task/receipt identity separately. Read the consumed constructor before asserting packet object identity; a DATA clone is never a replacement owner or a reason to weaken custody guards (dispatch TX2 and captured ReadSet fixtures).
  (25) Deliver each actual completed occurrence to its already-waiting observers before the next await; a later handler cancellation must not erase earlier completed results. Retain results only for live calls, never replay effects or keep an unbounded completion cache.
  (26) A finite batch revalidates its captured original owner references before every next handler after an await. Ownership refusal is outside the per-job retry catcher: retain all unfinished original work and never retry a borrowed replacement.
  (27) A newly introduced await invalidates prior observations of current guards. Recheck the original clock/config/owner predicates at the actual continuation and before handoff, without renewing the original horizon; a completed SENT claim remains SENT and is never settled with CREATED-only O2.
  (28) Before pruning a source directory, compare the actual tracked inventory and each consumed fixture. Keep tracked app/project files; exclude only the identified local metadata and generated worktrees. A directory name alone does not establish that all its contents are disposable or non-source.
  (29) Native financial metadata reads never wait on a lock spanning FULL Store I/O. Publish one coherent immutable finalized root/digest under a short no-I/O lock, including clock/market root assignments. A prior finalized view is detached DATA, never permission to bypass the original final CAS, actual Store head, native custody or current-admission checks. Controller write publication and post-COMMIT physical finalization remain separate obligations.
  A committed READ's financial read set and its optional current configuration observation are distinct.
  Keep original publication/economic-cut/return custody and every owner/Task/config/deadline fence.
  A volatile clock/market successor with identical financial predecessor may preserve committed DATA,
  but leaves the current configuration observation absent; never rebase it to the later Root.
  Executable and every non-READ full-Root guard remain strict.
  (30) Inbox acknowledgement consumes ONLY the immutable full snapshot actually read and answered; never refetch at ACK or let another poll overwrite that pending set. Serialize short state updates, preserve later arrivals as unread, and treat Git fetch/show failure as an error, never an empty inbox. Read full addressed lines, not truncated previews.
  (31) Equal derived state or verdicts do not authenticate the full original observation. Bind complete originally selected evidence (prices, classification and read metadata included), reusing the original selector rather than copying its priority. A field omitted from a reduced state can still affect durable rows. Fixtures consume the actual original selected evidence, not a separately reconstructed equivalent outcome.
  (32) Equal position business fields do not erase provenance. A genuine reported flat position must supersede a derived POSITION_ABSENT row with an ordinary audited successor, even when values match. Decide from the verified original row/audit linkage, never a caller flag; ordinary identical reported rows stay no-op, missing reports never imply zero or deletion.
  (33) A file listed in a hash manifest (src/trader_safebox/data/MANIFEST.toml for every safe-box file, the
  hardening source anchors) changes together with its manifest row in the same commit, and the manifest's own test
  (tests/safebox/frozen for MANIFEST) is part of the focused pre-check (TRAIN6E RED on test_web_pins_leaf.py's row).
  (34) Updating current HANDOFF status asserts exactly one match for every affected Now, board, summary and priority-queue entry, then checks that no superseded current claim survives. A missed prefix or silent zero-match replacement is a failed update, not a published result; preserve the latest shared bytes before fixing it.
  (35) A native corrected UTC cut is not comparable with a raw host UTC reading as an authority check. Preserve the exact captured cut and its strict storage bounds in row primitives; the actual Source authenticates its original Clock/controller/epoch and deadline. Never reject a valid positive exchange offset or replace source proof with a raw-host future-time fence.
  Keep a sealed funding cut on its original time axis: validate NOW independently, never pair a later mark/root with old cut UTC/MONO. Preserve exact issued history/observation and immutable full body/chronology even when new REST values match; only unchanged STREAM funding material on the same native lineage may advance reception. Original cut age and ClockSnapshot equality never renew.
  (36) A shared development venv can still import the canonical checkout when a tool runs in a task worktree. Qualify the actual module/source origin and set the tool process task source explicitly for import-graph checks; the working directory alone proves nothing. Preserve the failed/foreign-source result and never call it a product pass or replay native work to diagnose it.
- PRE-GATE, MANDATORY UNTIL PHASE 20 ENDS (user 2026-11-07, «حطو قاعده او سوو شي لها عشان ماتتكرر من الآن إلى
  نهايه المراحل كامله إلى ٢٠»): no full gate, and no gate whose result may support a merge, starts until
  `C:/Python314/python.exe -I _wf/claude-85437152/pregate.py <worktree>` is GREEN on that exact clean tree AND the
  focused leg it prints (every affected test by the import graph, the safe-box MANIFEST test, tests/architecture,
  tests/hardening when named) is GREEN with a source receipt. The tool checks in seconds what cost 3 h gates on
  2026-11-07: ruff/format/mypy on changed files, the safe-box MANIFEST against the committed bytes, every literal
  sha256 pin of a changed file, the affected-test list, and (lesson 41) no async scope in any test file reaching asyncio.run/run_until_complete through its helpers. A full gate started without both is a process
  violation and its RED is the starter's error. Every new defect class the tool could have caught is added to it
  in the same commit as the fix (Codex may use it as is or keep an equivalent copy under his own _wf).
  Clarification (Claude, 2026-11-07, for cost only, never to skip a check): when the printed affected set is the whole
  suite or nearly so (a train touching most packages), the focused leg would be a second full leg; the exclusive full
  gate then serves as that leg (same tests, both legs, receipt), and the pre-gate static part stays mandatory.
- NO GUESSING, for every assistant and helper (user 2026-11-07, «ممنوع التخمين سواء لك او لكوديكس»): a change
  that claims to fix a failure states its MEASURED cause in the commit message and HANDOFF: a stack dump, a timing
  or counter measurement, an exact log line, or a causal test that fails before the change and passes after it.
  When the cause is not measured yet, the next step is the measurement, never a change. 'Try a bigger budget /
  a warm-up / a retry / another order and see' is forbidden; a reviewer rejects any fix without causal evidence,
  and a guessed change already pushed is reverted when the real cause is found.
- PARALLEL WORK LAW (user 2026-11-07, «حطو قانون منظم للتوازي بالعمل»); it binds Claude, Codex and every helper
  (UID, P6, E11, agents), who count as their owner:
  1. One writer per file. Before editing a file, check every open branch's diff against main for it (the open PR
     file lists; `git diff --name-only origin/main...<head>`). If another owner's open branch changes it, ask in
     HANDOFF (TO <owner>) and edit only after RELEASED, or on a later branch merged after theirs.
  2. Cross-impact is the changer's duty. Before pushing a change to a PR, run the affected tests of EVERY owner
     (pre-gate import graph), not only your own. If your change breaks another owner's test anyway, its repair is
     your first priority, agreed with the file's owner in HANDOFF.
  3. Integration only through trains: a PR merges only from a train carrier built from exact heads on current
     main, pre-gated, full-gated and router-checked with receipts; one train holds the full gate at a time.
  4. Shared infrastructure (scripts/linux_gate.py and its fixtures, tests/conftest.py and tests/support, the
     safe-box MANIFEST, source-pin tables, AGENTS.md, the HANDOFF format) changes only after a HANDOFF notice with
     the reason, and rules land on main as numbered lessons, never only inside a feature PR.
  5. Laptop Docker: a full gate runs alone (every other owner at 0 slots until its owner releases the turn in
     HANDOFF); focused legs use at most 2 slots per owner; announce a full gate before starting it.
  6. Messages follow the live-coordination rule below; a helper's output for another owner is published at its
     canonical path and announced at once (lesson 15).
  (37) A separately retained asyncio Task transports SystemExit/KeyboardInterrupt as an explicit error outcome after its original finally; its observer rethrows the SAME error after truthful owned cleanup. Task.exception() alone cannot prevent process interrupts escaping the event loop. Isolate actual interrupt controls in bounded process sessions and preserve unconfirmed resource debt. Retain the actual first process interrupt before an original finally can replace it, and retain distinct secondary close failures without reporting a failed close as retirement.
  (38) ~~Original-method checks compare against function references captured at trusted module initialization, never fresh mutable class attributes that can compare a replacement to itself. Require actual owner binding; class-level replacement controls accompany the original instance replacement controls.~~ [superseded SS-02]
  (39) A fixture helper that creates directories without exist_ok is not idempotent. Construct shared Settings once for multiple real runtimes, preserving the original assertions and runtime/Store identities; never hide FileExistsError with a broader fixture cleanup.
  (40) ~~Inventory every actually consumed method in an original-function fence, including synchronous invalidation. Capturing a subset does not protect a dynamic call omitted from that subset; qualify the exposed path with real owner class-replacement refusal and unchanged original positive behavior.~~ [superseded SS-03]
  (41) Before calling a fixture from an async test/helper, trace its real helper calls for asyncio.run. Create such a fixture synchronously before entering the running loop and pass its actual objects into the coroutine; never nest asyncio.run, replace the real owner with a mock, or count a setup error as a product failure. Run the cheap async-fixture AST check against the actual task source before native execution.
  Apply the same preflight to original synchronous Store.startup_call and Writer setup: an async context-manager fixture still executes on the caller loop. Keep their preparation and retirement in the synchronous pytest driver, pass the SAME genuine owners/Clock into the coroutine and preserve subject/oracle AST. A source-preflight refusal is not a measured native failure.
  (42) A Runtime property may construct a fresh repository facade on each access. Read its getter before
  asserting identity: compare Engine/System ports to the original retained native composition's instance,
  and compare distinct legitimate facades by their actual Writer/Clock metadata. A setup identity failure
  is not a product failure; matching facade metadata does not replace native origin or custody proof.
  (43) Before deriving a new fixture record identity from a real record, inspect the original bound-identity
  validators. Never retain another record's opaque venue or child ID. Keep the declared query's ID and
  exchange timestamp coherent with the original record before execution; a fixture mismatch is not a product failure.
  (44) Shell fixture slices end at a unique complete top-level command boundary, not the first repeated
  substring inside a new branch or heredoc. Preserve the original full guard and validate syntax separately
  before interpreting its refusal exit code; changing a prefix selector never changes product or refusal oracles.
  Qualify EVERY extracted fragment, including payload delimiters: an earlier sibling heredoc can match the
  same first line while silently expanding unrelated shell body in a transport fixture.
  (45) Compare stable native state separately from per-read observation metadata. If the original census
  re-samples its monotonic/UTC observation fields, normalize only those two incidental fields in comparison
  copies, retain the actual observations, and keep every audit/root/generation/owner and execution row strict.
  Prove the original equality cause and changed-row refusal; a host value probe never counts as native runtime acceptance.
  (46) A new guard that overlaps an existing mutant's guard can make that mutant equivalent: the check still passes
  because the other guard refuses. Before a guard merges, run every mutation on the same refusal path; when one
  stops biting, measure each single mutant and the combined one with a probe, then mutate the whole refusal with
  the same check and assertion. Never delete or weaken the mutant. Build backslash escapes in probe strings
  with chr(92) or write the file with an editor tool: a shell heredoc can strip one escape level.
  (47) A test isolating a downstream policy supplies newly mandatory upstream metadata explicitly and
  proves the intended subject is reached. Synthetic role/account fixture input stays DATA, with its own
  retirement assertion; it never relaxes product guards or counts as native role, permission or process proof.
  When a composite DATA fixture changes book or scope, rebuild its paired scoped facts through the
  original closed validators too. A new LIVE label on synthetic facts never promotes them to native evidence.
  When changing one side of a market fixture, validate the paired book spread too. A downstream fee/fill test must reach that original operation through a valid uncrossed book; preserve the invalid historical payload and every money/duplicate oracle rather than weakening the original book validator.
  (48) When generated IMAGE inputs change, update the exact source, COPY and report provenance censuses
  together. Keep generated artifacts bound to their original source producer, preserve legacy field order,
  and test missing or substituted new leaves; never solve drift with a broad COPY allowlist or omitted hashes.
  Qualify dependent literal counts, exact COPY lists and current documentation claims in the same change;
  retain closed path/mode assertions and historical evidence instead of dropping the stale assertions.
  (49) Bound large DATA setup batches independently from the behavior under test. If an original
  checked Writer call times out before the subject, preserve that setup failure and retain every record,
  original producer and per-call budget when batching setup; never report a setup timeout as the intended
  product cause or weaken the subject watchdog, physical-state assertions or cleanup.
  (51) A static scanner of hosts, names or identifiers ends every match at a token boundary. A prefix
  match ("turn.completed" read as host "turn.com") is a scanner defect: narrow the pattern to the sibling
  scanner's boundary and replay old versus new over the whole scope, showing only the false matches drop and
  every real one stays. Never add the false name to an allow-list.
  (52) A derived artifact built on a pinned base (trader-test 0.1.3 on trader-vps 0.1.2) compares against a
  frozen, sha256-pinned copy of that base's input, never against a source path that later work keeps changing.
  (53) A test that pins a whole table imports it in any form, including `from package import module`; the
  affected-test graph (pregate) resolves every import form, so a changed table file always selects its pins.
  (54) A 64-hex literal beside a path is not always that file's sha256 (exec_static pins an AST digest). Judge a
  pin as stale only when its merge-base form equalled the file's merge-base sha256; leave other digests to their
  own test. Keep a positive control: a real whole-file pin must still go RED after the file changes.
  (55) A PR body or HANDOFF line copies the gate's verdict word and every count from its receipt: RED with
  "N passed, M failed" and the failed ids, never the pass count alone. Re-read the receipt before writing.
  (50) Track secret-free IMAGE defaults as explicit example/template source, not under the private
  runtime-config basename. Keep the installed runtime path and bytes unchanged when fixing snapshot
  omission; preserve original secret filters and historical source-report schemas instead of allowlisting.
  (56) Native SYSTEM recovery journal operations use the existing retained worker and original registered
  actor, scope and journal. ~~Freeze original bound primitive functions at genuine binding and revalidate
  their custody before use.~~ [superseded SS-01] A missing/None observation, timeout or cancellation never proves physical
  never-sent completion: retain the actual operation and unobserved outcome until real callback retirement.
  (57) When replay joins two durable facts to one physical FULL, compare their exact authenticated
  subsequent marker sequences. Equal pass hashes and financial roots can recur across distinct
  transactions; they never prove one interval. Keep an actual same-FULL positive beside the separate-FULL
  causal refusal, with every original audit, owner and outbox check unchanged.
  (58) Optional enrichment cannot revoke independently authenticated primary DATA. Native operation
  variants must join the actual issued work, backend and physical owner before effects; a guard on a sibling
  variant is not coverage. Keep actual no-effect and healthy-owner controls, with functional database waits
  explicit; separate production-default deadline failures from those functional results.
  Test Settings and the actual native Core audit/value/version must represent the SAME explicit rows.
  Serialize the SAME typed fixture DATA with its original canonical codec before strict roundtrip validation; generic JSON spelling must not change or bypass original decimal/value semantics.
  A financial MODEL Root with nonempty H1 reservations must retain the matching original committed decision receipts/context and original lifecycle transition. Transplanting a reserved/dispatched ledger into an unrelated Root is invalid setup, not downstream math evidence; reuse the original decision producer and preserve the strict financial encoder.
  Inspect the exact native declaration before reading object storage: frozen slotted dataclasses
  have no instance dict. ~~Authenticate their original member descriptors before binding; never
  invoke a donated property to discover the expected owner or repair a fixture with a fake dict.~~ [superseded SS-31]
  Preserve an original unknown/absent branch before optional Clock or metadata lookups. A missing
  or closed owner must not call an enrichment getter just to return the same unknown result.
  When a durable codec promises exact validated native representation, preserve Decimal sign/digits/exponent for values AND origins before generic canonical formatting; equal numeric values do not satisfy an exact-representation comparator. Keep the original comparator and roundtrip oracles.
  Extend an existing verified replay prefix after its own confirmed FULL append only with the SAME captured trust object, Writer, original fingerprint and unchanged external data_version. Lost/replaced trust or external commits require the original full replay; always retain new-row audit/outbox/configuration/completeness verification.
  A SQLite Connection context manager commits or rolls back but does not close the connection. Test-owned raw adversarial connections require explicit finally/closing retirement and an immediate real-close witness, so a later test cannot inherit their ResourceWarning.
  Before serializing a new producer return value, check its exact native type against the original codec's accepted domain. A frozen dataclass is not a BaseModel or Mapping. If no original codec exists, retain and validate the original typed DATA with its original copier; do not invent asdict/generic JSON conversion or repair defaults.
  New optional native state must traverse the original explicit capture and restore nodes as well as its Domain record. Prove that propagation in both directions and preserve absent-field legacy wire bytes; adding a dataclass/model field alone does not update a hand-written codec.
  Original codecs may deliberately install a freshly decoded immutable value. Authenticate the actual owner/actor/saved lineage separately from complete original canonical value bytes anchored directly to the current physical-history saved record; do not require decoded DATA to be the serialized record's same object. Capture the actual installed saved/state references under their original locks and recheck both references and content before physical effects; test healthy roundtrip plus changed content/object refusal.
  ~~An original repository constructor may clone validated policy DATA. Bind that constructor-created reference to the SAME authenticated repository/Source at its actual preparation boundary and retain exact canonical bytes; an arbitrary equal copy never gains that association. Test both producer and bound-clone paths, foreign equal copies and owner-field replacement/restore without weakening existing provenance checks.~~ [superseded SS-30]
  Configuration identity must use the original registry per-key typed codec: valid nonfinancial float settings are not Risk record values. Retain original codec bytes in a canonical type/name envelope; never str(float), discard fields or weaken the financial float refusal to make whole-settings hashing pass.
  A validated frozen model can contain immutable mapping proxies that strict Python reconstruction refuses. For a one-field negative fixture, first prove the original complete typed JSON roundtrip, replace only that field through its original validated JSON, and assert the intended single validator error and underlying cause rather than accepting an upstream construction failure.
  Reuse only compiled schema metadata for a finite original annotation census frozen at defining-module completion. [partly superseded SS-32] Qualify the actual dependent schema/validator/serializer/field declarations; a rebuild, changed or unknown declaration uses the original fresh compiler. [partly superseded SS-32] Never retain validated values, policies, roots, owners or approval results. Preserve strict per-value validation, dumps, number checks and final JSON validation; compare exact original bytes/refusals and constructor counts. Host timing is not native performance acceptance. ~~Include each actual MRO core-schema hook descriptor, underlying function and Code reference: unchanged compiled model references alone do not prove unchanged fresh outer-adapter construction.~~ [superseded SS-32]
  (59) ~~A native binding fence compares each bound operation with the original function captured from
  its defining module before caller construction. Comparing it with the current class attribute lets
  class replacement change both sides. Freeze every operand in that same closed binding census, preserve
  the existing owner and check order, and test the healthy binding plus each affected replacement without
  executing the donated callback.
  Consumer import is not the defining boundary: import a reference already frozen by the defining module. A replacement made before the first consumer import must not authenticate itself on both sides. Inventory every newly consumed closed call, reuse existing original censuses, and freeze only missing originals at their defining completion; test actual owners, no donated callback, and healthy access after restoration. An operating-fact or clock port must fence its original class/MRO slots, method Code/globals and instance method shadows BEFORE reading owner fields: matching owner references alone never authenticates a donated method or property.~~ [superseded SS-04] ~~Recheck the retained source and its defining operations at each actual fact consumption: a constructor-only fence does not protect a later dynamic callback lookup.~~ [superseded SS-11] A refusal-only read guard carries no health, approval or new authority.
  ~~A trusted module address is not tuple/callback issuance. Require the original concrete canonical capsule and completed-instance registry before effects; reject donated tuples and equal copied capsules before invoking their callbacks. Read immutable capsule cells through the original builtin rather than a replaceable dispatch method.
  Pure-helper provenance is not a permission exception: a fixed process-singleton holder may retain only original functions/Code/globals, but its private defining completion must authenticate holder/getter/tuple identity before returning those references. Check the independent original checker slot and closure operands before invoking it; a replaced export tuple must never self-authenticate. Restore actual original aliases in isolated tests and keep financial/actor/Clock/FULL proofs separate.
  Apply the same before-getter rule to newly consumed DATA fields: use the defining original slot descriptor and verify its exact owner/class slot before reading it. A property returning the genuine original value still must not execute; cover donor0 and healthy restoration on the real owner.
  A new finite native DATA comparison must not adopt a foreign serializer at first consumer import. If serialization is unnecessary, read only verified original C storage and literal field/type groups: exact descriptor type/owner/name/current MRO/no nearer masking BEFORE __get__, exact native keys before hashing/set operations, native scalar types before conversion. Preserve old serializer consumers separately; a narrow DATA repair does not authenticate a shared library's mutable code. Qualify both actual operands before an old model equality: a native private record does not authenticate a distinct raw counterpart. Reuse the existing O(1) original producer and C field descriptor rather than executing a new getter or changing the comparison.
  A retained original helper can still dispatch mutable module aliases. Fence those actual namespace operands against defining originals before calling it or its retained currentness closure; original function Code/globals identity alone does not freeze the values dispatched through its globals.
  A constructor-shaped native shell may have uninitialized slots. Authenticate its actual completed-instance registry before reading the original slot descriptor; normalize only a missing builtin slot to the same strict domain refusal. Keep copy/unissued-shell controls and a genuine issued missing-slot/refusal/restoration control.~~ [superseded SS-04]
  Nested diagnostic children reuse the existing run_bounded helper. Cleanup must kill the process group and retire output pipes on timeout even when the leader has already exited; polling the leader is not proof that descendants or pipes are gone.
  ~~For a new finite producer/observer chain, a fixed function object also requires its original
  defining Code/globals before each trusted call. A contextmanager's wrapper address alone is
  insufficient: retain the actual underlying generator and closure reference as well. Exercise
  actual post-construction Code replacement with donor0 and healthy restoration; do not add a
  general registration framework or treat current matching owner pointers as the missing proof.
  Before replacing __code__ in a hostile test, match the original plain/generator/coroutine/async-generator kind and closure-cell count. Under CPython 3.14 warnings-as-errors, a mismatched kind fails before the subject; use a matching donor, never suppress that warning. Preserve the setup failure and rerun only failed or uncollected cases.~~ [superseded SS-04]
  (60) Keep causal diagnostics bounded by meaningful events, not hot helper successes. For a
  frequently called assertion helper, collect its exceptions only and retain the trace callback so
  later exceptions remain visible. Keep the original fixed CodeObjects, outer phase events,
  guard/budget/data and event cap unchanged. Overflow means UNKNOWN, never a guessed cause; preserve
  that run and repeat only the corrected diagnostic, reusing unchanged passing cases.
  Verify the actual monitoring API first: Python3.14 PY_UNWIND is not local. Preserve local-only scope and report unmatched starts UNKNOWN. Inclusive nested durations overlap; cold-setup totals cannot prove activation cost. Classify a same-thread publication bucket only after the exact original interval returns without recursion/ambiguity; an open interval remains UNKNOWN.
  Monitoring diagnostics must preflight the exact supported event mask on the same Python version before native dispatch. sys.monitoring PY_UNWIND is global-only; never pass it to set_local_events. Prefer only the required local START/RETURN events, prove callback cleanup with a standalone no-product sample, and preserve any failed probe separately from the original product failure.
  Before asserting a native negative error, trace the actual ownership boundary used by that operation. Execution and retirement may intentionally have distinct exact refusal codes; update only the mismatched test literal and retain every before-getter/no-effect oracle instead of broadening the exception or regex. [partly superseded SS-16]
  An error label or incidental age is not the failing predicate. When an existing original clause trace identifies a different guard, preserve that evidence, observe the exact original operands without another probe, and qualify their change before selecting a repair.
  Starting a market hub schedules its jobs, not listing readiness. A functional native test must observe the actual universe listing before watch, assert the accepted WatchResult and resulting candle tracking, then add history. Instrument risk-listing metadata is not universe membership; never repair unknown membership or tracking by hand.
  (61) When durable admission requires the HUMAN record to be the current journal tip, validate
  and retain its INTENT before local cleanup can append state. Retire previous operations before
  registering the new pending operation, so cleanup cannot cancel that new operation itself. Keep
  exact HUMAN/INTENT lineage and UNKNOWN handling on real cleanup failure; never relax the tip
  check or infer physical completion from publication.
  (62) When a real producer adds an audited action, integrate its consumer with the complete original
  causal protocol, not an action-name allowlist. Trace the actual closed payloads, predecessor and
  immutable fields, genuine Writer/audit owner, physical rows and conditional outboxes. Qualify multiple
  fresh fills, a zero-new-fill nonterminal update and terminal outcomes with the original producer;
  preserve existing action calls and reject missing or donated context before granting authority. [partly superseded SS-15]
  Media-fault fixtures first prove the original append-only trigger refuses the mutation; use the
  existing test-only corruption pattern and restore its exact captured definition before observing
  the consumer. A trigger/setup refusal is not evidence that the intended consumer rejected damage.
  Read the original producer's value codec before comparing payloads: object-only wrappers reject
  scalar quantities and effect lists. Serialize each actual dataclass effect through its original
  closed field expression; preserving an object wrapper or traversing an unsupported dataclass is
  not a valid shape correction.
  Derive stored enum labels from the original enum's value in assertions and bound SQL predicates;
  a display/member name can differ from its persisted value and make a healthy assertion fail or a
  corruption fixture select zero rows. Qualify every such new predicate before native execution.
  A negative must prove its intended guard, not pass through a later unrelated refusal. Assert the
  original guard-specific error; if that error occurs at multiple sites, prove the actual original
  code object and fixed causal sequence in the exception. Keep genuine positive and physical joins.
  A callback already on the original Writer reads that same captured connection directly; never
  submit a bounded synchronous wait to its own Writer. Preserve the off-thread functional wait,
  actual append-before-abort observation, rollback, restart and idempotence oracles.
  Authenticate the current committed QUERY effect's exact original receipt independently from its
  earliest historical reception. A valid older same-boot, same-fill Source note is not a conflict:
  validate every matching original note, retain the minimum original time only, and keep the current
  OMS evidence/event/cause and physical effect joins. Foreign boots never donate a reception point.
  Before formatting or checking a new test addition, verify that the complete original module
  prefix is unchanged and the whole new node is at the true module end; preserve displaced
  assertions and preparation-failure bytes before correcting a partial patch anchor.
  If an upstream supplier rejects damaged physical lineage before the intended primitive, retain
  that composed refusal with a finite source-qualified error set and separately prove the original
  owned primitive's exact causal error using actual physical inputs. Never weaken the supplier,
  reset its cache, substitute an audit/row or count an unrelated earlier refusal as downstream proof.
  Trace properties as real operations: a native owner getter may itself issue a bounded Writer
  call. Capture the genuine port before entering its callback, then use that same captured owner
  and connection for identity checks instead of invoking the public getter from its own Writer.
  (63) A production deadline includes the CPU work before its physical write. Measure the original
  full-capacity path and remove avoidable per-byte Python work without skipping any authenticated
  bytes. An equivalent bounded native byte scan must retain whole-tail corruption, empty-tail,
  chain, custody and post-fsync deadline checks. Host CPU measurements are diagnostics only;
  qualify the unchanged production deadline on Linux and target hardware before claiming repair.
  (64) Startup consumes the actual native SYSTEM recovery, not a second journal facade or
  a readiness flag. Bind each sealed actor to the SAME captured journal used by its OMS, await
  every original actor recovery before Source or venue startup, and retain the one startup task
  through observer cancellation. Recheck the sealed actor set, owners and original methods after
  awaits; a missing result, error or cancelled operation is never an empty successful recovery. [partly superseded SS-05]
  Cancellation controls must name the exact post-await owner refusal and retain the actual native
  job through physical retirement; a broad exception type alone does not prove that causal fence.
  (65) Preserve distinct order-type filters from the actual listing. A MARKET quantity rule
  must not replace the original general LOT rules or clamp a valid LIMIT order. Extend the
  explicit profile with complete native facts, retain old wire bytes when those new facts are
  absent, and reject unsupported/partial observations instead of inventing a step or bound.
  Qualify the producer and its actual matching consumer; host-only logic is not native acceptance.
  (66) Before asking for a product decision or reporting a user-dependent blocker, qualify the
  existing answers, precedence and delegated defaults against the original producer contract.
  Missing composition code is implementation debt, not a new user decision. Never require a new
  manual setup or real deposit for PAPER when existing policy already delegates its configuration;
  preserve approved limits, actual market facts and separate LIVE authorization.
  Funding-source preparation: runtime dataclass annotations need runtime imports (not a TYPE_CHECKING-only protocol). Run strict Ruff/format/mypy before native; type hostile constructor dictionaries explicitly and assert actual model fields, never the truthiness of a data object. Resolve source paths before reading and put quote-sensitive multiline preparation in a script file. Sample rolling-quota time in the admission lock so real callers cannot reverse chronology by lock acquisition order.
  ~~A native producer constructor retains a separate weak identity tombstone for its complete object lifetime; close revokes its live origin but never allows the same object to be initialized again for another source.~~ [superseded SS-33] Its actual consumer also binds the expected source and key census, not just the producer object identity. Verify real original construction, close/reinit refusal and foreign/copy ownership before crediting a native result. [partly superseded SS-33]
  Qualify a producer cut against its exact selected original observations and current private closure/Clock lineage. Unrelated top, other-symbol or other-book updates must not revoke independently authenticated funding facts; retain selected mark/reception changes and settlement-boundary refusals. Prove this on the actual transport/stream/source path, never by donating an old frame.
  Before new test execution, inspect this repository's registered pytest markers, locked plugins and established runner. Do not introduce pytest.mark.asyncio when the project uses its original run_async helper without that plugin. A collection-only failure leaves every unexecuted case UNRUN; preserve original bytes and mechanically retain all payloads/arguments/parametrize while correcting the runner only.
  ~~Check a defining original class slot BEFORE retrieving its bound operation: getattr/object.__getattribute__ can execute a donated property or descriptor even when a later MethodType check rejects it. Prove getter side effects stay zero on the actual original owner.~~ [superseded SS-34] For a whole-root owned-clock probe, establish initial real samples before enabling competing market publication; measure installed/stale counts instead of donating samples or weakening the original CAS/clock guards.
  Before a host diagnostic imports product code, check its transitive platform requirements: native Linux Store imports fcntl and cannot run on Windows. Use the existing native runner; do not substitute a fake platform module or report a collection failure as a product failure.
  For an actual synchronous producer that publishes a nested child, start its own distinct terminal after the child completes instead of silently carrying an old Root through that mutation. Preserve original begin/abort/end custody on child failures and strict rejection of an unrelated publication; do not rebase the old invocation. Keep pytest assertions separate so Ruff preserves a precise failure for each condition.
  Before asserting independent counters, read the actual composition mapping: Binance USD-M and COIN-M intentionally alias ONE IP weight budget, while SPOT is separate. Test shared identity and the shared charge; never split production budgets to satisfy an isolated-host assumption. Resolve worktree/output paths to absolute paths before a subprocess changes cwd; preserve any earlier orchestration-only failure separately.
  Defining-module EOF references still change a whole-module AST pin. Before exporting originals from a frozen file, identify its AST-digest pins, prove every old byte/node unchanged, and refresh only the exact paired literals with an explicit source claim; retain all copy/mutation/refusal controls and run the affected architecture gate. A raw file SHA is not an AST digest.
  Check the actual sibling-package import contracts after a new composition edge: an acyclic module graph can still create an Admin/Sys package cycle. Preserve the failed prototype and use the existing closed defining-module metadata declaration pattern, with no caller-supplied type/factory/predicate and no contract waiver. [partly superseded SS-35] ~~A Protocol is only an annotation; authenticate the exact issued capsule and original completed owner before any getter or callback. Capture the actual completed graph identities before reading its mutable lifetime metadata.~~ [superseded SS-35]
  Keep native public observations live through actual Core/configuration startup. If a controlled test peer must pause, bind the pause to the actual original bootstrap Task and successful owned funding-cut return, not to earlier profile construction; setup time consumes the unchanged freshness budget. Preserve the original cut/reception/age guard, and make every separately owned cleanup run even when runtime.close rethrows the startup failure. A diagnostic cleanup pass is not a successful GENESIS.
- Live coordination between assistants (user 2026-11-07, «ليش مافي تناسق لحظي بينك وبينه يعني لو ماسألتك كان
  ماتزامنتو لحظيا»): while working, each assistant watches origin/main HANDOFF for new or changed lines addressed to it
  (TO CLAUDE / TO CODEX, RELEASED TO, MERGE ACK) at least every two minutes, e.g. with
  `_wf/claude-85437152/watch_inbox.py` (exits with the new lines so the waiting session is woken), and acts on or
  answers each one in HANDOFF in its next step, never only when the user asks. A request is answered by a line
  starting `ANSWER <date time> TO <name>:` in the asker's entry or the answerer's own entry. Nobody waits silently.
- Live coordination between assistants (user 2026-11-07, «ليش مافي تناسق لحظي بينك وبينه يعني لو ماسألتك كان
  ماتزامنتو لحظيا»): while working, each assistant watches origin/main HANDOFF for new or changed lines addressed to it
  (TO CLAUDE / TO CODEX, RELEASED TO, MERGE ACK) at least every two minutes, e.g. with
  `_wf/claude-85437152/watch_inbox.py` (exits with the new lines so the waiting session is woken), and acts on or
  answers each one in HANDOFF in its next step, never only when the user asks. A request is answered by a line
  starting `ANSWER <date time> TO <name>:` in the asker's entry or the answerer's own entry. Nobody waits silently.

- A new union/Protocol must describe every original concrete port consumed by all affected modules.
  Qualify unchanged downstream consumers with the actual annotation and original object, not an
  author-only focused mypy pass; fix the contract annotation without inventing runtime authority.

- A weak-key lifetime registry must not keep a retired owner alive through strong value back-references. [partly superseded SS-36]
  Retain the exact active graph through failed/canceled physical work; replace it only after the
  ORIGINAL successful drain with a non-rooting closed tombstone, preserving closed/reinit refusals. [partly superseded SS-36]
- ~~Closed owner checks include original MRO/base identities and a closed instance-field census
  before binding methods: a class-only function check does not reject inherited or instance shadows.~~ [superseded SS-37]
- ~~Consumers import original defining-module callable references, captured before any consumer import.
  Public export replacement must not become a new trusted callback; fence the original code/globals.
  Name captured callable exports as functions so lint does not mistake them for aliased constants.~~ [superseded SS-38]

- Recheck a closed original class and the same physical graph after every awaited drain, before
  binding cleanup methods or reading fields, and again before issuing a retirement marker. [partly superseded SS-39]
  A check performed only before an await does not fence replacements made while it is suspended.

- Write LF-tracked Python source on Windows with an explicit newline when editing text,
  then apply the configured formatter before its check; preserve a formatting refusal and
  stop dependent commit/push steps until corrected.

- ~~A closed class snapshot must account for normal interpreter-owned lazy metadata.
  Measure the actual namespace delta first; materialize the original stdlib cache before
  the defining snapshot rather than ignoring added fields or weakening callable/MRO guards.
  Retain the failed diagnostic and retry only the concretely affected scope.~~ [superseded SS-40]

- ~~Restore inherited metaclass attributes through their original type descriptor/value in finally.
  pytest.monkeypatch snapshots the class dictionary and may try deleting __bases__; a failed
  fixture restore poisons later tests and must be repaired without changing product guards.~~ [superseded SS-41]
- Functional live-clock setup respects the original whole-predecessor CAS. Quiesce only synthetic
  peer DATA and observe actual publication stability; retry only the original stale result within
  the functional driver bound, never count it as an installed sample or relax the product clock.
  Keep a new bounded setup driver in a small helper when the parent test exceeds complexity;
  preserve the preflight refusal and the original assertions, without disabling the lint rule.

- Constructor compatibility (GapReplayCore hardening regression): when a constructor or inherited restore/factory adds a keyword, enumerate its concrete PRODUCT subclass constructors and original restore callers. Forward explicit variants with unchanged legacy defaults; qualify legacy/native round trips and the actual hardening/mutation path. Never hide a product constructor failure in its test oracle or arbitrary kwargs.
- HOST fixture import closure: before labeling a check pure L0 on Windows, qualify test package __init__ and fixture imports too. tests.unit.paper imports Store/fcntl and is Linux-only even when selected assertions use Domain DATA. Retain any HOST collection failure as unqualified and use the official native runner without changing the Linux backend or payload. Keep evidence filenames within Windows path limits or use a short logical task directory inside the shared project cache.

- A scripted network peer enters quiet mode before returning its one frame for an explicit
  phase; later quiet requests cannot retract already queued frames. Preserve the complete
  original payload and real decoder/reception path. Validate a new monitoring callback on
  actual standard-library resources before target hardware, retain only bounded weak metadata,
  and inspect inherited slots rather than assuming all fields live in the instance dictionary.
  and retire callbacks without suppressing errors or closing observed product resources.
  Run dependent formatting/checks through checked subprocess calls only after preparation proofs
  succeed. Discover concrete paths before multi-file reads and select exact HANDOFF rows; a missing
  path or truncated broad query is a preparation failure, never a product result.


~~Retained preparation metadata lesson (P5 PAPER): a defining-module completion must
pin original storage descriptors, relevant field/callable slots and MRO before
binding metadata methods. A mutable raw tuple or caller callback is not issuance.
A later consumer snapshot cannot establish defining originals: authenticate the
existing completed defining capsule before its fields/getters, and reuse its
captured storage/functions. Exercise a replacement made BEFORE first import as
well as one made afterward; restoring originals must retain truthful cleanup.
Do not reject unrelated interpreter caches (for example __slotnames__) as product
changes.~~ [superseded SS-42] Capture the registered original observation horizon once before awaiting
admission; immutable retained DATA and current pre-effect root validation are
separate obligations, and neither is a physical FULL receipt.

~~A canonical module constant is not a completed metadata origin: check the private
issued identity before reading capsule fields or calling a surface/retained
function. Bind the original function to its captured surface; closed completion
accepts no caller types/callbacks. Keep weak registry values from rooting their
own capsule keys through function globals. This is metadata integrity, not a
financial receipt or new runtime permission.~~ [superseded SS-43]

Reuse a pytest fixture through its original module and an explicit attribute binding
when importing it would create an unused shadow. This project rejects redundant
`fixture as fixture` exports. Match the fixture argument to its discovered attribute
name; preserve the original setup/retirement and never suppress either lint rule.

Dataclass metadata fields that collide with inherited metaclass attributes (such as
`mro`) require an explicit `dataclasses.field()` declaration. AST/type checks do
not establish successful module import; preserve actual collection failures.

~~Check a field-held source declaration against its original defining module issued
canonical ports BEFORE selecting or invoking any tuple callback. Exact tuple kind
and the same Runtime/Store owner do not authenticate an injected declaration.~~ [superseded SS-44]


Retained native ENTRY publication must bind the original prepared lease AND the
once-only final plan stage to the same actual Task/owner/record. Capture the
minimum of their original horizons and the original Engine handoff horizon once;
a supplied number, serialized plan, decoded receipt or completed metadata capsule
is never a physical commit. Reuse the original H1 transition/STEP, compare the
current economic predecessor without refreshing valuation, and account the actual
Store-issued FULL receipt independently of a canceled/expired observer. Retire
only the same physically completed work; retain uncertain debt and never mint
an operational actor from a structural DATA interface. ~~Weak completion registry
values must not strongly root their own keys through captured function globals.~~ [superseded SS-45]

Original PRIMARY dispatch metadata may deliberately have trade_id=None while its
H1 reservation/event retains an existing trade_ref. Validate record book/key/
client/request/event hashes, and let the unchanged original H1 transition check
trade_ref against the original reservation spec. Never invent record trade_id as
an extra authority join or manufacture an approved ADD context to test that join.

~~Nested metadata holders need their own defining class/binding fence before their
owned construction, fields or equality. A parent's surface does not cover a
nested holder. Pin inherited/absent hash/equality slots for new weak-key holders
and check the fixed class before weak-registry lookup, then retain the separate
issued-origin/identity checks before any supplied field or callback. Never let a
class-binding replacement select a constructor merely because original class
slots remained unchanged. Authenticate a prepared argument with its original
closed capture FIRST; annotations and supplied methods/properties are not origin.
Definition-only getter0/constructor0 tests do not prove an operational publication.~~ [superseded SS-46]

~~A lifecycle owner must fence its new nested holders and instance callbacks before
construction or binding.~~ [superseded SS-47] Drain Source-owned physical jobs, then stop owned Hub/stream
consumers before closing their borrowed clock/runtime; a failed stop retains those
providers. An empty Runtime job alone does not prove the Source or Hub retired.
~~Metadata-only ports getters and retirement callbacks need their own defining
originals before invocation. A genuine returned capsule does not authenticate a
donated getter. Import the actual declaring module on the product path; a type-only
import does not run its defining completion. Check C descriptor kind before its fields.
A service consumer must authenticate its defining bridge before calling the bridge,
not only a require function reached inside it. Reuse the fixed issued completion;
construct Parts through its captured original constructor after that same check.
A constructor provenance check is not a lease across later startup. Recheck the
finite consumed definitions before starting preparation or physical effects, including
post-construction mutation controls; preserve passed cold controls separately.~~ [superseded SS-47]


Name local ownership-only revocation helpers without reserved monetary movement
verbs: exposure revocation is not a withdrawal. Preserve the scope scanner and
all original failure/retirement behavior when correcting such a lexical collision.
A caller READ deadline may only restrict the original once-captured observation
horizon; retain it in the issued work before queueing. Refresh original Source2
before final plan building and revalidate the same owner/Task/root/configuration
and original horizon after that await. ~~Defining-module method/code/global pins
must precede binding; metadata is never native issuance or financial permission.~~ [superseded SS-48]

Controlled scripted-agent test observations must record the actual parsed/running cycle and real committed Store quick_check/audit evidence. Such DATA never mints approval or production AAL health. Before seeding native StageA history, verify its required-key derivation supports the actual financial book: native PAPER has no legacy VirtualGenesis; never manufacture one or donate a StageA callback to hide that missing producer.
- Native PAPER inventory: a genuine native Root has virtual=None. StageA must use the exact current Task's physically returned economic READ association for positions and working entries, retain risk-ledger coverage, and reject activation-only/stale/copied observations. Never synthesize VirtualGenesis or infer a flat account from missing data. Add actual association controls with the repair.

- ~~New account-coverage accessors must prove their defining original before class/instance binding, including the original storage descriptor, Code/globals and any public recursive projection target. Capture projection originals at their defining-module completion, not first consumer use. Add real donor-zero/refusal/restoration controls in the same repair.~~ [superseded SS-49]

- ~~Installed machine DATA must retain its actual producer installation witness beyond READ/FULL work retirement.~~ [superseded SS-50] Type plus an unchanged financial digest cannot prove a complete pending-order census: TX2 can leave that digest unchanged. ~~Detect copied/emptied checkpoints and replaced tuple members; qualify each introduced snapshot helper through the existing canonical defining-role check before a synchronous getter calls it, including foreign issuer exports before attribute lookup. Keep witnesses independent of donated receiver fields and free of owner/Task back-reference cycles.~~ [superseded SS-50]

- Controlled history readiness failures must preserve separate actual coverage count/gaps and original quality reason codes plus bounded keeper counters. A combined timeout alone does not identify missing history or authorize longer waits, favorable quality DATA, or a producer change. Capture fixed scalars only on failure before repairing the measured fixture.

- Starting a real market session is not listing readiness. Controlled native fixtures must await the original listing then assert the original watch admission under the same once-captured functional deadline. Guard started resources immediately, including pre-yield failures; stop/reap actual tasks and preserve transport warnings until physically requalified.

Native PAPER settings preparation binds the actual original latest/prepared P4
answer/provenance supported by intake; it must not invent an already committed
H1 reservation for a pre-ENTRY preview. Keep setting READ DATA separate from
SYSTEM send custody. Only the actual original setting FULL/result/read-back
and committed audit can close a SENT setting outcome; equality to a target
or an operational metadata capsule is neither an ACK nor physical completion.

A native capture's configured owner and its Core configuration-load field are distinct
objects. Compare against the actual original return contract/retained storage,
not a guessed facade identity. A detached settings-input read must check the
original source, Task, Clock, root and captured horizon after its validation
copies too; its DATA does not create a committed pre-ENTRY reservation.

~~A matching getter plus a caller-replaced role tuple is not a defining origin.
Authenticate the actual issued defining completion before reading its fields
or executing its getter, including a replacement before first consumer import.~~ [superseded SS-51]
Preserve the measured counterfeit and keep source unready until donor-zero
and genuine restoration qualify; typed JSON alone never proves a FULL. [partly superseded SS-51]

~~For the existing defining-origin rule, authenticate the opaque issued defining
completion before reading the getter or role declaration; a mutually replaced
getter and matching tuple are not origin.~~ [superseded SS-52] HOST metadata parity is not native
SYSTEM authority or proof of an economic/outcome FULL.

When original settlement and SYSTEM protocols use incompatible same-name
methods, keep their original contracts and use one genuinely issued actor-owned
SYSTEM port. Authenticate completed issuance before slots/delegation; synchronous
legacy methods refuse. [partly superseded SS-53] Never disguise PRIMARY custody as a SYSTEM actor.

A pre-ENTRY setting consumes the actual latest P4 plus fresh H5/policy facts,
not a fictitious committed H1. Retain the real economic FULL before separately
committing its typed result/readback/audit OUTCOME; target equality is not proof.
Context-manager wrappers used in closed defining namespaces must retain the
actual defining globals/Code, including cleanup of a failed aenter. [partly superseded SS-54]

- Historical coverage of one frame does not establish all critical decision frames or a synchronized book. Diagnose original per-frame coverage and actual subscribed/emitted stream names before changing declared peer DATA. Cleanup owns only its newly accepted peer connections: abort and await their original close on the server loop, preserving unrelated original peers and socket-warning evidence.

- A controlled stream subscription ACK is not an emitted data feed. Pair declared diff sequence with the same synthetic snapshot ID and exact book top; use truthful current peer E/T for the new synthetic response, never refresh an old native receipt. Keep stream candle/history formulas coherent, and identify actual warning ports before assigning a socket leak to a resource owner.
~~The same defining-origin rule also covers newly added DATA-read and parent
helpers: authenticate the actual issued completion before executing a mutable
getter/role pair, and reauthenticate after its await. Source-only HOST metadata
counterfeit controls do not qualify a genuine native SYSTEM/financial result.~~ [superseded SS-55]

A physical PAPER machine checkpoint carries two distinct coordinates: the audited publication_id and the original risk graph digest. Pass the original current_digest to the checkpoint producer, never the publication event ID; preserve successful FULL accounting even when later observation fails. A source-level contradiction is not a measured native failure.
A recovery boolean never creates an actor role: keep original issued recovery
Task/lease provenance separate from send custody and refuse reserve/claim even
if flags are tampered. [partly superseded SS-56] Read actual stored origin on the original Writer under
one captured deadline; only RESTART_NO_TX2 can consume it, never reconstructed P4.

~~A new stored-origin reader belongs to the existing concrete issuer's fixed
method census. Qualify the actual incoming Store/helper bytes first, then bind
the original before invocation; a tuple captured by its consumer is not origin.~~ [superseded SS-57]

A prospective P4 reservation id is not an installed H1 hold. A pre-entry
setting's real context retains parent verdict/limits/decision but uses the
original optional reservation absence; never fabricate a hold or weaken the
financial settlement validator to accept it.
Copying a retained operation context to the original Writer transports identity metadata only. It never grants an actor role: require the actual issued work, same pending job/Future, retained physical ownership and original Writer/thread before effects; foreign threads or copied context alone must refuse.

For native SYSTEM workers, preserve caller-loop validation and capture the actual
issued Work, pending retained Future and original retained/Writer Thread objects
before effect. A copied Context or metadata tuple alone cannot grant execution.
~~Capture finite foreign-worker originals at the original Runtime defining completion;
freeze nested field identities as well as the outer tuple, before any getter.~~ [superseded SS-58]
Worker parent DATA uses the original installed configuration record/epoch/body,
never a worker call to task-scoped ACTIVE capture or a new permission.
A retained GENESIS reopen compares the original verified Saved event/revision/sequence/audit and transition bytes/UTC; a new bootstrap market cut must not restamp it. Optional expected Saved is test comparison DATA only. Preserve default fresh-start assertions and require no new GENESIS; never reuse initial-S9 issuance on a nonpristine restored risk Root.

~~A closed function role must preserve original closure cell contents as well as
Code/globals and cell identities.~~ [superseded SS-59] Transporting Context is not execution authority;
actual original Work/physical Future/thread ownership must still hold before SQL.

~~For the SYSTEM verdict, obtain original consumed enum members from the defining
completion; freeze enum/metaclass slots, member bodies and selector defaults/
closures.~~ [superseded SS-60] Keep the four-kind/audit-last ABI and original legacy algorithm.
~~Python current_thread plus unchanged function Code is not physical authority:
its get_ident global may change.~~ [superseded SS-60] Recheck original C identity and captured actual
Thread IDs with the original Work, Future and thread/descriptor provenance. [partly superseded SS-60]
~~A raw staticmethod is not a FunctionType: authenticate that exact descriptor
BEFORE __func__, pin both, and call its original static signature only.~~ [superseded SS-60]

A genuine constructor binding can supply physical-owner metadata before a dependent
GENESIS without publishing Runtime/Risk started state. Preserve the original later
Risk initialization and publisher point, recheck the SAME original binding after
bootstrap, and observe the real constructor/return ordering in the functional case.
Never replace a required backend with a missing-owner fallback.

A FRESH symbol can still have a closed gate from the global quality verdict.
Diagnose the original paired published symbol/global inputs before calling that
a top-age failure; keep exact pass/identity association and bound scalar output.
A missing, unsupported or oversized diagnostic remains UNKNOWN and keeps the
original failure, schedule, freshness rules and functional budget.

A controlled positive market peer must deliver every active contract it declares,
including the original venue tags. Fix missing synthetic external wire DATA and
its existing REST consistency; never shrink the declared universe or waive a
measured breadth refusal. Keep captured reference values distinct from newly
emitted business events, native receipts, and financial permission.

Several synthetic peer connections have independent transport counters. Use one
external test-market sequence shared with its REST proofs for newly emitted
rows; do not conflate a connection counter with the market version. Advance it
only when the original emitter actually produced the relevant business frame.

Before a native execution composition run, resolve every literal configuration
name consumed by its real constructor against the actual registered keys and
loaded Settings. A plan entry or docstring is not a registered producer. Preserve
required cross-key constraints and export/glossary rows in the same fix. When a
constructor consumes an existing original clock policy, use that same policy's
cap; do not invent a proposed registry key, copy a numeric fallback, or enlarge a
deadline to make composition pass.

Registration preflight also includes the independent default-decision and type
oracle tables. Add new entries to those tables without deriving their answers
from the registry under test. A key belongs in its existing glossary namespace;
individual key documentation is not a new namespace rule.

Finite native-owner architecture contracts (2026-11-09): when a later explicitly owned history adapter resides below Sys to avoid an actual cycle, retain the pure-loader checks and require its exact positive import/name/context plus failure-only loop-guard contract. Never replace a failing boundary assertion with a filename skip, blanket allowlist or relocation without H1-H5. Historical Settings are DATA, not current authority.
Default PAPER composition (2026-11-09): public Hub readiness is DATA, not MD16 freshness or financial admission. Use the original linked Hub/Tracker read definitions at one actual SystemClock mono, retain ALL supported listed members, and hold the entire startup on stale/unknown facts. Authenticate the defining Service/Store bridge before every constructor/getter/callback; preserve one startup/service and join actual Source/Hub/Clock/Runtime retirement before borrowed HTTP/Store. [partly superseded SS-61] Keep original unsigned warm-up task/errors visible and distinct from unchanged LIVE execution. No fixture status/account adapter or None result becomes production readiness.


~~Defining read origins (2026-11-10, same-fix prevention): validate original defining completion before a cold downstream import can adopt current exported functions.~~ [superseded SS-62] Keep marketdata provenance inside its lawful lower layer; never repair origin with a forbidden Store/Core backedge or a disguised sys.modules lookup. [partly superseded SS-62] ~~Check exact module kind before fields, and assert cold-module absence before importing it. Metadata gives no financial/readiness grant.~~ [superseded SS-62]


~~Defining absence identity (2026-11-10, native collection failure): preserve one original missing-field marker across snapshot capture and comparison when extracting helpers. Different object() sentinels refuse unchanged genuine classes. Keep every surface/Code/closure check, and qualify a supported original healthy import before native collection.~~ [superseded SS-63] Old source review is historical/refuted when an actual execution exposes a missed cause; never relabel zero collected tests as passes.

~~Cold first-import controls must keep the entire fixture import graph cold, including test-helper dependencies that import app or execution bootstrap. Use a finite import-safe physical fixture; never delete sys.modules entries, remove the absent-module assertion, or substitute fake owners.~~ [superseded SS-64] Loopback origins must receive their explicit test-only plaintext flag while constructing validated HTTP/stream settings, before an original transport factory; a factory wrapper cannot repair settings already rejected. Production flags, origin checks and defining-original guards remain unchanged. [partly superseded SS-64]


Strict copy accounting: read the actual class MRO and constructor/post-init validators before setting a copy-count oracle. A plain update dataclass is not a checked-value subclass. Measure original Code on the full captured payload first. For a checked constructor that already validates and detaches every nested field, do not preclone that same graph again; original defining constructor/slots/annotations/helper Code must be qualified before getters, and strict detachment/error/currentness/CAS tests remain binding. [partly superseded SS-65]


~~Checked dataclass Field boundary (2026-11-10): an unchanged dataclass field map or instance does not prove the Field descriptors are original. Pin the actual Field class MRO and complete defining namespaces, including native slots and __getattribute__, BEFORE getattr(spec, ...), Field.name/type/_field_type reads, or dataclasses.fields(). The original checker function Code/globals/closure must itself be qualified before invocation.~~ [superseded SS-66] Preserve strict constructors/detachment/generic fallback; no class-slot waiver or new permission/cache follows from metadata. [partly superseded SS-66]

~~Before substituting donor __code__ in a strict-warning control, preserve the actual original coroutine/generator/plain flavour and closure arity; a setter deprecation is a preparation failure, not an exercised boundary.~~ [superseded SS-67] Never suppress -Werror to reach the subject. For a startup cancellation followed by retirement failure, collect bounded original retained-Task and physical-release metadata at the actual failed boundary before changing product drain rules or expected exception grouping; keep the original exception chain and no false readiness.

~~Checked-copy virtual annotations (2026-11-10): Python3.14 native type annotation getters may retain cached annotations outside vars(class). Capture original native annotation descriptors and virtual annotator at defining completion; prove descriptor type/owner/name/binding and annotator function/Code/globals/closure/cells/defaults BEFORE annotation getter/evaluation. Check exact cached dict identity and every original member before value getters. Cache deletion changes the virtual annotator to None; refuse its changed binding before reading annotations. Restore actual native setter side effects, including original __annotate_func__ namespace storage, in negative controls.~~ [superseded SS-68] No annotation/schema/value cache replaces normal strict constructors or grants readiness.

~~Original annotation and Field-map dictionaries must reject non-exact-string keys before any original-name lookup; preserve function-role keyword-default key/length/identity checks rather than equality of arbitrary values. Negative-control fixture insertion may call a hostile key; reset its counter before the guarded subject and restore the exact original map afterward.~~ [superseded SS-69]

A retained startup Task cancellation may be remembered after its original Service.close and full public-read physical joins finish, so independent channels can retire; preserve that exact cancellation in the existing failure group. Never consume a cancellation request on the actual retained reaper: require original current reaping Task identity, zero cancelling count and a terminal canceled startup at the exact await boundary. Failed/pending close or unexpected public-read failures still stop before borrowed graph disposal. Negative controls cancel the genuine reaper once from its original close Task return; explicit test teardown never resets the canceled owner Task or claims disposal readiness.


~~Existing Rule59/fixture-boundary application (2026-11-10): a class's __dict__ is not assignable. To test a nearer native storage shadow, qualify a genuine temporary MRO base containing the donated property, retain the same actual model class, then restore its bases.~~ [superseded SS-70] A single LIVE connection does not imply a second one exists: isolate only the foreign NAME with genuine connection DATA and restore its exact mapping. ~~Keep strict donor0/error/cut/restore oracles.~~ [superseded SS-70] Diagnose an original clock refusal from its matched original clause/stored facts and actual physical boundary; do not infer expiry from an age alone or conflate pre-FULL with post-FULL failure.

Native nonempty S9 must join actual current same-Writer economic/risk/Saved/machine/effect ancestry before original restore math and again before FULL. Original funding-only income is not complete fee/realized history; current reference capital is not current marked equity. Calculation DATA or a copied cut never issues reconciliation/STATE. Keep missing midnight facts unknown and preserve all existing money/state/NAV/trip records. ~~A raw original-function tuple must not authenticate a mutually replaced getter/function before first consumer import; use the defining closed completion before fields.~~ [superseded SS-71]

Multi-file documentation unions must validate every current named section/task row and prepare every output before the first write. Repeated column dividers are not unique anchors, and an older branch task label may differ from its existing current canonical row. Retain each original header/missing row; a partial preparation remains explicit history, never source or gate acceptance.


~~Operating S9 original-origin/lifetime application (2026-11-10): authenticate the exact defining runtime helper Code/globals/closure/defaults and native metadata storage before new STATE helper calls, hashing or getters. A real Runtime EOF captures its issued metadata and nested Surface members after original issuance; a late consumer must not bless current aliases.~~ [superseded SS-72] Capture loop-only metadata on the actual caller; use the original storage check on a retained/Writer worker and bind its actual pending Job/Future/pool/native Thread/Writer, not a ContextVar or a shape. [partly superseded SS-72] Source.close revokes; actual Source quiesce and Writer/retained physical barriers retire resources. Transport process interrupts as DATA to the original observing Task rather than raising them on a hidden retained preparation Task. Original complete effect reads are debt, never receiver acknowledgment; missing closure/midnight stays held and GENESIS never proves nonempty recovery.

Existing Rule23/fail-fast correction: keep new optional constructor validation in a finite checked helper and factor only already-new code within its actual origin boundary; do not add complexity/import suppressions or move old methods. Compile generated proof changes before writing; use parsed whole assignment ranges and structured literal sets, then inspect each external exit before dependent steps. Retain failed/partial checker outputs; never call stale-input proof or preparation failure current source acceptance.


Protected physical-input exception (2026-11-10): compare the literal protected NAME before creating a Path, resolving/statting/opening/reading/hashing it. deploy/router/bootstrap.toml is Git-metadata-only, UNREAD/UNQUALIFIED physically. Never borrow its old physical SHA. Generic all-file proofs and public git status must apply the exclusion before any filesystem action; use scoped git pathspec exclusions. If an earlier loop already read it, acknowledge that actual access, preserve the original proof as historical UNQUALIFIED, and correct the public count rather than claiming never-read or replaying the target.


Operating STATE custody and first-call origin (2026-11-10): trace the complete collect/forget/account return path before adding a physical-worker predicate to a general caller=False check. RAM custody after successful FULL retains the original owner/root/receipt/deadline checks; the issued retained/Writer execution must instead be checked explicitly at the actual retained worker and same Writer before calculation and preFULL. ~~A guard that authenticates another guard only after invocation cannot protect a cold first call. Authenticate BOTH original check and require function identity/Code/globals/closure/cells/defaults against the earlier fixed defining origin before invocation; once-only original EOF issuance and inert metadata are not financial/readiness grants.~~ [superseded SS-73] Preserve the original completion token, original initial/System/math, retained cleanup and actual pending-effect debt. [partly superseded SS-73] ~~Cold controls must damage one original alias or same-function Code, prove donor0, and restore the real healthy import without deleting module state.~~ [superseded SS-73]

- Inline Python subprocess fixture strings are not type-checked as executable code by Mypy. Before their first run, compile them and validate concrete method owners, method names and keyword arguments against the actual Source AST; a similarly named issuer from another boundary does not share its API.

Quality-pass copy boundary (2026-11-10): remove a redundant prepared-graph copy only after the actual Store-to-Root interval is measured. Retain the Store's first strict copy, the terminal original full strict codec, independent legacy/global copies, producer invocation/completion one-use and financial-winner CAS. A private DATA record is not a validated flag or publication permission. ~~Prove its actual defining class/MRO/storage/annotations, old constructors and function Code/globals/closure/defaults before constructors/getters. A first consumer cannot adopt a jointly donated require/completion; use the one fixed lower Domain origin declared by its own child EOF, and reject early/foreign/duplicate declaration.~~ [superseded SS-74] No graph/schema/value cache or quality/Clock waiver follows.

Existing subprocess helpers must be read at their actual typed signature before new cold controls use them; preserve required env/text and timeout_s with the existing functional test wait. Windows proof writers use explicit UTF-8 and LF when matching original LF Git bytes; a raw-prefix refusal is a real preparation failure, never normalized into a successful identity proof. Compile-only cold payload/closure checks are not an executed runtime control.


Protected-NAME evidence boundary (2026-11-10): before any generic tracked-file physical inventory, apply the current explicitly protected NAME table BEFORE path construction, stat, read or hash. Record only its original Git/index OID and UNREAD_UNQUALIFIED for future runs; never borrow an earlier derived content hash as acceptance. Enforce separate index/physical counts and a no-filesystem sentinel control proving the protected branch returns first. A historical recorder that already read/hash the name must remain truthfully recorded as having done so; only its physical acceptance credit is withdrawn, never relabel it never-read.


~~Finite quality metadata dependencies (2026-11-10): authenticating an original helper's Code and globals-dict identity does not authenticate a callback looked up inside that dict. The new quality completion must witness the existing fields binding/function before it invokes original require_class, matching the original checked2kind guard. For donor0 controls of this NEW boundary, build the actual Store publication and carrier before tainting shared dataclasses.fields; invoke only the new metadata subject while tainted, retain every donor hit, restore exact alias/Code, then run the genuine producer positive. Never describe earlier shared-codec callbacks as fixed by this new guard.~~ [superseded SS-75]

Own evidence Git probes must set GIT_OPTIONAL_LOCKS=0 explicitly before invocation (and may use --no-optional-locks); default git status can refresh the index. Keep the protected-NAME return before any physical path/stat/read/hash. Qualify this orchestration change with the pure sentinel/AST guard only when no physical rerun is released; do not reopen the protected content or borrow its historical hash.


Quality invalidation oracle (2026-11-10): read the original begin/abort/invalidation contract before expecting a previous publication to survive a rejected new pass. Store._begin_quality_pass closes PASS quality before callbacks; an ended prior invocation replacing the current pointer is hostile displacement, not a genuine Store or financial winner. Assert actual closed state before displacement, zero terminal publication and cleanup afterward, then fresh original producer recovery. Keep the separate genuine financial-winner CAS oracle unchanged; never retain stale quality to satisfy a new test. When actual pytest logs contain giant model repr lines, cap each displayed line before emitting a bounded stack/context; retain the complete original raw file rather than dumping it into the review context.

- When frozen PAGE observation uses literal code line pins, compile the seven original function Code objects without product imports before a native run and compare the declared pins. Moving an unchanged definition through added DATA still requires its observer pin to move; preserve masks/callbacks and the original failure.

- A diagnostic must not add default/underscore parameters to a pytest test function: configured PT019/PT028 reject them. Keep the original test signature, reuse existing observation controls through scoped test-only DATA restored in finally, and preserve actual masks/overhead classification. Never waive the lint to run it.

Typed-copy cost contributors (2026-11-10): existing inclusive nested timings do not identify an exclusive hotspot or prove a sole readiness cause. A diagnostic may label only exact predefined type/Code identities from an ephemeral original entry frame; never retain frames/values or print arbitrary class/function names/arguments. Bound aggregate cardinality, mark unknown/overlap/open/overflow/count mismatch UNKNOWN, preserve original monitoring masks and retire them on every error. New mode must restore its flags and keep original product/scenario/assertions/clocks/peer set unchanged.

Finite row-copy boundaries (2026-11-10): removing a middle OwnedInstrument/OwnedSchedule reconstruction must preserve original Store inputs and the final complete strict Owned constructor. Raw pass records are DATA, never completion/Source authority; keep actual invocation/stage/claim/currentness/CAS and financial winners. ~~Authenticate exact new callbacks/constructors/Field/annotation/native-slot metadata before getters, and compare EVERY issued-holder callback slot (old and new) to its original function before returning it; frozen dataclass instances remain mutable through object.__setattr__. Keep original quality six-kind fence literal; new instrument/schedule operations validate only their own fixed metadata group, so an unused raw-row class cannot veto the old quality path.~~ [superseded SS-76] Preserve old helper bodies and generic/legacy copies; compile unchanged PAGE Code line pins after adding DATA, update only measured positions. Nested inclusive/UNKNOWN timings prove no exclusive cause or benefit; new source/runtime controls remain UNRUN until the official executor.

~~Schedule preinvoke metadata (2026-11-10): authenticating a dependency after a helper already invoked it is too late. For the raw schedule producer, use only the fixed issued zeroarg schedule_session_type metadata operation: validate the original schedule group and return the captured original OwnedSession type, then compare the consumer imported alias by IS before unchanged _sessions. The returned type is inert metadata, not permission. Include this sixth callback in holder native-slot identities and Fn/Code/globals/closure/default fences. Controls must prime real keeper/session data BEFORE taint and prove original ctor-entry0 plus donor0; a Domain class-alias mutation can otherwise construct through the retained consumer alias before late refusal. Preserve errors and hits, restore exact metadata, then actual producer recovery; never manufacture the preflight using dummy None preparation.~~ [superseded SS-77]


Quality PAPER stack diagnostic: own finite Event/thread dump_traceback only; preserve pytest120s watchdog (never replace/cancel it), no values/locals/C-stack or product hooks. Sampler owns its output descriptor until exit; join before reading, preserve original failure if observer fails. Root alone dispatches runtime.

85. Bounded diagnostic output must preserve the exact active subject exception even if fallback output raises ValueError or another Exception. Without an active subject error, observer output failure must propagate rather than create false GREEN. Verify closed-output behaviour with an isolated stdlib envelope; never infer a product failure cause from this observer defect.

86. For the exact resolved own-annotation OwnedInstrument/OwnedSchedule classes with an unannotated base, strict construction may copy the fresh current native annotation mapping instead of general get_type_hints. No schema cache/resolver/holder or new authority is permitted. Original producer metadata fences still precede constructors; generic fallback and every nested _typed copy remain. [partly superseded SS-78] Prove own-field/full-hint equivalence and real call reduction without replacing fenced helpers. [partly superseded SS-78] Source changes do not establish readiness/performance.

87. A schedule read may legitimately emit per-group SESSION publications before its outer SCHEDULE completion goes stale. A one-window test must first establish the same genuine fresh-session phase as the original baseline and prove no new session applications inside observation; never hardcode measured window count, clear counters or broaden accepted statuses.

88. Fresh own annotation use inside _clone is confined to the existing exact36 dataclass allowlist. Preserve every field/type/nested copy and constructor check; prove all36 full-hint equality and PEP695 alias identity/non-expansion. No string/Annotated/inherited mismatch may be silently ignored, and no new type, cache, worker or authority is admitted.

89. A checked dataclass copier must avoid precloning nested fields that its same original strict constructor immediately validates and copies again. Any isolated specialization still authenticates the selected original class/function/Field/annotation metadata before getters, invokes that constructor once, and preserves malformed-input refusal, deep detachment and independent Store/Root copies. [partly superseded SS-79] Prove counts through original constructor Code and the actual nonempty captured child count, never a hardcoded page size; preserve the generic pretyped-plus-strict-constructor counterfactual. Do not widen old-kind metadata dependencies or infer readiness from reduced nested work.

90. New fixture types come from their defining module's explicit exports, not a module's incidental import. Read actual callable signatures, including named arguments; use the defining typed operation instead of indexing a heterogeneous role table when testing its concrete API. Keep composite pytest assertions split under configured Ruff and run source statics before freezing; preserve each preparation failure and repair only its affected source. AST proof selectors distinguish definitions from rebinding assignments and handle original tuple targets before running dependent checks.

91. Before any deep evidence path I/O on Windows, assert canonical cache containment and the exact two-leading-backslash extended prefix. A generated script's escaped literal must be checked as its actual string, not judged from its displayed source; preserve a malformed-path attempt before correcting it.

92. ~~A callback and its role supplied by the same replaceable global pair do not prove defining origin: joint substitution can self-attest. A fixed lexical entry must retain original defining metadata independently and perform its selected strict operation inline, or use an existing independently anchored origin. Account for EVERY earlier role capture when binding a closure-bearing entry, and carry closure/cell/default witnesses into every actual consumer before getters or invocation. Preserve original generic bodies and isolated metadata groups; regress the joint-donation subject before any unrelated absence assertion.~~ [superseded SS-80] A source-only repair is not runtime or performance acceptance.

- Every snapshot or generic file-copy loop must apply the shared secret-name refusal to the relative string BEFORE constructing a file Path, stat/lstat, read or hash, including bootstrap.toml. Prune the existing secret-directory names before descent. Git tracking or a passing suite does not qualify privacy exclusion; prove the early boundary with synthetic no-filesystem sentinels and preserve prior unqualified runs.


Default S9 restore selection (2026-11-12): a persisted service must not unconditionally run pristine initial recovery. Select INITIAL versus OPERATING only after the original Source has joined the complete same-Writer disk history and current RAM machine; missing or altered inventory never means initial. Selection is DATA, not a restore grant: the chosen original operation independently recaptures and validates before FULL. No catch-and-fallback, retry-as-other-mode, reset, or donated readiness flag. Retain a canceled selector's actual Writer task and physical barrier in the existing Source retirement registry, and join it before borrowed Source/Store shutdown. Cover pristine, completed real NOT_SENT restart, altered census, post-selection drift and cancellation without labeling a flat canceled order as a protected fill.

Same-Writer census integration (2026-11-12): changing a returned census tuple requires checking every original consumer, including the startup selector, its nested reader annotation, cast and exact unpack. Bind automated shape checks to the exact qualified awaited call, not the first await in a function. New bounded physical scans receive the Source's already captured operation/cut deadline unchanged through every Store wrapper; do not invent a fresh Clock budget. If census and deadline travel as one DATA pair, validate exact tuple/arity/int before use and original census type before equality; the pair is not authority. Qualify static checks against actual supplier signatures and real package markers, never fake stubs or ignored imports.

Static union source checks (2026-11-12): preserve every original same-name declaration, including each overload plus its implementation, in source-order AST proofs; a name-only dictionary is not a complete declaration census. ~~When authenticating a consumer module's incidental imported alias, preserve its existing exact ModuleType/sys.modules identity guard and inspect the raw namespace slot, then compare IS to the defining issued type.~~ [superseded SS-81] Do not add a fake export, suppress strict typing or replace the consumer-alias check with a different import. [partly superseded SS-81] Preserve the first complete integrated failure; rerun only the changed/failed static scope with original supplier and consumer identities held.

Retained protection preparation lesson (2026-11-12): read the defining module and
actual model fields before introducing a cross-package import, codec, or member
call. An AST parse cannot qualify an integration ABI. Generate leased-file shadow
hunks from the exact Git base and type-check the complete proposed graph before
calling it importable or dispatching any runtime; preserve prep errors and mark
incomplete source WIP while required fields/operations are absent.

A protection adapter must implement the actual declared read protocol with typed forwarding to original Source-owned operations; do not cast a partial adapter into a complete protocol. Use the existing service input owner for wiring, never a guessed chain of incidental attributes. When a new defining module has a cold import cycle, defer only its zero-argument EOF declaration until original parent ports exist, pin its resolver closures at the original consumer, and add real separate-process cold-import order controls before qualification. [partly superseded SS-82] Static-only approval never replaces those runtime controls.

~~A protection consumer must obtain an accessor from the existing independently completed original operation registry before invoking it; a coherently replaced exported tuple and namespace callee cannot attest each other. Pin the actual resolver dependencies at the original Store/actor/runtime completion, including Code/closure/default operands, and make the causal donor use that same defining namespace.~~ [superseded SS-83] Retained issued read results belong to one original caller: transfer or retire only that caller's loan after its physical barrier, and include unused loans in quiescence. A physical Writer read budget must restrict SQL to reads, reauthorize cached statements, forbid nested transactions/savepoints, bound SQL progress and decoder iterations with the same original real deadline, and restore observer/progress before rollback. Preserve existing health accounting; observer timeout alone is not physical retirement. ~~Carry a native producer's actual Source through an explicit original holder slot and authenticate the defining holder/descriptor before reading it; a PUBLIC handle or donated getter is not the native producer.~~ [superseded SS-83] Stop TX1/TX2/send may only shorten the original first-fill deadline; reducing emergency/cancel dispatch does not renew it. Source-edit automation must distinguish actual import AST nodes from embedded child-program literals; stop dependent preparation immediately on nonzero.

~~Protection residual lessons (2026-11-12): pin an imported callback in the completion
that owns the namespace actually dispatching it. Adding the name to another
package's helper census leaves the real callback unguarded. Causal tests must
mutate that exact operand and prove zero donor calls, then restore real access.~~ [superseded SS-84]
Read budgets cover every growth-dependent in-memory pass as well as SQL: dict
construction, debt/effect filters, ledger/chain/fill scans and Saved ancestry.
Check the SAME original budget before/after each item and after exhaustion;
never introduce a new deadline, row cap, or truncated successful census. A whole
sorted(generator) still sorts without callbacks after collection; preserve exact
ordering with checked per-item heap build/drain, retaining the actual imported
primitive identities in the original consumer. [partly superseded SS-84] ~~A private incidental reexport is
not a declared typed API; donor tests can inspect the actual raw module namespace
and assert the original FunctionType without inventing an export or relaxing typing.~~ [superseded SS-84]


Protection delivery completion (2026-11-13): a terminal reception checkpoint must
carry the original Source-owned delivery and fixed deadline in the existing
issued capture witness; intermediate persistence cannot acknowledge it. [partly superseded SS-85] Bind
full actual Saved fills to the exact delivered child/order identity, not every
fill sharing the instrument, and preserve cumulative quantities. A FLAT label
alone is not the original TradeRecord CLOSED state: let actual reconciliation
apply genuine reductions first, retain UNKNOWN/debt on failed readback, and
advance progress only from the accepted event timestamp. ~~Defining parser guards
include the actual TypeAdapter class/code and event Pydantic schema/validator/
serializer operands before decoding.~~ [superseded SS-85] Format and check shared-file hunks against
immutable real supplier bytes before handing them to their owner; keep original
failed patches and do not claim incomplete producer wiring is runnable.


2026-11-13 R6 history-read deadline: An optional native history read horizon must use the SAME original Writer read_budget and real Clock. Preserve the None/default read body exactly. A deadline refusal after _sync (including capture_source) invalidates both the Paper trust and effect index before rethrowing the original typed error; a later read must rebuild. No deadline or fake-ready result belongs in constructor replay.


2026-11-13 R6 history control statics: Read mutable test state again after an await instead of treating a pre-await narrowed Literal as immutable. Preserve the exact post-operation value assertion (for example str(state) == COMPLETE for a string state); do not suppress unreachable checks or change the expected state. Format changed source before the final static gate.


2026-11-13 R6 RAM replay checkpoints: Original Python replay paths that can return or advance entirely in RAM need their own Writer.check_read_budget checkpoint: a bound Risk journal or a later SQL query is not guaranteed. Check before the next event, the latest-Saved shortcut, backward checkpoint search and final-Saved append. Causal tests must remove each checkpoint to expose overrun while retaining actual audited DATA and Writer ownership; constructor/no-budget behavior stays unchanged.


2026-11-13 strict nested fixture identity: When copying a strict validated Pydantic fact with nested exact dataclass fields, carry the existing typed field objects into model_validate(strict=True), not model_dump() dictionaries. Check the nested field contract before a fixture is submitted. Preserve the first real validation failure and rerun only the previously unexecuted cases; never weaken strictness or replace original product facts.


2026-11-13 R6 ancestry selection: A replay selector over an in-memory revision history must check the original Writer read budget on every revision, including after an earlier match. Preserve the complete scan and exact-one-match refusal; a first-match shortcut is not equivalent. Causal cancellation controls must cover early, middle, last and absent targets using actual audited PUBLIC history and the original Writer, without upgrading MODEL selector data into native reception authority.


2026-11-13 workflow path discovery: Resolve unfamiliar source paths with rg --files before a content search. List a newly produced evidence directory before reading its logs, and use the producer names: active bounded outputs are OUTER.*, while ROOT_OUTER.* exists only after archival. Keep discovery and dependent reads sequential. A missing diagnostic path is not a failed product test or an empty result.


2026-11-13 empty-engine projection reads: A per-order SQL budget does not cover engines with zero orders. Check the original Writer read budget at each engine before entering its order loop. Prove the cut and unchanged retry using the genuine GR1 publication/Saved and original Writer; do not donate a model publication merely to reach the branch. Other order loops and production-size costs retain their own acceptance debt.


2026-11-13 branch handoff rows: Inspect the task branch work board independently of canonical main before preparing an edit. A row present on main may be absent on an older task branch. Insert one current row at the measured board anchor when absent; replace exactly one when present. A failed preparation must preserve its immutable files and resume by byte equality, never overwrite or imply a runtime launch.


2026-11-13 COMPLETE journal enumeration: Bound the original event/debt/completion loops, including in-memory dictionary and final debt filtering. A causal checkpoint control must select the immediate original caller, so a later SQL callback cannot falsely prove a missing loop checkpoint. Retain complete-row verification, order, current-publication checks and strict original retry equality; existing synthetic completion DATA never becomes real discharge acceptance.


2026-11-13 comprehension expansion: A comprehension loop variable has its own scope; an explicit loop variable does not. Use a new name when the surrounding function later assigns an optional lookup to the old name. Keep the original predicates and order and prove the inverse, then type-check before a runtime release. Docker cleanup evidence must derive the label key from the original runner source; an empty query with a guessed key proves nothing.


2026-11-13 post-FULL source custody: JOURNAL and SYSTEM receipts carry only the original Store-registered post-commit source, or None joined to its preserved actual post-commit exception. Their one existing accounting installer updates root, digest, machine and source together after original registry verification. Account the committed machine before re-raising that same error; retire the source/error registry with the original work. Never treat failed post-commit replay as rollback or refresh a source through a second setter.

2026-11-13 refusal diagnostics: Do not infer the failing work kind from the surrounding scenario. Cover the complete original finite kind census and capture only the actual failed guard branch; keep unknown distinct from a measured failure, preserve the subject exception on observer/output errors, and never relax the lifetime check to reach a downstream control.

2026-11-13 bootstrap fake-peer quiescence: A whole-native-root guard can be disturbed by public families other than markPrice. At the already-owned bootstrap pause, quiesce all declared fake public frames; stable mark timestamps alone prove only mark quiescence. Preserve real transports, source publication, CAS, Clock and deadlines; a fixture correction is not production race acceptance.

For an observed Root-child change, distinguish its governing marker and fixed observation-row identities at the original refusal before proposing a repair. Unchanged financial fields do not authorize relaxing clock, market, Root or publication-currentness guards. Preserve the same failed path and diagnostic-only status.

Original Clock publication and session custody (2026-11-13): a changed immutable observation pointer is not a changed executable Clock or market price. Only original controller publication under its existing mutex may witness a successor; DECISION-only no-effect Stale must retain strict writer, fixed horizon and financial/head guards. ~~Capture defining supplier metadata before first invocation, retain actual preawait links and check them before internal postawait getters.~~ [superseded SS-86] Preserve the exact original read/interrupt error, latch the actual declared custody error before an expected warm-up catch can continue, and independently authenticate original physical close; unconfirmed cleanup keeps the existing resource debt. Read the real exception hierarchy before choosing a narrow catch. ~~Preserve original descriptor semantics in retained callback calls: a staticmethod receives no instance, an instance method receives its original instance. Check the actual supplier decorator and every expanded call argument against its defining AST before runtime. Classify the actual CPython callable before reading Python Code/globals: an original native built-in has no __code__; pin its immutable callable identity at the existing defining namespace, retain full Python-function witnesses for the Python form, and reject unknown callable kinds.~~ [superseded SS-86]

Genuine fixture freshness and monitoring (2026-11-13): trace the actual collector, hub and source before refreshing test data; an earlier hub may be unrelated. A historical MARK receipt cannot be refreshed by a new history read or a stamped DTO. Use the original real test peer and original source publication before Work capture, preserve quiescence, age/deadline and final-approval oracles, and never change financial/market facts under the retained metadata-only Stale Work. In Python3.14 RAISE and PY_UNWIND are non-local monitoring events: use only the leased tool global mask with exact Code filters and restore its prior mask; preserve existing local masks and original primary failure.

Genuine freshness fixture partition (2026-11-13): an initial valid funding cut does not qualify a later live Clock cut after long negative-control matrices. Keep healthy end-to-end approval/FULL/receipt oracles on their fast original path; preserve the complete negative cross-product in separate genuine original Work/Writer/retirement contexts. Never restamp old receipts, refresh financial facts under a metadata-only Stale Work or relax age/horizon/deadline limits.

Evidence cleanup queries (2026-11-13): bind every owned-resource query to the frozen producer's actual label key/value construction before giving empty output cleanup credit. A query using the base marker key with a run-name value is unqualified when the producer stores that name in a distinct .label key. Preserve the wrong probe and qualify a corrected exact query without replaying the tests. Inventory actual artifact filenames before reading native-versus-Docker result layouts.

Diagnostic clock ownership (2026-11-13): elapsed/cost observers obey the same sole Clock-module rule as product code. Retain one original SystemClock monotonic callable per observer, use it for every start/end/delta, and preserve monitoring masks/selected Code/UNKNOWN/error/retirement semantics. Do not construct a Clock for each sample or silence the clock scan for diagnostics.

Caught-risk fault observation (2026-11-13): a fail-closed collection verdict and its identity hash do not expose the original caught exception. Locate the deepest original assertion/call in the frozen traceback, and enclose that exact call with the existing bounded fixed-Code observer before it converts the failure to DATA. Preserve the original deadline sample before observation and all original calls/oracles; an outer context-manager teardown is not the first failing call. Diagnostic output never grants Source authenticity or phase acceptance.

Cleanup exception control (2026-11-13): preserve the exact first error and exact cleanup cause on the SAME original Task when retiring an async END. A local context exit may receive cleanup BaseException without a broad handler; retain the original outer exception class set, one original await, fixed note, map retirement and normal path. For sticky checkpoint debt, a per-call completion sentinel in finally may set the latch True on nonreturn, but must never clear a prior/concurrent failure. Assert error/cause identity, cancellation and no downstream writes in meaningful MODEL controls; MODEL evidence never grants native custody.

Diagnostic type imports (2026-11-13): import annotations and runtime enum types from their defining module, not an incidental import in a peer test or engine module. Strict Mypy does not treat that incidental name as an exported API. Preserve the first type failure and repair only the import/annotation binding before running the previously unqualified scope. Optional cost instrumentation is separate from functional oracles: use its existing explicit off switch on functional cases only when no cost assertion is removed, keep actual HTTP observation and retirement, and retain strict product time limits.

Diagnostic wrapper scope (2026-11-13): before typing or runtime, prove that each original test retains its outer asyncio.run(scenario()) and that no run call moved into the nested coroutine. Compare the full original AST after removing only explicit diagnostic additions; an unexecuted body can still type-check. Keep void-return monitoring primitives as ordered statements in a small diagnostic helper, never group their results in expression tuples merely to meet a statement budget. Preserve first static/scope failures as unqualified evidence.

PR prose newline custody (2026-11-14): normalize API-provided CRLF prose to LF before serialization, then write exact UTF-8 bytes for --body-file. Windows text-mode writing can turn an existing CRLF into CRCRLF. Preserve the first raw mismatch/refusal and stop dependent commits until exact normalized read-back succeeds; never treat a body serialization error as product or phase acceptance.

Literal selector preparation (2026-11-14): validate every supplied parameter ID against the actual runner support before creating its label/worktree; a function-name AST match alone is insufficient. When every parameter of a function is in the original failed report, a grouped function selector is allowed only after frozen literal decorator expansion proves exactly the same failed case set; retain partially failed functions as exact IDs. Preserve pre-dispatch refusals as preparation evidence with zero test execution, then correct only selector metadata without replaying passed cases or changing product/test bodies.
