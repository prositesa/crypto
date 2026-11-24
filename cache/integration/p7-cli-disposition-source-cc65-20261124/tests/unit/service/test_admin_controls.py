"""E17 typed effect owners for the Core AdminApi: actual Store runtime, actual AdminApi verbs.

AdminControls only carries the actual owners; AdminApi keeps the peer matrix, the safe-box moves,
audit-first and its effect budget. A desk must void the SAME AuthorityState live.status reads.
"""

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.control.support import FakeAccount, RecordingAudit, RecordingFallback, authority
from tests.unit.control.test_actions import EntryGate, SafeBox, _desk, _live
from trader.admin.api.api import AdminApi, AdminApiError
from trader.risk.inputs import ceiling_bound_limit_keys
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.control.authority import ControlAction
from trader.sys.service.admin_composition import AdminControls, compose_admin
from trader_domain.admin_wire import (
    AdminReply,
    AdminRequest,
    AdminVerb,
    DoneReply,
    EmergencyCancelEntriesRequest,
    EmergencyCloseOutRequest,
    EmergencyStopRequest,
    LimitsSetRequest,
    LiveStopRequest,
    ReconResolveRequest,
    RefusalCode,
    RefusedReply,
    RiskResumeRequest,
)
from trader_domain.clock import ManualClock
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import ResumeRefusedError, TripKind
from trader_domain.venues import VenueId

PORTAL = 1002
REASON = "operator checked the venue"
FREE_KEY = "exec.journal.db_timeout_ms"


