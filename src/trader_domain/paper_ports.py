"""P5 E15 typed persistence/input facts. No clock reads, SQL or trading authority."""

from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from decimal import Decimal
from typing import Final, Literal, Protocol, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from trader_domain.canonical_json import loads_strict
from trader_domain.contract_family import QuantityUnit
from trader_domain.exchange_models import Side, WorkingType
from trader_domain.exec_ids import DispatchKey, Ownership
from trader_domain.financial_job_scope import once_by_identity
from trader_domain.paper_money import paper_decimal_text
from trader_domain.paper_native_flat import NativePaperAllocation, absent_native_allocation
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import JsonObject, JsonValue, canonical_json, plain_object
from trader_domain.user_events import UserEvent
from trader_domain.venue_core import (
    CoreAlgo,
    CoreFill,
    CoreFillAudit,
    CoreIncome,
    CoreMakerQueue,
    CoreOrder,
    CoreSnapshot,
    MarketFrame,
)
from trader_domain.venue_models import AlgoType, Text, VenueAlgo, VenueFill, VenueOrder, VenueScope
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey

PAPER_GAP_FORMAT: Final = 2
PAPER_QUEUE_FORMAT: Final = 2
PAPER_QUEUE_MODEL: Final = 2

Money = Decimal
Count = StrictInt
Operation = Literal[
    "GENESIS",
    "MARKET",
    "SUBMIT_ORDER",
    "SUBMIT_ALGO",
    "CANCEL_ORDER",
    "CANCEL_ALGO",
    "AMEND_ORDER",
    "LEVERAGE",
    "MARGIN_TYPE",
    "FUNDING",
    "GAP_REPLAY",
    # EXPIRY-REPUBLISHES-ECONOMIC-20261122: the venue state and market inputs of the latest
    # transition again, with the reservation ledger after a never-sent reservation retired.
    "RESERVATION_RETIRED",
]
ReplyKind = Literal["NONE", "ORDER", "ALGO", "CONFIG", "INCOME"]


class _Facts(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always", allow_inf_nan=False
    )

    @field_validator("format_version", mode="before", check_fields=False)
    @classmethod
    def native_format(cls, value: object) -> object:
        if type(value) is not int or value not in {1, 2}:
            raise ValueError("native supported PAPER format version required")
        return value


class PaperIntentContext(_Facts):
    """Caller-supplied order provenance only; not an approval or restored risk root."""

    dispatch_key: DispatchKey
    origin: Literal["AI", "MANUAL", "SYSTEM"]
    limit_set_hash: Text | None
    verdict_id: Text | None
    reservation_id: Text | None
    strategy_version_id: Text | None
    decision_id: Text | None


class PaperIntentSource(Protocol):
    def context(self, key: DispatchKey) -> PaperIntentContext:
        """Read the actual caller's provenance; unknown means refusal."""
        ...


class PaperBudget(_Facts):
    side: Literal["BUY", "SELL"]
    price: Decimal = Field(gt=0)
    quantity: Decimal = Field(ge=0)


def _absent_fm2(value: object) -> bool:
    return value is None or value == ()


