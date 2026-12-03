"""Read actual audit row identities without creating management authority.

The supplied Writer owns its snapshot and transaction lifetime. Returned bytes
are the canonical payload already verified in that file's existing audit chain;
the row head is neither the current global head nor a commit acknowledgement.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.store.audit_db import AuditHead, AuditIntegrityError, AuditLog

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader_domain.clock import Clock


def rows_with_heads(
    writer: WriterConnection, clock: Clock, *, prefix: str
) -> tuple[tuple[AuditHead, str, bytes], ...]:
    """Return matching actual row head/action/original payload bytes in seq order."""
    if type(prefix) is not str or not prefix.isascii() or not prefix.endswith("."):
        raise AuditIntegrityError("AUDIT_PREFIX_REFUSED")
    AuditLog(writer, clock).verify()
    rows = writer.query(
        "SELECT seq,database_name,row_hash,action,payload_json FROM audit_log "
        "WHERE substr(action,1,?)=? ORDER BY seq",
        (len(prefix), prefix),
    )
    found: list[tuple[AuditHead, str, bytes]] = []
    for sequence, database, row_hash, action, payload in rows:
        if (
            type(sequence) is not int
            or type(database) is not str
            or type(row_hash) is not str
            or type(action) is not str
            or type(payload) is not str
        ):
            raise AuditIntegrityError("AUDIT_ROW_REFUSED")
        found.append((AuditHead(database, sequence, row_hash), action, payload.encode("ascii")))
    return tuple(found)
