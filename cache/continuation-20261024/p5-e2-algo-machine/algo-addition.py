

# Conditional ALGO additions, P5 5.2 A1-A13. Normal-order definitions above remain exact.
# Effects request future owner work; none sends, commits, reads time or verifies a release.


class AlgoState(StrEnum):
    CREATED = "CREATED"
    SENT = "SENT"
    ACKED = "ACKED"
    TRIGGERED = "TRIGGERED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"
    REJECTED = "REJECTED"
    UNKNOWN = "UNKNOWN"
    ACCEPTED_PENDING = "ACCEPTED_PENDING"


class AlgoEffectKind(StrEnum):
    START_PROTECTION_CHECK = "START_PROTECTION_CHECK"
    VERIFY_ALGO = "VERIFY_ALGO"
    FOLLOW_ENGINE_ORDER = "FOLLOW_ENGINE_ORDER"
    VERIFY_POSITION = "VERIFY_POSITION"
    VERIFY_ENTRY_FILLS = "VERIFY_ENTRY_FILLS"
    PROTECTION_MISSING = "PROTECTION_MISSING"
    EMERGENCY_REDUCE_ONLY_MARKET = "EMERGENCY_REDUCE_ONLY_MARKET"
    REPLACE_PROTECTION = "REPLACE_PROTECTION"
    FALLBACK_QUANTITY_COVER = "FALLBACK_QUANTITY_COVER"
    PERSIST_WHOLE_POSITION_REFUSAL = "PERSIST_WHOLE_POSITION_REFUSAL"
    ENGINE_FAULT = "ENGINE_FAULT"
    QUERY_USDM_ALGO_BY_CLIENT_ID = "QUERY_USDM_ALGO_BY_CLIENT_ID"
    QUERY_COINM_OPEN_ALGOS_POSITION_ALL_ORDERS = "QUERY_COINM_OPEN_ALGOS_POSITION_ALL_ORDERS"


@dataclass(frozen=True, slots=True)
class AlgoEffect:
    kind: AlgoEffectKind | EffectKind
    order_id: str | None = None
    due_mono_ns: int | None = None
    quantity: Decimal | None = None


def _algo_effect(*kinds: AlgoEffectKind | EffectKind) -> tuple[AlgoEffect, ...]:
    return tuple(AlgoEffect(kind) for kind in kinds)


_ALGO_TERMINAL: Final = frozenset(
    {AlgoState.FILLED, AlgoState.CANCELED, AlgoState.EXPIRED, AlgoState.REJECTED}
)
_ALGO_CANCEL_READ_NS: Final = NS_PER_SECOND // 2


