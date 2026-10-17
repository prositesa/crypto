@AGENTS.md

## Claude Code specifics

- Your first command in every session, new or resumed, is the sync of AGENTS.md section 1
  (`scripts/sync_hook.sh start` prints a short report suited to a session; it never fails).
- Orchestration scripts live in `_wf/` (mirrored through `sync-state`). A workflow run that was
  cut off by a usage limit is NOT resumed blindly: first compare the tree with what the run
  expected (`docs/HANDOFF.md` records the state each open run was started from).
