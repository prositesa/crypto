Lane P78, slice P78-3-providers (Claude 85437152). The Claude-ownable runtime pieces of phases 7 (Claude) and 8 (Gemini/agy) from the P78-2 design note (`.cache/claude-85437152/p7-p10/P78-2-design/design.md`, section 11, tasks T1-T6), plus the M§80 status mapping and canary parsing. No SAFE BOX, attestd, deploy/router, Phase 6 runner or PR #31 file is touched; nothing runs a real CLI, a router step, a sign-in or a provider call.

## What is in it

| Commit | Task | What |
|---|---|---|
| `a5bbee00c` | rev 2 | cherry-pick of `a551ce7b6` from `claude/p7-p8-docs` (#42): token-shape class cells, special-bit ancestors, agy uid 0 refused |
| `92ae35516` | T1 | `tests/unit/brain/fakecli/`: one stdlib driver `fake_cli.py` that replays any claude_cli/agy_cli process fixture (S01-S26, K01, K02) byte for byte, `behaviours.json` (sleep_s, ignore_sigterm, grandchild_setsid, stderr/stdout floods, read_stdin, raise_signal), `write_fake()` writing a `#!` launcher (mode 0755, interpreter and config baked in, no shell in between), an observation record (argv, env names with allow-listed values only, cwd, fds, stdin sha256, pid/pgid/sid, grandchild) and a ready descriptor so a harness never sleeps |
| `9dcbc3f14`, `7912e1aad`, `6183eda96` | T2 | login-screen corpus L01-L26 for both providers under `tests/fixtures/brain/<provider>/login/` (outside the B5 glob) + `LOGIN.md`; secret-shaped inputs are slots; the files pass the B5 `FORBIDDEN_SHAPES` scan |
| `97ba7eb6a`, `4f06a5b3d`, `7eb8d4a07`, `c4038d2a7`, `7c1629f52` | T3 | `tests/unit/brain/data/account_entry_matrix.json` (142 rows, `expect.oracle` vs `expect.helper`, the one pinned divergence: an account-owned ancestor) + `test_account_matrix.py` (also real `lstat` on Linux tmp trees) |
| `f1943d09f`, `f18d3f118` | T4 | `trader_domain/brain_canary.py`: `brain.canary.v1` schema (golden file, pinned sha256) and `parse_canary(text, nonce)` |
| `1252f6c1b` | T5 | two `AGY_SPEC.unverified` rows (telemetry and auto-update not proven); decider pins unchanged |
| `0101a4bbd`, `93c7dbd3b` | M§80 | `trader_domain/brain_status.py` (five statuses, B7 tile, outcome/probe/canary mapping) + `providers/claude/status.py`, `providers/gemini/status.py` (the runner's `status.report` from parsed `--version` / `auth status`) |

## Review round r2 (findings of the P78-3 review, all 12 handled)

- `providers/claude/status.py`: a refused Claude version's `auth status` text is no longer read; the report's `signed_in` and `auth_method` stay UNKNOWN (`None`), as the module docstring always said. Pinned in `test_another_claude_version_wins_over_any_sign_in` (`93c7dbd3b`).
- Probe reports: every Claude and agy report now has its account id, tree digest and observation time pinned (installed and not installed), and the unreadable-version check before the missing-tree check (`93c7dbd3b`).
- `probe_display`: a missing CLI and a refused version are Unavailable even when signed out (two new rows, `93c7dbd3b`).
- Canary: DEL refused, `!`, `~` and a one-character nonce pass, `ok` judged before `echo` (`f18d3f118`).
- Fake CLIs: launcher mode checked against the literal 0o755, a negative flood refused, the driver's own `raise_signal` refusal run as a child process (in-process it would signal the runner) (`98b3bbeec`).
- Account matrix, 29 new rows (113 -> 142): 21 rows with two faults (kind before mode, mode before owner, an ancestor's owner before its mode), 4 account-owned ancestors without their owner's traverse bit (0600, 0655: oracle `ancestor_mode`, helper `ancestor_owner`, still the D1 divergence), and the account uids -1 and `true` (4) (`7eb8d4a07`, `c4038d2a7`, `7c1629f52`).
- Login corpus: L22 (40-character mixed run is token-shaped), L23 (39 is not), L24 ("Passwordless" is no prompt), L25 ("Passwords:" is one), L26 (a token-shaped run inside an allowed URL is not reported). `brain_cli._PASSWORD_PROMPT` now also matches the plural (`passwords?`, `passphrases?`, still whole words): proposed decision below (`6183eda96`).

## Deviations from the design note (for the lead)

- T4 is a new L0 module `brain_canary.py`, not an edit of `brain_outputs.py`: no HANDOFF lease was recorded for the P9-lane file, and the design prefers a separate constant (the canary is a probe, not an `OutputSchemaId`).
- The branch carries a cherry-pick of `a551ce7b6` (rev 2, still only on #42), because T3 needs the agy uid-0 refusal and T6 re-runs the rev 2 rows.
- T1 adds a `stdout_flood_bytes` behaviour (S21 writes past the 4 MiB cap) and a `ready_fd` config key (no sleep-based synchronisation, which the repo's lint bans).
- T3 asks for "the call_refusal order on Linux tmp trees owned by the test uid". Only agy's `call_refusal` runs on a real tree (`test_gemini_call_refusal_order_on_a_real_tree`, `test_gemini_refuses_an_entry_another_uid_owns_on_a_real_tree`). Claude's `call_refusal` also judges every ancestor up to `/`, and a tmp tree's ancestors (the sticky `/tmp`) refuse, so `test_claude_judges_on_real_lstat_views` runs Claude's entry judges over real `view_of` observations instead. Claude's order is pinned with `os.lstat` monkeypatched in `test_prep_claude.py`: `test_only_lstats_in_trusted_path_order_and_never_opens_or_follows` and `test_no_descendant_access_beyond_the_first_refused_entry`.
- T7 (doc corrections) is not done: it waits for ROOT's acknowledgement of D1/D2.

## Proposed decision (lead)

- A plural "Passwords:" / "passphrases" prompt is a password prompt (fail closed). Implemented in `brain_cli._PASSWORD_PROMPT` and pinned by corpus cell L25; revert both if the lead decides otherwise.

## Handover to the P9 lane (PR #31, head `18bcba079`)

Cited by function, not by line (the design-time lines of `3abde9de4` moved):
- In `src/trader/agent/brain/runtime.py`, `_probe` still checks the canary answer ad hoc (`loads_strict`, then `set(answer) == {"ok", "echo"}`, `answer["ok"] is True` and `answer["echo"] == pending.queued.job.probe_echo`). Replace that block with `good = parse_canary(result.output_json, pending.queued.job.probe_echo) is None` (`trader_domain.brain_canary`); `brain_status.canary_display` gives the M§80 status of the result.
- At the non-DECISION branch that raises `RuntimeRefusedError("CORE_CANARY_ECHO_REQUIRED")` (today only `type(job.probe_echo) is not str or not job.probe_echo`), add the nonce bound `parse_canary` enforces: 1 to 64 printable ASCII characters (`[\x21-\x7e]{1,64}`), so a nonce core could not have drawn is refused when the job is accepted, not as a `ValueError` in `_probe`.

## Checks on head `7c1629f52` (evidence `.cache/claude-85437152/p7-p10/P78-3-r2/`; r1 evidence stays in `P78-3/`)

- Linux leg B, focused (the 6 new test files, `test_specs`, `test_cli_parsers`, both prep tests, `scaffold/test_layout`): 1201 passed, 0 failed, 0 skipped, GREEN (`linux-focused.log`).
- Linux leg B, broad `tests/unit/brain tests/architecture tests/unit/scaffold`: 5530 passed, 0 failed, 0 skipped, GREEN (`linux-broad.log`).
- Windows, focused: 1181 passed, 19 skipped (the Linux-only signal/fork/lstat cases). Windows `tests/architecture`: 1234 passed, 1 failed (`test_native_fixture_uses_the_pinned_plugin_and_its_own_complete_product_mirror`, the Windows-only failure r1 reproduced on origin/main). A Windows run of all of `tests/unit/brain` is not usable on main either: `test_journal.py` and `test_provider_book.py` cannot be collected there (`os.O_DIRECTORY`), and `test_runner.py::test_local_in_flight_refusal_does_not_switch_accounts_and_releases_afterwards` hangs on this head and on an export of origin/main `49bafc04c` alike (`windows-test_runner-hang-head-and-main.log`); Linux passes it.
- ruff check, ruff format --check, mypy --strict on all 21 Python files this branch changes against main: clean.
- Mutations (`mutations.json`, one verdict per mutant and runner, each on a `git archive` copy, restored byte-exact with sha256 asserted): 120 KILLED, 2 EQUIVALENT, 1 LINUX_ONLY. Review mutants RV-P1, RV-P2, RC1-RC5, RS1-RS3, RSC2-RSC5, RSG1-RSG6, RF1, RF2, RFC1, RP1-RP10, RL1-RL5 and the inverse of RSC1 (the r1 code) all KILLED, the matrix and corpus ones against `test_account_matrix.py` or `test_login_corpus.py` alone; RF2, RFC1, RFC2, RP1, RP2, RSC1-inv and the plural mutant also on Linux. RP5 and RP6 survived the matrix alone at `c4038d2a7` (killed only by the prep tests) and are KILLED by the matrix at `7c1629f52`. The 66 r1 engineer mutants were re-run on `c4038d2a7` (65 as they were; L-M68 rewritten for the r2 regex as L-M68r2, KILLED): all KILLED except F3 (its killer is Linux-only; KILLED on Linux) and SC-order, now EQUIVALENT: a refused version's status is never read, so its reason and the version's can no longer both be set; the precedence stays pinned by the combined mutant SC-order-and-read (KILLED).

## Evidence correction (r1)

The r1 text said the Windows-only failures (`test_native_fixture_uses_the_pinned_plugin...` and the 9 Grok S09 owned-pipe cases) fail identically "on a git-archive export of origin/main `da81f6d18`". The export was of origin/main `8e4b593a3` (`P78-3/main-copy-head.txt`), which has the same code as the merge-base `da81f6d18`: `git diff --stat da81f6d18 8e4b593a3` shows only `docs/HANDOFF.md` (7+, 8-). The r1 result there: 10 failed, 366 passed (`windows-preexisting-on-main.log`).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
