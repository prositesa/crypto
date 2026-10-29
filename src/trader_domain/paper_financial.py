"""P5 E15 durable PAPER financial cuts; no I/O, approval, clock or LIVE issuer.

The virtual pool is funded once. Per-instrument Core wallets are calculation
bases: only their changes enter the pool, never repeated starting capital.
Inputs are explicit observations. Native AccountState/Engine wiring is separate.
"""

from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from datetime import UTC, datetime, timedelta
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
from types import MappingProxyType
from typing import TYPE_CHECKING, Annotated, Literal, Protocol, Self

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
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    AlgoStatus,
    OrderStatus,
    PositionDirection,
    Side,
)
from trader_domain.exec_ids import DispatchKey
from trader_domain.guard_wire import CanaryFacts, RegisteredAuthority
from trader_domain.paper_money import paper_decimal_text
from trader_domain.paper_ports import (
    PaperEngineRecord,
    PaperState,
    PaperTransition,
    decode_transition,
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
    paper_guard_facts,
)
from trader_domain.risk_inputs import Number as NativeNumber
from trader_domain.risk_inputs import Positive as NativePositive
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationItem, ReservationLedger, reservation_views
from trader_domain.venue_core import CoreOrder, CoreSnapshot, VenueCore
from trader_domain.venue_models import AlgoType, Text, VenueScope
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from trader_domain.clock import Clock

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
    instruments: tuple[PaperInstrumentGenesis, ...] = Field(min_length=1)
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


class PaperCashScalarUnavailableError(FinancialError):
    """Known exact cash needs the explicit component reader, never a rounded scalar."""


class PaperCashPart(_Frozen):
    component_id: Text
    native_amount: Money
    sign: Literal[-1, 1]
    unit: Text
    source_id: Text
    source_utc_ns: StrictInt = Field(ge=0)

    @field_validator("sign", mode="before")
    @classmethod
    def native_sign(cls, value: object) -> object:
        if type(value) is not int:
            raise FinancialError("PAPER_CASH_NATIVE_SIGN_REQUIRED")
        return value


