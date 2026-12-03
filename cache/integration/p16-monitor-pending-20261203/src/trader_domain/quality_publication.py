"""Structural association of one legacy Phase 3 quality pass (L0).

This retains actual originals, not a frozen raw-facts evaluation or producer
authentication. The later host observation cannot date the earlier monotonic
judgment in exchange-corrected UTC. No association here grants ENTRY authority.

Validate once (user decision SIMPLIFY-SELF-TAMPER-FENCES-20261119, coordinator
decision OQ1): every value here is frozen and checked its own fields when it was
built. A container checks the exact types of its own fields and its own invariants
once, at its construction; it never copies, rebuilds or re-derives a nested value,
and each copy_* hop returns the same frozen value after an exact type check.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from typing import Final

from trader_domain.clock import NS_PER_MS, OffsetEstimate
from trader_domain.clock_plan import ClockDependency, CompiledClockPlan, check_clock_plan
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import (
    MAX_LAG_SAMPLES,
    Admission,
    BookFacts,
    BookPolicy,
    ConnectionFacts,
    GlobalVerdict,
    InputKind,
    InputVerdict,
    LinkPhase,
    QualityPolicy,
    RestProof,
    SymbolRequirements,
    SymbolVerdict,
)
from trader_domain.order_book import BookState

_PAIR_LENGTH: Final = 2
_NATIVE_ACTIVITY_ARITY: Final = 3


def _native[T](value: object, kind: type[T]) -> T:
    if type(value) is not kind:
        raise TypeError(f"an exact {kind.__name__} is required")
    return value


def _optional[T](value: object, check: Callable[[object], T]) -> T | None:
    return None if value is None else check(value)


def _items[T](value: object, kind: type[T]) -> tuple[T, ...]:
    """An exact tuple of exact items: the same tuple, never a copy."""
    values: tuple[T, ...] = _native(value, tuple)
    if not all(type(item) is kind for item in values):
        raise TypeError(f"an exact {kind.__name__} is required")
    return values


def _int(value: object) -> int:
    return _native(value, int)


def _snapshot(value: object) -> SymbolSnapshot:
    """The frozen snapshot itself after an exact type check, never a rebuilt copy."""
    # SHIM-UNTIL-S17: admin/ctl/market_source.py (_nq_symbols, slice S05) imports this name.
    return _native(value, SymbolSnapshot)


def copy_symbol_verdict(value: object) -> SymbolVerdict:
    """The frozen verdict itself after an exact type check; its as-of and since times stay."""
    return _native(value, SymbolVerdict)


def copy_global_verdict(value: object) -> GlobalVerdict:
    """The frozen global verdict itself after an exact type check, without a clock."""
    return _native(value, GlobalVerdict)


@dataclass(frozen=True, slots=True, kw_only=True)
class LegacyQualityTime:
    """Distinct original readings; corrected UTC of the earlier judgment is unknown."""

    evaluation_mono_ns: int
    later_host_utc_ns: int
    estimate: OffsetEstimate | None
    exchange_now_ms: int | None
    present_ms: int

    def __post_init__(self) -> None:
        """Keep the actual legacy split floors; never infer historical UTC."""
        _int(self.evaluation_mono_ns)
        host = _int(self.later_host_utc_ns) // NS_PER_MS
        estimate = _optional(self.estimate, lambda item: _native(item, OffsetEstimate))
        exchange = _optional(self.exchange_now_ms, _int)
        _int(self.present_ms)
        offset = None if estimate is None or not estimate.usable_for_signing else estimate.offset_ns
        expected = None if offset is None else host + offset // NS_PER_MS
        if exchange != expected or self.present_ms != (host if expected is None else expected):
            raise ValueError("legacy time values disagree with their original operands")

    @property
    def judgment_utc_ns(self) -> None:
        """No later/current reading can recover the earlier judgment's corrected UTC."""
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class QualityPassRow:
    """One actual work row, including excluded rows omitted from legacy storage."""

    snapshot: SymbolSnapshot
    admission: Admission
    requirements: SymbolRequirements
    inputs: tuple[InputVerdict, ...]
    provisional: SymbolVerdict
    final: SymbolVerdict

    def __post_init__(self) -> None:
        """Check this row's own field types once; nested values checked themselves."""
        _native(self.snapshot, SymbolSnapshot)
        _native(self.admission, Admission)
        _native(self.requirements, SymbolRequirements)
        _items(self.inputs, InputVerdict)
        _native(self.provisional, SymbolVerdict)
        _native(self.final, SymbolVerdict)


