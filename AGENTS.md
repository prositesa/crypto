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
- Since 2026-11-12 (readme-answers PARALLEL-PHASES-7-20-20261112) Claude 85437152 runs agent lanes for Phases 7-20 in parallel with Root's 5/6 closure, each on its own claude/pNN-* branch, with no acceptance before its dependencies, no native run until Root releases router capacity and no edit of shared infrastructure or another owner's open files; the lines below about later phases waiting describe acceptance order only.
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
    nvme1/test/{home,data,sshkeys}, memory-max 6 GiB, start-on-boot=yes (set by the user 2026-11-17); holds only `/data/test-runs` and
    `/data/test-venv`. Use it as the bullet "Testing on the router" above says.
  - `trader-test2` (172.31.0.4) and `trader-test3` (172.31.0.5), created by the user 2026-11-09 from the same TEST-ONLY image file
    `nvme1/trader-test-0.1.3-arm64.tar`: root-dir `/nvme1/test2|3/root`, layer-dir `/nvme1/test2|3/layers`, mounts
    `/nvme1/test2|3/{home,data,sshkeys}`, envlists test2|test3 (AUTHORIZED_KEY copied from list test, HOSTNAME
    trader-test2|3), memory-high 3584M, memory-max 4G, start-on-boot=yes (set by the user 2026-11-17); the forward rule 'VPS: SSH from the laptop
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
  (38) Original-method checks compare against function references captured at trusted module initialization, never fresh mutable class attributes that can compare a replacement to itself. Require actual owner binding; class-level replacement controls accompany the original instance replacement controls.
  (39) A fixture helper that creates directories without exist_ok is not idempotent. Construct shared Settings once for multiple real runtimes, preserving the original assertions and runtime/Store identities; never hide FileExistsError with a broader fixture cleanup.
  (40) Inventory every actually consumed method in an original-function fence, including synchronous invalidation. Capturing a subset does not protect a dynamic call omitted from that subset; qualify the exposed path with real owner class-replacement refusal and unchanged original positive behavior.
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
  actor, scope and journal. Freeze original bound primitive functions at genuine binding and revalidate
  their custody before use. A missing/None observation, timeout or cancellation never proves physical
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
  (59) A native binding fence compares each bound operation with the original function captured from
  its defining module before caller construction. Comparing it with the current class attribute lets
  class replacement change both sides. Freeze every operand in that same closed binding census, preserve
  the existing owner and check order, and test the healthy binding plus each affected replacement without
  executing the donated callback.
  Apply the same before-getter rule to newly consumed DATA fields: use the defining original slot descriptor and verify its exact owner/class slot before reading it. A property returning the genuine original value still must not execute; cover donor0 and healthy restoration on the real owner.
  A retained original helper can still dispatch mutable module aliases. Fence those actual namespace operands against defining originals before calling it or its retained currentness closure; original function Code/globals identity alone does not freeze the values dispatched through its globals.
  A constructor-shaped native shell may have uninitialized slots. Authenticate its actual completed-instance registry before reading the original slot descriptor; normalize only a missing builtin slot to the same strict domain refusal. Keep copy/unissued-shell controls and a genuine issued missing-slot/refusal/restoration control.
  (60) Keep causal diagnostics bounded by meaningful events, not hot helper successes. For a
  frequently called assertion helper, collect its exceptions only and retain the trace callback so
  later exceptions remain visible. Keep the original fixed CodeObjects, outer phase events,
  guard/budget/data and event cap unchanged. Overflow means UNKNOWN, never a guessed cause; preserve
  that run and repeat only the corrected diagnostic, reusing unchanged passing cases.
  Monitoring diagnostics must preflight the exact supported event mask on the same Python version before native dispatch. sys.monitoring PY_UNWIND is global-only; never pass it to set_local_events. Prefer only the required local START/RETURN events, prove callback cleanup with a standalone no-product sample, and preserve any failed probe separately from the original product failure.
  An error label or incidental age is not the failing predicate. When an existing original clause trace identifies a different guard, preserve that evidence, observe the exact original operands without another probe, and qualify their change before selecting a repair.
  Starting a market hub schedules its jobs, not listing readiness. A functional native test must observe the actual universe listing before watch, assert the accepted WatchResult and resulting candle tracking, then add history. Instrument risk-listing metadata is not universe membership; never repair unknown membership or tracking by hand.
  Before asserting a native negative error, trace the actual ownership boundary used by that operation. Execution and retirement may intentionally have distinct exact refusal codes; update only the mismatched test literal and retain every before-getter/no-effect oracle instead of broadening the exception or regex.
  (61) When durable admission requires the HUMAN record to be the current journal tip, validate
  and retain its INTENT before local cleanup can append state. Retire previous operations before
  registering the new pending operation, so cleanup cannot cancel that new operation itself. Keep
  exact HUMAN/INTENT lineage and UNKNOWN handling on real cleanup failure; never relax the tip
  check or infer physical completion from publication.
  (62) When a real producer adds an audited action, integrate its consumer with the complete original
  causal protocol, not an action-name allowlist. Trace the actual closed payloads, predecessor and
  immutable fields, genuine Writer/audit owner, physical rows and conditional outboxes. Qualify multiple
  fresh fills, a zero-new-fill nonterminal update and terminal outcomes with the original producer;
  preserve existing action calls and reject missing or donated context before granting authority.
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
  awaits; a missing result, error or cancelled operation is never an empty successful recovery.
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
- User exception SOLO-NO-CLAUDE-POLL-20261110: while Claude and the other external coding assistants are stopped and Root is continuing alone, suspend Claude inbox watcher/poll/ACK work. Preserve its pending state and implementation; never seed or mark unread requests handled. Root continues all inherited work without waiting for a message. Resume live coordination when another assistant actually returns. Internal disjoint helpers may continue the already-authorized Root tasks.
  (82) NO TEST RUNS ON WINDOWS, for every AI and every agent (user 2026-11-12, readme-answers NO-WINDOWS-TESTS-20261112): never run pytest or any test or probe of product code on the Windows laptop and never cite such a run; the product is Linux-only. Development checks run in the laptop's Linux Docker legs (run_with_receipt.py from a frozen worktree), target acceptance in the router's test containers. Agent prompts say so explicitly and agents report their tests as UNRUN-PENDING-LINUX until a Linux leg ran them. Measured 2026-11-12: Claude's phase-lane prompts told agents to run host tests on Windows; the store does not even import there (fcntl), and every such result was UNQUALIFIED.
  (83) A receipt run's worktree is locked for the whole run, automatically (user 2026-11-18, «صلحها عشان ماتكرر وتعلم الدرس»): _wf/claude-85437152/run_with_receipt.py runs `git worktree lock` with a 'receipt run <label>' reason before the gate and unlocks only when no run marker of that worktree remains, so a plain `git worktree remove --force` is refused while any run uses it; if the worktree still vanishes or changes, the wrapper writes the receipt (IDENTITY_UNPROVEN) and the full gate stdout to .cache/integration/receipts/ instead of crashing, so no result is lost. Waits in orchestration scripts fail closed: check the awaited file exists and holds a number, or wait on the job's own process or terminal line; never remove a shared worktree with -f -f or by unlocking a 'receipt run' lock. Measured 2026-11-18: a fail-open wait removed the main baseline worktree under shard A-s2 (receipt lost, leg B lost).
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
  Also preflight every proposed router pytest option through the frozen original
  validate_router_pytest_args closed contract; a local presentation flag is not an accepted
  router flag. On exit2 before dispatch, preserve USAGE with zero tests, check whether result
  files exist before parsing them, and never infer a native run or cleanup receipt.

