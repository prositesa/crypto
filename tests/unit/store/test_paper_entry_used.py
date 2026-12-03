"""Real paper.db FULL/outbox paging of declared original DTO DATA.

These fixtures exercise physical Store reads, seals, coordinates and reopen,
not an admitted native ENTRY, financial permission or a Core Audit receipt.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from threading import Event as ThreadEvent
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.support import CREATED_UTC_NS, make_intent, make_verdict
from tests.unit.risk.test_paper_native_inputs import native_source
from tests.unit.service.test_paper_entry_used import entry_event_data
from tests.unit.store.test_e4_paper import _DeclaredFinancialData
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import paper_database_settings
from trader.store.repos.base import RepositoryConflictError, outbox_pending
from trader.store.repos.events import read_events
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_entry_used import (
    EntryUsedMissingLocator,
    EntryUsedNonEntry,
    EntryUsedSourceEntry,
    EntryUsedSourcePage,
    read_entry_used_page,
)
from trader.store.repos.paper_risk import (
    PAPER_RISK_EVENT_KIND,
    NativePaperPrimaryReadDeadlineError,
    PaperRiskEvent,
)
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock
from trader_domain.paper_financial import PaperFinancialPolicy, decode_financial
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH, RiskCheckRecord
from trader_domain.risk_verdict import check_record

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from typing import Any


CONTEXT = AuditContext("SYSTEM", "paper.risk", RiskBook.PAPER)


@contextmanager
def physical_owner(data_dir: Path) -> Iterator[WriterThread]:
    owner = WriterThread(
        paper_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), SystemClock()
    )
    try:
        yield owner
    finally:
        owner.close()


def source_check() -> RiskCheckRecord:
    return check_record(
        make_intent(), make_verdict(), prev_hash=GENESIS_HASH, at_utc_ns=CREATED_UTC_NS
    )


def append_source(
    writer: WriterConnection,
    owner: WriterThread,
    *,
    missing: bool = False,
    recorded_check: RiskCheckRecord | None = None,
) -> None:
    audit = AuditLog(writer, owner.clock)
    with writer.transaction():
        check = source_check() if recorded_check is None else recorded_check
        if not missing:
            audit.append_pending(
                "RISK_RECORD",
                {"record": loads_strict(check.to_json().encode("ascii"))},
                CONTEXT,
                risk_record_hash=check.record_hash,
            )
        # The actual audit and outbox counters intentionally differ. The reader
        # must expose both coordinates, never map one counter onto the other.
        head = audit.append_pending("UNIT_PREFIX", {"declared": "DATA"}, CONTEXT)
        outbox_pending(
            writer, owner.clock, CONTEXT, "UNIT_PREFIX", {"declared": "DATA"}, head.sequence
        )
        legacy = entry_event_data()
        entries = (
            (legacy, {**legacy, "entry_risk_record_hash": check.record_hash})
            if missing
            else ({**legacy, "entry_risk_record_hash": check.record_hash},)
        )
        for document in entries:
            value = PaperRiskEvent.model_validate(document)
            payload = loads_strict(value.to_bytes())
            head = audit.append_pending("PAPER_RISK_PUBLICATION", payload, CONTEXT)
            outbox_pending(
                writer, owner.clock, CONTEXT, PAPER_RISK_EVENT_KIND, payload, head.sequence
            )
        head = audit.append_pending("UNIT_SUFFIX", {"declared": "tail"}, CONTEXT)
        outbox_pending(
            writer, owner.clock, CONTEXT, "UNIT_SUFFIX", {"declared": "tail"}, head.sequence
        )


def page(owner: WriterThread, *, after: int, limit: int) -> EntryUsedSourcePage:
    deadline = owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

    def read(writer: WriterConnection) -> EntryUsedSourcePage:
        def check() -> None:
            if owner.clock.monotonic_ns() >= deadline:
                raise NativePaperPrimaryReadDeadlineError("UNIT_SOURCE_READ_DEADLINE")

        with writer.read_budget(check):
            return read_entry_used_page(writer, after_sequence=after, limit=limit)

    return owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_actual_outbox_prefix_keeps_all_coordinates_and_original_sealed_entry(
    data_dir: Path,
) -> None:
    with physical_owner(data_dir) as owner:
        owner.call(
            lambda writer: append_source(writer, owner), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        before = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
        original = owner.call(lambda writer: read_events(writer, after=0, limit=3))
        first = page(owner, after=0, limit=1)
        assert first.database_path == owner.settings.path
        assert first.after_event is None
        assert first.through_sequence == 1
        assert first.source_head_event == original[-1]
        assert first.source_head_sequence == 3
        assert not first.exhausted
        assert isinstance(first.rows[0], EntryUsedNonEntry)
        assert first.rows[0].event == original[0]
        second = page(owner, after=first.through_sequence, limit=1)
        assert second.after_event == original[0]
        (entry,) = second.rows
        assert isinstance(entry, EntryUsedSourceEntry)
        assert entry.event == original[1]
        assert entry.event.sequence != entry.event.audit_sequence
        assert entry.risk_audit_sequence < entry.event.audit_sequence
        assert entry.risk_record == source_check()
        assert entry.intent == make_intent()
        assert entry.verdict == make_verdict()
        assert entry.approval.verdict_hash == entry.verdict.verdict_hash
        assert entry.dispatch.key.intent_id == entry.intent.intent_id
        assert entry.origin_json.decode("ascii") == entry_event_data()["plan_origin_json"]
        third = page(owner, after=second.through_sequence, limit=1)
        assert third.after_event == original[1]
        assert third.source_head_event == original[2]
        assert third.exhausted
        empty = page(owner, after=3, limit=1)
        assert empty.rows == ()
        assert empty.after_event == empty.source_head_event == original[2]
        assert empty.exhausted
        # Reading added no audit/outbox effect or FULL commit.
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == before


def test_legacy_and_absent_audited_check_stay_typed_unavailable_rows(data_dir: Path) -> None:
    with physical_owner(data_dir) as owner:
        owner.call(lambda writer: append_source(writer, owner, missing=True))
        actual = page(owner, after=0, limit=4)
        assert actual.exhausted  # Source exhaustion alone is no Core completion proof.
        assert isinstance(actual.rows[0], EntryUsedNonEntry)
        legacy, missing = actual.rows[1:3]
        assert isinstance(legacy, EntryUsedMissingLocator)
        assert legacy.reason == "LEGACY_ENTRY_WITHOUT_CHECK_LOCATOR"
        assert legacy.risk_record_hash is None
        assert isinstance(missing, EntryUsedMissingLocator)
        assert missing.reason == "AUDITED_RISK_CHECK_MISSING"
        assert missing.risk_record_hash == source_check().record_hash
        assert (legacy.event.sequence, missing.event.sequence) == (2, 3)
        assert isinstance(actual.rows[3], EntryUsedNonEntry)


def test_committed_source_reopen_preserves_head_prefix_and_entry_locator(data_dir: Path) -> None:
    with physical_owner(data_dir) as owner:
        owner.call(lambda writer: append_source(writer, owner))
        before = page(owner, after=1, limit=2)
    with physical_owner(data_dir) as reopened:
        after = page(reopened, after=1, limit=2)
        assert after == before
        assert isinstance(after.rows[0], EntryUsedSourceEntry)
        assert after.rows[0].risk_record.record_hash == source_check().record_hash


@pytest.mark.parametrize(("after", "limit"), [(-1, 1), (True, 1), (0, 0), (0, 1001)])
def test_original_reader_bounds_are_not_relaxed(data_dir: Path, after: int, limit: int) -> None:
    with physical_owner(data_dir) as owner, pytest.raises(ValueError, match="read bounds refused"):
        page(owner, after=after, limit=limit)


def test_after_ahead_of_source_is_refused_instead_of_clean_exhaustion(data_dir: Path) -> None:
    with physical_owner(data_dir) as owner:
        empty = page(owner, after=0, limit=1)
        assert empty.rows == ()
        assert empty.source_head_event is None
        with pytest.raises(AuditIntegrityError, match="SOURCE_COORDINATE_CHANGED"):
            page(owner, after=1, limit=1)


def test_original_physical_read_budget_aborts_the_page(data_dir: Path) -> None:
    with physical_owner(data_dir) as owner:
        owner.call(lambda writer: append_source(writer, owner))

        def read(writer: WriterConnection) -> None:
            def expired() -> None:
                raise NativePaperPrimaryReadDeadlineError("UNIT_IMMUTABLE_DEADLINE_EXPIRED")

            with writer.read_budget(expired):
                read_entry_used_page(writer, after_sequence=0, limit=1)

        with pytest.raises(NativePaperPrimaryReadDeadlineError, match="IMMUTABLE_DEADLINE_EXPIRED"):
            owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_a_distinct_sealed_decision_cannot_be_joined_to_the_original_entry(data_dir: Path) -> None:
    intent = make_intent(leg=1)
    assert intent.intent_id != make_intent().intent_id
    different = check_record(
        intent,
        make_verdict(intent_id=intent.intent_id),
        prev_hash=GENESIS_HASH,
        at_utc_ns=CREATED_UTC_NS,
    )
    with physical_owner(data_dir) as owner:
        owner.call(lambda writer: append_source(writer, owner, recorded_check=different))
        with pytest.raises(AuditIntegrityError, match="ORIGINAL_CHECK_BINDING_CHANGED"):
            page(owner, after=0, limit=3)


@contextmanager
def outbox_repository(
    data_dir: Path, clock: ManualClock, *, seed: bool
) -> Iterator[PaperRepository]:
    """Original Store/financial DTO constructors only, no native owner/admission."""
    owner = WriterThread(
        paper_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        declared = native_source()
        cut = decode_financial(declared.cut_json.encode("ascii"))
        policy = PaperFinancialPolicy.model_validate_json(declared.policy_json, strict=True)
        repository = PaperRepository(
            owner, financial_policy=policy, financial_source=_DeclaredFinancialData(cut)
        )
        if seed:
            owner.call(
                lambda writer: append_source(writer, owner),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
        yield repository
    finally:
        owner.close()


async def ack_count(repository: PaperRepository) -> int:
    rows = await repository.owner.run(
        lambda writer: writer.query("SELECT COUNT(*) FROM audit_log WHERE action='OUTBOX_ACK'")
    )
    value = rows[0][0]
    assert type(value) is int
    return value


def test_async_cursor_ack_keep_original_single_full_idempotence_and_cas(
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = ManualClock(CREATED_UTC_NS)
    deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    with outbox_repository(data_dir, clock, seed=True) as repository:
        transaction = WriterConnection.transaction
        fulls: list[Path] = []

        @contextmanager
        def observed(writer: WriterConnection) -> Iterator[None]:
            fulls.append(writer.settings.path)
            with transaction(writer):
                yield

        monkeypatch.setattr(WriterConnection, "transaction", observed)

        async def scenario() -> None:
            assert await repository.entry_used_cursor(deadline_ns=deadline) is None
            assert fulls == []
            assert await repository.entry_used_acknowledge(
                through=2, expected_revision=None, deadline_ns=deadline
            ) == (2, 1)
            assert len(fulls) == 1
            assert await ack_count(repository) == 1
            assert await repository.entry_used_cursor(deadline_ns=deadline) == (2, 1)
            # ORIGINAL same-through replay precedes stale expected-revision CAS,
            # inside the ORIGINAL FULL. It adds no new audit/cursor effect.
            assert await repository.entry_used_acknowledge(
                through=2, expected_revision=99, deadline_ns=deadline
            ) == (2, 1)
            assert len(fulls) == 2
            assert await ack_count(repository) == 1
            with pytest.raises(RepositoryConflictError, match="CURSOR_CAS_LOST"):
                await repository.entry_used_acknowledge(
                    through=3, expected_revision=None, deadline_ns=deadline
                )
            with pytest.raises(RepositoryConflictError, match="CURSOR_CANNOT_SKIP_MISSING_EVENT"):
                await repository.entry_used_acknowledge(
                    through=4, expected_revision=1, deadline_ns=deadline
                )
            assert await ack_count(repository) == 1
            assert await repository.entry_used_cursor(deadline_ns=deadline) == (2, 1)
            # Existing consumers retain defaultNone behavior on the original
            # sync API, called on its real Writer rather than the event loop.
            assert await repository.owner.run(
                lambda _writer: repository.outbox.acknowledge(
                    "unit.legacy", through=1, expected_revision=None
                )
            ) == (1, 1)
            assert await repository.entry_used_cursor(deadline_ns=deadline) == (2, 1)

        asyncio.run(scenario())


def test_expired_new_cursor_and_ack_do_not_open_a_full(
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    clock = ManualClock(CREATED_UTC_NS, start_monotonic_ns=deadline)
    with outbox_repository(data_dir, clock, seed=True) as repository:
        transaction = WriterConnection.transaction
        fulls: list[Path] = []

        @contextmanager
        def observed(writer: WriterConnection) -> Iterator[None]:
            fulls.append(writer.settings.path)
            with transaction(writer):
                yield

        monkeypatch.setattr(WriterConnection, "transaction", observed)

        async def scenario() -> None:
            with pytest.raises(NativePaperPrimaryReadDeadlineError, match="DEADLINE_EXPIRED"):
                await repository.entry_used_cursor(deadline_ns=deadline)
            with pytest.raises(NativePaperPrimaryReadDeadlineError, match="DEADLINE_EXPIRED"):
                await repository.entry_used_acknowledge(
                    through=1, expected_revision=None, deadline_ns=deadline
                )
            assert fulls == []
            assert await repository.entry_used_cursor(deadline_ns=deadline * 2) is None
            assert await ack_count(repository) == 0

        asyncio.run(scenario())


def test_expiry_before_original_ack_commit_rolls_back_its_audit_and_cursor(
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    clock = ManualClock(CREATED_UTC_NS)
    with outbox_repository(data_dir, clock, seed=True) as repository:
        append = AuditLog.append_pending

        def expire_after_audit(self: AuditLog, action: str, *args: Any, **kwargs: Any) -> object:
            result = append(self, action, *args, **kwargs)
            if action == "OUTBOX_ACK":
                clock.advance_ns(deadline)
            return result

        monkeypatch.setattr(AuditLog, "append_pending", expire_after_audit)

        async def scenario() -> None:
            with pytest.raises(NativePaperPrimaryReadDeadlineError, match="DEADLINE_EXPIRED"):
                await repository.entry_used_acknowledge(
                    through=1, expected_revision=None, deadline_ns=deadline
                )
            assert await repository.entry_used_cursor(deadline_ns=deadline * 2) is None
            assert await ack_count(repository) == 0

        asyncio.run(scenario())


@pytest.mark.parametrize("cancel_observer", [False, True])
def test_actual_completed_ack_survives_late_return_or_cancelled_observer(
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    cancel_observer: bool,
) -> None:
    deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    clock = ManualClock(CREATED_UTC_NS)
    with outbox_repository(data_dir, clock, seed=True) as repository:
        transaction = WriterConnection.transaction
        release = ThreadEvent()
        fulls: list[Path] = []

        async def scenario() -> None:
            loop, committed = asyncio.get_running_loop(), asyncio.Event()

            @contextmanager
            def held_return(writer: WriterConnection) -> Iterator[None]:
                fulls.append(writer.settings.path)
                with transaction(writer):
                    yield
                # The ORIGINAL physical FULL has actually completed. Hold only
                # its return, not a transaction/lock across auxiliary I/O.
                loop.call_soon_threadsafe(committed.set)
                if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    raise TimeoutError("UNIT_ACK_RETURN_RELEASE_MISSING")

            monkeypatch.setattr(WriterConnection, "transaction", held_return)
            observer = asyncio.create_task(
                repository.entry_used_acknowledge(
                    through=2, expected_revision=None, deadline_ns=deadline
                )
            )
            try:
                await asyncio.wait_for(committed.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                clock.advance_ns(deadline)
                if cancel_observer:
                    observer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observer
                release.set()
                if not cancel_observer:
                    assert await asyncio.wait_for(observer, FUNCTIONAL_JOURNAL_WAIT_MS / 1000) == (
                        2,
                        1,
                    )
                # A genuinely fresh recovery operation reads the actual durable
                # cursor. No new ACK/financial operation or expired query occurs.
                assert await repository.entry_used_cursor(deadline_ns=deadline * 2) == (2, 1)
                assert len(fulls) == 1
                assert await ack_count(repository) == 1
            finally:
                release.set()
                await asyncio.wait_for(
                    asyncio.gather(observer, return_exceptions=True),
                    FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
                )

        asyncio.run(scenario())


def test_actual_async_consumer_cursor_reopens_without_replaying_an_ack(data_dir: Path) -> None:
    deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    clock = ManualClock(CREATED_UTC_NS)
    with outbox_repository(data_dir, clock, seed=True) as repository:

        async def first() -> None:
            assert await repository.entry_used_acknowledge(
                through=2, expected_revision=None, deadline_ns=deadline
            ) == (2, 1)

        asyncio.run(first())
    with outbox_repository(data_dir, clock, seed=False) as reopened:

        async def second() -> None:
            assert await reopened.entry_used_cursor(deadline_ns=deadline) == (2, 1)
            assert await ack_count(reopened) == 1

        asyncio.run(second())
