"""P5 E17 AdminApi over fake ports: peers first, safe-box-page refusals, audit first, effects."""

import asyncio
from collections.abc import Mapping

import pytest

from tests.unit.service.test_admin_wire import REASON, REQUESTS, _release_rows
from trader.admin.api.api import (
    AdminApi,
    AdminApiError,
    AdminPorts,
    ReadResult,
    actor_of,
)
from trader.execution.emergency import RunRef
from trader.risk.inputs import ceiling_bound_limit_keys
from trader_domain.admin_wire import VERB_RULES as RULES
from trader_domain.admin_wire import (
    AccountSubscribeRequest,
    AccountUpdate,
    AdminReply,
    AdminRequest,
    AdminVerb,
    DoneReply,
    LimitsSetRequest,
    OrdersListRequest,
    ReadReply,
    ReconResolveRequest,
    RefusalCode,
    RefusedReply,
    RiskResumeRequest,
    VerbKind,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import LIMIT_PREFIX
from trader_domain.risk_state import ResumeRefusedError, TripKind, human_only
from trader_domain.venues import VenueId

M1_KEY = LIMIT_PREFIX + "max_leverage"
CORE_KEY = LIMIT_PREFIX + "max_concurrent_entries"


class Ports:
    """Every port of AdminApi, recording the calls in order."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []
        self.read_result: ReadResult | None = ReadResult(7, ((("state", "ACKED"),),))
        self.audit_fails = False
        self.resume_refuses = False
        self.limit_code: RiskCode | None = None
        self.cleared: bool | None = True

    async def read(self, request: AdminRequest) -> ReadResult | None:
        self.calls.append(("read", request.verb))
        return self.read_result

    async def stop_live(self, *, actor: str, deadline_ns: int) -> object:
        self.calls.append(("stop_live", (actor, deadline_ns)))
        return None

    async def emergency_stop(self, run: RunRef, *, deadline_ns: int) -> object:
        self.calls.append(("emergency_stop", (run, deadline_ns)))
        return None

    async def close_out(self, run: RunRef, *, deadline_ns: int) -> object:
        self.calls.append(("close_out", (run, deadline_ns)))
        return None

    async def cancel_entries(self, run: RunRef, *, deadline_ns: int) -> object:
        self.calls.append(("cancel_entries", (run, deadline_ns)))
        return None

    async def resume_human(self, book: RiskBook, trip_id: str, *, reason: str) -> object:
        self.calls.append(("resume", (book, trip_id, reason)))
        if self.resume_refuses:
            raise ResumeRefusedError("the condition holds")
        return None

    async def set_limit(self, key: str, value: str, *, actor: str) -> RiskCode | None:
        self.calls.append(("set_limit", (key, value, actor)))
        return self.limit_code

    def resolve(self, book: RiskBook, venue: VenueId) -> bool | None:
        self.calls.append(("resolve", (book, venue)))
        return self.cleared

    def append_first(self, verb: str, payload: Mapping[str, object], actor: str) -> str:
        self.calls.append(("audit", (verb, dict(payload), actor)))
        if self.audit_fails:
            raise OSError("core.db is not writable")
        return "audit-1"


def api(ports: Ports) -> AdminApi:
    return AdminApi(
        AdminPorts(
            reads=ports,
            desk=ports,
            resumer=ports,
            limits=ports,
            recon=ports,
            audit=ports,
            safebox_keys=ceiling_bound_limit_keys(),
            mono_ns=lambda: 1_000,
            run_id=lambda: "run-1",
        )
    )


def handle(ports: Ports, uid: int, request: AdminRequest) -> AdminReply:
    return asyncio.run(api(ports).handle(uid, request))


@pytest.mark.parametrize("request_", REQUESTS, ids=lambda r: r.verb)
@pytest.mark.parametrize("uid", [1000, 1001, 1004, 65534])
def test_a_peer_outside_the_matrix_is_refused_before_any_port(
    request_: AdminRequest, uid: int
) -> None:
    ports = Ports()
    if request_.verb == "release.schemas":
        ports.read_result = ReadResult(13, _release_rows())
    reply = handle(ports, uid, request_)
    assert reply == RefusedReply(
        v=1, request_id=request_.request_id, verb="refused", code=RefusalCode.PEER_REFUSED
    )
    assert ports.calls == []


@pytest.mark.parametrize("request_", REQUESTS, ids=lambda r: r.verb)
def test_the_deploy_uid_reaches_only_the_two_stops(request_: AdminRequest) -> None:
    ports = Ports()
    reply = handle(ports, 1003, request_)
    if request_.verb in {"live.stop", "emergency.stop"}:
        assert isinstance(reply, DoneReply)
    else:
        assert isinstance(reply, RefusedReply)
        assert reply.code is RefusalCode.PEER_REFUSED
        assert ports.calls == []


def test_reads_answer_rows_or_unavailable() -> None:
    ports = Ports()
    request = OrdersListRequest(
        v=1, request_id="r1", verb="orders.list", book=RiskBook.LIVE, limit=5
    )
    reply = handle(ports, 1002, request)
    assert reply == ReadReply(
        v=1, request_id="r1", verb="orders.list", as_of_utc_ns=7, rows=((("state", "ACKED"),),)
    )
    ports.read_result = None
    assert handle(ports, 0, request) == RefusedReply(
        v=1, request_id="r1", verb="refused", code=RefusalCode.UNAVAILABLE
    )


def test_account_subscribe_is_acknowledged_with_the_snapshot_as_update_zero() -> None:
    reply = handle(
        Ports(), 1002, AccountSubscribeRequest(v=1, request_id="s1", verb="account.subscribe")
    )
    assert isinstance(reply, AccountUpdate)
    assert (reply.seq, reply.as_of_utc_ns) == (0, 7)


def test_the_reducing_verbs_call_the_desk_as_the_kernel_peer() -> None:
    expected = {
        "live.stop": "stop_live",
        "emergency.stop": "emergency_stop",
        "emergency.close_all": "close_out",
        "emergency.cancel_entries": "cancel_entries",
    }
    for request in REQUESTS:
        if RULES[AdminVerb(request.verb)].kind is not VerbKind.REDUCING:
            continue
        ports = Ports()
        reply = handle(ports, 1002, request)
        assert reply == DoneReply(
            v=1,
            request_id=request.request_id,
            verb="done",
            of=AdminVerb(request.verb),
            audit_id=None,
            code=None,
        )
        ((name, argument),) = ports.calls
        assert name == expected[request.verb]
        if name == "stop_live":
            assert argument == ("uid-1002", 1_000 + 5_000_000_000)
        else:
            assert argument == (RunRef(run_id="run-1", actor="uid-1002"), 1_000 + 5_000_000_000)


def test_limits_set_of_a_ceiling_bound_key_points_to_the_safe_box_page() -> None:
    ports = Ports()
    request = LimitsSetRequest(
        v=1, request_id="l1", verb="limits.set", key=M1_KEY, value="3", typed=M1_KEY
    )
    reply = handle(ports, 1002, request)
    assert isinstance(reply, RefusedReply)
    assert reply.code is RefusalCode.EDIT_ON_SAFE_BOX_PAGE
    assert ports.calls == []  # no audit row, no effect


@pytest.mark.parametrize("trip", list(TripKind))
def test_risk_resume_of_a_human_only_trip_points_to_the_safe_box_page(trip: TripKind) -> None:
    ports = Ports()
    request = RiskResumeRequest(
        v=1,
        request_id="q1",
        verb="risk.resume",
        book=RiskBook.LIVE,
        trip_id="T-1",
        trip=trip,
        reason=REASON,
    )
    reply = handle(ports, 0, request)
    if human_only(trip):
        assert isinstance(reply, RefusedReply)
        assert reply.code is RefusalCode.EDIT_ON_SAFE_BOX_PAGE
        assert ports.calls == []
    else:
        assert isinstance(reply, DoneReply)
        assert [name for name, _ in ports.calls] == ["audit", "resume"]


def test_an_authority_verb_writes_its_audit_row_first_and_stops_when_it_cannot() -> None:
    request = ReconResolveRequest(
        v=1,
        request_id="x1",
        verb="recon.resolve",
        book=RiskBook.LIVE,
        venue=VenueId.BYBIT,
        reason=REASON,
    )
    ports = Ports()
    reply = handle(ports, 1002, request)
    assert reply == DoneReply(
        v=1,
        request_id="x1",
        verb="done",
        of=AdminVerb.RECON_RESOLVE,
        audit_id="audit-1",
        code=None,
    )
    assert ports.calls == [
        (
            "audit",
            (
                "recon.resolve",
                {
                    "request_id": "x1",
                    "verb": "recon.resolve",
                    "book": "LIVE",
                    "venue": "BYBIT",
                    "reason": REASON,
                },
                "uid-1002",
            ),
        ),
        ("resolve", (RiskBook.LIVE, VenueId.BYBIT)),
    ]
    failing = Ports()
    failing.audit_fails = True
    reply = handle(failing, 1002, request)
    assert isinstance(reply, RefusedReply)
    assert reply.code is RefusalCode.AUDIT_FAILED
    assert [name for name, _ in failing.calls] == ["audit"]


def test_refused_effects_answer_fixed_codes() -> None:
    resolve = ReconResolveRequest(
        v=1,
        request_id="x1",
        verb="recon.resolve",
        book=RiskBook.LIVE,
        venue=VenueId.OKX,
        reason=REASON,
    )
    ports = Ports()
    ports.cleared = False
    assert handle(ports, 0, resolve).code is RefusalCode.CONDITION_HOLDS  # type: ignore[union-attr]
    ports.cleared = None
    assert handle(ports, 0, resolve).code is RefusalCode.UNAVAILABLE  # type: ignore[union-attr]
    resume = RiskResumeRequest(
        v=1,
        request_id="q1",
        verb="risk.resume",
        book=RiskBook.LIVE,
        trip_id="T-1",
        trip=TripKind.DATA_OUTAGE,
        reason=REASON,
    )
    ports.resume_refuses = True
    assert handle(ports, 0, resume).code is RefusalCode.CONDITION_HOLDS  # type: ignore[union-attr]
    limit = LimitsSetRequest(
        v=1, request_id="l1", verb="limits.set", key=CORE_KEY, value="2", typed=CORE_KEY
    )
    ports.limit_code = RiskCode.LIVE_NOT_AUTHORIZED
    assert handle(ports, 0, limit).code is RefusalCode.REFUSED  # type: ignore[union-attr]
    ports.limit_code = None
    done = handle(ports, 0, limit)
    assert isinstance(done, DoneReply)
    assert ports.calls[-1] == ("set_limit", (CORE_KEY, "2", "uid-0"))


def test_the_ceiling_bound_keys_are_his_and_nothing_else() -> None:
    keys = ceiling_bound_limit_keys()
    assert {
        LIMIT_PREFIX + "max_risk_per_trade_fraction",
        LIMIT_PREFIX + "daily_loss_fraction",
        LIMIT_PREFIX + "max_drawdown_fraction",
        LIMIT_PREFIX + "min_liq_buffer_ratio",
        LIMIT_PREFIX + "max_leverage",
        LIMIT_PREFIX + "max_open_positions",
        LIMIT_PREFIX + "allowed_margin_types",
        LIMIT_PREFIX + "allowed_families",
    } <= keys
    assert all(key.startswith(LIMIT_PREFIX) for key in keys)
    assert CORE_KEY not in keys


def test_admin_api_needs_its_ports() -> None:
    with pytest.raises(AdminApiError):
        AdminApi(object())  # type: ignore[arg-type]
    assert actor_of(1002) == "uid-1002"
