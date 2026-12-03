"""Actual Store row projection with synthetic audit payloads, no financial approval.

The corruption case reuses the existing financial audit test's raw SQLite head
rewrite model. It exercises retained real chain protection, not an own-code,
DATA census, defining-origin or source-file tamper fence.
"""

import sqlite3
from contextlib import closing
from typing import Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Existing actual Writer fixture.
from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog
from trader.store.repos.position_management import rows_with_heads
from trader.store.writer_thread import WriterThread


def _append(owner: WriterThread, action: str, payload: object) -> AuditHead:
    return owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            action, payload, AuditContext("SYSTEM", "test.position-management.rows")
        )
    )


def test_row_head_and_original_bytes_survive_unrelated_global_head_append(
    owner: WriterThread,
) -> None:
    action = "fixture.management.state"
    original = _append(owner, action, {"trade_ref": "trade.one", "label": "first"})
    before = owner.call(
        lambda writer: rows_with_heads(writer, owner.clock, prefix="fixture.management.")
    )
    assert before == ((original, action, b'{"label":"first","trade_ref":"trade.one"}'),)
    unrelated = _append(owner, "unrelated.risk.receipt", {"label": "later"})
    assert unrelated.sequence > original.sequence
    assert unrelated.row_hash != original.row_hash
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).head()) == unrelated
    changes = owner.call(lambda writer: writer.query("SELECT total_changes()"))
    assert (
        owner.call(
            lambda writer: rows_with_heads(writer, owner.clock, prefix="fixture.management.")
        )
        == before
    )
    assert owner.call(lambda writer: writer.query("SELECT total_changes()")) == changes
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).head()) == unrelated


def test_multitrade_and_action_projection_keeps_actual_file_sequence_order(
    owner: WriterThread,
) -> None:
    first = _append(owner, "fixture.management.state", {"trade_ref": "trade.one"})
    ignored = _append(owner, "unrelated.receipt", {"label": "not in this namespace"})
    second = _append(owner, "fixture.management.observed", {"trade_ref": "trade.two"})
    third = _append(owner, "fixture.management.state", {"trade_ref": "trade.one", "v": "later"})
    actual = owner.call(
        lambda writer: rows_with_heads(writer, owner.clock, prefix="fixture.management.")
    )
    assert actual == (
        (first, "fixture.management.state", b'{"trade_ref":"trade.one"}'),
        (second, "fixture.management.observed", b'{"trade_ref":"trade.two"}'),
        (third, "fixture.management.state", b'{"trade_ref":"trade.one","v":"later"}'),
    )
    assert tuple(head.sequence for head, _action, _payload in actual) == (1, 3, 4)
    assert ignored not in tuple(head for head, _action, _payload in actual)
    assert (
        owner.call(lambda writer: rows_with_heads(writer, owner.clock, prefix="fixture.absent."))
        == ()
    )


def test_projection_reopens_same_physical_database_with_original_row_heads(
    owner: WriterThread,
) -> None:
    original = _append(owner, "fixture.management.state", {"trade_ref": "trade.one"})
    _append(owner, "unrelated.later", {"label": "outside projection"})
    before = owner.call(
        lambda writer: rows_with_heads(writer, owner.clock, prefix="fixture.management.")
    )
    settings, clock = owner.settings, owner.clock
    owner.close()
    current = WriterThread(settings, clock)
    try:
        after = current.call(
            lambda writer: rows_with_heads(writer, clock, prefix="fixture.management.")
        )
        assert after == before
        assert after[0][0] == original
        assert after[0][0].database_name == "core.db"
    finally:
        current.close()


@pytest.mark.parametrize("prefix", [None, True, 1, b"fixture.", "", "fixture", "fixture.عربي."])
def test_prefix_keeps_existing_ascii_and_dotted_external_input_validation(
    owner: WriterThread, prefix: Any
) -> None:
    with pytest.raises(AuditIntegrityError, match=r"^AUDIT_PREFIX_REFUSED$"):
        owner.call(lambda writer: rows_with_heads(writer, owner.clock, prefix=prefix))


@pytest.mark.parametrize("prefix", ["fixture.manage_.", "fixture.%.", "."])
def test_valid_ascii_dotted_prefix_is_literal_not_sql_pattern(
    owner: WriterThread, prefix: str
) -> None:
    # Keep the exact old validation: any ASCII prefix ending in a dot is legal.
    action = prefix + "row"
    matching = _append(owner, action, {"label": "literal prefix"})
    _append(owner, "fixture.manageX.row", {"label": "different prefix"})
    assert owner.call(lambda writer: rows_with_heads(writer, owner.clock, prefix=prefix)) == (
        (matching, action, b'{"label":"literal prefix"}'),
    )


def test_projection_first_detects_actual_corrupted_head_via_existing_audit_protection(
    owner: WriterThread,
) -> None:
    _append(owner, "fixture.management.state", {"trade_ref": "trade.one"})
    _append(owner, "fixture.management.state", {"trade_ref": "trade.two"})
    assert (
        len(
            owner.call(
                lambda writer: rows_with_heads(writer, owner.clock, prefix="fixture.management.")
            )
        )
        == 2
    )
    # Same physical head-body corruption as test_e4_audit's retained audit
    # protection control; projection, rather than another check, detects it first.
    with closing(
        sqlite3.connect(
            owner.settings.path,
            timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
            autocommit=True,
        )
    ) as raw:
        raw.execute("DROP TRIGGER audit_log_no_update")
        raw.execute("UPDATE audit_log SET action='corrupted.head' WHERE seq=2")
    with pytest.raises(AuditIntegrityError, match=r"^AUDIT_ROW_CHANGED$"):
        owner.call(
            lambda writer: rows_with_heads(writer, owner.clock, prefix="fixture.management.")
        )
