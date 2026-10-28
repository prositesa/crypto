"""P5 E15 typed persistence/input facts. No clock reads, SQL or trading authority."""

from decimal import Decimal
from typing import Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator

from trader_domain.canonical_json import loads_strict
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import DispatchKey
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.user_events import UserEvent
from trader_domain.venue_core import (
    CoreAlgo,
    CoreFill,
    CoreIncome,
    CoreOrder,
    CoreSnapshot,
    MarketFrame,
)
from trader_domain.venue_models import Text, VenueAlgo, VenueFill, VenueOrder, VenueScope
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey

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
]
ReplyKind = Literal["NONE", "ORDER", "ALGO", "CONFIG", "INCOME"]


class _Facts(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always", allow_inf_nan=False
    )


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


class PaperEngineRecord(_Facts):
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
        )
        return self


class PaperDelivery(_Facts):
    due_utc_ns: StrictInt = Field(ge=0)
    event: UserEvent


class PaperState(_Facts):
    format_version: Literal[1]
    fill_model_version: Literal[1]
    calibration: Literal["UNCALIBRATED"]
    scope: VenueScope
    engines: tuple[PaperEngineRecord, ...]
    contexts: tuple[PaperIntentContext, ...]
    wire_counter: StrictInt = Field(ge=0)

    @model_validator(mode="after")
    def own_scope(self) -> Self:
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


class PaperTransition(_Facts):
    format_version: Literal[1]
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
        if self.scope != self.state.scope or self.scope.book is not RiskBook.PAPER:
            raise ValueError("transition is not this PAPER state")
        if any(row.fill.scope != self.scope for row in self.fills) or any(
            (row.normal is not None and row.normal.scope != self.scope)
            or (row.conditional is not None and row.conditional.scope != self.scope)
            for row in self.orders
        ):
            raise ValueError("native row scope differs")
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


def _canonical_model(value: BaseModel) -> bytes:
    # Concrete model serializers retain native Decimal/Fraction semantics.
    raw = value.model_dump_json(warnings="error").encode("utf-8")
    return canonical_json(plain_object(loads_strict(raw))).encode("ascii")


def encode_state(value: PaperState) -> bytes:
    if type(value) is not PaperState:
        raise TypeError("exact PaperState required")
    raw = _canonical_model(value)
    fresh = PaperState.model_validate_json(raw, strict=True)
    if _canonical_model(fresh) != raw:
        raise ValueError("state is not a lossless native canonical record")
    return raw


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
    raw = _canonical_model(value)
    fresh = PaperTransition.model_validate_json(raw, strict=True)
    if _canonical_model(fresh) != raw:
        raise ValueError("transition is not a complete native canonical record")
    return raw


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
