"""Pure flat Phase 4 virtual genesis; ephemeral and not source/ENTRY authority.

One scalar funds one Binance USD-M USDT pool. Marked-equity risk histories and
the E_v paper history are separate originals even when their flat values agree.
No clock, configuration read, settlement, live account or guard producer lives here.
Public records remain scenario/inspection data, including their origin strings.

R11 (P4 PLAN:1141) adds an optional static book and two pure projections of the
current virtual state at a caller's read time: the account a decision reads and
the PaperAccount the paper guard derives its facts from. Static rows are never
marked, filled, funded or settled here (P5/P13). Undispatched reservations stay
in R9's own reserved terms (risk_ceilings.PaperPendingEntry); a dispatched one has
no virtual order projection before P5/P13, so the guard account refuses it.
"""

from collections.abc import Mapping
from dataclasses import dataclass, fields, is_dataclass
from decimal import (
    MAX_EMAX,
    MAX_PREC,
    MIN_EMIN,
    Clamped,
    Context,
    Decimal,
    DivisionByZero,
    Inexact,
    InvalidOperation,
    Overflow,
    Rounded,
    Subnormal,
    Underflow,
)
from enum import Enum
from types import MappingProxyType, UnionType
from typing import Annotated, Literal, Union, cast, get_args, get_origin

from pydantic import BaseModel

from trader_domain.contract_family import ContractVenue, QuantityUnit, quantity_unit_of
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_book import STABLE_USD_ASSETS, RiskScope
from trader_domain.risk_ceilings import PaperAccount, PaperPool, PaperPosition, PaperVenueAccount
from trader_domain.risk_inputs import AccountModes, AccountState, HeldPosition, PoolBalance
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger, reservation_views
from trader_domain.risk_state import (
    DayLedger,
    EquityPoint,
    NavLedger,
    Rational,
    RiskState,
    WorkingLimits,
)
from trader_domain.venues import VenueId, require_binance_segment


def _capital(value: Decimal) -> Decimal:
    if type(value) is not Decimal or not value.is_finite() or value <= 0:
        raise ValueError("virtual starting capital must be a positive native finite Decimal")
    parts = value.as_tuple()
    if not isinstance(parts.exponent, int):
        raise TypeError("virtual starting capital must have a finite exponent")
    return Decimal((parts.sign, parts.digits, parts.exponent))


def _book(value: RiskBook) -> RiskBook:
    if type(value) is not RiskBook:
        raise TypeError("an exact virtual RiskBook is required")
    if value is RiskBook.LIVE:
        raise ValueError("a virtual genesis cannot initialize LIVE")
    return value


def _time(value: int) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("virtual original time must be a native nonnegative integer")
    return value


def _seed_source(value: object) -> Literal["REGISTRY_DEFAULT", "CONFIG_ROW"]:
    if type(value) is not str or value not in {"REGISTRY_DEFAULT", "CONFIG_ROW"}:
        raise ValueError("virtual seed source is explicit")
    return cast("Literal['REGISTRY_DEFAULT', 'CONFIG_ROW']", value)


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtualSeedOrigin:
    """Selected seed metadata; these strings do not authenticate a loader call."""

    key: str
    version: int
    source: Literal["REGISTRY_DEFAULT", "CONFIG_ROW"]
    row_timestamp_utc_ns: int | None
    actor_kind: str | None

    def __post_init__(self) -> None:
        if type(self.key) is not str or not self.key or self.key != self.key.strip():
            raise ValueError("virtual seed origin needs an explicit key")
        if type(self.version) is not int or self.version < 0:
            raise ValueError("virtual seed version must be a native nonnegative integer")
        source = _seed_source(self.source)
        if source == "REGISTRY_DEFAULT":
            if (
                self.version != 0
                or self.row_timestamp_utc_ns is not None
                or self.actor_kind is not None
            ):
                raise ValueError("a registry default has version zero and no row or actor")
        elif (
            self.version == 0
            or type(self.row_timestamp_utc_ns) is not int
            or self.row_timestamp_utc_ns < 0
            or type(self.actor_kind) is not str
            or self.actor_kind not in {"HUMAN", "SYSTEM"}
        ):
            raise ValueError(
                "a selected capital row needs its original version, time and legal actor"
            )


