"""Original custody block -> native Core quiescence -> original custody completion.

Only the actual route/operator owner invokes this reducing adapter. It conveys no
pairing source or HUMAN grant and copies no token/CSRF material. No lock spans IPC.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from trader_dash.core import PortalCoreClient
    from trader_dash.devices import DeviceCustody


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
