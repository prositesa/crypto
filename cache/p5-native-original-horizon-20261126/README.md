# Original native horizon: one missing caller-cost measurement

This is a CACHE-only diagnostic candidate, not a product repair or qualifying evidence.
Root owns adoption into the existing observer worker and one execution of the original
native case. The plain original product and its 5s/6s deadlines stay unchanged.

Claim `6766605156b729e70762bc9417ce301e432acb64`; observer baseline
`83f345ca163163f6152f6492e1aefaee0ae7d0ef`. Original fixture SHA-256
`f82355e9eb3ffd2be159ab930ae22f2a070803f854e3c0d73c1e81fe1a04c4b8`.
Candidate fixture SHA-256 `c99b638bd96156a49728831fa657dcf54fe4b84fb7a0790256c27616b87290d2`.

## Known failure and unresolved cost

Plain product `10be4494aed6e34b58fc28ba605266c8df44fbde` failed the original
protection case; archive `9cba687b03b2baa68c3d9ce232358ce89799402160951f055fe818e5cba15eef`.
Existing observer83 failed the same original subject; archive
`284bf435cbdcc85fdd705787e15eda6262f553433b4a3b213c63cd2b4303ba3e`.
Its actual captured PROTECT_STOP plan is fault NONE, RTT 9,882,400ns, operation mono
394514901606385 and deadline 394516696606323: 1.795s remained at that original clock
capture; the scheduled reply target was 1.785s before the deadline. The original
`PaperVenue._response` returns committed_reply_lost after its wait when the actual
deadline has passed. Thus this is a reached real deadline branch, not an injected
lost reply. The before-response distribution between prepare/persist/scheduling
remains unmeasured. No CPU, SQL, FULL, scheduler or observer-overhead cause is claimed.

## Exactly what changes

Only `_FiniteDiagnostic` and the existing `_install_response_and_finish` change.
The same existing local installer wraps original `_prepare` (sync), `_persist`
(async), `_response` (async). Each forwards the same owner/args/kwargs exactly once,
directly in the same Task; async calls retain the original await. A finally block
records the observer result and leaves original return/error/cancellation intact.
There is no product Clock read, extra query, retry, worker or Task.

`venue_caller_intervals` is fixed metadata under the existing diagnostic payload,
with fixed prepare/persist/response keys and at most four scalar records per key.
Only calls beginning in the existing armed monitor window are captured. Every
record has perf_counter_ns start/end/elapsed, original-returned status and timer
validity. `_prepare` additionally has same-thread inclusive CPU elapsed. Async
thread CPU is deliberately UNMEASURED: a thread total across an await would include
other Tasks and cannot attribute CPU to that coroutine. Async elapsed includes
awaits and scheduling; nested elapsed is nonadditive. Cross-call/Task association
is not asserted. Phase drop counters and the original monitor/12-row caps remain
explicit. These intervals add no row tags to the existing 12-row stream. The
original plan fields and original assertion/lifecycle code are unchanged.

Overhead remains NOT_ISOLATED. Compare interval endpoints only within their perf
clock domain; captured product operation/deadline arithmetic stays in its original
clock domain. No timing percentage is inferred from separate plain/instrumented runs.

## Evidence and adoption

`manifest.json` records before/after hashes, patch hash, static-report hash,
original actual-observation hash and both forward/reverse preimage checks.
The reverse patch was actually applied ONLY to the owned `inverse/` copy:
whole-original-module bytes and AST match exactly. Every other top-level AST node
(including all fixture lifecycle and original test assertions) remains identical.
The actual worker fixture is unchanged. Source-only AST/Ruff formatter/Ruff lint
and fresh strict shadow Mypy (one source file, null cache) are GREEN.

`candidate.patch` SHA-256:
`2b387f903bf3665636089013ec7ca044eb34546b3f6d4276ad4bba82ac9846fa`.

No product CODE repair is proposed before Root returns these missing actual costs.
The subsequent source repair will retain all real money/FULL/recovery/freshness,
slippage/concurrency and original deadline protections. No source-owned or P6-leased
file was edited by this packet. No product test/runtime/SSH/image operation ran.

Lesson for the eventual measured fix: active-segment CPU cannot explain elapsed
deadline loss across awaited prepare/persist/response boundaries. Capture those
complete caller intervals once, label their attribution limits, and repair only
the work the original case actually reaches.
