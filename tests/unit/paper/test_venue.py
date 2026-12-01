"""Actual Paper ports own only a keyless PAPER state and durable typed facts."""

import asyncio
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.paper import DEADLINE, Intents, order, rig
from trader.adapters.paper.settings import PaperSettings
from trader.adapters.paper.venue import PaperVenue
from trader_domain.clock import ClockOffsetEstimator
from trader_domain.exchange_models import MarginType, Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.guard_wire import GateEffect, GateEnvelope, GateOrigin
from trader_domain.market_quality import RestRttWindow
from trader_domain.outcomes import OutcomeClass
from trader_domain.paper_ports import PaperSaved
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoStatus,
    AlgoType,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    OrderStatus,
    OrderStore,
    RespType,
    SettingRequest,
    StpMode,
    VenueScope,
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


def test_explicit_current_position_carries_transient_calculated_none(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "liquidation-facts") as r:
            profile = r.settings.profiles[0]
            flat = await r.venue.positions(profile.key, deadline_ns=DEADLINE)
            assert flat.snapshot is not None
            assert flat.snapshot[0].signed_quantity == 0
            assert flat.liquidation_status is None

            request = order(profile)
            await r.venue.submit_order(
                DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE
            )
            r.inputs.publish()
            await r.venue.refresh()
            current = await r.venue.positions(profile.key, deadline_ns=DEADLINE)
            assert current.outcome.data_trustworthy
            assert current.snapshot is not None
            assert current.snapshot[0].signed_quantity == 1
            assert current.snapshot[0].entry_price == 101
            assert current.snapshot[0].liquidation_price is None
            assert current.liquidation_status is LiquidationStatus.NONE

            unselected = await r.venue.positions(None, deadline_ns=DEADLINE)
            assert unselected.snapshot == current.snapshot
            assert unselected.liquidation_status is None
            expired = await r.venue.positions(profile.key, deadline_ns=r.clock.monotonic_ns())
            assert expired.outcome.outcome_class is OutcomeClass.NOT_SENT
            assert expired.snapshot is None
            assert expired.liquidation_status is None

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


