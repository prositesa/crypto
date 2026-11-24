"""LIVE orders Store integration DATA; no exchange, service or native-peer acceptance."""

import asyncio
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from threading import Event
from types import FrameType
from typing import Any, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.recon.test_compare import fill
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 - fixture registration
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 - fixture registration
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - fixture registration
from tests.unit.store.support import timeout_s
from tests.unit.store.test_amendments import observed
from trader.admin.api.api import ReadResult
from trader.store import DatabaseSettings, SynchronousMode, audit_db, core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.journal_db import DbJournal
from trader.store.migrate import SchemaFact, SchemaKind, migration, paper_database_settings
from trader.store.reader_thread import ReaderThread
from trader.store.repos.admin import AdminReadError, AdminReadRepository
from trader.store.repos.portfolio import PortfolioRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.admin_composition import compose_admin
from trader.sys.service.admin_reads import SchemaReads, StoreAdminReads, _order
from trader.sys.service.retained_job import RetainedJob
from trader_domain.admin_wire import (
    AdminRequest,
    FillsListRequest,
    JournalTailRequest,
    OrdersListRequest,
    ReadReply,
    ReleaseSchemasRequest,
    encode_reply,
)
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock
from trader_domain.health_wire import WireError
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import JsonObject


def orders(limit: int = 5, book: RiskBook = RiskBook.LIVE) -> OrdersListRequest:
    return OrdersListRequest(v=1, request_id="orders-1", verb="orders.list", book=book, limit=limit)


def read(adapter: StoreAdminReads, request_: AdminRequest) -> ReadResult | None:
    return asyncio.run(adapter.read(request_))


def changes(owner: WriterThread) -> tuple[object, ...]:
    return owner.call(
        lambda writer: (
            writer.query("SELECT total_changes()"),
            AuditLog(writer, owner.clock).head(),
            writer.query("SELECT COUNT(*) FROM event_outbox"),
        )
    )


def test_orders_are_verified_bounded_stably_ordered_and_never_write(owner: WriterThread) -> None:
    journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    records = [make_record(seed) for seed in (0, 2, 1)]
    for record in records:
        journal.reserve(record)
    before = changes(owner)
    result = read(StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), orders(2))
    assert result is not None
    assert result.as_of_utc_ns == owner.clock.now_utc_ns()
    assert [dict(row)["client_id"] for row in result.rows] == [
        str(records[1].client_id),
        str(records[2].client_id),
    ]
    first = dict(result.rows[0])
    assert (first["qty"], first["cum_qty"], first["state"], first["reduce_only"]) == (
        "1",
        "0",
        "CREATED",
        False,
    )
    assert set(first) == {
        "client_id",
        "book",
        "venue_id",
        "venue",
        "symbol",
        "order_id",
        "kind",
        "side",
        "state",
        "qty",
        "price",
        "cum_qty",
        "reduce_only",
        "revision",
        "ts_utc_ns",
    }
    assert changes(owner) == before


def test_wrong_database_owner_is_refused_not_silently_queried(
    tmp_path: Path,
    clock: ManualClock,
) -> None:
    path = tmp_path / "paper"
    path.mkdir()
    paper = WriterThread(paper_database_settings(path, busy_timeout_ms=500), clock)
    try:
        with pytest.raises(AdminReadError, match="CORE_OWNER_REQUIRED"):
            StoreAdminReads(paper, timeout_ms=500)
    finally:
        paper.close()


def test_read_wait_budget_and_cancellation_do_not_turn_late_reads_into_writes(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from trader.store.connection import Params, ReaderConnection, Row  # noqa: PLC0415

    started, release = Event(), Event()
    original = ReaderConnection.query

    def block(reader: ReaderConnection, sql: str, params: Params = ()) -> list[Row]:
        result = original(reader, sql, params)
        if "FROM audit_log WHERE seq>" in sql:
            started.set()
            assert release.wait(timeout_s())
        return result

    monkeypatch.setattr(ReaderConnection, "query", block)

    async def retired() -> None:
        async with asyncio.timeout(timeout_s()):
            while owner._reader._admission.locked():  # noqa: ASYNC110
                await asyncio.sleep(0)

    async def scenario() -> None:
        try:
            assert await StoreAdminReads(owner, timeout_ms=1).read(orders()) is None
        finally:
            release.set()
            await retired()
        # No old worker or admission may lend BUSY to the next actual read.
        started.clear()
        release.clear()
        pending = asyncio.create_task(
            StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).read(orders())
        )
        try:
            assert await asyncio.to_thread(started.wait, timeout_s())
            assert not pending.done()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        finally:
            release.set()
            try:
                if not pending.done():
                    await pending
            finally:
                await retired()

    before = changes(owner)
    asyncio.run(scenario())
    assert changes(owner) == before


