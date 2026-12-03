"""Actual PAPER journal result quality and fail-closed Lab/Learn export."""

import asyncio
import sqlite3
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.paper import DEADLINE, order, rig
from trader.store.audit_db import AuditLog
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.exchange_models import Side
from trader_domain.paper_ports import encode_transition
from trader_domain.paper_results import (
    PAPER_UNREPLAYED_GAP_KIND,
    PaperResultBatch,
    PaperResultQuality,
    eligible_paper_results,
)
from trader_domain.venue_ports import DispatchToken


def test_actual_unreplayed_gap_survives_reopen_and_cannot_enter_learning(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "gap-result") as r:
            request = order(r.settings.profiles[0])
            await r.venue.submit_order(
                DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE
            )
            r.inputs.publish()
            await r.venue.refresh()
            before = r.repo.latest(r.settings.scope)
            assert before is not None
            assert before.transition.state.engines[0].quantity == 1
            original = encode_transition(before.transition)
            r.restart()
            baseline = r.repo.result_baseline()
            assert baseline == (before,)
            r.clock.advance_ns(NS_PER_S)
            resumed = r.clock.now_utc_ns()
            deadline = r.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            await asyncio.to_thread(r.repo.record_restart_results, resumed, deadline_ns=deadline)
            results = r.repo.result_batches(r.settings.scope, after=0, limit=256)
            latest = results[-1]
            assert latest.saved == before
            assert latest.quality is PaperResultQuality.INCOMPLETE
            assert not latest.coverage_complete
            assert len(latest.unreplayed_gaps) == 1
            (gap,) = latest.unreplayed_gaps
            assert gap.processed_utc_ns == before.transition.state.engines[0].last_time_ns
            assert gap.restart_utc_ns == latest.through_utc_ns == resumed
            assert gap.saved_event_id == before.event_id
            assert gap.key == request.key
            assert eligible_paper_results((latest,)) == ()
            assert latest not in r.repo.learning_batches(r.settings.scope, after=0, limit=256)
            assert all(
                row.quality is PaperResultQuality.COMPLETE
                for row in r.repo.learning_batches(r.settings.scope, after=0, limit=256)
            )
            decoded = PaperResultBatch.model_validate_json(latest.model_dump_json(), strict=True)
            assert decoded == latest
            assert eligible_paper_results((decoded,)) == ()
            current = r.repo.latest(r.settings.scope)
            assert current is not None
            assert encode_transition(current.transition) == original
            r.owner.call(lambda writer: AuditLog(writer, r.clock).verify())
            r.restart()
            retained = r.repo.result_batches(r.settings.scope, after=0, limit=256)[-1]
            assert retained.quality is PaperResultQuality.INCOMPLETE
            assert retained.unreplayed_gaps == latest.unreplayed_gaps
            assert eligible_paper_results((retained,)) == ()
            assert encode_transition(retained.saved.transition) == original
            assert r.owner.call(
                lambda writer: writer.query(
                    "SELECT COUNT(*) FROM event_outbox WHERE kind=?", (PAPER_UNREPLAYED_GAP_KIND,)
                )
            ) == [(1,)]

    asyncio.run(scenario())


def test_gap_audit_and_outbox_rollback_together_without_eligible_result(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "gap-rollback") as r:
            request = order(r.settings.profiles[0])
            await r.venue.submit_order(
                DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE
            )
            r.inputs.publish()
            await r.venue.refresh()
            before = r.repo.latest(r.settings.scope)
            assert before is not None
            r.restart()
            r.repo.result_baseline()
            counts = r.owner.call(
                lambda writer: writer.query(
                    "SELECT (SELECT COUNT(*) FROM audit_log), (SELECT COUNT(*) FROM event_outbox)"
                )
            )
            r.owner.call(
                lambda writer: writer.execute(
                    "CREATE TEMP TRIGGER fail_gap_outbox BEFORE INSERT ON event_outbox "
                    "WHEN NEW.kind='PAPER_UNREPLAYED_GAP_V1' "
                    "BEGIN SELECT RAISE(ABORT,'gap outbox failure'); END"
                )
            )
            r.clock.advance_ns(NS_PER_S)
            deadline = r.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            with pytest.raises(sqlite3.IntegrityError, match="gap outbox failure"):
                await asyncio.to_thread(
                    r.repo.record_restart_results, r.clock.now_utc_ns(), deadline_ns=deadline
                )
            assert (
                r.owner.call(
                    lambda writer: writer.query(
                        "SELECT (SELECT COUNT(*) FROM audit_log), "
                        "(SELECT COUNT(*) FROM event_outbox)"
                    )
                )
                == counts
            )
            assert r.repo.latest(r.settings.scope) == before
            assert r.repo.learning_batches(r.settings.scope, after=0, limit=256) == ()
            r.owner.call(lambda writer: writer.execute("DROP TRIGGER fail_gap_outbox"))
            r.owner.call(lambda writer: AuditLog(writer, r.clock).verify())

    asyncio.run(scenario())


