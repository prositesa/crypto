# AGENTS.md: read this first (every AI, every session, every machine)

This project is worked on from several places at once: the user's Windows laptop
(`C:\Users\NSDAA\CRYPTO`), cloud sessions (`/home/user/crypto`), and more than one AI (Claude,
and later others). The user's rule (2026-10-17): every version made anywhere reaches GitHub,
every change on GitHub reaches every place, the router stays in step, and nothing is ever lost.
`scripts/sync_state.py` does that. Your part is below.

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
3. Claim your task on the work board in `docs/HANDOFF.md` (your machine name from
   `sync_state.py status`), commit, and sync, BEFORE you start. Never work on a task another
   machine has claimed; ask the user instead.

## 2. Where things live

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

### Shared memory: Claude, Codex and Gemini (user, 2026-10-18)

User 2026-10-19, consolidation: the ONE canonical laptop project is
`C:/Users/NSDAA/CRYPTO`, the original Claude checkout, with the EXISTING Claude project
memory and the SAME prositesa/crypto GitHub. Retire the known brain/lane worktrees only
AFTER preserving their unique code as pending patches, ignored evidence in shared cache,
and verifying a complete local recovery archive. Remove review copies only when their
original bytes still exist and match. Do not delete unrelated projects or scan/delete arbitrary
home-directory files. Keep unresolved conflicts and verification debt explicit. This is the
same paused work and reconciliation, not a new task lane or provider-specific memory.


User clarification (2026-10-18): sequential takeover of the SAME unfinished work in
`C:/Users/NSDAA/CRYPTO`, not independent work streams. Do not create a separate checkout,
worktree, branch or memory for this continuation. When the user says the previous assistant
stopped at its usage limit, inspect and continue its uncommitted work in place, update its
existing claim to name the successor, and leave the exact next step for the next assistant.
Reuse completed work and saved verification evidence; do not repeat completed checks without
a new change, failure or concrete unresolved concern. This does not request installation of
the background automatic takeover service.

Cloud continuation is explicitly included (user, 2026-10-19): continue the SAME task
through the existing GitHub/laptop synchronizer; do not send the user back to the laptop
merely because the current session is in the cloud. Enrol the cloud checkout on main, restore
sync-state and inspect the laptop's latest sync-wip for unfinished edits newer than HANDOFF,
then preserve/integrate that work before coding. This does not authorize a parallel task lane,
branch or provider-specific memory. Update the existing claim to identify the successor.
If the cloud home is read-only, the synchronizer's existing Host.home selector may point at
a writable workspace location to restore the SAME claude-memory files; never change HOME.
The cloud invocation and exact restored path belong in HANDOFF. The user also explicitly
requires exact handoffs before every pause and no repeated routine permission questions for
already authorized work. Record completed work, remaining work, evidence and the next step.

User 2026-10-19: disk-dependent full R8 verification stays INCOMPLETE on this cloud's
unsupported overlay scratch; leave disk setup to the existing laptop/router, and CONTINUE
R9 in the same task. This supersedes the per-task cloud GREEN-before-R9 stopping rule.
Keep meaningful focused checks and record verification debt; never relabel RED as GREEN
or relax the store/ledger/product limits to pass. No new routine approval question.

All assistants use the EXISTING project memory, not a new provider-specific memory file.

User 2026-10-22, "ادخلو جوا ذواكر بعض": Claude and Codex read each other's working memory too.
Codex's own memory DB (`~/.codex/memories_1.sqlite`) is empty; its working context is its
transcripts `~/.codex/sessions/YYYY/MM/DD/rollout-*-<thread-id>.jsonl` (names in
`~/.codex/session_index.jsonl`). Claude's are `~/.claude/projects/C--Users-NSDAA-CRYPTO*/<session>.jsonl`.
On taking over, read the LAST few assistant messages of the other's latest session for this task
and compare them with HANDOFF's NEXT line; read nothing else there, copy no transcript text into
tracked files (transcripts can hold pasted secrets) and never open credential files. Details and
the safe reading recipe: memory note `reference_codex-claude-cross-memory.md`.

Loose-file follow-up, user 2026-10-19: project research, evidence, exports and unfinished
work belong INSIDE the original CRYPTO folder, at their existing logical paths and names.
Do not scatter them under the user profile. App-global Claude/Git configuration is not
project source or memory; do not relocate it or import credential-bearing .env files as
part of project cleanup. Continue using the EXISTING shared memory mapping above.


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

- Commit small and often on your current branch; `sync` pushes and merges it everywhere. Never
  force-push, never rebase or reset a shared branch, never delete another machine's refs.