class PaperEngineRecord(_Facts):
    # Reuse constructor-validated own facts; durable input still enters through strict JSON.
    model_config = ConfigDict(revalidate_instances="never")

    profile: VenueProfile
    wallet: Money
    collateral: Money
    leverage: StrictInt = Field(ge=1)
    quantity: Money
    entry_price: Money | None
    frame: MarketFrame | None
    orders: tuple[CoreOrder, ...]
    algos: tuple[CoreAlgo, ...]
    fills: tuple[CoreFill, ...]
    income: tuple[CoreIncome, ...]
    budget: tuple[PaperBudget, ...]
    funding_ids: tuple[Text, ...]
    serial: StrictInt = Field(ge=0)
    last_time_ns: StrictInt = Field(ge=0)
    captured_utc_ns: StrictInt = Field(ge=0)
    book_update_id: StrictInt | None
    mark_event_ms: StrictInt | None
    contract_event_ms: StrictInt | None
    native_allocation: NativePaperAllocation | None = Field(
        default=None, exclude_if=absent_native_allocation
    )
    maker_queues: tuple[CoreMakerQueue, ...] = Field(default=(), exclude_if=_absent_fm2)
    fill_audits: tuple[CoreFillAudit, ...] = Field(default=(), exclude_if=_absent_fm2)
    book_sequence: StrictInt | None = Field(default=None, ge=0, exclude_if=_absent_fm2)
    trade_sequence: StrictInt | None = Field(default=None, ge=0, exclude_if=_absent_fm2)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (
            self.profile.capabilities.scope.book is not RiskBook.PAPER
            or self.last_time_ns > self.captured_utc_ns
        ):
            raise ValueError("complete PAPER engine state and captured chronology required")
        # Reuse the public native invariant checker before any SQL publication.
        CoreSnapshot(
            self.profile,
            self.wallet,
            self.collateral,
            self.leverage,
            self.quantity,
            self.entry_price,
            self.frame,
            self.orders,
            self.algos,
            self.fills,
            self.income,
            tuple((Side(row.side), row.price, row.quantity) for row in self.budget),
            self.funding_ids,
            self.serial,
            self.last_time_ns,
            self.native_allocation,
            self.maker_queues,
            self.fill_audits,
            self.book_sequence,
            self.trade_sequence,
        )
        return self


class PaperDelivery(_Facts):
    due_utc_ns: StrictInt = Field(ge=0)
    event: UserEvent


class PaperState(_Facts):
    # Reuse constructor-validated own facts; durable input still enters through strict JSON.
    model_config = ConfigDict(revalidate_instances="never")

    format_version: Literal[1, 2]
    fill_model_version: Literal[1, 2]
    calibration: Literal["UNCALIBRATED"]
    scope: VenueScope
    engines: tuple[PaperEngineRecord, ...]
    contexts: tuple[PaperIntentContext, ...]
    wire_counter: StrictInt = Field(ge=0)

    @model_validator(mode="after")
    def own_scope(self) -> Self:
        fm2 = tuple(engine.profile.maker_queue is not None for engine in self.engines)
        if (
            self.fill_model_version == PAPER_QUEUE_MODEL
            and (self.format_version != PAPER_QUEUE_FORMAT or not all(fm2))
        ) or (self.fill_model_version == 1 and any(fm2)):
            raise ValueError("PAPER fill model must bind the complete configured engine policy")
        if self.format_version == 1 and any(
            fill.gap_replay for engine in self.engines for fill in engine.fills
        ):
            raise ValueError("outage fill provenance requires PAPER state format2")
        if (
            self.scope.book is not RiskBook.PAPER
            or not self.engines
            or len({row.profile.key for row in self.engines}) != len(self.engines)
            or any(row.profile.capabilities.scope != self.scope for row in self.engines)
        ):
            raise ValueError("complete paper scope required")
        if len({row.dispatch_key for row in self.contexts}) != len(self.contexts):
            raise ValueError("duplicate intent context")
        contexts = {row.dispatch_key for row in self.contexts}
        if any(
            order.request.dispatch_key not in contexts
            for engine in self.engines
            for order in engine.orders
        ) or any(
            algo.request.dispatch_key not in contexts
            for engine in self.engines
            for algo in engine.algos
        ):
            raise ValueError("order has no original intent provenance")
        return self


class PaperOrderFacts(_Facts):
    normal: VenueOrder | None
    conditional: VenueAlgo | None
    context: PaperIntentContext
    utc_ns: StrictInt = Field(ge=0)

    @model_validator(mode="after")
    def linked(self) -> Self:
        if self.normal is None and self.conditional is None:
            raise ValueError("order facts cannot be empty")
        if (
            self.normal is not None
            and self.conditional is not None
            and (
                self.normal.client_id != self.conditional.client_id
                or self.normal.order_id != self.conditional.child_order_id
            )
        ):
            raise ValueError("conditional child linkage differs")
        return self