class PaperCashAmount(_Frozen):
    """Original finite400 pieces; the aggregate is evaluated only as exact Fraction."""

    version: Literal[1]
    book: Literal[RiskBook.PAPER]
    unit: Text
    root_sha256: Digest
    utc_ns: StrictInt = Field(ge=0)
    parts: tuple[PaperCashPart, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def original_parts(self) -> Self:
        if type(self.version) is not int or len({p.component_id for p in self.parts}) != len(
            self.parts
        ):
            raise FinancialError("PAPER_CASH_COMPONENT_IDENTITY_CHANGED")
        if any(p.unit != self.unit or p.source_utc_ns > self.utc_ns for p in self.parts):
            raise FinancialError("PAPER_CASH_COMPONENT_UNIT_OR_TIME_CHANGED")
        return self

    def fraction(self) -> Fraction:
        return sum((p.sign * Fraction(p.native_amount) for p in self.parts), Fraction(0))

    def as_integer_ratio(self) -> tuple[int, int]:
        total = self.fraction()
        return total.numerator, total.denominator

    def scalar400_exact(self) -> Decimal:
        try:
            return _exact(self.fraction())
        except FinancialError as error:
            raise PaperCashScalarUnavailableError(
                "PAPER_EXACT_CASH_COMPONENT_READER_REQUIRED"
            ) from error


class PaperPoolLedger(_Frozen):
    venue: VenueId
    pool_id: Text
    segment: ContractVenue
    asset: Text
    seed: Money
    external_flows: Money
    realized_pnl: Money
    commissions: Money
    funding: Money
    posted_margin: Money = Field(ge=0)
    pending_margin: Money = Field(ge=0)
    undispatched_reservation_margin: Money = Field(ge=0)
    isolated_debt: Money = Field(ge=0)
    available_cash_terms: PaperCashAmount

    @property
    def available_cash(self) -> Decimal:
        return self.available_cash_terms.scalar400_exact()

    unrealized_pnl: Money
    wallet: Money
    margin: Money
    usd_price: Positive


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


class PaperFinancialCut(_Frozen):
    version: Literal[1]
    revision: StrictInt = Field(ge=1)
    previous_sha256: Digest
    policy_sha256: Digest
    transition_sha256: Digest
    inputs: PaperFinancialInputs
    states: tuple[PaperState, ...]
    account: PaperAccount
    pools: tuple[PaperPoolLedger, ...]
    instruments: tuple[PaperInstrumentLedger, ...]
    settlements: tuple[PaperReservationSettlement, ...]
    fill_ids: tuple[Text, ...]
    income_ids: tuple[Text, ...]
    unpublished_scopes: tuple[VenueScope, ...]
    day_start_utc_ns: StrictInt = Field(ge=0)

    @model_validator(mode="after")
    def identity(self) -> Self:
        if type(self.version) is not int or self.account.facts_seq != self.revision:
            raise FinancialError("PAPER_FINANCIAL_CUT_IDENTITY_CHANGED")
        if self.day_start_utc_ns != self.inputs.utc_ns // _DAY_NS * _DAY_NS:
            raise FinancialError("PAPER_FINANCIAL_CUT_DAY_CHANGED")
        if any(
            p.available_cash_terms.root_sha256 != self.transition_sha256
            or p.available_cash_terms.utc_ns != self.inputs.utc_ns
            or p.available_cash_terms.unit != p.asset
            for p in self.pools
        ):
            raise FinancialError("PAPER_CASH_COMPONENT_CUT_BINDING_CHANGED")
        return self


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


def _core(record: PaperEngineRecord, genesis: PaperInstrumentGenesis, now: int) -> VenueCore:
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
    )
    clock: Clock = _CutClock(now)
    return VenueCore.restore_state(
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


def _available_parts(
    pool: PaperPoolGenesis,
    members: list[tuple[InstrumentKey, VenueCore]],
    initial: Mapping[InstrumentKey, Decimal],
    inputs: PaperFinancialInputs,
    pending: tuple[tuple[InstrumentKey, str, int, Decimal], ...],
    root: str,
) -> PaperCashAmount:
    parts = []

    def add(identity: str, amount: Decimal, sign: Literal[-1, 1], source: str, utc: int) -> None:
        parts.append(
            PaperCashPart(
                component_id=identity,
                native_amount=amount,
                sign=sign,
                unit=pool.asset,
                source_id=source,
                source_utc_ns=utc,
            )
        )

    add("SEED:" + pool.seed_id, pool.wallet, 1, pool.seed_id, inputs.utc_ns)
    for key, core in members:
        utc = core.export_state().last_time_ns
        add("WALLET:" + key.text, core.wallet, 1, key.text, utc)
        add("GENESIS:" + key.text, initial[key], -1, key.text, inputs.utc_ns)
        if core.quantity and core.collateral > 0:
            add("POSTED:" + key.text, core.collateral, -1, key.text, utc)
    for flow in inputs.flows:
        if (flow.venue, flow.pool_id) == (pool.venue, pool.pool_id):
            add("FLOW:" + flow.flow_id, flow.amount, 1, flow.flow_id, flow.utc_ns)
    for key, identity, utc, amount in pending:
        add("PENDING:" + key.text + ":" + identity, amount, -1, identity, utc)
    return PaperCashAmount(
        version=1,
        book=RiskBook.PAPER,
        unit=pool.asset,
        root_sha256=root,
        utc_ns=inputs.utc_ns,
        parts=tuple(parts),
    )


def _ledger(
    policy: PaperFinancialPolicy,
    cores: dict[InstrumentKey, VenueCore],
    inputs: PaperFinancialInputs,
    root: str,
) -> tuple[PaperPoolLedger, ...]:
    rows = []
    initial = {r.profile.key: r.initial_wallet for r in policy.instruments}
    for pool in policy.pools:
        members = [(key, core) for key, core in cores.items() if _pool_for_core(pool, core)]
        deltas = [_exact(Fraction(core.wallet) - Fraction(initial[key])) for key, core in members]
        flows = _sum(
            [f.amount for f in inputs.flows if (f.venue, f.pool_id) == (pool.venue, pool.pool_id)]
        )
        wallet = _sum([pool.wallet, flows, *deltas])
        unrealized = _sum(
            [
                core.unrealized(core.frame.mark_price)
                for _, core in members
                if core.frame is not None
            ]
        )
        price = next(
            p.usd_price for p in inputs.prices if (p.venue, p.pool_id) == (pool.venue, pool.pool_id)
        )
        posted = _sum([c.collateral for _, c in members if c.quantity and c.collateral > 0])
        pending_rows = _pending_margin_rows(tuple(c for _, c in members))
        pending = _sum([amount for _, _, _, amount in pending_rows])
        undispatched = _sum(
            [
                view.margin
                for view in reservation_views(inputs.reservation_ledger).views
                if not view.dispatched
                and view.key.segment is pool.segment
                and view.key.venue is pool.venue
                and view.margin_asset == pool.asset
            ]
        )
        debt = _sum([c.collateral.copy_negate() for _, c in members if c.collateral < 0])
        rows.append(
            PaperPoolLedger(
                venue=pool.venue,
                pool_id=pool.pool_id,
                segment=pool.segment,
                asset=pool.asset,
                seed=pool.wallet,
                external_flows=flows,
                realized_pnl=_sum([f.realized_pnl for _, c in members for f in c.fills]),
                commissions=_sum([f.commission for _, c in members for f in c.fills]),
                funding=_sum([r.amount for _, c in members for r in c.income]),
                posted_margin=posted,
                pending_margin=pending,
                undispatched_reservation_margin=undispatched,
                isolated_debt=debt,
                available_cash_terms=_available_parts(
                    pool, members, initial, inputs, pending_rows, root
                ),
                unrealized_pnl=unrealized,
                wallet=wallet,
                margin=_sum([wallet, unrealized]),
                usd_price=price,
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


def _equity(pools: tuple[PaperPool, ...]) -> Decimal:
    return _exact(
        sum(
            (
                min(Fraction(p.wallet_balance), Fraction(p.margin_balance)) * Fraction(p.usd_price)
                for p in pools
            ),
            Fraction(0),
        )
    )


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


def _day_opening(
    venue: VenueId,
    inputs: PaperFinancialInputs,
    policy: PaperFinancialPolicy,
    day: int,
    current: dict[InstrumentKey, VenueCore],
) -> Decimal:
    evidence = next(
        (r for r in inputs.day_openings if r.venue is venue and r.day_start_utc_ns == day), None
    )
    if evidence is None:
        raise FinancialError("PAPER_MIDNIGHT_ACTUAL_OPENING_PREFIX_REQUIRED")
    if not evidence.window_start_utc_ns <= day <= evidence.window_end_utc_ns <= inputs.utc_ns:
        raise FinancialError("PAPER_MIDNIGHT_PREFIX_WINDOW_CHANGED")
    if any(state.scope.venue_id is not venue for state in evidence.state_prefix):
        raise FinancialError("PAPER_MIDNIGHT_FOREIGN_VENUE_PREFIX")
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
    rows = []
    initial = {r.profile.key: r.initial_wallet for r in policy.instruments}
    for pool in policy.pools:
        if pool.venue is not venue:
            continue
        price = prices.get((venue, pool.pool_id))
        if price is None or price.utc_ns != day:
            raise FinancialError("PAPER_MIDNIGHT_POOL_OBSERVATION_MISSING")
        members = [(key, core) for key, core in opening.items() if _pool_for_core(pool, core)]
        flows = [
            f.amount
            for f in inputs.flows
            if (f.venue, f.pool_id) == (venue, pool.pool_id) and f.utc_ns < day
        ]
        wallet = _sum(
            [
                pool.wallet,
                *flows,
                *[_exact(Fraction(core.wallet) - Fraction(initial[key])) for key, core in members],
            ]
        )
        pnl = []
        for key, core in members:
            if core.quantity:
                if key not in marks:
                    raise FinancialError("PAPER_MIDNIGHT_POSITION_MARK_MISSING")
                pnl.append(core.unrealized(marks[key]))
        rows.append(
            PaperPool(
                pool_id=pool.pool_id,
                wallet_balance=wallet,
                margin_balance=_sum([wallet, *pnl]),
                usd_price=price.usd_price,
                coin_collateral=pool.segment is ContractVenue.COIN_M,
            )
        )
    return _equity(tuple(rows))


def _fast_cash(
    venue: VenueId,
    cores: dict[InstrumentKey, VenueCore],
    inputs: PaperFinancialInputs,
    previous: PaperFinancialCut | None,
    day: int,
) -> Decimal:
    terms = {r.dispatch_key: r for r in inputs.intents}
    old = {} if previous is None else {r.profile.key: r for s in previous.states for r in s.engines}
    values = []
    if previous is not None and previous.day_start_utc_ns == day:
        values.append(
            next(v.fast_realized_pnl_usd for v in previous.account.venues if v.venue is venue)
        )
    for key, core in cores.items():
        if core.profile.capabilities.scope.venue_id is not venue:
            continue
        prior = old.get(key)
        count = 0 if prior is None else len(prior.fills)
        price = next(
            p.usd_price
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
                values.append(
                    _exact(
                        (Fraction(fill.realized_pnl) - Fraction(fill.commission)) * Fraction(price)
                    )
                )
            amount = (
                fill.quantity if order.request.side is Side.BUY else fill.quantity.copy_negate()
            )
            after = _sum([quantity, amount])
            if not after:
                fast = False
            elif not quantity or (after > 0) != (quantity > 0):
                fast = entered_fast
            elif (quantity > 0) == (amount > 0):
                fast = fast or entered_fast
            quantity = after
        if funding_fast is None:
            funding_fast = fast
        if funding_fast:
            values.extend(
                _exact(Fraction(r.amount) * Fraction(price))
                for r in core.income[income_count:]
                if r.utc_ns >= day
            )
    return _sum(values)


def _venue_account(
    venue: VenueId,
    policy: PaperFinancialPolicy,
    inputs: PaperFinancialInputs,
    cores: dict[InstrumentKey, VenueCore],
    ledgers: tuple[PaperPoolLedger, ...],
    previous: PaperFinancialCut | None,
    day: int,
) -> PaperVenueAccount:
    pools = tuple(
        PaperPool(
            pool_id=r.pool_id,
            wallet_balance=r.wallet,
            margin_balance=r.margin,
            usd_price=r.usd_price,
            coin_collateral=next(
                p for p in policy.pools if (p.venue, p.pool_id) == (venue, r.pool_id)
            ).segment
            is ContractVenue.COIN_M,
        )
        for r in ledgers
        if r.venue is venue
    )
    equity = _equity(pools)
    prior = (
        None if previous is None else next(r for r in previous.account.venues if r.venue is venue)
    )
    seed = _exact(
        sum(
            (Fraction(p.wallet) * Fraction(p.usd_price) for p in policy.pools if p.venue is venue),
            Fraction(0),
        )
    )
    old_ids = set() if previous is None else {f.flow_id for f in previous.inputs.flows}
    fresh_flows = [f for f in inputs.flows if f.venue is venue and f.flow_id not in old_ids]
    flow_usd = _exact(
        sum((Fraction(f.amount) * Fraction(f.usd_price) for f in fresh_flows), Fraction(0))
    )
    units = seed if prior is None else prior.nav_units
    if fresh_flows:
        before_flow = _exact(Fraction(equity) - Fraction(flow_usd))
        if before_flow <= 0:
            raise FinancialError("PAPER_INSOLVENT_FLOW_NEEDS_EXPLICIT_NAV_REBASE")
        with localcontext(_MATH):
            units += flow_usd / (before_flow / units)
    if units <= 0:
        raise FinancialError("PAPER_NAV_UNITS_MUST_REMAIN_POSITIVE")
    with localcontext(_MATH):
        nav = equity / units
    hwm = max(Decimal(1) if prior is None else prior.hwm_nav, nav)
    start = seed if prior is None else prior.day_start_equity_usd
    if previous is not None and day != previous.day_start_utc_ns:
        start = _day_opening(venue, inputs, policy, day, cores)
    start = _sum([start, flow_usd])
    reference = _sum([seed if prior is None else prior.reference_capital_usd, flow_usd])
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
        fast_realized_pnl_usd=_fast_cash(venue, cores, inputs, previous, day),
        daily_latch=False if prior is None or new_day else prior.daily_latch,
        fast_latch=False if prior is None or new_day else prior.fast_latch,
        drawdown_rest_until_ns=None if prior is None else prior.drawdown_rest_until_ns,
    )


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
    policy = PaperFinancialPolicy.model_validate(policy, strict=True)
    inputs = PaperFinancialInputs.model_validate(inputs, strict=True)
    transition = decode_transition(encode_transition(transition))
    _numbers(inputs)
    _genesis_exact(policy, transition)
    if inputs.utc_ns != transition.utc_ns:
        raise FinancialError("PAPER_FINANCIAL_CAPTURE_TIME_CHANGED")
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
    ledgers = _ledger(policy, cores, inputs, sha256(encode_transition(transition)).hexdigest())
    day = inputs.utc_ns // _DAY_NS * _DAY_NS
    venues = tuple(
        _venue_account(v, policy, inputs, cores, ledgers, previous, day)
        for v in sorted({p.venue for p in policy.pools}, key=lambda x: x.value)
    )
    account = PaperAccount(
        book=RiskBook.PAPER,
        venues=venues,
        as_of_ns=inputs.utc_ns,
        facts_seq=1 if previous is None else previous.revision + 1,
        registered_authorities=inputs.registered_authorities,
        total_latch=False if previous is None else previous.account.total_latch,
        fast_latch_total=False
        if previous is None or day != previous.day_start_utc_ns
        else previous.account.fast_latch_total,
    )
    facts = paper_guard_facts(account, policy.ceilings, policy.steps, None)
    venues = tuple(
        PaperVenueAccount(
            **{
                f.name: getattr(v, f.name)
                for f in fields(v)
                if f.name not in {"daily_latch", "fast_latch", "drawdown_rest_until_ns"}
            },
            daily_latch=facts.venues[v.venue].daily_latch,
            fast_latch=facts.venues[v.venue].fast_latch,
            drawdown_rest_until_ns=facts.venues[v.venue].drawdown_rest_until_ns,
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
    cut = PaperFinancialCut(
        version=1,
        revision=account.facts_seq,
        previous_sha256="0" * 64
        if previous is None
        else sha256(encode_financial(previous)).hexdigest(),
        policy_sha256=policy_hash(policy),
        transition_sha256=sha256(encode_transition(transition)).hexdigest(),
        inputs=inputs,
        states=states,
        account=account,
        pools=ledgers,
        instruments=tuple(
            PaperInstrumentLedger(
                key=key,
                signed_collateral=core.collateral,
                posted_collateral=core.collateral
                if core.quantity and core.collateral > 0
                else Decimal(0),
                isolated_debt=core.collateral.copy_negate() if core.collateral < 0 else Decimal(0),
            )
            for key, core in cores.items()
        ),
        settlements=_settlements(states, inputs),
        fill_ids=tuple(
            f"PAPERF-{key.text}-{i}" for key, c in cores.items() for i, _ in enumerate(c.fills, 1)
        ),
        income_ids=tuple(
            f"{key.text}:{r.transaction_id}" for key, c in cores.items() for r in c.income
        ),
        unpublished_scopes=tuple(
            sorted(
                _scope_set(policy) - {s.scope for s in states},
                key=lambda s: (s.venue_id.value, s.segment.value),
            )
        ),
        day_start_utc_ns=day,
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
    return paper_guard_facts(checked.account, policy.ceilings, policy.steps, canary)
