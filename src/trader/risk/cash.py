"""Pure, source-bound opening-cash requirements; no reservation or admission authority.

E retains the engine's per-unit, leverage-one budget and V the independent
verifier's full-quantity budget. Their maximum, converted at the original
collateral index, is rounded upward to the existing native money quantum.
Initial margin remains the separate, unchanged ReservationSpec.margin meaning.
Bybit/OKX budgets are model assumptions, not authenticated venue cost rows.
A retained hold can be derived again, by the same arithmetic, at a later
decision's sources (another financial epoch); the caller keeps the larger amount.
"""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from math import gcd

from trader.risk.reservations import reservation_spec_from_context
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    PositionDirection,
)
from trader_domain.risk_book import (
    STABLE_USD_ASSETS,
    BookTerms,
    coin_prices,
    pool_cost_per_unit_usd,
)
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import OrderKind, RiskBook
from trader_domain.risk_money import MONEY_QUANTUM
from trader_domain.risk_records import canonical_json
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_reservations import ReservationSpec
from trader_domain.risk_verify import approval_pool_requirement_usd
from trader_domain.venues import InstrumentKey, VenueId, venue_of


@dataclass(frozen=True, slots=True)
class PayingPool:
    """The original book, account, listing segment and native collateral asset."""

    book: RiskBook
    venue: VenueId
    segment: ContractVenue
    asset: str

    def __post_init__(self) -> None:
        """Reject coercible identities and a segment owned by another account."""
        if (
            type(self.book) is not RiskBook
            or type(self.venue) is not VenueId
            or type(self.segment) is not ContractVenue
            or type(self.asset) is not str
            or not self.asset
            or venue_of(self.segment) is not self.venue
        ):
            raise ValueError("opening cash needs an exact paying-pool identity")


def _fraction(value: Fraction) -> None:
    if (
        type(value) is not Fraction
        or type(value.numerator) is not int
        or type(value.denominator) is not int
        or value.numerator < 0
        or value.denominator <= 0
        or gcd(value.numerator, value.denominator) != 1
    ):
        raise ValueError("opening cash amounts must be exact nonnegative Fractions")


