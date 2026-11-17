"""Builders of the book-metrics tests (Phase 4 plan, task R7).

A book here is a ``RiskInputs`` of the input builders (``input_support``) with chosen instruments,
round prices and accounts, so that every expected amount can be written out or computed with
``fractions.Fraction`` by the test itself. The instruments are the captured specs of
``input_support`` re-named for other coins of the same segment (the filters do not matter to the
metrics); the prices are round inputs, not market data. Limits come from ``support.make_limits``
(the registry defaults); the stress move of every coin and side is the registry's crypto stress
floor (``risk.inv.stress_floor.crypto``, task R5's floor; R5 computes the real moves); the account
age is ``recon.account_max_age_ms`` and the price age ``data.max_age_ms.depth_snapshot`` of the
registry (inputs of the tests). Clusters come from task R5's ``clusters`` over a correlation matrix
whose crypto pairs carry the LIVE correlations 0.66-0.91 of the plan (section 5).
"""

from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    input_fields,
    make_account,
    make_mark,
    make_market,
    make_pool,
    make_position,
    make_spec,
)
from tests.unit.risk.support import REGISTRY_VALUES, make_limits, make_method
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_book import BookTerms
from trader_domain.risk_inputs import (
    AccountState,
    FeeRates,
    HeldPosition,
    InstrumentRiskSpec,
    MarketFacts,
    ReservationView,
    RiskInputs,
)
from trader_domain.risk_stats import CRYPTO_GROUP, CorrelationMatrix, clusters
from trader_domain.venues import InstrumentKey

LIMITS: Final = make_limits()
METHOD: Final = make_method()
LONG: Final = PositionDirection.LONG
SHORT: Final = PositionDirection.SHORT
STRESS: Final = METHOD.stress_floor_crypto
"""The stress move of every coin and side in these tests (module docstring)."""
ACCOUNT_AGE_NS: Final = int(str(REGISTRY_VALUES["recon.account_max_age_ms"])) * NS_PER_MS
PRICE_AGE_NS: Final = int(str(REGISTRY_VALUES["data.max_age_ms.depth_snapshot"])) * NS_PER_MS
EQUITY: Final = Decimal(10_000)
"""The USDT pool of ``input_support.make_pool``: the paper equity."""
PRICE: Final = Decimal(100)
"""The round price of every coin of the correlation tests."""
CRYPTO: Final = ("AVAX", "BTC", "ETH", "SOL", "XRP")
TRADFI_GROUP: Final = "TRADFI_COMMODITY"


def _rho(first: str, second: str) -> Decimal:
    """The correlation of two coins of the test matrix: the LIVE crypto range 0.66-0.91 of the plan
    between crypto coins, 0.10 between gold and a crypto coin."""
    if "XAU" in (first, second):
        return Decimal("0.10")
    return Decimal("0.66") if "AVAX" in (first, second) else Decimal("0.91")


def sample_matrix() -> CorrelationMatrix:
    """The correlation matrix of the five crypto coins and gold."""
    coins = tuple(sorted((*CRYPTO, "XAU")))
    groups = {coin: TRADFI_GROUP if coin == "XAU" else CRYPTO_GROUP for coin in coins}
    values = {(a, b): _rho(a, b) for index, a in enumerate(coins) for b in coins[index + 1 :]}
    return CorrelationMatrix(coins=coins, groups=groups, values=values)


CLUSTERS: Final = clusters(sample_matrix(), threshold=METHOD.cluster_rho)
"""Task R5's clusters of the test matrix: the five crypto coins, and gold alone."""


def make_terms(**overrides: Any) -> BookTerms:
    """The terms of the tests: registry ages, the crypto floor as every stress move, the clusters
    of the test matrix (every coin of ``CRYPTO`` and gold)."""
    coins = (*CRYPTO, "XAU")
    fields: dict[str, Any] = {
        "max_account_age_ns": ACCOUNT_AGE_NS,
        "max_price_age_ns": PRICE_AGE_NS,
        "stress_moves": {(coin, side): STRESS for coin in coins for side in (LONG, SHORT)},
        "clusters": CLUSTERS,
    }
    fields.update(overrides)
    return BookTerms(**fields)


def coin_spec(coin: str, **overrides: Any) -> InstrumentRiskSpec:
    """A USD-M ``<coin>USDT`` perpetual (the captured BTCUSDT filters) without sector labels."""
    fields: dict[str, Any] = {
        "symbol": f"{coin}USDT",
        "base_asset": coin,
        "underlying_sub_types": None,
    }
    fields.update(overrides)
    return make_spec(**fields)


def priced(spec: InstrumentRiskSpec, price: Decimal = PRICE) -> MarketFacts:
    """The market facts of ``spec`` with ``price`` as its mark, index and last price."""
    return make_market(
        spec.symbol,
        spec.venue,
        mark=make_mark(mark_price=price, index_price=price),
        last_price=price,
    )


def fees(spec: InstrumentRiskSpec, taker: Decimal = Decimal(0)) -> FeeRates:
    """Fees of ``spec``: no fee unless a taker rate is given (so a risk is a plain distance)."""
    return FeeRates(
        symbol=spec.symbol,
        venue=spec.venue,
        maker_rate=Decimal(0),
        taker_rate=taker,
        as_of_utc_ns=NOW_UTC_NS,
    )


def held(spec: InstrumentRiskSpec, **overrides: Any) -> HeldPosition:
    """An ISOLATED long of 5 units of ``spec`` at 100 with its stop at 95 (a 25 USD risk, 0.25% of
    the paper equity), margin 250 USD at leverage 2."""
    fields: dict[str, Any] = {
        "symbol": spec.symbol,
        "venue": spec.venue,
        "quantity": Decimal(5),
        "entry_price": PRICE,
        "liquidation_price": None,
        "isolated_wallet": Decimal(250),
        "margin_asset": spec.margin_asset,
        "stop_price": Decimal(95),
        "trade_ref": None,
    }
    fields.update(overrides)
    return make_position(**fields)


def book_inputs(
    specs: Sequence[InstrumentRiskSpec],
    *,
    accounts: Iterable[AccountState] | None = None,
    prices: Mapping[InstrumentKey, Decimal] | None = None,
    taker: Decimal = Decimal(0),
    reservations: Sequence[ReservationView] = (),
    positions: Sequence[HeldPosition] = (),
) -> RiskInputs:
    """The inputs of a book over ``specs`` (each priced at ``PRICE`` unless ``prices`` says
    otherwise): one fresh Binance account with the 10,000 USDT pool holding ``positions``, unless
    ``accounts`` are given."""
    chosen = prices or {}
    if accounts is None:
        accounts = (make_account(pools=(make_pool(),), positions=tuple(positions)),)
    fields = input_fields(
        accounts=tuple(accounts),
        instruments=tuple(specs),
        brackets=(),
        fees=tuple(fees(spec, taker) for spec in specs),
        markets=tuple(priced(spec, chosen.get(spec.key, PRICE)) for spec in specs),
        reservations=tuple(reservations),
    )
    return RiskInputs(**fields)


def isolated_stress(notional: Fraction, leverage: int, taker: Fraction = Fraction(0)) -> Fraction:
    """The oracle of an ISOLATED stress loss: ``min(|N| x s, |N| / L) + taker x |N|`` (plan R5)."""
    return min(notional * Fraction(STRESS), notional / leverage) + taker * notional
