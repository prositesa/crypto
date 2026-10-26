"""Pure reconciliation evidence and decisions (Phase 5 E3; RECONCILIATION RC-01..RC-Q06).

Reads are supplied native snapshots, never performed here. A successful empty read
and an unavailable read are different values. Scoped guard-SENT data is supplied by
the future actual write.status owner; this model does not authenticate that owner.
Repair data never grants dispatch, durable custody, a Risk approval or LIVE authority.
Runtime read scheduling, persistence, signatures and submission belong to E13/IMAGE.
"""

from dataclasses import dataclass, fields, is_dataclass, replace
from decimal import Context, Decimal, localcontext
from enum import Enum, StrEnum
from typing import Final, cast

from pydantic import BaseModel

from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import (
    AlgoStatus,
    OrderStatus,
    PositionDirection,
    Side,
    WorkingType,
)
from trader_domain.exec_ids import ClientIdRole, Ownership, classify_client_id
from trader_domain.exec_machine import (
    AlgoEvidence,
    AlgoRecord,
    EvidenceSource,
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
from trader_domain.risk_verdict import StopPlan
from trader_domain.venue_keys import KeyPermissions
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    OrderSide,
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

_NS: Final = 1_000_000_000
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
    if type(value) is not str or not value or value != value.strip() or "\x00" in value:
        raise ValueError("RECON_TEXT")
    return value


def _number(value: object, *, positive: bool = False) -> Decimal:
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError("RECON_DECIMAL")
    if positive and value <= 0:
        raise ValueError("RECON_POSITIVE")
    return value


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
        or type(supplied) is not set
        or any(type(k) is not str for k in supplied)
        or not supplied <= declared.keys()
        or extra is not None
        or private is not None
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
    if is_dataclass(value) and not isinstance(value, type):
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
        a, b = _model_fields(left), _model_fields(right)
        return a.keys() == b.keys() and all(_same_native(v, b[k]) for k, v in a.items())
    if type(left) is tuple and type(right) is tuple:
        return len(left) == len(right) and all(
            _same_native(a, b) for a, b in zip(left, right, strict=True)
        )
    if is_dataclass(left) and not isinstance(left, type):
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
                raise ValueError("RECON_SNAPSHOT_TYPE")
            copied_rows.append(_copy_model(row, type(row)))
        # VenueResult's native copier owns the admitted row catalogue.
        result = VenueResult(
            value.outcome, cast("T", tuple(copied_rows)), native_code=value.native_code
        )
        if not _same_native(value.snapshot, result.snapshot):
            raise ValueError("RECON_NATIVE_COERCION")
        return result  # generic tuple type is qualified by each query's native row check
    result = VenueResult(value.outcome, snapshot, native_code=value.native_code)
    if not _same_native(value.snapshot, result.snapshot):
        raise ValueError("RECON_NATIVE_COERCION")
    return result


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
    by_id: tuple[ReadObservation[VenueOrder], ...] = ()

    def __post_init__(self) -> None:
        if type(self.scope) is not VenueScope or type(self.by_id) is not tuple:
            raise ValueError("RECON_READ_TYPE")
        object.__setattr__(self, "scope", _copy_model(self.scope, VenueScope))
        for name in (
            "orders",
            "algos",
            "positions",
            "fills",
            "all_orders",
            "balances",
            "configs",
            "income",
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
        seen: set[ContractVenue] = set()
        copies = []
        for segment in self.segments:
            if type(segment) is not SegmentReads:
                raise ValueError("RECON_READ_TYPE")
            scope = segment.scope
            if (scope.book, scope.venue_id) != (self.book, self.venue_id) or scope.segment in seen:
                raise ValueError("RECON_ACCOUNT_SCOPE")
            seen.add(scope.segment)
            segment = replace(segment)
            for name in (
                "orders",
                "algos",
                "positions",
                "fills",
                "all_orders",
                "balances",
                "configs",
                "income",
            ):
                value = getattr(segment, name)
                if value is not None and not (
                    self.started_mono_ns <= value.received_mono_ns <= self.observed_mono_ns
                ):
                    raise ValueError("RECON_READ_WINDOW")
            if any(
                not self.started_mono_ns <= row.observed_mono_ns <= self.observed_mono_ns
                for row in segment.by_id
            ):
                raise ValueError("RECON_READ_WINDOW")
            copies.append(segment)
        for binding in self.sbox_sent_cids:
            if type(binding) is not ClientBinding or (
                binding.scope.book,
                binding.scope.venue_id,
            ) != (self.book, self.venue_id):
                raise ValueError("RECON_SENT_BINDING")
        object.__setattr__(self, "segments", tuple(copies))
        object.__setattr__(
            self, "sbox_sent_cids", frozenset(replace(b) for b in self.sbox_sent_cids)
        )

    def segment(self, scope: VenueScope) -> SegmentReads | None:
        return next((row for row in self.segments if row.scope == scope), None)


def _rows[T](read: CapturedRead[tuple[T, ...]] | None, kind: type[T]) -> tuple[T, ...] | None:
    if read is None or not read.complete or not read.result.outcome.data_trustworthy:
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
        if self.last_observed_mono_ns is not None:
            if _time(self.last_observed_mono_ns) < previous:
                raise ValueError("RECON_READ_ORDER")

    @property
    def entry_hold(self) -> bool:
        return self.state is not QuarantineState.RELEASED


def start_quarantine(
    binding: ClientBinding,
    family: ContractFamily,
    *,
    effect: IntentEffect,
    boot_id: str,
    absent_utc_ns: int,
    absent_mono_ns: int,
    sent_exchange_ms: int,
    pre_signed_quantity: Decimal,
    pre_fill_cursor: str,
    pre_fill_ids: frozenset[str],
    reservation_quantity: Decimal,
) -> Quarantine | None:
    """Q01 and PLAN N8: a manual role needs its explicit risk-increasing effect."""
    if type(binding) is not ClientBinding or type(effect) is not IntentEffect:
        raise ValueError("RECON_QUARANTINE_TYPE")
    if (
        binding.role not in _ENTRY_ROLES | {ClientIdRole.MAN}
        or effect is not IntentEffect.RISK_INCREASING
    ):
        return None
    return Quarantine(
        binding=binding,
        family=family,
        effect=effect,
        boot_id=boot_id,
        absent_utc_ns=absent_utc_ns,
        period_started_mono_ns=absent_mono_ns,
        sent_exchange_ms=sent_exchange_ms,
        pre_signed_quantity=pre_signed_quantity,
        pre_fill_cursor=pre_fill_cursor,
        pre_fill_ids=pre_fill_ids,
        reservation_quantity=reservation_quantity,
    )


def _late_binding(q: Quarantine, packet: SegmentReads) -> bool:
    binding = q.binding
    for read, kind in ((packet.orders, VenueOrder), (packet.all_orders, VenueOrder)):
        rows = _rows(read, kind)
        if rows is not None and any(
            (r.key, r.client_id) == (binding.key, binding.client_id) for r in rows
        ):
            return True
    algos = _rows(packet.algos, VenueAlgo)
    fills = _rows(packet.fills, VenueFill)
    if algos is not None and any(
        (r.key, r.client_id) == (binding.key, binding.client_id) for r in algos
    ):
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
    if any(rows is None for rows in (orders, algos, positions, fills, history)):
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
    # This is the already-declared native Binance negative read, not a new venue classifier.
    # Other negative-read mechanisms stay unproved until their actual L0 contract is supplied.
    if (
        lookup is None
        or q.binding.scope.venue_id is not VenueId.BINANCE
        or not (
            lookup.result.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
            and lookup.result.outcome.exchange_code == -2013
            and lookup.result.snapshot is None
        )
    ):
        return False
    assert positions is not None and fills is not None
    actual = [p for p in positions if p.key == q.binding.key]
    if len(actual) > 1 or any(p.family is not q.family for p in actual):
        return False
    quantity = Decimal(0) if not actual else actual[0].signed_quantity
    return quantity == q.pre_signed_quantity and all(
        row.trade_id in q.pre_fill_ids for row in fills if row.key == q.binding.key
    )


def quarantine_step(
    q: Quarantine,
    read: ReadSet,
    now_mono_ns: int,
    policy: ReconPolicy,
) -> tuple[Quarantine, tuple[QuarantineEffect, ...]]:
    """Q03/Q04: only a complete latest sample advances stability; no resend is planned."""
    if type(q) is not Quarantine or type(read) is not ReadSet or type(policy) is not ReconPolicy:
        raise ValueError("RECON_QUARANTINE_TYPE")
    q, read, policy = replace(q), replace(read), replace(policy)
    if (read.book, read.venue_id, read.boot_id) != (
        q.binding.scope.book,
        q.binding.scope.venue_id,
        q.boot_id,
    ):
        raise ValueError("RECON_QUARANTINE_SCOPE")
    if _time(now_mono_ns) < read.observed_mono_ns:
        raise ValueError("RECON_READ_WINDOW")
    if q.state is not QuarantineState.ACTIVE:
        return q, ()
    if read.started_mono_ns < q.period_started_mono_ns or (
        q.last_observed_mono_ns is not None and read.observed_mono_ns <= q.last_observed_mono_ns
    ):
        raise ValueError("RECON_STALE_QUARANTINE_READ")
    packet = read.segment(q.binding.scope)
    if packet is not None and _late_binding(q, packet):
        return replace(
            q,
            state=QuarantineState.ADOPTED,
            stable_observations=(),
            last_observed_mono_ns=read.observed_mono_ns,
        ), (QuarantineEffect.ADOPT_AND_VERIFY,)
    clear = packet is not None and _quarantine_clear(q, packet)
    stable = (*q.stable_observations, read.observed_mono_ns) if clear else ()
    elapsed = now_mono_ns - q.period_started_mono_ns
    if elapsed >= policy.quarantine_ns and len(stable) >= policy.stable_reads_required:
        return replace(
            q,
            state=QuarantineState.RELEASED,
            stable_observations=stable,
            last_observed_mono_ns=read.observed_mono_ns,
        ), (QuarantineEffect.RELEASE,)
    if elapsed >= policy.max_resolve_ns:
        return replace(
            q,
            state=QuarantineState.HALTED,
            stable_observations=stable,
            last_observed_mono_ns=read.observed_mono_ns,
        ), (QuarantineEffect.HALT,)
    return replace(q, stable_observations=stable, last_observed_mono_ns=read.observed_mono_ns), (
        QuarantineEffect.HOLD,
    )


def restart_quarantine(q: Quarantine, first_full: ReadSet) -> Quarantine:
    """Q06: a new boot starts the whole configured window again at a real FULL read."""
    if type(q) is not Quarantine or type(first_full) is not ReadSet or not first_full.full:
        raise ValueError("RECON_RESTART_FULL_REQUIRED")
    q, first_full = replace(q), replace(first_full)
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
    q, read = replace(q), replace(read)
    if q.last_observed_mono_ns is None or read.started_mono_ns <= q.last_observed_mono_ns:
        raise ValueError("RECON_FRESH_QUICK_REQUIRED")
    packet = read.segment(q.binding.scope)
    pending = (RiskCode.RECONCILIATION_PENDING,)
    if packet is None:
        return PostReleaseCheck(False, None, pending)
    positions = _rows(packet.positions, VenuePosition)
    orders = _rows(packet.orders, VenueOrder)
    algos = _rows(packet.algos, VenueAlgo)
    fills = _rows(packet.fills, VenueFill)
    if positions is None or orders is None or algos is None or fills is None:
        return PostReleaseCheck(False, None, pending)
    actual = [p for p in positions if p.key == q.binding.key]
    if len(actual) > 1:
        return PostReleaseCheck(False, None, pending)
    quantity = Decimal(0) if not actual else actual[0].signed_quantity
    late = tuple(f for f in fills if (f.key, f.client_id) == (q.binding.key, q.binding.client_id))
    if late:
        with localcontext(_ARITHMETIC):
            excess = min(sum((f.quantity for f in late), Decimal(0)), abs(quantity))
        return PostReleaseCheck(False, excess, pending)
    if any(row.key == q.binding.key for row in (*orders, *algos)):
        return PostReleaseCheck(False, None, pending)
    return PostReleaseCheck(
        quantity == q.pre_signed_quantity,
        None,
        () if quantity == q.pre_signed_quantity else pending,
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


@dataclass(frozen=True, slots=True)
class RepairAction:
    """A finite proposal for the real execution owner; never a request or capability."""

    kind: RepairKind
    scope: VenueScope
    key: InstrumentKey | None
    target_id: str | None
    quantity: Decimal | None
    after_protection_verified: bool = False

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
        object.__setattr__(self, "scope", _copy_model(self.scope, VenueScope))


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

    @property
    def consistent(self) -> bool:
        return (
            not self.account_entry_hold
            and not self.blocked_keys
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
        object.__setattr__(self, "scope", _copy_model(self.scope, VenueScope))


@dataclass(frozen=True, slots=True)
class LiquidationFact:
    scope: VenueScope
    key: InstrumentKey
    estimated_price: Decimal
    required_distance: Decimal
    reduce_fraction: Decimal

    def __post_init__(self) -> None:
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
        if type(cast("object", self.delivered)) is not bool or (
            self.session_open is not None and type(self.session_open) is not bool
        ):
            raise ValueError("RECON_CONTRACT_FACT")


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

    def __post_init__(self) -> None:
        if type(self.book) is not RiskBook or type(self.venue_id) is not VenueId:
            raise ValueError("RECON_ACCOUNT_SCOPE")
        if type(self.orders) is not tuple or any(type(r) is not OrderRecord for r in self.orders):
            raise ValueError("RECON_LOCAL_TYPE")
        copied_orders = tuple(
            replace(
                r,
                scope=_copy_model(r.scope, VenueScope),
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
            replace(r, scope=_copy_model(r.scope, VenueScope), stop=_copy_model(r.stop, StopPlan))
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
        for name in ("tracked_keys", "held_keys"):
            keys = getattr(self, name)
            if type(keys) is not frozenset or any(
                type(k) is not InstrumentKey or k.venue is not self.venue_id for k in keys
            ):
                raise ValueError("RECON_LOCAL_SCOPE")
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

        if type(self.fill_ids) is not frozenset:
            raise ValueError("RECON_FILL_ID")
        for identity in self.fill_ids:
            if type(identity) is not tuple or len(identity) != 2:
                raise ValueError("RECON_FILL_ID")
            key, trade_id = identity
            if type(key) is not InstrumentKey or key.venue is not self.venue_id:
                raise ValueError("RECON_FILL_SCOPE")
            _text(trade_id)
        if type(self.previous_reads) is not tuple or any(
            type(r) is not ReadSet for r in self.previous_reads
        ):
            raise ValueError("RECON_READ_TYPE")
        previous = tuple(replace(r) for r in self.previous_reads)
        if any((r.book, r.venue_id) != (self.book, self.venue_id) for r in previous):
            raise ValueError("RECON_ACCOUNT_SCOPE")
        if any(
            a.observed_mono_ns >= b.started_mono_ns or a.boot_id != b.boot_id
            for a, b in zip(previous, previous[1:])
        ):
            raise ValueError("RECON_READ_ORDER")
        object.__setattr__(self, "previous_reads", previous)


def _key_order(key: InstrumentKey) -> tuple[str, str]:
    return key.segment.value, key.symbol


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
    # A syntactically own id for a different book is not this book's orphan.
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


def protection_join(local: ReconLocalState, read: ReadSet, key: InstrumentKey) -> ProtectionJoin:
    """RC-P01..P07: two successful stores plus position, actual missing fields supplied.

    No placement is proposed on UNKNOWN. A replacement precedes cancellation;
    guard orders are never canceled by the core. No mark/trigger/wallet is invented.
    """
    local, read = replace(local), replace(read)
    scope = VenueScope(book=local.book, venue_id=local.venue_id, segment=key.segment)
    packet = read.segment(scope)
    if packet is None:
        return ProtectionJoin(ProtectionKind.UNKNOWN, None, None, (), (), ())
    positions = _rows(packet.positions, VenuePosition)
    orders = _rows(packet.orders, VenueOrder)
    algos = _rows(packet.algos, VenueAlgo)
    if positions is None or orders is None or algos is None:
        return ProtectionJoin(ProtectionKind.UNKNOWN, None, None, (), (), ())
    positions_at_key = [p for p in positions if p.key == key]
    if len(positions_at_key) > 1:
        return ProtectionJoin(ProtectionKind.UNKNOWN, None, None, (), (), ())
    if not positions_at_key or positions_at_key[0].signed_quantity == 0:
        return ProtectionJoin(ProtectionKind.FLAT, None, None, (), (), ())
    position = positions_at_key[0]
    # Unattributed positions are never taken over by an automatic protector.
    attributable = any(t.key == key for t in local.trades) or any(
        b.key == key and b.role in {ClientIdRole.ENT, ClientIdRole.ADD, ClientIdRole.RPL}
        for b in local.journal_clients
    )
    if not attributable:
        return ProtectionJoin(ProtectionKind.UNKNOWN, None, None, (), (), ())
    candidates: list[tuple[Decimal, str, bool]] = []
    incomplete = False
    invalid = False
    joined_rows: tuple[VenueOrder | VenueAlgo, ...] = (*orders, *algos)
    for row in joined_rows:
        if row.key != key:
            continue
        identifier = row.algo_id if isinstance(row, VenueAlgo) else row.order_id
        status_ok = (
            row.status is AlgoStatus.NEW
            if isinstance(row, VenueAlgo)
            else row.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
        )
        stop_type = row.algo_type if isinstance(row, VenueAlgo) else row.order_type
        if stop_type is not AlgoType.STOP_MARKET or not status_ok:
            continue
        owner = ownership(_binding(scope, key, row.client_id), local, read)
        if owner not in {ReconOwnership.OWN, ReconOwnership.GUARD_BACKSTOP}:
            continue
        fact = next(
            (
                f
                for f in local.stop_facts
                if (f.scope, f.key, f.identifier) == (scope, key, identifier)
            ),
            None,
        )
        if fact is None:
            incomplete = True
            continue
        trigger = row.trigger_price if isinstance(row, VenueAlgo) else fact.trigger_price
        working = row.working_type.value if isinstance(row, VenueAlgo) else fact.working_type
        close_position = row.close_position if isinstance(row, VenueAlgo) else fact.close_position
        reduce_only = row.reduce_only
        if (
            trigger is None
            or fact.price_protect is None
            or close_position is None
            or (reduce_only is None and not close_position)
            or working is None
            or position.mark_price is None
        ):
            incomplete = True
            continue
        if isinstance(row, VenueAlgo) and (
            fact.trigger_price is not None and fact.trigger_price != trigger
        ):
            incomplete = True
            continue
        long = position.signed_quantity > 0
        right_side = row.side is (OrderSide.SELL if long else OrderSide.BUY)
        qty = row.quantity
        covers = close_position or (
            reduce_only and qty is not None and qty >= abs(position.signed_quantity)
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
            or not loss_side
            or not outside_liquidation
        ):
            invalid = True
            continue
        candidates.append((trigger, identifier, owner is ReconOwnership.GUARD_BACKSTOP))
    if candidates:
        # Tightest valid stop wins, never an ordinal or an arbitrary input row.
        candidates.sort(key=lambda c: ((-c[0] if position.signed_quantity > 0 else c[0]), c[1]))
        keep = candidates[0]
        guard_ids = tuple(sorted(c[1] for c in candidates if c[2]))
        duplicate_ids = tuple(sorted(c[1] for c in candidates[1:] if not c[2]))
        actions = tuple(
            RepairAction(
                RepairKind.CANCEL_BY_ID, scope, key, identity, None, after_protection_verified=True
            )
            for identity in duplicate_ids
        )
        return ProtectionJoin(
            ProtectionKind.VERIFIED, keep[0], keep[1], duplicate_ids, guard_ids, actions
        )
    if incomplete:
        return ProtectionJoin(ProtectionKind.UNKNOWN, None, None, (), (), ())
    kind = ProtectionKind.INVALID if invalid else ProtectionKind.MISSING
    return ProtectionJoin(
        kind,
        None,
        None,
        (),
        (),
        (RepairAction(RepairKind.PROTECT, scope, key, None, abs(position.signed_quantity)),),
    )


def _snapshot_signature(packet: SegmentReads) -> tuple[object, ...] | None:
    orders, algos = _rows(packet.orders, VenueOrder), _rows(packet.algos, VenueAlgo)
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
    if policy.stable_reads_required < 2:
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


def compare(
    local: ReconLocalState, read: ReadSet, policy: ReconPolicy = ReconPolicy()
) -> ReconVerdicts:
    """Compare native facts by object (D1..D16), retaining missing data as UNKNOWN.

    The output is an exchange-truth proposal. It does not persist ledger changes,
    declare an incident delivered, call Risk or turn a repair into an order.
    """
    if (
        type(local) is not ReconLocalState
        or type(read) is not ReadSet
        or type(policy) is not ReconPolicy
    ):
        raise ValueError("RECON_COMPARE_TYPE")
    local, read, policy = replace(local), replace(read), replace(policy)
    if (local.book, local.venue_id) != (read.book, read.venue_id):
        raise ValueError("RECON_ACCOUNT_SCOPE")
    if local.previous_reads and (
        local.previous_reads[-1].boot_id != read.boot_id
        or local.previous_reads[-1].observed_mono_ns >= read.started_mono_ns
    ):
        raise ValueError("RECON_READ_ORDER")
    verdicts: list[ReconVerdict] = []
    actions: list[RepairAction] = []
    blocked: set[InstrumentKey] = set()
    read_keys: set[InstrumentKey] = set()
    ntc = set(local.ntc)
    account_hold, void_live, halted = not read.full, False, False
    order_updates: list[OrderRecord] = []
    algo_updates: list[AlgoRecord] = []

    def emit(
        rule: DriftRule,
        scope: VenueScope,
        key: InstrumentKey | None,
        kind: ReconKind,
        row: str,
        *,
        cid: str | None = None,
        incident: bool = False,
        freeze: bool = True,
    ) -> None:
        nonlocal account_hold
        verdicts.append(ReconVerdict(rule, scope, key, cid, kind, row, incident))
        if kind is not ReconKind.MATCH and freeze:
            ntc.add(RiskCode.RECONCILIATION_PENDING)
            if key is None:
                account_hold = True
            else:
                blocked.add(key)
                read_keys.add(key)

    required = set(SEGMENTS_OF[local.venue_id])
    for listing in sorted(required, key=lambda segment: segment.value):
        scope = VenueScope(book=local.book, venue_id=local.venue_id, segment=listing)
        packet = read.segment(scope)
        if packet is None:
            emit(DriftRule.D2, scope, None, ReconKind.UNKNOWN, "RC-02:missing-segment")
            continue
        orders = _rows(packet.orders, VenueOrder)
        algos = _rows(packet.algos, VenueAlgo)
        positions = _rows(packet.positions, VenuePosition)
        fills = _rows(packet.fills, VenueFill)
        history = _rows(packet.all_orders, VenueOrder)
        balances = _rows(packet.balances, VenueBalance)
        configs = _rows(packet.configs, VenueConfig)
        stable = _stable(local, read, scope, policy)
        # Duplicate identities in an authoritative read are inconsistent, never summed twice.
        for rows, identity in (
            (orders, "order_id"),
            (algos, "algo_id"),
            (positions, "key"),
            (fills, "trade_id"),
            (balances, "asset"),
        ):
            if rows is not None:
                ids = [(getattr(r, "key", None), getattr(r, identity)) for r in rows]
                if len(set(ids)) != len(ids):
                    raise ValueError("RECON_DUPLICATE_NATIVE_ID")
        observed_orders = () if orders is None else orders
        historical_orders = () if history is None else history
        for old in local.orders:
            if old.scope != scope:
                continue
            lookup = next(
                (
                    r
                    for r in packet.by_id
                    if (r.key, r.client_id, r.family) == (old.key, old.client_id, old.family)
                ),
                None,
            )
            matching = [
                r
                for r in (*observed_orders, *historical_orders)
                if (r.key, r.client_id) == (old.key, old.client_id)
            ]
            if (
                lookup is not None
                and lookup.result.outcome.data_trustworthy
                and lookup.result.snapshot is not None
            ):
                matching = [lookup.result.snapshot]
            if not matching:
                # ABSENT belongs to E2's complete absence proof, not absence from openOrders.
                emit(DriftRule.D1, scope, old.key, ReconKind.UNKNOWN, "RC-D09", cid=old.client_id)
                continue
            row = matching[0]
            if any(r != row for r in matching) or (row.family, row.quantity) != (
                old.family,
                old.quantity,
            ):
                emit(
                    DriftRule.D1,
                    scope,
                    old.key,
                    ReconKind.MISMATCH,
                    "RC-D11",
                    cid=old.client_id,
                    incident=True,
                )
                continue
            if row.status is OrderStatus.UNKNOWN:
                emit(
                    DriftRule.D1,
                    scope,
                    old.key,
                    ReconKind.UNKNOWN,
                    "RC-D11",
                    cid=old.client_id,
                    incident=True,
                )
                continue
            # Native E2 owns terminal/fill/state transitions; no parallel order state machine.
            if (
                lookup is not None
                and lookup.result.outcome.data_trustworthy
                and lookup.result.snapshot is not None
            ):
                accepted_outcome = lookup.result.outcome
            elif packet.orders is not None and orders is not None and row in orders:
                accepted_outcome = packet.orders.result.outcome
            elif packet.all_orders is not None and history is not None:
                accepted_outcome = packet.all_orders.result.outcome
            else:
                raise ValueError("RECON_ORDER_READ_SOURCE")
            result = VenueResult(accepted_outcome, row)
            updated, effects = apply_evidence(
                old,
                OrderEvidence(
                    EvidenceSource.QUERY,
                    scope,
                    old.key,
                    old.family,
                    old.client_id,
                    read.observed_mono_ns,
                    result=result,
                ),
            )
            order_updates.append(updated)
            incident = any(e.kind.value == "INCIDENT" for e in effects)
            same = (
                old.state == updated.state
                and old.cumulative_quantity == updated.cumulative_quantity
            )
            kind = ReconKind.MATCH if same else ReconKind.DRIFT if stable else ReconKind.PENDING
            if incident:
                kind = ReconKind.MISMATCH
            if row.status is OrderStatus.FILLED:
                table = "RC-D01"
            elif row.status is OrderStatus.PARTIALLY_FILLED:
                table = "RC-D02"
            elif row.status in {
                OrderStatus.CANCELED,
                OrderStatus.EXPIRED,
                OrderStatus.EXPIRED_IN_MATCH,
            }:
                table = "RC-D03" if row.executed_quantity else "RC-D04"
            elif row.status is OrderStatus.REJECTED:
                table = "RC-D05"
            else:
                table = "D1"
            emit(
                DriftRule.D1,
                scope,
                old.key,
                kind,
                table,
                cid=old.client_id,
                incident=incident,
                freeze=not stable or incident,
            )
            if not same:
                actions.append(
                    RepairAction(RepairKind.ADOPT_ORDER, scope, old.key, row.order_id, None)
                )
        for old_algo in local.algos:
            if old_algo.request.scope != scope:
                continue
            actual_algos = (
                []
                if algos is None
                else [
                    r
                    for r in algos
                    if (r.key, r.client_id) == (old_algo.request.key, old_algo.request.client_id)
                ]
            )
            if len(actual_algos) != 1:
                emit(
                    DriftRule.D1,
                    scope,
                    old_algo.request.key,
                    ReconKind.UNKNOWN,
                    "RC-D06",
                    cid=old_algo.request.client_id,
                )
                continue
            actual_algo = actual_algos[0]
            if actual_algo.family is not old_algo.family:
                raise ValueError("RECON_FAMILY")
            assert packet.algos is not None
            updated_algo, effects_algo = apply_algo_evidence(
                old_algo,
                AlgoEvidence(
                    EvidenceSource.QUERY,
                    scope,
                    actual_algo.key,
                    old_algo.family,
                    old_algo.request.client_id,
                    read.observed_mono_ns,
                    result=VenueResult(packet.algos.result.outcome, actual_algo),
                ),
            )
            algo_updates.append(updated_algo)
            kind = ReconKind.MATCH if old_algo.state == updated_algo.state else ReconKind.PENDING
            if actual_algo.status is AlgoStatus.UNKNOWN:
                kind = ReconKind.UNKNOWN
            emit(
                DriftRule.D1,
                scope,
                actual_algo.key,
                kind,
                "RC-D07" if actual_algo.status is AlgoStatus.FINISHED else "RC-D06",
                cid=actual_algo.client_id,
            )
        keys = set(local.tracked_keys | local.held_keys)
        keys |= {p.key for p in local.positions if p.scope == scope}
        keys |= {t.key for t in local.trades if t.scope == scope}
        if positions is not None:
            keys |= {p.key for p in positions}
        for key in sorted((k for k in keys if k.segment is listing), key=_key_order):
            old_position = next((p for p in local.positions if p.key == key), None)
            actual_position = (
                None if positions is None else next((p for p in positions if p.key == key), None)
            )
            if positions is None:
                emit(DriftRule.D2, scope, key, ReconKind.UNKNOWN, "RC-O07")
                continue
            old_qty = Decimal(0) if old_position is None else old_position.signed_quantity
            actual_qty = Decimal(0) if actual_position is None else actual_position.signed_quantity
            unexplained = False
            if old_qty != actual_qty:
                explained_delta = Decimal(0)
                if fills is not None:
                    with localcontext(_ARITHMETIC):
                        explained_delta = sum(
                            (
                                f.quantity if f.side is OrderSide.BUY else -f.quantity
                                for f in fills
                                if f.key == key
                                and (key, f.trade_id) not in local.fill_ids
                                and ownership(_binding(scope, key, f.client_id), local, read)
                                in {ReconOwnership.OWN, ReconOwnership.GUARD_BACKSTOP}
                            ),
                            Decimal(0),
                        )
                explained = fills is not None and old_qty + explained_delta == actual_qty
                unexplained = not explained
                emit(
                    DriftRule.D2,
                    scope,
                    key,
                    ReconKind.DRIFT
                    if explained and stable
                    else ReconKind.PENDING
                    if explained
                    else ReconKind.MISMATCH,
                    "RC-O04"
                    if old_qty == 0 and explained
                    else "RC-O06"
                    if actual_qty == 0
                    else "RC-O07",
                    incident=not explained,
                    freeze=not stable or not explained,
                )
                if explained:
                    actions.append(RepairAction(RepairKind.ADOPT_TRADE, scope, key, None, None))
                else:
                    ntc.add(RiskCode.UNKNOWN_POSITION_STATE)
            else:
                emit(DriftRule.D2, scope, key, ReconKind.MATCH, "D2")
            if actual_qty and actual_position is not None:
                protection = protection_join(local, read, key)
                if protection.kind is ProtectionKind.VERIFIED:
                    emit(
                        DriftRule.D9,
                        scope,
                        key,
                        ReconKind.MATCH,
                        "RC-P07" if protection.duplicate_ids else "RC-P01",
                    )
                    actions.extend(protection.actions)
                else:
                    emit(
                        DriftRule.D9,
                        scope,
                        key,
                        ReconKind.UNKNOWN
                        if protection.kind is ProtectionKind.UNKNOWN
                        else ReconKind.MISMATCH,
                        "RC-P02" if protection.kind is ProtectionKind.UNKNOWN else "RC-P01",
                    )
                    # An unexplained/foreign position must never acquire a core protective writer.
                    if not unexplained:
                        actions.extend(protection.actions)
            for liq in (f for f in local.liquidation if f.key == key):
                if (
                    actual_position is None
                    or actual_position.liquidation_price is None
                    or actual_position.mark_price is None
                ):
                    emit(DriftRule.D4, scope, key, ReconKind.UNKNOWN, "D4")
                    continue
                with localcontext(_ARITHMETIC):
                    discrepancy = (
                        abs(actual_position.liquidation_price - liq.estimated_price)
                        / liq.estimated_price
                    )
                    distance = (
                        abs(actual_position.mark_price - actual_position.liquidation_price)
                        / actual_position.mark_price
                    )
                    close = (
                        discrepancy > policy.liquidation_fraction
                        and distance < liq.required_distance
                    )
                    qty = abs(actual_position.signed_quantity) * liq.reduce_fraction
                emit(DriftRule.D4, scope, key, ReconKind.DRIFT if close else ReconKind.MATCH, "D4")
                if close and qty > 0 and not unexplained:
                    actions.append(RepairAction(RepairKind.LIQ_REDUCE, scope, key, None, qty))
        ownership_rows: tuple[VenueOrder | VenueAlgo, ...] = (
            *observed_orders,
            *(() if algos is None else algos),
        )
        for observed_row in ownership_rows:
            key = observed_row.key
            owner = ownership(_binding(scope, key, observed_row.client_id), local, read)
            native_id = (
                observed_row.order_id
                if isinstance(observed_row, VenueOrder)
                else observed_row.algo_id
            )
            if owner is ReconOwnership.FOREIGN:
                relevant = key in local.tracked_keys | local.held_keys or any(
                    p.key == key and p.signed_quantity
                    for p in (() if positions is None else positions)
                )
                emit(
                    DriftRule.D3,
                    scope,
                    key,
                    ReconKind.MISMATCH if relevant else ReconKind.MATCH,
                    "RC-O03",
                    incident=relevant,
                    freeze=relevant,
                )
            elif owner is ReconOwnership.GUARD_BACKSTOP:
                ntc.add(RiskCode.GUARD_BACKSTOP)
                emit(
                    DriftRule.D14,
                    scope,
                    key,
                    ReconKind.MATCH,
                    "AMEND5:SENT-guard",
                    cid=observed_row.client_id,
                )
                actions.append(RepairAction(RepairKind.ADOPT_ORDER, scope, key, native_id, None))
            elif owner is ReconOwnership.ORPHAN_OURS:
                emit(
                    DriftRule.D14,
                    scope,
                    key,
                    ReconKind.MISMATCH,
                    "RC-O02",
                    cid=observed_row.client_id,
                    incident=True,
                )
                ntc.add(RiskCode.EXCHANGE_INCONSISTENT)
                binding = _binding(scope, key, observed_row.client_id)
                role = None if binding is None else binding.role
                actions.append(
                    RepairAction(
                        RepairKind.CANCEL_BY_ID if role in _ENTRY_ROLES else RepairKind.ADOPT_ORDER,
                        scope,
                        key,
                        native_id,
                        None,
                    )
                )
        if fills is None:
            emit(DriftRule.D10, scope, None, ReconKind.UNKNOWN, "D10:missing-fills")
        else:
            emit(DriftRule.D10, scope, None, ReconKind.MATCH, "D10:exact-native-trade-id")
            for fill in fills:
                owner = ownership(_binding(scope, fill.key, fill.client_id), local, read)
                if owner is ReconOwnership.GUARD_BACKSTOP:
                    ntc.add(RiskCode.GUARD_BACKSTOP)
        # Wallet amounts cannot be converted between collateral assets without a valuation fact.
        if balances is None:
            emit(DriftRule.D5, scope, None, ReconKind.UNKNOWN, "RC-O09")
        for pool in (p for p in local.expected_pools if p.venue is listing):
            actual_balance = (
                None
                if balances is None
                else next((b for b in balances if b.asset == pool.asset), None)
            )
            if actual_balance is None or local.equity is None:
                emit(DriftRule.D5, scope, None, ReconKind.UNKNOWN, "RC-O09")
                continue
            with localcontext(_ARITHMETIC):
                tolerance = max(policy.balance_fraction * local.equity, policy.balance_min_units)
                delta = actual_balance.wallet_balance - pool.wallet_balance
            emit(
                DriftRule.D5,
                scope,
                None,
                ReconKind.MATCH if abs(delta) <= tolerance else ReconKind.MISMATCH,
                "RC-O09",
            )
            if abs(delta) > tolerance:
                ntc.add(RiskCode.EXCHANGE_INCONSISTENT)
                # No unexplained wallet movement is relabeled a withdrawal or a known deposit.
        if configs is None:
            emit(DriftRule.D6, scope, None, ReconKind.UNKNOWN, "RC-O10")
        for expected in (c for c in local.expected_configs if c.scope == scope):
            actual_config = (
                None
                if configs is None
                else next(
                    (c for c in configs if (c.kind, c.key) == (expected.kind, expected.key)), None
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
                emit(rule, scope, expected.key, kind, "RC-O10")
                if kind is ReconKind.DRIFT:
                    is_flat = positions is not None and not any(
                        p.signed_quantity and (expected.key is None or p.key == expected.key)
                        for p in positions
                    )
                    no_ours = (
                        orders is not None
                        and algos is not None
                        and not any(
                            ownership(_binding(scope, r.key, r.client_id), local, read)
                            is not ReconOwnership.FOREIGN
                            and (expected.key is None or r.key == expected.key)
                            for r in cast("tuple[VenueOrder | VenueAlgo, ...]", (*orders, *algos))
                        )
                    )
                    actions.append(
                        RepairAction(
                            RepairKind.SETTING_CHECK
                            if is_flat and no_ours
                            else RepairKind.ADOPT_CONFIG,
                            scope,
                            expected.key,
                            None,
                            None,
                        )
                    )
        for funding in (f for f in local.funding if f.scope == scope):
            with localcontext(_ARITHMETIC):
                expected_amount = funding.rate * funding.notional
                tolerance = abs(expected_amount) * policy.funding_fraction
                wrong = abs(funding.actual_amount - expected_amount) > tolerance
            emit(
                DriftRule.D11,
                scope,
                funding.key,
                ReconKind.MISMATCH if wrong else ReconKind.MATCH,
                "D11",
                incident=wrong,
                freeze=False,
            )
        for contract in (c for c in local.contracts if c.scope == scope):
            emit(
                DriftRule.D15,
                scope,
                contract.key,
                ReconKind.MATCH,
                "D15:adapter-delivery" if contract.delivered else "D15",
            )
            if contract.session_open is False:
                emit(DriftRule.D16, scope, contract.key, ReconKind.MATCH, "D16:closed-session")
    # Account-level controls are observational. UNKNOWN is never a successful mode/key check.
    scope = VenueScope(
        book=local.book, venue_id=local.venue_id, segment=sorted(required, key=lambda s: s.value)[0]
    )
    modes = read.modes
    unsupported = modes is None or modes.one_way is not True or modes.single_asset_ok is not True
    emit(
        DriftRule.D8,
        scope,
        None,
        ReconKind.UNKNOWN
        if modes is None
        else ReconKind.MISMATCH
        if unsupported
        else ReconKind.MATCH,
        "RC-O10",
    )
    if unsupported:
        ntc.add(RiskCode.ACCOUNT_MODE_UNSUPPORTED)
    locked = None if modes is None else modes.trading_locked
    emit(
        DriftRule.D12,
        scope,
        None,
        ReconKind.UNKNOWN if locked is None else ReconKind.MISMATCH if locked else ReconKind.MATCH,
        "D12",
    )
    permissions = read.permissions
    if permissions is None:
        emit(DriftRule.D13, scope, None, ReconKind.UNKNOWN, "D13")
    else:
        funds_access = permissions.withdraw is True or permissions.transfer is True
        if funds_access:
            emit(DriftRule.D13, scope, None, ReconKind.MISMATCH, "D13:funds-access", incident=True)
            ntc.add(RiskCode.WITHDRAWAL_PERMISSION_DETECTED)
            halted, void_live = True, True
        elif (
            permissions.trade is None
            or permissions.withdraw is None
            or permissions.transfer is None
        ):
            emit(DriftRule.D13, scope, None, ReconKind.UNKNOWN, "D13")
        elif local.permissions is not None and permissions != local.permissions:
            emit(
                DriftRule.D13,
                scope,
                None,
                ReconKind.DRIFT,
                "D13:permissions-changed",
                incident=True,
            )
        else:
            emit(DriftRule.D13, scope, None, ReconKind.MATCH, "D13")
    if (blocked or account_hold) and local.unresolved_since_mono_ns is not None:
        if read.observed_mono_ns < local.unresolved_since_mono_ns:
            raise ValueError("RECON_RESOLVE_WINDOW")
        if read.observed_mono_ns - local.unresolved_since_mono_ns >= policy.max_resolve_ns:
            halted = True
            ntc.add(RiskCode.RECONCILIATION_FAILED)
    ordered = tuple(
        sorted(
            verdicts,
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
            set(actions),
            key=lambda a: (
                a.scope.segment.value,
                "" if a.key is None else a.key.symbol,
                a.kind.value,
                a.target_id or "",
            ),
        )
    )
    return ReconVerdicts(
        local.book,
        local.venue_id,
        read.as_of_utc_ns,
        ordered,
        frozenset(blocked),
        account_hold,
        catalogue_order(ntc),
        halted,
        void_live,
        unique_actions,
        tuple(sorted(read_keys, key=_key_order)),
        tuple(order_updates),
        tuple(algo_updates),
    )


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
    # Native conditional entry facts absent from VenueAlgo (entry limit/stop) are
    # supplied explicitly. Every potentially increasing order needs one bound row.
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


def build_account_state(
    local: ReconLocalState, read: ReadSet, facts: AccountProjectionFacts, verdicts: ReconVerdicts
) -> AccountProjection:
    """H5-04: accurate native risk input, including foreign account exposure.

    This is a projection, not permission to enter. Missing actual fields make it
    unavailable; a complete exposure view can remain reconciled=False. Durable
    comes only from the supplied account lifetime, never from a successful read.
    """
    if type(facts) is not AccountProjectionFacts or type(verdicts) is not ReconVerdicts:
        raise ValueError("RECON_PROJECTION_TYPE")
    local, read, facts = replace(local), replace(read), replace(facts)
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
    # Recompute the pure decision binding. A caller-created MATCH verdict cannot
    # mark an unresolved account reconciled. Different policies need their actual
    # verdict owner to project with a separately reviewed policy-bound extension.
    actual_verdicts = compare(local, read)
    if verdicts != actual_verdicts:
        raise ValueError("RECON_PROJECTION_VERDICT")
    missing: set[str] = set()
    positions: list[HeldPosition] = []
    entries: list[WorkingEntry] = []
    pools: list[PoolBalance] = []
    seen_position_facts: set[InstrumentKey] = set()
    seen_entries: set[str] = set()
    seen_pools: set[tuple[ContractVenue, str]] = set()
    for listing in sorted(SEGMENTS_OF[read.venue_id], key=lambda segment: segment.value):
        scope = VenueScope(book=read.book, venue_id=read.venue_id, segment=listing)
        packet = read.segment(scope)
        if packet is None:
            missing.add(f"{listing.value}:segment")
            continue
        observed_positions = _rows(packet.positions, VenuePosition)
        observed_orders = _rows(packet.orders, VenueOrder)
        observed_algos = _rows(packet.algos, VenueAlgo)
        balances = _rows(packet.balances, VenueBalance)
        if (
            observed_positions is None
            or observed_orders is None
            or observed_algos is None
            or balances is None
        ):
            missing.add(f"{listing.value}:exposure-read")
            continue
        for balance in balances:
            pool = next(
                (p for p in facts.pools if (p.venue, p.asset) == (listing, balance.asset)), None
            )
            if pool is None or balance.available_balance is None:
                missing.add(f"{listing.value}:pool:{balance.asset}")
                continue
            if (
                pool.wallet_balance != balance.wallet_balance
                or pool.available_balance != balance.available_balance
            ):
                raise ValueError("RECON_POOL_FACT_MISMATCH")
            pools.append(pool)
            seen_pools.add((listing, balance.asset))
        for row in observed_positions:
            if row.signed_quantity == 0:
                continue
            supplement = next(
                (f for f in facts.positions if (f.scope, f.position.key) == (scope, row.key)), None
            )
            if supplement is None:
                missing.add(f"{listing.value}:position:{row.key.symbol}")
                continue
            original = supplement.position
            if (
                original.direction,
                original.quantity,
                original.margin_asset,
                original.margin_type,
            ) != (
                PositionDirection.LONG if row.signed_quantity > 0 else PositionDirection.SHORT,
                abs(row.signed_quantity),
                row.margin_asset,
                row.margin_type,
            ):
                raise ValueError("RECON_POSITION_FACT_MISMATCH")
            if (
                (row.entry_price is not None and original.entry_price != row.entry_price)
                or (row.leverage is not None and original.leverage != row.leverage)
                or (
                    row.liquidation_price is not None
                    and row.liquidation_price > 0
                    and original.liquidation_price != row.liquidation_price
                )
            ):
                raise ValueError("RECON_POSITION_FACT_MISMATCH")
            joined = protection_join(local, read, row.key)
            trades = [
                t
                for t in local.trades
                if t.key == row.key and t.scope == scope and t.state is not TradeState.CLOSED
            ]
            trade_ref = (
                trades[0].trade_id
                if len(trades) == 1
                and any(
                    b in local.journal_clients
                    for b in (
                        ClientBinding(scope, row.key, cid) for cid in trades[0].entry_client_ids
                    )
                )
                else None
            )
            payload = cast("dict[str, object]", _payload(original))
            payload["stop_price"] = (
                joined.stop_price if joined.kind is ProtectionKind.VERIFIED else None
            )
            payload["trade_ref"] = trade_ref
            positions.append(HeldPosition.model_validate(payload, strict=True))
            seen_position_facts.add(row.key)
        native_entries: tuple[VenueOrder | VenueAlgo, ...] = (*observed_orders, *observed_algos)
        for native in native_entries:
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
                continue
            # A foreign entry affects the same account risk and cannot disappear
            # merely because it lacks one of this program's client identifiers.
            if native.client_id is None:
                missing.add(f"{listing.value}:entry-without-client-id")
                continue
            entry = next(
                (
                    e
                    for e in facts.working_entries
                    if (e.key, e.client_order_id) == (native.key, native.client_id)
                ),
                None,
            )
            if entry is None or entry_quantity is None:
                missing.add(f"{listing.value}:entry:{native.client_id}")
                continue
            if (entry.direction, entry.quantity) != (
                PositionDirection.LONG if native.side is Side.BUY else PositionDirection.SHORT,
                entry_quantity,
            ) or native.side not in {Side.BUY, Side.SELL}:
                raise ValueError("RECON_ENTRY_FACT_MISMATCH")
            if (
                isinstance(native, VenueOrder)
                and native.price is not None
                and native.price > 0
                and entry.price != native.price
            ):
                raise ValueError("RECON_ENTRY_FACT_MISMATCH")
            if entry.trade_ref is not None and not any(
                t.trade_id == entry.trade_ref
                and t.key == native.key
                and native.client_id in t.entry_client_ids
                for t in local.trades
            ):
                raise ValueError("RECON_ENTRY_TRADE_LINK")
            state = (
                WorkingEntryState.UNKNOWN
                if native.status.value == "UNKNOWN"
                else WorkingEntryState.WORKING
            )
            data = cast("dict[str, object]", _payload(entry))
            data["state"] = state
            entries.append(WorkingEntry.model_validate(data, strict=True))
            seen_entries.add(native.client_id)
    if (
        len(seen_position_facts) != len(facts.positions)
        or len(seen_entries) != len(facts.working_entries)
        or len(seen_pools) != len(facts.pools)
    ):
        # Extra supplements are stale/foreign input, not evidence of an exchange row.
        if not missing:
            raise ValueError("RECON_UNUSED_PROJECTION_FACT")
    if read.modes is None:
        missing.add("account:modes")
    if not read.full:
        missing.add("account:full-read")
    if missing:
        return AccountProjection(None, tuple(sorted(missing)))
    assert read.modes is not None
    account = AccountState(
        as_of_utc_ns=read.as_of_utc_ns,
        venue_id=read.venue_id,
        durable=facts.lifetime is not AccountLifetime.PROCESS_LOCAL,
        reconciled=verdicts.consistent,
        pools=tuple(pools),
        positions=tuple(positions),
        working_entries=tuple(entries),
        modes=_copy_model(read.modes, AccountModes),
        settlement_pool=facts.settlement_pool,
    )
    return AccountProjection(account, ())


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
    # No raw wallet amounts in the report; unknown fractions remain null.
    balance_change_fractions: tuple[tuple[str, Decimal], ...] | None


def recon_report(
    report_id: str, trigger: str, scope: str, read: ReadSet, verdicts: ReconVerdicts
) -> ReconReport:
    """Externally supplied identity; a repair proposal never reports REPAIRED."""
    _text(report_id)
    _text(trigger)
    _text(scope)
    read = replace(read)
    if (verdicts.book, verdicts.venue_id, verdicts.as_of_utc_ns) != (
        read.book,
        read.venue_id,
        read.as_of_utc_ns,
    ):
        raise ValueError("RECON_REPORT_SCOPE")
    positions: list[VenuePosition] = []
    orders: list[VenueOrder] = []
    position_known, order_known = True, True
    for segment in read.segments:
        p, o = _rows(segment.positions, VenuePosition), _rows(segment.orders, VenueOrder)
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
        report_id=report_id,
        trigger=trigger,
        scope=scope,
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
    )
