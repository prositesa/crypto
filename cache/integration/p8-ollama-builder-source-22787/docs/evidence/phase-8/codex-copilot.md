# Phase 8: Codex and Copilot providers (extension record)

Status: **OPEN**. Nothing here is accepted, merge-ready or complete. This file records
what exists for Codex (`codex_cli`) and Copilot (`copilot_cli`) in the Phase 8 lane, what was
measured, and what still blocks them. It is an evidence record: it edits no file under `src/`,
`scripts/` or `deploy/`. The only test it names as new is the M§80 corpus check of Section 1,
added by the same round-3 slice (`claude/p08-codex-m80-record-r3e`).

Scope decision: P8-CODEX-COPILOT-LLAMA-20261112 in `docs/spec/readme-answers.md` on `origin/main`
(section "2026-11-12 - Codex and Copilot join Phase 8; a Meta Llama local model is wanted",
commit `324e565f0`; on `origin/main`, still not an ancestor of the lane head). Read it there; it
is not copied here. Plan: `.cache/brain-design/PLAN.md` B13 (providers wave 2: Codex, Grok,
Copilot), B10 (CLI bundles) and B7 (the provider book tiles).

Measured on lane head `4ddafd9be8013a9dea9f4f4e1c1856f4983f9c4e` (`origin/claude/p08-lane` when
round 3 started) and `origin/main` `9702e44ca1bd66cfc6c22f97b9ea6df8de054816` unless a line says
otherwise. `src/trader_domain/brain_specs.py`, `src/trader/config/keys.py`,
`tests/architecture/rules/scope_brain.py`, `src/trader_safebox/attestd/data/deciders.toml`,
`src/trader_harness/providers/chatgpt/prep.py` and
`src/trader_harness/supervisor/account_control.py` are the same blobs on both.
`src/trader_domain/brain_cli.py`, `tests/unit/brain/test_specs_codex.py` and
`tests/unit/brain/test_cli_parsers_codex.py` differ (lane commit `04066f8f0`); the codex line
numbers of `brain_cli.py` cited below are the same on both. The status report and its test exist
only on the lane.

## Current follow-up, 2026-11-17

This section supersedes the dated baseline counts and UNRUN claims below. Root's saved lane
`e3d88f4e0ce1cc8a5f7af5230125b542218f7bf1` includes the Codex wire replay and M§80 work.
Canonical `LINUX_LEGS.md` records 9,621 passed in each x86 Linux leg with clean, unchanged
source receipts. Those source-specific passes are reused; they do not cover this follow-up.
No Phase 8 router run or whole-phase acceptance is claimed.

