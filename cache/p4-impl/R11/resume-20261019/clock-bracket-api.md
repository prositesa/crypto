# Pure clock-bracket prerequisite — proposed, not adopted

This is a bounded design for one additive pure operation on the current `ClockOffsetSnapshot`. It proves arithmetic over a supplied UTC observation and its enclosing monotonic bracket. It does not authenticate the observations, establish a governing source generation, certify Stage A/B, permit ENTRY, or change any current clock rule. No source, product calls or tests were changed or run for this draft.

Proposed eventual ownership is only `src/trader_domain/clock.py` and a new `tests/unit/clock/test_offset_bracket.py`, after a separate claim. Existing snapshot/estimator/signing methods and all v1/v2 bytes remain unchanged. The earlier `temporal-compiler-api` partial-profile proposal remains unadopted background; a restricted Binance profile is not a publication certificate.

## Exact proposed API and result

```python
ClockOffsetSnapshot.project_bracket(
    *, host_utc_ns: int, monotonic_before_ns: int, monotonic_after_ns: int
) -> OffsetBracketObservation

@dataclass(frozen=True, slots=True, kw_only=True)
class OffsetBracketObservation:
    snapshot: ClockOffsetSnapshot
    before: OffsetObservation
    after: OffsetObservation
    sample_usable_intervals_ns: tuple[tuple[int, int] | None, ...]
    selected_sample_index: int | None
    selection_stable: bool
    usable_membership_stable: bool
    state_reasons_stable: bool
    uncertainty_bounds_ns: tuple[int, int] | None
```

All fields are required. `before` and `after` contain the same supplied host UTC and their respective monotonic readings. The intervals are aligned with the retained original sample tuple. Each nonempty interval is integer half-open `[first, until)`; `None` means that sample cannot be usable for any monotonic reading at this fixed observed UTC. No configurable threshold, profile, retry budget, new clock read, authority flag or opaque certificate hash is added.

Require exact non-boolean integer readings and `after >= before`; allow a degenerate one-point bracket. Do not newly reject negative monotonic readings: the existing point projection correctly reports `CLOCK_STEPPED` when an anchor is in its future. Malformed original policy/sample/snapshot shapes fail validation, rather than becoming a negative observation or normalized policy defaults. Capture and detach every original before projection; require all declared policy fields explicitly present, preserve tuple order, reject unknown fields, and revalidate strict original scalar types. This is a proposed new-boundary obligation, not a claim of a newly executed defect in the accepted snapshot implementation.

The returned snapshot, before-selected sample and after-selected sample must not alias caller originals or each other. Frozen Pydantic objects still expose mutable nested storage: returning an arithmetic result does not create an authority token. Any later owner must keep its own detached originals and revalidate/recompute untrusted returned graphs. Export/capture retains the existing SINGLE OWNER discipline; neither this operation nor value equality supplies cross-thread consistency or detects external ABA changes.

## Exact sample interval, including all allowed drift values

For one original sample write `U = host_utc_ns`, `a = m - sample.anchor_mono_ns`, `B = U - sample.anchor_utc_ns`, `A = policy.max_sample_age_s * NS_PER_S`, `p = policy.drift_bound_ppm`, `Q = PPM_DIVISOR = 1_000_000`, and `W = WALL_CLOCK_ALLOWANCE_NS = 20 * NS_PER_MS` from the current source. The original usable conditions are exactly:

```text
0 <= a <= A
abs(B - a) <= W + floor(a*p/Q)
```

Since `B-a-W` and `a-B-W` are integers, the floor constraint is exactly equivalent to both linear inequalities:

```text
(Q+p)*a >= Q*(B-W)
(Q-p)*a <= Q*(B+W)
```

Let `ceil_div(n,d) = -((-n)//d)` for any nonzero signed denominator, and `floor_div(n,d) = n//d` using mathematical/Python floor division. Start with:

```text
lower = max(0, ceil_div(Q*(B-W), Q+p))
upper = A
```

Then apply exactly one case:

| Existing policy drift | Remaining bound |
| --- | --- |
| `p < Q` | `upper = min(upper, floor_div(Q*(B+W), Q-p))` |
| `p == Q` | Empty if `B+W < 0`; otherwise no additional bound |
| `p > Q` | `lower = max(lower, ceil_div(Q*(B+W), Q-p))`, with a negative denominator |

