"""P5 E17 AdminApi: one decoded core.sock admin request of one kernel-identified peer, answered.

The order of every answer is fixed:

1. the peer: the SO_PEERCRED uid must be in the verb's 4.3 peer set (``admin_wire.peer_may``);
   the trader uid 1000 is refused on every verb before anything else is read;
2. what moved to the safe-box page (AMENDMENT 5): limits.set of a key his ceilings bound
   (P4 AMENDMENT 8 M1) and risk.resume of a HUMAN-only trip answer EDIT_ON_SAFE_BOX_PAGE with no
   audit row and no effect;
3. an authority verb writes its audit row FIRST; when the row cannot be written the answer is
   AUDIT_FAILED and nothing happens (4.3 "audit first");
4. the effect, through the composed port; a refused effect answers CONDITION_HOLDS (the trip or
   the reconciliation condition still holds) or REFUSED, never the port's own text.

The risk-reducing verbs need no audit-first row: ControlDesk (E16) records them itself and they
work with core.db unwritable (STOP LIVE). Reads go to ``AdminReads``; a read it cannot serve
answers UNAVAILABLE. Every effect gets ``EFFECT_BUDGET_NS`` of the monotonic clock.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Final, Protocol

from trader.execution.emergency import RunRef
from trader_domain.admin_wire import VERB_RULES as _RULES
from trader_domain.admin_wire import (
    AccountSubscribeRequest,
    AccountUpdate,
    AdminReply,
    AdminRequest,
    AdminVerb,
    DoneReply,
    EmergencyCancelEntriesRequest,
    EmergencyCloseOutRequest,
    EmergencyStopRequest,
    LimitsSetRequest,
    LiveStopRequest,
    ReadReply,
    ReconResolveRequest,
    RefusalCode,
    RefusedReply,
    RiskResumeRequest,
    Row,
    VerbKind,
    peer_may,
)
from trader_domain.promotion_approval import AdmittedPromotionRequest, ApprovalReceipt
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import ResumeRefusedError
from trader_domain.risk_state import human_only as _human_only
from trader_domain.venues import VenueId

EFFECT_BUDGET_NS: Final = 5_000_000_000
"""Five seconds of the monotonic clock for one reducing or authority effect."""


class AdminApiError(ValueError):
    """AdminApi was composed with a missing or wrong port."""


@dataclass(frozen=True, slots=True)
class ReadResult:
    as_of_utc_ns: int
    rows: tuple[Row, ...]


class AdminReads(Protocol):
    async def read(self, request: AdminRequest) -> ReadResult | None:
        """The rows of one read verb, or None when that read cannot be served now."""
        ...


class StopDesk(Protocol):
    """ControlDesk's verbs (E16); each records its own reducing audit rows."""

    async def stop_live(self, *, actor: str, deadline_ns: int) -> object: ...
    async def emergency_stop(self, run: RunRef, *, deadline_ns: int) -> object: ...
    async def close_out(self, run: RunRef, *, deadline_ns: int) -> object: ...
    async def cancel_entries(self, run: RunRef, *, deadline_ns: int) -> object: ...


class RiskResumer(Protocol):
    async def resume_human(self, book: RiskBook, trip_id: str, *, reason: str) -> object:
        """P4 resume with actor HUMAN; raises ResumeRefusedError while the condition holds."""
        ...


class LimitsWriter(Protocol):
    async def set_limit(self, key: str, value: str, *, actor: str) -> RiskCode | None:
        """P4 H5-10: the change, or the RiskCode that refused it."""
        ...


class ReconResolver(Protocol):
    def resolve(self, book: RiskBook, venue: VenueId) -> bool | None:
        """recon.resolve on one venue's Recon: cleared, still held, or None when not composed."""
        ...


class AuthorityAudit(Protocol):
    def append_first(self, verb: str, payload: Mapping[str, object], actor: str) -> str:
        """Write the audit row of an authority verb before its effect; returns its id. Raises
        when the row cannot be written (then the effect never runs)."""
        ...