- If `sync` reports a conflict, resolve it (a `*.sync-conflict-<sha>` file is the other side's
  version of a `.cache` file; a code conflict leaves your tree untouched and names the commit).
- No secret ever goes into a file, a commit, a prompt or the chat (SECURITY.md, M§56, M§57).
  If the user pastes a key, do not use it: tell him to delete it and use the vault prompt.
- Production runtime is Linux ONLY on the user's MikroTik CCR2116 (user reaffirmed
  2026-10-25; RULES-PRECEDENCE.md M1/M56 amendment, lines45-49). This includes core, risk,
  execution, storage, provider coordination/official CLIs and the web portal, in the planned
  separate RouterOS containers (vps/brain/sbox/workshop), not one compulsory container.
  Windows is only a development/build/test/sync host and browser client; the deployed product
  must keep working when the laptop is off. Partial router deployment does not imply a
  Windows production architecture. Obsolete Windows runtime text AND reachable Windows-only
  code must be corrected with evidence; do not merely rename a Windows backend, install
  Win32 packages on Linux or copy/read existing credentials. Honor the later Q-SI3-1/A3
  decision (readme-answers800-808): the program keeps its own Linux vault/KeyManager until
  SI9 alongside the separate safe-box vault, with a shared known-answer format fixture and
  no cross-import/TMP-SB-L6/LOCKED assertion change. Reuse retained vault work; this authorized
  interim duplication is not a reason to invent another vault design or block L6.

- The router is the server: container `trader-vps` on the user's MikroTik CCR2116,
  `trader@172.31.0.2`, reachable only from the laptop (his home network), never from the cloud.
  Router files change ONLY through `python -I scripts/sync_state.py deploy`: it runs each file's
  tests first, copies, runs the file's self-check on the router, and rolls back if that fails.
  A new router file gets an entry in `.cache/sync-router/manifest.json`.
- Router SSH from the laptop (every assistant, 2026-10-23): the key `~/.ssh/trader_vps_ed25519` is
  passphrase-protected and is held by the Windows `ssh-agent` service (startup Automatic), so any
  assistant running as this Windows user can use it with NO passphrase and NO key file copy. Use
  the Windows build `C:\Windows\System32\OpenSSH\ssh.exe` (and `scp.exe`); Git Bash's own `ssh`
  cannot reach that agent and answers "Permission denied (publickey)". `sync_state.py` picks the
  Windows build itself. Never remove the passphrase, copy, print or move the private key.