The result is empty if `lower > upper`; otherwise the exact monotonic interval is `[anchor_mono_ns + lower, anchor_mono_ns + upper + 1)`. Existing policy permits `p = Q` and `p > Q`; no undocumented upper cap is introduced. Max age and skew allowance equalities remain usable, and the next integer beyond the resulting bound is excluded. Integer arithmetic must not replace floor with truncation toward zero when numerators or denominators are negative.

## Selection throughout the bracket

Treat the input bracket as the closed integer set `[M0, M1]`. Rank sample slots by `(rtt_ns, -anchor_mono_ns, original_tuple_index)`, which makes current `min` stability explicit without altering its rule. Derive the sample selected at `M0` from actual usable slots, and require its value to match the current public point projection. For its interval `[l,u)`:

```text
selected covers bracket: l <= M0 and M1 < u
competitor disjoint:     u <= M0 or l > M1
```

`selection_stable=True` iff an actual selected sample covers the whole bracket and every better-ranked slot's interval is disjoint from it. `selected_sample_index` is that slot only when the proof succeeds; otherwise it is `None`. A better sample that is usable only in the interior invalidates the proof even when both endpoints select the same older sample and report the same usable count. Fully equal duplicate samples retain the first original slot; nonidentical equal-rank samples also preserve tuple ordering.

`usable_membership_stable=True` iff every sample interval either covers the whole bracket or is disjoint. It is a separate, stronger witness for constant `samples_usable`; selected-sample stability does not imply stable membership of worse-ranked samples. A false proof flag means the named guarantee is not supplied; it is not a claim that a real-world clock/source changed. In particular, no-selected-sample brackets get `selection_stable=False` even if all their negative point observations happen to agree. Empty and invalidated snapshots preserve their actual `NO_SAMPLE`/`INVALIDATED` point reasons; stale/stepped mixtures retain existing reason order. No usable offset or entry permission is invented.

## Health and uncertainty edges

Only after actual selected-sample stability is proved, uncertainty is the monotone integer function `u(a) = original_uncertainty_ns + floor(a*p/Q)`. `uncertainty_bounds_ns` then holds inclusive `(u(M0), u(M1))`, even if a health edge is crossed. It is `None` without that proof, because an interior selected sample could have a different uncertainty. Sample age is likewise bounded by the two readings but is not constant. Offset, RTT and held-sample count are fixed; usable count is fixed only with the separate membership proof.

Use the current public point projection for both endpoints. `state_reasons_stable=True` only after selected-sample stability and exact equality of both endpoint `state` AND ordered `reasons`. This is sound because, with a fixed sample, each uncertainty/age branch moves in one direction. Comparing state alone is insufficient. No numeric age/uncertainty equality is claimed.

Preserve these current predicates exactly (`clock.py:492–528`):

| Predicate | Existing equality behavior |
| --- | --- |
| `abs(offset) >= alarm_ns` | `OFFSET_ALARM`, constant for the fixed sample |
| otherwise `abs(offset)+u >= alarm_ns` | `OFFSET_UNRESOLVED`, replaces the prior offset-near branch |
| otherwise `abs(offset) >= int(alarm_ns*degraded_fraction)` | `OFFSET_NEAR_ALARM` |
| `u >= cap_ns` | `UNCERTAINTY_TOO_LARGE`, replaces elevated |
| otherwise `u >= int(cap_ns*degraded_fraction)` | `UNCERTAINTY_ELEVATED` |
| `age >= resync_interval_s*NS_PER_S` | `RESYNC_OVERDUE` |

Keep the existing `int(integer_ns * actual_float_fraction)` threshold semantics, including rounding; do not substitute a new Decimal/Fraction policy interpretation. If an existing projection cannot represent/evaluate the original inputs, fail without a positive witness; do not clip or add limits. For an uncertainty threshold `c`, its first age is `0` if `c <= u0`; otherwise it is `ceil_div((c-u0)*Q,p)` for `p>0`, and is never reached for `p=0`. This is useful for direct one-nanosecond edge tests. The bracket must still be inside actual sample usability; a sample that becomes stale cannot retain a positive selected-sample proof merely because its uncertainty branch is monotone.

