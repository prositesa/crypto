"""Actual configured native model overlap, without live venue capability claims."""

from collections.abc import Callable
from decimal import Decimal

import pytest

from tests.unit.paper import order as paper_order
from tests.unit.paper import profile as paper_profile
from tests.unit.sim import core, frame, order, profile
from tests.unit.sim.test_venue_core import _conditional
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_core import VenueCore, VenueRefusal
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoStatus,
    AlgoType,
    CapabilityStatus,
    ConditionalStore,
    VenueCapabilities,
)
from trader_domain.venue_profile import VenueProfile


def _stop_request(
    configured: VenueProfile, serial: int, trigger: str, *, close_position: bool
) -> AlgoRequest:
    """Use the existing native conditional builder with distinct owned stop IDs."""
    key = DispatchKey("ti_" + "0" * 25 + str(serial), DispatchPurpose.PROTECT_STOP, 0, 0)
    book = (
        BookLetter.PAPER
        if configured.capabilities.scope.book is RiskBook.PAPER
        else BookLetter.SIMULATION
    )
    request = _conditional(
        configured,
        serial,
        side=Side.SELL,
        algo_type=AlgoType.STOP_MARKET,
        trigger=trigger,
        quantity=None if close_position else "1",
        reduce_only=not close_position,
        cid=client_id(key, ClientIdRole.STP, book, configured.key.segment, 0),
    )
    return AlgoRequest.model_validate(request.model_copy(update={"dispatch_key": key}), strict=True)


@pytest.mark.parametrize("configured", [profile, paper_profile], ids=["simulation", "paper"])
@pytest.mark.parametrize("close_position", [False, True], ids=["reduce-only", "close-position"])
def test_same_native_engine_keeps_old_stop_while_new_reducing_stop_coexists(
    configured: Callable[[], VenueProfile], close_position: bool
) -> None:
    supplied = configured()
    original_profile = canonical_bytes(supplied.model_dump(mode="json"))
    engine, _clock = core(supplied)
    engine.observe(frame())
    entry = (
        paper_order(engine.profile)
        if supplied.capabilities.scope.book is RiskBook.PAPER
        else order(engine.profile)
    )
    filled = engine.accept(entry)
    assert filled.status is OrderStatus.FILLED
    assert engine.quantity == Decimal(1)
    initial = engine.export_state()
    assert VenueCore.reducing_stop_coexistence(engine.profile) is CapabilityStatus.VERIFIED
    assert engine.export_state() == initial
    old_request = _stop_request(engine.profile, 2, "90", close_position=close_position)
    new_request = _stop_request(engine.profile, 3, "95", close_position=close_position)
    old = engine.conditional(old_request)
    assert old.status is AlgoStatus.NEW
    new = engine.conditional(new_request)
    assert new.status is AlgoStatus.NEW
    assert new.algo_id != old.algo_id
    assert new.request.client_id != old.request.client_id
    assert engine.algos[old.algo_id] is old
    assert engine.algos[new.algo_id] is new
    assert {row.algo_id for row in engine.algos.values() if row.status is AlgoStatus.NEW} == {
        old.algo_id,
        new.algo_id,
    }
    assert engine.quantity == Decimal(1)
    overlap = engine.export_state()
    # This is a model property, not a counter of free conditional slots.
    assert VenueCore.reducing_stop_coexistence(engine.profile) is CapabilityStatus.VERIFIED
    assert engine.export_state() == overlap
    with pytest.raises(VenueRefusal, match="duplicate conditional id"):
        engine.conditional(new_request)
    assert engine.export_state() == overlap
    canceled = engine.cancel_conditional(old.algo_id)
    assert canceled.status is AlgoStatus.CANCELED
    assert engine.algos[new.algo_id] is new
    assert engine.algos[new.algo_id].status is AlgoStatus.NEW
    assert engine.quantity == Decimal(1)
    assert VenueCore.reducing_stop_coexistence(engine.profile) is CapabilityStatus.VERIFIED
    assert canonical_bytes(engine.profile.model_dump(mode="json")) == original_profile
    assert canonical_bytes(supplied.model_dump(mode="json")) == original_profile


@pytest.mark.parametrize("configured", [profile, paper_profile], ids=["simulation", "paper"])
def test_conditional_store_alone_does_not_verify_unknown_native_parameters(
    configured: Callable[[], VenueProfile],
) -> None:
    supplied = configured()
    capabilities = VenueCapabilities.model_validate(
        {**supplied.capabilities.model_dump(mode="python"), "algo_params_verified": False},
        strict=True,
    )
    unknown = VenueProfile.model_validate(
        {**supplied.model_dump(mode="python"), "key": supplied.key, "capabilities": capabilities},
        strict=True,
    )
    assert unknown.capabilities.scope == supplied.capabilities.scope
    assert unknown.capabilities.conditional_store is ConditionalStore.SEPARATE_ALGO
    assert VenueCore.reducing_stop_coexistence(unknown) is CapabilityStatus.UNVERIFIED
    engine, _clock = core(unknown)
    engine.observe(frame())
    before = engine.export_state()
    with pytest.raises(ValueError, match="verified"):
        engine.conditional(_stop_request(unknown, 2, "90", close_position=True))
    assert engine.export_state() == before


@pytest.mark.parametrize("paper_engine", [False, True], ids=["simulation-engine", "paper-engine"])
def test_native_overlap_fact_does_not_admit_a_stop_from_the_other_actual_scope(
    paper_engine: bool,
) -> None:
    supplied = paper_profile() if paper_engine else profile()
    foreign = profile() if paper_engine else paper_profile()
    assert supplied.capabilities.scope.book is not foreign.capabilities.scope.book
    engine, _clock = core(supplied)
    engine.observe(frame())
    before = engine.export_state()
    assert VenueCore.reducing_stop_coexistence(supplied) is CapabilityStatus.VERIFIED
    with pytest.raises(ValueError, match="conditional scope and instrument"):
        engine.conditional(_stop_request(foreign, 2, "90", close_position=True))
    assert engine.export_state() == before