- Full physical identity uses one Git tree/index table and direct raw-file hashing, not one
  Git subprocess per file. Confirm the Git object format first; for SHA1 blobs compare the
  raw blob-header SHA1 and SHA256 without filters or line-ending normalization. Reject
  unsupported modes/unreadable paths instead of adopting them. Preserve interrupted proof
  evidence; never interrupt a test or gate to speed up its separate identity recorder.

- UTF-8 on Windows: read and write project text, JSON, plans, evidence and memory with explicit
  encoding="utf-8" in Python. Never rely on Python 3.14 Windows defaults when comparing ASTs or
  literals. For PowerShell pipelines containing Arabic or other non-ASCII source, set UTF-8 output
  before piping to Python. Preserve original bytes before any decoding repair; a display/decoding
  artifact is not a source change.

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

- Native DATA invalidation: qualify the complete original begin/complete transition. Begin may close a boundary and successful completion repair it while publishing DIAGNOSTIC_ONLY. Withhold the old publication for that authenticated unavailable state; reject direct field changes inconsistent with the actual Root, including after an earlier legitimate transition. Inspect the defining record fields (compacted _FencePoint.cause, not predecessor _MarketFence.kind). Exercise setter detach/reattach and direct mutation/refusal/restoration before and after it; a point existing alone is not authority.

- For a negative control on a live stream, retain its actual baseline immediately before the synchronous mutation and compare that SAME value after exact restoration. A prior sleep may admit a newer real publication. Do not recapture the expected value after the effect or replace equality with a weaker predicate.

- Qualify repository-wide unchanged inputs with a batched Git diff/tree/index operation. Do not spawn a process per file for whole-tree blob comparison; preserve an interrupted slow preparation as unqualified and replace only that preparation, not passed tests.

- Before asserting an age/future refusal in a real PaperMarket lifecycle, establish every earlier exact listing/book prerequisite through the genuine external REST/WS producers. Keep snapshot/depth/ticker counters coherent per connection; a missing-book refusal does not prove the intended age rule. Preserve the original freshness limit, raw price lineage, and negative oracle.

- Before dispatching a special gate variant, validate its complete command against the frozen parser, including required flags retained from the ordinary command. `router-pytest --root-control` still requires `--leg A|B`; a parser exit before dispatch is UNRUN, never a native failure. Preserve that receipt and use a new label for the corrected command.

- Root confirmation after a preview must bind the existing immutable request ID in the same conditional database write; a reusable display code alone cannot identify the earlier preview. Keep internal references/tokens out of terminal output, preserve legacy web semantics, and report uncertain replies without resubmitting the decision.

- Captured child-process tests use the existing run_bounded session/reap boundary, including inherited dependency tests. Keep their original argv, environment, cwd, deadline and output assertions; when its strict UTF-8 text result feeds an existing byte oracle, adapt only that returned DATA without changing process policy or hiding decode failures. Resolve a manifest from its tracked path before a freeze proof; never assume it is at the repository root.

(82) A diagnostic receipt, or a union of diagnostic passes across a repair, is not the required current scope-qualified affected leg. Preserve those facts, run the unchanged receipt tool without --diagnostic on the actual full affected set, and follow ONE-FINAL-TRAIN; do not start an intermediate whole gate to compensate for missing qualification. Explicitly qualify doc-carrier inputs before reusing any preflight.

(83) After stopping an exactly identified owned Docker job, distinguish running state from retained stopped-container metadata. A successful stop does not prove removal; inspect running state, then join the original owner cleanup result before claiming retired. Never repeat a stop or touch another job because docker ps -a still lists a stopped container.

(84) A source snapshot applies the existing secret-name refusal to relative NAME strings BEFORE constructing, statting or reading any file Path, and prunes protected directories before descending. Keep the same policy in Docker and native packing, with a synthetic no-filesystem sentinel and healthy public-file controls. A run lacking that exclusion retains its real outcomes but gains no private-input qualification.

(85) A diagnostic reporter preserves an already active subject exception even if fallback output fails. Capture the active exception before reporting; reporting failure without a subject still fails, and best-effort fallback suppression applies only while the original exception is active. Exercise closed-output ValueError and restored output using actual stdlib streams; never replace or hide the original failure.

- Owned helper cleanup requires observed pipe EOF from the original process report in addition to original session/reap/group-empty and archived-byte proof. Missing or non-True EOF is HOLD; closing local handles is not EOF. Fully drained failed work may be cleaned under its separate release without promoting the work to success.

- Before synchronizing workflow templates and generated helpers, compare the WHOLE module. Preserve empty template inputs and refusing template __main__ guards; equal function ASTs do not mean equal modules. Apply the narrow fix while retaining original generation substitutions and bind checks to actual helper paths.

- Receipt log hashes come from actual persisted read_bytes() after writing. Specify UTF-8/newline, and assert reread equality when claiming exact bytes, before writing a receipt. Preserve mismatched original Windows LF/CRLF receipts and bind their actual raw hashes; do not replay unchanged tests to hide a receipt-format defect.

- RouterOS continuation rendering preserves the original quoted regex escaping as literal bytes, checked automatically against the source before release. Do not name local variables after built-in properties (for example env); use task-specific names and one declaration followed by assignments. Preserve rejected drafts; a source-review defect is not evidence of the cause of a separate operator error.

(86) Failure diagnostics freeze bounded primitive DATA on the original raising frame/thread before unwind. Derive and assert guard/raise AST and bytecode positions, then match original code/frame/offset/error after Future transfer; do not require the receiving thread or reconstruct Clock/root/readiness. UNKNOWN facts never identify a failed clause.

(87) Prepared owned directories and container extraction roots are separate contracts. Before releasing RouterOS add commands, validate that every extraction root is a unique absent leaf beneath its retained parent, with explicit before-effect absence guards. Bind later exact-root/rollback consumers to that same path. Keep original ownership capsules and failed kit pins; never repair an existing-root refusal by deleting prepared parents or silently replacing accepted artifacts.

- Dependency-repair tooling is qualified on its own exact source and complete tool-derived affected scope before it generates replacement dependency evidence. Do not require a known failing product dependency regression to pass before resolving its approved repair. Preserve that regression and run it with the repaired dependency before product acceptance. A narrowed tool carrier must prove every runtime input unchanged, keep all other parent source entries exact, retain current pre-gate/receipt/review guards and bind any deployment helper to the honestly qualified head; no diagnostic-to-qualified promotion.

- A workflow that extracts and executes helper functions from another file pins the complete loaded source bytes BEFORE parsing or execution and rechecks that source after the operation. Pinning the invoked gate alone does not cover a separately loaded capture helper. Bind an expected saved snapshot to its original qualified receipt hash before comparing it; preserve any pre-execution review finding and original helper bytes.


- Coordination event times come from the actual UTC clock or verified Git/receipt metadata, never an estimated future time. A prepared handover is not an executed transfer: keep current ownership until the owner posts the explicit execution marker in the current HANDOFF, and recheck new messages before dispatching a formerly reserved check. Preserve and correct premature claims; do not reset valid source work or duplicate a newly started run.

- Lifecycle tests obey the original nonzero-yield rule even for a fixed small cancellation loop. Before the first expensive pre-gate, inspect new loop waits with its literal/async-loop guards as well as Ruff; keep cancellation counts and assertions unchanged when fixing a refused zero-delay yield. A static refusal is not an observed target-hardware starvation result. Include shared settling helpers in that literal inventory; a helper outside the test body is still covered, and Ruff/Mypy success never substitutes for the original loop guard.

(88) A post-FULL source value is authenticated by its defining capture callback and every consumed graph/property/slot operand BEFORE a getter or dispatch, not by exact result type/publication id alone. Retain the original callback and authenticate the existing closed helper alias/census; a mutable cast/selector must not transform its return. Supplier refusal preserves original committed accounting and the exact source error; it never makes the FULL a rollback. Keep genuine donor0/refusal/restoration controls and physical retirement separate from source acceptance.