def _same_evaluation(rows: tuple[QualityPassRow, ...], now: int) -> bool:
    return all(row.provisional.as_of_mono_ns == now == row.final.as_of_mono_ns for row in rows)


@dataclass(frozen=True, slots=True, kw_only=True)
class QualityPassPublication:
    """Full structural pass association; public construction is not producer authority."""

    time: LegacyQualityTime
    rows: tuple[QualityPassRow, ...]
    global_verdict: GlobalVerdict

    def __post_init__(self) -> None:
        """Check own field types and the pass invariants once; never re-derive a verdict."""
        time = _native(self.time, LegacyQualityTime)
        rows = _items(self.rows, QualityPassRow)
        global_verdict = _native(self.global_verdict, GlobalVerdict)
        now = time.evaluation_mono_ns
        if global_verdict.as_of_mono_ns != now:
            raise ValueError("the global judgment has another original time")
        expected_clock = None if time.estimate is None else time.estimate.state
        if global_verdict.clock_state is not expected_clock:
            raise ValueError("the global clock state differs from the retained estimate")
        symbols = [row.snapshot.record.symbol for row in rows]
        if len(set(symbols)) != len(symbols):
            raise ValueError("a producing instrument repeats")
        if not _same_evaluation(rows, now):
            raise ValueError("a symbol judgment has another original time")


def copy_quality_pass(value: object) -> QualityPassPublication:
    """The frozen pass itself after an exact type check; nothing is copied or re-derived."""
    return _native(value, QualityPassPublication)


class QualityPublicationStatus(StrEnum):
    """The private writer's structural association outcome, not permission."""

    ASSOCIATED = "ASSOCIATED"
    INVALIDATED_DURING_PASS = "INVALIDATED_DURING_PASS"  # noqa: S105 - public outcome, not a credential


# Native producer-only factual values. None of these values supplies source authority.
class NativeQualityUnavailableError(RuntimeError):
    """The original native producer cannot establish this bounded pass."""


@dataclass(frozen=True, slots=True)
class _NativeTrack:
    effective: InputVerdict | None
    last_ns: int
    pending_since_ns: int | None
    clearing_since_ns: int | None
    clearing_worst: InputVerdict | None
    long_clear: bool
    transitions: int


@dataclass(frozen=True, slots=True)
class _NativeQualityHistory:
    tracks: tuple[tuple[str, InputKind, _NativeTrack], ...] = ()
    seen: tuple[tuple[str, InputKind], ...] = ()
    backward_steps: int = 0
    resume_epoch: int = 0
    resume_since_ns: int | None = None
    symbols: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """A repeated track or seen pair would silently collapse when restored into a map."""
        keys = tuple((subject, kind) for subject, kind, _track in self.tracks)
        if len(set(keys)) != len(keys) or len(set(self.seen)) != len(self.seen):
            raise ValueError("native history repeats")


def _copy_native_history(value: object) -> _NativeQualityHistory:
    """The frozen history itself after an exact type check; it checked its keys when built."""
    return _native(value, _NativeQualityHistory)


@dataclass(frozen=True, slots=True)
class _NativeWindow:
    span_ns: int
    maximum: int
    samples: tuple[tuple[int, float], ...]


@dataclass(frozen=True, slots=True)
class _NativeSymbolRaw:
    snapshot: SymbolSnapshot
    top_link: str
    mark_link: str
    depth_link: str | None
    book: BookFacts | None
    resync_times: tuple[int, ...]
    tracked_since_ns: int | None
    activity: tuple[int, float, int | None]
    proofs: tuple[RestProof, ...]
    listing_fetched_mono_ns: int | None


