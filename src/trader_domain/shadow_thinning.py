"""BT20a: the pure L0 kernel of shadow thinning, the shadow governor and the shadow caps (LE9).

"Which hypothetical shadow observations count, may shadow work run now, and how many variants
and studies may run?" The decidable parts of the learning plan's LE9 (Phase 13, BT20), with no
engine, no ledger, no table and no writer:

* ``ShadowInstance`` is the closed set SH_1..SH_5 of shadow instances (LE9 "Instances").
* ``ShadowObservation`` is one HYPOTHETICAL observation: lineage, instance, cluster, symbol, the
  trigger time on the EXCHANGE clock (milliseconds) and the net result in R. Its outcome label is
  fixed to HYPOTHETICAL and cannot be given; it has no balance, no USD and no order field, so it
  can never stand for money or for an order (LE9: "HYPOTHETICAL rows never reach a balance").
* ``thin`` keeps exactly one observation per (lineage, cluster, UTC hour of the trigger's
  exchange-clock time) and keeps every raw observation for diagnostics (LE9 "Thinning").
* ``governor_decision`` pauses shadow work when core's loop-lag p99 exceeds the threshold (LE9:
  "pauses shadow work when core's loop-lag p99 exceeds 50 ms").
* ``admit_variants`` and ``admit_studies`` are the caps "K variants and max_studies".
  ``admit_studies`` takes ``active_including_new``: the studies already running PLUS the one
  asking to start, so 6 running and a cap of 6 refuses a 7th.
* ``plan_twin_multipliers`` is SH-4: stop x {0.8, 1.2} and TP x {0.8, 1.25}, at most 4 per plan.

Records revalidate themselves (BT20b): ``ThinResult`` refuses two kept observations of one group,
a ``kept`` that is not strictly increasing and a ``raw`` that is not non-decreasing under the full
result key (the order ``thin`` gives), a kept observation that is not in ``raw`` (compared under
the full result key, so the exact ``net_r`` text counts), kept groups that differ from the raw
groups, and a kept observation that is not the minimum of its group under the thinning order.
``GovernorVerdict`` holds exact enum members and only the pairs RUN/WITHIN_LIMIT,
PAUSE/LAG_ABOVE_LIMIT and PAUSE/NOT_MEASURED.

Boundary (stated choice, pinned by the tests): ``thin`` and ``ThinResult`` check only that every
item is exactly a ``ShadowObservation``; they do NOT revalidate the observations. A record whose
``outcome`` was forged with ``object.__setattr__`` (to ``"REALISED"``, say) passes both unchanged;
only ``ShadowObservation.__post_init__`` refuses it when it is called. Revalidating every
observation is per-observation CPU work whose arm64 cost is not measured (BT20 acceptance is
"arm64 (CPU budget)"), so the BT20 shell decides whether and where observations are revalidated,
after the arm64 measurement.

CPU debt (no code change here; to be measured on arm64 before BT20 acceptance):
``ThinResult.__post_init__`` recomputes ``_result_key``, and with it ``canonical_bytes``, for every
raw observation after ``thin`` already computed both for its sort, up to ``MAX_OBSERVATIONS``
(1,000,000) per call; its order checks add one key comparison per observation on top.

The deterministic choice inside one thinning group (stated and pinned by the tests): the
observation with the EARLIEST ``trigger_exchange_ms`` is kept; equal trigger times are ordered by
the observation's canonical bytes (``trader_domain.canonical_json.canonical_bytes`` of its full
field mapping, compared as bytes), and when those are equal too by the exact text of ``net_r``
(``1.5`` before ``1.50`` in code point order). Two observations equal under all three keys are
identical in every field and in their exact text, so whichever is kept is the same value. The
same total key orders the ``kept`` and ``raw`` tuples, so any permutation of the input gives an
equal ``ThinResult``.

Clock (M13-08): nothing here reads a clock. The hour bucket is ``trigger_exchange_ms // HOUR_MS``
of the exchange-clock value the caller supplies; a value above ``MAX_EXCHANGE_MS`` (a microsecond
or nanosecond reading) is refused instead of being read as milliseconds.

Settings debt: the keys ``learn.shadow.max_variants`` (4), ``learn.shadow.max_studies`` (6) and
``learn.shadow.pause_loop_lag_ms`` (50) of the learning plan's key table are NOT registered yet,
so every threshold here is an explicit validated argument with no default; registering the keys
and passing their values is the debt of the composition slice. ``HARD_MAX_VARIANTS`` (8) is the
maximum of decision C12 ("K = 4, H key, maximum 8"), not a setting.

Unmeasured loop lag (stated choice): when the p99 is not measured (``None``) the governor takes
the safe side and returns PAUSE with the reason NOT_MEASURED; shadow work never runs on an
unknown core load.

Owner documents: .cache/learning-design/PLAN.md LE9 (lines 1272-1301), the key table (lines
734-736) and C12 (lines 209-211); .cache/p12-design/PLAN.md BT20 (lines 1280-1291).

Pure L0: imports only the standard library and ``trader_domain``; no I/O, no clock, no randomness.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from itertools import pairwise
from typing import Final

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S

HOUR_MS: Final = 3_600 * NS_PER_S // NS_PER_MS
"""Milliseconds in one UTC hour of the exchange clock (3_600_000)."""

MAX_EXCHANGE_MS: Final = 10**14
"""Bound of an exchange-clock millisecond value (year 5138), the same bound as
``paper_readiness.MAX_EXCHANGE_MS``. A microsecond or nanosecond reading of today's time is above
it and is refused instead of being read as milliseconds."""

MAX_REF_CHARS: Final = 128
"""Engineering bound, no document id: the longest lineage, cluster or symbol reference."""

MAX_OBSERVATIONS: Final = 1_000_000
"""Engineering bound, no document id: the most observations one ``thin`` call accepts."""

HARD_MAX_VARIANTS: Final = 8
"""Decision C12: K variants, "maximum 8". ``max_variants`` above it is refused."""

MAX_STUDIES_BOUND: Final = 1_000
"""Engineering bound, no document id: the largest ``max_studies`` value accepted."""

MAX_COUNT: Final = 10**12
"""Engineering bound, no document id: the largest requested or active count accepted."""

MAX_LOOP_LAG_MS: Final = 86_400_000
"""Engineering bound, no document id: a loop-lag value or pause threshold above one day is refused
as a unit error."""

MAX_PLAN_TWINS: Final = 4
"""LE9 SH-4: "at most 4 per plan"."""

PLAN_TWIN_STOP_MULTIPLIERS: Final = (Decimal("0.8"), Decimal("1.2"))
"""LE9 SH-4: the stop distance multipliers {0.8, 1.2}."""

PLAN_TWIN_TP_MULTIPLIERS: Final = (Decimal("0.8"), Decimal("1.25"))
"""LE9 SH-4: the take-profit distance multipliers {0.8, 1.25}."""

PLAN_TWIN_MULTIPLIERS: Final = tuple(
    (stop, tp) for stop in PLAN_TWIN_STOP_MULTIPLIERS for tp in PLAN_TWIN_TP_MULTIPLIERS
)
"""The four (stop, take-profit) multiplier pairs in their fixed order (stop major)."""


class ShadowInstance(StrEnum):
    """The closed set of shadow instances (LE9 "Instances")."""

    SH_1 = "SH_1"
    """The champion twin: book trades re-marked with the paper fill model, for pairing."""
    SH_2 = "SH_2"
    """Challengers on the champion's opportunity stream."""
    SH_3 = "SH_3"
    """THROTTLED and OFF lineages."""
    SH_4 = "SH_4"
    """Plan twins: stop x {0.8, 1.2}, TP x {0.8, 1.25}, at most 4 per plan, inside ParamSpec."""
    SH_5 = "SH_5"
    """Every PAPER-stage lineage on all eligible pairs, unconstrained by slots."""


