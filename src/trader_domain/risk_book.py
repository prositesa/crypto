"""Book metrics and cap headroom of the risk engine: the exposures of a book, its equity, its
metrics per scope and the room each book cap leaves for a candidate (L0).

Owner document: master-prompt M§25 and M§43 (exposure, open risk, correlation and clusters; one
    underlying is one position); RISK_PORTFOLIO.md RK-40 (equity for sizing), RK-L03 to RK-L08
    (the book caps), RK-S4b (the count rule), RK-61 and RK-62 (clusters and sectors) and section 7
    (the portfolio metrics); GLOSSARY.md 0.5 (money is Decimal); the Phase 4 plan of 2026-10-15
    (task R7, decisions D-05, D-09 and D-21; amendment 2: perpetual and quarterly legs count GROSS
    against the underlying cap; P4 AMENDMENT 5: metrics are pure functions over a set of venues
    with a scope filter, per venue and summed per ``CoinKey``); the multi-venue plan of 2026-10-16
    (.cache/mv-design/PLAN.md section 4.4: rule MV-0 for a stale venue).
Filled in: Phase 4 (AR-P-04), task R7.

What is here (the plan's words, then the decisions taken here; each only tightens or is neutral):

* ``RiskScope``: VENUE(v) or AGGREGATE (P4 AMENDMENT 5). Every function that reads equity or the
  book takes one explicitly; nothing is module state.
* ``Exposure``, one row per POSITION, WORKING_ENTRY, RESERVATION, COLLATERAL or CANDIDATE: its
  venue, instrument, side, underlying coin (``CoinKey``), cluster, family, sectors, margin asset,
  and in USD its signed notional, its signed price exposure (``delta``), its risk ``r_i x E`` (the
  loss at the stop with the exit fee), its stress loss ``W_i`` and its margin. ``book_exposures``
  builds every row of every venue of a ``RiskInputs``; ``book_metrics`` keeps the rows of one
  scope and sums them (``BookMetrics``); ``cap_headroom`` gives, per cap, the largest quantity of a
  candidate the cap still allows and the cap's code.
* Equity: ``equity_for_sizing`` is ``E_size``, the sum over the scope's pools of ``min(wallet,
  margin balance)`` in USD; USDT, USDC, USD1 and U count 1:1 (``STABLE_USD_ASSETS``, a stated
  assumption, as is a USDT or USDC quote valued 1:1); a coin pool is valued at the hub's index of
  the coin (``coin_prices``); a missing or stale index is ``RISK.CALC_FAILURE``. ``equity_marked``
  is ``E_mark``, the sum of the margin balances (unrealised PnL included) valued the same way.
  ``base_equity`` is ``min(E, the controlled cap)`` for a CONTROLLED LIVE book.
* ``position_count`` (RK-S4b): distinct instruments with a position, a working or UNKNOWN entry, or
  a reservation.

Rules (plan task R7):

* COIN-M collateral: the coin delta ``W + sum(side x N x CS / EP)`` over the coin pool's wallet and
  the COIN-M positions margined in it, valued in USD at the index, is one COLLATERAL row. It counts
  as LONG exposure (SHORT when the delta is negative) in net, underlying, cluster, CVaR and stress,
  and in ``E_mark`` (through the pool's value at the index). Because the delta already holds the
  price exposure of those positions (the USD value of such an account is ``index x delta`` plus a
  constant), a COIN-M POSITION carries its notional (gross, position and underlying caps) but no
  ``delta`` of its own; a COIN-M entry, reservation or candidate carries the delta it would add,
  ``side x N x CS x index / price``. Decision: every pool whose asset is not a stable USD asset is
  such a holding (a coin left in a USD-M wallet is a long position in that coin too).
* A position with no known stop counts ``r_i = |N| x s_i / E``: its risk is ``|N| x s_i`` with
  ``s_i`` the stress move of its coin and side (``BookTerms.stress_moves``, task R5). Decision: a
  stop that does not lie on the loss side of the reference price (the mark has crossed it, or it
  locks a profit beyond the mark) is treated as no known stop, because the stop no longer bounds
  the loss from here; collateral has no stop and counts ``|delta| x s``.
* No hedge credit anywhere: risk, stress and the underlying's notional are sums of absolute values;
  only ``net`` (and the CVaR exposures) are signed, by definition.
* BTCUSDT, BTCUSDC, BTCUSDT_261225, BTCUSD_PERP and BTCUSD_261225 are one underlying bucket: the
  bucket is the ``CoinKey`` of the base asset, on every venue.
* Sectors come from ``underlyingSubType`` (every label other than "Crypto"); for TradFi from
  ``underlyingType``. A symbol without a label has no sector (the sector cap does not bound it; the
  cluster and open-risk caps still do).

Decisions on what the plan leaves open:

* The reference price of a row: the mark for a position, the order price for a working entry, the
  entry price for a reservation and a candidate. A row's loss at the stop adds the exit fee at the
  taker rate (a rebate counts as zero); the stop slippage is the candidate's (``unit_loss``, task
  R4's loss per unit) and is not re-estimated for rows already in the book.
* A working entry and a reservation are the same exposure when the reservation is dispatched and
  both carry the same trade on the same instrument: the larger of the two is counted, once. Every
  other reservation counts until the ledger releases it (task R11 expires them); an unmatched
  working entry (a manual or foreign order) counts on its own.
* What is not known is counted on the large side: a working entry or a reservation has no known
  margin type, so its stress is ``|N| x s_i`` (CROSSED); an unmatched working entry has no known
  leverage, so its margin is its notional (leverage 1).
* Scope (P4 AMENDMENT 5, rule MV-0): ``book_metrics`` keeps the rows of the venues the scope
  covers. ``equity_for_sizing`` over VENUE(v) needs v's account fresh (reconciled and no older than
  ``recon.account_max_age_ms``), else ``CALC_FAILURE``; over AGGREGATE a stale or missing venue
  contributes 0 while its exposures still count in full. ``equity_marked`` over AGGREGATE keeps a
  stale venue at its last reconciled balances and names it (``MarkedEquity.estimated``): the risk
  state (task R8) decides what an estimate may trigger.
* ``E_mark`` carries no flow adjustment: a deposit or a withdrawal changes the units of the NAV
  ledger, never NAV, drawdown or R (task R8, P4 AMENDMENT 5).
* ``base_equity``: the controlled cap is ``risk.limits.controlled_live_capital_fraction`` times the
  reference capital of the LIVE book (the equity at GO LIVE plus deposits minus withdrawals, P4
  AMENDMENT 4); a LIVE book with an unknown stage or reference is ``CALC_FAILURE``.
* CVaR is not one of the caps here: task R5's ``max_add_under_cvar`` takes
  ``BookMetrics.cvar_exposures``. The LOT and MARKET_LOT maxima, the bracket cap and the stage
  allocation are task R9's.

Numbers: exact rationals inside; a USD amount leaves as a Decimal at ``MONEY_QUANTUM``, a loss, a
stress loss, a margin and a notional rounded AWAY from zero, an equity rounded DOWN; a fraction is
rounded UP to ``RATIO_QUANTUM``. A failure is ``BookError`` with its code (``RISK.CALC_FAILURE`` or
``RISK.STATS_UNAVAILABLE``); nothing returns a default. No I/O, no clock read, no float.
"""

import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, DivisionByZero, Inexact, InvalidOperation
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    CoinMatch,
    HeldPosition,
    InstrumentRiskSpec,
    LiveCapitalAllocation,
    NativeAccountState,
    NativeWorkingEntry,
    PaperPoolBalance,
    PaperWorkingEntry,
    PoolBalance,
    ReservationView,
    RiskInputs,
    pool_fraction,
    working_price,
)
from trader_domain.risk_intent import LiveStage, OrderKind, RiskBook
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_money import MONEY_QUANTUM, assumed_price, cost_to_open, opening_cost
from trader_domain.risk_scope import ScopeKind as ScopeKind  # noqa: PLC0414
from trader_domain.risk_stats import RATIO_QUANTUM, StressPosition, position_stress_loss
from trader_domain.venues import (
    CoinKey,
    InstrumentKey,
    MarginModel,
    VenueId,
    coin_key,
    venue_of,
)

# ---------------------------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------------------------

STABLE_USD_ASSETS: Final = frozenset({"USDT", "USDC", "USD1", "U"})
"""The margin assets counted 1:1 in USD (plan task R7: "a stated assumption")."""
USD_QUOTES: Final = STABLE_USD_ASSETS | {"USD"}
"""The quote assets whose index prices a coin in USD (a COIN-M contract is quoted in USD)."""
CRYPTO_SECTOR_LABEL: Final = "Crypto"
"""The ``underlyingSubType`` label that names no sector (plan task R7)."""
POOL_AVAILABLE_KEY: Final = "pool.available_balance"
"""The name of the pool-availability row of ``cap_headroom`` (it is the exchange's number, not a
limit key)."""

