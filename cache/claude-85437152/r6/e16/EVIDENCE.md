# P5 E16 lane evidence (Claude 85437152, win-naji), 2026-10-30

Branch claude/p5-e16-control (from origin/codex/p5-e15-paper-venue 117639e28); PR #55 (draft, into main).

Linux gate (scripts/linux_gate.py pytest, laptop Docker, Python 3.14.8):
- E16-A: leg A, tests/unit/control + tests/unit/execution/test_emergency.py + tests/security/test_live_unreachable.py: 249 passed (GREEN).
- E16-A-arch: leg A, tests/architecture + tests/security with -x: 941 passed, then 1 failure, HYG-2 (a mutable global _VENUE_ORDER dict in execution/emergency.py). Fixed in 6834ad409 (immutable tuple).
- E16-A-arch2: leg A, test_tripwires + test_venue_static + test_working_limits_writers + tests/security + test_emergency: 569 passed (GREEN). Together with the 941 earlier passes, the whole architecture + security suite on leg A is green after the fix.
- E16-B: leg B, tests/unit/control + test_emergency + tests/security + test_import_contracts + test_exec_static + test_tripwires at 6834ad409: 855 passed (GREEN).

Not run: full gate, arm64, container, the SimExchange RC-FT runs, router (none required).