@dataclass(frozen=True, slots=True)
class AlgoRecord:
    """Original conditional request and explicit trusted config; no inferred cover.

    The protection deadline belongs to the original fill/attempt, so ACK/fallback
    never moves it. Native child IDs are opaque strings, never derived from cids.
    """

    request: AlgoRequest
    family: ContractFamily
    protection_deadline_mono_ns: int
    trigger_stall_ns: int
    settle_window_ns: int
    entry_client_id: str | None = None
    state: AlgoState | None = None
    algo_id: str | None = None
    child_order_id: str | None = None
    pending_op: PendingOp = PendingOp.NONE
    sent_mono_ns: int | None = None
    last_source: EvidenceSource | None = None
    last_timed_source: EvidenceSource | None = None
    last_exchange_ms: int | None = None
    last_observed_mono_ns: int | None = None
    verification_due_mono_ns: int | None = None
    triggering_since_mono_ns: int | None = None
    cancel_read_due_mono_ns: int | None = None
    expired_observed_mono_ns: int | None = None
    rejection_reason_raw: str | None = None
    engine_cumulative_quantity: Decimal = Decimal(0)
    position: VenuePosition | None = None
    position_observed_mono_ns: int | None = None

    def __post_init__(self) -> None:
        if type(self.request) is not AlgoRequest or type(self.family) is not ContractFamily:
            raise ValueError("E2_INVALID_ALGO")
        object.__setattr__(self, "request", AlgoRequest.model_validate(self.request, strict=True))
        if (
            (self.state is not None and type(self.state) is not AlgoState)
            or type(self.pending_op) is not PendingOp
            or not _uint(self.protection_deadline_mono_ns)
            or not _uint(self.trigger_stall_ns)
            or self.trigger_stall_ns == 0
            or not _uint(self.settle_window_ns)
            or not _decimal(self.engine_cumulative_quantity)
        ):
            raise ValueError("E2_INVALID_ALGO")
        for value in (
            self.sent_mono_ns,
            self.last_exchange_ms,
            self.last_observed_mono_ns,
            self.verification_due_mono_ns,
            self.triggering_since_mono_ns,
            self.cancel_read_due_mono_ns,
            self.expired_observed_mono_ns,
            self.position_observed_mono_ns,
        ):
            if value is not None:
                _time(value)
        if self.last_source is not None and self.last_source not in _PRIORITY:
            raise ValueError("E2_INVALID_ALGO_SOURCE")
        if self.last_timed_source is not None and self.last_timed_source not in {
            EvidenceSource.REST, EvidenceSource.QUERY
        }:
            raise ValueError("E2_INVALID_ALGO_SOURCE")
        for value in (self.algo_id, self.child_order_id, self.rejection_reason_raw):
            if value is not None and (type(value) is not str or not value or "\x00" in value):
                raise ValueError("E2_INVALID_ALGO_TEXT")
        if self.entry_client_id is not None and (
            type(self.entry_client_id) is not str
            or OWN_CLIENT_ID_RE.fullmatch(self.entry_client_id) is None
            or self.entry_client_id[3] != _BOOK_LETTER[self.scope.book]
        ):
            raise ValueError("E2_INVALID_ENTRY_BINDING")
        if self.state is AlgoState.TRIGGERED and self.child_order_id is None:
            raise ValueError("E2_MISSING_ENGINE_ID")
        if (self.position is None) != (self.position_observed_mono_ns is None):
            raise ValueError("E2_MISSING_POSITION_TIME")
        if self.position is not None:
            checked = _position(self.position)
            if (checked.scope, checked.key, checked.family) != (self.scope, self.key, self.family):
                raise ValueError("E2_SCOPE_MISMATCH")
            object.__setattr__(self, "position", checked)

    @property
    def scope(self) -> VenueScope:
        return self.request.scope

    @property
    def key(self) -> InstrumentKey:
        return self.request.key

    @property
    def client_id(self) -> str:
        return self.request.client_id


@dataclass(frozen=True, slots=True)
class AlgoEvidence:
    """A native observation bundle accepted at explicit receiver time.

    A stream keeps its own receiver stamp; fresh position/fill reads may be
    collected after that stamp but never after this bundle's observed time.
    No stream E/T/triggerTime is substituted for an algo updateTime.
    """

    source: EvidenceSource
    scope: VenueScope
    key: InstrumentKey
    family: ContractFamily
    client_id: str
    observed_mono_ns: int
    result: VenueResult[VenueAlgo] | None = None
    event: AlgoEvent | None = None
    position: ReadObservation[VenuePosition] | None = None
    cover_fills: ReadObservation[tuple[VenueFill, ...]] | None = None
    ack_semantics: AckSemantics | None = None


@dataclass(frozen=True, slots=True)
class AlgoEngineEvidence:
    source: EvidenceSource
    scope: VenueScope
    key: InstrumentKey
    family: ContractFamily
    client_id: str
    observed_mono_ns: int
    result: VenueResult[VenueOrder] | None = None
    event: OrderEvent | None = None


@dataclass(frozen=True, slots=True)
class AlgoPositionEvidence:
    observation: ReadObservation[VenuePosition]
    observed_mono_ns: int


