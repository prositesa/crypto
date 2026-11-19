"""SI9 C1: the closed SBOX_INIT genesis kind and the verified first-row accessor (portable).

Real sbox.db ledgers in tmp directories (sqlite3, WAL, synchronous=FULL); no vault, no Root.
SBOX_INIT is only ever row 1; the empty ledger's zero sentinel and an SBOX_START row are never
a genesis substitute.
"""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from trader_safebox.ledger import GENESIS, Ledger, LedgerError, LedgerKind, LedgerRow

FIELDS = {
    "basis_sha256": "b" * 64,
    "format": "trader.sbox-init.v1",
    "pins_sha256": "c" * 64,
    "state_id": "0123456789abcdef0123456789abcdef",
}


class Clock:
    def __init__(self) -> None:
        self.now = 1_700_000_000_000_000_000

    def now_utc_ns(self) -> int:
        self.now += 1
        return self.now

    def monotonic_ns(self) -> int:
        return self.now


def row_sha(seq: int, at_ns: int, kind: str, fields: str, prev: str) -> str:
    row = {"at_ns": at_ns, "fields": fields, "kind": kind, "prev": prev, "seq": seq}
    text = json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def forge(path: Path, kind: str) -> None:
    """Append one correctly hashed row of ``kind`` behind the sole appender (an outside write)."""
    with closing(sqlite3.connect(path)) as db, db:
        seq, prev = db.execute("SELECT seq, sha FROM ledger ORDER BY seq DESC LIMIT 1").fetchone()
        text = json.dumps(FIELDS, sort_keys=True, separators=(",", ":"))
        at_ns = 1_800_000_000_000_000_000
        db.execute(
            "INSERT INTO ledger (seq, at_ns, kind, fields, prev, sha) VALUES (?, ?, ?, ?, ?, ?)",
            (seq + 1, at_ns, kind, text, prev, row_sha(seq + 1, at_ns, kind, text, prev)),
        )


@pytest.fixture
def ledger(tmp_path: Path) -> Ledger:
    return Ledger(tmp_path / "sbox.db", clock=Clock())


def test_sbox_init_is_one_closed_kind() -> None:
    assert LedgerKind("SBOX_INIT") is LedgerKind.SBOX_INIT
    assert LedgerKind.SBOX_INIT.value == "SBOX_INIT"


def test_an_empty_ledger_has_no_first_row(ledger: Ledger) -> None:
    try:
        assert ledger.first_row() is None
        assert ledger.head() == (0, GENESIS)
    finally:
        ledger.close()


def test_genesis_is_row_one_and_its_actual_verified_hash(ledger: Ledger) -> None:
    try:
        assert ledger.record(LedgerKind.SBOX_INIT, FIELDS) == 1
        ledger.record(LedgerKind.SBOX_START, {"boot_id": "x", "after_seq": 1})
        row = ledger.first_row()
        assert type(row) is LedgerRow
        assert (row.seq, row.kind, row.fields) == (1, "SBOX_INIT", FIELDS)
        text = json.dumps(FIELDS, sort_keys=True, separators=(",", ":"))
        assert row.sha256 == row_sha(1, row.at_ns, "SBOX_INIT", text, GENESIS)
        assert row.sha256 != GENESIS
        assert ledger.head()[0] == 2  # the genesis stays the first row as the chain grows
    finally:
        ledger.close()


def test_sbox_init_after_any_row_is_refused(ledger: Ledger) -> None:
    try:
        ledger.record(LedgerKind.SBOX_START, {"boot_id": "x", "after_seq": 0})
        with pytest.raises(LedgerError, match=r"^genesis is only the first ledger row$"):
            ledger.record(LedgerKind.SBOX_INIT, FIELDS)
        assert ledger.head()[0] == 1
        first = ledger.first_row()
        assert first is not None
        assert first.kind == "SBOX_START"  # returned as DATA; the caller refuses it as genesis
    finally:
        ledger.close()


def test_a_second_genesis_is_refused(ledger: Ledger) -> None:
    try:
        ledger.record(LedgerKind.SBOX_INIT, FIELDS)
        with pytest.raises(LedgerError, match=r"^genesis is only the first ledger row$"):
            ledger.record(LedgerKind.SBOX_INIT, FIELDS)
        assert ledger.head()[0] == 1
    finally:
        ledger.close()


@pytest.mark.parametrize(("kind", "refused"), [("SBOX_INIT", True), ("SBOX_START", False)])
def test_verify_refuses_a_forged_genesis_anywhere_but_row_one(
    tmp_path: Path, kind: str, *, refused: bool
) -> None:
    path = tmp_path / "sbox.db"
    ledger = Ledger(path, clock=Clock())
    ledger.record(LedgerKind.SBOX_INIT, FIELDS)
    ledger.close()
    forge(path, kind)
    if refused:
        with pytest.raises(LedgerError, match=r"^ledger chain broken$"):
            Ledger(path, clock=Clock())
    else:
        reopened = Ledger(path, clock=Clock())
        try:
            first = reopened.first_row()
            assert first is not None
            assert first.kind == "SBOX_INIT"
        finally:
            reopened.close()