@pytest.mark.parametrize("fault", ["tamper", "sql", "unsafe"])
def test_real_materialized_or_sql_failure_is_unavailable_without_write(
    owner: WriterThread,
    fault: str,
) -> None:
    if fault == "unsafe":
        observed(owner, order_id="unsafe\n")
    else:
        DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve(make_record())
        statement = (
            'UPDATE "order" SET cum_qty=9,revision=revision+1'
            if fault == "tamper"
            else 'DROP TABLE "order"'
        )
        owner.call(lambda writer: writer.execute(statement))
    before = changes(owner)
    if fault == "sql":
        with pytest.raises(AdminReadError, match=r"^ADMIN_READ_DATABASE_UNAVAILABLE$"):
            asyncio.run(
                AdminReadRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).orders(
                    RiskBook.LIVE, 1
                )
            )
    assert read(StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), orders()) is None
    assert changes(owner) == before


@pytest.mark.parametrize("bad", [True, 0, -1, 501, "1"])
def test_bounds_and_unsafe_request_are_refused(owner: WriterThread, bad: object) -> None:
    before = changes(owner)
    with pytest.raises(AdminReadError, match="LIMIT_REFUSED"):
        asyncio.run(
            AdminReadRepository(owner, timeout_ms=500).orders(RiskBook.LIVE, cast("int", bad))
        )
    assert (
        read(StoreAdminReads(owner, timeout_ms=500), orders().model_copy(update={"limit": bad}))
        is None
    )
    assert changes(owner) == before


@pytest.mark.parametrize("bad", [True, 0, -1, "500"])
def test_wait_requires_explicit_native_positive_bound(owner: WriterThread, bad: object) -> None:
    with pytest.raises(AdminReadError, match="WAIT_REQUIRED"):
        StoreAdminReads(owner, timeout_ms=cast("int", bad))


def test_uncomposed_and_closed_owner_never_claim_other_books(owner: WriterThread) -> None:
    adapter = StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    before = changes(owner)
    with pytest.raises(AdminReadError, match="BOOK_REFUSED"):
        asyncio.run(AdminReadRepository(owner, timeout_ms=500).orders(RiskBook.PAPER, 1))
    assert read(adapter, orders(book=RiskBook.PAPER)) is None
    assert read(
        adapter, JournalTailRequest(v=1, request_id="j", verb="journal.tail", limit=1)
    ) == ReadResult(owner.clock.now_utc_ns(), ())
    assert changes(owner) == before
    owner.close()
    assert read(adapter, orders()) is None


def test_full_frame_cap_refuses_actual_large_safe_order_rows(owner: WriterThread) -> None:
    for index in range(500):
        observed(owner, client_id=f"entL00{index:026d}", order_id="A" * 512)
    before = changes(owner)
    snapshot = asyncio.run(
        AdminReadRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).orders(RiskBook.LIVE, 500)
    )
    assert len(snapshot.rows) == 500
    with pytest.raises(WireError):
        encode_reply(
            ReadReply(
                v=1,
                request_id="cap",
                verb="orders.list",
                as_of_utc_ns=snapshot.as_of_utc_ns,
                rows=tuple(_order(row) for row in snapshot.rows),
            )
        )
    adapter = StoreAdminReads(owner, timeout_ms=int(timeout_s() * 1000))
    assert read(adapter, orders(500)) is None
    assert changes(owner) == before