def test_complete_no_gap_results_are_eligible_but_missing_coverage_is_not(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "no-gap-result") as r:
            # Run the original bootstrap producer before any market consumer,
            # exactly the boundary NativePaperRuntime captures in production.
            await r.venue._genesis(r.market.capture_clock())
            before = r.repo.result_batches(r.settings.scope, after=0, limit=256)
            assert before
            assert all(row.quality is PaperResultQuality.UNKNOWN for row in before)
            assert r.repo.learning_batches(r.settings.scope, after=0, limit=256) == ()
            (genesis,) = r.repo.result_baseline()
            assert genesis.transition.operation == "GENESIS"
            assert genesis.revision == 1
            assert genesis.transition.state.wire_counter == 0
            deadline = r.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            await asyncio.to_thread(
                r.repo.record_restart_results, r.clock.now_utc_ns(), deadline_ns=deadline
            )
            complete = r.repo.result_batches(r.settings.scope, after=0, limit=256)
            assert [row.saved for row in complete] == [row.saved for row in before]
            assert all(row.quality is PaperResultQuality.COMPLETE for row in complete)
            assert all(not row.unreplayed_gaps for row in complete)
            assert r.repo.learning_batches(r.settings.scope, after=0, limit=256) == complete
            unknown = PaperResultBatch(
                saved=complete[-1].saved,
                from_utc_ns=complete[-1].from_utc_ns,
                through_utc_ns=complete[-1].through_utc_ns,
            )
            assert unknown.quality is PaperResultQuality.UNKNOWN
            assert eligible_paper_results((unknown, *complete)) == complete
            with pytest.raises(ValueError, match="quality does not match"):
                PaperResultBatch(
                    saved=unknown.saved,
                    from_utc_ns=unknown.from_utc_ns,
                    through_utc_ns=unknown.through_utc_ns,
                    quality=PaperResultQuality.COMPLETE,
                )
            r.inputs.publish()
            await r.venue.refresh()
            processed = r.repo.result_batches(r.settings.scope, after=0, limit=256)
            assert len(processed) > len(complete)
            assert all(row.quality is PaperResultQuality.COMPLETE for row in processed)
            assert r.repo.learning_batches(r.settings.scope, after=0, limit=256) == processed
            assert r.owner.call(
                lambda writer: writer.query(
                    "SELECT COUNT(*) FROM event_outbox WHERE kind=?", (PAPER_UNREPLAYED_GAP_KIND,)
                )
            ) == [(0,)]

    asyncio.run(scenario())


def test_legacy_fill_gap_then_flat_restart_does_not_certify_unknown_cumulative_history(
    tmp_path: Path,
) -> None:
    """Actual unannotated fill/outage/close cannot be certified by a later flat cut."""

    async def scenario() -> None:
        with rig(tmp_path / "legacy-flat-result") as r:
            profile = r.settings.profiles[0]
            request = order(profile)
            deadline = r.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            await r.venue.submit_order(
                DispatchToken(request.dispatch_key), request, deadline_ns=deadline
            )
            r.inputs.publish()
            await r.venue.refresh()
            filled = r.repo.latest(r.settings.scope)
            assert filled is not None
            (open_engine,) = filled.transition.state.engines
            assert open_engine.quantity == request.quantity
            assert open_engine.fills
            database = r.owner.settings.path
            identity = (database.stat().st_dev, database.stat().st_ino)

            # Pre-quality-era chronology: no result census/annotation is invoked.
            # The real Writer is closed during the actual modelled downtime.
            r.owner.close()
            r.clock.advance_ns(NS_PER_S)
            r.restart()
            r.inputs.publish(new_book=True)
            close = order(profile, serial=2, reduce_only=True, side=Side.SELL)
            deadline = r.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            await r.venue.submit_order(
                DispatchToken(close.dispatch_key), close, deadline_ns=deadline
            )
            r.inputs.publish()
            await r.venue.refresh()
            closed = r.repo.latest(r.settings.scope)
            assert closed is not None
            (flat_engine,) = closed.transition.state.engines
            assert flat_engine.quantity == 0
            assert flat_engine.fills[: len(open_engine.fills)] == open_engine.fills
            assert len(flat_engine.fills) > len(open_engine.fills)
            assert r.owner.call(
                lambda writer: writer.query(
                    "SELECT COUNT(*) FROM event_outbox WHERE kind=?",
                    ("PAPER_UNREPLAYED_GAP_V1",),
                )
            ) == [(0,)]

            # A later cold startup sees a genuine flat baseline. That proves
            # nothing about the earlier cumulative, unannotated outage history.
            r.restart()
            assert (database.stat().st_dev, database.stat().st_ino) == identity
            legacy = r.repo.result_batches(r.settings.scope, after=0, limit=256)
            assert legacy
            assert all(row.quality is PaperResultQuality.UNKNOWN for row in legacy)
            assert r.repo.result_baseline() == (closed,)
            deadline = r.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            await asyncio.to_thread(
                r.repo.record_restart_results, r.clock.now_utc_ns(), deadline_ns=deadline
            )
            exported = r.repo.result_batches(r.settings.scope, after=0, limit=256)
            assert [row.saved for row in exported] == [row.saved for row in legacy]
            assert all(not row.unreplayed_gaps for row in exported)
            assert all(row.quality is PaperResultQuality.UNKNOWN for row in exported), (
                "FLAT_RESTART_PROMOTED_UNPROVED_CUMULATIVE_HISTORY",
                tuple(row.quality.value for row in exported),
            )
            assert r.repo.learning_batches(r.settings.scope, after=0, limit=256) == ()
            assert eligible_paper_results(exported) == ()

    asyncio.run(scenario())