AlgoEvidenceInput = LocalEvidence | AlgoEvidence | AlgoEngineEvidence | AlgoPositionEvidence | TimerEvidence


@dataclass(frozen=True, slots=True)
class _AlgoNative:
    status: AlgoStatus
    algo_id: str
    child_order_id: str | None
    exchange_ms: int | None
    received_mono_ns: int
    rejection_reason_raw: str | None


def _algo_bound(
    record: AlgoRecord,
    scope: VenueScope,
    key: InstrumentKey,
    family: ContractFamily,
    client_id: str,
) -> None:
    if (
        type(scope) is not VenueScope
        or type(key) is not InstrumentKey
        or type(family) is not ContractFamily
        or type(client_id) is not str
        or (scope, key, family, client_id) != (record.scope, record.key, record.family, record.client_id)
    ):
        raise ValueError("E2_SCOPE_MISMATCH")


def _algo_read[T](
    record: AlgoRecord, read: ReadObservation[T], minimum: int, now: int
) -> VenueResult[T]:
    if type(read) is not ReadObservation:
        raise ValueError("E2_INVALID_ALGO_READ")
    _algo_bound(record, read.scope, read.key, read.family, read.client_id)
    _time(read.observed_mono_ns)
    if not minimum <= read.observed_mono_ns <= now:
        raise ValueError("E2_STALE_ALGO_READ")
    return _result(read.result)


def _algo_seen(record: AlgoRecord, observed: int) -> int:
    previous = record.last_observed_mono_ns
    return observed if previous is None else max(previous, observed)


def _algo_pending(record: AlgoRecord, observed: int) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    return replace(
        record, state=AlgoState.UNKNOWN, last_observed_mono_ns=_algo_seen(record, observed)
    ), _algo_effect(EffectKind.FREEZE_ENTRY, AlgoEffectKind.VERIFY_ALGO)


def _algo_queries(record: AlgoRecord) -> tuple[AlgoEffect, ...]:
    if record.scope.segment in BINANCE_SEGMENTS:
        segment = require_binance_segment(record.scope.segment)
        kind = (
            AlgoEffectKind.QUERY_USDM_ALGO_BY_CLIENT_ID
            if segment is ContractVenue.USD_M
            else AlgoEffectKind.QUERY_COINM_OPEN_ALGOS_POSITION_ALL_ORDERS
        )
        return _algo_effect(kind)
    return _algo_effect(AlgoEffectKind.VERIFY_ALGO)


def _algo_native(record: AlgoRecord, evidence: AlgoEvidence) -> _AlgoNative | None:
    _algo_bound(record, evidence.scope, evidence.key, evidence.family, evidence.client_id)
    _time(evidence.observed_mono_ns)
    if type(evidence.source) is not EvidenceSource or evidence.source not in _PRIORITY:
        raise ValueError("E2_INVALID_ALGO_SOURCE")
    if evidence.source is EvidenceSource.STREAM:
        if type(evidence.event) is not AlgoEvent or evidence.result is not None:
            raise ValueError("E2_INVALID_ALGO_EVENT")
        event = AlgoEvent.model_validate(evidence.event, strict=True)
        if event.stamp.received_mono_ns > evidence.observed_mono_ns:
            raise ValueError("E2_RECEIVER_TIME_MISMATCH")
        if (event.stamp.scope, event.key) != (record.scope, record.key):
            raise ValueError("E2_SCOPE_MISMATCH")
        native = _AlgoNative(
            event.status, event.algo_id, event.child_order_id, None,
            event.stamp.received_mono_ns, event.rejection_reason_raw
        )
        cid = event.client_algo_id
    else:
        if evidence.event is not None or evidence.result is None:
            raise ValueError("E2_INVALID_ALGO_RESULT")
        result = _result(evidence.result)
        if result.snapshot is None:
            return None
        if type(result.snapshot) is not VenueAlgo:
            raise ValueError("E2_INVALID_ALGO_SNAPSHOT")
        row = VenueAlgo.model_validate(result.snapshot, strict=True)
        if (row.scope, row.key, row.family) != (record.scope, record.key, record.family):
            raise ValueError("E2_SCOPE_MISMATCH")
        native = _AlgoNative(
            row.status, row.algo_id, row.child_order_id, row.update_time_ms,
            evidence.observed_mono_ns, None
        )
        cid = row.client_id
    if cid is not None and cid != record.client_id:
        raise ValueError("E2_ALGO_IDENTITY_MISMATCH")
    if record.algo_id is not None and native.algo_id != record.algo_id:
        raise ValueError("E2_ALGO_IDENTITY_MISMATCH")
    if cid is None and record.algo_id != native.algo_id:
        raise ValueError("E2_UNBOUND_ALGO")
    if record.child_order_id is not None and native.child_order_id not in {
        None, record.child_order_id
    }:
        raise ValueError("E2_ENGINE_IDENTITY_MISMATCH")
    return native