The Codex status test module has 11 test functions on the retained source. The current single
producer is `scripts/deploy/build_pinned_cli_bundle.py`; the duplicate
`build_codex_copilot_bundle.py` was removed by `27f6444688` (see Root's lane history). Its Codex,
Copilot and Kimi rows and `verify_pinned_cli_bundle.py` remain subject to actual two-build and
installation acceptance. Sections 1-9 below record the earlier baseline and its findings.

Audit 2026-11-27 (P8-1 to P8-3): `build_pinned_cli_bundle.py` is now the one builder of every
CLI provider row (agy and Grok joined it), and `verify_pinned_cli_bundle.py` is retired: the
root verifier is PR217 `brain_cli_install.verify_bundle` with one approval row per provider.
The local-model builder `build_ollama_model_bundle.py` still writes the same format and stays
an OPEN P8-1/P8-2 remainder for B14. See `report.md`, "Audit consolidation, 2026-11-27".

Review follow-up on `e00c5a189`: `_stdin_of` now takes the fixture's run kind. Only a call using
`PromptVia.STDIN` gets PROMPT; status/version get empty bytes, matching original
`attestd.execution._collect` and `SCHEMALESS_KIND_NAMES`. The replay's observed input digest
is checked against an independently stated run-kind expectation, so the old provider-only
rule fails that control. Retained capture payloads and all exit/stop expectations are unchanged.
The inaccurate replay-mutant descriptions are corrected, and each S18-S21 derivation points
to the documented exit-0 handling. S11 and the status tests distinguish direct parser coverage
from the account-control runtime's exit-0-only gate; that product integration stays with Phase 6.

This follow-up has no Linux result yet. Root runs the current tool-derived affected scope,
including importers and fixture consumers, with the required source receipts. The historical
pre-gate's 10-path slice list and 13-path lane list are not substitutes for the new pre-gate.
Source rules/ledger follow-up and the final integrated review remain Root's responsibilities.

## 1. What exists for Codex (`codex_cli`)

| Piece | Where | Origin |
|---|---|---|
| Spec `CODEX_SPEC` | `src/trader_domain/brain_specs.py:684-753` (pin `CODEX_VERSION_PIN = "0.162.1"` at :625, argv at :628-648, error texts at :658-676); `SPECS` row at :883 | `ee60b0f18` (Phase 6), dead-token texts `2d9dc1dc9` |
| Stream parser | `src/trader_domain/brain_cli.py:674-808` (constants :674-682, `_codex_usage` :686 to `parse_codex_stream` :770-808) | `ee60b0f18`; docstrings corrected to the captures by `04066f8f0` |
| Status parser | `src/trader_domain/brain_cli.py:984-1026` (`_CODEX_SIGNED_IN` :984, `parse_codex_login_status` :992-1026): exactly one anchored state line decides, both lines give CLI_ERROR | `ee60b0f18`; fail-closed rule `04066f8f0`, merged into the lane by `dade7087f` |
| Fixtures | `tests/fixtures/brain/codex_cli/`: 28 files (s01-s26, k01, k02); 7 CAPTURED (k01, k02, s01, s02, s10, s11, s24) and 21 SYNTHETIC | `9fb874d37` |
| Prep (pre-call file assertions) | `src/trader_harness/providers/chatgpt/prep.py` (`MAX_PARALLEL = 1` at :27, `call_refusal` at :110) | `ee60b0f18` |
| L0/L1 status report | `src/trader_harness/providers/chatgpt/status.py` (`probe_report` at :60), tests `tests/unit/brain/test_provider_status_codex.py` (9 test functions) | `8f213dc55`, merged into the lane by `be4aaacf3`; conflicting-line cases `04066f8f0` |
| M§80 corpus check (codex half of the proposed exit check `m80_statuses_mapped`) | `tests/unit/brain/test_brain_status_codex.py`: the 23 call and model cells (S01-S10, S13-S24, S26) through `cli_fixtures.load`/`evaluate` and `outcome_display`, against an independently typed `CODEX_DISPLAY`; S13, S14, S15 and S17 show Error, never Rate Limited; every named mutant executed | round 3, `claude/p08-codex-m80-record-r3e`; UNRUN-PENDING-LINUX |
| Offline B10 bundle producer and static artifact qualifier (Kimi, Codex, Copilot) | `scripts/deploy/build_pinned_cli_bundle.py` (`ARTIFACT_FORMAT = "tar.gz-single-member"` :70, `PROVIDERS` :74, `PINS` :120-169, codex row :139-152), tests `tests/unit/deploy/test_build_pinned_cli_bundle.py` (33 test functions) | `ad4c6d189`, `58ad617d8` (merged by `779aa7163`); single-producer refactor `27f644468` and typeflag control `aa8715991` (merged by `4ddafd9be`) |
| HUMAN enable row | `src/trader/config/keys.py:483` `ProviderId.CODEX_CLI: None` (Codex never had a `_never_true` row; its default stays false) | `f1abe98bf` (Step 1b) |
| Architecture scope row | `tests/architecture/rules/scope_brain.py:29` `"trader_harness.providers.chatgpt"` in `EARLY_BRAIN_PACKAGES` | `ee60b0f18` |
| Packaged deciders profile | `src/trader_safebox/attestd/data/deciders.toml:66-85` (`provider = "codex_cli"`, `tree_sha256 = ""` at :72) | `4833b6fe5` |

The M§80 statuses of the codex cells, typed from master prompt M§80, GLOSSARY 2.5 and the B7 tile
rule through each reason's B1 state effect: Connected S01, S02 (an answer; S02 is the CAPTURED
schema-valid answer); Authentication Required S10; Unavailable S09 (lockdown) and S16 (model);
the shown status kept (`None`) S06, S08, S19, S21; Error every other cell. S11 (status) and S12
(version) are probe inputs and S25 is not applicable; no codex cell is Rate Limited.

