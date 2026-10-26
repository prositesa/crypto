"""Public E4 audit facade; SQL and the unchanged per-file algorithm live in Store.

Store imports its own low-level implementation. This public admin owner imports
Store in one direction, avoiding a sibling-package cycle without a rule waiver.
The class, context, head, exceptions and clock helper keep their existing API.
"""

from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog, now

__all__ = ("Audit", "AuditContext", "AuditHead", "AuditIntegrityError", "now")


class Audit(AuditLog):
    """Public admin audit API, with the original SQL validation and chain algorithm."""
