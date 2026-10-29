# Phase 7: Claude provider — acceptance report

Status: **OPEN**. Owner: ROOT Codex 01a187fc / win-naji (user, 2026-10-29).
This report records bounded deliveries and the requirements still needed for full acceptance.
No Phase 7 phase_gate pass, runtime readiness or router release is claimed.

## Qualified foundation

- Existing provider source resumed in PR46 at reviewed `7c1629f52`.
- Ordinary main integration: `45829001e`; owner-document dependency PR42: `aa4a0dd06`.
  All 664 pre-existing product/brain-fixture/brain-test blobs were preserved. The added
  `test_provider_doc_alignment.py` is byte-exact PR42 `a551ce7b6`.
- Independent integrated review: frozen `cf392a11f`, CLOSED with zero findings,
  receipt `integrated-review.json`, SHA256 `d09832f464136d54cb87425ad3a65957c6ad8f7df06d346135be5c237d710453`.
  Existing focused and mutation evidence is retained only under that source/input qualification.
- Architecture and owner-document input precheck: **1303 passed**, no failure, error, skip or
  deselection, Linux x86_64/Python 3.14.8, frozen `cf392a11f` (1631 files). All tracked bytes and
  ZIP identity held before and after; `architecture-native-result.json`, raw SHA256 `40821191…`.
- The full-gate prerequisite audit found the original RED history fixture still present.
  The existing PR36 repair was ordinary-integrated in `497b58d6d`, without production changes.
  Only that fixture and coordination HANDOFF changed. Its prior 48-case A/B results remain
  separately source/input-qualified evidence; they are not newly executed tests.
- Exactly the two affected CLK/ENC scan nodes were run after that dependency: **2 passed**,
  no other outcomes, all source/archive controls held. The original 1303-case receipt remains
  bound to its original source; the other scanner inputs are explicitly qualified in
  `gate-dependency-audit.json`.
- First combined authoritative foundation gate: **INFLIGHT**, label `P7-FOUNDATION-497b`,
  frozen `497b58d6d96d0325784f201ed547af3b877543bb`, 1631 tracked files,
  ZIP SHA256 `d7a0ce2546acbc3a8bb94473c643ac9f8d1404d4fb83218aee62ec1df87a7318`.
  Tools completed with exit0 (Ruff, format1193, mypy1167, import contracts and locks);
  the two whole pytest legs remain INFLIGHT. Consume their actual results before any readiness or merge decision.
  The exported-source runner has no Git checkout. Its real commit binding is the ZIP
  commit comment and all 1631 Git blob identities plus SHA256 before/after controls
  (`git-archive-source-binding.json`); an unknown runner head is not silently relabelled.
  On 2026-10-30 the same live run was confirmed after a UI-turn interruption. A pytest
  120-second slow-test stack in risk replay/evaluation was preserved as an in-flight
  diagnostic, not a failure or acceptance result; the original gate timeout stays unchanged.

Evidence directory (shared cache, mirrored by sync-state):
`.cache/p7-claude-provider/continuation-20261029/`.
The initial overbroad whole-map equality proof is preserved as UNQUALIFIED; it failed on the
intentional added PR42 test and was superseded by an allowed-addition proof before native work.

## Existing router artifact

A read-only checksum/size check of the exact documented Claude executable on the router matched
approved version 2.1.292's vendor byte pin (250798072 bytes; SHA256 `24caa9e6…367e0`).
No executable was copied, installed or run and no account/provider call was made.
This is not a B10 tree pin, root-custody proof, sign-in or runtime acceptance.

## Required before complete Phase 7 acceptance

- Kimi's Phase 6 concrete runner/attestd/helper/sign-in/image chain, with real UID and
  process-boundary controls; S01–S26 end to end, security properties and required mutations.
- PR31 B7/B8/B9 core-cycle integration; L12/B11 paired portal, provider status/enable/sign-in
  views and their audited human actions. Preserve Phase 8 ownership; the shared B12 cycle
  also needs its Gemini producer.
- Approved official CLI bundle/tree pin, correct account custody and official user sign-in,
  canary and provider status through the actual call path.
- Required native target-hardware/container acceptance directly on the router, B12 rollout
  and read-only prediction-cycle evidence; no emulated arm64 checks.
- Complete authoritative phase gates, integrated review of the final runtime delivery,
  verified merges, qualified release/deploy through sync_state.py, current shared handoff
  and memory, and the existing formal user acceptance requirement.

The report will be updated with actual results and exact source identities as these close.
