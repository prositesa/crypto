"""Real native metadata refusal controls; no fabricated Source pass or FULL receipt."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.service.test_system_startup_recovery import (
    _native_system_actors,
    _real_clock_risk,
    _system_settings,
)
from tests.unit.store.test_system_order_snapshots import system_record
from trader.store.journal_db import DbJournal
from trader.store.repos.system_orders import SystemOrderSnapshots
from trader.sys.service import recon_runtime as defining
from trader.sys.service.recon_runtime import NativeLocalStateSource
from trader.sys.service.system_query import NativeSystemQuery
from trader_domain.exec_journal import JournalConflictError

if TYPE_CHECKING:
    from pathlib import Path

    from trader.sys.service.oms_runtime import AsyncOmsRuntime


def test_actual_system_journal_rejects_replaced_snapshot_operation_without_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _real_clock_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                record = system_record(actors.engine)
                before = await asyncio.to_thread(
                    journal.owner.call,
                    lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                )
                invoked: list[object] = []

                def donated(*values: object) -> None:
                    invoked.append(values)

                with monkeypatch.context() as changed:
                    changed.setattr(SystemOrderSnapshots, "claim_pending", donated)
                    with pytest.raises(
                        JournalConflictError, match="SYSTEM_ORDER_ORIGINAL_METHOD_CHANGED"
                    ):
                        await asyncio.to_thread(journal.reserve, record)
                assert invoked == []
                assert await asyncio.to_thread(journal.dispatch_state, record.key) is None
                assert (
                    await asyncio.to_thread(
                        journal.owner.call,
                        lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                    )
                    == before
                )

        asyncio.run(scenario())


def test_native_system_query_has_no_source_shaped_fallback(tmp_path: Path) -> None:
    with _real_clock_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                with pytest.raises(
                    TypeError, match="SYSTEM_QUERY_ACTUAL_SOURCE_AND_RUNTIME_REQUIRED"
                ):
                    NativeSystemQuery(cast("NativeLocalStateSource", object()), actors.owner)
                with pytest.raises(
                    TypeError, match="SYSTEM_QUERY_ACTUAL_SOURCE_AND_RUNTIME_REQUIRED"
                ):
                    NativeSystemQuery(
                        cast("NativeLocalStateSource", object()), cast("AsyncOmsRuntime", object())
                    )

        asyncio.run(scenario())


def test_actual_native_source_requires_its_defining_original_system_context_issuer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _real_clock_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                source = NativeLocalStateSource(
                    risk.runtime,
                    risk.durable,
                    actors.records._machine,
                    book=actors.engine._writes.scope.book,
                    venue_id=actors.engine._writes.scope.venue_id,
                )
                try:
                    # Explicit missing defining-source issuer, not a donated
                    # validator or incomplete object presented as a positive.
                    with monkeypatch.context() as changed:
                        changed.delattr(
                            defining,
                            "_SOURCE_ORIGINAL_VALIDATE_SYSTEM_QUERY_CONTEXT",
                            raising=False,
                        )
                        with pytest.raises(
                            ValueError, match="SYSTEM_QUERY_SOURCE_SUPPLIER_REQUIRED"
                        ):
                            NativeSystemQuery(source, actors.owner)
                finally:
                    source.close()
                    await source.quiesce()

        asyncio.run(scenario())


def test_actual_system_snapshot_binding_refuses_foreign_and_second_same_owner_instances(
    tmp_path: Path,
) -> None:
    with (
        _real_clock_risk(tmp_path / "first") as first,
        _real_clock_risk(tmp_path / "second") as second,
    ):
        first_settings = _system_settings(tmp_path / "first-settings")
        second_settings = _system_settings(tmp_path / "second-settings")

        async def scenario() -> None:
            async with (
                _native_system_actors(first_settings, first) as a,
                _native_system_actors(second_settings, second) as b,
            ):
                journal = a.engine._journal
                foreign = b.engine._journal
                assert type(journal) is type(foreign) is DbJournal
                original = journal.system_orders()
                other = foreign.system_orders()
                assert original is not None
                assert other is not None
                assert original.owner is not other.owner
                duplicate = SystemOrderSnapshots(a.records._machine)
                for replacement in (other, duplicate):
                    with pytest.raises(
                        JournalConflictError, match="DB_SYSTEM_SNAPSHOT_BINDING_REFUSED"
                    ):
                        journal.bind_system_orders(replacement)
                    assert journal.system_orders() is original

        asyncio.run(scenario())
