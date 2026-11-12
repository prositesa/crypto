export const meta = {
  name: 'phase-lane-loop',
  description: 'One phase, its own agents, rounds of plan/build/review/integrate until no buildable work is left',
  phases: [
    { title: 'Plan', detail: 'pick the next independent slices of the phase' },
    { title: 'Build', detail: 'implement each slice in its own isolated worktree' },
    { title: 'Review', detail: 'independent adversarial review with tests' },
    { title: 'Fix', detail: 'fix blocking/major findings, then re-review' },
    { title: 'Integrate', detail: 'merge reviewed slices into the phase lane branch' },
  ],
}
const ARGS = {"sp": "C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad", "model": "opus", "maxRounds": 8, "slicesPerRound": 4, "lane": {"id": "p8", "num": "08", "title": "Phase 8: Gemini provider, local model (Ollama), Grok and Kimi providers (GROK-P8-20261109, KIMI-P8-20261109)", "rows": ["| Phase 8 Gemini provider continuation"], "plans": ".cache/brain-design/PLAN.md (Phase 8 sections) and docs/spec/readme-answers.md GROK-P8-20261109 / KIMI-P8-20261109", "branches": "origin/kimi/p8-cli-bundle PR143 head b6941e0e4 (Codex p78 saved source); origin/codex/p8-gemini-provider PR53"}}
const DONE = {"plan:p08:r1": {"lane_head": "c962b0b880732cbc289835e3ead3fe7ed718c827", "phase_area": "src/trader_harness/providers/{gemini,grok,local,kimi}/**; scripts/qualify_agy_artifact.py; scripts/deploy/build_cli_bundle.py; tests/unit/brain/test_provider_status*.py, test_prep_{gemini,grok}.py, test_cli_parsers_grok.py, test_specs_grok.py, tests/unit/brain/fakecli/**, tests/unit/brain/test_fakecli.py; tests/fixtures/brain/{agy_cli,grok_cli}/**; tests/unit/deploy/test_build_cli_bundle.py; tests/unit/scaffold/test_qualify_agy_artifact.py; docs/evidence/phase-8/**. NOT editable although Phase 8 needs them (on open codex/p5-* branches or forbidden): src/trader_domain/brain_specs.py, brain_wire.py, src/trader/config/keys.py, tests/architecture/rules/scope.py and scope_brain.py, tests/architecture/test_tripwires.py, tests/unit/brain/test_specs.py, scripts/deploy/{__init__,build_bundle,build_image_context,build_sbox_bootstrap}.py, deploy/router/**, supervisor/attestd runtime.", "status_summary": "Phase 8 is OPEN and not accepted. ROUND 1 SETUP DONE: origin/claude/p08-lane did not exist; I created it from the saved branch origin/kimi/p8-cli-bundle (real head 38de5d5ec = b6941e0e4 + one docs pause commit; it contains PR53 add652385) and, because that branch was 1693 commits behind main (merge-base b428d7f40), took current main a98aaf3d6 by one ordinary merge commit c962b0b88 (pushed, no force). Two conflicts, both resolved to main's exact bytes with no lane edit: docs/HANDOFF.md and scripts/deploy/__init__.py (add/add one-line docstring). Lane diff against main is exactly 6 files: scripts/qualify_agy_artifact.py, scripts/deploy/build_cli_bundle.py, tests/unit/deploy/test_build_cli_bundle.py, tests/unit/scaffold/test_qualify_agy_artifact.py, docs/evidence/phase-8/report.md, and 6 lines in docs/spec/readme-answers.md (the saved branch's own 2026-11-06 Kimi assignment record, carried from the base, not edited by me).\n\nHOST evidence on c962b0b88 (Windows, import origin proven inside the worktree): tests/unit/scaffold/test_qualify_agy_artifact.py + tests/unit/deploy/test_build_cli_bundle.py + tests/unit/brain/test_cli_parsers_grok.py + test_specs_grok.py + test_prep_grok.py + test_prep_gemini.py = 259 passed, 0 failed. Host only (lesson 80); no pre-gate run by the planner, no Docker/router.\n\nSeed verified against source; two corrections that matter to builders:\n1) MEASURED: on this Windows host every test module that imports tests/unit/brain/cli_fixtures.py fails at collection (cli_fixtures.py:20 -> owned_fault_fixture.py:19 -> trader_harness/supervisor/attest_client.py:31 -> attest_output.py:7 `import fcntl`, ModuleNotFoundError). 39 modules of tests/unit/brain are uncollectable here, including test_fakecli.py, test_provider_status.py, test_fixture_conformance.py, test_login_corpus.py; tests/unit/brain/fakecli/__init__.py itself imports cli_fixtures. So the seed's \"Grok fake-CLI process replay\" half cannot be host-tested and is BLOCKED on a Linux leg; only the status-report half is host-testable, with a new test that reads the fixture JSON directly (as test_cli_parsers_grok.py does).\n2) MEASURED: the venv Python cannot create directories in the session scratchpad (os.mkdir -> PermissionError WinError 5, both mode 0o777 and 0o700), so --basetemp under the scratchpad makes every tmp_path test ERROR (55 and 67 errors seen). The same tests pass with a basetemp inside the worktree (--basetemp=.bt-p08-<x>, deleted afterwards, never staged). Builders must measure this before reading errors as failures.\n\nOn main already (reused): Gemini spec/parser/fixtures/prep/status, Grok spec (GROK_SPEC brain_specs.py:812, pin 1.0.52), parse_grok_envelope (brain_cli.py:863), parse_grok_models_status (brain_cli.py:1038), 28 grok_cli fixtures, providers/grok/prep.py; providers/grok has no status.py (claude and gemini have one); providers/local has only __init__.py; no providers/kimi. trader_harness.providers.grok is in EARLY_BRAIN_PACKAGES (tests/architecture/rules/scope_brain.py:26-35); local and kimi are not, and that table is on open codex/p5-* branches.\n\nOnly ONE task is truly BUILDABLE_NOW and host-testable: the Grok L0/L1 status-probe report. Everything else in the phase is blocked by forbidden/shared files, missing captures, Linux/native legs, Phase 6 runtime or user acts, as listed.", "done": ["Created and pushed origin/claude/p08-lane at c962b0b880732cbc289835e3ead3fe7ed718c827 (saved PR143 head 38de5d5ec incl. PR53 add652385, plus ordinary merge of main a98aaf3d6; conflicts in docs/HANDOFF.md and scripts/deploy/__init__.py taken from main byte-for-byte)", "Host check of the lane head: 259 passed, 0 failed over test_qualify_agy_artifact.py, test_build_cli_bundle.py, test_cli_parsers_grok.py, test_specs_grok.py, test_prep_grok.py, test_prep_gemini.py (basetemp inside the worktree, removed)", "Verified the p8 seed against source and measured two host limits (fcntl collection failure of cli_fixtures importers; scratchpad basetemp WinError 5)"], "remaining": [{"task": "Grok L0/L1 status-probe report: src/trader_harness/providers/grok/status.py (probe_report mirroring providers/claude/status.py and gemini/status.py, using parse_grok_models_status/version_of/version_reason), grok package docstring phase correction, host-collectable tests from fixtures K01/K02/S11/S12", "state": "BUILDABLE_NOW", "blocked_by": ""}, {"task": "Grok fake-CLI process replay of S01-S26 (tests/unit/brain/fakecli/__init__.py FAKE_PROVIDERS, behaviours.json rows, test_fakecli.py arguments)", "state": "BLOCKED", "blocked_by": "Linux leg (Docker/router, not part of this lane): tests/unit/brain/fakecli/__init__.py and test_fakecli.py import tests/unit/brain/cli_fixtures.py, which fails collection on the Windows host (attest_output.py:7 import fcntl); signal cases are Linux-only anyway"}, {"task": "PR53 agy artifact qualifier and PR143 CLI bundle builder: close P8-BUNDLE-E01 with exact-head receipts, focused x86 + router legs, actual two-build proof, integrated review, final train, verified merge", "state": "BLOCKED", "blocked_by": "Docker/router receipt runs and merge to main are outside this lane (PARALLEL-PHASES-7-20-20261112); FINAL TRAIN capacity is Root's until Phases 5/6 close. Source refresh against main is done on the lane (c962b0b88, host 259 passed)"}, {"task": "CLI bundles/qualifiers for grok and kimi artifacts", "state": "BLOCKED", "blocked_by": "No vendor artifact or manifest facts in the repo/.cache for grok or kimi (network download forbidden; guessing the manifest shape is forbidden)"}, {"task": "B10 cli-install/cli-activate, brain image and supervisor table for agy/grok/kimi, activation canary", "state": "BLOCKED", "blocked_by": "Phase 6 IMAGE/Root/runner runtime unfinished; deploy/router/* and scripts/deploy/build_image_context.py are changed on open codex/p5-* and claude/p6-si9-init branches"}, {"task": "Grok sign-in relay facts (login_url_hosts, code_regex, logout argv, call failure texts; GROK_SPEC.unverified brain_specs.py:844-876)", "state": "BLOCKED", "blocked_by": "New O2 captures on the router and the user's sign-in act; then an edit of src/trader_domain/brain_specs.py, which is on open codex/p5-* branches"}, {"task": "Kimi provider: spec/argv, envelope parser, providers/kimi prep with 15 deny rules, fixtures, keys.py _ADAPTER_IN_B14 removal, runner/attestd uids", "state": "BLOCKED", "blocked_by": "No Kimi output captures (.cache/brain-design/captures has agy, claude, codex, copilot, grok only); subscription renewal is the user's act (KIMI-ENDED-20261109); needs brain_specs.py, keys.py and scope_brain.py EARLY_BRAIN_PACKAGES row (all on open codex/p5-* branches)"}, {"task": "Local model: providers/local/ollama.py (httpx2 to 127.0.0.1:11434), SCOPE-NET grant row, ai-local supervisor service, model bundle, BR6 measurement", "state": "BLOCKED", "blocked_by": "trader_harness.providers.local is not in EARLY_BRAIN_PACKAGES and the grant row lives in tests/architecture/rules/scope_brain.py (open codex/p5-* branches); no captured Ollama response to write a parser from; supervisor is Phase 6; BR6/O3 memory and tokens-per-second measurement is a router run"}, {"task": "Gemini/Grok/Kimi runtime acceptance through the real runner/attestd/helper (native S01-S26, security and mutation sets, isolated sign-in, canary, honest status)", "state": "BLOCKED", "blocked_by": "Phase 6 closure (SI9, runner, attestd) and router/native runs; provider sign-ins are the user's acts"}, {"task": "Register Phase 8 exit names in keys.PHASE_EXIT_NAMES", "state": "BLOCKED", "blocked_by": "User approval of the exit names (docs/ARCHITECTURE.md:358 AR-P-08); src/trader/config/keys.py is on open codex/p5-* branches"}, {"task": "B12 router acceptance (one cycle with PREDICTION records from Claude then Gemini; portal B11 tiles)", "state": "BLOCKED", "blocked_by": "Phase 7 acceptance, Phase 9 pool/cycle, Phase 17 portal, Phase 6 runtime, router run"}, {"task": "COMPONENT-PHASE-EXIT-20261108 obligations, full x86/ARM gates, integrated review, merge, release, formal Phase 8 acceptance", "state": "BLOCKED", "blocked_by": "Every item above plus accepted Phases 5, 6 and 7; gates, merge and deployment are not part of this lane"}], "slices": [{"title": "Grok L0/L1 status-probe report", "goal": "Give grok_cli the same status report Claude and Gemini have. (1) Add src/trader_harness/providers/grok/status.py with probe_report(*, account_id, tree_sha256, version_text, status_text, observed_utc_ns) -> ProviderStatusReport, mirroring providers/claude/status.py (which has a status text) and providers/gemini/status.py: version first (version_text None -> not installed, no reason; text not in grok's form -> not installed with CLI_ERROR; tree digest None -> not installed; other version than GROK_VERSION_PIN -> installed, version_ok False, VERSION_MISMATCH and the status text is NOT read, signed_in/auth_method None); otherwise read parse_grok_models_status: signed in -> signed_in True with the auth method the parser/claude module pattern dictates (read AuthStatus and the claude module first, do not invent a value), signed out -> NOT_SIGNED_IN, unknown/conflicting/absent text -> signed_in None with the reason the parser gives (never a guess). Imports only typing and trader_domain.* (L0-only rule as in test_provider_status.py). No process, file, env or clock. (2) Correct src/trader_harness/providers/grok/__init__.py docstring to name Phase 8 (AR-P-08, GROK-P8-20261109) and its prep and status modules, keeping the literal '.cache/brain-design/PLAN.md' (tripwire) and a 'Filled in: ... Phase N' line (test_layout PHASE_RE). (3) Add tests/unit/brain/test_provider_status_grok.py that is collectable on the Windows host: it must NOT import tests.unit.brain.cli_fixtures or tests.unit.brain.fakecli (they pull fcntl); read tests/fixtures/brain/grok_cli/{k01,k02,s11,s12}-*.json directly with encoding='utf-8' after reading the fixture schema in cli_fixtures.py and how test_cli_parsers_grok.py feeds the parser. Cover: signed-in on the pin (K02+K01), signed-out (K02+S11) with probe_display mapping, version mismatch (S12) not reading status text, unreadable version, missing digest, version_text None, unknown and conflicting status text, wire refusal of a bad account id/digest (pydantic.ValidationError), and an AST check that status.py imports only typing and trader_domain. Every control runs the subject on concrete input; record in the commit message one measured mutant per control that turns it RED (lesson 81/46: e.g. reading status before the version check, treating unknown text as signed in). No edit of brain_specs.py, brain_cli.py, brain_status.py, keys.py, scope tables, fakecli or runner. If the report needs a change in any of those, STOP and report it. Base: claude/p08-lane c962b0b880732cbc289835e3ead3fe7ed718c827 (pre-gate --base c962b0b88). Host note: the venv Python cannot mkdir in the scratchpad (WinError 5); if a test needs tmp_path, measure first and use a basetemp inside the worktree that is deleted and never staged.", "plan_reference": ".cache/brain-design/PLAN.md task B6 lines 859-948 (probe_status, L1 status probe then one canary) and task B13 lines 1238-1255 (Grok); docs/spec/readme-answers.md GROK-P8-20261109 (line 1931); docs/ARCHITECTURE.md:358 and :374; docs/GLOSSARY.md grok_cli row", "branch_name": "claude/p08-grok-status-r1a", "owned_files": ["src/trader_harness/providers/grok/__init__.py"], "new_files": ["src/trader_harness/providers/grok/status.py", "tests/unit/brain/test_provider_status_grok.py"], "host_test_paths": ["tests/unit/brain/test_provider_status_grok.py", "tests/unit/brain/test_prep_grok.py", "tests/unit/brain/test_cli_parsers_grok.py", "tests/unit/brain/test_specs_grok.py", "tests/unit/scaffold/test_layout.py", "tests/architecture/test_tripwires.py"], "contracts_to_read_first": ["src/trader_harness/providers/claude/status.py:probe_report", "src/trader_harness/providers/gemini/status.py:probe_report", "src/trader_domain/brain_cli.py: AuthStatus (926), parse_grok_models_status (1038), parse_status (1073), version_of (1089), version_reason (1095)", "src/trader_domain/brain_specs.py: GROK_VERSION_PIN (758), GROK_SPEC (812, status_parser GROK_MODELS_STATUS line 829, unverified 844)", "src/trader_domain/brain_wire.py: ProviderStatusReport and its field types, BrainReason", "src/trader_domain/brain_status.py: probe_display, ProviderDisplay", "tests/unit/brain/test_provider_status.py (pattern and the L0-import AST rule; not collectable on Windows, read only)", "tests/unit/brain/cli_fixtures.py (fixture JSON schema; read only, do not import)", "tests/unit/brain/test_cli_parsers_grok.py (host-collectable pattern)", "tests/fixtures/brain/grok_cli/k01-captured-signed-in-status.json, k02-captured-pinned-version.json, s11-signed-out-status.json, s12-version-mismatch.json", "tests/architecture/test_tripwires.py: early brain packages docstring must contain BRAIN_PLAN", "tests/unit/scaffold/test_layout.py:82 PHASE_RE"]}], "no_more_buildable_work": false}, "build:p08:r1:p08-grok-status-r1a": {"branch": "claude/p08-grok-status-r1a", "head_sha": "1dcc33940094e0c49784f371bc95bd9509c9e4d6", "pushed": true, "files_changed": ["src/trader_harness/providers/grok/__init__.py", "src/trader_harness/providers/grok/status.py", "tests/unit/brain/test_provider_status_grok.py"], "host_tests": "HOST evidence only (Windows; import origin proven inside the worktree for trader, trader_harness, trader_domain).\n(1) New file tests/unit/brain/test_provider_status_grok.py on the final bytes: \"24 passed in 13.74s\".\n(2) All six listed paths with the scratchpad --basetemp: \"2 failed, 393 passed, 8 errors in 674.83s (0:11:14)\". Measured causes, none from this change:\n - 8 ERRORs (4 in test_prep_grok.py, 4 in test_layout.py, all tmp_path users): PermissionError [WinError 5] Access is denied on the scratchpad basetemp (the venv Python cannot mkdir there).\n - FAILED test_layout.py::test_section_6_names_every_top_level_directory_and_file_of_the_tree: two transient tmp* folders in the worktree root; measured tempfile.gettempdir() == the worktree cwd under the same denial (TMP/TEMP unusable, so tempfile falls back to cwd).\n - FAILED test_layout.py::test_package_imports_and_names_owner_document_and_phase[trader.store]: ModuleNotFoundError: No module named 'fcntl' (src/trader/store/writer_lock.py:68; Linux-only, pre-existing on Windows).\n(3) Rerun of only the affected files (test_layout.py + test_prep_grok.py) with TMP/TEMP and --basetemp in a dot folder inside the worktree (deleted afterwards, never staged): \"1 failed, 129 passed in 47.84s\"; the one failure is the same fcntl import of trader.store.\ntest_cli_parsers_grok.py, test_specs_grok.py and tests/architecture/test_tripwires.py had no failure in run (2).\nruff check + ruff format --check on the changed files: clean; mypy on status.py and the new test: \"Success: no issues found in 2 source files\".\nMutants (14, each measured RED on its control, file restored after each): status read despite refused version (2 failed); mismatch reported version_ok True (3); unknown text as signed in (6); status reason dropped (7); signed-out read as unknown (1); auth method dropped (1); missing digest not refused (1); unreadable version judged after missing tree (1); version_text None as CLI_ERROR (1); status-not-run parsed as empty text (1); account id not passed to wire (3); digest lower-cased before wire (1); wrong provider id (7); status.py imports os (1).", "pregate": "PREGATE GREEN (static) on clean committed HEAD 1dcc33940 with --base c962b0b880732cbc289835e3ead3fe7ed718c827 (3 changed files, 3 .py). PREGATE-AFFECTED: tests/architecture, tests/hardening, tests/safebox/attestd/test_spawn_profile.py, tests/unit/brain/test_prep_grok.py, tests/unit/brain/test_provider_status_grok.py. It printed \"note: a changed product file is named in tests/hardening: run it (lesson 2)\"; the only match I found is the basename __init__.py at tests/hardening/h3/test_write_paths.py:237 (TRANSPORT_PACKAGE + \"__init__.py\", another package), no grok path is pinned there. Focused Docker leg NOT run (forbidden for this builder); the printed command to run from a dedicated detached worktree at 1dcc33940: C:/Python314/python.exe -I _wf/claude-85437152/run_with_receipt.py <detached-worktree> PRE-<label> pytest --leg A --label PRE-<label> -- tests/architecture tests/hardening tests/safebox/attestd/test_spawn_profile.py tests/unit/brain/test_prep_grok.py tests/unit/brain/test_provider_status_grok.py (and leg B likewise).", "summary": "Grok now has the same L0/L1 status report as Claude and agy. New C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\wf_278db439-861-2\\src\\trader_harness\\providers\\grok\\status.py: probe_report(*, account_id, tree_sha256, version_text, status_text, observed_utc_ns) -> ProviderStatusReport, mirroring providers/claude/status.py bound to GROK_SPEC. Order: version_text None -> not installed, no reason; text not in Grok's form -> not installed with CLI_ERROR (judged before the missing tree); tree digest None -> not installed; version other than GROK_VERSION_PIN -> installed, version_ok False, VERSION_MISMATCH, status text not read, signed_in/auth_method None. On the pin it reads brain_cli.parse_grok_models_status and passes its fields through unchanged: signed in -> True with the parser's method \"grok.com\" (the value AuthStatus carries, not invented), signed out -> NOT_SIGNED_IN, unknown/conflicting/empty text -> signed_in None with the parser's CLI_ERROR; status_text None -> UNKNOWN with no reason. Imports only typing and trader_domain.*; no process, file, env or clock. providers/grok/__init__.py docstring now names Phase 8 (AR-P-08, GROK-P8-20261109) and the prep and status modules, keeping the '.cache/brain-design/PLAN.md' literal and the 'Filled in: ... Phase 8' line (tripwires and test_layout PHASE_RE pass). New tests/unit/brain/test_provider_status_grok.py (24 cases, host-collectable: reads k01/k02/s11/s12 JSON directly with utf-8, joined as cli_fixtures.load joins stdout_lines; no cli_fixtures/fakecli import) covers signed-in on the pin, signed-out with probe_display AUTH_REQUIRED, version mismatch not reading status (None/K01/S11), unreadable version, missing digest, version_text None, status not run, unknown and conflicting status text (ERROR display), wire refusal of bad account id/digest (pydantic.ValidationError, with a valid control through the same call), and the L0-only AST import rule. Every control has a measured RED mutant, recorded in the commit message. No edit to brain_specs.py, brain_cli.py, brain_status.py, keys.py, scope tables, fakecli or the runner; no PR opened; claude/p08-lane untouched. Mutation scripts are only in the session scratchpad.", "blockers": ["No code blocker. Not verified here: the Linux focused legs (A and B) on the pre-gate affected set were not run (Docker is forbidden for this builder); the Windows pass is host evidence only (lesson 80).", "Host environment limits, measured and unrelated to the change: the venv Python cannot mkdir the scratchpad basetemp (WinError 5) and tempfile then falls back to the worktree cwd, which makes test_layout section_6 fail unless TMP/TEMP and --basetemp point to a dot folder inside the worktree; test_layout[trader.store] fails on Windows with ModuleNotFoundError fcntl.", "The commit trailer is 'Co-Authored-By: Claude Opus 5.5' as the task rule 7 dictates, which differs from the session's attribution reminder (Claude Fable 5.2); the coordinator may want to confirm which is intended."]}}
const SALV = {"review:p08:r1:p08-grok-status-r1a": "C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_278db439-861-3"}
const SWITCH_MODEL = 'opus'
const salvHint = (label) => (SALV[label] ? `\nPREDECESSOR: an agent with this exact task was cut off before it finished (the lane moved to another model). Its worktree still exists at ${SALV[label]} and may hold uncommitted or unpushed work for this same task. First inspect it read-only (git -C that-path status; git -C that-path log --oneline -5; git -C that-path diff) and check whether origin already has your branch; reuse what is sound after verifying it yourself (copy files into YOUR worktree; if your branch already exists on origin, continue from it instead of creating it). Never edit, commit, clean or switch inside that other worktree.` : '')
const A = (prompt, opts) => (Object.prototype.hasOwnProperty.call(DONE, opts.label)
  ? Promise.resolve(DONE[opts.label])
  : agent(prompt + salvHint(opts.label), { ...opts, model: SWITCH_MODEL }))