B13 mutations for Codex:

- env-forbidden leak: `tests/unit/brain/test_specs_codex.py:247`
  (`test_a_forbidden_environment_name_in_the_codex_spec_is_refused`);
- lockdown event ignored: `tests/unit/brain/test_cli_parsers_codex.py:386`
  (`test_the_item_watch_is_what_kills_a_tool_call`);
- quota string mapped to CLI_ERROR with a captured string: **BLOCKED**, no codex quota text is
  captured; `tests/unit/brain/test_cli_parsers_codex.py:355-370` pins that an uncaptured quota
  text is CLI_ERROR, never a guessed quota, and `test_brain_status_codex.py` pins its display
  (Error).

B13 requires CAPTURED S01, S02 and S10/S11. The fixtures have them: s01 and s02 come from
`.cache/brain-design/captures/codex/case2-exec-success.txt` (sha256 `98cc700d...`, started
2026-10-24T14:30:01Z, exit 0) and `case3-exec-schema-unsatisfiable.txt` (sha256 `45903c2a...`,
started 2026-10-24T14:30:20Z, exit 0); s10 from `case2-exec-dead-token.txt` (started
2026-10-24T13:32:26Z, exit 1); s11 from `case1b-login-status-signed-out.txt`.

The B13 SCOPE-URL row for `auth.openai.com` is needed only if the host appears as a literal in
`src/`; it does not (`login_url_hosts` is the empty set, `brain_specs.py:704`).

## 2. Evidence: static only