(89) A truly unchanged expiry is recognized by the SAME original pure transition over the actual owned ledger and corrected time before issuing asynchronous Writer work. It returns no state, receipt, source or grant and retains every counted reservation. Keep the existing changed-transition issuance/FULL/currentness/physical-accounting guards intact; prove no native work, unchanged physical census and continued genuine owner use. A caller no-op flag or unknown outcome never replaces that calculation.

(90) A strict pre-write Root refusal for an authentic DECISION may produce only the existing typed Stale DATA through the original owned Writer with no transaction/FULL/receipt, after rechecking the same financial/head/Clock identities and original Task/horizon. Authenticate the actual Store return before after-return retirement/recollection; a donated Stale, callback or exception never supplies that authority. Keep strict write guards, unknown/post-FULL failures and original budgets intact, with genuine no-effect/current-recollection and donor0/restoration controls.

(91) A causal control must use the exact currently owned producer of its active chain. An initial/bootstrap source may be obsolete, and a field named source can be VenueId DATA rather than a producer object. Follow the real owner/controller/hub identity and original supported callback before asserting metadata drift; never expand an unadopted product capability to satisfy the test. Preserve the first exact subject error through joined-task and fixture cleanup, retaining secondary failures separately.

2026-11-13 R6 QUERY proof boundaries: Current boot comes from the original registered records/engine and owner; a runtime kernel observation is only an additional join. Classify unavailable/horizon/not-found outcomes at their exact producer boundaries, with None distinct from an issued result. ENTERED begins inside the actual Writer body, BODY_DONE ends it, ROLLED_BACK needs a successful original rollback, COMMITTED needs original transaction-context return and RECEIPT needs actual registered receipt; later sync/source failure never fabricates rollback. Qualify T0/F0 before incremental replay; preserve budgeted full fallback and invalidation. QUERY evidence always requires its canonical Q13 origin and served/audit/replay joins, including omitted or substituted origin variants. Recheck freshness after awaited census and retain UNKNOWN reservation debt before terminal DATA. A stage terminal supplies neither completion, S9 recovery nor ACTIVE authority.

2026-11-13 inherited-method donor controls and text writers: To restore an inherited instance method, preserve original own-namespace absence with a mapping patch or exact deletion; getattr returns a bound method and setattr/undo can leave an own shadow even when the original had none. Prove absence before and after, preserve the actual donor/refusal payload and keep the production shadow guard strict. For tracked text, .gitattributes requires LF in both Git and working tree: Windows Path.write_text needs explicit newline handling, or write explicit UTF8 bytes. Preserve the original raw bytes before correcting CRLF and use a fresh compare-before-write on shared HANDOFF; Git normalization alone does not fix physical pinned text or another assistant's marker checks.

2026-11-14 portal import and declaring-property lessons: Keep package ownership plan literals when replacing __init__ documentation. Module import must not run a validation statement or a policy donor; qualify immutable fallback response bytes against the original declaring policy in the real owner constructor before fields/native effects, retain those original operands after drift, and preserve existing refusal/healthy controls. This records the HTTP72c repair after its original commit, not same-fix-commit credit; original NORMAL66 RED and the failed/new/affected8 receipt remain separate. A consumed property needs the original declaring descriptor, fget object and CodeType checked BEFORE getter execution; the same class or returned Clock identity cannot prove its producer. Clock repair source is currently under independent review; no runtime result is claimed by this rule.

2026-11-17 Core fixture and retained-absence lessons: An async fixture opens and closes a real synchronous Core/Store context through retained off-loop work. Observer cancellation must drain the same worker and close the same manager once before propagation; keep the original Store off-loop guard, assertions, DATA and functional budgets. This fixture lesson follows the already-recorded fix75c8f6b4b6; it is not retroactive same-fix-commit credit. A binding census and its validation use the SAME missing-value sentinel: absence is distinct from an explicit None or donated global. Fix a mismatched default, never remove the protected name, learn a new expected value or treat absence as permission. When many cases fail at one shared startup boundary, run one existing healthy control after the concrete repair before dispatching the other failed cases; preserve every earlier failure and passing receipt.

- A newly admitted provider canary withdraws only its prior provider/account/model readiness before sending. A successful completion revalidates the SAME original native STATUS receipt identity and the live installation/session/account/model/context/deadline before restoring readiness. Refusing readiness preserves the original budget debit, journaled completion, visible owner errors and pending/future retirement; a retired or replaced receipt never gains a legacy fallback.

- When adding an awaited shutdown component, keep existing owned-task cancellation, await and cleanup in finally so failure of the new component cannot skip original teardown. Check propagation of the original owner error and retirement of genuine owned tasks; Future completion alone proves no process, slot or debit retirement.

- A new typed audit-record producer updates its exact constructor-site registry in the same source delivery. Bind each added site to its actual closed verb/actor/context; preserve existing sole-writer and activation guards. A legitimate new TEST caller is no permission for account activation, a wildcard site or a weakened source scanner.

- Retain the original Clock and entropy owners, defining operations, code and source namespace on open; check them before and after each captured consumption. A substituted owner or operation must be refused before its value affects custody. Native factories separately require the original SystemClock and os.urandom; initial test dependency injection remains DATA, never production authority.

- Source postchecks run on success and failure; latch a changed source independently while preserving the actual caught primary error identity. Pass that actual error explicitly, never infer it from an ambient sys.exception() handler; record a secondary source failure with a fixed nonsecret note. Missing required defining operations use an exact lookup sentinel and typed refusal, not broad AttributeError suppression.

- Resolve instance storage against the original instance during static introspection. Looking up __dict__ on its class can select the metaclass descriptor for a supported slotted collaborator. Treat genuine absent instance storage as absent, preserve owner/method/code guards, and test both ordinary and slotted original collaborators before interpreting a normalized open refusal.

- A native Unix listener owns separate socket-FD and pathname identities. Own every accepted descriptor before awaiting, check the actual kernel peer before decoding, mutation and private replies, and retire only exact owned endpoints/descriptors. Cleanup preserves the original primary; a committed lost reply never authorizes internal replay.

- Local network grants name each actual static finding and pin its real method ownership, endpoint, address family and kernel identity source. Check the positive AST predicate against current source before native tests, then reject altered authority/transport contexts; preserve all previous tests and original scanner/restricted grants.

- Owned cleanup must continue through every peer, path and parent descriptor after any earlier failure. Cancelled-before-entry Tasks cannot supply coroutine-finally cleanup; sweep the original owner map and guarantee original-primary notification even when secondary cleanup fails.

- External-wire negative fixtures for forbidden scalars use independent input encoding. Build the frame before the expected protocol-error scope so only the actual decoder supplies refusal; keep the original scalar payload and oracle unchanged. A fixture serialization failure is not decoder rejection or a product fault. Preserve its original result and qualify only the previously unreached case.

- Native installation fixtures prepare release/catalog DATA before the first ACCEPTED baseline, reuse the original bound owner, and detach synthetic sessions through the original Runtime. Never rebind a second owner, invent native registry membership or replace accepted history to make a fixture pass.

- A partial HTTP metadata prelude grants nothing. Ordinary writes AND CSRF rotation require the original actual current cookie and old valid stored-hash CSRF, then recheck currentness before private completion. Lost raw CSRF uses genuine one-use operator re-pairing; only the required initial code exchange is bootstrap. Pin the actual authority-bearing method/helper definitions and code, reject instance delegate shadows before foreign calls, and keep one redacted refusal event with no replay after an uncertain committed response.

- Private display constructors, reads and codecs validate original native owners and defining operations before invoking getters, and actual model fields before serialization. Expose fixed refusals for known IO or validation failures, preserve unknown primary failures, and keep missing identity observation UNKNOWN; activation generation is no identity-generation substitute.