const SP = ARGS.sp
const l = ARGS.lane
const MAX_ROUNDS = ARGS.maxRounds || 8
const K = ARGS.slicesPerRound || 4
const MODEL = ARGS.model || 'fable'
const LANE = `claude/p${l.num}-lane`

const COMMON = `
PROJECT RULES (binding; AGENTS.md also applies in full):
1. Work ONLY inside the git worktree you start in (your current directory). Never cd into, edit, commit, checkout, switch, stash or reset in C:/Users/NSDAA/CRYPTO itself or any other worktree (lesson 78). Use GIT_OPTIONAL_LOCKS=0 for read-only git calls.
2. Push only the branch your task names. Never force-push; never push main, codex/*, kimi/* or another phase's branches.
3. Stay inside this phase's own area (its own packages, modules, tests and scripts). FORBIDDEN: scripts/linux_gate.py, tests/conftest.py, tests/support/**, src/trader_safebox/data/MANIFEST.toml, AGENTS.md, CLAUDE.md, docs/HANDOFF.md, docs/spec/**, pyproject.toml, deps/**, .claude/**, _wf/**, .cache/**, every file listed in ${SP}/open_branch_files.txt (files changed on other owners' open branches) unless it changes only on this lane's own base, and core Phase 5/6 runtime files owned by Root (src/trader/sys/service/app.py, admin_composition.py, execution_bootstrap.py, oms_runtime.py, market_source, candle_store, quality, safebox runtime). If the work needs a forbidden or shared edit, STOP and report it as a blocker.
4. No Docker, no router, no SSH, no network downloads, no pip installs, no provider CLIs or sign-ins, no LIVE or paid request. Never open credential files, .env files or .claude/settings.local.json. No secret in any file.
5. MEASURE BEFORE YOU ACT: read the real contracts (constructors, validators, Settings keys, enums, codecs, schemas) from source before writing code or fixtures. AGENTS.md lessons: no production clocks in tests (FUNCTIONAL_JOURNAL_WAIT_MS), no busy spin, nested processes through run_bounded, raw-string regexes, explicit encoding="utf-8", every control runs its subject on a concrete input and has a mutant that turns it RED (lesson 81), sha/MANIFEST pins move with their files, no weakened assertion or guard.
6. Host tests: prove the import origin first: PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -c "import trader;print(trader.__file__)" must print a path INSIDE your worktree (lesson 36). Then run only the relevant tests: PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m pytest <paths> -q -p no:cacheprovider --basetemp=${SP}/bt-p${l.num}-<unique> . A Windows host pass is HOST evidence only (lesson 80).
7. Commit with explicit paths (never git add -A or git add .), a message with what changed and the measured host result, ending with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Run the pre-gate on the clean committed tree: C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py "$PWD" --base <base sha you were given> ; fix and recommit until GREEN or report its exact RED lines. Do not run the Docker legs it prints; report them.
8. NO GUESSING: a fix states its measured cause. RED stays RED; counts come from the actual output.
`

