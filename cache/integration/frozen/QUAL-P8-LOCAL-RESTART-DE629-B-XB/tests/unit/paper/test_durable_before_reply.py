"""Real FULL SQL commit, rollback and commit-then-lost reply; no memory durability double."""

import asyncio
import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.unit.paper import DEADLINE, order, rig
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.repos.base import Repository, effect_hash, effect_key, sql_values
from trader.store.repos.models import PaperOrderRow
from trader_domain.canonical_json import CanonicalJsonError
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.outcomes import OutcomeClass
from trader_domain.paper_money import PAPER_MONEY_CODEC_FIELD, PaperMoneyCodec, paper_decimal_text
from trader_domain.paper_protection import terminal_child_fill_prefix
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import AccountEvent, AlgoEvent, OrderEvent
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoStatus,
    AlgoType,
    OrderRequest,
    RespType,
    StpMode,
    WorkingType,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from tests.unit.paper import Rig
    from trader_domain.paper_ports import PaperSaved


def test_reply_and_event_observation_follow_actual_full_commit(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            req = order(r.settings.profiles[0])
            result = await r.venue.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
            )
            assert result.outcome.data_trustworthy
            assert r.owner.call(lambda writer: writer.query("PRAGMA synchronous")) == [(2,)]
            assert r.owner.call(
                lambda writer: writer.query("SELECT client_id,book FROM paper_order")
            ) == [(req.client_id, "PAPER")]
            assert r.owner.call(
                lambda writer: writer.query("SELECT COUNT(*) FROM event_outbox")
            ) == [(2,)]
            committed = r.repo.latest(r.settings.scope)
            assert committed is not None
            assert committed.transition.events
            observed = [event async for event in r.venue.events()]
            assert observed
            assert all(event.stamp.scope == r.settings.scope for event in observed)
            orders = [event for event in observed if isinstance(event, OrderEvent)]
            assert orders
            assert all(
                type(event.key) is InstrumentKey and event.key == req.key for event in orders
            )
            cursor = r.repo.cursor(r.settings.scope)
            assert cursor is not None
            assert cursor[0] == committed.sequence

    asyncio.run(scenario())


def test_sql_effect_failure_rolls_back_complete_state_audit_outbox_and_id(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            # Establish only genesis, then fail after the pending audit insertion.
            await r.venue.balances(deadline_ns=DEADLINE)
            before = r.repo.latest(r.settings.scope)
            r.owner.call(
                lambda writer: writer.execute(
                    "CREATE TRIGGER paper_refusal BEFORE INSERT ON paper_order "
                    "BEGIN SELECT RAISE(ABORT,'synthetic paper effect failure'); END"
                )
            )
            req = order(r.settings.profiles[0])
            with pytest.raises(sqlite3.IntegrityError, match="synthetic paper effect failure"):
                await r.venue.submit_order(
                    DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
                )
            assert r.repo.latest(r.settings.scope) == before
            assert r.owner.call(
                lambda writer: writer.query("SELECT COUNT(*) FROM paper_order")
            ) == [(0,)]
            assert r.owner.call(
                lambda writer: writer.query("SELECT COUNT(*) FROM event_outbox")
            ) == [(1,)]
            assert r.owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log")) == [
                (1,)
            ]
            r.owner.call(lambda writer: writer.execute("DROP TRIGGER paper_refusal"))
            accepted = await r.venue.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
            )
            assert accepted.outcome.outcome_class is OutcomeClass.ACCEPTED
            assert accepted.snapshot is not None
            assert accepted.snapshot.order_id == f"SIM-{req.key.text}-1"

    asyncio.run(scenario())


def test_commit_then_lost_reply_is_indeterminate_and_restart_query_recovers(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper", faults=("AFTER_LOST_REPLY",)) as r:
            p = r.settings.profiles[0]
            req = order(p)
            lost = await r.venue.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
            )
            assert lost.outcome.outcome_class is OutcomeClass.INDETERMINATE
            assert lost.snapshot is None
            assert r.owner.call(
                lambda writer: writer.query("SELECT COUNT(*) FROM paper_order")
            ) == [(1,)]
            restart = r.restart()
            recovered = (
                await restart.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
            ).snapshot
            assert recovered is not None
            assert recovered.order_id == f"SIM-{p.key.text}-1"
            again = await restart.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
            )
            assert again.outcome.data_trustworthy
            assert again.snapshot == recovered
            latest = r.repo.latest(r.settings.scope)
            assert latest is not None
            assert latest.revision == 2
            assert r.owner.call(
                lambda writer: writer.query("SELECT COUNT(*) FROM paper_order")
            ) == [(1,)]

    asyncio.run(scenario())