`usable_for_signing` remains exactly the existing property: an offset and uncertainty exist and `UNCERTAINTY_TOO_LARGE` is absent. It can be true with `NO_TRADE`/`OFFSET_ALARM` or `OFFSET_UNRESOLVED`. Neither it nor stable state/reasons grants ENTRY. The future BarClock ceiling conversion can change while health remains stable: retain the uncertainty bounds so the later owner can account for `ceil(u/1_000_000)` boundaries. No BarClock bridge is implemented here.

## Preserve the actual clock observation semantics

`U` is one observed host UTC value whose actual monotonic location lies somewhere in the supplied bracket if a trusted composition root performed `mono / UTC / mono` reads. The pure function cannot prove that read order or trust. Holding `U` fixed for the arithmetic does not assert that host UTC stayed constant during elapsed real time. Its corrected observation is current `U + selected.offset_ns`; do not silently replace it with `anchor_utc + elapsed_mono + offset`.

Existing estimator `estimate()` still reads monotonic and then UTC (`clock.py:767–770`). Existing `corrected_utc_ns()` and `signing_timestamp_ms()` retain their later extra UTC reads (`784`, `806`). This proposed operation neither calls nor changes them. An injected arbitrary provider is not automatically trusted, and a snapshot export is not an atomic producer publication.

## First focused proofs, not run

1. Independent integer/Fraction inequality and bounded boundary enumeration against exact intervals, for `p=0`, `0<p<Q`, `p=Q`, `p>Q`, negative numerators, empty intervals, both skew signs, age equality and one nanosecond outside. Include `p=Q, B+W` at `-1/0/1`, and negative-denominator nondivisible cases.
2. Genuine existing point projections at both ends agree with returned observations. A one-point bracket preserves current behavior, including negative-monotonic step, stale mixtures, empty and invalidated states.
3. An actual better-ranked sample appears only inside the bracket while endpoints select the same old sample: selected-sample proof must fail. Equal rank preserves original order; losing only a worse-ranked sample keeps selected proof but clears membership proof.
4. Exact below/equality/above boundaries for offset alarm/unresolved/near, uncertainty elevated/cap, resync and max age, including `p=0`, integer drift floor transitions and simultaneous reason changes. Preserve `NO_TRADE` with signing usable and cap equality with signing unusable. Stable state with changed ordered reasons must not pass.
5. Strict booleans, missing/forged originals, alias attacks, reordered bracket, and no hidden host/provider reads. Mutating a returned graph cannot mutate the input snapshot, a previous observation or a later result. No input policy normalization by filling missing fields.
6. Current host-UTC plus offset differs from anchored projection at the allowed wall-skew boundary and must remain current-host semantics. Uncertainty ceiling-millisecond edges are exposed by bounds even when state/reasons are stable.

These are proposed tests for the new bounded slice, not a claim that the current clock suite or this new operation has run. Peer source-only review independently confirmed the inequality inversion, original-slot ranking and monotone-health argument; it did not execute product calls or tests.

## Remaining owner/source obligations

This prerequisite does not bind current governing account/reconciliation/limits/working/consent/activation/guard/ceiling state. It does not implement actual producer hooks, bookwide source/root CAS, trusted final clock reads, wall-step/invalidation coordination, entry-clock authority, or a bounded immutable final observation binding before the one pointer swap. Its work is bounded by the existing at-most-64 sample count, but no hard runtime or under-lock latency budget is invented; actual policy integers are not newly bounded.

V2 still stores derived outputs rather than the original Stage A bars/decision bars/BarClock derivation association. Complete certification needs owner-held exact original derive arguments, detached association to the complete stored DerivedInputs, and the actual state/history/day/session prelude operations where consumed. Root's approved future integer conversion is corrected `T//1_000_000`, with nonnegative uncertainty milliseconds `(u_ns+999_999)//1_000_000`; no such producer bridge currently follows from this draft. The original context/record now and expiry remain unchanged, and no partial Stage B window becomes a complete publication certificate.
