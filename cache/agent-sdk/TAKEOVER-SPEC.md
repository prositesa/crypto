# SPEC: automatic takeover by the laptop when the cloud session stops

## Why (the user, 2026-10-17)
He works through a cloud session (claude.ai/code) paid by a cloud-session credit. When that credit
runs out the session stops answering. His laptop (Windows 11, `C:\Users\NSDAA\CRYPTO`, Git for
Windows, `C:/Python314/python.exe`, a venv `%USERPROFILE%\agentsdk` with `claude-agent-sdk` and
`anthropic` installed) can run Claude through the Agent SDK on his Console API credit (verified
2026-10-17: a plain API call and an Agent SDK `query()` both answered with his key; the Claude Code
app itself is NOT covered by that credit). He wants the switch to be AUTOMATIC: when the cloud
session stops, the laptop starts working by itself and continues the claimed tasks; when the cloud
session is back, the laptop stops. He must not have to type anything at switch time.

Read first: AGENTS.md, CLAUDE.md, docs/HANDOFF.md (the work board), scripts/sync_state.py (the
three-way sync; its `watch` loop runs on the laptop; its task XML in `task_xml()` keeps a task
running on battery, without time limit, restarting on failure), .cache/agent-sdk/agent_chat.py and
sdk_test.py (working Agent SDK usage on his laptop), .cache/agent-sdk/start.ps1.

## Pieces (all under `.cache/agent-sdk/`, mirrored to every machine by the sync; NOT tracked code)
1. `lease.sh` (cloud side, POSIX sh + git): run in the background in a cloud container
   (`nohup sh .cache/agent-sdk/lease.sh <machine> &`). Every 5 minutes: if any file under the
   session transcript folder `$HOME/.claude/projects/` (all `*.jsonl`, subagent transcripts
   included) changed in the last 20 minutes (`find -mmin -20`), the session is ACTIVE: create a
   commit (empty tree, parent = the previous lease commit if any, message `lease <machine>`) and
   push it fast-forward to `refs/heads/sync-lease/<machine>` (never force). Inactive: do nothing.
   Network errors: retry next round. Never prints secrets. Exits when the container dies.
   Rationale: when the credit is exhausted no transcript grows, so the lease stops; while long
   workflows run, subagent transcripts grow, so the lease continues.
