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
