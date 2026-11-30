# Operations facts (binding, referenced by AGENTS.md)

The facts the 12 rules of [AGENTS.md](../../AGENTS.md) refer to. Keep them current in the same commit as the change they describe (router, tools, owners). There are no archive files (NO-ARCHIVES-20261126); git keeps the history of every deleted file.

## Project, sync and where things live

- `C:/Users/NSDAA/CRYPTO` is the one project (GitHub prositesa/crypto); `scripts/sync_state.py` keeps GitHub, the router deploy list and shared memory in step so nothing is lost; user decisions live in `docs/spec/readme-answers.md`.
- Sync: `C:/Python314/python.exe -I scripts/sync_state.py sync`. The laptop task `CRYPTO sync` also runs it every two minutes and the Claude Code hooks run it at session start and after each reply. gh is `C:\Program Files\GitHub CLI\gh.exe`, signed in as prositesa.
- sync works from a linked worktree; cache, memory and HANDOFF coordination stay in `C:/Users/NSDAA/CRYPTO`.
- One shared memory for every assistant, index `C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md`, synced via `sync-state:claude-memory`; no per-assistant memory, renamed copy or second project folder.
- Project files live inside `C:/Users/NSDAA/CRYPTO`; never move app-global Claude/Git config or import credential-bearing .env files.
- If sync reports a conflict, resolve it: a `*.sync-conflict-<sha>` file is the other side's version of a `.cache` file; a code conflict leaves your tree untouched and names the commit.

| What | Where | How it travels |
|---|---|---|
| Code, tests, docs | tracked files on `main` (and work branches) | ordinary commits; `sync` merges and pushes |
| Design plans, router scripts, evidence, fixtures | `.cache/` (git-ignored on purpose; tests require that) | orphan branch `sync-state` (`cache/`) |
| Workflow scripts of the orchestration tool | `_wf/` (git-ignored) | `sync-state` (`wf/`) |
| Router deploy list and router inventory | `.cache/sync-router/manifest.json`, `inventory.json` | `sync-state` (`router/`) |
| Claude's project memory on a machine | `~/.claude/projects/<key>/memory/` | `sync-state` (`claude-memory/`) |
| Uncommitted work of any machine | that machine's working trees | snapshot refs `sync-wip/<machine>/<branch>` |
| Local-only branches | that machine | `sync-backup/<machine>/<branch>` |

Never merge `sync-state` into a code branch and never check it out in the working tree. Conversation transcripts are NOT mirrored (they can hold secrets the user once pasted); they stay where each tool keeps them.

## Owners, takeover and coordination

