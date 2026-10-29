"""P5 E15 durable PAPER financial cuts; no I/O, approval, clock or LIVE issuer.

The virtual pool is funded once. Per-instrument Core wallets are calculation
bases: only their changes enter the pool, never repeated starting capital.
Inputs are explicit observations. Native AccountState/Engine wiring is separate.
"""

from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
from typing import Annotated, Literal, Protocol, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, StrictInt, TypeAdapter, model_validator

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, PositionDirection, Side
from trader_domain.exec_ids import DispatchKey
from trader_domain.paper_money import paper_decimal_text
from trader_domain.paper_ports import PaperEngineRecord, PaperState, PaperTransition, encode_transition
from trader_domain.risk_ceilings import (
    CanaryFacts, CeilingView, GuardFacts, PaperAccount, PaperPendingEntry,
    PaperPool, PaperPosition, PaperSteps, PaperVenueAccount, RegisteredAuthority, paper_guard_facts,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger, reservation_views
from trader_domain.venue_core import CoreSnapshot, VenueCore
from trader_domain.venue_models import AlgoStatus, AlgoType, OrderStatus, Text, VenueScope
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId

_DAY_NS = 86_400_000_000_000
_MATH = Context(prec=10 * DECIMAL_MAX_DIGITS)


def _money(value: Decimal) -> Decimal:
    paper_decimal_text(value)
    return value


Money = Annotated[Decimal, Field(strict=True, allow_inf_nan=False), AfterValidator(_money)]
Positive = Annotated[Money, Field(gt=0)]


class FinancialError(ValueError):
    """The proposed financial cut cannot be published."""


class _Frozen(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", strict=True, revalidate_instances="always", allow_inf_nan=False
    )


class PaperPoolGenesis(_Frozen):
    venue: VenueId
    segment: ContractVenue
    asset: Text
    seed_id: Text
    wallet: Positive
    usd_price: Positive

    @property
    def pool_id(self) -> str:
        return f"{self.segment.value}:{self.asset}"


class PaperInstrumentGenesis(_Frozen):
    profile: VenueProfile
    initial_wallet: Positive
    isolated_collateral: Positive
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
    instruments: tuple[PaperInstrumentGenesis, ...] = Field(min_length=1)
    ceilings: CeilingView
    steps: PaperSteps

    @model_validator(mode="after")
    def own(self) -> Self:
        pool_keys = {(p.venue, p.segment, p.asset) for p in self.pools}
        keys = {r.profile.key for r in self.instruments}
        if len(pool_keys) != len(self.pools) or len(keys) != len(self.instruments):
            raise FinancialError("PAPER_FINANCIAL_DUPLICATE_GENESIS")
        used = set()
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
    usd_price: Positive
    utc_ns: StrictInt = Field(ge=0)
    source: Text


class PaperFundingForecast(_Frozen):
    key: InstrumentKey
    predicted_rate: Money
    last_rate: Money
    utc_ns: StrictInt = Field(ge=0)
    source: Text


class PaperIntentFinancial(_Frozen):
    dispatch_key: DispatchKey
    is_fast: StrictBool
    declared_stop: Positive | None


class PaperCashFlow(_Frozen):
    """An explicit virtual-capital flow, never an exchange transfer command."""

    flow_id: Text
    venue: VenueId
    pool_id: Text
    amount: Money
    usd_price: Positive
    utc_ns: StrictInt = Field(ge=0)
    source: Text


class PaperDayOpening(_Frozen):
    """Actual injected opening observations; no sampled-mark fallback."""

    venue: VenueId
    day_start_utc_ns: StrictInt = Field(ge=0)
    pools: tuple[PaperPoolPrice, ...]
    marks: tuple[tuple[InstrumentKey, Positive], ...]
    source: Text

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


class PaperFinancialSource(Protocol):
    def capture(self, transition: PaperTransition) -> PaperFinancialInputs:
        """Capture actual inputs at this transition, without publication."""
        ...


class PaperPoolLedger(_Frozen):
    venue: VenueId
    pool_id: Text
    seed: Money
    external_flows: Money
    realized_pnl: Money
    commissions: Money
    funding: Money
    wallet: Money
    margin: Money
    usd_price: Positive


class PaperReservationSettlement(_Frozen):
    reservation_id: Text
    dispatch_key: DispatchKey
    key: InstrumentKey
    executed: Money = Field(ge=0)
    pending: Money = Field(ge=0)
    order_ids: tuple[Text, ...]


class PaperFinancialCut(_Frozen):
    version: Literal[1]
    revision: StrictInt = Field(ge=1)
    previous_sha256: Text
    policy_sha256: Text
    transition_sha256: Text
    inputs: PaperFinancialInputs
    states: tuple[PaperState, ...]
    account: PaperAccount
    pools: tuple[PaperPoolLedger, ...]
    settlements: tuple[PaperReservationSettlement, ...]
    fill_ids: tuple[Text, ...]
    income_ids: tuple[Text, ...]
    unpublished_scopes: tuple[VenueScope, ...]
    day_start_utc_ns: StrictInt = Field(ge=0)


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


def encode_financial(value: PaperFinancialCut | PaperFinancialPolicy) -> bytes:
    _numbers(value)
    data = TypeAdapter(type(value)).dump_json(value, warnings="error")
    return canonical_bytes(loads_strict(data))


def decode_financial(data: bytes) -> PaperFinancialCut:
    if type(data) is not bytes or canonical_bytes(loads_strict(data)) != data:
        raise FinancialError("PAPER_FINANCIAL_CANONICAL_BYTES_REQUIRED")
    value = TypeAdapter(PaperFinancialCut).validate_json(data, strict=True)
    if encode_financial(value) != data:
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
    result = Decimal((int(coefficient < 0), tuple(map(int, str(abs(coefficient)))), -scale))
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


def _core(record: PaperEngineRecord, genesis: PaperInstrumentGenesis, now: int) -> VenueCore:
    snapshot = CoreSnapshot(
        record.profile, record.wallet, record.collateral, record.leverage, record.quantity,
        record.entry_price, record.frame, record.orders, record.algos, record.fills, record.income,
        tuple((Side(row.side), row.price, row.quantity) for row in record.budget),
        record.funding_ids, record.serial, record.last_time_ns,
    )
    clock: Clock = _CutClock(now)
    return VenueCore.restore_state(
        snapshot, clock, initial_wallet=genesis.initial_wallet,
        initial_collateral=genesis.isolated_collateral, initial_leverage=genesis.leverage,
    )


def _states(previous: PaperFinancialCut | None, transition: PaperTransition) -> tuple[PaperState, ...]:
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
            if row.fills[:len(prior.fills)] != prior.fills or row.income[:len(prior.income)] != prior.income:
                raise FinancialError("PAPER_FINANCIAL_NATIVE_HISTORY_REWRITTEN")
    states[transition.scope] = transition.state
    return tuple(states[key] for key in sorted(states, key=lambda x: (x.venue_id.value, x.segment.value)))


def _validate_inputs(policy: PaperFinancialPolicy, states: tuple[PaperState, ...], inputs: PaperFinancialInputs) -> None:
    pool_keys = {(p.venue, p.pool_id) for p in policy.pools}
    if {(p.venue, p.pool_id) for p in inputs.prices} != pool_keys or len(inputs.prices) != len(pool_keys):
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
