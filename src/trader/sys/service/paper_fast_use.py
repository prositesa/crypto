"""Read original PAPER FAST accounting without refreshing it or valuing trades.

The native financial cut already owns day-opening equity and FAST realised cash
(including its actual fees/funding). It does not yet own a complete trade census:
its net positions have no trade reference, and its reservations have no budget
class. The separate census below is therefore required, never inferred from the
number of positions/orders and never defaulted to zero. These are read DATA;
native same-writer custody and current-cut admission remain with the PAPER owner.
"""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from pydantic import TypeAdapter

from trader_domain.paper_cash import PaperCashAmount, cash_fraction, scalar400_exact
from trader_domain.risk_inputs import (
    FastBookUse,
    NativePaperDataSource,
    NativePaperSource,
    NativePaperSourceV2,
    Reference,
    TradeId,
)
from trader_domain.risk_intent import IntentId, RiskBook

_ENTRY_REFS = TypeAdapter(tuple[IntentId | TradeId | Reference, ...])


class PaperFastUseUnavailableError(ValueError):
    """An actual operand/bound is unavailable; never an empty FAST book."""


@dataclass(frozen=True, slots=True)
class PaperFastUseBounds:
    """Explicit caller allocations for this read, not financial limits."""

    max_venues: int
    max_open_trades: int
    max_cash_nodes: int
    max_source_chars: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value <= 0
            for value in (
                self.max_venues,
                self.max_open_trades,
                self.max_cash_nodes,
                self.max_source_chars,
            )
        ):
            raise ValueError("PAPER_FAST_EXPLICIT_POSITIVE_READ_BOUNDS_REQUIRED")


@dataclass(frozen=True, slots=True)
class PaperFastTradeCensus:
    """Required complete original open/working/reserved FAST-trade projection.

    The original PAPER journal producer must classify by accepted intent/authority,
    retain in-flight entries, and deduplicate one trade across positions, orders
    and reservations. ``entry_refs`` keeps the producer's original accepted intent,
    reservation or published trade identity, without minting or translating IDs.
    It is the complete census, including an explicit
    empty tuple only when the actual journal proved it. ``source_sha256`` binds the
    same NativePaperDataSource (including V2 risk reservations), and the observed
    stamp must be the cut's original stamp. This value grants no native authority.
    """

    source_sha256: str
    as_of_utc_ns: int
    entry_refs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PaperFastFinancials:
    """The already-accounted daily cash operands; no trade-count claim."""

    source_sha256: str
    as_of_utc_ns: int
    day_start_utc_ns: int
    day_loss_usd: Decimal
    day_start_equity_usd: Decimal


def _source_size(source: NativePaperDataSource) -> int:
    economic = source.economic_source if isinstance(source, NativePaperSourceV2) else source
    texts = [economic.cut_json, economic.policy_json]
    if isinstance(source, NativePaperSourceV2):
        texts.append(source.risk_ledger_json)
        if source.recheck is not None:
            texts.extend((source.recheck.prior_answer_json, source.recheck.prior_record_json))
    return sum(len(text) for text in texts)


def paper_fast_financials(
    source: NativePaperDataSource, *, bounds: PaperFastUseBounds
) -> PaperFastFinancials:
    """Project one complete canonical cut and preserve its committed UTC stamp.

    Per-venue realised losses are floored at zero before summing, as in the
    existing FAST aggregate. Exact cash fractions are added before converting
    once through the original exact scalar codec. Unrepresentable cash stays an
    explicit error; no rounding, quote, current mark or clock is introduced.
    """
    if type(source) not in {NativePaperSource, NativePaperSourceV2}:
        raise TypeError("PAPER_FAST_ORIGINAL_NATIVE_SOURCE_REQUIRED")
    if type(bounds) is not PaperFastUseBounds:
        raise TypeError("PAPER_FAST_EXPLICIT_READ_BOUNDS_REQUIRED")
    if _source_size(source) > bounds.max_source_chars:
        raise PaperFastUseUnavailableError("PAPER_FAST_SOURCE_READ_BOUND_EXCEEDED")
    economic = source.economic_source if isinstance(source, NativePaperSourceV2) else source
    cut, policy = economic.validated_originals()
    venues = cut.account_graph.venues
    if len(venues) > bounds.max_venues:
        raise PaperFastUseUnavailableError("PAPER_FAST_VENUE_READ_BOUND_EXCEEDED")
    expected = {row.profile.capabilities.scope.venue_id for row in policy.instruments}
    if cut.account_graph.book is not RiskBook.PAPER or {v.venue for v in venues} != expected:
        raise PaperFastUseUnavailableError("PAPER_FAST_COMPLETE_BOOK_CUT_REQUIRED")
    if (
        sum(
            len(value.nodes)
            for venue in venues
            for value in (venue.day_start_equity_usd, venue.fast_realized_pnl_usd)
            if type(value) is PaperCashAmount
        )
        > bounds.max_cash_nodes
    ):
        raise PaperFastUseUnavailableError("PAPER_FAST_CASH_READ_BOUND_EXCEEDED")
    loss = sum(
        (max(Fraction(0), -cash_fraction(v.fast_realized_pnl_usd)) for v in venues),
        Fraction(0),
    )
    equity = sum((cash_fraction(v.day_start_equity_usd) for v in venues), Fraction(0))
    if equity < 0:
        raise PaperFastUseUnavailableError("PAPER_FAST_DAY_OPENING_EQUITY_NEGATIVE")
    return PaperFastFinancials(
        source.sha256,
        cut.inputs.utc_ns,
        cut.day_start_utc_ns,
        scalar400_exact(loss),
        scalar400_exact(equity),
    )


