"""Original custody block -> native Core quiescence -> original custody completion.

Only the actual route/operator owner invokes this reducing adapter. It conveys no
pairing source or HUMAN grant and copies no token/CSRF material. No lock spans IPC.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from trader_dash.core import PortalCoreClient
    from trader_dash.devices import DeviceCustody
    from trader_dash.security import PortalSecurity, PrivateDeviceReply
    from trader_domain.portal_security import RequestFacts


class PromotionDeviceRevoker:
    def __init__(self, custody: DeviceCustody, client: PortalCoreClient) -> None:
        self.custody, self.client = custody, client
        client.bind_promotion_revoker(self)

    async def revoke(self, digest: str, *, deadline_ns: int) -> bool:
        ticket = self.custody.begin_promotion_revocation(digest)
        if ticket is None:
            return False
        return await self.client.finish_promotion_revocation(
            self.custody, ticket, deadline_ns=deadline_ns
        )

    async def rotate_csrf(
        self,
        security: PortalSecurity,
        facts: RequestFacts,
        path: str,
        cookie: object,
        body: bytes,
        *,
        deadline_ns: int,
    ) -> PrivateDeviceReply:
        from trader_dash.promotion_rotation import rotate_original_csrf  # noqa: PLC0415 -- Original client is initialized before this closed leaf is loaded.

        return await rotate_original_csrf(
            self, security, facts, path, cookie, body, deadline_ns=deadline_ns
        )