- Check retained direct constructor and delegate definitions before resolving native getters. Use one explicit known-source-refusal set at constructor, read and failure postcheck boundaries; a secondary expected IO refusal must preserve the original unexpected primary and add only a fixed note.

- Deferred original work observes unfinished original queued Futures and actual original queue or pending-entry retirement. Notify only after original removal and final queue shape; a terminal Future alone retires no native debt. A wake rechecks current facts for an unattempted source and changes no debit, refund, retry, admission or readiness rule.

- During native queue sweeps, never infer idle from the published heap alone. Treat any original queued ID not represented in the actual published heap or pending owner as busy until original publication/retirement; notifications only request fresh checks. Regression controls must interleave genuine other-provider send and original Future wake, then finish original calls/accounting before the idle oracle.

- When adding a durable outcome after a native acceptance branch, preserve the original currentness fence/effect order, reuse the actual recorded completion observation, and latch admission plus bare-rethrow any newly added reference/model/append failure; never infer accepted history from missing verdict or restore readiness on replay.

- Canary timer controls must use the actual Admin verb/key contract: ROLES_SET owns model keys, not MIN_GAP. Set budgets through an already-supported CYCLE_SET path or explicit scoped HUMAN fixture input before owner construction; never widen an admin verb or global fixture default to make setup pass.

- A negative activity/timing control must anchor the actual latest provider activity record (including a later AiCall), so it isolates the timing fence rather than also failing because its source is stale. Original native ACCEPTED_CURRENT plus real invocation/source lineage alone resets canary backoff; old OK/NOT_CHECKED or reconstructed echo does not.

- Validate the original budget clock/ledger while a canary timer is still in the future; a due time must not hide regression, drift or source errors. Propagate the original primary, retain original debt and counted debits, and never turn a no-effect budget view into admission.

- Distinguish unrelated HUMAN UNKNOWN debt from a never-admitted automatic sign-in source. Its first probe may resume only after actual original retirement; UNKNOWN is not an invented automatic failure. This exception covers only absent/UNKNOWN verdicts: an actual joined native HUMAN REJECTED seeds the first15min progression and holds unpaid automatic sign-in work. The implementation must explicitly test the missing native fact before skipping that source; last=None and TEST verb alone also discard a real rejection. A new explicit HUMAN TEST retains its original budgeted authority. Fresh sign-in/account/model/settings never reset or bypass an extant known failure chain; only genuine qualified native ACCEPTED_CURRENT may reset it. Coalesce a later real automatic admission with an unpaid sign-in, without rewriting a HUMAN TEST as that work.

- Runtime sign-in views are per-provider current state and may replace prior sessions. Prove historical sign-in counts with original durable HUMAN SIGNIN_START records and the real SID mint-prefix lineage; never turn a private live-view count into a historical-retention requirement or change product retention to satisfy that oracle.

- A human-approved single dependency bump keeps every other version, wheel hash and closure member fixed. Use the native resolver's explicit single-pin selection and declared wheel hash; do not fabricate an architecture report or revive the withdrawn emulated ARM lock command. Standalone SafeBox lock copies retain their original four pins and bytes unless separately authorized. Schema inspection precedes reading dependency-manifest rows: `locks` values are lists of package rows, not mappings by name.

- Matching provenance from two producers is insufficient: validate its exact schema and bind the declared target/version/hash to actual generated rows before any write, and validate the same binding on later manifest reads. Two identical malformed or false claims must fail closed while legacy manifests with no optional declaration retain their original behavior.

HTTP resource-causality baseline (2026-11-10): unclosed socket/StreamWriter warnings do not establish a transport defect. Trace the locked client/backend ownership handoff and test a genuine local connection with original cancellation/deadline/close first. Snapshot exact owned transport closing and peer EOF BEFORE any test-owned fallback cleanup; preserve that failure even if finally retires its exact handle. Never use GC, warning filters, forged completion or idle counters alone as physical close proof; a library handoff inference is not the historical PAPER failure cause. A winning-backend cancellation regression must observe both exact ClosedResourceError and bounded real peer EOF BEFORE corrective cleanup, even when the first oracle will fail. Keep actual peer TIMEOUT distinct from EOF; after fallback prove only owned socket retirement, and preserve the original assertion if cleanup also fails. Cancellation must occur after the original backend produced its socket but before its internal task-group ownership handoff; do not replace dependency code or infer the historical PAPER cause.

- Every snapshot or generic file-copy loop must apply the shared secret-name refusal to the relative string BEFORE constructing a file Path, stat/lstat, read or hash, including bootstrap.toml. Prune the existing secret-directory names before descent. Git tracking or a passing suite does not qualify privacy exclusion; prove the early boundary with synthetic no-filesystem sentinels and preserve prior unqualified runs.

- Gate failure evidence must survive termination before pytest_sessionfinish. Flush each existing bounded failure row through the original output stream when the collection/test report arrives, temporarily suspending capture only for that emission. Use a distinct non-final progress marker; preserve the final report schema and strict missing-report/nonzero verdict. Prove this with an actual subprocess aborted before sessionfinish under active fd/sys capture, plus disabled-plugin and passing silence; a progress row is never acceptance.

- Native image derivation is an explicit governed operation, never a pytest fixture, private SSH command or host-side builder. Bind its fixed parent archive and source to the original frozen runner pack, hold nofollow/nonblocking descriptor identities before and after, create only a fresh run-derived sibling directory, and keep the SAME outer physical deadline active through child retirement and parent validation. Preserve failed output as HOLD; a library DATA receipt alone is not release or cleanup authority. Keep source-custody imports bytecode-free, and enumerate output entries through the held directory FD with an exact finite name set and the same live timer; do not replace this with an unbounded path walk. A successful native operation must retire non-timer resources before the terminal decision on the SAME timer, then close that timer once; never publish a report built before cleanup as proof of cleanup. Preserve an active original failure if cleanup also fails, expose cleanup debt, and never retry ambiguous numeric FD closes. Output-custody controls exercise real held bytes/receipt/identity joins; synthetic grammar records do not supply that evidence.

## 5. Before you stop (or when a usage limit is near)

Commit what is finished, update the board and the "Now" section of `docs/HANDOFF.md`, and run
`sync`. Uncommitted work is still saved as a `sync-wip` snapshot, but a commit is clearer.

## Mandatory external-component phase-exit checklist (user 2026-11-08)

COMPONENT-PHASE-EXIT-20261108: before claiming a phase complete or merging/releasing its whole-phase acceptance, close every (phase,project,scope) obligation from the existing17-project allocation. Require owner/task, pinned upstream/license, measured gap/baseline, concrete useful adopted/reference deliverable and consumed path/control, exact source identity, appropriate acceptance/review/merge/release evidence and disposition in existing phase evidence/HANDOFF. Reading/downloading/planning is not completed benefit. Future-phase scope does not block earlier phases; reuse valid evidence without replay. Unmeasured, license-pending or unfinished obligations stay OPEN/BLOCKING; no silent omission or claim of integration for rejected items. See the binding readme-answers decision for reviewed NOT_SELECTED and scope-amendment rules. No new full frameworks, risk/tool privileges, phase1-4 reopening or gate waiver is implied.

Recheck the retained source and its defining operations at each actual fact consumption: a constructor-only fence does not protect a later dynamic callback lookup. A refusal-only read guard carries no health, approval or new authority.

When reusing a checked command packet, locate its literal -- argument separator; never infer selector positions from a fixed argv offset. Validate the resulting selectors before any mutation or run.

Validate all required shared-document edit anchors before the first write; an older task branch can contain a rule absent from canonical main. Append only the missing rule while preserving current shared edits.

