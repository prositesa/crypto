# Claude session 85437152 continuation notes (2026-10-22)

Follows .cache/p4-impl/R11/claude-completion-20261022/PLAN.md (C1-C9) with defaults D1-D10
(standing rule "take the recommended defaults", readme-answers). Gap map: workflow
wf_99265597-6c8 (read-only); slices P4-00..P4-31 saved in slices.json beside this file.

Where the code is written: the app runs this session in the worktree
C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f and its edit hook refuses
Edit/Write in the original checkout, and the session folder cannot be moved. So code is written in
that worktree (same commit as main), committed on branch claude/project-status-remaining-dd262f,
and main is fast-forwarded to the same commit (git merge --ff-only) before the whole gate runs in
the original checkout. No other checkout is created.

Windows iteration in the worktree needs PYTHONPATH=<worktree>\src (the venv's editable install
points at the main checkout). linux_gate.py pytest/gate run fine from the worktree (986 files).

Gate overlap rule (verified in scripts/linux_gate.py:1367-1400): each container copies the
read-only /src mount into /work during "snapshot" and runs pytest in /work only, so tracked
edits made after all containers printed "===== install" do not reach a running gate.
scripts/linux_ledger.json and scripts/linux_gate.py are never edited while a gate runs.

Docker Desktop must be started detached (explorer.exe "C:\Program Files\Docker\Docker\Docker
Desktop.exe"): started from an assistant session it dies when that session ends (run-0001 and
run-0002 of R11-SCOPE-NATIVE-EMPTY-CANONICAL).
