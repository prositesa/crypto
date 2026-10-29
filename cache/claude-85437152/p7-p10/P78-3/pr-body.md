Lane P78, slice P78-3-providers (Claude 85437152). The Claude-ownable runtime pieces of phases 7 (Claude) and 8 (Gemini/agy) from the P78-2 design note (`.cache/claude-85437152/p7-p10/P78-2-design/design.md`, section 11, tasks T1-T6), plus the M§80 status mapping and canary parsing. No SAFE BOX, attestd, deploy/router, Phase 6 runner or PR #31 file is touched; nothing runs a real CLI, a router step, a sign-in or a provider call.

## What is in it

| Commit | Task | What |
|---|---|---|
| `a5bbee00c` | rev 2 | cherry-pick of `a551ce7b6` from `claude/p7-p8-docs` (#42): token-shape class cells, special-bit ancestors, agy uid 0 refused |
| `92ae35516` | T1 | `tests/unit/brain/fakecli/`: one stdlib driver `fake_cli.py` that replays any claude_cli/agy_cli process fixture (S01-S26, K01, K02) byte for byte, `behaviours.json` (sleep_s, ignore_sigterm, grandchild_setsid, stderr/stdout floods, read_stdin, raise_signal), `write_fake()` writing a `#!` launcher (mode 0755, interpreter and config baked in, no shell in between), an observation record (argv, env names with allow-listed values only, cwd, fds, stdin sha256, pid/pgid/sid, grandchild) and a ready descriptor so a harness never sleeps |
| `9dcbc3f14`, `7912e1aad` | T2 | login-screen corpus L01-L21 for both providers under `tests/fixtures/brain/<provider>/login/` (outside the B5 glob) + `LOGIN.md`; secret-shaped inputs are slots; the files pass the B5 `FORBIDDEN_SHAPES` scan |
| `97ba7eb6a`, `4f06a5b3d` | T3 | `tests/unit/brain/data/account_entry_matrix.json` (113 rows, `expect.oracle` vs `expect.helper`, the one pinned divergence: an account-owned ancestor) + `test_account_matrix.py` (also real `lstat` on Linux tmp trees) |
| `f1943d09f` | T4 | `trader_domain/brain_canary.py`: `brain.canary.v1` schema (golden file, pinned sha256) and `parse_canary(text, nonce)` |
| `1252f6c1b` | T5 | two `AGY_SPEC.unverified` rows (telemetry and auto-update not proven); decider pins unchanged |
| `0101a4bbd` | M§80 | `trader_domain/brain_status.py` (five statuses, B7 tile, outcome/probe/canary mapping) + `providers/claude/status.py`, `providers/gemini/status.py` (the runner's `status.report` from parsed `--version` / `auth status`) |

## Deviations from the design note (for the lead)

- T4 is a new L0 module `brain_canary.py`, not an edit of `brain_outputs.py`: no HANDOFF lease was recorded for the P9-lane file, and the design prefers a separate constant (the canary is a probe, not an `OutputSchemaId`). The P9 lane can replace `runtime.py`'s ad-hoc check with `parse_canary`.
- The branch carries a cherry-pick of `a551ce7b6` (rev 2, still only on #42), because T3 needs the agy uid-0 refusal and T6 re-runs the rev 2 rows.
- T1 adds a `stdout_flood_bytes` behaviour (S21 writes past the 4 MiB cap) and a `ready_fd` config key (no sleep-based synchronisation, which the repo's lint bans).
- T7 (doc corrections) is not done: it waits for ROOT's acknowledgement of D1/D2.

## Checks on head `4f06a5b3d` (evidence `.cache/claude-85437152/p7-p10/P78-3/`)

- Linux leg B, focused (the 6 new test files, `test_specs`, `test_cli_parsers`, both prep tests, `scaffold/test_layout`): 1133 passed, 0 failed, 0 skipped, GREEN (`linux-focused.log`).
- Linux leg B, broad `tests/unit/brain tests/architecture tests/unit/scaffold`: 5462 passed, 0 failed, 0 skipped, GREEN (`linux-broad.log`).
- Windows, focused: 1114 passed, 19 skipped (the Linux-only signal/fork/lstat cases). Windows `tests/architecture`: 1234 passed, 1 failed (`test_native_fixture_uses_the_pinned_plugin...`, Windows-only, fails identically on an `origin/main` export: `windows-preexisting-on-main.log`, together with the 9 Grok S09 owned-pipe cases of `test_fixture_conformance.py`).
- ruff check, ruff format --check, mypy --strict on all 20 changed Python files: clean.
- Mutations (`mutations.json`): 66 mutants on scratch copies (`git archive` of the head), each restored byte-exact (sha256 asserted): 66 KILLED. B5 M01-M04, M23, M27, M31 (spec row and state effect), M61, M68; B6 rows M19, M22, M24 (agy and claude), M28, M29; rev 2 rows R06 x3, R09, G0; T1 F1-F4 (F3 on Linux); T2 11 mutants against `test_login_corpus.py` alone; T3 13 against `test_account_matrix.py` alone; T4 C1-C3; 14 on the status mapping and probe reports. The 20 plan and fake-CLI mutants were also run on Linux leg B: all KILLED.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
