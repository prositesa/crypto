# Next bounded prerequisite: compiled clock scalars

This proposal implements useful actual clock predicates before a source owner or complete temporal compiler. It grants no ENTRY, source authentication, governing generation or complete temporal certificate. Stage A/clock/cash code is currently frozen. No code or tests were run for this proposal. The adopted source-owner v4 remains unchanged.

After a separate root claim, the proposed exact source slice is existing `src/trader_domain/clock.py` (add only `ClockBracketRead` and `SystemClock.read_bracket`), new `src/trader_domain/clock_plan.py`, and new `tests/unit/clock/test_clock_plan.py`. All existing clock definitions and methods remain byte/AST identical after removing those two additions. No statistics, replay, method, cash, repository or old wire edits belong to this slice.

## Exact API

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class ClockBracketRead:
    monotonic_before_ns: int
    host_utc_ns: int
    monotonic_after_ns: int

SystemClock.read_bracket() -> ClockBracketRead

class ClockDependency(StrEnum):
    SELECTED_BRANCH = "SELECTED_BRANCH"
    SELECTED_BRANCH_AND_USABLE_SET = "SELECTED_BRANCH_AND_USABLE_SET"

compile_clock_plan(
    snapshot: ClockOffsetSnapshot,
    *, reference: ClockBracketRead, dependency: ClockDependency,
) -> CompiledClockPlan

check_clock_plan(
    plan: CompiledClockPlan, *, reading: ClockBracketRead,
) -> ClockMatch | ClockMismatch
```

All arguments/DTO fields are required, with no default dependency. `ClockBracketRead` validates only exact nonboolean integer scalar types; negative observations are not newly clamped. Reversed order is refused by compile/check, and the captured raw three readings can still describe a failed observation. It is data, not evidence that trustworthy reads occurred.

`SystemClock.read_bracket` performs direct existing clock-module native calls in literal order `time.monotonic_ns()`, `time.time_ns()`, `time.monotonic_ns()`, validates native scalar types and `M1>=M0`, then constructs the three-scalar record. It reads no estimator/provider and dispatches through no caller callback or overridable `self.now_*` method. A native exception or reversed native read propagates/refuses, with no partial successful record. Existing `now_utc_ns`, `now_utc`, `monotonic_ns`, estimator and signing/corrected methods are unchanged. No ManualClock or structural Clock interface change is proposed. The future composition root must own the actual concrete instance/call site; arbitrary structural `Clock` conformance does not establish that trust.

Specifically, the concrete native method raises `TypeError` for non-native-integer readings and `ValueError` for its own `M1<M0` before constructing its DTO. A manually constructed raw DTO may still carry a reversed bracket so the final checker can return `READ_ORDER_CHANGED`.

## Plan data and validation

The public required fields are exact:

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class CompiledClockPlan:
    source_snapshot: ClockOffsetSnapshot
    reference: ClockBracketRead
    dependency: ClockDependency
    selected_sample_index: int
    reference_usable_mask: int
    reference_state: ClockOffsetState
    reference_reasons: tuple[OffsetReason, ...]
    health_age_interval_ns: tuple[int, int]
    _operands: _ClockPlanOperands
```

`_ClockPlanOperands` is a private frozen/slots flat value. Its exact internal layout is implementation choice, but it must separately own every native integer sample/rank/policy operand, the required dependency, selected slot, original mask and health interval used by the checker. It has no nested Pydantic model, callback or borrowed sample object. The final checker reads ONLY `_operands` and its three supplied scalar readings; it never consults `source_snapshot`, `reference`, estimates or mutable original/model metadata. Do not alias sample/model originals into these flat operands.

Compilation happens outside any publication lock. Check `type(snapshot) is ClockOffsetSnapshot` BEFORE dynamic `project_bracket` dispatch, so a subclass cannot execute a callback before strict validation. Validate exact read/dependency classes and native scalar types, convert missing original read attributes into explicit validation failure, then use current public `snapshot.project_bracket` as the strict original-validation/detachment and real reference oracle. This rejects missing/default-repaired/extra policy fields and forged native scalar types before reconstructing. Require a stable actual selected sample and stable complete ordered state/reasons over the reference bracket. A no-sample/invalidated reference yields no plan; do not manufacture a positive no-sample certificate. A stable selected `NO_TRADE` branch may compile as arithmetic only. Derive every flat operand from that owned original, never from caller-provided precomputed thresholds or a claimed generation/hash.

Wrong original class/scalar types raise `TypeError`; missing original read fields and unsupported/unstable reference selection, health or required mask raise `ValueError` (existing strict snapshot projection validation failures also propagate). Reversed reference order raises `ValueError`. These are preparation failures, never `ClockMismatch` or a repaired reference.