def _assert_generic_derived_audit_and_restart(r: "Rig", after: "PaperSaved") -> None:
    # The original generic Store consumer, not a Paper-only decoder, verifies400.
    codec = PaperMoneyCodec.DERIVED_V1
    context = AuditContext("SYSTEM", "paper.codec.control", RiskBook.PAPER)
    generic = Repository(r.owner, context, money_codec=codec)
    closing = after.transition.state.engines[0].orders[-1]
    persisted = generic.get(PaperOrderRow, closing.order_id)
    assert persisted is not None
    assert persisted.avg_price == closing.fills[0].price
    assert persisted.avg_price is not None
    assert len(persisted.avg_price.as_tuple().digits) == 400
    with pytest.raises(CanonicalJsonError, match="exchange bounds"):
        sql_values(persisted)
    payload = r.owner.call(lambda writer: AuditLog(writer, r.clock).payload(after.audit_sequence))
    assert payload[PAPER_MONEY_CODEC_FIELD] == codec.value
    effects = payload["effects"]
    assert isinstance(effects, dict)
    assert effects[effect_key(persisted, money_codec=codec)] == effect_hash(
        persisted, money_codec=codec
    )
    r.owner.call(lambda writer: AuditLog(writer, r.clock).verify())
    exact_text = paper_decimal_text(persisted.avg_price)
    r.owner.call(
        lambda writer: writer.execute(
            "UPDATE paper_order SET avg_price=? WHERE client_id=?",
            ("80", closing.order_id),
        )
    )
    with pytest.raises(AuditIntegrityError, match="MATERIALIZED_EFFECT_CHANGED"):
        generic.get(PaperOrderRow, closing.order_id)
    with pytest.raises(AuditIntegrityError, match="MATERIALIZED_EFFECT_CHANGED"):
        r.repo.latest(r.settings.scope)
    r.owner.call(
        lambda writer: writer.execute(
            "UPDATE paper_order SET avg_price=? WHERE client_id=?",
            (exact_text, closing.order_id),
        )
    )
    r.restart()
    assert r.repo.latest(r.settings.scope) == after
    reopened = Repository(r.owner, context, money_codec=codec)
    assert reopened.get(PaperOrderRow, closing.order_id) == persisted


def test_mark_liquidation_candidate_is_discarded_when_actual_fill_commit_fails(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper", collateral="20") as r:
            req = order(r.settings.profiles[0])
            await r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            r.inputs.publish()
            await r.venue.refresh()
            before = r.repo.latest(r.settings.scope)
            assert before is not None
            assert before.transition.state.engines[0].quantity == 1
            r.owner.call(
                lambda writer: writer.execute(
                    "CREATE TRIGGER paper_fill_refusal BEFORE INSERT ON paper_fill "
                    "BEGIN SELECT RAISE(ABORT,'synthetic liquidation commit failure'); END"
                )
            )
            r.inputs.mark = Decimal(70)
            r.inputs.publish()
            with pytest.raises(
                sqlite3.IntegrityError, match="synthetic liquidation commit failure"
            ):
                await r.venue.refresh()
            assert r.repo.latest(r.settings.scope) == before
            current = (await r.venue.positions(None, deadline_ns=DEADLINE)).snapshot
            assert current is not None
            assert current[0].signed_quantity == 1
            assert r.owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM paper_fill")) == [
                (1,)
            ]
            r.owner.call(lambda writer: writer.execute("DROP TRIGGER paper_fill_refusal"))
            await r.venue.refresh()
            after = r.repo.latest(r.settings.scope)
            assert after is not None
            assert after.transition.state.engines[0].quantity == 0
            assert len(after.transition.state.engines[0].fills) == 2
            _assert_generic_derived_audit_and_restart(r, after)
            delivered = [event async for event in r.venue.events()]
            accounts = [event for event in delivered if isinstance(event, AccountEvent)]
            assert accounts
            for event in accounts:
                assert event.positions
                assert all(
                    type(position.key) is InstrumentKey and position.key == req.key
                    for position in event.positions
                )

    asyncio.run(scenario())