The static pre-gate (`_wf/claude-85437152/pregate.py`) on the clean lane head `4ddafd9be`, with
`--base 8e709fbb4537e9b49193ec1258cde959422e87a1` (the lane's merge base with `origin/main`),
printed: "24 changed files (19 .py)", the note "a changed product file is named in
tests/hardening: run it (lesson 2)", and "PREGATE GREEN (static)". This is a static result only
(ruff, format, mypy on changed files, pins, affected-set selection). It is not a test result.

Every test of the Codex and Copilot lane work is **UNRUN-PENDING-LINUX** (no test runs on the
Windows host, NO-WINDOWS-TESTS-20261112). The 13 affected paths the pre-gate printed for the lane
head:

1. `tests/architecture`
2. `tests/hardening`
3. `tests/safebox/attestd/test_answer.py`
4. `tests/safebox/attestd/test_live_watch.py`
5. `tests/safebox/attestd/test_signin.py`
6. `tests/safebox/attestd/test_spawn_profile.py`
7. `tests/unit/brain`
8. `tests/unit/deploy/test_brain_account_operation_policy.py`
9. `tests/unit/deploy/test_build_cli_bundle.py`
10. `tests/unit/deploy/test_build_ollama_model_bundle.py`
11. `tests/unit/deploy/test_build_pinned_cli_bundle.py`
12. `tests/unit/deploy/test_verify_agy_bundle.py`
13. `tests/unit/scaffold/test_qualify_agy_artifact.py`

`tests/unit/brain` is selected as a whole folder; it holds `test_specs_codex.py`,
`test_cli_parsers_codex.py`, `test_provider_status_codex.py`, `test_prep_chatgpt.py` and the new
`test_brain_status_codex.py`. No Linux x86 receipt, no ARM
receipt and no router receipt exists for any of these paths.

## 3. Copilot (`copilot_cli`)

**O2 NOT CAPTURED.** `.cache/brain-design/captures/copilot/README.md` (sha256 `d1a5fcd6...`)
says: status 2026-10-15 NOT CAPTURED; every SSH call of the capture agent was refused by the local
permission classifier, no command reached copilot and no model call was made. The capture kit
`.cache/brain-design/capture-kit/copilot/copilot_capture.sh` (cases 01-help, 02-success,
03-unsatisfiable, 04-invalid-flag, 05-version) has never run.

So nothing provider-specific exists for Copilot on the lane: no `ProviderSpec` or `SPECS` row in
`brain_specs.py`, no parser in `brain_cli.py`, no `tests/fixtures/brain/copilot_cli/` folder, no
`trader_harness/providers/copilot` package (prep with `COPILOT_HOME`), no status report and no
`deciders.toml` profile. Its enable row is still `ProviderId.COPILOT_CLI: _never_true(_ADAPTER_IN_B13)`
at `src/trader/config/keys.py:490`. What exists is the pinned artifact (Section 6) and its row in
the bundle producer (`scripts/deploy/build_pinned_cli_bundle.py:153-167`); the producer's
`test_copilot_binding_stays_open_until_reviewed` (`test_build_pinned_cli_bundle.py:685`) fails
when a Copilot spec or decider profile appears, so that binding is reviewed then.

## 4. Blocker census (Codex, Copilot, bundles, Llama, records)

Codex:

1. Linux evidence: the x86 focused legs A and B on the 13 affected paths of Section 2, then the
   router legs; none has run.
2. `CODEX_SPEC.unverified` holds two stale entries and a stale docstring (success shapes and
   schema enforcement "not captured"; `brain_specs.py:718-722`, `:738-739`, `:750-753`). The text
   came from `2d9dc1dc9` (2026-10-24 13:47Z), before the 14:30Z success and schema captures; the
   fixture commit `9fb874d37` did not update it. The same spec also holds a stale CAPTURED
   provenance pointer: `CODEX_ERROR_TEXTS` row 2 (`brain_specs.py:670-671`, the dead-token 401
   row) names `case2-exec-success.txt` as its source, but that file (sha256 `98cc700d...`) holds 0
   lines with "workspace routing discovery unauthorized" and 0 with "token_revoked", while
   `case2-exec-dead-token.txt` (sha256 `2687ec35...`, the source of fixture s10) holds 13 and 5.
   Measured cause: the 13:32Z dead-token stream was first saved as `case2-exec-success.txt` (its
   header still reads `# codex_cli capture: case2-exec-success`); row 670 was written against that
   name in `2d9dc1dc9`, and the stream was renamed at 2026-10-24 18:03 local (both files carry that
   mtime) when the 14:30Z success stream took the old name. The correction of all three is the
   4-hunk patch in `hunks/codex-copilot/` (Section 7); `brain_specs.py` is not edited on the lane
   (blob `372aea042` on the lane head and on `origin/main` `9702e44ca`).
3. The success stream under the exact production argv is not captured: both success captures ran
   with the `-o <run>/out/last.json` pair that AMENDMENT 6/PC2-19 later removed from `CODEX_ARGV`.
4. Device-auth sign-in screen: `login_url_hosts` and `code_regex` stay fail-closed until the
   transcript is captured (B13, B6).
5. The sign-out command (`logout_argv`) is not captured.
6. No codex quota or throttle text is captured, so the third B13 mutation stays BLOCKED.
7. Sandbox: no tool execution under the read-only sandbox is captured, and the musl segfault of
   issue #14474 is not settled in the container (brain plan C14).
8. Tree pin: `CODEX_SPEC.tree_sha256` is `None` and `deciders.toml:72` is `tree_sha256 = ""`;
   both wait for the release channel (B10). `deciders.toml` and `keys.py` are HELD by Root
   (`docs/HANDOFF.md` on `origin/main`, ANSWER 2026-11-12 18:51 UTC TO CLAUDE) and change on the
   11 open `codex/p5-*` branches.
9. Resolved: the L0 status parser gap (both state lines read as signed in, first match wins) is
   fixed by `04066f8f0`, merged into the lane by `dade7087f`: `parse_codex_login_status`
   (`brain_cli.py:1001-1026`) now gives `signed_in=None` with CLI_ERROR for both lines in either
   order, as the Grok parser does. Controls: `test_specs_codex.py:200`
   (`test_two_conflicting_status_lines_are_unknown_in_either_order`) and the two conflicting texts
   in `test_provider_status_codex.py`; UNRUN-PENDING-LINUX (item 1).
10. `codex login status` cannot see a revoked token (captures README finding 8); the L2 canary is
    the backstop and does not exist yet.
11. Runner wiring: no module under `src/` imports `trader_harness.providers.chatgpt` (only tests
    and the architecture scope row name it), so prep and the status report are not on any runner
    path (B6).
12. Native fake-CLI process replay on Linux, B10 `cli-install`/`cli-activate`
    (`deploy/router/trader_release.py`, HELD), the IMAGE tree pin, the user's sign-in from the
    portal, the canary, the complete gates, integrated review, verified merge and release.

Copilot:

13. O2 capture of cases 01-05 (needs a run on the router under the user's authorization; the
    refused 2026-10-15 attempt is the only record).
14. After O2: spec row, parsers and classifier strings (EXTRACT mode, no schema flag), CAPTURED
    S01, S02 and S10/S11 fixtures, the prep module (`COPILOT_HOME`), removal of its `_never_true`
    in `keys.py` (HELD), an `EARLY_BRAIN_PACKAGES` row (`scope_brain.py`, changed on the 11 open
    `codex/p5-*` branches), a `deciders.toml` profile (HELD), the three B13 mutations, the plan's
    rules that Free is never FINAL and the default cadence is 7200 s, and its M§80 corpus check.
15. Everything in item 12, for Copilot.

Bundles (both providers):

16. Resolved: one producer (Section 5).
17. Resolved as a record: the producer's docstring (`build_pinned_cli_bundle.py:17-21`) records
    the member sizes and SHA256 measured in `ad4c6d189` (Codex 254,866,040 bytes, `071cbe8d...`;
    Copilot 180,095,744 bytes, `6403d0ba...`), and its codex and copilot rows keep no binary pin
    (`binary_bytes=None`, `binary_sha256=None` at :150-151 and :165-166): the archive pins fix the
    member. `.cache/p8-cli-artifacts/PROVENANCE.json` still has no members row for codex or
    copilot (Section 6).
18. No bundle has been built from the real archives on Linux, twice, with equal sha256 (B10
    acceptance).

Local model:

19. The Llama item (Section 8).

Records (for the coordinator; this lane does not edit them):

20. `.cache/brain-design/captures/codex/README.md` is stale (Section 9).
21. The `docs/HANDOFF.md` work-board row "Phase 8 Gemini provider continuation" is stale (Section 9).
22. `docs/evidence/phase-8/report.md`: line 1 still names four providers, and its Codex and
    Copilot rows (:44-45) still describe lane head `be4aaacf3`. Lane 8b and the open branches
    `kimi/p8-cli-bundle` and `codex/p8-gemini-provider` change that file, so this record does not
    edit it.
23. Resolved: the test docstrings that said the success stream is not captured
    (`test_specs_codex.py:1-10`, `test_cli_parsers_codex.py:1-12`) were corrected by `04066f8f0`
    (merged `dade7087f`); on `origin/main` they keep the old text until the lane merges.

Cross-lane (new in round 3):

24. Installer format, a cross-lane decision is needed: Phase 7's r4b installer hunk
    (`origin/claude/p07-cli-install-image-r4b` `5bbb6a940`,
    `docs/evidence/phase-7/hunks/RECORD-r4b-brain-cli-install.md` lines 128-150) approves one row
    only, `claude_cli` `2.1.292` with member `artifact/claude_linux_arm64`, refuses any other
    (provider, version) as BUNDLE_NOT_APPROVED, and checks the artifact as a plain ELF64 AArch64
    file (its steps 4-5). The pinned Codex, Copilot and Kimi bundles carry the vendor tar.gz
    verbatim as `artifact/<vendor file name>` (`build_pinned_cli_bundle.py:204-206`,
    artifact_format `tar.gz-single-member`). As read from that record, the installer cannot take
    them as they are. Whether the installer learns the single-member tar.gz or the producer
    carries the extracted ELF is a decision between the Phase 7 and Phase 8 lanes; it is not made
    here.

Observation for Root (read only; `account_control.py` changes on the 11 open `codex/p5-*`
branches, which all keep the line below at :355):

25. `src/trader_harness/supervisor/account_control.py:352-363` parses the status text only when
    the terminal is `EXITED` with `wait_status == 0` and no output stop; otherwise the report keeps
    `reason=CLI_ERROR`, `signed_in=None` (:348-349). The CAPTURED signed-out statuses exit 1
    (`claude_cli/s11-signed-out-status.json` and `codex_cli/s11-sign-in-needed-status.json`,
    `exit_code: 1`), and attestd's own account-operation verifier registers their signed-out raw
    wait status as 256 (`src/trader_safebox/attestd/spawn_profile.py:841-842`). Read from source,
    nothing run: on this path a signed-out Claude or Codex status would show Error (CLI_ERROR)
    rather than Authentication Required (NOT_SIGNED_IN). Whether that is intended is Root's call.

## 5. One bundle producer for Kimi, Codex and Copilot (resolved)

`scripts/deploy/build_pinned_cli_bundle.py`, artifact_format `tar.gz-single-member` (:70), is the
one producer of the Kimi 2.1.1, Codex 0.162.1 and Copilot 1.0.95 bundles on the lane head. Commit
`27f644468` (r2f) retired the duplicate `scripts/deploy/build_codex_copilot_bundle.py`
(artifact_format `tar.gz-single-elf`) and its test, after a census of every control: the ones
without an equivalent were ported to `tests/unit/deploy/test_build_pinned_cli_bundle.py`, the
builder code was unchanged, and its docstring (:10-21) records why. Commit `aa8715991` added the
one control that census missed (the bundle member typeflag `0`, with the AREGTYPE and CONTTYPE
mutants executed). Both were merged into the lane by `4ddafd9be`. On the lane head the file is
gone; outside `docs/`, `git grep` finds the name `build_codex_copilot_bundle` only in the
producer's docstring (:12) and in the docstring of its test (:15). The retired bytes stay in the
history and on `origin/claude/p08-codex-copilot-bundle-r5a` (`4ef7220b3`).

So one pinned input now gives one manifest (`binary_bytes`/`binary_sha256` keys) and one
`tar_sha256`. Item 18 (two equal Linux builds) and item 24 (the installer format) stay open.

## 6. Pinned artifacts (canonical cache, outside the repository)

`.cache/p8-cli-artifacts/PROVENANCE.json`, sha256
`9c98fcf12d84a845423434106004dfd9e81b6ed79132fec6d62ca43a72334293` (re-read for round 3,
unchanged; the HANDOFF entry of 2026-11-12 17:55 UTC cites `9b1fa62d...`, an earlier version
before the Codex, Copilot and Llama rows). It records `executed: false`, `installed: false`,
`verdict: VERIFIED`:

- Codex 0.162.1: `codex-aarch64-unknown-linux-musl.tar.gz`, 103,595,962 bytes, sha256
  `bf3ca2719f1143b1440fbd85c149379e696c782c50ad7991f8bfcec60b2600c1`, `pin_match: true`, no
  members row.
- Copilot CLI 1.0.95: `copilot-linux-arm64.tar.gz`, 115,973,697 bytes, sha256
  `4cae94d3abd15699d6a479103a9a39fb3c1dcd85a6ce191882f1902340f10f44`, `pin_match: true`, no
  members row.

## 7. Correction hunk for `CODEX_SPEC` (hunk route)

`hunks/codex-copilot/brain_specs.py.patch` (4 hunks, sha256 `f7e72658...`, result blob
`d6378206...`) points the `source` of `CODEX_ERROR_TEXTS` row 2 at `case2-exec-dead-token.txt`
(2026-10-24T13:32Z), replaces the two stale `unverified` entries and the `CODEX_SPEC` docstring
with the captured facts (s01, s02, `case2-exec-success.txt`,
`case3-exec-schema-unsatisfiable.txt`), and keeps the six other entries. It was re-checked in
round 3 against a scratch index of `origin/main` `9702e44ca` (base blob `372aea042`): it applies,
and the reverse check fails as it must. Its base, the open branches, the read-only validation and
the commands for the coordinator are in `hunks/codex-copilot/README.md`.

## 8. The Llama item

The decision on `origin/main` says Qwen stays and Meta Llama is added beside it, and that the
exact Llama file, source and size are proposed to the user before any download.

Measured in the canonical cache: PROVENANCE.json holds a local-model row, "ollama library
llama3.2:3b", license "Meta Llama 3.2 Community License", manifest sha256
`a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72`, six blobs with
`match: true`, 2,019,393,189 bytes in all, fetched 2026-11-12T18:15:52Z. Its approval text records
the user's approval of Meta Llama 3.2 3B on 2026-11-12 with the figure 2,019,392,628 bytes; the
difference is exactly the 561-byte image config blob. The model choice and this approval are not
in `docs/spec/readme-answers.md` on `origin/main` `9702e44ca` (no `llama3.2` there); recording
them is the coordinator's step.

On the lane: the offline llama3.2:3b qualifier and deterministic bundle builder exist,
`scripts/deploy/build_ollama_model_bundle.py` with its test
`tests/unit/deploy/test_build_ollama_model_bundle.py` (`11d02b296`, guard controls `d00c615c5`,
merged into the lane by `333c87286`). It pins the
manifest (1,005 bytes, `a80c4f17...`), qualifies only manifest-named blobs and writes one
deterministic bundle whose manifest keeps `open_reason` `MODEL_STORE_CONTRACT_OPEN` and
executed/installed/loaded false. Its commit records a read-only measurement of the real manifest
and six blobs (all sizes and sha256 match); `.cache/p8-cli-artifacts/llama3.2-3b/` holds the
manifest and blobs, no built bundle. Its tests are UNRUN-PENDING-LINUX (Section 2, path 10).

Still open: Qwen 3.5 2b and the Ollama 0.40.3 server have no laptop artifact and no pin row; how
Llama sits beside Qwen under the one provider id `ollama` (model names, the BR6 memory setting,
the O3 router measurement per model) is not designed; the B14 runtime is not implemented
(`src/trader_harness/providers/local/` holds only `__init__.py`, no `ollama.py`).

## 9. Stale records for the coordinator

- `.cache/brain-design/captures/codex/README.md` (sha256 `dd1f161c...`, re-read for round 3,
  unchanged; written 2026-10-24 16:41 local time, before the 14:30Z captures were saved): its table
  still says case 2 "DIED on the revoked token" and case 3 has no file and is BLOCKED, the header
  says 0 of 5 model calls used, and the "Cases 1b, 2 and 3" section says case 3 was not run. The
  folder now holds `case2-exec-success.txt` (exit 0), `case3-exec-schema-unsatisfiable.txt`
  (exit 0) and `case2-exec-dead-token.txt` (the earlier failure; its header title still reads
  `case2-exec-success`, the name it was first saved under, see blocker 2).
- `docs/HANDOFF.md` on `origin/main` `9702e44ca`, work-board row "Phase 8 Gemini provider
  continuation" (line 2109): it still reads "scope now Gemini, local model, Grok and Kimi:
  GROK-P8-20261109, KIMI-P8-20261109", without Codex, Copilot and P8-CODEX-COPILOT-LLAMA-20261112.
