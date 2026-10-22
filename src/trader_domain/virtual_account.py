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

from trader_domain.contract_family import ContractVenue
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
from trader_domain.venues import VenueId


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


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtualAccountConfig:
    """Explicit pending non-live construction data, never imported account history."""

    book: RiskBook
    starting_equity_usd: Decimal
    origin: VirtualSeedOrigin

    def __post_init__(self) -> None:
        _book(self.book)
        object.__setattr__(self, "starting_equity_usd", _capital(self.starting_equity_usd))
        object.__setattr__(self, "origin", _copy_origin(self.origin))


def copy_virtual_account_config(original: VirtualAccountConfig) -> VirtualAccountConfig:
    """Check the original required fields before any constructor can repair them."""
    if type(original) is not VirtualAccountConfig:
        raise TypeError("an exact virtual account configuration is required")
    try:
        book, capital, origin = original.book, original.starting_equity_usd, original.origin
    except AttributeError as exc:
        raise ValueError("virtual configuration fields must be complete") from exc
    return VirtualAccountConfig(book=book, starting_equity_usd=capital, origin=origin)


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtualGenesis:
    """Detached flat scenario values; direct construction grants no ownership."""

    book: RiskBook
    starting_equity_usd: Decimal
    as_of_utc_ns: int
    account: AccountState
    paper_account: PaperAccount
    states: tuple[RiskState, ...]


def build_flat_virtual_genesis(
    *, book: RiskBook, starting_equity_usd: Decimal, as_of_utc_ns: int
) -> VirtualGenesis:
    """Create two projections and two separate risk scopes from one flat scalar."""
    book, capital, now = _book(book), _capital(starting_equity_usd), _time(as_of_utc_ns)
    account = AccountState(
        as_of_utc_ns=now,
        venue_id=VenueId.BINANCE,
        durable=False,
        reconciled=True,
        pools=(
            PoolBalance(
                venue=ContractVenue.USD_M,
                asset="USDT",
                wallet_balance=capital,
                margin_balance=capital,
                available_balance=capital,
            ),
        ),
        positions=(),
        working_entries=(),
        modes=AccountModes(one_way=True, single_asset_ok=True, trading_locked=False),
    )
    paper = PaperAccount(
        book=book,
        venues=(
            PaperVenueAccount(
                venue=VenueId.BINANCE,
                pools=(
                    PaperPool(
                        pool_id="USDT",
                        wallet_balance=capital,
                        margin_balance=capital,
                        usd_price=Decimal(1),
                        coin_collateral=False,
                    ),
                ),
                positions=(),
                pending_entries=(),
                day_start_equity_usd=capital,
                hwm_nav=Decimal(1),
                nav_units=capital,
                reference_capital_usd=capital,
                fast_realized_pnl_usd=Decimal(0),
                daily_latch=False,
                fast_latch=False,
                drawdown_rest_until_ns=None,
            ),
        ),
        as_of_ns=now,
        facts_seq=0,
        registered_authorities={},
        total_latch=False,
        fast_latch_total=False,
    )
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


_FLAT_MODELS = (
    AccountState,
    AccountModes,
    PoolBalance,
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
