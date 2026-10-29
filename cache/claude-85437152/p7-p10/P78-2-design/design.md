# P78-2: runtime design note for phases 7 (Claude) and 8 (Gemini) under brain AMENDMENT 6

Status: DESIGN NOTE, revision 2 (2026-10-29), after the review round rv23 (19 findings, section 14).
Written by Claude 85437152, lane P78, slice P78-2-design, branch `claude/p7-p8-docs`. Revision 1 wrote
no tracked file. Revision 2 adds ONE commit, `a551ce7b6`: tests that pin three Claude-owned oracle
behaviours the review found unpinned, and the agy root-uid refusal (section 14, rows F13 and F15).
Decisions D1-D4 are PROPOSALS. The ones that touch SAFE_BOX / IMAGE / Phase 6 files take effect only
when ROOT (Codex, owner of phases 5 and 6) acknowledges them in HANDOFF (section 9 has the text for
the lead to post). One item needs a lead decision, and maybe the user's: U9, the repair message for
agy's captured schema break (section 8).

Sources read for this note (exact refs, fetched 2026-10-29):

| Ref | Commit |
|---|---|
| origin/main | `43544fcb36437e2a80b96b3e79245112f6adb181` (HANDOFF-only lines since rev 1's `59b7848bd`) |
| lane `origin/claude/p7-p8-docs` | rev 1 `c77997d1b`; rev 2 head `a551ce7b6a523ab5319b07447065160e46ba2d5c` |
| PR #31 `origin/codex/p9-ensemble` | `3abde9de4e30fd693f6984264c83e0eb1fde541d` (a merge of main since rev 1's `3b8b5c24a`; `cycle.py`, `runtime.py`, `budget.py` unchanged, so every PR #31 line number below holds) |
| PR #25 `origin/codex/p6-supervisor-runtime` | `101593c920ab1612ce63531b9e24786333faf13c` |

Blob pins of the files the decisions rest on (`git hash-object` in the lane worktree):
`providers/claude/prep.py` e26ab7ad, `providers/gemini/prep.py` bd90bbd0 (rev 2; rev 1 5838d17f),
`deploy/router/brain_spawn_helper.py` d21d9c4c, `trader_safebox/attestd/server.py` 4d509aa4,
`attestd/data/deciders.toml` dbdd01ba, `attestd/spawn_profile.py` ae06d2e7,
`supervisor/runner.py` 6a873391, `supervisor/attest_client.py` 7dcda59a.

Plan sections read whole: brain PLAN B6 (`.cache/brain-design/PLAN.md:857-946`), AMENDMENT 6
(`:1565-1579`), section 5.2 (`:399-432`), the mutation list (`:1381-1391`) and the per-task mutation
subsets (B2 `:699`, B5 `:851`, B6 `:935`); SI plan 4.7 (`.cache/si-design/PLAN.md:782-798`) and the
class table 4.9 (`:916-928`); readme-answers row "Gemini works with the other brains, not alone"
(`docs/spec/readme-answers.md:148`) and the two 2026-10-29 sections (`:1330-1361`); maps
`p7p8_map.md` (corrections first; closure lines 37 and 40) and `p9p10_map.md`.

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
   `_invocation`; `providers/claude|gemini/prep.py` become the differential oracle. The ancestor rule
   is the UNION of today's helper rule and the claude oracle's rule; neither is stricter than the
   other today (section 4). A refused account maps to a reason whose provider-book effect is DISABLE,
   not to `PROV.DISABLED` (effect NONE).
2. **D2:** the PTY sign-in relay is owned by attestd. The helper opens the PTY and spawns the frozen
   login argv as ai-<id>, then passes the master fd to attestd by SCM_RIGHTS (SI 4.7, line 792).
   attestd applies the input gate and the output gate and forwards only relay events over new
   sign-in frames on `attestd.sock`; the runner wraps them into `SignInEvent` and never holds raw
   PTY bytes. The detectors are pinned copies of `brain_cli.check_login_url`/`extract_login`, held to
   them by parity tests on a login corpus that Claude supplies (T2, rebuilt in rev 2 so that it can
   kill the host-suffix and Arabic-alternative mutations and passes the fixture secret scan).
3. **D3:** parsing and classification stay in the L0 `trader_domain.brain_cli` (Claude-ownable). attestd
   returns a `CallOutput` reply; the drained stdout/stderr bytes go in a sealed memfd with their
   sha256. For the attested kinds, attestd also extracts the answer with a minimal pinned extractor.
4. **D4:** the agy settings writer is the root helper, not attestd. Telemetry-off has no proven
   mechanism and is not claimed (UNVERIFIED, B10 egress allow-list as the only control).
   Auto-update-off rests on the environment switch plus structural guards; a B12 capture proves it.
5. Eight contract gaps block the Claude/agy path beyond the B6 list (section 2). The biggest: the
   `call.run` kind type is the attested-only `wire.CallKind`, so FORECASTER, PROBE/canary, STATUS and
   VERSION cannot run through attestd.
6. **The Gemini single-repair rule is NOT built for agy's captured failure** (corrected in rev 2).
   The rule's code is in PR #31 (`cycle.py:517-555`, `budget.py:126-193`), but it repairs only an
   answer that arrived as an OK result and failed CORE's own check. agy's CAPTURED schema break (s02)
   arrives as a runner-side ABSTAIN `PROV.INVALID_OUTPUT`/`no_structured_output` with no answer, so
   it gets no repair today, and there is no validator message to send. The reviewer's probe is RED
   against PR #31, and so is my own Linux run (section 8). Fixing it needs a P9-lane change in four
   PR #31 places and a lead decision on the repair message (U9).
7. PR #31 has two more unpinned guards the P78 surface relies on: the core canary check (no negative
   test; extra field, `ok: 1` and a wrong echo all survive) and two of the repair-permission guards.
   The reviewer's killer tests exist and pass on PR #31; the P9 lane adopts them (section 11b).
8. The next slice (P78-3, section 11) is entirely Claude-ownable: fake CLIs, the login corpus, the
   account oracle matrix with ancestor and home rows, the L0 canary schema under the existing id
   `brain.canary.v1`, unverified rows for agy telemetry and auto-update, and the B5/B6 mutation tables
   for the Claude-owned surface. It touches no ROOT file.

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
| Runner | `src/trader_harness/supervisor/{runner,link,env,attest_client}.py` | bounded: admission, prompt guard, env preflight, response correlation; `CallPort` has no concrete transport; `attest_client.CallContext` accepts `GROK_CLI` only (`attest_client.py:236,254`) and DECISION only (`:244` "PROBE invocation mapping is not implemented"); no `__main__`, no process_guard, no sign-in client | Phase 6 (docstring "Phase 6 (AR-P-06)"; HANDOFF rows 182, 266) = ROOT |
| attestd | `src/trader_safebox/attestd/{server,protocol,slots,spawn_profile,call_fault_execution,tool_watch}.py`, `data/deciders.toml` | peer auth, one-frame admission, slot leases, profile table; `protocol.py` knows only `call.run` and `CallFault` (no sign-in frame); `ExecutionPort` has no concrete implementation (`server.py:39`); a refusal sends no body | SAFE_BOX, ROOT |
| Root helper | `deploy/router/brain_spawn_helper.py` | process kernel present: staging, sealed exec context, setpriv/prlimit, pgid, RSS poll, deadline, TERM then KILL of the group, fd handoff, cleanup; entry point HELD (`_main` raises; no `RootPolicy` implementation, no accept loop) | IMAGE, ROOT |
| Root supervisor brain table (B10) | PR #25 `deploy/router/supervisor.py` | no attestd, spawn-helper or brn/ai uid rows yet | IMAGE, ROOT (PR #25) |
| CLI install | `/data/bin/claude_cli/2.1.292`, `/data/bin/agy_cli/<pin>` | not installed; `tree_sha256 = ""` in deciders, `None` in `brain_specs` | B10, user download approved 2026-10-29 |
| L0 | `trader_domain/{brain_specs,brain_cli,brain_wire,brain_outputs}.py` | specs, parsers, classifier, sign-in screen reader, wire models: on main and gated | Claude-ownable rows (claude_cli, agy_cli) |

---------------------------------------------------------------------------------------------------

## 2. Contract gaps found while mapping (beyond the B6 item list)

