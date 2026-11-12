"""Nonflat recovery DATA refusal controls, not an issued native S9 positive.

The existing execution fixture produces its real matched fills and verified
cover. These tests use that image only to exercise the new decoder/refusal
boundary. They never replace the required same-Writer native PAPER census,
receiver retirement or the operating/reopen integration test.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from typing import cast

import pytest
from pydantic import TypeAdapter

from tests.unit.execution.e12_support import TRADE_ID, filled_rig
from tests.unit.risk.input_support import make_reservation
from trader.execution.protection import Cover, ProtectionStatus
from trader.risk.memory_store import AdmissionStamp
from trader.risk.native_paper import NativePaperMachineSnapshot
from trader.store.repos.paper import _NativeFlatHistory
from trader.store.repos.paper_protection import NativePaperProtectionCensus
from trader.sys.service.paper_recovery import (
    NativePaperRecoveryObservation,
    NativePaperRecoveryUnavailableError,
    _nonflat_covers,
    _working_reservation_data,
    recovery_book_facts,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_machine import EvidenceSource, OrderRecord, OrderState, PendingOp
from trader_domain.paper_ports import PaperIntentContext
from trader_domain.risk_book import RiskScope
from trader_domain.risk_inputs import PaperWorkingEntry, WorkingEntryState
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationItem,
    ReservationLedger,
    ReservationPhase,
    ReservationSpec,
    apply_fill,
    confirm_terminal,
    empty_ledger,
    mark_dispatched,
    mark_unknown,
    reservation_views,
    reserve,
)
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

PUBLICATION = "a" * 64


def _image(cover: Cover) -> bytes:
    return canonical_bytes(loads_strict(TypeAdapter(Cover).dump_json(cover)))


@pytest.fixture(scope="module")
def verified_cover_image() -> bytes:
    rig = filled_rig()
    assert asyncio.run(rig.desk.protect(rig.binding, rig.fills)) is ProtectionStatus.VERIFIED
    return _image(rig.desk.cover(TRADE_ID))


def _census(image: bytes) -> NativePaperProtectionCensus:
    return NativePaperProtectionCensus(
        PUBLICATION, ((TRADE_ID, sha256(image).hexdigest(), image),), (), ()
    )


def _observation(
    census: NativePaperProtectionCensus | None,
) -> NativePaperRecoveryObservation:
    # Intentionally no actual history/read witness. Even well-formed checkpoint
    # DATA below MUST NOT be sufficient to call the original recovery math.
    return NativePaperRecoveryObservation(
        _NativeFlatHistory((), (), None, None, (0, 0)),
        NativePaperMachineSnapshot(PUBLICATION, "b" * 64, (), (), ()),
        AdmissionStamp(RiskBook.PAPER, 0, "c" * 64),
        (),
        (),
        (),
        (),
        0,
        census,
    )


def test_checkpoint_data_roundtrip_never_supplies_the_original_physical_census(
    verified_cover_image: bytes,
) -> None:
    observed = _observation(_census(verified_cover_image))
    decoded = _nonflat_covers(observed)
    assert len(decoded) == 1
    assert _image(decoded[0]) == verified_cover_image
    with pytest.raises(NativePaperRecoveryUnavailableError, match="COMPLETE_PHYSICAL_CENSUS"):
        recovery_book_facts(observed)


def test_nonflat_requires_the_original_optional_census_instead_of_empty_default() -> None:
    with pytest.raises(NativePaperRecoveryUnavailableError, match="PROTECTION_CENSUS_REQUIRED"):
        _nonflat_covers(_observation(None))


@pytest.mark.parametrize("changed", ["publication", "primary_debt", "dispatch_debt"])
def test_original_protection_debts_and_current_publication_are_required(
    verified_cover_image: bytes,
    changed: str,
) -> None:
    census = _census(verified_cover_image)
    if changed == "publication":
        census = replace(census, publication_id="d" * 64)
    elif changed == "primary_debt":
        census = replace(census, pending_primary=((PUBLICATION, 0),))
    else:
        dispatch = DispatchKey("ti_" + "0" * 26, DispatchPurpose.PROTECT_STOP, 0, 0)
        census = replace(census, unresolved_dispatches=(dispatch,))
    with pytest.raises(NativePaperRecoveryUnavailableError, match="PROTECTION_CLOSURE_REQUIRED"):
        _nonflat_covers(_observation(census))


@pytest.mark.parametrize("changed", ["empty", "duplicate", "hash", "trade"])
def test_checkpoint_census_cannot_drop_duplicate_or_relabel_original_images(
    verified_cover_image: bytes,
    changed: str,
) -> None:
    census = _census(verified_cover_image)
    cell = census.checkpoints[0]
    checkpoints: tuple[tuple[str, str, bytes], ...]
    if changed == "empty":
        checkpoints = ()
    elif changed == "duplicate":
        checkpoints = (cell, cell)
    elif changed == "hash":
        checkpoints = ((cell[0], "d" * 64, cell[2]),)
    else:
        checkpoints = (("trd_changed", cell[1], cell[2]),)
    with pytest.raises(NativePaperRecoveryUnavailableError):
        _nonflat_covers(_observation(replace(census, checkpoints=checkpoints)))


@pytest.mark.parametrize(
    "status",
    [
        ProtectionStatus.PENDING,
        ProtectionStatus.MISSING,
        ProtectionStatus.UNKNOWN,
        ProtectionStatus.CLOSING,
        ProtectionStatus.FLAT,
    ],
)
def test_nonclosed_or_inconsistent_cover_never_becomes_recovered_protection(
    verified_cover_image: bytes,
    status: ProtectionStatus,
) -> None:
    cover = TypeAdapter(Cover).validate_json(verified_cover_image, strict=True)
    changed = _image(replace(cover, status=status))
    with pytest.raises(NativePaperRecoveryUnavailableError, match="CURRENT_COVER_REQUIRED"):
        _nonflat_covers(_observation(_census(changed)))


def test_cover_retry_debt_is_not_cleared_by_a_verified_status(verified_cover_image: bytes) -> None:
    cover = TypeAdapter(Cover).validate_json(verified_cover_image, strict=True)
    changed = _image(replace(cover, retry_pending=True))
    with pytest.raises(NativePaperRecoveryUnavailableError, match="CURRENT_COVER_REQUIRED"):
        _nonflat_covers(_observation(_census(changed)))


def test_foreign_census_is_rejected_before_any_donated_field() -> None:
    class Donated:
        def __getattribute__(self, name: str) -> object:
            raise AssertionError(f"a donated census field was read: {name}")

    observed = _observation(cast("NativePaperProtectionCensus", Donated()))
    with pytest.raises(NativePaperRecoveryUnavailableError, match="PROTECTION_CLOSURE_REQUIRED"):
        _nonflat_covers(observed)


type _WorkingData = tuple[
    DispatchKey, OrderRecord, PaperIntentContext, ReservationItem, PaperWorkingEntry
]


def _working_data(*, partial: bool) -> _WorkingData:
    """Use original domain transitions as DATA, never an issued QUERY or fill."""
    original = make_reservation(
        quantity=Decimal(2),
        entry_price=Decimal(10),
        stop_price=Decimal(9),
        margin=Decimal(100),
        trade_ref=None,
    )
    key = DispatchKey(original.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    client = client_id(key, ClientIdRole.ENT, BookLetter.PAPER, ContractVenue.USD_M, 0)
    binding = OrderBinding(RiskBook.PAPER, original.key, original.trade_ref, client)
    ledger = reserve(
        empty_ledger(RiskBook.PAPER),
        ReservationSpec(original, RiskScope.of_venue(VenueId.BINANCE)),
    ).ledger
    ledger = mark_dispatched(
        ledger,
        original.reservation_id,
        ReservationEvent(ReservationEventKind.DISPATCH, "q3-send", binding, None, "a" * 64),
    ).ledger
    if partial:
        ledger = apply_fill(
            ledger,
            original.reservation_id,
            ReservationEvent(
                ReservationEventKind.FILL, "q3-fill-data", binding, Fraction(1), "b" * 64
            ),
        ).ledger
    filled = Decimal(1 if partial else 0)
    order = OrderRecord(
        scope=VenueScope(
            book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        ),
        key=original.key,
        family=ContractFamily.CRYPTO_PERPETUAL,
        client_id=client,
        quantity=original.quantity,
        settle_window_ns=0,
        fills_cursor=None,
        pre_dispatch_position=None,
        state=OrderState.PARTIALLY_FILLED if partial else OrderState.ACKED,
        cumulative_quantity=filled,
        order_id="q3-native-order-data",
        last_source=EvidenceSource.QUERY,
    )
    context = PaperIntentContext(
        dispatch_key=key,
        origin="MANUAL",
        limit_set_hash=None,
        verdict_id=None,
        reservation_id=original.reservation_id,
        strategy_version_id=None,
        decision_id=None,
    )
    working = PaperWorkingEntry(
        symbol=original.symbol,
        venue=original.venue,
        direction=original.direction,
        quantity=original.quantity - filled,
        native_order_kind="LIMIT",
        price_basis="ORDER_LIMIT",
        native_price_bound=original.entry_price,
        price=original.entry_price,
        stop_price=original.stop_price,
        client_order_id=client,
        trade_ref=original.trade_ref,
        state=WorkingEntryState.WORKING,
    )
    return key, order, context, ledger.items[0], working


@pytest.mark.parametrize("partial", [False, True])
def test_working_data_preserves_original_reserved_margin_and_never_grants_s9(
    partial: bool,
) -> None:
    data = _working_data(partial=partial)
    reservation = data[3]
    ledger = ReservationLedger(book=RiskBook.PAPER, items=(reservation,))
    before = reservation_views(ledger)
    _working_reservation_data(*data)
    assert reservation_views(ledger) == before
    assert before.blocks_new_increases
    assert before.views[0].quantity == Decimal(2)
    assert before.views[0].margin == Decimal(100)
    assert reservation.phase is ReservationPhase.DISPATCHED
    assert reservation.known_filled_units == Fraction(1 if partial else 0)
    assert reservation.unfilled_units == Fraction(1 if partial else 2)
    assert reservation.retained_units == Fraction(2)
    # An internally consistent QUERY DATA word is not an original physical read.
    with pytest.raises(NativePaperRecoveryUnavailableError, match="COMPLETE_PHYSICAL_CENSUS"):
        recovery_book_facts(_observation(None))


@pytest.mark.parametrize(
    "changed", ["sent", "unknown", "accepted_pending", "cancel", "rest", "no_order_id", "key"]
)
def test_working_data_rejects_unverified_machine_or_pending_order(changed: str) -> None:
    key, order, context, reservation, working = _working_data(partial=False)
    if changed == "sent":
        order = replace(order, state=OrderState.SENT)
    elif changed == "unknown":
        order = replace(order, state=OrderState.UNKNOWN)
    elif changed == "accepted_pending":
        order = replace(order, state=OrderState.ACCEPTED_PENDING)
    elif changed == "cancel":
        order = replace(order, pending_op=PendingOp.CANCEL)
    elif changed == "rest":
        order = replace(order, last_source=EvidenceSource.REST)
    elif changed == "no_order_id":
        order = replace(order, order_id=None)
    else:
        key = replace(key, attempt=1)
    with pytest.raises(NativePaperRecoveryUnavailableError, match="WORKING_QUERY_DATA_REQUIRED"):
        _working_reservation_data(key, order, context, reservation, working)


@pytest.mark.parametrize("changed", ["context", "quantity", "direction", "stop", "trade", "state"])
def test_working_data_rejects_lost_or_relabelled_remainder(changed: str) -> None:
    key, order, context, reservation, working = _working_data(partial=True)
    if changed == "context":
        context = context.model_copy(update={"reservation_id": "another-reservation"})
    elif changed == "quantity":
        working = working.model_copy(update={"quantity": Decimal(2)})
    elif changed == "direction":
        working = working.model_copy(update={"direction": PositionDirection.SHORT})
    elif changed == "stop":
        working = working.model_copy(update={"stop_price": Decimal(8)})
    elif changed == "trade":
        working = working.model_copy(update={"trade_ref": TRADE_ID})
    else:
        working = working.model_copy(update={"state": WorkingEntryState.UNKNOWN})
    with pytest.raises(NativePaperRecoveryUnavailableError, match="WORKING_"):
        _working_reservation_data(key, order, context, reservation, working)


@pytest.mark.parametrize("changed", ["terminal", "unknown", "missing_fill"])
def test_working_data_never_adopts_a_released_or_unaccounted_reservation(changed: str) -> None:
    key, order, context, reservation, working = _working_data(partial=True)
    binding = reservation.binding
    assert binding is not None
    ledger = ReservationLedger(book=RiskBook.PAPER, items=(reservation,))
    if changed == "missing_fill":
        reservation = replace(reservation, events=reservation.events[:1])
    else:
        event = ReservationEvent(
            ReservationEventKind.TERMINAL
            if changed == "terminal"
            else ReservationEventKind.UNKNOWN,
            "q3-obligation",
            binding,
            Fraction(1) if changed == "terminal" else None,
            "c" * 64,
        )
        apply = confirm_terminal if changed == "terminal" else mark_unknown
        reservation = apply(ledger, reservation.spec.original.reservation_id, event).ledger.items[0]
    with pytest.raises(
        NativePaperRecoveryUnavailableError, match="WORKING_RESERVATION_CONSERVATION_REQUIRED"
    ):
        _working_reservation_data(key, order, context, reservation, working)


@pytest.mark.parametrize("index", [0, 1, 2, 3, 4])
def test_working_data_rejects_foreign_members_before_their_fields(index: int) -> None:
    class Donated:
        def __getattribute__(self, name: str) -> object:
            raise AssertionError(f"foreign working DATA field was consumed: {name}")

    members: list[object] = list(_working_data(partial=False))
    members[index] = Donated()
    with pytest.raises(NativePaperRecoveryUnavailableError, match="WORKING_DATA_TYPES_REQUIRED"):
        _working_reservation_data(*cast("_WorkingData", tuple(members)))
