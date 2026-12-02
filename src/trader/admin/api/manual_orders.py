"""Closed manual verb handler; transport and fresh paired/CSRF/peer admission stay original.

The server must construct access from its exact original HTTP/Core request, including native
peer, device, method, Origin, CSRF and body binding. This handler accepts no actor/permission flag
from JSON and supplies no default admission. GET must never route here.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, Final

from trader.execution.manual import ManualAccessRefusedError
from trader_domain.manual_order import (
    FormRefusal,
    ManualFormCode,
    ManualOrderChoice,
    parse_manual_order,
)

if TYPE_CHECKING:
    from trader.execution.manual import (
        ManualExecutionRuntime,
        ManualRequestAccess,
        ManualSubmission,
    )
    from trader_domain.risk_ports import GateAnswer

_VERBS: Final = frozenset(
    {"orders.manual.preview", "orders.manual.submit", "orders.manual.close", "orders.manual.cancel"}
)


class ManualOrdersApi:
    def __init__(self, runtime: ManualExecutionRuntime) -> None:
        self.runtime = runtime

    async def handle(
        self, verb: str, body: bytes, access: ManualRequestAccess, *, deadline_ns: int
    ) -> GateAnswer | ManualSubmission | FormRefusal:
        actor = access.current()
        if actor.verb != verb or actor.body_sha256 != hashlib.sha256(body).hexdigest():
            raise ManualAccessRefusedError("MANUAL_NATIVE_REQUEST_BINDING_REFUSED")
        form = parse_manual_order(body)
        if isinstance(form, FormRefusal):
            return form
        if verb not in _VERBS or (
            (verb == "orders.manual.close") != (form.choice is ManualOrderChoice.CLOSE)
            or (verb == "orders.manual.cancel") != (form.choice is ManualOrderChoice.CANCEL)
        ):
            return FormRefusal(ManualFormCode.MALFORMED)
        if verb == "orders.manual.preview":
            return await self.runtime.preview(form, access, deadline_ns=deadline_ns)
        return await self.runtime.submit(form, access, deadline_ns=deadline_ns)
