# CACHE-only bounded service test proposals

Exact base: 4c2399027f0b965601146b8a547e6bbeddbb40fd. No tracked source was edited.

## Schema / ready for Root contextual adoption

Original actual failure: release.schemas returned ReadReply after a deliberately corrupted order
row. The current SchemaReads reads schema metadata and does not attest financial rows. The
actual orders.list path checks the materialized effect_hash against the financial audit, raises
AuditIntegrityError, and withdraws this same admin lifetime. Preserve metadata-only reads.

The test proposal keeps the absent-Safety/native market-schema setup and initial successful
schema read. After the same actual corruption, it verifies that metadata is still readable,
then invokes the actual order read. Every original refusal, lifetime withdrawal, halted,
schema-close and open-owner assertion remains. No production or financial source change.

Suggested later Root-owned failed-subset boundary: the renamed schema test plus existing
test_actual_native_metadata_snapshot_and_integrity_retirement[corrupt] and healthy pair.
This is a proposed selection only; no test was run here.

## App / terminal traceback still required before adoption

The retained source starts CoreServer, awaits independent start_paper(), then reaches
require_execution_safety/create. start_paper retains the original exec.report_wait_ms deadline
(default8000ms). This test's HTTP503/stream-refused DATA cannot publish PAPER readiness. Two
observer waits use5000ms. The only proposed edit changes these two test waits to the existing
FUNCTIONAL_JOURNAL_WAIT_MS/1000 (30000ms), preserving all72 original assertions and their order.

The source ordering establishes a bounded mismatch, but the full terminal traceback must
confirm the first actual await line for the three observed CancelledError/TimeoutError cases.
The pending-cancel branch only calls service.cancel after the public assertions; an earlier
observer timeout reaches finally without that call, explaining the secondary DID NOT RAISE.
No production deadline, PAPER readiness path, Safety behavior, authority, broker identity,
effect refusal, cancellation assertion, cleanup or physical-worker reaping was changed.

## Static proof / limits

Both independent candidates passed Ruff, format and strict Mypy shadow-file checks in the real
repository configuration. git apply --check passed against exact clean4c. Original full-module
raw inverse and every-other-definition AST equality are recorded. Schema keeps all10 original
assertions and adds2. App keeps all72 original assertions byte-equivalent as ASTs in order.
The earlier schema v1 static RED remains preserved outside this delivery, with its own bytes.

No Docker, product tests/imports, DIAG, native, SSH, router changes, runtime acceptance or source
review was performed by this helper. Root owns tracked adoption/claims and any later one failed-
subset run after the existing fullB job terminates. FullB remains sole and independent evidence.
