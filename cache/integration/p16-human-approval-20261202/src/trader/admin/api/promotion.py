"""The closed native approval issuer delegates through the original AdminApi."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from trader.admin.api.api import AdminApi
    from trader_domain.clock import Clock
    from trader_domain.promotion_approval import AdmittedPromotionRequest, ApprovalReceipt


class PromotionApprovalAdmin:
    def __init__(self, api: AdminApi, clock: Clock) -> None:
        self.api, self.clock = api, clock

    async def publish(self, source: AdmittedPromotionRequest) -> ApprovalReceipt | None:
        return await self.api.approve_promotion(source)