class ShadowOutcome(StrEnum):
    """The only outcome label a shadow observation can carry."""

    HYPOTHETICAL = "HYPOTHETICAL"


class GovernorDecision(StrEnum):
    """May shadow work run now."""

    RUN = "RUN"
    PAUSE = "PAUSE"


class GovernorReason(StrEnum):
    """Why the governor decided as it did."""

    WITHIN_LIMIT = "WITHIN_LIMIT"
    LAG_ABOVE_LIMIT = "LAG_ABOVE_LIMIT"
    NOT_MEASURED = "NOT_MEASURED"


_GOVERNOR_REASONS: Final = {
    GovernorDecision.RUN: frozenset({GovernorReason.WITHIN_LIMIT}),
    GovernorDecision.PAUSE: frozenset(
        {GovernorReason.LAG_ABOVE_LIMIT, GovernorReason.NOT_MEASURED}
    ),
}
"""The only reasons each governor decision may carry."""


class CapDecision(StrEnum):
    """The answer of a cap."""

    ADMIT = "ADMIT"
    REFUSE = "REFUSE"


def _ref(value: object, name: str) -> None:
    if type(value) is not str or not 1 <= len(value) <= MAX_REF_CHARS:
        raise ValueError(f"{name} must be a str of 1 to {MAX_REF_CHARS} characters")
    if not (value.isascii() and value.isprintable()) or value.strip() != value or " " in value:
        raise ValueError(f"{name} must be printable ASCII without spaces")