_EXACT: Final = Context(
    prec=400, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, DivisionByZero, Inexact]
)
"""Products of a whole count and a quantum (traps ``Inexact``: such a product is exact)."""
_ZERO: Final = Fraction(0)
_SIGNS: Final = MappingProxyType({PositionDirection.LONG: 1, PositionDirection.SHORT: -1})
_LIMIT: Final = "risk.limits."
_COST_ROWS: Final = frozenset({MarginModel.BINANCE_USDM, MarginModel.BINANCE_COINM})
"""The margin models with a cost-to-open row (task R4's ``cost_to_open``)."""
_MODELED_POOL_ROWS: Final = frozenset({MarginModel.BYBIT_LINEAR, MarginModel.OKX_SWAP})
"""The existing notional-plus-fee model budgets, not official cash rows (multi-venue plan 4.4)."""


# ---------------------------------------------------------------------------------------------
# Errors, checks and roundings
# ---------------------------------------------------------------------------------------------


class BookError(ValueError):
    """A book metric that cannot be formed: ``code`` is ``RISK.CALC_FAILURE`` (a missing, stale or
    impossible input) or ``RISK.STATS_UNAVAILABLE`` (a coin without its statistics)."""

    def __init__(self, code: RiskCode, message: str) -> None:
        """Keep ``code`` for the caller, which turns it into a refusal."""
        super().__init__(f"{code.value}: {message}")
        self.code = code


def _failure(message: str) -> BookError:
    return BookError(RiskCode.CALC_FAILURE, message)


def _unavailable(message: str) -> BookError:
    return BookError(RiskCode.STATS_UNAVAILABLE, message)