@pytest.fixture
def runtime(tmp_path: Path) -> Iterator[ExecutionStoreRuntime]:
    home = tmp_path / "data"
    home.mkdir()
    store = ExecutionStoreRuntime(
        ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        store.open_writer(core_database_settings(home), wait_for_dead_holder=True)
        yield store
    finally:
        store.close()


def sequence(store: ExecutionStoreRuntime) -> int:
    return store.core_writer.call(lambda writer: AuditLog(writer, store.clock).head().sequence)


def handle(api: AdminApi, request: AdminRequest, uid: int = PORTAL) -> AdminReply:
    return asyncio.run(api.handle(uid, request))


def refused(request: AdminRequest, code: RefusalCode) -> RefusedReply:
    return RefusedReply(v=1, request_id=request.request_id, verb="refused", code=code)


def live_stop() -> LiveStopRequest:
    return LiveStopRequest(v=1, request_id="stop", verb="live.stop")


def emergencies() -> tuple[AdminRequest, ...]:
    return (
        EmergencyStopRequest(v=1, request_id="e1", verb="emergency.stop", confirmed=True),
        EmergencyCloseOutRequest(v=1, request_id="e2", verb="emergency.close_all", confirmed=True),
        EmergencyCancelEntriesRequest(
            v=1, request_id="e3", verb="emergency.cancel_entries", confirmed=True
        ),
    )


def resume(trip: TripKind) -> RiskResumeRequest:
    return RiskResumeRequest(
        v=1,
        request_id="resume",
        verb="risk.resume",
        book=RiskBook.PAPER,
        trip_id="trip-1",
        trip=trip,
        reason=REASON,
    )


def limits(key: str) -> LimitsSetRequest:
    return LimitsSetRequest(
        v=1, request_id="limits", verb="limits.set", key=key, value="777", typed=key
    )


def recon() -> ReconResolveRequest:
    return ReconResolveRequest(
        v=1,
        request_id="recon",
        verb="recon.resolve",
        book=RiskBook.LIVE,
        venue=VenueId.BINANCE,
        reason=REASON,
    )


@dataclass
class Resumer:
    refuse: bool = False
    calls: list[tuple[RiskBook, str, str]] = field(default_factory=list)

    async def resume_human(self, book: RiskBook, trip_id: str, *, reason: str) -> object:
        self.calls.append((book, trip_id, reason))
        if self.refuse:
            raise ResumeRefusedError("the condition still holds")
        return None


@dataclass
class Limits:
    calls: list[tuple[str, str, str]] = field(default_factory=list)

    async def set_limit(self, key: str, value: str, *, actor: str) -> RiskCode | None:
        self.calls.append((key, value, actor))
        return None


@dataclass
class Recon:
    answer: bool | None
    calls: list[tuple[RiskBook, VenueId]] = field(default_factory=list)

    def resolve(self, book: RiskBook, venue: VenueId) -> bool | None:
        self.calls.append((book, venue))
        return self.answer


@pytest.mark.parametrize("controls", [None, AdminControls()], ids=["absent", "empty"])
def test_absent_controls_keep_every_effect_verb_unavailable_without_audit(
    runtime: ExecutionStoreRuntime, controls: AdminControls | None
) -> None:
    api = compose_admin(runtime, controls=controls)
    before = sequence(runtime)
    for request in (live_stop(), *emergencies(), resume(TripKind.DRAWDOWN), limits(FREE_KEY)):
        assert handle(api, request) == refused(request, RefusalCode.UNAVAILABLE)
    assert handle(api, recon()) == refused(recon(), RefusalCode.UNAVAILABLE)
    assert sequence(runtime) == before


def test_desk_on_the_same_authority_serves_stop_and_run_verbs(
    runtime: ExecutionStoreRuntime,
) -> None:
    audit = RecordingAudit()
    state = _live(audit, RecordingFallback())
    gate, box = EntryGate(), SafeBox()
    desk = _desk(state, FakeAccount(), gate, box)
    before = sequence(runtime)
    api = compose_admin(runtime, authority=state, controls=AdminControls(desk=desk))
    for request in emergencies():  # no run id is fabricated
        assert handle(api, request) == refused(request, RefusalCode.UNAVAILABLE)
    reply = handle(api, live_stop())
    assert type(reply) is DoneReply
    assert reply.of is AdminVerb.LIVE_STOP
    assert state.live_authorized is False
    assert gate.books == [RiskBook.LIVE]
    assert box.halts == ["STOP_LIVE"]
    runs = AdminControls(desk=desk, run_id=lambda: "run-e17")
    api = compose_admin(runtime, authority=state, controls=runs)
    cancel = emergencies()[2]
    reply = handle(api, cancel)
    assert type(reply) is DoneReply
    assert reply.of is AdminVerb.EMERGENCY_CANCEL_ENTRIES
    rows = [row for row in audit.rows if row[0] == ControlAction.EMERGENCY_CANCEL_ENTRIES.value]
    # The request row carries the kernel-identified peer; the original desk records the
    # procedure's own result row as SYSTEM.
    assert [(row[1]["run_id"], row[1]["phase"], row[2]) for row in rows] == [
        ("run-e17", "requested", "uid-1002"),
        ("run-e17", "finished", "SYSTEM"),
    ]
    # Reducing verbs record through the desk's own AuthorityState, never an audit-first row.
    assert sequence(runtime) == before


def test_desk_on_another_or_no_authority_is_refused_before_any_store_io(
    tmp_path: Path,
) -> None:
    state, other = authority(), authority()
    desk = _desk(state, FakeAccount(), EntryGate(), SafeBox())
    # An unopened runtime: the refusal comes before the Store's own NOT_OPEN refusal.
    unopened = ExecutionStoreRuntime(
        ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        with pytest.raises(AdminApiError, match=r"^ADMIN_DESK_AUTHORITY_MISMATCH$"):
            compose_admin(unopened, controls=AdminControls(desk=desk))
        with pytest.raises(AdminApiError, match=r"^ADMIN_DESK_AUTHORITY_MISMATCH$"):
            compose_admin(unopened, authority=other, controls=AdminControls(desk=desk))
    finally:
        unopened.close()
    assert list(tmp_path.iterdir()) == []


def test_resumer_limits_recon_reach_their_ports_after_audit_first(
    runtime: ExecutionStoreRuntime,
) -> None:
    resumer, writer, resolver = Resumer(), Limits(), Recon(answer=True)
    api = compose_admin(
        runtime, controls=AdminControls(resumer=resumer, limits=writer, recon=resolver)
    )
    before = sequence(runtime)
    # What moved to the safe-box page: no audit row and no port call.
    human = resume(TripKind.USER_STOP)
    assert handle(api, human) == refused(human, RefusalCode.EDIT_ON_SAFE_BOX_PAGE)
    boxed = limits(min(ceiling_bound_limit_keys()))
    assert handle(api, boxed) == refused(boxed, RefusalCode.EDIT_ON_SAFE_BOX_PAGE)
    assert sequence(runtime) == before
    assert (resumer.calls, writer.calls) == ([], [])

    reply = handle(api, resume(TripKind.DRAWDOWN))
    assert type(reply) is DoneReply
    assert reply.audit_id is not None
    assert resumer.calls == [(RiskBook.PAPER, "trip-1", REASON)]
    reply = handle(api, limits(FREE_KEY))
    assert type(reply) is DoneReply
    assert writer.calls == [(FREE_KEY, "777", "uid-1002")]
    assert type(handle(api, recon())) is DoneReply
    assert resolver.calls == [(RiskBook.LIVE, VenueId.BINANCE)]
    assert sequence(runtime) == before + 3

    held = compose_admin(
        runtime,
        controls=AdminControls(resumer=Resumer(refuse=True), recon=Recon(answer=False)),
    )
    assert handle(held, resume(TripKind.DRAWDOWN)) == refused(
        resume(TripKind.DRAWDOWN), RefusalCode.CONDITION_HOLDS
    )
    assert handle(held, recon()) == refused(recon(), RefusalCode.CONDITION_HOLDS)
    unknown = compose_admin(runtime, controls=AdminControls(recon=Recon(answer=None)))
    assert handle(unknown, recon()) == refused(recon(), RefusalCode.UNAVAILABLE)
    # Each authority verb that reached its owner wrote its audit row first.
    assert sequence(runtime) == before + 6


class SyncResumer:
    def resume_human(self, book: RiskBook, trip_id: str, *, reason: str) -> object:
        return (book, trip_id, reason)


class AsyncRecon:
    async def resolve(self, book: RiskBook, venue: VenueId) -> bool | None:
        return (book, venue) is None


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"desk": object()}, "ADMIN_CONTROL_DESK_EXACT_REQUIRED"),
        ({"resumer": SyncResumer()}, "ADMIN_CONTROL_RESUMER_PORT_REQUIRED"),
        ({"resumer": object()}, "ADMIN_CONTROL_RESUMER_PORT_REQUIRED"),
        ({"limits": object()}, "ADMIN_CONTROL_LIMITS_PORT_REQUIRED"),
        ({"recon": AsyncRecon()}, "ADMIN_CONTROL_RECON_PORT_REQUIRED"),
        ({"recon": object()}, "ADMIN_CONTROL_RECON_PORT_REQUIRED"),
        ({"run_id": "run-e17"}, "ADMIN_CONTROL_RUN_ID_CALLABLE_REQUIRED"),
    ],
)
def test_wrong_shapes_are_refused(fields: dict[str, object], code: str) -> None:
    with pytest.raises(AdminApiError, match=rf"^{code}$"):
        AdminControls(**cast("dict[str, Any]", fields))


def test_controls_must_be_exact(runtime: ExecutionStoreRuntime) -> None:
    with pytest.raises(ValueError, match=r"^Admin composition needs exact AdminControls$"):
        compose_admin(runtime, controls=cast("AdminControls", object()))