When a hostile test replaces an inherited method on a real instance, patch its raw namespace and restore its exact prior keys/value identities. pytest setattr can restore an inherited bound method as a new instance shadow; a correct lifetime guard must still reject that shadow. Preserve the refused callback and healthy-restoration oracles.

For a shared-document table edit, anchor inside the named section first. A repeated Markdown column delimiter is not a unique work-board anchor; verify the final row is in that section before commit.

- Before a native dispatch, validate both literal selectors and every CLI option against the frozen runner allowlist. router-pytest accepts -k/-m/-x/-q/-v, not -s; use a test-local capture fixture for bounded nonsecret diagnostic output when needed. A clean source receipt with exit2/no strict report is a pre-run rejection, never a passing test. Read the actual producer receipt schema before validation (for example returncode versus exit); validate its source identities and log/tool hashes explicitly rather than assuming another wrapper format. Preserve it and retry only the unrun subject with supported arguments.

Defining-origin metadata placement: check the actual architecture forbidden and indirect-import contracts before proposing a lower producer. A local EOF import or dynamic lookup is still a dependency. Two fixed own-package metadata completions may use the existing package owner; never import a forbidden higher Core package, hide that edge in sys.modules, or relax the architecture rule. A preflight refusal before source edits stays recorded and the invalid proposal is explicitly superseded.

RouteB original-owner cleanup (2026-11-10): compare each late-created name to the SAME Root-accepted original O6 capture before the first unlink; a parent inode and current shape do not authenticate its child. Staged transfer requires original01/tar identity/hash and explicit Root-accepted final additions, never silent rebasing. Observe only fixed opaque Root-directory identities, never recursively adopt image contents. Keep actual physical cleanup debt and strict final absence.

A probe child wait result is not a container exit. Preserve the entire original producer and its actual waitrc; require separate exact stdout/stderr framing and complete unique/count-bound log windows. Calculate changed tool pins from actual bytes, not from the old advertised value. Check each dependent command's exit/workdir before continuing. DATA fixtures and parser returns never establish native, Root initialization, readiness or phase acceptance.

When independent ownership joins report the same refused path, canonicalize only their final name aggregate as sorted unique names. Preserve every original join/call/order and zero-effect refusal; do not disable a validator or weaken the exact hostile test to hide duplicated diagnostics. Retain the actual RED and qualify the failed/changed scope only.

RouteB staged/frame test repair (2026-11-10): synthetic final transfers require the original parsed accepted-transfer DATA on the proper transition; a no-ACK fixture must retain exact ownership refusal and missing acceptance. Hostile log mutations must change exactly the original intended payload inside its unique complete frame, updating only the actual emitted line count for insertion. Never let empty-window mutation or a framing rejection stand in for the intended semantic guard. UTF8 is explicit even for ASCII-only fixture bytes. A forked functional daemon inherits the test runner descriptors: measure actual scalar soft/hard/open count and preserve owned stdout/stderr before attributing FD_HEADROOM; never relax selftest/limits or repin unreached state.

FD measurement visibility (2026-11-10): a successful test hiding its returned child diagnostic has not supplied observed scalar values. Render only the exact typed bounded scalar record and use the existing passed-output reporting option for the focused diagnostic. Reproduce fork inheritance with explicitly test-owned descriptors and close only those in finally; no ambient descriptor closure, FD-headroom waiver, limit change or historical-cause claim from a fresh low-pressure pass.

Clean-exec functional custody (2026-11-10): isolate a forked daemon test through the EXISTING bounded own-session exec runner, not by closing ambient parent descriptors or changing product headroom. Reverify the SAME existing held records/vault/SQLite with original producers and matching inode/mode/binding before bootstrap; never serialize a live BoundState/key or initialize a substitute state. Preserve original first-status/socket/exit/cleanup/state assertions and deadlines; owned-pressure success and same-byte inode replacement refusal must exercise the original path.

Vault snapshot assumptions (2026-11-10): do not impose a blanket single-link rule on original FileVault primary/previous files: its authenticated canonical backup producer intentionally hard-links them. For exactly those files capture the ACTUAL full stat including nlink and require unchanged images before/after original vault/backup verification; do not guess a fixed link count, relax held-record/lock/SQLite rules or change product backup policy.

## Historical superseded wording retained during main integration (2026-11-10)

The current canonical amendments above govern. These exact old baseline excerpts are history only, not active instructions or exceptions:

```text
  sha256 pin of a changed file, the affected-test list, and (lesson 41) no async scope in any test file reaching asyncio.run/run_until_complete through its helpers. A full gate started without both is a process
```

- A lifecycle dependency change can remove legitimate SQLite WAL sidecars at graceful close. Before repinning state-name DATA, join the exact current source owners and observation phase (live versus stopped), the real graceful exit and the operator census order; keep one exact measured set and unknown-name refusal, never optional-name widening. Change native-table AST companion pins only through the original algorithm with an inverse proving unrelated functions/assertions held. Keep test-only control modules definitions-only by using an existing plain literal assignment whose inferred types pass strict Mypy when the strict AST contract forbids annotated assignments; do not relax that oracle.

Current-image DATA rebind (2026-11-10): derive the run R8/bytes and exact record-format tag from the actual reviewed build record/static census, then map each existing literal by its original function/fixture owner. Never globally replace an old image token or broaden accepted formats. Recompute the native AST companion with the original algorithm and prove a literal-only whole-module inverse/all135 assertions/cleanup/timers/state pins unchanged. Keep synthetic test full hashes visibly synthetic; actual full tar SHA is bound by real record/census/KIT only. A later non-delivered control/test/docs commit is not the image payload HEAD: prove the actual selected image input Git blobs unchanged, retain the built source HEAD/context/wheel/source.json, and do not rebuild merely to make HEAD strings equal. Actual U0/U1 identities/getters/modes/carrier/log/ACK/window remain separate HOLD prerequisites.

- SI9 metadata-only image derivatives preserve the original general image and CMD oracle. Refuse inherited ONBUILD before any builder effect; bind the parent archive/config/ordered compressed layers through the original strict readers, then require exactly NONE and one empty history entry with every other runtime field unchanged. Unmeasured Windows OCI context support remains unqualified. New controls import defining helper modules explicitly, not incidental re-exports; preserve static failures before fixing those imports.

- Handoff timestamps use the actual measured UTC time; do not estimate or project the clock while writing progress. A docs-only timestamp correction preserves the frozen source and runtime status.

- A successor image builder carries the original source, platform, fresh-output, input-stability and free-space preconditions explicitly. Retain the original SI9 5 GiB threshold before materialization; output-equivalence checks alone do not replace resource preconditions. A missing inherited guard supersedes the source-only freeze until repaired and requalified.

- Selector preflight counts literal parameter List/Tuple AST elements without evaluating their values. Arithmetic constants such as 5 * 1024**3 are valid test data but not ast.literal_eval inputs. Preserve a failed preparation and keep runtime UNRUN; do not rewrite valid controls merely to satisfy a faulty counter.

- Owned subprocess bounds are physical: cap stdout/stderr during collection, assign the original child to its supported owner before releasing argv, and retire owned descendants plus pipe EOF under one cleanup budget. Windows subprocess.run capture/timeout is not that proof; do not infer Docker daemon cancellation from CLI retirement. Open image export exclusively and retain its no-follow sink FD through verification; never pass an unheld output pathname to a child. Check changed Windows lifecycle branches with Windows-platform typing as well as Linux typing, then genuine frozen synthetic controls.

- Generated Python source on Windows uses explicit UTF-8 and newline="\n" before the format/source freeze. A later default-newline rewrite invalidates that formatting proof even if the AST is unchanged.

- Windows final write timestamps are captured after writer closure. Preserve the original sink file identity through generation and all oracles, then join read-only metadata to that exact identity and verified bytes; never adopt a fresh pathname or reopen it for output.