def _algo_position(
    record: AlgoRecord, read: ReadObservation[VenuePosition] | None, minimum: int, now: int
) -> AlgoRecord:
    if read is None:
        return record
    result = _algo_read(record, read, minimum, now)
    if not result.outcome.data_trustworthy or result.snapshot is None:
        return record
    position = _position(result.snapshot)
    if (position.scope, position.key, position.family) != (record.scope, record.key, record.family):
        raise ValueError("E2_SCOPE_MISMATCH")
    return replace(record, position=position, position_observed_mono_ns=read.observed_mono_ns)


def _algo_expiry(record: AlgoRecord, now: int) -> tuple[AlgoEffect, ...]:
    position = record.position
    if (
        position is None
        or record.position_observed_mono_ns is None
        or record.expired_observed_mono_ns is None
        or record.position_observed_mono_ns < record.expired_observed_mono_ns
    ):
        return _algo_effect(AlgoEffectKind.VERIFY_POSITION)
    if position.signed_quantity == 0:
        return ()
    action = (
        AlgoEffectKind.REPLACE_PROTECTION
        if now < record.protection_deadline_mono_ns
        else AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET
    )
    return _algo_effect(AlgoEffectKind.PROTECTION_MISSING, action)


def _algo_cover_quantity(record: AlgoRecord, evidence: AlgoEvidence) -> Decimal | None:
    if evidence.cover_fills is None or record.entry_client_id is None:
        return None
    result = _algo_read(record, evidence.cover_fills, 0, evidence.observed_mono_ns)
    if not result.outcome.data_trustworthy or type(result.snapshot) is not tuple:
        return None
    seen: set[tuple[str, str]] = set()
    quantity = Decimal(0)
    for raw in result.snapshot:
        if type(raw) is not VenueFill:
            raise ValueError("E2_INVALID_COVER_FILL")
        fill = VenueFill.model_validate(raw, strict=True)
        identity = (fill.order_id, fill.trade_id)
        if (
            (fill.scope, fill.key) != (record.scope, record.key)
            or fill.client_id != record.entry_client_id
            or fill.ownership is not Ownership.OWN
            or identity in seen
        ):
            raise ValueError("E2_UNBOUND_COVER_FILL")
        seen.add(identity)
        with localcontext(_ARITHMETIC):
            quantity += fill.quantity
    return quantity if quantity > 0 else None