def test_real_service_long_committed_history_keeps_original_500ms_read_budget(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real SystemClock/SQLite and actual AdminApi; no exchange or live authority."""

    clock = SystemClock()
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=500)
    try:
        runtime.open_writer(core_database_settings(data_dir), wait_for_dead_holder=True)
        owner = runtime.core_writer
        record = make_record(1)
        DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve(record)
        owner.call(
            lambda _writer: PortfolioRepository(owner).fill(fill(trade_id="long-history-fill")),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )

        def seed(writer: WriterConnection) -> None:
            audit = AuditLog(writer, clock)
            with writer.transaction():
                for index in range(20_000):
                    audit.append_pending(
                        "LONG_HISTORY",
                        {"index": index},
                        AuditContext("SYSTEM", "test.long-history"),
                    )

        owner.call(seed, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        original = audit_db._body
        checked: list[object] = []

        def rows(values: dict[str, object]) -> JsonObject:
            checked.append(values["seq"])
            return original(values)

        monkeypatch.setattr(audit_db, "_body", rows)
        api = compose_admin(runtime)
        assert runtime.journal_timeout_ms == 500
        before = changes(owner)

        async def scenario() -> None:
            order_reply = await api.handle(1002, orders())
            fill_reply = await api.handle(
                1002,
                FillsListRequest(
                    v=1, request_id="long-fill", verb="fills.list", book=RiskBook.LIVE, limit=5
                ),
            )
            journal_reply = await api.handle(
                1002, JournalTailRequest(v=1, request_id="long-audit", verb="journal.tail", limit=5)
            )
            assert isinstance(order_reply, ReadReply)
            assert isinstance(fill_reply, ReadReply)
            assert isinstance(journal_reply, ReadReply)
            assert len(order_reply.rows) == 1
            assert dict(order_reply.rows[0])["client_id"] == record.client_id
            assert len(fill_reply.rows) == 1
            assert dict(fill_reply.rows[0])["trade_id"] == "long-history-fill"
            assert len(journal_reply.rows) == 5

        asyncio.run(scenario())
        assert len(checked) == 3  # Complete native anchor body once per real request.
        assert len(set(checked)) == 1
        assert changes(owner) == before
    finally:
        runtime.close()


def test_nested_native_writer_commit_preserves_real_long_history_service_budget(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real SystemClock/SQLite and actual AdminApi; no exchange or live authority."""

    clock = SystemClock()
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=500)
    try:
        runtime.open_writer(core_database_settings(data_dir), wait_for_dead_holder=True)
        owner = runtime.core_writer
        record = make_record(1)
        DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve(record)
        owner.call(
            lambda _writer: PortfolioRepository(owner).fill(fill(trade_id="long-history-fill")),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )

        def seed(writer: WriterConnection) -> None:
            audit = AuditLog(writer, clock)
            with writer.transaction():
                for index in range(20_000):
                    audit.append_pending(
                        "LONG_HISTORY",
                        {"index": index},
                        AuditContext("SYSTEM", "test.long-history"),
                    )
                owner.call(
                    lambda same_writer: AuditLog(same_writer, clock).append_pending(
                        "NESTED_COMMIT", {}, AuditContext("SYSTEM", "test.nested-history")
                    )
                )

        owner.call(seed, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        original = audit_db._body
        checked: list[object] = []

        def rows(values: dict[str, object]) -> JsonObject:
            checked.append(values["seq"])
            return original(values)

        monkeypatch.setattr(audit_db, "_body", rows)
        api = compose_admin(runtime)
        assert runtime.journal_timeout_ms == 500
        before = changes(owner)

        async def scenario() -> None:
            order_reply = await api.handle(1002, orders())
            fill_reply = await api.handle(
                1002,
                FillsListRequest(
                    v=1, request_id="long-fill", verb="fills.list", book=RiskBook.LIVE, limit=5
                ),
            )
            journal_reply = await api.handle(
                1002, JournalTailRequest(v=1, request_id="long-audit", verb="journal.tail", limit=5)
            )
            assert isinstance(order_reply, ReadReply)
            assert isinstance(fill_reply, ReadReply)
            assert isinstance(journal_reply, ReadReply)
            assert len(order_reply.rows) == 1
            assert dict(order_reply.rows[0])["client_id"] == record.client_id
            assert len(fill_reply.rows) == 1
            assert dict(fill_reply.rows[0])["trade_id"] == "long-history-fill"
            assert len(journal_reply.rows) == 5

        asyncio.run(scenario())
        assert len(checked) == 3  # Complete native anchor body once per real request.
        assert len(set(checked)) == 1
        assert changes(owner) == before
    finally:
        runtime.close()


@pytest.mark.parametrize("fault", ["tamper", "sql", "unsafe"])
def test_only_an_integrity_failure_reaches_the_integrity_observer(
    owner: WriterThread,
    fault: str,
) -> None:
    """PR83 review: a detected tamper is no longer only a silent UNAVAILABLE. The reply
    stays UNAVAILABLE and the read still writes nothing; the observer gets the closed verb."""
    if fault == "unsafe":
        observed(owner, order_id="unsafe\n")
    else:
        DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve(make_record())
        statement = (
            'UPDATE "order" SET cum_qty=9,revision=revision+1'
            if fault == "tamper"
            else 'DROP TABLE "order"'
        )
        owner.call(lambda writer: writer.execute(statement))
    seen: list[str] = []
    before = changes(owner)
    adapter = StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, integrity=seen.append)
    assert read(adapter, orders()) is None
    assert seen == (["orders.list"] if fault == "tamper" else [])
    assert changes(owner) == before