def _native_ceiling(value: Fraction) -> Decimal:
    """Round a rational upward once without reading the ambient Decimal context."""
    _fraction(value)
    ratio = value / Fraction(MONEY_QUANTUM)
    units = -(-ratio.numerator // ratio.denominator)
    exponent = MONEY_QUANTUM.as_tuple().exponent
    if not isinstance(exponent, int):
        raise TypeError("the money quantum must be finite")
    while units and units % 10 == 0:
        units //= 10
        exponent += 1
    digits = tuple(int(char) for char in str(units))
    if (
        not units
        or len(digits) > DECIMAL_MAX_DIGITS
        or abs(len(digits) + exponent - 1) > DECIMAL_MAX_EXPONENT
    ):
        raise ValueError("opening cash cannot be represented in native money units")
    return Decimal((0, digits, exponent))


type _Values = tuple[ReservationSpec, PayingPool, Fraction, Fraction, Decimal, Decimal, bytes]


def _budget(  # noqa: PLR0913 - one ENTRY's original identity at one financial epoch
    inputs: RiskInputs,
    terms: BookTerms,
    *,
    key: InstrumentKey,
    quantity: Decimal,
    entry_price: Decimal,
    side: PositionDirection,
    order_kind: OrderKind | None,
    pool: PayingPool,
) -> tuple[Fraction, Fraction, Decimal, Decimal]:
    """E, V, the collateral index and the native amount of one ENTRY at one epoch."""
    spec = inputs.instrument(key)
    market, fee = inputs.market(key), inputs.fee_rates(key)
    if spec is None or market is None or market.mark is None or fee is None or order_kind is None:
        raise ValueError("opening cash needs its actual same-key financial sources")
    account = inputs.account(pool.venue)
    if (
        account is None
        or sum(row.venue is pool.segment and row.asset == pool.asset for row in account.pools) != 1
    ):
        raise ValueError("opening cash needs exactly its original paying pool")
    index = Decimal(1)
    if pool.asset not in STABLE_USD_ASSETS:
        selected = coin_prices(inputs).get(pool.asset)
        if selected is None or not (
            0 <= inputs.now_utc_ns - selected.as_of_utc_ns <= terms.max_price_age_ns
        ):
            raise ValueError("opening cash needs its original fresh collateral index")
        index = selected.index_price
    e_usd = Fraction(quantity) * Fraction(
        pool_cost_per_unit_usd(
            inputs, spec, terms, side=side, order_kind=order_kind, entry_price=entry_price
        )
    )
    v_usd = approval_pool_requirement_usd(
        spec=spec,
        quantity=quantity,
        entry_price=entry_price,
        side=side,
        mark_price=market.mark.mark_price,
        last_price=market.last_price,
        nonnegative_taker_fee_rate=max(Decimal(0), fee.taker_rate),
        collateral_usd_price=Fraction(index),
    )
    return e_usd, v_usd, index, _native_ceiling(max(e_usd, v_usd) / Fraction(index))


def _derive(
    data: bytes,
    *,
    expected_context_hash: str,
    expected_release_sha256: str,
    expected_record_bytes: bytes,
) -> _Values:
    if type(data) is not bytes or type(expected_record_bytes) is not bytes:
        raise ValueError("opening cash requires canonical stored bytes")
    context = DecisionContextV2.from_bytes(data, expected_context_hash=expected_context_hash)
    result = context.replay(
        expected_context_hash=expected_context_hash,
        expected_release_sha256=expected_release_sha256,
        expected_record_bytes=expected_record_bytes,
    )
    reservation = reservation_spec_from_context(
        data,
        expected_context_hash=expected_context_hash,
        expected_release_sha256=expected_release_sha256,
        expected_record_bytes=expected_record_bytes,
    )
    original, approval = context.payload.decision, result.answer.approval
    if approval is None or approval.entry_price is None:
        raise ValueError("opening cash requires an actual admitted ENTRY")
    inputs = original.inputs
    held = reservation.original
    pool = PayingPool(held.book, venue_of(held.venue), held.venue, held.margin_asset)
    e_usd, v_usd, index, native = _budget(
        inputs,
        original.policy.book_terms.restore(),
        key=approval.key,
        quantity=approval.quantity,
        entry_price=approval.entry_price,
        side=held.direction,
        order_kind=original.intent.order_kind,
        pool=pool,
    )
    raw = inputs.model_dump(exclude_computed_fields=True, warnings="error")
    projection = canonical_json(
        {
            "accounts": raw["accounts"],
            "instruments": raw["instruments"],
            "markets": raw["markets"],
            "fees": raw["fees"],
            "brackets": raw["brackets"],
            "coin_mappings": raw["coin_mappings"],
            "book_terms": original.policy.book_terms.model_dump(warnings="error"),
            "release_sha256": context.payload.release_sha256,
        }
    ).encode("ascii")
    return reservation, pool, e_usd, v_usd, index, native, projection


@dataclass(frozen=True, slots=True)
class OpeningCashRequirement:
    """A checked value derived from retained evidence, not a certificate or a hold.

    Construction replays the supplied evidence and checks every derived field.
    Consumers must still reconstruct it from independently bound stored originals;
    neither this class nor a copied hash establishes producer/release authority.
    Repeated pure evaluation is intentional; no runtime performance is claimed.
    """

    reservation_spec: ReservationSpec
    paying_pool: PayingPool
    e_usd: Fraction
    v_usd: Fraction
    collateral_usd_price: Decimal
    native_amount: Decimal
    financial_projection: bytes
    context_bytes: bytes
    expected_context_hash: str
    expected_release_sha256: str
    expected_record_bytes: bytes

    def __post_init__(self) -> None:
        """Revalidate nested values, explicit anchors and exact source bindings."""
        if (
            type(self.reservation_spec) is not ReservationSpec
            or type(self.paying_pool) is not PayingPool
            or type(self.collateral_usd_price) is not Decimal
            or type(self.native_amount) is not Decimal
            or type(self.financial_projection) is not bytes
            or type(self.expected_context_hash) is not str
            or type(self.expected_release_sha256) is not str
        ):
            raise ValueError("opening cash fields must retain their exact types")
        if not self.collateral_usd_price.is_finite() or not self.native_amount.is_finite():
            raise ValueError("opening cash amounts must be finite")
        _fraction(self.e_usd)
        _fraction(self.v_usd)
        ReservationSpec(self.reservation_spec.original, self.reservation_spec.scope)
        PayingPool(
            self.paying_pool.book,
            self.paying_pool.venue,
            self.paying_pool.segment,
            self.paying_pool.asset,
        )
        actual = _derive(
            self.context_bytes,
            expected_context_hash=self.expected_context_hash,
            expected_release_sha256=self.expected_release_sha256,
            expected_record_bytes=self.expected_record_bytes,
        )
        if actual != (
            self.reservation_spec,
            self.paying_pool,
            self.e_usd,
            self.v_usd,
            self.collateral_usd_price,
            self.native_amount,
            self.financial_projection,
        ):
            raise ValueError("opening cash does not match its actual stored originals")
        # Keep the freshly reconstructed graph, never caller-owned nested models
        # or Fraction internals which could later be reflectively mutated.
        for name, value in zip(
            (
                "reservation_spec",
                "paying_pool",
                "e_usd",
                "v_usd",
                "collateral_usd_price",
                "native_amount",
                "financial_projection",
            ),
            actual,
            strict=True,
        ):
            object.__setattr__(self, name, value)


def opening_cash_requirement_from_context(
    data: bytes,
    *,
    expected_context_hash: str,
    expected_release_sha256: str,
    expected_record_bytes: bytes,
) -> OpeningCashRequirement:
    """Produce one native requirement from an actual, non-dry verified ENTRY.

    All three external anchors are mandatory and passed unchanged to public v2
    replay and the reservation factory. No clock, source, ID, ledger, available
    balance or policy is changed. This does not perform a joint cash fence.

    Raises:
        ValueError: evidence, entry, source/pool binding or native amount is invalid.
    """
    return OpeningCashRequirement(
        *_derive(
            data,
            expected_context_hash=expected_context_hash,
            expected_release_sha256=expected_release_sha256,
            expected_record_bytes=expected_record_bytes,
        ),
        data,
        expected_context_hash,
        expected_release_sha256,
        expected_record_bytes,
    )


def rederived_native_amount(held: OpeningCashRequirement, epoch: OpeningCashRequirement) -> Decimal:
    """A held ENTRY's native opening cash, derived again at another ENTRY's financial epoch.

    The hold keeps its own instrument, quantity, approved price, side, original
    order kind and paying pool; every financial source, the book terms and the
    decision time come from ``epoch``'s stored original. Both are checked values
    (construction replays their evidence); the caller binds them to its own owned
    originals and charges the larger of this and the hold's original amount.

    Raises:
        ValueError: the releases differ, or the epoch lacks a source the hold needs
            (its instrument, mark, fee row, exactly its paying pool, a fresh index).
    """
    if type(held) is not OpeningCashRequirement or type(epoch) is not OpeningCashRequirement:
        raise TypeError("re-derivation needs two checked opening cash requirements")
    if held.expected_release_sha256 != epoch.expected_release_sha256:
        raise ValueError("a hold of another release cannot be re-derived")
    if held.paying_pool.book is not epoch.paying_pool.book:
        raise ValueError("a hold is re-derived only at an epoch of its own book")
    original = DecisionContextV2.from_bytes(
        held.context_bytes, expected_context_hash=held.expected_context_hash
    ).payload.decision
    current = DecisionContextV2.from_bytes(
        epoch.context_bytes, expected_context_hash=epoch.expected_context_hash
    ).payload.decision
    view = held.reservation_spec.original
    return _budget(
        current.inputs,
        current.policy.book_terms.restore(),
        key=view.key,
        quantity=view.quantity,
        entry_price=view.entry_price,
        side=view.direction,
        order_kind=original.intent.order_kind,
        pool=held.paying_pool,
    )[3]