const PLAN = {
  type: 'object',
  properties: {
    lane_head: { type: 'string' },
    phase_area: { type: 'string' },
    status_summary: { type: 'string' },
    done: { type: 'array', items: { type: 'string' } },
    remaining: {
      type: 'array',
      items: {
        type: 'object',
        properties: { task: { type: 'string' }, state: { type: 'string', enum: ['BUILDABLE_NOW', 'BLOCKED'] }, blocked_by: { type: 'string' } },
        required: ['task', 'state', 'blocked_by'],
      },
    },
    slices: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          title: { type: 'string' },
          goal: { type: 'string' },
          plan_reference: { type: 'string' },
          branch_name: { type: 'string' },
          owned_files: { type: 'array', items: { type: 'string' } },
          new_files: { type: 'array', items: { type: 'string' } },
          host_test_paths: { type: 'array', items: { type: 'string' } },
          contracts_to_read_first: { type: 'array', items: { type: 'string' } },
        },
        required: ['title', 'goal', 'plan_reference', 'branch_name', 'owned_files', 'new_files', 'host_test_paths'],
      },
    },
    no_more_buildable_work: { type: 'boolean' },
  },
  required: ['lane_head', 'status_summary', 'remaining', 'slices', 'no_more_buildable_work'],
}

const BUILD = {
  type: 'object',
  properties: {
    branch: { type: 'string' },
    head_sha: { type: 'string' },
    pushed: { type: 'boolean' },
    files_changed: { type: 'array', items: { type: 'string' } },
    host_tests: { type: 'string' },
    pregate: { type: 'string' },
    summary: { type: 'string' },
    blockers: { type: 'array', items: { type: 'string' } },
  },
  required: ['branch', 'head_sha', 'pushed', 'files_changed', 'host_tests', 'pregate', 'summary', 'blockers'],
}

