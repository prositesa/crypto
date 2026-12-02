"""OBSERVE-RESERVED-NOT-SENT-20261121: the flat market observation covers committed reservations.

After the intake commits an approved decision, the book holds its reservation but no PRIMARY
order yet. The measured refusal (DIAG-PATHNEXT-a80202b3-B) was only ``reservation_items= 1``;
every other part of the empty cut was empty. The flat path's refusal-only check now accepts a
book whose only non-empty part is committed, never-dispatched reservations, and still refuses a
reservation that was dispatched (an order left), as well as every other non-flat part.
"""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from pydantic import TypeAdapter

from tests.unit.risk.input_support import make_reservation
from tests.unit.risk.test_paper_native_inputs import native_source
from trader.risk.native_paper import NativePaperMachineSnapshot
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
    _cut_reservations_still_reserved,
    _reserved_margin,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_book import RiskScope
from trader_domain.risk_inputs import NativePaperSourceV2
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationLedger,
    ReservationPhase,
    ReservationSpec,
    empty_ledger,
    expire,
    mark_dispatched,
    reservation_views,
    reserve,
)
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader_domain.paper_financial import PaperPoolLedger

_PUBLICATION = "b" * 64
_ORIGINAL = make_reservation()
_SPEC = ReservationSpec(_ORIGINAL, RiskScope.of_venue(VenueId.BINANCE))


def _source(ledger: ReservationLedger) -> NativePaperSourceV2:
    raw = canonical_bytes(loads_strict(TypeAdapter(ReservationLedger).dump_json(ledger)))
    return NativePaperSourceV2(
        version=2,
        economic_source=native_source(),
        economic_event_id="a" * 64,
        economic_audit_sequence=1,
        risk_publication_id=_PUBLICATION,
        risk_revision=0,
        risk_audit_head="0" * 64,
        risk_ledger_json=raw.decode("ascii"),
    )


def _check(ledger: ReservationLedger) -> None:
    machine = NativePaperMachineSnapshot(_PUBLICATION, "c" * 64, (), (), ())
    checker = SimpleNamespace(
        _check_unexposed_market_source=NativePaperFinancialSource._check_unexposed_market_source
    )
    NativePaperFinancialSource._check_flat_market_source(
        cast("NativePaperFinancialSource", checker), _source(ledger), machine
    )


def _reserved() -> ReservationLedger:
    ledger = reserve(empty_ledger(RiskBook.PAPER), _SPEC).ledger
    (item,) = ledger.items
    assert item.phase is ReservationPhase.RESERVED
    return ledger


def test_a_book_with_only_a_committed_undispatched_reservation_is_observed_flat() -> None:
    _check(empty_ledger(RiskBook.PAPER))
    _check(_reserved())


def test_a_never_dispatched_reservation_that_expired_is_still_observed_flat() -> None:
    """Measured DIAG-PATHNEXT-8dbc6d80-B: the recheck's expiry tombstoned the approval's
    never-dispatched reservation, and its fresh re-read observation was refused. The EXPIRED
    tombstone carries no exposure; the observation leaves it exactly as committed."""
    expired = expire(_reserved(), _ORIGINAL.valid_until_utc_ns)
    assert expired.changed
    (item,) = expired.ledger.items
    assert item.phase is ReservationPhase.EXPIRED
    _check(expired.ledger)


def test_a_dispatched_reservation_is_still_refused_by_the_flat_path() -> None:
    binding = OrderBinding(_ORIGINAL.book, _ORIGINAL.key, _ORIGINAL.trade_ref, "primary-0")
    event = ReservationEvent(ReservationEventKind.DISPATCH, "dispatch", binding, None, "a" * 64)
    dispatched = mark_dispatched(_reserved(), _ORIGINAL.reservation_id, event)
    assert dispatched.changed
    (item,) = dispatched.ledger.items
    assert item.phase is ReservationPhase.DISPATCHED
    with pytest.raises(
        NativePaperFinancialUnavailableError, match="PAPER_FLAT_MARKET_COMPLETE_EMPTY_CUT_REQUIRED"
    ):
        _check(dispatched.ledger)


def test_a_cut_computed_with_the_reservation_keeps_its_exact_margin_while_it_stays_reserved() -> (
    None
):
    """Measured DIAG-PATHNEXT-409fdcbc-B: the observation before TX1 read a cut that the
    pre-recheck observation had computed with the committed reservation, "pools= [('USD_M',
    'USDT', '0', '0', '82.76', '0', '0')]" with the item still RESERVED, and the flat check
    refused it. That margin is the committed reservation's own (OBSERVE-RESERVED-NOT-SENT:
    "the reservations and their margin stay exactly as committed"). The cut's undispatched
    margin must equal the margin its own reservations derive, and each of them must still be a
    RESERVED never-dispatched approval; an expired one still refuses (the open
    EXPIRY-REPUBLISHES-ECONOMIC defect). Mutant: derive no margin -> RED."""
    reserved = _reserved()
    pool = cast(
        "PaperPoolLedger",
        SimpleNamespace(segment=ContractVenue.USD_M, venue=VenueId.BINANCE, asset="USDT"),
    )
    (view,) = reservation_views(reserved).views
    assert view.margin > 0
    assert _reserved_margin(reserved, pool) == view.margin
    assert _reserved_margin(empty_ledger(RiskBook.PAPER), pool) == Decimal(0)
    assert _cut_reservations_still_reserved(reserved, reserved)
    assert _cut_reservations_still_reserved(empty_ledger(RiskBook.PAPER), reserved)
    expired = expire(reserved, _ORIGINAL.valid_until_utc_ns).ledger
    assert not _cut_reservations_still_reserved(reserved, expired)