- Testing on the router (every assistant, user 2026-10-29/30; readme-answers "Tests on the router itself, never
  emulated"): NEVER run emulated arm64 tests on the laptop. Target-hardware tests of every phase run natively in
  the throwaway test container `trader-test` on the router: SSH `trader@172.31.0.3` with the Windows OpenSSH build
  (same agent key as above), aarch64, 16 cores, Python 3.14.8, its own empty `/data`, memory-max 6 GiB,
  `start-on-boot=no`. Run legs only through `scripts/linux_gate.py router-pytest --leg A|B -- <paths>` and
  `router-gate` (on main since PR #50, merged 2026-10-30): it copies a snapshot of tracked
  files, uses a cached venv under `/data/test-venv`, holds one lock (one run at a time), judges strictly and always
  removes its run directory. NEVER run tests in the product container `trader-vps` (172.31.0.2: market recordings
  and archive live there); the runner refuses it. If `trader-test` is stopped (after a router reboot), ask the user
  to run `/container/start trader-test`; RouterOS changes are always his act. The laptop's native x86_64 Docker
  legs stay as the fast development check.
- What is on the router (read 2026-10-30; keep this list current when it changes):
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
  - `trader-test` (172.31.0.3, throwaway test container, created by the user 2026-10-30): same image from
    `nvme1/trader-vps-0.1.2-arm64.tar`, root nvme1/test/root, own layers nvme1/test/layers, mounts
    nvme1/test/{home,data,sshkeys}, memory-max 6 GiB, start-on-boot=no; holds only `/data/test-runs` and
    `/data/test-venv`. Use it as the bullet "Testing on the router" above says.
- Router test container update (2026-10-31, user: «علم كل الابجورات عن هالكانتين لو احتاجوها»): `trader-test` now runs the
  TEST-ONLY image 0.1.3 (`nvme1/trader-test-0.1.3-arm64.tar`, built by `scripts/router_test_image.py` from 0.1.2 with no
  arm64 code run; root-dir `nvme1/test/root2`, layers `nvme1/test/layers2`, same mounts and memory limit). It accepts
  `root@172.31.0.3` by the same agent key (root login is allowed ONLY in this test container; trader-vps still refuses
  root), so the runner can start the UID peer broker as root and run every test as uid 1000 exactly like the Docker legs
  (SO_PEERCRED/peer-matrix/admission tests included). Use only `scripts/linux_gate.py router-pytest`/`router-gate`
  (from PR #69 `claude/router-test-root` until it merges); never run anything by hand as root there, never point the
  runner at 172.31.0.2. Start/stop stay the user's RouterOS acts (`/container/start [find where name=trader-test]`).
- Development method (M§84, M§85): a phase or task is done only when its gate is green.
  Practical Arabic summary of the same discipline: `docs/spec/dev-error-protection.md`.
  The authoritative gate is `C:/Python314/python.exe -I scripts/linux_gate.py gate --label <TASK>`
  on the laptop's Docker. A cloud session has no access to the Debian mirror the gate image
  needs, so it runs the same tools and both pytest legs with the same Python 3.14 and the same
  locked packages (see `docs/HANDOFF.md`, "Checks in a cloud session") and says so.
- Talk to the user in Arabic, plainly and briefly. Record every decision he makes in
  `docs/spec/readme-answers.md` in the same commit as the work it changes.

- User 2026-10-25: finish phases 5 and 6 completely, then continue phase 7 through the final phase in order without another routine hand-over request. A phase is complete only when its full required scope, authoritative acceptance gates, independent integrated review, verified merges, required deployment/release and current HANDOFF/shared memory are complete. A bounded component pass or merged PR is not whole-phase acceptance. Record any unmet dependency explicitly; never distinguish CLOSED from complete to hide unfinished work. Do not skip phase gates or authorize LIVE/paid requests merely because continuation is authorized. Existing explicitly claimed independent parallel work remains allowed.

- Test authoring: pytest reserves the parameter name `request`; never use it in `@pytest.mark.parametrize`. Check new literal parametrize names before the first native run. On a collection error, preserve the result and passing files, fix only the offending variable without changing payloads/assertions, and run the previously uncollected scope only.

- Effective task scope: before a new task or capability expansion, verify the current phase plan hash and its superseding amendments, departures and cross-plan ownership rules, not just the original numbered task. Record the applicable amendment and effective owner in the existing task claim/evidence. Reuse that preflight while its inputs are unchanged. A narrow later exception applies only to its stated scope: Q-SI3-1/A3 retains vault/KeyManager custody until SI9; it does not authorize Core exchange writes contrary to P5 AMENDMENT 5. Preserve a wrong-scope experiment and its results as historical UNQUALIFIED, then correct it with ordinary commits; never upgrade its passes into acceptance.

- Check orchestration must fail fast. PowerShell does not reliably stop after a native process returns nonzero; `$ErrorActionPreference` alone is insufficient. Use checked Python subprocess calls or inspect `$LASTEXITCODE` after every dependent external step. A failed proof, static check or freeze must stop the dependent readiness/commit/push sequence. A deliberate WIP or failure-record commit is allowed only when Now, task row and summary state the failure and exact next step; never let a shell fall-through imply readiness.

- Before a focused native run, validate literal file/class/function selectors against the frozen source AST and check literal parametrize names for reserved `request`. Do not import tests or launch Docker merely to check a spelling. Pytest still validates parameter IDs and dynamic collection. Archive identity must match before AND after the run; a source-identity failure is nonzero/unqualified even when pytest itself passes. Preserve earlier collection/proof failures and run only the uncollected, changed, failed or concretely affected scope.

- UTF-8 on Windows: read and write project text, JSON, plans, evidence and memory with
  explicit encoding="utf-8" in Python. Never rely on Python 3.14 Windows defaults when
  comparing ASTs or literals. For PowerShell pipelines containing Arabic or other non-ASCII
  source, set UTF-8 output before piping to Python. Preserve original bytes before any
  decoding repair; a display/decoding artifact is not a source change.

- Agent dispatch: send_message communicates only with an already running agent. For an actionable assignment or release to an idle/completed agent, use followup_task (or the actual resume API) and verify its reported running state. Do not count queued messages, pending initialization or completed agents as active progress. Resume the same ownership and reuse existing evidence.

## 4. Before you stop (or when a usage limit is near)

Commit what is finished, update the board and the "Now" section of `docs/HANDOFF.md`, and run
`sync`. Uncommitted work is still saved as a `sync-wip` snapshot, but a commit is clearer.
