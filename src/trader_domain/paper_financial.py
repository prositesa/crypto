"""P5 E15 durable PAPER financial cuts; no I/O, approval, clock or LIVE issuer.

The virtual pool is funded once. Per-instrument Core wallets are calculation
bases: only their changes enter the pool, never repeated starting capital.
Inputs are explicit observations. Native AccountState/Engine wiring is separate.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields, is_dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
from types import MappingProxyType
from typing import TYPE_CHECKING, Annotated, Literal, Protocol, Self, get_args, get_origin

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    TypeAdapter,
    field_validator,
    model_validator,
)

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractVenue, QuantityUnit, quantity_unit_of
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    AlgoStatus,
    MarginType,
    OrderStatus,
    PositionDirection,
    Side,
)
from trader_domain.exec_ids import DispatchKey
from trader_domain.financial_job_scope import once_by_bytes, once_by_identity
from trader_domain.guard_wire import CanaryFacts, RegisteredAuthority
from trader_domain.paper_cash import (
    USD,
    Dimensions,
    PaperCashAmount,
    PaperCashPart,
    asset_dimensions,
    nav_dimensions,
)
from trader_domain.paper_cash import (
    PaperCashScalarUnavailableError as _CashScalarUnavailableError,
)
from trader_domain.paper_money import paper_decimal_text
from trader_domain.paper_native_flat import NativeFlatInstrumentGenesis, pristine_native_allocation
from trader_domain.paper_ports import (
    PaperEngineRecord,
    PaperState,
    PaperTransition,
    encode_state,
    encode_transition,
)
from trader_domain.risk_ceilings import (
    CeilingView,
    FenceLeg,
    GuardFacts,
    PaperAccount,
    PaperPendingEntry,
    PaperPool,
    PaperPosition,
    PaperSteps,
    PaperVenueAccount,
    paper_financial_latches,
    paper_guard_facts,
)
from trader_domain.risk_inputs import (
    AccountModes,
    NativePaperDataSource,
    NativePaperSource,
    NativePaperSourceV2,
    PaperAccountState,
    PaperHeldPosition,
    PaperPoolBalance,
    PaperWorkingEntry,
    TradeId,
    WorkingEntryState,
)
from trader_domain.risk_inputs import Number as NativeNumber
from trader_domain.risk_inputs import Positive as NativePositive
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationItem, ReservationLedger, reservation_views
from trader_domain.venue_core import CoreFill, CoreOrder, CoreSnapshot, VenueCore
from trader_domain.venue_models import AlgoType, Text, VenueScope
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from trader_domain.clock import Clock

PaperCashScalarUnavailableError = _CashScalarUnavailableError


_DAY_NS = 86_400_000_000_000
_MATH = Context(prec=10 * DECIMAL_MAX_DIGITS)


def _money(value: Decimal) -> Decimal:
    paper_decimal_text(value)
    return value


Money = Annotated[Decimal, Field(strict=True, allow_inf_nan=False), AfterValidator(_money)]
Positive = Annotated[Money, Field(gt=0)]
Digest = Annotated[Text, Field(pattern=r"^[0-9a-f]{64}$")]


class FinancialError(ValueError):
    """The proposed financial cut cannot be published."""


class _Frozen(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", strict=True, revalidate_instances="always", allow_inf_nan=False
    )

    @field_validator("version", mode="before", check_fields=False)
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise FinancialError("PAPER_FINANCIAL_NATIVE_VERSION_REQUIRED")
        return value


class PaperPoolGenesis(_Frozen):
    venue: VenueId
    segment: ContractVenue
    asset: Text
    seed_id: Text
    wallet: NativePositive
    usd_price: NativePositive

    @property
    def pool_id(self) -> str:
        return f"{self.segment.value}:{self.asset}"


class PaperInstrumentGenesis(_Frozen):
    profile: VenueProfile
    initial_wallet: NativePositive
    isolated_collateral: NativePositive
    leverage: StrictInt = Field(ge=1)

    @model_validator(mode="after")
    def funded(self) -> Self:
        if self.isolated_collateral > self.initial_wallet:
            raise FinancialError("PAPER_INSTRUMENT_ALLOCATION_EXCEEDS_BASE")
        return self


class PaperFinancialPolicy(_Frozen):
    version: Literal[1]
    policy_id: Text
    pools: tuple[PaperPoolGenesis, ...] = Field(min_length=1)
    instruments: tuple[PaperInstrumentGenesis | NativeFlatInstrumentGenesis, ...] = Field(
        min_length=1
    )
    ceilings: CeilingView
    steps: PaperSteps

    @model_validator(mode="after")
    def own(self) -> Self:
        if type(self.version) is not int:
            raise FinancialError("PAPER_FINANCIAL_POLICY_VERSION_REFUSED")
        pool_keys = {(p.venue, p.segment, p.asset) for p in self.pools}
        keys = {r.profile.key for r in self.instruments}
        if len(pool_keys) != len(self.pools) or len(keys) != len(self.instruments):
            raise FinancialError("PAPER_FINANCIAL_DUPLICATE_GENESIS")
        used = set()
        native = [type(row) is NativeFlatInstrumentGenesis for row in self.instruments]
        if any(native) and not all(native):
            raise FinancialError("PAPER_NATIVE_FLAT_POLICY_CANNOT_MIX_FUNDED_ENGINES")
        for row in self.instruments:
            scope, profile = row.profile.capabilities.scope, row.profile
            if scope.book is not RiskBook.PAPER:
                raise FinancialError("PAPER_FINANCIAL_BOOK_REQUIRED")
            identity = (scope.venue_id, scope.segment, profile.margin_asset)
            used.add(identity)
            pool = next((p for p in self.pools if (p.venue, p.segment, p.asset) == identity), None)
            if pool is None or row.initial_wallet != pool.wallet:
                raise FinancialError("PAPER_SINGLE_POOL_SEED_AND_CORE_BASE_MUST_MATCH")
        if used != pool_keys or {p.venue for p in self.pools} != set(self.steps.venues):
            raise FinancialError("PAPER_FINANCIAL_EXACT_POOL_AND_STEP_SCOPE_REQUIRED")
        return self


class PaperPoolPrice(_Frozen):
    venue: VenueId
    pool_id: Text
    usd_price: NativePositive
    utc_ns: StrictInt = Field(ge=0)
    source: Text


class PaperFundingForecast(_Frozen):
    key: InstrumentKey
    predicted_rate: NativeNumber
    last_rate: NativeNumber
    utc_ns: StrictInt = Field(ge=0)
    source: Text


class PaperIntentFinancial(_Frozen):
    dispatch_key: DispatchKey
    is_fast: StrictBool
    declared_stop: NativePositive | None


class PaperCashFlow(_Frozen):
    """An explicit virtual-capital flow, never an exchange transfer command."""

    flow_id: Text
    venue: VenueId
    pool_id: Text
    amount: NativeNumber
    usd_price: NativePositive
    utc_ns: StrictInt = Field(ge=0)
    source: Text


class PaperDayOpening(_Frozen):
    """Actual injected opening observations; no sampled-mark fallback."""

    venue: VenueId
    day_start_utc_ns: StrictInt = Field(ge=0)
    pools: tuple[PaperPoolPrice, ...]
    marks: tuple[tuple[InstrumentKey, NativePositive], ...]
    source: Text
    window_start_utc_ns: StrictInt = Field(ge=0)
    window_end_utc_ns: StrictInt = Field(ge=0)
    window_sha256: Digest
    state_prefix: tuple[PaperState, ...]

    @model_validator(mode="after")
    def midnight(self) -> Self:
        if self.day_start_utc_ns % _DAY_NS:
            raise FinancialError("PAPER_DAY_OPENING_MUST_BE_UTC_MIDNIGHT")
        return self


class PaperFinancialInputs(_Frozen):
    utc_ns: StrictInt = Field(ge=0)
    source: Text
    prices: tuple[PaperPoolPrice, ...]
    funding: tuple[PaperFundingForecast, ...]
    intents: tuple[PaperIntentFinancial, ...]
    reservation_ledger: ReservationLedger
    flows: tuple[PaperCashFlow, ...]
    day_openings: tuple[PaperDayOpening, ...]
    registered_authorities: Mapping[str, RegisteredAuthority]

    @field_validator("registered_authorities")
    @classmethod
    def authorities_detached(
        cls, value: Mapping[str, RegisteredAuthority]
    ) -> Mapping[str, RegisteredAuthority]:
        return MappingProxyType(dict(value))


class PaperFinancialSource(Protocol):
    def capture(self, transition: PaperTransition) -> PaperFinancialInputs:
        """Capture actual inputs at this transition, without publication."""
        ...


class PaperPoolLedger(_Frozen):
    # Reuse exact frozen ledger DATA; subclasses keep their original revalidation.
    model_config = ConfigDict(revalidate_instances="subclass-instances")

    venue: VenueId
    pool_id: Text
    segment: ContractVenue
    asset: Text
    seed_terms: PaperCashAmount
    external_flows_terms: PaperCashAmount
    realized_pnl_terms: PaperCashAmount
    commissions_terms: PaperCashAmount
    funding_terms: PaperCashAmount
    posted_margin_terms: PaperCashAmount
    pending_margin_terms: PaperCashAmount
    undispatched_reservation_margin_terms: PaperCashAmount
    isolated_debt_terms: PaperCashAmount
    available_cash_terms: PaperCashAmount
    unrealized_pnl_terms: PaperCashAmount
    wallet_terms: PaperCashAmount
    margin_terms: PaperCashAmount
    usd_price: Positive

    @model_validator(mode="after")
    def original_units(self) -> Self:
        for name in type(self).model_fields:
            value = getattr(self, name)
            if type(value) is PaperCashAmount and (
                value.unit != self.asset or value.dimensions != asset_dimensions(self.asset)
            ):
                raise FinancialError("PAPER_POOL_CASH_UNIT_CHANGED")
        for name in (
            "posted_margin",
            "pending_margin",
            "undispatched_reservation_margin",
            "isolated_debt",
        ):
            if getattr(self, name + "_terms").fraction() < 0:
                raise FinancialError("PAPER_POOL_NONNEGATIVE_COMPONENT_CHANGED")
        return self

    @property
    def seed(self) -> Decimal:
        return self.seed_terms.scalar400_exact()

    @property
    def external_flows(self) -> Decimal:
        return self.external_flows_terms.scalar400_exact()

    @property
    def realized_pnl(self) -> Decimal:
        return self.realized_pnl_terms.scalar400_exact()

    @property
    def commissions(self) -> Decimal:
        return self.commissions_terms.scalar400_exact()

    @property
    def funding(self) -> Decimal:
        return self.funding_terms.scalar400_exact()

    @property
    def posted_margin(self) -> Decimal:
        return self.posted_margin_terms.scalar400_exact()

    @property
    def pending_margin(self) -> Decimal:
        return self.pending_margin_terms.scalar400_exact()

    @property
    def undispatched_reservation_margin(self) -> Decimal:
        return self.undispatched_reservation_margin_terms.scalar400_exact()

    @property
    def isolated_debt(self) -> Decimal:
        return self.isolated_debt_terms.scalar400_exact()

    @property
    def available_cash(self) -> Decimal:
        return self.available_cash_terms.scalar400_exact()

    @property
    def unrealized_pnl(self) -> Decimal:
        return self.unrealized_pnl_terms.scalar400_exact()

    @property
    def wallet(self) -> Decimal:
        return self.wallet_terms.scalar400_exact()

    @property
    def margin(self) -> Decimal:
        return self.margin_terms.scalar400_exact()


class PaperReservationSettlement(_Frozen):
    reservation_id: Text
    dispatch_keys: tuple[DispatchKey, ...]
    key: InstrumentKey
    executed: Money = Field(ge=0)
    pending: Money = Field(ge=0)
    order_ids: tuple[Text, ...]


class PaperInstrumentLedger(_Frozen):
    key: InstrumentKey
    signed_collateral: Money
    posted_collateral: Money = Field(ge=0)
    isolated_debt: Money = Field(ge=0)
    open_cost_terms: PaperCashAmount | None = None


class PaperRealizedClose(_Frozen):
    """One actual partial exit, including its own allocated opening costs."""

    event_id: Text
    key: InstrumentKey
    quantity: Positive
    utc_ns: StrictInt = Field(ge=0)
    net_usd_terms: PaperCashAmount

    @model_validator(mode="after")
    def usd(self) -> Self:
        if self.net_usd_terms.unit != "USD" or self.net_usd_terms.dimensions != USD:
            raise FinancialError("PAPER_REALIZED_CLOSE_USD_REQUIRED")
        return self


class PaperRoundtripOpening(_Frozen):
    """One actual opened quantity, retaining its original admission join."""

    fill_id: Text
    dispatch_key: DispatchKey
    client_order_id: Text
    quantity: Positive
    utc_ns: StrictInt = Field(ge=0)


class PaperCompletedRoundtrip(_Frozen):
    """An actual flat lifetime; Source joins its admitted plans before producing R."""

    event_id: Text
    trade_ref: TradeId
    key: InstrumentKey
    direction: Side
    quantity: Positive
    opening_legs: tuple[PaperRoundtripOpening, ...] = Field(min_length=1)
    closing_fill_id: Text
    realized_event_ids: tuple[Text, ...] = Field(min_length=1)
    opened_utc_ns: StrictInt = Field(ge=0)
    closed_utc_ns: StrictInt = Field(ge=0)
    net_usd_terms: PaperCashAmount
    peak_quantity: Positive | None = None

    @model_validator(mode="after")
    def original(self) -> Self:
        first = self.opening_legs[0]
        if (
            self.direction not in {Side.BUY, Side.SELL}
            or self.quantity
            != sum((Fraction(row.quantity) for row in self.opening_legs), Fraction(0))
            or self.opened_utc_ns != first.utc_ns
            or self.closed_utc_ns < self.opened_utc_ns
            or any(
                not self.opened_utc_ns <= row.utc_ns <= self.closed_utc_ns
                for row in self.opening_legs
            )
            or self.event_id != "PAPER-ROUNDTRIP:" + first.fill_id
            or self.trade_ref != "trd_" + first.dispatch_key.intent_id.removeprefix("ti_")
            or len({row.fill_id for row in self.opening_legs}) != len(self.opening_legs)
            or len(set(self.realized_event_ids)) != len(self.realized_event_ids)
            or (self.peak_quantity is not None and self.peak_quantity > self.quantity)
        ):
            raise FinancialError("PAPER_COMPLETED_ROUNDTRIP_IDENTITY_CHANGED")
        if self.net_usd_terms.unit != "USD" or self.net_usd_terms.dimensions != USD:
            raise FinancialError("PAPER_COMPLETED_ROUNDTRIP_USD_REQUIRED")
        return self


class PaperFinancialCut(_Frozen):
    version: Literal[1]
    revision: StrictInt = Field(ge=1)
    previous_sha256: Digest
    policy_sha256: Digest
    transition_sha256: Digest
    inputs: PaperFinancialInputs
    states: tuple[PaperState, ...]
    account_graph: PaperAccount
    genesis_utc_ns: StrictInt = Field(ge=0)
    pools: tuple[PaperPoolLedger, ...]
    instruments: tuple[PaperInstrumentLedger, ...]
    settlements: tuple[PaperReservationSettlement, ...]
    fill_ids: tuple[Text, ...]
    income_ids: tuple[Text, ...]
    unpublished_scopes: tuple[VenueScope, ...]
    day_start_utc_ns: StrictInt = Field(ge=0)
    realized_closes: tuple[PaperRealizedClose, ...] | None = None
    completed_roundtrips: tuple[PaperCompletedRoundtrip, ...] | None = None

    @model_validator(mode="after")
    def identity(self) -> Self:
        if (
            type(self.version) is not int
            or self.account_graph.facts_seq != self.revision
            or self.account_graph.as_of_ns != self.inputs.utc_ns
        ):
            raise FinancialError("PAPER_FINANCIAL_CUT_IDENTITY_CHANGED")
        if self.day_start_utc_ns != self.inputs.utc_ns // _DAY_NS * _DAY_NS:
            raise FinancialError("PAPER_FINANCIAL_CUT_DAY_CHANGED")
        amounts = [
            getattr(p, n) for p in self.pools for n in type(p).model_fields if n.endswith("_terms")
        ]
        amounts.extend(
            value
            for venue in self.account_graph.venues
            for value in (
                venue.day_start_equity_usd,
                venue.hwm_nav,
                venue.nav_units,
                venue.reference_capital_usd,
                venue.fast_realized_pnl_usd,
                *(p.wallet_balance for p in venue.pools),
                *(p.margin_balance for p in venue.pools),
            )
        )
        amounts.extend(
            value
            for venue in self.account_graph.venues
            for value in (venue.realized_day_pnl_usd, venue.total_hwm_nav)
            if value is not None
        )
        amounts.extend(
            row.open_cost_terms for row in self.instruments if row.open_cost_terms is not None
        )
        amounts.extend(row.net_usd_terms for row in self.realized_closes or ())
        amounts.extend(row.net_usd_terms for row in self.completed_roundtrips or ())
        if len({row.event_id for row in self.realized_closes or ()}) != len(
            self.realized_closes or ()
        ) or any(row.utc_ns > self.inputs.utc_ns for row in self.realized_closes or ()):
            raise FinancialError("PAPER_REALIZED_CLOSE_IDENTITY_CHANGED")
        completed = self.completed_roundtrips or ()
        if (
            len({row.event_id for row in completed}) != len(completed)
            or len({row.trade_ref for row in completed}) != len(completed)
            or any(row.closed_utc_ns > self.inputs.utc_ns for row in completed)
        ):
            raise FinancialError("PAPER_COMPLETED_ROUNDTRIP_IDENTITY_CHANGED")
        if self.genesis_utc_ns > self.inputs.utc_ns or any(
            type(value) is not PaperCashAmount
            or value.root_sha256 != self.transition_sha256
            or value.utc_ns != self.inputs.utc_ns
            for value in amounts
        ):
            raise FinancialError("PAPER_CASH_COMPONENT_CUT_BINDING_CHANGED")
        return self

    @property
    def account(self) -> PaperAccount:
        """Detached compatibility view; unavailable scalars remain explicit exact carriers."""

        def scalar(value: Decimal | PaperCashAmount) -> Decimal | PaperCashAmount:
            if type(value) is not PaperCashAmount:
                return value
            try:
                return value.scalar400_exact()
            except PaperCashScalarUnavailableError:
                return value

        venues = tuple(
            replace(
                v,
                pools=tuple(
                    replace(
                        p,
                        wallet_balance=scalar(p.wallet_balance),
                        margin_balance=scalar(p.margin_balance),
                    )
                    for p in v.pools
                ),
                day_start_equity_usd=v.day_start_equity_usd
                if _native_cash(v.day_start_equity_usd).fraction() < 0
                else scalar(v.day_start_equity_usd),
                hwm_nav=scalar(v.hwm_nav),
                nav_units=scalar(v.nav_units),
                reference_capital_usd=scalar(v.reference_capital_usd),
                fast_realized_pnl_usd=scalar(v.fast_realized_pnl_usd),
                realized_day_pnl_usd=None
                if v.realized_day_pnl_usd is None
                else scalar(v.realized_day_pnl_usd),
                total_hwm_nav=None if v.total_hwm_nav is None else scalar(v.total_hwm_nav),
            )
            for v in self.account_graph.venues
        )
        return replace(self.account_graph, venues=venues)


class PaperFinancialStore(Protocol):
    def financial_cut(self) -> PaperFinancialCut | None:
        """Read an audited cut without refreshing its committed timestamp."""
        ...


def _numbers(value: object) -> None:
    if type(value) is Decimal:
        paper_decimal_text(value)
    elif isinstance(value, BaseModel):
        for name in type(value).model_fields:
            _numbers(getattr(value, name))
    elif is_dataclass(value) and not isinstance(value, type):
        for item in fields(value):
            _numbers(getattr(value, item.name))
    elif isinstance(value, Mapping):
        for item in value.values():
            _numbers(item)
    elif isinstance(value, tuple):
        for item in value:
            _numbers(item)


def _has_proxy(value: object) -> bool:
    if type(value) is MappingProxyType:
        return True
    if isinstance(value, BaseModel):
        return any(_has_proxy(getattr(value, name)) for name in type(value).model_fields)
    if is_dataclass(value) and not isinstance(value, type):
        return any(_has_proxy(getattr(value, item.name)) for item in fields(value))
    if isinstance(value, Mapping):
        return any(_has_proxy(item) for item in value.values())
    if isinstance(value, tuple):
        return any(_has_proxy(item) for item in value)
    return False


def _codec_model(value: BaseModel | dict[str, object], expected: type[BaseModel]) -> object:
    if type(value) is dict:
        if set(value) != set(expected.model_fields):
            raise FinancialError("PAPER_FINANCIAL_COMPLETE_CODEC_FIELDS_REQUIRED")
        data = value
    else:
        if type(value) is not expected:
            raise FinancialError("PAPER_FINANCIAL_NATIVE_CODEC_MODEL_REQUIRED")
        data = {name: getattr(value, name) for name in expected.model_fields}
    return {
        name: _codec_typed(data[name], field.rebuild_annotation())
        for name, field in expected.model_fields.items()
    }


def _codec_typed(value: object, annotation: object) -> object:
    # Unwrap ONLY the immutable standard map, then retain the DECLARED field schema.
    if type(value) is MappingProxyType:
        value = dict(value)
    if not _has_proxy(value):
        adapter: TypeAdapter[object] = _codec_schema_adapter(annotation)
        adapter.validate_python(value, strict=True)
        return adapter.dump_python(value, mode="json", warnings="error")
    expected = get_args(annotation)[0] if get_origin(annotation) is Annotated else annotation
    if isinstance(expected, type) and issubclass(expected, BaseModel):
        if not isinstance(value, (BaseModel, dict)):
            raise FinancialError("PAPER_FINANCIAL_NATIVE_CODEC_MODEL_REQUIRED")
        return _codec_model(value, expected)
    if isinstance(expected, type) and is_dataclass(expected) and type(value) is expected:
        return {
            item.name: _codec_typed(getattr(value, item.name), item.type) for item in fields(value)
        }
    raise FinancialError("PAPER_FINANCIAL_UNSUPPORTED_PROXY_CODEC_SHAPE")


def _omit_unknown_roundtrip_peaks(rows: Sequence[dict[str, object]]) -> None:
    for completed in rows:
        if completed.get("peak_quantity") is None:
            completed.pop("peak_quantity", None)


def _codec_data(value: object, annotation: object | None = None) -> bytes:
    _numbers(value)
    expected = type(value) if annotation is None else annotation
    encoded = _codec_typed(value, expected)
    if expected is PaperFinancialPolicy and isinstance(encoded, dict):
        steps = encoded.get("steps")
        if isinstance(steps, dict) and not steps.get("fast_by_venue"):
            steps.pop("fast_by_venue", None)
    if expected is PaperFinancialCut and isinstance(encoded, dict):
        # Old cuts retain their exact bytes and unknown facts, never a seeded mark.
        if encoded.get("realized_closes") is None:
            encoded.pop("realized_closes", None)
        if encoded.get("completed_roundtrips") is None:
            encoded.pop("completed_roundtrips", None)
        _omit_unknown_roundtrip_peaks(encoded.get("completed_roundtrips", ()))
        graph = encoded.get("account_graph")
        if isinstance(graph, dict):
            for venue in graph["venues"]:
                if (
                    venue.get("realized_day_pnl_usd") is None
                    and venue.get("total_hwm_nav") is None
                    and venue.get("total_latch") is False
                ):
                    for name in ("realized_day_pnl_usd", "total_hwm_nav", "total_latch"):
                        venue.pop(name, None)
        for instrument in encoded["instruments"]:
            if instrument.get("open_cost_terms") is None:
                instrument.pop("open_cost_terms", None)
    return canonical_bytes(encoded)


def copy_financial_inputs(value: PaperFinancialInputs) -> PaperFinancialInputs:
    """Detach native capture data using its complete declared field schema."""
    if type(value) is not PaperFinancialInputs:
        raise FinancialError("PAPER_FINANCIAL_NATIVE_INPUT_ROOT_REQUIRED")
    data = _codec_data(value)
    copied = PaperFinancialInputs.model_validate_json(data, strict=True)
    if _codec_data(copied) != data:
        raise FinancialError("PAPER_FINANCIAL_INPUT_NORMALIZED")
    return copied


def encode_financial(value: PaperFinancialCut | PaperFinancialPolicy) -> bytes:
    if type(value) not in (PaperFinancialCut, PaperFinancialPolicy):
        raise FinancialError("PAPER_FINANCIAL_NATIVE_CODEC_ROOT_REQUIRED")
    # One canonical encoding per immutable object inside one publish job
    # (VALIDATE-SOURCE-ONCE-PER-JOB-20261120); the full encode and check outside a job.
    return once_by_identity("encode_financial", value, lambda: _encode_financial_full(value))


def _encode_financial_full(value: PaperFinancialCut | PaperFinancialPolicy) -> bytes:
    return _codec_data(value)


def decode_financial(data: bytes) -> PaperFinancialCut:
    # Each exact durable byte string is decoded and checked once inside one publish job
    # (VALIDATE-SOURCE-ONCE-PER-JOB-20261120); the full decode outside a job.
    return once_by_bytes("decode_financial", data, lambda: _decode_financial_full(data))


def _decode_financial_full(data: bytes) -> PaperFinancialCut:
    if type(data) is not bytes or canonical_bytes(loads_strict(data)) != data:
        raise FinancialError("PAPER_FINANCIAL_CANONICAL_BYTES_REQUIRED")
    value = TypeAdapter(PaperFinancialCut).validate_json(data, strict=True)
    # The strict input boundary ran semantic checks above. Re-encoding must retain
    # every field and exactly reproduce the actual canonical bytes.
    if _codec_data(value) != data:
        raise FinancialError("PAPER_FINANCIAL_INPUT_NORMALIZED")
    return value


def policy_hash(policy: PaperFinancialPolicy) -> str:
    return sha256(encode_financial(policy)).hexdigest()


def _exact(value: Fraction) -> Decimal:
    """Convert finite decimal totals exactly; reject instead of rounding."""
    denominator, twos, fives = value.denominator, 0, 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        raise FinancialError("PAPER_FINANCIAL_NONTERMINATING_EXACT_TOTAL")
    scale = max(twos, fives)
    coefficient = value.numerator * 2 ** (scale - twos) * 5 ** (scale - fives)
    while coefficient and coefficient % 10 == 0:
        coefficient //= 10
        scale -= 1
    digits = str(abs(coefficient))
    if len(digits) > 10 * DECIMAL_MAX_DIGITS:
        raise FinancialError("PAPER_EXACT_TOTAL_REQUIRES_COMPONENT_READER")
    result = Decimal((int(coefficient < 0), tuple(map(int, digits)), -scale))
    return _money(result)


def _sum(values: tuple[Decimal, ...] | list[Decimal]) -> Decimal:
    return _exact(sum((Fraction(v) for v in values), Fraction(0)))


class _CutClock:
    def __init__(self, now: int) -> None:
        self.now = now

    def now_utc_ns(self) -> int:
        return self.now

    def monotonic_ns(self) -> int:
        return self.now

    def now_utc(self) -> datetime:
        return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=self.now // 1000)


def _core(
    record: PaperEngineRecord,
    genesis: PaperInstrumentGenesis | NativeFlatInstrumentGenesis,
    now: int,
) -> VenueCore:
    snapshot = CoreSnapshot(
        record.profile,
        record.wallet,
        record.collateral,
        record.leverage,
        record.quantity,
        record.entry_price,
        record.frame,
        record.orders,
        record.algos,
        record.fills,
        record.income,
        tuple((Side(row.side), row.price, row.quantity) for row in record.budget),
        record.funding_ids,
        record.serial,
        record.last_time_ns,
        record.native_allocation,
    )
    clock: Clock = _CutClock(now)
    return VenueCore.restore_snapshot(
        snapshot,
        clock,
        initial_wallet=genesis.initial_wallet,
        initial_collateral=genesis.isolated_collateral,
        initial_leverage=genesis.leverage,
    )


def _states(
    previous: PaperFinancialCut | None, transition: PaperTransition
) -> tuple[PaperState, ...]:
    states = {} if previous is None else {s.scope: s for s in previous.states}
    old = states.get(transition.scope)
    if (old is None) != (transition.operation == "GENESIS"):
        raise FinancialError("PAPER_FINANCIAL_GENESIS_LINEAGE_CHANGED")
    if old is not None:
        old_by_key = {r.profile.key: r for r in old.engines}
        if set(old_by_key) != {r.profile.key for r in transition.state.engines}:
            raise FinancialError("PAPER_FINANCIAL_ENGINE_SET_CHANGED")
        for row in transition.state.engines:
            prior = old_by_key[row.profile.key]
            if (
                row.fills[: len(prior.fills)] != prior.fills
                or row.income[: len(prior.income)] != prior.income
            ):
                raise FinancialError("PAPER_FINANCIAL_NATIVE_HISTORY_REWRITTEN")
    states[transition.scope] = transition.state
    return tuple(
        states[key] for key in sorted(states, key=lambda x: (x.venue_id.value, x.segment.value))
    )


def _validate_inputs(
    policy: PaperFinancialPolicy, states: tuple[PaperState, ...], inputs: PaperFinancialInputs
) -> None:
    pool_keys = {(p.venue, p.pool_id) for p in policy.pools}
    if {(p.venue, p.pool_id) for p in inputs.prices} != pool_keys or len(inputs.prices) != len(
        pool_keys
    ):
        raise FinancialError("PAPER_FINANCIAL_EXACT_CURRENT_POOL_PRICES_REQUIRED")
    if any(p.utc_ns != inputs.utc_ns for p in inputs.prices):
        raise FinancialError("PAPER_FINANCIAL_POOL_PRICE_TIME_CHANGED")
    keys = {r.profile.key for r in policy.instruments}
    if {r.key for r in inputs.funding} != keys or len(inputs.funding) != len(keys):
        raise FinancialError("PAPER_FINANCIAL_EXACT_FUNDING_INPUTS_REQUIRED")
    if any(r.utc_ns != inputs.utc_ns for r in inputs.funding):
        raise FinancialError("PAPER_FINANCIAL_FUNDING_TIME_CHANGED")
    contexts = {c.dispatch_key for s in states for c in s.contexts}
    if {r.dispatch_key for r in inputs.intents} != contexts or len(inputs.intents) != len(contexts):
        raise FinancialError("PAPER_FINANCIAL_ORIGINAL_INTENT_FACTS_REQUIRED")
    if inputs.reservation_ledger.book is not RiskBook.PAPER:
        raise FinancialError("PAPER_FINANCIAL_RESERVATION_BOOK_REFUSED")
    reservation_views(inputs.reservation_ledger)
    if len({r.flow_id for r in inputs.flows}) != len(inputs.flows):
        raise FinancialError("PAPER_FINANCIAL_FLOW_ID_REPEATED")
    if any((r.venue, r.pool_id) not in pool_keys or r.utc_ns > inputs.utc_ns for r in inputs.flows):
        raise FinancialError("PAPER_FINANCIAL_FLOW_SCOPE_OR_TIME_CHANGED")
    _validate_day_inputs(policy, inputs, keys)


def _validate_day_inputs(
    policy: PaperFinancialPolicy, inputs: PaperFinancialInputs, keys: set[InstrumentKey]
) -> None:
    opening_keys = {(r.venue, r.day_start_utc_ns) for r in inputs.day_openings}
    if len(opening_keys) != len(inputs.day_openings):
        raise FinancialError("PAPER_FINANCIAL_DAY_PREFIX_REPEATED")
    for opening in inputs.day_openings:
        if opening.venue not in {p.venue for p in policy.pools}:
            raise FinancialError("PAPER_FINANCIAL_FOREIGN_DAY_PREFIX")
        expected_pools = {(p.venue, p.pool_id) for p in policy.pools if p.venue is opening.venue}
        actual_pools = {(p.venue, p.pool_id) for p in opening.pools}
        if actual_pools != expected_pools or len(actual_pools) != len(opening.pools):
            raise FinancialError("PAPER_FINANCIAL_EXACT_DAY_POOL_OBSERVATIONS_REQUIRED")
        if len(dict(opening.marks)) != len(opening.marks) or any(
            k not in keys for k, _ in opening.marks
        ):
            raise FinancialError("PAPER_FINANCIAL_DAY_MARK_KEYS_CHANGED")


def _engines(
    policy: PaperFinancialPolicy, states: tuple[PaperState, ...], now: int
) -> dict[InstrumentKey, VenueCore]:
    result = {}
    declared = {r.profile.key: r for r in policy.instruments}
    for state in states:
        for record in state.engines:
            genesis = declared.get(record.profile.key)
            if genesis is None:
                raise FinancialError("PAPER_FINANCIAL_UNDECLARED_ENGINE")
            if (type(genesis) is NativeFlatInstrumentGenesis) != (
                record.native_allocation is not None
            ):
                raise FinancialError("PAPER_NATIVE_ALLOCATION_VARIANT_CHANGED")
            if record.native_allocation is not None and (
                record.native_allocation.selected_leverage is None
                and any(
                    row.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
                    for row in record.orders
                )
            ):
                raise FinancialError("PAPER_NATIVE_PENDING_REQUIRES_SELECTED_LEVERAGE")
            values = {
                name: getattr(record.profile, name) for name in type(record.profile).model_fields
            }
            values["latency_ns"] = genesis.profile.latency_ns
            if VenueProfile.model_validate(values, strict=True) != genesis.profile:
                raise FinancialError("PAPER_FINANCIAL_PROFILE_CHANGED")
            result[record.profile.key] = _core(record, genesis, now)
    return result


def _pending_prices(core: VenueCore, row: CoreOrder) -> tuple[Decimal, Decimal]:
    """Native current cap/band endpoints, never an asserted executable price.

    Real H1-backed PAPER entries are priced LIMITs under AMEND5. An unreserved
    synthetic MARKET retains Core's exact current marketTakeBound range; the
    next native observation requires a new financial cut.
    """
    if row.request.price is not None:
        return row.request.price, row.request.price
    if core.frame is None:
        raise FinancialError("PAPER_PENDING_MARGIN_PRICE_MISSING")
    with localcontext(_MATH):
        return (
            core.frame.mark_price * (1 - core.profile.market_take_bound),
            core.frame.mark_price * (1 + core.profile.market_take_bound),
        )


def _pending_margin_rows(
    cores: tuple[VenueCore, ...],
) -> tuple[tuple[InstrumentKey, str, int, Decimal], ...]:
    values = []
    for core in cores:
        for row in core.orders.values():
            if row.request.reduce_only or row.status not in {
                OrderStatus.NEW,
                OrderStatus.PARTIALLY_FILLED,
            }:
                continue
            quantity = _exact(Fraction(row.request.quantity) - Fraction(row.executed_quantity))
            if quantity <= 0:
                continue
            low, high = _pending_prices(core, row)
            with localcontext(_MATH):
                amount = (
                    max(core.margin_value(quantity, low), core.margin_value(quantity, high))
                    / core.leverage
                )
                values.append((core.profile.key, row.order_id, row.updated_ns, amount))
    return tuple(values)


def _pool_for_core(pool: PaperPoolGenesis, core: VenueCore) -> bool:
    scope = core.profile.capabilities.scope
    return (pool.venue, pool.segment, pool.asset) == (
        scope.venue_id,
        scope.segment,
        core.profile.margin_asset,
    )


@dataclass(frozen=True, slots=True)
class _CashContext:
    root: str
    now: int
    unit: str
    dimensions: Dimensions


def _cash_value(
    amount: Decimal,
    identity: str,
    source: str,
    source_utc: int,
    prefix: str,
    context: _CashContext,
    *,
    sign: Literal[-1, 1] = 1,
) -> PaperCashAmount:
    return PaperCashAmount.original(
        PaperCashPart(
            component_id=identity,
            native_amount=amount,
            sign=sign,
            unit=context.unit,
            dimensions=context.dimensions,
            source_id=source,
            source_utc_ns=source_utc,
            prefix_sha256=prefix,
        ),
        root=context.root,
        utc=context.now,
    )


def _cash_zero(unit: str, dimensions: Dimensions, root: str, now: int) -> PaperCashAmount:
    return PaperCashAmount.identity(one=False, unit=unit, dimensions=dimensions, root=root, utc=now)


def _cash_sum(values: list[PaperCashAmount], zero: PaperCashAmount) -> PaperCashAmount:
    if not values:
        return zero
    result = values[0]
    for value in values[1:]:
        result = result.combine(
            value, "ADD", unit=zero.unit, root=zero.root_sha256, utc=zero.utc_ns
        )
    return result


def _cash_op(
    left: PaperCashAmount,
    right: PaperCashAmount,
    kind: Literal["ADD", "SUB", "MUL", "DIV"],
    *,
    unit: str | None = None,
) -> PaperCashAmount:
    return left.combine(
        right,
        kind,
        unit=left.unit if unit is None else unit,
        root=left.root_sha256,
        utc=left.utc_ns,
    )


def _pool_terms(
    pool: PaperPoolGenesis,
    members: list[tuple[InstrumentKey, VenueCore]],
    initial: Mapping[InstrumentKey, Decimal],
    inputs: PaperFinancialInputs,
    root: str,
    genesis: int,
    policy_sha: str,
) -> dict[str, PaperCashAmount]:
    dims, now = asset_dimensions(pool.asset), inputs.utc_ns
    zero = _cash_zero(pool.asset, dims, root, now)

    def value(
        amount: Decimal,
        identity: str,
        source: str,
        utc: int,
        *,
        original: bool = False,
        sign: Literal[-1, 1] = 1,
    ) -> PaperCashAmount:
        return _cash_value(
            amount,
            identity,
            source,
            utc,
            policy_sha if original else root,
            _CashContext(root, now, pool.asset, dims),
            sign=sign,
        )

    seed = value(pool.wallet, "SEED:" + pool.seed_id, pool.seed_id, genesis, original=True)
    flows = [
        value(f.amount, "FLOW:" + f.flow_id, f.source, f.utc_ns)
        for f in inputs.flows
        if (f.venue, f.pool_id) == (pool.venue, pool.pool_id)
    ]
    wallet_parts, posted, debt, pnl, realized, commissions, funding = (
        [seed, *flows],
        [],
        [],
        [],
        [],
        [],
        [],
    )
    for key, core in members:
        utc = core.export_state().last_time_ns
        wallet_parts.extend(
            (
                value(core.wallet, "WALLET:" + key.text, key.text, utc),
                value(
                    initial[key], "GENESIS:" + key.text, key.text, genesis, original=True, sign=-1
                ),
            )
        )
        if core.quantity and core.collateral > 0:
            posted.append(value(core.collateral, "POSTED:" + key.text, key.text, utc))
        if core.collateral < 0:
            debt.append(value(core.collateral, "DEBT:" + key.text, key.text, utc, sign=-1))
        if core.frame is not None:
            pnl.append(
                value(
                    core.unrealized(core.frame.mark_price), "UNREALIZED:" + key.text, key.text, utc
                )
            )
        for index, fill in enumerate(core.fills, 1):
            identity = "PAPERF-" + key.text + "-" + str(index)
            realized.append(value(fill.realized_pnl, "REALIZED:" + identity, identity, fill.utc_ns))
            commissions.append(
                value(fill.commission, "COMMISSION:" + identity, identity, fill.utc_ns)
            )
        for income in core.income:
            identity = key.text + ":" + str(income.transaction_id)
            funding.append(value(income.amount, "FUNDING:" + identity, identity, income.utc_ns))
    pending = [
        value(amount, "PENDING:" + key.text + ":" + identity, identity, utc)
        for key, identity, utc, amount in _pending_margin_rows(tuple(c for _, c in members))
    ]
    undispatched = [
        value(view.margin, "RESERVED:" + view.reservation_id, view.reservation_id, now)
        for view in reservation_views(inputs.reservation_ledger).views
        if not view.dispatched
        and view.key.segment is pool.segment
        and view.key.venue is pool.venue
        and view.margin_asset == pool.asset
    ]
    result = {
        name: _cash_sum(items, zero)
        for name, items in (
            ("external_flows", flows),
            ("wallet", wallet_parts),
            ("posted_margin", posted),
            ("isolated_debt", debt),
            ("unrealized_pnl", pnl),
            ("realized_pnl", realized),
            ("commissions", commissions),
            ("funding", funding),
            ("pending_margin", pending),
            ("undispatched_reservation_margin", undispatched),
        )
    }
    result["seed"] = seed
    result["margin"] = _cash_op(result["wallet"], result["unrealized_pnl"], "ADD")
    # Pending native orders already represent the H1-backed commitment: never debit H1 twice.
    result["available_cash"] = _cash_op(
        _cash_op(result["wallet"], result["posted_margin"], "SUB"), result["pending_margin"], "SUB"
    )
    return result


def _ledger(
    policy: PaperFinancialPolicy,
    cores: dict[InstrumentKey, VenueCore],
    inputs: PaperFinancialInputs,
    root: str,
    genesis: int,
) -> tuple[PaperPoolLedger, ...]:
    rows = []
    initial = {r.profile.key: r.initial_wallet for r in policy.instruments}
    for pool in policy.pools:
        members = [(key, core) for key, core in cores.items() if _pool_for_core(pool, core)]
        terms = _pool_terms(pool, members, initial, inputs, root, genesis, policy_hash(policy))
        price = next(
            p.usd_price for p in inputs.prices if (p.venue, p.pool_id) == (pool.venue, pool.pool_id)
        )
        rows.append(
            PaperPoolLedger(
                venue=pool.venue,
                pool_id=pool.pool_id,
                segment=pool.segment,
                asset=pool.asset,
                usd_price=price,
                **{name + "_terms": amount for name, amount in terms.items()},
            )
        )
    return tuple(rows)


def _cover(core: VenueCore) -> tuple[Decimal, bool]:
    mark = core.frame.mark_price if core.frame is not None else core.entry_price
    if mark is None:
        raise FinancialError("PAPER_POSITION_HAS_NO_NATIVE_MARK")
    candidates = []
    side = Side.SELL if core.quantity > 0 else Side.BUY
    for row in core.algos.values():
        r = row.request
        if row.status is not AlgoStatus.NEW or r.side is not side or r.price_protect:
            continue
        whole = r.close_position or (
            r.reduce_only and r.quantity is not None and r.quantity >= core.quantity.copy_abs()
        )
        if not whole:
            continue
        if r.algo_type is AlgoType.STOP_MARKET and r.trigger_price is not None:
            candidates.append(r.trigger_price)
        elif (
            r.algo_type is AlgoType.TRAILING_STOP_MARKET
            and row.activated
            and row.extreme is not None
            and r.callback_rate is not None
        ):
            with localcontext(_MATH):
                direction = Decimal(-1) if core.quantity > 0 else Decimal(1)
                candidates.append(row.extreme * (1 + direction * r.callback_rate / 100))
    if not candidates:
        return mark, False
    return (max(candidates) if core.quantity > 0 else min(candidates)), True


def _position(
    core: VenueCore,
    pool: PaperPoolGenesis,
    price: Decimal,
    forecast: PaperFundingForecast,
    policy: PaperFinancialPolicy,
    *,
    fast: bool,
) -> PaperPosition:
    if core.frame is None:
        raise FinancialError("PAPER_POSITION_REQUIRES_NATIVE_FRAME")
    stop, whole = _cover(core)
    with localcontext(_MATH):
        slip = policy.ceilings.slippage_allowance
        execution = (
            min(stop, core.frame.mark_price) * (1 - slip)
            if core.quantity > 0
            else max(stop, core.frame.mark_price) * (1 + slip)
        )
        outcome = (
            core.unrealized(execution)
            - core.margin_value(core.quantity, execution) * core.profile.taker_fee
        ) * price
        notional = core.notional(core.quantity, core.frame.mark_price)
        if not core.inverse:
            notional *= price
        margin = (core.collateral if core.collateral > 0 else Decimal(0)) * price
    return PaperPosition(
        symbol=core.profile.key.symbol,
        pool_id=pool.pool_id,
        side=PositionDirection.LONG if core.quantity > 0 else PositionDirection.SHORT,
        notional_usd=notional,
        x_pos_usd=outcome,
        isolated_margin_usd=margin,
        s_star=stop,
        whole_cover=whole,
        leverage=core.leverage,
        predicted_rate=forecast.predicted_rate,
        last_rate=forecast.last_rate,
        is_fast=fast,
        inverse=core.inverse,
        liquidation_price=core.liquidation_price(),
    )


def _fast(core: VenueCore, terms: Mapping[DispatchKey, PaperIntentFinancial]) -> bool:
    quantity, fast = Decimal(0), False
    for fill in core.fills:
        order = core.orders[fill.order_id]
        amount = fill.quantity if order.request.side is Side.BUY else fill.quantity.copy_negate()
        after = _sum([quantity, amount])
        entry = terms[order.request.dispatch_key].is_fast
        if not after:
            fast = False
        elif not quantity or (after > 0) != (quantity > 0):
            fast = entry
        elif (amount > 0) == (quantity > 0):
            fast = fast or entry
        quantity = after
    if quantity != core.quantity:
        raise FinancialError("PAPER_FINANCIAL_NATIVE_POSITION_HISTORY_CHANGED")
    return fast


def _pending(
    core: VenueCore,
    pool: PaperPoolGenesis,
    forecasts: Mapping[InstrumentKey, PaperFundingForecast],
    terms: Mapping[DispatchKey, PaperIntentFinancial],
) -> tuple[PaperPendingEntry, ...]:
    rows = []
    for order in core.orders.values():
        r = order.request
        if order.status not in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED} or r.reduce_only:
            continue
        remaining = _exact(Fraction(r.quantity) - Fraction(order.executed_quantity))
        if remaining <= 0:
            continue
        term, forecast = terms[r.dispatch_key], forecasts[core.profile.key]
        if term.declared_stop is None or core.frame is None:
            raise FinancialError("PAPER_PENDING_ENTRY_REQUIRES_ORIGINAL_STOP_AND_MARK")
        low, high = _pending_prices(core, order)
        price = high if r.side is Side.BUY else low
        base_quantity = remaining if core.inverse else core.notional(remaining, Decimal(1))
        rows.append(
            PaperPendingEntry(
                symbol=core.profile.key.symbol,
                pool_id=pool.pool_id,
                leg=FenceLeg(
                    side=PositionDirection.LONG if r.side is Side.BUY else PositionDirection.SHORT,
                    quantity=base_quantity,
                    entry_price=price,
                    contract_size=core.profile.contract_value if core.inverse else None,
                ),
                declared_stop=term.declared_stop,
                mark_price=core.frame.mark_price,
                leverage=core.leverage,
                predicted_rate=forecast.predicted_rate,
                last_rate=forecast.last_rate,
            )
        )
    return tuple(rows)


def _scope_set(policy: PaperFinancialPolicy) -> set[VenueScope]:
    return {r.profile.capabilities.scope for r in policy.instruments}


def _reservation_price(
    original: ReservationItem, row: CoreOrder, term: PaperIntentFinancial
) -> None:
    request, approved = row.request, original.spec.original
    if request.price is None:
        raise FinancialError("PAPER_RESERVATION_PRICED_LIMIT_REQUIRED")
    if (request.side is Side.BUY and request.price > approved.entry_price) or (
        request.side is Side.SELL and request.price < approved.entry_price
    ):
        raise FinancialError("PAPER_RESERVATION_ORIGINAL_PRICE_CAP_EXCEEDED")
    if term.declared_stop != approved.stop_price:
        raise FinancialError("PAPER_RESERVATION_ORIGINAL_STOP_CHANGED")


def _settlement_identity(
    original: ReservationItem,
    orders: list[tuple[InstrumentKey, CoreOrder]],
    keys: set[InstrumentKey],
    terms: Mapping[DispatchKey, PaperIntentFinancial],
) -> None:
    if keys != {original.spec.original.key} or original.binding is None:
        raise FinancialError("PAPER_RESERVATION_NATIVE_BINDING_MISSING")
    if (
        original.binding.book is not RiskBook.PAPER
        or original.binding.key != original.spec.original.key
    ):
        raise FinancialError("PAPER_RESERVATION_NATIVE_BOOK_OR_KEY_CHANGED")
    if len(orders) != 1:
        raise FinancialError("PAPER_RESERVATION_CANNOT_APPROVE_MULTIPLE_NATIVE_ORDERS")
    for _, order in orders:
        if order.request.client_id != original.binding.client_order_id:
            raise FinancialError("PAPER_RESERVATION_NATIVE_CLIENT_CHANGED")
        if (order.request.side is Side.BUY) != (
            original.spec.original.direction is PositionDirection.LONG
        ):
            raise FinancialError("PAPER_RESERVATION_NATIVE_SIDE_CHANGED")
        if order.request.quantity > original.spec.original.quantity:
            raise FinancialError("PAPER_RESERVATION_APPROVED_UNITS_EXCEEDED")
        _reservation_price(original, order, terms[order.request.dispatch_key])


def _settlements(
    states: tuple[PaperState, ...], inputs: PaperFinancialInputs
) -> tuple[PaperReservationSettlement, ...]:
    originals = {i.spec.original.reservation_id: i for i in inputs.reservation_ledger.items}
    contexts = {c.dispatch_key: c for state in states for c in state.contexts}
    if any(
        c.reservation_id is not None and c.reservation_id not in originals
        for c in contexts.values()
    ):
        raise FinancialError("PAPER_RESERVATION_ORIGINAL_MISSING")
    groups: dict[str, list[tuple[InstrumentKey, CoreOrder]]] = {}
    for state in states:
        for record in state.engines:
            for order in record.orders:
                identity = contexts[order.request.dispatch_key].reservation_id
                if identity is not None and not order.request.reduce_only:
                    groups.setdefault(identity, []).append((record.profile.key, order))
    result = []
    for identity, orders in sorted(groups.items()):
        original = originals[identity]
        keys = {key for key, _ in orders}
        _settlement_identity(original, orders, keys, {t.dispatch_key: t for t in inputs.intents})
        result.append(
            PaperReservationSettlement(
                reservation_id=identity,
                dispatch_keys=tuple(order.request.dispatch_key for _, order in orders),
                key=next(iter(keys)),
                executed=_sum([order.executed_quantity for _, order in orders]),
                pending=_sum(
                    [
                        _exact(Fraction(order.request.quantity) - Fraction(order.executed_quantity))
                        for _, order in orders
                        if order.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
                    ]
                ),
                order_ids=tuple(order.order_id for _, order in orders),
            )
        )
    return tuple(result)


def _native_cash(value: Decimal | PaperCashAmount | None) -> PaperCashAmount:
    if type(value) is not PaperCashAmount:
        raise FinancialError("PAPER_FINANCIAL_ORIGINAL_CASH_GRAPH_REQUIRED")
    return value


def _fx(
    amount: PaperCashAmount, price: Decimal, source: str, utc: int, prefix: str, *, identity: str
) -> PaperCashAmount:
    dims = tuple(sorted((*USD, *((name, -power) for name, power in amount.dimensions))))
    quote = _cash_value(
        price,
        "USD_INDEX:" + identity,
        source,
        utc,
        prefix,
        _CashContext(amount.root_sha256, amount.utc_ns, "USD/" + amount.unit, dims),
    )
    return _cash_op(amount, quote, "MUL", unit="USD")


def _equity(
    pools: tuple[PaperPool, ...], inputs: PaperFinancialInputs, root: str, venue: VenueId
) -> PaperCashAmount:
    values = []
    for pool in pools:
        wallet, margin = _native_cash(pool.wallet_balance), _native_cash(pool.margin_balance)
        evidence = next(p for p in inputs.prices if p.pool_id == pool.pool_id and p.venue is venue)
        amount = wallet if wallet.fraction() <= margin.fraction() else margin
        values.append(
            _fx(
                amount,
                evidence.usd_price,
                evidence.source,
                evidence.utc_ns,
                root,
                identity="CUT:" + evidence.venue.value + ":" + evidence.pool_id,
            )
        )
    return _cash_sum(values, _cash_zero("USD", USD, root, inputs.utc_ns))


def _opening_prefix(
    opening: dict[InstrumentKey, VenueCore], current: dict[InstrumentKey, VenueCore], day: int
) -> None:
    for key, core in opening.items():
        actual = current[key]
        if tuple(actual.fills[: len(core.fills)]) != tuple(core.fills) or tuple(
            actual.income[: len(core.income)]
        ) != tuple(core.income):
            raise FinancialError("PAPER_MIDNIGHT_ECONOMIC_PREFIX_CHANGED")
        if any(row.utc_ns >= day for row in core.fills) or any(
            row.utc_ns >= day for row in core.income
        ):
            raise FinancialError("PAPER_DAY_START_PRECEDES_MIDNIGHT_ECONOMIC_EVENTS")


def _opening_pool(
    pool: PaperPoolGenesis,
    policy: PaperFinancialPolicy,
    opening: dict[InstrumentKey, VenueCore],
    inputs: PaperFinancialInputs,
    evidence: PaperDayOpening,
    root: str,
    genesis: int,
) -> PaperCashAmount:
    day = evidence.day_start_utc_ns
    initial = {r.profile.key: r.initial_wallet for r in policy.instruments}
    marks = dict(evidence.marks)
    price = next(
        (p for p in evidence.pools if (p.venue, p.pool_id) == (pool.venue, pool.pool_id)), None
    )
    if price is None or price.utc_ns != day:
        raise FinancialError("PAPER_MIDNIGHT_POOL_OBSERVATION_MISSING")
    dims, now = asset_dimensions(pool.asset), inputs.utc_ns
    zero = _cash_zero(pool.asset, dims, root, now)

    def value(
        amount: Decimal, identity: str, source: str, utc: int, *, sign: Literal[-1, 1] = 1
    ) -> PaperCashAmount:
        return _cash_value(
            amount,
            identity,
            source,
            utc,
            evidence.window_sha256,
            _CashContext(root, now, pool.asset, dims),
            sign=sign,
        )

    wallet_parts = [value(pool.wallet, "OPENING_SEED:" + pool.seed_id, pool.seed_id, genesis)]
    wallet_parts.extend(
        value(f.amount, "OPENING_FLOW:" + f.flow_id, f.source, f.utc_ns)
        for f in inputs.flows
        if (f.venue, f.pool_id) == (pool.venue, pool.pool_id) and f.utc_ns < day
    )
    pnl = []
    for key, core in opening.items():
        if not _pool_for_core(pool, core):
            continue
        utc = core.export_state().last_time_ns
        wallet_parts.extend(
            (
                value(core.wallet, "OPENING_WALLET:" + key.text, key.text, utc),
                value(initial[key], "OPENING_GENESIS:" + key.text, key.text, genesis, sign=-1),
            )
        )
        if core.quantity:
            if key not in marks:
                raise FinancialError("PAPER_MIDNIGHT_POSITION_MARK_MISSING")
            pnl.append(
                value(
                    core.unrealized(marks[key]),
                    "OPENING_UNREALIZED:" + key.text,
                    evidence.source,
                    day,
                )
            )
    wallet = _cash_sum(wallet_parts, zero)
    margin = _cash_op(wallet, _cash_sum(pnl, zero), "ADD")
    amount = wallet if wallet.fraction() <= margin.fraction() else margin
    return _fx(
        amount,
        price.usd_price,
        price.source,
        price.utc_ns,
        evidence.window_sha256,
        identity="OPENING:" + pool.venue.value + ":" + pool.pool_id,
    )


def _day_opening(
    venue: VenueId,
    inputs: PaperFinancialInputs,
    policy: PaperFinancialPolicy,
    current: dict[InstrumentKey, VenueCore],
    previous: PaperFinancialCut,
    binding: tuple[str, int],
) -> PaperCashAmount:
    root, genesis = binding
    day = inputs.utc_ns // _DAY_NS * _DAY_NS
    if previous.inputs.utc_ns >= day:
        raise FinancialError("PAPER_MIDNIGHT_NO_PRE_DAY_AUDITED_PREFIX")
    evidence = next(
        (r for r in inputs.day_openings if r.venue is venue and r.day_start_utc_ns == day), None
    )
    if evidence is None:
        raise FinancialError("PAPER_MIDNIGHT_ACTUAL_OPENING_PREFIX_REQUIRED")
    if not evidence.window_start_utc_ns <= day <= evidence.window_end_utc_ns <= inputs.utc_ns:
        raise FinancialError("PAPER_MIDNIGHT_PREFIX_WINDOW_CHANGED")
    if any(state.scope.venue_id is not venue for state in evidence.state_prefix):
        raise FinancialError("PAPER_MIDNIGHT_FOREIGN_VENUE_PREFIX")
    audited = tuple(state for state in previous.states if state.scope.venue_id is venue)
    if tuple(encode_state(state) for state in evidence.state_prefix) != tuple(
        encode_state(state) for state in audited
    ):
        raise FinancialError("PAPER_MIDNIGHT_AUDITED_NATIVE_PREFIX_CHANGED")
    if evidence.window_start_utc_ns != previous.inputs.utc_ns:
        raise FinancialError("PAPER_MIDNIGHT_AUDITED_PREFIX_WINDOW_CHANGED")
    opening = _engines(policy, evidence.state_prefix, day)
    expected = {
        key for key, core in current.items() if core.profile.capabilities.scope.venue_id is venue
    }
    if set(opening) != expected:
        raise FinancialError("PAPER_MIDNIGHT_EXACT_NATIVE_ENGINE_PREFIX_REQUIRED")
    _opening_prefix(opening, current, day)
    prices = {(r.venue, r.pool_id): r for r in evidence.pools}
    marks = dict(evidence.marks)
    if len(prices) != len(evidence.pools) or len(marks) != len(evidence.marks):
        raise FinancialError("PAPER_MIDNIGHT_DUPLICATE_OBSERVATION")
    return _cash_sum(
        [
            _opening_pool(pool, policy, opening, inputs, evidence, root, genesis)
            for pool in policy.pools
            if pool.venue is venue
        ],
        _cash_zero("USD", USD, root, inputs.utc_ns),
    )


def _fast_after(
    quantity: Decimal, amount: Decimal, *, fast: bool, entered: bool
) -> tuple[Decimal, bool]:
    after = _sum([quantity, amount])
    if not after:
        return after, False
    if not quantity or (after > 0) != (quantity > 0):
        return after, entered
    if (quantity > 0) == (amount > 0):
        return after, fast or entered
    return after, fast


def _fast_cash(
    venue: VenueId,
    cores: dict[InstrumentKey, VenueCore],
    inputs: PaperFinancialInputs,
    previous: PaperFinancialCut | None,
    day: int,
    root: str,
) -> PaperCashAmount:
    terms = {r.dispatch_key: r for r in inputs.intents}
    old = {} if previous is None else {r.profile.key: r for s in previous.states for r in s.engines}
    values = []
    if previous is not None and previous.day_start_utc_ns == day:
        values.append(
            _native_cash(
                next(
                    v.fast_realized_pnl_usd
                    for v in previous.account_graph.venues
                    if v.venue is venue
                )
            ).at(root=root, utc=inputs.utc_ns)
        )
    for key, core in cores.items():
        if core.profile.capabilities.scope.venue_id is not venue:
            continue
        prior = old.get(key)
        count = 0 if prior is None else len(prior.fills)
        quote = next(
            p
            for p in inputs.prices
            if p.venue is venue and p.pool_id == f"{key.segment.value}:{core.profile.margin_asset}"
        )
        quantity, fast = Decimal(0), False
        # Native FUNDING prepares ready fills before income; a nonzero-funded close follows it.
        funding_fast: bool | None = None
        income_count = 0 if prior is None else len(prior.income)
        new_income = core.income[income_count:]
        for index, fill in enumerate(core.fills):
            order = core.orders[fill.order_id]
            entered_fast = terms[order.request.dispatch_key].is_fast
            if index >= count and fill.liquidation and any(r.amount != 0 for r in new_income):
                funding_fast = fast
            if index >= count and fill.utc_ns >= day and (fast or entered_fast):
                identity = "PAPERF-" + key.text + "-" + str(index + 1)
                realized = _cash_value(
                    fill.realized_pnl,
                    "FAST_REALIZED:" + identity,
                    identity,
                    fill.utc_ns,
                    root,
                    _CashContext(
                        root,
                        inputs.utc_ns,
                        core.profile.margin_asset,
                        asset_dimensions(core.profile.margin_asset),
                    ),
                )
                commission = _cash_value(
                    fill.commission,
                    "FAST_COMMISSION:" + identity,
                    identity,
                    fill.utc_ns,
                    root,
                    _CashContext(
                        root,
                        inputs.utc_ns,
                        core.profile.margin_asset,
                        asset_dimensions(core.profile.margin_asset),
                    ),
                )
                values.append(
                    _fx(
                        _cash_op(realized, commission, "SUB"),
                        quote.usd_price,
                        quote.source,
                        quote.utc_ns,
                        root,
                        identity="CUT:" + quote.venue.value + ":" + quote.pool_id,
                    )
                )
            amount = (
                fill.quantity if order.request.side is Side.BUY else fill.quantity.copy_negate()
            )
            quantity, fast = _fast_after(quantity, amount, fast=fast, entered=entered_fast)
        if funding_fast is None:
            funding_fast = fast
        if funding_fast:
            for income in core.income[income_count:]:
                if income.utc_ns < day:
                    continue
                identity = key.text + ":" + str(income.transaction_id)
                income_amount = _cash_value(
                    income.amount,
                    "FAST_FUNDING:" + identity,
                    identity,
                    income.utc_ns,
                    root,
                    _CashContext(
                        root,
                        inputs.utc_ns,
                        core.profile.margin_asset,
                        asset_dimensions(core.profile.margin_asset),
                    ),
                )
                values.append(
                    _fx(
                        income_amount,
                        quote.usd_price,
                        quote.source,
                        quote.utc_ns,
                        root,
                        identity="CUT:" + quote.venue.value + ":" + quote.pool_id,
                    )
                )
    return _cash_sum(values, _cash_zero("USD", USD, root, inputs.utc_ns))


def _realization_prefix(
    core: VenueCore,
    previous: PaperFinancialCut | None,
    context: _CashContext,
) -> tuple[PaperEngineRecord | None, PaperCashAmount | None]:
    key, asset = core.profile.key, core.profile.margin_asset
    prior = (
        None
        if previous is None
        else next(
            (row for state in previous.states for row in state.engines if row.profile.key == key),
            None,
        )
    )
    prior_ledger = (
        None if previous is None else next(row for row in previous.instruments if row.key == key)
    )
    carry = (
        _cash_zero(asset, asset_dimensions(asset), context.root, context.now)
        if previous is None
        else None
        if prior_ledger is None or prior_ledger.open_cost_terms is None
        else prior_ledger.open_cost_terms.at(root=context.root, utc=context.now)
    )
    return prior, carry


def _realized_portion(
    amount: PaperCashAmount,
    part: Fraction,
    whole: Fraction,
    identity: str,
    key: InstrumentKey,
) -> PaperCashAmount:
    if part == whole:
        return amount
    quantity_context = _CashContext(
        amount.root_sha256, amount.utc_ns, "QUANTITY:" + key.text, (("qty:" + key.text, 1),)
    )
    numerator = _cash_value(
        _exact(part),
        "CLOSED_QUANTITY:" + identity,
        identity,
        amount.utc_ns,
        amount.root_sha256,
        quantity_context,
    )
    denominator = _cash_value(
        _exact(whole),
        "BASIS_QUANTITY:" + identity,
        identity,
        amount.utc_ns,
        amount.root_sha256,
        quantity_context,
    )
    return _cash_op(amount, _cash_op(numerator, denominator, "DIV", unit="1"), "MUL")


def _realized_fill(
    core: VenueCore,
    fill: CoreFill,
    index: int,
    quantity: Fraction,
    carry: PaperCashAmount | None,
    context: _CashContext,
    inputs: PaperFinancialInputs,
) -> tuple[Fraction, PaperCashAmount | None, PaperRealizedClose | None]:
    key, asset = core.profile.key, core.profile.margin_asset
    signed = Fraction(fill.quantity) * (
        1 if core.orders[fill.order_id].request.side is Side.BUY else -1
    )
    identity = f"PAPERF-{key.text}-{index + 1}"
    fee = _cash_value(
        fill.commission,
        "REALIZATION_COMMISSION:" + identity,
        identity,
        fill.utc_ns,
        context.root,
        context,
    )
    reducing = bool(quantity and (quantity > 0) != (signed > 0))
    closed = min(abs(quantity), abs(signed)) if reducing else Fraction(0)
    close = None
    if carry is not None:
        if closed:
            own_cost = _realized_portion(carry, closed, abs(quantity), "CARRY:" + identity, key)
            exit_fee = _realized_portion(fee, closed, abs(signed), "FEE:" + identity, key)
            pnl = _cash_value(
                fill.realized_pnl,
                "REALIZATION_PNL:" + identity,
                identity,
                fill.utc_ns,
                context.root,
                context,
            )
            net = _cash_op(_cash_op(pnl, own_cost, "ADD"), exit_fee, "SUB")
            quote = next(
                row
                for row in inputs.prices
                if row.venue is key.venue and row.pool_id == f"{key.segment.value}:{asset}"
            )
            close = PaperRealizedClose(
                event_id="PAPER-REALIZED:" + identity,
                key=key,
                quantity=_exact(closed),
                utc_ns=fill.utc_ns,
                net_usd_terms=_fx(
                    net,
                    quote.usd_price,
                    quote.source,
                    quote.utc_ns,
                    context.root,
                    identity="REALIZED:" + identity,
                ),
            )
            carry = _cash_op(carry, own_cost, "SUB")
            if abs(signed) > closed:
                carry = _cash_op(carry, _cash_op(fee, exit_fee, "SUB"), "SUB")
        else:
            carry = _cash_op(carry, fee, "SUB")
    return quantity + signed, carry, close


def _instrument_realization(
    core: VenueCore,
    previous: PaperFinancialCut | None,
    inputs: PaperFinancialInputs,
    root: str,
) -> tuple[PaperInstrumentLedger, tuple[PaperRealizedClose, ...]]:
    key, asset = core.profile.key, core.profile.margin_asset
    context = _CashContext(root, inputs.utc_ns, asset, asset_dimensions(asset))
    prior, carry = _realization_prefix(core, previous, context)
    closes: list[PaperRealizedClose] = []
    quantity = Fraction(0) if prior is None else Fraction(prior.quantity)

    def income_result(
        value: PaperCashAmount,
    ) -> PaperCashAmount:
        for row in new_income:
            identity = key.text + ":" + row.transaction_id
            value = _cash_op(
                value,
                _cash_value(
                    row.amount,
                    "REALIZATION_FUNDING:" + identity,
                    identity,
                    row.utc_ns,
                    root,
                    context,
                ),
                "ADD",
            )
        return value

    new_income = core.income[0 if prior is None else len(prior.income) :]
    income_applied = False
    for index, fill in enumerate(core.fills):
        if prior is not None and index < len(prior.fills):
            continue
        # Native FUNDING prepares ready fills, books income, then may liquidate.
        if not income_applied and fill.liquidation and any(row.amount != 0 for row in new_income):
            if carry is not None:
                carry = income_result(carry)
            income_applied = True
        quantity, carry, close = _realized_fill(core, fill, index, quantity, carry, context, inputs)
        if close is not None:
            closes.append(close)
    if not income_applied and carry is not None:
        carry = income_result(carry)
    if quantity != Fraction(core.quantity):
        raise FinancialError("PAPER_REALIZED_QUANTITY_PREFIX_CHANGED")
    return (
        PaperInstrumentLedger(
            key=key,
            signed_collateral=core.collateral,
            posted_collateral=core.collateral
            if core.quantity and core.collateral > 0
            else Decimal(0),
            isolated_debt=core.collateral.copy_negate() if core.collateral < 0 else Decimal(0),
            open_cost_terms=carry,
        ),
        tuple(closes),
    )


def _realized_results(
    previous: PaperFinancialCut | None,
    inputs: PaperFinancialInputs,
    cores: dict[InstrumentKey, VenueCore],
    root: str,
) -> tuple[
    tuple[PaperInstrumentLedger, ...],
    tuple[PaperRealizedClose, ...] | None,
    Mapping[VenueId, PaperCashAmount | None],
]:
    results = tuple(
        _instrument_realization(core, previous, inputs, root) for core in cores.values()
    )
    fresh = tuple(row for _, closes in results for row in closes)
    history = (
        ()
        if previous is None
        else None
        if previous.realized_closes is None
        else tuple(
            row.model_copy(
                update={"net_usd_terms": row.net_usd_terms.at(root=root, utc=inputs.utc_ns)}
            )
            for row in previous.realized_closes
        )
    )
    day = inputs.utc_ns // _DAY_NS * _DAY_NS
    daily: dict[VenueId, PaperCashAmount | None] = {}
    for venue in {key.venue for key in cores}:
        prior = (
            None
            if previous is None
            else next(row for row in previous.account_graph.venues if row.venue is venue)
        )
        if history is None or (prior is not None and prior.realized_day_pnl_usd is None):
            daily[venue] = None
            continue
        values = [
            row.net_usd_terms for row in fresh if row.key.venue is venue and row.utc_ns >= day
        ]
        if prior is not None and previous is not None and previous.day_start_utc_ns == day:
            values.insert(
                0, _native_cash(prior.realized_day_pnl_usd).at(root=root, utc=inputs.utc_ns)
            )
        daily[venue] = _cash_sum(values, _cash_zero("USD", USD, root, inputs.utc_ns))
    return tuple(row for row, _ in results), None if history is None else (*history, *fresh), daily


@dataclass
class _RoundtripWork:
    direction: Side
    openings: list[PaperRoundtripOpening]
    closes: list[PaperRealizedClose]
    peak_quantity: Fraction = Fraction(0)


@dataclass(frozen=True)
class _RoundtripHistory:
    core: VenueCore
    parents: Mapping[str, str]
    last_fills: Mapping[str, int]


def _roundtrip_history(core: VenueCore, inputs: PaperFinancialInputs) -> _RoundtripHistory | None:
    parents: dict[str, str] = {}
    for item in inputs.reservation_ledger.items:
        binding = item.binding
        if binding is None or binding.key != core.profile.key or binding.trade_ref is None:
            continue
        prior = parents.get(binding.client_order_id)
        if prior is not None and prior != binding.trade_ref:
            return None
        parents[binding.client_order_id] = binding.trade_ref
    return _RoundtripHistory(
        core,
        parents,
        {fill.order_id: index for index, fill in enumerate(core.fills, 1)},
    )


def _roundtrip_owns_order(history: _RoundtripHistory, work: _RoundtripWork, row: CoreOrder) -> bool:
    first = work.openings[0]
    request = row.request
    return (
        request.dispatch_key.intent_id == first.dispatch_key.intent_id
        or any(request.client_id == leg.client_order_id for leg in work.openings)
        or history.parents.get(request.client_id)
        == "trd_" + first.dispatch_key.intent_id.removeprefix("ti_")
    )


def _roundtrip_terminal(
    history: _RoundtripHistory, work: _RoundtripWork, index: int, closed_ns: int
) -> tuple[bool, int | None]:
    """Working quantity has no result; actual terminal evidence closes the parent lifecycle."""
    terminal = {
        OrderStatus.FILLED,
        OrderStatus.CANCELED,
        OrderStatus.REJECTED,
        OrderStatus.EXPIRED,
        OrderStatus.EXPIRED_IN_MATCH,
    }
    pending, completed_ns = False, closed_ns
    for row in history.core.orders.values():
        if row.request.reduce_only or not _roundtrip_owns_order(history, work, row):
            continue
        if row.status not in terminal | {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}:
            return False, None
        pending = (
            pending or row.status not in terminal or history.last_fills.get(row.order_id, 0) > index
        )
        completed_ns = max(completed_ns, row.updated_ns)
    return True, None if pending else completed_ns


def _roundtrip_opening(
    core: VenueCore, fill: CoreFill, identity: str, opened: Fraction
) -> PaperRoundtripOpening:
    request = core.orders[fill.order_id].request
    return PaperRoundtripOpening(
        fill_id=identity,
        dispatch_key=request.dispatch_key,
        client_order_id=request.client_id,
        quantity=_exact(opened),
        utc_ns=fill.utc_ns,
    )


def _roundtrip_completed(
    work: _RoundtripWork,
    key: InstrumentKey,
    closing_fill_id: str,
    closed_ns: int,
    context: _CashContext,
) -> PaperCompletedRoundtrip:
    first = work.openings[0]
    return PaperCompletedRoundtrip(
        event_id="PAPER-ROUNDTRIP:" + first.fill_id,
        # The established PAPER protection trade identity, never a newly guessed lineage.
        trade_ref="trd_" + first.dispatch_key.intent_id.removeprefix("ti_"),
        key=key,
        direction=work.direction,
        quantity=_exact(sum((Fraction(row.quantity) for row in work.openings), Fraction(0))),
        peak_quantity=_exact(work.peak_quantity),
        opening_legs=tuple(work.openings),
        closing_fill_id=closing_fill_id,
        realized_event_ids=tuple(row.event_id for row in work.closes),
        opened_utc_ns=first.utc_ns,
        closed_utc_ns=closed_ns,
        net_usd_terms=_cash_sum(
            [row.net_usd_terms for row in work.closes],
            _cash_zero("USD", USD, context.root, context.now),
        ),
    )


def _instrument_roundtrips(
    history: _RoundtripHistory,
    realized: Mapping[str, PaperRealizedClose],
    context: _CashContext,
) -> tuple[PaperCompletedRoundtrip, ...] | None:
    """Reconstruct only from the complete native fill prefix and actual realized partitions."""
    core = history.core
    work: _RoundtripWork | None = None
    quantity = Fraction(0)
    results: list[PaperCompletedRoundtrip] = []
    for index, fill in enumerate(core.fills, 1):
        identity = f"PAPERF-{core.profile.key.text}-{index}"
        side = core.orders[fill.order_id].request.side
        signed = Fraction(fill.quantity) * (1 if side is Side.BUY else -1)
        reducing = bool(quantity and (quantity > 0) != (signed > 0))
        closed = min(abs(quantity), abs(signed)) if reducing else Fraction(0)
        if closed:
            actual = realized.get("PAPER-REALIZED:" + identity)
            if work is None or actual is None or Fraction(actual.quantity) != closed:
                return None  # legacy/missing attribution never becomes a zero terminal outcome
            work.closes.append(actual)
            if closed == abs(quantity):
                known, completed_ns = _roundtrip_terminal(history, work, index, fill.utc_ns)
                if not known:
                    return None
                if completed_ns is not None:
                    results.append(
                        _roundtrip_completed(
                            work, core.profile.key, identity, completed_ns, context
                        )
                    )
                    work = None
                elif abs(signed) > closed:
                    return None  # a flip cannot silently abandon a still-live old parent
        opened = abs(signed) - closed
        if opened:
            if work is None:
                work = _RoundtripWork(side, [], [])
            elif not quantity and (
                side is not work.direction
                or not _roundtrip_owns_order(history, work, core.orders[fill.order_id])
            ):
                return None
            work.openings.append(_roundtrip_opening(core, fill, identity, opened))
            work.peak_quantity = max(work.peak_quantity, abs(quantity + signed))
        quantity += signed
    if quantity != Fraction(core.quantity):
        return None
    return tuple(results)


def _completed_roundtrips(
    cores: Mapping[InstrumentKey, VenueCore],
    realized: tuple[PaperRealizedClose, ...] | None,
    inputs: PaperFinancialInputs,
    root: str,
) -> tuple[PaperCompletedRoundtrip, ...] | None:
    if realized is None:
        return None
    by_id = {row.event_id: row for row in realized}
    context = _CashContext(root, inputs.utc_ns, "USD", USD)
    completed: list[PaperCompletedRoundtrip] = []
    for core in cores.values():
        history = _roundtrip_history(core, inputs)
        if history is None:
            return None
        rows = _instrument_roundtrips(history, by_id, context)
        if rows is None:
            return None
        completed.extend(rows)
    if len({row.trade_ref for row in completed}) != len(completed):
        # An unrelated or unproved reuse cannot create a new trade identity.
        return None
    return tuple(sorted(completed, key=lambda row: (row.closed_utc_ns, row.event_id)))


def _venue_high_waters(
    nav: PaperCashAmount,
    one: PaperCashAmount,
    prior: PaperVenueAccount | None,
    *,
    flat: bool,
) -> tuple[PaperCashAmount, PaperCashAmount | None]:
    old_hwm = (
        one
        if prior is None
        else _native_cash(prior.hwm_nav).at(root=nav.root_sha256, utc=nav.utc_ns)
    )
    hwm = old_hwm if old_hwm.fraction() >= nav.fraction() else nav
    total = (
        one
        if prior is None
        else None
        if prior.total_hwm_nav is None
        else _native_cash(prior.total_hwm_nav).at(root=nav.root_sha256, utc=nav.utc_ns)
    )
    if total is not None and total.fraction() < nav.fraction():
        total = nav
    if (
        prior is not None
        and prior.drawdown_rest_until_ns is not None
        and prior.drawdown_rest_until_ns <= nav.utc_ns
        and nav.fraction() > 0
        and flat
    ):
        hwm = nav
    return hwm, total


def _venue_account(
    venue: VenueId,
    policy: PaperFinancialPolicy,
    inputs: PaperFinancialInputs,
    cores: dict[InstrumentKey, VenueCore],
    ledgers: tuple[PaperPoolLedger, ...],
    previous: PaperFinancialCut | None,
    binding: tuple[str, int, PaperCashAmount | None],
) -> PaperVenueAccount:
    root, genesis, realized_day = binding
    day = inputs.utc_ns // _DAY_NS * _DAY_NS
    pools = tuple(
        PaperPool(
            pool_id=r.pool_id,
            wallet_balance=r.wallet_terms,
            margin_balance=r.margin_terms,
            usd_price=r.usd_price,
            # Inverse contracts are margined in their coin (total table, no segment branch).
            coin_collateral=quantity_unit_of(r.segment) is QuantityUnit.CONTRACT_INVERSE,
        )
        for r in ledgers
        if r.venue is venue
    )
    equity = _equity(pools, inputs, root, venue)
    prior = (
        None
        if previous is None
        else next(r for r in previous.account_graph.venues if r.venue is venue)
    )
    zero = _cash_zero("USD", USD, root, inputs.utc_ns)
    seeds = []
    for pool in policy.pools:
        if pool.venue is not venue:
            continue
        amount = _cash_value(
            pool.wallet,
            "SEED_USD:" + pool.seed_id,
            pool.seed_id,
            genesis,
            policy_hash(policy),
            _CashContext(root, inputs.utc_ns, pool.asset, asset_dimensions(pool.asset)),
        )
        seeds.append(
            _fx(
                amount,
                pool.usd_price,
                "GENESIS:" + pool.seed_id,
                genesis,
                policy_hash(policy),
                identity="GENESIS:" + pool.seed_id,
            )
        )
    seed = _cash_sum(seeds, zero)
    old_ids = set() if previous is None else {f.flow_id for f in previous.inputs.flows}
    fresh_flows = [f for f in inputs.flows if f.venue is venue and f.flow_id not in old_ids]
    flow_values = [
        _fx(
            _cash_value(
                f.amount,
                "NAV_FLOW:" + f.flow_id,
                f.source,
                f.utc_ns,
                root,
                _CashContext(
                    root,
                    inputs.utc_ns,
                    next(
                        p.asset for p in policy.pools if (p.venue, p.pool_id) == (venue, f.pool_id)
                    ),
                    asset_dimensions(
                        next(
                            p.asset
                            for p in policy.pools
                            if (p.venue, p.pool_id) == (venue, f.pool_id)
                        )
                    ),
                ),
            ),
            f.usd_price,
            f.source,
            f.utc_ns,
            root,
            identity="FLOW:" + f.flow_id,
        )
        for f in fresh_flows
    ]
    flow_usd = _cash_sum(flow_values, zero)
    nav_dims = nav_dimensions(venue.value)
    rate_dims = tuple(sorted((*USD, *((name, -power) for name, power in nav_dims))))
    one = PaperCashAmount.identity(
        one=True, unit="USD/NAV:" + venue.value, dimensions=rate_dims, root=root, utc=inputs.utc_ns
    )
    units = (
        _cash_op(seed, one, "DIV", unit="NAV:" + venue.value)
        if prior is None
        else _native_cash(prior.nav_units).at(root=root, utc=inputs.utc_ns)
    )
    if fresh_flows:
        before = _cash_op(equity, flow_usd, "SUB")
        if before.fraction() <= 0:
            raise FinancialError("PAPER_INSOLVENT_FLOW_NEEDS_EXPLICIT_NAV_REBASE")
        nav_before = _cash_op(before, units, "DIV", unit=one.unit)
        units = _cash_op(units, _cash_op(flow_usd, nav_before, "DIV", unit=units.unit), "ADD")
    if units.fraction() <= 0:
        raise FinancialError("PAPER_NAV_UNITS_MUST_REMAIN_POSITIVE")
    nav = _cash_op(equity, units, "DIV", unit=one.unit)
    hwm, total_hwm = _venue_high_waters(
        nav,
        one,
        prior,
        flat=not any(core.quantity for key, core in cores.items() if key.venue is venue),
    )
    start = (
        seed
        if prior is None
        else _native_cash(prior.day_start_equity_usd).at(root=root, utc=inputs.utc_ns)
    )
    if previous is not None and day != previous.day_start_utc_ns:
        start = _day_opening(venue, inputs, policy, cores, previous, (root, genesis))
    start = _cash_op(start, flow_usd, "ADD")
    reference = _cash_op(
        seed
        if prior is None
        else _native_cash(prior.reference_capital_usd).at(root=root, utc=inputs.utc_ns),
        flow_usd,
        "ADD",
    )
    terms = {r.dispatch_key: r for r in inputs.intents}
    forecasts = {r.key: r for r in inputs.funding}
    positions: list[PaperPosition] = []
    pending: list[PaperPendingEntry] = []
    for key, core in cores.items():
        if core.profile.capabilities.scope.venue_id is not venue:
            continue
        pool = next(p for p in policy.pools if _pool_for_core(p, core))
        price = next(p.usd_price for p in pools if p.pool_id == pool.pool_id)
        if core.quantity:
            positions.append(
                _position(core, pool, price, forecasts[key], policy, fast=_fast(core, terms))
            )
        pending.extend(_pending(core, pool, forecasts, terms))
    new_day = previous is None or day != previous.day_start_utc_ns
    return PaperVenueAccount(
        venue=venue,
        pools=pools,
        positions=tuple(positions),
        pending_entries=tuple(pending),
        day_start_equity_usd=start,
        hwm_nav=hwm,
        nav_units=units,
        reference_capital_usd=reference,
        fast_realized_pnl_usd=_fast_cash(venue, cores, inputs, previous, day, root),
        realized_day_pnl_usd=realized_day,
        total_hwm_nav=total_hwm,
        total_latch=False
        if prior is None
        else prior.total_latch
        or (
            prior.total_hwm_nav is None
            and previous is not None
            and previous.account_graph.total_latch
        ),
        daily_latch=False if prior is None or new_day else prior.daily_latch,
        fast_latch=False if prior is None or new_day else prior.fast_latch,
        drawdown_rest_until_ns=None if prior is None else prior.drawdown_rest_until_ns,
    )


def _native_pool_preflight(
    policy: PaperFinancialPolicy,
    previous: PaperFinancialCut | None,
    transition: PaperTransition,
    cores: dict[InstrumentKey, VenueCore],
    ledgers: tuple[PaperPoolLedger, ...],
) -> None:
    """Refuse unfunded NEW native risk; never hide an incurred loss or funding.

    The existing kernel remains the single cash calculation. Pending fees are
    an admission buffer, not a second charge in that ledger. Reductions, market
    observations and existing physical costs still reach their original cut.
    """
    if not all(
        type(row) is NativeFlatInstrumentGenesis for row in policy.instruments
    ) or transition.operation not in {"SUBMIT_ORDER", "SUBMIT_ALGO", "AMEND_ORDER"}:
        return
    old = (
        {}
        if previous is None
        else {row.profile.key: row for state in previous.states for row in state.engines}
    )
    admission = False
    for key, core in cores.items():
        prior = old.get(key)
        prior_orders = {} if prior is None else {row.order_id: row for row in prior.orders}
        for row in core.orders.values():
            earlier = prior_orders.get(row.order_id)
            if (
                not row.request.reduce_only
                and row.status is not OrderStatus.REJECTED
                and (row.fills or row.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED})
                and (earlier is None or earlier.request != row.request)
            ):
                admission = True
    if not admission:
        return
    for pool, ledger in zip(policy.pools, ledgers, strict=True):
        fees: list[Fraction] = []
        for core in cores.values():
            if not _pool_for_core(pool, core):
                continue
            for row in core.orders.values():
                if row.request.reduce_only or row.status not in {
                    OrderStatus.NEW,
                    OrderStatus.PARTIALLY_FILLED,
                }:
                    continue
                remaining = _exact(Fraction(row.request.quantity) - Fraction(row.executed_quantity))
                low, high = _pending_prices(core, row)
                fees.append(
                    Fraction(
                        max(core.margin_value(remaining, low), core.margin_value(remaining, high))
                    )
                    * Fraction(max(Decimal(0), core.profile.maker_fee, core.profile.taker_fee))
                )
        if ledger.available_cash_terms.fraction() < sum(fees, Fraction(0)):
            raise FinancialError("PAPER_NATIVE_NEW_ALLOCATION_AND_FEES_NOT_FUNDED")


def _genesis_exact(policy: PaperFinancialPolicy, transition: PaperTransition) -> None:
    if transition.operation != "GENESIS":
        return
    declared = {
        r.profile.key: r
        for r in policy.instruments
        if r.profile.capabilities.scope == transition.scope
    }
    if set(declared) != {r.profile.key for r in transition.state.engines}:
        raise FinancialError("PAPER_FINANCIAL_COMPLETE_DECLARED_GENESIS_REQUIRED")
    if transition.state.contexts or transition.state.wire_counter:
        raise FinancialError("PAPER_FINANCIAL_GENESIS_CANNOT_IMPORT_EXECUTION_HISTORY")
    for row in transition.state.engines:
        original = declared[row.profile.key]
        expected_native = (
            pristine_native_allocation() if type(original) is NativeFlatInstrumentGenesis else None
        )
        if (
            row.wallet != original.initial_wallet
            or row.collateral != original.isolated_collateral
            or row.leverage != original.leverage
            or row.quantity != 0
            or row.entry_price is not None
            or row.frame is not None
            or row.orders
            or row.algos
            or row.fills
            or row.income
            or row.funding_ids
            or row.budget
            or row.serial != 0
            or row.native_allocation != expected_native
        ):
            raise FinancialError("PAPER_FINANCIAL_GENESIS_MUST_BE_ORIGINAL_FLAT_NATIVE_BASE")


def _reservation_prefix(previous: ReservationLedger, current: ReservationLedger) -> None:
    if current.revision < previous.revision:
        raise FinancialError("PAPER_FINANCIAL_RESERVATION_REVISION_REGRESSED")
    old = {i.spec.original.reservation_id: i for i in previous.items}
    new = {i.spec.original.reservation_id: i for i in current.items}
    if not old.keys() <= new.keys() or (
        current.revision == previous.revision and current != previous
    ):
        raise FinancialError("PAPER_FINANCIAL_RESERVATION_HISTORY_REWRITTEN")
    for identity, before in old.items():
        after = new[identity]
        if (
            after.spec != before.spec
            or (before.binding is not None and after.binding != before.binding)
            or after.events[: len(before.events)] != before.events
            or after.conflicts[: len(before.conflicts)] != before.conflicts
            or (before.expired_at_ns is not None and after.expired_at_ns != before.expired_at_ns)
        ):
            raise FinancialError("PAPER_FINANCIAL_RESERVATION_HISTORY_REWRITTEN")


def _original_input_prefix(
    previous: PaperFinancialCut | None, inputs: PaperFinancialInputs
) -> None:
    if previous is None:
        if inputs.day_openings:
            raise FinancialError("PAPER_MIDNIGHT_NO_PRE_DAY_AUDITED_PREFIX")
        return
    intents = {r.dispatch_key: r for r in inputs.intents}
    if any(
        r.dispatch_key not in intents
        or r.model_dump_json() != intents[r.dispatch_key].model_dump_json()
        for r in previous.inputs.intents
    ):
        raise FinancialError("PAPER_FINANCIAL_ORIGINAL_INTENT_CHANGED")
    openings = {(r.venue, r.day_start_utc_ns): r for r in inputs.day_openings}
    prior = {(r.venue, r.day_start_utc_ns): r for r in previous.inputs.day_openings}
    if any(
        key not in openings or row.model_dump_json() != openings[key].model_dump_json()
        for key, row in prior.items()
    ):
        raise FinancialError("PAPER_FINANCIAL_ORIGINAL_DAY_OPENING_CHANGED")
    fresh = [row for key, row in openings.items() if key not in prior]
    day = inputs.utc_ns // _DAY_NS * _DAY_NS
    if fresh and previous.inputs.utc_ns >= day:
        raise FinancialError("PAPER_MIDNIGHT_NO_PRE_DAY_AUDITED_PREFIX")
    if any(row.day_start_utc_ns != day for row in fresh):
        raise FinancialError("PAPER_MIDNIGHT_NEW_DAY_OPENING_REQUIRED")


def _economic_cut(
    previous: PaperFinancialCut | None, states: tuple[PaperState, ...], transition: PaperTransition
) -> None:
    old = {} if previous is None else {r.profile.key: r for s in previous.states for r in s.engines}
    incomes = 0
    for state in states:
        for row in state.engines:
            prior = old.get(row.profile.key)
            fills = row.fills[0 if prior is None else len(prior.fills) :]
            funding = row.income[0 if prior is None else len(prior.income) :]
            if any(r.utc_ns != transition.utc_ns for r in fills) or any(
                r.utc_ns != transition.utc_ns for r in funding
            ):
                raise FinancialError("PAPER_HISTORICAL_ECONOMIC_PROVENANCE_REQUIRED")
            incomes += len(funding)
    if incomes != int(transition.operation == "FUNDING"):
        raise FinancialError("PAPER_FINANCIAL_NATIVE_FUNDING_OPERATION_CHANGED")


def derive_financial(
    policy: PaperFinancialPolicy,
    previous: PaperFinancialCut | None,
    transition: PaperTransition,
    inputs: PaperFinancialInputs,
) -> PaperFinancialCut:
    # VALIDATE-AT-BOUNDARY-20261121: the policy and the transition are validated frozen models
    # (the repository's loaded policy; the commit's decoded transition). Measured
    # DIAG-PERSIST-8b539566-B: re-decoding copies of them cost a validate, a decode and two full
    # encodes per derive, and every later use then encoded the copy again.
    if type(policy) is not PaperFinancialPolicy or type(transition) is not PaperTransition:
        raise FinancialError("PAPER_FINANCIAL_NATIVE_CODEC_ROOT_REQUIRED")
    inputs = copy_financial_inputs(inputs)
    _numbers(inputs)
    _genesis_exact(policy, transition)
    if inputs.utc_ns != transition.utc_ns:
        raise FinancialError("PAPER_FINANCIAL_CAPTURE_TIME_CHANGED")
    _original_input_prefix(previous, inputs)
    if previous is None and inputs.reservation_ledger.items:
        raise FinancialError("PAPER_FINANCIAL_GENESIS_CANNOT_IMPORT_UNOWNED_RESERVATIONS")
    if previous is None and inputs.flows:
        raise FinancialError("PAPER_INITIAL_CAPITAL_COMES_ONLY_FROM_DECLARED_SEEDS")
    if previous is not None:
        if previous.policy_sha256 != policy_hash(policy) or inputs.utc_ns < previous.inputs.utc_ns:
            raise FinancialError("PAPER_FINANCIAL_POLICY_OR_TIME_CHANGED")
        if inputs.flows[: len(previous.inputs.flows)] != previous.inputs.flows:
            raise FinancialError("PAPER_FINANCIAL_CASH_FLOW_HISTORY_CHANGED")
        _reservation_prefix(previous.inputs.reservation_ledger, inputs.reservation_ledger)
        if any(r.utc_ns != inputs.utc_ns for r in inputs.flows[len(previous.inputs.flows) :]):
            raise FinancialError("PAPER_FINANCIAL_BACKDATED_FLOW_REFUSED")
    states = _states(previous, transition)
    _validate_inputs(policy, states, inputs)
    _economic_cut(previous, states, transition)
    cores = _engines(policy, states, inputs.utc_ns)
    root = sha256(encode_transition(transition)).hexdigest()
    genesis = inputs.utc_ns if previous is None else previous.genesis_utc_ns
    ledgers = _ledger(policy, cores, inputs, root, genesis)
    _native_pool_preflight(policy, previous, transition, cores, ledgers)
    instruments, realized_closes, realized_day = _realized_results(previous, inputs, cores, root)
    day = inputs.utc_ns // _DAY_NS * _DAY_NS
    venues = tuple(
        _venue_account(
            v, policy, inputs, cores, ledgers, previous, (root, genesis, realized_day[v])
        )
        for v in sorted({p.venue for p in policy.pools}, key=lambda x: x.value)
    )
    account = PaperAccount(
        book=RiskBook.PAPER,
        venues=venues,
        as_of_ns=inputs.utc_ns,
        facts_seq=1 if previous is None else previous.revision + 1,
        registered_authorities=inputs.registered_authorities,
        total_latch=False if previous is None else previous.account_graph.total_latch,
        fast_latch_total=False
        if previous is None or day != previous.day_start_utc_ns
        else previous.account_graph.fast_latch_total,
    )
    facts = paper_financial_latches(account, policy.ceilings, policy.steps)
    venues = tuple(
        PaperVenueAccount(
            **{
                f.name: getattr(v, f.name)
                for f in fields(v)
                if f.name
                not in {"daily_latch", "fast_latch", "drawdown_rest_until_ns", "total_latch"}
            },
            daily_latch=facts.venues[v.venue].daily_latch,
            fast_latch=facts.venues[v.venue].fast_latch,
            drawdown_rest_until_ns=facts.venues[v.venue].drawdown_rest_until_ns,
            total_latch=facts.venues[v.venue].total_latch,
        )
        for v in venues
    )
    account = PaperAccount(
        book=account.book,
        venues=venues,
        as_of_ns=account.as_of_ns,
        facts_seq=account.facts_seq,
        registered_authorities=account.registered_authorities,
        total_latch=facts.total_latch,
        fast_latch_total=facts.fast_latch_total,
    )
    cut = PaperFinancialCut.model_validate_json(
        _codec_data(
            {
                "version": 1,
                "revision": account.facts_seq,
                "previous_sha256": "0" * 64
                if previous is None
                else sha256(encode_financial(previous)).hexdigest(),
                "policy_sha256": policy_hash(policy),
                "transition_sha256": sha256(encode_transition(transition)).hexdigest(),
                "inputs": inputs,
                "states": states,
                "account_graph": account,
                "genesis_utc_ns": genesis,
                "pools": ledgers,
                "instruments": instruments,
                "settlements": _settlements(states, inputs),
                "fill_ids": tuple(
                    (
                        f"PAPERF-{key.text}-{i}"
                        for key, c in cores.items()
                        for i, _ in enumerate(c.fills, 1)
                    )
                ),
                "income_ids": tuple(
                    (f"{key.text}:{r.transaction_id}" for key, c in cores.items() for r in c.income)
                ),
                "unpublished_scopes": tuple(
                    sorted(
                        _scope_set(policy) - {s.scope for s in states},
                        key=lambda s: (s.venue_id.value, s.segment.value),
                    )
                ),
                "day_start_utc_ns": day,
                "realized_closes": realized_closes,
                "completed_roundtrips": _completed_roundtrips(cores, realized_closes, inputs, root),
            },
            PaperFinancialCut,
        ),
        strict=True,
    )
    if len(set(cut.fill_ids)) != len(cut.fill_ids) or len(set(cut.income_ids)) != len(
        cut.income_ids
    ):
        raise FinancialError("PAPER_FINANCIAL_ECONOMIC_ID_REPEATED")
    _numbers(cut)
    return cut


def financial_guard(
    cut: PaperFinancialCut,
    policy: PaperFinancialPolicy,
    canary: Mapping[VenueId, CanaryFacts] | None,
) -> GuardFacts:
    """Retain the committed timestamp; do not issue native GuardOrigin or approval."""
    checked = decode_financial(encode_financial(cut))
    if checked.policy_sha256 != policy_hash(policy) or checked.unpublished_scopes:
        raise FinancialError("PAPER_FINANCIAL_COMPLETE_COMMITTED_SCOPE_REQUIRED")
    return paper_guard_facts(checked.account_graph, policy.ceilings, policy.steps, canary)


@dataclass(frozen=True, slots=True)
class PaperNativeProjection:
    """One checked original cut for native calculation, never a runtime issuer."""

    source: NativePaperDataSource
    cut: PaperFinancialCut
    policy: PaperFinancialPolicy
    accounts: tuple[PaperAccountState, ...]
    reference_equity: Fraction

    @property
    def reservation_ledger(self) -> ReservationLedger:
        if type(self.source) is NativePaperSourceV2:
            return self.source.evaluation_ledger
        return self.cut.inputs.reservation_ledger


def _native_paper_instrument(
    core: VenueCore, cut: PaperFinancialCut
) -> tuple[list[PaperHeldPosition], list[PaperWorkingEntry]]:
    positions: list[PaperHeldPosition] = []
    working: list[PaperWorkingEntry] = []
    key = core.profile.key
    pool = next(
        row
        for row in cut.pools
        if (row.venue, row.segment, row.asset)
        == (key.venue, key.segment, core.profile.margin_asset)
    )
    if core.quantity:
        if core.entry_price is None:
            raise FinancialError("NATIVE_PAPER_POSITION_ENTRY_REQUIRED")
        stop, whole = _cover(core)
        positions.append(
            PaperHeldPosition(
                symbol=key.symbol,
                venue=key.segment,
                direction=PositionDirection.LONG if core.quantity > 0 else PositionDirection.SHORT,
                quantity=core.quantity.copy_abs(),
                entry_price=core.entry_price,
                liquidation_price=core.liquidation_price(),
                margin_type=MarginType.ISOLATED,
                leverage=core.leverage,
                isolated_wallet=core.collateral,
                margin_asset=pool.asset,
                stop_price=stop if whole else None,
                trade_ref=None,
            )
        )
    for row in core.orders.values():
        request = row.request
        if request.reduce_only or row.status not in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}:
            continue
        remaining = _exact(Fraction(request.quantity) - Fraction(row.executed_quantity))
        if remaining <= 0:
            continue
        low, high = _pending_prices(core, row)
        reference = high if request.side is Side.BUY else low
        context = next(
            item
            for state in cut.states
            for item in state.contexts
            if item.dispatch_key == request.dispatch_key
        )
        reservation = next(
            (
                item.spec.original
                for item in cut.inputs.reservation_ledger.items
                if item.spec.original.reservation_id == context.reservation_id
            ),
            None,
        )
        term = next(
            item for item in cut.inputs.intents if item.dispatch_key == request.dispatch_key
        )
        working.append(
            PaperWorkingEntry(
                symbol=key.symbol,
                venue=key.segment,
                direction=PositionDirection.LONG
                if request.side is Side.BUY
                else PositionDirection.SHORT,
                quantity=remaining,
                native_order_kind="MARKET" if request.price is None else "LIMIT",
                price_basis="NATIVE_MARKET_BOUND" if request.price is None else "ORDER_LIMIT",
                native_price_bound=reference,
                price=request.price,
                stop_price=term.declared_stop,
                client_order_id=request.client_id,
                trade_ref=None if reservation is None else reservation.trade_ref,
                state=WorkingEntryState.WORKING,
            )
        )
    return positions, working


def native_paper_projection(source: NativePaperDataSource) -> PaperNativeProjection:
    """Project the original native PAPER state without a scalar money fallback.

    The financial cut's complete committed scope is a data/reconciliation fact,
    not native RiskState RESTORED, a Guard registration or an executable ENTRY.
    """
    # VALIDATE-AT-BOUNDARY-20261121: the source is an immutable value validated where it
    # entered; it is not dumped and re-validated here just to check it again.
    if type(source) is NativePaperSourceV2:
        checked_v2 = source
        economic = native_paper_projection(checked_v2.economic_source)
        accounts_v2 = tuple(
            PaperAccountState.model_validate_json(
                account.model_copy(update={"source_sha256": checked_v2.sha256}).model_dump_json(),
                strict=True,
            )
            for account in economic.accounts
        )
        return PaperNativeProjection(
            checked_v2, economic.cut, economic.policy, accounts_v2, economic.reference_equity
        )
    if type(source) is not NativePaperSource:
        raise FinancialError("NATIVE_PAPER_EXACT_SOURCE_REQUIRED")
    checked = source
    cut, policy = checked.validated_originals()
    cores = _engines(policy, cut.states, cut.inputs.utc_ns)
    expected = {row.profile.key for row in policy.instruments}
    if set(cores) != expected or cut.account_graph.book is not RiskBook.PAPER:
        raise FinancialError("NATIVE_PAPER_COMPLETE_DECLARED_SCOPE_REQUIRED")
    accounts = []
    for venue in sorted({pool.venue for pool in cut.pools}, key=lambda value: value.value):
        owned = tuple(core for key, core in sorted(cores.items()) if key.venue is venue)
        positions, working = [], []
        for core in owned:
            native_positions, native_working = _native_paper_instrument(core, cut)
            positions.extend(native_positions)
            working.extend(native_working)
        segments = {row.segment for row in policy.pools if row.venue is venue}
        native = tuple(row for row in cut.pools if row.venue is venue)
        # VenueCore's native state is one signed position and explicitly isolated
        # collateral per instrument; no exchange API/multi-asset wallet is involved.
        if any(core.profile.liquidation_model != "SYNTHETIC_PAPER_ISOLATED" for core in owned):
            raise FinancialError("NATIVE_PAPER_ISOLATED_MODE_REQUIRED")
        if venue is VenueId.KRAKEN:
            raise FinancialError("NATIVE_PAPER_KRAKEN_SETTLEMENT_EVIDENCE_REQUIRED")
        accounts.append(
            PaperAccountState(
                native_version=1,
                source_sha256=checked.sha256,
                as_of_utc_ns=cut.inputs.utc_ns,
                venue_id=venue,
                durable=True,
                reconciled=True,
                pools=tuple(
                    PaperPoolBalance(
                        venue=row.segment,
                        asset=row.asset,
                        wallet_balance=row.wallet_terms,
                        margin_balance=row.margin_terms,
                        available_balance=row.available_cash_terms,
                    )
                    for row in sorted(native, key=lambda item: (item.segment.value, item.asset))
                ),
                positions=tuple(
                    sorted(positions, key=lambda item: (item.venue.value, item.symbol))
                ),
                working_entries=tuple(sorted(working, key=lambda item: item.client_order_id)),
                modes=AccountModes(one_way=True, single_asset_ok=True, trading_locked=False),
                settlement_pool=None,  # Kraken component settlement is refused above
            )
        )
        if segments != {row.venue for row in accounts[-1].pools}:
            raise FinancialError("NATIVE_PAPER_POOL_SCOPE_CHANGED")
    reference = sum(
        (_native_cash(row.reference_capital_usd).fraction() for row in cut.account_graph.venues),
        Fraction(0),
    )
    return PaperNativeProjection(checked, cut, policy, tuple(accounts), reference)


# Cache schema compiler results only; every value still receives strict validation.
def _codec_schema_templates() -> tuple[tuple[object, TypeAdapter[object]], ...]:
    annotations: list[object] = []
    for model in (PaperFinancialPolicy, PaperFinancialInputs, PaperFinancialCut):
        annotations.append(model)
        for field in model.model_fields.values():
            annotation = field.rebuild_annotation()
            annotations.append(annotation)
            if isinstance(annotation, type) and is_dataclass(annotation):
                annotations.extend(item.type for item in fields(annotation))
    return tuple((annotation, TypeAdapter(annotation)) for annotation in annotations)


def _codec_schema_adapter(annotation: object) -> TypeAdapter[object]:
    for original, adapter in _CODEC_SCHEMA_ADAPTERS:
        if annotation == original:
            return adapter
    return TypeAdapter(annotation)


_CODEC_SCHEMA_ADAPTERS = _codec_schema_templates()
_NATIVE_PAPER_PROJECTION = native_paper_projection