def test_failing_integrity_observer_never_leaks_past_unavailable(owner: WriterThread) -> None:
    DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve(make_record())
    owner.call(lambda writer: writer.execute('UPDATE "order" SET cum_qty=9,revision=revision+1'))
    calls: list[str] = []

    def broken(verb: str) -> None:
        calls.append(verb)
        raise RuntimeError("observer down")

    adapter = StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, integrity=broken)
    assert read(adapter, orders()) is None
    assert calls == ["orders.list"]
    with pytest.raises(AdminReadError, match=r"^ADMIN_INTEGRITY_OBSERVER_REQUIRED$"):
        StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, integrity=cast("Any", 1))


@pytest.fixture
def schema_runtime(data_dir: Path) -> Iterator[ExecutionStoreRuntime]:
    """Actual isolated Store metadata; no installed/native release or UID proof."""
    runtime = ExecutionStoreRuntime(
        ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        runtime.open_writer(core_database_settings(data_dir), wait_for_dead_holder=True)
        runtime.open_market_schema(
            DatabaseSettings(
                path=data_dir / "market.db",
                synchronous=SynchronousMode.NORMAL,
                busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            ),
            wait_for_dead_holder=True,
        )
        yield runtime
    finally:
        runtime.close()


def _schema_command() -> ReleaseSchemasRequest:
    return ReleaseSchemasRequest(v=1, request_id="actual-schema", verb="release.schemas")


def _assert_actual_schema_pair(facts: tuple[SchemaFact, SchemaFact] | None) -> None:
    assert facts is not None
    assert tuple(fact.database_name for fact in facts) == ("core.db", "market.db")
    for fact, kind in zip(facts, (SchemaKind.CORE, SchemaKind.MARKET), strict=True):
        assert type(fact) is SchemaFact
        registered = migration(kind)
        assert fact.version == registered.version
        assert fact.migration_name == registered.name
        assert fact.checksum == registered.checksum
        assert len(fact.schema_sha256) == 64
        assert type(fact.observed_utc_ns) is int


def test_schema_reads_observe_real_pair_freshly_without_store_writes(
    schema_runtime: ExecutionStoreRuntime,
) -> None:
    clock = schema_runtime.clock
    assert type(clock) is ManualClock
    owner = schema_runtime.core_writer
    before = changes(owner)

    async def scenario() -> None:
        source = SchemaReads(schema_runtime)
        try:
            assert source.runtime is schema_runtime
            assert source.core_owner is owner
            first = await source.read()
            _assert_actual_schema_pair(first)
            clock.step_utc_ns(17)
            fresh = await source.read()
            _assert_actual_schema_pair(fresh)
            assert first is not None
            assert fresh is not None
            assert tuple(fact.observed_utc_ns for fact in fresh) == tuple(
                fact.observed_utc_ns + 17 for fact in first
            )
            adapter = StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, schemas=source)
            reply = await adapter.read(_schema_command())
            assert reply is not None
            assert tuple(dict(row)["database_name"] for row in reply.rows) == (
                "core.db",
                "market.db",
            )
        finally:
            await source.reap()

    asyncio.run(scenario())
    assert changes(owner) == before


def test_schema_reads_use_original_reader_while_financial_writer_job_is_held(
    schema_runtime: ExecutionStoreRuntime,
) -> None:
    owner = schema_runtime.core_writer
    entered, release = Event(), Event()
    before = changes(owner)

    def held_writer(_writer: WriterConnection) -> None:
        entered.set()
        assert release.wait(timeout_s() * 2)

    async def scenario() -> None:
        source = SchemaReads(schema_runtime)
        try:
            _assert_actual_schema_pair(await source.read())
            blocker = asyncio.create_task(owner.run(held_writer))
            try:
                assert await asyncio.to_thread(entered.wait, timeout_s())
                async with asyncio.timeout(timeout_s()):
                    observed = await source.read()
                    if observed is not None:
                        _assert_actual_schema_pair(observed)
                assert not release.is_set()
                assert not blocker.done()
            finally:
                release.set()
                await blocker
            _assert_actual_schema_pair(await source.read())
        finally:
            release.set()
            await source.reap()

    asyncio.run(scenario())
    assert changes(owner) == before