def test_first_row_refuses_a_broken_chain(ledger: Ledger, tmp_path: Path) -> None:
    try:
        ledger.record(LedgerKind.SBOX_INIT, FIELDS)
        assert ledger.first_row() is not None
        with closing(sqlite3.connect(tmp_path / "sbox.db")) as db, db:
            db.execute("UPDATE ledger SET fields = ? WHERE seq = 1", ('{"format":"x"}',))
        with pytest.raises(LedgerError, match=r"^ledger chain broken$"):
            ledger.first_row()
    finally:
        ledger.close()


def test_first_row_is_refused_inside_an_open_transaction(ledger: Ledger) -> None:
    try:
        with ledger.transaction(), pytest.raises(LedgerError, match=r"transaction active"):
            ledger.first_row()
    finally:
        ledger.close()


# --- existing-only open (create=False): SI9 review R3 ---------------------------------------------


LEDGER_TABLE = (
    "CREATE TABLE ledger (seq INTEGER PRIMARY KEY, at_ns INTEGER NOT NULL, kind TEXT NOT NULL, "
    "fields TEXT NOT NULL, prev TEXT NOT NULL, sha TEXT NOT NULL)"
)


def _foreign(path: Path, *, journal: str, schema: str) -> None:
    """A non-ledger (or ledger-shaped) SQLite file written outside the Ledger owner."""
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        assert db.execute(f"PRAGMA journal_mode={journal}").fetchone() == (journal,)
        db.execute(schema)


def _tables(path: Path) -> list[str]:
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return sorted(name for (name,) in db.execute("SELECT name FROM sqlite_master"))


def _files(directory: Path) -> list[str]:
    return sorted(item.name for item in directory.iterdir())


def test_an_existing_wal_ledger_opens_without_create_and_stays_appendable(tmp_path: Path) -> None:
    path = tmp_path / "sbox.db"
    created = Ledger(path, clock=Clock())
    created.record(LedgerKind.SBOX_INIT, FIELDS)
    created.close()
    existing = Ledger(path, clock=Clock(), create=False)
    try:
        first = existing.first_row()
        assert first is not None
        assert first.kind == "SBOX_INIT"
        existing.record(LedgerKind.SBOX_START, {"boot_id": "x", "after_seq": 1})  # read-write
        assert existing.head()[0] == 2
    finally:
        existing.close()


def test_existing_only_open_of_a_missing_file_never_creates_it(tmp_path: Path) -> None:
    """Without create a vanished sbox.db is refused (mode=rw); SQLite never makes a new one."""
    with pytest.raises(LedgerError, match=r"^existing ledger unavailable$"):
        Ledger(tmp_path / "sbox.db", clock=Clock(), create=False)
    assert _files(tmp_path) == []


@pytest.mark.parametrize(
    ("journal", "schema"),
    [
        ("delete", "CREATE TABLE other (seq INTEGER)"),  # a foreign file, rollback journal
        ("wal", "CREATE TABLE other (seq INTEGER)"),  # a foreign file already in WAL mode
        ("delete", LEDGER_TABLE),  # the exact ledger table, but never switched to WAL here
        ("wal", "CREATE TABLE ledger (seq INTEGER PRIMARY KEY, kind TEXT)"),  # another schema
    ],
)
def test_existing_only_open_refuses_a_foreign_sqlite_file_and_changes_nothing(
    tmp_path: Path, journal: str, schema: str
) -> None:
    """No WAL switch and no CREATE TABLE in a foreign file: refused with its bytes unchanged."""
    path = tmp_path / "sbox.db"
    _foreign(path, journal=journal, schema=schema)
    image, tables, files = path.read_bytes(), _tables(path), _files(tmp_path)
    with pytest.raises(LedgerError, match=r"^existing ledger unavailable$"):
        Ledger(path, clock=Clock(), create=False)
    assert path.read_bytes() == image
    assert _tables(path) == tables
    assert [name for name in _files(tmp_path) if not name.endswith(("-wal", "-shm"))] == [
        name for name in files if not name.endswith(("-wal", "-shm"))
    ]


@pytest.mark.parametrize(
    "content", [b"not a database at all", b"SQLite format 3\x00" + b"\xff" * 84]
)
def test_existing_only_open_refuses_a_non_database_unchanged(
    tmp_path: Path, content: bytes
) -> None:
    path = tmp_path / "sbox.db"
    path.write_bytes(content)
    with pytest.raises(LedgerError, match=r"^existing ledger unavailable$"):
        Ledger(path, clock=Clock(), create=False)
    assert path.read_bytes() == content
    assert _files(tmp_path) == ["sbox.db"]


def test_existing_only_open_needs_an_absolute_path(tmp_path: Path) -> None:
    created = Ledger(tmp_path / "sbox.db", clock=Clock())
    created.close()
    with pytest.raises(LedgerError, match=r"^existing ledger unavailable$"):
        Ledger(Path("sbox.db"), clock=Clock(), create=False)


def test_ledger_genesis_pins_its_subject_constants() -> None:
    assert GENESIS == "0000000000000000000000000000000000000000000000000000000000000000"
