"""Detached structural association of one legacy Phase 3 quality pass (L0).

This retains actual originals, not a frozen raw-facts evaluation or producer
authentication. The later host observation cannot date the earlier monotonic
judgment in exchange-corrected UTC. No association here grants ENTRY authority.
"""

from collections.abc import Callable
from dataclasses import dataclass, fields, is_dataclass
from decimal import Decimal
from enum import StrEnum
from math import isfinite
from operator import attrgetter, is_
from typing import Final

from trader_domain.clock import NS_PER_MS, ClockOffsetState, OffsetEstimate, OffsetReason
from trader_domain.clock_plan import (
    ClockDependency,
    CompiledClockPlan,
    check_clock_plan,
    compile_clock_plan,
)
from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    SessionGroup,
)
from trader_domain.market_models import (
    BookTop,
    DataSource,
    MarkPriceTick,
    SessionState,
    SessionType,
    SymbolSnapshot,
)
from trader_domain.market_quality import (
    MAX_LAG_SAMPLES,
    Admission,
    BookFacts,
    BookPolicy,
    ConnectionFacts,
    ConnectionVerdict,
    DataState,
    GlobalState,
    GlobalVerdict,
    InputKind,
    InputVerdict,
    LinkPhase,
    NoTradeCode,
    QualityPolicy,
    Reason,
    RestProof,
    SymbolRequirements,
    SymbolVerdict,
    VerdictStatus,
    aggregate_global,
    aggregate_symbol,
)
from trader_domain.order_book import BookState

_PAIR_LENGTH: Final = 2
_NATIVE_ACTIVITY_ARITY: Final = 3


def _native[T](value: object, kind: type[T]) -> T:
    if type(value) is not kind:
        raise TypeError(f"an exact {kind.__name__} is required")
    return value


def _original[T](value: object, kind: type[T]) -> T:
    copied = _native(value, kind)
    if not is_dataclass(copied) or isinstance(copied, type):
        raise TypeError("an original dataclass instance is required")
    try:
        for field in fields(copied):
            getattr(copied, field.name)
    except AttributeError as exc:
        raise ValueError("an original dataclass field is missing") from exc
    return copied


def _optional[T](value: object, copy: Callable[[object], T]) -> T | None:
    return None if value is None else copy(value)


def _tuple[T](value: object, copy: Callable[[object], T]) -> tuple[T, ...]:
    values = _native(value, tuple)
    return tuple(copy(item) for item in values)


def _int(value: object) -> int:
    return _native(value, int)