| # | Gap | Evidence | Consequence | Owner |
|---|---|---|---|---|
| G1 | `call.run` can carry only attested kinds | `protocol.py:157` `kind = wire.CallKind(...)`; `wire.CallKind` = FINAL, RISK, BULL, BEAR, ARMING, DRILL_CONSENT, CODE_REVIEW (`trader_safebox/wire.py:176`, mirrored in `trader_domain/guard_wire.py:297`); `server._produce` always calls `attestation.submit` | FORECASTER (B8 cycle, B12 acceptance), PROBE (canary), STATUS (`claude auth status`), VERSION (`--version`) cannot run through attestd at all | ROOT (SAFE_BOX) |
| G2 | No reply for an executed call that did not answer | `server.handle_connection` returns without a body on every refusal; `ExecutionPort` returns `AttestFrame | ObservedToolFault` only; reply bound `MAX_CALL_BYTES` 512 KiB while the stdout cap is 4 MiB | S01-S26 outcomes (timeout, quota, signed out, lockdown, output cap) cannot reach the runner's classifier | ROOT (SAFE_BOX) + Phase 6 runner |
| G3 | No schema source per kind in attestd | `CallRun` has six fields and no schema; `RootPolicy.render` must supply `schema` bytes; AMENDMENT 6 (`PLAN.md:1577`) keeps the schemas as "append-only extensions of the B2 output module ... in the main tree", and SI 4.9 puts any byte of attestd data in the SAFE_BOX class (2 reviewers plus user approval) | two placements, each with a cost (below); ROOT chooses in R3 | ROOT; oracle bytes from Claude/L0 |
| G4 | No sign-in launch mode | helper `_launch` refuses any timeout above `CLOUD_CEILING_MS` 300 s (`brain_spawn_helper.py:41,230-247`), sign-in TTL is 900 s / idle 600 s (B6); no PTY path; no frozen login/logout/status/version argv rows in `deciders.toml`; no sign-in frame in `attestd/protocol.py` | `claude auth login` and the agy paste-code flow cannot run | ROOT (IMAGE + SAFE_BOX) |
| G5 | Credential-file literals in `src/trader_harness` | `claude/prep.py:27` `.credentials.json`, `gemini/prep.py:23` `antigravity-oauth-token`, `chatgpt/prep.py:31` and `grok/prep.py:21` `auth.json`; `tests/architecture/rules/contracts.py:695-701` defers PRV-02 to "Phase 6 and Phase 7" because "the path literals to forbid do not exist yet" (they exist now). The planned SCOPE-PROVCRED literal set (`PLAN.md:909`: `.credentials.json, auth.json, .grok/, .copilot/, .kimi-code/credentials, .dsh/, credentials.yaml, oauth_creds`) does NOT contain `antigravity-oauth-token` | enforcing PRV-02 as planned turns the claude, chatgpt and grok prep modules RED; `gemini/prep.py` turns RED only if R13 adds `antigravity-oauth-token` (and every new-pin name) to the literal set, which it must, or agy's credential literal stays outside the rule | ROOT (architecture, R13) + each prep owner |
| G6 | attestd cannot write the agy settings | SI 4.7 (`si-design/PLAN.md:791`) says attestd "applies the per-provider settings templates (the agy settings.json) itself"; `/home/ai/agy` is 0700 ai-agy, attestd is 1120 | the writer must be root (the helper) with attestd supplying the template | ROOT (IMAGE); plan text to correct |
| G7 | Runner client is Grok-only and DECISION-only | `attest_client.py:236,244,254` | Claude and agy calls cannot be submitted | Phase 6 runner = ROOT |
| G8 | `call.run` carries no deadline | the six SI 4.7 fields | attestd budgets from the role category only (`LaunchProfile.timeout_budget_ms`); the runner enforces the request deadline by closing the connection, which attestd already treats as cancel (`server.py:214-246`, the `disconnect` task) | design fact, no change |

G3, the two placements of the per-kind schema bytes:

| Placement | What | Change-class cost | Proof |
|---|---|---|---|
| S1: SAFE_BOX data | `deciders.toml` pins the canonical bytes per kind (forecast, advisor, decision, `brain.canary.v1`) | every B2 schema change becomes a SAFE_BOX-class change in the same commit as the main-tree change: the BR-AUTH `DecisionV1.authority` bump (`PLAN.md:1571`), the B9 critique appends to the advisor (`tests/unit/brain/data/README.md`), the ENGINEERING/CODE_REVIEW schemas of SI18/SI20 (`:1577`) | a parity test in `tests/safebox/attestd/` that the pinned bytes equal `tests/unit/brain/data/*.schema.json` (and T4's canary file) |
| S2: core-supplied, attestd-bound (recommended) | `call.run`'s body carries `schema_id` plus the canonical schema bytes; attestd's table lists only the schema ids allowed per kind; attestd writes the bytes to `<run>/in/schema.json` (or the inline argv form) and binds their sha256 into what it attests (an appended frame field or the existing prompt-hash input, ROOT's choice) | one `CallRun` body field (R1 already edits `protocol.py`) and at most one appended frame field; B2 bumps stay main-tree, as AMENDMENT 6 says. The authority of a FINAL answer never rests on the CLI-side schema: sbox's `AuthorityStatementV1` decoder validates it at registration (BR-AUTH) | attestd refuses a schema id its table does not list for the kind; the attested hash equals the sha256 of the bytes written to `<run>/in` |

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
| Spawn (CallSpawner) | helper `_spawn`/`_child_wrapper`/`_bridge_main` (`brain_spawn_helper.py:443-537`); attestd concrete `ExecutionPort` (helper client) | helper kernel yes; `RootPolicy`, accept loop, attestd client to helper: missing | argv/env rows `CLAUDE_ARGV` (`brain_specs.py:409`), `AGY_ARGV` (`:534`), `env_required`; the fake CLIs that observe argv/env/cwd/fds | `RootPolicy.resolve/verify_tree/render` from the SF-1-verified `deciders.toml`; root supervisor brain table (PR #25 area); attestd->helper client | T-S2, T-S3, T-S4, T-S5 (goldens `--tools ""`, `--disallowedTools "mcp__*"`, never `--bare`); M18, M20, M21, M22, M28, M67 (M66 is an architecture rule, R13) |
| Environment and forbidden names | attestd `spawn_profile._check_environment` at table load (`:145-162`); helper `_invocation` (`:369-403`) | partial. attestd refuses its 13 exact names, every name ending in `_API_KEY` or `_TOKEN` (`:159`) and every name that is not upper case (`_ENV_NAME`, `:29`). That is BROADER than B5 on `_TOKEN` (B5 forbids only `_AUTH_TOKEN`/`_OAUTH_TOKEN`, `brain_specs.py:281`) and on case. What attestd misses is exactly B5's five prefixes `ANTHROPIC_`, `OPENAI_`, `CLAUDE_CODE_USE_`, `XDG_`, `TRADER_VAULT_KEY` (`brain_specs.py:272-278`; all 25 B5 names are refused, run `r2/env_compare.log`). The helper checks HOME/TMPDIR and `LD_*`/`PYTHON*` only | the B5 predicate `env_name_forbidden` is the oracle; the `prep.environment_refusal` toggle checks stay the reference | add the five prefixes; keep the stricter `_TOKEN` and case rules; the helper asserts the exact static toggles (CLAUDE_CONFIG_DIR = home/.claude, DISABLE_AUTOUPDATER=1, AGY_CLI_DISABLE_AUTO_UPDATE=1, ...) | T-S1 poisoned world; M18, M19, M24, M29 |
| Pre-call account check | see D1: helper (root) from `deciders.toml` account rows | helper checks only the home itself (`_launch`: `_directory(home, cli_uid, 0700)`) and root ancestors (`_root_parents`, `:198-205`) | `prep.py` refusal codes and the oracle matrix with ancestor and home rows (P78-3 T3) | account rows in `deciders.toml`; the union ancestor rule; walker after `_launch` and again right before `_spawn` | gated call-order and judge tests under UID 1000 plus the root-native run (D1 item 5); M64, M83 |
| Slots | attestd `SlotPool` (`slots.py`), limits `max_concurrent 3`, `per_provider 1` | yes (in-process, refuse-not-queue) | none | sign-in sessions take the same provider lease (one session per provider; a call meanwhile gets SIGN_IN_IN_PROGRESS) | M36; S19-type cancel releases the lease |
| Run-directory staging | helper `_stage`/`_write_input`/`_finish_stage` (`:338-366, 857-875`) | yes: run 0711 root, `in` root:ai 0750 with files 0640, `tmp`/`cwd` ai 0700, rmtree in `finally` | the placeholders `{system_file}`, `{schema_file}`, `{schema_json}`, `{prompt}` in the L0 rows | `RootPolicy.render` maps them to `<run>/in/system.txt`, `schema.json`, inline schema, argv prompt | T-S4; M21 |
| Output caps | attestd owned-pipe drainer | missing for claude/agy (`tool_watch.watch_owned_pipe` covers Grok DOC events only) | L0 `classify` maps `RunnerStop.OUTPUT_LIMIT` to OUTPUT_TOO_LARGE (`brain_cli.py:1121-1150`); fixture s21 | drain stdout (4 MiB) and stderr concurrently; stderr cap 256 KiB per section 5.2 needs a new `stderr_cap_bytes` row; answer 64 KiB; on overflow send helper cancel | "10 MB on stderr, no deadlock"; M14 (M12 is a B2 parsing cap, not in the B5/B6 subsets) |
| Live stop (sign-in prompt, lockdown) | attestd drainer | missing | `live_stop_reason` and `AGY_SPEC.sign_in_prompts` (CAPTURED s10/s11) as oracle | pinned `sign_in_prompts` rows; minimal live tool_use watch for claude stream-json (tool other than StructuredOutput: stop) | s11; M23 |
| Outer timeout | budget: attestd `LaunchProfile.timeout_budget_ms` (`spawn_profile.py:244`); enforcement: helper `_monitor` deadline (`:781-797`) | yes, both halves | render rules: API_TIMEOUT_MS = budget - 10 000 ms (section 5.2; `runner.py:30` keeps the preflight copy), agy `--print-timeout` = budget - 15 s (format UNVERIFIED) | render in `RootPolicy.render` with the pinned margins | s18; M17 |
| Process-group kill | helper `_terminate` (`:751-766`): TERM to the group, 5 s grace (`TERM_GRACE_NS`), KILL, reap | yes | fakes: SIG_IGN, grandchild | none for the group itself | "SIG_IGN fake killed after 5 s"; M15, M16 |
| Orphan sweep | helper (root) | missing; a grandchild that calls `setsid` leaves the pgid that `_terminate` kills | grandchild-with-setsid fake behaviour | uid-wide sweep of ai-<id> at helper start and after every teardown (call or sign-in); safe because `per_provider 1` and sign-in excludes calls | "a grandchild survivor is killed" |
| RSS cap | helper `_monitor` (1536 MiB group RSS, 1 s poll) | yes | fixture s20 | none | s20 |
| Pre-send guard (secret, size) | runner `_prompt_refusal` (`runner.py:125-137`, `_SECRET` regex); PR #31 `runtime._prompt_guard` (`runtime.py:424-431`); attestd `check_prompt` (argv limit) | yes | none | final rendered-prompt count in attestd (charter core plus role card plus user text), PROMPT_TOO_LARGE coverage in R7/R8 tests | M58 (secret-named value in the prompt): runner side R12, core side P9; M59 (vault path): core P9 |
| Static probe (version, tree, account dirs) | tree: helper `verify_tree` every launch; version: VERSION kind (G1) parsed by L0 `version_reason`; account dirs: D1 | tree hook only (no implementation) | `version_regex`, `version_argv` rows; k02 fixtures | VERSION kind, tree verification implementation (B10) | M25, M26 |
| Status probe (L1) | STATUS kind (G1) running `claude auth status` as ai-claude; parsed by L0 `parse_claude_auth_status` (`brain_cli.py:952`) | parser yes, kind missing | parser and k01/s11/s25 fixtures | STATUS kind plus frozen argv row | M27 |
| PTY sign-in relay | D2: helper PTY launch (R6), attestd relay `signin.py` plus the sign-in frames in `protocol.py`/`server.py` (R7), runner sign-in client (R12) | missing | `login_argv`, `login_url_hosts` (claude.ai, claude.com; accounts.google.com), `paste_prompts`, `success_detector`, `code_regex`, `menu_keys`; L0 `extract_login`/`check_login_url`; login corpus and login fakes (P78-3) | R6, R7, R12 | phishing URL refused, password prompt refused (English and both Arabic forms), TTL expiry kills the group, second session BUSY, code never in logs/results; M60, M61, M62, M63, M68 |
| Post-sign-in sequence (`PLAN.md:899`: "L1 status probe, then one canary, then DONE_OK") | runner (R12) for status and DONE_OK; core (P9) for the canary | missing on both sides (PR #31 has no `SignInEvent` handling) | none | runner: relay success -> `VERIFYING` -> STATUS kind -> `DONE_OK`, or `FAILED` with `PROV.NOT_SIGNED_IN` | core: on DONE_OK runs its "after sign-in" canary (`PLAN.md:902`); no DECISION call before it passes (`CURRENT_CANARY_REQUIRED`, `runtime.py:436-437`, built); the plan-text order is restated in section 9 |
| Sign-out and Remove | claude `auth logout`; agy `/logout` menu key in the PTY (R6 launch mode); "Remove deletes the account HOME only after sign-out" (`PLAN.md:901`): a root step in the helper (R6), ordered by core's `brain.account.remove` verb (PR #31 `brain_records.py:297`) | missing | `logout_argv`, `logout_menu_key` rows | frozen logout rows; root home deletion only after a logout that succeeded | a Remove without a successful sign-out deletes nothing |
| Canary {ok, echo} | schema: L0 (new, id `brain.canary.v1`); scheduling and echo check: core (PR #31 `runtime.py:686-706`); run: PROBE kind (G1) | core check built but UNPINNED: no negative test; an extra field, `ok: 1` and a wrong echo each SURVIVED the PR #31 test set (reviewer rv23, Linux) | L0 canary schema plus strict parser (P78-3 T4) | PROBE kind; canary schema bytes per G3 | P9 adds the negative tests now (section 11b); M37 (core backoff 15 min to 6 h, P9 lane) |
| agy settings | D4: helper writer | pure transformations only (`gemini/prep.py:134-153`) | `SETTINGS_OVERRIDES`, `merge_settings`, `settings_refusal` as oracle; agy unverified rows | R10 | parity vs oracle; settings refused leads to no call |
| process_guard (runner) | `supervisor/__main__` (missing) | missing | none | PR_SET_DUMPABLE 0, RLIMIT_CORE 0, umask 077 | M65 |
| T-S7 (`PLAN.md:928`) under AMENDMENT 6 | runner `__main__` process_guard (R12); uid separation (B10) | missing | none | (a) a process of the runner's own uid cannot read `/proc/<runner>/environ` or `/mem` (PR_SET_DUMPABLE 0): testable under the UID 1000 gate; (b) a fake running as ai-<id> cannot read them for the runner, attestd or the helper (different uids since AMENDMENT 6): root-native leg (R13) | M65 |
| Property file 4 (`PLAN.md:933`, `test_account_properties.py`) | core provider book and the `brain.account.activate` verb (PR #31) for "the active account changes only on USER_SWITCH"; the runner (R12) for "the runner never selects an account" | missing | none | runner half: the account comes from the frame verbatim; no account-choice path (a static test plus a behavioural one) | core half: a Hypothesis property over QUOTA, SIGN_IN_EXPIRED, ACCOUNT_BLOCKED, OK and USER_SWITCH sequences (P9 lane); M32 |
| Attestation | attestd `_produce` -> sbox `attest.sock` | yes for the attested kinds (synthetic backend only) | none | answer extractor for claude/agy (D3) | - |

Map step 5 (`p7p8_map.md:40`) closes only when T-S1..T-S7 and property file 4 pass; the two new rows
give each of them an owner.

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
   - owner of every entry = the profile's `cli_uid`, never root (both oracles now refuse uid 0:
     claude `prep.py:143`, gemini `prep.py:122` since `a551ce7b6`);
   - the home itself: a directory owned by `cli_uid`, mode exactly 0700 (the helper's `_directory`
     today; the claude oracle's `account_dir_refusal`; the gemini oracle does not judge the home);
   - ancestors of the home: the UNION of two rules that differ today. The helper's `_root_parents`
     (`brain_spawn_helper.py:198-205`) refuses an ancestor that is not root-owned or is group/other
     writable, but accepts setuid, setgid and sticky bits and does not check the traverse bit. The
     claude oracle's `ancestor_refusal` (`prep.py:76-93`) also accepts an ancestor owned by the
     account uid, but refuses the special bits 0o7000 and a missing traverse bit. R5's rule: a
     directory, not a link, owned by root, no 0o022, no 0o7000, other-execute set. The one pinned
     divergence from the oracle: an ancestor owned by the account uid (oracle accepts, helper
     refuses). The gemini oracle checks no ancestor; T3's ancestor rows use the claude judge for both
     providers.
   The loader validates these rows (relative, no `..`, no NUL, the auth file last, at most 4 rows).
   The credential file names live only here and in `deploy/router` data. That resolves G5 for
   Claude/agy.
2. The helper runs the generic `lstat` walker over the Launch's account rows twice: right after
   `_launch()` and again immediately before `_spawn` (where `verify_tree` is re-run), never following
   a link and never opening a file. Refusals form a closed set:
   - `NOT_SIGNED_IN` when the auth file is missing (no spawn); the runner maps it to
     `PROV.NOT_SIGNED_IN` (effect SIGN_IN_NEEDED).
   - `ACCOUNT_METADATA_REFUSED` for every other failure (symlink, mode, owner, kind). It must map to
     a reason whose effect is DISABLE ("DISABLED until a person acts", `brain_wire.py:142-144`).
     `PROV.DISABLED` does NOT do that: its effect is NONE ("already disabled", `brain_wire.py:197`),
     so the book would keep scheduling and every call would be refused. Options:
     (a, recommended) a new appended reason `PROV.ACCOUNT_CUSTODY_REFUSED` with effect DISABLE and
     NTC AI_UNAVAILABLE: an L0 change to `brain_wire.py` (`BrainReason`, `REASON_EFFECTS`,
     `REASON_NTC_NAMES` and their exhaustive tests) under a one-line lease, because the P9 lane also
     edits L0 wire files;
     (b, fallback without a lease) the existing `PROV.SANDBOX_UNAVAILABLE` (effect DISABLE) with
     detail code `account_metadata:<code>`; its portal meaning is the CLI's own sandbox (C14), so the
     portal text must name the detail code;
     (c, rejected) `PROV.ACCOUNT_BLOCKED`: it tells the user the vendor blocked the account, which
     sends him to the wrong remedy.
   The DISABLE effect is the human-acknowledgement path; no separate security event is proposed
   (`SecurityEventKind` has no such kind, and adding one would be another L0 lease).
   The judge is a pure function over an `os.stat_result | None` and the row, so the differential
   test runs without root.
3. Environment half: `spawn_profile._check_environment` gains B5's five forbidden prefixes and keeps
   its stricter `_TOKEN` suffix and upper-case rules. The one-way parity test (R4) lives in
   `tests/safebox/attestd/`, as `tests/safebox/test_wire_parity.py` already pairs SAFE_BOX with L0
   in tests. The helper `_invocation` asserts the exact rendered static toggles of the profile, as
   well as HOME and TMPDIR.
4. `providers/claude/prep.py` and `providers/gemini/prep.py` stay as they are (bounded, gated)
   until ROOT lands 1-3. After that, the differential test (Claude, P78-4) proves that the oracle
   and the helper agree on T3's matrix, row by row, with the divergences of item 1 pinned. When ROOT
   enforces PRV-02 / SCOPE-PROVCRED (with `antigravity-oauth-token` in the set, G5), Claude removes
   `view_of`, `call_refusal` and the credential literals from both prep modules (the pure judges can
   stay as tested L-SERVICE oracles or move into `tests/unit/brain/`). The ChatGPT and Grok prep
   modules carry the same literals; their owners take the same step.
5. Proof obligations (map step 4, `p7p8_map.md:37`: "a test proving that the privileged owner runs
   the check before each claude_cli (1101) and agy_cli (1102) launch, and that the runner uids
   1131/1132 never inspect the account homes").
   Correction of rev 1: the root-native harness of `tests/unit/deploy/test_brain_spawn_helper.py`
   (`_native_main`, `:767-829`) is NOT run by any gate. `scripts/linux_gate.py:1221-1231`
   (`uid_fixture_spec`) runs only a root bootstrap and then the unchanged inner pytest as uid 1000
   (`scripts/linux_uid_peer_fixture.py` docstring); ordinary pytest asserts `os.geteuid() == 1000`
   (`test_brain_spawn_helper.py:64`); the harness runs only through the explicit command
   `python -m tests.unit.deploy.test_brain_spawn_helper --root-native`, and no file in `scripts/` or
   `tests/` on main, PR #25 or PR #31 calls it. So the proof splits:
   - (i) GATED, closes map step 4 at gate level: ordinary UID 1000 pytest in
     `test_brain_spawn_helper.py`. A pure judge over `stat_result | None` agrees with T3's matrix
     (P78-4). A walker that takes an injected `lstat` stops at the first refused entry and never
     opens a file (an audit hook sees no `open`). A call-order spy, for the claude_cli (1101) and
     agy_cli (1102) launches, proves `_launch` -> walker -> `verify_tree` -> walker -> `_spawn`, and
     that a refusal at either walker means `_spawn` is never called. A runner-side audit hook proves
     that 1131/1132 code does no `lstat`/`open` under `/home/ai` during a call, a status probe and a
     sign-in (T-S6 extended, R12).
   - (ii) REAL-KERNEL, required before B12: the root-native run with a planted 0644 auth file and a
     symlinked `.claude` under a real root-owned tree gives `ACCOUNT_METADATA_REFUSED` and no fork.
     It becomes authoritative only when R13 adds a gate step that runs `--root-native` with no skip
     and turns RED when its report lacks a declared control (account walker before fork, sign-in
     PTY, orphan sweep). Until then it is a recorded supplemental run, which does not by itself
     close step 4.
   Import-linter stays GREEN with AR-SB-01/02 unchanged.

---------------------------------------------------------------------------------------------------

## 5. Decision D2: the PTY sign-in relay

The PTY launch is the same for both options (helper, root): `os.openpty`; `TIOCSWINSZ` 50x500 on
the master; child `setsid` plus `TIOCSCTTY` on the slave, which becomes fds 0-2; setpriv/prlimit as
for calls; `TERM=xterm-256color`; a frozen argv from the table (claude `auth login`; agy: see U3);
its own ceiling (TTL 900 s, idle 600 s) instead of `CLOUD_CEILING_MS`. The master goes to attestd
by SCM_RIGHTS, and the group plus the uid sweep end the session.

| Option | Who reads the raw PTY text and gates the keystrokes | Verdict |
|---|---|---|
| X (recommended) | attestd: a 64 KiB ring, zeroed at the end; the input gate (only bytes matching the pinned code regex `[\x21-\x7e]{8,2048}`, then `\r`, plus the spec's fixed menu keys; at most 3 attempts); the output gate (pinned copies of `strip_terminal`, `check_login_url` with the provider's hosts, the password prompt (`password`, `passphrase`, `كلمة المرور`, `كلمة السر`), token-shaped runs, the paste prompt, the success line); it emits only relay events `{state, url, needs_paste, user_code, reason}` over the sign-in frames of R7; the runner wraps them into `SignInEvent` (`brain_wire.py:484`) | the credential is created in this flow, so the custody class (SAFE_BOX) holds both the fd and the filter. "The runner sees only the PTY relay" (AMENDMENT 6, SI 4.7) holds literally. Cost: about 150 lines of pinned detector copies, bound by parity tests to the L0 originals |
| Y | attestd keeps only the input gate and a password-prompt kill; the raw PTY text goes to the runner, which runs L0 `extract_login` | cheaper, but SERVICE code then sees raw PTY bytes, which may include token-shaped text, and a compromised runner could hide a password prompt from the relay |

Defence in depth that stays in both options: core re-checks every URL with `check_login_url`
before the portal shows it (B7). The portal has no password field (M80). `claude setup-token` and
`--console` never appear in any row. The `SignInEvent` docstring ("The raw PTY output never leaves the
runner") becomes stricter under option X (the runner never has it); T7 corrects that docstring line
once ROOT acknowledges D2.

Claude supplies the login corpus (P78-3 T2). It is the parity oracle for the pinned detectors, so
each detector branch and each listed mutation needs a cell that tells the original from the mutant
(section 11, T2): exact-host equality needs sub-domain and suffix-attached hosts (an `endswith` check
would accept `www.claude.ai`, `sub.accounts.google.com`, `evilclaude.ai` and
`notaccounts.google.com`, but not the look-alikes `claude.ai.evil.example` and
`accounts.google.com.evil.example`; run `r2/t2_cells_probe.log`); `_PASSWORD_PROMPT` has two Arabic
alternatives (`brain_cli.py:154-158`) and each needs its own cell; the token-shape rule needs one cell
per missing character class.

---------------------------------------------------------------------------------------------------

## 6. Decision D3: where the output is parsed and classified

| Option | Verdict |
|---|---|
| attestd classifies (a pinned copy of `parse_claude_stream`, `parse_agy_envelope`, `classify`, `lockdown_fault`: about 1 600 lines) | REJECTED: a second classifier in SAFE_BOX doubles the S01-S26 and mutation work, and the copies drift |
| attestd replies with bounded tails only | REJECTED: `classify` needs the whole stream (the init event first, tool uses, the one final event), and the 512 KiB reply bound would silently lower the 4 MiB cap |
| **Sealed memfd handoff (recommended)** | attestd writes the stdout and stderr bytes it drained into a `memfd_create(MFD_ALLOW_SEALING)`, seals it with WRITE/GROW/SHRINK/SEAL (the helper already does this for its exec context, `brain_spawn_helper.py:406-433`), and sends it read-only with a `CallOutput v1` reply. The reply carries the call identity (from the bound profile), the exit status or signal, the stop (the `RunnerStop` vocabulary), the CLI version, t_start/t_end, the stdout/stderr sha256, `attested: bool` and, for attested kinds, `answer_sha256`. The runner verifies the sha256 before parsing, runs the L0 `parse_stdout` plus `classify` plus `lockdown_fault`, and refuses INVALID_OUTPUT if its extracted answer differs from attestd's `answer_sha256` |

For the attested kinds (FINAL, RISK, BULL, BEAR, ARMING, DRILL_CONSENT, CODE_REVIEW), attestd
extracts the answer with a minimal pinned extractor: claude, the single `result` event's
`structured_output`; agy, the envelope's `structured_output` field. It is parity-tested against
`brain_cli` on S01-S26, and that is what it hashes into the attest frame. Pre-spawn refusals (G2) use
a closed `CallFault` code set: NOT_SIGNED_IN, ACCOUNT_METADATA_REFUSED, PROFILE_HELD, SLOT_BUSY,
PROMPT_TOO_LARGE, SETTINGS_REFUSED, SIGN_IN_IN_PROGRESS.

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
recaptured (s01, s02, s10/s11, k02, help/flags). That is a B10/B12 task, not P78-3. A new pin may
also rename the agy credential file; its name then joins the SCOPE-PROVCRED set (G5) in the same step.

---------------------------------------------------------------------------------------------------

## 8. Where the Gemini single-repair rule lives, and why it does not bind agy yet

Rule (readme-answers:148; brain plan C24 and AMENDMENT 3 item 3): a schema-breaking answer gets at
most ONE repair call to the same brain "with the exact validation error", within the round deadline
and the budget. If the repair also fails, only that answer counts as an abstention for that round.
Gemini stays in the discussion, and its seat may fall back to the next brain for the role. The row
was written for agy's O2 capture: "status SUCCESS with an answer that breaks the schema".

### 8.1 What PR #31 builds

| Part | Where (PR #31 `3abde9de4`) | Shape it accepts |
|---|---|---|
| Recording the check | `runtime.py:641-653`: `check` is `NOT_CHECKED` unless `outcome is OK` and the purpose is DECISION; `check_reason`/`check_message` are set only then | an OK result whose answer fails CORE's validator |
| Repair permission | `cycle.py:517-531` `_repair_message`: attempt 0, `Abstain(INVALID_OUTPUT)` from the parser, `row.result.outcome is OK`, `row.check is ABSTAIN`, `row.check_reason is INVALID_OUTPUT`, `row.check_message == parsed.message` ("Provider-reported refusals ... never become repair permission") | same |
| Availability | `cycle.py:533-546` `_repair_available`: remaining deadline > 0 and `policy.max_repair == MAX_ATTEMPT` (`brain_keys.py:115`, `episode.max_repair`, default 1, range 0..1) | any |
| Scheduling | `cycle.py:548-555` `_one`: attempt 0, then at most attempt 1 with `first[3]` (the repair message); `repaired[3]` is discarded | any |
| Replay check | `cycle.py:226-253` `_check_repair_origin`: the original must be `outcome OK`, `check ABSTAIN`, `INVALID_OUTPUT`, non-empty `check_message` | same as the first row |
| Budget exemption | `budget.py:126-168` `_checked_original` and `:171-193` `_invalid_repair`: the same four conditions | same |
| Message binding | `cycle.py:397-404`: a repair whose message is not in the prompt is refused (`REPAIR_MESSAGE_BINDING_REFUSED`) | any |
| Journal | `brain_records.py:177` (C24: attempt 0 is the call, 1 its single repair), `:573` (a repair cannot omit its original attempt) | any |
| Abstention | the failed repair ends as `CycleRequestFinish` with the Abstain reason; the pool skips ABSTAIN rows (`pool.py:353`) | any |
| Seat fallback for discussion roles | L0 `brain_ensemble.RoleRouting.chain` on main (seat plus at most 2 hops among READY; BULL agy > grok > codex > claude; `brain_ensemble.py:34-41`) | the table exists; its per-round use is B9, not built |
| Never alone | the pool's `ensemble.pool.min_ok` (PR #31); the SI 4.7 quorum at sbox `authority.register` (ROOT) | - |

### 8.2 Why agy's captured failure gets no repair (rev 1 was wrong)

The CAPTURED s02 fixture (`tests/fixtures/brain/agy_cli/s02-schema-unsatisfiable.json`) is an
envelope with `status` SUCCESS, the answer only in `response` text and no `structured_output`. Its
expected classification is `PROV.INVALID_OUTPUT`, detail `no_structured_output`, `output_json` null
(`brain_cli.py:1264`; the response text is never read, `:649-651`, mutation M04). A result with a
reason must be ABSTAIN and carry no answer (`brain_wire.py:471-472`). So the runner returns an ABSTAIN
result; core records `NOT_CHECKED` with no check reason and no message; `_repair_message` returns None
at four of its conditions; and `_check_repair_origin` and `_checked_original` would refuse the repair
even if it were sent. Claude's `error_max_turns` (`brain_cli.py:1255-1256`) has the same shape.

Evidence:
- Reviewer rv23, Linux leg B on a PR #31 copy: the probe
  `test_provider_side_invalid_output_gets_exactly_one_repair` FAILED (no attempt-1 frame within 1 s),
  `test_agy_s02_is_a_runner_side_invalid_output` PASSED; with `test_cycle_repair.py` 1 failed,
  25 passed (`rv23/linux-probe-run-0001`). With mutant P5 (the outcome condition removed) the probe
  still fails, because the other conditions block it too.
- Rev 2, my own run, Linux leg B on a `git archive` export of PR #31 `3abde9de4` with the rv23 probes,
  the canary and repair killers and `test_cycle_repair.py`: 1 failed (the same agy probe), 31 passed
  (`r2/linux-pr31-probes.log`). The canary and repair killers pass on the unmodified PR #31.

### 8.3 What the fix needs (P9 lane, after the lead's decision U9)

| Option | What | Verdict |
|---|---|---|
| (a, recommended) | Treat a runner-side `INVALID_OUTPUT` whose `detail_code` is `no_structured_output` or `error_max_turns`, on a final event that reported success (agy `status` SUCCESS; claude's max-turns final), as a repairable schema failure. Core builds a FIXED repair message from the detail code and the schema id (for example `PROV.INVALID_OUTPUT no_structured_output: answer only with one JSON object valid against brain.forecast.v1`), records it as the check message, and the four places of 8.1 (runtime record, `_repair_message`, `_check_repair_origin`, `_checked_original`) accept the new origin shape through ONE shared predicate. All other provider-reported refusals stay excluded | keeps M04 (no response text read). It applies to every provider with that shape, not only agy. It does NOT meet the literal "exact validation error" of readme-answers:148, because no validator ever saw an answer |
| (b) | Give core's validator a candidate answer from agy's `response` text (an EXTRACT path) | REJECTED: it reads the response text, which B5 forbids (M04, `brain_cli.py:649-651`). It would not help s02 either: that `response` holds TWO JSON objects, and B2's EXTRACT rule (`PLAN.md:684`) makes that AMBIGUOUS_OUTPUT, still with no validator message |

U9 (lead, and the user if the lead reads readme-answers:148 as requiring a real validator message):
accept option (a)'s fixed message as "the exact validation error" for runner-side schema failures,
or not. PR #31 excludes provider-reported refusals on purpose, so this is a policy choice, not a bug
fix.

Acceptance, written RED-first against PR #31 (it is RED today):
1. `rv23/test_rv23_agy_repair.py` moved into `tests/unit/brain/test_cycle_repair.py`: the s02-shaped
   runner ABSTAIN (`INVALID_OUTPUT`, `no_structured_output`) gets exactly one attempt-1 request whose
   prompt carries the fixed message; a second failure becomes an abstention; there is no third call;
   Claude's predictions still finish the cycle.
2. The same test with every other runner-side refusal (QUOTA, TIMEOUT, LOCKDOWN, `INVALID_OUTPUT`
   with any other detail code) gives no repair.
3. B9 later: the per-round repair and abstention in the discussion, and the seat fallback through
   `RoleRouting.chain`.

Which PR #31 repair guards are pinned today (reviewer rv23, Linux leg B, 150-test set
`test_cycle_repair`, `test_cycle`, `test_runtime`, `test_admin`, `test_pool_runtime`,
`config/test_brain_keys`): P2 (`max_repair` ignored), P4 (no deadline) and P6 (key range widened)
KILLED; P1 (attempt guard removed), P3 (check message not compared) and P5 (outcome guard removed)
SURVIVED. P1 is equivalent at engine level (`_one` discards `repaired[3]`), so its killer is a direct
test of `BrainCycleEngine._repair_message`; P3 is a real gap; P5 is redundant today (the other
conditions block the same results) and must be re-run after option (a) changes those conditions. The
killers `rv23/test_rv23_repair_killers.py` KILLED P1 and P3 on Linux and pass on the unmodified code.

The rule lives in the P9 lane (PR #31 cycle/runtime/budget, B9 later), not in `providers/gemini`: a
provider module cannot schedule a call, and C24 forbids the runner from retrying.

---------------------------------------------------------------------------------------------------

## 9. Proposed ROOT coordination (text for the lead to post; Claude does not edit HANDOFF)

Proposed HANDOFF "Now" line:

> **P7/P8 runtime under AMENDMENT 6 (Claude 85437152 design P78-2 rev 2, 2026-10-29):** the Claude/agy
> execution path needs SAFE_BOX/IMAGE/Phase 6 changes R1-R13 below (design
> `.cache/claude-85437152/p7-p10/P78-2-design/design.md`). Claude edits none of these files. ROOT
> chooses per item: BUILD (ROOT, on its branch) or LEASE (Claude on a `claude/` branch, named files
> only, ROOT reviews before merge). Claude supplies the oracles first (fake CLIs, login corpus,
> account matrix, canary schema). Formal P7/P8 exit still waits for P5/P6 (user 2026-10-29).

| # | Request | Files (ROOT-owned) | Acceptance |
|---|---|---|---|
| R1 | Non-attested run kinds FORECASTER, ADVISOR (if distinct from BULL/BEAR/RISK), PROBE, STATUS, VERSION in `call.run`; `wire.CallKind` unchanged; `AttestFrame` unchanged unless R3 chooses S2 with an appended schema hash | `attestd/protocol.py`, `attestd/server.py`, `tests/safebox/attestd/test_protocol.py`, `test_server.py` | an attested kind still submits exactly one frame; a non-attested kind submits none; an unknown kind refuses |
| R2 | `CallOutput v1` reply with a sealed memfd, plus closed `CallFault` codes for pre-spawn refusals (D3) | `attestd/protocol.py`, `server.py`, `call_fault_execution.py` | runner-side sha256 match; the memfd is sealed (write/grow/shrink fail); the 4 MiB cap holds through the handoff |
| R3 | `deciders.toml` rows per profile: `account` entries (D1 item 1), `status_argv`, `version_argv`, `login` {argv, ttl_ms 900000, idle_ms 600000, menu_keys, code_regex}, `logout` {argv or menu_key}, `sign_in_prompts`, agy `settings` {relative path, overrides}, `stderr_cap_bytes` 262144; and the schema placement of G3: S1 (bytes per kind, including `brain.canary.v1`) or S2 (allowed schema ids per kind only); loader and validation | `attestd/data/deciders.toml`, `attestd/spawn_profile.py`, `tests/safebox/attestd/test_spawn_profile.py`; in the SAME commit `brain_specs.DECIDERS_PROFILE_SHA256` (and `DECIDERS_SUBSET_SHA256` if the subset grows), the only Claude lines touched, leased to ROOT for that commit | the existing L0 byte-pin test GREEN on the new bytes; parity of status/login/logout/sign_in_prompts with the L0 rows; under S1 a parity test against `tests/unit/brain/data/*.schema.json`; under S2 a refusal of an unlisted schema id |
| R4 | B5's five forbidden prefixes (`ANTHROPIC_`, `OPENAI_`, `CLAUDE_CODE_USE_`, `XDG_`, `TRADER_VAULT_KEY`) in `spawn_profile._check_environment` | `attestd/spawn_profile.py`, `tests/safebox/attestd/test_spawn_profile.py` | ONE-WAY parity: every name, prefix sample, suffix sample and poisoned variant (lower case included) that `brain_specs.env_name_forbidden` refuses is refused by attestd (B5 a subset of attestd); attestd's stricter `_TOKEN` suffix and upper-case rule stay, pinned by their own test; M19, M29 |
| R5 | Helper account-entry check (D1): the union ancestor rule, a pure judge plus an injected-`lstat` walker, run after `_launch` and again before `_spawn`; the refusal codes of D1 item 2 | `deploy/router/brain_spawn_helper.py`, `tests/unit/deploy/test_brain_spawn_helper.py` | GATED (UID 1000): the judge agrees with T3's matrix (the pinned divergences only); the call-order spy for 1101 and 1102 (D1 item 5 (i)); no `open` of an account entry (audit hook); REAL-KERNEL: the root-native run of D1 item 5 (ii), authoritative once R13's gate step exists; M64, M83 |
| R6 | Helper sign-in launch mode (PTY, frozen login and logout argv or menu key, 900 s/600 s ceilings, master fd to attestd) and the Remove step (delete the account HOME only after a sign-out that succeeded) | `brain_spawn_helper.py`, its test | TTL expiry kills the group; the master is the only fd passed; `TERM=xterm-256color`; a Remove without a successful sign-out deletes nothing; M63 |
| R7 | attestd sign-in relay (D2 option X): input and output gates, relay events, one session per provider on the provider lease; the sign-in frames on `attestd.sock` (`signin.start {account_id}`, `signin.code {session_id, code}`, `signin.cancel {session_id}`; relay events as replies) and their routing in the server | `trader_safebox/attestd/signin.py` (new), `attestd/protocol.py`, `attestd/server.py`, `tests/safebox/attestd/test_signin.py` (new), `test_protocol.py`, `test_server.py` | parity with L0 `extract_login`/`check_login_url` on Claude's login corpus; only code bytes plus `\r` reach the PTY (spy); a call during a session gets SIGN_IN_IN_PROGRESS; M60, M61, M62, M68 |
| R8 | attestd owned-pipe drainer for claude/agy: concurrent caps, live sign-in-prompt stop, minimal live tool_use watch, attested-answer extractor (D3), the rendered-prompt count | `trader_safebox/attestd/drain.py` (new) or `call_fault_execution.py`, tests | 10 MB stderr with no deadlock; s11 stops at once; S01-S26 answer bytes equal to `brain_cli` extraction; PROMPT_TOO_LARGE at the pinned byte bound; M14, M23 |
| R9 | Helper uid-wide orphan sweep at start and after each teardown | `brain_spawn_helper.py`, its test | a setsid grandchild of a fake is gone after the call; nothing of another uid is touched |
| R10 | Helper agy settings writer (D4) and the SI 4.7 text correction ("attestd supplies the template; the root helper writes") | `brain_spawn_helper.py`, its test; `.cache/si-design/PLAN.md:791` | differential test against `gemini/prep.merge_settings`/`settings_refusal`; refusal means no call |
| R11 | Production `RootPolicy` and the root supervisor brain table (B10): resolve from the SF-1-verified table, `verify_tree` on every launch, render (API_TIMEOUT_MS = budget - 10 000; agy `--print-timeout` = budget - 15 s), accept loop, uids 1101/1102/1120/1131/1132 | `deploy/router/supervisor.py` (PR #25), `brain_spawn_helper.py`, `deploy/router/*` | B10 container checks; M25, M67 |
| R12 | Phase 6 runner: lift the GROK-only / DECISION-only limits of `CallContext`; a concrete `CallPort` over `attestd.sock`; map the D1/D3 codes to `BrainReason` (D1 item 2); `__main__` with process_guard; no retry; the sign-in client (`SignInSession`: core's `signin.start/code/cancel` to the R7 frames, relay events wrapped into `SignInEvent`); the post-sign-in sequence (relay success -> VERIFYING -> STATUS kind -> DONE_OK or FAILED); the runner halves of T-S7 and property file 4 (section 3); the runner side of M58 | `src/trader_harness/supervisor/{attest_client,runner}.py`, `__main__.py` (new), `signin.py` (new), `tests/unit/brain/test_attest_client.py`, `test_runner.py`, `test_signin.py`, `test_account_properties.py` (runner half) | GATED (UID 1000): S01-S26 end to end with Claude's fakes through runner, attestd and the helper kernel, the uid switch replaced by a test double and the brn peer uids supplied by the existing UID peer fixture (`scripts/linux_uid_peer_fixture.py`); T-S1..T-S6, T-S7 (a); REAL-UID: the same scenarios and T-S7 (b) in the root-native leg once R13 adds it; M18, M35, M58, M65, M73 |
| R13 | Architecture and gate: the PRV-02 / SCOPE-PROVCRED enforcement time (removes the deferred row, `contracts.py:695-701`) with `antigravity-oauth-token` and every new-pin credential name in the literal set; the AR-B-11-SPAWN contract; M66; appending the helper/attestd/PTY spot tests to `ARM64_SPOT_TESTS` (`scripts/linux_gate.py:185`); a root-native gate step for `python -m tests.unit.deploy.test_brain_spawn_helper --root-native` (a linux_gate leg or the container gate (c)) that runs with no skip and is RED when its report lacks a declared control | `tests/architecture/rules/{contracts,scope}.py`, `pyproject.toml`, `scripts/linux_gate.py` | import-linter GREEN; arm64 GREEN with no skip; the root-native step GREEN with every declared control row present |

Order that unblocks B12 soonest: R3 and R1 (table and kinds) -> R11 and R12 (FORECASTER calls flow)
-> R2 and R8 (classification) -> R5 (account check) -> R6 and R7 (sign-in) -> R9, R10 -> R13. B12
needs all of them, plus the user's acts: downloads (approved), BR0-BR5 and the sign-ins.

Plan-text corrections for the lead to record with ROOT's acknowledgement: SI 4.7 line 791 (G6);
B6 line 899 ("on success: L1 status probe, then one canary, then DONE_OK") becomes "the runner runs
the status probe and reports DONE_OK; core runs the after-sign-in canary, and no decision call runs
before it passes" (the safety property, no decision before a passing canary, is unchanged; it is
already enforced by `CURRENT_CANARY_REQUIRED`).

---------------------------------------------------------------------------------------------------

## 10. Mutation ownership (B5 and B6 subsets of the Phase 7/8 exit `mutations_killed`)

The subsets: B5 M01-M04, M27, M31, M61, M68 (`PLAN.md:851`); B6 M14-M29, M35-M37, M58-M68, M73
(`:935`). Labels below are the plan's (`:1383-1391`).

| Mutations | Code they mutate | Owner |
|---|---|---|
| M01-M04 (parsing), M23 L0 side (lockdown init ignored), M27 (authMethod api_key accepted), M31 (throttle as QUOTA), M61 L0 side (URL allow-list removed), M68 L0 side (password prompt not refused) | `trader_domain/brain_cli.py` (claude/agy paths) | CLAUDE (P78-3 T6) |
| M19 (GH_TOKEN allowed), M22 (`--tools ""` dropped), M24 (auto-update env removed), M28 (`--bare` added), M29 (CLAUDE_CODE_OAUTH_TOKEN allowed) | `trader_domain/brain_specs.py` rows | CLAUDE (T6); the same mutations on the SAFE_BOX copies (R3/R4) are ROOT's |
| M14 (stderr not drained), M23 live side, M60 (PTY writes non-code bytes), M61 relay side, M62 (code journaled or logged), M68 relay side | attestd (R7, R8) | ROOT |
| M15, M16, M17, M20, M21, M25, M63, M67 (shell=True) | helper and `RootPolicy` (R5, R6, R9, R11) | ROOT |
| M83 (ai homes 0755), M84 (/data/bin writable by an ai uid) | container checks (R11, B10) | ROOT |
| M66 (a second SCOPE-PROC row, or subprocess in trader_dash) | architecture rules (R13) | ROOT |
| M18 (env from os.environ), M35 (runner retry), M65 (PR_SET_DUMPABLE removed), M73 (runner skips the server-uid check), M58 runner side (a secret-named value in the prompt: `runner._prompt_refusal`) | runner (R12) | ROOT |
| M26 (version check removed) | runner correlation (`runner.py` VERSION_MISMATCH) and the VERSION kind | ROOT |
| M36 (parallel calls on one account) | attestd `SlotPool` | ROOT |
| M64 (the harness opens the credential file) | helper walker (R5, audit hook) and T-S6 over the runner (R12) | ROOT |
| M37 (canary loop without backoff), M30, M32-M34 | core B7 (PR #31) | P9 lane |
| M58 core side (`runtime._prompt_guard`), M59 (vault path in the prompt) | core prompt guard (PR #31) | P9 lane |
| PROMPT_TOO_LARGE (attestd rendered-prompt count) | attestd `check_prompt` and R8 | ROOT; no M-number, covered by R8's acceptance |
| M12 (a size cap removed) | B2 parsing (`brain_outputs`), not in the B5/B6 subsets | not a P7/P8 item |

Each RED is recorded on a scratch copy and the tree restored byte-exact, as in the lane's method.

---------------------------------------------------------------------------------------------------

## 11. Next slice: P78-3 task list (Claude-ownable, fake CLIs only, no ROOT file)

Branch: `claude/p7-p8-providers` cut from `origin/main` (as the collisions map advises, so the
provider PR stays separate from this docs PR), or `claude/p7-p8-docs` if the lead prefers one PR.
Files outside this list are not touched. Commands as in the lane task (Windows pytest with the
lane PYTHONPATH and `--basetemp=C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p7-p10/pt/P78-3`, with
TMP/TEMP pointed under that basetemp; ruff check and format --check; `mypy --strict` on the new files;
`C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <paths> -q -p no:cacheprovider`;
one broader leg-B run of `tests/unit/brain tests/architecture`). Evidence goes to
`.cache/claude-85437152/p7-p10/P78-3/`.

Already done in rev 2 (commit `a551ce7b6`, not to be redone): the token-shape class cells in
`test_cli_parsers.py`, the special-bit traversable-ancestor cells in `test_prep_claude.py`, and the
agy root-uid refusal in `gemini/prep.py` with its cell in `test_prep_gemini.py`.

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
- New: `tests/fixtures/brain/claude_cli/login/l*.json` and `tests/fixtures/brain/agy_cli/login/l*.json`,
  outside the `*/*.json` glob of `tests/unit/brain/cli_fixtures.py:324-325`, so the B5 conformance
  run is unchanged. Format: `{scenario, provider, title, provenance, source, derivation, input:
  {pty_lines, slots}, expect: {url_ok, refusal, refused_host, paste_prompt, password_prompt,
  token_shaped, success}}`.
- Secret-shaped inputs are never stored literally. The B5 secret scan (`FORBIDDEN_SHAPES`,
  `tests/unit/brain/test_fixture_conformance.py:69-83`) scans only `fixture_paths()` plus the README
  (`:255-264`), so it would not see `login/*.json`; and stored literally, the userinfo cell matches
  its e-mail shape (`claude.ai@evil.example`, run `r2/t2_cells_probe.log`) and the token cells must
  match its token shapes by definition. So each such input is a named slot in `pty_lines`
  (`{userinfo_url}`, `{token_prefixed}`, `{token_long_run}`) that the test expands at run time from
  parts held in the test module (for example `"https://claude.ai" + "@" + "evil.example/oauth"`).
- Cells (each with its expected value from the L0 detectors; both providers unless named):
  l01 paste-code screen (agy derived from the CAPTURED s10 lines; claude SYNTHETIC, no Claude login
  transcript exists: `CLAUDE_SPEC.unverified`); l02 look-alike host (`claude.ai.evil.example`,
  `accounts.google.com.evil.example`): HOST; l03 sub-domain host (`www.claude.ai`,
  `sub.accounts.google.com`): HOST; l04 suffix-attached host (`evilclaude.ai`,
  `notaccounts.google.com`): HOST; l05 trailing-dot host (`claude.ai.`, `accounts.google.com.`): HOST;
  l06 userinfo slot: USERINFO; l07 `http` scheme and l08 `javascript:` URL: SCHEME; l09 port 8443:
  PORT; l10 an OSC-8 link whose hidden target is off-list while its visible text is on-list: HOST;
  l11 "Password:"; l12 passphrase; l13 Arabic "كلمة المرور"; l14 Arabic "كلمة السر"; l15 prefixed
  token slot: token_shaped true; l16 long-run token slot (digits, lower and upper): true; l17-l19
  long runs that each lack one class (no digit, no lower, no upper): false; l20 success line (claude
  "Login successful"; agy has no detector, so false); l21 unexpected prompt.
- New: `tests/fixtures/brain/LOGIN.md` (format, provenance and the slot rule, matching
  `tests/fixtures/brain/README.md`).
- New test: `tests/unit/brain/test_login_corpus.py`. It expands the slots, runs
  `brain_cli.extract_login(text, spec)` per cell and asserts each expectation. It imports
  `FORBIDDEN_SHAPES` from `tests.unit.brain.test_fixture_conformance` (no edit there) and asserts that
  no `login/*.json` file holds any forbidden shape, and that the scanned file list equals the login
  glob and is not empty.
- Mutations, each recorded RED against `test_login_corpus.py` ALONE: M61 (remove the host check in
  `check_login_url`), M68 (empty every `_PASSWORD_PROMPT` alternative), host equality changed to
  `endswith`, each Arabic alternative removed (two mutants), the userinfo check removed, the port
  check removed, the OSC-8 target no longer kept by `strip_terminal`, and each token-shape class
  dropped (three mutants).

T3. Account-metadata oracle matrix (oracle for D1/R5).
- New: `tests/unit/brain/data/account_entry_matrix.json`. Rows of `{provider, entry:
  ancestor|home|dir1|dir2|auth, owner_uid, state: {exists, symlink, kind, mode, owner:
  uid|root|other}, expect: {oracle, helper}}`. `expect.oracle` is the refusal code of the prep judge
  (`ancestor_refusal`, `account_dir_refusal`, `auth_file_refusal`) or `null`; `expect.helper` is the
  code R5's judge must give. They differ only in the pinned divergence of D1 item 1 (an
  account-owned ancestor). The ancestor and home rows use the claude judges for both providers (the
  gemini oracle judges neither, D1 item 1).
- Rows cover every refusal code of both prep modules, the passing states (0600, 0400), ancestors with
  0o1755, 0o2755, 0o4755 and a missing traverse bit, a group/other-writable ancestor, an
  account-owned ancestor, the home with modes 0700 (pass), 0710 and 0755, and the account uid 0 for
  both providers (refused).
- New test: `tests/unit/brain/test_account_matrix.py`. The pure judges over `EntryView` rows (no
  filesystem), plus the `call_refusal` order on Linux tmp trees owned by the test uid (missing,
  symlink, wrong mode). Pinned: ROOT's R5 helper test must consume the same file.
- Mutations: mode `!=` changed to a bit test; the owner check removed; the symlink check removed;
  0644 accepted; the special-bit check removed: all RED against `test_account_matrix.py` alone.

T4. L0 canary schema (B6 "{ok, echo}").
- Edit: `src/trader_domain/brain_outputs.py`: the portable canary schema `{ok: const true, echo:
  string}`, with no additional properties, under the EXISTING id `brain.canary.v1` (already used by
  `tests/unit/brain/test_wire.py:145` on main and PR #31 `test_runtime.py:130`, `test_budget.py:76`;
  no second name), and a strict parser `parse_canary(text, nonce)` (one JSON object, duplicate keys
  refused, `ok is True`, `echo` equal to the nonce). Whether the id joins `OutputSchemaId` or stays a
  separate constant is read from the exhaustiveness tests over `OutputSchemaId` and
  `tests/unit/brain/data/*.schema.json`; a separate constant is preferred (the canary is a PROBE,
  not a role answer, `brain_outputs.py:1529-1539`). New golden file
  `tests/unit/brain/data/brain.canary.v1.schema.json` and a README row.
- New test: `tests/unit/brain/test_outputs_canary.py`, pinning the id string `brain.canary.v1`, the
  bytes and their sha256.
- Lease: `brain_outputs.py` is also edited by Claude's P9 lane (BR-AUTH). The lead records a
  one-line lease in HANDOFF before the edit. The P9 lane then replaces the ad-hoc check at PR #31
  `runtime.py:696-701` with `parse_canary`, and R3 (S1) pins the same bytes or (S2) lists the id.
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
- M01-M04, M23, M27, M31, M61, M68 on `brain_cli.py`; M19, M22, M24, M28, M29 on `brain_specs.py`;
  plus the rev 2 rows (token-shape classes, special-bit ancestors, agy root uid) re-run on the P78-3
  head. Each on a scratch copy, with the RED test named, then the original bytes restored and the
  sha256 of the restored file recorded. Table: `.cache/claude-85437152/p7-p10/P78-3/mutations.json`.

T7. Conditional doc correction (only after ROOT acknowledges D1/D2): `docs/AI_PROVIDERS.md:185`,
`docs/ARCHITECTURE.md:357-358` (AR-P-07/08), `docs/README.md:220-221`, and the `SignInEvent` docstring
line (`brain_wire.py:487`). Change "the pre-call checks of `providers/claude` ... executed through
attestd and the IMAGE spawn helper" to "pre-call metadata checks enforced by the IMAGE root helper
from SAFE_BOX data rows, with `providers/claude` as their reference oracle". Change "the agy settings
merge-write of `providers/gemini`" in the same way. The pins in
`tests/unit/brain/test_provider_doc_alignment.py` change in the same commit.

Done for P78-3: T1-T6 on the branch, focused Windows and Linux leg B GREEN, one broader leg-B run of
`tests/unit/brain tests/architecture` GREEN (pre-existing failures told apart on origin/main), ruff,
format and mypy `--strict` clean, every mutation RED and restored byte-exact, pushed.

Later P78 slices (each after the named ROOT item lands):
- P78-4 (after R5): `tests/unit/brain/test_account_parity.py` loads the helper's pure judge by path
  (as `test_brain_spawn_helper.py` does) and asserts `expect.helper` on every T3 row, and
  `expect.oracle` for the prep judges (the divergence rows pinned, nothing else may differ).
- P78-5 (after R13 enforces PRV-02): remove `view_of`, `call_refusal` and the credential literals
  from `providers/{claude,gemini}/prep.py`; update `test_prep_claude.py` and `test_prep_gemini.py`.
- P78-6 (after R1, R2, R8, R12): the S01-S26 end-to-end scenario table for claude_cli and agy_cli,
  supplied to R12's GATED UID 1000 harness and to the root-native leg (Claude writes the table; ROOT
  owns both harnesses).
- P78-7 (B10): the agy pin move (section 7) and the tree pins; then B12 with the user's acts.

### 11b. P9-lane tasks from this review (PR #31 branch, Claude's P9 lane; not P78 files)

- P9-a (after U9): option (a) of section 8.3 through ONE shared predicate in `runtime.py`, `cycle.py`
  and `budget.py`; acceptance 1 and 2 of section 8.3, RED first against PR #31.
- P9-b (now, no decision needed): core canary negative tests in `tests/unit/brain/test_runtime.py`
  through public behaviour: after a canary answer with an extra field, with `ok: 1`, or with another
  echo, no route is admitted and a DECISION submit raises `RuntimeRefusedError("CURRENT_CANARY_REQUIRED")`;
  the exact answer still admits. Source: `rv23/test_rv23_canary_killers.py` (KILLED C1, C2, C3 on
  Linux; passes on PR #31). Do not wait for T4's `parse_canary`.
- P9-c (now): direct tests of `BrainCycleEngine._repair_message` in `test_cycle_repair.py`: attempt 1
  gives None; a recorded `check_message` that differs from the parser's gives None. Source:
  `rv23/test_rv23_repair_killers.py` (KILLED P1, P3 on Linux; passes on PR #31). Re-run P5 after P9-a.
- P9-d: property file 4 core half (section 3); the after-sign-in canary trigger on `DONE_OK` and the
  portal state until it passes (section 9, plan-text correction); M58 core side and M59 on
  `runtime._prompt_guard`.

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
| U9 | Whether a fixed message built from the runner's detail code and the schema id counts as "the exact validation error" of readme-answers:148 for runner-side schema failures (agy s02, claude max-turns) | the lead; the user if the lead reads the row as requiring a validator message (section 8.3) |
| U10 | The reason for `ACCOUNT_METADATA_REFUSED`: a new appended `PROV.ACCOUNT_CUSTODY_REFUSED` (L0 lease) or the existing `PROV.SANDBOX_UNAVAILABLE` (D1 item 2) | the lead, with ROOT for the runner mapping (R12) |
| U11 | G3 schema placement S1 or S2 | ROOT in R3 |

---------------------------------------------------------------------------------------------------

## 13. Evidence

Revision 1 (no tracked file written): the lane branch was checked out detached at
`origin/claude/p7-p8-docs` (`c77997d1b`); PR #31 and PR #25 files were read from `git archive`
exports; no test, gate or mutation was run.

Revision 2 (evidence under `.cache/claude-85437152/p7-p10/P78-2-design/r2/`; the reviewer's under
`rv23/`):
- Branch: local `p78-2-design-r2` tracking `origin/claude/p7-p8-docs` (the name `claude/p7-p8-docs` is
  held by worktree `wf_2d4b76c0-7a4-3`); one commit `a551ce7b6`, pushed with
  `git push origin HEAD:claude/p7-p8-docs`.
- Windows, focused (`test_cli_parsers.py`, `test_prep_claude.py`, `test_prep_gemini.py`): 425 passed.
  ruff check, ruff format --check and mypy --strict on the four changed files: clean.
- Linux leg B, the same three files: 425 passed, GREEN (`r2/linux-focused.log`).
- Mutations on a scratch copy of the lane tree (`r2/mutants_r2.json`, `r2/results_r2_windows.json`,
  `r2/mut_r2_windows.log`); every file restored byte-exact (sha256 asserted by `run.py`):
  R06-digit, R06b-lower, R06c-upper, R09-special, G0-uid0 each KILLED by the new tests, and each
  SURVIVED the origin versions of the same test files.
- PR #31 probe re-run (section 8.2): Linux leg B on a `git archive` export of `3abde9de4` with the rv23
  probes and `test_cycle_repair.py`: 1 failed (the agy repair probe), 31 passed
  (`r2/linux-pr31-probes.log`).
- `r2/env_compare.log`: the five B5 prefixes are the only B5-forbidden samples attestd accepts;
  attestd alone refuses `SOME_TOKEN` and lower-case names.
- `r2/t2_cells_probe.log`: the expected values of the new T2 cells and the `endswith` and e-mail-shape
  facts of sections 5 and 11.
- The broader Linux leg-B run of `tests/unit/brain tests/architecture` on `a551ce7b6`: 4419 passed,
  0 failed, 0 skipped, GREEN (`r2/linux-broad.log`).

---------------------------------------------------------------------------------------------------

## 14. Review round rv23: finding-by-finding resolution

All 19 findings were checked against the code, and all are confirmed; none was rebutted. F11, F12
and F17 duplicate F1, F2 and F4; F19 overlaps F6 and F7 and adds one point (M12). Each is fixed in
this note, or in code with a test that fails without the fix (F15, F18).

| # | Finding (severity) | Verdict and evidence | Resolution |
|---|---|---|---|
| F1 | Repair rule not built for agy s02 (major) | CONFIRMED: `runtime.py:641-653`, `cycle.py:517-531`, `:226-253`, `budget.py:126-168` all require an OK result with a core check; s02 is a runner ABSTAIN. My Linux run: probe RED | sections 0.6, 8 rewritten; U9; P9-a with RED-first acceptance |
| F2 | Root-native harness not gated (major) | CONFIRMED: `linux_gate.py:1221-1231`, `linux_uid_peer_fixture.py` docstring, `test_brain_spawn_helper.py:3-9, 64, 827-829`; no caller of `--root-native` on main, PR #25 or PR #31 | D1 item 5 split into GATED (i) and REAL-KERNEL (ii); R5, R12 and R13 acceptances restated; P78-6 targets both harnesses |
| F3 | `PROV.DISABLED` has effect NONE; "stricter" ancestor rule (minor) | CONFIRMED: `brain_wire.py:197`; `_root_parents` `:198-205` accepts 0o7000 and checks no traverse bit | D1 item 2 (DISABLE-effect options, U10); D1 item 1 union rule; T3 ancestor rows |
| F4 | attestd env rule is not a subset; R4 parity (minor) | CONFIRMED: `spawn_profile.py:29, 159`; `r2/env_compare.log` | section 3 row; R4 one-way acceptance |
| F5 | T2 cannot kill `endswith`; misses "كلمة السر" (minor) | CONFIRMED: `r2/t2_cells_probe.log` | T2 cells l03-l05, l08, l10, l14, l17-l19; each T2 mutation RED against `test_login_corpus.py` alone |
| F6 | B6 items without owner (minor) | CONFIRMED: `PLAN.md:899, 901, 928, 933`; `protocol.py` has no sign-in frame | section 3 rows (post-sign-in, Remove, T-S7, property file 4); R6, R7, R12; P9-d |
| F7 | M58 mislabelled (minor) | CONFIRMED: `PLAN.md:1388` | section 3 pre-send row; section 10 |
| F8 | SCOPE-PROVCRED lacks `antigravity-oauth-token` (minor) | CONFIRMED: `PLAN.md:909`, `gemini/prep.py:23` | G5 restated; R13 literal set |
| F9 | R3 schema bytes vs AMENDMENT 6 main-tree schemas (minor) | CONFIRMED: `PLAN.md:1571, 1577`; SI 4.9 | G3 table S1/S2; R3; U11 |
| F10 | T4 canary id open (minor) | CONFIRMED: `test_wire.py:145` (main); PR #31 `test_runtime.py:130`, `test_budget.py:76` | T4 bound to `brain.canary.v1` |
| F11 (blocker) | = F1 with the reviewer's probe | CONFIRMED (duplicate of F1) | as F1 |
| F12 | = F2 (major) | CONFIRMED (duplicate of F2); call-order spy proposed | as F2 |
| F13 | T2 escapes the secret scan (major) | CONFIRMED: `test_fixture_conformance.py:69-83, 255-264`; `cli_fixtures.py:324-325`; e-mail shape matches the userinfo URL (`r2/t2_cells_probe.log`) | T2 slot rule; scan imported and asserted over the login glob |
| F14 | PR #31 canary check unpinned (major) | CONFIRMED by the reviewer's Linux mutants C1-C3 (SURVIVED) and killers; the killers pass in my PR #31 run | section 3 canary row; P9-b now |
| F15 | R06 and R09 unpinned (minor) | CONFIRMED and FIXED in code: `a551ce7b6`. Two more siblings found (R06b lower, R06c upper). All five mutants KILLED by the new tests, all five SURVIVED the old ones | `test_cli_parsers.py`, `test_prep_claude.py`; T2 l17-l19 and T3 ancestor rows keep them in the parity oracles |
| F16 | PR #31 repair guards P1, P3 unpinned (minor) | CONFIRMED by the reviewer's Linux mutants; P1 engine-equivalent, P3 real | section 8.3 last paragraph; P9-c |
| F17 | = F4 (minor) | CONFIRMED (duplicate of F4) | as F4 |
| F18 | "stricter" vs "full agreement"; gemini uid 0 (minor) | CONFIRMED: `gemini/prep.py` accepted uid 0 (`uid < 0`); claude refuses it | uid 0 DECIDED and FIXED in code (`a551ce7b6`, `ROOT_UID`, cell in `test_prep_gemini.py`, mutant G0 KILLED); T3 per-judge `expect.oracle`/`expect.helper`; P78-4 restated |
| F19 | B6 map incomplete; M58/M12 labels (minor) | CONFIRMED (overlaps F6, F7); M12 is a B2 cap (`PLAN.md:699`), not B5/B6 | section 3 rows; section 10 M12 row |

Broader Linux leg-B run of `tests/unit/brain tests/architecture` on `a551ce7b6`: 4419 passed,
0 failed, 0 skipped, GREEN (`r2/linux-broad.log`).