class PaperFillFacts(_Facts):
    fill: VenueFill
    utc_ns: StrictInt = Field(ge=0)
    gap_replay: StrictBool = False


class PaperTransition(_Facts):
    # Reuse constructor-validated own facts; durable input still enters through strict JSON.
    model_config = ConfigDict(revalidate_instances="never")

    format_version: Literal[1, 2]
    scope: VenueScope
    operation_id: Text
    operation: Operation
    input_digest: Text
    expected_revision: StrictInt = Field(ge=0)
    utc_ns: StrictInt = Field(ge=0)
    state: PaperState
    orders: tuple[PaperOrderFacts, ...]
    fills: tuple[PaperFillFacts, ...]
    events: tuple[PaperDelivery, ...]
    wire_fault: Literal[
        "NONE",
        "BEFORE_NOT_SENT",
        "AFTER_LOST_REPLY",
        "EVENT_DUPLICATE",
        "EVENT_DROP",
        "EVENT_EXPIRE",
    ]
    reply_kind: ReplyKind
    reply_json: StrictStr

    @model_validator(mode="after")
    def scope_matches(self) -> Self:
        if self.format_version != self.state.format_version or (
            self.operation == "GAP_REPLAY" and self.format_version != PAPER_GAP_FORMAT
        ):
            raise ValueError("transition and state format must bind explicit outage provenance")
        if self.scope != self.state.scope or self.scope.book is not RiskBook.PAPER:
            raise ValueError("transition is not this PAPER state")
        if any(row.fill.scope != self.scope for row in self.fills) or any(
            (row.normal is not None and row.normal.scope != self.scope)
            or (row.conditional is not None and row.conditional.scope != self.scope)
            for row in self.orders
        ):
            raise ValueError("native row scope differs")
        expected_orders, expected_fills = native_facts(self.state)
        if self.orders != expected_orders or self.fills != expected_fills:
            raise ValueError("transition mirrors do not bind the complete native engine state")
        if any(delivery.event.stamp.scope != self.scope for delivery in self.events):
            raise ValueError("transition event scope differs")
        return self


class PaperSaved(_Facts):
    """Actual repository lineage data; conveys no financial restoration/approval."""

    transition: PaperTransition
    revision: StrictInt = Field(ge=1)
    sequence: StrictInt = Field(ge=1)
    audit_sequence: StrictInt = Field(ge=1)
    event_id: Text


class PaperStore(Protocol):
    def latest(self, scope: VenueScope) -> PaperSaved | None: ...
    def operation(self, scope: VenueScope, operation_id: str) -> PaperSaved | None: ...
    async def commit(self, transition: PaperTransition) -> PaperSaved: ...
    def batches(self, scope: VenueScope, *, after: int, limit: int) -> tuple[PaperSaved, ...]: ...
    def cursor(self, scope: VenueScope) -> tuple[int, int] | None: ...
    async def acknowledge(
        self, scope: VenueScope, *, sequence: int, expected_revision: int | None
    ) -> None: ...


def _derived_money_values(value: object) -> None:
    """Validate every native financial value before JSON can stringify its type."""
    if isinstance(value, Decimal):
        paper_decimal_text(value)
    elif isinstance(value, BaseModel):
        for name in type(value).model_fields:
            _derived_money_values(getattr(value, name))
    elif is_dataclass(value) and not isinstance(value, type):
        for field in fields(value):
            _derived_money_values(getattr(value, field.name))
    elif isinstance(value, Mapping):
        for key, item in value.items():
            _derived_money_values(key)
            _derived_money_values(item)
    elif isinstance(value, (tuple, list, set, frozenset)):
        for item in value:
            _derived_money_values(item)


