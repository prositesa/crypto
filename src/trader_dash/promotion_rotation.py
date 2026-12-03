"""Internal original CSRF rotation: durable cutoff -> native drain -> owner finish.

No route, grant, new CSRF material or file lock is retained across native I/O.
The original security owner validates the old cookie/hash both before and after
the actual ACK. Only its custody generates the new private reply at completion.
"""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING

from trader_dash.core import (
    _PORTAL_UID,
    _TIMEOUT_S,
    PortalCoreClient,
    _Endpoint,
    _peer,
    _require,
)
from trader_dash.devices import CustodyHeldError
from trader_domain import promotion_revocation as pr
from trader_domain.health_wire import FRAME_HEADER_BYTES, frame_length

if TYPE_CHECKING:
    from trader_dash.devices import PromotionRotationTicket
    from trader_dash.promotion_revocation import PromotionDeviceRevoker
    from trader_dash.security import PortalSecurity, PrivateDeviceReply
    from trader_domain.portal_security import RequestFacts


async def _exchange(
    client: PortalCoreClient, request: pr.RotationFenceRequest, remaining: float
) -> pr.RotationFenceReply:
    child = PortalCoreClient(client._path)  # noqa: SLF001 -- Same original protected endpoint, independently owned reducing channel.
    client._promotion_revocation_children.add(child)  # noqa: SLF001 -- Original client retains unknown cleanup as visible debt.
    endpoint = _Endpoint(client._path)  # noqa: SLF001 -- Same original endpoint custody.
    writer: asyncio.StreamWriter | None = None
    child._busy, child._operation = True, asyncio.current_task()  # noqa: SLF001 -- Same owned child lifecycle as original revoke.
    try:
        try:
            async with asyncio.timeout(min(_TIMEOUT_S, remaining)):
                endpoint.open()
                reader, writer = await asyncio.open_unix_connection(client._path)  # noqa: SLF001 -- Original configured endpoint only.
                original = _peer(writer, endpoint)
                writer.write(pr.frame(request))
                await writer.drain()
                header = await reader.readexactly(FRAME_HEADER_BYTES)
                body = await reader.readexactly(frame_length(header))
                reply = pr.rotation_reply_frame(header + body)
                _require(
                    condition=_peer(writer, endpoint) == original
                    and reply.request_id == request.request_id
                    and reply.device_digest == request.device_digest
                    and reply.custody_revision == request.custody_revision
                    and reply.status == "DRAINED"
                )
                _require(
                    condition=await reader.read(1) == b"" and _peer(writer, endpoint) == original
                )
        except BaseException as primary:
            try:
                await child._finish(writer, endpoint)  # noqa: SLF001 -- Original bounded channel cleanup.
            except BaseException as secondary:
                raise primary from secondary
            raise
        else:
            await child._finish(writer, endpoint)  # noqa: SLF001 -- No ACK is consumed before original cleanup.
            return reply
    finally:
        child._busy, child._operation = False, None  # noqa: SLF001 -- Actual child operation has ended.
        if child._cleanup is None:  # noqa: SLF001 -- Failed original cleanup remains retained.
            client._promotion_revocation_children.discard(child)  # noqa: SLF001 -- Completed original cleanup only.


async def rotate_original_csrf(
    revoker: PromotionDeviceRevoker,
    security: PortalSecurity,
    facts: RequestFacts,
    path: str,
    cookie: object,
    body: bytes,
    *,
    deadline_ns: int,
) -> PrivateDeviceReply:
    client, custody = revoker.client, revoker.custody
    _require(
        condition=security._custody is custody  # noqa: SLF001 -- Actual same original security/custody owner.
        and client._promotion_revoker is revoker  # noqa: SLF001 -- Explicit original adapter composition.
        and not client._closed  # noqa: SLF001 -- Original client lifetime.
        and not client.promotion_revocation_debt
        and os.geteuid() == _PORTAL_UID
    )
    _require(condition=type(deadline_ns) is int and deadline_ns >= 0)
    clock = custody.clock
    remaining = (deadline_ns - clock.monotonic_ns()) / 1_000_000_000
    _require(condition=remaining > 0)
    ticket = security._begin_promotion_rotation(facts, path, cookie, body)  # noqa: SLF001 -- Released original old-cookie/CSRF admission.
    request = pr.RotationFenceRequest(
        action="promo.revoke.rotate.fence",
        request_id=os.urandom(16).hex(),
        device_digest=ticket.device_digest,
        custody_revision=ticket.custody_revision,
        deadline_ns=deadline_ns,
    )
    remaining = (deadline_ns - clock.monotonic_ns()) / 1_000_000_000
    _require(condition=remaining > 0)
    reply = await _exchange(client, request, remaining)
    active = True

    class OriginalDrain:
        def require_drained(self, given: PromotionRotationTicket) -> None:
            _require(condition=active and given == ticket and reply.status == "DRAINED")
            if clock.monotonic_ns() >= deadline_ns:
                raise CustodyHeldError("PROMOTION_ROTATION_DEADLINE_ENDED")

    try:
        return security._finish_promotion_rotation(  # noqa: SLF001 -- Original owner revalidates and generates exactly once.
            facts, path, cookie, body, ticket, OriginalDrain()
        )
    finally:
        active = False