The selected-branch mode supplies no reference count/set equality guarantee. Set mode requires a stable exact reference usable-set mask over the whole reference bracket. The final check must preserve that SAME mask, not merely prove some final set was constant. This conservatively preserves an actually consumed count as well; exact count-only acceptance through simultaneous membership swaps is not claimed. The actual future consumer/compiler chooses this required dependency from its real consumed fields. Unknown dependency is unavailable; a request flag does not declare completeness or permission.

Directly constructed/reflectively modified plans remain untrusted. A future owner must compile/recompile its private plan from its own retained original source frame/reference/dependency outside the lock and not accept request-supplied plan objects. Frozen nested Pydantic graphs are not authority. The private flat scalar operands must not change when a caller mutates a detached outward original graph.

## Exact health connected component

For the selected original sample write `a = mono-anchorM`, `b = original uncertainty`, `p = drift ppm`, `Q = 1_000_000`, `u(a)=b+floor(a*p/Q)`, `c=abs(offset)`, `A=alarm_ns`, `C=cap_ns`, `R=resync_ns`, `H=max_age_ns`. Start with integer ages `[0,H+1)`. Use the actual reference branch to intersect:

1. If `c>=A`, the offset reason is always ALARM; do not compute unresolved or near-alarm float products. Otherwise preserve `u>=A-c` for reference UNRESOLVED, or `u<A-c` for its complement. The fixed NEAR/no-NEAR label is already supplied by the actual reference reason tuple. Its numeric degraded threshold is unnecessary for inversion and must not be evaluated again merely to fill a plan.
2. Preserve `u>=C` for reference TOO_LARGE. Otherwise preserve `u<C` and, only on this actually consumed branch, calculate the current `D=int(C*actual_float_fraction)` outside the lock and preserve reference `u>=D` or `u<D`. Never compute `D` for a reference TOO_LARGE branch. This preserves huge-integer cases where an unconsumed float product would overflow.
3. Preserve `a>=R` for reference RESYNC_OVERDUE, else `a<R`.

For `u>=z`, if `z<=b` the crossing is `0`. Otherwise `p>0` gives crossing `ceil(Q*(z-b)/p)`; `p=0` never crosses. A true predicate contributes its inclusive crossing as a lower age bound; false contributes that same crossing as an exclusive upper bound. Never-crossing false predicates add no bound. An impossible reference predicate is a validation failure, not a guessed interval. The intersection is the exact connected age component of the full ordered reason tuple, not merely the state. Require the entire reference age bracket inside it.

Keep actual float conversion semantics only where the original code consumed them. The real public reference projection may fail on an actually consumed overflow; propagate that failure. Do not eagerly evaluate unconsumed near/elevated branches, add a drift/bit-width cap, substitute Fraction policy arithmetic or clip a value to force a plan.

## Final checker

The checker reads only the owned plan's flat immutable operands plus the three supplied native integers. It does not call `project`, `project_bracket`, estimator, codec, Pydantic validators, model constructors, provider or arbitrary callback. It performs bounded integer comparisons/multiplication/floor/ceil division over at most the existing 64 samples.

For the original selected sample require its full `[M0,M1]` age/skew usability. For every strictly better original rank `(rtt,-anchorM,slot)`, its exact usable interval must be disjoint from the closed final bracket. Use all three existing drift regimes `p<Q`, `p=Q`, `p>Q` and signed division as already proved; identical endpoint selection is insufficient. Require both selected endpoint ages inside the compiled health component. In set mode, each reference-present sample must cover the final bracket and each reference-absent sample must be disjoint. In selected-only mode compute/report membership stability separately; do not manufacture an invariant count/mask.

`ClockMismatch(StrEnum)` has exactly `READ_ORDER_CHANGED`, `SELECTED_SAMPLE_CHANGED`, `HEALTH_COMPONENT_CHANGED`, `USABLE_SET_CHANGED`, with each string value equal to its member name. They mean reversed final bracket, no stable original selected sample, changed health component and changed required reference set respectively. It is not a RiskCode or fabricated verdict. Final checker performs only cheap exact plan/read class and three native scalar/missing-field checks: wrong class/scalar type raises `TypeError`, missing read fields raises `ValueError`, never leaked `AttributeError`. It does not revalidate the full plan graph under lock. An actual matching branch returns the fixed primitive tuple:

