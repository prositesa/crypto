"""REVIEW PROBE, never committed: product mutants run against the requalified oracle
tests/unit/paper/test_delta_storage.py::test_work_per_call_stays_bounded_as_history_grows
(ed4fc8d80). Each mutant is applied by monkeypatch BEFORE the real test function builds its
Work wrappers, so the wrappers see the mutant. Output: MUTANT_RESULT lines (run with -s).
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.unit.paper import test_delta_storage as T
from trader.store import audit_db
from trader.store.audit_db import AuditHead, AuditLog, NativeAuditPrefix

ONE_ROW = "SELECT " + audit_db._FIELDS + " FROM audit_log WHERE seq=?"
ANCHOR = "SELECT row_hash,prev_hash FROM audit_log WHERE seq=?"


def _controls_fail(self: Any) -> bool:
    return (
        not self._writer.audit_observer_owned
        or self._writer.audit_schema_epoch != self._epoch
        or self._data_version() != self._version
    )


def m_none(mp: pytest.MonkeyPatch) -> None:
    return None


def m_authored_hashes_twice(mp: pytest.MonkeyPatch) -> None:
    orig = NativeAuditPrefix.authored

    def authored(self: Any) -> None:
        prev = self._authored
        orig(self)
        if self._authored.sequence == prev.sequence + 1:
            rows = self._writer.query(ONE_ROW, (prev.sequence + 1,))
            AuditLog(self._writer, self._owner.clock)._checked_row(prev, rows[0])

    mp.setattr(NativeAuditPrefix, "authored", authored)


def m_authored_scans_from_genesis(mp: pytest.MonkeyPatch) -> None:
    def authored(self: Any) -> None:
        with self._state:
            if not self._available:
                return
        try:
            if _controls_fail(self):
                self.invalidate()
                return
            log = AuditLog(self._writer, self._owner.clock)
            self._authored = log._verify_after(AuditHead(log.database_name, 0, audit_db.GENESIS_HASH))
        except Exception:
            self.invalidate()

    mp.setattr(NativeAuditPrefix, "authored", authored)


def m_authored_unhashed_growing_scan(mp: pytest.MonkeyPatch) -> None:
    orig = NativeAuditPrefix.authored

    def authored(self: Any) -> None:
        self._writer.query("SELECT count(*), sum(length(payload_json)) FROM audit_log")
        orig(self)

    mp.setattr(NativeAuditPrefix, "authored", authored)


def m_authored_trusts_hash_column(mp: pytest.MonkeyPatch) -> None:
    def authored(self: Any) -> None:
        with self._state:
            if not self._available:
                return
        try:
            if _controls_fail(self):
                self.invalidate()
                return
            rows = self._writer.query(ONE_ROW, (self._authored.sequence + 1,))
            if rows:
                row = dict(zip(audit_db._FIELDS.split(","), rows[0], strict=True))
                self._authored = AuditHead(
                    self._authored.database_name, int(row["seq"]), str(row["row_hash"])
                )
        except Exception:
            self.invalidate()

    mp.setattr(NativeAuditPrefix, "authored", authored)


def m_authored_noop(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(NativeAuditPrefix, "authored", lambda self: None)


def m_authored_skips_data_version(mp: pytest.MonkeyPatch) -> None:
    def authored(self: Any) -> None:
        with self._state:
            if not self._available:
                return
        try:
            if (
                not self._writer.audit_observer_owned
                or self._writer.audit_schema_epoch != self._epoch
            ):
                self.invalidate()
                return
            rows = self._writer.query(ONE_ROW, (self._authored.sequence + 1,))
            if rows:
                self._authored = AuditLog(self._writer, self._owner.clock)._checked_row(
                    self._authored, rows[0]
                )
        except Exception:
            self.invalidate()

    mp.setattr(NativeAuditPrefix, "authored", authored)


def m_publish_extra_anchor_read(mp: pytest.MonkeyPatch) -> None:
    orig = NativeAuditPrefix.publish

    def publish(self: Any) -> None:
        orig(self)
        with self._state:
            ok = self._available
        if ok and self._committed.sequence:
            self._writer.query(ANCHOR, (self._committed.sequence,))

    mp.setattr(NativeAuditPrefix, "publish", publish)


def m_publish_skips_anchor_check(mp: pytest.MonkeyPatch) -> None:
    def publish(self: Any) -> None:
        with self._state:
            if not self._available:
                return
        try:
            if _controls_fail(self) or self._writer.transaction_active:
                self.invalidate()
                return
            verified = audit_db._VERIFIED_HEADS.get(self._writer)
            head = self._authored
            if verified is not None and verified.sequence > head.sequence:
                head = verified
            with self._state:
                if self._available:
                    self._committed = head
        except Exception:
            self.invalidate()

    mp.setattr(NativeAuditPrefix, "publish", publish)


def m_prefix_disabled_at_open(mp: pytest.MonkeyPatch) -> None:
    orig = NativeAuditPrefix.__init__

    def init(self: Any, writer: Any, owner: Any) -> None:
        orig(self, writer, owner)
        self._available = False

    mp.setattr(NativeAuditPrefix, "__init__", init)


def m_authored_feeds_verified_heads(mp: pytest.MonkeyPatch) -> None:
    orig = NativeAuditPrefix.authored

    def authored(self: Any) -> None:
        orig(self)
        with self._state:
            ok = self._available
        if ok:
            audit_db._VERIFIED_HEADS[self._writer] = self._authored

    mp.setattr(NativeAuditPrefix, "authored", authored)


def m_replay_rehashes_previous_row(mp: pytest.MonkeyPatch) -> None:
    orig = AuditLog._verify_after

    def verify_after(self: Any, expected: AuditHead, *, anchor: AuditHead | None = None) -> Any:
        if anchor is None and expected.sequence > 1 and type(self.handle).__name__ == "WriterConnection":
            rows = self.handle.query("SELECT prev_hash FROM audit_log WHERE seq=?", (expected.sequence,))
            expected = AuditHead(expected.database_name, expected.sequence - 1, rows[0][0])
        return orig(self, expected, anchor=anchor)

    mp.setattr(AuditLog, "_verify_after", verify_after)


def m_hidden_growing_scan_in_append(mp: pytest.MonkeyPatch) -> None:
    orig = AuditLog.append_pending

    def append_pending(self: Any, *args: Any, **kwargs: Any) -> Any:
        self.handle.query("SELECT count(*), sum(length(payload_json)) FROM audit_log")
        return orig(self, *args, **kwargs)

    mp.setattr(AuditLog, "append_pending", append_pending)


def m_hidden_point_read_in_append(mp: pytest.MonkeyPatch) -> None:
    orig = AuditLog.append_pending

    def append_pending(self: Any, *args: Any, **kwargs: Any) -> Any:
        self.handle.query("SELECT payload_json FROM audit_log WHERE seq=?", (1,))
        return orig(self, *args, **kwargs)

    mp.setattr(AuditLog, "append_pending", append_pending)


MUTANTS: dict[str, Callable[[pytest.MonkeyPatch], None]] = {
    name[2:]: fn for name, fn in dict(globals()).items() if name.startswith("m_") and callable(fn)
}


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_mutant(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    MUTANTS[name](monkeypatch)
    detail = ""
    try:
        T.test_work_per_call_stays_bounded_as_history_grows(tmp_path, monkeypatch)
    except AssertionError as exc:
        outcome = "KILLED"
        detail = str(exc).replace("\n", " | ")[:400]
    except Exception as exc:  # noqa: BLE001
        outcome = "ERROR"
        detail = f"{type(exc).__name__}: {exc}"[:400]
    else:
        outcome = "SURVIVED"
    print("MUTANT_RESULT " + json.dumps({"name": name, "outcome": outcome, "detail": detail}), flush=True)
