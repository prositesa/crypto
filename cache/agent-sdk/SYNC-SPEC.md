# SPEC: scripts/sync_state.py, the three-way sync (laptop <-> GitHub <-> router)

## Why (the user's words, 2026-10-17)
The user hit his weekly Claude limit on the laptop. He works on this project from several places:
the laptop session (Windows, `C:\Users\NSDAA\CRYPTO`, Git for Windows / Git Bash, Docker Desktop,
`C:/Python314/python.exe`), cloud sessions (Linux container, `/home/user/crypto`, `python3` 3.13
and a 3.14 venv), and later SEVERAL AIs at once (Claude, Codex, others). He wants:
- every version made anywhere to reach GitHub, and every change on GitHub to reach every place;
- "the local copy and the GitHub copy run in parallel with the router";
- nothing ever lost ("not one letter of what we wrote");
- the router is the server: the trading box is the container `trader-vps` on his MikroTik
  CCR2116 at `trader@172.31.0.2` (SSH key `~/.ssh/trader_vps_ed25519` on the laptop, Debian 13,
  `/data/recorder/venv/bin/python` is Python 3.13 with websockets). Only the laptop (his home
  network) can reach it; a cloud session cannot. Router helper scripts are developed in the
  git-ignored folder `.cache/` (for example `.cache/okx-check/kraken_key_check.py`, deployed to
  `/home/trader/kraken_key_check.py`; `.cache/venues/`, `.cache/recorder/`) and copied over SSH.

Today `.cache/` (all design plans, router scripts, evidence) and `_wf/` (workflow scripts) are
git-ignored on purpose (see .gitignore and tests/unit/scaffold/test_layout.py, which REQUIRE
`.cache/` to stay ignored), so they exist only on the laptop. They must NOT become tracked on
main. They are mirrored instead into a separate orphan branch.

