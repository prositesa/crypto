"""Named reject-only WRITE prelude over the unchanged portal policy.

PENDING_CSRF is metadata progress only, never authenticated or accepted. Native
HTTP adapters must supply their actual raw facts and fixed route method. No
plaintext expected CSRF or caller-supplied metadata verdict is accepted here.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from enum import StrEnum
from typing import Final

from trader_domain import portal_security as retained


class WriteMethod(StrEnum):
    POST = "POST"
    PUT = "PUT"
    DELETE = "DELETE"


class PreludeStage(StrEnum):
    REJECT = "REJECT"
    PENDING_CSRF = "PENDING_CSRF"


@dataclass(frozen=True, slots=True)
class WritePrelude:
    stage: PreludeStage
    reason: retained.RequestRefusal

    def __post_init__(self) -> None:
        if type(self.stage) is not PreludeStage or type(self.reason) is not retained.RequestRefusal:
            raise ValueError("PORTAL_PRELUDE_TYPES_REFUSED")
        if self.stage is PreludeStage.PENDING_CSRF and self.reason not in _CSRF_PENDING:
            raise ValueError("PORTAL_PRELUDE_STAGE_REFUSED")


_CSRF_PENDING: Final = frozenset(
    {
        retained.RequestRefusal.CSRF_MISSING,
        retained.RequestRefusal.CSRF_UNPAIRED,
    }
)
_BEFORE_METHOD: Final = frozenset(
    {
        retained.RequestRefusal.MALFORMED,
        retained.RequestRefusal.HOST,
        retained.RequestRefusal.CLIENT,
    }
)


def _native_write_facts(
    facts: retained.RequestFacts,
    policy: retained.PortalRequestPolicy,
    method: WriteMethod,
) -> retained.RequestFacts | None:
    if (
        type(facts) is not retained.RequestFacts
        or type(policy) is not retained.PortalRequestPolicy
        or type(method) is not WriteMethod
    ):
        return None
    try:
        native = retained.RequestFacts(
            **{item.name: getattr(facts, item.name) for item in fields(retained.RequestFacts)}
        )
    except (TypeError, ValueError):
        return None
    return native if native.kind is retained.RequestKind.WRITE else None


def write_prelude(
    facts: retained.RequestFacts,
    policy: retained.PortalRequestPolicy,
    method: WriteMethod,
) -> WritePrelude:
    """Delegate original grammar; add exact route method at its original stage.

    This is deliberately WRITE-only. Wrong native adapter types/kind are a
    malformed input, never a READ/HEALTHZ shortcut around write admission.
    Original CSRF_MISSING/UNPAIRED stays pending for the actual hash consumer.
    """
    native = _native_write_facts(facts, policy, method)
    if native is None:
        return WritePrelude(PreludeStage.REJECT, retained.RequestRefusal.MALFORMED)
    original = retained.check_request(native, policy, None)
    if original.reason in _BEFORE_METHOD:
        return WritePrelude(PreludeStage.REJECT, original.reason)
    if native.method != method.value:
        return WritePrelude(PreludeStage.REJECT, retained.RequestRefusal.METHOD)
    if original.reason in _CSRF_PENDING:
        return WritePrelude(PreludeStage.PENDING_CSRF, original.reason)
    if original.reason is None:
        # The unchanged original WRITE path with expected=None cannot grant.
        raise ValueError("PORTAL_PRELUDE_SOURCE_REFUSED")
    return WritePrelude(PreludeStage.REJECT, original.reason)
