"""Original Paper port/model facts, without production financial authority."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.paper import DEADLINE, order, rig
from tests.unit.sim.test_reducing_stop_coexistence import _stop_request
from trader.store.audit_db import AuditLog
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_core import VenueCore
from trader_domain.venue_models import AlgoStatus, CancelRequest, CapabilityStatus, OrderStore
from trader_domain.venue_ports import DispatchToken
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.clock import Clock
    from trader_domain.venue_profile import VenueProfile


def test_owned_paper_capability_read_has_no_engine_or_durable_side_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with rig(tmp_path / "paper") as actual:
        configured = actual.settings.profiles[0]
        original_profile = canonical_bytes(configured.model_dump(mode="json"))
        original_settings = canonical_bytes(actual.settings.model_dump(mode="json"))
        original_audit = actual.owner.call(lambda writer: AuditLog(writer, actual.clock).head())
        saved, state = actual.venue._saved, actual.venue._state
        created: list[VenueCore] = []
        original_init = VenueCore.__init__

        def observe_init(  # noqa: PLR0913 -- Preserve the actual constructor while counting creations.
            self: VenueCore,
            profile: VenueProfile,
            clock: Clock,
            *,
            wallet: Decimal,
            isolated_collateral: Decimal,
            leverage: int,
            closed_client_id_reusable: bool = False,
            native_flat_pool: bool = False,
        ) -> None:
            created.append(self)
            original_init(
                self,
                profile,
                clock,
                wallet=wallet,
                isolated_collateral=isolated_collateral,
                leverage=leverage,
                closed_client_id_reusable=closed_client_id_reusable,
                native_flat_pool=native_flat_pool,
            )

        with monkeypatch.context() as patch:
            patch.setattr(VenueCore, "__init__", observe_init)
            assert actual.venue.scope == configured.capabilities.scope
            assert (
                actual.venue.reducing_stop_coexistence(configured.key) is CapabilityStatus.VERIFIED
            )
            assert created == []
            foreign_key = InstrumentKey(configured.key.segment, "ETHUSDT")
            with pytest.raises(KeyError, match="instrument not configured"):
                actual.venue.reducing_stop_coexistence(foreign_key)
            assert created == []
        assert actual.venue._saved is saved
        assert actual.venue._state is state
        assert actual.repo.latest(actual.settings.scope) == saved
        assert actual.owner.call(lambda writer: AuditLog(writer, actual.clock).head()) == (
            original_audit
        )
        assert canonical_bytes(configured.model_dump(mode="json")) == original_profile
        assert canonical_bytes(actual.settings.model_dump(mode="json")) == original_settings


def test_original_paper_model_verifies_two_stops_then_cancels_only_old_identity(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        # Existing D-37 fixture configuration: an explicitly recorded zero RTT,
        # rather than an invented latency increment or sleep.
        with rig(tmp_path / "paper", rtt_ms=0.0) as actual:
            venue = actual.venue
            configured = actual.settings.profiles[0]
            original_profile = canonical_bytes(configured.model_dump(mode="json"))
            entry = order(configured)
            filled = await venue.submit_order(
                DispatchToken(entry.dispatch_key), entry, deadline_ns=DEADLINE
            )
            assert filled.outcome.outcome_class is OutcomeClass.ACCEPTED
            assert filled.snapshot is not None
            assert filled.snapshot.status is OrderStatus.FILLED
            old_request = _stop_request(configured, 2, "90", close_position=True)
            new_request = _stop_request(configured, 3, "95", close_position=True)
            old = await venue.submit_algo(
                DispatchToken(old_request.dispatch_key), old_request, deadline_ns=DEADLINE
            )
            new = await venue.submit_algo(
                DispatchToken(new_request.dispatch_key), new_request, deadline_ns=DEADLINE
            )
            assert old.snapshot is not None
            assert new.snapshot is not None
            assert old.snapshot.status is new.snapshot.status is AlgoStatus.NEW
            assert old.snapshot.algo_id != new.snapshot.algo_id
            current_old = await venue.algo_by_client_id(
                configured.key, old_request.client_id, deadline_ns=DEADLINE
            )
            current_new = await venue.algo_by_client_id(
                configured.key, new_request.client_id, deadline_ns=DEADLINE
            )
            assert current_old.snapshot == old.snapshot
            assert current_new.snapshot == new.snapshot
            saved = actual.repo.latest(actual.settings.scope)
            audit = actual.owner.call(lambda writer: AuditLog(writer, actual.clock).head())
            assert venue.reducing_stop_coexistence(configured.key) is CapabilityStatus.VERIFIED
            assert actual.repo.latest(actual.settings.scope) == saved
            assert actual.owner.call(lambda writer: AuditLog(writer, actual.clock).head()) == audit
            cancellation = CancelRequest(
                scope=old_request.scope,
                key=old_request.key,
                dispatch_key=DispatchKey("ti_" + "0" * 25 + "4", DispatchPurpose.CLEANUP, 0, 0),
                client_id=old_request.client_id,
                venue_order_id=None,
                store=OrderStore.ALGO,
            )
            canceled = await venue.cancel_algo(
                DispatchToken(cancellation.dispatch_key), cancellation, deadline_ns=DEADLINE
            )
            assert canceled.snapshot is not None
            assert canceled.snapshot.algo_id == old.snapshot.algo_id
            assert canceled.snapshot.status is AlgoStatus.CANCELED
            remaining = await venue.working_algos(configured.key, deadline_ns=DEADLINE)
            assert remaining.snapshot is not None
            assert tuple(row.algo_id for row in remaining.snapshot) == (new.snapshot.algo_id,)
            new_after = await venue.algo_by_client_id(
                configured.key, new_request.client_id, deadline_ns=DEADLINE
            )
            assert new_after.snapshot == new.snapshot
            positions = await venue.positions(configured.key, deadline_ns=DEADLINE)
            assert positions.snapshot is not None
            assert positions.snapshot[0].signed_quantity == Decimal(1)
            assert canonical_bytes(configured.model_dump(mode="json")) == original_profile

    asyncio.run(scenario())