@dataclass(frozen=True, slots=True)
class _NativeQualityRaw:
    policy: QualityPolicy
    book_policy: BookPolicy
    symbols: tuple[_NativeSymbolRaw, ...]
    watched: tuple[str, ...]
    connections: tuple[tuple[str, ConnectionFacts], ...]
    listing_max_age_ns: int
    lag_window: _NativeWindow
    lag_baseline_ns: int
    lag_baseline_points: tuple[tuple[int, float], ...]
    lag_uncertainty_ms: float | None
    loop_window: _NativeWindow
    rtt: tuple[tuple[str, tuple[tuple[int, float], ...]], ...]
    reconnects: tuple[int, ...]
    store_epoch: int
    streaming: bool
    proof_success: tuple[tuple[ContractVenue, int | None], ...]
    book_states: tuple[BookState, ...]
    asked: tuple[tuple[ContractVenue, int], ...]

    def __post_init__(self) -> None:
        _validate_native_quality_raw(self)


@dataclass(frozen=True, slots=True)
class NativeQualityTime:
    """An original observation association, never exact UTC at evaluation M1."""

    plan: CompiledClockPlan
    observation_utc_ns: int
    uncertainty_before_ns: int
    uncertainty_after_ns: int

    def __post_init__(self) -> None:
        plan = _native(self.plan, CompiledClockPlan)
        if plan.dependency is not ClockDependency.SELECTED_BRANCH_AND_USABLE_SET:
            raise ValueError("native quality retains the original usable set")
        matched = check_clock_plan(plan, reading=plan.reference)
        if type(matched) is not tuple or matched[:3] != (
            self.observation_utc_ns,
            self.uncertainty_before_ns,
            self.uncertainty_after_ns,
        ):
            raise ValueError("native quality original observation disagrees")
        for item in (
            self.observation_utc_ns,
            self.uncertainty_before_ns,
            self.uncertainty_after_ns,
        ):
            _int(item)

    @property
    def evaluation_mono_ns(self) -> int:
        return _native(self.plan, CompiledClockPlan).reference.monotonic_after_ns

    @property
    def estimate(self) -> OffsetEstimate:
        plan = _native(self.plan, CompiledClockPlan)
        ref = plan.reference
        return plan.source_snapshot.project_bracket(
            host_utc_ns=ref.host_utc_ns,
            monotonic_before_ns=ref.monotonic_before_ns,
            monotonic_after_ns=ref.monotonic_after_ns,
        ).after.estimate


@dataclass(frozen=True, slots=True)
class NativeQualityPassPublication:
    """Factual native pass; construction is not publication authority."""

    time: NativeQualityTime
    rows: tuple[QualityPassRow, ...]
    global_verdict: GlobalVerdict

    def __post_init__(self) -> None:
        """Check own field types and the pass invariants once; never re-derive a verdict."""
        time = _native(self.time, NativeQualityTime)
        rows = _items(self.rows, QualityPassRow)
        global_verdict = _native(self.global_verdict, GlobalVerdict)
        now = time.evaluation_mono_ns
        if (
            global_verdict.as_of_mono_ns != now
            or global_verdict.clock_state is not time.estimate.state
            or not _same_evaluation(rows, now)
        ):
            raise ValueError("native quality original evaluation differs")
        keys = tuple((item.snapshot.record.venue, item.snapshot.record.symbol) for item in rows)
        if len(set(keys)) != len(keys):
            raise ValueError("native quality instrument repeats")


def copy_native_quality_pass(value: object) -> NativeQualityPassPublication:
    """The frozen native pass itself after an exact type check; its plan is not recompiled."""
    return _native(value, NativeQualityPassPublication)


def _native_quality_number(value: object) -> float:
    number = _native(value, float)
    if not isfinite(number):
        raise ValueError("native quality sample is not finite")
    return number


def _native_quality_stamp(value: object) -> int:
    number = _int(value)
    if number < 0:
        raise ValueError("native quality timestamp/counter is negative")
    return number


def _native_quality_samples(value: object) -> tuple[tuple[int, float], ...]:
    result = []
    for pair in _native(value, tuple):
        if type(pair) is not tuple or len(pair) != _PAIR_LENGTH:
            raise ValueError("native quality sample shape")
        result.append((_native_quality_stamp(pair[0]), _native_quality_number(pair[1])))
    return tuple(result)


