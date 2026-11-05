"""Cache-only exception translation remedy and whole native SQLite test."""
from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
out=Path(__file__).parent/'schema-refusal-remedy'
rel='src/trader/store/repos/admin.py'
raw=subprocess.check_output(['git','show','25c4f23e8:'+rel],cwd=root)
for group in ['originals','files']:
    p=out/group/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
text=raw.decode('utf-8')
assert text.count('except sqlite3.Error:')==3
text=text.replace('from trader.store.audit_db import AuditLog, now\n','from trader.store.audit_db import AuditLog, now\nfrom trader.store.migrate import MigrationError\n').replace('except sqlite3.Error:','except (sqlite3.Error, MigrationError):')
(out/'files'/rel).write_text(text,encoding='utf-8',newline='\n')
test='''"""Real journal schema refusal remains the existing fixed Admin database error."""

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
        owner.call(lambda writer: writer.execute("DROP TABLE audit_log"))

    def schema() -> list[tuple[object, ...]]:
        with closing(sqlite3.connect(owner.settings.path.as_uri() + "?mode=ro", uri=True)) as reader:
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
'''
p=out/'files/tests/unit/service/test_admin_schema_refusal.py';p.parent.mkdir(parents=True,exist_ok=True);p.write_text(test,encoding='utf-8')
print(out)