const REVIEW = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['CLEAN', 'FINDINGS'] },
    tests_rerun: { type: 'string' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['BLOCKING', 'MAJOR', 'MINOR'] },
          file: { type: 'string' },
          issue: { type: 'string' },
          fix: { type: 'string' },
        },
        required: ['severity', 'file', 'issue', 'fix'],
      },
    },
  },
  required: ['verdict', 'findings'],
}

const INTEGRATE = {
  type: 'object',
  properties: {
    lane_head: { type: 'string' },
    pushed: { type: 'boolean' },
    merged: { type: 'array', items: { type: 'string' } },
    skipped: { type: 'array', items: { type: 'string' } },
    host_tests: { type: 'string' },
    pregate: { type: 'string' },
    summary: { type: 'string' },
  },
  required: ['lane_head', 'pushed', 'merged', 'skipped', 'host_tests', 'pregate', 'summary'],
}

function planPrompt(round, history) {
  return `You are the PLANNER of the Phase ${l.num} lane (${l.title}), round ${round}. Your lane works ALONE on this phase until everything buildable now is built (user decision PARALLEL-PHASES-7-20-20261112 in docs/spec/readme-answers.md: Claude runs agents for each phase 7-20 in parallel with Root's Phase 5/6 closure; dependencies and acceptance order unchanged, so router/native runs, merges to main, deployment, LIVE and user acts are NOT part of this lane).
You start in your own isolated worktree. The lane integration branch is ${LANE} on origin.
${round === 1 ? `ROUND 1 SETUP: if origin/${LANE} does not exist yet, create it from the right base and push it: the base is the saved branch to continue on (${l.branches}) when one exists and still holds unmerged phase work, otherwise origin/main. Read-only otherwise.` : 'Read-only: do not commit or push.'}
Sources: board rows in docs/HANDOFF.md on main starting with ${l.rows.map(r => JSON.stringify(r)).join(', ')}; plans ${l.plans}; .cache/ROADMAP.md rows of this phase; the code on origin/${LANE}.
${round === 1 ? `An earlier scout of this phase already mapped it: read the "p${Number(l.num)}" entry of ${SP}/seeds_r1.json (UTF-8 JSON; status, remaining tasks and a proposed first slice). Reuse it, verify it against the source, do not redo it.` : ''}
Work done by this lane so far: ${history.length ? JSON.stringify(history).slice(0, 8000) : 'none yet'}

Return: the lane head sha; the phase's own area (directories it may edit); an honest status; every remaining task of the phase as BUILDABLE_NOW (can be implemented and host-tested now against existing contracts) or BLOCKED (name the exact blocker: an unfinished Phase 5/6 or earlier-phase item, a router/native run, a user act, a network download, a shared/forbidden file, a decision); and up to ${K} slices for this round, each a coherent BUILDABLE_NOW task or part of one sized for about 1-3 hours of agent work, with DISJOINT file sets (no file in two slices), no forbidden file (see rules), branch names claude/p${l.num}-<slug>-r${round}<letter> that do not exist on origin. Prefer the highest-value tasks on the path to the phase's exit criteria. Set no_more_buildable_work true only when nothing BUILDABLE_NOW is left. Cite file paths/lines/commits for claims.
${COMMON}`
}

