# Phase 8: Gemini, local model, Grok and Kimi providers — acceptance report

Status: **OPEN**, not accepted and not complete. Owner: as recorded in the `docs/HANDOFF.md`
work-board row "Phase 8 Gemini provider continuation" (at this lane base: Claude 85437152 agent
lane p8, taking over from Codex p78-20261108 with its saved source preserved, machine win-naji;
resumed 2026-11-12 for development work under decision PARALLEL-PHASES-7-20-20261112 in
`docs/spec/readme-answers.md`). Phase 8 acceptance still follows the full acceptance of Phases 5
and 6 (and its formal closure follows Phase 7's); nothing in this report is a phase-acceptance,
merge-readiness or GREEN-gate claim beyond the exact measurements it names.
Earlier owners, kept as history: ROOT Codex01a187fc / win-naji (user, 2026-10-30); Codex
p78-20261108 under the user mandate of 2026-11-08.
This report distinguishes the retained provider foundation from complete runtime acceptance.

## Scope

Phase 8 covers six providers, as decided by the user and recorded in
`docs/spec/readme-answers.md` (decisions GROK-P8-20261109, KIMI-P8-20261109 and
P8-CODEX-COPILOT-LLAMA-20261112; read them there, they are not copied here). The last decision is
on `origin/main` (section "2026-11-12 - Codex and Copilot join Phase 8; a Meta Llama local model
is wanted", commit `324e565f0`) and is not yet on this lane's base:

1. Gemini (`agy_cli`);
2. the local model (Ollama, provider id `ollama`): Qwen, with Meta Llama beside it;
3. Grok (the official Grok Build CLI, `grok_cli`);
4. Kimi (the official Kimi Code CLI, `kimi_cli`);
5. Codex (ChatGPT through the official Codex CLI 0.162.1, `codex_cli`);
6. Copilot (the official GitHub Copilot CLI 1.0.95, `copilot_cli`).

The plan tasks are `.cache/brain-design/PLAN.md` B13 (providers wave 2: Codex, Grok and Copilot),
B14 (providers wave 3: Kimi and the local model) and B10 (the offline CLI bundles). Every scope
item stays under the AGENTS.md
section 2 phase-completeness rule and the COMPONENT-PHASE-EXIT-20261108 checklist: a component
pass or a merged branch is not phase acceptance.

Per-provider state on lane head `c6f4576836c5b7f57c99ae113056ae2ecf386801`
(`origin/claude/p08-lane`):

| Provider | State |
|---|---|
| Gemini (`agy_cli`) | Retained foundation and artifact/bundle tooling; see the Gemini sections below (unchanged historical evidence). |
| Grok (`grok_cli`) | Spec, parsers, fixtures, prep and L0/L1 status report exist (host evidence only); no native, router or runtime acceptance. |
| Kimi (`kimi_cli`) | Nothing implemented; blocked (see below). |
| Local model (Ollama) | Nothing implemented; blocked (see below). |
| Codex (`codex_cli`) | At lane head `be4aaacf3`: spec, parsers, 28 fixtures, prep, L0/L1 status report and the offline B10 bundle builder exist; static pre-gate only, every test UNRUN-PENDING-LINUX; a 4-hunk correction patch (two stale `CODEX_SPEC.unverified` entries, the `CODEX_SPEC` docstring and the stale dead-token capture name at `brain_specs.py:670`) waits in `hunks/codex-copilot/`. No Linux, router or runtime acceptance. See [codex-copilot.md](codex-copilot.md). |
| Copilot (`copilot_cli`) | At lane head `be4aaacf3`: only the pinned artifact (canonical `.cache/p8-cli-artifacts/`, outside the repository) and its row in the offline B10 bundle builder; O2 NOT CAPTURED, so no spec, parser, fixture, prep or status exists. See [codex-copilot.md](codex-copilot.md). |

## Grok (`grok_cli`)

### What exists on the lane

- `GROK_SPEC`: `src/trader_domain/brain_specs.py:812` (pin `GROK_VERSION_PIN = "1.0.52"` at
  `src/trader_domain/brain_specs.py:758`); its `SPECS` row `ProviderId.GROK_CLI: GROK_SPEC` at
  `src/trader_domain/brain_specs.py:884`. The spec's own open items (sign-out command, signed-out
  CALL text, model list beyond `grok-4.7`, `tree_sha256` pinned by the release channel B10) remain
  listed in that spec and are not closed here.
- Parsers: `parse_grok_envelope` at `src/trader_domain/brain_cli.py:863` and
  `parse_grok_models_status` at `src/trader_domain/brain_cli.py:1038`.
- Fixtures: `tests/fixtures/brain/grok_cli/` s01 to s26 plus k01 (captured signed-in status) and
  k02 (captured pinned version); the s01 and k01 files were added in `7664700b4`.
- Prep: `src/trader_harness/providers/grok/prep.py` (`GROK_MEMORY` checked at
  `src/trader_harness/providers/grok/prep.py:24`; file added in `b3ab9a91d`).
- Status: `src/trader_harness/providers/grok/status.py` (`probe_report`, the L0/L1 probe report),
  round 1 of this lane: commit `1dcc33940`, merged into the lane by the ordinary merge `c6f457683`.
  Nothing consumes it yet; runner wiring is not done, so a passed probe is not a wired or proven
  Grok path.
- Configuration: the HUMAN enable row `ProviderId.GROK_CLI: None` at
  `src/trader/config/keys.py:489` (its default remains false).
- Architecture scope: the `EARLY_BRAIN_PACKAGES` row `"trader_harness.providers.grok"` at
  `tests/architecture/rules/scope_brain.py:32`.

### Measured evidence of round 1 (HOST only, lesson 80)

From the lane record of round 1 (`integrate:p08:r1`), word for word: "Host evidence: the Grok
status tests all pass. Every other host failure has a measured Windows or sandbox cause outside
the merged files: fcntl missing, the 32767-char env-var limit, the venv launcher denied mkdir in
the scratchpad, and venv-less children under the base-interpreter workaround. tests/hardening did
not finish on the host."

Static pre-gate on the merged lane head `c6f457683`: "GREEN (static), with --base
8e709fbb4537e9b49193ec1258cde959422e87a1 (merge-base of HEAD and origin/main)". Its 7 affected
paths: `tests/architecture`, `tests/hardening`, `tests/safebox/attestd/test_spawn_profile.py`,
`tests/unit/brain/test_prep_grok.py`, `tests/unit/brain/test_provider_status_grok.py`,
`tests/unit/deploy/test_build_cli_bundle.py`, `tests/unit/scaffold/test_qualify_agy_artifact.py`.

**NOT run:** the x86 focused legs (A and B) on those 7 paths, and the router legs. No receipt
exists for them; no Linux or ARM evidence exists for the Grok status report.

### Still required for Grok

Runner wiring and the B13 mutations (env-forbidden leak, lockdown event ignored, quota string
mapped to CLI_ERROR with a captured string); native fake-CLI process replay on Linux; the
release-channel tree pin (B10); official sign-in relayed by the portal and a canary on the router
(the user's act); the complete gates, integrated review, verified merge and release.

## Kimi (`kimi_cli`)

Nothing is implemented for Kimi in Phase 8: no `ProviderSpec` or `SPECS` row, no parser, no
fixture and no `trader_harness/providers/kimi` package. Its configuration row is still
`ProviderId.KIMI_CLI: _never_true(_ADAPTER_IN_B14)` at `src/trader/config/keys.py:491`.
Exact blockers:

- No capture: `.cache/brain-design/captures/` holds no Kimi folder (it has `agy`, `claude`,
  `codex`, `copilot`, `grok` and one canary text file), so no CAPTURED S01, S02 or S10/S11 can be
  written.
- `EARLY_BRAIN_PACKAGES` is pinned at `tests/architecture/rules/scope_brain.py:26-35` and holds no
  Kimi package; adding the row edits that file.
- `src/trader_domain/brain_specs.py` and `src/trader/config/keys.py` (and
  `tests/architecture/rules/scope_brain.py`) are changed on open Codex branches (for example
  `codex/p5-native-order-machine`), so under the parallel work law this lane does not edit them
  until they are released or merged.
- KIMI-ENDED-20261109: the Kimi subscription has ended; if the provider uses the same
  subscription, renewing it is the user's act, and sign-in and canary stay with the user.

## Local model (Ollama)

Nothing is implemented for the local model in Phase 8. `src/trader_harness/providers/local/`
holds only its 6-line `__init__.py` docstring; there is no `ollama.py`, no grant row, no
supervisor service, no spec row and no capture. Exact blockers:

- No capture: `.cache/brain-design/captures/` holds no Ollama folder.
- `EARLY_BRAIN_PACKAGES` (`tests/architecture/rules/scope_brain.py:26-35`) holds no local
  package, and the B14 SCOPE-NET grant row for `ollama.py` does not exist; both edit that pinned
  file, which is changed on open Codex branches.
- `src/trader_domain/brain_specs.py` and `src/trader/config/keys.py` are changed on open Codex
  branches (as for Kimi above).
- The O3 measurement (`llama-bench` or Ollama tokens per second, memory per call) runs on the
  router only (`.cache/brain-design/PLAN.md` B14 and the O3 row); B14 requires it before the BR6
  memory setting, and the router's test capacity stays with Phases 5/6.

## Gemini (`agy_cli`)

The sections from "Retained foundation" to the end of this file are the existing Gemini evidence,
kept unchanged as history.

## Retained foundation

The old `codex/p8-gemini-provider` head `7e065044e` is an ancestor of main. Its bounded
preparation and vendor-fact evidence remains in the existing
`.cache/continuation-20261024/phase8-gemini-continuation/` directory.

PR46 additionally delivered the shared Claude/Gemini parser, fixture, account-oracle,
canary and status foundation. Its actual ordinary merge is `9777d0c02`; the qualified
frozen source `1afc31585` passed **A40919 + B40919**, with no failures, errors, skips or
deselections, all tools and integrated review closed. See the Phase7 report for exact
source/archive identities and retained failures. This evidence is reused, not rerun or
presented as whole-Phase8 acceptance.

## Official Linux-arm64 artifact prerequisite

The official repository links Google's installer:
[Antigravity CLI](https://github.com/google-antigravity/antigravity-cli).
The downloaded [installer](https://antigravity.google/cli/install.sh), inspected as data,
points to a platform release manifest. Its observed Linux-arm64 manifest declares **1.4.10**.
The existing 2026-10-29 approval permits preparing the current replacement for unavailable1.3.5.

The [Google artifact](https://storage.googleapis.com/antigravity-public/antigravity-cli/1.4.10-5501573669978112/linux-arm/cli_linux_arm64.tar.gz)
was downloaded to canonical project cache and matches the manifest's SHA512 exactly:

- Archive: 63,116,831 bytes, SHA256
  `107b7499ca90018ab2b6c1b636cdec4251dfd836656526845e354be1bfe05eba`.
- Archive inventory: exactly one regular `antigravity` file, mode0755, 221,204,856 bytes.
- Executable bytes: SHA256
  `e0d816ae609bc24ee0f24e3753bb0c869d1e380333e21ed719d3477fed002dbc`.
- Static header: ELF64, little-endian, AArch64183, ET_DYN; interpreter
  `/lib/ld-linux-aarch64.so.1`.

This is vendor-download and static-format qualification. The installer and executable were
not run; the runtime version, production tree pin, account custody and CLI compatibility
remain unqualified. No SPECS/deciders pin was changed. That change must be coupled to the
actual B10 image/release integration with Kimi. Existing1.3.5 captures are not relabelled as1.4.10.

Evidence: existing `phase8-gemini-continuation/artifact-20261030/`, including original installer,
vendor manifest, fetch/download receipts, archive inventory and `artifact-qualified.json`.
The large vendor archive/binary stay local under canonical cache: the existing sync suffix
and25MiB limits exclude them. Small provenance/receipts are eligible for sync; no filters are
overridden and no binary is split to evade them.

## Repeatable local qualifier — historical implementation checkpoint

The exclusively claimed `scripts/qualify_agy_artifact.py` checks a supplied manifest and
download without networking, installation, extraction to the filesystem or process execution.
It checks vendor SHA512 before inspecting gzip/tar; bounds compressed/decompressed/content
sizes; refuses duplicate manifest keys, links, paths, extra entries, wrong modes and wrong
ELF architecture; and hashes the source again after inspection. Output is a static candidate
inventory, never a production release-tree algorithm or runtime-ready claim.

Source AST, literal selector/reserved-name preflight, Ruff check/format and strict mypy pass.
First frozen source d9945917f passed native B45 with zero other outcomes; all1636 files, ZIP9926c721 and image identity held. Integrated review is **OPEN3** (ABA source mixing, skipped malformed tar tails, uncaught deflate errors); five new regression cases precede the repair. PR53 remains DRAFT. Original host/cache/format failures are retained
in `static-initial.json`, `static-results.json` and their logs; corrected results are separate.
No whole-gate pass or merge readiness is claimed for this new tool. Original45 is retained on its original source; next only the five new regression cases run to expose the review findings.

## Required before complete Phase 8 acceptance

- Kimi's actual runner/attestd/helper/image, including R5/R10/R12 account and settings controls.
- Native S01–S26 and security/mutation acceptance through those actual process boundaries.
- Coupled official bundle/version/tree pins and new-version captures; actual isolated account
  sign-in, canary and honest provider status.
- PR31 core-cycle integration and the B11/L12 portal; one-repair and fallback behaviour.
- Shared B12 Claude-then-Gemini prediction cycle and target container/router acceptance.
- Required complete gates, integrated review, verified merges, qualified release/deployment,
  current shared handoff/memory and the existing formal phase-acceptance requirements.

### Historical RED-first and repair checkpoint

Frozen d4d5226c4 ran the five new cases: **3 failed + 2 passed**, rawd9136644, with all source/ZIP/image identities held. The ABA case and both malformed-tail cases reproduce the original defects. Extra-member and corrupt-deflate cases passed already; the latter is not described as a reproduced old failure. Original failures remain unchanged in the saved receipt.

The repair hashes and inspects one bounded immutable compressed snapshot. It parses the vendor's single flat tar header, consumes exactly the member bytes and zero padding, then requires complete zero end blocks and refuses invalid data after them. The new direct gzip reader catches deflate errors explicitly. Repair Ruff/format/strictmypy and AST preflight pass; repaired native50, actual vendor-input run and final integrated review/gates remain **PENDING**.

### Qualified repair and dependency precheck

Frozen1c672 passed native x86 B50 (rawc1f03ff2), trader-test aarch64 B50 (raw2d9aceec), and the actual official1.4.10 archive through the repaired qualifier. All1636 source files/ZIPeb0882d3 held, and the remote run directory was removed. The same integrated review is CLOSED0.

The architecture precheck preserved **1234 passed + 1 failed** (rawe878813b). The only failure is ENC-3 at the previously merged router runner: proc-stat read with `encoding="ascii"`. A narrow prerequisite changes that single argument to UTF-8; `errors="replace"`, field parsing and every other file byte remain unchanged. The failed scanner and two existing process-cleanup controls are next; the other1234 successes are not replayed. At that historical checkpoint the complete authoritative gate had not started; current state follows below.

The first router attempt packed zero files from the ignored export (INFRA, rawf5ee8a36; no tests). The qualified retry bound the real existing worktree HEAD/index to the byte-exact frozen source for tracked inventory; no Git metadata was fabricated. Initial architecture directory-selector rejection was preflight only; both are retained separately.

## Current merge qualification

Frozen source **09aeaf8179aaa4627215edabb919594da19a57dc**,1636 files, ZIP
`7a26c7d787a5e103a23179898b634c23842289564867a57e0af0ccbd64076d90`.
The sole encoding scanner plus two existing process-cleanup controls passed **B3**, zero
other outcomes, raw`ac7b0112…`, with all source/archive/image identities held. The previous1234
passing architecture cases are input-qualified retained evidence, not a new1235-case run.
The qualifier/tests remain byte-exact1c672, retaining qualified x86B50, routerB50 and the
actual Google artifact result. Final integrated review on09a is **CLOSED0**.

**Historical gate P8-ARTIFACT-GATE-09a: INTERRUPTED/SUPERSEDED**, never a passing result or merge readiness; see the confirmed later concern below.
PR53 remains DRAFT until the complete gate and final source checks finish. Whole Phase8
runtime, pin migration, release/deployment and formal acceptance remain OPEN.

### New concrete parser concern during gate

A development diagnostic on frozen09a found that a JSON integer with5000digits, within the64KiB manifest cap, raises Python's integer-conversion ValueError outside the closed diagnostic. This is not a request to raise that limit. A regression is added before repair; native Linux confirmation is pending. Gate09a remains on its original source and cannot qualify this new concern or any later repair.

### Current JSON repair checkpoint

Frozen bac286a03 confirmed the new concern on native Linux: **1 failed + 6 passed**, rawa9534ec0, all identities held. Gate09a was stopped only for its two verified own frozen-source containers; its tools and partial logs remain preserved and no GREEN is claimed. The repair retains explicit custom JSON refusals and routes generic ValueError to MANIFEST_JSON; no size or integer-conversion limit is raised. Static checks/AST pass; repaired51 native x86/router, actual vendor requalification, final review delta and a fresh complete gate are pending.


### Current retained result, 2026-10-30: complete artifact-tool gate GREEN; Phase 8 deferred

The already-running authoritative `P8-ARTIFACT-GATE-921` completed on frozen
`921eef3db0e2a0bd03dbb6ed30765680ac6648de`: **A41100 + B41100 passed**, zero
failures/errors/skips/deselections, all tools successful and 32 import contracts.
All 1636 source files, ZIP `dc5d5cc5866e34b80671e34b40ddb257380daa730d629a824d1e6f060330b9d3`,
image `b04f0459`, and native x86 Python 3.14.8 held before and after. Raw log
SHA256 `c94e04c283b493b795f5512281cdaafc1573709f787ef892adad566f4f86acb1`;
wrapper exit 0 after 5409.11 seconds. Receipt: existing
`.cache/continuation-20261024/phase8-gemini-continuation/artifact-20261030/P8-ARTIFACT-GATE-921-result.json`.

The repaired JSON diagnostic also has actual native B53 (51 qualifier + two affected
architecture controls), router B51, actual Google artifact-input qualification and
same-source integrated review CLOSED0. Earlier pending statements above are historical;
the 09a interruption and all original RED/INFRA receipts remain preserved.

The user subsequently ordered full Phase 6, then full 7, then full 8. This entry
records a check already running before that change; PR53 stays draft and deferred.
No new feature change, merge, runtime pin, install or provider call is authorized by
this result. Full Phase 8, including real runtime/Core/portal/target/release acceptance,
remains OPEN. After phases 6 and 7, qualify their actual dependency changes and exact
PR source before merge; this retained source gate does not qualify future changed inputs.

### Current independent B10 CLI bundle builder, 2026-11-06

The user/Root assigned Kimi Code the independent Phase 8 continuation. PR53's status was
reconciled with the terminal evidence above without changing its executable/test inputs. The
narrow stacked follow-up is **PR143 DRAFT**, branch `kimi/p8-cli-bundle`, based on PR53
`add652385818848c83cc6afe71665bde556ad943`; its exclusive claim was published before source
creation in `5f23ab649` and `f1f9721fc`.

The new `scripts/deploy/build_cli_bundle.py` reuses the existing `qualify()` on one fixed
bounded snapshot. It packs only the original artifact and a deterministic manifest, with
provider/version, official source manifest hash, vendor SHA512, archive bytes/SHA256 and a
post-unpack tree digest. `trader.cli-tree.v1` hashes sorted canonical JSON rows containing each
file's path, bytes, mode and content SHA256. The tar members use fixed metadata and gzip mtime0;
an existing output is never overwritten. No product-path extraction, installation, CLI
execution, network, production pin or activation is performed.

Host qualification: **4 passed**, including a real `main()` call, two byte-identical synthetic
builds, vendor-hash refusal, no-overwrite and tree-field mutations. Ruff, format and strict mypy
are GREEN. Initial functional/static failures are retained in
`.cache/phase8-kimi-assignment-20261106/cli-bundle/host.json`; the buffer lifetime, valid-mode
mutation, typing, package/style and format causes were repaired without assertion weakening.
The existing Phase 6 deploy test was not edited when a proposed test initializer made its old
namespace waiver unused; that initializer was removed instead.

Focused native x86 `P8-CLI-BUNDLE-A/B` each passed **187**, with zero failures, errors, skips or
deselections, on Python 3.14.8 and 1640-file snapshots. A/B summary SHA256:
`e4f512b1d3ced8a365f05ce163d3dd977290bb4c7e50453aca741010adea6b74` and
`7929e1706d41d71710277a602687ad2c948ed7e16d2e91bce1422898157b3fbf`.

Two offline builds from the retained official agy 1.4.10 input produced identical 62,403,262-byte
bundles, SHA256 `f21b5944f916091fdd7a0505990e0463b71f7521d37ef4f4621a6c03068f16e2`,
and tree SHA256 `1fc73adc88e97543342e053b8de1ec984e3eb1cda4e62f59f3ca977e1cca7534`.
The manifest replay confirms the original 63,116,831-byte artifact, archive SHA256
`107b7499ca90018ab2b6c1b636cdec4251dfd836656526845e354be1bfe05eba`, and the one
`bin/agy` entry with its previously qualified content hash. Large outputs stay canonical-local
under existing sync filters; no filter override.

This is bounded builder qualification only. Installer, activation, actual IMAGE/Root/runner/P6
integration, full changed-input B10/P8 gates, integrated independent review, verified merge and
release/deployment remain OPEN. No LIVE, paid call, sign-in, RouterOS or phase acceptance.


## Current Codex continuation and independent review, 2026-11-08

Decision P78-CODEX-CONTINUATION-20261108 starts both phases now, preserving their actual
dependencies and every acceptance requirement. Original PR143 source `8aacb18fc` and all
retained bytes/evidence were inspected before takeover; no Kimi source was overwritten.

ONE independent integrated source/test/dependency review on that original source is
**CLOSED0**. Report: `.cache/phase8-kimi-assignment-20261106/cli-bundle/CODEX_INTEGRATED_REVIEW_20261108.json`,
SHA256 `8729b71b55270bdd07f6a6c2e082d7fe364dbd03f970948190db885b16c199f0`.
Both original actual bundles remain62,403,262bytes/SHA256f21b5944, and the reviewer independently
reconstructed canonical tree SHA2561fc73adc without a new build or test replay.

**P8-BUNDLE-E01 remains OPEN:** original native A/B summaries report187PASS each, but both
record `head=unknown`. No original receipt binding all1640 executed source files/archive/image
was found with those runs; host.json binds only three source files. Those original successes
remain historical evidence with that limit and cannot carry an exact-head merge ACK.
This narrows the qualification statement above; no passing result is fabricated or erased.
Current-main dependency integration also changes actual architecture/test/config inputs.
The next native affected run therefore has a concrete source-identity/dependency concern;
it must carry a clean before/after receipt after the current Docker/ARM owners release resources.
No routine qualified GREEN is replayed merely for documentation.

Ordinary current-main integration preserves the PR143 builder/test/package marker and PR53
qualifier/test bytes. HANDOFF uses the current main state plus this review; all original
conflict sides are retained in canonical cache, and Kimi's user-decision section is preserved.
Current pregate/affected native checks, integrated train/full gates, verified merge and all
runtime/installation/activation/B12/release/phase-exit requirements remain OPEN.


### Current consumed IMAGE tree contract and builder delta

Source-contract measurement found an actual producer/consumer difference: protected IMAGE
`ff528ede3c033f7fc7953ddf6813228613dc63f1:deploy/router/brain_root_policy.py::tree_sha256`
(module SHA2564c8e9922) uses compact ASCII JSON `["brain.cli.tree.v1", rows]`, NO LF,
with directory rows and integer immutable modes. The logical artifact inventory above uses
`trader.cli-tree.v1`, mode0755 and JSON+LF; it cannot be copied into the runtime tree pin.

The builder now preserves that original logical digest and adds separately named
`installed_tree_format`, `installed_tree_inventory` and `installed_tree_sha256` CANDIDATE
fields for exactly the original qualifier's single `bin/agy` layout: bin0755, agy0555.
Other layouts refuse; no generic guessed installation is accepted. Actual root ownership,
filesystem measurement, trusted pin publication and activation remain unqualified.
The result still says installed=false and executed=false.

Source SHA256f3f355e0d2bb6f6a688977f90092695acf78ff71b84409f509f0a64e616a2a7c;
test SHA256e792bcabb1d0b77213922df2f4e7d50a7f8360f462343f631061781aed445827.
Ruff/format/strictmypy2 pass. New4 plus actually affected original reproducibility1:
HOST Windows5PASS0.73s, raw3dd5fe1cbcd96302aa2ec85d0885693195b6ce4dfd623dbeb664ddf779f37ee2,
with source hashes held. This is not Linux/ARM acceptance.
Original eight product function bodies and every original test/helper body are preserved.
The same integrated source review is supplemented by CLOSED0 delta review
`installed-tree/CODEX_DELTA_REVIEW.json`, SHA256bc09a6dcc1c705609022dec48b75bbf0e6af590b9b2c6a8a6dbf3a5620f6a76c.
Original f21b bundles remain historical; new metadata intentionally changes packed bytes.
Current pregate, affected native2paths, original E01 source-identity debt and full phase gates
remain OPEN; no old result is retroactively upgraded.


## User pause, 2026-11-08 05:36 UTC

The user stopped Phase7/8 work until full Phases5/6 complete. Source and all original
failures/results remain preserved. Current clean pregate is STATIC GREEN only; its
printed affected native leg has not started. No new native/full gate, actual build,
install, activation, merge or deployment proceeds during this pause. Resume from
the exact current HANDOFF next step only after actual full5/6 closure or an explicit
user resume. This phase remains OPEN, not accepted or complete.
