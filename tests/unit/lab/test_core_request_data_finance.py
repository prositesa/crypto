"""Original P4/E2 authority is retained outside the native request-DATA boundary.

The fixture runs real CRP3/risk/dispatch/queue/protection/management code. Observers
delegate the original public ports; no approval, fill, authority or snapshot is
manufactured to make Core accept a request.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.management_case import management_entry_case, management_exit_case
from tests.unit.lab.test_management_close import controller
from trader_domain.exec_plan import DispatchPlan
from trader_domain.latency_model import Profile
from trader_domain.native_wire import decode_native_wire, native_wire
from trader_domain.replay_merge import ReplayClock
from trader_domain.venue_core import CoreAlgo, CoreOrder, VenueCore
from trader_domain.venue_data import core_request_data
from trader_domain.venue_models import AlgoRequest, OrderRequest
from trader_lab.finance import AcceptedRiskOriginal, ReferenceFinance, ReferenceFinanceSnapshot

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

SOURCE_CAP = 16 * 1024 * 1024
DISPATCH = TypeAdapter(DispatchPlan)


def test_actual_risk_dispatch_precedes_native_primary_and_stop_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    finance: ReferenceFinance | None = None
    primary: list[tuple[DispatchPlan, str]] = []
    stops: list[tuple[DispatchPlan, str]] = []
    configure = ReferenceFinance.configure_episode_sources
    accept = VenueCore.accept
    conditional = VenueCore.conditional

    def configured(self: ReferenceFinance, maximum: int, checkpoint: Callable[[], None]) -> None:
        nonlocal finance
        finance = self
        configure(self, maximum, checkpoint)

    def source(engine: VenueCore) -> AcceptedRiskOriginal:
        assert finance is not None
        snapshot = next(row for row in finance.snapshots() if row.engine.profile == engine.profile)
        return snapshot.accepted[-1]

    def primary_data(engine: VenueCore, request: OrderRequest) -> CoreOrder:
        retained = source(engine).dispatch
        assert retained is not None
        assert retained.request.envelope is not None
        assert request == core_request_data(retained.request)
        assert request.envelope is None
        before = native_wire(DISPATCH, retained)
        result = accept(engine, request)
        assert native_wire(DISPATCH, retained) == before
        primary.append((retained, before))
        return result

    def stop_data(engine: VenueCore, request: AlgoRequest) -> CoreAlgo:
        retained = source(engine).dispatch
        assert retained is not None
        assert retained.protection.stop.envelope is not None
        assert request == core_request_data(retained.protection.stop)
        assert request.envelope is None
        before = native_wire(DISPATCH, retained)
        result = conditional(engine, request)
        assert native_wire(DISPATCH, retained) == before
        stops.append((retained, before))
        return result

    monkeypatch.setattr(ReferenceFinance, "configure_episode_sources", configured)
    monkeypatch.setattr(VenueCore, "accept", primary_data)
    monkeypatch.setattr(VenueCore, "conditional", stop_data)
    case = management_entry_case(episode_source_bytes=SOURCE_CAP)
    assert len(primary) == 2
    assert len(stops) == 2
    assert case.runner.finance is not None
    for completed, snapshot in zip(case.completed, case.runner.finance.snapshots(), strict=True):
        actual = snapshot.accepted[0].dispatch
        assert actual is completed.dispatch
        assert actual is not None
        assert all(native_wire(DISPATCH, item) == wire for item, wire in primary + stops)
        assert all(row.request.envelope is None for row in snapshot.engine.orders)
        assert all(row.request.envelope is None for row in snapshot.engine.algos)


def test_native_and_authoritative_dispatch_reopen_in_their_original_separate_locations(
    tmp_path: Path,
) -> None:
    case = management_entry_case(episode_source_bytes=SOURCE_CAP)
    finance = case.runner.finance
    assert finance is not None
    codec = TypeAdapter(ReferenceFinanceSnapshot)
    for snapshot in finance.snapshots():
        dispatch = snapshot.accepted[0].dispatch
        assert dispatch is not None
        canonical = native_wire(DISPATCH, dispatch)
        path = tmp_path / f"native-data-{snapshot.profile.value}.json"
        path.write_text(native_wire(codec, snapshot), encoding="ascii")
        loaded = decode_native_wire(codec, path.read_text(encoding="ascii"))
        retained = loaded.accepted[0].dispatch
        assert retained is not None
        assert native_wire(DISPATCH, retained) == canonical
        assert retained.request.envelope is not None
        assert retained.protection.stop.envelope is not None
        assert all(row.request.envelope is None for row in loaded.engine.orders)
        assert all(row.request.envelope is None for row in loaded.engine.algos)
        clock = ReplayClock(finance.original.initial_state.last_observed_ns)
        clock.advance_to(loaded.engine.last_time_ns)
        restored = VenueCore.restore_snapshot(
            loaded.engine,
            clock,
            initial_wallet=finance.original.seed.starting_equity_usd,
            initial_collateral=finance.original.isolated_collateral,
            initial_leverage=finance.original.leverage,
        )
        assert restored.export_state() == loaded.engine


def test_fresh_native_management_keeps_its_authoritative_request_after_snapshot_reopen() -> None:
    case = management_exit_case(additional_financial_boundaries=4, episode_source_bytes=SOURCE_CAP)
    driver = controller(case)
    for profile in (Profile.BASE, Profile.STRESS):
        driver.manage_at(profile, case.boundary)
    finance = case.entry.runner.finance
    assert finance is not None
    codec = TypeAdapter(ReferenceFinanceSnapshot)
    for snapshot in finance.snapshots():
        (execution,) = snapshot.management_executions
        assert isinstance(execution.request, OrderRequest)
        before = native_wire(TypeAdapter(OrderRequest), execution.request)
        assert execution.request.envelope is not None
        assert execution.native_order is not None
        assert execution.native_order.request == core_request_data(execution.request)
        assert execution.native_order.request.envelope is None
        assert snapshot.engine.quantity == 0
        loaded = decode_native_wire(codec, native_wire(codec, snapshot))
        (reopened,) = loaded.management_executions
        assert isinstance(reopened.request, OrderRequest)
        assert native_wire(TypeAdapter(OrderRequest), reopened.request) == before
        assert reopened.native_order is not None
        assert reopened.native_order.request.envelope is None
        retained = reopened.decision.produced.state.entry.dispatch
        assert retained is not None
        assert retained.request.envelope is not None


def test_legacy_unknown_dispatch_stays_omitted_and_cannot_invent_entry_authority() -> None:
    case = management_exit_case()
    finance = case.entry.runner.finance
    assert finance is not None
    original = case.decisions[0]
    actual = original.produced.state.entry
    # Original old constructor fields: no new dispatch is supplied or inferred.
    legacy = AcceptedRiskOriginal(
        actual.at_ns,
        actual.intent,
        actual.equity_for_sizing,
        actual.verdict,
        actual.approval,
        actual.instrument,
    )
    codec = TypeAdapter(AcceptedRiskOriginal)
    wire = native_wire(codec, legacy)
    assert '"dispatch"' not in wire
    loaded = decode_native_wire(codec, wire)
    assert loaded.dispatch is None
    state = replace(original.produced.state, entry=loaded)
    decision = replace(original, produced=replace(original.produced, state=state))
    before = finance.snapshots()
    with pytest.raises(ValueError, match="ORIGINAL_MANAGEMENT_ENTRY_DISPATCH_UNAVAILABLE"):
        finance.management_order(decision)
    assert finance.snapshots() == before
    assert actual.dispatch is not None