def _serialized_rows(value: JsonValue) -> list[JsonObject]:
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise ValueError("complete serialized PAPER row list required")
    return [row for row in value if isinstance(row, dict)]


def _legacy_fill_payload(fill: JsonObject) -> None:
    # Only the new false field has an exact old-format inverse. Never erase a
    # true outage flag into an old unlabelled fill.
    if fill.pop("gap_replay") is not False:
        raise ValueError("outage fill cannot be represented by PAPER format1")


def _legacy_state_payload(state: JsonObject) -> None:
    for engine in _serialized_rows(state["engines"]):
        for fill in _serialized_rows(engine["fills"]):
            _legacy_fill_payload(fill)
        for order in _serialized_rows(engine["orders"]):
            for fill in _serialized_rows(order["fills"]):
                _legacy_fill_payload(fill)


def _canonical_model(value: BaseModel) -> bytes:
    # Constructors validate native state and cross-bindings. Encode those own typed facts
    # once; the durable decoder validates actual external bytes independently.
    _derived_money_values(value)
    raw = value.model_dump_json(warnings="error").encode("utf-8")
    payload = plain_object(loads_strict(raw))
    if isinstance(value, PaperState) and value.format_version == 1:
        _legacy_state_payload(payload)
    elif isinstance(value, PaperTransition) and value.format_version == 1:
        state = payload["state"]
        if not isinstance(state, dict):
            raise ValueError("complete serialized PAPER state required")
        _legacy_state_payload(state)
        for fill in _serialized_rows(payload["fills"]):
            _legacy_fill_payload(fill)
    return canonical_json(payload).encode("ascii")


def encode_state(value: PaperState) -> bytes:
    if type(value) is not PaperState:
        raise TypeError("exact PaperState required")
    return _canonical_model(value)


def decode_state(raw: bytes) -> PaperState:
    if (
        type(raw) is not bytes
        or canonical_json(plain_object(loads_strict(raw))).encode("ascii") != raw
    ):
        raise ValueError("canonical state bytes required")
    value = PaperState.model_validate_json(raw, strict=True)
    if _canonical_model(value) != raw:
        raise ValueError("noncanonical, missing or discarded state field")
    return value


def encode_transition(value: PaperTransition) -> bytes:
    if type(value) is not PaperTransition:
        raise TypeError("exact PaperTransition required")
    # One canonical encoding per immutable transition inside one Writer job
    # (VALIDATE-SOURCE-ONCE-PER-JOB-20261120); the full encode and check outside a job.
    return once_by_identity("encode_transition", value, lambda: _encode_transition_full(value))


def _encode_transition_full(value: PaperTransition) -> bytes:
    return _canonical_model(value)


def decode_transition(raw: bytes) -> PaperTransition:
    if (
        type(raw) is not bytes
        or canonical_json(plain_object(loads_strict(raw))).encode("ascii") != raw
    ):
        raise ValueError("canonical transition bytes required")
    value = PaperTransition.model_validate_json(raw, strict=True)
    if _canonical_model(value) != raw:
        raise ValueError("noncanonical, missing or discarded transition field")
    return value


class PaperContractPrint(_Facts):
    """An actual contract-price publication; not a mark or book midpoint proxy."""

    key: InstrumentKey
    price: Decimal = Field(gt=0)
    event_ms: StrictInt = Field(ge=0)
    received_mono_ns: StrictInt = Field(ge=0)


class PaperContractPrices(Protocol):
    def latest(self, key: InstrumentKey) -> PaperContractPrint | None: ...


