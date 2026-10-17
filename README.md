# sync-state

This orphan branch is written by `scripts/sync_state.py` only. It mirrors the git-ignored
working folders of the project between the machines that work on it (the laptop, cloud
sessions, other AIs):

- `cache/`         = `<repo>/.cache/` (without `.cache/sync-router/` and the tool caches)
- `wf/`            = `<repo>/_wf/`
- `router/`        = `<repo>/.cache/sync-router/` (deploy manifest, router inventory)
- `claude-memory/` = the Claude Code memory folder of the project (never the transcripts)
- `machines/<machine>.json` = what each machine saw on its last sync (written by that machine)

NEVER merge this branch into `main` or any code branch and never check it out in the project
working tree: it shares no history with the code. Every earlier version of every file stays in
the history of this branch.

Use: `python -I scripts/sync_state.py sync` (or `status`, `deploy`, `watch`); the docstring of
the script explains every command.
