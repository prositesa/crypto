# MV-03: Whether the brain tests iterate ContractVenue

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :95 (K19), :2066 (U-22)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **NOT WEB-VERIFIABLE (needs the MERGE-A / main gate run)**

## Question

Do the brain worktree's tests iterate the ContractVenue enum (so that appending members in MV0 would change them)?

## Answer

A repository fact, not a web fact; no test was run. Read-only repository observation on 2026-10-23 (grep, no gate): the brain worktree C:/Users/NSDAA/CRYPTO-brain no longer exists, and brain stage A is on main (commit 9956bf27 'feat: brain stage A (B0-B5)'). In the worktree project-status-remaining-dd262f, tests/unit/brain/pack_builders.py:98 uses ContractVenue.USD_M as a value and no file under tests/unit/brain iterates the enum; the iterations that exist are in MV-owned tests (tests/architecture/test_venue_static.py, tests/unit/domain/*, tests/unit/risk/test_venue_inputs.py). This is evidence for the gate, not a gate result.

## Sources (accessed 2026-10-23)

None on the web: this fact cannot be settled by an official web page (see the verdict).

## What it changes in the plan

K19's 'reaches the brain worktree at MERGE-A' is out of date: the worktree is retired and the code is on main, so the check is the normal main gate of the task that appends the members. No web change.

## Still open / settled by

The main gate (formerly the MERGE-A gate).
