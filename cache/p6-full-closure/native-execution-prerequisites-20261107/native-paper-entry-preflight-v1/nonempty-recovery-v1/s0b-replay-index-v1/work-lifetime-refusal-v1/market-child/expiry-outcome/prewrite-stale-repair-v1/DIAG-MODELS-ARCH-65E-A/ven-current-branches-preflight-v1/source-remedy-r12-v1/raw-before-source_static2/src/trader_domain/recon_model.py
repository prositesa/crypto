"""Pure reconciliation evidence and decisions (Phase 5 E3; RECONCILIATION RC-01..RC-Q06).

Reads are supplied native snapshots, never performed here. A successful empty read
and an unavailable read are different values. Scoped guard-SENT data is supplied by
the future actual write.status owner; this model does not authenticate that owner.
Repair data never grants dispatch, durable custody, a Risk approval or LIVE authority.
Runtime read scheduling, persistence, signatures and submission belong to E13/IMAGE.
"""

from types import FunctionType
from dataclasses import dataclass, fields, is_dataclass, replace
from decimal import Context, Decimal, localcontext
from enum import Enum, StrEnum
from itertools import pairwise
from typing import Final, cast

from pydantic import BaseModel

from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import (
    AlgoStatus,
    MarginType,
    OrderStatus,
    PositionDirection,
    Side,
    WorkingType,
    to_decimal,
)
from trader_domain.exec_ids import (
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    classify_client_id,
)
from trader_domain.exec_machine import (
    AlgoEffect,
    AlgoEffectKind,
    AlgoEvidence,
    AlgoRecord,
    EffectKind,
    EvidenceSource,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    ReadObservation,
    TradeRecord,
    TradeState,
    apply_algo_evidence,
    apply_evidence,
)
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_codes import RiskCode, catalogue_order
from trader_domain.risk_inputs import (
    AccountModes,
    AccountState,
    HeldPosition,
    PoolBalance,
    SettlementPool,
    WorkingEntry,
    WorkingEntryState,
)
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_verdict import StopPlan, TakeProfitPlan
from trader_domain.user_events import (
    AccountEvent,
    AlgoEvent,
    ConfigEvent,
    EventStamp,
    ListenKeyExpired,
    MarginCallEvent,
    OrderEvent,
    StreamState,
    TradeLiteHint,
)
from trader_domain.venue_keys import KeyPermissions, KeyVerdict
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    ConfigKind,
    OrderSide,
    OrderStore,
    VenueAlgo,
    VenueBalance,
    VenueConfig,
    VenueFill,
    VenueIncome,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import SEGMENTS_OF, InstrumentKey, VenueId
from trader_domain.venues import MarginModel, _NATIVE_SEGMENT_SUPPLIER, _native_segment_operations

_NS: Final = 1000000000
_BINANCE_ORDER_ABSENT: Final = -2013
_PAIR_SIZE: Final = 2
_MIN_STABLE_READS: Final = 2
_ARITHMETIC: Final = Context(prec=160)
_BOOK: Final = {
    RiskBook.LIVE: "L",
    RiskBook.PAPER: "P",
    RiskBook.SIMULATION: "S",
    RiskBook.BACKTEST: "B",
}
_ENTRY_ROLES: Final = frozenset({ClientIdRole.ENT, ClientIdRole.ADD, ClientIdRole.RPL})


