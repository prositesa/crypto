"""Build ignored proposal only, preserving canonical bytes and all old tests."""
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/p6-full-closure/admin-reader-isolation-candidate-20261105'
paths = ['src/trader/store/reader_thread.py', 'src/trader/store/writer_thread.py', 'src/trader/store/connection.py', 'src/trader/store/audit_db.py', 'src/trader/store/repos/admin.py', 'src/trader/sys/service/admin_reads.py', 'tests/unit/service/test_admin_read_isolation.py']
for rel in paths:
    if (root / rel).exists():
        target = out / 'originals' / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            assert target.read_bytes() == (root / rel).read_bytes()
        else:
            target.write_bytes((root / rel).read_bytes())
for rel in ['tests/unit/service/test_admin_reads.py', 'tests/unit/service/test_admin_fills.py', 'tests/unit/service/test_admin_journal.py', 'tests/unit/service/test_admin_composition.py']:
    target = out / 'retained-tests' / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((root / rel).read_bytes())
def original(rel):
    return (out / 'originals' / rel).read_text(encoding='utf-8')
def save(rel, text):
    target = out / 'files' / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8', newline='\n')

save(paths[0], '''"""One admitted read-only snapshot, separate from the execution writer queue."""

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock

from trader.store import Store
from trader.store.connection import ReaderConnection
from trader.store.database_file import DatabaseFile
from trader.store.migrate import SchemaFact, observe_schema
from trader.store.settings import DatabaseSettings
from trader_domain.clock import Clock


class ReaderThread:
    def __init__(
        self, settings: DatabaseSettings, clock: Clock, schema: SchemaFact,
        database: DatabaseFile, alive: Callable[[], bool],
    ) -> None:
        self._settings, self._clock, self._schema = settings, clock, schema
        self._database, self._alive = database, alive
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="store-reader")
        self._admission, self._state = Lock(), Lock()
        self._closed = False
        self._active: Event | None = None

    async def run[T](
        self, operation: Callable[[ReaderConnection, Callable[[], None]], T], *, deadline_ns: int
    ) -> T:
        with self._state:
            if self._closed or not self._alive() or not self._admission.acquire(blocking=False):
                raise TimeoutError("ADMIN_READER_UNAVAILABLE")
            cancelled = self._active = Event()
            try:
                future = self._executor.submit(self._work, operation, deadline_ns, cancelled)
            except BaseException:
                self._active = None
                self._admission.release()
                raise
        wrapped = asyncio.wrap_future(future)
        wrapped.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        try:
            return await asyncio.shield(wrapped)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    def _work[T](
        self, operation: Callable[[ReaderConnection, Callable[[], None]], T],
        deadline_ns: int, cancelled: Event,
    ) -> T:
        last = -1

        def check() -> None:
            nonlocal last
            now = self._clock.monotonic_ns()
            if (cancelled.is_set() or not self._alive() or type(deadline_ns) is not int
                or type(now) is not int or now < 0 or now < last or now >= deadline_ns):
                raise TimeoutError("ADMIN_READER_EXPIRED")
            last = now

        try:
            check()
            if self._database.problems():
                raise ValueError("ADMIN_READER_FILE_CHANGED")
            with Store(self._clock) as store:
                reader = store.open_reader(self._settings)
                with reader.snapshot(check):
                    observed = observe_schema(reader, self._clock)
                    if observed is None or (
                        observed.database_name, observed.version, observed.name,
                        observed.checksum, observed.schema_sha256,
                    ) != (
                        self._schema.database_name, self._schema.version, self._schema.name,
                        self._schema.checksum, self._schema.schema_sha256,
                    ):
                        raise ValueError("ADMIN_READER_SCHEMA_CHANGED")
                    result = operation(reader, check)
                    check()
                    if self._database.problems():
                        raise ValueError("ADMIN_READER_FILE_CHANGED")
                    return result
        finally:
            with self._state:
                self._active = None
                self._admission.release()

    def close(self) -> None:
        with self._state:
            self._closed = True
            if self._active is not None:
                self._active.set()
        self._executor.shutdown(wait=True, cancel_futures=False)
''')

t = original(paths[1])
t = t.replace('from trader.store.migrate import SchemaFact, migrate, observe_schema, require_full', 'from trader.store.database_file import resolve_database_file\nfrom trader.store.migrate import SchemaFact, migrate, observe_schema, require_full\nfrom trader.store.reader_thread import ReaderThread')
t = t.replace('from trader.store.connection import WriterConnection', 'from trader.store.connection import ReaderConnection, WriterConnection')
t = t.replace('self.schema = self._executor.submit(self._open).result()', 'self.schema = self._executor.submit(self._open).result()\n            self._reader = ReaderThread(\n                self.settings, self.clock, self.schema, self._database, lambda: not self._closed\n            )')
t = t.replace('Audit(writer, self.clock).verify()', 'Audit(writer, self.clock).verify()\n            self._database = resolve_database_file(self.settings.path, create=False)')
t = t.replace('    def schema_fact(self)', '''    async def read_snapshot[T](
        self, operation: Callable[[ReaderConnection, Callable[[], None]], T], *, deadline_ns: int
    ) -> T:
        if self._closed:
            raise WriterClosedError("WRITER_CLOSED")
        return await self._reader.run(operation, deadline_ns=deadline_ns)

    def schema_fact(self)''')