2. `takeover.py` (laptop side; stdlib + `claude_agent_sdk`; runs with the agentsdk venv's
   `pythonw.exe`/`python.exe`; Python 3.14, Windows; must also import and unit-test on Linux).
   Subcommands:
   - `store-key`: read the Console API key with `getpass` (hidden; refuse if no terminal), encrypt
     it with Windows DPAPI for the current user (ctypes `CryptProtectData`, optional entropy
     constant), write `%LOCALAPPDATA%\crypto-takeover\key.dpapi`. Never print or log the key or
     any part of it. `forget-key` deletes it.
   - `status`: config, caps and spend so far, leases seen (machine, age in minutes), whether a run
     is active, kill switch state, last run summary.
   - `watch`: loop forever, every `poll_minutes` (default 5): (a) if the kill switch file
     `.cache/agent-sdk/TAKEOVER_OFF` exists: idle; (b) fetch the lease refs
     (`git fetch origin +refs/heads/sync-lease/*:refs/remotes/origin/sync-lease/*`) and read each
     lease's committer time (`git log -1 --format=%ct`); (c) the cloud is GONE when every lease of a
     machine listed in config `watch_machines` (default: every `cloud-*` lease) is older than
     `lease_timeout_minutes` (default 45) AND at least one such lease exists (no lease ever seen =
     never take over); (d) if GONE, no takeover run is active, and caps allow: run
     `python -I scripts/sync_state.py sync` first, then START a takeover run; (e) while a run is
     active and a watched lease becomes fresh again (younger than `lease_timeout_minutes`): ask the
     run to stop after its current step (send `interrupt()`, then the run ends gracefully), log it.
     Errors are logged and the loop continues. One instance only (a lock file in
     `%LOCALAPPDATA%\crypto-takeover\`).
   - `run-once`: start a takeover run now (manual test), honoring the caps and the kill switch.
   - `install` / `uninstall` (Windows): a Task Scheduler task `CRYPTO takeover` at logon of the
     current user, defined by XML exactly like `scripts/sync_state.py task_xml()` (battery on, no
     time limit, restart on failure), running the venv's `pythonw.exe -I <this script> watch
     --repo <repo>`; fall back to the Startup folder like sync_state.py does when schtasks refuses.
3. The takeover RUN (inside `takeover.py`): a `ClaudeSDKClient` with `cwd=<repo>`,
   `permission_mode="auto"`, `setting_sources` default (CLAUDE.md, AGENTS.md, the project's hooks),
   `max_budget_usd = min(run_cap, remaining daily, remaining total)`, `env` with
   `ANTHROPIC_API_KEY` decrypted from the DPAPI file (only in the child's env, never in our
   process's logs) and `CLAUDE_AGENT_SDK_CLIENT_APP=crypto-takeover`. Its prompt (English):
   the cloud session `<machine>` stopped (its lease is N minutes old); you run unattended on the
   laptop on the Console API credit with a budget of $X; sync, read AGENTS.md and
   docs/HANDOFF.md; mark on the work board that machine `win-naji-agent` took over the tasks of
   `<machine>`; continue them in order, committing after each finished step and syncing; never
   wait for the user; never deploy to the router except through `scripts/sync_state.py deploy`;
   when your budget nears its end, write the state into docs/HANDOFF.md "Now", commit and sync,
   then stop. While a run is active, `takeover.py` pushes its own lease
   `refs/heads/sync-lease/win-naji-agent` every 5 minutes (same commit chain as lease.sh) so a
   returning cloud session sees it. Every message is logged (text and one-line tool summaries,
   costs) to `.cache/agent-sdk/takeover-log/<run number>.log` (mirrored by the sync, so the cloud
   can read it later); the log never holds the key.
4. Spending caps and config: `.cache/agent-sdk/takeover.json` (mirrored; humans and AIs may edit):
   `{"enabled": true, "watch_machines": ["cloud-*"], "lease_timeout_minutes": 45,
   "poll_minutes": 5, "run_cap_usd": 15, "daily_cap_usd": 40, "total_cap_usd": 200,
   "model": null}`. The spend ledger (per-run cost from `ResultMessage.total_cost_usd`, an
   estimate) lives on the laptop only: `%LOCALAPPDATA%\crypto-takeover\spend.json`. A run is
   refused (logged) when a cap is reached; the daily cap resets at local midnight. Invalid config:
   refuse to run, log why, keep watching.
5. Docs: a short `README.md` in `.cache/agent-sdk/` (English, plus 6-10 plain Arabic lines for the
   user: what happens automatically, how to stop it (create TAKEOVER_OFF or set enabled false),
   how to change the caps, how to store the key once).

## Quality bar
- `.cache` is outside the repo's ruff/mypy/pytest gate, but write it as if it were inside: typed,
  small functions, explicit `encoding="utf-8"`, no shell=True, list argv. Unit tests in
  `.cache/agent-sdk/tests/` (stdlib unittest, run with `python -m unittest discover -s
  .cache/agent-sdk/tests -t .cache/agent-sdk`) that fake git, the clock, DPAPI and the SDK client:
  lease ages and the GONE rule (no lease, one fresh, all stale, mixed machines), caps (run, daily
  reset, total), kill switch, config errors, the stop-on-fresh-lease interrupt, the log never
  containing the key (plant a fake key in env and grep the log), the lease commit chain being
  fast-forward, the XML settings. lease.sh: a test that runs it once against a temp bare origin
  with a fake transcript folder (active and inactive cases), with the interval overridable by env.
- Use only documented `claude_agent_sdk` names (verified in a cloud venv on 2026-10-17:
  `ClaudeSDKClient` with connect/query/receive_response/interrupt/disconnect; `ClaudeAgentOptions`
  fields cwd, permission_mode, model, resume, max_budget_usd, env; messages AssistantMessage,
  TextBlock, ToolUseBlock, ResultMessage with session_id, total_cost_usd, is_error, result,
  errors, terminal_reason). Install `claude-agent-sdk` into a scratch venv under /tmp to import and
  test (pypi is reachable); the SDK cannot make real calls here (no key): fake the client.
