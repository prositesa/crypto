"""Real two-file FULL recovery of controlled original PAPER outbox DATA.

The existing P10 source fixture owns row construction/seals; these tests add no
PAPER reader/parser or admitted ENTRY/financial/HUMAN proof. Native ACK remains
pending; a PAPER cursor never replaces the Core progress prefix.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution import test_plan as plan_cases
from tests.unit.risk.support import (
    CREATED_UTC_NS,
    OPPORTUNITY_ID,
    make_approval,
    make_intent,
    make_verdict,
)
from tests.unit.service.test_paper_entry_used import entry_event_data
from tests.unit.store.test_paper_entry_used import CONTEXT, append_source, page, physical_owner
from trader.learn.record.recovery import EntryUsedRecovery
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.base import RepositoryConflictError, RepositoryError, outbox_pending
from trader.store.repos.events import Outbox
from trader.store.repos.learn_entry import LearnEntryRepository
from trader.store.repos.paper_entry_used import EntryUsedSourceEntry
from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND, PaperRiskEvent
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import content_id, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.risk_intent import TimeInForce
from trader_domain.risk_records import GENESIS_HASH
from trader_domain.risk_verdict import check_record

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from trader.store.audit_db import AuditHead
    from trader.store.connection import Params, Row
    from trader.store.repos.learn_entry import StoredEntryUsed
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_records import RiskCheckRecord
    from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@contextmanager
def core_owner(path: Path) -> Iterator[WriterThread]:
    path.mkdir()
    current = WriterThread(core_database_settings(path), ManualClock(1_000_000_000))
    try:
        yield current
    finally:
        current.close()


def recovery(
    current: WriterThread, *, max_rows: int = 64, max_bytes: int = 1048576
) -> EntryUsedRecovery:
    return EntryUsedRecovery(
        LearnEntryRepository(
            current, max_source_bytes=262144, max_audit_rows=1000, max_audit_bytes=16777216
        ),
        max_page_rows=max_rows,
        max_page_bytes=max_bytes,
    )


def horizon(current: WriterThread) -> int:
    return current.clock.monotonic_ns() + _WAIT_NS


def core_rows(current: WriterThread) -> tuple[Row, ...]:
    return tuple(
        current.call(
            lambda writer: writer.query(
                "SELECT seq,action,payload_json FROM audit_log ORDER BY seq"
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    )


def _source_inputs(
    occurrence: int, previous: str = GENESIS_HASH
) -> tuple[RiskCheckRecord, ApprovedOrderIntent]:
    # The source examples are DATA, but their intent and sealed approval must
    # agree with the original Core projection's provenance bindings. Opening
    # entries both use leg0; their original opportunity/trigger IDs distinguish
    # the occurrences through the native intent-key constructor. Occurrence0
    # retains the already exercised original fixture identity.
    opportunity = (
        OPPORTUNITY_ID
        if occurrence == 0
        else content_id("opp_", {"declared": "ENTRY recovery DATA", "occurrence": occurrence})
    )
    intent = make_intent(
        origin="MANUAL",
        reference_symbol="BTC",
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        opportunity_id=opportunity,
        trigger_ref=opportunity,
        leg=0,
    )
    verdict = make_verdict(
        intent_id=intent.intent_id, reservation_id=f"unit-entry-source-{occurrence}"
    )
    base = plan_cases.approval()
    approval = make_approval(
        intent_id=intent.intent_id,
        verdict_hash=verdict.verdict_hash,
        reservation_id=verdict.reservation_id,
        time_in_force=TimeInForce.IOC,
        provenance=base.provenance,
    )
    return check_record(intent, verdict, prev_hash=previous, at_utc_ns=CREATED_UTC_NS), approval


def seed_source(source: WriterThread, *, missing: bool = False) -> None:
    check, approval = _source_inputs(0)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(plan_cases, "approval", lambda: approval)
        source.call(
            lambda writer: append_source(writer, source, missing=missing, recorded_check=check),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )


def _source_document(approval: ApprovedOrderIntent, risk_record_hash: str) -> dict[str, object]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(plan_cases, "approval", lambda: approval)
        return entry_event_data() | {"entry_risk_record_hash": risk_record_hash}


def _seed_two_entries(source: WriterThread) -> None:
    first, first_approval = _source_inputs(0)
    second, second_approval = _source_inputs(1, first.record_hash)
    documents = []
    for check, approval in ((first, first_approval), (second, second_approval)):
        documents.append((check, _source_document(approval, check.record_hash)))

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            audit = AuditLog(writer, source.clock)
            for check, document in documents:
                audit.append_pending(
                    "RISK_RECORD",
                    {"record": loads_strict(check.to_json().encode("ascii"))},
                    CONTEXT,
                    risk_record_hash=check.record_hash,
                )
                value = PaperRiskEvent.model_validate(document)
                payload = loads_strict(value.to_bytes())
                head = audit.append_pending("PAPER_RISK_PUBLICATION", payload, CONTEXT)
                outbox_pending(
                    writer, source.clock, CONTEXT, PAPER_RISK_EVENT_KIND, payload, head.sequence
                )

    source.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_actual_core_prefix_and_specific_receipts_survive_reopen_without_paper_ack(
    tmp_path: Path,
) -> None:
    paper_dir = tmp_path / "paper"
    paper_dir.mkdir()
    with physical_owner(paper_dir) as source, core_owner(tmp_path / "core") as core:
        seed_source(source)
        original = page(source, after=0, limit=3)
        assert isinstance(original.rows[1], EntryUsedSourceEntry)
        assert original.source_head_event is not None
        paper_head = source.call(lambda writer: AuditLog(writer, source.clock).verify())
        service = recovery(core)
        result = asyncio.run(
            service.retain_page(original, expected=None, deadline_ns=horizon(core))
        )
        saved = result.progress
        assert result.acknowledgement == "ACK_PENDING"
        assert saved.through_sequence == 3
        assert saved.exhausted
        assert saved.audit.database_name == "core.db"
        assert saved.audit.sequence == 2
        assert saved.through is not None
        assert saved.through.event_id == original.source_head_event.event_id
        assert saved.through.audit_sequence == original.source_head_event.audit_sequence
        (entry,) = saved.entries
        assert entry.event.sequence == 2
        assert entry.paper_risk_audit_sequence == original.rows[1].risk_audit_sequence
        assert entry.entry.risk_record_hash == original.rows[1].risk_record.record_hash
        assert entry.entry.audit_sequence < saved.audit.sequence
        assert Outbox(source).cursor("learn.entry-used.v1") is None
        assert source.call(lambda writer: AuditLog(writer, source.clock).verify()) == paper_head
        settings, clock = core.settings, core.clock
        core.close()
        restored = WriterThread(settings, clock)
        try:
            read = asyncio.run(
                recovery(restored).capture(
                    source_path=original.database_path, deadline_ns=horizon(restored)
                )
            )
            assert read is not None
            assert read.progress_json == saved.progress_json
            assert read.audit == saved.audit
            assert read.entries[0].entry.source_json == entry.entry.source_json
        finally:
            restored.close()


def test_real_pages_use_core_cas_and_original_after_anchor_without_regression(
    tmp_path: Path,
) -> None:
    paper_dir = tmp_path / "paper"
    paper_dir.mkdir()
    with physical_owner(paper_dir) as source, core_owner(tmp_path / "core") as core:
        seed_source(source)
        service = recovery(core)
        first = page(source, after=0, limit=1)
        saved = asyncio.run(
            service.retain_page(first, expected=None, deadline_ns=horizon(core))
        ).progress
        assert saved.through_sequence == 1
        assert not saved.exhausted
        before = core_rows(core)
        stale = page(source, after=0, limit=3)
        with pytest.raises(RepositoryConflictError, match="PROGRESS_CAS_LOST"):
            asyncio.run(service.retain_page(stale, expected=None, deadline_ns=horizon(core)))
        with pytest.raises(RepositoryConflictError, match="AFTER_ANCHOR_CHANGED"):
            asyncio.run(service.retain_page(stale, expected=saved, deadline_ns=horizon(core)))
        assert core_rows(core) == before
        second = page(source, after=saved.through_sequence, limit=2)
        completed = asyncio.run(
            service.retain_page(second, expected=saved, deadline_ns=horizon(core))
        ).progress
        assert completed.previous == saved.audit
        assert completed.through_sequence == 3
        assert completed.exhausted
        # Replaying an older exact page returns its original receipt. It never
        # regresses the actual latest native Core checkpoint.
        before = core_rows(core)
        replay = asyncio.run(service.retain_page(first, expected=None, deadline_ns=horizon(core)))
        assert replay.progress.audit == saved.audit
        latest = asyncio.run(
            service.capture(source_path=first.database_path, deadline_ns=horizon(core))
        )
        assert latest is not None
        assert latest.audit == completed.audit
        assert core_rows(core) == before


def test_first_native_locator_hole_blocks_later_rows_and_repeated_hole_does_not_grow(
    tmp_path: Path,
) -> None:
    paper_dir = tmp_path / "paper"
    paper_dir.mkdir()
    with physical_owner(paper_dir) as source, core_owner(tmp_path / "core") as core:
        seed_source(source, missing=True)
        service = recovery(core)
        actual = page(source, after=0, limit=4)
        result = asyncio.run(service.retain_page(actual, expected=None, deadline_ns=horizon(core)))
        progress = result.progress
        assert progress.through_sequence == 1
        assert progress.held is not None
        assert progress.held.event.sequence == 2
        assert progress.held.reason == "LEGACY_ENTRY_WITHOUT_CHECK_LOCATOR"
        assert progress.held.risk_record_hash is None
        assert progress.entries == ()
        assert not progress.exhausted
        before = core_rows(core)
        following = page(source, after=progress.through_sequence, limit=3)
        held_again = asyncio.run(
            service.retain_page(following, expected=progress, deadline_ns=horizon(core))
        )
        assert held_again.progress.audit == progress.audit
        assert held_again.acknowledgement == "ACK_PENDING"
        assert core_rows(core) == before
        assert Outbox(source).cursor("learn.entry-used.v1") is None


def test_older_real_core_prefix_recovers_even_when_paper_cursor_already_higher(
    tmp_path: Path,
) -> None:
    paper_dir = tmp_path / "paper"
    paper_dir.mkdir()
    with (
        physical_owner(paper_dir) as source,
        core_owner(tmp_path / "old-core") as old_core,
        core_owner(tmp_path / "new-core") as new_core,
    ):
        # old_core is a real earlier empty Core history, kept while the newer
        # Core history and the SAME actual paper.db consumer advance.
        seed_source(source)
        actual = page(source, after=0, limit=3)
        newer = asyncio.run(
            recovery(new_core).retain_page(actual, expected=None, deadline_ns=horizon(new_core))
        )
        assert newer.progress.exhausted
        source.call(
            lambda _writer: Outbox(source).acknowledge(
                "learn.entry-used.v1", through=3, expected_revision=None
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert Outbox(source).cursor("learn.entry-used.v1") == (3, 1)
        service = recovery(old_core)
        assert (
            asyncio.run(
                service.capture(source_path=actual.database_path, deadline_ns=horizon(old_core))
            )
            is None
        )
        replay_from_core = page(source, after=0, limit=3)
        repaired = asyncio.run(
            service.retain_page(replay_from_core, expected=None, deadline_ns=horizon(old_core))
        )
        assert repaired.progress.through_sequence == 3
        assert repaired.progress.exhausted
        assert len(repaired.progress.entries) == 1
        assert (
            repaired.progress.entries[0].entry.source_json
            == newer.progress.entries[0].entry.source_json
        )
        assert Outbox(source).cursor("learn.entry-used.v1") == (3, 1)


def test_core_entry_and_progress_roll_back_together_when_final_original_h_expires(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paper_dir = tmp_path / "paper"
    paper_dir.mkdir()
    with physical_owner(paper_dir) as source, core_owner(tmp_path / "core") as core:
        seed_source(source)
        original = page(source, after=0, limit=3)
        deadline = horizon(core)
        clock = core.clock
        assert isinstance(clock, ManualClock)
        native_append = AuditLog.append_pending

        def append(
            audit: AuditLog,
            action: str,
            payload: object,
            context: AuditContext,
            **metadata: str | None,
        ) -> AuditHead:
            head = native_append(audit, action, payload, context, **metadata)
            if action == "LEARN_ENTRY_SOURCE_ADVANCED":
                clock.advance_ns(deadline - clock.monotonic_ns())
            return head

        monkeypatch.setattr(AuditLog, "append_pending", append)
        with pytest.raises(TimeoutError, match="ENTRY_USED_ORIGINAL_DEADLINE_EXPIRED"):
            asyncio.run(recovery(core).retain_page(original, expected=None, deadline_ns=deadline))
        assert core_rows(core) == ()
        assert Outbox(source).cursor("learn.entry-used.v1") is None


def test_cancelled_observer_settles_the_same_core_page_full_and_expired_exact_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paper_dir = tmp_path / "paper"
    paper_dir.mkdir()
    with physical_owner(paper_dir) as source, core_owner(tmp_path / "core") as core:
        seed_source(source)
        original = page(source, after=0, limit=3)
        service, deadline = recovery(core), horizon(core)
        entered, release = Event(), Event()
        native_transaction = WriterConnection.transaction

        @contextmanager
        def held_commit(writer: WriterConnection) -> Iterator[None]:
            with native_transaction(writer):
                yield
                if writer.settings.path.name == "core.db" and writer.query(
                    "SELECT seq FROM audit_log WHERE action='LEARN_ENTRY_SOURCE_ADVANCED'"
                ):
                    entered.set()
                    if not release.wait(_WAIT_SECONDS):
                        raise TimeoutError("test original Core page COMMIT barrier")

        monkeypatch.setattr(WriterConnection, "transaction", held_commit)

        async def case() -> None:
            async with asyncio.timeout(_WAIT_SECONDS):
                task = asyncio.create_task(
                    service.retain_page(original, expected=None, deadline_ns=deadline)
                )
                try:
                    assert await asyncio.to_thread(entered.wait, _WAIT_SECONDS)
                    clock = core.clock
                    assert isinstance(clock, ManualClock)
                    clock.advance_ns(deadline - clock.monotonic_ns())
                    task.cancel("original Core recovery observer cancelled")
                    delivered = asyncio.Event()
                    asyncio.get_running_loop().call_soon(delivered.set)
                    await delivered.wait()
                finally:
                    release.set()
                with pytest.raises(asyncio.CancelledError):
                    await task
                replay = await service.retain_page(original, expected=None, deadline_ns=deadline)
                assert replay.progress.through_sequence == 3
                assert replay.progress.exhausted
                assert replay.acknowledgement == "ACK_PENDING"
                assert tuple(row[1] for row in core_rows(core)) == (
                    "LEARN_ENTRY_USED_RETAINED",
                    "LEARN_ENTRY_SOURCE_ADVANCED",
                )

        asyncio.run(case())


def test_actual_page_resource_limits_refuse_before_native_core_effects(tmp_path: Path) -> None:
    paper_dir = tmp_path / "paper"
    paper_dir.mkdir()
    with physical_owner(paper_dir) as source, core_owner(tmp_path / "core") as core:
        seed_source(source)
        actual = page(source, after=0, limit=3)
        with pytest.raises(RepositoryError, match="ORIGINAL_PAGE_BOUND_REQUIRED"):
            asyncio.run(
                recovery(core, max_rows=1).retain_page(
                    actual, expected=None, deadline_ns=horizon(core)
                )
            )
        with pytest.raises(RepositoryError, match="PAGE_ALLOCATION_LIMIT"):
            asyncio.run(
                recovery(core, max_bytes=64).retain_page(
                    actual, expected=None, deadline_ns=horizon(core)
                )
            )
        assert core_rows(core) == ()


@dataclass(slots=True)
class _PhysicalRead:
    active: bool = False
    calls: int = 0
    checks: int = 0
    completed: bool = False
    error: BaseException | None = None


def _progress_query(
    patch: pytest.MonkeyPatch, clock: ManualClock, expires_at: int
) -> _PhysicalRead:
    probe = _PhysicalRead()
    native_query, native_mono = WriterConnection.query, clock.monotonic_ns
    target = "SELECT seq FROM audit_log WHERE action=? AND input_ref=? ORDER"
    physical_sql = (
        "WITH RECURSIVE entry_progress_read(n) AS "
        "(VALUES(1) UNION ALL SELECT n+1 FROM entry_progress_read WHERE n<1000000) "
        "SELECT sum(n) FROM entry_progress_read"
    )

    def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if sql.startswith(target):
            probe.calls += 1
            probe.active = True
            try:
                native_query(writer, physical_sql)
                probe.completed = True
                if native_mono() < expires_at:
                    clock.advance_ns(expires_at - native_mono())
            except BaseException as error:
                probe.error = error
                raise
            finally:
                probe.active = False
        return native_query(writer, sql, params)

    patch.setattr(WriterConnection, "query", query)
    return probe


def test_core_progress_read_keeps_parent_token_and_interrupts_real_sql(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paper_dir = tmp_path / "paper"
    paper_dir.mkdir()
    with physical_owner(paper_dir) as source, core_owner(tmp_path / "core") as core:
        seed_source(source)
        original = page(source, after=0, limit=3)
        service = recovery(core)
        saved = asyncio.run(service.retain_page(original, expected=None, deadline_ns=horizon(core)))
        assert saved.progress.exhausted
        before = core_rows(core)
        clock = core.clock
        assert isinstance(clock, ManualClock)
        native_mono = clock.monotonic_ns
        parent_h = horizon(core)
        child_h = native_mono() + (parent_h - native_mono()) // 2
        probe = _progress_query(monkeypatch, clock, child_h)

        def at_progress() -> int:
            if probe.active:
                probe.checks += 1
                if probe.checks == 2:
                    clock.advance_ns(child_h - native_mono())
            return native_mono()

        def parent_check() -> None:
            if native_mono() >= parent_h:
                raise TimeoutError("original Core progress parent deadline")

        monkeypatch.setattr(clock, "monotonic_ns", at_progress)

        def read(writer: WriterConnection) -> None:
            with writer.read_budget(parent_check):
                token = writer._active_read_budget()
                with pytest.raises(
                    TimeoutError, match="ENTRY_USED_ORIGINAL_DEADLINE_EXPIRED"
                ) as caught:
                    service.repository.source_progress_pending(
                        writer, source_path=original.database_path.as_posix(), deadline_ns=child_h
                    )
                assert caught.value is probe.error
                assert writer._active_read_budget() is token
                assert writer.query("SELECT 1") == [(1,)]
            assert writer._active_read_budget() is None
            assert writer.audit_observer_owned

        core.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert probe.calls == 1
        assert probe.checks == 2
        assert not probe.completed
        assert core_rows(core) == before


def test_new_page_horizon_stops_before_second_actual_completed_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paper_dir = tmp_path / "paper"
    paper_dir.mkdir()
    with physical_owner(paper_dir) as source, core_owner(tmp_path / "core") as core:
        _seed_two_entries(source)
        actual = page(source, after=0, limit=2)
        first, second = actual.rows
        assert isinstance(first, EntryUsedSourceEntry)
        assert isinstance(second, EntryUsedSourceEntry)
        assert first.risk_record.record_hash != second.risk_record.record_hash
        service = recovery(core)
        repo = service.repository

        async def retain_originals() -> None:
            for row in (first, second):
                await repo.retain(
                    intent=row.intent,
                    verdict=row.verdict,
                    approval=row.approval,
                    risk_record=row.risk_record,
                    dispatch=row.dispatch,
                    origin_json=row.origin_json,
                    deadline_ns=horizon(core),
                )

        asyncio.run(retain_originals())
        before = core_rows(core)
        assert tuple(row[1] for row in before) == (
            "LEARN_ENTRY_USED_RETAINED",
            "LEARN_ENTRY_USED_RETAINED",
        )
        deadline = horizon(core)
        clock = core.clock
        assert isinstance(clock, ManualClock)
        native_retain = repo.retain_pending
        calls: list[str] = []

        def observed_retain(  # noqa: PLR0913 -- Observe the original full ENTRY signature; no replacement port or packed DTO.
            writer: WriterConnection,
            *,
            intent: TradeIntent,
            verdict: RiskVerdict,
            approval: ApprovedOrderIntent,
            risk_record: RiskCheckRecord,
            dispatch: DispatchRecord,
            origin_json: bytes,
            deadline_ns: int,
        ) -> StoredEntryUsed:
            saved = native_retain(
                writer,
                intent=intent,
                verdict=verdict,
                approval=approval,
                risk_record=risk_record,
                dispatch=dispatch,
                origin_json=origin_json,
                deadline_ns=deadline_ns,
            )
            calls.append(saved.risk_record_hash)
            if len(calls) == 1:
                clock.advance_ns(deadline - clock.monotonic_ns())
            return saved

        monkeypatch.setattr(repo, "retain_pending", observed_retain)
        with pytest.raises(TimeoutError, match="ENTRY_USED_ORIGINAL_DEADLINE_EXPIRED"):
            asyncio.run(service.retain_page(actual, expected=None, deadline_ns=deadline))
        assert calls == [first.risk_record.record_hash]
        assert core_rows(core) == before
        assert Outbox(source).cursor("learn.entry-used.v1") is None


def test_fresh_core_capture_refuses_data_when_original_read_cleanup_reaches_horizon(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paper_dir = tmp_path / "paper"
    paper_dir.mkdir()
    with physical_owner(paper_dir) as source, core_owner(tmp_path / "core") as core:
        seed_source(source)
        actual = page(source, after=0, limit=3)
        service = recovery(core)
        asyncio.run(service.retain_page(actual, expected=None, deadline_ns=horizon(core)))
        before = core_rows(core)
        deadline = horizon(core)
        entered, release = asyncio.Event(), asyncio.Event()
        native_run = WriterThread.run
        calls = 0

        async def delayed[T](owner: WriterThread, operation: Callable[[WriterConnection], T]) -> T:
            nonlocal calls
            value = await native_run(owner, operation)
            if owner is core:
                calls += 1
                entered.set()
                await release.wait()
            return value

        monkeypatch.setattr(WriterThread, "run", delayed)

        async def case() -> None:
            async with asyncio.timeout(_WAIT_SECONDS):
                task = asyncio.create_task(
                    service.capture(source_path=actual.database_path, deadline_ns=deadline)
                )
                try:
                    await entered.wait()
                    clock = core.clock
                    assert isinstance(clock, ManualClock)
                    clock.advance_ns(deadline - clock.monotonic_ns())
                finally:
                    release.set()
                with pytest.raises(TimeoutError, match="ENTRY_USED_ORIGINAL_DEADLINE_EXPIRED"):
                    await task

        asyncio.run(case())
        assert calls == 1
        assert core_rows(core) == before
        core.call(
            lambda writer: writer.query("SELECT 1"), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
