# Source temporal inventory and bounded publication API

This is a cache-only source-read contract. It adds no runtime, test result, acceptance, threshold, retry budget or source authority. The JSON contains every individually referenced predicate identified in the actual StageA/StageB/independent-verifier call paths, plus **separately marked conditional state/lifecycle producers**. Its source hashes pin the inspected versions. The baseline clock remains preserved as `clock-snapshot-history/clock-c0fc1e34.py`; current `clock.py` is separately pinned to the additive prerequisite committed at `63aead0f`.

## What can be a UTC interval

For integer corrected UTC nanoseconds `T`, an actual age gate `0 <= T-a <= A` has the exact half-open true set `[a,a+A+1)`. Equality at maximum age is accepted. A fixed original verdict/reservation expiry and AI authority minus its margin use strict exclusive upper ends. Delivery uses `delivery-T > minimum`, hence `T < delivery-minimum`. Never approximate these different edges with a single convenient TTL or reseal the old decision at publication time.

The proposed compiler retains the **connected truth component containing original evaluation time T0** for every consumed predicate, optional branch and selector membership, then intersects them. Optional impact that was ignored because it was future can become active at its own timestamp. Another bracket candidate can enter or leave the verifier's fresh-candidate set. Freezing only the originally selected bracket or required-true ages misses those transitions. Retain original source keys and operands as witnesses outside the lock. The resulting interval is exact for that retained branch vector; it can conservatively exclude a later decision that would independently approve. It does not promise that re-evaluating at another `now` produces identical hashes, output timestamps or TTL.

The JSON's finite inventory covers these paths:

| IDs | Actual boundary |
|---|---|
| T01–T14 | Global/venue operating, candidate and scope accounts, LIVE activation, mapping ms→ns, instrument, fees, real/synthetic brackets and fresh-candidate selection, candidate/held marks, collateral indices, LAST_PRICE |
| T15–T23 | Original Phase3 global/symbol judgments, unjudged-book depth fallback, schedule age, entry volume/top/depth, optional impact and enabled integrity. Depth must satisfy both actual age policies |
| T24–T32 | Guard and leverage bound; candidate/held funding freshness; listing cooldown; original intent age; guard-rest release; AI authority plus margin; delivery strict cutoff |
| T33–T35 | Exact session coverage, floored-ms session braking and recent-loss membership |
| T36–T38 | Original output TTL construction, explicitly excluded prior reuse, and actual fixed funding-count semantics |
| A01–A04 | Every actually used closed-bar/last-closed/shape selection for volatility, ATR, FHS, correlation and stress |
| P01–P18 | Conditional state/day/history/resume/Kelly/H1-expiry/virtual-source/funding-horizon operations; these are not automatically called by pure evaluation |
| K01–K09 | Clock probing, sample age/skew/selection/uncertainty/health, signing distinction, invalidation and the current public snapshot prerequisite |

`T33` uses exact `Fraction(T,1_000_000)`, not floored milliseconds. An eligible same-group/type continuous run `[S,E)` admits `[S*1_000_000,E*1_000_000-preclose_s*1_000_000_000)`, intersected with schedule age. Do not bridge gaps with its convex hull. `T34` really floors milliseconds: `abs(T//1_000_000-edge)<=Wms` spans `[(edge-Wms)*1_000_000,(edge+Wms+1)*1_000_000)`. Sizing computes schedule edges/type-set changes; the verifier uses adjacent differing-type pairs. Both actual sets are retained; this source read does not claim they are identical or report an executed defect.

`T35` also retains a literal difference: sizing selects a recent loss with `T-closed < W`; independent verification additionally demands `0<=T-closed`. Future-outcome rejection occurs when the actual state-ingestion operation runs. Do not silently add a missing sizing lower bound or claim the future engine already invokes ingestion.

For fixed integer BarClock uncertainty `u`, latest-closed open `O` and timeframe length `L` milliseconds, fresh-last equality holds while `T` is in `[(O+L-1+u)*1_000_000,(O+2L-1+u)*1_000_000)`. Instantiate H1, D1 and the actual decision timeframe where used. Correlation and standalone stress have shape/closure checks without the same fresh-last upper bound; no extra age limit is invented. If `u` changes, this is a two-variable closure condition, not the old UTC interval. Actual `BarClock` requires integer uncertainty, while `market_quality.uncertainty_ms_of` returns a float. The real collector's bridge is still missing; this document does not choose a new rounding rule.

## Funding, holds and state are not inferred timers

Current StageB consumes `policy.funding_intervals` for carry/core loss and one adverse next payment for its fence. It does not call `funding_times_within`, use `next_funding_ms` to advance the count, or define a moving intended holding window. Funding sample freshness still applies. This is an explicit implementation boundary, not proof that a moving horizon is correct.

For the existing pure helper, **if** a future producer explicitly chooses `start=floor(T/1_000_000)`, `end=start+H`, actual next `F` and actual positive cadence `C`, it must retain `start<=F`. Count0 requires `start<F-H`; count `n>=1` requires `F+(n-1)C-H <= start < F+nC-H`. Each `F+kC-H` is an inclusive count-entry edge, and the old next becomes invalid at `start=F+1`. Payment at either hold endpoint counts. A different start/end construction requires its own expressions. No hold duration or eight-hour cadence is adopted.

