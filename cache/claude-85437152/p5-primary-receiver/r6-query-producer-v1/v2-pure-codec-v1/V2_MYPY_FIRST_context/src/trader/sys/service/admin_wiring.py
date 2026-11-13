"""P5 E17 composition: the audit ports of AuthorityState and AdminApi over core.db's audit log.

``StoreControlAudit`` is both E16's ControlAudit (``append`` raises when the row is not
written; ``control_rows`` reads the durable ``control.`` rows back for AuthorityState.restore)
and E17's AuthorityAudit (``append_first`` writes an authority verb's row BEFORE its effect and
returns the row's id). Every call is one committed row through the service's own core.db
WriterThread, bounded by the journal's writer wait; a refused or late write raises, so the
authority effect never runs (4.3 "audit first") and a reducing step falls back to the
EmergencyJournal note (E16).
"""

from collections.abc import Iterable, Mapping
from typing import Final

from trader.admin.audit.audit import Audit, AuditContext
from trader.store.writer_thread import WriterThread
from trader.sys.control.authority import ControlRow

CONTROL_PREFIX: Final = "control."
CONTROL_COMPONENT: Final = "sys.control"
ADMIN_COMPONENT: Final = "admin.api"


class StoreControlAudit:
    def __init__(self, owner: WriterThread, *, timeout_ms: int) -> None:
        if type(owner) is not WriterThread or owner.settings.path.name != "core.db":
            raise ValueError("StoreControlAudit needs the core.db WriterThread")
        if type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("StoreControlAudit needs a positive writer wait")
        self._owner = owner
        self._timeout_ms = timeout_ms

    def _append(self, action: str, payload: Mapping[str, object], context: AuditContext) -> str:
        row = dict(payload)
        head = self._owner.call(
            lambda writer: Audit(writer, self._owner.clock).append(action, row, context),
            wait_timeout_ms=self._timeout_ms,
        )
        return f"{head.database_name}:{head.sequence}"

    def append(self, action: str, payload: Mapping[str, object], actor: str) -> None:
        """E16 ControlAudit: one committed control row; raises when it is not written."""
        self._append(action, payload, AuditContext(actor, CONTROL_COMPONENT))

    def append_first(self, verb: str, payload: Mapping[str, object], actor: str) -> str:
        """E17 AuthorityAudit: the authority verb's row before its effect; returns its id."""
        return self._append(f"admin.{verb}", payload, AuditContext(actor, ADMIN_COMPONENT))

    def control_rows(self) -> Iterable[ControlRow]:
        """The durable control rows in commit order; raises when core.db cannot be read."""
        return self._owner.call(
            lambda writer: Audit(writer, self._owner.clock).rows_with_prefix(CONTROL_PREFIX),
            wait_timeout_ms=self._timeout_ms,
        )