def _copy_origin(original: VirtualSeedOrigin) -> VirtualSeedOrigin:
    if type(original) is not VirtualSeedOrigin:
        raise TypeError("an exact virtual seed origin is required")
    try:
        key, version, source, timestamp, actor = (
            original.key,
            original.version,
            original.source,
            original.row_timestamp_utc_ns,
            original.actor_kind,
        )
    except AttributeError as exc:
        raise ValueError("virtual seed origin fields must be complete") from exc
    return VirtualSeedOrigin(
        key=key, version=version, source=source, row_timestamp_utc_ns=timestamp, actor_kind=actor
    )


# Exact native arithmetic only: any rounding, overflow or invalid operation raises
# instead of following the caller's ambient Decimal context.
_EXACT = Context(
    prec=MAX_PREC,
    Emax=MAX_EMAX,
    Emin=MIN_EMIN,
    traps=[
        Clamped,
        DivisionByZero,
        Inexact,
        InvalidOperation,
        Overflow,
        Rounded,
        Subnormal,
        Underflow,
    ],
)
_GENESIS_POOL = "USDT"


def _number(value: object, name: str) -> Decimal:
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError(f"static {name} must be a native finite Decimal")
    parts = value.as_tuple()
    if not isinstance(parts.exponent, int):
        raise TypeError(f"static {name} must have a finite exponent")
    return Decimal((parts.sign, parts.digits, parts.exponent))


def _positive(value: object, name: str) -> Decimal:
    number = _number(value, name)
    if number <= 0:
        raise ValueError(f"static {name} must be positive")
    return number


def _inverse(held: HeldPosition) -> bool:
    """COIN-M rows count contracts of a USD face (contract_family.quantity_unit_of)."""
    return quantity_unit_of(held.venue) is QuantityUnit.CONTRACT_INVERSE


def _held(value: object) -> HeldPosition:
    """Detach one exact account row; the model is never asked to coerce or repair it."""
    if type(value) is not HeldPosition:
        raise TypeError("a static row requires an exact HeldPosition")
    _complete_graph(value)
    copied = HeldPosition(**vars(value))
    if not _same_graph(value, copied):
        raise ValueError("a static row cannot require coercion or graph repair")
    return copied


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtualStaticPosition:
    """One declared fixed Binance position of the optional static book (P4 PLAN:1141).

    Scenario data, not a settled ledger: it is never marked, filled, funded or
    settled here (P5/P13). ``held`` is the exact account row: ISOLATED, posting
    positive margin, with its declared stop on the loss side of its entry. A USD-M
    row posts USDT from the genesis pool. A COIN-M row posts its own contract's
    coin, which the one starting scalar buys at ``margin_usd_price``;
    ``contract_size`` is its USD face per contract (None on USD-M). The two funding
    rates are the declared predicted and last rates of the guard's next-payment
    reserve.
    """

    held: HeldPosition
    contract_size: Decimal | None
    margin_usd_price: Decimal
    predicted_funding_rate: Decimal
    last_funding_rate: Decimal

    def __post_init__(self) -> None:
        held = _held(self.held)
        stop, margin = held.stop_price, held.isolated_wallet
        # A Binance futures segment only; no two-way branch over the segment enum.
        require_binance_segment(held.venue)
        inverse = _inverse(held)
        if held.margin_type is not MarginType.ISOLATED or margin is None or margin <= 0:
            raise ValueError("a static row posts positive ISOLATED margin")
        if stop is None:
            raise ValueError("a static row declares its stop")
        long = held.direction is PositionDirection.LONG
        if (stop < held.entry_price) is not long or stop == held.entry_price:
            raise ValueError("a static stop lies on the loss side of its entry")
        price = _positive(self.margin_usd_price, "margin USD price")
        if inverse:
            size: Decimal | None = _positive(self.contract_size, "contract size")
            if held.margin_asset in STABLE_USD_ASSETS:
                raise ValueError("a COIN-M static row posts coin margin")
            # K_p prices a coin pool by the inverse longs it margins: a Binance COIN-M
            # contract (<COIN>USD_<PERP|delivery>) posts its own coin, never another.
            if not held.symbol.startswith(f"{held.margin_asset}USD_"):
                raise ValueError("a COIN-M static row posts its own contract's coin")
            if long and held.liquidation_price is None:
                raise ValueError("an uncovered inverse long needs its liquidation price")
        else:
            size = None
            if self.contract_size is not None:
                raise ValueError("a USD-M static row has no contract face")
            if held.margin_asset != _GENESIS_POOL or price != 1:
                raise ValueError("a USD-M static row posts USDT from the genesis pool")
        object.__setattr__(self, "held", held)
        object.__setattr__(self, "contract_size", size)
        object.__setattr__(self, "margin_usd_price", price)
        for name in ("predicted_funding_rate", "last_funding_rate"):
            object.__setattr__(self, name, _number(getattr(self, name), name))