class PromotionApprovalPort(Protocol):
    async def publish(self, source: AdmittedPromotionRequest) -> ApprovalReceipt | None:
        """One live native admission and original assessment on the Core FULL writer."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class AdminPorts:
    reads: AdminReads
    desk: StopDesk | None
    resumer: RiskResumer | None
    limits: LimitsWriter | None
    recon: ReconResolver | None
    audit: AuthorityAudit
    safebox_keys: frozenset[str]
    """The limit keys his ceilings bound (P4 AMENDMENT 8 M1): edited on the safe-box page."""
    mono_ns: Callable[[], int]
    run_id: Callable[[], str] | None
    promotion: PromotionApprovalPort | None = None


def actor_of(uid: int) -> str:
    """The audit actor of a kernel-identified peer; never a name a frame supplied. It is a
    token AuthorityState accepts ([A-Za-z0-9][A-Za-z0-9_.-]*): ``uid-1002``."""
    return f"uid-{uid}"


class AdminApi:
    def __init__(self, ports: AdminPorts) -> None:
        if type(ports) is not AdminPorts:
            raise AdminApiError("AdminApi needs its AdminPorts")
        if type(ports.safebox_keys) is not frozenset or not ports.safebox_keys:
            raise AdminApiError("AdminApi needs the safe-box-owned limit keys")
        self._ports = ports

    async def approve_promotion(self, source: AdmittedPromotionRequest) -> ApprovalReceipt | None:
        """Closed native entry; the ordinary UID-based admin codec cannot call it.

        The original repository re-enters this live issuer at its FULL effect
        point and records the exact assessment. Missing composition is HOLD.
        This DATA approval does not call an authority or trading effect.
        """
        source.recheck()
        port = self._ports.promotion
        if port is None:
            return None
        return await port.publish(source)

    async def handle(self, uid: int, request: AdminRequest) -> AdminReply:
        verb = AdminVerb(request.verb)
        if type(uid) is not int or not peer_may(verb, uid):
            return _refused(request, RefusalCode.PEER_REFUSED)
        rule = _RULES[verb]
        if rule.kind is VerbKind.READ:
            return await self._read(request)
        if rule.kind is VerbKind.REDUCING:
            return await self._reduce(uid, request)
        return await self._authority(uid, request)

    async def _read(self, request: AdminRequest) -> AdminReply:
        result = await self._ports.reads.read(request)
        if result is None:
            return _refused(request, RefusalCode.UNAVAILABLE)
        if isinstance(request, AccountSubscribeRequest):
            return AccountUpdate(
                v=1,
                request_id=request.request_id,
                verb="account.update",
                seq=0,
                as_of_utc_ns=result.as_of_utc_ns,
                rows=result.rows,
            )
        return ReadReply(
            v=1,
            request_id=request.request_id,
            verb=request.verb,  # type: ignore[arg-type]  # a READ verb other than subscribe
            as_of_utc_ns=result.as_of_utc_ns,
            rows=result.rows,
        )

    def _deadline(self) -> int:
        return self._ports.mono_ns() + EFFECT_BUDGET_NS

    async def _reduce(self, uid: int, request: AdminRequest) -> AdminReply:
        desk, actor = self._ports.desk, actor_of(uid)
        if desk is None:
            return _refused(request, RefusalCode.UNAVAILABLE)
        if isinstance(request, LiveStopRequest):
            await desk.stop_live(actor=actor, deadline_ns=self._deadline())
        else:
            if self._ports.run_id is None:
                return _refused(request, RefusalCode.UNAVAILABLE)
            run = RunRef(run_id=self._ports.run_id(), actor=actor)
            if isinstance(request, EmergencyStopRequest):
                await desk.emergency_stop(run, deadline_ns=self._deadline())
            elif isinstance(request, EmergencyCloseOutRequest):
                await desk.close_out(run, deadline_ns=self._deadline())
            elif isinstance(request, EmergencyCancelEntriesRequest):
                await desk.cancel_entries(run, deadline_ns=self._deadline())
            else:
                return _refused(request, RefusalCode.BAD_REQUEST)
        return _done(request, audit_id=None, code=None)

    async def _authority(self, uid: int, request: AdminRequest) -> AdminReply:
        if isinstance(request, LimitsSetRequest) and request.key in self._ports.safebox_keys:
            return _refused(request, RefusalCode.EDIT_ON_SAFE_BOX_PAGE)
        if isinstance(request, RiskResumeRequest) and _human_only(request.trip):
            return _refused(request, RefusalCode.EDIT_ON_SAFE_BOX_PAGE)
        if not self._available(request):
            return _refused(request, RefusalCode.UNAVAILABLE)
        actor = actor_of(uid)
        try:
            audit_id = self._ports.audit.append_first(request.verb, _audit_payload(request), actor)
        except Exception:  # noqa: BLE001 - no row, no effect; the answer is a fixed code
            return _refused(request, RefusalCode.AUDIT_FAILED)
        refusal = await self._effect(request, actor)
        if refusal is not None:
            return _refused(request, refusal)
        return _done(request, audit_id=audit_id, code=None)

    def _available(self, request: AdminRequest) -> bool:
        """Pure composition check; a missing producer is neither an effect nor an audit."""
        if isinstance(request, RiskResumeRequest):
            return self._ports.resumer is not None
        if isinstance(request, LimitsSetRequest):
            return self._ports.limits is not None
        if isinstance(request, ReconResolveRequest):
            return self._ports.recon is not None
        return True

    async def _effect(  # noqa: PLR0911 - fixed effect branches plus absent-owner refusals
        self, request: AdminRequest, actor: str
    ) -> RefusalCode | None:
        """The authority effect after its audit row; None when it took effect."""
        if isinstance(request, RiskResumeRequest):
            if self._ports.resumer is None:
                return RefusalCode.UNAVAILABLE
            try:
                await self._ports.resumer.resume_human(
                    request.book, request.trip_id, reason=request.reason
                )
            except ResumeRefusedError:
                return RefusalCode.CONDITION_HOLDS
            return None
        if isinstance(request, LimitsSetRequest):
            if self._ports.limits is None:
                return RefusalCode.UNAVAILABLE
            code = await self._ports.limits.set_limit(request.key, request.value, actor=actor)
            return None if code is None else RefusalCode.REFUSED
        if isinstance(request, ReconResolveRequest):
            if self._ports.recon is None:
                return RefusalCode.UNAVAILABLE
            cleared = self._ports.recon.resolve(request.book, request.venue)
            if cleared is None:
                return RefusalCode.UNAVAILABLE
            return None if cleared else RefusalCode.CONDITION_HOLDS
        return RefusalCode.BAD_REQUEST


def _audit_payload(request: AdminRequest) -> dict[str, object]:
    """What the audit row holds: the verb's own fields, never the peer's text beyond them."""
    payload = request.model_dump(mode="json")
    payload.pop("v", None)
    return payload


def _done(request: AdminRequest, *, audit_id: str | None, code: RiskCode | None) -> DoneReply:
    return DoneReply(
        v=1,
        request_id=request.request_id,
        verb="done",
        of=AdminVerb(request.verb),
        audit_id=audit_id,
        code=code,
    )


def _refused(request: AdminRequest, code: RefusalCode) -> RefusedReply:
    return RefusedReply(v=1, request_id=request.request_id, verb="refused", code=code)


__all__ = [
    "EFFECT_BUDGET_NS",
    "AdminApi",
    "AdminApiError",
    "AdminPorts",
    "AdminReads",
    "AuthorityAudit",
    "LimitsWriter",
    "ReadResult",
    "ReconResolver",
    "RiskResumer",
    "StopDesk",
    "actor_of",
]
