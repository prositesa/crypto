"""Actual Paper ports own only a keyless PAPER state and durable typed facts."""

import asyncio
from pathlib import Path

from tests.unit.paper import DEADLINE, order, rig
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_models import CancelRequest, OrderStore
from trader_domain.venue_ports import DispatchToken, VenueEvents, VenueReads, VenueWrites


def test_actual_paper_port_assignment_and_native_queries(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            venue = r.venue
            p = r.settings.profiles[0]
            reads: VenueReads = venue
            writes: VenueWrites = venue
            events: VenueEvents = venue
            assert reads.scope == writes.scope == events.scope == p.capabilities.scope
            req = order(p)
            result = await venue.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
            )
            assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
            assert result.snapshot is not None
            assert result.snapshot.executed_quantity == 0
            assert r.clock.monotonic_ns() == 20_000_000
            r.inputs.publish()
            await venue.refresh()
            found = (
                await venue.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
            ).snapshot
            assert found is not None
            assert found.executed_quantity == 1
            assert found.average_price == 101
            assert (await venue.working_orders(None, deadline_ns=DEADLINE)).snapshot == ()
            assert (await venue.working_algos(None, deadline_ns=DEADLINE)).snapshot == ()
            assert (
                await venue.algos_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE)
            ).snapshot == ()
            positions = (await venue.positions(None, deadline_ns=DEADLINE)).snapshot
            assert positions is not None
            assert positions[0].signed_quantity == 1
            fills = (
                await venue.fills_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE)
            ).snapshot
            assert fills is not None
            assert len(fills) == 1
            assert fills[0].price == 101
            assert (
                await venue.liquidations_since(None, 0, until_ms=None, deadline_ns=DEADLINE)
            ).snapshot == ()
            assert (await venue.income_window(0, 10**15, deadline_ns=DEADLINE)).snapshot == ()
            for answer in [
                await venue.balances(deadline_ns=DEADLINE),
                await venue.orders_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE),
                await venue.symbol_config(p.key, deadline_ns=DEADLINE),
                await venue.account_config(deadline_ns=DEADLINE),
                await venue.position_mode(deadline_ns=DEADLINE),
                await venue.asset_mode(deadline_ns=DEADLINE),
                await venue.trading_status(None, deadline_ns=DEADLINE),
                await venue.brackets(p.key, deadline_ns=DEADLINE),
                await venue.commission(p.key, deadline_ns=DEADLINE),
            ]:
                assert answer.outcome.data_trustworthy
            missing = await venue.algo_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
            assert not missing.outcome.data_trustworthy
            assert missing.snapshot is None

    asyncio.run(scenario())


def test_changed_input_cannot_reuse_dispatch_identity_or_repeat_execution(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            p = r.settings.profiles[0]
            req = order(p)
            first = await r.venue.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
            )
            same = await r.venue.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
            )
            assert same.snapshot == first.snapshot
            changed = order(p, quantity="2")
            refused = await r.venue.submit_order(
                DispatchToken(changed.dispatch_key), changed, deadline_ns=DEADLINE
            )
            assert refused.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
            cancel = CancelRequest(
                scope=req.scope,
                key=req.key,
                dispatch_key=req.dispatch_key,
                client_id=req.client_id,
                venue_order_id=None,
                store=OrderStore.ORDER,
            )
            cross_verb = await r.venue.cancel_order(
                DispatchToken(req.dispatch_key), cancel, deadline_ns=DEADLINE
            )
            assert cross_verb.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
            assert r.owner.call(
                lambda writer: writer.query("SELECT COUNT(*) FROM paper_order")
            ) == [(1,)]
            latest = r.repo.latest(r.settings.scope)
            assert latest is not None
            assert latest.revision == 2

    asyncio.run(scenario())
