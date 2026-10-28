"""P5 E15 typed persistence/input facts. No clock reads, SQL or trading authority."""

from collections import Counter
from decimal import Decimal
from typing import Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator

from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchKey, Ownership
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.user_events import UserEvent
from trader_domain.venue_core import CoreAlgo, CoreFill, CoreIncome, CoreOrder, MarketFrame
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

    @model_validator(mode="after")
    def consistent(self) -> Self:
        self._requests()
        self._fills()
        self._funding()
        self._liquidity()
        return self

    def _requests(self) -> None:
        scope = self.profile.capabilities.scope
        if scope.book is not RiskBook.PAPER:
            raise ValueError("paper state requires PAPER, never LIVE or SIMULATION")
        if self.last_time_ns > self.captured_utc_ns or (
            self.frame is not None and self.frame.utc_ns > self.captured_utc_ns
        ):
            raise ValueError("state contains future engine time")
        if len({row.order_id for row in self.orders}) != len(self.orders) or len(
            {row.algo_id for row in self.algos}
        ) != len(self.algos):
            raise ValueError("duplicate native identity")
        rows: tuple[CoreOrder | CoreAlgo, ...] = (*self.orders, *self.algos)
        for row in rows:
            if (
                row.request.scope != scope
                or row.request.key != self.profile.key
                or row.request.envelope is not None
            ):
                raise ValueError("stored request scope/key or authority is foreign")
            if row.updated_ns > self.captured_utc_ns:
                raise ValueError("native order time is in the future")
        for order in self.orders:
            if (
                any(fill.order_id != order.order_id for fill in order.fills)
                or order.executed_quantity > order.request.quantity
            ):
                raise ValueError("order fill linkage/quantity changed")

    def _fills(self) -> None:
        by_order = {row.order_id: row for row in self.orders}
        if Counter(fill for row in self.orders for fill in row.fills) != Counter(self.fills):
            raise ValueError("complete order and global fill histories differ")
        for fill in self.fills:
            if (
                fill.order_id not in by_order
                or not fill.quantity.is_finite()
                or fill.quantity <= 0
                or not fill.price.is_finite()
                or fill.price <= 0
                or not fill.commission.is_finite()
                or not fill.realized_pnl.is_finite()
                or fill.utc_ns > self.captured_utc_ns
                or fill.adl
            ):
                raise ValueError("invalid native Paper fill or unsupported ADL")
            if fill.liquidation:
                if (
                    fill.liquidation_reason
                    not in {"SYNTHETIC_COMPUTED_BOUNDARY", "SYNTHETIC_FUNDING_BANKRUPTCY"}
                    or fill.liquidation_price_source
                    not in {"COMPUTED_BOUNDARY", "INJECTED_OBSERVED_MARK"}
                    or by_order[fill.order_id].ownership is not Ownership.EXCHANGE_LIQUIDATION
                ):
                    raise ValueError("liquidation provenance changed")
            elif fill.liquidation_reason is not None or fill.liquidation_price_source is not None:
                raise ValueError("non-liquidation has liquidation metadata")

    def _funding(self) -> None:
        if (
            len(set(self.funding_ids)) != len(self.funding_ids)
            or {row.transaction_id for row in self.income} != set(self.funding_ids)
            or len(self.income) != len(self.funding_ids)
        ):
            raise ValueError("funding identity/history mismatch")
        if any(
            not row.amount.is_finite() or row.utc_ns > self.captured_utc_ns for row in self.income
        ):
            raise ValueError("invalid native funding")

    def _liquidity(self) -> None:
        if len({(row.side, row.price) for row in self.budget}) != len(self.budget):
            raise ValueError("duplicate liquidity budget")
        if self.frame is None and self.budget:
            raise ValueError("budget without book")
        if self.frame is not None:
            levels = {
                (side, row.price): row.quantity
                for side, rows in (("BUY", self.frame.asks), ("SELL", self.frame.bids))
                for row in rows
            }
            if set(levels) != {(row.side, row.price) for row in self.budget} or any(
                row.quantity > levels[(row.side, row.price)] for row in self.budget
            ):
                raise ValueError("liquidity budget not bounded by exact book")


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
