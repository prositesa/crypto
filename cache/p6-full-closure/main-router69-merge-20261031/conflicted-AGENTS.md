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
   For a short Arabic checklist on avoiding coding errors (scope, gates, merge discipline),
   also read `docs/spec/dev-error-protection.md`. It does not replace this file or M§84/M§85.
3. Run `gh pr list --repo prositesa/crypto --state open` (gh is `C:\Program Files\GitHub CLI\gh.exe`
   on the laptop, signed in as prositesa). If a PR is open for your task, fetch its branch,
   continue ON it and push to it.
4. Claim your task on the work board in `docs/HANDOFF.md` (assistant + session + machine name from
   `sync_state.py status`), commit, and sync, BEFORE you start. Never work on a task another
   assistant or machine has claimed; ask the user instead.

## 2. Who owns what (the latest is always in HANDOFF "Now")

- Order (user 2026-10-29: «اول شي خلص ٥ كامل ثم ٦ كامل ثم ٧ كامل ...»): phases are closed one after
  another, each to full closure. Inside the phase being closed, independent slices may run side by
  side with disjoint files. Later phases wait; their branches, PRs and evidence are kept unchanged and
  continued when their turn comes.
- Phase 5: Claude (session 85437152), to full closure (user 2026-10-29).
- Phase 6, then 7, then 8: Codex (session 01a187fc) (user 2026-10-29 for Phase 7; 2026-10-30 for
  Phase 8 and for taking Phase 6 from Kimi: «٦ اول شي اغلقها تماما ثم ٧ اغلقها تماما ثم ٨ اغلاق تام»).
  Codex integrates, gates, releases and deploys Phase 6; parallel slices inside it keep disjoint file
  ownership. Saved Phase 7/8 work is preserved; a check already running may finish and be recorded.
- Kimi Code helps with bounded slices under these owners; its open PRs and its follow-up rows are on
  the HANDOFF board.
- Phases 9-20: the earlier decision that gave Claude phases 5-20 stays in force for every phase not
  named above; their work starts when their turn comes.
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
  queue unfinished work merely because GitHub has no required checks. This does not authorize
  router/LIVE. Record each step in HANDOFF on the PR branch plus a pointer on main. Memory note:
  `project_pr-workflow.md`.

<<<<<<< HEAD

User 2026-10-19, Copilot follow-up: sync invoked from a LINKED WORKTREE must resolve
back to the original shared checkout before choosing cache, memory, branch and state
paths. Publish unfinished worktree edits as WIP as before, but never restore another full
cache or memory into a generated checkout. This does not disable the client application's
worktree creation; assistants must still open/work from the original CRYPTO folder.
Consolidation may retire currently registered Copilot copies of THIS repository only
after complete verified recovery and checking their committed work already exists on
main. Unreadable/too-long paths are a STOP, never an empty or complete inventory.

User clarification, 2026-10-19: this reference is BIDIRECTIONAL. Codex reads and updates
Claude's existing memory; Claude reads and updates those SAME files. GitHub carries the
same shared project state for all assistants. Update existing files IN PLACE, with the
same relative paths and filenames locally and on GitHub (memory uses the existing
sync-state:claude-memory mapping). Do not create Codex/Gemini memory, renamed copies,
replacement handoff files or a second active project directory. Different machines have
separate physical files; continuity requires the existing synchronizer, not assumed shared
RAM or automatic access to another chat's hidden memory. Preserve genuine conflicting
edits before reconciling them; an emergency recovery archive is not an active work copy.

On this laptop its index is
`C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md`.
Read that index and its relevant linked notes at session start, along with HANDOFF and the
decision files above. On another enrolled machine, use the same project's memory restored
by sync (`sync-state:claude-memory/`); do not create a parallel Codex/Gemini memory store.
Update existing relevant notes for durable context; HANDOFF remains the current work board,
and readme-answers records user decisions. Old dated memory status is historical when newer
HANDOFF entries or verified code contradict it.

Before pausing or switching assistants, record completed work, unfinished work, exact next
step, checks/results and blockers in the existing HANDOFF, then sync. Identify claims by
assistant/session as well as machine, because several assistants can share this laptop.
Never take another active session's task or edit its files concurrently. Re-read a shared
file immediately before editing it and preserve other sessions' updates.