def paper_fast_trade_census(
    source: NativePaperDataSource, *, bounds: PaperFastUseBounds
) -> PaperFastTradeCensus:
    """Derive only the complete census actually carried by the original source.

    V2 proves an empty book when both its book-wide admission ledger and complete
    native holdings/working entries are empty. A nonempty ledger cannot be counted
    from retained units: FULL fills retain tombstones after CLOSE, while an unsent
    reservation lacks the original accepted intent's FAST/OPEN/ADD classification.
    Those cases require the native owner's same-capture receipts/machine read.
    """
    financials = paper_fast_financials(source, bounds=bounds)
    if type(source) is not NativePaperSourceV2:
        raise PaperFastUseUnavailableError("PAPER_FAST_COMPLETE_TRADE_CENSUS_REQUIRED:NATIVE_V2")
    cut, _policy = source.economic_source.validated_originals()
    if source.reservation_ledger.items or any(
        venue.positions or venue.pending_entries for venue in cut.account_graph.venues
    ):
        raise PaperFastUseUnavailableError(
            "PAPER_FAST_COMPLETE_TRADE_CENSUS_REQUIRED:ACCEPTED_INTENT_MACHINE_SNAPSHOT"
        )
    return PaperFastTradeCensus(financials.source_sha256, financials.as_of_utc_ns, ())


def paper_fast_book_use(
    source: NativePaperDataSource,
    *,
    census: PaperFastTradeCensus | None,
    bounds: PaperFastUseBounds,
) -> FastBookUse:
    """Produce the L0 input only with complete, original same-cut trade facts.

    Missing census is deliberately visible. The owner can expose UNKNOWN/None at
    its existing collector boundary, retaining this reason; it cannot substitute
    an empty tuple, a position count or an observation stamped at read time.
    """
    financials = paper_fast_financials(source, bounds=bounds)
    if census is None:
        census = paper_fast_trade_census(source, bounds=bounds)
    if type(census) is not PaperFastTradeCensus:
        raise TypeError("PAPER_FAST_TYPED_TRADE_CENSUS_REQUIRED")
    if (
        type(census.source_sha256) is not str
        or census.source_sha256 != financials.source_sha256
        or type(census.as_of_utc_ns) is not int
        or census.as_of_utc_ns != financials.as_of_utc_ns
    ):
        raise PaperFastUseUnavailableError("PAPER_FAST_TRADE_CENSUS_CUT_CHANGED")
    if type(census.entry_refs) is not tuple or len(census.entry_refs) > bounds.max_open_trades:
        raise PaperFastUseUnavailableError("PAPER_FAST_TRADE_CENSUS_READ_BOUND_EXCEEDED")
    refs = _ENTRY_REFS.validate_python(census.entry_refs, strict=True)
    if len(set(refs)) != len(refs):
        raise PaperFastUseUnavailableError("PAPER_FAST_TRADE_CENSUS_DUPLICATE")
    return FastBookUse(
        open_trades=len(refs),
        day_loss_usd=financials.day_loss_usd,
        day_start_equity_usd=financials.day_start_equity_usd,
        as_of_utc_ns=financials.as_of_utc_ns,
    )