## Shape
One file `scripts/sync_state.py`, standard library ONLY (no project imports, no third-party), runs
on CPython 3.13 and 3.14, on Windows and Linux. Invoked `python -I scripts/sync_state.py CMD
[options]`. It must also run from a copy OUTSIDE the tree (bootstrap on the laptop:
`git show FETCH_HEAD:scripts/sync_state.py > ../sync_state.py && python -I ../sync_state.py sync`),
so the repository is `--repo PATH`, default `git rev-parse --show-toplevel` run in the current
directory. Plus `scripts/sync_hook.sh` (POSIX sh, also Git Bash on Windows): picks an interpreter
(`/c/Python314/python.exe`, then `python3`, then `python`; first that runs `-c ''`) and runs
`sync_state.py hook "$1"` from `$CLAUDE_PROJECT_DIR` (fallback: the script's own repo); it ALWAYS
exits 0 and never prints more than ~25 lines.

All git work uses plumbing on byte-exact data: `git hash-object -w --no-filters`, `git cat-file
--batch`, a TEMPORARY index file (`GIT_INDEX_FILE`) with `git update-index --index-info`,
`git write-tree`, `git commit-tree`, `git push origin <sha>:refs/heads/<name>`. The script never
checks out `sync-state`, never touches the real index or working tree except where this spec says
(code integration with `git merge`, and writing files of the mirrored folders). Always pass
`-c core.quotepath=off`, use `-z` outputs, decode UTF-8 (errors="surrogateescape" for paths),
pass arguments as lists (no shell). Every subprocess goes through ONE injectable runner function
(so tests can fake git/ssh/scp). No clock reads (the project's clock rule bans time.time,
time.monotonic, time.sleep, datetime.now...: waits use `threading.Event().wait(seconds)`; times
come from git commits). Explicit `encoding="utf-8"` on every text open.

## What is mirrored: the orphan branch `sync-state` on origin
Tree layout:
- `cache/<rel>`          <-> `<repo>/.cache/<rel>`
- `wf/<rel>`             <-> `<repo>/_wf/<rel>`
- `claude-memory/<rel>`  <-> `<home>/.claude/projects/<key>/memory/<rel>`, key =
  `re.sub(r"[^A-Za-z0-9]", "-", str(repo_root.resolve()))` (Claude Code's own naming:
  `C:\Users\NSDAA\CRYPTO` -> `C--Users-NSDAA-CRYPTO`, `/home/user/crypto` -> `-home-user-crypto`).
  Synced only if the local folder exists or the state already has entries (then create it).
  NEVER the transcripts (`*.jsonl` under projects/): they hold secrets the user pasted in chat.
- `router/<rel>`         <-> `<repo>/.cache/sync-router/<rel>` (a normal mirrored folder; `cache/`
  EXCLUDES the top-level `sync-router` dir so nothing is mapped twice). It holds
  `manifest.json`, the hand-maintained deploy list (format below; humans and AIs edit the local
  file, the two-way merge carries it; the script writes a skeleton only when the file is missing
  everywhere), and `inventory.json`, written by the script on a machine that reaches the router
  (read-only facts).
- `machines/<machine>.json` written ONLY by that machine on each sync (no other machine edits it):
  `{"format":1,"machine","os","repo","branch","commit","publish":true,"dirty":bool,
  "busy_reason","wip_refs":[...],"backup_refs":[...],"worktrees":[{path,branch,commit,dirty}],
  "skipped":[{"path","bytes","reason"}],"conflicts":[{"path","copy"}],"router":{"reachable":bool,
  "detail"}}` (sorted keys, indent 1, trailing newline; no timestamps).
- `README.md` (written once when the branch is created): what the branch is, never merge it into
  main, how to use the script.

### Selection filter (what goes up; everything else is listed in `skipped`, never silently)
- Excluded directory names anywhere in the relative path: venv, .venv, venv-private, clean-venv,
  private-runtime, site-packages, __pycache__, node_modules, .hypothesis, hypothesis, .mypy_cache,
  .ruff_cache, .pytest_cache, .import_linter_cache, .git, .tox, .nox; plus TOP-LEVEL `.cache`
  dirs matching `^(mypy|ruff|import-linter|hypothesis)([-_].*)?$` and `linux-gate/*/run-*/` big
  files are fine (size rule). Excluded dirs are reported once per dir (not per file).
- Excluded suffixes (case-insensitive): .tar .tgz .gz .bz2 .xz .zst .zip .7z .rar .whl .egg .dll
  .exe .pyd .so .dylib .lib .obj .pdb .pyc .pyo .db .db-wal .db-shm .db-journal .sqlite
  .sqlite3 .msi .iso .img .qcow2 .vhd .vhdx. (`.jsonl` IS allowed under `cache/`: fixtures and
  tapes; only `claude-memory/` skips it.) The state's own files (`.sync-tmp`) are never taken.
- Size > 25 MiB.
- Secret NAMES (fnmatch on the lowercased basename): .env .env.* *.env *.pem *.key *.p8 *.p12
  *.pfx *.der *.crt *.cer *.jks *.kdbx id_rsa* id_ed25519* id_ecdsa* *.ppk credentials*.json
  auth.json token*.json *.token *.secret *.keystore *secret*.[jtyic]* *api_key*.[jtyic]*
  *api-key*.[jtyic]* *apikey*.[jtyic]* *password*.[jtyic]* *passwd*.[jtyic]* *credential*.[jtyic]*
  token.[jtyic]* tokens.[jtyic]* bootstrap.toml (the same rules as the project's .gitignore).
- Secret CONTENT (files without a NUL in the first 8 KiB, i.e. text): high-precision patterns
  only, each with a name: PEM/OpenSSH private key header `-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----`;
  WireGuard `(?im)^\s*(PrivateKey|PresharedKey)\s*=\s*[A-Za-z0-9+/]{42,43}=`; GitHub
  `gh[pousr]_[A-Za-z0-9]{36,}` and `github_pat_[A-Za-z0-9_]{40,}`; Anthropic `sk-ant-[A-Za-z0-9_-]{20,}`;
  OpenAI `sk-(?:proj-)?[A-Za-z0-9_-]{32,}`; AWS `AKIA[0-9A-Z]{16}`; Google `AIza[0-9A-Za-z_-]{35}`;
  Slack `xox[abprs]-[A-Za-z0-9-]{10,}`. A hit skips the file with reason `possible secret
  (<pattern name>)`; the matched text is NEVER printed or stored. Test fixtures that contain
  obviously fake keys will be skipped too; that is accepted (fail closed) and visible in skipped.
- Unreadable files (OSError, long paths on Windows) are skipped with the error class name.

### Two-way merge of each mirrored folder (per file, three versions)
Base B = the `sync-state` commit THIS clone last synced (stored in
`<git-common-dir>/sync-state/base.json` together with a stat cache `{path: [size, mtime_ns, sha]}`
so unchanged files are not re-hashed). L = local selected files (blob shas), R = origin's
`sync-state` tree. For each path in L|R|B:
- L==R: nothing (update base).
- L==B, R!=B (changed or added remotely): write R locally (atomic: write `<file>.sync-tmp` then
  `os.replace`), creating directories.
- L!=B, R==B: new state takes L.
- path in B, absent in R (deleted remotely), L==B: move the local file to
  `<git-common-dir>/sync-state/trash/<state-sha8>/<mapped path>` (recoverable), not unlink.
- path in B, absent locally AND really absent on disk (not merely filtered), R==B: drop it from
  the new state (a real local deletion). If it is present on disk but filtered out now, keep R.
- L!=B and R!=B and L!=R (both changed): CONFLICT. Keep the local file in place, write R beside it
  as `<stem>.sync-conflict-<R sha8><suffix>`, record it in machines/<m>.json conflicts, new state
  takes L (and the conflict copy is a new local file, so it goes up too). Nothing is lost: the
  other version is in the copy and in the history of `sync-state`.
- Modes: 100755 kept for files executable on POSIX; on Windows keep the base/remote mode.
Then build the new tree N (all four folders + machines/<m>.json + README.md + every other path of
R the script does not own, unchanged). If N != R tree: commit with parent R head (or no parent
when the branch does not exist yet) and push `<sha>:refs/heads/sync-state` (fast-forward only,
never force). If the push is rejected because another machine pushed meanwhile: fetch and redo the
whole merge, at most 3 rounds, then report. Only after a successful push (or when nothing changed)
is base.json updated. Commit messages: `sync-state: <machine> (<n> changed, <m> conflicts)` plus
any trailer lines from env `SYNC_COMMIT_TRAILERS` (literal `\n` separated).

## Code (tracked files): ordinary git, both ways
Machine name: env `SYNC_MACHINE`, else `<git-common-dir>/sync-state/machine` (created on first run
from `platform.node()` lowercased, non `[a-z0-9-]` -> `-`, prefixed `win-`/`linux-`/`mac-`).
On every `sync`:
1. `git fetch origin --prune` (also brings `sync-state`, `sync-wip/*`, `sync-backup/*`).
2. Busy check: an operation in progress (MERGE_HEAD, REBASE_HEAD, rebase-merge/, rebase-apply/,
   CHERRY_PICK_HEAD, REVERT_HEAD, BISECT_LOG) or modified/staged TRACKED files -> skip steps 3 and
   5, report `busy_reason` (untracked files alone do not make it busy).
3. Integrate, into the current branch (skip if detached HEAD), each target not already an ancestor
   of HEAD, in this order: `origin/<current branch>` if it exists, `origin/main`, then the
   `commit` of every OTHER machine's `machines/*.json` with `publish: true` whose commit object
   exists locally after the fetch (their branches are pushed in step 5, so it does). For each
   target: if HEAD is an ancestor -> `git merge --ff-only <sha>`; else `git merge --no-ff --no-edit
   -m "sync: merge <machine or ref> <sha8> into <branch>"` (+ trailers); on ANY failure: `git merge
   --abort` (if MERGE_HEAD exists), record the conflict in the report and stop integrating further
   targets this round. Never rebase, never reset, never force.
4. State folders two-way merge (above).
5. Publish: (a) the current branch: push `HEAD:refs/heads/<branch>` when origin lacks it or
   origin's is an ancestor of HEAD (never force; a rejection is reported, step 3 next round fixes
   it). (b) WIP snapshot of EVERY worktree of the repository (`git worktree list --porcelain`)
   whose tracked or untracked-not-ignored files differ from its HEAD: build a commit with a
   temporary index (read-tree HEAD, then `git add -A` with GIT_INDEX_FILE and `--work-tree`, or
   update-index of the changed paths), parents = [HEAD, previous wip ref tip if it exists], push to
   `refs/heads/sync-wip/<machine>/<branch or worktree dir name>` (fast-forward because the previous
   tip is a parent). The real index and working tree are untouched. (c) Every LOCAL branch that has
   no counterpart on origin and is not the current one: push to
   `refs/heads/sync-backup/<machine>/<branch>` (ff only; if rejected, to
   `.../<branch>-<sha8>`). (d) machines/<m>.json in the state commit (step 4 commit includes it).
6. Router inventory (only when the manifest exists and the router answers): see below.

## Router (only where reachable; read-only except `deploy`)
Manifest `.cache/sync-router/manifest.json` (mirrored as `router/manifest.json`):
```
{"format":1,"host":"trader@172.31.0.2","port":22,"identity":"~/.ssh/trader_vps_ed25519",
 "auto_deploy":false,"inventory_roots":["/home/trader","/data"],
 "entries":[{"name":"kraken_key_check","src":"cache/okx-check/kraken_key_check.py",
   "dst":"/home/trader/kraken_key_check.py","mode":"0644",
   "test":{"cwd":"cache/okx-check","argv":["{python}","-I","-B","-m","unittest","discover","-s","tests","-t","."]},
   "after":["/data/recorder/venv/bin/python","-I","/home/trader/kraken_key_check.py","--selftest"],
   "restart":null}]}
```
`src` prefixes: `cache/` -> `<repo>/.cache/`, `wf/` -> `<repo>/_wf/`, `repo/` -> `<repo>/` (a tracked
file). `{python}` = sys.executable. `after`/`restart` are argv lists run on the router through ssh
with every element shell-quoted (`shlex.quote`) — never a raw string; `dst` must be an absolute
POSIX path matching `^/[A-Za-z0-9._/-]+$` and must not contain `..`; anything else is refused.
SSH: `ssh -i <identity> -p <port> -o BatchMode=yes -o ConnectTimeout=8 -o
StrictHostKeyChecking=accept-new <host> <quoted command>`; scp with the same options (`-P`).
- Inventory (every sync where reachable): one ssh call running
  `find <roots> -xdev \( -name '.*' -o -name venv -o -name node_modules -o -name tape -o -name
  archive -o -name __pycache__ \) -prune -o -type f \( -name '*.py' -o -name '*.sh' -o -name
  '*.json' -o -name '*.toml' -o -name '*.conf' -o -name '*.service' \) -size -2048k -print0 |
  xargs -0 -r sha256sum` (roots shell-quoted). Result -> `router/inventory.json`
  `{"format":1,"host","files":{path: sha256}}`. Only paths and hashes, never contents. Unreachable
  -> `machines/<m>.json` router.reachable=false with the short reason; not an error.
- `deploy [--yes] [--dry-run] [--only NAME...]`: for each entry: local sha256 of src vs router's
  (fresh `sha256sum` of the dst paths in one ssh call). Changed entries -> run each distinct
  `test` once locally (cwd mapped like src; nonzero -> skip entries using it, report). Show the
  plan; without `--yes` ask `Deploy N file(s) to <host>? [y/N]` on a terminal (no terminal -> refuse).
  Per entry: scp src -> `<dst>.sync-new`; ssh: `[ -e dst ] && cp -p dst dst.sync-prev; mv
  dst.sync-new dst && chmod <mode> dst`; then `after` (if any): nonzero -> roll back (`mv
  dst.sync-prev dst`, or remove dst when there was no previous file) and report; then `restart`
  (if any). Finally refresh inventory and sync the state. `watch` runs `deploy --yes` only when
  `auto_deploy` is true.

## Commands
- `sync` (aliases `pull`, `push`): everything above, once. Exit 0 when it completed (conflicts and
  skips are reported, not failures), 1 when a step failed (network, push rejected 3 times), 2
  usage. Prints a short human report (English): code (integrated / pushed / busy), state (up N,
  down N, conflicts N, skipped N), router (reachable, drift N files).
- `status`: read-only: fetch, then report what `sync` would do (ahead/behind per ref, state files
  that differ in each direction, router drift if reachable). Changes nothing.
- `hook start|stop`: `sync` with output trimmed for an AI session's context; ALWAYS exit 0; if the
  lock is held (daemon running) wait up to 20 s then print `sync: daemon busy, skipped` and exit 0.
  `start` ends with the one line `sync: read AGENTS.md and docs/HANDOFF.md before other work`.
- `deploy` (above), `router inventory` (just the inventory).
- `watch [--interval 120]`: loop forever: sync; deploy --yes if auto_deploy; wait. Errors are
  logged and the loop continues. Ctrl+C ends it. Logs to stdout AND
  `<git-common-dir>/sync-state/watch.log` (rotate at 1 MiB, keep 2).
- `install-task` / `uninstall-task` (Windows only; elsewhere print what to do and exit 2): Task
  Scheduler task `CRYPTO sync` at logon of the current user running `pythonw.exe` (sibling of
  sys.executable; fallback python.exe) `-I "<this script's path in the repo>" watch --repo
  "<repo>"`, created with `schtasks /Create /F /SC ONLOGON /RL LIMITED /TN "CRYPTO sync" /TR
  "<quoted command>"` and started with `schtasks /Run /TN "CRYPTO sync"`. Paths with spaces must
  be quoted correctly in /TR.
Locking: one lock for all commands, `<git-common-dir>/sync-state/lock` created with O_CREAT|O_EXCL,
holding `{"pid","machine"}`; wait up to 60 s (Event.wait in 1 s steps) unless `hook` (20 s); a lock
whose pid is not alive (Linux: /proc/<pid>; Windows: `tasklist /FI "PID eq <pid>" /NH` output
lacks the pid) is stale and taken over; `--break-lock` forces.

## Quality bar (this repository's gate must stay GREEN)
- ruff check (all rule families are on; scripts/** may print and run fixed subprocesses: see
  pyproject per-file-ignores; NO magic numbers: name every constant; complexity <= 12 per
  function; no relative imports; banned clock APIs), ruff format --check, mypy --strict over the
  configured files (scripts and tests included), and the full pytest suite.
- Tests: `tests/unit/scaffold/test_sync_state.py` (+ helpers if needed). Hermetic: temp dirs, a
  bare "origin" repository and two or three clones ("laptop", "cloud", "third AI"), git identity
  via env (GIT_AUTHOR_NAME etc., GIT_CONFIG_GLOBAL pointing at an empty file, GIT_CONFIG_NOSYSTEM=1),
  no network, ssh/scp faked through the injected runner. Cover at least: byte-exact round trip
  (CRLF, LF, no trailing newline, binary with NULs, non-ASCII file names, nested dirs, empty file,
  an executable bit); every filter rule (secret names, each content pattern, size, suffix, dirs)
  and that skipped items are reported; conflict -> copy beside, both versions survive, the other
  machine receives both; remote deletion -> local file moves to trash; local deletion propagates;
  filtered-but-present file is not deleted remotely; concurrent push from two machines (rejected
  push -> retry merges both); code integration fast-forward, merge commit, conflict -> merge
  aborted and the tree is exactly as before; busy tree skips integration but still pushes WIP;
  WIP snapshot leaves the real index and working tree byte-identical and includes untracked
  files; a second WIP snapshot is a fast-forward of the first; sync-backup of a local-only
  branch; deploy plan/refusals (bad dst, failed test, failed after -> rollback commands issued),
  argv quoting; hook always exits 0; status changes nothing; the lock (held, stale). Keep the
  suite fast (well under a minute).
- Docstrings in the house style (see scripts/linux_gate.py and scripts/lock.py), comments only
  where they explain why.
