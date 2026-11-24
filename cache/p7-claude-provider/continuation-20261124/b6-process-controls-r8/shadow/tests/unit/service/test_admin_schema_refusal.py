"""Real journal schema refusal remains the existing fixed Admin database error."""

import asyncio
import sqlite3
from contextlib import closing

import pytest

from tests.unit.service.test_admin_journal import append
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414
from trader.store.repos.admin import AdminReadError, AdminReadRepository
from trader.store.writer_thread import WriterThread


@pytest.mark.parametrize("damaged", [False, True])
def test_real_journal_schema_refusal_uses_fixed_database_error(
    owner: WriterThread, damaged: bool
) -> None:
    head = append(owner, "SCHEMA-CONTROL")
    if damaged:
        # Deliberate corruption of this fresh fixture database, not product migration.
        with closing(sqlite3.connect(owner.settings.path, isolation_level=None)) as corrupt:
            corrupt.execute("DROP TABLE audit_log")

    def schema() -> list[tuple[object, ...]]:
        with closing(
            sqlite3.connect(owner.settings.path.as_uri() + "?mode=ro", uri=True)
        ) as reader:
            return reader.execute(
                "SELECT type,name,sql FROM sqlite_master ORDER BY type,name"
            ).fetchall()

    before = schema()
    repository = AdminReadRepository(owner, timeout_ms=500)
    if damaged:
        with pytest.raises(AdminReadError, match=r"^ADMIN_READ_DATABASE_UNAVAILABLE$") as error:
            asyncio.run(repository.journal(1))
        assert error.value.__cause__ is None
        assert error.value.__suppress_context__
    else:
        result = asyncio.run(repository.journal(1))
        assert result.as_of_utc_ns == owner.clock.now_utc_ns()
        assert len(result.rows) == 1
        assert result.rows[0].action == "SCHEMA-CONTROL"
        assert result.rows[0].row_hash == head.row_hash
    assert schema() == before