def _protective_market_stop(req: OrderRequest) -> AlgoRequest:
    dispatch = DispatchKey("ti_" + "0" * 25 + "2", DispatchPurpose.PROTECT_STOP, 0, 0)
    return AlgoRequest(
        scope=req.scope,
        key=req.key,
        dispatch_key=dispatch,
        envelope=None,
        client_id=client_id(dispatch, ClientIdRole.STP, BookLetter.PAPER, req.key.segment, 0),
        side=Side.SELL,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        algo_type=AlgoType.STOP_MARKET,
        quantity=None,
        trigger_price=Decimal(91),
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


@pytest.mark.parametrize("expire_remainder", [False, True])
def test_committed_stop_child_proves_each_fill_prefix_and_its_terminal_sibling(
    tmp_path: Path, expire_remainder: bool
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper", rtt_ms=0) as r:
            req = order(r.settings.profiles[0])
            await r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            r.inputs.publish()
            await r.venue.refresh()
            stop = _protective_market_stop(req)
            await r.venue.submit_algo(DispatchToken(stop.dispatch_key), stop, deadline_ns=DEADLINE)
            r.inputs.mark = Decimal(90)
            r.inputs.bids = ((Decimal(90), Decimal("0.25")),)
            if not expire_remainder:
                r.inputs.bids += ((Decimal(89), Decimal("0.25")), (Decimal(88), Decimal("0.5")))
            r.inputs.publish(new_book=True)
            await r.venue.refresh()
            saved = r.repo.latest(r.settings.scope)
            assert saved is not None
            (engine,) = saved.transition.state.engines
            (parent,) = engine.algos
            (child,) = (row for row in engine.orders if row.order_id == parent.child_order_id)
            assert child.status.value == ("EXPIRED" if expire_remainder else "FILLED")
            assert engine.quantity == (Decimal("0.75") if expire_remainder else 0)
            fills = tuple(
                row.fill for row in saved.transition.fills if row.fill.order_id == child.order_id
            )
            updates = tuple(
                row
                for row in saved.transition.events
                if isinstance(row.event, OrderEvent) and row.event.order_id == child.order_id
            )
            first = updates[1].event
            assert isinstance(first, OrderEvent)
            assert first.status.value == "PARTIALLY_FILLED"
            assert first.cumulative_quantity == Decimal("0.25")
            tail = updates[2:]
            assert terminal_child_fill_prefix(first, child, fills, tail) == 1
            assert terminal_child_fill_prefix(first, child, fills, (updates[1], *tail)) == 1
            with pytest.raises(ValueError, match="CHILD_TERMINAL_DELIVERY_REQUIRED"):
                terminal_child_fill_prefix(first, child, fills, tail[:-1])
            terminal = tail[-1].event
            assert isinstance(terminal, OrderEvent)
            other = terminal.model_copy(update={"order_id": req.client_id})
            with pytest.raises(ValueError, match="CHILD_TERMINAL_DELIVERY_REQUIRED"):
                terminal_child_fill_prefix(
                    first, child, fills, (*tail[:-1], tail[-1].model_copy(update={"event": other}))
                )
            with pytest.raises(ValueError, match="CHILD_PROGRESS_TOTAL_CHANGED"):
                terminal_child_fill_prefix(first, child, fills[:-1], tail)
            if not expire_remainder:
                with pytest.raises(ValueError, match="CHILD_PROGRESS_DELIVERY_GAP"):
                    terminal_child_fill_prefix(first, child, fills, tail[1:])

    asyncio.run(scenario())


def test_triggered_conditional_candidate_rolls_back_then_preserves_child_link(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            # Initial native book must permit the later mark90 protective close within 5%.
            r.inputs.bids = ((Decimal(90), Decimal(100)),)
            p = r.settings.profiles[0]
            req = order(p)
            await r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            r.inputs.publish()
            await r.venue.refresh()
            stop = _protective_market_stop(req)
            dispatch = stop.dispatch_key
            placed = await r.venue.submit_algo(DispatchToken(dispatch), stop, deadline_ns=DEADLINE)
            assert placed.snapshot is not None
            before = r.repo.latest(r.settings.scope)
            r.owner.call(
                lambda writer: writer.execute(
                    "CREATE TRIGGER paper_child_refusal BEFORE UPDATE ON paper_order "
                    "WHEN OLD.order_id IS NULL AND NEW.order_id IS NOT NULL "
                    "BEGIN SELECT RAISE(ABORT,'synthetic conditional child failure'); END"
                )
            )
            r.inputs.mark = Decimal(90)
            r.inputs.publish()
            with pytest.raises(sqlite3.IntegrityError, match="synthetic conditional child failure"):
                await r.venue.refresh()
            assert r.repo.latest(r.settings.scope) == before
            prior = (
                await r.venue.algo_by_client_id(p.key, stop.client_id, deadline_ns=DEADLINE)
            ).snapshot
            assert prior is not None
            assert prior.child_order_id is None
            assert prior.status is AlgoStatus.NEW
            r.owner.call(lambda writer: writer.execute("DROP TRIGGER paper_child_refusal"))
            await r.venue.refresh()
            triggered = (
                await r.venue.algo_by_client_id(p.key, stop.client_id, deadline_ns=DEADLINE)
            ).snapshot
            assert triggered is not None
            assert triggered.status is AlgoStatus.TRIGGERED
            assert triggered.child_order_id == f"SIM-{p.key.text}-3"
            r.clock.advance_ns(20_000_000)
            r.inputs.publish()
            await r.venue.refresh()
            positions = (await r.venue.positions(None, deadline_ns=DEADLINE)).snapshot
            assert positions is not None
            assert positions[0].signed_quantity == 0
            assert r.owner.call(
                lambda writer: writer.query(
                    "SELECT kind,order_id,algo_id,state FROM paper_order WHERE client_id=?",
                    (stop.client_id,),
                )
            ) == [("ALGO", triggered.child_order_id, triggered.algo_id, "TRIGGERED")]
            delivered = [event async for event in r.venue.events()]
            algos = [event for event in delivered if isinstance(event, AlgoEvent)]
            assert algos
            assert all(type(event.key) is InstrumentKey and event.key == p.key for event in algos)
            assert any(event.child_order_id == triggered.child_order_id for event in algos)

    asyncio.run(scenario())


def test_equal_content_fill_appends_keep_distinct_persisted_event_trade_ids(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            r.inputs.bids = ((Decimal(98), Decimal(100)),)
            p = r.settings.profiles[0]
            req = order(p, quantity="2", price="100")
            await r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            # Establish GTC resting on the original book after the measured20ms acknowledgement.
            r.inputs.publish()
            await r.venue.refresh()
            r.inputs.asks = ((Decimal(99), Decimal(1)),)
            r.inputs.publish(new_book=True)
            await r.venue.refresh()
            # A real second book update replenishes one unit without advancing the clock.
            r.inputs.publish(new_book=True)
            saved = await r.venue.refresh()
            fills = saved.transition.state.engines[0].fills
            assert len(fills) == 2
            assert fills[0] == fills[1]
            assert all(fill.maker for fill in fills)
            native = await r.venue.fills_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE)
            assert native.snapshot is not None
            expected = (f"PAPERF-{p.key.text}-1", f"PAPERF-{p.key.text}-2")
            assert tuple(fill.trade_id for fill in native.snapshot) == expected
            delivered = [event async for event in r.venue.events()]
            trade_ids = tuple(
                event.trade_id
                for event in delivered
                if isinstance(event, OrderEvent) and event.trade_id is not None
            )
            assert trade_ids == expected
            assert len(set(trade_ids)) == 2
            restarted = r.restart()
            recovered = await restarted.fills_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE)
            assert recovered.snapshot == native.snapshot

    asyncio.run(scenario())