```python
type ClockMatch = tuple[
    int,   # actual corrected UTC T = U + selected offset
    int,   # uncertainty at M0
    int,   # uncertainty at M1
    int,   # projected exchange_now_ms = T // 1_000_000
    int,   # projected uncertainty_ms = (u(M1)+999_999)//1_000_000
    bool,  # usable membership proved constant within FINAL bracket
]
```

This is not a full clock observation/model construction or final publication evidence. Caller retains the actual read and plan; reference state/reasons/slot are already owned. The future owner may bind its small actual immutable evidence/link/root shells after this check and before one root swap. A successful arithmetic match can retain `NO_TRADE` and signing usability simultaneously; it is never entry health. Projection scalars may be negative/oversized for an actual BarClock. The later actual consumer must use existing BarClock/candle domain validation outside the lock or compile those existing scalar bounds; no new range is invented here.

There is NO final-reading-versus-reference chronology guard in this pure prerequisite: an earlier supplied read can match the same arithmetic branch. `M1>=M0` is required within each observation only. Actual execution order, governing source chronology and any consumed `T>=evaluation` condition belong to the later source owner/complete temporal compiler. Do not call a mathematical match publication freshness or silently add a monotonic elapsed-TTL rule.

The at-most-64 row count bounds operation count, not a hard wall-time latency for unbounded configured integers. No elapsed-TTL cap or retry budget is introduced.

## Actual Stage A connection and remaining owner work

For a new genuine evaluation the future owner captures its actual governing/root and clock source, performs the concrete initial read, compiles/checks the clock plan outside the lock, then constructs the actual BarClock using `floor(T/M)` and **ceiling of upper uncertainty u(M1)** before derivation starts. It uses actual `inputs.now=T`, unchanged market/quality judgment times, actual bars and actual method; genuine evaluation/verification/V2 follow. The Stage A factory can then bind those actual originals to all three anchors. Never retrofit a stronger uncertainty or change now on already stored derived/context data.

A later final publication read is distinct. Its projected BarClock need not equal the original capture; the complete temporal compiler must prove the original derived/bar/window/selector semantics still hold. No clock-only result supplies this proof. The 69-row inventory already includes P01–P18; do not count them as 18 extra rows or automatically invoke all operations. Each actual consumed operation needs owner-retained applicability/arguments/result association.

Those 69 IDs are predicate categories, not a runtime clause-count bound: actual account/key/bar/sample collections can expand them. Only clock sample rows have the existing 64 bound. No source data may be dropped to force a constant number of temporal checks.

Concrete code gaps remain: current repository `_Root` has no governing frame/link, and `read/lookup/load_context` plus the initial commit root capture are unlocked. Its existing `_publication` is a threading lock; future source captures, writers and publication must use that SAME owner, not an outer mutex. ClockSync mutates the estimator directly (including invalidate and asynchronous measurement); a notification after mutation does not couple port-visible values to the root across threads. Its actual probe/candidate-install/read-facade seam must be assigned. Existing RiskGate and source ports are protocols, with no real collector or actual entry `clock_usable` mapping. The lag monitor's signing-usable estimate is not that mapping.

Thus this next slice is a necessary concrete predicate/clock-read prerequisite only. Actual producer hooks/owned values, Stage A lineage consumer, complete 69-row compiler and relevant conditional prelude associations, mandatory publication seam, final evidence, dispatch/recheck/lifecycle/durability remain unfinished. No generic owner/token framework or partial ENTRY method belongs to this claim.

## Proposed focused proofs

- Compare successful scalar checks with actual public point/bracket projection and independently inverted health intervals; test every reason at below/equality/above, reason replacement, same state/different reasons, zero drift and all signed drift regimes.
- Prove exact reference-vs-final membership in set mode; selected-only success may have changing worse membership and must report no count equality. Include interior-only better samples and stable original ties.
- Huge alarm/cap/offset/uncertainty integers on unconsumed float branches must keep actual public success; actually consumed overflow remains failure. No artificial integer/drift limits.
- Preserve detached originals, complete policy/native types, no hidden reads in compile/check and no projector/codec/model construction in the final checker. Direct DTO is not authority.
- Concrete native read trace is exactly mono/UTC/mono; each injected native failure propagates without extra reads or successful partial output. Old clock function source/AST remains unchanged.
- Upper ceiling can differ from lower ceiling while health is stable; preserve actual current U+offset and negative/oversized scalar projections without calling them valid BarClock data. Stage A requires the upper bridge from the start.

Root proposes one Windows new-test plus unchanged nine-core-clock test run, and one Linux equivalent plus four existing architecture tripwires after final source/test review. No existing 319-clock, 60-StageA or 81-cash repetition is needed without a new concrete concern. This document executes none of them.
