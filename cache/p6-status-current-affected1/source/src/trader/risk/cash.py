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
from hashlib import sha256
from math import gcd

from trader.risk.reservations import reservation_spec_from_context
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    PositionDirection,
)
from trader_domain.paper_financial import (
    PaperFinancialCut,
    PaperReservationSettlement,
    native_paper_projection,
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
from trader_domain.risk_replay import DecisionContextV3, decode_decision_context
from trader_domain.risk_reservations import ReservationItem, ReservationPhase, ReservationSpec
from trader_domain.risk_verify import approval_pool_requirement_usd
from trader_domain.venue_core import CoreOrder
from trader_domain.venue_models import OrderStatus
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
    context = decode_decision_context(data, expected_context_hash=expected_context_hash)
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
    sources = {
        "accounts": raw["accounts"],
        "instruments": raw["instruments"],
        "markets": raw["markets"],
        "fees": raw["fees"],
        "brackets": raw["brackets"],
        "coin_mappings": raw["coin_mappings"],
        "book_terms": original.policy.book_terms.model_dump(warnings="error"),
        "release_sha256": context.payload.release_sha256,
    }
    if inputs.native_paper is not None:
        sources["native_paper"] = raw["native_paper"]
    projection = canonical_json(sources).encode("ascii")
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
    original = decode_decision_context(
        held.context_bytes, expected_context_hash=held.expected_context_hash
    ).payload.decision
    current = decode_decision_context(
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


@dataclass(frozen=True, slots=True)
class NativePendingOverlap:
    """One exact already-debited native pending order, not source or dispatch authority."""

    reservation_id: str
    order_id: str
    pending_units: Fraction
    native_initial_margin: Fraction
    charged_hold: Decimal
    credited_native: Fraction
    source_utc_ns: int
    source_cut_sha256: str


def native_paper_pending_overlap(
    context: DecisionContextV3,
    pool: PayingPool,
    retained: ReservationItem,
    charged_hold: Decimal,
) -> NativePendingOverlap | None:
    """Overlap only a uniquely matched pending IM with its complete retained H1 hold.

    The owner must separately prove the hold's original context/release/history.
    Missing/foreign orders keep their full native debit. Ambiguous or stale
    identity/units/source bindings refuse; posted collateral is never credited.
    """
    if type(context) is not DecisionContextV3 or type(retained) is not ReservationItem:
        raise TypeError("native overlap requires exact context and retained H1 item")
    if pool.book is not RiskBook.PAPER or type(charged_hold) is not Decimal:
        raise ValueError("native overlap requires original PAPER native-money units")
    if not charged_hold.is_finite() or charged_hold < 0:
        raise ValueError("native overlap requires a nonnegative original charged hold")
    context = DecisionContextV3.from_bytes(
        context.to_bytes(), expected_context_hash=context.context_hash
    )
    projection = native_paper_projection(context.payload.native_paper)
    cut = projection.cut
    view = retained.spec.original
    if (view.book, view.venue, view.margin_asset) != (pool.book, pool.segment, pool.asset):
        return None
    matches = tuple(row for row in cut.settlements if row.reservation_id == view.reservation_id)
    if not matches:
        return None
    if len(matches) != 1:
        raise ValueError("native pending overlap has ambiguous reservation settlement")
    settlement = matches[0]
    originals = tuple(
        item
        for item in cut.inputs.reservation_ledger.items
        if item.spec.original.reservation_id == view.reservation_id
    )
    if originals != (retained,) or retained.conflicts:
        raise ValueError("native pending overlap changes original H1 state or source")
    if retained.retained_units == 0 or settlement.pending == 0:
        return None
    if retained.phase not in {ReservationPhase.DISPATCHED, ReservationPhase.UNKNOWN}:
        raise ValueError("native pending overlap lacks its original dispatched phase")
    if retained.binding is None or settlement.key != view.key or len(settlement.order_ids) != 1:
        raise ValueError("native pending overlap lacks unique native order binding")
    order = _overlap_order(cut, pool, retained, settlement)
    remaining = Fraction(settlement.pending)
    amount = _overlap_margin(cut, pool, view.key, order)
    if context.payload.decision.inputs.now_utc_ns != cut.inputs.utc_ns:
        raise ValueError("native pending overlap changes its captured epoch")
    return NativePendingOverlap(
        view.reservation_id,
        order.order_id,
        remaining,
        amount,
        charged_hold,
        min(amount, Fraction(charged_hold)),
        cut.inputs.utc_ns,
        sha256(context.payload.native_paper.cut_json.encode("utf-8")).hexdigest(),
    )


def _overlap_order(
    cut: PaperFinancialCut,
    pool: PayingPool,
    retained: ReservationItem,
    settlement: PaperReservationSettlement,
) -> CoreOrder:
    view = retained.spec.original
    found = tuple(
        (record, order)
        for state in cut.states
        for record in state.engines
        for order in record.orders
        if order.order_id == settlement.order_ids[0] and record.profile.key == view.key
    )
    if len(found) != 1:
        raise ValueError("native pending overlap has no unique source order")
    record, order = found[0]
    binding = retained.binding
    if binding is None:
        raise ValueError("native pending overlap lost its source binding")
    remaining = Fraction(order.request.quantity) - sum(
        (Fraction(fill.quantity) for fill in order.fills), Fraction(0)
    )
    if (
        binding.book is not pool.book
        or binding.key != view.key
        or binding.client_order_id != order.request.client_id
        or record.profile.margin_asset != pool.asset
        or order.request.reduce_only
        or order.request.price is None
        or order.status not in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
        or settlement.dispatch_keys != (order.request.dispatch_key,)
        or Fraction(settlement.pending) != remaining
        or remaining != retained.unfilled_units
        or Fraction(settlement.executed) != retained.known_filled_units
    ):
        raise ValueError("native pending overlap changes order, units or paying pool")
    return order


def _overlap_margin(
    cut: PaperFinancialCut, pool: PayingPool, key: InstrumentKey, order: CoreOrder
) -> Fraction:
    pools = tuple(
        row
        for row in cut.pools
        if (row.venue, row.segment, row.asset) == (pool.venue, pool.segment, pool.asset)
    )
    if len(pools) != 1:
        raise ValueError("native pending overlap has no unique original cash pool")
    parts = tuple(
        part
        for part in pools[0].pending_margin_terms.parts
        if part.component_id == "PENDING:" + key.text + ":" + order.order_id
    )
    if len(parts) != 1:
        raise ValueError("native pending overlap has no unique original margin component")
    part = parts[0]
    if (
        part.source_id != order.order_id
        or part.source_utc_ns != order.updated_ns
        or part.prefix_sha256 != cut.transition_sha256
        or part.unit != pool.asset
        or part.sign != 1
        or part.native_amount < 0
    ):
        raise ValueError("native pending overlap changes original margin provenance")
    return Fraction(part.native_amount)