def _native_quality_activity(value: object) -> None:
    activity = _native(value, tuple)
    if len(activity) != _NATIVE_ACTIVITY_ARITY:
        raise ValueError("native quality activity shape")
    if _native_quality_stamp(activity[0]) == 0:
        raise ValueError("native quality activity span is zero")
    _native_quality_number(activity[1])
    _optional(activity[2], _native_quality_stamp)


def _native_quality_symbol(value: object) -> None:
    item = _native(value, _NativeSymbolRaw)
    _native(item.snapshot, SymbolSnapshot)
    _native(item.top_link, str)
    _native(item.mark_link, str)
    _optional(item.depth_link, lambda data: _native(data, str))
    _optional(item.tracked_since_ns, _native_quality_stamp)
    _optional(item.listing_fetched_mono_ns, _native_quality_stamp)
    _native_quality_activity(item.activity)
    for stamp in _native(item.resync_times, tuple):
        _native_quality_stamp(stamp)
    for proof in _native(item.proofs, tuple):
        _native(proof, RestProof)
        _native_quality_stamp(proof.verified_at_mono_ns)
        _native_quality_stamp(proof.rest_update_id)
        _native(proof.top_matches, bool)
    if item.book is not None:
        book = _native(item.book, BookFacts)
        _native(book.state, BookState)
        _optional(book.last_verified_mono_ns, _native_quality_stamp)
        _native_quality_stamp(book.top_mismatch_streak)
        _native_quality_stamp(book.resyncs_in_window)


def _native_quality_windows(value: _NativeQualityRaw) -> None:
    for window in (value.lag_window, value.loop_window):
        _native(window, _NativeWindow)
        _native_quality_stamp(window.span_ns)
        _native_quality_stamp(window.maximum)
        if window.span_ns <= 0 or not 0 < window.maximum <= MAX_LAG_SAMPLES:
            raise ValueError("native quality window bound")
        if len(_native_quality_samples(window.samples)) > window.maximum:
            raise ValueError("native quality sample bound")
    _native_quality_stamp(value.lag_baseline_ns)
    _native_quality_samples(value.lag_baseline_points)
    if value.lag_uncertainty_ms is not None:
        _native_quality_number(value.lag_uncertainty_ms)
    for pair in _native(value.rtt, tuple):
        if type(pair) is not tuple or len(pair) != _PAIR_LENGTH:
            raise ValueError("native quality RTT shape")
        _native(pair[0], str)
        _native_quality_samples(pair[1])


def _native_quality_controls(value: _NativeQualityRaw) -> None:
    for pair in _native(value.connections, tuple):
        if type(pair) is not tuple or len(pair) != _PAIR_LENGTH:
            raise ValueError("native quality connection shape")
        _native(pair[0], str)
        facts = _native(pair[1], ConnectionFacts)
        _native(facts.phase, LinkPhase)
        _native(facts.ever_live, bool)
        _optional(facts.last_frame_mono_ns, _native_quality_stamp)
        _optional(facts.acked_mono_ns, _native_quality_stamp)
    for pair in _native(value.proof_success, tuple):
        if type(pair) is not tuple or len(pair) != _PAIR_LENGTH:
            raise ValueError("native quality proof-success shape")
        _native(pair[0], ContractVenue)
        _optional(pair[1], _native_quality_stamp)
    for state in _native(value.book_states, tuple):
        _native(state, BookState)
    for pair in _native(value.asked, tuple):
        if type(pair) is not tuple or len(pair) != _PAIR_LENGTH:
            raise ValueError("native quality asked shape")
        _native(pair[0], ContractVenue)
        _native_quality_stamp(pair[1])


def _validate_native_quality_raw(value: _NativeQualityRaw) -> None:
    _native(value.policy, QualityPolicy)
    _native(value.book_policy, BookPolicy)
    _native_quality_stamp(value.listing_max_age_ns)
    _native_quality_stamp(value.store_epoch)
    _native(value.streaming, bool)
    _native_quality_windows(value)
    _native_quality_controls(value)
    for item in _native(value.symbols, tuple):
        _native_quality_symbol(item)
    for name in _native(value.watched, tuple):
        _native(name, str)
    for stamp in _native(value.reconnects, tuple):
        _native_quality_stamp(stamp)
