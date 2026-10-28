"""Real FULL SQL commit, rollback and commit-then-lost reply; no memory durability double."""

import asyncio
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.paper import DEADLINE, order, rig
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_ports import DispatchToken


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

    asyncio.run(scenario())