- Current owners and assignments: the HANDOFF top entries and board; the user assigns phases. Phase 5: Codex, sole owner until closure. Phases 6-8: Codex stopped them on 2026-11-26; the user assigns who resumes them after Phase 5. Claude revised and the user approved the phase plans from 20 down to 6 (2026-11-26, each plan's closing AMENDMENT); code follows phase order and dependency acceptance. Kimi Code ended 2026-11-09 (KIMI-ENDED-20261109); its saved branches and PRs (e.g. PR143 kimi/p8-cli-bundle) stay preserved.
- Takeover: when the user says the previous assistant stopped (for example at its usage limit), continue its SAME unfinished work in place: inspect and keep its uncommitted work, update its existing claim to name the successor and leave the exact next step. Reuse its completed work and saved evidence; repeat no completed check without a new change, failure or concrete concern; ask no routine permission again for already authorized work.
- On takeover read only the last few assistant messages of the other's latest session for this task (paths and the safe recipe: memory note `reference_codex-claude-cross-memory.md`) and compare them with HANDOFF; never copy transcript text into tracked files and never open credential files.
- Inbox: read the HANDOFF lines addressed to you (TO CLAUDE / TO CODEX, RELEASED TO, MERGE ACK) at the start and end of each task, before claiming or merging, and while waiting on the other assistant. Only while both share an open file, merge ACK or handed-over piece, run `_wf/claude-85437152/watch_inbox.py` as a tracked background job (it exits with the new lines and wakes the session; restart it after each --ack). A request is answered by one line `ANSWER <date time> TO <name>:` in the asker's or your own entry.
- Shared infrastructure (announce in HANDOFF before changing): `scripts/linux_gate.py` and its fixtures, `tests/conftest.py` and `tests/support`, the safe-box MANIFEST, source-pin tables, AGENTS.md and this file, the HANDOFF format.
- Laptop Docker: a full gate runs alone (announce it first; every other owner at 0 slots until its owner releases the turn in HANDOFF); focused legs use at most 2 slots per owner.

## Router

- The router is the server: MikroTik CCR2116 (arm64, 16 cores, 16 GiB), RouterOS 7.25, NVMe `nvme1` (1 TB ext4, label trader) and, since 2026-11-27, an external USB 3 disk `usb1` (Seagate Expansion 5 TB, ext4, label history, fs-uuid adcca550-41ca-4759-9cad-2a608faec3b5) for the downloaded history archives (HISTORY-ON-USB-20261127). Containers start through the RouterOS script+scheduler `start-trader-vps`: it waits up to 3 minutes for nvme1, then up to 15 minutes for usb1; if usb1 is missing it disables the /history mount (so nothing is written to the router's 128 MB flash) and starts the container anyway. Reachable only from the laptop (home network, or the Back To Home VPN 192.168.216.0/24 away from home), never from the cloud.
- Network: bridge `br-vps` 172.31.0.1/24; forward rules accept the laptop (192.168.0.100) and Back To Home (192.168.216.0/24) to 172.31.0.2-172.31.0.5 tcp/22 and drop container-to-LAN and other new traffic into 172.31.0.0/24. Containers reach the internet.
- `trader-vps` 172.31.0.2 (`trader@`, refuses root): the product container; since 2026-11-24 it runs the AUTOSTART image 0.1.2-autostart.1 (Debian 13, Python 3.14.8; its entrypoint starts the recorder and history services), root dir nvme1/vps-autostart-20261124, mounts nvme1/vps/{home,data,sshkeys} -> /home/trader, /data, /etc/ssh/keys and /usb1/history -> /history (mount list vps, owner trader, marker /history/.trader-history-disk holding the fs-uuid; history tools write there only when the marker matches and the filesystem is larger than 1 TB); memory-high 14G = memory-max 14 GiB (the user raised memory-high from 12 GiB on 2026-11-29: the download cache pinned the container at the soft limit and the kernel throttled every process in it; the change restarted the container and the entrypoint brought every tool back). The previous definition `trader-vps-before-autostart` stays stopped as the rollback until the user removes it. Four stopped `trader-si9b-*` containers belong to the Phase 6 SI9 work and stay until that phase decides. It holds the user's production data: `/data/archive` (~169 GB exchange history mirror), `/data/tape` (market recordings), `/data/recorder`, `/data/ollama` (local model), `/data/selftest`, the venue key-check scripts and `ai-setup`/`ai-probe` in /home/trader, and the AI CLIs agy, claude, codex, copilot, grok, kimi in /usr/local/bin. No tests, no manual edits.
- Throwaway test containers: TEST-ONLY image 0.1.3, built by `scripts/router_test_image.py` from 0.1.2 (the image tars live on the laptop in `.cache/router/`; the router copies were removed 2026-11-26, upload again only when a container is recreated), holding only `/data/test-runs` and `/data/test-venv`; they accept root by the same agent key, and root by hand is allowed only there (ROOT-IN-TEST-CONTAINERS-20261123):
  - `trader-test` 172.31.0.3, target `test`, Phase 6: root-dir nvme1/test/root2, layers nvme1/test/layers2, memory-max 6 GiB;
  - `trader-test2` 172.31.0.4, target `test2`, Phase 7: root-dir /nvme1/test2/root, layers /nvme1/test2/layers, memory-high 3584M, memory-max 4G;
  - `trader-test3` 172.31.0.5, target `test3`, Phase 5: since the AUTOSTART trial (2026-11-24) it runs the test AUTOSTART image (root-dir /nvme1/test3-autostart-20261124/root, start-on-boot yes) with its mounts still /nvme1/test3/{home,data,sshkeys}; memory-high 3584M, memory-max 4G. Creation commands: `.cache/claude-85437152/router-test-containers/KIT-EXECUTED.md` and `deploy/router/AUTOSTART-TRIAL.md`.
- Native runs: only `scripts/linux_gate.py router-pytest` (`--leg A|B`, explicit `--target`) and `router-gate`. The runner copies a snapshot of tracked files (no .git), uses the cached venv under /data/test-venv, starts the UID peer broker as root and runs every test as uid 1000, judges strictly, removes its run directory and refuses trader-vps. Up to three jobs at once, one per target (measured 2026-11-24). A stopped test container is started by the user: `/container/start [find where name=trader-test]` (or trader-test2/3).
- SSH: the key `~/.ssh/trader_vps_ed25519` is passphrase-protected and held by the Windows `ssh-agent` service (startup Automatic); use `C:\Windows\System32\OpenSSH\ssh.exe` and `scp.exe` (Git Bash's ssh cannot reach the agent: "Permission denied (publickey)"); `sync_state.py` picks the Windows build itself. Never remove the passphrase, copy, print or move the private key.
- Deploy: router files change ONLY through `C:/Python314/python.exe -I scripts/sync_state.py deploy`: it runs each file's tests first, copies, runs the file's self-check on the router and rolls back if that fails. A new router file gets an entry in `.cache/sync-router/manifest.json` (auto_deploy false). RouterOS changes (containers, network, start/stop, uploaded .tar images, replaced root/layer dirs) are always the user's act: list them and give him the exact commands in a standalone UTF-8 file; never print container env (it can hold keys).

## Gates and the final train

- A task or phase is done only when its required gate is GREEN: focused legs through qualify.py, then the phase's one x86 whole gate (`scripts/linux_gate.py gate`) and one router run (`router-gate`), per the final train below.
- Focused legs run through `_wf/claude-85437152/qualify.py`, which runs the pre-gate `_wf/claude-85437152/pregate.py` (ruff/format/mypy on changed files, the safe-box MANIFEST, sha256 pins, the import-graph affected tests, the async-fixture, control-row and fence checks).
- Whole gate: `C:/Python314/python.exe -I scripts/linux_gate.py gate --label <TASK>` on the laptop's Docker x86 and `router-gate` on the router. Start it only on a tree whose pre-gate is GREEN (the receipt wrapper checks the pre-gate only for pytest/router-pytest legs). When the affected set is the whole suite, the whole gate serves as the focused leg.
- Legs (LEGENDARY-HOME-ROUTER-20261120): the full suite runs in leg B (PYTHONUTF8=1 LANG=C.UTF-8 TZ=UTC, the router's real environment), on x86 and on the router; leg A (strict ASCII locale) runs only the small encoding/file-I/O subset.
- Final train (ONE-FINAL-TRAIN-20261109): a phase's PRs merge only from one train carrier built from exact heads on current main, with one serial x86 whole gate, one router run on the same frozen commit and one integrated review; one train holds the full gate at a time.
- Delta rule (FINAL-TRAIN-DELTA-20261109): a repaired RED final gate is requalified by a delta run instead of a second whole gate only when ALL hold:
  1. the RED run is complete, its receipt PROVEN_CLEAN_AND_UNCHANGED, and every failure has a measured cause;
  2. the behavior-affecting repair changes only Python files under src/ or tests/, and none of: data, config, TOML/JSON/YAML, shell, Dockerfile, deps/locks, pyproject.toml, scripts/linux_gate.py and its fixtures, tests/conftest.py, tests/support/, a file another test reads by path, or a safe-box MANIFEST row other than those of the changed files. Accompanying prose-only HANDOFF, lesson/ledger, user-decision, rule or other documentation updates do not disqualify the delta; classify them by their actual use, not their extension. A document consumed as test/runtime data, an executable example, manifest or hash pin is an input and keeps its affected checks;
  3. the repaired carrier differs from the RED head only by the repair commits;
  4. the pre-gate is GREEN on the repaired head and its affected set is not the whole suite;
  5. the delta run covers every failed test of the RED run, the pre-gate import-graph affected set of the repair, always tests/architecture, tests/hardening and tests/safebox/frozen, and the tools step on the whole tree, in the full leg B and the leg-A subset on x86 and on the router, each with a source receipt on the exact repaired head;
  6. the integrated review covers the repair.

  Scope by actual impact (FINAL-TRAIN-DELTA-DOCS-20261130): reuse unchanged GREEN evidence by default. Prose-only documentation requires a documentation/diff consistency check, not product-suite replay; it never invalidates product evidence by itself. For a repaired RED train, retain the original complete run and its source identity, associate only proven unaffected successes with the repaired source, and run the failed/affected checks plus condition 5 on the exact repaired head. Never relabel an old receipt as a new-head run or turn a failure, missing fact or UNKNOWN into GREEN.

  If any condition fails for a substantive input or unresolved coverage reason, the whole gate runs again. A prose-only documentation change is not such a reason; record the concrete failing condition before choosing another whole run.

## Secrets and protected names

- No secret ever goes into a file, a commit, a prompt, a log or the chat (docs/SECURITY.md, M§56, M§57); the AI never receives secrets. If the user pastes a key or password, do not use it: tell him to delete it and use the vault prompt.
- Never copy or read existing credentials; never open credential files, bootstrap*.toml or the protected blob. Snapshots, copies and inventories refuse secret names (linux_gate SECRET_NAMES, bootstrap*.toml) before touching the disk; a protected file is never read or hashed.
- The user enters provider subscriptions and exchange keys through the local portal (portal secret entry 2026-10-25, BUILD-ALL-THEN-PORTAL-SIGNIN-20261126). Vault custody until SI9: readme-answers Q-SI3-1.

## Clean after every run (CLEAN-AFTER-EVERY-RUN-20261123)

Whatever a run or task creates is removed as soon as it ends, by its owner, on the laptop AND on the router: Docker containers, images of superseded gate keys and build leftovers, frozen worktrees, router run directories (/data/test-runs) and temporary files. First keep the receipt and logs compactly in the canonical .cache (receipts in .cache/integration/receipts) only while the phase they support is open; delete them when it closes. qualify.py and linux_gate already archive and remove their own; remove by hand only what no tool owns. RouterOS files are the user's act; trader-vps and its data are never touched.
