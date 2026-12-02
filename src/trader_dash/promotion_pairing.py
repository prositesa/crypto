"""Original paired POST producer for one native confirmation, never a grant."""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader_domain.portal_http_prelude import WriteMethod
from trader_domain.promotion_pairing import NativeApprovalConfirmationV2, confirmation_frame

if TYPE_CHECKING:
    from trader_dash.core import PortalCoreClient
    from trader_dash.devices import DeviceCustody
    from trader_dash.promotion_revocation import PromotionDeviceRevoker
    from trader_dash.security import PortalSecurity
    from trader_domain.portal_security import RequestFacts
    from trader_domain.promotion_approval import ApprovalChallenge, ApprovalIntent


class OriginalPromotionPairingIssuer:
    def __init__(
        self, custody: DeviceCustody, client: PortalCoreClient, revoker: PromotionDeviceRevoker
    ) -> None:
        if revoker.custody is not custody or revoker.client is not client:
            raise ValueError("PROMOTION_ORIGINAL_ROTATION_OWNER_REQUIRED")
        self.custody, self.client, self.revoker = custody, client, revoker
        client.bind_promotion_pairing_issuer(self)

    def confirmation(
        self,
        security: PortalSecurity,
        facts: RequestFacts,
        cookie: object,
        challenge: ApprovalChallenge,
        intent: ApprovalIntent,
    ) -> bytes:
        if security._custody is not self.custody:  # noqa: SLF001 -- Same original paired owner.
            raise ValueError("PROMOTION_ORIGINAL_PAIRING_OWNER_REQUIRED")
        with security.paired_write(facts, cookie, WriteMethod.POST):
            if challenge.intent_sha256 != intent.body_sha256:
                raise ValueError("PROMOTION_ORIGINAL_INTENT_REQUIRED")
            token = security._cookie(cookie)  # noqa: SLF001 -- Raw material stays in its original issuer.
            original = self.custody.promotion_pairing(token)
            if original is None:
                raise ValueError("PROMOTION_ORIGINAL_PAIRING_UNAVAILABLE")
            return confirmation_frame(
                NativeApprovalConfirmationV2(
                    action="promo.approve.confirm.v2",
                    session_id=challenge.session_id,
                    nonce=challenge.nonce,
                    intent_sha256=intent.body_sha256,
                    device_digest=original.record.token_digest,
                    method="POST",
                    pairing=original,
                )
            )