function buildPrompt(round, s, laneHead) {
  return `You are a BUILDER of the Phase ${l.num} lane (${l.title}), round ${round}.
You start in your own fresh isolated worktree. git fetch origin; git checkout -b ${s.branch_name} ${laneHead} (the lane head of origin/${LANE}). Read the plan section and the contracts FIRST, then implement this slice fully (source and tests), run the host tests, commit, run the pre-gate with --base ${laneHead}, and push ${s.branch_name}. Do not open a pull request and do not touch ${LANE}.
Slice: ${JSON.stringify(s, null, 1)}
${COMMON}
Return branch, head sha, pushed, files changed, the exact host test result line(s), the pre-gate verdict (RED lines if any), a summary and blockers.`
}

function reviewPrompt(round, s, b, laneHead, label) {
  return `You are an independent ${label} of the Phase ${l.num} lane (${l.title}), round ${round}. Be adversarial: find what is wrong.
You start in your own isolated worktree: git fetch origin ${b.branch}; git checkout --detach origin/${b.branch} (expect ${b.head_sha}); review git diff ${laneHead}..HEAD. Never commit or push.
Slice claimed: ${JSON.stringify(s)}
Author summary: ${b.summary}
Check correctness against the plan section and the REAL contracts consumed; that tests exercise the actual subject on concrete inputs and would turn RED under a mutant (no literal-pass rows, no mock replacing the subject, no production clock or busy spin); scope (no forbidden or other-owner file, phase area only); AGENTS.md lessons. Rerun the tests with the import-origin proof (PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -c "import trader;print(trader.__file__)" must point into your worktree; then PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m pytest ${(s.host_test_paths || []).join(' ')} -q -p no:cacheprovider --basetemp=${SP}/rv-p${l.num}-r${round}-${s.branch_name.split('/').pop()}) and the pre-gate (C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py "$PWD" --base ${laneHead}). No Docker, router, network or secrets.
Grade findings BLOCKING (wrong behaviour, fake/missing test of the subject, forbidden scope, RED), MAJOR (real gap to fix before merge) or MINOR. Verdict CLEAN only with no BLOCKING/MAJOR.`
}