Gemini or any browser chat must have access to these files/repository to participate; merely
opening a new chat does not connect its memory. If access is absent, report that limitation
and ask for access to the existing source, rather than claiming automatic continuity.

## 3. Rules while working

- HANDOFF is part of every completed step (user, 2026-10-24): after each meaningful repair,
  terminal check result, review disposition or merge, update the existing `docs/HANDOFF.md`
  current Now, corresponding work-board row and current summary in the SAME commit as the
  work/result it describes; do not defer this until the session ends. Record the actual status,
  source commit and saved evidence, owner, remaining work/blockers and exact next step.
  Replace superseded current-state claims instead of appending a contradictory new status.
  Keep one current Now and one current row per task; mark retained old checkpoints explicitly
  historical, below the current state. Preserve original failures and evidence. Read the latest
  shared file immediately before editing and preserve other sessions' updates. Never infer
  unfinished work from an old historical entry or replay completed checks without a new change,
  failure or concrete concern. Verify GitHub's actual merge result before recording MERGED;
  report bounded component completion separately from full phase acceptance. Do not invent
  different meanings for CLOSED and complete to conceal unfinished work.

- User 2026-10-24: «مو نفس الفرع كل الفروع اشتغل بالتوازي مثل ماكان كلاودي يشتغل».
  Continue multiple independent task branches in parallel, preserving the current PR's unfinished
  work first. This supersedes the earlier no-new-branch/no-new-checkout restriction ONLY for
  claimed parallel tasks. The original CRYPTO remains the coordination, cache and shared-memory
  owner; isolated task worktrees are temporary review copies, never separate project memories.
  Each branch has disjoint ownership, its own HANDOFF claim and review evidence; no concurrent
  edits to the same file, no lost patches, no automatic merge into main, no repeated passed work.

- Claude, Codex and Kimi Code balance the work (user, 2026-10-23: «انت وياه تتوازنون مع بعض كافي هالكلام وحتى هو
  لازم تعلمه هالشي»; Kimi Code added the same day: «حدث الذاكرة وعلمهم انك بتنطلق معهم وانطلق»): all work
  IN PARALLEL on the same project and split the work between them WITHOUT asking the user for hand-overs. Each takes unclaimed tasks from the plans (ROADMAP and the
  phase plans) and claims them on the HANDOFF work board (assistant + session + machine). A claim
  whose owner recorded no progress in HANDOFF for 6 hours may be taken over by updating its row and
  saying so in "Now"; the previous owner then picks other work. Never edit the same files at the
  same time; when both need one file, the later one waits or works on a branch/PR. Before starting,
  read the other assistant's latest "Now" entries and last messages (cross-memory rule below).

- Current closure priority (user, 2026-10-27): close Phases 5 and 6 completely first.
  Preserve later-phase work and existing parallel agents, but assign available capacity to
  the actual prerequisites and producers blocking 5/6 instead of independent expansion.
  Keep each PR to one concrete reviewable goal. Fix actual RED immediately under its owner,
  including Kimi Phase 17; preserve failures and do not replay GREEN without a concrete cause.
  ROOT owns the explicit priority merge queue in HANDOFF. A queued unfinished PR is not
  ready for auto-merge; all existing acceptance/review/verified-merge rules still apply.

- Phase 6 takeover (direct user decision, 2026-10-29): Kimi Code owns the WHOLE Phase 6
  through verified merge, release, CCR2116 deployment and actual router acceptance. This
  replaces Kimi's earlier Phase 17 assignment and is a specific exception to the general
  phase-order/handover rules; Kimi does not resume Phase 5 or Phases 17-20. Claude 85437152
  keeps Phase 5 and his active work, especially PR20/PR41, SI5 and scripts/linux_gate.py.
  Preserve the existing Phase 17 branches, uncommitted work and evidence without repeating
  qualified checks. Coordinate shared producers and test windows in HANDOFF. ARM64,
  container and target acceptance checks run directly on the router, never emulated on the
  laptop; native x86_64 gates remain. Deploy only through scripts/sync_state.py deploy after
  qualification. No new schedules, LIVE, paid calls, quota purchase or secret access.