The conditional prelude inventory records UTC day/reset, fault and equity membership, outage elapsed trip, clean cooldown/human resume, original outcome chronology, restoration checks and Kelly step timing. An inclusive retention predicate `at>=T-W` ends at `at+W+1`; the loss window's strict comparison ends at `closed+W`. Current evaluation reads supplied state; it does not automatically advance any of these operations.

H1 `expire` releases only never-dispatched holds when `now>=original.valid_until`. Dispatched/UNKNOWN possible commitments remain. The reserve-only repository does not call it. `WorkingEntry` has no expiry field, and book aggregation counts working/UNKNOWN entries and retained reservations; elapsed TTL alone does not erase exposure. Working-limit pending/day reset has actual state-operation boundaries, not a separate invented working-limit TTL.

## Concrete internal types and one install seam

Use a private owner-created `TemporalCertificate` containing `UtcValidity(first_ns,until_ns)`, original evaluation/expiry/context/final-record identity, actual detached `ClockOffsetSnapshot`, selected original sample ordinal, actual BarClock and the finite boundary witnesses. The request cannot mint this by supplying a sequence/hash. All values, source association, derivation, independent verification, full-v2/spec/audit, candidate maps, receipt copies and witness compilation are prepared outside the publication lock.

`OwnedPreparation` retains exact governing/repository predecessor references, book revision and shared audit head. All governing writers and public repository/source root captures use the **same** owner lock. Exact committed request/content recovery runs first; otherwise check those actual predecessors. Then take one explicitly trusted local `TrustedClockRead(mono_before_ns,host_utc_ns,mono_after_ns)` in that order. No arbitrary Protocol implementation, provider, plugin, external call or await is allowed under this exception.

The final reading is unavailable when the heavy graph is built. Explicitly permit one small pre-swap immutable binding: construct separate private/public primitive `PublicationEvidence`, one constant-size immutable `PublicationLink(previous,record_hash,certificate,evidence)`, and a small root/result wrapper around the already prepared heavy candidate. Any failure occurs before swap. The installed root owns the state/ledger/audit/context/receipt and link head together. No published mutable timestamp cell, later append/log, modified record seal or shared outward/private evidence alias is used. Link capture is locked; traversal/copy can happen outside. This is nondurable application evidence, not a durable codec or new domain record kind.

Only after all guards and bounded binding succeed does one pointer swap publish. An accepted commit can linearize at the final trusted hostUTC observation because competing governed writers/readers cannot pass the same lock before install. Preemption after that reading may leave an expired receipt by response/dispatch. It remains a historical commitment; exact retry recovers its original receipt/evidence without renewal, and actual dispatch still needs its real recheck. A before-swap exception publishes nothing; a lost response after swap cannot release possible commitment.

## Preserve the actual clock, including its limitations

The current public snapshot exports detached policy, samples and invalidation under **single-owner** discipline. `project(host_utc_ns,monotonic_ns)` shares estimator selection/age/skew/health arithmetic and identifies the exact original selected sample. It does not read a clock or provide a governed source generation. Existing estimator ordering remains monotonic→hostUTC; corrected/signing methods retain their later extra hostUTC read.

For final publication use the actual captured hostUTC plus selected offset. The anchored formula `anchorUTC+offset+(mono-anchorMono)` differs by wall/mono skew and is not substituted. A final supplied pair is not asserted to have identical timing to the legacy convenience method's extra read. Sample usability is two-dimensional in UTC/mono. Signing usability can be true for NO_TRADE/OFFSET_ALARM; actual entry health and its governed `OperatingFacts.clock_usable` must be supplied by the real producer. Preflight OK/PASS and DEGRADED/WARN do not by themselves implement that R11 source bridge.

Native paired reads are not simultaneous. Preemption between monotonic-before and UTC can cross a sample/health/bar boundary without a new producer publication. The JSON specifies a bounded conservative bracket proof using only existing ages, drift and allowances: prove selected-sample usability throughout the bracket, exclude better-ranked sample eligibility throughout it, and preserve actually consumed health/BarClock branches. Merely projecting both endpoints does not exclude a better-ranked sample usable only inside. Ambiguous brackets refuse/recollect; there is no invented time budget or assumed maximum preemption. This is proposed arithmetic, not an implemented or executed bracket API.

The source snapshot prerequisite is now real. The following are still missing implementation: one governing publication owner and real producer hooks; trusted paired read and entry-health publication; actual integer BarClock bridge; the finite certificate compiler and its boundary controls; and immutable final-evidence association. Missing support closes novel increases. Valid minimal safety reductions bypass the stalled entry collector and certificate without requiring unavailable analytics or faking persistence, guard ACK or settlement. Current ports, whole-hold H1 semantics and honest nondurable/UNRESTORED status remain unchanged.

Validation of this artifact is JSON parsing, source reading, line-reference bounds and byte hashes only. No product function, test, benchmark, Git/sync operation or router operation was run for it. Historical application/API designs are pinned as historical intent; their old missing-component lists are not relabeled as the current implementation.