def _same_scalar(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if type(left) is Decimal and type(right) is Decimal:
        # The exact text is the same exact identity as as_tuple() (sign, digits, exponent;
        # NaN payloads and signs included) at C level, without building digit tuples.
        return str(left) == str(right)
    return bool(left == right)


def _record(value: object) -> ContractRecord:
    original = _native(value, ContractRecord)
    raw = vars(original)
    if (
        any(type(key) is not str for key in raw)
        or set(raw) != set(ContractRecord.model_fields)
        or original.__pydantic_extra__ is not None
        or original.__pydantic_private__ is not None
    ):
        raise ValueError("a record requires all original declared fields and no extras")
    for name in (
        "symbol",
        "pair",
        "contract_type_raw",
        "status_raw",
        "underlying_raw",
        "base_asset",
        "quote_asset",
        "margin_asset",
    ):
        _native(raw[name], str)
    _native(raw["venue"], ContractVenue)
    for name in ("tick_size", "step_size", "min_price", "max_price"):
        _native(raw[name], Decimal)
    for name in (
        "contract_size",
        "percent_price_up",
        "percent_price_down",
        "min_notional",
        "contract_value",
    ):
        _optional(raw[name], lambda item: _native(item, Decimal))
    for name in ("delivery_ms", "onboard_ms"):
        _optional(raw[name], _int)
    # Validate native declared values only AFTER their original shapes are known.
    # This also preserves Decimal coefficients/exponents without a wire roundtrip.
    copied = ContractRecord.model_validate(dict(raw), strict=True)
    if not all(_same_scalar(raw[name], getattr(copied, name)) for name in raw):
        raise ValueError("record reconstruction changed an original field")
    return copied


def _top(value: object) -> BookTop:
    row = _original(value, BookTop)
    return BookTop(
        symbol=_native(row.symbol, str),
        bid=_native(row.bid, Decimal),
        bid_qty=_native(row.bid_qty, Decimal),
        ask=_native(row.ask, Decimal),
        ask_qty=_native(row.ask_qty, Decimal),
        update_id=_int(row.update_id),
        event_ms=_int(row.event_ms),
        tx_ms=_int(row.tx_ms),
        source=_native(row.source, DataSource),
        venue_tag=_optional(row.venue_tag, _int),
    )


def _mark(value: object) -> MarkPriceTick:
    row = _original(value, MarkPriceTick)
    return MarkPriceTick(
        symbol=_native(row.symbol, str),
        mark=_native(row.mark, Decimal),
        index=_native(row.index, Decimal),
        next_funding_ms=_int(row.next_funding_ms),
        event_ms=_int(row.event_ms),
        source=_native(row.source, DataSource),
        estimated_settle=_optional(row.estimated_settle, lambda item: _native(item, Decimal)),
        funding_rate=_optional(row.funding_rate, lambda item: _native(item, Decimal)),
        venue_tag=_optional(row.venue_tag, _int),
    )


def _session(value: object) -> SessionState:
    row = _original(value, SessionState)
    return SessionState(
        group=_native(row.group, SessionGroup),
        session_type=_native(row.session_type, SessionType),
        start_ms=_int(row.start_ms),
        end_ms=_int(row.end_ms),
        event_ms=_optional(row.event_ms, _int),
    )


def _snapshot(value: object) -> SymbolSnapshot:
    row = _original(value, SymbolSnapshot)
    return SymbolSnapshot(
        record=_record(row.record),
        top=_optional(row.top, _top),
        top_received_mono_ns=_optional(row.top_received_mono_ns, _int),
        top_throttled=_native(row.top_throttled, bool),
        mark=_optional(row.mark, _mark),
        mark_received_mono_ns=_optional(row.mark_received_mono_ns, _int),
        session=_optional(row.session, _session),
        session_received_mono_ns=_optional(row.session_received_mono_ns, _int),
        book_state=_native(row.book_state, BookState),
        book_last_update_id=_optional(row.book_last_update_id, _int),
    )


def _evidence(value: object) -> tuple[tuple[str, int], ...]:
    result: list[tuple[str, int]] = []
    for item in _native(value, tuple):
        pair = _native(item, tuple)
        if len(pair) != _PAIR_LENGTH:
            raise ValueError("evidence requires name/value pairs")
        result.append((_native(pair[0], str), _int(pair[1])))
    return tuple(result)


def _input(value: object) -> InputVerdict:
    row = _original(value, InputVerdict)
    return InputVerdict(
        kind=_native(row.kind, InputKind),
        state=_native(row.state, DataState),
        status=_native(row.status, VerdictStatus),
        reasons=_tuple(row.reasons, lambda item: _native(item, Reason)),
        since_mono_ns=_optional(row.since_mono_ns, _int),
        evidence=_evidence(row.evidence),
        enter_hold_ms=_int(row.enter_hold_ms),
    )


# One copied row input, remembered for the verdicts of the SAME row construction only: the
# source object, the identities of its fields read before the copy, and that copy.
type _HeldInput = tuple[object, tuple[object, ...], InputVerdict]

_INPUT_FIELDS: Final = attrgetter(*(field.name for field in fields(InputVerdict)))


def _input_witness(value: object) -> tuple[object, ...] | None:
    """The identities of an exact original input's fields, or None (never a copy)."""
    if type(value) is not InputVerdict:
        return None
    try:
        witness: tuple[object, ...] = _INPUT_FIELDS(value)
    except AttributeError:
        return None
    return witness


def _held_input(value: object, held: list[_HeldInput]) -> InputVerdict:
    """The original ``_input`` copy, remembered with a witness read BEFORE it reads."""
    witness = _input_witness(value)
    copied = _input(value)
    if witness is not None:
        held.append((value, witness, copied))
    return copied


def _reused_input(value: object, held: tuple[_HeldInput, ...] | list[_HeldInput]) -> InputVerdict:
    """The held copy of this SAME source while its fields are still the witnessed ones.

    Anything else (another object, a changed field, an unreadable source) takes the original
    ``_input`` copy with its original first error.
    """
    for source, witness, copied in held:
        if source is value:
            current = _input_witness(value)
            if (
                current is not None
                and len(current) == len(witness)
                and all(map(is_, current, witness))
            ):
                return copied
            break
    return _input(value)


def copy_symbol_verdict(value: object) -> SymbolVerdict:
    """Detach a strict original, preserving as-of and condition-start times."""
    return _symbol_verdict(value, ())


def _symbol_verdict(
    value: object, held: tuple[_HeldInput, ...] | list[_HeldInput]
) -> SymbolVerdict:
    """``copy_symbol_verdict``, taking an input copy of this row's own ``held`` inputs only."""
    row = _original(value, SymbolVerdict)
    return SymbolVerdict(
        symbol=_native(row.symbol, str),
        family=_native(row.family, ContractFamily),
        session_group=_native(row.session_group, SessionGroup),
        state=_native(row.state, DataState),
        own_state=_native(row.own_state, DataState),
        excluded=_native(row.excluded, bool),
        provisional=_native(row.provisional, bool),
        inputs=_tuple(row.inputs, lambda item: _reused_input(item, held)),
        reasons=_tuple(row.reasons, lambda item: _native(item, Reason)),
        gate_open=_native(row.gate_open, bool),
        ntc_codes=_tuple(row.ntc_codes, lambda item: _native(item, NoTradeCode)),
        as_of_mono_ns=_int(row.as_of_mono_ns),
        book_judged=_native(row.book_judged, bool),
    )


def _connection(value: object) -> ConnectionVerdict:
    row = _original(value, ConnectionVerdict)
    return ConnectionVerdict(
        connection_id=_native(row.connection_id, str), verdict=_input(row.verdict)
    )


def copy_global_verdict(value: object) -> GlobalVerdict:
    """Detach all global and nested connection/input values without a clock."""
    row = _original(value, GlobalVerdict)
    return GlobalVerdict(
        state=_native(row.state, GlobalState),
        reasons=_tuple(row.reasons, lambda item: _native(item, Reason)),
        ntc_codes=_tuple(row.ntc_codes, lambda item: _native(item, NoTradeCode)),
        inputs=_tuple(row.inputs, _input),
        connections=_tuple(row.connections, _connection),
        clock_state=_optional(row.clock_state, lambda item: _native(item, ClockOffsetState)),
        rest_state=_native(row.rest_state, VerdictStatus),
        symbol_floor=_native(row.symbol_floor, DataState),
        floor_reasons=_tuple(row.floor_reasons, lambda item: _native(item, Reason)),
        as_of_mono_ns=_int(row.as_of_mono_ns),
    )


def _estimate(value: object) -> OffsetEstimate:
    row = _original(value, OffsetEstimate)
    return OffsetEstimate(
        state=_native(row.state, ClockOffsetState),
        reasons=_tuple(row.reasons, lambda item: _native(item, OffsetReason)),
        offset_ns=_optional(row.offset_ns, _int),
        uncertainty_ns=_optional(row.uncertainty_ns, _int),
        rtt_ns=_optional(row.rtt_ns, _int),
        sample_age_ns=_optional(row.sample_age_ns, _int),
        samples_usable=_int(row.samples_usable),
        samples_held=_int(row.samples_held),
    )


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
        estimate = _optional(self.estimate, _estimate)
        exchange = _optional(self.exchange_now_ms, _int)
        _int(self.present_ms)
        offset = None if estimate is None or not estimate.usable_for_signing else estimate.offset_ns
        expected = None if offset is None else host + offset // NS_PER_MS
        if exchange != expected or self.present_ms != (host if expected is None else expected):
            raise ValueError("legacy time values disagree with their original operands")
        object.__setattr__(self, "estimate", estimate)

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
        """Validate originals before any existing constructor can fill a default."""
        requirements = _original(self.requirements, SymbolRequirements)
        object.__setattr__(self, "snapshot", _snapshot(self.snapshot))
        _native(self.admission, Admission)
        object.__setattr__(
            self,
            "requirements",
            SymbolRequirements(
                book=_native(requirements.book, bool),
                candles=_native(requirements.candles, bool),
            ),
        )
        # The two verdicts usually carry the very same input objects as the row: each copy of
        # this call is reused for them only while that SAME source still has the witnessed
        # fields. The memo lives only for this call (repair 4b, Q1).
        held: list[_HeldInput] = []
        object.__setattr__(
            self, "inputs", _tuple(self.inputs, lambda item: _held_input(item, held))
        )
        object.__setattr__(self, "provisional", _symbol_verdict(self.provisional, held))
        object.__setattr__(self, "final", _symbol_verdict(self.final, held))


def _row(value: object) -> QualityPassRow:
    row = _original(value, QualityPassRow)
    return QualityPassRow(
        snapshot=row.snapshot,
        admission=row.admission,
        requirements=row.requirements,
        inputs=row.inputs,
        provisional=row.provisional,
        final=row.final,
    )


def _time(value: object) -> LegacyQualityTime:
    row = _original(value, LegacyQualityTime)
    return LegacyQualityTime(
        evaluation_mono_ns=row.evaluation_mono_ns,
        later_host_utc_ns=row.later_host_utc_ns,
        estimate=row.estimate,
        exchange_now_ms=row.exchange_now_ms,
        present_ms=row.present_ms,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class QualityPassPublication:
    """Full structural pass association; public construction is not producer authority."""

    time: LegacyQualityTime
    rows: tuple[QualityPassRow, ...]
    global_verdict: GlobalVerdict

    def __post_init__(self) -> None:
        """Rebuild only actual aggregation, never raw facts or hysteresis."""
        time = _time(self.time)
        rows = _tuple(self.rows, _row)
        global_verdict = copy_global_verdict(self.global_verdict)
        now = time.evaluation_mono_ns
        if global_verdict.as_of_mono_ns != now:
            raise ValueError("the global judgment has another original time")
        expected_clock = None if time.estimate is None else time.estimate.state
        if global_verdict.clock_state is not expected_clock:
            raise ValueError("the global clock state differs from the retained estimate")
        if (
            aggregate_global(
                global_verdict.inputs, global_verdict.connections, global_verdict.clock_state, now
            )
            != global_verdict
        ):
            raise ValueError("the global aggregate differs from its retained inputs")
        symbols = [row.snapshot.record.symbol for row in rows]
        keys = [(row.snapshot.record.venue, row.snapshot.record.symbol) for row in rows]
        if len(set(symbols)) != len(symbols) or len(set(keys)) != len(keys):
            raise ValueError("a producing instrument repeats")
        for row in rows:
            record = row.snapshot.record
            if row.provisional.as_of_mono_ns != now or row.final.as_of_mono_ns != now:
                raise ValueError("a symbol judgment has another original time")
            if (
                aggregate_symbol(record, row.admission, row.inputs, row.requirements, None, now)
                != row.provisional
                or aggregate_symbol(
                    record, row.admission, row.inputs, row.requirements, global_verdict, now
                )
                != row.final
            ):
                raise ValueError("a symbol aggregate differs from its retained operands")
        object.__setattr__(self, "time", time)
        object.__setattr__(self, "rows", rows)
        object.__setattr__(self, "global_verdict", global_verdict)


def copy_quality_pass(value: object) -> QualityPassPublication:
    """Return a fresh validated graph, not an alias to private/source objects."""
    row = _original(value, QualityPassPublication)
    return QualityPassPublication(time=row.time, rows=row.rows, global_verdict=row.global_verdict)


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


def _copy_native_history(value: object) -> _NativeQualityHistory:
    row = _original(value, _NativeQualityHistory)
    tracks = []
    for item in _native(row.tracks, tuple):
        if type(item) is not tuple or len(item) != _NATIVE_ACTIVITY_ARITY:
            raise ValueError("native history track shape")
        subject, kind, original = item
        track = _original(original, _NativeTrack)
        tracks.append(
            (
                _native(subject, str),
                _native(kind, InputKind),
                _NativeTrack(
                    _optional(track.effective, _input),
                    _int(track.last_ns),
                    _optional(track.pending_since_ns, _int),
                    _optional(track.clearing_since_ns, _int),
                    _optional(track.clearing_worst, _input),
                    _native(track.long_clear, bool),
                    _int(track.transitions),
                ),
            )
        )
    seen_rows = []
    for pair in _native(row.seen, tuple):
        if type(pair) is not tuple or len(pair) != _PAIR_LENGTH:
            raise ValueError("native history seen shape")
        seen_rows.append((_native(pair[0], str), _native(pair[1], InputKind)))
    seen = tuple(seen_rows)
    keys = tuple((subject, kind) for subject, kind, _track in tracks)
    if len(set(keys)) != len(keys) or len(set(seen)) != len(seen):
        raise ValueError("native history repeats")
    return _NativeQualityHistory(
        tuple(tracks),
        seen,
        _int(row.backward_steps),
        _int(row.resume_epoch),
        _optional(row.resume_since_ns, _int),
        _tuple(row.symbols, lambda item: _native(item, str)),
    )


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
    """Detached factual native pass; construction is not publication authority."""

    time: NativeQualityTime
    rows: tuple[QualityPassRow, ...]
    global_verdict: GlobalVerdict

    def __post_init__(self) -> None:
        time = _original(self.time, NativeQualityTime)
        time.__post_init__()
        rows = _tuple(self.rows, _row)
        global_verdict = copy_global_verdict(self.global_verdict)
        now = time.evaluation_mono_ns
        if (
            global_verdict.as_of_mono_ns != now
            or global_verdict.clock_state is not time.estimate.state
        ):
            raise ValueError("native quality original evaluation differs")
        if (
            aggregate_global(
                global_verdict.inputs, global_verdict.connections, global_verdict.clock_state, now
            )
            != global_verdict
        ):
            raise ValueError("native global aggregate differs")
        keys = tuple((item.snapshot.record.venue, item.snapshot.record.symbol) for item in rows)
        if len(set(keys)) != len(keys):
            raise ValueError("native quality instrument repeats")
        for item in rows:
            if (
                aggregate_symbol(
                    item.snapshot.record, item.admission, item.inputs, item.requirements, None, now
                )
                != item.provisional
                or aggregate_symbol(
                    item.snapshot.record,
                    item.admission,
                    item.inputs,
                    item.requirements,
                    global_verdict,
                    now,
                )
                != item.final
            ):
                raise ValueError("native quality aggregate differs")
        object.__setattr__(self, "rows", rows)
        object.__setattr__(self, "global_verdict", global_verdict)


def copy_native_quality_pass(value: object) -> NativeQualityPassPublication:
    row = _original(value, NativeQualityPassPublication)
    time = _original(row.time, NativeQualityTime)
    original = _native(time.plan, CompiledClockPlan)
    plan = compile_clock_plan(
        original.source_snapshot, reference=original.reference, dependency=original.dependency
    )
    return NativeQualityPassPublication(
        NativeQualityTime(
            plan, time.observation_utc_ns, time.uncertainty_before_ns, time.uncertainty_after_ns
        ),
        row.rows,
        row.global_verdict,
    )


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
    item = _original(value, _NativeSymbolRaw)
    _snapshot(item.snapshot)
    _native(item.top_link, str)
    _native(item.mark_link, str)
    _optional(item.depth_link, lambda data: _native(data, str))
    _optional(item.tracked_since_ns, _native_quality_stamp)
    _optional(item.listing_fetched_mono_ns, _native_quality_stamp)
    _native_quality_activity(item.activity)
    for stamp in _native(item.resync_times, tuple):
        _native_quality_stamp(stamp)
    for proof in _native(item.proofs, tuple):
        _original(proof, RestProof)
        _native_quality_stamp(proof.verified_at_mono_ns)
        _native_quality_stamp(proof.rest_update_id)
        _native(proof.top_matches, bool)
    if item.book is not None:
        book = _original(item.book, BookFacts)
        _native(book.state, BookState)
        _optional(book.last_verified_mono_ns, _native_quality_stamp)
        _native_quality_stamp(book.top_mismatch_streak)
        _native_quality_stamp(book.resyncs_in_window)


def _native_quality_windows(value: _NativeQualityRaw) -> None:
    for window in (value.lag_window, value.loop_window):
        _original(window, _NativeWindow)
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
        facts = _original(pair[1], ConnectionFacts)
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
