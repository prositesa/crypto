# P78-2: runtime design note for phases 7 (Claude) and 8 (Gemini) under brain AMENDMENT 6

Status: DESIGN NOTE, read-only slice. Written 2026-10-29 by Claude 85437152, lane P78, slice
P78-2-design, branch `claude/p7-p8-docs` (head unchanged at `c77997d1bef0f2e5e541c2df2403c5389e4e82c6`;
this slice writes no tracked file). Decisions D1-D4 below are PROPOSALS: the ones that touch
SAFE_BOX / IMAGE / Phase 6 files take effect only when ROOT (Codex, owner of phases 5 and 6)
acknowledges them in HANDOFF (section 9 gives the text for the lead to post). Nothing here is a user
decision; none is needed for this note.

Sources read for this note (exact refs, all fetched 2026-10-29):

| Ref | Commit |
|---|---|
| origin/main | `59b7848bd8ec9f4ee3e4282dc1bb3d6c567d6d53` (only HANDOFF lines differ from the lane base) |
| lane `origin/claude/p7-p8-docs` | `c77997d1bef0f2e5e541c2df2403c5389e4e82c6` |
| PR #31 `origin/codex/p9-ensemble` | `3b8b5c24a739f86e3a84079f0b9d9d7a4e885674` |
| PR #25 `origin/codex/p6-supervisor-runtime` | `101593c920ab1612ce63531b9e24786333faf13c` |

Blob pins of the files the decisions rest on (`git hash-object` in the lane worktree):
`providers/claude/prep.py` e26ab7ad, `providers/gemini/prep.py` 5838d17f,
`deploy/router/brain_spawn_helper.py` d21d9c4c, `trader_safebox/attestd/server.py` 4d509aa4,
`attestd/data/deciders.toml` dbdd01ba, `attestd/spawn_profile.py` ae06d2e7,
`supervisor/runner.py` 6a873391, `supervisor/attest_client.py` 7dcda59a.

Plan sections read whole: brain PLAN B6 (`.cache/brain-design/PLAN.md:857-946`), AMENDMENT 6
(`:1565-1579`), section 5.2 (`:399-432`), section 8 mutation list (`:1381-1391`); SI plan 4.7
(`.cache/si-design/PLAN.md:782-798`) and the class table 4.9 (`:916-928`); readme-answers rows
"Gemini works with the other brains, not alone" (`docs/spec/readme-answers.md:148`) and the two
2026-10-29 sections (`:1330-1361`); maps `p7p8_map.md` (corrections first) and `p9p10_map.md`.

---------------------------------------------------------------------------------------------------

## 0. Summary

1. Under AMENDMENT 6 the only process that can look inside an account home `/home/ai/<id>`
   (0700, owned by ai-claude 1101 / ai-agy 1102) is root. attestd (1120) and the runners
   (brn-claude 1131, brn-agy 1132) get EACCES on any entry below the home. The only root code is
   the IMAGE helper (`deploy/router/brain_spawn_helper.py`, a standalone standard-library script).
   SAFE_BOX may not import `trader_harness` (AR-SB-01, `pyproject.toml:563-568`), and IMAGE root must
   not import SERVICE-class code (SI 4.9 classes). So `prep.call_refusal` can never get a production
   caller as written. **D1:** the declared account entries become SAFE_BOX DATA rows in
   `deciders.toml`; the IMAGE helper is the single production enforcer (root `lstat` only, on every
   launch); the environment half goes to attestd's `spawn_profile` (table load) and the helper's
   `_invocation`; `providers/claude|gemini/prep.py` become the differential oracle and lose their
   filesystem walkers and credential-file literals when PRV-02 / SCOPE-PROVCRED is enforced.
2. **D2:** the PTY sign-in relay is owned by attestd. The helper opens the PTY and spawns the frozen
   login argv as ai-<id>, then passes the master fd to attestd by SCM_RIGHTS (SI 4.7, line 792).
   attestd applies the input gate (code bytes plus `\r` plus menu keys only, at most 3 attempts)
   and the output gate (URL host allow-list, password prompts in English and Arabic, token-shaped
   text). It forwards only relay events; the runner never holds raw PTY bytes. The detectors are
   pinned copies of `brain_cli.check_login_url`/`extract_login`, held to them by parity tests on a
   login corpus that Claude supplies.
3. **D3:** parsing and classification stay in the L0 `trader_domain.brain_cli` (Claude-ownable,
   mutation-tested M01-M04, M23, M27, M31, M61, M68). attestd returns a `CallOutput` reply. The
   stdout/stderr bytes it owned go in a sealed memfd with their sha256 (the 512 KiB reply bound
   cannot carry the 4 MiB stdout cap). For the attested kinds, attestd also extracts the answer
   with a minimal pinned extractor.
4. **D4:** the agy settings writer is the root helper, not attestd: attestd (1120) cannot write
   into `/home/ai/agy`, so the SI 4.7 text "applies the agy settings.json itself" cannot work as
   written. The settings are toolPermission=strict and useG1Credits=false. Telemetry-off has no
   proven mechanism (the current schema ignores `enableTelemetry`), so it is not claimed. It stays
   UNVERIFIED, with the B10 egress allow-list as the only control. Auto-update-off rests on the
   environment switch plus structural guards (a root-owned tree, the per-launch tree digest,
   egress), and a B12 capture proves it.
5. Eight contract gaps block the Claude/agy path beyond the B6 list (section 2). The biggest: the
   `call.run` kind type is the attested-only `wire.CallKind`. A FORECASTER call is the one that
   makes the B12 acceptance "PREDICTION records from Claude, then Gemini". It cannot be expressed
   today, and neither can PROBE/canary, STATUS or VERSION.
6. The Gemini single-repair rule lives in PR #31 `src/trader/agent/brain/cycle.py`
   (`_repair_message`, `_repair_available`, `_one`, lines 517-555). Its key is `episode.max_repair`
   (`src/trader/config/brain_keys.py:115`, default 1, range 0..1). It is provider-agnostic and
   applies to agy as to every brain. What is missing is an agy-specific regression test built from
   the CAPTURED s02 behaviour, plus the discussion-round repair and seat fallback (B9, not built).
   Both belong to the P9 lane (section 8).
7. The next slice (P78-3, section 11) is entirely Claude-ownable: fake CLIs, a login-screen corpus,
   an account-metadata oracle matrix, the L0 canary schema, unverified rows for agy telemetry and
   auto-update, and the B5 and B6 mutation tables for the Claude-owned surface. It touches no ROOT
   file.

---------------------------------------------------------------------------------------------------

## 1. The AMENDMENT 6 call path today

`core (1001)` -> `brain.sock` -> `runner brn-<id> (1131/1132)` -> `attestd.sock` -> `attestd (1120)`
-> helper socket -> `root IMAGE helper (0)` -> fork/setpriv/prlimit -> `CLI as ai-<id> (1101/1102)`;
the helper hands the stdio pipe ends (or the PTY master) to attestd by SCM_RIGHTS; attestd drains,
hashes, attests where the kind requires it, and replies to the runner; the runner returns
`BrainCallResult` to core.