def test_schema_reads_missing_market_never_substitute_paper_or_provision_on_read(
    data_dir: Path, clock: ManualClock
) -> None:
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(core_database_settings(data_dir), wait_for_dead_holder=True)
        paper = runtime.open_paper(
            paper_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        )
        assert paper.database_name == "paper.db"
        before = changes(runtime.core_writer)

        async def scenario() -> None:
            missing = SchemaReads(runtime)
            try:
                assert await missing.read() is None
                assert not (data_dir / "market.db").exists()
            finally:
                await missing.reap()
            await asyncio.to_thread(
                runtime.open_market_schema,
                DatabaseSettings(
                    path=data_dir / "market.db",
                    synchronous=SynchronousMode.NORMAL,
                    busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                ),
                wait_for_dead_holder=True,
            )
            current = SchemaReads(runtime)
            try:
                _assert_actual_schema_pair(await current.read())
            finally:
                await current.reap()

        asyncio.run(scenario())
        assert changes(runtime.core_writer) == before
    finally:
        runtime.close()


@pytest.mark.parametrize("fault", ["clock", "core", "market", "generation", "budget"])
def test_schema_reads_reject_same_runtime_context_drift_and_fresh_owner_restores(
    schema_runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    owner = schema_runtime.core_writer
    before = changes(owner)

    async def scenario() -> None:
        source = SchemaReads(schema_runtime)
        try:
            _assert_actual_schema_pair(await source.read())
            with monkeypatch.context() as changed:
                if fault == "clock":
                    changed.setattr(schema_runtime, "clock", ManualClock(1_800_000_000_000_000_000))
                elif fault == "core":
                    changed.setattr(schema_runtime, "_core", None)
                elif fault == "market":
                    changed.setattr(schema_runtime, "_market", None)
                elif fault == "generation":
                    changed.setattr(schema_runtime, "_generation", object())
                else:
                    assert fault == "budget"
                    changed.setattr(
                        schema_runtime, "journal_timeout_ms", FUNCTIONAL_JOURNAL_WAIT_MS + 1
                    )
                assert await source.read() is None
        finally:
            await source.reap()
        restored = SchemaReads(schema_runtime)
        try:
            _assert_actual_schema_pair(await restored.read())
        finally:
            await restored.reap()

    asyncio.run(scenario())
    assert changes(owner) == before


def test_schema_cancel_keeps_original_market_job_retained_until_physical_reap(
    schema_runtime: ExecutionStoreRuntime,
) -> None:
    market = schema_runtime._market
    assert market is not None
    start_code = RetainedJob.start.__code__
    previous_profile = sys.getprofile()
    observed: list[RetainedJob[object]] = []
    owner = schema_runtime.core_writer
    before = changes(owner)

    async def scenario() -> None:
        source = SchemaReads(schema_runtime)
        started = asyncio.Event()

        def observe(frame: FrameType, event: str, _argument: object) -> None:
            if event == "return" and frame.f_code is start_code:
                native = frame.f_locals["self"]
                assert type(native) is RetainedJob
                observed.append(native)
                started.set()

        try:
            _assert_actual_schema_pair(await source.read())
            with market._state:
                sys.setprofile(observe)
                pending = asyncio.create_task(source.read())
                try:
                    async with asyncio.timeout(timeout_s()):
                        await started.wait()
                    assert observed[-1].pending
                    pending.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await pending
                    close = asyncio.create_task(source.reap())
                    await asyncio.sleep(0)
                    assert not close.done()
                    assert not observed[-1].physical_reaped
                finally:
                    sys.setprofile(previous_profile)
            async with asyncio.timeout(timeout_s()):
                await close
            assert all(job.physical_reaped for job in observed)
        finally:
            sys.setprofile(previous_profile)
            await source.reap()
        restored = SchemaReads(schema_runtime)
        try:
            _assert_actual_schema_pair(await restored.read())
        finally:
            await restored.reap()

    asyncio.run(scenario())
    assert changes(owner) == before


def test_schema_one_outer_deadline_refuses_late_market_result_without_reuse(
    schema_runtime: ExecutionStoreRuntime,
) -> None:
    clock = schema_runtime.clock
    assert type(clock) is ManualClock
    market = schema_runtime._market
    assert market is not None
    start_code = RetainedJob.start.__code__
    previous_profile = sys.getprofile()
    observed: list[RetainedJob[object]] = []

    async def scenario() -> None:
        source = SchemaReads(schema_runtime)
        started = asyncio.Event()

        def observe(frame: FrameType, event: str, _argument: object) -> None:
            if event == "return" and frame.f_code is start_code:
                native = frame.f_locals["self"]
                assert type(native) is RetainedJob
                observed.append(native)
                started.set()

        try:
            _assert_actual_schema_pair(await source.read())
            with market._state:
                sys.setprofile(observe)
                pending = asyncio.create_task(source.read())
                try:
                    async with asyncio.timeout(timeout_s()):
                        await started.wait()
                    assert observed[-1].pending
                    clock.advance_ns((FUNCTIONAL_JOURNAL_WAIT_MS + 1) * NS_PER_MS)
                finally:
                    sys.setprofile(previous_profile)
            assert await pending is None
        finally:
            sys.setprofile(previous_profile)
            await source.reap()
        assert all(job.physical_reaped for job in observed)
        restored = SchemaReads(schema_runtime)
        try:
            _assert_actual_schema_pair(await restored.read())
        finally:
            await restored.reap()

    asyncio.run(scenario())


@pytest.mark.parametrize("fault", ["tamper", "sql"])
def test_release_schema_integrity_failure_reaches_its_own_observer(
    schema_runtime: ExecutionStoreRuntime, fault: str
) -> None:
    """Actual audit/effect mismatch is integrity, while a schema/SQL refusal is unavailable."""
    owner = schema_runtime.core_writer
    DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve(make_record())
    seen: list[str] = []

    async def scenario() -> None:
        source = SchemaReads(schema_runtime)
        adapter = StoreAdminReads(
            owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, schemas=source, integrity=seen.append
        )
        try:
            assert await adapter.read(_schema_command()) is not None
            statement = (
                'UPDATE "order" SET cum_qty=9,revision=revision+1'
                if fault == "tamper"
                else 'DROP TABLE "order"'
            )
            await asyncio.to_thread(owner.call, lambda writer: writer.execute(statement))
            before = await asyncio.to_thread(changes, owner)
            assert await adapter.read(_schema_command()) is None
            assert seen == (["release.schemas"] if fault == "tamper" else [])
            assert await adapter.read(_schema_command()) is None
            assert seen == (["release.schemas"] if fault == "tamper" else [])
            assert await asyncio.to_thread(changes, owner) == before
        finally:
            await source.reap()

    asyncio.run(scenario())


def test_cancelled_release_schema_observer_reports_the_exact_delayed_integrity_failure_once(
    schema_runtime: ExecutionStoreRuntime,
) -> None:
    """Pause the real native read, cancel its observer, then consume its actual audit failure."""
    owner = schema_runtime.core_writer
    DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve(make_record())
    owner.call(lambda writer: writer.execute('UPDATE "order" SET cum_qty=9,revision=revision+1'))
    seen: list[str] = []
    entered, release = Event(), Event()
    reader = owner._reader
    operation = ReaderThread._work.__code__
    previous_profile = threading.getprofile()

    def observe(frame: FrameType, event: str, _argument: object) -> None:
        # Observe the original worker; do not replace an operation or supply an exception.
        if event == "call" and frame.f_code is operation and frame.f_locals.get("self") is reader:
            entered.set()
            assert release.wait(timeout_s())

    async def scenario() -> None:
        source = SchemaReads(schema_runtime)
        adapter = StoreAdminReads(
            owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, schemas=source, integrity=seen.append
        )
        threading.setprofile(observe)
        try:
            pending = asyncio.create_task(adapter.read(_schema_command()))
            assert await asyncio.to_thread(entered.wait, timeout_s())
            core = source._core_task
            assert core is not None
            assert not core.done()
            completed = asyncio.Event()
            core.add_done_callback(lambda _task: completed.set())
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            retained = source._core_task
            assert retained is core
            assert not core.done()
            release.set()
            async with asyncio.timeout(timeout_s()):
                await completed.wait()
            assert core.done()
            assert not core.cancelled()
            retained = source._core_task
            assert retained is core
            # This boundary retrieves the same completed task's real exception.
            assert await adapter.read(_schema_command()) is None
            assert seen == ["release.schemas"]
            consumed = source._core_task
            assert consumed is None
            assert await adapter.read(_schema_command()) is None
            assert seen == ["release.schemas"]
        finally:
            release.set()
            threading.setprofile(previous_profile)
            await source.reap()

    asyncio.run(scenario())