def project_order(profile: VenueProfile, row: CoreOrder) -> VenueOrder:
    request = row.request
    generated = row.ownership is Ownership.EXCHANGE_LIQUIDATION
    return VenueOrder(
        scope=profile.capabilities.scope,
        key=request.key,
        family=profile.family,
        order_id=row.order_id,
        client_id=row.order_id if generated else request.client_id,
        side=request.side,
        order_type=AlgoType(request.order_type.value),
        status=row.status,
        quantity=request.quantity,
        executed_quantity=row.executed_quantity,
        price=request.price,
        average_price=row.average_price(
            inverse=(profile.qty_unit is QuantityUnit.CONTRACT_INVERSE)
        ),
        tif=request.tif,
        good_till_date_ms=request.good_till_date_ms,
        reduce_only=request.reduce_only,
        update_time_ms=row.updated_ns // 1_000_000,
        ownership=row.ownership,
    )


def project_algo(profile: VenueProfile, row: CoreAlgo) -> VenueAlgo:
    request = row.request
    return VenueAlgo(
        scope=profile.capabilities.scope,
        key=request.key,
        family=profile.family,
        algo_id=row.algo_id,
        client_id=request.client_id,
        child_order_id=row.child_order_id,
        side=request.side,
        algo_type=request.algo_type,
        status=row.status,
        quantity=request.quantity,
        trigger_price=request.trigger_price,
        limit_price=request.limit_price,
        tif=request.tif,
        good_till_date_ms=request.good_till_date_ms,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=request.reduce_only,
        close_position=request.close_position,
        update_time_ms=row.updated_ns // 1_000_000,
        ownership=Ownership.OWN,
    )


def project_fill(
    profile: VenueProfile, row: CoreFill, index: int, orders: tuple[CoreOrder, ...]
) -> VenueFill:
    order = next(item for item in orders if item.order_id == row.order_id)
    return VenueFill(
        scope=profile.capabilities.scope,
        key=profile.key,
        trade_id=f"PAPERF-{profile.key.text}-{index}",
        order_id=row.order_id,
        client_id=row.order_id if row.liquidation else order.request.client_id,
        side=order.request.side,
        quantity=row.quantity,
        price=row.price,
        commission=row.commission,
        commission_asset=profile.commission_asset,
        realized_pnl=row.realized_pnl,
        event_time_ms=row.utc_ns // 1_000_000,
        ownership=Ownership.EXCHANGE_LIQUIDATION if row.liquidation else Ownership.OWN,
    )


def native_facts(
    state: PaperState,
) -> tuple[tuple[PaperOrderFacts, ...], tuple[PaperFillFacts, ...]]:
    contexts = {context.dispatch_key: context for context in state.contexts}
    orders: list[PaperOrderFacts] = []
    fills: list[PaperFillFacts] = []
    for core in state.engines:
        children = {
            algo.child_order_id: algo for algo in core.algos if algo.child_order_id is not None
        }
        for row in core.orders:
            normal = project_order(core.profile, row)
            context = contexts[row.request.dispatch_key]
            if row.ownership is Ownership.EXCHANGE_LIQUIDATION:
                context = PaperIntentContext(
                    **{
                        **context.model_dump(mode="python"),
                        "dispatch_key": context.dispatch_key,
                        "origin": "SYSTEM",
                    }
                )
            child = children.get(row.order_id)
            orders.append(
                PaperOrderFacts(
                    normal=normal,
                    conditional=None if child is None else project_algo(core.profile, child),
                    context=context,
                    utc_ns=row.updated_ns,
                )
            )
        orders.extend(
            PaperOrderFacts(
                normal=None,
                conditional=project_algo(core.profile, algo),
                context=contexts[algo.request.dispatch_key],
                utc_ns=algo.updated_ns,
            )
            for algo in core.algos
            if algo.child_order_id is None
        )
        fills.extend(
            PaperFillFacts(
                fill=project_fill(core.profile, row, index, core.orders),
                utc_ns=row.utc_ns,
                gap_replay=row.gap_replay,
            )
            for index, row in enumerate(core.fills, start=1)
        )
    return tuple(orders), tuple(fills)
