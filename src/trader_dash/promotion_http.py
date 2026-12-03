"""Closed paired HTTP promotion intent over the original portal/native owners.

P17 supplies its actual request facts, cookie and bounded body. This owner returns
only the original native reply. Pairing, device lifetime, the current display and
Core FULL are rechecked by their original owners; no HTTP field grants approval.
No route, account authority or GO LIVE action is installed here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from trader_dash.core import PortalCoreClient
from trader_dash.security import PortalSecurity
from trader_domain import portal_security as retained
from trader_domain.portal_http_prelude import WriteMethod
from trader_domain.promotion_approval import ApprovalIntent, ApprovalReply, ApprovalUnavailable

if TYPE_CHECKING:
    from trader_dash.promotion_pairing import OriginalPromotionPairingIssuer
    from trader_dash.security import PrivateDeviceReply
    from trader_domain.portal_security import RequestFacts

_INTENT_FIELDS: Final = frozenset(
    {"assessment_audit_sequence", "assessment_payload_sha256", "proposal_id", "displayed_sha256"}
)


class PortalPromotionHTTP:
    """One real paired source/client binding, with no reusable admission object."""

    def __init__(
        self,
        security: PortalSecurity,
        client: PortalCoreClient,
        issuer: OriginalPromotionPairingIssuer,
    ) -> None:
        if (
            type(security) is not PortalSecurity
            or type(client) is not PortalCoreClient
            or issuer.client is not client
            or issuer.custody is not security._custody  # noqa: SLF001 -- Same original service custody.
            or client._promotion_pairing_issuer is not issuer  # noqa: SLF001 -- Original client binds exactly this live issuer.
            or client._promotion_revoker is not issuer.revoker  # noqa: SLF001 -- Its original reducing owner is shared with pair.sock and CSRF rotation.
        ):
            raise ValueError("PROMOTION_ORIGINAL_HTTP_OWNER_REQUIRED")
        self.security, self.client, self.issuer = security, client, issuer

    async def approve(
        self, facts: RequestFacts, cookie: object, body: bytes
    ) -> ApprovalReply | ApprovalUnavailable:
        """Consume this original POST intent; actor/device/admission are never body fields."""
        with self.security.paired_write(facts, cookie, WriteMethod.POST):
            values = self.security._read_body(body, _INTENT_FIELDS)  # noqa: SLF001 -- Reuse original duplicate/size/envelope refusal and redaction.
            try:
                intent = ApprovalIntent.model_validate(values, strict=True)
            except ValueError:
                self.security._refuse(retained.RequestRefusal.MALFORMED)  # noqa: SLF001 -- Original HTTP admission error mapping, before native effects.
            return await self.client.approve_promotion(self.security, facts, cookie, intent)

    async def rotate_csrf(
        self,
        facts: RequestFacts,
        path: str,
        cookie: object,
        body: bytes,
        *,
        deadline_ns: int,
    ) -> PrivateDeviceReply:
        """Use the original durable cutoff/drain/finish; never allocate a new H."""
        return await self.security.rotate_csrf_async(
            facts, path, cookie, body, revoker=self.issuer.revoker, deadline_ns=deadline_ns
        )