def _int(value: object, name: str, *, low: int, high: int) -> None:
    # type() and not isinstance(): a bool is an int subclass and is refused.
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an int from {low} to {high}")


def exchange_hour(trigger_exchange_ms: int) -> int:
    """The UTC hour number of an exchange-clock millisecond value (hour 0 starts at the epoch)."""
    _int(trigger_exchange_ms, "trigger_exchange_ms", low=0, high=MAX_EXCHANGE_MS)
    return trigger_exchange_ms // HOUR_MS


@dataclass(frozen=True, slots=True)
class ShadowObservation:
    """One HYPOTHETICAL shadow observation; no balance, USD or order field (LE9)."""

    lineage_ref: str
    instance: ShadowInstance
    cluster_ref: str
    symbol: str
    trigger_exchange_ms: int
    net_r: Decimal
    outcome: ShadowOutcome = field(default=ShadowOutcome.HYPOTHETICAL, init=False)

    def __post_init__(self) -> None:
        _ref(self.lineage_ref, "lineage_ref")
        if type(self.instance) is not ShadowInstance:
            raise ValueError("instance must be a ShadowInstance")
        _ref(self.cluster_ref, "cluster_ref")
        _ref(self.symbol, "symbol")
        _int(self.trigger_exchange_ms, "trigger_exchange_ms", low=0, high=MAX_EXCHANGE_MS)
        if type(self.net_r) is not Decimal or not self.net_r.is_finite():
            raise ValueError("net_r must be a finite Decimal")
        # The constructor cannot set ``outcome`` (init=False, frozen); a record whose outcome was
        # forged with object.__setattr__ reaches this guard when it is revalidated.
        if self.outcome is not ShadowOutcome.HYPOTHETICAL:
            raise ValueError("outcome must be HYPOTHETICAL")
        try:
            canonical_bytes(self.canonical_mapping())
        except CanonicalJsonError as error:
            raise ValueError(f"net_r has no canonical form: {error}") from error

    def canonical_mapping(self) -> dict[str, object]:
        """Every field as plain DATA, for ``canonical_bytes``."""
        return {
            "cluster_ref": self.cluster_ref,
            "instance": self.instance,
            "lineage_ref": self.lineage_ref,
            "net_r": self.net_r,
            "outcome": self.outcome,
            "symbol": self.symbol,
            "trigger_exchange_ms": self.trigger_exchange_ms,
        }

    def thinning_key(self) -> tuple[str, str, int]:
        """The group of this observation: (lineage, cluster, exchange-clock UTC hour)."""
        return (self.lineage_ref, self.cluster_ref, exchange_hour(self.trigger_exchange_ms))


def _order_key(observation: ShadowObservation) -> tuple[int, bytes, str]:
    """The total order inside a group: earliest trigger, then canonical bytes, then exact text."""
    return (
        observation.trigger_exchange_ms,
        canonical_bytes(observation.canonical_mapping()),
        str(observation.net_r),
    )


def _result_key(observation: ShadowObservation) -> tuple[str, str, int, int, bytes, str]:
    return observation.thinning_key() + _order_key(observation)


