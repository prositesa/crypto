# Actual outcome-recording boundary and positive clock-control setup

Five-file CACHE proposal for the two actual failures from original native8af:
2 FAIL /113.1s, archive
`f2e9d2441c3de65067e048d389fd754ebdfa93e8057a89b72d5cdb87306e2fd4`.
Full original evidence is retained and hash-bound. No runtime was run by this helper.

## 1. Use the existing outcome request's actual deadline

The real protection case now reaches `finish_dispatch` and starts recording its
already completed, installed FULL outcome. The first exception is later, inside
the outcome Writer job: `_system_outcome_json` → Source `outcome_payload` →
`_stage_current` rejects the ORIGINAL stage horizon. Cleanup's debt is secondary.
This is not a repeat of the old response-wait timing proof and attributes no CPU,
fsync, scheduler or persistence duration to this new boundary.

`_system_request(PROTECTION_OUTCOME)` ALREADY captures its own existing
`EXEC_REPORT_WAIT_MS` deadline. Its unchanged `_system_capture_current` enforces
that exact deadline plus the actual lease, execution, Root and machine. The
candidate hands this captured recording deadline through `_system_outcome_json`
and FinancialSource to `outcome_payload`. That payload read uses the recording
deadline when checking the stage, preserving every existing binding, revoked,
caller-done and closing condition. It does not use `cleanup=True`.

Every other `_stage_current` call stays identical and defaults to the ORIGINAL
stage deadline. Initial `finish_dispatch`, stage/request creation, TX1/TX2, wire,
subsequent verification/read/commands and retirement contracts are unchanged.
The recording budget grants no new protection/wire permission and is never
propagated to later stage work. This fixes only serialization of already completed
durable truth; whole protection cure is unproved.

The existing `protection_cause` callback now directly calls the original payload
operation with an actually elapsed deadline read from the real owner Clock and
requires HORIZON_EXPIRED, then forwards the actual capture deadline once for the
real result. It adds no sleep, deadline renewal, query, fake Clock or counterfeit
proof. Original normal-cover, actual FULL and wrong-money/wrong-role assertions stay.

## 2. Establish a genuinely positive first decision before invalidation

The second actual failure's FIRST Work committed a REJECTED/CALC_FAILURE decision
with `guard source: UNKNOWN`, no approval and no guard-facts hash. It was not the
positive Work the no-effect Stale oracle requires; no periodic-clock/race cause is
inferred. The positive fixture now performs the original real financial market
observation under actual live canaries BEFORE arming its existing Writer gates.
Its physical census baseline is taken AFTER that genuine setup FULL.

At the first gate it requires approval in the already-issued serialized unit DATA
before invalidating the clock. This is a cheap strict JSON read, not another
`Work.unit()` schema decode, risk evaluation or donated approval. The original
physical-commit-none assertion moves into this same check. All original assertions
remain; only unit-bytes-present and positive-approval prerequisites are added.
The original first-Stale/no-effect/census, calibration, retired old Work and new-FULL
helper AST remains identical. No budget is renewed for the subject or its retry.

Two small local fixture helpers hold these existing operations within Ruff's
statement limit; no new test, profiler/tag or fixture framework is introduced.

## Evidence and ownership

- AST/Ruff/formatter and fresh strict shadow Mypy: **5 files GREEN**. Exact unchanged
  source formatter/lint evidence is reused; initial style-only findings are retained.
- Exact changed definitions and assertion multiset inventory are in `manifest.json`.
  Original module assertions are all retained; first-Stale/FULL gates and actual
  SYSTEM capture/request/record, wire and finish functions are AST-identical.
- All actual Root files remain unchanged. Whole5module inverse bytes/AST are exact;
  forward/reverse preimage checks both0. Earlier immutable packets remain.
- `candidate.patch` SHA256
  `72334f3cef8be2f1ec9a39cb50871c4be1e94291de15768f9d5a37f039e3accc`.
- `P6-return.patch` contains ONLY the bounded `paper_protection_source.py` proposal;
  SHA256 `3d411619400af6536f5b183ca2bd6896c09955a3202d6f78dca8a78a2e12dd22`.

The P6-owned source file is a CACHE proposal only. Root must obtain the actual path
lease/RETURN before tracked adoption. Root owns integration, the single integrated
source review and original changed-case validation. No performance/native cure,
phase closure, new timing run, image or deployment is claimed here.