function fixPrompt(round, s, b, r, laneHead) {
  return `You are the FIXER for a slice of the Phase ${l.num} lane (${l.title}), round ${round}.
You start in your own fresh isolated worktree: git fetch origin ${b.branch}; git checkout -B ${b.branch} origin/${b.branch} (expect ${b.head_sha}). Fix each BLOCKING/MAJOR finding with its measured cause (if a finding is wrong, leave it and give evidence):
${JSON.stringify(r.findings.filter(f => f.severity !== 'MINOR'), null, 1)}
Slice: ${JSON.stringify(s)}
Rerun the host tests, commit, rerun the pre-gate (--base ${laneHead}) and push the same branch fast-forward.
${COMMON}
Return the builder fields with the new head sha and how each finding was handled.`
}

function integratePrompt(round, laneHead, ready) {
  return `You are the INTEGRATOR of the Phase ${l.num} lane (${l.title}), round ${round}.
You start in your own fresh isolated worktree: git fetch origin; git checkout -B ${LANE} origin/${LANE} (expect ${laneHead}). Merge these reviewed slice branches with ordinary merges (git merge --no-ff origin/<branch>), in order: ${JSON.stringify(ready)}.
A conflict you cannot resolve mechanically without changing either side's meaning: abort that merge (git merge --abort) and list the branch as skipped with the reason. After the merges run the host tests of every merged slice together plus any test importing a changed module of the phase, and the pre-gate with --base $(git merge-base HEAD origin/main). If a combined test fails because of the combination, fix it only with a measured cause in a separate commit, otherwise revert the offending merge and list it skipped. Push ${LANE} as a fast-forward (never force).
${COMMON}
Return the new lane head, pushed, merged and skipped branches (with reasons), the host test result, the pre-gate verdict and a summary.`
}