def _group_minimum(
    raw_keys: set[tuple[str, str, int, int, bytes, str]],
) -> dict[tuple[str, str, int], tuple[int, bytes, str]]:
    """The smallest thinning order key of every group present in ``raw_keys``."""
    minimum: dict[tuple[str, str, int], tuple[int, bytes, str]] = {}
    for full in raw_keys:
        group, order = full[:3], full[3:]
        if group not in minimum or order < minimum[group]:
            minimum[group] = order
    return minimum


@dataclass(frozen=True, slots=True)
class ThinResult:
    """The kept observations, every raw observation, and how many were thinned out.

    A hand-built result is held to what ``thin`` gives: at most one kept observation per group,
    ``kept`` strictly increasing and ``raw`` non-decreasing under the full result key (identical
    raw observations sit side by side, as ``thin`` keeps them), the kept groups equal to the raw
    groups, every kept observation present in ``raw`` (equal under the full result key, so
    ``1.50`` does not stand for a raw ``1.5``), and each kept observation the minimum of its group
    under the thinning order.

    The observations themselves are NOT revalidated here: only their exact type is checked, so a
    record with a forged ``outcome`` passes. The BT20 shell decides on revalidation after the
    arm64 measurement (module text, "Boundary"). CPU debt: every raw observation's
    ``_result_key`` and canonical bytes are computed again here after ``thin`` computed them.
    """

    kept: tuple[ShadowObservation, ...]
    raw: tuple[ShadowObservation, ...]
    thinned_out: int

    def __post_init__(self) -> None:
        if type(self.kept) is not tuple or type(self.raw) is not tuple:
            raise ValueError("kept and raw must be tuples")
        if any(type(item) is not ShadowObservation for item in self.kept + self.raw):
            raise ValueError("kept and raw hold ShadowObservation records only")
        _int(self.thinned_out, "thinned_out", low=0, high=MAX_OBSERVATIONS)
        if self.thinned_out != len(self.raw) - len(self.kept):
            raise ValueError("thinned_out must equal len(raw) - len(kept)")
        keys = [item.thinning_key() for item in self.kept]
        kept_keys = [_result_key(item) for item in self.kept]
        if len(set(keys)) != len(keys):
            raise ValueError("kept holds more than one observation of one group")
        if any(later <= earlier for earlier, later in pairwise(kept_keys)):
            raise ValueError("kept must be strictly increasing by the result key")
        raw_ordered = [_result_key(item) for item in self.raw]
        if any(later < earlier for earlier, later in pairwise(raw_ordered)):
            raise ValueError("raw must be non-decreasing by the result key")
        raw_keys = set(raw_ordered)
        minimum = _group_minimum(raw_keys)
        if set(keys) != set(minimum):
            raise ValueError("the kept groups must equal the raw groups")
        if any(full not in raw_keys for full in kept_keys):
            raise ValueError("every kept observation must be in raw")
        if any(full[3:] != minimum[full[:3]] for full in kept_keys):
            raise ValueError("each kept observation must be the minimum of its group")


def thin(
    observations: tuple[ShadowObservation, ...] | list[ShadowObservation],
) -> ThinResult:
    """Keep one observation per (lineage, cluster, exchange-clock UTC hour); keep all raw ones.

    The kept one of each group is the first under ``(trigger_exchange_ms, canonical bytes, exact
    net_r text)``. ``kept`` and ``raw`` are both ordered by (group, that key), so the result does
    not depend on the input order.

    Each item must be exactly a ``ShadowObservation``; the observations are NOT revalidated here,
    so a record with a forged ``outcome`` is thinned like any other. The BT20 shell decides on
    revalidation after the arm64 measurement (module text, "Boundary").
    """
    if type(observations) not in {tuple, list}:
        raise ValueError("observations must be a tuple or list of ShadowObservation")
    if len(observations) > MAX_OBSERVATIONS:
        raise ValueError(f"at most {MAX_OBSERVATIONS} observations per call")
    if any(type(item) is not ShadowObservation for item in observations):
        raise ValueError("observations must be ShadowObservation records")
    raw = tuple(sorted(observations, key=_result_key))
    kept: list[ShadowObservation] = []
    previous: tuple[str, str, int] | None = None
    for item in raw:
        key = item.thinning_key()
        if key != previous:
            kept.append(item)
            previous = key
    return ThinResult(kept=tuple(kept), raw=raw, thinned_out=len(raw) - len(kept))


