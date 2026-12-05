"""E17 absent owners: actual core.db audit, explicitly DATA effects and peer IDs.

No service/factory, native SO_PEERCRED or live/exchange capability is proved.
The tests also run against the old API to expose the absent-owner causal failure.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_admin_api import CORE_KEY, M1_KEY, Ports
from tests.unit.service.test_admin_wire import REASON, REQUESTS
from tests.unit.service.test_admin_wiring import owner as owner  # noqa: PLC0414 -- Reuse actual Store/WriterThread fixture, no new factory.
from trader.admin.api.api import AdminApi, AdminPorts
from trader.admin.audit.audit import Audit
from trader.risk.inputs import ceiling_bound_limit_keys
from trader.store.writer_thread import WriterThread
from trader.sys.service.admin_wiring import StoreControlAudit
from trader_domain.admin_wire import (
    AdminRequest,
    DoneReply,
    LimitsSetRequest,
    RefusalCode,
    RefusedReply,
    RiskResumeRequest,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import TripKind

if TYPE_CHECKING:
    from trader.admin.audit.audit import AuditHead
    from trader_domain.risk_codes import RiskCode
    from trader_domain.venues import VenueId

_EFFECTS = [
    "live.stop",
    "emergency.stop",
    "emergency.close_all",
    "emergency.cancel_entries",
    "risk.resume",
    "limits.set",
    "recon.resolve",
]
_OWNER = {
    **dict.fromkeys(_EFFECTS[:4], "desk"),
    "risk.resume": "resumer",
    "limits.set": "limits",
    "recon.resolve": "recon",
}


def request_for(verb: str) -> AdminRequest:
    result = next(item for item in REQUESTS if item.verb == verb)
    if isinstance(result, LimitsSetRequest):
        return result.model_copy(update={"key": CORE_KEY, "typed": CORE_KEY})
    return result


def snapshot(owner: WriterThread) -> tuple[AuditHead, object]:
    return owner.call(
        lambda writer: (Audit(writer, owner.clock).verify(), writer.query("SELECT total_changes()"))
    )


class ObservedEffects(Ports):
    """DATA effects sample the real committed audit head at effect entry."""

    def __init__(self, owner: WriterThread) -> None:
        super().__init__()
        self.owner = owner
        self.observed: list[int] = []

    async def resume_human(self, book: RiskBook, trip_id: str, *, reason: str) -> object:
        self.observed.append(snapshot(self.owner)[0].sequence)
        return await super().resume_human(book, trip_id, reason=reason)

    async def set_limit(self, key: str, value: str, *, actor: str) -> RiskCode | None:
        self.observed.append(snapshot(self.owner)[0].sequence)
        return await super().set_limit(key, value, actor=actor)

    def resolve(self, book: RiskBook, venue: VenueId) -> bool | None:
        self.observed.append(snapshot(self.owner)[0].sequence)
        return super().resolve(book, venue)


class Inputs:
    def __init__(self, owner: WriterThread) -> None:
        self.effects = ObservedEffects(owner)
        self.sources: list[str] = []
        self.ports = AdminPorts(
            reads=self.effects,
            desk=self.effects,
            resumer=self.effects,
            limits=self.effects,
            recon=self.effects,
            audit=StoreControlAudit(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            safebox_keys=ceiling_bound_limit_keys(),
            mono_ns=self.mono_ns,
            run_id=self.run_id,
        )

    def mono_ns(self) -> int:
        self.sources.append("clock")
        return 1_000

    def run_id(self) -> str:
        self.sources.append("run_id")
        return "DATA-run"

    def handle(
        self, request_: AdminRequest, *, uid: int = 1002, absent: str | None = None
    ) -> object:
        ports = replace(
            self.ports,
            desk=None if absent == "desk" else self.ports.desk,
            resumer=None if absent == "resumer" else self.ports.resumer,
            limits=None if absent == "limits" else self.ports.limits,
            recon=None if absent == "recon" else self.ports.recon,
            run_id=None if absent == "run_id" else self.ports.run_id,
        )
        return asyncio.run(AdminApi(ports).handle(uid, request_))


@pytest.mark.parametrize(
    "verb",
    [
        "live.stop",
        "emergency.stop",
        "emergency.close_all",
        "emergency.cancel_entries",
        "risk.resume",
        "limits.set",
        "recon.resolve",
    ],
)
def test_every_absent_effect_owner_refuses_before_audit_effect_or_run_identity(
    owner: WriterThread,
    verb: str,
) -> None:
    inputs = Inputs(owner)
    before = snapshot(owner)
    item = request_for(verb)
    reply = inputs.handle(item, absent=_OWNER[verb])
    assert reply == RefusedReply(
        v=1, request_id=item.request_id, verb="refused", code=RefusalCode.UNAVAILABLE
    )
    assert inputs.effects.calls == []
    assert inputs.sources == []
    assert snapshot(owner) == before


@pytest.mark.parametrize(
    "verb", ["emergency.stop", "emergency.close_all", "emergency.cancel_entries"]
)
def test_missing_run_identity_refuses_even_when_real_desk_port_is_present(
    owner: WriterThread,
    verb: str,
) -> None:
    inputs = Inputs(owner)
    before = snapshot(owner)
    reply = inputs.handle(request_for(verb), absent="run_id")
    assert isinstance(reply, RefusedReply)
    assert reply.code is RefusalCode.UNAVAILABLE
    assert inputs.effects.calls == []
    assert inputs.sources == []
    assert snapshot(owner) == before


def test_stop_live_needs_neither_run_identity_nor_a_writable_audit(owner: WriterThread) -> None:
    inputs = Inputs(owner)
    before = snapshot(owner)[0]
    owner.close()
    reply = inputs.handle(request_for("live.stop"), absent="run_id")
    assert isinstance(reply, DoneReply)
    assert reply.audit_id is None
    assert inputs.effects.calls == [("stop_live", ("uid-1002", 5_000_001_000))]
    assert inputs.sources == ["clock"]
    reopened = WriterThread(owner.settings, owner.clock)
    try:
        assert snapshot(reopened)[0] == before
    finally:
        reopened.close()


@pytest.mark.parametrize(
    "verb",
    [
        "live.stop",
        "emergency.stop",
        "emergency.close_all",
        "emergency.cancel_entries",
        "risk.resume",
        "limits.set",
        "recon.resolve",
    ],
)
@pytest.mark.parametrize("uid", [1000, 65534, True])
def test_forbidden_peer_precedes_absent_owner_and_all_store_effects(
    owner: WriterThread,
    verb: str,
    uid: int,
) -> None:
    inputs = Inputs(owner)
    before = snapshot(owner)
    reply = inputs.handle(request_for(verb), uid=uid, absent=_OWNER[verb])
    assert isinstance(reply, RefusedReply)
    assert reply.code is RefusalCode.PEER_REFUSED
    assert inputs.effects.calls == []
    assert inputs.sources == []
    assert snapshot(owner) == before


@pytest.mark.parametrize("kind", ["limit", "risk"])
@pytest.mark.parametrize("uid", [0, 1002])
def test_human_safe_box_page_precedes_unavailable_without_audit(
    owner: WriterThread,
    kind: str,
    uid: int,
) -> None:
    inputs = Inputs(owner)
    before = snapshot(owner)
    if kind == "limit":
        item: AdminRequest = LimitsSetRequest(
            v=1, request_id="human", verb="limits.set", key=M1_KEY, value="3", typed=M1_KEY
        )
    else:
        item = RiskResumeRequest(
            v=1,
            request_id="human",
            verb="risk.resume",
            book=RiskBook.LIVE,
            trip_id="DATA-trip",
            trip=TripKind.USER_STOP,
            reason=REASON,
        )
    reply = inputs.handle(item, uid=uid, absent="limits" if kind == "limit" else "resumer")
    assert isinstance(reply, RefusedReply)
    assert reply.code is RefusalCode.EDIT_ON_SAFE_BOX_PAGE
    assert inputs.effects.calls == []
    assert snapshot(owner) == before


@pytest.mark.parametrize("verb", ["risk.resume", "limits.set", "recon.resolve"])
def test_bound_authority_commits_actual_audit_before_effect(
    owner: WriterThread,
    verb: str,
) -> None:
    inputs = Inputs(owner)
    before = snapshot(owner)[0]
    reply = inputs.handle(request_for(verb))
    assert isinstance(reply, DoneReply)
    assert reply.audit_id == f"core.db:{before.sequence + 1}"
    assert inputs.effects.observed == [before.sequence + 1]
    assert snapshot(owner)[0].sequence == before.sequence + 1
    assert len(inputs.effects.calls) == 1
    assert inputs.sources == []


@pytest.mark.parametrize("verb", ["risk.resume", "limits.set", "recon.resolve"])
def test_bound_owner_still_requires_real_audit_success(owner: WriterThread, verb: str) -> None:
    inputs = Inputs(owner)
    before = snapshot(owner)[0]
    owner.close()
    reply = inputs.handle(request_for(verb))
    assert isinstance(reply, RefusedReply)
    assert reply.code is RefusalCode.AUDIT_FAILED
    assert inputs.effects.calls == []
    reopened = WriterThread(owner.settings, owner.clock)
    try:
        assert snapshot(reopened)[0] == before
    finally:
        reopened.close()
