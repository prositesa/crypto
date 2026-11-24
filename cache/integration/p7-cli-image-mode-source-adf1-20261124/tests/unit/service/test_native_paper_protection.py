"""Actual Store protection custody; no donated fill, stop, or completion ACK.

The filled positive requires the original QUERY producer to publish an actual
Saved fill and PRIMARY_OBSERVED debt. These controls qualify only the named
initial census and refusal boundaries, and do not claim E12/filled recovery.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.execution.protection import Cover
from trader.store import Store, core_database_settings
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos import paper_protection as defining_protection
from trader.store.repos.base import RepositoryConflictError
from trader.sys.service import (
    paper_protection_records,
    paper_protection_source,
)
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.store.connection import WriterConnection

initial_inputs = system_cases.initial_inputs
__all__ = ["initial_inputs"]


def test_actual_same_writer_protection_census_preserves_initial_history(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            observed = await case.paper.owner.run(
                lambda writer: case.paper._read_native_protection_census(
                    writer,
                    deadline_ns=case.paper.owner.clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
            )
            assert type(observed) is defining_protection.NativePaperProtectionCensus
            assert observed.publication_id == case.owner.machine_snapshot().publication_id
            assert observed.checkpoints == ()
            assert observed.pending_primary == ()
            assert observed.unresolved_dispatches == ()
            checked = await case.paper.owner.run(
                lambda writer: case.paper._recheck_native_protection_census(
                    writer,
                    deadline_ns=case.paper.owner.clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
            )
            assert checked == observed
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_origin_refuses_missing_primary_fill_without_writes(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            publication = case.owner.machine_snapshot().publication_id
            with pytest.raises(AuditIntegrityError, match="ORIGINAL_OBSERVATION_REQUIRED"):
                await case.paper.owner.run(
                    lambda writer: case.paper._read_native_protection_origin(
                        writer,
                        publication,
                        0,
                        deadline_ns=case.paper.owner.clock.monotonic_ns()
                        + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                    )
                )
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_capture_refuses_transaction_reader(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)

            def in_transaction(writer: WriterConnection) -> None:
                with (
                    writer.transaction(),
                    pytest.raises(
                        RepositoryConflictError,
                        match="ORIGINAL_COMMITTED_WRITER_REQUIRED",
                    ),
                ):
                    case.paper._read_native_protection_census(
                        writer,
                        deadline_ns=case.paper.owner.clock.monotonic_ns()
                        + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                    )

            await case.paper.owner.run(in_transaction)
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_access_reaches_original_cover_and_financial_source(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The Store, runtime and records receivers reach the actual Cover type and financial Source.

    The former joint accessor/tuple/callee donation refusal is retired with its removed fence
    (b3687a650f, SIMPLIFY-SELF-TAMPER-FENCES-20261119); this keeps its plain behaviour part.
    """

    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            actor = paper_protection_records.NativePaperProtectionRecords(case.runtime)
            owner = paper_protection_records._cleanup_owned(actor)
            assert (
                await case.paper.owner.run(
                    lambda _writer: case.paper._native_protection_cover_type()
                )
                is Cover
            )
            assert case.runtime._financial_source() is case.financial
            assert (
                paper_protection_records._source_method(owner, "protection_cover_kind")[0]
                is case.financial
            )
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_census_expired_physical_budget_is_refusal_not_empty(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            expired = case.paper.owner.clock.monotonic_ns()
            with pytest.raises(RepositoryConflictError, match="PHYSICAL_READ_DEADLINE_EXPIRED"):
                await case.paper.owner.run(
                    lambda writer: case.paper._read_native_protection_census(
                        writer, deadline_ns=expired
                    )
                )
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_missing_origin_retires_source_without_issued_loan(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            async with case.wiring.paper_runtime(case.clock) as market:
                source = market.native_source
                assert type(source) is BinanceMarketSource
                producer = case.runtime.bind_native_protection(
                    clock_bundle=case.clock, market=source
                )
                loans_before = dict(producer._owner.binding.origins)
                deadline = (
                    case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                )
                with pytest.raises(AuditIntegrityError, match="ORIGINAL_OBSERVATION_REQUIRED"):
                    await producer.protect_primary(
                        case.owner.machine_snapshot().publication_id, 0, deadline_ns=deadline
                    )
                assert producer._owner.binding.origins == loans_before
                assert not paper_protection_source.has_pending(case.financial)
                # Quiescent resource closure does not acknowledge the missing fill.
                await producer.close()
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_data_iteration_obeys_real_clock_on_production_size_rows(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "protection-budget"
    data_dir.mkdir()
    settings = core_database_settings(data_dir).model_copy(
        update={"busy_timeout_ms": FUNCTIONAL_JOURNAL_WAIT_MS}
    )
    clock = SystemClock()
    with Store(clock) as store:
        writer = store.open_writer(settings)
        writer.execute("CREATE TABLE protection_read_fixture(value INTEGER NOT NULL)")
        with writer.transaction():
            writer.execute(
                "WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n "
                "WHERE x<100000) INSERT INTO protection_read_fixture SELECT x FROM n"
            )
        # Fixture DATA, not a fabricated PAPER publication, fill, or authority.
        rows = writer.query(
            "SELECT json_object('value',value) FROM protection_read_fixture ORDER BY value"
        )
        assert len(rows) == 100000
        before = writer._health_snapshot()
        original = TimeoutError("actual protection in-memory read budget")
        started = clock.monotonic_ns()
        deadline = started + 20_000_000
        calls = 0
        decoded = 0

        def check() -> None:
            nonlocal calls
            calls += 1
            if clock.monotonic_ns() >= deadline:
                raise original

        with pytest.raises(TimeoutError) as refused, writer.read_budget(check):  # noqa: PT012 -- The actual complete-record iterator/decoder is the subject.
            for row in defining_protection.read_items(writer, rows):
                assert type(row[0]) is str
                assert loads_strict(row[0].encode("ascii")) == {"value": decoded + 1}
                decoded += 1
        assert refused.value is original
        assert calls > 2
        assert 0 < decoded < len(rows)
        assert clock.monotonic_ns() - started < 1_000_000_000
        assert writer.audit_observer_owned
        assert writer._health_snapshot() == before
        assert writer.query("SELECT count(*) FROM protection_read_fixture") == [(100000,)]
        # A healthy small iteration completes exactly after the refusal retires.
        with writer.read_budget(lambda: None):
            assert tuple(defining_protection.read_items(writer, (1, 2, 3))) == (1, 2, 3)


def test_actual_protection_census_ordering_checks_both_heap_phases_on_real_clock(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "protection-order-budget"
    data_dir.mkdir()
    settings = core_database_settings(data_dir).model_copy(
        update={"busy_timeout_ms": FUNCTIONAL_JOURNAL_WAIT_MS}
    )
    clock = SystemClock()
    with Store(clock) as store:
        writer = store.open_writer(settings)
        writer.execute("CREATE TABLE protection_key_fixture(value TEXT NOT NULL)")
        with writer.transaction():
            writer.execute(
                "WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n "
                "WHERE x<100000) INSERT INTO protection_key_fixture SELECT printf('%08d',x) FROM n"
            )
        rows = writer.query("SELECT value FROM protection_key_fixture ORDER BY value DESC")
        assert len(rows) == 100000
        keys = tuple(str(row[0]) for row in rows)
        before = writer._health_snapshot()
        original = TimeoutError("actual protection ordering deadline")
        started = clock.monotonic_ns()
        deadline = started + 20_000_000
        calls = 0

        def check() -> None:
            nonlocal calls
            calls += 1
            if clock.monotonic_ns() >= deadline:
                raise original

        with pytest.raises(TimeoutError) as refused, writer.read_budget(check):
            tuple(defining_protection.ordered_keys(writer, keys))
        assert refused.value is original
        assert calls > 2
        assert clock.monotonic_ns() - started < 1_000_000_000
        assert writer.audit_observer_owned
        assert writer._health_snapshot() == before
        with writer.read_budget(lambda: None):
            assert tuple(defining_protection.ordered_keys(writer, ("z", "a", "x", "a"))) == (
                "a",
                "a",
                "x",
                "z",
            )
        # Expire after a real build has yielded its first element, so the
        # drain's own checks are independently necessary, too.
        expired = False

        def drain_check() -> None:
            if expired:
                raise original

        with pytest.raises(TimeoutError) as drain_refused, writer.read_budget(drain_check):  # noqa: PT012 -- Expire only after a genuine first heap result.
            ordering = defining_protection.ordered_keys(writer, ("c", "b", "a"))
            assert next(ordering) == "a"
            expired = True
            next(ordering)
        assert drain_refused.value is original
        assert writer.query("SELECT count(*) FROM protection_key_fixture") == [(100000,)]
