"""Native Writer metadata refusals for the closed SYSTEM grammar bridge.

These controls prove no callback/code/codec donation reaches the original
validator. They do not issue a B2, Source context or native readiness. The
actual Source B2 receiver and its physical causal controls remain separate.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NoReturn

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.test_order_machine import machine_rig
from trader.store.audit_db import AuditLog
from trader.store.repos import execution as protocol
from trader.store.repos.base import RepositoryConflictError, load_row
from trader.store.repos.models import OrderRow

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection


def _unexpected_protocol(*_args: object, **_kwargs: object) -> NoReturn:
    raise AssertionError("changed protocol code must never run")


@pytest.mark.parametrize(
    "damage",
    [
        "_ownership_system_context",
        "_ownership_system_outbox",
        "_ownership_system_row_matches",
        "_ownership_system_successor",
        "_ownership_system_dispatch",
        "_ownership_system_snapshot",
        "_ownership_system_note",
        "_ownership_system_fills",
        "_ownership_system_dispatch_outcome",
        "_ownership_system_query_projection",
        "_ownership_system_not_sent_projection",
        "_SYSTEM_OWNERSHIP_EVIDENCE",
        "_SYSTEM_OWNERSHIP_EFFECTS",
        "_SYSTEM_OWNERSHIP_FILL",
        "formats-content",
        "original-code",
    ],
)
def test_actual_writer_closed_system_protocol_refuses_donated_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    """Exact metadata oracle differs from the later original semantic refusal."""
    with machine_rig(tmp_path) as current:
        owner = current.risk.runtime.core_writer
        clock = current.risk.runtime.clock
        calls = []

        def donated(*_args: object, **_kwargs: object) -> NoReturn:
            calls.append(True)
            raise AssertionError("donated helper must never run")

        def inspect(writer: WriterConnection) -> tuple[object, ...]:
            assert writer is owner._writer
            assert owner.audit_connection_is_owned(writer)
            audit = AuditLog(writer, clock)
            audit.verify()
            return (
                audit.head(),
                tuple(writer.query('SELECT * FROM "order" ORDER BY client_id')),
                tuple(writer.query("SELECT * FROM dispatch ORDER BY dk")),
                tuple(writer.query("SELECT * FROM fill ORDER BY trade_id")),
                tuple(writer.query("SELECT total_changes()")),
            )

        def validate(writer: WriterConnection, message: str) -> None:
            assert writer is owner._writer
            assert owner.audit_connection_is_owned(writer)
            row = load_row(writer, OrderRow, (current.initial.client_id,), clock)
            assert row is not None
            with (
                writer.transaction(),
                pytest.raises(RepositoryConflictError, match="^" + message + "$"),
            ):
                protocol._NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_ORIGINAL(
                    writer, AuditLog(writer, clock), {}, row, 0, (row, 0, 0)
                )

        before = owner.call(inspect, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        # Honest negative DATA reaches the original semantic guard while its
        # original metadata is intact. It is deliberately NOT a healthy QUERY.
        owner.call(
            lambda writer: validate(writer, "OWNERSHIP_SYSTEM_NATIVE_CONTEXT_REQUIRED"),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        with monkeypatch.context() as patch:
            if damage == "formats-content":
                patch.setitem(
                    protocol._SYSTEM_OWNERSHIP_FORMATS,
                    "SYSTEM_ORDER_SNAPSHOT_V2",
                    "changed-format",
                )
            elif damage == "original-code":
                patch.setattr(
                    protocol._ownership_system_query_projection,
                    "__code__",
                    _unexpected_protocol.__code__,
                )
            elif damage.startswith("_SYSTEM_"):
                patch.setattr(protocol, damage, object())
            else:
                patch.setattr(protocol, damage, donated)
            owner.call(
                lambda writer: validate(writer, "OWNERSHIP_SYSTEM_ORIGINAL_PROTOCOL_CHANGED"),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            assert calls == []
        owner.call(
            lambda writer: validate(writer, "OWNERSHIP_SYSTEM_NATIVE_CONTEXT_REQUIRED"),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert owner.call(inspect, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) == before