const history = []
let laneHead = null
let finalPlan = null
let emptyRounds = 0

for (let round = 1; round <= MAX_ROUNDS; round++) {
  const p = await A(planPrompt(round, history), { label: `plan:p${l.num}:r${round}`, phase: 'Plan', schema: PLAN, isolation: 'worktree', model: MODEL })
  if (!p) { log(`p${l.num} round ${round}: planner returned nothing; stopping`); break }
  finalPlan = p
  laneHead = p.lane_head
  if (p.no_more_buildable_work || !p.slices || p.slices.length === 0) {
    log(`p${l.num}: no buildable work left after round ${round - 1}`)
    break
  }
  const seen = new Set()
  const slices = p.slices.slice(0, K).filter(s => {
    const files = [...(s.owned_files || []), ...(s.new_files || [])]
    if (files.some(f => seen.has(f))) { log(`p${l.num} r${round}: dropped overlapping slice ${s.title}`); return false }
    files.forEach(f => seen.add(f))
    return true
  })
  log(`p${l.num} round ${round}: ${slices.length} slices on ${LANE}@${(laneHead || '').slice(0, 9)}`)

  const done = await pipeline(
    slices,
    s => A(buildPrompt(round, s, laneHead), { label: `build:p${l.num}:r${round}:${s.branch_name.split('/').pop()}`, phase: 'Build', schema: BUILD, isolation: 'worktree', model: MODEL }),
    (b, s) => (b && b.pushed && b.head_sha)
      ? A(reviewPrompt(round, s, b, laneHead, 'REVIEWER'), { label: `review:p${l.num}:r${round}:${s.branch_name.split('/').pop()}`, phase: 'Review', schema: REVIEW, isolation: 'worktree', model: MODEL }).then(r => ({ s, b, r }))
      : { s, b, r: null },
    async (x) => {
      if (!x || !x.r) return { ...x, ready: false }
      if (x.r.verdict === 'CLEAN') return { ...x, ready: true }
      const f = await A(fixPrompt(round, x.s, x.b, x.r, laneHead), { label: `fix:p${l.num}:r${round}:${x.s.branch_name.split('/').pop()}`, phase: 'Fix', schema: BUILD, isolation: 'worktree', model: MODEL })
      if (!f || !f.pushed) return { ...x, f, ready: false }
      const r2 = await A(reviewPrompt(round, x.s, f, laneHead, 'RE-REVIEWER (after fixes)'), { label: `rereview:p${l.num}:r${round}:${x.s.branch_name.split('/').pop()}`, phase: 'Fix', schema: REVIEW, isolation: 'worktree', model: MODEL })
      return { ...x, f, r2, ready: !!r2 && r2.verdict === 'CLEAN' }
    },
  )
  const ready = done.filter(x => x && x.ready).map(x => x.s.branch_name)
  const record = {
    round,
    slices: done.filter(Boolean).map(x => ({
      title: x.s && x.s.title, branch: x.s && x.s.branch_name, ready: !!x.ready,
      build: x.b && x.b.summary, review: x.r && x.r.verdict, rereview: x.r2 && x.r2.verdict,
      open_findings: ((x.r2 || x.r || {}).findings || []).filter(f => f.severity !== 'MINOR').map(f => f.issue).slice(0, 5),
    })),
  }
  if (ready.length) {
    const ig = await A(integratePrompt(round, laneHead, ready), { label: `integrate:p${l.num}:r${round}`, phase: 'Integrate', schema: INTEGRATE, isolation: 'worktree', model: MODEL })
    record.integrate = ig
    if (ig && ig.pushed) laneHead = ig.lane_head
  }
  history.push(record)
  const merged = record.integrate && record.integrate.merged ? record.integrate.merged.length : 0
  emptyRounds = merged ? 0 : emptyRounds + 1
  log(`p${l.num} round ${round}: merged ${merged}/${slices.length}`)
  if (emptyRounds >= 2) { log(`p${l.num}: two rounds without a merged slice; stopping for coordinator review`); break }
}

return { phase: l.num, lane: LANE, lane_head: laneHead, history, final_plan: finalPlan }