def _static_row(original: object) -> VirtualStaticPosition:
    if type(original) is not VirtualStaticPosition:
        raise TypeError("an exact static position is required")
    try:
        held, size, price, predicted, last = (
            original.held,
            original.contract_size,
            original.margin_usd_price,
            original.predicted_funding_rate,
            original.last_funding_rate,
        )
    except AttributeError as exc:
        raise ValueError("static position fields must be complete") from exc
    return VirtualStaticPosition(
        held=held,
        contract_size=size,
        margin_usd_price=price,
        predicted_funding_rate=predicted,
        last_funding_rate=last,
    )


@dataclass(frozen=True, slots=True)
class _StaticPools:
    wallet: Decimal
    available: Decimal
    coins: tuple[tuple[str, Decimal, Decimal], ...]


def _static_pools(capital: Decimal, rows: tuple[VirtualStaticPosition, ...]) -> _StaticPools:
    """Fund every static row from the one scalar; the E_v basis stays the scalar."""
    if not rows:
        return _StaticPools(capital, capital, ())
    coins: dict[str, tuple[Decimal, Decimal]] = {}
    posted = Decimal(0)
    for row in rows:
        margin = cast("Decimal", row.held.isolated_wallet)
        if _inverse(row.held):
            amount, price = coins.get(row.held.margin_asset, (Decimal(0), row.margin_usd_price))
            if price != row.margin_usd_price:
                raise ValueError("one static coin pool has one declared USD price")
            coins[row.held.margin_asset] = (_EXACT.add(amount, margin), price)
        else:
            posted = _EXACT.add(posted, margin)
    bought = Decimal(0)
    for amount, price in coins.values():
        bought = _EXACT.add(bought, _EXACT.multiply(amount, price))
    wallet = _EXACT.subtract(capital, bought) if coins else capital
    available = _EXACT.subtract(wallet, posted)
    if available < 0:
        raise ValueError("the static book posts more than the starting equity")
    return _StaticPools(
        wallet,
        available,
        tuple((asset, *coins[asset]) for asset in sorted(coins)),
    )


def _static_book(value: object, capital: Decimal) -> tuple[VirtualStaticPosition, ...]:
    if type(value) is not tuple:
        raise TypeError("the static book is a native tuple")
    rows = tuple(_static_row(item) for item in cast("tuple[object, ...]", value))
    symbols = tuple(row.held.symbol for row in rows)
    if len(set(symbols)) != len(symbols):
        raise ValueError("a static position symbol repeats")
    _static_pools(capital, rows)
    return rows


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtualAccountConfig:
    """Explicit pending non-live construction data, never imported account history.

    ``static_positions`` is the optional static book (P4 PLAN:1141); empty keeps
    the flat genesis graph unchanged.
    """

    book: RiskBook
    starting_equity_usd: Decimal
    origin: VirtualSeedOrigin
    static_positions: tuple[VirtualStaticPosition, ...] = ()

    def __post_init__(self) -> None:
        _book(self.book)
        capital = _capital(self.starting_equity_usd)
        object.__setattr__(self, "starting_equity_usd", capital)
        object.__setattr__(self, "origin", _copy_origin(self.origin))
        object.__setattr__(self, "static_positions", _static_book(self.static_positions, capital))