@pytest.mark.parametrize(
    ("deadline_ns", "expected"),
    [
        pytest.param(10_000_000, OutcomeClass.INDETERMINATE, id="reply-after-deadline"),
        pytest.param(20_000_000, OutcomeClass.INDETERMINATE, id="reply-at-deadline"),
        pytest.param(20_000_001, OutcomeClass.ACCEPTED, id="reply-before-deadline"),
    ],
)
def test_reply_at_or_after_the_deadline_is_indeterminate_after_its_commit(
    tmp_path: Path, deadline_ns: int, expected: OutcomeClass
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            req = order(r.settings.profiles[0])
            token = DispatchToken(req.dispatch_key)
            assert r.clock.monotonic_ns() < deadline_ns
            result = await r.venue.submit_order(token, req, deadline_ns=deadline_ns)
            # The measured 20 ms round trip elapsed after the original FULL commit.
            assert r.clock.monotonic_ns() == 20_000_000
            assert result.outcome.outcome_class is expected
            committed = r.repo.latest(r.settings.scope)
            assert committed is not None
            assert committed.transition.operation == "SUBMIT_ORDER"
            assert committed.transition.wire_fault == "NONE"
            if expected is OutcomeClass.INDETERMINATE:
                assert result.snapshot is None
                assert result.outcome.rule.endswith(":paper:committed_reply_lost")
            else:
                assert result.snapshot is not None
            # The resend answers from the original commit; nothing executes twice.
            again = await r.venue.submit_order(token, req, deadline_ns=DEADLINE)
            assert again.outcome.outcome_class is OutcomeClass.ACCEPTED
            assert again.snapshot is not None
            assert again.snapshot.client_id == req.client_id
            assert r.repo.latest(r.settings.scope) == committed

    asyncio.run(scenario())


def _live_envelope(symbol: str) -> GateEnvelope:
    return GateEnvelope(
        origin=GateOrigin.AI,
        effect=GateEffect.RISK_INCREASING,
        reference_symbol=symbol,
        authority_ref=None,
        authority_kind=None,
        declared_stop=None,
        worst_entry_price=None,
        target_leverage=None,
        margin_type=None,
        ceiling_set_sha256="0" * 64,
        guard_facts_sha256=None,
        facts_seq=None,
        mark_event_ms=None,
        bracket_sha256=None,
    )


def test_live_envelope_or_live_scope_never_reaches_the_paper_core(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            p = r.settings.profiles[0]
            envelope = _live_envelope(p.key.symbol)
            req = order(p, price="99")
            enveloped = OrderRequest.model_validate(
                {**dict(req), "envelope": envelope}, strict=True
            )
            with pytest.raises(ValueError, match="LIVE envelope"):
                await r.venue.submit_order(
                    DispatchToken(req.dispatch_key), enveloped, deadline_ns=DEADLINE
                )
            dispatch = DispatchKey("ti_" + "0" * 25 + "2", DispatchPurpose.PROTECT_STOP, 0, 0)
            stop = AlgoRequest(
                scope=req.scope,
                key=req.key,
                dispatch_key=dispatch,
                envelope=envelope,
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
            with pytest.raises(ValueError, match="LIVE envelope"):
                await r.venue.submit_algo(DispatchToken(dispatch), stop, deadline_ns=DEADLINE)
            amend_key = DispatchKey("ti_" + "0" * 25 + "3", DispatchPurpose.AMEND, 0, 0)
            amend = AmendRequest(
                scope=req.scope,
                key=req.key,
                dispatch_key=amend_key,
                envelope=envelope,
                client_id=req.client_id,
                venue_order_id=None,
                quantity=Decimal(2),
                price=Decimal(98),
            )
            with pytest.raises(ValueError, match="LIVE envelope"):
                await r.venue.amend_order(DispatchToken(amend_key), amend, deadline_ns=DEADLINE)
            live_scope = VenueScope(
                book=RiskBook.LIVE, venue_id=req.scope.venue_id, segment=req.scope.segment
            )
            live = OrderRequest.model_validate(
                {
                    **dict(req),
                    "scope": live_scope,
                    "client_id": client_id(
                        req.dispatch_key, ClientIdRole.ENT, BookLetter.LIVE, p.key.segment, 0
                    ),
                },
                strict=True,
            )
            with pytest.raises(ValueError, match="PAPER scope required"):
                await r.venue.submit_order(
                    DispatchToken(live.dispatch_key), live, deadline_ns=DEADLINE
                )
            # Nothing reached the Core, the Store or the native order table.
            assert r.repo.latest(r.settings.scope) is None
            assert r.owner.call(
                lambda writer: writer.query("SELECT COUNT(*) FROM paper_order")
            ) == [(0,)]
            plain = await r.venue.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
            )
            assert plain.outcome.outcome_class is OutcomeClass.ACCEPTED

    asyncio.run(scenario())


def test_local_failures_before_any_commit_are_not_sent_and_keep_the_identity(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            req = order(r.settings.profiles[0])
            token = DispatchToken(req.dispatch_key)
            exchange = r.market.exchange_time
            # No recorded probe: the owned exchange-time correction is unusable.
            r.market.exchange_time = ClockOffsetEstimator(r.clock)
            refused = await r.venue.submit_order(token, req, deadline_ns=DEADLINE)
            assert refused.outcome.outcome_class is OutcomeClass.NOT_SENT
            assert refused.outcome.rule == "write:local_refused:paper:exchange_time_unavailable"
            assert refused.snapshot is None
            assert r.repo.latest(r.settings.scope) is None
            r.market.exchange_time = exchange
            samples = r.wire.samples
            # No measured REST round trip: never a zero-latency fallback.
            r.wire.samples = RestRttWindow()
            refused = await r.venue.submit_order(token, req, deadline_ns=DEADLINE)
            assert refused.outcome.outcome_class is OutcomeClass.NOT_SENT
            assert refused.outcome.rule == "write:local_refused:paper:measured_rtt_unavailable"
            assert refused.snapshot is None
            genesis = r.repo.latest(r.settings.scope)
            assert genesis is not None
            assert genesis.transition.operation == "GENESIS"
            r.wire.samples = samples
            accepted = await r.venue.submit_order(token, req, deadline_ns=DEADLINE)
            assert accepted.outcome.outcome_class is OutcomeClass.ACCEPTED
            assert accepted.snapshot is not None

    asyncio.run(scenario())


def test_genesis_refusal_under_another_configuration_is_not_sent(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            other = PaperSettings.model_validate({**dict(r.settings), "seed": 2}, strict=True)
            foreign = PaperVenue(other, r.market, r.wire, r.repo, Intents(), r.waiter)
            await foreign.refresh()
            req = order(r.settings.profiles[0])
            refused = await r.venue.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
            )
            assert refused.outcome.outcome_class is OutcomeClass.NOT_SENT
            assert refused.outcome.rule == "write:local_refused:paper:genesis_refused"
            assert refused.snapshot is None
            assert r.owner.call(
                lambda writer: writer.query("SELECT COUNT(*) FROM paper_order")
            ) == [(0,)]

    asyncio.run(scenario())


def test_refresh_reads_a_publication_received_while_it_loads_its_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A2-CLOCK-AT-READ-20261120: refresh takes its operation clock after loading its
    committed state, in the same synchronous section as the market read. A top, mark and
    contract price received during that load is therefore not newer than the clock and is
    read. Taking the clock before the load (the old order) refuses that publication as
    'market publication is stale or from another monotonic chronology', turning this RED."""

    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            first = await r.venue.refresh()
            original = r.repo.latest
            loads: list[int] = []

            def latest_while_a_frame_arrives(scope: VenueScope) -> PaperSaved | None:
                loads.append(r.clock.monotonic_ns())
                r.clock.advance_ns(1_000_000)
                r.inputs.publish()
                return original(scope)

            monkeypatch.setattr(r.repo, "latest", latest_while_a_frame_arrives)
            saved = await r.venue.refresh()
            assert len(loads) == 1
            assert saved.revision == first.revision + 1
            assert saved.transition.operation == "MARKET"
            engine = saved.transition.state.engines[0]
            assert engine.mark_event_ms == r.inputs.native_ms
            assert engine.contract_event_ms == r.inputs.native_ms

    asyncio.run(scenario())