def _algo_without_snapshot(
    record: AlgoRecord, evidence: AlgoEvidence
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    if evidence.result is None:
        raise ValueError("E2_MISSING_ALGO_RESULT")
    result = _result(evidence.result)
    code = result.outcome.exchange_code
    if record.state in _ALGO_TERMINAL:
        return record, _algo_effect(EffectKind.INCIDENT, AlgoEffectKind.VERIFY_ALGO)
    if record.pending_op is PendingOp.CANCEL:
        if (
            evidence.source is EvidenceSource.REST
            and record.scope.segment in BINANCE_SEGMENTS
            and code == -4117
        ):
            require_binance_segment(record.scope.segment)
            due = evidence.observed_mono_ns + _ALGO_CANCEL_READ_NS
            return replace(record, cancel_read_due_mono_ns=due), (
                AlgoEffect(AlgoEffectKind.VERIFY_ALGO, due_mono_ns=due),
            )
        return record, _algo_effect(AlgoEffectKind.VERIFY_ALGO)
    if evidence.source is EvidenceSource.QUERY:
        return record, _algo_queries(record)
    if record.state not in {AlgoState.SENT, AlgoState.ACCEPTED_PENDING}:
        return _algo_pending(record, evidence.observed_mono_ns)
    if (
        result.outcome.outcome_class is OutcomeClass.ACCEPTED
        and evidence.ack_semantics is AckSemantics.ASYNC_ACCEPT
    ):
        return replace(record, state=AlgoState.ACCEPTED_PENDING), _algo_effect(AlgoEffectKind.VERIFY_ALGO)
    if record.scope.segment in BINANCE_SEGMENTS and evidence.source is EvidenceSource.REST:
        require_binance_segment(record.scope.segment)
        if result.outcome.outcome_class is OutcomeClass.REJECTED:
            rejected = replace(record, state=AlgoState.REJECTED)
            if code in {-2021, -4142}:
                return rejected, _algo_effect(
                    AlgoEffectKind.PROTECTION_MISSING, AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET
                )
            if code in {-4137, -4138} and record.request.close_position:
                effects = _algo_effect(AlgoEffectKind.PERSIST_WHOLE_POSITION_REFUSAL)
                if evidence.observed_mono_ns >= record.protection_deadline_mono_ns:
                    return rejected, effects + _algo_effect(AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET)
                quantity = _algo_cover_quantity(record, evidence)
                return rejected, effects + (
                    (AlgoEffect(AlgoEffectKind.FALLBACK_QUANTITY_COVER, quantity=quantity),)
                    if quantity is not None else _algo_effect(AlgoEffectKind.VERIFY_ENTRY_FILLS)
                )
            if code in {-4045, -4120}:
                effects = _algo_effect(AlgoEffectKind.PROTECTION_MISSING)
                if code == -4120:
                    effects += _algo_effect(AlgoEffectKind.ENGINE_FAULT)
                return rejected, effects
    if result.outcome.outcome_class in {
        OutcomeClass.REJECTED, OutcomeClass.AUTH_OR_CLOCK,
        OutcomeClass.RETRYABLE_FAILURE, OutcomeClass.NOT_SENT
    }:
        return replace(record, state=AlgoState.REJECTED), _algo_effect(
            AlgoEffectKind.PROTECTION_MISSING, AlgoEffectKind.VERIFY_ALGO
        )
    updated, effects = _algo_pending(record, evidence.observed_mono_ns)
    return updated, effects + _algo_queries(record)


def _algo_remember(
    record: AlgoRecord, evidence: AlgoEvidence, native: _AlgoNative, state: AlgoState
) -> AlgoRecord:
    due = record.verification_due_mono_ns
    if evidence.source is EvidenceSource.STREAM:
        if due is None:
            due = native.received_mono_ns + record.settle_window_ns
    else:
        due = None
    return replace(
        record, state=state, algo_id=native.algo_id,
        child_order_id=native.child_order_id or record.child_order_id,
        last_source=evidence.source,
        last_timed_source=evidence.source if native.exchange_ms is not None else record.last_timed_source,
        last_exchange_ms=native.exchange_ms if native.exchange_ms is not None else record.last_exchange_ms,
        last_observed_mono_ns=_algo_seen(record, evidence.observed_mono_ns),
        verification_due_mono_ns=due,
        rejection_reason_raw=native.rejection_reason_raw or record.rejection_reason_raw,
        pending_op=PendingOp.NONE if state in _ALGO_TERMINAL else record.pending_op,
    )


def _algo_observation(
    record: AlgoRecord, evidence: AlgoEvidence
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    if record.state in {None, AlgoState.CREATED}:
        raise ValueError("E2_ILLEGAL_ALGO_TRANSITION")
    if evidence.ack_semantics is not None and type(evidence.ack_semantics) is not AckSemantics:
        raise ValueError("E2_INVALID_ACK_SEMANTICS")
    native = _algo_native(record, evidence)
    if native is None:
        return _algo_without_snapshot(record, evidence)
    if record.state in _ALGO_TERMINAL:
        return record, _algo_effect(EffectKind.INCIDENT, AlgoEffectKind.VERIFY_ALGO)
    if (
        native.exchange_ms is not None and record.last_exchange_ms is not None
        and (
            native.exchange_ms < record.last_exchange_ms
            or (
                native.exchange_ms == record.last_exchange_ms
                and record.last_timed_source in _PRIORITY
                and _PRIORITY[evidence.source] < _PRIORITY[record.last_timed_source]
            )
        )
    ) or (
        evidence.source is EvidenceSource.STREAM
        and record.last_observed_mono_ns is not None
        and native.received_mono_ns < record.last_observed_mono_ns
    ):
        return record, _algo_effect(AlgoEffectKind.VERIFY_ALGO)
    updated = _algo_position(record, evidence.position, native.received_mono_ns, evidence.observed_mono_ns)
    status = native.status
    if status is AlgoStatus.UNKNOWN:
        return _algo_pending(updated, evidence.observed_mono_ns)
    if status is AlgoStatus.NEW:
        if record.state is AlgoState.TRIGGERED:
            return _algo_pending(updated, evidence.observed_mono_ns)
        result = _algo_remember(updated, evidence, native, AlgoState.ACKED)
        return result, (
            AlgoEffect(AlgoEffectKind.START_PROTECTION_CHECK, due_mono_ns=record.protection_deadline_mono_ns),
        )
    if status in {AlgoStatus.TRIGGERING, AlgoStatus.TRIGGERED, AlgoStatus.FINISHED}:
        child = native.child_order_id or record.child_order_id
        state = AlgoState.TRIGGERED if child is not None else record.state
        if state is None:
            raise ValueError("E2_ILLEGAL_ALGO_TRANSITION")
        result = _algo_remember(updated, evidence, native, state)
        if status is AlgoStatus.TRIGGERING:
            since = record.triggering_since_mono_ns
            if since is None:
                since = native.received_mono_ns
            result = replace(result, triggering_since_mono_ns=since)
            if evidence.source is EvidenceSource.QUERY and evidence.observed_mono_ns - since > record.trigger_stall_ns:
                return result, _algo_effect(
                    AlgoEffectKind.PROTECTION_MISSING, AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET
                )
        elif status is AlgoStatus.TRIGGERED:
            result = replace(result, triggering_since_mono_ns=None)
        if child is not None:
            return result, (AlgoEffect(AlgoEffectKind.FOLLOW_ENGINE_ORDER, order_id=child),)
        if status is AlgoStatus.FINISHED:
            result, effects = _algo_pending(result, evidence.observed_mono_ns)
            return result, effects + _algo_queries(record)
        return result, _algo_effect(AlgoEffectKind.VERIFY_ALGO)
    if status is AlgoStatus.REJECTED:
        result = _algo_remember(updated, evidence, native, AlgoState.REJECTED)
        return result, _algo_effect(
            AlgoEffectKind.PROTECTION_MISSING, AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET
        )
    if status is AlgoStatus.EXPIRED:
        result = _algo_remember(updated, evidence, native, AlgoState.EXPIRED)
        result = replace(result, expired_observed_mono_ns=native.received_mono_ns)
        return result, _algo_expiry(result, evidence.observed_mono_ns)
    if status is AlgoStatus.CANCELED:
        if record.pending_op is not PendingOp.CANCEL:
            result, effects = _algo_pending(updated, evidence.observed_mono_ns)
            return result, effects + _algo_effect(EffectKind.INCIDENT)
        return _algo_remember(updated, evidence, native, AlgoState.CANCELED), ()
    raise ValueError("E2_UNSUPPORTED_ALGO_STATUS")


def _algo_engine(
    record: AlgoRecord, evidence: AlgoEngineEvidence
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    _algo_bound(record, evidence.scope, evidence.key, evidence.family, evidence.client_id)
    _time(evidence.observed_mono_ns)
    if type(evidence.source) is not EvidenceSource or evidence.source not in {
        EvidenceSource.QUERY, EvidenceSource.STREAM
    } or record.child_order_id is None:
        raise ValueError("E2_UNBOUND_ENGINE_EVIDENCE")
    if evidence.source is EvidenceSource.STREAM:
        if type(evidence.event) is not OrderEvent or evidence.result is not None:
            raise ValueError("E2_INVALID_ENGINE_EVENT")
        event = OrderEvent.model_validate(evidence.event, strict=True)
        if event.stamp.received_mono_ns != evidence.observed_mono_ns:
            raise ValueError("E2_RECEIVER_TIME_MISMATCH")
        if (event.stamp.scope, event.key) != (record.scope, record.key):
            raise ValueError("E2_SCOPE_MISMATCH")
        identity, status, cumulative = event.order_id, event.status, event.cumulative_quantity
    else:
        if evidence.event is not None or evidence.result is None:
            raise ValueError("E2_INVALID_ENGINE_RESULT")
        result = _result(evidence.result)
        if result.snapshot is None:
            return record, (AlgoEffect(AlgoEffectKind.FOLLOW_ENGINE_ORDER, order_id=record.child_order_id),)
        if type(result.snapshot) is not VenueOrder:
            raise ValueError("E2_INVALID_ENGINE_SNAPSHOT")
        row = VenueOrder.model_validate(result.snapshot, strict=True)
        if (row.scope, row.key, row.family) != (record.scope, record.key, record.family):
            raise ValueError("E2_SCOPE_MISMATCH")
        identity, status, cumulative = row.order_id, row.status, row.executed_quantity
    if identity != record.child_order_id:
        raise ValueError("E2_ENGINE_IDENTITY_MISMATCH")
    if record.state in _ALGO_TERMINAL:
        return record, _algo_effect(EffectKind.INCIDENT)
    if record.state is not AlgoState.TRIGGERED:
        raise ValueError("E2_ILLEGAL_ENGINE_TRANSITION")
    if cumulative is None or cumulative < record.engine_cumulative_quantity:
        return record, _algo_effect(EffectKind.INCIDENT, AlgoEffectKind.VERIFY_ALGO)
    state = {
        OrderStatus.FILLED: AlgoState.FILLED,
        OrderStatus.CANCELED: AlgoState.CANCELED,
        OrderStatus.EXPIRED: AlgoState.EXPIRED,
    }.get(status)
    if state is None:
        return replace(record, engine_cumulative_quantity=cumulative), (
            AlgoEffect(AlgoEffectKind.FOLLOW_ENGINE_ORDER, order_id=record.child_order_id),
        )
    return replace(
        record, state=state, pending_op=PendingOp.NONE,
        engine_cumulative_quantity=cumulative,
        last_observed_mono_ns=_algo_seen(record, evidence.observed_mono_ns)
    ), ()


def _algo_local(record: AlgoRecord, evidence: LocalEvidence) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    _time(evidence.observed_mono_ns)
    if type(evidence.action) is not LocalAction:
        raise ValueError("E2_INVALID_LOCAL_ACTION")
    if evidence.action is LocalAction.TX1_COMMITTED and record.state is None:
        return replace(record, state=AlgoState.CREATED), _algo_effect(EffectKind.HOLD_SYMBOL_LOCK)
    if evidence.action in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2} and record.state is AlgoState.CREATED:
        return replace(record, state=AlgoState.REJECTED), _algo_effect(EffectKind.RELEASE_RESERVATION)
    if evidence.action is LocalAction.TX2_COMMITTED and record.state is AlgoState.CREATED:
        return replace(record, state=AlgoState.SENT, sent_mono_ns=evidence.observed_mono_ns), ()
    if evidence.action is LocalAction.CANCEL_SENT and record.state in {AlgoState.ACKED, AlgoState.TRIGGERED}:
        return replace(record, pending_op=PendingOp.CANCEL), ()
    if evidence.action is LocalAction.RESTART_UNRESOLVED and record.state not in _ALGO_TERMINAL and record.state is not None:
        updated, effects = _algo_pending(record, evidence.observed_mono_ns)
        return updated, effects + _algo_queries(record)
    raise ValueError("E2_ILLEGAL_ALGO_TRANSITION")


def _algo_timer(record: AlgoRecord, evidence: TimerEvidence) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    now = evidence.observed_mono_ns
    _time(now)
    if record.cancel_read_due_mono_ns is not None:
        if now < record.cancel_read_due_mono_ns:
            return record, ()
        return replace(record, cancel_read_due_mono_ns=None), _algo_effect(AlgoEffectKind.VERIFY_ALGO)
    if record.state is AlgoState.EXPIRED:
        return record, _algo_expiry(record, now)
    if record.state is AlgoState.UNKNOWN and now >= record.protection_deadline_mono_ns:
        return record, _algo_effect(AlgoEffectKind.PROTECTION_MISSING, AlgoEffectKind.REPLACE_PROTECTION)
    if record.state is AlgoState.REJECTED and record.request.close_position and now >= record.protection_deadline_mono_ns:
        return record, _algo_effect(AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET)
    if record.state not in _ALGO_TERMINAL and record.verification_due_mono_ns is not None and now >= record.verification_due_mono_ns:
        return record, _algo_queries(record)
    return record, ()


def apply_algo_evidence(
    record: AlgoRecord, evidence: AlgoEvidenceInput
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    """A1-A13 immutable observations/effects only, never an exchange operation.

    Native FINISHED does not identify a successful child outcome. Expiry needs
    fresh actual position facts, and whole-position fallback needs bound native
    entry fills. Numeric Binance faults stay confined to Binance segments.
    """
    if type(record) is not AlgoRecord:
        raise ValueError("E2_INVALID_ALGO")
    try:
        record = replace(record)
        if type(evidence) is LocalEvidence:
            return _algo_local(record, evidence)
        if type(evidence) is AlgoEvidence:
            return _algo_observation(record, evidence)
        if type(evidence) is AlgoEngineEvidence:
            return _algo_engine(record, evidence)
        if type(evidence) is AlgoPositionEvidence:
            _time(evidence.observed_mono_ns)
            if record.state is not AlgoState.EXPIRED or record.expired_observed_mono_ns is None:
                raise ValueError("E2_POSITION_REQUIRES_EXPIRED_ALGO")
            updated = _algo_position(
                record, evidence.observation, record.expired_observed_mono_ns, evidence.observed_mono_ns
            )
            return updated, _algo_expiry(updated, evidence.observed_mono_ns)
        if type(evidence) is TimerEvidence:
            return _algo_timer(record, evidence)
    except ValueError as error:
        if type(error) is ValueError:
            raise
        raise ValueError("E2_INVALID_ALGO_EVIDENCE") from None
    except (TypeError, AttributeError):
        raise ValueError("E2_INVALID_ALGO_EVIDENCE") from None
    raise ValueError("E2_INVALID_ALGO_EVIDENCE")