@dataclass(frozen=True, slots=True)
class GovernorVerdict:
    """The governor's decision and its reason.

    ``decision`` and ``reason`` are the exact enum members: a raw string such as ``"RUN"``
    compares equal to its member but is refused, never coerced. RUN carries only WITHIN_LIMIT;
    PAUSE carries only LAG_ABOVE_LIMIT or NOT_MEASURED, so a RUN/LAG_ABOVE_LIMIT is refused.
    """

    decision: GovernorDecision
    reason: GovernorReason

    def __post_init__(self) -> None:
        if type(self.decision) is not GovernorDecision:
            raise ValueError("decision must be a GovernorDecision")
        if type(self.reason) is not GovernorReason:
            raise ValueError("reason must be a GovernorReason")
        allowed = _GOVERNOR_REASONS.get(self.decision)
        if allowed is None or self.reason not in allowed:
            raise ValueError("a governor reason does not belong to its decision")


def _lag(value: object, name: str) -> None:
    if type(value) is int:
        if not 0 <= value <= MAX_LOOP_LAG_MS:
            raise ValueError(f"{name} must be from 0 to {MAX_LOOP_LAG_MS} ms")
        return
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError(f"{name} must be an int or a finite Decimal (never a float)")
    if not Decimal(0) <= value <= MAX_LOOP_LAG_MS:
        raise ValueError(f"{name} must be from 0 to {MAX_LOOP_LAG_MS} ms")


def governor_decision(
    loop_lag_p99_ms: int | Decimal | None, pause_threshold_ms: int
) -> GovernorVerdict:
    """PAUSE when the p99 is strictly above the threshold or not measured; RUN otherwise.

    A p99 exactly AT the threshold runs (the plan says "exceeds"). ``pause_threshold_ms`` is the
    value of the unregistered key ``learn.shadow.pause_loop_lag_ms`` (plan 50), passed explicitly.
    """
    _int(pause_threshold_ms, "pause_threshold_ms", low=1, high=MAX_LOOP_LAG_MS)
    if loop_lag_p99_ms is None:
        return GovernorVerdict(GovernorDecision.PAUSE, GovernorReason.NOT_MEASURED)
    _lag(loop_lag_p99_ms, "loop_lag_p99_ms")
    if loop_lag_p99_ms > pause_threshold_ms:
        return GovernorVerdict(GovernorDecision.PAUSE, GovernorReason.LAG_ABOVE_LIMIT)
    return GovernorVerdict(GovernorDecision.RUN, GovernorReason.WITHIN_LIMIT)


def admit_variants(requested: int, max_variants: int) -> CapDecision:
    """ADMIT when ``requested`` variants fit the cap ``max_variants`` (plan 4, at most 8).

    ``max_variants`` is the value of the unregistered key ``learn.shadow.max_variants``.
    """
    _int(max_variants, "max_variants", low=1, high=HARD_MAX_VARIANTS)
    _int(requested, "requested", low=0, high=MAX_COUNT)
    return CapDecision.ADMIT if requested <= max_variants else CapDecision.REFUSE


def admit_studies(active_including_new: int, max_studies: int) -> CapDecision:
    """ADMIT when the studies running PLUS the one asking to start fit ``max_studies``.

    ``active_including_new`` already counts the new study: a caller with 6 studies running passes
    7, and a cap of 6 refuses it. Passing the count already running would admit one study too
    many. ``max_studies`` is the value of the unregistered key ``learn.shadow.max_studies``
    (plan 6).
    """
    _int(max_studies, "max_studies", low=1, high=MAX_STUDIES_BOUND)
    _int(active_including_new, "active_including_new", low=0, high=MAX_COUNT)
    return CapDecision.ADMIT if active_including_new <= max_studies else CapDecision.REFUSE


def plan_twin_multipliers(count: int) -> tuple[tuple[Decimal, Decimal], ...]:
    """The first ``count`` SH-4 (stop, take-profit) multiplier pairs; more than 4 is refused."""
    _int(count, "count", low=0, high=MAX_PLAN_TWINS)
    return PLAN_TWIN_MULTIPLIERS[:count]