- Independent review (user, 2026-10-24; readme-answers.md, "Cancel the per-slice
  independent-review blocking rule"): per-slice peer review is NOT a blocking requirement.
  Continue claimed source changes and their meaningful checks without waiting for another
  assistant to review every small delivery or formatting repair. Carry review debt explicitly
  into ONE later integrated batch review of all delivered work before merge. Existing review
  evidence remains reusable. The merge precondition "independent review is closed" refers
  to that batch review. Required authoritative gates, mutation/phase acceptance, exact source
  identity, file ownership and verified merge rules remain in force; this waives none of them.

- Pull requests (user, 2026-10-24, supersedes the 2026-10-23 user-only merge rule):
  work under review still goes to a branch and a GitHub PR into main. When the PR's actual
  scope is complete, independent review is closed and all required authoritative gates are
  GREEN on the source being merged, the responsible assistant merges it without another
  permission question. Resolve dependency order and conflicts first; never treat focused
  passes, mergeable=true or an empty CI list as whole-gate acceptance. Reuse valid evidence;
  do not repeat completed checks without a changed, failed or concretely unresolved scope.
  Preserve shared history with ordinary merge commits, verify the expected PR head at merge,
  and sync the merged result to the canonical checkout and existing shared memory. Close
  superseded PRs only after their complete changes are proven included and linked.
  The user explicitly also authorized the repository's persistent Allow auto-merge setting;
  enable GitHub auto-merge for a ready PR when supported. If the account cannot provide that
  feature, the assistant performs the same verified merge itself. Never queue unfinished
  work merely because GitHub has no required checks. This does not authorize router/LIVE.
  At session start run
  `gh pr list --repo prositesa/crypto --state open` (gh is `C:\Program Files\GitHub CLI\gh.exe` on
  the laptop, signed in as prositesa); if a PR is open for your task, fetch its branch, continue
  ON it and push to it, and record each step in HANDOFF on that branch plus a pointer on main.
  Memory note: `project_pr-workflow.md`.

- Dependency integration checks: unchanged test/function AST is not unchanged behaviour when its package/grant/doc/config inputs changed. Qualify those inputs explicitly after a dependency merge and run the affected architecture checks before an expensive authoritative gate. Preserve failed/interrupted runs; a focused pass never upgrades a RED whole gate to GREEN.
=======
- Dependency integration checks: unchanged test/function AST is not unchanged behaviour when its
  package/grant/doc/config inputs changed. Qualify those inputs explicitly after a dependency merge and
  run the affected architecture checks before an expensive authoritative gate. Preserve failed or
  interrupted runs; a focused pass never upgrades a RED whole gate to GREEN.
>>>>>>> origin/main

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
  install Win32 packages on Linux or copy/read existing credentials. Honor the later Q-SI3-1/A3 decision
  (readme-answers 800-808): the program keeps its own Linux vault/KeyManager until SI9 alongside the
  separate safe-box vault, with a shared known-answer format fixture and no
  cross-import/TMP-SB-L6/LOCKED assertion change. Reuse retained vault work; this authorized interim
  duplication is not a reason to invent another vault design.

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

- Development method (M§84, M§85): a phase or task is done only when its gate is green.
  Practical Arabic summary of the same discipline: `docs/spec/dev-error-protection.md`.
  The authoritative gate is `C:/Python314/python.exe -I scripts/linux_gate.py gate --label <TASK>`
  on the laptop's Docker, plus the router legs above. A cloud session has no access to the Debian
  mirror the gate image needs, so it runs the same tools and both pytest legs with the same
  Python 3.14 and the same locked packages (see `docs/HANDOFF.md`, "Checks in a cloud session") and
  says so.
- Talk to the user in Arabic, plainly and briefly. Record every decision he makes in
  `docs/spec/readme-answers.md` in the same commit as the work it changes.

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

- Agent dispatch: send_message communicates only with an already running agent. For an actionable
  assignment or release to an idle/completed agent, use followup_task (or the actual resume API) and
  verify its reported running state. Do not count queued messages, pending initialization or completed
  agents as active progress. Resume the same ownership and reuse existing evidence.

## 5. Before you stop (or when a usage limit is near)

Commit what is finished, update the board and the "Now" section of `docs/HANDOFF.md`, and run
`sync`. Uncommitted work is still saved as a `sync-wip` snapshot, but a commit is clearer.