| Layer | File(s) on main | State | Owner |
|---|---|---|---|
| Core B7/B8 (link server, provider book, budgets, cycle, pool, canary gate) | PR #31 only: `src/trader/agent/brain/{budget,cycle,pool,routing,runtime,settings}.py`, `config/brain_keys.py`, `sys/service/brain*.py`; main has `providers_state.py` | DRAFT PR #31, P9 lane (Claude since 2026-10-29) | P9 lane |
| Runner | `src/trader_harness/supervisor/{runner,link,env,attest_client}.py` | bounded: admission, prompt guard, env preflight, response correlation; `CallPort` has no concrete transport; `attest_client.CallContext` accepts `GROK_CLI` only (`attest_client.py:236,254`) and DECISION only (`:244` "PROBE invocation mapping is not implemented"); no `__main__`, no process_guard | Phase 6 (docstring "Phase 6 (AR-P-06)"; HANDOFF rows 182, 266) = ROOT |
| attestd | `src/trader_safebox/attestd/{server,protocol,slots,spawn_profile,call_fault_execution,tool_watch}.py`, `data/deciders.toml` | peer auth, one-frame admission, slot leases, profile table; `ExecutionPort` has no concrete implementation (`server.py:39`); a refusal sends no body; replies are `AttestFrame` or Grok `CallFault TOOL_EVENT` only | SAFE_BOX, ROOT |
| Root helper | `deploy/router/brain_spawn_helper.py` | process kernel present: staging, sealed exec context, setpriv/prlimit, pgid, RSS poll, deadline, TERM then KILL of the group, fd handoff, cleanup; entry point HELD (`_main` raises; no `RootPolicy` implementation, no accept loop) | IMAGE, ROOT |
| Root supervisor brain table (B10) | PR #25 `deploy/router/supervisor.py` | has no attestd, spawn-helper or brn/ai uid rows yet (grep of PR #25: no `attestd`, `spawn_helper`, `1101`, `1131`) | IMAGE, ROOT (PR #25) |
| CLI install | `/data/bin/claude_cli/2.1.292`, `/data/bin/agy_cli/<pin>` | not installed; `tree_sha256 = ""` in deciders, `None` in `brain_specs` | B10, user download approved 2026-10-29 |
| L0 | `trader_domain/{brain_specs,brain_cli,brain_wire,brain_outputs}.py` | specs, parsers, classifier, sign-in screen reader, wire models: on main and gated | Claude-ownable rows (claude_cli, agy_cli) |

---------------------------------------------------------------------------------------------------

## 2. Contract gaps found while mapping (beyond the B6 item list)

| # | Gap | Evidence | Consequence | Owner |
|---|---|---|---|---|
| G1 | `call.run` can carry only attested kinds | `protocol.py:157` `kind = wire.CallKind(...)`; `wire.CallKind` = FINAL, RISK, BULL, BEAR, ARMING, DRILL_CONSENT, CODE_REVIEW (`trader_safebox/wire.py:176`, mirrored in `trader_domain/guard_wire.py:297`); `server._produce` always calls `attestation.submit` | FORECASTER (B8 cycle, B12 acceptance), PROBE (canary), STATUS (`claude auth status`), VERSION (`--version`) cannot run through attestd at all | ROOT (SAFE_BOX) |
| G2 | No reply for an executed call that did not answer | `server.handle_connection` returns without a body on every refusal; `ExecutionPort` returns `AttestFrame | ObservedToolFault` only; reply bound `MAX_CALL_BYTES` 512 KiB while stdout cap is 4 MiB | S01-S26 outcomes (timeout, quota, signed out, lockdown, output cap) cannot reach the runner's classifier | ROOT (SAFE_BOX) + Phase 6 runner |
| G3 | No schema or prompt source per kind in attestd | `CallRun` has six fields and no schema; `RootPolicy.render` must supply `schema` bytes | attestd needs the B2 portable schema bytes (forecast, advisor, decision, canary) as pinned SAFE_BOX data | ROOT, oracle from Claude/L0 |
| G4 | No sign-in launch mode | helper `_launch` refuses any timeout above `CLOUD_CEILING_MS` 300 s (`brain_spawn_helper.py:41,230-247`), sign-in TTL is 900 s / idle 600 s (B6); no PTY path; no frozen login/logout/status/version argv rows in `deciders.toml` (`_PROFILE_FIELDS`, `spawn_profile.py`) | `claude auth login` and the agy paste-code flow cannot run | ROOT (IMAGE + SAFE_BOX) |
| G5 | Credential-file literals in `src/trader_harness` | `claude/prep.py:27` `.credentials.json`, `gemini/prep.py:23` `antigravity-oauth-token`, `chatgpt/prep.py:31` and `grok/prep.py:21` `auth.json`; B6 makes SCOPE-PROVCRED a never-granted restricted rule; `tests/architecture/rules/contracts.py:695-701` defers PRV-02 to "Phase 6 and Phase 7" because "the path literals to forbid do not exist yet" (they exist now) | enforcing PRV-02 as planned turns all four prep modules RED; the literals belong in SAFE_BOX data | ROOT (architecture) + each prep owner |
| G6 | attestd cannot write the agy settings | SI 4.7 (`si-design/PLAN.md:791`) says attestd "applies the per-provider settings templates (the agy settings.json) itself"; `/home/ai/agy` is 0700 ai-agy, attestd is 1120 | the writer must be root (the helper) with attestd supplying the template | ROOT (IMAGE); plan text to correct |
| G7 | Runner client is Grok-only and DECISION-only | `attest_client.py:236,244,254` | Claude and agy calls cannot be submitted | Phase 6 runner = ROOT |
| G8 | `call.run` carries no deadline | the six SI 4.7 fields | attestd budgets from the role category only (`LaunchProfile.timeout_budget_ms`); the runner must enforce the request deadline by closing the connection, which attestd already treats as cancel (`server.py:214-246`, the `disconnect` task) | design fact, no change |

---------------------------------------------------------------------------------------------------

## 3. B6 item map: file and owner

