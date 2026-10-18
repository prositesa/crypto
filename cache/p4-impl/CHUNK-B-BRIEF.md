# P4 chunk B: brief for every engineer (written by the lead, 2026-10-18)

PROJECT ROOT C:/Users/NSDAA/CRYPTO (Windows laptop `win-naji`; git; branch main). Product: an
autonomous multi-AI crypto trading program, Linux only, running in a container on the user's
MikroTik router. Sole product spec docs/spec/master-prompt.md (Phase 4 = risk engine);
docs/spec/RULES-PRECEDENCE.md and docs/spec/readme-answers.md record precedence and every
decision of the user. Read AGENTS.md first (rules for every AI).

THE PLAN: .cache/p4-design/PLAN.md (1820 lines). Authoritative. Read in full: lines 1-358
(conflicts resolved, architecture, STANDING LAWS AND THE GATE), lines 1250-1525 (starting hard
limits, hardening round, hand-off interfaces, runtime cost, planner decisions), then EVERY
AMENDMENT after line 1525 (1-9; they are the user's later decisions and bind the tasks they
name; AMENDMENT 8 = the SAFE BOX ceiling guard, AMENDMENT 9 = the COIN-M collateral allowance,
both appended on 2026-10-18), then your own task text. The design behind AMENDMENT 8 is
.cache/si-design/PLAN.md (sections 4.5-4.7 and 6); behind AMENDMENT 5 .cache/mv-design/PLAN.md.

State of the tree: Phase 4 R0-R7 are DONE and committed (src/trader_domain/risk_*.py,
tests/unit/risk/), plus the chunk A review fixes. The multi-venue MV0/MV1 types exist
(src/trader_domain/venues.py). MV14 (the AGGREGATE layer, a multi-venue lane task) is NOT built
yet; keep RiskScope AGGREGATE wherever the plan asks for it but do not build MV14 itself.
Look at `git log --oneline -15` and the existing risk modules before writing code; reuse them.
docs/HANDOFF.md (board row "Phase 4 R5, R6, R7 ...") lists open points left by chunk A for R9
(choose_leverage's position-stress term; F-R7-2 margin type and leverage on
ReservationView/WorkingEntry for R11; F-R7-3 reference capital for CONTROLLED LIVE from R8/R11).

LAWS (in addition to the plan's section 3):
- NO git writes at all (no commit, add, stash, reset, checkout, revert, clean). The lead commits.
- Scratch only under .cache/p4-impl/<your task>/. No downloads, no new dependency.
- Never touch the router, any SSH host, any real key, the vault. No order, cancel, leverage,
  margin-type, transfer or withdraw code; no new signed request; no network except what the
  plan's own user check names.
- Never leave background processes or Docker containers running.
- Do not edit scripts/linux_ledger.json, Phase 1-3 behaviour or their tests (except where the
  plan says so), and never weaken a test, tripwire or contract to get green.
- Text I/O explicit utf-8; ctl output ASCII.

THE GATE (authoritative, ~17 minutes, run it in the foreground with a 600000 ms timeout per call
or in the background and wait for it):
  C:/Python314/python.exe -I scripts/linux_gate.py gate --label P4-<TASK>
Result: .cache/linux-gate/P4-<TASK>/run-<n>/summary.json ("verdict": "GREEN" is required;
failures.json and pytest-A.log/pytest-B.log show what failed). For quicker iteration use
  C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- tests/unit/risk -q
and `linux_gate.py tool` for ruff/mypy/lint-imports. The full gate MUST end GREEN before you
return. Mutations: the plan's procedure with .cache/p4-impl/mutate.py (read it; it backs up,
mutates, runs named tests in the Linux runner, restores and checks the hash). Every mutation in
your task's list must be killed; a survivor means you strengthen the tests.

RETURN (your final message, plain text, concise): complete yes/no; files changed; public names;
gate label, run and verdict with the pytest counts; one line per mutation (edit -> killing test
id or SURVIVED); deviations from the plan with reasons; not_done (exactly what is left).
Set complete=yes ONLY when every item of your task is done and the full gate is GREEN.
