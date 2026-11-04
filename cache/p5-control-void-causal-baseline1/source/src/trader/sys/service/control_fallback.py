"""Durable E16 reducing notes, separate from unchanged E5 dispatch records.

Both log and anchor mandatory. No durable LIVE permission; isolated truncation
is detected, privileged rollback of BOTH files is outside this guarantee.
"""

# ruff: noqa: SLF001 -- The native companion owns its actual EJ lifetime/mutex.
from __future__ import annotations

from typing import TYPE_CHECKING, cast

from trader.execution.ejournal import EmergencyJournal
from trader.sys.service.control_fallback_codec import encode_note
from trader.sys.service.control_fallback_files import ControlFiles
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.execution.ejournal import StateDirectory
    from trader.sys.control.authority import ControlAudit, ControlRow


class ControlFallback:
    def __init__(self, owner: EmergencyJournal, *, timeout_ms: int) -> None:
        self.owner = owner
        self._files = ControlFiles(owner, timeout_ms=timeout_ms)
        self._head: dict[str, object] | None = None
        try:
            self._load()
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

    def _load(self) -> tuple[ControlRow, ...]:
        self._head, rows = self._files.read(self._head)
        return rows

    def note(self, action: str, payload: Mapping[str, object], actor: str) -> None:
        with self._files._mutex, self.owner._mutex:
            try:
                started = self._files.start()
                self._load()
                if self._head is None:
                    raise SinkFailureError("CONTROL_FALLBACK_UNAVAILABLE")  # noqa: TRY301 -- Initialization guard stays inside the failure fence.
                pending = {**self._head, "pending": True}
                self._files._anchor(
                    canonical_bytes(pending) + b"\n", canonical_bytes(self._head) + b"\n", started
                )
                row, raw = encode_note(
                    self._head, action, payload, actor, self.owner.clock.now_utc_ns()
                )
                end = cast("int", self._head["end"])
                self._files.append(raw, end, started)
                committed = {
                    **self._head,
                    "seq": row["seq"],
                    "head": row["hash"],
                    "end": end + len(raw),
                }
                self._files._anchor(
                    canonical_bytes(committed) + b"\n", canonical_bytes(pending) + b"\n", started
                )
                self._head = committed
            except (OSError, ValueError, SinkFailureError):
                self._files._failed = True
                raise SinkFailureError("CONTROL_FALLBACK_HELD") from None

    def control_rows(self) -> tuple[ControlRow, ...]:
        with self._files._mutex, self.owner._mutex:
            try:
                return self._load()
            except (OSError, ValueError, SinkFailureError):
                self._files._failed = True
                raise SinkFailureError("CONTROL_FALLBACK_HELD") from None

    def close(self) -> None:
        self._files.close()