def _decimal(value: object, what: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise _failure(f"{what} must be a finite Decimal")
    return value


def _not_negative(value: object, what: str) -> Decimal:
    number = _decimal(value, what)
    if number < 0:
        raise _failure(f"{what} must not be negative")
    return number


def _positive(value: object, what: str) -> Decimal:
    number = _decimal(value, what)
    if number <= 0:
        raise _failure(f"{what} must be above zero")
    return number


def _whole(value: object, minimum: int, what: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise _failure(f"{what} is an integer of at least {minimum}")
    return value


def _sign(side: object) -> int:
    if not isinstance(side, PositionDirection) or side not in _SIGNS:
        raise _failure("a side is LONG or SHORT")
    return _SIGNS[side]


def _grid(count: int, quantum: Decimal) -> Decimal:
    return _EXACT.add(_EXACT.multiply(Decimal(count), quantum), Decimal(0))


def _away(value: Fraction) -> Decimal:
    """``value`` at ``MONEY_QUANTUM``, rounded away from zero (a size, a loss, a margin)."""
    steps = value / Fraction(MONEY_QUANTUM)
    return _grid(math.ceil(steps) if value >= 0 else math.floor(steps), MONEY_QUANTUM)


def _down(value: Fraction) -> Decimal:
    """``value`` at ``MONEY_QUANTUM``, rounded down (an equity, an available balance)."""
    return _grid(math.floor(value / Fraction(MONEY_QUANTUM)), MONEY_QUANTUM)


def _ratio_up(value: Fraction) -> Decimal:
    """A fraction at ``RATIO_QUANTUM``, rounded up (a share of a limit is never understated)."""
    return _grid(math.ceil(value / Fraction(RATIO_QUANTUM)), RATIO_QUANTUM)


# ---------------------------------------------------------------------------------------------
# The scope
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RiskScope:
    """VENUE(v): one venue's account and book; AGGREGATE: every venue together (P4 AMENDMENT 5).

    Build it with ``of_venue`` or ``aggregate``.

    Raises (on construction):
        TypeError: a kind or venue of the wrong type.
        ValueError: VENUE without a venue, or AGGREGATE with one.
    """

    kind: ScopeKind
    venue: VenueId | None

    def __post_init__(self) -> None:
        """Refuse a scope whose venue does not match its kind."""
        if not isinstance(self.kind, ScopeKind):
            raise TypeError("a scope kind is a ScopeKind")
        if self.venue is not None and not isinstance(self.venue, VenueId):
            raise TypeError("a scope venue is a VenueId")
        if (self.kind is ScopeKind.VENUE) != (self.venue is not None):
            raise ValueError("a VENUE scope names one venue and AGGREGATE names none")

    @classmethod
    def of_venue(cls, venue: VenueId) -> "RiskScope":
        """The scope of ``venue`` alone."""
        return cls(ScopeKind.VENUE, venue)

    @classmethod
    def aggregate(cls) -> "RiskScope":
        """The scope of every venue together."""
        return cls(ScopeKind.AGGREGATE, None)

    @property
    def venues(self) -> tuple[VenueId, ...]:
        """The venues the scope covers, in ``VenueId`` order."""
        return tuple(VenueId) if self.venue is None else (self.venue,)

    def covers(self, venue: VenueId) -> bool:
        """True when ``venue`` belongs to the scope."""
        return self.venue is None or venue is self.venue


# ---------------------------------------------------------------------------------------------
# Prices and equity
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CoinPrice:
    """The USD index of a coin and the moment it was read (the hub's mark sample)."""

    coin: str
    index_price: Decimal
    as_of_utc_ns: int


def _instrument_identity(inputs: RiskInputs, spec: InstrumentRiskSpec) -> tuple[str, Decimal]:
    if not inputs.coin_mappings:
        # Preserve the original standalone R7 API; entry gates require a map.
        return _coin_of(spec.base_asset), Decimal(1)
    mapping = inputs.coin_mapping(spec.key)
    if (
        mapping is None
        or mapping.match is not CoinMatch.MATCHED
        or mapping.coin is None
        or mapping.reference_symbol is None
        or mapping.multiplier not in {Decimal(10**power) for power in range(7)}
    ):
        raise _failure(f"no confirmed coin identity for {spec.key}")
    multiplier = mapping.multiplier
    if multiplier is None:
        raise _failure(f"no confirmed unit multiplier for {spec.key}")
    if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE and multiplier != 1:
        raise _failure("inverse settlement has no confirmed margin-coin unit translation")
    return _coin_of(mapping.coin), multiplier


def instrument_coin(inputs: RiskInputs, spec: InstrumentRiskSpec) -> str:
    """Resolve a consumed instrument's confirmed CoinKey without changing native units.

    A present mapping set never falls back to a raw base-asset name. Empty maps
    retain the standalone book API; they cannot pass the entry mapping gates.
    """
    return _instrument_identity(inputs, spec)[0]


def _coin_price_rows(inputs: RiskInputs) -> Mapping[str, tuple[CoinPrice, InstrumentKey]]:
    """The USD index of every coin the inputs can price: the ``index_price`` of the mark sample of
    each confirmed instrument, divided by its original price-unit multiplier, whose quote is USD
    or a stable USD asset. Unconfirmed unused sources are ignored; a demanded asset still needs
    its own canonical price. The freshest sample wins, then the lower per-coin price."""
    found: dict[str, tuple[CoinPrice, InstrumentKey]] = {}
    for market in inputs.markets:
        spec = inputs.instrument(market.key)
        if spec is None or market.mark is None or spec.quote_asset not in USD_QUOTES:
            continue
        try:
            coin, multiplier = _instrument_identity(inputs, spec)
        except BookError:
            continue
        index = market.mark.index_price.scaleb(-multiplier.adjusted(), context=_EXACT)
        price = CoinPrice(coin, index, market.mark.as_of_utc_ns)
        selected = found.get(price.coin)
        held = None if selected is None else selected[0]
        if (
            held is None
            or price.as_of_utc_ns > held.as_of_utc_ns
            or (price.as_of_utc_ns == held.as_of_utc_ns and price.index_price < held.index_price)
        ):
            found[price.coin] = (price, spec.key)
    return MappingProxyType(dict(sorted(found.items())))


def coin_prices(inputs: RiskInputs) -> Mapping[str, CoinPrice]:
    """Selected canonical per-coin prices, retaining original mark timestamps."""
    return MappingProxyType({coin: row[0] for coin, row in _coin_price_rows(inputs).items()})


def coin_price_sources(inputs: RiskInputs) -> Mapping[str, InstrumentKey]:
    """Exact sources selected by coin_prices; reading does not refresh their maps."""
    return MappingProxyType({coin: row[1] for coin, row in _coin_price_rows(inputs).items()})


@dataclass(frozen=True, slots=True, kw_only=True)
class BookTerms:
    """What the book metrics read besides the ``RiskInputs``.

    ``max_account_age_ns`` is ``recon.account_max_age_ms`` and ``max_price_age_ns`` the age a mark
    or an index may have (the composition root passes the configured values). ``stress_moves`` is
    the stress move of each coin and side (task R5's ``stress_move``), ``clusters`` the clusters of
    the book's coins (task R5's ``clusters``; a coin of none is not known).

    Raises (on construction):
        BookError: CALC_FAILURE for a negative age, a stress move that is not a finite Decimal of
            at least zero, or a coin in two clusters.
    """

    max_account_age_ns: int
    max_price_age_ns: int
    stress_moves: Mapping[tuple[str, PositionDirection], Decimal]
    clusters: tuple[tuple[str, ...], ...]

    def __post_init__(self) -> None:
        """Check the ages, the moves and the clusters."""
        _whole(self.max_account_age_ns, 0, "the account age")
        _whole(self.max_price_age_ns, 0, "the price age")
        for (coin, side), move in self.stress_moves.items():
            _sign(side)
            _not_negative(move, f"the stress move of {coin}")
        members = [coin for cluster in self.clusters for coin in cluster]
        if len(members) != len(set(members)) or any(not cluster for cluster in self.clusters):
            raise _failure("every coin is in one cluster at most, and no cluster is empty")
        object.__setattr__(self, "stress_moves", MappingProxyType(dict(self.stress_moves)))

    def stress_move(self, coin: str, side: PositionDirection) -> Decimal:
        """The stress move of ``coin`` on ``side``.

        Raises:
            BookError: STATS_UNAVAILABLE when the terms hold none.
        """
        move = self.stress_moves.get((coin, side))
        if move is None:
            raise _unavailable(f"no stress move for {coin} {side.value}")
        return move

    def cluster_of(self, coin: str) -> str:
        """The label of ``coin``'s cluster: its first coin (clusters are sorted, task R5).

        Raises:
            BookError: STATS_UNAVAILABLE for a coin of no cluster.
        """
        for cluster in self.clusters:
            if coin in cluster:
                return min(cluster)
        raise _unavailable(f"no cluster holds {coin}")


def _fresh_account(account: NativeAccountState, now_utc_ns: int, max_age_ns: int) -> bool:
    """Reconciled and no older than ``max_age_ns`` (a snapshot from the future is not fresh)."""
    return account.reconciled and 0 <= now_utc_ns - account.as_of_utc_ns <= max_age_ns


def _coin_price(inputs: RiskInputs, asset: str, terms: BookTerms) -> Fraction:
    """The fresh USD index of ``asset``.

    Raises:
        BookError: CALC_FAILURE when the inputs hold no fresh index of the coin.
    """
    price = coin_prices(inputs).get(asset)
    if price is None:
        raise _failure(f"no index prices the coin {asset}")
    age = inputs.now_utc_ns - price.as_of_utc_ns
    if not 0 <= age <= terms.max_price_age_ns:
        raise _failure(f"the index of {asset} is stale")
    return Fraction(price.index_price)


def _asset_usd(
    inputs: RiskInputs, asset: str, amount: Decimal, terms: BookTerms, *, venue: ContractVenue
) -> Fraction:
    """``amount`` of ``asset`` in USD: 1:1 for a stable USD asset, else at the coin's index."""
    value = Fraction(_decimal(amount, f"an amount of {asset}"))
    account = inputs.account(VenueId.KRAKEN)
    if (
        asset == "USD"
        and venue_of(venue) is VenueId.KRAKEN
        and account is not None
        and account.settlement_pool is not None
    ):
        # Native USD venue units only. KR12 converts this account separately at AGGREGATE.
        return value
    if asset in STABLE_USD_ASSETS:
        return value
    return value * _coin_price(inputs, asset, terms)


def _scope_accounts(
    inputs: RiskInputs, scope: RiskScope, terms: BookTerms
) -> tuple[list[NativeAccountState], list[NativeAccountState]]:
    """The fresh and the stale accounts of the scope; a VENUE scope needs its account fresh.

    Raises:
        BookError: CALC_FAILURE for a VENUE scope whose account is missing or stale.
    """
    fresh: list[NativeAccountState] = []
    stale: list[NativeAccountState] = []
    for venue in scope.venues:
        account = inputs.account(venue)
        if account is not None and _fresh_account(
            account, inputs.now_utc_ns, terms.max_account_age_ns
        ):
            fresh.append(account)
        elif scope.kind is ScopeKind.VENUE:
            raise _failure(f"the account of {venue.value} is missing or stale")
        elif account is not None:
            stale.append(account)
    return fresh, stale


def _paper_pool_usd(
    inputs: RiskInputs, pool: PaperPoolBalance, amount: Fraction, terms: BookTerms
) -> Fraction:
    if inputs.book is not RiskBook.PAPER or inputs.native_paper is None:
        raise _failure("native PAPER pool requires its complete same-cut source")
    if pool.asset in STABLE_USD_ASSETS:
        return amount
    return amount * _coin_price(inputs, pool.asset, terms)


def _pools_usd(
    inputs: RiskInputs,
    accounts: Iterable[NativeAccountState],
    terms: BookTerms,
    amount_of: Callable[[PoolBalance], Decimal],
) -> Fraction:
    """The sum of ``amount_of(pool)`` in USD over the pools of ``accounts``, each rounded down."""
    total = _ZERO
    for account in accounts:
        for pool in account.pools:
            if isinstance(pool, PaperPoolBalance):
                if amount_of is _sizing_amount:
                    amount = min(
                        pool_fraction(pool, "wallet_balance"), pool_fraction(pool, "margin_balance")
                    )
                elif amount_of is _marked_amount:
                    amount = pool_fraction(pool, "margin_balance")
                else:
                    raise _failure("unknown native PAPER pool projection")
                total += Fraction(_down(_paper_pool_usd(inputs, pool, amount, terms)))
            else:
                if not isinstance(pool, PoolBalance):
                    raise _failure("unknown native pool type")
                total += Fraction(
                    _down(_asset_usd(inputs, pool.asset, amount_of(pool), terms, venue=pool.venue))
                )
    return total


def _sizing_amount(pool: PoolBalance) -> Decimal:
    return min(pool.wallet_balance, pool.margin_balance)


def _marked_amount(pool: PoolBalance) -> Decimal:
    return pool.margin_balance


def equity_for_sizing(inputs: RiskInputs, scope: RiskScope, terms: BookTerms) -> Decimal:
    """``E_size``: the sum over the scope's pools of ``min(wallet, margin balance)`` in USD (plan
    task R7, RK-40: unrealised profit never raises the size, an unrealised loss lowers it).

    A stable USD asset counts 1:1, a coin pool at the coin's fresh index, each pool rounded down.
    Over AGGREGATE a stale or missing venue contributes 0 (rule MV-0).

    Raises:
        BookError: CALC_FAILURE for a VENUE scope whose account is missing or stale, or a coin
            pool without a fresh index.
    """
    fresh, _ = _scope_accounts(inputs, scope, terms)
    return _down(_pools_usd(inputs, fresh, terms, _sizing_amount))


@dataclass(frozen=True, slots=True)
class MarkedEquity:
    """``E_mark`` in USD and the venues whose part is an estimate (a stale account kept at its last
    reconciled balances, AGGREGATE only)."""

    value: Decimal
    estimated: tuple[VenueId, ...]


def equity_marked(inputs: RiskInputs, scope: RiskScope, terms: BookTerms) -> MarkedEquity:
    """``E_mark``: the sum of the scope's margin balances (unrealised PnL included) in USD, a coin
    pool at its fresh index, each pool rounded down; the COIN-M collateral counts through its
    pool. No flow is subtracted (the NAV ledger of task R8 absorbs flows).

    Raises:
        BookError: as ``equity_for_sizing``.
    """
    fresh, stale = _scope_accounts(inputs, scope, terms)
    value = _pools_usd(inputs, [*fresh, *stale], terms, _marked_amount)
    return MarkedEquity(_down(value), tuple(account.venue_id for account in stale))


def base_equity(
    equity: Decimal,
    *,
    book: RiskBook,
    stage: LiveStage | None,
    limits: RiskLimitSet,
    reference_capital: Decimal | None,
    allocation: LiveCapitalAllocation | None = None,
) -> Decimal:
    """``E_base``: ``min(E, controlled_live_capital_fraction x reference capital)`` for a CONTROLLED
    LIVE book, ``E`` otherwise (plan task R7, section 5: "used only after M§77").

    Raises:
        BookError: CALC_FAILURE for a LIVE book whose stage is unknown, a CONTROLLED book without a
            positive reference capital, or an equity that is not a finite Decimal.
    """
    value = _decimal(equity, "the equity")
    if book is not RiskBook.LIVE:
        return value
    if allocation is not None:
        if allocation.mode == "SMALL":
            return (
                value
                if allocation.ai_share is None
                else _down(Fraction(value) * Fraction(allocation.ai_share))
            )
        reference = _positive(reference_capital, "the reference capital")
        share = (
            allocation.rung
            if allocation.ai_share is None
            else min(allocation.rung, allocation.ai_share)
        )
        return min(value, _down(Fraction(reference) * Fraction(share)))
    if stage is None:
        raise _failure("a LIVE book has a known stage")
    if stage is LiveStage.FULL:
        return value
    reference = _positive(reference_capital, "the reference capital")
    cap = Fraction(limits.controlled_live_capital_fraction) * Fraction(reference)
    return min(value, _down(cap))


# ---------------------------------------------------------------------------------------------
# Exposures
# ---------------------------------------------------------------------------------------------


class ExposureKind(StrEnum):
    """What a row of the book is (plan task R7)."""

    POSITION = "POSITION"
    WORKING_ENTRY = "WORKING_ENTRY"
    RESERVATION = "RESERVATION"
    COLLATERAL = "COLLATERAL"
    CANDIDATE = "CANDIDATE"


_COUNTED_KINDS: Final = frozenset(
    {ExposureKind.POSITION, ExposureKind.WORKING_ENTRY, ExposureKind.RESERVATION}
)
"""The rows of the count rule RK-S4b (and of gross, open, family and sector risk with the
candidate)."""
_KIND_ORDER: Final = MappingProxyType({kind: index for index, kind in enumerate(ExposureKind)})
_VENUE_ORDER: Final = MappingProxyType({venue: index for index, venue in enumerate(VenueId)})


@dataclass(frozen=True, slots=True, kw_only=True)
class Exposure:
    """One row of a book (plan task R7), every amount in USD.

    ``segment`` and ``symbol`` name the instrument (``symbol`` None only for COLLATERAL, whose
    segment is the pool's). ``notional`` is the signed size (long above zero; COLLATERAL: the
    signed coin delta in USD), ``delta`` the signed price exposure (equal to ``notional`` for a
    linear contract, 0 for a COIN-M position whose exposure the COLLATERAL row holds), ``risk``
    the loss at the stop with the exit fee (``|N| x s`` without a known stop), ``stress`` the
    stress loss ``W_i`` and ``margin`` the margin posted or reserved. ``underlying`` is the coin,
    ``cluster`` the label of its cluster, ``family`` None only for COLLATERAL.

    Raises (on construction):
        BookError: CALC_FAILURE for a row that breaks these rules.
    """

    kind: ExposureKind
    venue: VenueId
    segment: ContractVenue
    symbol: str | None
    side: PositionDirection
    underlying: CoinKey
    cluster: CoinKey
    family: ContractFamily | None
    sectors: tuple[str, ...]
    margin_asset: str
    notional: Decimal
    delta: Decimal
    risk: Decimal
    stress: Decimal
    margin: Decimal

    def __post_init__(self) -> None:
        """Refuse a row that is not consistent."""
        kind: object = self.kind
        venue: object = self.venue
        segment: object = self.segment
        if not isinstance(kind, ExposureKind) or not isinstance(venue, VenueId):
            raise _failure("a row has a kind and a venue")
        if not isinstance(segment, ContractVenue) or venue_of(segment) is not venue:
            raise _failure("the segment of a row belongs to its venue")
        collateral = self.kind is ExposureKind.COLLATERAL
        if (self.symbol is None) != collateral or (self.family is None) != collateral:
            raise _failure("only a COLLATERAL row has no symbol and no family")
        sign = _sign(self.side)
        try:
            coin_key(self.underlying)
            coin_key(self.cluster)
        except ValueError:
            raise _failure("the underlying and the cluster are coin keys") from None
        for name in ("notional", "delta"):
            _decimal(getattr(self, name), name)
        for name in ("risk", "stress", "margin"):
            _not_negative(getattr(self, name), name)
        for amount in (self.notional, self.delta):
            if (amount > 0 and sign < 0) or (amount < 0 and sign > 0):
                raise _failure("the notional and the delta have the sign of the side")

    @property
    def key(self) -> InstrumentKey | None:
        """The instrument of the row, None for COLLATERAL."""
        return None if self.symbol is None else InstrumentKey(self.segment, self.symbol)

    @property
    def counted(self) -> bool:
        """True for a row of the count rule RK-S4b (a position, an entry, a reservation)."""
        return self.kind in _COUNTED_KINDS

    def order_key(self) -> tuple[int, int, str, str, str, str]:
        """A total order of rows that does not depend on the order of the inputs."""
        return (
            _KIND_ORDER[self.kind],
            _VENUE_ORDER[self.venue],
            self.segment.value,
            self.symbol or "",
            self.side.value,
            self.underlying,
        )


def _spec_of(inputs: RiskInputs, key: InstrumentKey) -> InstrumentRiskSpec:
    spec = inputs.instrument(key)
    if spec is None:
        raise _failure(f"no instrument filters for {key}")
    return spec


def _coin_of(asset: str) -> str:
    try:
        return coin_key(asset)
    except ValueError:
        raise _failure(f"the asset {asset} is not a coin key") from None


def sectors_of(spec: InstrumentRiskSpec) -> tuple[str, ...]:
    """The sector labels of an instrument (plan task R7): its ``underlyingType`` for TradFi, else
    every ``underlyingSubType`` label other than "Crypto"; sorted, without repeats."""
    if spec.family is ContractFamily.TRADIFI_PERPETUAL:
        return (spec.underlying_type.value,)
    labels = spec.underlying_sub_types or ()
    return tuple(sorted({label for label in labels if label != CRYPTO_SECTOR_LABEL}))


def _size_usd(spec: InstrumentRiskSpec, quantity: Fraction, price: Fraction) -> Fraction:
    """The USD size of ``quantity`` at ``price``: ``q x p`` (base), ``q x CS`` (inverse), ``q x CV x
    p`` (contracts of a coin quantity)."""
    if spec.quantity_unit is QuantityUnit.BASE:
        return quantity * price
    if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE and spec.contract_size is not None:
        return quantity * Fraction(spec.contract_size)
    if spec.quantity_unit is QuantityUnit.CONTRACT_LINEAR and spec.contract_value is not None:
        return quantity * Fraction(spec.contract_value) * price
    raise _failure("the quantity unit of the instrument has no size rule")


def _taker(inputs: RiskInputs, key: InstrumentKey) -> Fraction:
    rates = inputs.fee_rates(key)
    if rates is None:
        raise _failure(f"no fee rates for {key}")
    return max(Fraction(rates.taker_rate), _ZERO)


def _stop_loss_usd(
    spec: InstrumentRiskSpec,
    *,
    quantity: Fraction,
    reference: Fraction,
    stop: Decimal | None,
    sign: int,
    taker: Fraction,
) -> Fraction | None:
    """The USD loss of ``quantity`` from ``reference`` to ``stop`` plus the exit fee at the stop;
    None when there is no stop or it does not lie on the loss side of ``reference``."""
    if stop is None:
        return None
    level = Fraction(stop)
    move = sign * (reference - level)
    if move <= 0:
        return None
    if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
        size = _size_usd(spec, quantity, reference)
        return size * move / reference + taker * size
    coins = _size_usd(spec, quantity, Fraction(1))
    return coins * move + taker * coins * level


@dataclass(frozen=True, slots=True, kw_only=True)
class _Row:
    """The facts of a row before it becomes an ``Exposure``."""

    kind: ExposureKind
    spec: InstrumentRiskSpec
    side: PositionDirection
    quantity: Fraction
    reference: Fraction
    stop: Decimal | None
    margin_type: MarginType
    leverage: int
    margin: Fraction | None
    delta_carried: bool


def _row_exposure(inputs: RiskInputs, row: _Row, terms: BookTerms) -> Exposure:
    spec = row.spec
    sign = _sign(row.side)
    coin = instrument_coin(inputs, spec)
    taker = _taker(inputs, spec.key)
    size = _size_usd(spec, row.quantity, row.reference)
    move = terms.stress_move(coin, row.side)
    loss = _stop_loss_usd(
        spec, quantity=row.quantity, reference=row.reference, stop=row.stop, sign=sign, taker=taker
    )
    risk = size * Fraction(move) if loss is None else loss
    stress = position_stress_loss(
        StressPosition(
            notional=_away(size),
            move=move,
            margin_type=row.margin_type,
            leverage=row.leverage,
            fees=_away(taker * size),
        )
    )
    if row.delta_carried:
        delta = _ZERO
    elif spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
        delta = size * _coin_price(inputs, spec.margin_asset, terms) / row.reference
    else:
        delta = size
    margin = size / row.leverage if row.margin is None else row.margin
    return Exposure(
        kind=row.kind,
        venue=spec.venue_id,
        segment=spec.venue,
        symbol=spec.symbol,
        side=row.side,
        underlying=coin,
        cluster=terms.cluster_of(coin),
        family=spec.family,
        sectors=sectors_of(spec),
        margin_asset=spec.margin_asset,
        notional=_away(sign * size),
        delta=_away(sign * delta),
        risk=_away(risk),
        stress=stress,
        margin=_away(max(margin, _ZERO)),
    )


def _mark_of(inputs: RiskInputs, key: InstrumentKey, terms: BookTerms) -> Fraction:
    market = inputs.market(key)
    if market is None or market.mark is None:
        raise _failure(f"no mark price for {key}")
    if not 0 <= inputs.now_utc_ns - market.mark.as_of_utc_ns <= terms.max_price_age_ns:
        raise _failure(f"the mark price of {key} is stale")
    return Fraction(market.mark.mark_price)


def _position_row(inputs: RiskInputs, position: HeldPosition, terms: BookTerms) -> _Row:
    spec = _spec_of(inputs, position.key)
    wallet = position.isolated_wallet
    margin = None
    if wallet is not None:
        margin = _asset_usd(inputs, position.margin_asset, wallet, terms, venue=position.venue)
    return _Row(
        kind=ExposureKind.POSITION,
        spec=spec,
        side=position.direction,
        quantity=Fraction(position.quantity),
        reference=_mark_of(inputs, position.key, terms),
        stop=position.stop_price,
        margin_type=position.margin_type,
        leverage=position.leverage,
        margin=margin,
        delta_carried=spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE,
    )


def _entry_row(inputs: RiskInputs, entry: NativeWorkingEntry) -> _Row:
    spec = _spec_of(inputs, entry.key)
    size = _size_usd(spec, Fraction(entry.quantity), Fraction(working_price(entry)))
    return _Row(
        kind=ExposureKind.WORKING_ENTRY,
        spec=spec,
        side=entry.direction,
        quantity=Fraction(entry.quantity),
        reference=Fraction(working_price(entry)),
        stop=entry.stop_price,
        margin_type=MarginType.CROSSED,
        leverage=1,
        margin=size,
        delta_carried=False,
    )


def _reservation_row(inputs: RiskInputs, item: ReservationView, terms: BookTerms) -> _Row:
    return _Row(
        kind=ExposureKind.RESERVATION,
        spec=_spec_of(inputs, item.key),
        side=item.direction,
        quantity=Fraction(item.quantity),
        reference=Fraction(item.entry_price),
        stop=item.stop_price,
        margin_type=MarginType.CROSSED,
        leverage=1,
        margin=_asset_usd(inputs, item.margin_asset, item.margin, terms, venue=item.venue),
        delta_carried=False,
    )


def _collateral(
    inputs: RiskInputs, account: NativeAccountState, terms: BookTerms
) -> list[Exposure]:
    """The COLLATERAL rows of an account.

    Raises:
        BookError: CALC_FAILURE for a COIN-M position whose coin pool the account does not hold.
    """
    rows: list[Exposure] = []
    pools = {(pool.venue, pool.asset): pool for pool in account.pools}
    inverse = [
        position
        for position in account.positions
        if _spec_of(inputs, position.key).quantity_unit is QuantityUnit.CONTRACT_INVERSE
    ]
    for position in inverse:
        if (position.venue, position.margin_asset) not in pools:
            raise _failure(f"no coin pool margins the position on {position.key}")
    for (segment, asset), pool in sorted(pools.items()):
        if (
            account.venue_id is VenueId.KRAKEN
            and asset == "USD"
            and account.settlement_pool is not None
        ):
            continue  # native cash, never a USD coin exposure or a synthetic index
        if asset in STABLE_USD_ASSETS:
            continue
        coins = (
            pool_fraction(pool, "wallet_balance")
            if isinstance(pool, PaperPoolBalance)
            else Fraction(pool.wallet_balance)
        )
        for position in inverse:
            if position.venue is segment and position.margin_asset == asset:
                spec = _spec_of(inputs, position.key)
                size = _size_usd(spec, Fraction(position.quantity), Fraction(1))
                coins += _sign(position.direction) * size / Fraction(position.entry_price)
        if coins == 0:
            continue
        side = PositionDirection.LONG if coins > 0 else PositionDirection.SHORT
        coin = _coin_of(asset)
        usd = coins * _coin_price(inputs, asset, terms)
        at_risk = abs(usd) * Fraction(terms.stress_move(coin, side))
        rows.append(
            Exposure(
                kind=ExposureKind.COLLATERAL,
                venue=account.venue_id,
                segment=segment,
                symbol=None,
                side=side,
                underlying=coin,
                cluster=terms.cluster_of(coin),
                family=None,
                sectors=(),
                margin_asset=asset,
                notional=_away(usd),
                delta=_away(usd),
                risk=_away(at_risk),
                stress=_away(at_risk),
                margin=Decimal(0),
            )
        )
    return rows


def _matched(
    entries: Sequence[NativeWorkingEntry], reservations: Sequence[ReservationView]
) -> tuple[set[str], set[str]]:
    """The working entries (client order ids) and the reservations (ids) left out because the
    other row of the same order counts: a dispatched reservation and a working entry of the same
    trade on the same instrument are one exposure, counted by the larger quantity."""
    skip_entries: set[str] = set()
    skip_reservations: set[str] = set()
    for item in reservations:
        if not item.dispatched or item.trade_ref is None:
            continue
        for entry in entries:
            if entry.key == item.key and entry.trade_ref == item.trade_ref:
                if entry.quantity > item.quantity:
                    skip_reservations.add(item.reservation_id)
                else:
                    skip_entries.add(entry.client_order_id)
    return skip_entries, skip_reservations


def book_exposures(
    inputs: RiskInputs, terms: BookTerms, *, native_scope: RiskScope | None = None
) -> tuple[Exposure, ...]:
    """Every row of every venue of ``inputs`` (plan task R7): the positions, the COIN-M collateral,
    the working entries and the reservations, in a total order that does not depend on the order
    of the inputs. ``book_metrics`` keeps the rows of one scope.

    ``native_scope`` limits only the refusal of unpriced native PAPER MARKET rows:
    unrelated native MARKET rows are not valued; all other rows keep their original path.
    None means every venue, as required for an AGGREGATE calculation.

    Raises:
        BookError: CALC_FAILURE for a row whose filters, fees, mark or coin index is missing or
            stale; STATS_UNAVAILABLE for a coin without its stress move or cluster.
    """
    entries = [entry for account in inputs.accounts for entry in account.working_entries]
    if any(
        type(entry) is PaperWorkingEntry
        and entry.native_order_kind == "MARKET"
        and (native_scope is None or native_scope.covers(venue_of(entry.venue)))
        for entry in entries
    ):
        raise _failure("native PAPER MARKET has no original price for risk-increasing calculation")
    skip_entries, skip_reservations = _matched(entries, inputs.reservations)
    rows: list[Exposure] = []
    for account in inputs.accounts:
        rows.extend(
            _row_exposure(inputs, _position_row(inputs, position, terms), terms)
            for position in account.positions
        )
        rows.extend(_collateral(inputs, account, terms))
        rows.extend(
            _row_exposure(inputs, _entry_row(inputs, entry), terms)
            for entry in account.working_entries
            if entry.client_order_id not in skip_entries
            and not (type(entry) is PaperWorkingEntry and entry.native_order_kind == "MARKET")
        )
    rows.extend(
        _row_exposure(inputs, _reservation_row(inputs, item, terms), terms)
        for item in inputs.reservations
        if item.reservation_id not in skip_reservations
    )
    return tuple(sorted(rows, key=Exposure.order_key))


def candidate_unit(  # noqa: PLR0913 - the instrument, the order and how its margin is posted
    inputs: RiskInputs,
    spec: InstrumentRiskSpec,
    terms: BookTerms,
    *,
    side: PositionDirection,
    entry_price: Decimal,
    unit_loss: Decimal,
    margin_type: MarginType,
    leverage: int,
) -> Exposure:
    """The CANDIDATE row of ONE unit of quantity of an entry on ``spec`` (plan task R7).

    ``unit_loss`` is the USD loss of one unit at the stop with every cost (task R4's
    ``loss_per_unit``, for COIN-M per contract); the stress loss is taken at ``margin_type`` and
    ``leverage``, the margin is the notional over ``leverage``. Every amount of the row is linear
    in the quantity, which ``cap_headroom`` relies on; the amounts are exact rationals rounded away
    from zero, so a cap built on them errs on the small side.

    Raises:
        BookError: as ``book_exposures``; CALC_FAILURE for a non-positive price or loss, a leverage
            below 1 or a margin type that is not ISOLATED or CROSSED.
    """
    price = Fraction(_positive(entry_price, "the entry price"))
    loss = Fraction(_positive(unit_loss, "the loss per unit"))
    sign = _sign(side)
    coin = instrument_coin(inputs, spec)
    size = _size_usd(spec, Fraction(1), price)
    stress, margin = _unit_stress_and_margin(
        inputs, spec, terms, side=side, price=price, margin_type=margin_type, leverage=leverage
    )
    delta = size
    if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
        delta = size * _coin_price(inputs, spec.margin_asset, terms) / price
    return Exposure(
        kind=ExposureKind.CANDIDATE,
        venue=spec.venue_id,
        segment=spec.venue,
        symbol=spec.symbol,
        side=side,
        underlying=coin,
        cluster=terms.cluster_of(coin),
        family=spec.family,
        sectors=sectors_of(spec),
        margin_asset=spec.margin_asset,
        notional=_away(sign * size),
        delta=_away(sign * delta),
        risk=_away(loss),
        stress=_away(stress),
        margin=_away(margin),
    )


def _unit_stress_and_margin(
    inputs: RiskInputs,
    spec: InstrumentRiskSpec,
    terms: BookTerms,
    *,
    side: PositionDirection,
    price: Fraction,
    margin_type: MarginType,
    leverage: int,
) -> tuple[Fraction, Fraction]:
    """The exact stress loss and initial margin of ONE unit at ``leverage``: ISOLATED ``min(|N| s,
    |N| / L) + taker |N|``, CROSSED ``|N| s + taker |N|``, and ``|N| / L``."""
    if margin_type not in {MarginType.ISOLATED, MarginType.CROSSED}:
        raise _failure("a candidate is ISOLATED or CROSSED")
    lever = _whole(leverage, 1, "the leverage")
    taker = _taker(inputs, spec.key)
    size = _size_usd(spec, Fraction(1), price)
    move = Fraction(terms.stress_move(instrument_coin(inputs, spec), side))
    if margin_type is MarginType.ISOLATED:
        stress = min(size * move, size / lever) + taker * size
    else:
        stress = size * move + taker * size
    return stress, size / lever


def pool_available_usd(
    inputs: RiskInputs, spec: InstrumentRiskSpec, terms: BookTerms
) -> Decimal | None:
    """The available balance in USD of the pool that margins ``spec`` (its segment and margin
    asset on its venue's account), rounded down; None when the account holds no such pool (a
    USDC-margined contract on an account with a USDT pool only).

    Raises:
        BookError: CALC_FAILURE when the venue's account is missing or stale, or a coin pool has no
            fresh index.
    """
    account = inputs.account(spec.venue_id)
    if account is None or not _fresh_account(account, inputs.now_utc_ns, terms.max_account_age_ns):
        raise _failure(f"the account of {spec.venue_id.value} is missing or stale")
    pool = account.pool(spec.venue, spec.margin_asset)
    if pool is None:
        return None
    if isinstance(pool, PaperPoolBalance):
        return _down(_paper_pool_usd(inputs, pool, pool_fraction(pool, "available_balance"), terms))
    if not isinstance(pool, PoolBalance):
        raise _failure("unknown native pool type")
    return _down(_asset_usd(inputs, pool.asset, pool.available_balance, terms, venue=pool.venue))


# ---------------------------------------------------------------------------------------------
# Book metrics
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CoinUse:
    """What a book holds of one underlying: the gross notional (every leg, the collateral delta
    included: no hedge credit), the signed price exposure and the risk."""

    gross: Decimal
    delta: Decimal
    risk: Decimal


@dataclass(frozen=True, slots=True)
class InstrumentUse:
    """What a book holds on one instrument (the whole trade of an ADD): gross notional, risk and
    stress loss."""

    notional: Decimal
    risk: Decimal
    stress: Decimal


def position_count(exposures: Iterable[Exposure]) -> int:
    """RK-S4b: the number of distinct instruments with a position, a working or UNKNOWN entry, or a
    reservation (a COLLATERAL or CANDIDATE row is never counted)."""
    return len({row.key for row in exposures if row.counted})


@dataclass(frozen=True, slots=True, kw_only=True)
class BookMetrics:
    """The metrics of a book over one scope (plan task R7), every amount in USD.

    ``equity`` is the ``E`` the fractions are of. ``gross`` sums the absolute notionals of the
    positions, entries and reservations; ``net`` is the signed sum of every row's ``delta`` (the
    collateral included), ``long_side`` and ``short_side`` its two parts; ``open_risk``,
    ``families`` and ``sectors`` sum the risk of the positions, entries and reservations;
    ``clusters``, ``underlyings``, ``stress`` and ``margin`` sum every row (the collateral
    included). ``counted`` are the instruments of the count rule.
    """

    scope: RiskScope
    equity: Decimal
    exposures: tuple[Exposure, ...]
    gross: Decimal
    net: Decimal
    long_side: Decimal
    short_side: Decimal
    open_risk: Decimal
    stress: Decimal
    margin: Decimal
    underlyings: Mapping[str, CoinUse]
    clusters: Mapping[str, Decimal]
    families: Mapping[ContractFamily, Decimal]
    sectors: Mapping[str, Decimal]
    instruments: Mapping[InstrumentKey, InstrumentUse]
    counted: frozenset[InstrumentKey]

    @property
    def position_count(self) -> int:
        """RK-S4b over this scope."""
        return len(self.counted)

    @property
    def cvar_exposures(self) -> Mapping[str, Decimal]:
        """The signed USD exposure of each coin, the input of task R5's CVaR."""
        return MappingProxyType({coin: use.delta for coin, use in self.underlyings.items()})

    def fraction(self, amount: Decimal) -> Decimal:
        """``|amount| / equity``, rounded up to ``RATIO_QUANTUM``."""
        return _ratio_up(abs(Fraction(_decimal(amount, "an amount"))) / Fraction(self.equity))

    def collateral_coins(self) -> tuple[Exposure, ...]:
        """The COLLATERAL rows of the scope."""
        return tuple(row for row in self.exposures if row.kind is ExposureKind.COLLATERAL)


def _total(values: Iterable[Decimal]) -> Decimal:
    total = Decimal(0)
    for value in values:
        total = _EXACT.add(total, value)
    return total


def book_metrics(
    *, scope: RiskScope, equity: Decimal, exposures: Iterable[Exposure]
) -> BookMetrics:
    """The metrics of the rows of ``exposures`` that ``scope`` covers (P4 AMENDMENT 5), with
    ``equity`` as ``E`` (``equity_for_sizing`` of the same scope).

    Raises:
        BookError: CALC_FAILURE for an equity that is not above zero (no fraction of it exists) or
            a CANDIDATE row among the exposures.
    """
    value = _positive(equity, "the equity")
    covered = (row for row in exposures if scope.covers(row.venue))
    rows = tuple(sorted(covered, key=Exposure.order_key))
    if any(row.kind is ExposureKind.CANDIDATE for row in rows):
        raise _failure("a candidate is not part of the book")
    book = [row for row in rows if row.counted]
    by_coin: dict[str, list[Exposure]] = {}
    by_cluster: dict[str, list[Decimal]] = {}
    by_family: dict[ContractFamily, list[Decimal]] = {}
    by_sector: dict[str, list[Decimal]] = {}
    by_key: dict[InstrumentKey, list[Exposure]] = {}
    for row in rows:
        by_coin.setdefault(row.underlying, []).append(row)
        by_cluster.setdefault(row.cluster, []).append(row.risk)
        if row.family is not None:
            by_family.setdefault(row.family, []).append(row.risk)
            for sector in row.sectors:
                by_sector.setdefault(sector, []).append(row.risk)
        key = row.key
        if key is not None:
            by_key.setdefault(key, []).append(row)
    deltas = [row.delta for row in rows]
    return BookMetrics(
        scope=scope,
        equity=value,
        exposures=rows,
        gross=_total(row.notional.copy_abs() for row in book),
        net=_total(deltas),
        long_side=_total(delta for delta in deltas if delta > 0),
        short_side=_total(delta.copy_negate() for delta in deltas if delta < 0),
        open_risk=_total(row.risk for row in book),
        stress=_total(row.stress for row in rows),
        margin=_total(row.margin for row in rows),
        underlyings=MappingProxyType(
            {
                coin: CoinUse(
                    gross=_total(row.notional.copy_abs() for row in items),
                    delta=_total(row.delta for row in items),
                    risk=_total(row.risk for row in items),
                )
                for coin, items in sorted(by_coin.items())
            }
        ),
        clusters=MappingProxyType({name: _total(v) for name, v in sorted(by_cluster.items())}),
        families=MappingProxyType(
            {family: _total(by_family[family]) for family in ContractFamily if family in by_family}
        ),
        sectors=MappingProxyType({name: _total(v) for name, v in sorted(by_sector.items())}),
        instruments=MappingProxyType(
            {
                key: InstrumentUse(
                    notional=_total(row.notional.copy_abs() for row in items),
                    risk=_total(row.risk for row in items),
                    stress=_total(row.stress for row in items),
                )
                for key, items in sorted(by_key.items())
            }
        ),
        counted=frozenset(row.key for row in book if row.key is not None),
    )


# ---------------------------------------------------------------------------------------------
# Cap headroom
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class PoolCost:
    """Native per-unit pool cash in USD, with margin rounded once for the whole order.

    ``margin`` is the raw opening margin at leverage 1, ``fee`` the unrounded entry fee, and
    ``quantum`` the USD value of one margin-asset money quantum. Zero quantum denotes a model
    with no native cost-to-open rounding. A fee is never rounded as a second margin payment.
    """

    margin: Fraction
    fee: Fraction
    quantum: Fraction

    def __post_init__(self) -> None:
        """Require a positive raw margin and nonnegative fee and quantum, all exact."""
        for name in ("margin", "fee", "quantum"):
            value = getattr(self, name)
            if type(value) is not Fraction or value < 0:
                raise _failure("native pool costs are nonnegative Fractions")
        if self.margin <= 0:
            raise _failure("the native raw opening margin is positive")

    def use(self, quantity: Decimal) -> Fraction:
        """Whole-order cash: round margin in its own asset, then add the exact fee."""
        amount = Fraction(_not_negative(quantity, "the pool quantity"))
        margin = amount * self.margin
        if self.quantum:
            margin = math.ceil(margin / self.quantum) * self.quantum
        return margin + amount * self.fee


@dataclass(frozen=True, slots=True, kw_only=True)
class UnitUses:
    """The uses of ONE candidate unit before any rounding (``cap_candidate``), in USD: the absolute
    notional, the signed delta, the risk at the stop, the stress loss and the initial margin at
    the leverage, the leverage-independent stress bound, and the native pool cost at leverage 1
    (``PoolCost`` rounds the WHOLE quantity's margin once, then adds its unrounded entry fee).

    ``cap_headroom`` sizes every cap on these, so a cap allows exactly the quantity its inequality
    allows: the row amounts rounded away from zero to ``MONEY_QUANTUM`` per unit overstate a use
    many times over when one unit is worth less than a cent (a price of 1E-8 with a step of 1:
    a 1E-10 USD risk read as 1E-8), and at a lower leverage they cut a cap a step short and push
    the leverage choice up (P4 R6 D-04: L* is the smallest feasible leverage)."""

    notional: Fraction
    delta: Fraction
    risk: Fraction
    stress: Fraction
    margin: Fraction
    stress_bound: Fraction
    pool_cost: PoolCost

    def __post_init__(self) -> None:
        """Check the uses."""
        for name in (
            "notional",
            "delta",
            "risk",
            "stress",
            "margin",
            "stress_bound",
        ):
            value = getattr(self, name)
            if type(value) is not Fraction or (name != "delta" and value < 0):
                raise _failure("an exact unit use is a Fraction, nonnegative but the delta")
        if type(self.pool_cost) is not PoolCost:
            raise _failure("the exact pool cost is a PoolCost")


@dataclass(frozen=True, slots=True, kw_only=True)
class CapCandidate:
    """What ``cap_headroom`` sizes: the CANDIDATE row of one unit of quantity
    (``candidate_unit``), the quantity step, the entry fee rate, the available USD of its pool
    (``pool_available_usd``; None when the account has no such pool), and the two amounts of one
    unit that do not depend on the leverage task R6 chooses after the caps: ``unit_stress_bound``,
    the unit's stress loss at its largest (``|N| x min(s, 1) + taker x |N|``: the ISOLATED loss at
    leverage 1, and the CROSSED loss), and ``unit_pool_cost``, what one unit takes from the pool
    at leverage 1 (``cost_to_open`` plus the entry fee, USD). ``exact`` holds the same uses before
    rounding (``UnitUses``; None: the rounded amounts size the caps).

    Raises (on construction):
        BookError: CALC_FAILURE for a row that is not a CANDIDATE, a step not above zero or a
            negative available balance, fee rate, stress bound or pool cost.
    """

    unit: Exposure
    step: Decimal
    entry_fee_rate: Decimal
    pool_available: Decimal | None
    unit_stress_bound: Decimal
    unit_pool_cost: Decimal
    exact: UnitUses | None = None

    def __post_init__(self) -> None:
        """Check the candidate."""
        if self.unit.kind is not ExposureKind.CANDIDATE:
            raise _failure("the unit row is a CANDIDATE")
        _positive(self.step, "the step")
        _not_negative(self.entry_fee_rate, "the entry fee rate")
        _not_negative(self.unit_stress_bound, "the stress bound")
        _not_negative(self.unit_pool_cost, "the pool cost")
        if self.pool_available is not None:
            _decimal(self.pool_available, "the available balance")
        if self.exact is not None and type(self.exact) is not UnitUses:
            raise _failure("the exact uses are UnitUses")


def cap_candidate(  # noqa: PLR0913 - the instrument, the order and how its margin is posted
    inputs: RiskInputs,
    spec: InstrumentRiskSpec,
    terms: BookTerms,
    *,
    side: PositionDirection,
    order_kind: OrderKind,
    entry_price: Decimal,
    unit_loss: Decimal,
    margin_type: MarginType,
    leverage: int,
) -> CapCandidate:
    """The ``CapCandidate`` of an entry on ``spec``: its unit row (``candidate_unit``), the LOT
    step of a LIMIT order or the MARKET_LOT step of a MARKET order, the taker rate as the entry fee
    (the larger of the two rates a LIMIT order may pay), its pool's available balance, and the
    unit's leverage-independent stress bound and pool cost (``CapCandidate``), with every use of
    the unit also before rounding (``UnitUses``).

    The pool cost is task R4's ``cost_to_open`` of one unit at leverage 1 (Binance's assumed price:
    a MARKET order ``last x 1.0015``, a LIMIT short ``max(last x 1.0015, mark, price)``, plus the
    open loss), in USD, plus the entry fee at the assumed price. BYBIT_LINEAR and OKX_SWAP have no
    cost row (multi-venue plan 4.4): their pool cost is the notional at the entry price plus the
    entry fee, the initial margin at leverage 1 (a stated assumption, no document).

    Raises:
        BookError: as ``candidate_unit`` and ``pool_available_usd``; CALC_FAILURE when a Binance
            row has no fresh last price or mark.
    """
    unit = candidate_unit(
        inputs,
        spec,
        terms,
        side=side,
        entry_price=entry_price,
        unit_loss=unit_loss,
        margin_type=margin_type,
        leverage=leverage,
    )
    step = spec.market_step if order_kind is OrderKind.MARKET else spec.step
    rates = inputs.fee_rates(spec.key)
    if rates is None:
        raise _failure(f"no fee rates for {spec.key}")
    price = Fraction(entry_price)
    size = _size_usd(spec, Fraction(1), price)
    move = min(Fraction(terms.stress_move(unit.underlying, side)), Fraction(1))
    taker = _taker(inputs, spec.key)
    stress, margin = _unit_stress_and_margin(
        inputs, spec, terms, side=side, price=price, margin_type=margin_type, leverage=leverage
    )
    delta = size
    if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
        delta = size * _coin_price(inputs, spec.margin_asset, terms) / price
    pool_cost = _pool_cost_exact(
        inputs, spec, terms, side=side, order_kind=order_kind, entry_price=entry_price
    )
    return CapCandidate(
        unit=unit,
        step=step,
        entry_fee_rate=max(rates.taker_rate, Decimal(0)),
        pool_available=pool_available_usd(inputs, spec, terms),
        unit_stress_bound=_away(size * move + taker * size),
        unit_pool_cost=pool_cost_per_unit_usd(
            inputs, spec, terms, side=side, order_kind=order_kind, entry_price=entry_price
        ),
        exact=UnitUses(
            notional=size,
            delta=_sign(side) * delta,
            risk=Fraction(_positive(unit_loss, "the loss per unit")),
            stress=stress,
            margin=margin,
            stress_bound=size * move + taker * size,
            pool_cost=pool_cost,
        ),
    )


def _last_of(inputs: RiskInputs, key: InstrumentKey, terms: BookTerms) -> Decimal:
    market = inputs.market(key)
    if market is None or market.last_price is None or market.last_price_as_of_utc_ns is None:
        raise _failure(f"no last price for {key}")
    if not 0 <= inputs.now_utc_ns - market.last_price_as_of_utc_ns <= terms.max_price_age_ns:
        raise _failure(f"the last price of {key} is stale")
    return market.last_price


def pool_cost_per_unit_usd(
    inputs: RiskInputs,
    spec: InstrumentRiskSpec,
    terms: BookTerms,
    *,
    side: PositionDirection,
    order_kind: OrderKind,
    entry_price: Decimal,
) -> Decimal:
    """What one unit takes from its pool at leverage 1, in USD (``cap_candidate``)."""
    fee_rate = _taker(inputs, spec.key)
    model = spec.margin_model
    if model in _MODELED_POOL_ROWS:
        size = _size_usd(spec, Fraction(1), Fraction(entry_price))
        return _away(size + fee_rate * size)
    if model not in _COST_ROWS:
        raise _failure(f"unsupported pool cost model {model.value}")
    _mark_of(inputs, spec.key, terms)  # a missing or stale mark is CALC_FAILURE
    market = inputs.market(spec.key)
    if market is None or market.mark is None:
        raise _failure(f"no mark price for {spec.key}")
    mark = market.mark.mark_price
    last = _last_of(inputs, spec.key, terms)
    order_price = None if order_kind is OrderKind.MARKET else entry_price
    inverse = spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE
    try:
        cost = cost_to_open(
            order_kind,
            side,
            model=model,
            quantity=Decimal(1),
            order_price=order_price,
            last_price=last,
            mark_price=mark,
            leverage=1,
            contract_size=spec.contract_size if inverse else None,
        )
        price = assumed_price(
            order_kind, side, order_price=order_price, last_price=last, mark_price=mark
        )
    except ValueError as error:
        raise _failure(f"no cost to open on {spec.key}: {error}") from None
    fee = fee_rate * _size_usd(spec, Fraction(1), Fraction(price))
    return _away(_asset_usd(inputs, spec.margin_asset, cost, terms, venue=spec.venue) + fee)


def _pool_cost_exact(
    inputs: RiskInputs,
    spec: InstrumentRiskSpec,
    terms: BookTerms,
    *,
    side: PositionDirection,
    order_kind: OrderKind,
    entry_price: Decimal,
) -> PoolCost:
    """Native raw opening margin, entry fee and margin-asset rounding quantum, all in USD."""
    fee_rate = _taker(inputs, spec.key)
    if spec.margin_model in _MODELED_POOL_ROWS:
        size = _size_usd(spec, Fraction(1), Fraction(entry_price))
        return PoolCost(margin=size, fee=fee_rate * size, quantum=_ZERO)
    if spec.margin_model not in _COST_ROWS:
        raise _failure(f"unsupported pool cost model {spec.margin_model.value}")
    market = inputs.market(spec.key)
    _mark_of(inputs, spec.key, terms)  # a missing or stale mark is CALC_FAILURE
    if market is None or market.mark is None:
        raise _failure(f"no mark price for {spec.key}")
    mark = market.mark.mark_price
    last = _last_of(inputs, spec.key, terms)
    order_price = None if order_kind is OrderKind.MARKET else entry_price
    inverse = spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE
    try:
        cost = opening_cost(
            order_kind,
            side,
            model=spec.margin_model,
            quantity=Decimal(1),
            order_price=order_price,
            last_price=last,
            mark_price=mark,
            leverage=1,
            contract_size=spec.contract_size if inverse else None,
        )
        price = assumed_price(
            order_kind, side, order_price=order_price, last_price=last, mark_price=mark
        )
    except ValueError as error:
        raise _failure(f"no cost to open on {spec.key}: {error}") from None
    index = _asset_usd(inputs, spec.margin_asset, Decimal(1), terms, venue=spec.venue)
    fee = fee_rate * _size_usd(spec, Fraction(1), Fraction(price))
    return PoolCost(margin=cost * index, fee=fee, quantum=Fraction(MONEY_QUANTUM) * index)


@dataclass(frozen=True, slots=True)
class CapHeadroom:
    """One cap against a candidate (plan task R7): its code, the key of its limit, what the book
    uses and what the cap allows (USD; the count rule counts instruments), what one unit of the
    candidate uses, and the largest candidate quantity the cap allows on the step (0 when none;
    None when the cap does not bound this candidate). ``exact_unit_use`` is the unit's use
    before rounding where the cap sizes on it (``_room``), else None. ``pool_cost`` preserves
    native whole-order rounding for both sizing and reporting the pool-availability cap."""

    code: RiskCode
    key: str
    used: Decimal
    limit: Decimal
    unit_use: Decimal
    max_quantity: Decimal | None
    exact_unit_use: Fraction | None = None
    pool_cost: PoolCost | None = None


def _room(
    code: RiskCode,
    key: str,
    used: Decimal,
    limit: Fraction,
    unit_use: Decimal,
    step: Decimal,
    exact: Fraction | None = None,
) -> CapHeadroom:
    """The largest multiple of ``step`` whose use ``q x unit_use`` keeps ``used`` within
    ``limit``. ``exact`` is the unit's use before rounding (``UnitUses``): when given, the
    quantity is judged on it (``q x exact``) and ``unit_use`` is only reported."""
    if unit_use <= 0:
        return CapHeadroom(code, key, used, _away(limit), unit_use, None)
    per_unit = Fraction(unit_use) if exact is None else exact
    room = limit - Fraction(used)
    count = math.floor(room / per_unit / Fraction(step)) if room > 0 else 0
    return CapHeadroom(code, key, used, _away(limit), unit_use, _grid(count, step), exact)


def _net_room(
    metrics: BookMetrics, limit: Fraction, candidate: CapCandidate, key: str
) -> CapHeadroom:
    """``|net + q x unit delta| <= limit``: with the candidate on the side of the net (or a flat
    net) the room is ``limit - |net|``; against it, ``limit + |net|``."""
    unit = candidate.unit.delta.copy_abs()
    exact = None if candidate.exact is None else abs(candidate.exact.delta)
    net = metrics.net
    code = RiskCode.LIMIT_ACCOUNT_EXPOSURE
    if unit == 0:
        return CapHeadroom(code, key, net, _away(limit), unit, None)
    against = (net > 0 > candidate.unit.delta) or (net < 0 < candidate.unit.delta)
    room = limit + abs(Fraction(net)) if against else limit - abs(Fraction(net))
    per_unit = Fraction(unit) if exact is None else exact
    count = math.floor(room / per_unit / Fraction(candidate.step)) if room > 0 else 0
    return CapHeadroom(code, key, net, _away(limit), unit, _grid(count, candidate.step), exact)


def _pool_room(candidate: CapCandidate) -> CapHeadroom:
    """Invert the monotone native whole-order cash cost on the candidate's quantity grid."""
    available = _ZERO if candidate.pool_available is None else Fraction(candidate.pool_available)
    if candidate.exact is None:
        return _room(
            RiskCode.INSUFFICIENT_MARGIN,
            POOL_AVAILABLE_KEY,
            Decimal(0),
            available,
            candidate.unit_pool_cost,
            candidate.step,
        )
    cost = candidate.exact.pool_cost
    raw_unit = cost.margin + cost.fee
    # Rounding can only increase cash use: the raw linear count is a finite upper bound.
    upper = max(0, math.floor(available / raw_unit / Fraction(candidate.step)))
    lower = 0
    if cost.quantum:
        while lower < upper:
            middle = (lower + upper + 1) // 2
            if cost.use(_grid(middle, candidate.step)) <= available:
                lower = middle
            else:
                upper = middle - 1
    else:
        lower = upper
    return CapHeadroom(
        RiskCode.INSUFFICIENT_MARGIN,
        POOL_AVAILABLE_KEY,
        Decimal(0),
        _away(available),
        candidate.unit_pool_cost,
        _grid(lower, candidate.step),
        raw_unit,
        cost,
    )


def cap_headroom(
    metrics: BookMetrics,
    candidate: CapCandidate,
    limits: RiskLimitSet,
    *,
    base_equity: Decimal,
) -> tuple[CapHeadroom, ...]:
    """Per book cap, the largest quantity of ``candidate`` the cap still allows (plan task R7), in
    the fixed cap order of task R9: position notional (on ``base_equity``, the whole trade of an
    ADD), underlying, family risk, gross, net, open risk, cluster (``LIMIT_CORRELATION``), each
    sector of the candidate, position stress (the whole trade), total stress, margin budget, pool
    availability (``INSUFFICIENT_MARGIN``; no pool allows nothing) and the open-position count.

    Every other cap is on ``metrics.equity``; reservations count like positions (they are rows of
    the book). No hedge credit: an opposite row frees no risk, stress or gross; only the net cap
    nets.

    Raises:
        BookError: CALC_FAILURE for a candidate of the UNKNOWN family or of a venue the metrics'
            scope does not cover, or a base equity not above zero.
    """
    unit = candidate.unit
    if unit.family is None or not unit.family.is_known:
        raise _failure("a candidate has a known family")
    if not metrics.scope.covers(unit.venue):
        raise _failure("the candidate's venue is outside the scope of the metrics")
    equity = Fraction(metrics.equity)
    base = Fraction(_positive(base_equity, "the base equity"))
    step = candidate.step
    key = unit.key
    held = metrics.instruments.get(key) if key is not None else None
    zero = Decimal(0)
    coin = metrics.underlyings.get(unit.underlying)
    exact = candidate.exact
    caps = [
        _room(
            RiskCode.LIMIT_POSITION_NOTIONAL,
            _LIMIT + "max_position_notional_fraction",
            zero if held is None else held.notional,
            Fraction(limits.max_position_notional_fraction) * base,
            unit.notional.copy_abs(),
            step,
            None if exact is None else exact.notional,
        ),
        _room(
            RiskCode.LIMIT_UNDERLYING,
            _LIMIT + "max_underlying_notional_fraction",
            zero if coin is None else coin.gross,
            Fraction(limits.max_underlying_notional_fraction) * equity,
            unit.notional.copy_abs(),
            step,
            None if exact is None else exact.notional,
        ),
        _room(
            RiskCode.LIMIT_FAMILY,
            f"{_LIMIT}family.{unit.family.value.lower()}.max_risk_fraction",
            metrics.families.get(unit.family, zero),
            Fraction(limits.family_limits(unit.family).max_risk_fraction) * equity,
            unit.risk,
            step,
            None if exact is None else exact.risk,
        ),
        _room(
            RiskCode.LIMIT_ACCOUNT_EXPOSURE,
            _LIMIT + "max_gross_exposure_fraction",
            metrics.gross,
            Fraction(limits.max_gross_exposure_fraction) * equity,
            unit.notional.copy_abs(),
            step,
            None if exact is None else exact.notional,
        ),
        _net_room(
            metrics,
            Fraction(limits.max_net_exposure_fraction) * equity,
            candidate,
            _LIMIT + "max_net_exposure_fraction",
        ),
        _room(
            RiskCode.LIMIT_OPEN_RISK,
            _LIMIT + "max_open_risk_fraction",
            metrics.open_risk,
            Fraction(limits.max_open_risk_fraction) * equity,
            unit.risk,
            step,
            None if exact is None else exact.risk,
        ),
        _room(
            RiskCode.LIMIT_CORRELATION,
            _LIMIT + "max_cluster_risk_fraction",
            metrics.clusters.get(unit.cluster, zero),
            Fraction(limits.max_cluster_risk_fraction) * equity,
            unit.risk,
            step,
            None if exact is None else exact.risk,
        ),
        *(
            _room(
                RiskCode.LIMIT_SECTOR,
                _LIMIT + "max_sector_risk_fraction",
                metrics.sectors.get(sector, zero),
                Fraction(limits.max_sector_risk_fraction) * equity,
                unit.risk,
                step,
                None if exact is None else exact.risk,
            )
            for sector in unit.sectors
        ),
        _room(
            RiskCode.LIMIT_STRESS_LOSS,
            _LIMIT + "max_position_stress_fraction",
            zero if held is None else held.stress,
            Fraction(limits.max_position_stress_fraction) * equity,
            unit.stress,
            step,
            None if exact is None else exact.stress,
        ),
        _room(
            RiskCode.LIMIT_STRESS_LOSS,
            _LIMIT + "max_stress_loss_fraction",
            metrics.stress,
            Fraction(limits.max_stress_loss_fraction) * equity,
            candidate.unit_stress_bound,
            step,
            None if exact is None else exact.stress_bound,
        ),
        _room(
            RiskCode.LIMIT_MARGIN_BUDGET,
            _LIMIT + "max_margin_fraction",
            metrics.margin,
            Fraction(limits.max_margin_fraction) * equity,
            unit.margin,
            step,
            None if exact is None else exact.margin,
        ),
        _pool_room(candidate),
    ]
    count = metrics.position_count
    after = count if key in metrics.counted else count + 1
    caps.append(
        CapHeadroom(
            RiskCode.LIMIT_OPEN_POSITIONS,
            _LIMIT + "max_open_positions",
            Decimal(count),
            Decimal(limits.max_open_positions),
            Decimal(after - count),
            Decimal(0) if after > limits.max_open_positions else None,
        )
    )
    return tuple(caps)


def tightest(headrooms: Sequence[CapHeadroom]) -> CapHeadroom | None:
    """The binding cap: the smallest ``max_quantity``, the first in cap order on a tie; None when
    no cap bounds the candidate."""
    bounded = [item for item in headrooms if item.max_quantity is not None]
    if not bounded:
        return None
    return min(bounded, key=lambda item: item.max_quantity or Decimal(0))