Legend: CLAUDE = Claude-ownable now (`src/trader_harness/providers/claude/**`, `providers/gemini/**`,
the claude_cli/agy_cli rows and parsers in `trader_domain/brain_specs.py` and `brain_cli.py`,
`tests/unit/brain/fakecli/` (new), fixtures under `tests/fixtures/brain/{claude_cli,agy_cli}/`).
ROOT = SAFE_BOX (`src/trader_safebox/**`, `tests/safebox/**`), IMAGE (`deploy/router/**`) or the
Phase 6 runner (`src/trader_harness/supervisor/**`), all owned by Codex ROOT. P9 = Claude's P9 lane
(PR #31 files).

| B6 item | AMENDMENT 6 owner and file | On main | CLAUDE part | ROOT part | Tests / mutations |
|---|---|---|---|---|---|
| Spawn (CallSpawner) | helper `_spawn`/`_child_wrapper`/`_bridge_main` (`brain_spawn_helper.py:443-537`); attestd concrete `ExecutionPort` (helper client) | helper kernel yes; `RootPolicy`, accept loop, attestd client to helper: missing | argv/env rows `CLAUDE_ARGV` (`brain_specs.py:409`), `AGY_ARGV` (`:534`), `env_required`; the fake CLIs that observe argv/env/cwd/fds | `RootPolicy.resolve/verify_tree/render` from the SF-1-verified `deciders.toml`; root supervisor brain table (PR #25 area); attestd->helper client | T-S2, T-S3, T-S4, T-S5 (goldens `--tools ""`, `--disallowedTools "mcp__*"`, never `--bare`); M18, M20, M21, M22, M28, M66, M67 |
| Environment and forbidden names | attestd `spawn_profile._check_environment` at table load (`:145-162`); helper `_invocation` (`:369-403`) | partial: `_FORBIDDEN_ENV` has 13 names plus `_API_KEY`/`_TOKEN` suffixes, a subset of B5 `ENV_FORBIDDEN_*` (`brain_specs.py:261-298`: missing `ANTHROPIC_*`, `OPENAI_*`, `CLAUDE_CODE_USE_*`, `XDG_*`, `TRADER_VAULT_KEY*`, `GH_TOKEN` family); the helper checks HOME/TMPDIR and `LD_*`/`PYTHON*` only | the B5 predicate `env_name_forbidden` is the oracle; the `prep.environment_refusal` toggle checks stay the reference | full B5 predicate as a pinned copy plus a parity test; the helper asserts the exact static toggles (CLAUDE_CONFIG_DIR = home/.claude, DISABLE_AUTOUPDATER=1, AGY_CLI_DISABLE_AUTO_UPDATE=1, ...) | T-S1 poisoned world; M18, M19, M24, M29 |
| Pre-call account check | see D1: helper (root) from `deciders.toml` account rows | helper checks only the home itself (`_launch`: `_directory(home, cli_uid, 0700)`) | `prep.py` refusal codes and the oracle matrix (P78-3 T3) | account rows in `deciders.toml`; helper check after `_launch` and again right before fork | differential test helper vs oracle; M64, M83 |
| Slots | attestd `SlotPool` (`slots.py`), limits `max_concurrent 3`, `per_provider 1` | yes (in-process, refuse-not-queue) | none | sign-in sessions must take the same provider lease (one session per provider, a call meanwhile gets SIGN_IN_IN_PROGRESS) | M36; S19-type cancel releases the lease |
| Run-directory staging | helper `_stage`/`_write_input`/`_finish_stage` (`:338-366, 857-875`) | yes: run 0711 root, `in` root:ai 0750 with files 0640, `tmp`/`cwd` ai 0700, rmtree in `finally` | the placeholders `{system_file}`, `{schema_file}`, `{schema_json}`, `{prompt}` in the L0 rows | `RootPolicy.render` maps them to `<run>/in/system.txt`, `schema.json`, inline schema, argv prompt | T-S4; M21 |
| Output caps | attestd owned-pipe drainer | missing for claude/agy (`tool_watch.watch_owned_pipe` covers Grok DOC events only) | L0 `classify` maps `RunnerStop.OUTPUT_LIMIT` to OUTPUT_TOO_LARGE (`brain_cli.py:1121-1150`); fixture s21 | drain stdout (4 MiB) and stderr concurrently; stderr cap 256 KiB per section 5.2 needs a new `stderr_cap_bytes` row (only `raw_output_cap_bytes` and `answer_cap_bytes` exist); answer 64 KiB; on overflow send helper cancel | "10 MB on stderr, no deadlock"; M12, M14 |
| Live stop (sign-in prompt, lockdown) | attestd drainer | missing | `live_stop_reason` and `AGY_SPEC.sign_in_prompts` (CAPTURED s10/s11) as oracle | pinned `sign_in_prompts` rows; minimal live tool_use watch for claude stream-json (tool other than StructuredOutput: stop) | s11; M23 |
| Outer timeout | budget: attestd `LaunchProfile.timeout_budget_ms` (`spawn_profile.py:244`); enforcement: helper `_monitor` deadline (`:781-797`) | yes, both halves | render rules: API_TIMEOUT_MS = budget - 10 000 ms (section 5.2; `runner.py:30` keeps the preflight copy), agy `--print-timeout` = budget - 15 s (format UNVERIFIED) | render in `RootPolicy.render` with the pinned margins | s18; M17 |
| Process-group kill | helper `_terminate` (`:751-766`): TERM to the group, 5 s grace (`TERM_GRACE_NS`), KILL, reap | yes | fakes: SIG_IGN, grandchild | none for the group itself | "SIG_IGN fake killed after 5 s"; M15, M16 |
| Orphan sweep | helper (root) | missing; a grandchild that calls `setsid` leaves the pgid that `_terminate` kills | grandchild-with-setsid fake behaviour | uid-wide sweep of ai-<id> at helper start and after every teardown (call or sign-in); safe because `per_provider 1` and sign-in excludes calls | "a grandchild survivor is killed" |
| RSS cap | helper `_monitor` (1536 MiB group RSS, 1 s poll) | yes | fixture s20 | none | s20 |
| Pre-send guard (secret, size) | runner `_prompt_refusal` (`runner.py:125-137`); PR #31 `runtime._prompt_guard`; attestd `check_prompt` (argv limit) | yes | none | final rendered-prompt count in attestd (charter core plus role card plus user text) | M58, M59 |
| Static probe (version, tree, account dirs) | tree: helper `verify_tree` every launch; version: VERSION kind (G1) parsed by L0 `version_reason`; account dirs: D1 | tree hook only (no implementation) | `version_regex`, `version_argv` rows; k02 fixtures | VERSION kind, tree verification implementation (B10) | M25, M26 |
| Status probe (L1) | STATUS kind (G1) running `claude auth status` as ai-claude; parsed by L0 `parse_claude_auth_status` (`brain_cli.py:952`) | parser yes, kind missing | parser and k01/s11/s25 fixtures | STATUS kind plus frozen argv row | M27 |
| PTY sign-in relay | D2: helper PTY launch plus attestd relay | missing | `login_argv`, `login_url_hosts` (claude.ai, claude.com; accounts.google.com), `paste_prompts`, `success_detector`, `code_regex`, `menu_keys`; L0 `extract_login`/`check_login_url`; login corpus and login fakes (P78-3) | R6, R7 | phishing URL refused, password prompt refused (English and Arabic), TTL expiry kills the group, second session BUSY, code never in logs/results; M60, M61, M62, M63, M68 |
| Sign-out | same launch mode: claude `auth logout`; agy `/logout` menu key in the PTY | missing | `logout_argv`, `logout_menu_key` rows | frozen logout rows; "Remove deletes the account HOME only after sign-out" (root) | - |
| Canary {ok, echo} | schema: L0 (new); scheduling and echo check: core (PR #31 `runtime.py:437-443, 698-700`); run: PROBE kind (G1) | core check yes (PR #31), schema and kind missing | L0 canary schema plus strict parser (P78-3 T4) | PROBE kind, canary schema bytes as SAFE_BOX data | M37 (core backoff 15 min to 6 h, P9 lane) |
| agy settings | D4: helper writer | pure transformations only (`gemini/prep.py:134-153`) | `SETTINGS_OVERRIDES`, `merge_settings`, `settings_refusal` as oracle; agy unverified rows | R10 | parity vs oracle; settings refused leads to no call |
| process_guard (runner) | `supervisor/__main__` (missing) | missing | none | PR_SET_DUMPABLE 0, RLIMIT_CORE 0, umask 077 | M65 |
| Attestation | attestd `_produce` -> sbox `attest.sock` | yes for the attested kinds (synthetic backend only) | none | answer extractor for claude/agy (D3) | - |

---------------------------------------------------------------------------------------------------

## 4. Decision D1: the pre-call check against AR-SB-01

Facts: `prep.call_refusal` (claude and gemini) has no caller in `src` or `deploy` (map check,
re-confirmed by grep). It walks `os.lstat` from the ancestors to the credential entry. AR-SB-01
forbids `trader_safebox` from importing any `trader*` package. The helper is a standalone IMAGE
script (`# ruff: noqa: INP001`). The SI 4.9 classes put `trader_harness` (the brain runners) in
SERVICE, below SAFE_BOX and IMAGE, so loading its code into a root or attestd process would let a
SERVICE-reviewed change alter privileged behaviour. B4 and AMENDMENT 6 make `/home/ai/<id>` writable
only by ai-<id>, and the plan's container check M83 forbids widening the homes.

| Option | What | Verdict |
|---|---|---|
| A | Pinned stdlib copy of `prep.py` inside attestd | REJECTED: attestd (1120) cannot `lstat` below a 0700 home it does not own (EACCES), so every check would refuse. Widening the homes to 0710 with an attestd group contradicts the exact-0700 rule and M83 |
| B | Runner calls `prep.call_refusal` | REJECTED: same EACCES for 1131/1132; AMENDMENT 6 keeps the runners out of the account homes |
| C | Relocate `prep.py` to L0 `trader_domain` | REJECTED: L0 does no I/O, and it still has no privileged caller |
| D | A frozen-argv IMAGE checker process run as ai-<id> before each call | REJECTED: a second spawn per call and an extra result channel for what root can observe directly |
| **E (recommended)** | DATA in SAFE_BOX, ENFORCEMENT in the IMAGE root helper, SERVICE prep as ORACLE | adopted below |

D1 in detail:
1. `deciders.toml` gains, per profile, an `account` table (custody facts, so they stay OUT of the
   L0 subset pin; the `DECIDERS_SUBSET_SHA256` docstring already keeps "UID, resource and custody
   authority" in SAFE_BOX/IMAGE only):
   - claude_cli: dir `.claude` mode 0700; auth file `.claude/<credential file>` modes {0600, 0400};
   - agy_cli: dirs `.gemini`, `.gemini/antigravity-cli` mode 0700; auth file
     `.gemini/antigravity-cli/<credential file>` modes {0600, 0400};
   - owner of every entry = the profile's `cli_uid`; ancestors: the helper's existing
     `_root_parents` rule (root-owned, not group/other writable), stricter than `prep`'s
     "root or the account owner".
   The loader validates these rows (relative, no `..`, no NUL, the auth file last, at most 4 rows).
   The credential file names live only here and in `deploy/router` data. That resolves G5 for
   Claude/agy.
2. The helper runs the generic `lstat` walker over the Launch's account rows twice: right after
   `_launch()` and again immediately before `fork` (where `verify_tree` is re-run), never following
   a link and never opening a file. Refusals form a closed set: `NOT_SIGNED_IN` when the auth file
   is missing (no spawn; the runner maps it to `PROV.NOT_SIGNED_IN`), and `ACCOUNT_METADATA_REFUSED`
   for every other failure (symlink, mode, owner, kind). The runner maps that to `PROV.DISABLED`
   plus a security event that needs a human acknowledgement. The judge is a pure function over an
   `os.stat_result | None` and the row, so the differential test can run without root.
3. Environment half: `spawn_profile._check_environment` gets the full B5 forbidden predicate
   (names, prefixes, suffixes) as a pinned copy. A parity test in `tests/safebox/attestd/` runs it
   against `brain_specs.env_name_forbidden`, as `tests/safebox/test_wire_parity.py` already pairs
   SAFE_BOX with L0 in tests. The helper `_invocation` asserts the exact rendered static toggles of
   the profile, as well as HOME and TMPDIR.
4. `providers/claude/prep.py` and `providers/gemini/prep.py` stay as they are (bounded, gated)
   until ROOT lands 1-3. After that, the differential test (Claude, P78-4) proves that the oracle
   and the helper agree on the whole matrix. When ROOT enforces PRV-02 / SCOPE-PROVCRED, Claude
   removes `view_of`, `call_refusal` and the credential literals from both prep modules (the pure
   judges `account_dir_refusal` / `auth_file_refusal` / `environment_refusal` can stay as tested L-SERVICE
   oracles or move into `tests/unit/brain/`). The ChatGPT and Grok prep modules carry the same
   literals; their owners take the same step.
5. Proof obligations: a test proving that the privileged owner runs the check before each
   claude_cli (1101) and agy_cli (1102) launch. This lives in the root-native harness of
   `tests/unit/deploy/test_brain_spawn_helper.py` (`_native_main`, run as root by the UID fixture
   of `scripts/linux_gate.py:1221-1231`): a planted 0644 auth file or a symlinked `.claude` gives
   `ACCOUNT_METADATA_REFUSED` and no fork. A second test proves that 1131/1132 never inspect the
   homes: an audit hook in the runner tests sees no `lstat`/`open` under `/home/ai` during a call,
   a status probe and a sign-in (T-S6 extended). Import-linter stays GREEN with AR-SB-01/02
   unchanged.

---------------------------------------------------------------------------------------------------

## 5. Decision D2: the PTY sign-in relay

The PTY launch is the same for both options (helper, root): `os.openpty`; `TIOCSWINSZ` 50x500 on
the master; child `setsid` plus `TIOCSCTTY` on the slave, which becomes fds 0-2; setpriv/prlimit as
for calls; `TERM=xterm-256color`; a frozen argv from the table (claude `auth login`; agy: see U3);
its own ceiling (TTL 900 s, idle 600 s) instead of `CLOUD_CEILING_MS`. The master goes to attestd
by SCM_RIGHTS, and the group plus the uid sweep end the session.

| Option | Who reads the raw PTY text and gates the keystrokes | Verdict |
|---|---|---|
| X (recommended) | attestd: a 64 KiB ring, zeroed at the end; the input gate (only bytes matching the pinned code regex `[\x21-\x7e]{8,2048}`, then `\r`, plus the spec's fixed menu keys; at most 3 attempts); the output gate (pinned copies of `strip_terminal`, `check_login_url` with the provider's hosts, the password/passphrase/كلمة المرور prompt, token-shaped runs, the paste prompt, the success line); it emits only relay events `{state, url, needs_paste, user_code, reason}` to the runner, which wraps them into `SignInEvent` (`brain_wire.py:484`) | the credential is created in this flow, so the custody class (SAFE_BOX) holds both the fd and the filter. "The runner sees only the PTY relay" (AMENDMENT 6, SI 4.7) holds literally. Cost: about 150 lines of pinned detector copies, bound by parity tests to the L0 originals |
| Y | attestd keeps only the input gate and a password-prompt kill; the raw PTY text goes to the runner, which runs L0 `extract_login` | cheaper, but SERVICE code then sees raw PTY bytes, which may include token-shaped text, and a compromised runner could hide a password prompt from the relay |

Defence in depth that stays in both options: core re-checks every URL with `check_login_url`
before the portal shows it (B7). The portal has no password field (M80). `claude setup-token` and
`--console` never appear in any row. Claude supplies the login corpus (P78-3 T2). It is the parity
oracle for the pinned detectors, and its `l*` cells cover the B6 sign-in tests: phishing look-alike
host, userinfo URL, `http` scheme, non-443 port, password, passphrase, Arabic كلمة المرور,
token-shaped text, success line and unexpected prompt.

---------------------------------------------------------------------------------------------------

## 6. Decision D3: where the output is parsed and classified

| Option | Verdict |
|---|---|
| attestd classifies (a pinned copy of `parse_claude_stream`, `parse_agy_envelope`, `classify`, `lockdown_fault`: about 1 600 lines) | REJECTED: a second classifier in SAFE_BOX doubles the S01-S26 and mutation work, and the copies drift |
| attestd replies with bounded tails only | REJECTED: `classify` needs the whole stream (the init event first, tool uses, the one final event), and the 512 KiB reply bound would silently lower the 4 MiB cap |
| **Sealed memfd handoff (recommended)** | attestd writes the stdout and stderr bytes it drained into a `memfd_create(MFD_ALLOW_SEALING)`, seals it with WRITE/GROW/SHRINK/SEAL (the helper already does this for its exec context, `brain_spawn_helper.py:406-433`), and sends it read-only with a `CallOutput v1` reply. The reply carries the call identity (from the bound profile), the exit status or signal, the stop (the `RunnerStop` vocabulary), the CLI version, t_start/t_end, the stdout/stderr sha256, `attested: bool` and, for attested kinds, `answer_sha256`. The runner verifies the sha256 before parsing, runs the L0 `parse_stdout` plus `classify` plus `lockdown_fault`, and refuses INVALID_OUTPUT if its extracted answer differs from attestd's `answer_sha256` |

For the attested kinds (FINAL, RISK, BULL, BEAR, ARMING, DRILL_CONSENT, CODE_REVIEW), attestd
extracts the answer with a minimal pinned extractor: claude, the single `result` event's
`structured_output`; agy, the envelope's structured field. It is parity-tested against `brain_cli`
on S01-S26, and that is what it hashes into the attest frame. Pre-spawn refusals (G2) use a closed
`CallFault` code set: NOT_SIGNED_IN, ACCOUNT_METADATA_REFUSED, PROFILE_HELD, SLOT_BUSY,
PROMPT_TOO_LARGE, SETTINGS_REFUSED.

---------------------------------------------------------------------------------------------------

## 7. Decision D4: the agy settings, telemetry and auto-update

| Setting | Mechanism | Owner | Proof |
|---|---|---|---|
| `toolPermission` = "strict" | root helper merge-write before each agy launch: open under the verified 0700 chain with `O_NOFOLLOW`, read at most 64 KiB, strict JSON object (duplicate keys and NaN refused), merge the table's overrides, write a temp file in the same directory, `fchown` ai-agy, `fchmod` 0600, `fsync`, `rename`; re-read and verify; any failure gives `SETTINGS_REFUSED` and no call | IMAGE (ROOT); data rows in `deciders.toml`; oracle `gemini/prep.merge_settings` + `settings_refusal` | differential test against the oracle on a JSON corpus (non-object, oversize, duplicate key, existing user keys kept); fixture s09 (tool request denied) |
| `useG1Credits` = false | same write | same | same, plus the user's own check of his Google account (B12 user step) |
| telemetry off | NOT CLAIMED: `brain_catalog.py:284-288` records that the current settings schema ignores `enableTelemetry`, and 1.3.5 behaviour is unverified. Keep `enableTelemetry=false` as a harmless override that proves nothing. The B10 egress allow-list (inference hosts only) is the only control. The portal shows telemetry as UNKNOWN | B10 egress (ROOT); `AGY_SPEC.unverified` row (CLAUDE, P78-3 T5) | B12/O2 capture: connection attempts refused by the allow-list during a canary are logged by host |
| auto-update off | `AGY_CLI_DISABLE_AUTO_UPDATE=1` in the profile env (present) plus structural guards: `/data/bin` root-owned and not writable by any ai uid (helper `_root_file`, container check M84); `verify_tree` on every launch; egress allow-list | profile env (SAFE_BOX); helper; B10 | B12 capture: after the canary, the tree digest is unchanged and no executable file exists under `/home/ai/agy`; until then an `AGY_SPEC.unverified` row (CLAUDE, P78-3 T5) |

The agy version pin is coupled to B10. The user approved the current release (readme-answers
2026-10-29, item 4: 1.3.5 is no longer served). Moving the pin changes `AGY_VERSION_PIN`
(`brain_specs.py:84`, CLAUDE) together with the agy `binary`/`version` rows of `deciders.toml`
(ROOT) and both `DECIDERS_*_SHA256` pins (`brain_specs.py:66,71`), in ONE commit at B10, after the
download measures the tree. Every CAPTURED agy fact becomes UNVERIFIED for the new pin until it is
recaptured (s01, s02, s10/s11, k02, help/flags). That is a B10/B12 task, not P78-3.

---------------------------------------------------------------------------------------------------

## 8. Where the Gemini single-repair rule lives

Rule (readme-answers:148; brain plan C24 and AMENDMENT 3 item 3): a schema-breaking answer gets at
most ONE repair call to the same brain with the exact validation error, within the round deadline
and the budget. If the repair also fails, only that answer counts as an abstention for that round.
Gemini stays in the discussion, and its seat may fall back to the next brain for the role.

| Part | Where | State |
|---|---|---|
| One repair, FORECASTER cycle | PR #31 `src/trader/agent/brain/cycle.py`: `_repair_message` (517-531: only Core's own recorded INVALID_OUTPUT check on an OK call, attempt 0; provider refusals, QUOTA/STALE/LATE, ambiguous and ungrounded output never qualify), `_repair_available` (533-546: remaining deadline > 0 and the materialised policy has `max_repair == MAX_ATTEMPT`), `_one` (548-555: attempt 0, then at most attempt 1 with the exact message) | built, provider-agnostic, so it already binds agy |
| Setting | PR #31 `src/trader/config/brain_keys.py:115` `EPISODE_MAX_REPAIR = _integer("episode.max_repair", 1, 0, 1)`; service materialisation `src/trader/sys/service/brain_cycle.py:48-63` (`CyclePolicy.max_repair`) | built |
| Budget accounting of the repair | PR #31 `src/trader/agent/brain/budget.py:171-191` (`_invalid_repair`, same-context repair) and `:376-391` | built |
| Journal | `trader_domain/brain_records.py` (PR #31 version): C24 "attempt 0 is the call, 1 its single repair" (:177); "a repair cannot omit its original attempt" (:573) | built |
| Abstention | the failed repair ends as `CycleRequestFinish` with the Abstain reason; the B8 pool skips ABSTAIN rows (PR #31 `pool.py:353`) and counts only recorded predictions | built |
| Repair message binding | PR #31 `routing.ForecastPreparer(..., attempt, repair_message)`; `cycle.py:398-404` refuses a repair whose message is not in the prompt | built |
| Tests | PR #31 `tests/unit/brain/test_cycle_repair.py` (202, 264, 343, 378) | built, but none uses an agy result |
| Seat fallback for discussion roles | L0 `brain_ensemble.RoleRouting.chain` on main (seat plus at most 2 hops among READY; BULL agy > grok > codex > claude; `brain_ensemble.py:34-41`) | the routing table exists; its use per round is B9 discussion, not built |
| Never alone | the B8 pool `ensemble.pool.min_ok`; the SI 4.7 quorum (FINAL + RISK (+ one advisor) from at least 2 distinct non-local providers) at sbox `authority.register` | pool built (PR #31); quorum is SAFE_BOX registration (ROOT) |

Conclusion: the rule must live, and already does, in the P9 lane (PR #31 cycle/runtime, B9 later),
not in `providers/gemini`. A provider module cannot schedule a call, and C24 forbids the runner from
retrying. P8 needs two P9-lane additions before its acceptance:
1. `tests/unit/brain/test_cycle_repair.py` (PR #31): an agy route whose first result is the CAPTURED
   s02 behaviour (status SUCCESS, schema-breaking answer) gets exactly one repair with the exact
   validator message; a second failure is an abstention; Claude's predictions still finish the
   cycle; no third call.
2. B9 discussion: the per-round repair and abstention, and the seat fallback through `RoleRouting.chain`.

---------------------------------------------------------------------------------------------------

## 9. Proposed ROOT coordination (text for the lead to post; Claude does not edit HANDOFF)

Proposed HANDOFF "Now" line:

> **P7/P8 runtime under AMENDMENT 6 (Claude 85437152 design P78-2, 2026-10-29):** the Claude/agy
> execution path needs SAFE_BOX/IMAGE/Phase 6 changes R1-R13 below (design
> `.cache/claude-85437152/p7-p10/P78-2-design/design.md`). Claude edits none of these files. ROOT
> chooses per item: BUILD (ROOT, on its branch) or LEASE (Claude on a `claude/` branch, named files
> only, ROOT reviews before merge). Claude supplies the oracles first (fake CLIs, login corpus,
> account matrix, canary schema). Formal P7/P8 exit still waits for P5/P6 (user 2026-10-29).

| # | Request | Files (ROOT-owned) | Acceptance |
|---|---|---|---|
| R1 | Non-attested run kinds FORECASTER, ADVISOR (if distinct from BULL/BEAR/RISK), PROBE, STATUS, VERSION in `call.run`; `wire.CallKind` and `AttestFrame` UNCHANGED | `attestd/protocol.py`, `attestd/server.py`, `tests/safebox/attestd/test_protocol.py`, `test_server.py` | an attested kind still submits exactly one frame; a non-attested kind submits none; an unknown kind refuses |
| R2 | `CallOutput v1` reply with a sealed memfd, plus closed `CallFault` codes for pre-spawn refusals (D3) | `attestd/protocol.py`, `server.py`, `call_fault_execution.py` | runner-side sha256 match; the memfd is sealed (write/grow/shrink fail); the 4 MiB cap holds through the handoff |
| R3 | `deciders.toml` rows per profile: `account` entries, `status_argv`, `version_argv`, `login` {argv, ttl_ms 900000, idle_ms 600000, menu_keys, code_regex}, `logout` {argv or menu_key}, `sign_in_prompts`, agy `settings` {relative path, overrides}, schema bytes per kind (forecast, advisor, decision, canary), `stderr_cap_bytes` 262144; loader and validation | `attestd/data/deciders.toml`, `attestd/spawn_profile.py`, `tests/safebox/attestd/test_spawn_profile.py`; in the SAME commit `brain_specs.DECIDERS_PROFILE_SHA256` (and `DECIDERS_SUBSET_SHA256` if the subset grows), the only Claude lines touched, leased to ROOT for that commit | the existing L0 byte-pin test GREEN on the new bytes; parity of status/login/logout/sign_in_prompts with the L0 rows |
| R4 | Full B5 forbidden-env predicate in `spawn_profile` plus parity | `attestd/spawn_profile.py`, `tests/safebox/attestd/test_spawn_profile.py` | parity with `brain_specs.env_name_forbidden` over every B5 name, prefix and suffix and poisoned variants; M19, M29 |
| R5 | Helper account-entry check (D1): pure judge plus walker, run after `_launch` and before fork | `deploy/router/brain_spawn_helper.py`, `tests/unit/deploy/test_brain_spawn_helper.py` (root-native harness) | Claude's oracle matrix agrees with the pure judge; the native harness refuses a 0644 auth file or a symlinked dir with no fork; M64, M83 |
| R6 | Helper sign-in launch mode (PTY, frozen login/logout argv, 900 s/600 s ceilings, master fd to attestd) | `brain_spawn_helper.py`, its test | TTL expiry kills the group; the master is the only fd passed; `TERM=xterm-256color`; M63 |
| R7 | attestd sign-in relay (D2 option X): input and output gates, relay events, one session per provider on the provider lease | `trader_safebox/attestd/signin.py` (new), `tests/safebox/attestd/test_signin.py` (new) | parity with L0 `extract_login`/`check_login_url` on Claude's login corpus; only code bytes plus `\r` reach the PTY (spy); M60, M61, M62, M68 |
| R8 | attestd owned-pipe drainer for claude/agy: concurrent caps, live sign-in-prompt stop, minimal live tool_use watch, attested-answer extractor (D3) | `trader_safebox/attestd/drain.py` (new) or `call_fault_execution.py`, tests | 10 MB stderr with no deadlock; s11 stops at once; S01-S26 answer bytes equal to `brain_cli` extraction; M14, M23 |
| R9 | Helper uid-wide orphan sweep at start and after each teardown | `brain_spawn_helper.py`, its test | a setsid grandchild of a fake is gone after the call; nothing of another uid is touched |
| R10 | Helper agy settings writer (D4) and the SI 4.7 text correction ("attestd supplies the template; the root helper writes") | `brain_spawn_helper.py`, its test; `.cache/si-design/PLAN.md:791` | differential test against `gemini/prep.merge_settings`/`settings_refusal`; refusal means no call |
| R11 | Production `RootPolicy` and the root supervisor brain table (B10): resolve from the SF-1-verified table, `verify_tree` on every launch, render (API_TIMEOUT_MS = budget - 10 000; agy `--print-timeout` = budget - 15 s), accept loop, uids 1101/1102/1120/1131/1132 | `deploy/router/supervisor.py` (PR #25), `brain_spawn_helper.py`, `deploy/router/*` | B10 container checks; M25 |
| R12 | Phase 6 runner: lift the GROK-only / DECISION-only limits of `CallContext`; a concrete `CallPort` over `attestd.sock`; map the D1/D3 codes to `BrainReason`; `__main__` with process_guard; no retry | `src/trader_harness/supervisor/{attest_client,runner}.py`, `__main__.py` (new), `tests/unit/brain/test_attest_client.py`, `test_runner.py` | S01-S26 end to end with Claude's fakes through runner, attestd and helper in the root-native harness; M35, M65, M73 |
| R13 | Architecture: the PRV-02 / SCOPE-PROVCRED enforcement time (removes the deferred row, `contracts.py:695-701`), the AR-B-11-SPAWN contract, appending the helper/attestd/PTY spot tests to `ARM64_SPOT_TESTS` (`scripts/linux_gate.py:185`) | `tests/architecture/rules/{contracts,scope}.py`, `pyproject.toml`, `scripts/linux_gate.py` | import-linter GREEN; arm64 GREEN with no skip |

Order that unblocks B12 soonest: R3 and R1 (table and kinds) -> R11 and R12 (FORECASTER calls flow)
-> R2 and R8 (classification) -> R5 (account check) -> R6 and R7 (sign-in) -> R9, R10 -> R13. B12
needs all of them, plus the user's acts: downloads (approved), BR0-BR5 and the sign-ins.

---------------------------------------------------------------------------------------------------

## 10. Mutation ownership (B5 and B6 subsets of the Phase 7/8 exit `mutations_killed`)

| Mutations | Code they mutate | Owner |
|---|---|---|
| M01-M04 (parsing), M23 (lockdown init ignored), M27 (authMethod api_key accepted), M31 (throttle as QUOTA), M61 (URL allow-list removed, L0 side), M68 (password prompt not refused, L0 side) | `trader_domain/brain_cli.py` (claude/agy paths) | CLAUDE (P78-3 T6) |
| M19 (GH_TOKEN allowed), M22 (`--tools ""` dropped), M24 (auto-update env removed), M28 (`--bare` added), M29 (CLAUDE_CODE_OAUTH_TOKEN allowed) | `trader_domain/brain_specs.py` rows | CLAUDE (T6); the same mutations on the SAFE_BOX copies (R3/R4) are ROOT's |
| M14 (stderr not drained), M60, M61 (relay side), M62, M68 (relay side), M58 (attestd prompt count) | attestd (R7, R8) | ROOT |
| M15, M16, M17, M20, M21, M25, M63, M66, M67, M83, M84 | helper, supervisor, container checks (R5, R6, R9, R11) | ROOT |
| M18, M35, M65, M73 | runner (R12) | ROOT |
| M26 (version check removed) | runner correlation (`runner.py` VERSION_MISMATCH) and the VERSION kind | ROOT |
| M36 (parallel calls on one account) | attestd `SlotPool` | ROOT |
| M37 (canary loop without backoff), M30, M32-M34 | core B7 (PR #31) | P9 lane |
| M59 (vault path in prompt), M64 (harness opens the credential file) | core prompt guard (P9); T-S6 audit hook over the runner (R12) | P9 lane / ROOT |

Each RED is recorded on a scratch copy and the tree restored byte-exact, as in the lane's method.

---------------------------------------------------------------------------------------------------

## 11. Next slice: P78-3 task list (Claude-ownable, fake CLIs only, no ROOT file)

Branch: `claude/p7-p8-providers` cut from `origin/main` (as the collisions map advises, so the
provider PR stays separate from this docs PR), or `claude/p7-p8-docs` if the lead prefers one PR.
Files outside this list are not touched. Commands as in the lane task (Windows pytest with the
lane PYTHONPATH and `--basetemp=C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p7-p10/pt/P78-3`; ruff
check and format --check; `mypy --strict` on the new files;
`C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <paths> -q -p no:cacheprovider`;
one broader leg-B run of `tests/unit/brain tests/architecture`). Evidence goes to
`.cache/claude-85437152/p7-p10/P78-3/`.

T1. Generic fake CLI (B6 "one generic driver plus JSON scenarios").
- New: `tests/unit/brain/fakecli/__init__.py`, `tests/unit/brain/fakecli/fake_cli.py` (stdlib
  only); `tests/unit/brain/fakecli/behaviours.json` (process behaviours keyed by provider and
  scenario: `sleep_s`, `ignore_sigterm`, `grandchild_setsid`, `stderr_flood_bytes`, `read_stdin`,
  `raise_signal`). A generator `write_fake(tmp_path, provider, scenario, behaviour, observe) -> Path`
  writes a launcher with mode 0755 into `tmp_path`, with the absolute `sys.executable`, the
  fixture path and the observation path baked in. The fake replays
  `tests/fixtures/brain/<provider>/sNN-*.json` directly (no second copy of the bytes).
- The observation record (JSON): argv, the env NAMES and values of the allow-listed names only,
  cwd and whether it was empty, the open fds (`/proc/self/fd` on Linux), stdin sha256, pid, pgid,
  sid and the grandchild pid. These are the inputs for T-S2/T-S3/T-S4 in R12's harness.
- New test: `tests/unit/brain/test_fakecli.py`. For every claude_cli/agy_cli fixture of kind `call`
  or `watch`: stdout/stderr bytes equal the fixture lines, each followed by "\n"; the exit code and
  signal match; the observation is written. Behaviours: a SIG_IGN fake survives TERM and dies on
  KILL; the grandchild with setsid reports a different sid; a 10 MiB stderr flood finishes when
  drained. Linux-only cases use `@pytest.mark.skipif(sys.platform != "linux", ...)` as in
  `tests/safebox/attestd/test_server.py:402` (not a skip on the gate).
- Mutations (scratch copy; each must be RED): F1 drop the last stdout line; F2 ignore the scenario
  exit code; F3 remove the SIG_IGN handler; F4 inherit the parent environment in the observation.

T2. Login-screen corpus (oracle for D2/R7).
- New: `tests/fixtures/brain/claude_cli/login/l01..l11-*.json` and
  `tests/fixtures/brain/agy_cli/login/l01..l11-*.json`, outside the `*/*.json` glob of
  `tests/unit/brain/cli_fixtures.py:325`, so the B5 conformance run is unchanged. Format:
  `{scenario, provider, title, provenance, source, derivation, input: {pty_lines}, expect: {url_ok,
  refusal, refused_host, paste_prompt, password_prompt, token_shaped, success}}`. Cells: l01
  paste-code screen (agy derived from the CAPTURED s10 lines; claude SYNTHETIC, since no Claude login
  transcript exists: `CLAUDE_SPEC.unverified`); l02 look-alike host (`accounts.google.com.evil.example`,
  `claude.ai.evil.example`); l03 userinfo; l04 `http`; l05 port 8443; l06 "Password:"; l07
  passphrase; l08 Arabic "كلمة المرور"; l09 token-shaped text; l10 success line (claude
  "Login successful"; agy has no detector, so the expected value is false); l11 unexpected prompt.
- New: `tests/fixtures/brain/LOGIN.md` (format and provenance, matching `tests/fixtures/brain/README.md`).
- New test: `tests/unit/brain/test_login_corpus.py`. It runs `brain_cli.extract_login(text, spec)`
  per cell and asserts each expectation, plus no real secret (reusing `cli_fixtures` helpers by
  import, without editing that file).
- Mutations: M61 (remove the host check in `check_login_url`), M68 (empty the `_PASSWORD_PROMPT`
  alternatives at `brain_cli.py:154`), host equality changed to `endswith`, and the Arabic
  alternative removed: all RED.

T3. Account-metadata oracle matrix (oracle for D1/R5).
- New: `tests/unit/brain/data/account_entry_matrix.json`. Rows of `{provider, entry: dir1|dir2|auth,
  state: {exists, symlink, kind, mode, owner: uid|root|other}, expect}`, with `expect` being the
  refusal code of `prep.account_dir_refusal`/`auth_file_refusal` or `null`. It covers every
  refusal code of both prep modules and the passing states (0600, 0400).
- New test: `tests/unit/brain/test_account_matrix.py`. The pure judges over `EntryView` rows (no
  filesystem), plus the `call_refusal` order on Linux tmp trees owned by the test uid (missing,
  symlink, wrong mode). Pinned: ROOT's R5 helper test must consume the same file.
- Mutations: mode `!=` changed to a bit test; the owner check removed; the symlink check removed;
  0644 accepted: all RED.

T4. L0 canary schema (B6 "{ok, echo}").
- Edit: `src/trader_domain/brain_outputs.py`: the portable canary schema `{ok: const true, echo:
  string}`, with no additional properties, and a strict parser `parse_canary(text, nonce)` (one JSON
  object, duplicate keys refused, `echo` equal to the nonce). Decide in the slice whether it
  extends `OutputSchemaId` or is a separate constant, after reading the exhaustiveness tests over
  `OutputSchemaId` and `tests/unit/brain/data/*.schema.json`. A separate constant is preferred: the
  canary is a PROBE, not a role answer (`brain_outputs.py:1529-1539`).
- New test: `tests/unit/brain/test_outputs_canary.py`.
- Lease: `brain_outputs.py` is also edited by Claude's P9 lane (BR-AUTH). The lead records a
  one-line lease in HANDOFF before the edit. The P9 lane then replaces the ad-hoc check at PR #31
  `runtime.py:698-700` with `parse_canary`, and R3 pins the schema bytes in `deciders.toml`.
- Mutations: allow extra fields; accept `ok: 1`; accept a different echo: all RED.

T5. agy unverified rows (B5 metadata outside the deciders subset pin).
- Edit: `src/trader_domain/brain_specs.py`, `AGY_SPEC.unverified` only, adding two lines.
  "telemetry: settings.json enableTelemetry is ignored by the current schema; no working off-switch
  is proven for the pinned version (B10 egress allow-list; B12 capture)". "auto-update:
  AGY_CLI_DISABLE_AUTO_UPDATE is not proven for the pinned version (B12 capture: tree digest
  unchanged and no executable under the account home after the canary)".
- Edit: `tests/unit/brain/test_specs.py` (the agy_cli part only): pin both lines and their
  agreement with the catalog note (`brain_catalog.py:284-288`). The `DECIDERS_PROFILE_SHA256` and
  `DECIDERS_SUBSET_SHA256` pins stay unchanged; the test proves it.

T6. B5 and B6 mutation tables for the Claude-owned surface (evidence for `mutations_killed`).
- M01-M04, M23, M27, M31, M61, M68 on `brain_cli.py`; M19, M22, M24, M28, M29 on `brain_specs.py`.
  Each on a scratch copy, with the RED test named, then the original bytes restored and the sha256
  of the restored file recorded. Table: `.cache/claude-85437152/p7-p10/P78-3/mutations.json`.

T7. Conditional doc correction (only after ROOT acknowledges D1/D2): `docs/AI_PROVIDERS.md:185`,
`docs/ARCHITECTURE.md:357-358` (AR-P-07/08), `docs/README.md:220-221`. Change "the pre-call checks of
`providers/claude` ... executed through attestd and the IMAGE spawn helper" to "pre-call metadata
checks enforced by the IMAGE root helper from SAFE_BOX data rows, with `providers/claude` as their
reference oracle". Change "the agy settings merge-write of `providers/gemini`" in the same way. The
pins in `tests/unit/brain/test_provider_doc_alignment.py` change in the same commit.

Done for P78-3: T1-T6 on the branch, focused Windows and Linux leg B GREEN, one broader leg-B run of
`tests/unit/brain tests/architecture` GREEN (pre-existing failures told apart on origin/main), ruff,
format and mypy `--strict` clean, every mutation RED and restored byte-exact, pushed.

Later P78 slices (each after the named ROOT item lands):
- P78-4 (after R5): `tests/unit/brain/test_account_parity.py` loads the helper's pure judge by path
  (as `test_brain_spawn_helper.py` does) and asserts full agreement with T3's matrix.
- P78-5 (after R13 enforces PRV-02): remove `view_of`, `call_refusal` and the credential literals
  from `providers/{claude,gemini}/prep.py`; update `test_prep_claude.py` and `test_prep_gemini.py`.
- P78-6 (after R1, R2, R8, R12): the S01-S26 end-to-end scenarios for claude_cli and agy_cli,
  supplied to the ROOT root-native harness (Claude writes the scenario table; ROOT owns the harness).
- P78-7 (B10): the agy pin move (section 7) and the tree pins; then B12 with the user's acts.

---------------------------------------------------------------------------------------------------

## 12. Open items and UNVERIFIED facts (each with the step that settles it)

| # | Item | Settled by |
|---|---|---|
| U1 | Claude login screen (URL hosts, paste prompt, success line, menu keys): no transcript | the B6/B12 login capture; until then T2's claude cells are SYNTHETIC |
| U2 | agy settings file location under the home, and whether agy honours a config-dir variable (that would allow root-owned settings in `<run>/in` with no merge) | O2/B12 capture |
| U3 | agy sign-in argv: `login_argv=()` today (the interactive first run, menu keys not captured); the headless `-p` path shows the CAPTURED URL and paste prompt but stops after agy's own 60 s | B6 login capture; R3's `login` row waits for it |
| U4 | `--print-timeout` value format for agy | the B10 smoke run on the new pin |
| U5 | telemetry hosts of agy (for the egress allow-list) | B12 capture under the allow-list |
| U6 | whether `--pdeathsig` works inside the RouterOS container | container check C12 (PLAN D27) |
| U7 | Q12 order (sign out the trial CLIs in trader-vps before the vault key) versus the 2026-10-25 sign-ins (map MISSED item) | a lead check on the router, then the user if the order was already broken |
| U8 | ADVISOR as a distinct run kind or only BULL/BEAR/RISK | R1, with the B9 design (P9 lane) |

---------------------------------------------------------------------------------------------------

## 13. Evidence of this slice

- `git fetch origin`; the lane branch is checked out detached at `origin/claude/p7-p8-docs`
  (`c77997d1b`), because the local branch name is held by another worktree (`wf_2d4b76c0-7a4-3`,
  older head `f51eb8eb5`). No commit, no push: this slice writes no tracked file. T7 is the doc
  correction, and it waits for ROOT's acknowledgement of D1/D2.
- PR #31 and PR #25 files were read from `git archive` exports in the session scratchpad (no
  checkout, no branch change).
- No test, gate or mutation was run in this slice. There is no code change to verify. Every claim
  above cites the line it was read from.
