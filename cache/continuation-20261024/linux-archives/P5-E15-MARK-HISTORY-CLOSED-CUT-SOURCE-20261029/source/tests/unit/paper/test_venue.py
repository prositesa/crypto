"""Actual Paper ports own only a keyless PAPER state and durable typed facts."""

import asyncio
from decimal import Decimal
from pathlib import Path

from tests.unit.paper import DEADLINE, order, rig
from trader_domain.exchange_models import MarginType, Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoStatus,
    AlgoType,
    AmendRequest,
    CancelRequest,
    OrderStatus,
    OrderStore,
    RespType,
    SettingRequest,
    StpMode,
    WorkingType,
)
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


def test_actual_normal_algo_and_setting_verbs_keep_native_store_identity(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            p = r.settings.profiles[0]

            def key(serial: int, purpose: DispatchPurpose) -> DispatchKey:
                return DispatchKey("ti_" + "0" * 25 + str(serial), purpose, 0, 0)

            leverage = SettingRequest(
                scope=p.capabilities.scope,
                key=p.key,
                dispatch_key=key(3, DispatchPurpose.SETTING_LEVERAGE),
                leverage=2,
                margin_type=None,
            )
            changed = await r.venue.set_leverage(
                DispatchToken(leverage.dispatch_key), leverage, deadline_ns=DEADLINE
            )
            assert changed.snapshot is not None
            assert changed.snapshot.leverage == 2
            margin = SettingRequest(
                scope=p.capabilities.scope,
                key=p.key,
                dispatch_key=key(4, DispatchPurpose.SETTING_MARGIN),
                leverage=None,
                margin_type=MarginType.ISOLATED,
            )
            assert (
                await r.venue.set_margin_type(
                    DispatchToken(margin.dispatch_key), margin, deadline_ns=DEADLINE
                )
            ).outcome.data_trustworthy
            req = order(p, price="99")
            placed = await r.venue.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
            )
            assert placed.snapshot is not None
            amend = AmendRequest(
                scope=req.scope,
                key=req.key,
                dispatch_key=key(5, DispatchPurpose.AMEND),
                envelope=None,
                client_id=req.client_id,
                venue_order_id=None,
                quantity=Decimal(2),
                price=Decimal(98),
            )
            revised = await r.venue.amend_order(
                DispatchToken(amend.dispatch_key), amend, deadline_ns=DEADLINE
            )
            assert revised.snapshot is not None
            assert revised.snapshot.order_id == placed.snapshot.order_id
            assert revised.snapshot.quantity == 2
            assert revised.snapshot.price == 98
            cancel = CancelRequest(
                scope=req.scope,
                key=req.key,
                dispatch_key=key(6, DispatchPurpose.CANCEL_ENTRY),
                client_id=req.client_id,
                venue_order_id=None,
                store=OrderStore.ORDER,
            )
            canceled = await r.venue.cancel_order(
                DispatchToken(cancel.dispatch_key), cancel, deadline_ns=DEADLINE
            )
            assert canceled.snapshot is not None
            assert canceled.snapshot.status is OrderStatus.CANCELED
            dispatch = key(2, DispatchPurpose.PROTECT_STOP)
            stop = AlgoRequest(
                scope=req.scope,
                key=req.key,
                dispatch_key=dispatch,
                envelope=None,
                client_id=client_id(dispatch, ClientIdRole.STP, BookLetter.PAPER, p.key.segment, 0),
                side=Side.SELL,
                stp=StpMode.NONE,
                resp_type=RespType.RESULT,
                algo_type=AlgoType.STOP_MARKET,
                quantity=None,
                trigger_price=Decimal(90),
                limit_price=None,
                tif=None,
                good_till_date_ms=None,
                working_type=WorkingType.MARK_PRICE,
                reduce_only=False,
                close_position=True,
                price_protect=False,
                callback_rate=None,
                activation_price=None,
            )
            conditional = await r.venue.submit_algo(
                DispatchToken(dispatch), stop, deadline_ns=DEADLINE
            )
            assert conditional.snapshot is not None
            assert conditional.snapshot.status is AlgoStatus.NEW
            cancellation = CancelRequest(
                scope=req.scope,
                key=req.key,
                dispatch_key=key(7, DispatchPurpose.CLEANUP),
                client_id=stop.client_id,
                venue_order_id=None,
                store=OrderStore.ALGO,
            )
            done = await r.venue.cancel_algo(
                DispatchToken(cancellation.dispatch_key), cancellation, deadline_ns=DEADLINE
            )
            assert done.snapshot is not None
            assert done.snapshot.algo_id == conditional.snapshot.algo_id
            assert done.snapshot.status is AlgoStatus.CANCELED
            assert r.owner.call(
                lambda writer: writer.query("SELECT kind,state FROM paper_order ORDER BY kind")
            ) == [("ALGO", "CANCELED"), ("ORDER", "CANCELED")]

    asyncio.run(scenario())
