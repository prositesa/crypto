# Two concrete source prerequisites — root direction A, proposed API

The next source claim should implement only two bounded prerequisites: noninstalling probes on the actual clock estimator, and short-lock root pointer captures on the actual memory repository. This is not an authoritative source owner or complete ENTRY boundary. No product file or runtime was touched for this proposal.

## Exact additions

Add `ClockOffsetEstimator.probe_once(source:TimeSource)->OffsetSample` and `probe_once_async(source:AsyncTimeSource)->OffsetSample`. Both call the existing _probe_start, the actual source server-time method, then existing _probe_finish, and return that sample. The async method awaits only the source. Neither calls record, invalidate, estimate or a rollback. Old measurement/round functions stay byte-identical. Preserve the actual start mono/UTC and finish UTC/mono order, existing midpoint, quantization, RTT, wall-step and all failure thresholds. No new cap or clock default.

Actual estimate() is pure projection and does not mutate/prune the deque. The existing measure_once_async installs before returning; it must not be used underneath a supposedly noninstalling operation. New probes preserve genuine errors and cancellation and publish no sample. An unrelated external writer may still mutate a shared estimator; the new method does not authenticate or isolate that alias.

Add private `MemoryRiskRepository._capture_root()->_Root` with exactly `with self._publication: return self._root`. Use it in read, lookup, load_context and initial commit base capture. Input validation remains before capture. All dictionary traversal, full-content comparison, model/graph copies, context construction and existing heavy _prepare remain after release. Keep the actual existing final commit publication lock, CAS, duplicate race and one pointer swap unchanged. This is one existing threading.Lock, never an extra source lock or long entry lease.

A capture returns a private immutable root reference, not a public source proof. A later writer may publish while an earlier detached result is being built; that result describes its captured historical root. Nothing renews its TTL or original receipt. Authentic minimal reductions retain their existing path.

## What this genuinely closes

The new methods remove installation from the probe operation so a future owner can validate/prepare a sample and compare a predecessor **before** publishing it. Locked captures ensure all actual repository public root observations use the same local publication boundary as writers. Meaningful thread gates and reentrant-copy tests can directly prove these properties without a caller generation or synthetic PASS.

The clock baseline must be the current40f7 source, including prior ClockBracketRead/read_bracket additions. Prove every current preexisting qualified function byte and old module AST unchanged after removing only the two new methods; the historical65 subset alone is insufficient. The JSON provides exact callsite changes and nine focused proof cases. This is not a request to rerun unrelated clock/quality/StageA/cash catalogues.

## Actual next owner debt

The real authoritative clock snapshot is still absent from Memory._Root. ClockSync mutates its estimator directly; HubParts retains an external alias; Binance adapter initialization and refusal hooks and real-wiring callbacks can measure/invalidate other aliases. A future owner must privately construct its prober and snapshot, prepare candidates off-lock and install under the same actual repository root/lock. It must not mirror whatever an external alias later contains.

Clock installation can first conservatively use exact whole-root CAS and return a distinct STALE outcome if a book or source changed during a probe. It must not overwrite newer financial state. Conversely, a known invalidation cannot be silently discarded as STALE while old samples remain authoritative. That later claim needs an explicit bounded immutable-root-shell install against latest references (or another sound adopted protocol), plus actual all-writer hooks. No such owner API is implemented/adopted by this prerequisite.

Current quality publication is a legacy structural batch with judgmentUTC=None, not a corrected-time risk producer. The common virtual account ledger, full collector, actual state-prelude operations, complete69 temporal clauses and final observed publication link are still missing.

Root chose prerequisite-only direction A. The existing raw repository remains explicitly a captured-budget component. Do not wire or advertise an actual ENTRY engine until the mandatory SAMEcommit full owned-source association is implemented. There must be no optional require_sources flag, separate commit_owned method, caller certificate/coverage flag or mutable legacy-estimator fallback. This draft does not change current commit outcomes, invent partial source authority, or grant a Binance-only usable profile.

The broader unadopted clock-install considerations are retained separately in source-root-clock-install-api.json; they are not part of the proposed two-file code claim.