- Focused control commands retain the project pytest addopts, strict configuration/markers, import mode, warning policy and default exclusions. Never clear addopts to obtain a smaller invocation. Preflight proposed argv against the original pyproject configuration before release; a caught proposal error is UNRUN, not an executed waiver.

- Protected-NAME evidence boundary (2026-11-10): before any generic tracked-file physical inventory, apply the current explicitly protected NAME table BEFORE path construction, stat, read or hash. Record only its original Git/index OID and UNREAD_UNQUALIFIED for future runs; never borrow an earlier derived content hash as acceptance. Enforce separate index/physical counts and a no-filesystem sentinel proving the protected branch returns first. Preserve an actual historical read/hash truthfully; withdraw its physical acceptance credit without relabelling it never-read. Identity Git probes always retain GIT_OPTIONAL_LOCKS=0.

- Native receipt consumers must join the actual inner report to the host summary before interpreting cleanup: inner complete/run/steps are not host cleanup facts. Check actual host removed and matching run basename/steps; never assume the raw report shares the enriched summary schema.

- A diagnostic must not add default/underscore parameters to a pytest test function: configured PT019/PT028 reject them. Keep the original test signature, reuse existing observation controls through scoped test-only DATA restored in finally, and preserve actual masks/overhead classification. Never waive the lint to run it.

- Operator-kit prose image identity must derive from the pinned build record tag, not a copied prior tag. Before releasing a bundle, assert README tag equals both stage manifests and the actual record; a metadata-only correction reuses unchanged RSC/source tests but regenerates and binds manifest/ZIP hashes.

- RouterOS operator preflight must use allowlisted property getters: broad container detail can emit env-current values even when no env command is requested. Inspect actual get completions and measure type/value before rendering state predicates; RouterOS7.25 here rejects status and represents the inactive stopped flag as nil. Never infer STOPPED or health success from a missing flag/empty field, and never impose container-ID grammar on opaque file IDs. Preserve failed getter evidence and require actual stopped-role U1 observation.

- RouterOS command text containing quotes or dollar variables must be authored in a standalone UTF-8 workflow/data file, never nested inside PowerShell inline Python. Compile the workflow before running it and preserve parse failures; a parser error is not an executed router action.

- A no-environment-output guard distinguishes broad container detail from an exact no-detail census. Preserve a correctly generated bundle when a validation guard itself fails; correct the narrow guard and verify the same immutable bytes rather than regenerate completed output.

- Inline Python subprocess fixture strings are not type-checked as executable code by Mypy. Before their first run, compile them and validate concrete method owners, method names and keyword arguments against the actual Source AST; a similarly named issuer from another boundary does not share its API.

- A capability observation on an image that lacks the tested feature does not qualify adoption of that feature from a different image. Join actual carrier/config identity to target config; when only created-stopped target rows can measure inherited defaults, require those original U1 fields before any start. Never replace an unmeasured healthcheck with a guessed disable or always-healthy command.

- On Windows, an evidence archival target can exceed MAX_PATH even when its parent exists. Validate canonical workspace containment before extended-path IO, reject symlinks/unknown partial entries, and resume only byte-identical expected artifacts. Preserve the failed archive attempt; never rerun an already terminal test to repair copying or treat an unreadable path as an empty/complete inventory.

- Workflow preparation metadata must bind its own input values in the builder process, not only inside a generated child script. A script generator can compile successfully while its final evidence writer raises NameError. Finish and verify the complete preparation result before dependent dispatch; when orchestrating tool calls, inspect the returned exit code and stop on nonzero. Preserve any partial preparation and exact already-started governed run instead of replaying it.

- When patching shared text, detect its actual newline convention and assert the exact anchor before writing; never assume Windows files are CRLF. Preserve bytes when an anchor precondition refuses.

- Text reads in generated or embedded test programs obey the same UTF-8 rule as product files, including ASCII-only /proc text. Check them with the existing encoding tripwire before qualification; binary protocol decoding remains a separate contract.

- A multi-code risk refusal is not a measured causal clause. Observe finite primitive values at the original hash/Code-bound gate frame before unwind; never infer freshness from an empty public-gap list or recapture a newer hub/Clock value. Use original-Code local monitoring with zero global mask and exact tool retirement; keep the accepted verdict, dry-run, credential boundary and hub-retirement assertions unchanged. Diagnostic output cannot qualify the refusal as fixed. A captured child diagnostic must remain visible on success as well as failure; forward only its bounded public marker after the original return-code assertion, and account for pytest capture: use a typed capsys.disabled() context around that one probe invocation so successful output reaches the actual gate log. Keep shared capture flags/wrappers unchanged, and do not claim an emitted-but-captured line is retained evidence.

- Linux model carriers must adapt Windows-only fixture roots explicitly without changing the operational receiver. Keep immutable historical helper source as hash-pinned DATA when its original untyped code is not governed as a strict module; use a strict typed wrapper and the original control bodies, with no lint/type exclusions or suppressed outcomes. Prove all original control method AST and helper bytes, disclose every model-only path substitution, and never call untyped DATA strict-Mypy-qualified or model evidence operational qualification. Product tests/probes run only on Linux (NO-WINDOWS-TESTS-20261112); a Linux-only assertion refuses before fixture imports instead of skipping. Verify authorization against the actual immutable claim text and exact path set, not an assumed wording or a hash that the note never contained.

- Pytest collection sees imported module names as well as locally defined tests. Import non-test unittest support classes under private aliases so Test-prefixed bindings cannot be collected accidentally. Keep strict collection warnings enabled; a static pass does not validate collection. Preserve the original failed collection and passing scope, prove alias-only source equivalence, and rerun only the changed module under the declared Linux runner.

Frozen public helper DATA must be written as exact bytes (or explicit LF) and hashed from the bytes actually stored; Windows text newline conversion can invalidate an otherwise correct source projection. After a no-copy deployment failure, preserve the original intent/release/results and bind a separately named attempt to the repaired original CLI, fresh preflight and unchanged directory/file ownership. Never reset the consumed attempt marker or repin an old runtime receipt as a new run.

- For deep Windows evidence, use extended paths for Python file I/O but ordinary absolute paths with core.longpaths=true for Git merge-file. Preserve failed path-adaptation attempts before repair.

- For source-union custody, compare imports by their actual module, level, name and alias bindings as well as method AST and whole-byte inverse; formatter grouping of ImportFrom nodes is not removed import authority.

- A native metadata derivative preserves every original config value including created/history except its explicitly selected field, then recomputes the real content-addressed graph. Never claim BuildKit history or Docker inspection for a Python transform. Snapshot source hashes are DATA tied by the original governed transport, not a replacement Git or permission authority. Native workflow deadlines use an owned Timer/Event with cancellation and join; do not add a banned raw-clock API or a Windows qualification prerequisite.

- A file-shape refusal must not block before it can inspect the descriptor: preserve original Linux O_NONBLOCK on nofollow input opens, then reject FIFOs/devices with the original fstat. A successful bounded operation rechecks the SAME expiry Event after the original Timer is physically cancelled/joined; late expiry cannot become success, and original body/cleanup failures must still propagate. Causal controls use actual FIFO/syscall and actual Timer lifetimes, not substituted results.

- Temporary parallel worktrees must not multiply Git fsmonitor daemons without a measured resource budget. Keep canonical CRYPTO core.fsmonitor=false, including new worktrees; do not re-enable overrides automatically. Repair only registered worktrees whose verified common Git directory belongs to this repository, preserving original values and before/effect/after receipts. Use Git own status/stop only for a verified running daemon and verify absence; an already absent daemon needs no stop. Keep timeout exit UNKNOWN even if a later same-owner postcheck verifies current absence. Never use PID killing, deletions, index resets or sync-lock overrides. Resource pressure is not proof of a product failure cause.

