@AGENTS.md

## Claude Code specifics

- The hooks in `.claude/settings.json` run `scripts/sync_hook.sh start` when a session starts or
  resumes and `scripts/sync_hook.sh stop` after every reply, on a machine that has been enrolled
  by its first manual `sync` (the file `.git/sync-state/machine` exists). Both never fail the
  session; read what the start hook prints. Without the hooks (another tool, a worktree, a
  machine not enrolled yet) run the sync of AGENTS.md section 1 yourself as your first command.
- Orchestration scripts live in `_wf/` (mirrored through `sync-state`). A workflow run that was
  cut off by a usage limit is NOT resumed blindly: first compare the tree with what the run
  expected (`docs/HANDOFF.md` records the state each open run was started from).
