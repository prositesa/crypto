"""Real core.db audit metadata reads; Clock/actors/payloads are fixture DATA.

No native peer, authority, credential, PAPER database, factory or live capability
is proved. Independent SQLite writes below simulate corruption of this owned DB.
"""

from __future__ import annotations

import asyncio
import sqlite3
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_admin_reads import changes, read
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 -- Actual Store fixtures.
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 -- Actual Store fixtures.
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Same actual single WriterThread.
from tests.unit.store.support import timeout_s
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.admin import AdminReadError, AdminReadRepository
from trader.sys.service import admin_reads as service
from trader_domain.admin_wire import JournalTailRequest, ReadReply, encode_reply
from trader_domain.health_wire import WireError
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader.store.audit_db import AuditHead
    from trader.store.writer_thread import WriterThread


def journal(limit: int = 5) -> JournalTailRequest:
    return JournalTailRequest(v=1, request_id="journal-1", verb="journal.tail", limit=limit)


def append(
    owner: WriterThread,
    action: str,
    *,
    component: str = "test.journal",
    book: RiskBook | None = None,
) -> AuditHead:
    return owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            action,
            {"private": "PRIVATE-PAYLOAD-SENTINEL"},
            AuditContext("PRIVATE-ACTOR-SENTINEL", component, book),
        )
    )


def test_actual_sequence_head_bound_and_metadata_only_projection_never_write(
    owner: WriterThread,
) -> None:
    heads = [
        append(owner, "FIRST", book=RiskBook.LIVE),
        append(owner, "SECOND"),
        append(owner, "THIRD", book=RiskBook.PAPER),
    ]
    before = changes(owner)
    result = read(service.StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), journal(2))
    assert result is not None
    assert result.as_of_utc_ns == owner.clock.now_utc_ns()
    rows = [dict(row) for row in result.rows]
    assert [row["sequence"] for row in rows] == [3, 2]
    assert [row["action"] for row in rows] == ["THIRD", "SECOND"]
    assert [row["book"] for row in rows] == ["PAPER", None]
    assert [row["row_hash"] for row in rows] == [heads[2].row_hash, heads[1].row_hash]
    assert all(
        set(row) == {"sequence", "book", "ts_utc_ns", "component", "action", "row_hash"}
        for row in rows
    )
    encoded = encode_reply(
        ReadReply(
            v=1,
            request_id="safe",
            verb="journal.tail",
            as_of_utc_ns=result.as_of_utc_ns,
            rows=result.rows,
        )
    )
    assert b"PRIVATE-PAYLOAD-SENTINEL" not in encoded
    assert b"PRIVATE-ACTOR-SENTINEL" not in encoded
    assert not owner.settings.path.with_name("paper.db").exists()
    assert changes(owner) == before


def test_empty_audit_is_empty_data_and_later_real_append_is_current(owner: WriterThread) -> None:
    adapter = service.StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    before = changes(owner)
    empty = read(adapter, journal())
    assert empty is not None
    assert empty.rows == ()
    assert changes(owner) == before
    head = append(owner, "LATER")
    before = changes(owner)
    current = read(adapter, journal(1))
    assert current is not None
    assert dict(current.rows[0])["row_hash"] == head.row_hash
    assert dict(current.rows[0])["sequence"] == head.sequence
    assert changes(owner) == before


@pytest.mark.parametrize("column", ["action", "row_hash"])
def test_actual_newest_row_corruption_before_first_read_is_never_exported(
    owner: WriterThread, column: str
) -> None:
    append(owner, "ONE")
    append(owner, "TWO")
    adapter = service.StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    # Existing E4 owned-file corruption recipe; never change Store authorization.
    raw = sqlite3.connect(owner.settings.path, timeout=1, autocommit=True)
    try:
        raw.execute("DROP TRIGGER audit_log_no_update")
        if column == "action":
            raw.execute("UPDATE audit_log SET action='FORGED' WHERE seq=2")
        else:
            raw.execute("UPDATE audit_log SET row_hash=? WHERE seq=2", ("1" * 64,))
    finally:
        raw.close()
    before = changes(owner)
    assert read(adapter, journal(1)) is None
    assert changes(owner) == before


@pytest.mark.parametrize("field", ["action", "component"])
def test_valid_chain_with_unsafe_metadata_stays_unavailable(
    owner: WriterThread, field: str
) -> None:
    append(
        owner,
        "UNSAFE\nTEXT" if field == "action" else "SAFE",
        component="UNSAFE\nTEXT" if field == "component" else "test.journal",
    )
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify().sequence) == 1
    before = changes(owner)
    assert (
        read(service.StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), journal())
        is None
    )
    assert changes(owner) == before


@pytest.mark.parametrize("bad", [True, 0, -1, 501, "1"])
def test_journal_native_bounds_and_unsafe_request_copy_refuse_without_write(
    owner: WriterThread, bad: object
) -> None:
    before = changes(owner)
    with pytest.raises(AdminReadError, match="LIMIT_REFUSED"):
        asyncio.run(AdminReadRepository(owner, timeout_ms=500).journal(cast("int", bad)))
    assert (
        read(
            service.StoreAdminReads(owner, timeout_ms=500),
            journal().model_copy(update={"limit": bad}),
        )
        is None
    )
    assert changes(owner) == before


def test_closed_actual_owner_is_unavailable(owner: WriterThread) -> None:
    adapter = service.StoreAdminReads(owner, timeout_ms=500)
    owner.close()
    assert read(adapter, journal()) is None


def test_full_frame_cap_never_truncates_actual_large_safe_metadata(owner: WriterThread) -> None:
    for _index in range(500):
        append(owner, "A" * 512, component="B" * 512)
    before = changes(owner)
    snapshot = asyncio.run(
        AdminReadRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).journal(500)
    )
    assert len(snapshot.rows) == 500
    with pytest.raises(WireError):
        encode_reply(
            ReadReply(
                v=1,
                request_id="cap",
                verb="journal.tail",
                as_of_utc_ns=snapshot.as_of_utc_ns,
                rows=tuple(service._journal(row) for row in snapshot.rows),
            )
        )
    assert (
        read(service.StoreAdminReads(owner, timeout_ms=int(timeout_s() * 1000)), journal(500))
        is None
    )
    assert changes(owner) == before