t = t.replace('        try:\n            self._executor.submit(self._close).result()', '        try:\n            self._reader.close()\n            self._executor.submit(self._close).result()')
save(paths[1], t)

t = original(paths[2]).replace('from collections.abc import Iterator, Mapping, Sequence', 'from collections.abc import Callable, Iterator, Mapping, Sequence')
start = t.index('class ReaderConnection:')
before, t = t[:start], t[start:]
t = t.replace('        self._conn: sqlite3.Connection | None = conn', '        self._conn: sqlite3.Connection | None = conn\n        self._abort: Callable[[], None] | None = None', 1)
needle = '    def query(self, sql: str, params: Params = ()) -> list[Row]:'
t = t.replace(needle, '''    @contextmanager
    def snapshot(self, check: Callable[[], None]) -> Iterator[None]:
        """One cancellable read transaction; rollback bypasses the expired read check."""
        conn = self._connection()
        if self._abort is not None:
            raise ValueError("READER_SNAPSHOT_NESTED")

        def progress() -> int:
            try:
                check()
            except TimeoutError:
                return 1
            return 0

        check()
        conn.execute("BEGIN")
        self._abort = check
        conn.set_progress_handler(progress, 1000)
        try:
            yield
        finally:
            conn.set_progress_handler(None, 0)
            self._abort = None
            conn.execute("ROLLBACK")

''' + needle)
t = t.replace('        conn = self._connection()\n        try:\n            cursor = conn.execute(sql, params)', '        if self._abort is not None:\n            self._abort()\n        conn = self._connection()\n        try:\n            cursor = conn.execute(sql, params)')
t = t.replace('            return [tuple(row) for row in cursor.fetchall()]', '            rows = [tuple(row) for row in cursor.fetchall()]\n            if self._abort is not None:\n                self._abort()\n            return rows')
save(paths[2], before + t)

t = original(paths[3]).replace('import hashlib\n', 'import hashlib\nfrom collections.abc import Callable\n')
t = t.replace('def __init__(self, handle: WriterConnection | ReaderConnection, clock: Clock) -> None:', 'def __init__(\n        self, handle: WriterConnection | ReaderConnection, clock: Clock,\n        *, abort_check: Callable[[], None] | None = None,\n    ) -> None:')
t = t.replace('        self.handle, self.clock = handle, clock', '        self.handle, self.clock = handle, clock\n        self._abort_check = abort_check')
t = t.replace('        while True:\n            rows = self.handle.query(', '        while True:\n            if self._abort_check is not None:\n                self._abort_check()\n            rows = self.handle.query(')
t = t.replace('            for values in rows:\n                row =', '            for values in rows:\n                if self._abort_check is not None:\n                    self._abort_check()\n                row =')
t = t.replace('                expected = AuditHead(self.database_name, expected.sequence + 1, digest)', '                if self._abort_check is not None:\n                    self._abort_check()\n                expected = AuditHead(self.database_name, expected.sequence + 1, digest)')
save(paths[3], t)

t = original(paths[4]).replace('from dataclasses import dataclass', 'from collections.abc import Callable\nfrom dataclasses import dataclass')
t = t.replace('from trader_domain.admin_wire import MAX_ROWS', 'from trader_domain.admin_wire import MAX_ROWS\nfrom trader_domain.clock import NS_PER_MS')
t = t.replace('from trader.store.connection import WriterConnection', 'from trader.store.connection import ReaderConnection')
t = t.replace('def __init__(self, owner: WriterThread) -> None:', 'def __init__(self, owner: WriterThread, *, timeout_ms: int) -> None:')
t = t.replace('            type(owner) is not WriterThread', '            type(timeout_ms) is not int or timeout_ms <= 0\n            or type(owner) is not WriterThread')
t = t.replace('        self.owner = owner', '        self.owner = owner\n        self._timeout_ms = timeout_ms')
t = t.replace('        def read(writer: WriterConnection)', '        def read(writer: ReaderConnection, check: Callable[[], None])')
t = t.replace('AuditLog(writer, self.owner.clock).verify_new()', 'AuditLog(writer, self.owner.clock, abort_check=check).verify_new()')
t = t.replace('            for key in keys:\n                row =', '            for key in keys:\n                check()\n                row =')
t = t.replace('            for seq, book, at, component, action, digest in rows:\n                if (', '            for seq, book, at, component, action, digest in rows:\n                check()\n                if (')
t = t.replace('            return await self.owner.run(read)', '            return await self.owner.read_snapshot(\n                read, deadline_ns=self.owner.clock.monotonic_ns() + self._timeout_ms * NS_PER_MS\n            )')
save(paths[4], t)
t = original(paths[5]).replace('self._repository = AdminReadRepository(owner)', 'self._repository = AdminReadRepository(owner, timeout_ms=timeout_ms)')
save(paths[5], t)
print(json.dumps({'output': str(out), 'source_files': 6, 'tests': 'pending'}))