- When rebinding an operational preparation, validate all nested current result/receipt retrieval paths against the same actual carrier and label, not just argv and source head. Preserve stale unexecuted preparation and repair only the mismatched paths and dependent pins; metadata correction does not require replaying unchanged product tests.


2026-11-13 branch handoff rows: Inspect the task branch work board independently of canonical main before preparing an edit. A row present on main may be absent on an older task branch. Insert one current row at the measured board anchor when absent; replace exactly one when present. A failed preparation must preserve its immutable files and resume by byte equality, never overwrite or imply a runtime launch.


2026-11-13 native maintenance capture: A capture or after-operation source-pin failure must not mask the original operation outcome or prevent the terminal result record. Preserve the original exception type and report capture/pin failures separately, mark HOLD, and never promote partial native observations into successful deployment. Bind each released orchestration driver to its own final file bytes before and after execution.

PR prose newline custody (2026-11-14): normalize API-provided CRLF prose to LF before serialization, then write exact UTF-8 bytes for --body-file. Windows text-mode writing can turn an existing CRLF into CRCRLF. Preserve the first raw mismatch/refusal and stop dependent commits until exact normalized read-back succeeds; never treat a body serialization error as product or phase acceptance.

Literal selector preparation (2026-11-14): validate every supplied parameter ID against the actual runner support before creating its label/worktree; a function-name AST match alone is insufficient. When every parameter of a function is in the original failed report, a grouped function selector is allowed only after frozen literal decorator expansion proves exactly the same failed case set; retain partially failed functions as exact IDs. Preserve pre-dispatch refusals as preparation evidence with zero test execution, then correct only selector metadata without replaying passed cases or changing product/test bodies.

- CLI artifact staging cleanup (Phase7, 2026-11-17): record the bounded creation obligation before fallible identity reads; an unknown inode stays explicit debt and is never blindly deleted. Across atomic rename, reconcile the same recorded inode under stage/final names before cleanup. Preserve the original failure through file/directory/lock/root retirement, attempt every owned close once, and emit no successful CLI result before retirement resolves; closed fixed-field HOLD/UNKNOWN carries remaining cleanup or durability uncertainty. Tests exercise the actual overridden read/write/lock paths and post-syscall failure boundaries.

- Independent test oracles (Phase8, 2026-11-17): never derive a fixture, expected row or boundary from the subject constant/function it guards without an independent literal or recomputation and an executed biting control. The shared pre-gate now checks added direct constant/private-size uses through its source-pinned AST helper; explicit enum identity uses are distinct from serialized values. Only reachable collected pins count. This narrow static check supplements integrated review and runtime tests; it does not prove dynamic purity or phase acceptance.

- A static oracle guard must distinguish an actual invocation input from an expected result. Any finite exception binds the exact producer, independent consuming controls, import reference and AST site; a path/name-only or generic control-flow exemption is insufficient. Preserve the refusal and make a changed producer/consumer lose that proof.

- Before granting exact architecture vocabulary, derive occurrence counts and owning AST contexts from the FINAL corrected frozen source. A historical snapshot's count does not qualify added current-policy calls; retain its refusal, exact row identities, scanner semantics and context-expansion controls.

- A pinned closed declaration includes its complete class header and the actual defining import: decorators, keywords and type parameters stay empty, import level/module/name/alias are exact, and wildcard or duplicate binders refuse. Independent binder controls remain separate when needed to satisfy existing complexity limits; no lint/scanner waiver.

- A deterministic current-status operation ID consumes exact frozen metadata DATA, revalidating every strict native primitive at hash consumption even after construction. The value object and matching ID grant no STATUS, current receipt, Root, execution or trigger authority. Keep each paired codec/version separate and old validators exact. Any changed SafeBox file and newly added SafeBox test move with their exact FILE hash rows in the same ordinary source commit; preserve other row kinds, order, PIN bindings and lock values.

- Git porcelain status is a fixed-column record: preserve its leading spaces and split raw lines before reading the path. Trim scalar hashes only, never the complete status output. A parsing/ownership refusal stops before staging; preserve the raw observation and verify the empty index before correcting the orchestration.

- When adding an owned asynchronous shutdown stage, preserve the first original failure through every new cleanup stage and retain secondary failures as causes while all original cleanup still executes. A flag-only begin_close must remain nonthrowing; awaited cleanup may fail. Qualify primary plus secondary failure together; extracting a helper or a passing formatter does not prove error precedence.

- When a shared native container gains a new closed family, a boolean validation helper does not narrow its callers statically. Before old-only fields or calls, require the exact original native class explicitly; retain the original pointer/provenance fence and qualify a genuine new producer plus the original old path. Never cast a new family into the old shape or invent a SID to satisfy the consumer.

- When a retained native entrypoint dispatches through replaceable owner/helper methods, include those defining methods in the same identity capsule. An unchanged public entrypoint does not qualify its dynamic selectors; test substituted helpers with zero native calls and restoration with the actual original path.

- A recovery method is not a recovery path until the real production factory/startup invokes it under its original exclusive owner. Qualify retained genuine files through that factory/restart path; direct manual recovery calls alone do not prove startup wiring.
- An authenticated explicit denial is separate from an unavailable or malformed transport. A deny-only disposition grants no work and proves no cleanup; only the original native terminal/EOF/owned cleanup may justify debt retirement. Never infer revocation from generic EOF or rewrite a native terminal to fabricate cancellation.

- Effective-scope pins must name the authoritative current amendment bytes and the task checkout's actual inherited bytes separately. On mismatch, preserve both and qualify the exact Git/source delta before reconciling the same path; never strip text or repin a hash merely to satisfy a preflight.

2026-11-13 IMAGE identity-pin propagation: a reviewed helper's changed whole-file identity must reach every actual consumer pin, including test pins of the policy that pins that helper, in the same delivery. Trace and compute that finite transitive hash chain before editing; preserve original bytes and prove only the declared identity literals changed. Existing pre-gate stale-pin guards remain authoritative. This never changes a frozen file's kind/binding, policy logic, permissions, limits or assertions, and grants no native/deployment acceptance.

2026-11-13 native fixture basenames: before first healthy integration execution, validate concrete constructor literals against their defining source contract. Synthetic fixture path labels keep required production basenames. Correct fixture-only contract errors without weakening guards, preserve original actual results, and rerun only failed/unexecuted/concretely affected scope.

- A private reader's captured class methods do not rule out instance shadows: validate every actual consumed instance delegate statically before bound lookup, including staticmethod handling. Direct module-owned field helpers use code and selected namespace anchors declared by their producer at module initialization; capturing whatever code is present at binding is not original-source proof. Test pre-constructor/binding and post-binding code changes, preserve actual outcome/currentness/accounting before zero-foreign-call oracles, and restore exact source before the genuine read. This is a finite declared surface, never an all-heap guarantee.

- A finite capability's AST guard must bind actual control flow and consumed values, not merely find the original statements somewhere. Keep the fail-closed predicate complete, prove the private request/frame has one defining assignment and no later rebinding, and require awaited cleanup in the actual failure handler. Exercise direct guard neutralization, frame replacement and dropped-await mutants through the same original scanner and context predicate; static callbacks are not whole-gate or native-UID acceptance.

- Negative HUMAN fixtures follow the actual Admin account prerequisites: an inactive account may lawfully refuse provider enable, and that is a joint-prerequisite control rather than an isolated activation proof. Restore an originally absent instance-method key through the original namespace mapping, not a bound-method setattr undo. Read a genuine automatic job from its actual automatic owner, keeping manual HUMAN TEST ownership separate; preserve the original command payloads and accounting assertions.