def _time(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("RECON_TIME")
    return value


def _text(value: object) -> str:
    if type(value) is not str or not value or value != value.strip() or ("\x00" in value):
        raise ValueError("RECON_TEXT")
    return value


def _number(value: object, *, positive: bool = False) -> Decimal:
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError("RECON_DECIMAL")
    if positive and value <= 0:
        raise ValueError("RECON_POSITIVE")
    return to_decimal(value)


def _model_fields(value: BaseModel) -> dict[str, object]:
    """Structural native envelope only; all domain rules remain in native validators."""
    try:
        raw = value.__dict__
        supplied = value.__pydantic_fields_set__
        extra = value.__pydantic_extra__
        private = value.__pydantic_private__
    except AttributeError:
        raise ValueError("RECON_NATIVE_ENVELOPE") from None
    declared = type(value).model_fields
    if (
        type(raw) is not dict
        or any(type(k) is not str for k in raw)
        or raw.keys() != declared.keys()
        or (type(supplied) is not set)
        or any(type(k) is not str for k in supplied)
        or (not supplied <= declared.keys())
        or (extra is not None)
        or (private is not None)
    ):
        raise ValueError("RECON_NATIVE_ENVELOPE")
    return dict(raw)


def _payload(value: object, ancestors: frozenset[int] = frozenset()) -> object:
    if isinstance(value, BaseModel):
        if id(value) in ancestors:
            raise ValueError("RECON_NATIVE_CYCLE")
        return {k: _payload(v, ancestors | {id(value)}) for k, v in _model_fields(value).items()}
    if type(value) is InstrumentKey:
        if type(value.segment) is not ContractVenue or type(value.symbol) is not str:
            raise ValueError("RECON_NATIVE_TYPE")
        return InstrumentKey(value.segment, value.symbol)
    if is_dataclass(value) and (not isinstance(value, type)):
        if id(value) in ancestors:
            raise ValueError("RECON_NATIVE_CYCLE")
        return replace(
            value,
            **{
                f.name: _payload(getattr(value, f.name), ancestors | {id(value)})
                for f in fields(value)
                if f.init
            },
        )
    if type(value) is tuple:
        return tuple(_payload(v, ancestors) for v in value)
    if value is None or type(value) in {str, int, bool, Decimal} or isinstance(value, Enum):
        return value
    raise ValueError("RECON_NATIVE_VALUE")


def _same_native(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, BaseModel) and isinstance(right, BaseModel):
        a, b = (_model_fields(left), _model_fields(right))
        return a.keys() == b.keys() and all((_same_native(v, b[k]) for k, v in a.items()))
    if type(left) is tuple and type(right) is tuple:
        return len(left) == len(right) and all(
            (_same_native(a, b) for a, b in zip(left, right, strict=True))
        )
    if is_dataclass(left) and (not isinstance(left, type)):
        return all(
            _same_native(getattr(left, f.name), getattr(right, f.name)) for f in fields(left)
        )
    return bool(left == right)


def _copy_model[T: BaseModel](value: object, expected: type[T]) -> T:
    if type(value) is not expected or not isinstance(value, BaseModel):
        raise ValueError("RECON_NATIVE_TYPE")
    copied = expected.model_validate(_payload(value), strict=True)
    if not _same_native(value, copied):
        raise ValueError("RECON_NATIVE_COERCION")
    return copied


def _copy_result[T](value: VenueResult[T]) -> VenueResult[T]:
    if type(value) is not VenueResult:
        raise ValueError("RECON_READ_TYPE")
    snapshot = value.snapshot
    if isinstance(snapshot, BaseModel):
        _model_fields(snapshot)
        snapshot = _copy_model(snapshot, type(snapshot))
    elif type(snapshot) is tuple:
        copied_rows = []
        for row in snapshot:
            if not isinstance(row, BaseModel):
                raise TypeError("RECON_SNAPSHOT_TYPE")
            copied_rows.append(_copy_model(row, type(row)))
        result = VenueResult(
            value.outcome, cast("T", tuple(copied_rows)), native_code=value.native_code
        )
        if not _same_native(value.snapshot, result.snapshot):
            raise ValueError("RECON_NATIVE_COERCION")
        return result
    result = VenueResult(value.outcome, snapshot, native_code=value.native_code)
    if not _same_native(value.snapshot, result.snapshot):
        raise ValueError("RECON_NATIVE_COERCION")
    return result


def _scoped(scope: VenueScope, key: InstrumentKey) -> tuple[VenueScope, InstrumentKey]:
    scope = _copy_model(scope, VenueScope)
    if (
        type(key) is not InstrumentKey
        or type(key.segment) is not ContractVenue
        or type(key.symbol) is not str
    ):
        raise ValueError("RECON_INSTRUMENT_TYPE")
    key = InstrumentKey(key.segment, key.symbol)
    if key.segment is not scope.segment:
        raise ValueError("RECON_INSTRUMENT_SCOPE")
    return (scope, key)


@dataclass(frozen=True, slots=True)
class ReconPolicy:
    """Existing proposed defaults; durations are injected monotonic nanoseconds."""

    settle_ns: int = 5 * _NS
    quarantine_ns: int = 60 * _NS
    max_resolve_ns: int = 120 * _NS
    stable_reads_required: int = 2
    flat_reads_required: int = 2
    protection_deadline_ns: int = 3 * _NS
    balance_fraction: Decimal = Decimal("0.0005")
    balance_min_units: Decimal = Decimal("0.01")
    liquidation_fraction: Decimal = Decimal("0.005")
    funding_fraction: Decimal = Decimal("0.000001")

    def __post_init__(self) -> None:
        for value in (
            self.settle_ns,
            self.quarantine_ns,
            self.max_resolve_ns,
            self.protection_deadline_ns,
        ):
            if _time(value) == 0:
                raise ValueError("RECON_DURATION")
        if self.max_resolve_ns < self.quarantine_ns:
            raise ValueError("RECON_RESOLVE_WINDOW")
        for value in (self.stable_reads_required, self.flat_reads_required):
            if type(value) is not int or value < 1:
                raise ValueError("RECON_READ_COUNT")
        for fraction in (
            self.balance_fraction,
            self.balance_min_units,
            self.liquidation_fraction,
            self.funding_fraction,
        ):
            if _number(fraction) < 0:
                raise ValueError("RECON_TOLERANCE")


@dataclass(frozen=True, slots=True)
class ClientBinding:
    """An exact account/instrument/cid binding, not a send or adoption capability."""

    scope: VenueScope
    key: InstrumentKey
    client_id: str

    def __post_init__(self) -> None:
        if type(self.scope) is not VenueScope or type(self.key) is not InstrumentKey:
            raise ValueError("RECON_BINDING")
        if self.scope.segment is not self.key.segment:
            raise ValueError("RECON_BINDING")
        _text(self.client_id)
        if classify_client_id(self.client_id) is not Ownership.OWN:
            raise ValueError("RECON_CLIENT_ID")
        if self.client_id[3] != _BOOK[self.scope.book]:
            raise ValueError("RECON_CLIENT_BOOK")
        object.__setattr__(self, "scope", _copy_model(self.scope, VenueScope))
        object.__setattr__(self, "key", InstrumentKey(self.key.segment, self.key.symbol))

    @property
    def role(self) -> ClientIdRole:
        return ClientIdRole(self.client_id[:3])


@dataclass(frozen=True, slots=True)
class CapturedRead[T]:
    """A native completed read and its actual coverage, supplied by the read owner.

    complete=False/None snapshot cannot prove absence. since_exchange_ms/cursor
    describe the requested history window, not guessed latest exchange state.
    """

    scope: VenueScope
    received_mono_ns: int
    result: VenueResult[T]
    complete: bool
    since_exchange_ms: int | None = None
    cursor: str | None = None

    def __post_init__(self) -> None:
        if type(self.scope) is not VenueScope or type(self.result) is not VenueResult:
            raise ValueError("RECON_READ_TYPE")
        _time(self.received_mono_ns)
        if type(self.complete) is not bool:
            raise ValueError("RECON_COVERAGE")
        if self.since_exchange_ms is not None:
            _time(self.since_exchange_ms)
        if self.cursor is not None:
            _text(self.cursor)
        copied = _copy_result(self.result)
        object.__setattr__(self, "result", copied)
        object.__setattr__(self, "scope", _copy_model(self.scope, VenueScope))


@dataclass(frozen=True, slots=True, kw_only=True)
class SegmentReads:
    scope: VenueScope
    orders: CapturedRead[tuple[VenueOrder, ...]] | None = None
    algos: CapturedRead[tuple[VenueAlgo, ...]] | None = None
    positions: CapturedRead[tuple[VenuePosition, ...]] | None = None
    fills: CapturedRead[tuple[VenueFill, ...]] | None = None
    all_orders: CapturedRead[tuple[VenueOrder, ...]] | None = None
    balances: CapturedRead[tuple[VenueBalance, ...]] | None = None
    configs: CapturedRead[tuple[VenueConfig, ...]] | None = None
    income: CapturedRead[tuple[VenueIncome, ...]] | None = None
    all_algos: CapturedRead[tuple[VenueAlgo, ...]] | None = None
    """The allAlgoOrders window of a FULL run (7.2 L-E, S5); None when it was not read."""
    force_orders: CapturedRead[tuple[VenueFill, ...]] | None = None
    """The forceOrders window of a FULL run (7.2 L-E, U7); None when it was not read."""
    by_id: tuple[ReadObservation[VenueOrder], ...] = ()
    account_events: tuple[AccountEvent, ...] = ()
    """ACCOUNT_UPDATE deltas of this listing segment buffered for the read window (D5)."""

    def __post_init__(self) -> None:
        if (
            type(self.scope) is not VenueScope
            or type(self.by_id) is not tuple
            or type(self.account_events) is not tuple
        ):
            raise ValueError("RECON_READ_TYPE")
        object.__setattr__(self, "scope", _copy_model(self.scope, VenueScope))
        events = tuple(_copy_model(event, AccountEvent) for event in self.account_events)
        if any(event.stamp.scope != self.scope for event in events):
            raise ValueError("RECON_SCOPE")
        object.__setattr__(self, "account_events", events)
        for name in (
            "orders",
            "algos",
            "positions",
            "fills",
            "all_orders",
            "balances",
            "configs",
            "income",
            "all_algos",
            "force_orders",
        ):
            value = getattr(self, name)
            if value is not None:
                if type(value) is not CapturedRead or value.scope != self.scope:
                    raise ValueError("RECON_SCOPE")
                copied_read = replace(value)
                row_kinds: dict[str, type[BaseModel]] = {
                    "orders": VenueOrder,
                    "algos": VenueAlgo,
                    "positions": VenuePosition,
                    "fills": VenueFill,
                    "all_orders": VenueOrder,
                    "balances": VenueBalance,
                    "configs": VenueConfig,
                    "income": VenueIncome,
                    "all_algos": VenueAlgo,
                    "force_orders": VenueFill,
                }
                _rows(copied_read, row_kinds[name])
                object.__setattr__(self, name, copied_read)
        seen: set[tuple[InstrumentKey, str]] = set()
        copied = []
        for observation in self.by_id:
            if type(observation) is not ReadObservation or observation.scope != self.scope:
                raise ValueError("RECON_SCOPE")
            ClientBinding(observation.scope, observation.key, observation.client_id)
            if type(observation.family) is not ContractFamily or not observation.family.is_known:
                raise ValueError("RECON_FAMILY")
            _time(observation.observed_mono_ns)
            identity = (observation.key, observation.client_id)
            if identity in seen:
                raise ValueError("RECON_DUPLICATE_LOOKUP")
            seen.add(identity)
            observed_result = _copy_result(observation.result)
            observed_snapshot = observed_result.snapshot
            if observed_snapshot is not None and (
                type(observed_snapshot) is not VenueOrder
                or (
                    observed_snapshot.scope,
                    observed_snapshot.key,
                    observed_snapshot.client_id,
                    observed_snapshot.family,
                )
                != (observation.scope, observation.key, observation.client_id, observation.family)
            ):
                raise ValueError("RECON_LOOKUP_BINDING")
            copied.append(
                replace(
                    observation,
                    scope=_copy_model(observation.scope, VenueScope),
                    key=InstrumentKey(observation.key.segment, observation.key.symbol),
                    result=observed_result,
                )
            )
        object.__setattr__(self, "by_id", tuple(copied))


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadSet:
    """One book/venue read packet; missing listing segments remain missing.

    Guard membership is keyed by full ClientBinding, so the same textual cid on
    another book/venue/instrument cannot inherit a SENT observation.
    """

    book: RiskBook
    venue_id: VenueId
    boot_id: str
    started_mono_ns: int
    observed_mono_ns: int
    as_of_utc_ns: int
    full: bool
    segments: tuple[SegmentReads, ...]
    sbox_sent_cids: frozenset[ClientBinding]
    modes: AccountModes | None = None
    permissions: KeyPermissions | None = None

    def __post_init__(self) -> None:
        if type(self.book) is not RiskBook or type(self.venue_id) is not VenueId:
            raise ValueError("RECON_ACCOUNT_SCOPE")
        _text(self.boot_id)
        if _time(self.started_mono_ns) > _time(self.observed_mono_ns):
            raise ValueError("RECON_READ_WINDOW")
        _time(self.as_of_utc_ns)
        if type(cast("object", self.full)) is not bool or type(self.segments) is not tuple:
            raise ValueError("RECON_READ_TYPE")
        if type(self.sbox_sent_cids) is not frozenset:
            raise ValueError("RECON_SENT_BINDING")
        if self.modes is not None:
            object.__setattr__(self, "modes", _copy_model(self.modes, AccountModes))
        if self.permissions is not None:
            permissions = _copy_model(self.permissions, KeyPermissions)
            if permissions.venue is not self.venue_id:
                raise ValueError("RECON_PERMISSION_SCOPE")
            object.__setattr__(self, "permissions", permissions)
        self._copy_segments()
        self._copy_sent()

    def _copy_segments(self) -> None:
        seen: set[ContractVenue] = set()
        copies = []
        for original_segment in self.segments:
            if type(original_segment) is not SegmentReads:
                raise ValueError("RECON_READ_TYPE")
            scope = original_segment.scope
            if (scope.book, scope.venue_id) != (self.book, self.venue_id) or scope.segment in seen:
                raise ValueError("RECON_ACCOUNT_SCOPE")
            seen.add(scope.segment)
            segment = replace(original_segment)
            for name in (
                "orders",
                "algos",
                "positions",
                "fills",
                "all_orders",
                "balances",
                "configs",
                "income",
                "all_algos",
                "force_orders",
            ):
                value = getattr(segment, name)
                if value is not None and (
                    not self.started_mono_ns <= value.received_mono_ns <= self.observed_mono_ns
                ):
                    raise ValueError("RECON_READ_WINDOW")
            if any(
                not self.started_mono_ns <= row.observed_mono_ns <= self.observed_mono_ns
                for row in segment.by_id
            ) or any(
                event.stamp.received_mono_ns > self.observed_mono_ns
                for event in segment.account_events
            ):
                raise ValueError("RECON_READ_WINDOW")
            copies.append(segment)
        object.__setattr__(self, "segments", tuple(copies))

    def _copy_sent(self) -> None:
        for binding in self.sbox_sent_cids:
            if type(binding) is not ClientBinding or (
                binding.scope.book,
                binding.scope.venue_id,
            ) != (self.book, self.venue_id):
                raise ValueError("RECON_SENT_BINDING")
        object.__setattr__(
            self, "sbox_sent_cids", frozenset(replace(b) for b in self.sbox_sent_cids)
        )

    def segment(self, scope: VenueScope) -> SegmentReads | None:
        return next((row for row in self.segments if row.scope == scope), None)


def _rows[T](read: CapturedRead[tuple[T, ...]] | None, kind: type[T]) -> tuple[T, ...] | None:
    if read is None or not read.complete or (not read.result.outcome.data_trustworthy):
        return None
    rows = read.result.snapshot
    if rows is None:
        return None
    if type(rows) is not tuple or any(type(row) is not kind for row in rows):
        raise ValueError("RECON_SNAPSHOT_TYPE")
    for row in rows:
        if getattr(row, "scope", None) != read.scope:
            raise ValueError("RECON_SCOPE")
    return rows


class QuarantineState(StrEnum):
    ACTIVE = "ACTIVE"
    ADOPTED = "ADOPTED"
    RELEASED = "RELEASED"
    HALTED = "HALTED"


class QuarantineEffect(StrEnum):
    HOLD = "HOLD"
    ADOPT_AND_VERIFY = "ADOPT_AND_VERIFY"
    RELEASE = "RELEASE"
    HALT = "HALT"


@dataclass(frozen=True, slots=True, kw_only=True)
class Quarantine:
    """Serializable Q01/Q02/Q06 data; persistence is the future Store owner's act."""

    binding: ClientBinding
    family: ContractFamily
    effect: IntentEffect
    boot_id: str
    absent_utc_ns: int
    period_started_mono_ns: int
    sent_exchange_ms: int
    pre_signed_quantity: Decimal
    pre_fill_cursor: str
    pre_fill_ids: frozenset[str]
    reservation_quantity: Decimal
    state: QuarantineState = QuarantineState.ACTIVE
    stable_observations: tuple[int, ...] = ()
    last_observed_mono_ns: int | None = None

    def __post_init__(self) -> None:
        if type(self.binding) is not ClientBinding or type(self.family) is not ContractFamily:
            raise ValueError("RECON_QUARANTINE_SCOPE")
        if not self.family.is_known or type(self.state) is not QuarantineState:
            raise ValueError("RECON_QUARANTINE_TYPE")
        if (
            self.binding.role not in _ENTRY_ROLES | {ClientIdRole.MAN}
            or self.effect is not IntentEffect.RISK_INCREASING
        ):
            raise ValueError("RECON_QUARANTINE_ENTRY_ONLY")
        object.__setattr__(self, "binding", replace(self.binding))
        _text(self.boot_id)
        _text(self.pre_fill_cursor)
        for value in (self.absent_utc_ns, self.period_started_mono_ns, self.sent_exchange_ms):
            _time(value)
        _number(self.pre_signed_quantity)
        _number(self.reservation_quantity, positive=True)
        if type(self.pre_fill_ids) is not frozenset:
            raise ValueError("RECON_FILL_CURSOR")
        for identity in self.pre_fill_ids:
            _text(identity)
        if type(self.stable_observations) is not tuple:
            raise ValueError("RECON_READ_COUNT")
        previous = self.period_started_mono_ns - 1
        for observed in self.stable_observations:
            if _time(observed) <= previous:
                raise ValueError("RECON_READ_ORDER")
            previous = observed
        if self.last_observed_mono_ns is not None and _time(self.last_observed_mono_ns) < previous:
            raise ValueError("RECON_READ_ORDER")

    @property
    def entry_hold(self) -> bool:
        return self.state is not QuarantineState.RELEASED


@dataclass(frozen=True, slots=True)
class QuarantineSeed:
    boot_id: str
    absent_utc_ns: int
    absent_mono_ns: int
    sent_exchange_ms: int
    pre_signed_quantity: Decimal
    pre_fill_cursor: str
    pre_fill_ids: frozenset[str]
    reservation_quantity: Decimal


def start_quarantine(
    binding: ClientBinding, family: ContractFamily, seed: QuarantineSeed, *, effect: IntentEffect
) -> Quarantine | None:
    """Q01/N8: only an explicit increasing entry/manual role holds a reservation."""
    if (
        type(binding) is not ClientBinding
        or type(effect) is not IntentEffect
        or type(seed) is not QuarantineSeed
    ):
        raise ValueError("RECON_QUARANTINE_TYPE")
    binding = replace(binding)
    if (
        binding.role not in _ENTRY_ROLES | {ClientIdRole.MAN}
        or effect is not IntentEffect.RISK_INCREASING
    ):
        return None
    return Quarantine(
        binding=binding,
        family=family,
        effect=effect,
        boot_id=seed.boot_id,
        absent_utc_ns=seed.absent_utc_ns,
        period_started_mono_ns=seed.absent_mono_ns,
        sent_exchange_ms=seed.sent_exchange_ms,
        pre_signed_quantity=seed.pre_signed_quantity,
        pre_fill_cursor=seed.pre_fill_cursor,
        pre_fill_ids=seed.pre_fill_ids,
        reservation_quantity=seed.reservation_quantity,
    )


def _late_binding(q: Quarantine, packet: SegmentReads) -> bool:
    binding = q.binding
    for read, kind in ((packet.orders, VenueOrder), (packet.all_orders, VenueOrder)):
        rows = _rows(read, kind)
        if rows is not None:
            matching = [r for r in rows if (r.key, r.client_id) == (binding.key, binding.client_id)]
            if any(r.family is not q.family for r in matching):
                raise ValueError("RECON_FAMILY")
            if matching:
                return True
    algos = _rows(packet.algos, VenueAlgo)
    fills = _rows(packet.fills, VenueFill)
    matching_algos = (
        []
        if algos is None
        else [r for r in algos if (r.key, r.client_id) == (binding.key, binding.client_id)]
    )
    if any(r.family is not q.family for r in matching_algos):
        raise ValueError("RECON_FAMILY")
    if matching_algos:
        return True
    if fills is not None and any(
        (r.key, r.client_id) == (binding.key, binding.client_id) for r in fills
    ):
        return True
    for lookup in packet.by_id:
        if (lookup.key, lookup.client_id, lookup.family) != (
            binding.key,
            binding.client_id,
            q.family,
        ):
            continue
        row = lookup.result.snapshot
        if lookup.result.outcome.data_trustworthy and row is not None:
            if type(row) is not VenueOrder or (row.scope, row.key, row.client_id, row.family) != (
                binding.scope,
                binding.key,
                binding.client_id,
                q.family,
            ):
                raise ValueError("RECON_LOOKUP_BINDING")
            return True
    return False


def _quarantine_clear(q: Quarantine, packet: SegmentReads) -> bool:
    orders = _rows(packet.orders, VenueOrder)
    algos = _rows(packet.algos, VenueAlgo)
    positions = _rows(packet.positions, VenuePosition)
    fills = _rows(packet.fills, VenueFill)
    history = _rows(packet.all_orders, VenueOrder)
    if orders is None or algos is None or positions is None or (fills is None) or (history is None):
        return False
    if packet.all_orders is None or packet.fills is None:
        return False
    since = packet.all_orders.since_exchange_ms
    if since is None or since > q.sent_exchange_ms or packet.fills.cursor != q.pre_fill_cursor:
        return False
    lookup = next(
        (
            r
            for r in packet.by_id
            if (r.key, r.client_id, r.family) == (q.binding.key, q.binding.client_id, q.family)
        ),
        None,
    )
    if (
        lookup is None
        or q.binding.scope.venue_id is not VenueId.BINANCE
        or (
            not (
                lookup.result.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
                and lookup.result.outcome.exchange_code == _BINANCE_ORDER_ABSENT
                and (lookup.result.snapshot is None)
            )
        )
    ):
        return False
    actual = [p for p in positions if p.key == q.binding.key]
    if len(actual) > 1 or any(p.family is not q.family for p in actual):
        return False
    quantity = Decimal(0) if not actual else actual[0].signed_quantity
    return quantity == q.pre_signed_quantity and all(
        row.trade_id in q.pre_fill_ids for row in fills if row.key == q.binding.key
    )


def quarantine_step(
    q: Quarantine, read: ReadSet, now_mono_ns: int, policy: ReconPolicy
) -> tuple[Quarantine, tuple[QuarantineEffect, ...]]:
    """Q03/Q04: only a complete latest sample advances stability; no resend is planned."""
    if type(q) is not Quarantine or type(read) is not ReadSet or type(policy) is not ReconPolicy:
        raise ValueError("RECON_QUARANTINE_TYPE")
    q, read, policy = (replace(q), replace(read), replace(policy))
    if (read.book, read.venue_id, read.boot_id) != (
        q.binding.scope.book,
        q.binding.scope.venue_id,
        q.boot_id,
    ):
        raise ValueError("RECON_QUARANTINE_SCOPE")
    if _time(now_mono_ns) < read.observed_mono_ns:
        raise ValueError("RECON_READ_WINDOW")
    if q.state is not QuarantineState.ACTIVE:
        return (q, ())
    if read.started_mono_ns < q.period_started_mono_ns or (
        q.last_observed_mono_ns is not None and read.observed_mono_ns <= q.last_observed_mono_ns
    ):
        raise ValueError("RECON_STALE_QUARANTINE_READ")
    packet = read.segment(q.binding.scope)
    if packet is not None and _late_binding(q, packet):
        return (
            replace(
                q,
                state=QuarantineState.ADOPTED,
                stable_observations=(),
                last_observed_mono_ns=read.observed_mono_ns,
            ),
            (QuarantineEffect.ADOPT_AND_VERIFY,),
        )
    clear = packet is not None and _quarantine_clear(q, packet)
    stable = (*q.stable_observations, read.observed_mono_ns) if clear else ()
    elapsed = now_mono_ns - q.period_started_mono_ns
    if elapsed >= policy.quarantine_ns and len(stable) >= policy.stable_reads_required:
        return (
            replace(
                q,
                state=QuarantineState.RELEASED,
                stable_observations=stable,
                last_observed_mono_ns=read.observed_mono_ns,
            ),
            (QuarantineEffect.RELEASE,),
        )
    if elapsed >= policy.max_resolve_ns:
        return (
            replace(
                q,
                state=QuarantineState.HALTED,
                stable_observations=stable,
                last_observed_mono_ns=read.observed_mono_ns,
            ),
            (QuarantineEffect.HALT,),
        )
    return (
        replace(q, stable_observations=stable, last_observed_mono_ns=read.observed_mono_ns),
        (QuarantineEffect.HOLD,),
    )


def restart_quarantine(q: Quarantine, first_full: ReadSet) -> Quarantine:
    """Q06: a new boot starts the whole configured window again at a real FULL read."""
    if type(q) is not Quarantine or type(first_full) is not ReadSet or (not first_full.full):
        raise ValueError("RECON_RESTART_FULL_REQUIRED")
    q, first_full = (replace(q), replace(first_full))
    if (first_full.book, first_full.venue_id) != (
        q.binding.scope.book,
        q.binding.scope.venue_id,
    ) or first_full.boot_id == q.boot_id:
        raise ValueError("RECON_RESTART_SCOPE")
    if q.state is not QuarantineState.ACTIVE:
        raise ValueError("RECON_RESTART_ACTIVE_REQUIRED")
    return replace(
        q,
        boot_id=first_full.boot_id,
        period_started_mono_ns=first_full.observed_mono_ns,
        stable_observations=(),
        last_observed_mono_ns=None,
    )


@dataclass(frozen=True, slots=True)
class PostReleaseCheck:
    entries_allowed: bool
    excess_quantity: Decimal | None
    ntc: tuple[RiskCode, ...]
    actions: "tuple[RepairAction, ...]" = ()
    """N12/RC-O11: a late fill of the released ABSENT entry is closed reduce-only for
    exactly its excess (never beyond the position, never flipping it); an INV-07 incident."""


def _late_excess(
    q: Quarantine, actual_quantity: Decimal, fills: tuple[VenueFill, ...]
) -> Decimal | None:
    ids = {(f.key, f.trade_id) for f in fills}
    direction = Side.BUY if actual_quantity > 0 else Side.SELL
    if len(ids) != len(fills) or any(f.side is not direction for f in fills):
        return None
    if q.pre_signed_quantity and actual_quantity * q.pre_signed_quantity < 0:
        return None
    with localcontext(_ARITHMETIC):
        excess = max(Decimal(0), abs(actual_quantity) - abs(q.pre_signed_quantity))
        new_fills = sum((f.quantity for f in fills if f.trade_id not in q.pre_fill_ids), Decimal(0))
    return min(excess, new_fills, abs(actual_quantity))


def quarantine_pre_entry(q: Quarantine, read: ReadSet) -> PostReleaseCheck:
    """Q05 still needs a real QUICK read after release; late fills remain possible."""
    if type(q) is not Quarantine or q.state is not QuarantineState.RELEASED:
        raise ValueError("RECON_RELEASE_REQUIRED")
    if type(read) is not ReadSet or (read.book, read.venue_id, read.boot_id) != (
        q.binding.scope.book,
        q.binding.scope.venue_id,
        q.boot_id,
    ):
        raise ValueError("RECON_QUARANTINE_SCOPE")
    q, read = (replace(q), replace(read))
    if q.last_observed_mono_ns is None or read.started_mono_ns <= q.last_observed_mono_ns:
        raise ValueError("RECON_FRESH_QUICK_REQUIRED")
    packet = read.segment(q.binding.scope)
    pending = (RiskCode.RECONCILIATION_PENDING,)
    if packet is None:
        return PostReleaseCheck(entries_allowed=False, excess_quantity=None, ntc=pending)
    positions = _rows(packet.positions, VenuePosition)
    orders = _rows(packet.orders, VenueOrder)
    algos = _rows(packet.algos, VenueAlgo)
    fills = _rows(packet.fills, VenueFill)
    if positions is None or orders is None or algos is None or (fills is None):
        return PostReleaseCheck(entries_allowed=False, excess_quantity=None, ntc=pending)
    actual = [p for p in positions if p.key == q.binding.key]
    if len(actual) > 1 or any(p.family is not q.family for p in actual):
        return PostReleaseCheck(entries_allowed=False, excess_quantity=None, ntc=pending)
    quantity = Decimal(0) if not actual else actual[0].signed_quantity
    late = tuple(f for f in fills if (f.key, f.client_id) == (q.binding.key, q.binding.client_id))
    if late:
        excess = _late_excess(q, quantity, late)
        actions = (
            (RepairAction(RepairKind.REDUCE_EXCESS, q.binding.scope, q.binding.key, None, excess),)
            if excess is not None and excess > 0
            else ()
        )
        return PostReleaseCheck(
            entries_allowed=False, excess_quantity=excess, ntc=pending, actions=actions
        )
    if any(row.key == q.binding.key for row in (*orders, *algos)):
        return PostReleaseCheck(entries_allowed=False, excess_quantity=None, ntc=pending)
    return PostReleaseCheck(
        entries_allowed=quantity == q.pre_signed_quantity,
        excess_quantity=None,
        ntc=() if quantity == q.pre_signed_quantity else pending,
    )


class DriftRule(StrEnum):
    D1 = "D1"
    D2 = "D2"
    D3 = "D3"
    D4 = "D4"
    D5 = "D5"
    D6 = "D6"
    D7 = "D7"
    D8 = "D8"
    D9 = "D9"
    D10 = "D10"
    D11 = "D11"
    D12 = "D12"
    D13 = "D13"
    D14 = "D14"
    D15 = "D15"
    D16 = "D16"


class ReconKind(StrEnum):
    MATCH = "MATCH"
    DRIFT = "DRIFT"
    PENDING = "PENDING"
    MISMATCH = "MISMATCH"
    UNKNOWN = "UNKNOWN"


class ReconOwnership(StrEnum):
    OWN = "OWN"
    FOREIGN = "FOREIGN"
    ORPHAN_OURS = "ORPHAN_OURS"
    GUARD_BACKSTOP = "GUARD_BACKSTOP"
    EXCHANGE = "EXCHANGE"


class RepairKind(StrEnum):
    ADOPT_ORDER = "ADOPT_ORDER"
    ADOPT_TRADE = "ADOPT_TRADE"
    ADOPT_BALANCE = "ADOPT_BALANCE"
    ADOPT_CONFIG = "ADOPT_CONFIG"
    CANCEL_BY_ID = "CANCEL_BY_ID"
    PROTECT = "PROTECT"
    EMERGENCY_CLOSE = "EMERGENCY_CLOSE"
    REDUCE_EXCESS = "REDUCE_EXCESS"
    LIQ_REDUCE = "LIQ_REDUCE"
    SETTING_CHECK = "SETTING_CHECK"
    REVIEW = "REVIEW"
    NOTIFY_AI = "NOTIFY_AI"


@dataclass(frozen=True, slots=True)
class RepairAction:
    """A finite proposal for the real execution owner; never a request or capability."""

    kind: RepairKind
    scope: VenueScope
    key: InstrumentKey | None
    target_id: str | None
    quantity: Decimal | None
    after_protection_verified: bool = False
    target_store: OrderStore | None = None

    def __post_init__(self) -> None:
        if type(self.kind) is not RepairKind or type(self.scope) is not VenueScope:
            raise ValueError("RECON_REPAIR_TYPE")
        if self.key is not None and (
            type(self.key) is not InstrumentKey or self.key.segment is not self.scope.segment
        ):
            raise ValueError("RECON_REPAIR_SCOPE")
        if self.target_id is not None:
            _text(self.target_id)
        if self.kind is RepairKind.CANCEL_BY_ID and self.target_id is None:
            raise ValueError("RECON_CANCEL_ID_REQUIRED")
        if self.quantity is not None:
            _number(self.quantity, positive=True)
        if type(self.after_protection_verified) is not bool:
            raise ValueError("RECON_REPAIR_TYPE")
        if self.target_store is not None and type(self.target_store) is not OrderStore:
            raise ValueError("RECON_REPAIR_STORE")
        scope, key = (
            (_copy_model(self.scope, VenueScope), None)
            if self.key is None
            else _scoped(self.scope, self.key)
        )
        object.__setattr__(self, "scope", scope)
        object.__setattr__(self, "key", key)


@dataclass(frozen=True, slots=True)
class TakeProfitRequirement:
    scope: VenueScope
    key: InstrumentKey
    trade_id: str
    levels: tuple[TakeProfitPlan, ...]

    def __post_init__(self) -> None:
        scope, key = _scoped(self.scope, self.key)
        _text(self.trade_id)
        if type(self.levels) is not tuple:
            raise ValueError("RECON_TP_REQUIREMENT")
        levels = tuple(_copy_model(level, TakeProfitPlan) for level in self.levels)
        object.__setattr__(self, "scope", scope)
        object.__setattr__(self, "key", key)
        object.__setattr__(self, "levels", levels)


class TakeProfitState(StrEnum):
    NOT_REQUIRED = "NOT_REQUIRED"
    VERIFIED = "VERIFIED"
    MISSING = "MISSING_TP"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class TakeProfitCheck:
    key: InstrumentKey
    state: TakeProfitState
    missing: tuple[TakeProfitPlan, ...]
    actions: tuple[RepairAction, ...]


class OrphanStopState(StrEnum):
    CLEAR = "CLEAR"
    PENDING_FLAT = "PENDING_FLAT"
    UNKNOWN = "UNKNOWN"
    RETAINED = "RETAINED"
    ORPHAN = "ORPHAN"


@dataclass(frozen=True, slots=True)
class OrphanStopCheck:
    state: OrphanStopState
    actions: tuple[RepairAction, ...]
    retained_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ReconVerdict:
    rule: DriftRule
    scope: VenueScope
    key: InstrumentKey | None
    client_id: str | None
    kind: ReconKind
    table_row: str
    incident: bool = False


@dataclass(frozen=True, slots=True)
class RepairPlan:
    actions: tuple[RepairAction, ...]
    read_keys: tuple[InstrumentKey, ...]


@dataclass(frozen=True, slots=True)
class ReconVerdicts:
    book: RiskBook
    venue_id: VenueId
    as_of_utc_ns: int
    verdicts: tuple[ReconVerdict, ...]
    blocked_keys: frozenset[InstrumentKey]
    account_entry_hold: bool
    ntc: tuple[RiskCode, ...]
    halted: bool
    void_live_authorization: bool
    actions: tuple[RepairAction, ...]
    read_keys: tuple[InstrumentKey, ...]
    order_updates: tuple[OrderRecord, ...] = ()
    algo_updates: tuple[AlgoRecord, ...] = ()
    take_profits: tuple[TakeProfitCheck, ...] = ()
    exchange_fault: bool = False
    """PLAN 7.8 EXCHANGE_FAULT trip input seen here: a HALTED result, an unexplained
    position (D2), an INV-07 excess (N12, RC-O11) or our-prefix order without a journal
    row (D14). Risk owns the trip; this is input data only."""

    @property
    def consistent(self) -> bool:
        return (
            not self.account_entry_hold
            and (not self.blocked_keys)
            and (
                not set(self.ntc)
                & {
                    RiskCode.RECONCILIATION_PENDING,
                    RiskCode.RECONCILIATION_FAILED,
                    RiskCode.UNKNOWN_POSITION_STATE,
                    RiskCode.EXCHANGE_INCONSISTENT,
                }
            )
            and all(v.kind is ReconKind.MATCH for v in self.verdicts)
        )


@dataclass(frozen=True, slots=True)
class StopFact:
    """Actual missing conditional-order fields; never a claim that a stop was verified."""

    scope: VenueScope
    key: InstrumentKey
    identifier: str
    trigger_price: Decimal | None
    working_type: str | None
    price_protect: bool | None
    reduce_only: bool | None
    close_position: bool | None

    def __post_init__(self) -> None:
        if type(self.scope) is not VenueScope or type(self.key) is not InstrumentKey:
            raise ValueError("RECON_STOP_SCOPE")
        if self.key.segment is not self.scope.segment:
            raise ValueError("RECON_STOP_SCOPE")
        _text(self.identifier)
        if self.trigger_price is not None:
            _number(self.trigger_price, positive=True)
        if self.working_type is not None:
            _text(self.working_type)
        for value in (self.price_protect, self.reduce_only, self.close_position):
            if value is not None and type(value) is not bool:
                raise ValueError("RECON_STOP_TYPE")
        scope, key = _scoped(self.scope, self.key)
        object.__setattr__(self, "scope", scope)
        object.__setattr__(self, "key", key)


@dataclass(frozen=True, slots=True)
class LiquidationFact:
    scope: VenueScope
    key: InstrumentKey
    estimated_price: Decimal
    required_distance: Decimal
    reduce_fraction: Decimal

    def __post_init__(self) -> None:
        scope, key = _scoped(self.scope, self.key)
        object.__setattr__(self, "scope", scope)
        object.__setattr__(self, "key", key)
        for value in (self.estimated_price, self.required_distance, self.reduce_fraction):
            _number(value, positive=True)
        if self.reduce_fraction > 1:
            raise ValueError("RECON_REDUCTION_FRACTION")


@dataclass(frozen=True, slots=True)
class FundingFact:
    scope: VenueScope
    key: InstrumentKey
    rate: Decimal
    notional: Decimal
    actual_amount: Decimal

    def __post_init__(self) -> None:
        scope, key = _scoped(self.scope, self.key)
        object.__setattr__(self, "scope", scope)
        object.__setattr__(self, "key", key)
        for value in (self.rate, self.notional, self.actual_amount):
            _number(value)
        if self.notional < 0:
            raise ValueError("RECON_NOTIONAL")


@dataclass(frozen=True, slots=True)
class ContractFact:
    scope: VenueScope
    key: InstrumentKey
    delivered: bool
    session_open: bool | None

    def __post_init__(self) -> None:
        scope, key = _scoped(self.scope, self.key)
        object.__setattr__(self, "scope", scope)
        object.__setattr__(self, "key", key)
        if type(cast("object", self.delivered)) is not bool or (
            self.session_open is not None and type(self.session_open) is not bool
        ):
            raise ValueError("RECON_CONTRACT_FACT")


@dataclass(frozen=True, slots=True)
class IntentExposure:
    """One ti_'s approved entry size and the exact own entry cids bound to it (N10, N12).

    A cid is a one-way digest of its dispatch key, so the dispatch owner supplies the
    binding; recon never infers an intent from a prefix or a quantity.
    """

    intent_id: str
    scope: VenueScope
    key: InstrumentKey
    side: Side
    approved_quantity: Decimal
    client_ids: frozenset[str]

    def __post_init__(self) -> None:
        scope, key = _scoped(self.scope, self.key)
        try:
            DispatchKey(self.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        except (TypeError, ValueError):
            raise ValueError("RECON_EXPOSURE_INTENT") from None
        if type(self.side) is not Side or self.side not in {Side.BUY, Side.SELL}:
            raise ValueError("RECON_EXPOSURE_SIDE")
        _number(self.approved_quantity, positive=True)
        if type(self.client_ids) is not frozenset or not self.client_ids:
            raise ValueError("RECON_EXPOSURE_CLIENTS")
        for cid in self.client_ids:
            if ClientBinding(scope, key, cid).role not in _ENTRY_ROLES | {ClientIdRole.MAN}:
                raise ValueError("RECON_EXPOSURE_ROLE")
        object.__setattr__(self, "scope", scope)
        object.__setattr__(self, "key", key)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReconLocalState:
    book: RiskBook
    venue_id: VenueId
    orders: tuple[OrderRecord, ...] = ()
    algos: tuple[AlgoRecord, ...] = ()
    trades: tuple[TradeRecord, ...] = ()
    positions: tuple[VenuePosition, ...] = ()
    fill_ids: frozenset[tuple[InstrumentKey, str]] = frozenset()
    journal_clients: frozenset[ClientBinding] = frozenset()
    tracked_keys: frozenset[InstrumentKey] = frozenset()
    held_keys: frozenset[InstrumentKey] = frozenset()
    ntc: tuple[RiskCode, ...] = ()
    expected_pools: tuple[PoolBalance, ...] = ()
    expected_configs: tuple[VenueConfig, ...] = ()
    previous_reads: tuple[ReadSet, ...] = ()
    stop_facts: tuple[StopFact, ...] = ()
    liquidation: tuple[LiquidationFact, ...] = ()
    funding: tuple[FundingFact, ...] = ()
    contracts: tuple[ContractFact, ...] = ()
    permissions: KeyPermissions | None = None
    equity: Decimal | None = None
    unresolved_since_mono_ns: int | None = None
    live_authorized: bool = False
    quarantines: tuple[Quarantine, ...] = ()
    take_profit_requirements: tuple[TakeProfitRequirement, ...] = ()
    intent_exposures: tuple[IntentExposure, ...] = ()

    def __post_init__(self) -> None:
        if type(self.book) is not RiskBook or type(self.venue_id) is not VenueId:
            raise ValueError("RECON_ACCOUNT_SCOPE")
        self._copy_records()
        self._copy_native()
        self._copy_context()
        self._copy_links()
        self._copy_facts()
        self._copy_history()
        self._copy_protection_context()

    def _copy_records(self) -> None:
        if type(self.orders) is not tuple or any(type(r) is not OrderRecord for r in self.orders):
            raise ValueError("RECON_LOCAL_TYPE")
        copied_orders = tuple(
            replace(
                r,
                scope=_copy_model(r.scope, VenueScope),
                key=_scoped(r.scope, r.key)[1],
                pre_dispatch_position=None
                if r.pre_dispatch_position is None
                else _copy_model(r.pre_dispatch_position, VenuePosition),
            )
            for r in self.orders
        )
        if type(self.algos) is not tuple or any(type(r) is not AlgoRecord for r in self.algos):
            raise ValueError("RECON_LOCAL_TYPE")
        copied_algos = tuple(
            replace(
                r,
                request=_copy_model(r.request, AlgoRequest),
                position=None if r.position is None else _copy_model(r.position, VenuePosition),
            )
            for r in self.algos
        )
        if type(self.trades) is not tuple or any(type(r) is not TradeRecord for r in self.trades):
            raise ValueError("RECON_LOCAL_TYPE")
        copied_trades = tuple(
            replace(
                r,
                scope=_copy_model(r.scope, VenueScope),
                key=_scoped(r.scope, r.key)[1],
                stop=_copy_model(r.stop, StopPlan),
            )
            for r in self.trades
        )
        for scope in (
            *[r.scope for r in copied_orders],
            *[r.request.scope for r in copied_algos],
            *[r.scope for r in copied_trades],
        ):
            if (scope.book, scope.venue_id) != (self.book, self.venue_id):
                raise ValueError("RECON_LOCAL_SCOPE")
        object.__setattr__(self, "orders", copied_orders)
        object.__setattr__(self, "algos", copied_algos)
        object.__setattr__(self, "trades", copied_trades)

    def _copy_native(self) -> None:
        for field_name, model_kind in (
            ("positions", VenuePosition),
            ("expected_pools", PoolBalance),
            ("expected_configs", VenueConfig),
        ):
            native_rows = getattr(self, field_name)
            if type(native_rows) is not tuple:
                raise ValueError("RECON_LOCAL_TYPE")
            native_clones = tuple(_copy_model(row, model_kind) for row in native_rows)
            for native_row in native_clones:
                if isinstance(native_row, PoolBalance):
                    if native_row.venue not in SEGMENTS_OF[self.venue_id]:
                        raise ValueError("RECON_LOCAL_SCOPE")
                elif isinstance(native_row, (VenuePosition, VenueConfig)) and (
                    native_row.scope.book,
                    native_row.scope.venue_id,
                ) != (self.book, self.venue_id):
                    raise ValueError("RECON_LOCAL_SCOPE")
            object.__setattr__(self, field_name, native_clones)

    def _copy_context(self) -> None:
        if self.permissions is not None:
            permissions = _copy_model(self.permissions, KeyPermissions)
            if permissions.venue is not self.venue_id:
                raise ValueError("RECON_PERMISSION_SCOPE")
            object.__setattr__(self, "permissions", permissions)
        if self.equity is not None:
            _number(self.equity, positive=True)
        if self.unresolved_since_mono_ns is not None:
            _time(self.unresolved_since_mono_ns)
        if type(self.live_authorized) is not bool:
            raise ValueError("RECON_LOCAL_TYPE")
        if type(self.ntc) is not tuple or any(type(code) is not RiskCode for code in self.ntc):
            raise ValueError("RECON_NTC")

    def _copy_links(self) -> None:
        for name in ("tracked_keys", "held_keys"):
            keys = getattr(self, name)
            if type(keys) is not frozenset or any(
                type(k) is not InstrumentKey or k.venue is not self.venue_id for k in keys
            ):
                raise ValueError("RECON_LOCAL_SCOPE")
            cloned_keys = frozenset(
                _scoped(VenueScope(book=self.book, venue_id=self.venue_id, segment=k.segment), k)[1]
                for k in keys
            )
            object.__setattr__(self, name, cloned_keys)
        if type(self.journal_clients) is not frozenset:
            raise ValueError("RECON_LOCAL_TYPE")
        for binding in self.journal_clients:
            if type(binding) is not ClientBinding or (
                binding.scope.book,
                binding.scope.venue_id,
            ) != (self.book, self.venue_id):
                raise ValueError("RECON_LOCAL_SCOPE")
        object.__setattr__(
            self, "journal_clients", frozenset(replace(b) for b in self.journal_clients)
        )

    def _copy_facts(self) -> None:
        for name, fact_kind in (
            ("stop_facts", StopFact),
            ("liquidation", LiquidationFact),
            ("funding", FundingFact),
            ("contracts", ContractFact),
        ):
            rows = getattr(self, name)
            if type(rows) is not tuple or any(type(r) is not fact_kind for r in rows):
                raise ValueError("RECON_LOCAL_TYPE")
            for row in rows:
                if (row.scope.book, row.scope.venue_id, row.key.segment) != (
                    self.book,
                    self.venue_id,
                    row.scope.segment,
                ):
                    raise ValueError("RECON_LOCAL_SCOPE")
            object.__setattr__(self, name, tuple(replace(r) for r in rows))

    def _copy_history(self) -> None:
        if type(self.fill_ids) is not frozenset:
            raise ValueError("RECON_FILL_ID")
        for identity in self.fill_ids:
            if type(identity) is not tuple or len(identity) != _PAIR_SIZE:
                raise ValueError("RECON_FILL_ID")
            key, trade_id = identity
            if type(key) is not InstrumentKey or key.venue is not self.venue_id:
                raise ValueError("RECON_FILL_SCOPE")
            _text(trade_id)
        object.__setattr__(
            self,
            "fill_ids",
            frozenset(
                (
                    _scoped(
                        VenueScope(book=self.book, venue_id=self.venue_id, segment=k.segment), k
                    )[1],
                    tid,
                )
                for k, tid in self.fill_ids
            ),
        )
        if type(self.previous_reads) is not tuple or any(
            type(r) is not ReadSet for r in self.previous_reads
        ):
            raise ValueError("RECON_READ_TYPE")
        previous = tuple(replace(r) for r in self.previous_reads)
        if any((r.book, r.venue_id) != (self.book, self.venue_id) for r in previous):
            raise ValueError("RECON_ACCOUNT_SCOPE")
        if any(
            (
                a.observed_mono_ns >= b.started_mono_ns or a.boot_id != b.boot_id
                for a, b in pairwise(previous)
            )
        ):
            raise ValueError("RECON_READ_ORDER")
        object.__setattr__(self, "previous_reads", previous)

    def _copy_protection_context(self) -> None:
        if type(self.quarantines) is not tuple or any(
            type(q) is not Quarantine for q in self.quarantines
        ):
            raise ValueError("RECON_QUARANTINE_TYPE")
        quarantines = tuple(replace(q) for q in self.quarantines)
        if any(
            (q.binding.scope.book, q.binding.scope.venue_id) != (self.book, self.venue_id)
            for q in quarantines
        ):
            raise ValueError("RECON_QUARANTINE_SCOPE")
        if type(self.take_profit_requirements) is not tuple or any(
            type(r) is not TakeProfitRequirement for r in self.take_profit_requirements
        ):
            raise ValueError("RECON_TP_REQUIREMENT")
        requirements = tuple(replace(r) for r in self.take_profit_requirements)
        if any(
            (r.scope.book, r.scope.venue_id) != (self.book, self.venue_id) for r in requirements
        ):
            raise ValueError("RECON_TP_SCOPE")
        ids = [(r.scope, r.key, r.trade_id) for r in requirements]
        if len(set(ids)) != len(ids):
            raise ValueError("RECON_DUPLICATE_TP_REQUIREMENT")
        object.__setattr__(self, "quarantines", quarantines)
        object.__setattr__(self, "take_profit_requirements", requirements)
        self._copy_exposures()

    def _copy_exposures(self) -> None:
        if type(self.intent_exposures) is not tuple or any(
            type(e) is not IntentExposure for e in self.intent_exposures
        ):
            raise ValueError("RECON_EXPOSURE_TYPE")
        exposures = tuple(replace(e) for e in self.intent_exposures)
        if any((e.scope.book, e.scope.venue_id) != (self.book, self.venue_id) for e in exposures):
            raise ValueError("RECON_EXPOSURE_SCOPE")
        intents = [e.intent_id for e in exposures]
        cids = [(e.scope, e.key, cid) for e in exposures for cid in e.client_ids]
        if len(set(intents)) != len(intents) or len(set(cids)) != len(cids):
            raise ValueError("RECON_DUPLICATE_EXPOSURE")
        object.__setattr__(self, "intent_exposures", exposures)


def _key_order(key: InstrumentKey) -> tuple[str, str]:
    return (key.segment.value, key.symbol)


def ownership(
    binding: ClientBinding | None, local: ReconLocalState, read: ReadSet
) -> ReconOwnership:
    """A prefix is shape only; only full scoped journal/SENT membership establishes ownership."""
    if binding is None:
        return ReconOwnership.FOREIGN
    binding = replace(binding)
    if (binding.scope.book, binding.scope.venue_id) != (local.book, local.venue_id):
        raise ValueError("RECON_ACCOUNT_SCOPE")
    if binding in local.journal_clients:
        return ReconOwnership.OWN
    if (
        binding.role in {ClientIdRole.GPS, ClientIdRole.GFL, ClientIdRole.GFD}
        and binding in read.sbox_sent_cids
    ):
        return ReconOwnership.GUARD_BACKSTOP
    return ReconOwnership.ORPHAN_OURS


def _binding(scope: VenueScope, key: InstrumentKey, cid: str | None) -> ClientBinding | None:
    if cid is None or classify_client_id(cid) is not Ownership.OWN:
        return None
    if cid[3] != _BOOK[scope.book]:
        return None
    return ClientBinding(scope, key, cid)


class ProtectionKind(StrEnum):
    VERIFIED = "VERIFIED"
    MISSING = "MISSING"
    INVALID = "INVALID"
    UNKNOWN = "UNKNOWN"
    FLAT = "FLAT"


@dataclass(frozen=True, slots=True)
class ProtectionJoin:
    kind: ProtectionKind
    stop_price: Decimal | None
    keep_id: str | None
    duplicate_ids: tuple[str, ...]
    guard_ids: tuple[str, ...]
    actions: tuple[RepairAction, ...]


@dataclass(frozen=True, slots=True)
class _StopAssessment:
    candidate: tuple[Decimal, str, bool] | None = None
    incomplete: bool = False
    invalid: bool = False


def _attributable_trade(local: ReconLocalState, position: VenuePosition) -> TradeRecord | None:
    """One native current trade relation; equal quantities alone establish no ownership.

    The trade's open quantity (entry fills less its own reduce, stop and take-profit
    fills) is compared, so a partly reduced trade stays verifiable and repairable.
    """
    active = [
        t
        for t in local.trades
        if (t.scope, t.key) == (position.scope, position.key) and t.state is not TradeState.CLOSED
    ]
    if len(active) != 1:
        return None
    trade = active[0]
    if (
        position.signed_quantity == 0
        or trade.family is not position.family
        or trade.open_quantity != abs(position.signed_quantity)
        or trade.entry_side is not (Side.BUY if position.signed_quantity > 0 else Side.SELL)
    ):
        return None
    if not any(
        ClientBinding(position.scope, position.key, cid) in local.journal_clients
        for cid in trade.entry_client_ids
    ):
        return None
    return trade


def _protection_position(
    local: ReconLocalState, read: ReadSet, key: InstrumentKey
) -> VenuePosition | ProtectionKind:
    scope, key = _scoped(
        VenueScope(book=local.book, venue_id=local.venue_id, segment=key.segment), key
    )
    packet = read.segment(scope)
    if packet is None or scope.venue_id is not VenueId.BINANCE:
        return ProtectionKind.UNKNOWN
    positions, orders, algos = (
        _rows(packet.positions, VenuePosition),
        _rows(packet.orders, VenueOrder),
        _rows(packet.algos, VenueAlgo),
    )
    if positions is None or orders is None or algos is None:
        return ProtectionKind.UNKNOWN
    at_key = [p for p in positions if p.key == key]
    if len(at_key) > 1:
        return ProtectionKind.UNKNOWN
    if not at_key or at_key[0].signed_quantity == 0:
        return ProtectionKind.FLAT
    position = at_key[0]
    return (
        position
        if _attributable_trade(local, position) is not None and position.family.is_known
        else ProtectionKind.UNKNOWN
    )


def _stop_assessment(
    local: ReconLocalState, read: ReadSet, position: VenuePosition, row: VenueOrder | VenueAlgo
) -> _StopAssessment:
    identifier = row.algo_id if isinstance(row, VenueAlgo) else row.order_id
    active = (
        row.status is AlgoStatus.NEW
        if isinstance(row, VenueAlgo)
        else row.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
    )
    stop_type = row.algo_type if isinstance(row, VenueAlgo) else row.order_type
    owner = ownership(_binding(row.scope, row.key, row.client_id), local, read)
    if (
        row.key != position.key
        or stop_type is not AlgoType.STOP_MARKET
        or (not active)
        or (owner not in {ReconOwnership.OWN, ReconOwnership.GUARD_BACKSTOP})
    ):
        return _StopAssessment()
    fact = next(
        (
            f
            for f in local.stop_facts
            if (f.scope, f.key, f.identifier) == (row.scope, row.key, identifier)
        ),
        None,
    )
    if fact is None:
        return _StopAssessment(incomplete=True)
    trigger = row.trigger_price if isinstance(row, VenueAlgo) else fact.trigger_price
    working = row.working_type.value if isinstance(row, VenueAlgo) else fact.working_type
    close_position = row.close_position if isinstance(row, VenueAlgo) else fact.close_position
    reduce_only = row.reduce_only if row.reduce_only is not None else fact.reduce_only
    if (
        trigger is None
        or fact.price_protect is None
        or close_position is None
        or (reduce_only is None and (not close_position))
        or (working is None)
        or (position.mark_price is None)
        or (row.family is not position.family)
        or (
            isinstance(row, VenueAlgo)
            and fact.trigger_price is not None
            and (fact.trigger_price != trigger)
        )
    ):
        return _StopAssessment(incomplete=True)
    long = position.signed_quantity > 0
    right_side = row.side is (OrderSide.SELL if long else OrderSide.BUY)
    covers = close_position or (
        reduce_only and row.quantity is not None and (row.quantity >= abs(position.signed_quantity))
    )
    loss_side = 0 < trigger < position.mark_price if long else trigger > position.mark_price
    outside_liquidation = position.liquidation_price is None or (
        trigger > position.liquidation_price if long else trigger < position.liquidation_price
    )
    if (
        not right_side
        or not covers
        or working != WorkingType.MARK_PRICE.value
        or fact.price_protect
        or (not loss_side)
        or (not outside_liquidation)
    ):
        return _StopAssessment(invalid=True)
    return _StopAssessment(candidate=(trigger, identifier, owner is ReconOwnership.GUARD_BACKSTOP))


def _verified_join(
    local: ReconLocalState, position: VenuePosition, candidates: list[tuple[Decimal, str, bool]]
) -> ProtectionJoin:
    long = position.signed_quantity > 0
    candidates.sort(key=lambda c: (-c[0] if long else c[0], c[1]))
    keep = candidates[0]
    floors = [
        t.stop.trigger_price
        for t in local.trades
        if (t.scope, t.key) == (position.scope, position.key)
    ]
    floor = (max(floors) if long else min(floors)) if floors else None
    duplicate_ids = tuple(
        sorted(
            c[1]
            for c in candidates[1:]
            if not c[2] and floor is not None and (c[0] <= floor if long else c[0] >= floor)
        )
    )
    actions = tuple(
        RepairAction(
            RepairKind.CANCEL_BY_ID,
            position.scope,
            position.key,
            identity,
            None,
            after_protection_verified=True,
        )
        for identity in duplicate_ids
    )
    return ProtectionJoin(
        ProtectionKind.VERIFIED,
        keep[0],
        keep[1],
        duplicate_ids,
        tuple(sorted(c[1] for c in candidates if c[2])),
        actions,
    )


def protection_join(local: ReconLocalState, read: ReadSet, key: InstrumentKey) -> ProtectionJoin:
    """RC-P: complete position plus both stores, native valid stop and actual missing fields.

    UNKNOWN never produces a placement. Duplicate cancellation needs a known
    protection floor; guard/tighter stops never receive a core cancellation.
    This bounded verifier currently covers the Binance VALID_STOP form only.
    """
    local, read = (replace(local), replace(read))
    if (local.book, local.venue_id) != (read.book, read.venue_id):
        raise ValueError("RECON_ACCOUNT_SCOPE")
    position = _protection_position(local, read, key)
    if isinstance(position, ProtectionKind):
        return ProtectionJoin(position, None, None, (), (), ())
    packet = read.segment(position.scope)
    if packet is None:
        raise ValueError("RECON_PROTECTION_PACKET")
    orders, algos = (_rows(packet.orders, VenueOrder), _rows(packet.algos, VenueAlgo))
    if orders is None or algos is None:
        raise ValueError("RECON_PROTECTION_PACKET")
    rows: tuple[VenueOrder | VenueAlgo, ...] = (*orders, *algos)
    assessments = [_stop_assessment(local, read, position, row) for row in rows]
    candidates = [a.candidate for a in assessments if a.candidate is not None]
    if candidates:
        return _verified_join(local, position, candidates)
    if any(a.incomplete for a in assessments):
        return ProtectionJoin(ProtectionKind.UNKNOWN, None, None, (), (), ())
    kind = ProtectionKind.INVALID if any(a.invalid for a in assessments) else ProtectionKind.MISSING
    return ProtectionJoin(
        kind,
        None,
        None,
        (),
        (),
        (
            RepairAction(
                RepairKind.PROTECT, position.scope, key, None, abs(position.signed_quantity)
            ),
        ),
    )


def _flat_confirmed(
    local: ReconLocalState,
    read: ReadSet,
    scope: VenueScope,
    key: InstrumentKey,
    policy: ReconPolicy,
) -> bool | None:
    previous = (
        local.previous_reads[-(policy.flat_reads_required - 1) :]
        if policy.flat_reads_required > 1
        else ()
    )
    # Inspect every available required read before classifying history shortage.
    # A failed current read must remain UNKNOWN even without a previous sample.
    last = -1
    flat: list[bool] = []
    for sample in (*previous, read):
        if sample.boot_id != read.boot_id or sample.started_mono_ns <= last:
            return None
        packet = sample.segment(scope)
        if (
            packet is None
            or _rows(packet.orders, VenueOrder) is None
            or _rows(packet.algos, VenueAlgo) is None
        ):
            return None
        positions = _rows(packet.positions, VenuePosition)
        if positions is None:
            return None
        at_key = [p for p in positions if p.key == key]
        if len(at_key) > 1:
            return None
        flat.append(not any(p.signed_quantity != 0 for p in at_key))
        last = sample.observed_mono_ns
    return len(previous) + 1 == policy.flat_reads_required and all(flat)


def _stop_rows(
    packet: SegmentReads, key: InstrumentKey
) -> tuple[VenueOrder | VenueAlgo, ...] | None:
    orders, algos = _rows(packet.orders, VenueOrder), _rows(packet.algos, VenueAlgo)
    if orders is None or algos is None:
        return None
    rows: tuple[VenueOrder | VenueAlgo, ...] = (*orders, *algos)
    return tuple(
        r
        for r in rows
        if r.key == key
        and (r.algo_type if isinstance(r, VenueAlgo) else r.order_type)
        in {AlgoType.STOP_MARKET, AlgoType.STOP, AlgoType.TRAILING_STOP_MARKET}
    )


def _quarantine_stop(local: ReconLocalState, row: VenueOrder | VenueAlgo) -> bool | None:
    held = [
        q
        for q in local.quarantines
        if q.entry_hold
        and (q.binding.scope, q.binding.key, q.family) == (row.scope, row.key, row.family)
    ]
    if not held:
        return False
    links = [
        a
        for a in local.algos
        if (a.scope, a.key, a.family, a.request.client_id)
        == (row.scope, row.key, row.family, row.client_id)
    ]
    if len(links) != 1 or links[0].entry_client_id is None:
        return None
    return any(q.binding.client_id == links[0].entry_client_id for q in held)


def _core_owned_stop(local: ReconLocalState, read: ReadSet, row: VenueOrder | VenueAlgo) -> bool:
    binding = _binding(row.scope, row.key, row.client_id)
    if binding is None or binding.role in {ClientIdRole.GPS, ClientIdRole.GFL, ClientIdRole.GFD}:
        return False
    return ownership(binding, local, read) is ReconOwnership.OWN


def orphan_stop_check(
    local: ReconLocalState, read: ReadSet, key: InstrumentKey, policy: ReconPolicy
) -> OrphanStopCheck:
    """RC-P06: by-ID cleanup only after complete consecutive flat reads.

    Q03 holds remain protected by an actual native entry link. Missing links are
    UNKNOWN and kept. EX63 armed/preplace is VOID under C-32, never built here.
    Guard backstops remain the safe-box owner's cleanup responsibility.
    """
    local, read, policy = replace(local), replace(read), replace(policy)
    scope, key = _scoped(
        VenueScope(book=local.book, venue_id=local.venue_id, segment=key.segment), key
    )
    if (local.book, local.venue_id) != (read.book, read.venue_id):
        raise ValueError("RECON_ACCOUNT_SCOPE")
    packet = read.segment(scope)
    rows = None if packet is None else _stop_rows(packet, key)
    if rows is None:
        return OrphanStopCheck(OrphanStopState.UNKNOWN, ())
    ours = [r for r in rows if _core_owned_stop(local, read, r)]
    if not ours:
        return OrphanStopCheck(OrphanStopState.CLEAR, ())
    flat = _flat_confirmed(local, read, scope, key, policy)
    if flat is None:
        return OrphanStopCheck(OrphanStopState.UNKNOWN, ())
    if not flat:
        return OrphanStopCheck(OrphanStopState.PENDING_FLAT, ())
    return _orphan_stop_actions(local, ours)


def _orphan_stop_actions(
    local: ReconLocalState, rows: list[VenueOrder | VenueAlgo]
) -> OrphanStopCheck:
    actions: list[RepairAction] = []
    retained: list[str] = []
    unknown = False
    for row in rows:
        identity = row.algo_id if isinstance(row, VenueAlgo) else row.order_id
        active = (
            row.status is AlgoStatus.NEW
            if isinstance(row, VenueAlgo)
            else row.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
        )
        hold = _quarantine_stop(local, row)
        if hold is not False or not active or not row.family.is_known:
            retained.append(identity)
            unknown |= hold is None or not active or not row.family.is_known
            continue
        actions.append(
            RepairAction(
                RepairKind.CANCEL_BY_ID,
                row.scope,
                row.key,
                identity,
                None,
                target_store=OrderStore.ALGO if isinstance(row, VenueAlgo) else OrderStore.ORDER,
            )
        )
    state = (
        OrphanStopState.UNKNOWN
        if unknown
        else OrphanStopState.RETAINED
        if retained
        else OrphanStopState.ORPHAN
    )
    return OrphanStopCheck(state, tuple(actions), tuple(sorted(retained)))


def _tp_native_fields(
    local: ReconLocalState, row: VenueOrder | VenueAlgo
) -> tuple[Decimal, str] | None:
    if isinstance(row, VenueAlgo):
        if row.trigger_price is None or row.working_type is WorkingType.UNKNOWN:
            return None
        return row.trigger_price, row.working_type.value
    fact = next(
        (
            f
            for f in local.stop_facts
            if (f.scope, f.key, f.identifier) == (row.scope, row.key, row.order_id)
        ),
        None,
    )
    if (
        fact is None
        or fact.trigger_price is None
        or fact.working_type in {None, "UNKNOWN"}
        or fact.close_position is not False
    ):
        return None
    return fact.trigger_price, fact.working_type


def _tp_level_known(
    local: ReconLocalState,
    row: VenueOrder | VenueAlgo,
    trade: TradeRecord,
    level: TakeProfitPlan,
    read: ReadSet,
) -> bool | None:
    if (
        ownership(_binding(row.scope, row.key, row.client_id), local, read)
        is not ReconOwnership.OWN
    ):
        return False
    links = [
        a
        for a in local.algos
        if (a.scope, a.key, a.family, a.request.client_id)
        == (row.scope, row.key, row.family, row.client_id)
        and a.entry_client_id in trade.entry_client_ids
    ]
    if len(links) != 1:
        return None
    request = links[0].request
    active = (
        row.status is AlgoStatus.NEW
        if isinstance(row, VenueAlgo)
        else row.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
    )
    if (
        not active
        or request.algo_type is not AlgoType.TAKE_PROFIT_MARKET
        or request.side is not row.side
        or request.quantity != row.quantity
        or request.reduce_only is not True
        or request.close_position is not False
    ):
        return None
    native_type = row.algo_type if isinstance(row, VenueAlgo) else row.order_type
    if (
        row.reduce_only is None
        or (isinstance(row, VenueAlgo) and row.close_position is None)
        or native_type is AlgoType.UNKNOWN
    ):
        return None
    fields = _tp_native_fields(local, row)
    if fields is None:
        return None
    trigger, working = fields
    return (
        row.family is trade.family
        and row.side is (Side.SELL if trade.entry_side is Side.BUY else Side.BUY)
        and row.quantity == level.quantity
        and trigger == level.trigger_price == request.trigger_price
        and working == request.working_type.value
        and row.reduce_only is True
        and (not isinstance(row, VenueAlgo) or row.close_position is False)
    )


def take_profit_check(local: ReconLocalState, read: ReadSet, key: InstrumentKey) -> TakeProfitCheck:
    """RC-P08 advisory only: explicit native levels, no INV-01/entry gate or TP writer."""
    local, read = replace(local), replace(read)
    scope, key = _scoped(
        VenueScope(book=local.book, venue_id=local.venue_id, segment=key.segment), key
    )
    packet = read.segment(scope)
    if packet is None or (local.book, local.venue_id) != (read.book, read.venue_id):
        return TakeProfitCheck(key, TakeProfitState.UNKNOWN, (), ())
    return _take_profit_packet(local, read, packet, key)


def _take_profit_packet(
    local: ReconLocalState, read: ReadSet, packet: SegmentReads, key: InstrumentKey
) -> TakeProfitCheck:
    positions, orders, algos = (
        _rows(packet.positions, VenuePosition),
        _rows(packet.orders, VenueOrder),
        _rows(packet.algos, VenueAlgo),
    )
    if positions is None or orders is None or algos is None:
        return TakeProfitCheck(key, TakeProfitState.UNKNOWN, (), ())
    at_key = [p for p in positions if p.key == key]
    trade = _attributable_trade(local, at_key[0]) if len(at_key) == 1 else None
    requirement = next(
        (
            r
            for r in local.take_profit_requirements
            if trade is not None
            and (r.scope, r.key, r.trade_id) == (packet.scope, key, trade.trade_id)
        ),
        None,
    )
    if trade is None or requirement is None:
        return TakeProfitCheck(key, TakeProfitState.UNKNOWN, (), ())
    if not requirement.levels:
        return TakeProfitCheck(key, TakeProfitState.NOT_REQUIRED, (), ())
    with localcontext(_ARITHMETIC):
        if sum((r.quantity for r in requirement.levels), Decimal(0)) > trade.filled_quantity:
            return TakeProfitCheck(key, TakeProfitState.UNKNOWN, (), ())
    return _observe_take_profits(local, read, packet, trade, requirement)


def _conditional_identity(row: VenueOrder | VenueAlgo) -> tuple[str, str]:
    return ("ALGO", row.algo_id) if isinstance(row, VenueAlgo) else ("ORDER", row.order_id)


def _tp_candidate(local: ReconLocalState, trade: TradeRecord, row: VenueOrder | VenueAlgo) -> bool:
    native_type = row.algo_type if isinstance(row, VenueAlgo) else row.order_type
    if native_type is AlgoType.TAKE_PROFIT_MARKET:
        return True
    if native_type is not AlgoType.UNKNOWN:
        return False
    binding = _binding(row.scope, row.key, row.client_id)
    if binding is None or binding not in local.journal_clients:
        return False
    return any(
        (a.scope, a.key, a.family, a.request.client_id)
        == (row.scope, row.key, row.family, row.client_id)
        and a.entry_client_id in trade.entry_client_ids
        and a.request.algo_type is AlgoType.TAKE_PROFIT_MARKET
        for a in local.algos
    )


def _observe_take_profits(
    local: ReconLocalState,
    read: ReadSet,
    packet: SegmentReads,
    trade: TradeRecord,
    requirement: TakeProfitRequirement,
) -> TakeProfitCheck:
    orders, algos = _rows(packet.orders, VenueOrder), _rows(packet.algos, VenueAlgo)
    if orders is None or algos is None:
        return TakeProfitCheck(requirement.key, TakeProfitState.UNKNOWN, (), ())
    all_rows: tuple[VenueOrder | VenueAlgo, ...] = (*orders, *algos)
    rows = [
        r
        for r in all_rows
        if r.key == requirement.key
        and _tp_candidate(local, trade, r)
        and (
            r.status
            in {AlgoStatus.NEW, AlgoStatus.TRIGGERING, AlgoStatus.TRIGGERED, AlgoStatus.UNKNOWN}
            if isinstance(r, VenueAlgo)
            else r.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED, OrderStatus.UNKNOWN}
        )
    ]
    missing: list[TakeProfitPlan] = []
    used: set[tuple[str, str]] = set()
    for level in requirement.levels:
        available = [r for r in rows if _conditional_identity(r) not in used]
        known = [_tp_level_known(local, r, trade, level, read) for r in available]
        if True in known:
            used.add(_conditional_identity(available[known.index(True)]))
        elif None in known:
            return TakeProfitCheck(requirement.key, TakeProfitState.UNKNOWN, (), ())
        else:
            missing.append(level)
    if not missing:
        return TakeProfitCheck(requirement.key, TakeProfitState.VERIFIED, (), ())
    action = RepairAction(
        RepairKind.NOTIFY_AI, requirement.scope, requirement.key, trade.trade_id, None
    )
    return TakeProfitCheck(requirement.key, TakeProfitState.MISSING, tuple(missing), (action,))


def _snapshot_signature(packet: SegmentReads) -> tuple[object, ...] | None:
    orders, algos = (_rows(packet.orders, VenueOrder), _rows(packet.algos, VenueAlgo))
    positions = _rows(packet.positions, VenuePosition)
    if orders is None or algos is None or positions is None:
        return None
    return (
        tuple(
            sorted(
                (
                    r.key.segment.value,
                    r.key.symbol,
                    r.order_id,
                    r.client_id or "",
                    r.status.value,
                    r.quantity,
                    r.executed_quantity,
                )
                for r in orders
            )
        ),
        tuple(
            sorted(
                (
                    r.key.segment.value,
                    r.key.symbol,
                    r.algo_id,
                    r.client_id or "",
                    r.status.value,
                    r.quantity,
                    r.trigger_price,
                )
                for r in algos
            )
        ),
        tuple(sorted((r.key.segment.value, r.key.symbol, r.signed_quantity) for r in positions)),
    )


def _stable(local: ReconLocalState, read: ReadSet, scope: VenueScope, policy: ReconPolicy) -> bool:
    if policy.stable_reads_required < _MIN_STABLE_READS:
        return False
    previous = local.previous_reads[-(policy.stable_reads_required - 1) :]
    if len(previous) != policy.stable_reads_required - 1:
        return False
    packet = read.segment(scope)
    signature = None if packet is None else _snapshot_signature(packet)
    if signature is None:
        return False
    last = -1
    for old in (*previous, read):
        if old.boot_id != read.boot_id or old.started_mono_ns <= last:
            return False
        old_packet = old.segment(scope)
        if old_packet is None or _snapshot_signature(old_packet) != signature:
            return False
        last = old.observed_mono_ns
    return True


@dataclass(frozen=True, slots=True)
class _VerdictDetails:
    cid: str | None = None
    incident: bool = False
    freeze: bool = True


_DEFAULT_DETAILS: Final = _VerdictDetails()
_DEFAULT_POLICY: Final = ReconPolicy()


class _Comparison:
    def __init__(self, local: ReconLocalState, read: ReadSet, policy: ReconPolicy) -> None:
        self.local, self.read, self.policy = (local, read, policy)
        self.verdicts: list[ReconVerdict] = []
        self.actions: list[RepairAction] = []
        self.blocked: set[InstrumentKey] = set()
        self.read_keys: set[InstrumentKey] = set()
        self.ntc = set(local.ntc)
        self.account_hold = not read.full
        self.void_live = False
        self.halted = False
        self.exchange_fault = False
        self.order_updates: list[OrderRecord] = []
        self.algo_updates: list[AlgoRecord] = []
        self.take_profits: list[TakeProfitCheck] = []

    def emit(
        self,
        rule: DriftRule,
        scope: VenueScope,
        key: InstrumentKey | None,
        kind: ReconKind,
        row: str,
        *,
        details: _VerdictDetails = _DEFAULT_DETAILS,
    ) -> None:
        self.verdicts.append(
            ReconVerdict(rule, scope, key, details.cid, kind, row, details.incident)
        )
        if kind is not ReconKind.MATCH and details.freeze:
            self.ntc.add(RiskCode.RECONCILIATION_PENDING)
            if key is None:
                self.account_hold = True
            else:
                self.blocked.add(key)
                self.read_keys.add(key)


@dataclass(frozen=True, slots=True)
class _ReadView:
    packet: SegmentReads
    stable: bool
    orders: tuple[VenueOrder, ...] | None
    algos: tuple[VenueAlgo, ...] | None
    positions: tuple[VenuePosition, ...] | None
    fills: tuple[VenueFill, ...] | None
    history: tuple[VenueOrder, ...] | None
    balances: tuple[VenueBalance, ...] | None
    configs: tuple[VenueConfig, ...] | None
    income: tuple[VenueIncome, ...] | None

    @property
    def scope(self) -> VenueScope:
        return self.packet.scope

    @property
    def listing(self) -> ContractVenue:
        return self.scope.segment

    @property
    def observed_orders(self) -> tuple[VenueOrder, ...]:
        return () if self.orders is None else self.orders

    @property
    def historical_orders(self) -> tuple[VenueOrder, ...]:
        return () if self.history is None else self.history


def _read_view(c: _Comparison, packet: SegmentReads) -> _ReadView:
    view = _ReadView(
        packet,
        _stable(c.local, c.read, packet.scope, c.policy),
        _rows(packet.orders, VenueOrder),
        _rows(packet.algos, VenueAlgo),
        _rows(packet.positions, VenuePosition),
        _rows(packet.fills, VenueFill),
        _rows(packet.all_orders, VenueOrder),
        _rows(packet.balances, VenueBalance),
        _rows(packet.configs, VenueConfig),
        _rows(packet.income, VenueIncome),
    )
    for rows, identity in (
        (view.orders, "order_id"),
        (view.algos, "algo_id"),
        (view.positions, "key"),
        (view.fills, "trade_id"),
        (view.balances, "asset"),
    ):
        if rows is not None:
            ids = [(getattr(r, "key", None), getattr(r, identity)) for r in rows]
            if len(set(ids)) != len(ids):
                raise ValueError("RECON_DUPLICATE_NATIVE_ID")
    for rows, rule in (
        (view.orders, DriftRule.D1),
        (view.algos, DriftRule.D9),
        (view.positions, DriftRule.D2),
    ):
        if rows is None:
            c.emit(rule, view.scope, None, ReconKind.UNKNOWN, "RC-02:required-read")
    # H4-D1 (7.3 "UNKNOWN (a read failed: never 'missing', never 'flat')", 7.2 L-E): a history
    # read that was made and failed proves nothing about its window, so the read is UNKNOWN and
    # holds the account (fail closed); a read that was not made (None) is judged by nobody.
    history_reads: tuple[tuple[object, object, DriftRule, str], ...] = (
        (packet.all_orders, view.history, DriftRule.D1, "RC-02:all-orders"),
        (packet.all_algos, _rows(packet.all_algos, VenueAlgo), DriftRule.D9, "RC-02:all-algos"),
        (packet.force_orders, _rows(packet.force_orders, VenueFill), DriftRule.D2, "RC-02:force"),
        (packet.income, view.income, DriftRule.D5, "RC-02:income"),
    )
    for captured, read_rows, rule, table_row in history_reads:
        if captured is not None and read_rows is None:
            c.emit(rule, view.scope, None, ReconKind.UNKNOWN, table_row)
    return view


def _order_table(row: VenueOrder) -> str:
    if row.status is OrderStatus.FILLED:
        table = "RC-D01"
    elif row.status is OrderStatus.PARTIALLY_FILLED:
        table = "RC-D02"
    elif row.status in {OrderStatus.CANCELED, OrderStatus.EXPIRED, OrderStatus.EXPIRED_IN_MATCH}:
        table = "RC-D03" if row.executed_quantity else "RC-D04"
    elif row.status is OrderStatus.REJECTED:
        table = "RC-D05"
    else:
        table = "D1"
    return table


def _compare_order(c: _Comparison, v: _ReadView, old: OrderRecord) -> None:
    if old.scope != v.scope:
        return
    lookup = next(
        (
            r
            for r in v.packet.by_id
            if (r.key, r.client_id, r.family) == (old.key, old.client_id, old.family)
        ),
        None,
    )
    matching = [
        r
        for r in (*v.observed_orders, *v.historical_orders)
        if (r.key, r.client_id) == (old.key, old.client_id)
    ]
    if (
        lookup is not None
        and lookup.result.outcome.data_trustworthy
        and (lookup.result.snapshot is not None)
    ):
        matching = [lookup.result.snapshot]
    if not matching:
        c.emit(
            DriftRule.D1,
            v.scope,
            old.key,
            ReconKind.UNKNOWN,
            "RC-D09",
            details=_VerdictDetails(cid=old.client_id),
        )
        return
    row = matching[0]
    if any(r != row for r in matching) or (row.family, row.quantity) != (old.family, old.quantity):
        c.emit(
            DriftRule.D1,
            v.scope,
            old.key,
            ReconKind.MISMATCH,
            "RC-D11",
            details=_VerdictDetails(cid=old.client_id, incident=True),
        )
        return
    if row.status is OrderStatus.UNKNOWN:
        c.emit(
            DriftRule.D1,
            v.scope,
            old.key,
            ReconKind.UNKNOWN,
            "RC-D11",
            details=_VerdictDetails(cid=old.client_id, incident=True),
        )
        return
    if (
        lookup is not None
        and lookup.result.outcome.data_trustworthy
        and (lookup.result.snapshot is not None)
    ):
        accepted_outcome = lookup.result.outcome
    elif v.packet.orders is not None and v.orders is not None and (row in v.orders):
        accepted_outcome = v.packet.orders.result.outcome
    elif v.packet.all_orders is not None and v.history is not None:
        accepted_outcome = v.packet.all_orders.result.outcome
    else:
        raise ValueError("RECON_ORDER_READ_SOURCE")
    result = VenueResult(accepted_outcome, row)
    updated, effects = apply_evidence(
        old,
        OrderEvidence(
            EvidenceSource.QUERY,
            v.scope,
            old.key,
            old.family,
            old.client_id,
            c.read.observed_mono_ns,
            result=result,
        ),
    )
    c.order_updates.append(updated)
    incident = any(e.kind.value == "INCIDENT" for e in effects)
    same = old.state == updated.state and old.cumulative_quantity == updated.cumulative_quantity
    kind = ReconKind.MATCH if same else ReconKind.DRIFT if v.stable else ReconKind.PENDING
    if incident:
        kind = ReconKind.MISMATCH
    table = _order_table(row)
    c.emit(
        DriftRule.D1,
        v.scope,
        old.key,
        kind,
        table,
        details=_VerdictDetails(
            cid=old.client_id, incident=incident, freeze=not v.stable or incident
        ),
    )
    if not same:
        c.actions.append(RepairAction(RepairKind.ADOPT_ORDER, v.scope, old.key, row.order_id, None))


def _compare_algo(c: _Comparison, v: _ReadView, old_algo: AlgoRecord) -> None:
    if old_algo.request.scope != v.scope:
        return
    actual_algos = (
        []
        if v.algos is None
        else [
            r
            for r in v.algos
            if (r.key, r.client_id) == (old_algo.request.key, old_algo.request.client_id)
        ]
    )
    if len(actual_algos) != 1:
        c.emit(
            DriftRule.D1,
            v.scope,
            old_algo.request.key,
            ReconKind.UNKNOWN,
            "RC-D06",
            details=_VerdictDetails(cid=old_algo.request.client_id),
        )
        return
    actual_algo = actual_algos[0]
    if actual_algo.family is not old_algo.family:
        raise ValueError("RECON_FAMILY")
    if v.packet.algos is None:
        raise ValueError("RECON_ALGO_READ_SOURCE")
    updated_algo, _effects_algo = apply_algo_evidence(
        old_algo,
        AlgoEvidence(
            EvidenceSource.QUERY,
            v.scope,
            actual_algo.key,
            old_algo.family,
            old_algo.request.client_id,
            c.read.observed_mono_ns,
            result=VenueResult(v.packet.algos.result.outcome, actual_algo),
        ),
    )
    c.algo_updates.append(updated_algo)
    kind = ReconKind.MATCH if old_algo.state == updated_algo.state else ReconKind.PENDING
    if actual_algo.status is AlgoStatus.UNKNOWN:
        kind = ReconKind.UNKNOWN
    c.emit(
        DriftRule.D1,
        v.scope,
        actual_algo.key,
        kind,
        "RC-D07" if actual_algo.status is AlgoStatus.FINISHED else "RC-D06",
        details=_VerdictDetails(cid=actual_algo.client_id),
    )


def _compare_liquidation(
    c: _Comparison,
    v: _ReadView,
    key: InstrumentKey,
    actual_position: VenuePosition | None,
    *,
    unexplained: bool,
) -> None:
    for liq in (f for f in c.local.liquidation if f.key == key):
        if (
            actual_position is None
            or actual_position.liquidation_price is None
            or actual_position.mark_price is None
        ):
            c.emit(DriftRule.D4, v.scope, key, ReconKind.UNKNOWN, "D4")
            continue
        with localcontext(_ARITHMETIC):
            discrepancy = (
                abs(actual_position.liquidation_price - liq.estimated_price) / liq.estimated_price
            )
            distance = (
                abs(actual_position.mark_price - actual_position.liquidation_price)
                / actual_position.mark_price
            )
            close = discrepancy > c.policy.liquidation_fraction and distance < liq.required_distance
            qty = abs(actual_position.signed_quantity) * liq.reduce_fraction
        c.emit(DriftRule.D4, v.scope, key, ReconKind.DRIFT if close else ReconKind.MATCH, "D4")
        if (close and qty > 0 and (not unexplained)) and _attributable_trade(
            c.local, actual_position
        ) is not None:
            c.actions.append(RepairAction(RepairKind.LIQ_REDUCE, v.scope, key, None, qty))


def _compare_protection_extras(
    c: _Comparison, v: _ReadView, key: InstrumentKey, actual_qty: Decimal
) -> None:
    if actual_qty == 0:
        cleanup = orphan_stop_check(c.local, c.read, key, c.policy)
        if cleanup.state is not OrphanStopState.CLEAR:
            c.emit(
                DriftRule.D9,
                v.scope,
                key,
                ReconKind.UNKNOWN
                if cleanup.state is OrphanStopState.UNKNOWN
                else ReconKind.PENDING
                if cleanup.state is OrphanStopState.PENDING_FLAT
                else ReconKind.DRIFT
                if cleanup.actions
                else ReconKind.MATCH,
                "RC-P06",
            )
            c.actions.extend(cleanup.actions)
    else:
        tp = take_profit_check(c.local, c.read, key)
        c.take_profits.append(tp)
        c.actions.extend(tp.actions)


def _protection_unknown_past_resolve(c: _Comparison, position: VenuePosition) -> bool:
    """RC-P02 escalation: a known, attributable position whose cover stayed UNKNOWN.

    Only the bounded Binance VALID_STOP verifier can say UNKNOWN for a stop store; an
    unattributable (possibly foreign) position is never protected (N11).
    """
    since = c.local.unresolved_since_mono_ns
    return (
        since is not None
        and since <= c.read.observed_mono_ns
        and c.read.observed_mono_ns - since >= c.policy.max_resolve_ns
        and position.scope.venue_id is VenueId.BINANCE
        and position.family.is_known
        and _attributable_trade(c.local, position) is not None
    )


def _explaining_fill(c: _Comparison, v: _ReadView, key: InstrumentKey, fill: VenueFill) -> bool:
    """D2 "explained by userTrades": our own fill, a guard close sbox SENT (AMENDMENT 5 E3),
    or the exchange's delivery or delist settlement (H4-D4, PLAN 7.5 D15 "no alarm"; the
    adapter's EXCHANGE_SETTLEMENT ownership of a settlement_autoclose- fill, never the prefix of
    a foreign row)."""
    if fill.ownership is Ownership.EXCHANGE_SETTLEMENT:
        return True
    owner = ownership(_binding(v.scope, key, fill.client_id), c.local, c.read)
    return owner in {ReconOwnership.OWN, ReconOwnership.GUARD_BACKSTOP}


def _position_elsewhere(c: _Comparison, v: _ReadView, key: InstrumentKey) -> bool:
    """H4-D5 (PLAN 7.5 D3 "Elsewhere: record only"): the symbol is one we neither trade nor
    hold and nothing of ours is on it, in the journal or in a complete read of the open orders,
    the open algos, allOrders and userTrades. An unread store is never proof that nothing of
    ours is there (fail closed: the position is then judged by D2)."""
    local = c.local
    if v.orders is None or v.algos is None or v.history is None or v.fills is None:
        return False
    if key in local.tracked_keys | local.held_keys:
        return False
    ours = (
        {row.key for row in local.positions}
        | {row.key for row in local.trades}
        | {row.key for row in local.orders}
        | {row.key for row in local.intent_exposures}
        | {row.key for row in local.stop_facts}
        | {row.request.key for row in local.algos}
        | {row.binding.key for row in local.quarantines}
        | {row.key for row in local.journal_clients}
    )
    if key in ours:
        return False
    rows: tuple[VenueOrder | VenueAlgo | VenueFill, ...] = (
        *v.orders,
        *v.algos,
        *v.history,
        *v.fills,
    )
    return not any(
        row.key == key and classify_client_id(row.client_id) is Ownership.OWN for row in rows
    )


def _compare_position(c: _Comparison, v: _ReadView, key: InstrumentKey) -> None:
    old_position = next((p for p in c.local.positions if p.key == key), None)
    actual_position = (
        None if v.positions is None else next((p for p in v.positions if p.key == key), None)
    )
    if v.positions is None:
        c.emit(DriftRule.D2, v.scope, key, ReconKind.UNKNOWN, "RC-O07")
        return
    old_qty = Decimal(0) if old_position is None else old_position.signed_quantity
    actual_qty = Decimal(0) if actual_position is None else actual_position.signed_quantity
    if old_qty == 0 and actual_qty != 0 and _position_elsewhere(c, v, key):
        # H4-D5 (PLAN 7.5 D3): a foreign position on a symbol we neither trade nor hold is
        # recorded only: no freeze, no NTC, no EXCHANGE_FAULT input, never touched (N11).
        c.emit(DriftRule.D3, v.scope, key, ReconKind.MATCH, "RC-O03:position-elsewhere")
        return
    unexplained = False
    if old_qty != actual_qty and v.fills is None:
        # H4-D7 (PLAN 7.3 UNKNOWN, 7.5 D2): with userTrades unread the change can be neither
        # explained nor called unexplained: D2 UNKNOWN (the symbol frozen, the position state
        # unknown), never MISMATCH, and no EXCHANGE_FAULT input from a failed read. Repairs
        # stay withheld as for an unexplained change (fail closed).
        unexplained = True
        c.emit(
            DriftRule.D2,
            v.scope,
            key,
            ReconKind.UNKNOWN,
            "RC-O06" if actual_qty == 0 else "RC-O07",
        )
        c.ntc.add(RiskCode.UNKNOWN_POSITION_STATE)
    elif old_qty != actual_qty and v.fills is not None:
        with localcontext(_ARITHMETIC):
            explained_delta = sum(
                (
                    f.quantity if f.side is OrderSide.BUY else -f.quantity
                    for f in v.fills
                    if f.key == key
                    and (key, f.trade_id) not in c.local.fill_ids
                    and _explaining_fill(c, v, key, f)
                ),
                Decimal(0),
            )
        explained = old_qty + explained_delta == actual_qty
        unexplained = not explained
        c.emit(
            DriftRule.D2,
            v.scope,
            key,
            ReconKind.DRIFT
            if explained and v.stable
            else ReconKind.PENDING
            if explained
            else ReconKind.MISMATCH,
            "RC-O04" if old_qty == 0 and explained else "RC-O06" if actual_qty == 0 else "RC-O07",
            details=_VerdictDetails(incident=not explained, freeze=not v.stable or not explained),
        )
        if explained:
            c.actions.append(RepairAction(RepairKind.ADOPT_TRADE, v.scope, key, None, None))
        else:
            c.ntc.add(RiskCode.UNKNOWN_POSITION_STATE)
            c.exchange_fault = True
    else:
        c.emit(DriftRule.D2, v.scope, key, ReconKind.MATCH, "D2")
    if actual_qty and actual_position is not None:
        protection = protection_join(c.local, c.read, key)
        if protection.kind is ProtectionKind.VERIFIED:
            c.emit(
                DriftRule.D9,
                v.scope,
                key,
                ReconKind.MATCH,
                "RC-P07" if protection.duplicate_ids else "RC-P01",
            )
            c.actions.extend(protection.actions)
        else:
            escalate = (
                protection.kind is ProtectionKind.UNKNOWN
                and not unexplained
                and _protection_unknown_past_resolve(c, actual_position)
            )
            c.emit(
                DriftRule.D9,
                v.scope,
                key,
                ReconKind.UNKNOWN
                if protection.kind is ProtectionKind.UNKNOWN and not escalate
                else ReconKind.MISMATCH,
                "RC-P02:max-resolve"
                if escalate
                else "RC-P02"
                if protection.kind is ProtectionKind.UNKNOWN
                else "RC-P01",
            )
            if not unexplained:
                c.actions.extend(protection.actions)
            if escalate:
                # RC-P02: still UNKNOWN at recon.max_resolve_s is treated as P01 MISSING.
                c.actions.append(
                    RepairAction(RepairKind.PROTECT, v.scope, key, None, abs(actual_qty))
                )
    _compare_protection_extras(c, v, key, actual_qty)
    _compare_liquidation(c, v, key, actual_position, unexplained=unexplained)


def _compare_positions(c: _Comparison, v: _ReadView) -> None:
    keys = set(c.local.tracked_keys | c.local.held_keys)
    keys |= {p.key for p in c.local.positions if p.scope == v.scope}
    keys |= {t.key for t in c.local.trades if t.scope == v.scope}
    if v.positions is not None:
        keys |= {p.key for p in v.positions}
    keys |= {r.key for r in (*v.observed_orders, *(v.algos or ()))}
    for key in sorted((k for k in keys if k.segment is v.listing), key=_key_order):
        _compare_position(c, v, key)


def _exposure_executed(c: _Comparison, v: _ReadView, exposure: IntentExposure) -> Decimal:
    """Best known cumulative own entry quantity of one ti_ (orders, lookups, fills, OMS)."""
    executed: dict[str, Decimal] = dict.fromkeys(exposure.client_ids, Decimal(0))
    rows: list[VenueOrder] = [*v.observed_orders, *v.historical_orders]
    for lookup in v.packet.by_id:
        snapshot = lookup.result.snapshot
        if lookup.result.outcome.data_trustworthy and type(snapshot) is VenueOrder:
            rows.append(snapshot)
    for row in rows:
        if row.key == exposure.key and row.client_id in executed:
            cid = row.client_id
            executed[cid] = max(executed[cid], row.executed_quantity)
    for order in c.local.orders:
        if (order.scope, order.key) == (exposure.scope, exposure.key) and (
            order.client_id in executed
        ):
            executed[order.client_id] = max(executed[order.client_id], order.cumulative_quantity)
    with localcontext(_ARITHMETIC):
        if v.fills is not None:
            by_fill: dict[str, Decimal] = {}
            for fill in v.fills:
                if fill.key == exposure.key and fill.client_id in executed:
                    by_fill[fill.client_id] = by_fill.get(fill.client_id, Decimal(0)) + (
                        fill.quantity
                    )
            for cid, quantity in by_fill.items():
                executed[cid] = max(executed[cid], quantity)
        return sum(executed.values(), Decimal(0))


def _compare_exposure(c: _Comparison, v: _ReadView, exposure: IntentExposure) -> None:
    """N12/RC-O11: more than approved for one ti_ (working plus filled) is an INV-07 breach.

    Extra working orders are cancelled by id (earliest attempt kept first); a filled
    excess is closed reduce-only for exactly the excess, never beyond the position and
    never flipping it. The symbol freezes and the EXCHANGE_FAULT input is set.
    """
    if v.orders is None:
        return  # RC-02 already holds the account; a missing store proves nothing here.
    filled = _exposure_executed(c, v, exposure)
    working = sorted(
        (
            r
            for r in v.orders
            if r.key == exposure.key
            and r.client_id in exposure.client_ids
            and r.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
        ),
        key=lambda r: ((r.client_id or "")[4:6], r.client_id or "", r.order_id),
    )
    cancels: list[VenueOrder] = []
    with localcontext(_ARITHMETIC):
        allowed = exposure.approved_quantity - filled
        for row in working:
            remaining = row.quantity - row.executed_quantity
            if remaining <= allowed:
                allowed -= remaining
            else:
                cancels.append(row)
        excess = filled - exposure.approved_quantity
    if not cancels and excess <= 0:
        return
    c.emit(
        DriftRule.D2,
        v.scope,
        exposure.key,
        ReconKind.MISMATCH,
        "RC-O11",
        details=_VerdictDetails(incident=True),
    )
    c.exchange_fault = True
    c.actions.extend(
        RepairAction(
            RepairKind.CANCEL_BY_ID,
            v.scope,
            exposure.key,
            row.order_id,
            None,
            target_store=OrderStore.ORDER,
        )
        for row in cancels
    )
    if excess <= 0:
        return
    position = (
        None
        if v.positions is None
        else next((p for p in v.positions if p.key == exposure.key), None)
    )
    held = Decimal(0) if position is None else position.signed_quantity
    same_side = held > 0 if exposure.side is Side.BUY else held < 0
    if v.positions is None or not same_side:
        c.ntc.add(RiskCode.UNKNOWN_POSITION_STATE)
        return
    c.actions.append(
        RepairAction(RepairKind.REDUCE_EXCESS, v.scope, exposure.key, None, min(excess, abs(held)))
    )


def _compare_ownership(c: _Comparison, v: _ReadView) -> None:
    ownership_rows: tuple[VenueOrder | VenueAlgo, ...] = (
        *v.observed_orders,
        *(() if v.algos is None else v.algos),
    )
    for observed_row in ownership_rows:
        key = observed_row.key
        owner = ownership(_binding(v.scope, key, observed_row.client_id), c.local, c.read)
        native_id = (
            observed_row.order_id if isinstance(observed_row, VenueOrder) else observed_row.algo_id
        )
        if owner is ReconOwnership.FOREIGN:
            # PLAN 7.5 D3 "foreign position or order ... Elsewhere: record only": a foreign
            # order is ours to judge on a symbol we trade or hold, or beside a position that is
            # not one recorded only (H4-D5 ``_position_elsewhere``, which fails closed on an
            # unread store). A foreign position's own resting order elsewhere is recorded.
            positioned = any(
                p.key == key and p.signed_quantity
                for p in (() if v.positions is None else v.positions)
            )
            relevant = key in c.local.tracked_keys | c.local.held_keys or (
                positioned and not _position_elsewhere(c, v, key)
            )
            c.emit(
                DriftRule.D3,
                v.scope,
                key,
                ReconKind.MISMATCH if relevant else ReconKind.MATCH,
                "RC-O03",
                details=_VerdictDetails(incident=relevant, freeze=relevant),
            )
        elif owner is ReconOwnership.GUARD_BACKSTOP:
            c.ntc.add(RiskCode.GUARD_BACKSTOP)
            c.emit(
                DriftRule.D14,
                v.scope,
                key,
                ReconKind.MATCH,
                "AMEND5:SENT-guard",
                details=_VerdictDetails(cid=observed_row.client_id),
            )
            c.actions.append(RepairAction(RepairKind.ADOPT_ORDER, v.scope, key, native_id, None))
        elif owner is ReconOwnership.ORPHAN_OURS:
            c.emit(
                DriftRule.D14,
                v.scope,
                key,
                ReconKind.MISMATCH,
                "RC-O02",
                details=_VerdictDetails(cid=observed_row.client_id, incident=True),
            )
            c.ntc.add(RiskCode.EXCHANGE_INCONSISTENT)
            c.exchange_fault = True
            binding = _binding(v.scope, key, observed_row.client_id)
            role = None if binding is None else binding.role
            c.actions.append(
                RepairAction(
                    RepairKind.CANCEL_BY_ID if role in _ENTRY_ROLES else RepairKind.ADOPT_ORDER,
                    v.scope,
                    key,
                    native_id,
                    None,
                )
            )
    if v.fills is None:
        c.emit(DriftRule.D10, v.scope, None, ReconKind.UNKNOWN, "D10:missing-fills")
    else:
        c.emit(DriftRule.D10, v.scope, None, ReconKind.MATCH, "D10:exact-native-trade-id")
        for fill in v.fills:
            owner = ownership(_binding(v.scope, fill.key, fill.client_id), c.local, c.read)
            if owner is ReconOwnership.GUARD_BACKSTOP:
                c.ntc.add(RiskCode.GUARD_BACKSTOP)


_WITHDRAW_REASONS: Final = frozenset({"WITHDRAW", "ADMIN_WITHDRAW"})
# The documented ACCOUNT_UPDATE "m" reason types (UM and CM user-data stream pages); "bc"
# is the balance change except PnL and commission. Any other or missing reason explains
# nothing.
_ACCOUNT_REASONS: Final = frozenset(
    {
        "DEPOSIT",
        "WITHDRAW",
        "ORDER",
        "FUNDING_FEE",
        "WITHDRAW_REJECT",
        "ADJUSTMENT",
        "INSURANCE_CLEAR",
        "ADMIN_DEPOSIT",
        "ADMIN_WITHDRAW",
        "MARGIN_TRANSFER",
        "MARGIN_TYPE_CHANGE",
        "ASSET_TRANSFER",
        "OPTIONS_PREMIUM_FEE",
        "OPTIONS_SETTLE_PROFIT",
        "AUTO_EXCHANGE",
        "COIN_SWAP_DEPOSIT",
        "COIN_SWAP_WITHDRAW",
    }
)


def _compare_funds_outflow(c: _Comparison, v: _ReadView) -> None:
    """D5/RC-O09/INV-15: a WITHDRAW event halts and voids LIVE whatever the tolerance."""
    if any(e.reason_raw in _WITHDRAW_REASONS for e in v.packet.account_events):
        c.emit(
            DriftRule.D5,
            v.scope,
            None,
            ReconKind.MISMATCH,
            "RC-O09:withdraw",
            details=_VerdictDetails(incident=True),
        )
        c.ntc.add(RiskCode.WITHDRAWAL_PERMISSION_DETECTED)
        c.halted, c.void_live = (True, True)


def _explained_flows(v: _ReadView, asset: str) -> tuple[Decimal, ...]:
    """The independent explanations of a balance change over this read window."""
    flows: list[Decimal] = []
    with localcontext(_ARITHMETIC):
        changes = [
            row.balance_change
            for event in v.packet.account_events
            if event.reason_raw in _ACCOUNT_REASONS and event.balances is not None
            for row in event.balances
            if row.asset == asset and row.balance_change is not None
        ]
        if changes:
            flows.append(sum(changes, Decimal(0)))
        if v.income is not None:
            rows = {
                (r.transaction_id, r.income_type, r.asset, r.amount, r.event_time_ms)
                for r in v.income
                if r.asset == asset
            }
            if rows:
                flows.append(sum((row[3] for row in rows), Decimal(0)))
    return tuple(flows)


def _compare_wallet(c: _Comparison, v: _ReadView) -> None:
    _compare_funds_outflow(c, v)
    if v.balances is None:
        c.emit(DriftRule.D5, v.scope, None, ReconKind.UNKNOWN, "RC-O09")
    for pool in (p for p in c.local.expected_pools if p.venue is v.listing):
        actual_balance = (
            None
            if v.balances is None
            else next((b for b in v.balances if b.asset == pool.asset), None)
        )
        if actual_balance is None or c.local.equity is None:
            c.emit(DriftRule.D5, v.scope, None, ReconKind.UNKNOWN, "RC-O09")
            continue
        with localcontext(_ARITHMETIC):
            tolerance = max(c.policy.balance_fraction * c.local.equity, c.policy.balance_min_units)
            delta = actual_balance.wallet_balance - pool.wallet_balance
            explained = abs(delta) > tolerance and any(
                abs(delta - flow) <= tolerance for flow in _explained_flows(v, pool.asset)
            )
        if abs(delta) <= tolerance:
            c.emit(DriftRule.D5, v.scope, None, ReconKind.MATCH, "RC-O09")
        elif explained:
            # Explained by an ACCOUNT_UPDATE reason or income: adopt; the flows are booked
            # by the P4 day ledger owner.
            c.emit(
                DriftRule.D5,
                v.scope,
                None,
                ReconKind.DRIFT,
                "RC-O09:explained",
                details=_VerdictDetails(freeze=False),
            )
            c.actions.append(
                RepairAction(RepairKind.ADOPT_BALANCE, v.scope, None, pool.asset, None)
            )
        elif v.packet.income is not None and v.income is None:
            # PLAN 7.3 "UNKNOWN (a read failed: never 'missing')": the income read was made and
            # failed, so a change no account event explains is neither explained nor
            # unexplained: D5 UNKNOWN (the account held, fail closed), no EXCHANGE_INCONSISTENT
            # and no incident from a read failure. An income read never made (a packet without
            # one) is judged as before; a FULL run always makes it beside the balances read.
            c.emit(DriftRule.D5, v.scope, None, ReconKind.UNKNOWN, "RC-O09")
        else:
            # Unexplained: hold, NTC.EXCHANGE_INCONSISTENT, HALTED at recon.max_resolve_s.
            c.emit(
                DriftRule.D5,
                v.scope,
                None,
                ReconKind.MISMATCH,
                "RC-O09",
                details=_VerdictDetails(incident=True),
            )
            c.ntc.add(RiskCode.EXCHANGE_INCONSISTENT)


def _compare_configs(c: _Comparison, v: _ReadView) -> None:
    if v.configs is None:
        c.emit(DriftRule.D6, v.scope, None, ReconKind.UNKNOWN, "RC-O10")
    for expected in (c for c in c.local.expected_configs if c.scope == v.scope):
        actual_config = (
            None
            if v.configs is None
            else next(
                (c for c in v.configs if (c.kind, c.key) == (expected.kind, expected.key)), None
            )
        )
        for field, rule in (("leverage", DriftRule.D6), ("margin_type", DriftRule.D7)):
            wanted = getattr(expected, field)
            if wanted is None:
                continue
            got = None if actual_config is None else getattr(actual_config, field)
            kind = (
                ReconKind.UNKNOWN
                if got is None
                else ReconKind.MATCH
                if got == wanted
                else ReconKind.DRIFT
            )
            c.emit(rule, v.scope, expected.key, kind, "RC-O10")
            if kind is ReconKind.DRIFT:
                is_flat = v.positions is not None and (
                    not any(
                        p.signed_quantity and (expected.key is None or p.key == expected.key)
                        for p in v.positions
                    )
                )
                no_ours = (
                    v.orders is not None
                    and v.algos is not None
                    and (
                        not any(
                            ownership(_binding(v.scope, r.key, r.client_id), c.local, c.read)
                            is not ReconOwnership.FOREIGN
                            and (expected.key is None or r.key == expected.key)
                            for r in cast(
                                "tuple[VenueOrder | VenueAlgo, ...]", (*v.orders, *v.algos)
                            )
                        )
                    )
                )
                c.actions.append(
                    RepairAction(
                        RepairKind.SETTING_CHECK
                        if is_flat and no_ours
                        else RepairKind.ADOPT_CONFIG,
                        v.scope,
                        expected.key,
                        None,
                        None,
                    )
                )


def _compare_funding_contracts(c: _Comparison, v: _ReadView) -> None:
    for funding in (f for f in c.local.funding if f.scope == v.scope):
        with localcontext(_ARITHMETIC):
            expected_amount = funding.rate * funding.notional
            tolerance = abs(expected_amount) * c.policy.funding_fraction
            wrong = abs(funding.actual_amount - expected_amount) > tolerance
        c.emit(
            DriftRule.D11,
            v.scope,
            funding.key,
            ReconKind.MISMATCH if wrong else ReconKind.MATCH,
            "D11",
            details=_VerdictDetails(incident=wrong, freeze=False),
        )
    for contract in (c for c in c.local.contracts if c.scope == v.scope):
        c.emit(
            DriftRule.D15,
            v.scope,
            contract.key,
            ReconKind.MATCH,
            "D15:adapter-delivery" if contract.delivered else "D15",
        )
        if contract.session_open is False:
            c.emit(DriftRule.D16, v.scope, contract.key, ReconKind.MATCH, "D16:closed-session")


def _compare_controls(c: _Comparison) -> None:
    scope = VenueScope(
        book=c.local.book,
        venue_id=c.local.venue_id,
        segment=min(SEGMENTS_OF[c.local.venue_id], key=lambda s: s.value),
    )
    modes = c.read.modes
    mode_unknown = modes is None or modes.one_way is None or modes.single_asset_ok is None
    unsupported = modes is None or modes.one_way is not True or modes.single_asset_ok is not True
    c.emit(
        DriftRule.D8,
        scope,
        None,
        ReconKind.UNKNOWN
        if mode_unknown
        else ReconKind.MISMATCH
        if unsupported
        else ReconKind.MATCH,
        "RC-O10",
    )
    if unsupported:
        c.ntc.add(RiskCode.ACCOUNT_MODE_UNSUPPORTED)
    locked = None if modes is None else modes.trading_locked
    c.emit(
        DriftRule.D12,
        scope,
        None,
        ReconKind.UNKNOWN if locked is None else ReconKind.MISMATCH if locked else ReconKind.MATCH,
        "D12",
    )
    permissions = c.read.permissions
    if permissions is None:
        c.emit(DriftRule.D13, scope, None, ReconKind.UNKNOWN, "D13")
    else:
        funds_access = permissions.withdraw is True or permissions.transfer is True
        if funds_access:
            c.emit(
                DriftRule.D13,
                scope,
                None,
                ReconKind.MISMATCH,
                "D13:funds-access",
                details=_VerdictDetails(incident=True),
            )
            c.ntc.add(RiskCode.WITHDRAWAL_PERMISSION_DETECTED)
            c.halted, c.void_live = (True, True)
        elif (
            permissions.trade is None
            or permissions.withdraw is None
            or permissions.transfer is None
        ):
            c.emit(DriftRule.D13, scope, None, ReconKind.UNKNOWN, "D13")
        elif permissions.trade is False or permissions.verdict is KeyVerdict.FAIL:
            c.emit(DriftRule.D13, scope, None, ReconKind.MISMATCH, "D13:permission-denied")
        elif permissions.verdict is KeyVerdict.UNKNOWN:
            c.emit(DriftRule.D13, scope, None, ReconKind.UNKNOWN, "D13")
        elif c.local.permissions is not None and permissions != c.local.permissions:
            c.emit(
                DriftRule.D13,
                scope,
                None,
                ReconKind.DRIFT,
                "D13:permissions-changed",
                details=_VerdictDetails(incident=True),
            )
        else:
            c.emit(DriftRule.D13, scope, None, ReconKind.MATCH, "D13")


def _comparison_result(c: _Comparison) -> ReconVerdicts:
    if (c.blocked or c.account_hold) and c.local.unresolved_since_mono_ns is not None:
        if c.read.observed_mono_ns < c.local.unresolved_since_mono_ns:
            raise ValueError("RECON_RESOLVE_WINDOW")
        if c.read.observed_mono_ns - c.local.unresolved_since_mono_ns >= c.policy.max_resolve_ns:
            c.halted = True
            c.ntc.add(RiskCode.RECONCILIATION_FAILED)
    ordered = tuple(
        sorted(
            c.verdicts,
            key=lambda v: (
                int(v.rule.value[1:]),
                v.scope.segment.value,
                "" if v.key is None else v.key.symbol,
                v.client_id or "",
                v.table_row,
            ),
        )
    )
    unique_actions = tuple(
        sorted(
            set(c.actions),
            key=lambda a: (
                a.scope.segment.value,
                "" if a.key is None else a.key.symbol,
                a.kind.value,
                a.target_id or "",
                "" if a.target_store is None else a.target_store.value,
            ),
        )
    )
    return ReconVerdicts(
        c.local.book,
        c.local.venue_id,
        c.read.as_of_utc_ns,
        ordered,
        frozenset(c.blocked),
        c.account_hold,
        catalogue_order(c.ntc),
        c.halted,
        c.void_live,
        unique_actions,
        tuple(sorted(c.read_keys, key=_key_order)),
        tuple(c.order_updates),
        tuple(c.algo_updates),
        tuple(c.take_profits),
        c.exchange_fault or c.halted,
    )


def compare(
    local: ReconLocalState, read: ReadSet, policy: ReconPolicy = _DEFAULT_POLICY
) -> ReconVerdicts:
    """D1..D16 exchange-truth proposals; no persistence, Risk call or dispatch."""
    if (
        type(local) is not ReconLocalState
        or type(read) is not ReadSet
        or type(policy) is not ReconPolicy
    ):
        raise ValueError("RECON_COMPARE_TYPE")
    local, read, policy = (replace(local), replace(read), replace(policy))
    if (local.book, local.venue_id) != (read.book, read.venue_id):
        raise ValueError("RECON_ACCOUNT_SCOPE")
    if local.previous_reads and (
        local.previous_reads[-1].boot_id != read.boot_id
        or local.previous_reads[-1].observed_mono_ns >= read.started_mono_ns
    ):
        raise ValueError("RECON_READ_ORDER")
    c = _Comparison(local, read, policy)
    for listing in sorted(SEGMENTS_OF[local.venue_id], key=lambda segment: segment.value):
        scope = VenueScope(book=local.book, venue_id=local.venue_id, segment=listing)
        packet = read.segment(scope)
        if packet is None:
            c.emit(DriftRule.D2, scope, None, ReconKind.UNKNOWN, "RC-02:missing-segment")
            continue
        v = _read_view(c, packet)
        for order in local.orders:
            _compare_order(c, v, order)
        for algo in local.algos:
            _compare_algo(c, v, algo)
        _compare_positions(c, v)
        for exposure in (e for e in local.intent_exposures if e.scope == scope):
            _compare_exposure(c, v, exposure)
        _compare_ownership(c, v)
        _compare_wallet(c, v)
        _compare_configs(c, v)
        _compare_funding_contracts(c, v)
    _compare_controls(c)
    return _comparison_result(c)


def repair_plan(verdicts: ReconVerdicts) -> RepairPlan:
    """No requests for a matching state; UNKNOWN carries queries, never a placement."""
    if type(verdicts) is not ReconVerdicts:
        raise ValueError("RECON_VERDICT_TYPE")
    return RepairPlan(verdicts.actions, verdicts.read_keys)


class AccountLifetime(StrEnum):
    EXCHANGE_ACCOUNT = "EXCHANGE_ACCOUNT"
    PERSISTENT_LEDGER = "PERSISTENT_LEDGER"
    PROCESS_LOCAL = "PROCESS_LOCAL"


@dataclass(frozen=True, slots=True)
class PositionRiskFact:
    """Actual AccountReader fields absent from VenuePosition; a native projection template.

    Quantity, direction and instrument must match the read; stop/trade ownership
    are derived below and must be absent here. The native validator owns all Risk
    input rules, including the ISOLATED wallet and leverage limits.
    """

    scope: VenueScope
    position: HeldPosition

    def __post_init__(self) -> None:
        scope = _copy_model(self.scope, VenueScope)
        position = _copy_model(self.position, HeldPosition)
        if (
            position.venue is not scope.segment
            or position.stop_price is not None
            or position.trade_ref is not None
        ):
            raise ValueError("RECON_PROJECTION_FACT")
        object.__setattr__(self, "scope", scope)
        object.__setattr__(self, "position", position)


@dataclass(frozen=True, slots=True, kw_only=True)
class AccountProjectionFacts:
    book: RiskBook
    venue_id: VenueId
    observed_mono_ns: int
    as_of_utc_ns: int
    lifetime: AccountLifetime
    lifetime_source: str
    pools: tuple[PoolBalance, ...]
    positions: tuple[PositionRiskFact, ...]
    working_entries: tuple[WorkingEntry, ...]
    settlement_pool: SettlementPool | None = None

    def __post_init__(self) -> None:
        if type(self.book) is not RiskBook or type(self.venue_id) is not VenueId:
            raise ValueError("RECON_ACCOUNT_SCOPE")
        _time(self.observed_mono_ns)
        _time(self.as_of_utc_ns)
        if type(self.lifetime) is not AccountLifetime:
            raise ValueError("RECON_LIFETIME")
        _text(self.lifetime_source)
        if (
            type(self.pools) is not tuple
            or type(self.positions) is not tuple
            or type(self.working_entries) is not tuple
        ):
            raise ValueError("RECON_PROJECTION_TYPE")
        pools = tuple(_copy_model(p, PoolBalance) for p in self.pools)
        entries = tuple(_copy_model(e, WorkingEntry) for e in self.working_entries)
        if any(p.venue not in SEGMENTS_OF[self.venue_id] for p in pools) or any(
            e.venue not in SEGMENTS_OF[self.venue_id] for e in entries
        ):
            raise ValueError("RECON_PROJECTION_SCOPE")
        if any(type(p) is not PositionRiskFact for p in self.positions):
            raise ValueError("RECON_PROJECTION_TYPE")
        positions = tuple(replace(p) for p in self.positions)
        if any((p.scope.book, p.scope.venue_id) != (self.book, self.venue_id) for p in positions):
            raise ValueError("RECON_PROJECTION_SCOPE")
        object.__setattr__(self, "pools", pools)
        object.__setattr__(self, "working_entries", entries)
        object.__setattr__(self, "positions", positions)
        if self.settlement_pool is not None:
            object.__setattr__(
                self, "settlement_pool", _copy_model(self.settlement_pool, SettlementPool)
            )


@dataclass(frozen=True, slots=True)
class AccountProjection:
    account: AccountState | None
    missing: tuple[str, ...]


class _Projection:
    def __init__(
        self,
        local: ReconLocalState,
        read: ReadSet,
        facts: AccountProjectionFacts,
        verdicts: ReconVerdicts,
    ) -> None:
        self.local, self.read, self.facts, self.verdicts = (local, read, facts, verdicts)
        self.missing: set[str] = set()
        self.positions: list[HeldPosition] = []
        self.entries: list[WorkingEntry] = []
        self.pools: list[PoolBalance] = []
        self.seen_position_facts: set[InstrumentKey] = set()
        self.seen_entries: set[str] = set()
        self.seen_pools: set[tuple[ContractVenue, str]] = set()


def _project_pool(c: _Projection, scope: VenueScope, balance: VenueBalance) -> None:
    pool = next(
        (p for p in c.facts.pools if (p.venue, p.asset) == (scope.segment, balance.asset)), None
    )
    if pool is None or balance.available_balance is None:
        c.missing.add(f"{scope.segment.value}:pool:{balance.asset}")
        return
    if (
        pool.wallet_balance != balance.wallet_balance
        or pool.available_balance != balance.available_balance
    ):
        raise ValueError("RECON_POOL_FACT_MISMATCH")
    c.pools.append(pool)
    c.seen_pools.add((scope.segment, balance.asset))


def same_read_position_config(read: ReadSet, row: VenuePosition) -> tuple[MarginType, int]:
    """Qualify absent Binance V3 fields from this exact read's symbol configuration.

    This is pure input agreement, never native receipt, freshness or permission
    authority. Missing/partial/foreign/conflicting input stays unavailable.
    """
    if (
        row.margin_type is not MarginType.UNKNOWN
        or row.scope.venue_id is not VenueId.BINANCE
    ):
        raise ValueError("RECON_POSITION_FACT_MISMATCH")
    def original_segment_operations() -> tuple[FunctionType, FunctionType]:
        segment_role = _NATIVE_SEGMENT_SUPPLIER
        segment_size = 7
        if type(segment_role) is not tuple or len(segment_role) != segment_size:
            raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        segment_current = segment_role[0]
        if (
            type(segment_current) is not FunctionType
            or _native_segment_operations is not segment_current
            or segment_current.__code__ is not segment_role[1]
            or segment_current.__globals__ is not segment_role[2]
            or segment_current.__closure__ is not segment_role[3]
            or segment_current.__defaults__ is not segment_role[5]
            or segment_current.__kwdefaults__ is not segment_role[6]
            or len(segment_current.__closure__ or ()) != len(segment_role[4])
            or any(cell.cell_contents is not value for cell, value in zip(segment_current.__closure__ or (), segment_role[4], strict=True))
        ):
            raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        try:
            guard_operation, model_operation = segment_current()
        except ValueError as refusal:
            raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from refusal
        if type(guard_operation) is not FunctionType or type(model_operation) is not FunctionType:
            raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        return guard_operation, model_operation
    _, margin_model_of = original_segment_operations()
    if margin_model_of(row.scope.segment) is not MarginModel.BINANCE_USDM:
        raise ValueError("RECON_POSITION_FACT_MISMATCH")
    packet = read.segment(row.scope)
    positions = _rows(None if packet is None else packet.positions, VenuePosition)
    if positions is None or sum(position == row for position in positions) != 1:
        raise ValueError("RECON_POSITION_FACT_MISMATCH")
    configs = _rows(None if packet is None else packet.configs, VenueConfig)
    matches = (
        []
        if configs is None
        else [
            config
            for config in configs
            if config.kind is ConfigKind.SYMBOL_CONFIG and config.key == row.key
        ]
    )
    if len(matches) != 1:
        raise ValueError("RECON_POSITION_FACT_MISMATCH")
    config = matches[0]
    if (
        config.margin_type is None
        or config.margin_type not in {MarginType.CROSSED, MarginType.ISOLATED}
        or config.leverage is None
        or (row.leverage is not None and row.leverage != config.leverage)
    ):
        raise ValueError("RECON_POSITION_FACT_MISMATCH")
    return config.margin_type, config.leverage


def _project_position(c: _Projection, scope: VenueScope, row: VenuePosition) -> None:
    if row.signed_quantity == 0:
        return
    supplement = next(
        (f for f in c.facts.positions if (f.scope, f.position.key) == (scope, row.key)), None
    )
    if supplement is None:
        c.missing.add(f"{scope.segment.value}:position:{row.key.symbol}")
        return
    original = supplement.position
    margin, leverage = row.margin_type, row.leverage
    if margin is MarginType.UNKNOWN and scope.venue_id is VenueId.BINANCE:
        def original_segment_operations() -> tuple[FunctionType, FunctionType]:
            segment_role = _NATIVE_SEGMENT_SUPPLIER
            segment_size = 7
            if type(segment_role) is not tuple or len(segment_role) != segment_size:
                raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
            segment_current = segment_role[0]
            if (
                type(segment_current) is not FunctionType
                or _native_segment_operations is not segment_current
                or segment_current.__code__ is not segment_role[1]
                or segment_current.__globals__ is not segment_role[2]
                or segment_current.__closure__ is not segment_role[3]
                or segment_current.__defaults__ is not segment_role[5]
                or segment_current.__kwdefaults__ is not segment_role[6]
                or len(segment_current.__closure__ or ()) != len(segment_role[4])
                or any(cell.cell_contents is not value for cell, value in zip(segment_current.__closure__ or (), segment_role[4], strict=True))
            ):
                raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
            try:
                guard_operation, model_operation = segment_current()
            except ValueError as refusal:
                raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from refusal
            if type(guard_operation) is not FunctionType or type(model_operation) is not FunctionType:
                raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
            return guard_operation, model_operation
        _, margin_model_of = original_segment_operations()
        if margin_model_of(scope.segment) is MarginModel.BINANCE_USDM:
            margin, leverage = same_read_position_config(c.read, row)
    if (original.direction, original.quantity, original.margin_asset, original.margin_type) != (
        PositionDirection.LONG if row.signed_quantity > 0 else PositionDirection.SHORT,
        abs(row.signed_quantity),
        row.margin_asset,
        margin,
    ):
        raise ValueError("RECON_POSITION_FACT_MISMATCH")
    if (
        (row.entry_price is not None and original.entry_price != row.entry_price)
        or (leverage is not None and original.leverage != leverage)
        or (
            row.liquidation_price is not None
            and row.liquidation_price > 0
            and (original.liquidation_price != row.liquidation_price)
        )
    ):
        raise ValueError("RECON_POSITION_FACT_MISMATCH")
    joined = protection_join(c.local, c.read, row.key)
    attributed_trade = _attributable_trade(c.local, row)
    trade_ref = None if attributed_trade is None else attributed_trade.trade_id
    payload = cast("dict[str, object]", _payload(original))
    payload["stop_price"] = joined.stop_price if joined.kind is ProtectionKind.VERIFIED else None
    payload["trade_ref"] = trade_ref
    c.positions.append(HeldPosition.model_validate(payload, strict=True))
    c.seen_position_facts.add(row.key)


def _project_entry(c: _Projection, scope: VenueScope, native: VenueOrder | VenueAlgo) -> None:
    entry_quantity: Decimal | None
    if isinstance(native, VenueOrder):
        active = native.status in {
            OrderStatus.NEW,
            OrderStatus.PARTIALLY_FILLED,
            OrderStatus.UNKNOWN,
        }
        reducing = native.reduce_only is True
        entry_quantity = native.quantity - native.executed_quantity
    else:
        active = native.status in {
            AlgoStatus.NEW,
            AlgoStatus.TRIGGERING,
            AlgoStatus.TRIGGERED,
            AlgoStatus.UNKNOWN,
        }
        reducing = native.reduce_only is True or native.close_position is True
        entry_quantity = native.quantity
    if not active or reducing:
        return
    if native.client_id is None:
        c.missing.add(f"{scope.segment.value}:entry-without-client-id")
        return
    entry = next(
        (
            e
            for e in c.facts.working_entries
            if (e.key, e.client_order_id) == (native.key, native.client_id)
        ),
        None,
    )
    if entry is None or entry_quantity is None:
        c.missing.add(f"{scope.segment.value}:entry:{native.client_id}")
        return
    if (entry.direction, entry.quantity) != (
        PositionDirection.LONG if native.side is Side.BUY else PositionDirection.SHORT,
        entry_quantity,
    ) or native.side not in {Side.BUY, Side.SELL}:
        raise ValueError("RECON_ENTRY_FACT_MISMATCH")
    if (
        isinstance(native, VenueOrder)
        and native.price is not None
        and (native.price > 0)
        and (entry.price != native.price)
    ):
        raise ValueError("RECON_ENTRY_FACT_MISMATCH")
    if entry.trade_ref is not None and (
        not any(
            t.trade_id == entry.trade_ref
            and t.key == native.key
            and (native.client_id in t.entry_client_ids)
            for t in c.local.trades
        )
    ):
        raise ValueError("RECON_ENTRY_TRADE_LINK")
    state = (
        WorkingEntryState.UNKNOWN if native.status.value == "UNKNOWN" else WorkingEntryState.WORKING
    )
    data = cast("dict[str, object]", _payload(entry))
    data["state"] = state
    c.entries.append(WorkingEntry.model_validate(data, strict=True))
    c.seen_entries.add(native.client_id)


def _project_segment(c: _Projection, listing: ContractVenue) -> None:
    scope = VenueScope(book=c.read.book, venue_id=c.read.venue_id, segment=listing)
    packet = c.read.segment(scope)
    if packet is None:
        c.missing.add(f"{listing.value}:segment")
        return
    observed_positions = _rows(packet.positions, VenuePosition)
    observed_orders = _rows(packet.orders, VenueOrder)
    observed_algos = _rows(packet.algos, VenueAlgo)
    balances = _rows(packet.balances, VenueBalance)
    if (
        observed_positions is None
        or observed_orders is None
        or observed_algos is None
        or (balances is None)
    ):
        c.missing.add(f"{listing.value}:exposure-read")
        return
    for balance in balances:
        _project_pool(c, scope, balance)
    for row in observed_positions:
        _project_position(c, scope, row)
    native_entries: tuple[VenueOrder | VenueAlgo, ...] = (*observed_orders, *observed_algos)
    for native in native_entries:
        _project_entry(c, scope, native)


def _projection_result(c: _Projection) -> AccountProjection:
    if (
        len(c.seen_position_facts) != len(c.facts.positions)
        or len(c.seen_entries) != len(c.facts.working_entries)
        or len(c.seen_pools) != len(c.facts.pools)
    ) and (not c.missing):
        raise ValueError("RECON_UNUSED_PROJECTION_FACT")
    if c.read.modes is None:
        c.missing.add("account:modes")
    if not c.read.full:
        c.missing.add("account:full-read")
    if c.missing:
        return AccountProjection(None, tuple(sorted(c.missing)))
    if c.read.modes is None:
        raise ValueError("RECON_PROJECTION_MODES")
    account = AccountState(
        as_of_utc_ns=c.read.as_of_utc_ns,
        venue_id=c.read.venue_id,
        durable=c.facts.lifetime is not AccountLifetime.PROCESS_LOCAL,
        reconciled=c.verdicts.consistent,
        pools=tuple(c.pools),
        positions=tuple(c.positions),
        working_entries=tuple(c.entries),
        modes=_copy_model(c.read.modes, AccountModes),
        settlement_pool=c.facts.settlement_pool,
    )
    return AccountProjection(account, ())


def build_account_state(
    local: ReconLocalState,
    read: ReadSet,
    facts: AccountProjectionFacts,
    verdicts: ReconVerdicts,
    *,
    policy: ReconPolicy = _DEFAULT_POLICY,
) -> AccountProjection:
    """H5-04: include all native exposure, require actual supplemental fields/lifetime.

    Missing facts make the projection unavailable; a complete exposure projection
    may remain reconciled=False. No zero wallet, entry, leverage or durable default.
    """
    if type(facts) is not AccountProjectionFacts or type(verdicts) is not ReconVerdicts:
        raise ValueError("RECON_PROJECTION_TYPE")
    local, read, facts = (replace(local), replace(read), replace(facts))
    if (facts.book, facts.venue_id, verdicts.book, verdicts.venue_id) != (
        read.book,
        read.venue_id,
        read.book,
        read.venue_id,
    ) or (local.book, local.venue_id) != (read.book, read.venue_id):
        raise ValueError("RECON_PROJECTION_SCOPE")
    if (facts.observed_mono_ns, facts.as_of_utc_ns, verdicts.as_of_utc_ns) != (
        read.observed_mono_ns,
        read.as_of_utc_ns,
        read.as_of_utc_ns,
    ):
        raise ValueError("RECON_PROJECTION_WINDOW")
    actual_verdicts = compare(local, read, policy)
    if verdicts != actual_verdicts:
        raise ValueError("RECON_PROJECTION_VERDICT")
    c = _Projection(local, read, facts, verdicts)
    for listing in sorted(SEGMENTS_OF[read.venue_id], key=lambda segment: segment.value):
        _project_segment(c, listing)
    return _projection_result(c)


class ReconResult(StrEnum):
    CONSISTENT = "CONSISTENT"
    REPAIRED = "REPAIRED"
    FROZEN = "FROZEN"
    HALTED = "HALTED"


@dataclass(frozen=True, slots=True, kw_only=True)
class ReconReport:
    report_id: str
    trigger: str
    scope: str
    book: RiskBook
    venue_id: VenueId
    exchange_corrected_as_of_utc_ns: int
    result: ReconResult
    verdicts: tuple[ReconVerdict, ...]
    ntc: tuple[RiskCode, ...]
    instructions: tuple[RepairAction, ...]
    actual_positions: tuple[VenuePosition, ...] | None
    actual_orders: tuple[VenueOrder, ...] | None
    balance_change_fractions: tuple[tuple[str, Decimal], ...] | None
    take_profits: tuple[TakeProfitCheck, ...] = ()


@dataclass(frozen=True, slots=True)
class ReportIdentity:
    report_id: str
    trigger: str
    scope: str

    def __post_init__(self) -> None:
        for value in (self.report_id, self.trigger, self.scope):
            _text(value)


def recon_report(
    identity: ReportIdentity,
    local: ReconLocalState,
    read: ReadSet,
    verdicts: ReconVerdicts,
    *,
    policy: ReconPolicy = _DEFAULT_POLICY,
) -> ReconReport:
    """Externally supplied identity; a repair proposal never reports REPAIRED."""
    if type(identity) is not ReportIdentity:
        raise ValueError("RECON_REPORT_IDENTITY")
    identity = replace(identity)
    read = replace(read)
    if compare(local, read, policy) != verdicts:
        raise ValueError("RECON_REPORT_VERDICT")
    if (verdicts.book, verdicts.venue_id, verdicts.as_of_utc_ns) != (
        read.book,
        read.venue_id,
        read.as_of_utc_ns,
    ):
        raise ValueError("RECON_REPORT_SCOPE")
    positions: list[VenuePosition] = []
    orders: list[VenueOrder] = []
    position_known, order_known = (True, True)
    for segment in read.segments:
        p, o = (_rows(segment.positions, VenuePosition), _rows(segment.orders, VenueOrder))
        if p is None:
            position_known = False
        else:
            positions.extend(p)
        if o is None:
            order_known = False
        else:
            orders.extend(o)
    complete_segments = {s.scope.segment for s in read.segments} == set(SEGMENTS_OF[read.venue_id])
    return ReconReport(
        report_id=identity.report_id,
        trigger=identity.trigger,
        scope=identity.scope,
        book=read.book,
        venue_id=read.venue_id,
        exchange_corrected_as_of_utc_ns=read.as_of_utc_ns,
        result=ReconResult.HALTED
        if verdicts.halted
        else ReconResult.CONSISTENT
        if verdicts.consistent
        else ReconResult.FROZEN,
        verdicts=verdicts.verdicts,
        ntc=verdicts.ntc,
        instructions=verdicts.actions,
        actual_positions=tuple(sorted(positions, key=lambda p: _key_order(p.key)))
        if position_known and complete_segments
        else None,
        actual_orders=tuple(sorted(orders, key=lambda o: (*_key_order(o.key), o.order_id)))
        if order_known and complete_segments
        else None,
        balance_change_fractions=None,
        take_profits=verdicts.take_profits,
    )


def event_after_snapshot(
    stamp: EventStamp, scope: VenueScope, snapshot_as_of_utc_ns: int
) -> bool | None:
    """RC-12 cut predicate only: cross-type ordering uses E, never transaction T.

    The actual read owner supplies this particular snapshot's corrected cut;
    a whole packet's later completion time cannot substitute for an earlier read.
    Missing E remains unknown. This helper does not apply/merge stream events.
    """
    stamp = _copy_model(stamp, EventStamp)
    scope = _copy_model(scope, VenueScope)
    if stamp.scope != scope:
        raise ValueError("RECON_EVENT_SCOPE")
    _time(snapshot_as_of_utc_ns)
    return (
        None
        if stamp.event_time_ms is None
        else stamp.event_time_ms * 1000000 > snapshot_as_of_utc_ns
    )


# RC12 inputs below are captured owner facts, not in-band credentials or authority.
type BufferedNativeEvent = (
    OrderEvent
    | AlgoEvent
    | AccountEvent
    | ConfigEvent
    | MarginCallEvent
    | TradeLiteHint
    | ListenKeyExpired
    | StreamState
)
_BUFFER_EVENT_TYPES: Final = (
    OrderEvent,
    AlgoEvent,
    AccountEvent,
    ConfigEvent,
    MarginCallEvent,
    TradeLiteHint,
    ListenKeyExpired,
    StreamState,
)


@dataclass(frozen=True, slots=True)
class StreamEpoch:
    scope: VenueScope
    boot_id: str
    generation: int | None
    buffering_started_mono_ns: int | None

    def __post_init__(self) -> None:
        object.__setattr__(self, "scope", _copy_model(self.scope, VenueScope))
        _text(self.boot_id)
        if self.generation is not None:
            _time(self.generation)
        if self.buffering_started_mono_ns is not None:
            _time(self.buffering_started_mono_ns)


@dataclass(frozen=True, slots=True)
class SnapshotCut:
    """One particular query's measured Clock envelope; never a packet's later completion."""

    epoch: StreamEpoch | None
    request_started_mono_ns: int
    received_mono_ns: int
    request_started_utc_ns: int
    received_utc_ns: int
    cut_utc_ns: int

    def __post_init__(self) -> None:
        if self.epoch is not None:
            if type(self.epoch) is not StreamEpoch:
                raise ValueError("RECON_STREAM_EPOCH")
            object.__setattr__(self, "epoch", replace(self.epoch))
        if _time(self.request_started_mono_ns) > _time(self.received_mono_ns):
            raise ValueError("RECON_QUERY_WINDOW")
        if (
            not _time(self.request_started_utc_ns)
            <= _time(self.cut_utc_ns)
            <= _time(self.received_utc_ns)
        ):
            raise ValueError("RECON_QUERY_CUT")


@dataclass(frozen=True, slots=True)
class BufferedEvent:
    epoch: StreamEpoch | None
    event: BufferedNativeEvent

    def __post_init__(self) -> None:
        if self.epoch is not None:
            if type(self.epoch) is not StreamEpoch:
                raise ValueError("RECON_STREAM_EPOCH")
            object.__setattr__(self, "epoch", replace(self.epoch))
        if type(self.event) not in _BUFFER_EVENT_TYPES:
            raise ValueError("RECON_UNRECOGNIZED_EVENT_MODEL")
        object.__setattr__(self, "event", _copy_model(self.event, type(self.event)))


def _copy_stream_read[T: VenueOrder | VenueAlgo](read: ReadObservation[T]) -> ReadObservation[T]:
    if type(read) is not ReadObservation:
        raise ValueError("RECON_STREAM_READ")
    binding = ClientBinding(read.scope, read.key, read.client_id)
    if type(read.family) is not ContractFamily or not read.family.is_known:
        raise ValueError("RECON_FAMILY")
    _time(read.observed_mono_ns)
    result = _copy_result(read.result)
    return replace(read, scope=binding.scope, key=binding.key, result=result)


@dataclass(frozen=True, slots=True)
class OrderStreamSnapshot:
    record: OrderRecord
    read: ReadObservation[VenueOrder]
    cut: SnapshotCut | None

    def __post_init__(self) -> None:
        if type(self.record) is not OrderRecord:
            raise ValueError("RECON_STREAM_ORDER")
        held = ReconLocalState(
            book=self.record.scope.book, venue_id=self.record.scope.venue_id, orders=(self.record,)
        )
        object.__setattr__(self, "record", held.orders[0])
        object.__setattr__(self, "read", _copy_stream_read(self.read))
        if self.cut is not None:
            if type(self.cut) is not SnapshotCut:
                raise ValueError("RECON_QUERY_CUT")
            object.__setattr__(self, "cut", replace(self.cut))


@dataclass(frozen=True, slots=True)
class AlgoStreamSnapshot:
    record: AlgoRecord
    read: ReadObservation[VenueAlgo]
    cut: SnapshotCut | None

    def __post_init__(self) -> None:
        if type(self.record) is not AlgoRecord:
            raise ValueError("RECON_STREAM_ALGO")
        held = ReconLocalState(
            book=self.record.scope.book, venue_id=self.record.scope.venue_id, algos=(self.record,)
        )
        object.__setattr__(self, "record", held.algos[0])
        object.__setattr__(self, "read", _copy_stream_read(self.read))
        if self.cut is not None:
            if type(self.cut) is not SnapshotCut:
                raise ValueError("RECON_QUERY_CUT")
            object.__setattr__(self, "cut", replace(self.cut))


@dataclass(frozen=True, slots=True)
class BufferJoinLimits:
    """Actual injected source-age limits; this model ratifies no new default."""

    max_read_age_ns: int
    max_event_age_ns: int

    def __post_init__(self) -> None:
        if _time(self.max_read_age_ns) == 0 or _time(self.max_event_age_ns) == 0:
            raise ValueError("RECON_STREAM_AGE_LIMIT")


class StreamJoinCode(StrEnum):
    REST_APPLIED = "REST_APPLIED"
    SUPERSEDED = "SUPERSEDED_BY_THIS_REST_CUT"
    APPLIED = "APPLIED_NATIVE_REDUCER"
    DUPLICATE = "DUPLICATE"
    UNKNOWN_CONTEXT = "UNKNOWN_CONTEXT"
    UNKNOWN_CUT = "UNKNOWN_QUERY_CUT"
    STALE_SOURCE = "STALE_SOURCE"
    UNKNOWN_TIME = "UNKNOWN_EXCHANGE_E"
    UNKNOWN_BINDING = "UNKNOWN_BINDING"
    CONFLICTING_DUPLICATE = "CONFLICTING_DUPLICATE"
    NATIVE_UNRESOLVED = "NATIVE_UNRESOLVED"
    UNSUPPORTED_PROJECTION = "NATIVE_PARTIAL_PROJECTION_REQUIRES_READ"
    FULL_RESYNC = "LIFECYCLE_REQUIRES_FULL_RESYNC"


@dataclass(frozen=True, slots=True)
class StreamJoinNote:
    code: StreamJoinCode
    buffered: BufferedEvent | None
    client_id: str | None
    incident: bool = False


@dataclass(frozen=True, slots=True)
class StreamReducerEffects:
    """Unexecuted native reducer data, retained for the actual runtime owner."""

    client_id: str
    buffered: BufferedEvent | None
    order_effects: tuple[OrderEffect, ...] = ()
    algo_effects: tuple[AlgoEffect, ...] = ()


@dataclass(frozen=True, slots=True)
class BufferedStreamJoin:
    """Snapshot and stream facts remain distinct; no reconstructed full account/authority."""

    authoritative_orders: tuple[OrderStreamSnapshot, ...]
    authoritative_algos: tuple[AlgoStreamSnapshot, ...]
    orders: tuple[OrderRecord, ...]
    algos: tuple[AlgoRecord, ...]
    events: tuple[BufferedEvent, ...]
    notes: tuple[StreamJoinNote, ...]
    authoritative_fills: tuple["FillStreamSnapshot", ...]
    confirmed_fills: tuple[VenueFill, ...]
    reducer_effects: tuple[StreamReducerEffects, ...]

    @property
    def unresolved(self) -> bool:
        resolved = {
            StreamJoinCode.REST_APPLIED,
            StreamJoinCode.SUPERSEDED,
            StreamJoinCode.APPLIED,
            StreamJoinCode.DUPLICATE,
        }
        return any(note.incident or note.code not in resolved for note in self.notes)


@dataclass(frozen=True, slots=True)
class FillStreamSnapshot:
    read: CapturedRead[tuple[VenueFill, ...]]
    cut: SnapshotCut | None

    def __post_init__(self) -> None:
        if type(self.read) is not CapturedRead:
            raise ValueError("RECON_STREAM_READ")
        read = replace(self.read)
        _rows(read, VenueFill)
        object.__setattr__(self, "read", read)
        if self.cut is not None:
            if type(self.cut) is not SnapshotCut:
                raise ValueError("RECON_QUERY_CUT")
            object.__setattr__(self, "cut", replace(self.cut))


@dataclass(frozen=True, slots=True)
class BufferedStreamInput:
    epoch: StreamEpoch | None
    orders: tuple[OrderStreamSnapshot, ...]
    algos: tuple[AlgoStreamSnapshot, ...]
    fills: tuple[FillStreamSnapshot, ...]
    events: tuple[BufferedEvent, ...]

    def __post_init__(self) -> None:
        if self.epoch is not None:
            if type(self.epoch) is not StreamEpoch:
                raise ValueError("RECON_STREAM_EPOCH")
            object.__setattr__(self, "epoch", replace(self.epoch))
        for name, kind in (
            ("orders", OrderStreamSnapshot),
            ("algos", AlgoStreamSnapshot),
            ("fills", FillStreamSnapshot),
            ("events", BufferedEvent),
        ):
            values = getattr(self, name)
            if type(values) is not tuple or any(type(value) is not kind for value in values):
                raise ValueError("RECON_STREAM_INPUT")
            object.__setattr__(self, name, tuple(replace(value) for value in values))


def _epoch_known(epoch: StreamEpoch | None) -> bool:
    return (
        epoch is not None
        and epoch.generation is not None
        and epoch.buffering_started_mono_ns is not None
    )


def _cut_problem(
    epoch: StreamEpoch | None,
    cut: SnapshotCut | None,
    scope: VenueScope,
    received: int,
    now: int,
    limits: BufferJoinLimits,
) -> StreamJoinCode | None:
    if not _epoch_known(epoch):
        return StreamJoinCode.UNKNOWN_CONTEXT
    if cut is None:
        return StreamJoinCode.UNKNOWN_CUT
    if cut.epoch != epoch or epoch is None or scope != epoch.scope:
        return StreamJoinCode.UNKNOWN_CONTEXT
    if (
        cut.received_mono_ns != received
        or epoch.buffering_started_mono_ns is None
        or epoch.buffering_started_mono_ns > cut.request_started_mono_ns
    ):
        return StreamJoinCode.UNKNOWN_CUT
    if received > now or now - received > limits.max_read_age_ns:
        return StreamJoinCode.STALE_SOURCE
    return None


def _event_facts(event: BufferedNativeEvent) -> dict[str, object]:
    facts = event.model_dump(mode="python")
    # Receiver stamps are not financial identity; native fields remain unmodified.
    facts.pop("stamp")
    return facts


def _event_identity(buffered: BufferedEvent) -> str:
    event = buffered.event
    if isinstance(event, OrderEvent):
        identity: object = (
            event.client_id,
            event.order_id,
            event.execution_type,
            event.status,
            event.cumulative_quantity,
            event.trade_id,
            event.modification_id,
        )
    elif isinstance(event, AlgoEvent):
        identity = (
            event.client_algo_id,
            event.algo_id,
            event.status,
            event.child_order_id,
            event.actual_quantity,
            event.trigger_time_ms,
        )
    else:
        identity = (event.kind, event.stamp.event_time_ms, canonical_sha256(_event_facts(event)))
    return canonical_sha256(
        {
            "kind": event.kind,
            "scope": event.stamp.scope.model_dump(mode="python"),
            "key": _event_facts(event).get("key"),
            "epoch": None
            if buffered.epoch is None
            else {
                "scope": buffered.epoch.scope.model_dump(mode="python"),
                "boot_id": buffered.epoch.boot_id,
                "generation": buffered.epoch.generation,
                "buffering_started_mono_ns": buffered.epoch.buffering_started_mono_ns,
            },
            "identity": identity,
        }
    )


def _event_order(buffered: BufferedEvent) -> tuple[bool, int, str, str, int]:
    stamp = buffered.event.stamp
    # Missing E sorts last; zero here is an ordering placeholder, never a native E.
    return (
        stamp.event_time_ms is None,
        0 if stamp.event_time_ms is None else stamp.event_time_ms,
        buffered.event.kind,
        _event_identity(buffered),
        stamp.received_mono_ns,
    )


def _event_problem(
    packet: BufferedStreamInput, buffered: BufferedEvent, now: int, limits: BufferJoinLimits
) -> StreamJoinCode | None:
    epoch, stamp = packet.epoch, buffered.event.stamp
    if (
        not _epoch_known(epoch)
        or buffered.epoch != epoch
        or epoch is None
        or stamp.scope != epoch.scope
    ):
        return StreamJoinCode.UNKNOWN_CONTEXT
    if (
        epoch.buffering_started_mono_ns is None
        or stamp.received_mono_ns < epoch.buffering_started_mono_ns
    ):
        return StreamJoinCode.UNKNOWN_CONTEXT
    if stamp.received_mono_ns > now or now - stamp.received_mono_ns > limits.max_event_age_ns:
        return StreamJoinCode.STALE_SOURCE
    return None


def _order_stream_pending(
    record: OrderRecord, effects: tuple[OrderEffect, ...]
) -> tuple[bool, bool]:
    incident = any(effect.kind is EffectKind.INCIDENT for effect in effects)
    pending = record.state is None or record.state.value in {"UNKNOWN", "ACCEPTED_PENDING"}
    return pending or incident or any(
        effect.kind in {EffectKind.VERIFY_ORDER, EffectKind.TWO_STABLE_READS} for effect in effects
    ), incident


def _algo_stream_pending(record: AlgoRecord, effects: tuple[AlgoEffect, ...]) -> tuple[bool, bool]:
    incident = any(
        effect.kind in {EffectKind.INCIDENT, AlgoEffectKind.ENGINE_FAULT} for effect in effects
    )
    pending = record.state is None or record.state.value in {"UNKNOWN", "ACCEPTED_PENDING"}
    checks = {
        EffectKind.TWO_STABLE_READS,
        AlgoEffectKind.VERIFY_ALGO,
        AlgoEffectKind.VERIFY_POSITION,
        AlgoEffectKind.VERIFY_ENTRY_FILLS,
        AlgoEffectKind.QUERY_USDM_ALGO_BY_CLIENT_ID,
        AlgoEffectKind.QUERY_COINM_OPEN_ALGOS_POSITION_ALL_ORDERS,
    }
    return pending or incident or any(effect.kind in checks for effect in effects), incident


class _BufferJoin:
    def __init__(self, packet: BufferedStreamInput, now: int, limits: BufferJoinLimits) -> None:
        self.packet, self.now, self.limits = packet, now, limits
        self.orders: dict[tuple[VenueScope, InstrumentKey, str], OrderRecord] = {}
        self.algos: dict[tuple[VenueScope, InstrumentKey, str], AlgoRecord] = {}
        self.order_bases: dict[tuple[VenueScope, InstrumentKey, str], OrderStreamSnapshot] = {}
        self.algo_bases: dict[tuple[VenueScope, InstrumentKey, str], AlgoStreamSnapshot] = {}
        self.notes: list[StreamJoinNote] = []
        self.confirmed_fills: list[VenueFill] = []
        self.reducer_effects: list[StreamReducerEffects] = []
        self.usable: set[tuple[OrderStore, VenueScope, InstrumentKey, str]] = set()

    def note(
        self,
        code: StreamJoinCode,
        event: BufferedEvent | None,
        cid: str | None,
        *,
        incident: bool = False,
    ) -> None:
        self.notes.append(StreamJoinNote(code, event, cid, incident=incident))

    def seed_orders(self) -> None:
        for base in self.packet.orders:
            old, read = base.record, base.read
            key = (old.scope, old.key, old.client_id)
            if key in self.orders:
                raise ValueError("RECON_DUPLICATE_STREAM_BASE")
            self.orders[key], self.order_bases[key] = old, base
            issue = _cut_problem(
                self.packet.epoch,
                base.cut,
                read.scope,
                read.observed_mono_ns,
                self.now,
                self.limits,
            )
            if issue is not None:
                self.note(issue, None, old.client_id)
                continue
            if not read.result.outcome.data_trustworthy or read.result.snapshot is None:
                self.note(StreamJoinCode.NATIVE_UNRESOLVED, None, old.client_id)
                continue
            try:
                updated, effects = apply_evidence(
                    old,
                    OrderEvidence(
                        EvidenceSource.QUERY,
                        read.scope,
                        read.key,
                        read.family,
                        read.client_id,
                        read.observed_mono_ns,
                        result=read.result,
                    ),
                )
            except ValueError:
                self.note(StreamJoinCode.NATIVE_UNRESOLVED, None, old.client_id, incident=True)
                continue
            self.orders[key] = updated
            self.reducer_effects.append(
                StreamReducerEffects(old.client_id, None, order_effects=effects)
            )
            pending, incident = _order_stream_pending(updated, effects)
            if not pending:
                self.usable.add((OrderStore.ORDER, *key))
            self.note(
                StreamJoinCode.NATIVE_UNRESOLVED if pending else StreamJoinCode.REST_APPLIED,
                None,
                old.client_id,
                incident=incident,
            )

    def seed_algos(self) -> None:
        for base in self.packet.algos:
            old, read = base.record, base.read
            key = (old.scope, old.key, old.client_id)
            if key in self.algos:
                raise ValueError("RECON_DUPLICATE_STREAM_BASE")
            self.algos[key], self.algo_bases[key] = old, base
            issue = _cut_problem(
                self.packet.epoch,
                base.cut,
                read.scope,
                read.observed_mono_ns,
                self.now,
                self.limits,
            )
            if issue is not None:
                self.note(issue, None, old.client_id)
                continue
            if not read.result.outcome.data_trustworthy or read.result.snapshot is None:
                self.note(StreamJoinCode.NATIVE_UNRESOLVED, None, old.client_id)
                continue
            try:
                updated, effects = apply_algo_evidence(
                    old,
                    AlgoEvidence(
                        EvidenceSource.QUERY,
                        read.scope,
                        read.key,
                        read.family,
                        read.client_id,
                        read.observed_mono_ns,
                        result=read.result,
                    ),
                )
            except ValueError:
                self.note(StreamJoinCode.NATIVE_UNRESOLVED, None, old.client_id, incident=True)
                continue
            self.algos[key] = updated
            self.reducer_effects.append(
                StreamReducerEffects(old.client_id, None, algo_effects=effects)
            )
            pending, incident = _algo_stream_pending(updated, effects)
            if not pending:
                self.usable.add((OrderStore.ALGO, *key))
            self.note(
                StreamJoinCode.NATIVE_UNRESOLVED if pending else StreamJoinCode.REST_APPLIED,
                None,
                old.client_id,
                incident=incident,
            )

    def seed_fills(self) -> None:
        seen: dict[tuple[VenueScope, InstrumentKey, str, str], VenueFill] = {}
        conflicts: set[tuple[VenueScope, InstrumentKey, str, str]] = set()
        for base in self.packet.fills:
            issue = _cut_problem(
                self.packet.epoch,
                base.cut,
                base.read.scope,
                base.read.received_mono_ns,
                self.now,
                self.limits,
            )
            rows = _rows(base.read, VenueFill)
            if issue is not None or rows is None:
                self.note(StreamJoinCode.NATIVE_UNRESOLVED if issue is None else issue, None, None)
                continue
            for row in rows:
                identity = (row.scope, row.key, row.order_id, row.trade_id)
                previous = seen.get(identity)
                if previous is not None and previous != row:
                    conflicts.add(identity)
                    self.note(
                        StreamJoinCode.CONFLICTING_DUPLICATE, None, row.client_id, incident=True
                    )
                else:
                    seen[identity] = row
        keys = sorted(
            seen,
            key=lambda key: (
                key[0].book.value,
                key[0].venue_id.value,
                key[0].segment.value,
                key[1].symbol,
                key[2],
                key[3],
            ),
        )
        self.confirmed_fills.extend(seen[key] for key in keys if key not in conflicts)


def _event_after_base(
    join: _BufferJoin, buffered: BufferedEvent, base: OrderStreamSnapshot | AlgoStreamSnapshot
) -> bool:
    read = base.read
    issue = _cut_problem(
        join.packet.epoch, base.cut, read.scope, read.observed_mono_ns, join.now, join.limits
    )
    if (
        issue is not None
        or not read.result.outcome.data_trustworthy
        or read.result.snapshot is None
    ):
        join.note(
            StreamJoinCode.NATIVE_UNRESOLVED if issue is None else issue, buffered, read.client_id
        )
        return False
    # A valid query admits only its own native store, even when both stores
    # contain the same scope/key/client id. CID role text does not supply this fact.
    store = OrderStore.ORDER if isinstance(base, OrderStreamSnapshot) else OrderStore.ALGO
    if (store, base.record.scope, base.record.key, base.record.client_id) not in join.usable:
        join.note(StreamJoinCode.NATIVE_UNRESOLVED, buffered, read.client_id)
        return False
    if base.cut is None:
        raise ValueError("RECON_QUERY_CUT")
    after = event_after_snapshot(buffered.event.stamp, read.scope, base.cut.cut_utc_ns)
    if after is not True:
        join.note(
            StreamJoinCode.UNKNOWN_TIME if after is None else StreamJoinCode.SUPERSEDED,
            buffered,
            read.client_id,
        )
        return False
    return True


def _apply_buffered_order(join: _BufferJoin, buffered: BufferedEvent, event: OrderEvent) -> None:
    matches = [
        key
        for key, old in join.orders.items()
        if (old.scope, old.key) == (event.stamp.scope, event.key)
        and (
            old.client_id == event.client_id
            if event.client_id is not None
            else old.order_id == event.order_id
        )
    ]
    if len(matches) != 1:
        join.note(StreamJoinCode.UNKNOWN_BINDING, buffered, event.client_id)
        return
    key = matches[0]
    base = join.order_bases[key]
    if not _event_after_base(join, buffered, base):
        return
    try:
        updated, effects = apply_evidence(
            join.orders[key],
            OrderEvidence(
                EvidenceSource.STREAM,
                event.stamp.scope,
                event.key,
                base.record.family,
                base.record.client_id,
                event.stamp.received_mono_ns,
                event=event,
            ),
        )
    except ValueError:
        join.note(StreamJoinCode.NATIVE_UNRESOLVED, buffered, event.client_id, incident=True)
        return
    join.orders[key] = updated
    join.reducer_effects.append(
        StreamReducerEffects(base.record.client_id, buffered, order_effects=effects)
    )
    unresolved, incident = _order_stream_pending(updated, effects)
    join.note(
        StreamJoinCode.NATIVE_UNRESOLVED if unresolved else StreamJoinCode.APPLIED,
        buffered,
        base.record.client_id,
        incident=incident,
    )


def _apply_buffered_algo(join: _BufferJoin, buffered: BufferedEvent, event: AlgoEvent) -> None:
    matches = [
        key
        for key, old in join.algos.items()
        if (old.scope, old.key) == (event.stamp.scope, event.key)
        and (
            old.client_id == event.client_algo_id
            if event.client_algo_id is not None
            else old.algo_id == event.algo_id
        )
    ]
    if len(matches) != 1:
        join.note(StreamJoinCode.UNKNOWN_BINDING, buffered, event.client_algo_id)
        return
    key = matches[0]
    base = join.algo_bases[key]
    if not _event_after_base(join, buffered, base):
        return
    try:
        updated, effects = apply_algo_evidence(
            join.algos[key],
            AlgoEvidence(
                EvidenceSource.STREAM,
                event.stamp.scope,
                event.key,
                base.record.family,
                base.record.client_id,
                event.stamp.received_mono_ns,
                event=event,
            ),
        )
    except ValueError:
        join.note(StreamJoinCode.NATIVE_UNRESOLVED, buffered, event.client_algo_id, incident=True)
        return
    join.algos[key] = updated
    join.reducer_effects.append(
        StreamReducerEffects(base.record.client_id, buffered, algo_effects=effects)
    )
    unresolved, incident = _algo_stream_pending(updated, effects)
    join.note(
        StreamJoinCode.NATIVE_UNRESOLVED if unresolved else StreamJoinCode.APPLIED,
        buffered,
        base.record.client_id,
        incident=incident,
    )


def _join_event(join: _BufferJoin, buffered: BufferedEvent) -> bool:
    event = buffered.event
    previous_effects = len(join.reducer_effects)
    issue = _event_problem(join.packet, buffered, join.now, join.limits)
    if issue is not None:
        join.note(issue, buffered, None)
        return False
    if isinstance(event, OrderEvent):
        _apply_buffered_order(join, buffered, event)
    elif isinstance(event, AlgoEvent):
        _apply_buffered_algo(join, buffered, event)
    else:
        # These native partial/lifecycle payloads are retained, never converted to
        # a fabricated complete VenuePosition/AccountState/fill or healthy cache.
        code = (
            StreamJoinCode.FULL_RESYNC
            if isinstance(event, (StreamState, ListenKeyExpired, MarginCallEvent))
            else StreamJoinCode.UNSUPPORTED_PROJECTION
        )
        join.note(code, buffered, None)
        return True
    # Stale/superseded observations have not handled a later eligible delivery.
    # Native unresolved contributions still consume their identity exactly once.
    return len(join.reducer_effects) > previous_effects


def join_buffered_stream(
    packet: BufferedStreamInput, now_mono_ns: int, limits: BufferJoinLimits
) -> BufferedStreamJoin:
    """RC12 ORDER/ALGO by-ID kernel. Per-query E cut and native within-type reducers differ.

    E alone decides snapshot inclusion and cross-type buffer order. Native E2
    still owns its transaction/update-time priority and terminal-state rules;
    this kernel never rewrites native T or invents missing fields to force apply.
    Other UserEvents are retained as unresolved provisional observations. No
    runtime freshness/authentication/full-resync completion or READY is granted.
    """
    if type(packet) is not BufferedStreamInput or type(limits) is not BufferJoinLimits:
        raise ValueError("RECON_STREAM_INPUT")
    packet, limits = replace(packet), replace(limits)
    _time(now_mono_ns)
    joined = _BufferJoin(packet, now_mono_ns, limits)
    if not _epoch_known(packet.epoch):
        joined.note(StreamJoinCode.UNKNOWN_CONTEXT, None, None)
    joined.seed_orders()
    joined.seed_algos()
    joined.seed_fills()
    events = tuple(sorted(packet.events, key=_event_order))
    fingerprints: dict[str, set[str]] = {}
    for buffered in events:
        fingerprints.setdefault(_event_identity(buffered), set()).add(
            canonical_sha256(_event_facts(buffered.event))
        )
    seen: set[str] = set()
    for buffered in events:
        identity = _event_identity(buffered)
        if len(fingerprints[identity]) > 1:
            joined.note(StreamJoinCode.CONFLICTING_DUPLICATE, buffered, None, incident=True)
        elif identity in seen:
            joined.note(StreamJoinCode.DUPLICATE, buffered, None)
        elif _join_event(joined, buffered):
            seen.add(identity)
    order_keys = sorted(
        joined.orders,
        key=lambda key: (
            key[0].book.value,
            key[0].venue_id.value,
            key[0].segment.value,
            key[1].symbol,
            key[2],
        ),
    )
    algo_keys = sorted(
        joined.algos,
        key=lambda key: (
            key[0].book.value,
            key[0].venue_id.value,
            key[0].segment.value,
            key[1].symbol,
            key[2],
        ),
    )
    return BufferedStreamJoin(
        packet.orders,
        packet.algos,
        tuple(joined.orders[key] for key in order_keys),
        tuple(joined.algos[key] for key in algo_keys),
        events,
        tuple(joined.notes),
        packet.fills,
        tuple(joined.confirmed_fills),
        tuple(joined.reducer_effects),
    )


class HistoryKind(StrEnum):
    ORDERS = "ORDERS"
    FILLS = "FILLS"
    FILLS_ARCHIVE = "FILLS_ARCHIVE"


@dataclass(frozen=True, slots=True)
class CoveredHistory:
    """Captured native rows plus actual coverage, not merely requested since or query success.

    Bounds are metadata supplied by the read owner after pagination/retention;
    this pure model neither authenticates that owner nor invents exchange fields.
    Unknown coverage is None. No runtime producer is activated by this contract.
    """

    kind: HistoryKind
    read: CapturedRead[tuple[VenueOrder, ...]] | CapturedRead[tuple[VenueFill, ...]]
    cut: SnapshotCut | None
    coverage_since_ms: int | None
    coverage_until_ms: int | None

    def __post_init__(self) -> None:
        if type(self.kind) is not HistoryKind or type(self.read) is not CapturedRead:
            raise ValueError("RECON_HISTORY_TYPE")
        object.__setattr__(self, "read", replace(self.read))
        if self.kind is HistoryKind.ORDERS:
            _rows(cast("CapturedRead[tuple[VenueOrder, ...]]", self.read), VenueOrder)
        else:
            _rows(cast("CapturedRead[tuple[VenueFill, ...]]", self.read), VenueFill)
        if self.cut is not None:
            if type(self.cut) is not SnapshotCut:
                raise ValueError("RECON_QUERY_CUT")
            object.__setattr__(self, "cut", replace(self.cut))
        for value in (self.coverage_since_ms, self.coverage_until_ms):
            if value is not None:
                _time(value)
        if (
            self.coverage_since_ms is not None
            and self.coverage_until_ms is not None
            and self.coverage_since_ms > self.coverage_until_ms
        ):
            raise ValueError("RECON_HISTORY_WINDOW")


@dataclass(frozen=True, slots=True)
class AbsenceHistorySample:
    epoch: StreamEpoch | None
    histories: tuple[CoveredHistory, ...]

    def __post_init__(self) -> None:
        if self.epoch is not None:
            if type(self.epoch) is not StreamEpoch:
                raise ValueError("RECON_STREAM_EPOCH")
            object.__setattr__(self, "epoch", replace(self.epoch))
        if type(self.histories) is not tuple or any(
            type(h) is not CoveredHistory for h in self.histories
        ):
            raise ValueError("RECON_HISTORY_TYPE")
        histories = tuple(replace(h) for h in self.histories)
        if len({h.kind for h in histories}) != len(histories):
            raise ValueError("RECON_DUPLICATE_HISTORY")
        object.__setattr__(self, "histories", histories)


class AbsenceHistoryState(StrEnum):
    PENDING = "PENDING"
    UNKNOWN = "UNKNOWN"
    ORDER_FOUND = "ORDER_FOUND"
    FILL_FOUND = "FILL_FOUND"
    HISTORY_CLEAR = "HISTORY_CLEAR"


@dataclass(frozen=True, slots=True)
class AbsenceHistoryAssessment:
    """History evidence only. HISTORY_CLEAR is NOT the native OMS ABSENT transition.

    Both working stores, by-ID result, unchanged native exposure, quarantine and
    venue-specific E2 transition remain independent required consumers. A missing
    producer cannot turn this result into a repaired/authorized account state.
    """

    state: AbsenceHistoryState
    reasons: tuple[str, ...]
    orders: tuple[VenueOrder, ...] = ()
    fills: tuple[VenueFill, ...] = ()


_OKX_CANCEL_RETENTION_MS: Final = 2 * 60 * 60 * 1000


def _history_window_problem(
    order: OrderRecord,
    history: CoveredHistory,
    sample: AbsenceHistorySample,
    now: int,
    limits: BufferJoinLimits,
) -> str | None:
    issue = _cut_problem(
        sample.epoch, history.cut, history.read.scope, history.read.received_mono_ns, now, limits
    )
    if issue is not None:
        return issue.value
    since, until = history.coverage_since_ms, history.coverage_until_ms
    requested = history.read.since_exchange_ms
    if order.sent_exchange_ms is None or since is None or until is None or requested is None:
        return "UNKNOWN_HISTORY_COVERAGE"
    if (
        requested > since
        or since > order.sent_exchange_ms
        or history.cut is None
        or until * 1000000 < history.cut.cut_utc_ns
    ):
        return "HISTORY_DOES_NOT_COVER_DISPATCH_TO_CUT"
    if history.read.received_mono_ns < max(
        order.acceptance_horizon_mono_ns or 0, (order.sent_mono_ns or 0) + order.settle_window_ns
    ):
        return "HISTORY_BEFORE_ACCEPTANCE_CUTOFF"
    return None


def _history_identity(order: OrderRecord, row: VenueOrder | VenueFill) -> bool | None:
    if (row.scope, row.key) != (order.scope, order.key):
        return False
    if row.client_id is not None:
        return row.client_id == order.client_id
    if order.order_id is None:
        return None
    return row.order_id == order.order_id


def _expired_okx_order_history(order: OrderRecord, history: CoveredHistory) -> bool:
    return (
        history.kind is HistoryKind.ORDERS
        and order.scope.venue_id is VenueId.OKX
        and history.cut is not None
        and order.sent_exchange_ms is not None
        and history.cut.cut_utc_ns - order.sent_exchange_ms * 1000000
        >= _OKX_CANCEL_RETENTION_MS * 1000000
    )


def _collect_history_sample(
    order: OrderRecord, sample: AbsenceHistorySample, now: int, limits: BufferJoinLimits
) -> tuple[list[str], list[VenueOrder], list[VenueFill]]:
    by_kind = {h.kind: h for h in sample.histories}
    required = {HistoryKind.ORDERS, HistoryKind.FILLS}
    if order.scope.venue_id is VenueId.OKX:
        required.add(HistoryKind.FILLS_ARCHIVE)
    if not required <= set(by_kind):
        return ["MISSING_REQUIRED_VENUE_HISTORY"], [], []
    gaps: list[str] = []
    matches_orders: list[VenueOrder] = []
    matches_fills: list[VenueFill] = []
    for kind in sorted(required):
        history = by_kind[kind]
        if history.read.scope != order.scope:
            gaps.append("HISTORY_ACCOUNT_SCOPE")
            continue
        issue = _history_window_problem(order, history, sample, now, limits)
        # OKX unfilled cancelled orders disappear after2h; the empty order
        # history then supplies no absence evidence. Both fill sources remain
        # required and independently covered, never skipped with that history.
        expired = _expired_okx_order_history(order, history)
        retention_only = issue in {
            "UNKNOWN_HISTORY_COVERAGE",
            "HISTORY_DOES_NOT_COVER_DISPATCH_TO_CUT",
        }
        if issue is not None and not (expired and retention_only):
            gaps.append(issue)
        rows = (
            _rows(cast("CapturedRead[tuple[VenueOrder, ...]]", history.read), VenueOrder)
            if kind is HistoryKind.ORDERS
            else _rows(cast("CapturedRead[tuple[VenueFill, ...]]", history.read), VenueFill)
        )
        if rows is None:
            gaps.append("UNKNOWN_HISTORY_ROWS")
            continue
        for row in rows:
            identity = _history_identity(order, row)
            if identity is None:
                gaps.append("UNKNOWN_FILL_OR_ORDER_BINDING")
            elif identity:
                if isinstance(row, VenueOrder):
                    matches_orders.append(row)
                else:
                    matches_fills.append(row)
    return gaps, matches_orders, matches_fills


def _assess_history_sample(
    order: OrderRecord, sample: AbsenceHistorySample, now: int, limits: BufferJoinLimits
) -> AbsenceHistoryAssessment:
    gaps, matches_orders, matches_fills = _collect_history_sample(order, sample, now, limits)
    if matches_fills:
        return AbsenceHistoryAssessment(
            AbsenceHistoryState.FILL_FOUND, (), (), tuple(matches_fills)
        )
    if matches_orders:
        return AbsenceHistoryAssessment(AbsenceHistoryState.ORDER_FOUND, (), tuple(matches_orders))
    if gaps:
        return AbsenceHistoryAssessment(AbsenceHistoryState.UNKNOWN, tuple(sorted(set(gaps))))
    return AbsenceHistoryAssessment(
        AbsenceHistoryState.HISTORY_CLEAR,
        ("WORKING_STORES_POSITION_BY_ID_AND_NATIVE_E2_TRANSITION_STILL_REQUIRED",),
    )


def _history_candidate_problem(order: OrderRecord, now: int) -> AbsenceHistoryAssessment | None:
    if (
        order.sent_mono_ns is None
        or order.acceptance_horizon_mono_ns is None
        or order.sent_exchange_ms is None
    ):
        return AbsenceHistoryAssessment(
            AbsenceHistoryState.UNKNOWN, ("MISSING_NATIVE_DISPATCH_CONTEXT",)
        )
    if order.state is None or order.state.value != "UNKNOWN" or order.cumulative_quantity != 0:
        return AbsenceHistoryAssessment(
            AbsenceHistoryState.UNKNOWN, ("NATIVE_ORDER_NOT_ABSENCE_CANDIDATE",)
        )
    cutoff = max(order.acceptance_horizon_mono_ns, order.sent_mono_ns + order.settle_window_ns)
    if now < cutoff:
        return AbsenceHistoryAssessment(
            AbsenceHistoryState.PENDING, ("ACCEPTANCE_CUTOFF_NOT_REACHED",)
        )
    return None


def _history_sequence_problem(
    order: OrderRecord, samples: tuple[AbsenceHistorySample, ...]
) -> str | None:
    if len(samples) < _MIN_STABLE_READS:
        return "TWO_HISTORY_SAMPLES_REQUIRED"
    if (
        not _epoch_known(samples[0].epoch)
        or samples[0].epoch != samples[1].epoch
        or samples[0].epoch is None
        or samples[0].epoch.scope != order.scope
    ):
        return "UNKNOWN_HISTORY_EPOCH"
    if any(not sample.histories for sample in samples):
        return "MISSING_REQUIRED_VENUE_HISTORY"
    first = max(h.read.received_mono_ns for h in samples[0].histories)
    second = min(h.read.received_mono_ns for h in samples[1].histories)
    return "HISTORY_SAMPLES_NOT_SEPARATED" if second <= first else None


def assess_absence_history(
    order: OrderRecord,
    samples: tuple[AbsenceHistorySample, ...],
    now_mono_ns: int,
    limits: BufferJoinLimits,
) -> AbsenceHistoryAssessment:
    """P5E3/MV18 retention-aware financial-history evidence, without E2/IO authority.

    Two fresh same-epoch observations must cover dispatch through their own
    corrected cuts. OKX requires both fills and fills-history even when its old
    unfilled-cancel order history has expired. Unknown/failed/partial coverage
    is never zero. Existing E2 absence policy is protected, not reimplemented.
    """
    if (
        type(order) is not OrderRecord
        or type(samples) is not tuple
        or type(limits) is not BufferJoinLimits
    ):
        raise ValueError("RECON_HISTORY_INPUT")
    order = ReconLocalState(
        book=order.scope.book, venue_id=order.scope.venue_id, orders=(order,)
    ).orders[0]
    _time(now_mono_ns)
    limits = replace(limits)
    if any(type(s) is not AbsenceHistorySample for s in samples):
        raise ValueError("RECON_HISTORY_TYPE")
    samples = tuple(replace(s) for s in samples)
    candidate = _history_candidate_problem(order, now_mono_ns)
    if candidate is not None:
        return candidate
    latest = samples[-_MIN_STABLE_READS:]
    sequence_problem = _history_sequence_problem(order, latest)
    if sequence_problem is not None:
        return AbsenceHistoryAssessment(AbsenceHistoryState.UNKNOWN, (sequence_problem,))
    results = tuple(_assess_history_sample(order, s, now_mono_ns, limits) for s in latest)
    for result in results:
        if result.state in {AbsenceHistoryState.ORDER_FOUND, AbsenceHistoryState.FILL_FOUND}:
            return result
    if any(result.state is AbsenceHistoryState.UNKNOWN for result in results):
        return AbsenceHistoryAssessment(
            AbsenceHistoryState.UNKNOWN,
            tuple(sorted({reason for result in results for reason in result.reasons})),
        )
    return results[-1]


class ProtectiveFieldState(StrEnum):
    INVALID = "INVALID"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class ProtectiveFieldAssessment:
    """Negative/native-field qualification, never a full VALID_STOP assertion."""

    state: ProtectiveFieldState
    reasons: tuple[str, ...]


def _invalid_protective_form(row: VenueOrder | VenueAlgo) -> str | None:
    kind = row.algo_type if isinstance(row, VenueAlgo) else row.order_type
    if kind is not AlgoType.STOP_MARKET:
        return "NOT_MARKET_STOP_LOSS"
    if isinstance(row, VenueAlgo) and row.limit_price is not None:
        return "LIMIT_EXECUTION_IS_NOT_PROTECTION"
    if row.good_till_date_ms not in {None, 0}:
        return "EXPIRING_PROTECTION"
    if row.tif is not None and row.tif.value not in {"GTC", "UNKNOWN"}:
        return "NON_GTC_PROTECTION"
    return _invalid_stop_reduction(row)


def _invalid_stop_reduction(row: VenueOrder | VenueAlgo) -> str | None:
    if row.reduce_only is False and row.scope.venue_id in {VenueId.OKX, VenueId.KRAKEN}:
        return "REDUCE_ONLY_REQUIRED"
    if (
        row.reduce_only is False
        and isinstance(row, VenueAlgo)
        and row.close_position is False
        and row.scope.venue_id is VenueId.BINANCE
    ):
        return "NO_ENFORCED_REDUCTION"
    return None


def qualify_protective_fields(row: VenueOrder | VenueAlgo) -> ProtectiveFieldAssessment:
    """SI4.5/P5: reject known unsafe forms; report uncaptured native fields explicitly.

    Current generic VEN snapshots do not represent per-venue one-way/activation
    fields. No caller true/verified flag fills that gap, and no SAFE_BOX import
    crosses L0. Full protective join remains dependent on the native read owner.
    """
    if type(row) not in {VenueOrder, VenueAlgo}:
        raise ValueError("RECON_STOP_NATIVE_TYPE")
    row = _copy_model(row, type(row))
    kind = row.algo_type if isinstance(row, VenueAlgo) else row.order_type
    if kind is AlgoType.UNKNOWN or row.status in {OrderStatus.UNKNOWN, AlgoStatus.UNKNOWN}:
        return ProtectiveFieldAssessment(
            ProtectiveFieldState.UNKNOWN, ("UNKNOWN_NATIVE_STOP_KIND_STATUS",)
        )
    invalid = _invalid_protective_form(row)
    if invalid is not None:
        return ProtectiveFieldAssessment(ProtectiveFieldState.INVALID, (invalid,))
    required = {
        VenueId.BINANCE: (
            "POSITION_SIDE_BOTH",
            "NO_ACTIVATION_PRICE",
            "NO_CALLBACK_RATE",
            "PRICE_PROTECT_FALSE",
        ),
        VenueId.BYBIT: (
            "POSITION_IDX_ZERO",
            "TRIGGER_DIRECTION",
            "MARK_TRIGGER",
            "CLOSE_ON_TRIGGER_OR_FULL_TPSL",
            "MARKET_STOP_FORM",
        ),
        VenueId.OKX: (
            "NET_POSITION_SIDE",
            "CONDITIONAL_OR_OCO_SL",
            "SL_ORD_PX_MINUS_ONE",
            "SL_TRIGGER_TYPE_MARK",
        ),
        VenueId.KRAKEN: (
            "ONE_WAY_POSITION",
            "TRIGGER_SIGNAL_MARK",
            "NO_LIMIT_PRICE_OFFSET_VALUE_UNIT",
        ),
    }
    missing = list(required[row.scope.venue_id])
    if row.tif is None or row.tif.value == "UNKNOWN":
        missing.append("NATIVE_TIF_GTC")
    if row.reduce_only is None:
        missing.append("NATIVE_REDUCE_ONLY_OR_WHOLE_COVER")
    elif not row.reduce_only and (
        not isinstance(row, VenueAlgo)
        or row.close_position is None
        or row.scope.venue_id is VenueId.BYBIT
    ):
        missing.append("NATIVE_WHOLE_POSITION_COVER_FORM")
    return ProtectiveFieldAssessment(ProtectiveFieldState.UNKNOWN, tuple(sorted(missing)))
