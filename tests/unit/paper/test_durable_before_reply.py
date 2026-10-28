"""Real FULL SQL commit, rollback and commit-then-lost reply; no memory durability double."""
import asyncio
import sqlite3
from pathlib import Path

import pytest

from tests.unit.paper import DEADLINE, order, rig
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_ports import DispatchToken


def test_reply_and_event_observation_follow_actual_full_commit(tmp_path:Path)->None:
    async def scenario()->None:
        with rig(tmp_path/"paper") as r:
            req=order(r.settings.profiles[0])
            result=await r.venue.submit_order(DispatchToken(req.dispatch_key),req,deadline_ns=DEADLINE)
            assert result.outcome.data_trustworthy
            assert r.owner.call(lambda writer:writer.query("PRAGMA synchronous"))==[(2,)]
            assert r.owner.call(lambda writer:writer.query("SELECT client_id,book FROM paper_order"))==[(req.client_id,"PAPER")]
            assert r.owner.call(lambda writer:writer.query("SELECT COUNT(*) FROM event_outbox"))==[(2,)]
            committed=r.repo.latest(r.settings.scope)
            assert committed is not None and committed.transition.events
            observed=[event async for event in r.venue.events()]
            assert observed and all(event.stamp.scope==r.settings.scope for event in observed)
            assert r.repo.cursor(r.settings.scope)[0]==committed.sequence
    asyncio.run(scenario())


def test_sql_effect_failure_rolls_back_complete_state_audit_outbox_and_id(tmp_path:Path)->None:
    async def scenario()->None:
        with rig(tmp_path/"paper") as r:
            # Establish only genesis, then fail after the pending audit insertion.
            await r.venue.balances(deadline_ns=DEADLINE)
            before=r.repo.latest(r.settings.scope)
            r.owner.call(lambda writer:writer.execute("CREATE TRIGGER paper_refusal BEFORE INSERT ON paper_order BEGIN SELECT RAISE(ABORT,'synthetic paper effect failure'); END"))
            req=order(r.settings.profiles[0])
            with pytest.raises(sqlite3.IntegrityError,match="synthetic paper effect failure"):
                await r.venue.submit_order(DispatchToken(req.dispatch_key),req,deadline_ns=DEADLINE)
            assert r.repo.latest(r.settings.scope)==before
            assert r.owner.call(lambda writer:writer.query("SELECT COUNT(*) FROM paper_order"))==[(0,)]
            assert r.owner.call(lambda writer:writer.query("SELECT COUNT(*) FROM event_outbox"))==[(1,)]
            assert r.owner.call(lambda writer:writer.query("SELECT COUNT(*) FROM audit_log"))==[(1,)]
            r.owner.call(lambda writer:writer.execute("DROP TRIGGER paper_refusal"))
            accepted=await r.venue.submit_order(DispatchToken(req.dispatch_key),req,deadline_ns=DEADLINE)
            assert accepted.outcome.outcome_class is OutcomeClass.ACCEPTED
            assert accepted.snapshot is not None and accepted.snapshot.order_id=="ORD-1"
    asyncio.run(scenario())


def test_commit_then_lost_reply_is_indeterminate_and_restart_query_recovers(tmp_path:Path)->None:
    async def scenario()->None:
        with rig(tmp_path/"paper",faults=("AFTER_LOST_REPLY",)) as r:
            p=r.settings.profiles[0];req=order(p)
            lost=await r.venue.submit_order(DispatchToken(req.dispatch_key),req,deadline_ns=DEADLINE)
            assert lost.outcome.outcome_class is OutcomeClass.INDETERMINATE and lost.snapshot is None
            assert r.owner.call(lambda writer:writer.query("SELECT COUNT(*) FROM paper_order"))==[(1,)]
            restart=r.restart()
            recovered=(await restart.order_by_client_id(p.key,req.client_id,deadline_ns=DEADLINE)).snapshot
            assert recovered is not None and recovered.order_id=="ORD-1"
            again=await restart.submit_order(DispatchToken(req.dispatch_key),req,deadline_ns=DEADLINE)
            assert again.outcome.data_trustworthy and again.snapshot==recovered
            assert r.repo.latest(r.settings.scope).revision==2
            assert r.owner.call(lambda writer:writer.query("SELECT COUNT(*) FROM paper_order"))==[(1,)]
    asyncio.run(scenario())