2026-11-13 pipe-reader fixture cleanup: retire only the original untransferred stdin writer before awaiting its reader peer; the reader closes its own descriptor. Preserve the first subject failure through secondary cleanup and always join retained tasks. Fixture-induced EOF never proves native helper completion or clears production debt; prove this with a real-pipe control and keep original timeouts/assertions.

2026-11-13 failure-only fixture observability: preserve the exact first failure and capture only bounded task state, structural frames and closed labels before cleanup changes the evidence. Keep exception text, locals and raw private requests out of observations. An observer runs after failure and cannot be credited as its cure; retain the original timeouts, assertions and actual failed receipts.

- A negative native-cleanup fixture must reach an actual grant/session before its HOLD oracle. Keep the original preflight frame budget when shortening only a later cleanup fault: one shared frame setting may cover genuine source checks before the target exists. Preserve the cleanup bound and all product limits, add explicit subject-reach witnesses, and retain earlier pre-subject failures as failures rather than relabeling them as successful negative tests.


2026-11-14 actual market observer failures: Observe each native writer mode on the original
WriterConnection.open return, on its owning thread; a particular higher-level query call is not
evidence that every mode ran that query. Preserve real FULL then NORMAL values and close/reader
checks. Python 3.14 Future.result clears its own self before its return profile event: retain the
exact Future and cancellation object at the original call event, correlate them with the genuine
caller at return, clear the retained pair, then inject the one-shot Clock fault. Do not weaken
production currentness, poisoning, deadlines or cleanup to repair an observer.

Resolver target identity lesson (2026-11-13): a qualified derived container image ID is not its registry FROM digest, and a native router configuration hash is not an emulated Docker base. Read the original invocation and before/after target custody before comparing those fields; never change build pins to satisfy a comparison between different identity domains. Test current approved release-policy amendments while retaining historical decisions, exact single-pin scope and the original cooldown.

- When qualifying a protected path by Git metadata only, bind the expected presence or absence to each exact tree before indexing a blob row. A metadata-only OID from a different supplier does not imply that the path exists in main; never probe its physical path to resolve an absent row.


(90) A lock wait is an elapsed budget, not a count of sleeps: every blocking liveness query has its own finite
  timeout, an unknown/failed/timed-out query still means alive, and expiration never authorizes takeover. Without
  host-clock reads, the sync tool owns and retires a Timer/Event; document the final bounded probe overrun rather
  than claiming a hard deadline or FIFO. Tests must expire the budget before/during a query and during the wait,
  keep the original lock intact, preserve zero-wait stale handling, and prove its real Timer is joined on every exit.

- A lock-busy fixture must use a genuinely live different process and the actual holder-liveness contract. The synchronizer deliberately reclaims its own PID as stale; nesting held_lock in the test process cannot prove another process blocks deploy. Preserve the original refusal, unchanged-lock and zero-network oracles, without replacing liveness with a forced boolean.

- Run a task checkout's configured lint from that checkout with its repository-relative paths. Invoking canonical lint against a nested .claude/worktrees/tests path changes per-file configuration matching and cannot qualify that source; preserve the failed preparation and correct only the invocation.




Governed test deployment selection (2026-11-10): a test fixture destination does not justify ad-hoc SCP, changing the production manifest, or bypassing a live sync lock. Select an optional deploy manifest per invocation only inside the original canonical checkout's .cache/sync-router; reject unsafe lexical spelling before filesystem inspection, reject every symlink or junction in the selected chain from canonical .cache through sync-router to the target (including internal links), and retain resolved folder/file containment before reading JSON. This explicit selector policy does not alter the legacy defaultNone loader. Keep the original manifest schema, local tests before copying, self-check/rollback/restart, SSH-agent transport and lock. The selection must not persist into default sync/watch/inventory or restore a linked worktree's own cache. A new selector is development plumbing, not runtime/Root/RouterOS permission; actual deployment still requires the original authorized operation and lock.

Deployment IO on Windows: a successful extended-path asset proof does not qualify a separate plain-path deployment reader. After the original src_path lexical and resolved containment checks, use the existing io_path adapter at every local hash, test working-directory and copy working-directory consumer, including inventory comparison. Keep logical manifest names and remote destinations unchanged. Cover both short and deep real local files, child-process cwd and copy reads; retain any no-copy refusal and require a fresh qualified attempt before claiming transfer.

Windows process working directories retain a MAX_PATH constraint even when file IO accepts an extended path. Use only an existing short directory name returned by the native read-only query and verify samefile identity before launching; refuse unavailable, oversized, relative or different-directory answers. Never create aliases, change filesystem settings or global cwd to pass. Exercise an actual child at both the precopy-test and copy boundary; a fake transport file read alone misses CreateProcess failures.


- Native cleanup must establish the original live coordinator session and process birth before fork, then recheck actual session/parent/start metadata around each newly owned pidfd before any signal. A PID, parent PID as a group ID, same UID or missing children list is not cleanup authority. A children-list-only fallback may use current kernel metadata for that original session; total proc loss remains unqualified. Require positive wait and native ECHILD, preserve the original subject failure, and never turn cleanup SIGKILL into natural-death success.
- A lost-birth cleanup control must prove an actual unregistered child exists and is still live before retirement; otherwise pipe EOF can make it pass without exercising the missing ownership path. Keep fault-only inherited descriptors bounded and reap them through genuine ownership. Patch lifecycle blocks by exact structural anchors and compile immediately: an unanchored whitespace replacement can put a signal outside its intended guard. Preserve such preparation failures; they are not runtime evidence.

- When a test file doubles as an isolated -I child script, parent-only test helpers must not introduce tests/package imports into that child before its native subject. Keep the original child route standalone, reuse the existing bounded runner only in its actual parent context, and verify the complete module inverse and dependency edge before a native dispatch. Static checks are not import/runtime evidence.

- A preserved original subprocess call is still part of current gate scope. When it captures pipes, subprocess.run(timeout=...) can hang on a surviving grandchild even if start_new_session=True; use the existing run_bounded own-session runner with the original argv, explicit inherited cwd/env, timeout and UTF-8/result/assertion contract. Record that call as an explicit old-body inverse rather than claiming the complete old function remains literal. A source-only or static pass never replaces the failed current pregate.

- Closed native source couriers (2026-11-14): a metadata guard must supply the actual bytes consumed, not precede a later mutable working-tree read. Seal complete NUL name/mode/type/OID metadata, wire the finite trusted opaque deny set into the ACTUAL loader, union refused-name OIDs before admitting aliases, and load only admitted immutable OIDs before venv-key, pack or artifact reads. Test HEAD/index races and alias-only known-denied OIDs through that real route with zero forbidden content operations; helper-only passes do not qualify the route. Preserve Stage1 failures and source-specific results. A native-purpose fixture keeps the original Root courier/source0700, fixed public read-only source/pack FDs only, closes the controller timer before the UID1000/caps0/NNP1 build, and uses a pre-existing qualified Root-owned /scratch ancestry with no global-base mutation. Root imports/uses only its own independently source/lock/context/bundle-qualified immutable copies, never a mutable tester stage/venv. Only exact qualified native bundle/member leaves receive the original512/128MiB bounds; all other leaves and old purposes retain32MiB, no prefix-wide/caller limit. Keep one180s controller/one2s containment timer, native birth/pidfd/FD+content census and unknown-cleanup HOLD. Declared candidate schema ranges are TEST DATA, never observed facts, version0 or release/phase acceptance. See the matching mistakes-ledger entry; no native run is inferred from source/static/DATA controls.

- A mandatory public input that aliases a trusted denied OID stays UNREAD_UNQUALIFIED: record its name/mode/OID only, separate full metadata/admitted counts, and refuse before blob/build. Do not borrow an old physical SHA or whitelist that alias to make a fixture ready. Preserve the original producer contract and have its source owner qualify a lawful current public input; a static/source pass is not a successful native observation.
