# Product candidate: validate the transition once in the actual FULL job

Coordinator decision **P5-ONCE-IN-FULL-TRANSITION-VALIDATION-20261126**, under claim
`6766605156b729e70762bc9417ce301e432acb64`. This is the requested product CODE
candidate after the complete actual caller measurement, not another observer change.

## Measured first reached failure

Original unchanged-deadline native case at observer source7e4d terminated 1 FAIL /
91.84s, archive `9a440f1203368d5d8099edee92f708553c2136cf41e197847660059f4fea8d81`.
One captured call per phase, zero drops/observer errors, all timers valid and all
original calls returned: prepare 35,944,685ns elapsed / 31,028,003ns sync CPU;
persist **2,057,942,013ns elapsed**; response 202,665ns elapsed. Async CPU is
unmeasured; these elapsed values include await/scheduling and do not isolate fsync,
CPU or observer overhead. Actual fault NONE and RTT9,939,494ns remain. The original
operation clock captured only 1,896,639,379ns to the deadline; the response reached
the actual deadline branch. The preserved actual payload is hash-bound in manifest.

## Targeted source change

1. `PaperRepository.commit` keeps the venue's already constructed typed transition
   as `proposed`. It removes ONLY the separate Writer job that serialized, strictly
   decoded and copied this in-process DATA before actual commit preparation.
2. `NativePaperFinancialSource.economic_commit_operation` and GENESIS `prepare_commit`
   remove ONLY the original-versus-normalized-copy canonical re-encoding equalities.
   There is now one typed object, not a normalized own copy to compare. The existing
   `operation.phase.proposed is not None` single-use refusal stays, together with
   actual enrolled operation, owner/Task, phase and prepared-entry custody.

The real boundary remains: `_commit_pending` calls unchanged `encode_transition`
before authored SQL. That unchanged encoder validates full Python model semantics,
strictly validates canonical JSON and proves its lossless canonical round trip.
Physical `_storage` still proves a reader can reproduce the exact audited bytes;
replay, malformed durable-byte decoding, actual financial derivation, money and
history verification remain. Ordinary constructors/codecs/schemas are unchanged.
The existing929 verified financial-pair digest cache is unchanged. No new cache,
capsule, registry, self-forgery fence, Task/query/retry or deadline change is added.

This also removes the redundant on-loop original/copy encodings in Source instead
of moving that duplicated work back to the event loop. No gain is claimed before
Root's actual changed-source native check.

## Existing causal controls and protected behavior

Only the existing `test_delta_storage` exact work oracle changes: three actual jobs
(venue read, actual commit, install read), three prefix publish points and zero
own-input normalization decodes. A redundant copy job or new-row replay decode
would break these exact work/prefix oracles. The existing history-size invariance,
audit-row/hash/outbox counts, replay, row reconstruction, malformed encoder bytes,
durable refusal, restart, rollback and financial/effect assertions stay. No new
test/framework/profiler or tests duplicating implementation were introduced.

Actual source-function AST equality is recorded for `_commit_pending`, `_storage`,
`_sync`, actual commit verification/retirement, Source before/after FULL, retained
economic worker, enrollment, capture and physical accounting. Only the three
described source methods change. All real freshness, slippage, original5s/6s,
external input, single-writer concurrency, FULL/recovery and physical-debt rules
remain. No P6-leased path or runtime/production container was touched.

## Packet evidence

- AST, stdin Ruff formatter/lint and fresh strict shadow Mypy: **3 source files GREEN**.
- `baseline.json` and `manifest.json`: exact before/after SHA-256 for all three files,
  preserved codec/actual-observation hashes, static receipt hash and changed-function list.
- `candidate.patch`: full source/test patch SHA-256
  `2083c73014f2ce3986ca22b74ead9af400cea42fd4119e65ab5c0d31e8978484`.
- Forward/reverse preimage checks both0. Reverse patch was applied only to owned
  `inverse/` copies; every whole-module byte stream and AST exactly equals its before copy.
- Actual Root source/test files remain unchanged; this helper ran no product test,
  SSH, native job, Docker, image or deployment operation. Known sync lock was preserved.

Root owns adoption/lesson+HANDOFF, one integrated independent review, required gates
and ONE original native run after the changed source. Runtime/phase acceptance remains open.
