"""Durable E16 reducing notes, separate from unchanged E5 dispatch records.

Both log and anchor mandatory. No durable LIVE permission; isolated truncation
is detected, privileged rollback of BOTH files is outside this guarantee.
"""

# ruff: noqa: SLF001 -- The native companion owns its actual EJ lifetime/mutex.
from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, cast

from trader.execution.ejournal import EmergencyJournal
from trader.sys.service.control_fallback_codec import encode_note
from trader.sys.service.control_fallback_files import ControlFiles
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from trader.execution.ejournal import StateDirectory
    from trader.sys.control.authority import ControlAudit, ControlRow


class ControlFallback:
    def __init__(self, owner: EmergencyJournal, *, timeout_ms: int) -> None:
        self.owner = owner
        self._files = ControlFiles(owner, timeout_ms=timeout_ms)
        self._head: dict[str, object] | None = None
        try:
            self._head, _rows = self._files.read()
        except (OSError, ValueError, SinkFailureError):
            self.close()
            raise SinkFailureError("CONTROL_FALLBACK_UNAVAILABLE") from None

    @property
    def directory(self) -> StateDirectory:
        return self._files.directory

    @classmethod
    def provision(
        cls, owner: EmergencyJournal, audit: ControlAudit, *, timeout_ms: int
    ) -> ControlFallback:
        """Fresh-only explicit install; no repair/adoption or authority grant."""
        if type(owner) is not EmergencyJournal or type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("actual EmergencyJournal and registered finite wait required")
        if tuple(audit.control_rows()):
            raise SinkFailureError("CONTROL_PROVISION_REFUSED")
        ControlFiles.create(owner, timeout_ms=timeout_ms)
        return cls(owner, timeout_ms=timeout_ms)

    def note(self, action: str, payload: Mapping[str, object], actor: str) -> None:
        with self._files._mutex, self.owner._mutex:
            try:
                started = self._files.start()
                head, _rows = self._files.read(self._head)
                poisoned = self._files.poison(canonical_bytes(head) + b"\n", started)
                row, raw = encode_note(head, action, payload, actor, self.owner.clock.now_utc_ns())
                end = cast("int", head["end"])
                self._files.append(raw, end, started)
                committed = {
                    **head,
                    "seq": row["seq"],
                    "head": row["hash"],
                    "end": end + len(raw),
                }
                self._files._anchor(canonical_bytes(committed) + b"\n", poisoned, started)
                self._head = committed
            except (OSError, ValueError, SinkFailureError):
                self._files._failed = True
                raise SinkFailureError("CONTROL_FALLBACK_HELD") from None

    def control_rows(self) -> tuple[ControlRow, ...]:
        with self._files._mutex, self.owner._mutex:
            try:
                return self._files.read(self._head)[1]
            except (OSError, ValueError, SinkFailureError):
                self._files._failed = True
                raise SinkFailureError("CONTROL_FALLBACK_HELD") from None

    def prefix_snapshot(self) -> dict[str, object]:
        with self._files._mutex, self.owner._mutex:
            self._files.read(self._head)
            return self._files.verified_prefix()

    def prefix_suffix(self, prefix: Mapping[str, object]) -> tuple[ControlRow, ...]:
        """Authenticate an old native prefix and return its actually verified suffix."""
        with self._files._mutex, self.owner._mutex:
            head, rows = self._files.read(self._head)
            sequence = prefix.get("seq")
            if (
                set(prefix) != {"format", "device", "inode", "capacity", "seq", "head", "end"}
                or prefix.get("format") != "control.fallback.prefix.v1"
                or any(
                    type(prefix.get(key)) is not int
                    for key in ("device", "inode", "capacity", "seq", "end")
                )
                or type(sequence) is not int
                or self._files.verified_prefix(sequence) != prefix
            ):
                raise SinkFailureError("CONTROL_PREFIX_REFUSED")
            self._files.read(head)
            return rows[sequence:]

    @contextmanager
    def prefix_guard(self, prefix: Mapping[str, object]) -> Iterator[None]:
        """Short RAM-publication guard only: callers must perform no DB wait here."""
        with self._files._mutex, self.owner._mutex:
            self._files.read(self._head)
            if self._files.verified_prefix() != prefix:
                raise SinkFailureError("CONTROL_PREFIX_CHANGED")
            yield

    def close(self) -> None:
        self._files.close()