def copy_virtual_account_config(original: VirtualAccountConfig) -> VirtualAccountConfig:
    """Check the original required fields before any constructor can repair them."""
    if type(original) is not VirtualAccountConfig:
        raise TypeError("an exact virtual account configuration is required")
    try:
        book, capital, origin, static = (
            original.book,
            original.starting_equity_usd,
            original.origin,
            original.static_positions,
        )
    except AttributeError as exc:
        raise ValueError("virtual configuration fields must be complete") from exc
    return VirtualAccountConfig(
        book=book, starting_equity_usd=capital, origin=origin, static_positions=static
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtualGenesis:
    """Detached flat scenario values; direct construction grants no ownership."""

    book: RiskBook
    starting_equity_usd: Decimal
    as_of_utc_ns: int
    account: AccountState
    paper_account: PaperAccount
    states: tuple[RiskState, ...]


def _account_state(
    capital: Decimal, rows: tuple[VirtualStaticPosition, ...], now: int
) -> AccountState:
    pools = _static_pools(capital, rows)
    return AccountState(
        as_of_utc_ns=now,
        venue_id=VenueId.BINANCE,
        durable=False,
        reconciled=True,
        pools=(
            PoolBalance(
                venue=ContractVenue.USD_M,
                asset=_GENESIS_POOL,
                wallet_balance=pools.wallet,
                margin_balance=pools.wallet,
                available_balance=pools.available,
            ),
            *(
                PoolBalance(
                    venue=ContractVenue.COIN_M,
                    asset=asset,
                    wallet_balance=amount,
                    margin_balance=amount,
                    available_balance=Decimal(0),
                )
                for asset, amount, _ in pools.coins
            ),
        ),
        positions=tuple(_held(row.held) for row in rows),
        working_entries=(),
        modes=AccountModes(one_way=True, single_asset_ok=True, trading_locked=False),
    )


def _paper_position(row: VirtualStaticPosition) -> PaperPosition:
    """Uncovered GR-1 row: no virtual settlement credit, the whole posted margin at risk."""
    held = row.held
    inverse = _inverse(held)
    margin = _EXACT.multiply(cast("Decimal", held.isolated_wallet), row.margin_usd_price)
    face = cast("Decimal", row.contract_size) if inverse else held.entry_price
    return PaperPosition(
        symbol=held.symbol,
        pool_id=held.margin_asset,
        side=held.direction,
        notional_usd=_EXACT.multiply(held.quantity, face),
        x_pos_usd=margin.copy_negate(),
        isolated_margin_usd=margin,
        s_star=cast("Decimal", held.stop_price),
        whole_cover=False,
        leverage=held.leverage,
        predicted_rate=row.predicted_funding_rate,
        last_rate=row.last_funding_rate,
        is_fast=False,
        inverse=inverse,
        liquidation_price=held.liquidation_price,
    )


def _paper_account(
    book: RiskBook,
    capital: Decimal,
    rows: tuple[VirtualStaticPosition, ...],
    sequence: int,
    now: int,
) -> PaperAccount:
    pools = _static_pools(capital, rows)
    return PaperAccount(
        book=book,
        venues=(
            PaperVenueAccount(
                venue=VenueId.BINANCE,
                pools=(
                    PaperPool(
                        pool_id=_GENESIS_POOL,
                        wallet_balance=pools.wallet,
                        margin_balance=pools.wallet,
                        usd_price=Decimal(1),
                        coin_collateral=False,
                    ),
                    *(
                        PaperPool(
                            pool_id=asset,
                            wallet_balance=amount,
                            margin_balance=amount,
                            usd_price=price,
                            coin_collateral=True,
                        )
                        for asset, amount, price in pools.coins
                    ),
                ),
                positions=tuple(_paper_position(row) for row in rows),
                pending_entries=(),
                day_start_equity_usd=capital,
                hwm_nav=Decimal(1),
                nav_units=capital,
                reference_capital_usd=capital,
                fast_realized_pnl_usd=Decimal(0),
                realized_day_pnl_usd=Decimal(0),
                total_hwm_nav=Decimal(1),
                daily_latch=False,
                fast_latch=False,
                drawdown_rest_until_ns=None,
            ),
        ),
        as_of_ns=now,
        facts_seq=sequence,
        registered_authorities={},
        total_latch=False,
        fast_latch_total=False,
    )


def build_flat_virtual_genesis(
    *, book: RiskBook, starting_equity_usd: Decimal, as_of_utc_ns: int
) -> VirtualGenesis:
    """Create two projections and two separate risk scopes from one flat scalar."""
    book, capital, now = _book(book), _capital(starting_equity_usd), _time(as_of_utc_ns)
    account = _account_state(capital, (), now)
    paper = _paper_account(book, capital, (), 0, now)
    states = tuple(
        RiskState.start(book=book, scope=scope, equity=capital, durable=False, now_ns=now)
        for scope in (RiskScope.aggregate(), RiskScope.of_venue(VenueId.BINANCE))
    )
    return VirtualGenesis(
        book=book,
        starting_equity_usd=capital,
        as_of_utc_ns=now,
        account=account,
        paper_account=paper,
        states=states,
    )


def _genesis_scalars(genesis: VirtualGenesis) -> tuple[RiskBook, Decimal, int]:
    """The three originals a flat genesis is built from; nothing else is read."""
    if type(genesis) is not VirtualGenesis:
        raise TypeError("an exact flat virtual genesis is required")
    try:
        book, capital, created = genesis.book, genesis.starting_equity_usd, genesis.as_of_utc_ns
    except AttributeError as exc:
        raise ValueError("virtual genesis fields must be complete") from exc
    return _book(book), _capital(capital), _time(created)


def _read_time(now_utc_ns: int, created: int) -> int:
    now = _time(now_utc_ns)
    if now < created:
        raise ValueError("a virtual read cannot precede its genesis")
    return now


def virtual_account_state(
    genesis: VirtualGenesis,
    static_positions: tuple[VirtualStaticPosition, ...],
    now_utc_ns: int,
) -> AccountState:
    """The ephemeral account at a caller's read time (DECISION D3: its own truth).

    It is current and reconciled because nothing else holds it. Reservations are
    not working orders: R9 reads them from the stored ledger, never from here.
    An empty static book at the genesis time returns the genesis account exactly.
    """
    _, capital, created = _genesis_scalars(genesis)
    rows = _static_book(static_positions, capital)
    return _account_state(capital, rows, _read_time(now_utc_ns, created))


def paper_account_of(
    genesis: VirtualGenesis,
    static_positions: tuple[VirtualStaticPosition, ...],
    ledger: ReservationLedger,
    now_utc_ns: int,
) -> PaperAccount:
    """The GR-1 PaperAccount of the current virtual state (P4 PLAN:1653, 1766).

    ``facts_seq`` is the ledger revision, so facts name the ledger they cover.
    Undispatched reservations stay in R9's reserved terms, as they stay outside
    the live guard's facts; counting them here as well would charge them twice.
    A dispatched reservation needs a virtual order projection (instrument face,
    mark, leverage, funding) that P5/P13 own, so it is refused: the guard then
    closes entries, the same answer ``blocks_new_increases`` already requires.
    """
    book, capital, created = _genesis_scalars(genesis)
    rows = _static_book(static_positions, capital)
    now = _read_time(now_utc_ns, created)
    if type(ledger) is not ReservationLedger or ledger.book is not book:
        raise TypeError("the paper account reads its own book's exact ledger")
    if any(view.dispatched for view in reservation_views(ledger).views):
        raise ValueError("a dispatched reservation has no Phase 4 virtual order projection")
    return _paper_account(book, capital, rows, ledger.revision, now)


_FLAT_MODELS = (
    AccountState,
    AccountModes,
    PoolBalance,
    HeldPosition,
    RiskState,
    NavLedger,
    DayLedger,
    WorkingLimits,
    Rational,
    EquityPoint,
)
_REPEATED_TUPLE_ARITY = 2


def _tuple_type(value: object, arguments: tuple[object, ...]) -> bool:
    if type(value) is not tuple:
        return False
    if len(arguments) == _REPEATED_TUPLE_ARITY and arguments[1] is Ellipsis:
        return all(_native_type(item, arguments[0]) for item in value)
    return len(value) == len(arguments) and all(
        _native_type(item, expected) for item, expected in zip(value, arguments, strict=True)
    )


def _native_type(value: object, annotation: object) -> bool:
    origin, arguments = get_origin(annotation), get_args(annotation)
    if origin is Annotated:
        return _native_type(value, arguments[0])
    if origin in (Union, UnionType):
        return any(_native_type(value, item) for item in arguments)
    if origin is Literal:
        return any(type(value) is type(item) and value == item for item in arguments)
    if origin is tuple:
        return _tuple_type(value, arguments)
    if origin in (dict, Mapping):
        return (
            isinstance(value, Mapping)
            and type(value) in (dict, MappingProxyType)
            and all(
                _native_type(key, arguments[0]) and _native_type(item, arguments[1])
                for key, item in value.items()
            )
        )
    return isinstance(annotation, type) and type(value) is annotation


def _model_values(value: BaseModel) -> tuple[object, ...]:
    if type(value) not in _FLAT_MODELS:
        raise TypeError("unsupported model in a flat virtual original")
    raw = vars(value)
    if (
        set(raw) != set(type(value).model_fields)
        or any(type(key) is not str for key in raw)
        or value.__pydantic_extra__ is not None
        or value.__pydantic_private__ is not None
    ):
        raise ValueError("virtual original model fields must be complete and exact")
    for name, item in raw.items():
        if not _native_type(item, type(value).model_fields[name].annotation):
            raise TypeError("virtual original model scalar and container types must be exact")
    return tuple(raw.values())


def _record_values(value: object) -> tuple[object, ...]:
    if (
        not is_dataclass(value)
        or isinstance(value, type)
        or type(value)
        not in (VirtualGenesis, RiskScope, PaperAccount, PaperVenueAccount, PaperPool)
    ):
        raise TypeError("unsupported record in a flat virtual original")
    try:
        items = tuple((getattr(value, field.name), field.type) for field in fields(value))
    except AttributeError as exc:
        raise ValueError("virtual original record fields must be complete") from exc
    for item, annotation in items:
        if not _native_type(item, annotation):
            raise TypeError("virtual original record scalar and container types must be exact")
    return tuple(item for item, _ in items)


def _complete_graph(value: object) -> None:
    """Reject erased fields and wrong container shapes before reconstruction."""
    if isinstance(value, BaseModel):
        items = _model_values(value)
    elif is_dataclass(value) and not isinstance(value, type):
        items = _record_values(value)
    elif isinstance(value, Mapping):
        if type(value) not in (dict, MappingProxyType):
            raise TypeError("virtual original mappings require their native containers")
        items = tuple(item for pair in value.items() for item in pair)
    elif type(value) is tuple:
        items = value
    else:
        if type(value) is Decimal and not value.is_finite():
            raise ValueError("virtual original numbers must be finite")
        if (
            value is not None
            and type(value) not in (int, str, bool, Decimal)
            and not isinstance(value, Enum)
        ):
            raise TypeError("unsupported native field in a flat virtual original")
        return
    for item in items:
        _complete_graph(item)


def _same_graph(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, BaseModel) and isinstance(right, BaseModel):
        return _same_graph(vars(left), vars(right))
    if is_dataclass(left) and not isinstance(left, type):
        return all(
            _same_graph(getattr(left, field.name), getattr(right, field.name))
            for field in fields(left)
        )
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        return {(type(key), key) for key in left} == {(type(key), key) for key in right} and all(
            _same_graph(value, right[key]) for key, value in left.items()
        )
    if type(left) is tuple and type(right) is tuple:
        return len(left) == len(right) and all(
            _same_graph(first, second) for first, second in zip(left, right, strict=True)
        )
    return bool(left == right)


def copy_virtual_genesis(original: VirtualGenesis) -> VirtualGenesis:
    """Detach a complete, exact flat original without accepting donor history."""
    if type(original) is not VirtualGenesis:
        raise TypeError("an exact flat virtual genesis is required")
    _complete_graph(original)
    copied = build_flat_virtual_genesis(
        book=original.book,
        starting_equity_usd=original.starting_equity_usd,
        as_of_utc_ns=original.as_of_utc_ns,
    )
    if not _same_graph(original, copied):
        raise ValueError("a flat virtual original cannot require coercion or graph repair")
    return copied
