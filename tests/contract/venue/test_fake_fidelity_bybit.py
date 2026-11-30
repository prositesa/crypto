"""MV11 FakeBybit read-side and MV16 write-side fidelity rows. Every row cites a DOC section, a
LIVE capture or a named SWITCH (an UNVERIFIED behaviour with its default); none presents a switch
as a vendor fact.

The meta-mutation tests (FB-05, FB-06, FB-07 of PLAN MV11; FB-01, FB-02, FB-03, FB-04 of PLAN MV16;
plus the FB-M rows of this file) patch the model and prove that the cited row then FAILS. The
product's own Bybit read clients, its MV17 trade face (through the REAL SafeBox allow-list builder
and SI4 signer) and its MV19 private-stream decoder are driven against the model where a row says
"real": they are never imported by the model itself.
"""

import asyncio
import json
import re
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Final, cast

import pytest

from tests.contract.venue.bybit_server import ORIGIN, BybitTransport
from tests.contract.venue.bybit_venue import (
    ACCOUNT_INFO,
    CANCEL,
    CREATE,
    EXECUTIONS,
    HISTORY,
    INSTRUMENTS,
    KLINE,
    ORDERBOOK,
    POSITIONS,
    QUERY_API,
    REALTIME,
    SET_LEVERAGE,
    SYSTEM_STATUS,
    TICKERS,
    TIME,
    TRADING_STOP,
    WALLET,
    FakeBybit,
    Order,
    PrivateStream,
    PublicStream,
    bybit_world,
    iso_ms,
    synthetic_key,
    with_settings,
)
from tests.contract.venue.bybit_wire_facts import (
    CAPTURE_TIME_MS,
    DAY_MS,
    DOC_ACCOUNT,
    DOC_APIKEY,
    DOC_CANCEL,
    DOC_CREATE,
    DOC_CREATE_ASYNC,
    DOC_CREATE_CONDITIONAL,
    DOC_CREATE_LINK,
    DOC_CREATE_MARKET,
    DOC_CREATE_POST_ONLY,
    DOC_CREATE_REDUCE,
    DOC_CREATE_TPSL,
    DOC_ENUM,
    DOC_ERROR,
    DOC_ERROR_HTTP,
    DOC_ERROR_WS_OE,
    DOC_EXECUTION,
    DOC_FAQ,
    DOC_GUIDE,
    DOC_LEVERAGE,
    DOC_MARKET,
    DOC_OPEN_ONLY,
    DOC_OPEN_ORDER,
    DOC_OPEN_ORDER_PRIORITY,
    DOC_ORDER_HISTORY,
    DOC_ORDER_RETENTION,
    DOC_POSITION,
    DOC_POSITION_FIELDS,
    DOC_RATE_API,
    DOC_RATE_IP,
    DOC_SYSTEM,
    DOC_TRADING_STOP,
    DOC_WALLET,
    DOC_WS,
    DOC_WS_EXECUTION,
    DOC_WS_ORDER,
    DOC_WS_POSITION,
    DOC_WS_PRIVATE,
    DOC_WS_WALLET,
    EPOCH_TEXT,
    FUTURE_TOLERANCE_MS,
    KEY_VALIDITY_MS,
    LIVE,
    NS_PER_MS,
    NS_PER_S,
    PERMISSION_GROUPS,
    PLAN_MV11,
    PLAN_MV16,
    PRIVATE_PATH,
    PRIVATE_TOPICS,
    SYNTHETIC_API,
    SYNTHETIC_SECRET,
    BybitRequest,
    BybitSwitches,
    captured_body,
    captured_frames,
    captured_result,
    private_auth,
    public_get,
    query_text,
    signed_get,
    signed_post,
)
from tests.contract.venue.faults import Fault, FaultKind, WireFaultError
from tests.contract.venue.fidelity_matrix import FidelityCase
from tests.contract.venue.wire_facts import WireReply
from trader.adapters.base.face_context import RegistryInput
from trader.adapters.base.gate_face import PriceBand
from trader.adapters.base.gate_read import ReadRequest
from trader.adapters.base.user_stream import DecodedKind
from trader.adapters.bybit.client import BybitReadClient
from trader.adapters.bybit.endpoints import OpenInterestInterval
from trader.adapters.bybit.key_reads import BybitKeyReads
from trader.adapters.bybit.market_client import BybitMarketClient
from trader.adapters.bybit.recon_reads import BybitReconReads
from trader.adapters.bybit.settings import BybitReadSettings
from trader.adapters.bybit.stream_codec import BybitBookEvent, BybitTickerEvent, BybitTickerMerger
from trader.adapters.bybit.stream_codec import decode_frame as decode_bybit_frame
from trader.adapters.bybit.trade_endpoints import WRITE_TABLE
from trader.adapters.bybit.trade_face import BybitTradeFace
from trader.adapters.bybit.user_stream import BybitUserStream
from trader.adapters.bybit.user_stream import decode_bybit_frame as decode_user_frame
from trader_domain.candles import Timeframe
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import AlgoStatus, OrderStatus
from trader_domain.exec_ids import ClientIdRole
from trader_domain.guard_wire import (
    GateEnvelope,
    GateOutcome,
    GateOutcomeKind,
    SentAnswer,
    WriteRequest,
)
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.stream_seam import DialectReply, DialectReplyKind
from trader_domain.user_events import AccountEvent, OrderEvent
from trader_domain.venue_keys import KeyVerdict
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    CancelRequest,
    OrderRequest,
    OrderStore,
    OrderType,
    SettingRequest,
    Tif,
    VenueAlgo,
    VenueOrder,
    VenueResult,
    VenueScope,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Mapping

DEADLINE: Final = 10**15
WALLET_PAIRS: Final = (("accountType", "UNIFIED"), ("coin", "USDT"))
SWITCH: Final = "SWITCH "
INJECT: Final = "E6 fault injection (FakeBinance names, faults.py) mapped to "


def rows(citation: str, *values: tuple[str, str, int]) -> tuple[FidelityCase, ...]:
    return tuple(
        FidelityCase(label, value, expected, citation) for label, value, expected in values
    )


def cid(case: FidelityCase) -> str:
    return case.label + " [" + case.citation + "]"


def obj(value: object) -> dict[str, object]:
    assert isinstance(value, dict)
    return value


def lst(value: object) -> list[object]:
    assert isinstance(value, list)
    return value


def body(reply: WireReply) -> dict[str, object]:
    return obj(json.loads(reply.body))


def ret(reply: WireReply) -> int:
    code = body(reply)["retCode"]
    assert type(code) is int
    return code


def result(reply: WireReply) -> dict[str, object]:
    assert ret(reply) == 0, reply.body[:200]
    return obj(body(reply)["result"])


def header(reply: WireReply, name: str) -> str | None:
    return next((v for k, v in reply.headers if k.lower() == name.lower()), None)


def signed(venue: FakeBybit, path: str, pairs: tuple[tuple[str, str], ...] = ()) -> BybitRequest:
    return signed_get(path, pairs, timestamp_ms=venue.server_ms())


def query(venue: FakeBybit, path: str, pairs: tuple[tuple[str, str], ...] = ()) -> WireReply:
    return venue.handle(signed(venue, path, pairs))


def pairs_of(text: str) -> tuple[tuple[str, str], ...]:
    return tuple((part.split("=", 1)[0], part.split("=", 1)[1]) for part in text.split("&") if part)


def market(venue: FakeBybit) -> BybitMarketClient:
    settings = BybitReadSettings(rest_origin=ORIGIN)
    client = BybitReadClient(
        settings=settings,
        transport=BybitTransport(venue),
        budget=settings.request_budget(venue.clock),
    )
    return BybitMarketClient(client, clock=venue.clock)


class FakeGate:
    """A test gate.read: the REAL SafeBox read builder and SI4 signer, answered by FakeBybit."""

    def __init__(self, venue: FakeBybit, secret: bytes = SYNTHETIC_SECRET) -> None:
        self.venue, self.secret = venue, secret
        self.calls: list[BybitRequest] = []

    async def read(self, request: ReadRequest, *, deadline_ns: int) -> GateOutcome:
        assert deadline_ns > 0
        from trader_safebox.sign import bybit as safebox_bybit  # noqa: PLC0415 - Linux-only vault
        from trader_safebox.vault.keys import HmacSigningKey  # noqa: PLC0415
        from trader_safebox.vault.secret import Secret  # noqa: PLC0415
        from trader_safebox.venues import build_read  # noqa: PLC0415
        from trader_safebox.wire import Venue  # noqa: PLC0415

        canonical = build_read(
            Venue(request.venue.value), request.segment, request.target, request.params
        )
        stamp = self.venue.server_ms()
        key = HmacSigningKey(Secret(self.secret), SYNTHETIC_API, None)
        sent = safebox_bybit.sign(canonical, key, timestamp_ms=stamp, recv_window_ms=5000)
        raw = BybitRequest(sent.method, sent.path, sent.query, sent.body, sent.headers)
        self.calls.append(raw)
        reply = self.venue.handle(raw)
        return GateOutcome(
            request_id=request.request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(
                status=reply.status, rate_headers={}, body=reply.body.decode("utf-8"), sign_ts=stamp
            ),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )


def recon(venue: FakeBybit) -> BybitReconReads:
    scope = VenueScope(
        book=RiskBook.LIVE, venue_id=VenueId.BYBIT, segment=ContractVenue.BYBIT_LINEAR
    )
    return BybitReconReads(scope, FakeGate(venue))


# =============================================================================================
# Signing and the recv-window rule (DOC v5/guide)
# =============================================================================================

WINDOW: Final = rows(
    DOC_GUIDE + ": server_time - recv_window <= timestamp < server_time + 1000",
    ("now", "0:5000", 0),
    ("past-edge", "-5000:5000", 0),
    ("past-over", "-5001:5000", 10002),
    ("future-999", "999:5000", 0),
    ("future-1000", "1000:5000", 10002),
    ("future-5000", "5000:5000", 10002),
    ("short-window-edge", "-3000:3000", 0),
    ("short-window-over", "-3001:3000", 10002),
    ("long-window-edge", "-20000:20000", 0),
    ("default-window-edge", "-5000:", 0),
    ("default-window-over", "-5001:", 10002),
)


@pytest.mark.parametrize("case", WINDOW, ids=cid)
def test_recv_window_rule(case: FidelityCase) -> None:
    venue, _ = bybit_world()
    offset, window = case.value.split(":")
    request = signed_get(
        QUERY_API, (), timestamp_ms=venue.server_ms() + int(offset), window=window or None
    )
    reply = venue.handle(request)
    assert reply.status == 200
    assert ret(reply) == case.expected


AUTH: Final = rows(
    DOC_GUIDE + "; codes " + DOC_ERROR,
    ("valid", "valid", 0),
    ("wrong-secret", "wrong_secret", 10004),
    ("query-reordered-after-signing", "reordered", 10004),
    ("window-header-changed", "window_changed", 10004),
    ("upper-case-hex", "upper_hex", 10004),
    ("unknown-key", "unknown_key", 10003),
    ("ip-not-bound-to-caller", "ips:203.0.113.7", 10010),
    ("ip-bound-to-caller", "ips:127.0.0.1", 0),
) + rows(
    DOC_FAQ + "; 33004 " + DOC_ERROR,
    ("day-89-valid", "age_ms:" + str(KEY_VALIDITY_MS - 10 * DAY_MS - 1), 0),
    ("day-90-expired", "age_ms:" + str(KEY_VALIDITY_MS - 10 * DAY_MS + 1), 33004),
)


@pytest.mark.parametrize("case", AUTH, ids=cid)
def test_signature_and_key_rules(case: FidelityCase) -> None:
    kind, _, detail = case.value.partition(":")
    ips = (detail,) if kind == "ips" else ("*",)
    venue, clock = bybit_world(settings=with_settings(key=synthetic_key(ips=ips)))
    if kind == "age_ms":
        clock.advance_ns(int(detail) * NS_PER_MS)
    stamp = venue.server_ms()
    request = signed_get(WALLET, WALLET_PAIRS, timestamp_ms=stamp)
    if kind == "wrong_secret":
        request = signed_get(WALLET, WALLET_PAIRS, timestamp_ms=stamp, secret=b"SYNTHETIC_WRONG")
    elif kind == "reordered":
        request = replace(request, query=query_text(tuple(reversed(WALLET_PAIRS))))
    elif kind == "window_changed":
        request = signed_get(
            WALLET, WALLET_PAIRS, timestamp_ms=stamp, window="6000", payload_window="5000"
        )
    elif kind == "upper_hex":
        changed = tuple((k, v.upper() if k == "X-BAPI-SIGN" else v) for k, v in request.headers)
        request = replace(request, headers=changed)
    elif kind == "unknown_key":
        request = signed_get(WALLET, WALLET_PAIRS, timestamp_ms=stamp, api_key="SYNTHETIC_OTHER")
    reply = venue.handle(request)
    assert reply.status == 200
    assert ret(reply) == case.expected
    assert not venue.log[-1].executed


AUTH_HEADERS: Final = rows(
    DOC_ERROR_HTTP + " 401: authentication params must be in the header (empty body SYNTHETIC)",
    ("no-api-key", "X-BAPI-API-KEY", 401),
    ("no-sign", "X-BAPI-SIGN", 401),
    ("no-timestamp", "X-BAPI-TIMESTAMP", 401),
)


@pytest.mark.parametrize("case", AUTH_HEADERS, ids=cid)
def test_missing_auth_header_is_401(case: FidelityCase) -> None:
    venue, _ = bybit_world()
    request = signed(venue, QUERY_API)
    request = replace(request, headers=tuple(h for h in request.headers if h[0] != case.value))
    reply = venue.handle(request)
    assert reply.status == case.expected
    assert reply.body == b""


AUTH_SWITCHES: Final = (
    rows(
        SWITCH + "SIGN_TYPE_IGNORED_FOR_HMAC (default True; SI4 and pybit always send 2)",
        ("sign-type-2-default", "sign_type:True", 0),
        ("sign-type-2-refused", "sign_type:False", 10004),
    )
    + rows(
        SWITCH + "ABSENT_WINDOW_IN_PAYLOAD (default EMPTY; window itself 5000 DOC)",
        ("absent-window-empty", "EMPTY:", 0),
        ("absent-window-5000", "DEFAULT_5000:5000", 0),
        ("absent-window-mismatch", "EMPTY:5000", 10004),
    )
    + rows(
        SWITCH + "ERROR_HTTP_STATUS (default 200; LIVE shows only 10001 on HTTP 200)",
        ("error-on-200", "status:200", 200),
        ("error-on-401", "status:401", 401),
    )
)


@pytest.mark.parametrize("case", AUTH_SWITCHES, ids=cid)
def test_auth_switches(case: FidelityCase) -> None:
    name, _, detail = case.value.partition(":")
    if name == "sign_type":
        venue, _ = bybit_world(switches=BybitSwitches(sign_type_ignored_for_hmac=detail == "True"))
        reply = venue.handle(
            signed_get(QUERY_API, (), timestamp_ms=venue.server_ms(), sign_type="2")
        )
        assert ret(reply) == case.expected
    elif name in {"EMPTY", "DEFAULT_5000"}:
        switches = BybitSwitches(
            absent_window_in_payload="EMPTY" if name == "EMPTY" else "DEFAULT_5000"
        )
        venue, _ = bybit_world(switches=switches)
        request = signed_get(
            QUERY_API, (), timestamp_ms=venue.server_ms(), window=None, payload_window=detail
        )
        assert ret(venue.handle(request)) == case.expected
    else:
        venue, _ = bybit_world(switches=BybitSwitches(error_http_status=int(detail)))
        request = signed_get(QUERY_API, (), timestamp_ms=venue.server_ms(), secret=b"SYNTHETIC_X")
        reply = venue.handle(request)
        assert (reply.status, ret(reply)) == (case.expected, 10004)


SAFEBOX: Final = rows(
    DOC_GUIDE + " via the REAL SafeBox build_read + SI4 signer (trader_safebox.sign.bybit)",
    ("query-api", "BY-R-QUERY-API", 0),
    ("account-info", "/v5/account/info", 0),
    ("wallet", "/v5/account/wallet-balance?accountType=UNIFIED&coin=USDT", 0),
    ("positions", "/v5/position/list?category=linear&settleCoin=USDT", 0),
    ("open-stops", "/v5/order/realtime?category=linear&orderFilter=StopOrder&settleCoin=USDT", 0),
    ("wrong-secret", "BY-R-QUERY-API!", 10004),
)


@pytest.mark.parametrize("case", SAFEBOX, ids=cid)
def test_real_safebox_signer_is_accepted(case: FidelityCase) -> None:
    venue, _ = bybit_world()
    target, _, text = case.value.rstrip("!").partition("?")
    gate = FakeGate(venue, b"SYNTHETIC_WRONG" if case.value.endswith("!") else SYNTHETIC_SECRET)
    request = ReadRequest("rd.BYBIT.1", VenueId.BYBIT, "BYBIT_LINEAR", target, dict(pairs_of(text)))
    outcome = asyncio.run(gate.read(request, deadline_ns=DEADLINE))
    assert outcome.sent is not None
    assert json.loads(outcome.sent.body)["retCode"] == case.expected
    assert gate.calls[-1].header("X-BAPI-SIGN-TYPE") == "2"


# =============================================================================================
# Rate limits (DOC v5/rate-limit)
# =============================================================================================

IP_LIMIT: Final = rows(
    DOC_RATE_IP + ": 600 requests per 5 s; 403 access too frequent; wait at least 10 minutes",
    ("600th-passes", "599:0:public", 200),
    ("601st-is-403", "600:0:public", 403),
    ("signed-shares-the-pool", "600:0:signed", 403),
    ("window-not-slid-at-4.999s", "600:4999:public", 403),
    ("window-slid-at-5s", "600:5000:public", 200),
    ("ban-holds-at-9m59.999s", "601:599999:public", 403),
    ("ban-holds-for-signed", "601:300000:signed", 403),
    ("ban-lifted-at-10m", "601:600000:public", 200),
)


@pytest.mark.parametrize("case", IP_LIMIT, ids=cid)
def test_ip_pool_and_ban(case: FidelityCase) -> None:
    venue, clock = bybit_world()
    count, advance, kind = case.value.split(":")
    for _ in range(int(count)):
        venue.handle(public_get(TIME))
    clock.advance_ns(int(advance) * NS_PER_MS)
    probe = signed(venue, QUERY_API) if kind == "signed" else public_get(TIME)
    reply = venue.handle(probe)
    assert reply.status == case.expected
    if case.expected == 403:
        assert reply.body == b""
        assert venue.log[-1].phase in {"READ", "BANNED"}


IP_SWITCH: Final = rows(
    SWITCH + "IP_WINDOW (default SLIDING; DOC says a 5-second window)",
    ("sliding-refuses-across-the-boundary", "SLIDING", 403),
    ("fixed-resets-at-the-boundary", "FIXED", 200),
)


@pytest.mark.parametrize("case", IP_SWITCH, ids=cid)
def test_ip_window_switch(case: FidelityCase) -> None:
    switches = BybitSwitches(ip_window="SLIDING" if case.value == "SLIDING" else "FIXED")
    venue, clock = bybit_world(switches=switches)
    clock.advance_ns(4_900 * NS_PER_MS)  # synthetic monotonic origin 1000 s: bucket end at 1005 s
    for _ in range(600):
        venue.handle(public_get(TIME))
    clock.advance_ns(200 * NS_PER_MS)
    assert venue.handle(public_get(TIME)).status == case.expected


UID_LIMIT: Final = rows(
    DOC_RATE_API + "; 10006 Too many visits (query-api 10/s as the table reads)",
    ("first-headers", "1", 0),
    ("tenth-status-0", "10", 0),
    ("eleventh-10006", "11", 10006),
    ("next-second-passes", "11:1000", 0),
    ("per-endpoint-counter", "10:wallet", 0),
) + rows(
    LIVE + "README fact 9: no X-Bapi-Limit headers on the public answers",
    ("public-no-limit-headers", "public", 0),
)


@pytest.mark.parametrize("case", UID_LIMIT, ids=cid)
def test_uid_limit_headers_and_10006(case: FidelityCase) -> None:
    venue, clock = bybit_world()
    start_ms = venue.server_ms()
    if case.value == "public":
        reply = venue.handle(public_get(TIME))
        assert ret(reply) == 0
        assert header(reply, "X-Bapi-Limit") is None
        return
    count, _, tail = case.value.partition(":")
    calls = int(count)
    replies = [query(venue, QUERY_API) for _ in range(calls if tail != "1000" else 10)]
    if tail == "1000":
        clock.advance_ns(NS_PER_S)
        replies.append(query(venue, QUERY_API))
    if tail == "wallet":
        replies.append(query(venue, WALLET, WALLET_PAIRS))
    last = replies[-1]
    assert ret(last) == case.expected
    limit = "50" if tail == "wallet" else "10"
    assert header(last, "X-Bapi-Limit") == limit
    if case.value == "1":
        assert header(last, "X-Bapi-Limit-Status") == "9"
        assert header(last, "X-Bapi-Limit-Reset-Timestamp") == header(last, "Timenow")
    elif case.value == "10":
        assert header(last, "X-Bapi-Limit-Status") == "0"
    elif case.value == "11":
        assert header(last, "X-Bapi-Limit-Status") == "0"
        assert header(last, "X-Bapi-Limit-Reset-Timestamp") == str(start_ms + 1000)
    elif tail == "wallet":
        assert header(last, "X-Bapi-Limit-Status") == "49"


# =============================================================================================
# The key: /v5/user/query-api (DOC user/apikey-info; DOC faq)
# =============================================================================================

QUERY_API_ROWS: Final = (
    rows(
        DOC_APIKEY,
        ("doc-field-names", "fields", 0),
        ("doc-permission-groups", "groups", 0),
        ("unbound-key-expiredAt-format", "format", 0),
        ("bound-key-doc-example-form", "bound", 0),
    )
    + rows(
        DOC_FAQ + "; " + DOC_APIKEY + " deadlineDay",
        ("unbound-key-90-days", "unbound", 0),
        ("deadline-day-counts-down", "countdown", 0),
        ("expired-key-is-refused", "expired", 33004),
        ("expired-key-data-read-refused", "expired_wallet", 33004),
        ("key-expire-fault", "fault", 33004),
    )
    + rows(
        DOC_APIKEY + " read by the REAL key_reads.key_facts and judge_bybit (MV9/MV2)",
        ("real-key-verdict", "real", 0),
    )
    + rows(
        SWITCH + "QUERY_API_AFTER_FLIP (default True); 10005 " + DOC_ERROR,
        ("flip-visible-in-query-api", "flip:True", 0),
        ("flip-refuses-query-api", "flip:False", 10005),
        ("flip-refuses-data-reads", "flip_wallet:True", 10005),
    )
)


@pytest.mark.parametrize("case", QUERY_API_ROWS, ids=cid)
def test_query_api_shape_and_expiry(case: FidelityCase) -> None:
    kind, _, detail = case.value.partition(":")
    switches = BybitSwitches(query_api_after_flip=detail != "False")
    ips = ("127.0.0.1",) if kind == "bound" else ("*",)
    venue, clock = bybit_world(
        switches=switches, settings=with_settings(key=synthetic_key(ips=ips))
    )
    if kind in {"expired", "expired_wallet"}:
        clock.advance_ns((KEY_VALIDITY_MS - 10 * DAY_MS + 1) * NS_PER_MS)
    if kind == "countdown":
        clock.advance_ns(30 * DAY_MS * NS_PER_MS)
    if kind == "fault":
        venue.faults.append(Fault(FaultKind.KEY_EXPIRE))
    if kind.startswith("flip"):
        venue.faults.append(Fault(FaultKind.PERMISSION_FLIP))
    if kind == "real":
        check_real_key_verdict(venue)
        return
    path, pairs = (WALLET, WALLET_PAIRS) if kind.endswith("_wallet") else (QUERY_API, ())
    reply = query(venue, path, pairs)
    assert ret(reply) == case.expected
    if not case.expected:
        check_key_shape(kind, result(reply))


def check_real_key_verdict(venue: FakeBybit) -> None:
    keys = BybitKeyReads(FakeGate(venue))
    outcome, verdict = asyncio.run(
        keys.key_permissions(as_of_ms=venue.server_ms(), deadline_ns=DEADLINE)
    )
    assert outcome.outcome_class is OutcomeClass.ACCEPTED
    assert verdict is not None
    assert (verdict.trade, verdict.withdraw, verdict.transfer, verdict.ip_bound) == (
        True,
        False,
        False,
        False,
    )
    # expiredAt is a DOC datetime of whole seconds: the read expiry is the second of the truth.
    expiry_ms = CAPTURE_TIME_MS - 10 * DAY_MS + KEY_VALIDITY_MS
    assert verdict.expires_at_ms == expiry_ms // 1000 * 1000
    assert verdict.verdict is KeyVerdict.WARN


DOC_KEY_FIELDS: Final = frozenset(
    {
        "id",
        "note",
        "apiKey",
        "readOnly",
        "secret",
        "permissions",
        "ips",
        "type",
        "deadlineDay",
        "expiredAt",
        "createdAt",
        "unified",
        "uta",
        "userID",
        "isMaster",
        "rsaPublicKey",
        "kycRegion",
    }
)
ISO_SECONDS: Final = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


def check_key_shape(kind: str, found: dict[str, object]) -> None:
    groups = obj(found["permissions"])
    expected_expiry = iso_ms(CAPTURE_TIME_MS - 10 * DAY_MS + KEY_VALIDITY_MS)
    checks: dict[str, tuple[object, object]] = {
        "fields": (
            (set(found) >= DOC_KEY_FIELDS, found["secret"], found["uta"], found["readOnly"]),
            (True, "", 1, 0),
        ),
        "groups": (
            (tuple(groups), groups["ContractTrade"], groups["Wallet"]),
            (PERMISSION_GROUPS, ["Order", "Position"], []),
        ),
        "format": (
            (
                ISO_SECONDS.fullmatch(str(found["expiredAt"])) is not None,
                ISO_SECONDS.fullmatch(str(found["createdAt"])) is not None,
            ),
            (True, True),
        ),
        "bound": (
            (found["deadlineDay"], found["expiredAt"], found["ips"]),
            (-2, EPOCH_TEXT, ["127.0.0.1"]),
        ),
        "unbound": ((found["expiredAt"], found["deadlineDay"]), (expected_expiry, 80)),
        "countdown": (found["deadlineDay"], 50),
        "flip": ({key: value for key, value in groups.items() if value != []}, {}),
    }
    actual, expected = checks[kind]
    assert actual == expected
    assert all(isinstance(value, list) for value in groups.values())


# =============================================================================================
# UTA wallet, account info and positions (DOC account/*, position)
# =============================================================================================

WALLET_ROWS: Final = rows(
    DOC_WALLET,
    ("unified-usdt", "accountType=UNIFIED&coin=USDT", 0),
    ("account-type-required", "coin=USDT", 10001),
    ("no-coin-non-zero-only", "accountType=UNIFIED", 0),
    ("comma-separated-coins", "accountType=UNIFIED&coin=USDT,USDC", 0),
    ("doc-field-names", "accountType=UNIFIED&coin=USDT", 0),
) + rows(
    SWITCH + "NON_UNIFIED_ACCOUNT_CODE (default 10001)",
    ("non-unified-account", "accountType=CONTRACT", 10001),
)


@pytest.mark.parametrize("case", WALLET_ROWS, ids=cid)
def test_uta_wallet(case: FidelityCase) -> None:
    venue, _ = bybit_world()
    reply = query(venue, WALLET, pairs_of(case.value))
    assert ret(reply) == case.expected
    if case.expected:
        return
    accounts = lst(result(reply)["list"])
    assert len(accounts) == 1
    account = obj(accounts[0])
    assert account["accountType"] == "UNIFIED"
    coins = [obj(coin) for coin in lst(account["coin"])]
    names = [coin["coin"] for coin in coins]
    if case.label == "comma-separated-coins":
        assert names == ["USDC", "USDT"]
    else:
        assert names == ["USDT"]
    usdt = next(coin for coin in coins if coin["coin"] == "USDT")
    assert usdt["walletBalance"] == "10000"
    if case.label == "doc-field-names":
        assert set(account) >= {
            "totalEquity",
            "accountIMRate",
            "totalMarginBalance",
            "totalInitialMargin",
            "totalAvailableBalance",
            "accountMMRate",
            "totalPerpUPL",
            "totalWalletBalance",
            "accountLTV",
            "totalMaintenanceMargin",
            "coin",
        }
        assert set(usdt) >= {"equity", "usdValue", "unrealisedPnl", "walletBalance", "locked"}


def test_real_recon_balances_read_the_wallet() -> None:
    """DOC wallet-balance read by the REAL MV17 BybitReconReads.balances (exact amounts)."""
    venue, _ = bybit_world()
    venue.seed_position("BTCUSDT", "0.01", side="Buy", entry="82000", mark="82262.6")
    found = asyncio.run(recon(venue).balances(deadline_ns=DEADLINE))
    assert found.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert found.snapshot is not None
    by_asset = {balance.asset: balance for balance in found.snapshot}
    assert set(by_asset) == {"USDT", "USDC"}
    balance = by_asset["USDT"]
    assert (balance.asset, balance.wallet_balance) == ("USDT", Decimal(10000))
    assert balance.unrealized_pnl == Decimal("2.626")
    assert by_asset["USDC"].wallet_balance == Decimal(0)
    assert by_asset["USDC"].unrealized_pnl == Decimal(0)


ACCOUNT_ROWS: Final = (
    rows(
        DOC_ACCOUNT + "; " + DOC_POSITION,
        ("info-modes", "info", 0),
        ("real-account-modes", "real", 0),
        ("symbol-or-settle-required", "category=linear", 10001),
        ("symbol-row-even-when-flat", "category=linear&symbol=ETHUSDT", 0),
        ("settle-coin-open-only", "category=linear&settleCoin=USDT", 0),
        ("cursor-pages", "category=linear&settleCoin=USDT&limit=2", 0),
        ("category-closed-set", "category=spot", 10001),
        ("real-positions", "real_positions", 0),
    )
    + rows(
        INJECT + "a flipped account/info marginMode (" + DOC_ACCOUNT + ")",
        ("account-mode-flip", "flip", 0),
    )
    + rows(
        SWITCH + "LIMIT_OUT_OF_RANGE_CODE (default 10001; DOC limit 1..200)",
        ("limit-201", "category=linear&settleCoin=USDT&limit=201", 10001),
    )
)


@pytest.mark.parametrize("case", ACCOUNT_ROWS, ids=cid)
def test_account_and_positions(case: FidelityCase) -> None:
    venue, _ = bybit_world()
    for symbol in ("BTCUSDT", "ETHUSDT", "PUFFERUSDT"):
        venue.seed_position(symbol, "1", side="Sell", entry="10", mark="9")
    del venue.positions["ETHUSDT"]
    if case.value in {"info", "flip"}:
        if case.value == "flip":
            venue.faults.append(Fault(FaultKind.ACCOUNT_MODE_FLIP))
        found = result(query(venue, ACCOUNT_INFO))
        mode = "REGULAR_MARGIN" if case.value == "flip" else "ISOLATED_MARGIN"
        assert (found["marginMode"], found["unifiedMarginStatus"]) == (mode, 5)
        return
    if case.value == "real":
        outcome, check = asyncio.run(
            BybitKeyReads(FakeGate(venue)).account_modes(trading_locked=False, deadline_ns=DEADLINE)
        )
        assert outcome.outcome_class is OutcomeClass.ACCEPTED
        assert check is not None
        assert check.modes.one_way is True
        return
    if case.value == "real_positions":
        found_positions = asyncio.run(recon(venue).positions(None, deadline_ns=DEADLINE))
        assert found_positions.snapshot is not None
        quantities = sorted(row.signed_quantity for row in found_positions.snapshot)
        assert quantities == [Decimal(-1), Decimal(-1)]
        return
    reply = query(venue, POSITIONS, pairs_of(case.value))
    assert ret(reply) == case.expected
    if case.expected:
        return
    page = result(reply)
    listed = [obj(row) for row in lst(page["list"])]
    assert all(row["positionIdx"] == 0 for row in listed)
    if case.label == "symbol-row-even-when-flat":
        assert [(row["symbol"], row["size"], row["side"]) for row in listed] == [
            ("ETHUSDT", "0", "")
        ]
    elif case.label == "settle-coin-open-only":
        assert [row["symbol"] for row in listed] == ["BTCUSDT", "PUFFERUSDT"]
        assert page["nextPageCursor"] == ""
    elif case.label == "cursor-pages":
        assert len(listed) == 2
        cursor = str(page["nextPageCursor"])
        assert cursor == ""  # two open positions fit a page of two exactly
        venue.seed_position("ETHUSDT", "2", side="Buy", entry="10", mark="11")
        first = result(query(venue, POSITIONS, pairs_of(case.value)))
        assert len(lst(first["list"])) == 2
        follow = (*pairs_of(case.value), ("cursor", str(first["nextPageCursor"])))
        second = result(query(venue, POSITIONS, follow))
        assert [obj(row)["symbol"] for row in lst(second["list"])] == ["PUFFERUSDT"]
        assert second["nextPageCursor"] == ""


ORDER_ROWS: Final = (
    rows(
        DOC_OPEN_ORDER,
        ("realtime-scope-required", "realtime:category=linear", 10001),
        ("realtime-settle-coin", "realtime:category=linear&settleCoin=USDT&orderFilter=Order", 0),
        (
            "realtime-stop-store",
            "realtime:category=linear&settleCoin=USDT&orderFilter=StopOrder",
            0,
        ),
    )
    + rows(
        DOC_ORDER_HISTORY,
        ("history-7-days", "history:0", 0),
        ("history-over-7-days", "history:1", 10001),
    )
    + rows(
        DOC_EXECUTION,
        ("execution-7-days", "execution:0", 0),
        ("execution-over-7-days", "execution:1", 10001),
    )
    + rows(
        SWITCH + "LIMIT_OUT_OF_RANGE_CODE (default 10001; DOC limit 1..50)",
        ("realtime-limit-51", "realtime:category=linear&settleCoin=USDT&limit=51", 10001),
    )
)


@pytest.mark.parametrize("case", ORDER_ROWS, ids=cid)
def test_order_and_execution_reads(case: FidelityCase) -> None:
    venue, _ = bybit_world()
    kind, _, detail = case.value.partition(":")
    if kind == "realtime":
        reply = query(venue, REALTIME, pairs_of(detail))
    else:
        now = venue.server_ms()
        pairs = (
            ("category", "linear"),
            ("symbol", "BTCUSDT"),
            ("startTime", str(now - 7 * DAY_MS - int(detail))),
            ("endTime", str(now)),
        )
        reply = query(venue, HISTORY if kind == "history" else EXECUTIONS, pairs)
    assert ret(reply) == case.expected
    if not case.expected:
        assert (result(reply)["list"], result(reply)["nextPageCursor"]) == ([], "")


def test_real_working_book_reads_both_empty_stores() -> None:
    """DOC open-order; the REAL MV17 working_book reads Order AND StopOrder (M17-1)."""
    venue, _ = bybit_world()
    gate = FakeGate(venue)
    scope = VenueScope(
        book=RiskBook.LIVE, venue_id=VenueId.BYBIT, segment=ContractVenue.BYBIT_LINEAR
    )
    outcome, orders, algos = asyncio.run(
        BybitReconReads(scope, gate).working_book(None, deadline_ns=DEADLINE)
    )
    assert outcome.outcome_class is OutcomeClass.ACCEPTED
    assert (orders, algos) == ((), ())
    stores = [
        (dict(call.params)["settleCoin"], dict(call.params)["orderFilter"]) for call in gate.calls
    ]
    assert stores == [
        ("USDT", "Order"),
        ("USDT", "StopOrder"),
        ("USDC", "Order"),
        ("USDC", "StopOrder"),
    ]


# =============================================================================================
# Public market reads (LIVE captures; DOC v5/market/*)
# =============================================================================================

MARKET: Final = (
    rows(
        LIVE + "time.json and README fact 9 (no Ret_code header on /v5/market/time)",
        ("time-shape", "time", 0),
        ("time-follows-the-venue-clock", "time_advance", 0),
    )
    + rows(
        LIVE + "system_status.json (retMsg empty, empty list)",
        ("status-empty", "status", 0),
    )
    + rows(
        LIVE + "instruments_linear_page1_limit3.json / page2_cursor.json / README fact 3",
        ("instruments-page-and-cursor-form", "limit3", 0),
        ("instruments-escaped-cursor-walk", "walk", 0),
        ("instruments-bad-category", "bad_category", 10001),
        ("instruments-empty-status", "delivering", 0),
    )
    + rows(
        LIVE + "tickers_linear_btcusdt.json / error_tickers_unknown_symbol.json",
        ("tickers-one-symbol-32-keys", "ticker", 0),
        ("tickers-unknown-symbol", "ticker_unknown", 10001),
        ("tickers-every-symbol", "tickers", 0),
    )
    + rows(
        LIVE + "orderbook_btcusdt_l50.json (s, b, a, ts, u, seq, cts); " + DOC_MARKET + "orderbook",
        ("orderbook-limit", "book", 0),
    )
    + rows(
        LIVE + "kline_btcusdt_interval7_empty.json / kline_btcusdt_1m_l10.json (newest first)",
        ("kline-interval-7-is-empty-not-error", "kline7", 0),
        ("kline-newest-first-and-limit", "kline", 0),
    )
    + rows(
        LIVE + "error_unknown_path_404.json (HTTP 404, empty body)",
        ("unknown-path-404", "unknown", 404),
    )
    + rows(
        DOC_MARKET + " (keyless public endpoints) and " + LIVE + "README fact 9 (Ret_code header)",
        ("public-needs-no-auth", "public", 0),
    )
)


LINEAR: Final = (("category", "linear"),)


def check_time(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    if case.value == "time_advance":
        clock.advance_ns(1_500 * NS_PER_MS)
        assert venue.server_ms() == CAPTURE_TIME_MS + 1_500
    reply = venue.handle(public_get(TIME))
    found = result(reply)
    assert set(found) == set(captured_result("time.json"))
    assert all(isinstance(value, str) for value in found.values())
    assert body(reply)["time"] == venue.server_ms()
    assert found["timeSecond"] == str(venue.server_ms() // 1000)
    assert str(found["timeNano"]).startswith(str(venue.server_ms()))
    assert header(reply, "Ret_code") is None
    assert header(reply, "Timenow") == str(venue.server_ms())


def check_status(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock, case
    reply = venue.handle(public_get(SYSTEM_STATUS))
    live = captured_body("system_status.json")
    assert (body(reply)["retMsg"], result(reply)) == (live["retMsg"], live["result"])


def check_limit3(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock, case
    page = result(venue.handle(public_get(INSTRUMENTS, (*LINEAR, ("limit", "3")))))
    listed = [obj(row) for row in lst(page["list"])]
    assert len(listed) == 3
    first, last = listed[0]["symbol"], listed[-1]["symbol"]
    assert page["nextPageCursor"] == f"first%3D{first}%26last%3D{last}"
    live = captured_result("instruments_linear_page1_limit3.json")
    assert re.fullmatch(r"first%3D[A-Z0-9-]+%26last%3D[A-Z0-9-]+", str(live["nextPageCursor"]))


def check_walk(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock, case
    seen: list[object] = []
    cursor = ""
    for _ in range(10):
        pairs = (*LINEAR, ("limit", "5")) + ((("cursor", cursor),) if cursor else ())
        page = result(venue.handle(public_get(INSTRUMENTS, pairs)))
        seen += [obj(row)["symbol"] for row in lst(page["list"])]
        cursor = str(page["nextPageCursor"])
        if not cursor:
            break
    assert seen == sorted(seen, key=str)
    assert len(seen) == len(set(seen)) == len(venue.instruments)


def check_bad_category(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock
    reply = venue.handle(public_get(INSTRUMENTS, (("category", "bogus"),)))
    live = captured_body("error_instruments_bad_category.json")
    assert reply.status == 200
    assert (ret(reply), body(reply)["retMsg"], body(reply)["result"]) == (
        live["retCode"],
        live["retMsg"],
        live["result"],
    )
    assert header(reply, "Ret_code") == str(case.expected)


def check_delivering(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock, case
    reply = venue.handle(public_get(INSTRUMENTS, (*LINEAR, ("status", "Delivering"))))
    assert result(reply) == captured_result("instruments_linear_delivering.json")


def check_tickers(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock
    symbol = {"ticker": "BTCUSDT", "ticker_unknown": "NOSUCHCOINUSDT"}.get(case.value)
    pairs = LINEAR + ((("symbol", symbol),) if symbol else ())
    reply = venue.handle(public_get(TICKERS, pairs))
    assert ret(reply) == case.expected
    if case.value == "ticker_unknown":
        live = captured_body("error_tickers_unknown_symbol.json")
        assert (body(reply)["retMsg"], body(reply)["result"]) == (live["retMsg"], {})
        return
    listed = [obj(row) for row in lst(result(reply)["list"])]
    if case.value == "tickers":
        assert len(listed) == len(venue.tickers) == 12
        return
    live_row = obj(lst(captured_result("tickers_linear_btcusdt.json")["list"])[0])
    assert len(listed) == 1
    assert set(listed[0]) == set(live_row)
    assert len(live_row) == 32


def check_book(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock, case
    for limit in (1, 50):
        pairs = (*LINEAR, ("symbol", "BTCUSDT"), ("limit", str(limit)))
        found = result(venue.handle(public_get(ORDERBOOK, pairs)))
        assert set(found) == set(captured_result("orderbook_btcusdt_l50.json"))
        assert (len(lst(found["b"])), len(lst(found["a"]))) == (limit, limit)


def check_kline(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock
    interval, limit = ("7", "1000") if case.value == "kline7" else ("1", "4")
    pairs = (*LINEAR, ("symbol", "BTCUSDT"), ("interval", interval), ("limit", limit))
    listed = lst(result(venue.handle(public_get(KLINE, pairs)))["list"])
    starts = [int(str(lst(row)[0])) for row in listed]
    assert len(starts) == (0 if case.value == "kline7" else 4)
    assert starts == sorted(starts, reverse=True)


def check_unknown(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock
    reply = venue.handle(public_get("/v5/market/nosuchpath", LINEAR))
    assert (reply.status, reply.body) == (case.expected, b"")


def check_public(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock, case
    reply = venue.handle(public_get(INSTRUMENTS, (*LINEAR, ("limit", "1"))))
    assert ret(reply) == 0
    assert header(reply, "Ret_code") == "0"


MARKET_CHECKS: Final = {
    "time": check_time,
    "time_advance": check_time,
    "status": check_status,
    "limit3": check_limit3,
    "walk": check_walk,
    "bad_category": check_bad_category,
    "delivering": check_delivering,
    "ticker": check_tickers,
    "ticker_unknown": check_tickers,
    "tickers": check_tickers,
    "book": check_book,
    "kline7": check_kline,
    "kline": check_kline,
    "unknown": check_unknown,
    "public": check_public,
}


@pytest.mark.parametrize("case", MARKET, ids=cid)
def test_public_market_reads(case: FidelityCase) -> None:
    venue, clock = bybit_world()
    MARKET_CHECKS[case.value](venue, clock, case)


CURSOR_SWITCH: Final = rows(
    SWITCH + "CURSOR_UNESCAPED_ACCEPTED (default True; LIVE proves the escaped form only)",
    ("unescaped-accepted", "True", 0),
    ("unescaped-refused", "False", 10001),
)


@pytest.mark.parametrize("case", CURSOR_SWITCH, ids=cid)
def test_instruments_cursor_switch(case: FidelityCase) -> None:
    venue, _ = bybit_world(switches=BybitSwitches(cursor_unescaped_accepted=case.value == "True"))
    linear = (("category", "linear"), ("limit", "3"))
    cursor = str(result(venue.handle(public_get(INSTRUMENTS, linear)))["nextPageCursor"])
    raw = query_text(linear) + "&cursor=" + cursor  # the cursor exactly as returned, unescaped
    reply = venue.handle(BybitRequest("GET", INSTRUMENTS, raw))
    assert ret(reply) == case.expected


REAL_MARKET: Final = rows(
    DOC_MARKET + " read by the REAL MV7 BybitMarketClient over the in-memory GET seam",
    ("server-time", "server_time", 0),
    ("system-status", "system_status", 0),
    ("listing-cursor-walk", "listing", 0),
    ("tickers", "tickers", 0),
    ("one-ticker", "ticker", 0),
    ("orderbook", "orderbook", 0),
    ("klines", "klines", 0),
    ("funding-history", "funding", 0),
    ("open-interest", "open_interest", 0),
    ("risk-limit", "risk_limit", 0),
    ("recent-trades", "recent_trades", 0),
)


@pytest.mark.parametrize("case", REAL_MARKET, ids=cid)
def test_real_market_client_reads_the_fake(case: FidelityCase) -> None:
    venue, _ = bybit_world()
    client = market(venue)

    async def run() -> None:
        if case.value == "server_time":
            assert await client.fetch_server_time() == CAPTURE_TIME_MS
        elif case.value == "system_status":
            assert (await client.fetch_system_status()).entries == ()
        elif case.value == "listing":
            listing = await client.fetch_listing()
            assert len(listing.instruments) + len(listing.excluded) == len(venue.instruments)
        elif case.value == "tickers":
            assert len((await client.fetch_tickers()).tickers) == 12
        elif case.value == "ticker":
            assert (await client.fetch_ticker("BTCUSDT")).symbol == "BTCUSDT"
        elif case.value == "orderbook":
            assert len((await client.fetch_orderbook("BTCUSDT", 50)).bids) == 50
        elif case.value == "klines":
            page = await client.fetch_klines("BTCUSDT", Timeframe.M1, 10)
            starts = [bar.start_ms for bar in page.bars]
            assert starts == sorted(starts)
            assert 0 < len(starts) <= 10
        elif case.value == "funding":
            assert len((await client.fetch_funding_history("BTCUSDT", 10)).rows) == 10
        elif case.value == "open_interest":
            interest = await client.fetch_open_interest("BTCUSDT", OpenInterestInterval.MIN5, 5)
            assert len(interest.rows) == 5
        elif case.value == "risk_limit":
            assert len((await client.fetch_risk_limit("BTCUSDT")).tiers) == 35
        else:
            assert len(await client.fetch_recent_trades("BTCUSDT", 20)) == 20

    asyncio.run(run())
    diagnostics = client.diagnostics()
    assert (diagnostics.unreadable_answers, diagnostics.rejected_rows) == (0, 0)
    assert all(row.phase == "READ" and not row.executed for row in venue.log)


# =============================================================================================
# FORBIDDEN_CALLED (PLAN MV11)
# =============================================================================================

FORBIDDEN: Final = rows(
    PLAN_MV11 + ": every /v5/asset path and /v5/user write is FORBIDDEN_CALLED (405 SYNTHETIC)",
    ("asset-inter-transfer", "POST /v5/asset/transfer/inter-transfer", 405),
    ("asset-universal-transfer", "POST /v5/asset/transfer/universal-transfer", 405),
    ("asset-withdraw", "POST /v5/asset/withdraw/create", 405),
    ("asset-withdraw-cancel", "POST /v5/asset/withdraw/cancel", 405),
    ("asset-get-coin-info", "GET /v5/asset/coin/query-info", 405),
    ("asset-get-withdraw-record", "GET /v5/asset/withdraw/query-record", 405),
    ("user-create-sub-member", "POST /v5/user/create-sub-member", 405),
    ("user-create-sub-api", "POST /v5/user/create-sub-api", 405),
    ("user-update-api", "POST /v5/user/update-api", 405),
    ("user-delete-api", "POST /v5/user/delete-api", 405),
    ("user-frozen-sub-member", "POST /v5/user/frozen-sub-member", 405),
    ("user-get-query-api-allowed", "GET /v5/user/query-api", 200),
)


@pytest.mark.parametrize("case", FORBIDDEN, ids=cid)
def test_forbidden_paths_are_recorded_never_served(case: FidelityCase) -> None:
    venue, _ = bybit_world()
    method, path = case.value.split(" ")
    stamp = venue.server_ms()
    if method == "GET":
        request = signed_get(path, (), timestamp_ms=stamp)
    else:
        raw = b'{"coin":"USDT","amount":"1"}'
        request = BybitRequest(method, path, "", raw, (("Content-Type", "application/json"),))
    reply = venue.handle(request)
    assert reply.status == case.expected
    expected_phase = "READ" if case.expected == 200 else "FORBIDDEN_CALLED"
    assert (venue.log[-1].phase, venue.log[-1].executed, venue.log[-1].path) == (
        expected_phase,
        False,
        path,
    )
    if case.expected == 405:
        assert reply.body == b""
        assert venue.wallet["USDT"] == Fraction(10000)


FORBIDDEN_RAW: Final = rows(
    PLAN_MV11 + ": the bridge's raw entry, for wire text no BybitRequest admits (405 SYNTHETIC)",
    ("asset-patch", "PATCH /v5/asset/transfer/inter-transfer", 405),
    ("asset-capitals", "GET /V5/Asset/coin/query-info", 405),
    ("asset-percent-letter", "POST /v5/%61sset/withdraw/create", 405),
    ("asset-colon-in-path", "POST /v5/asset/withdraw:create", 405),
    ("asset-doubled-slashes", "POST //v5//asset/transfer/inter-transfer", 405),
    ("asset-root", "GET /v5/asset", 405),
    ("user-write-any-method", "DELETE /v5/user/delete-api", 405),
    ("user-percent-letter", "POST /v5/%75ser/update-api", 405),
    ("assets-is-another-path", "POST /v5/assets/transfer", 0),
    ("user-read-not-forbidden", "GET /v5/user/query-api", 0),
)


@pytest.mark.parametrize("case", FORBIDDEN_RAW, ids=cid)
def test_forbidden_raw_spellings_are_recorded(case: FidelityCase) -> None:
    venue, _ = bybit_world()
    method, path = case.value.split(" ")
    reply = venue.forbidden_call(method, path, "", b'{"coin":"USDT","amount":"1"}')
    if case.expected == 0:
        assert reply is None
        assert venue.log == []
        return
    assert reply is not None
    assert (reply.status, reply.body) == (case.expected, b"")
    assert [(row.method, row.path, row.phase, row.executed) for row in venue.log] == [
        (method, path, "FORBIDDEN_CALLED", False)
    ]


FORBIDDEN_FIRST: Final = rows(
    PLAN_MV11 + ": FORBIDDEN_CALLED is recorded before any fault; a pending fault stays pending",
    ("connect-fault-not-taken", "CONNECT_FAIL", 405),
    ("pathless-rate-fault-not-taken", "RATE_429", 405),
    ("pathless-ban-fault-not-taken", "BAN_418", 405),
)


@pytest.mark.parametrize("case", FORBIDDEN_FIRST, ids=cid)
def test_forbidden_call_leaves_pending_faults(case: FidelityCase) -> None:
    venue, _ = bybit_world()
    fault = Fault(FaultKind(case.value))
    venue.faults.append(fault)
    body = b'{"coin":"USDT","amount":"1"}'
    request = BybitRequest(
        "POST",
        "/v5/asset/transfer/inter-transfer",
        "",
        body,
        (("Content-Type", "application/json"),),
    )
    reply = venue.handle(request)
    assert reply.status == case.expected
    assert (venue.log[-1].phase, venue.log[-1].executed) == ("FORBIDDEN_CALLED", False)
    assert venue.faults.pending == [fault]
    read = signed(venue, WALLET, WALLET_PAIRS)
    if fault.kind is FaultKind.CONNECT_FAIL:
        with pytest.raises(WireFaultError) as raised:
            venue.handle(read)
        assert raised.value.phase == "CONNECT"
    else:
        assert venue.handle(read).status == (429 if fault.kind is FaultKind.RATE_429 else 403)
    assert not venue.faults.pending


# =============================================================================================
# Faults (faults.py names, mapped to Bybit DOC codes)
# =============================================================================================

FAULTS: Final = (
    rows(
        INJECT + "the wire (no answer)",
        ("drop-response", "DROP_RESPONSE", -1),
        ("connect-fail", "CONNECT_FAIL", -2),
    )
    + rows(
        INJECT + "HTTP statuses " + DOC_ERROR_HTTP,
        ("http-503-after", "HTTP_503_UNKNOWN", 503),
        ("http-408-after", "HTTP_408", 408),
        ("refuse-503", "REFUSE_503", 503),
        ("rate-429", "RATE_429", 429),
        ("ban-403", "BAN_418", 403),
    )
    + rows(
        INJECT + DOC_ERROR + " (10000 Server Timeout, 10016 Server error)",
        ("unknown-10016", "ERROR_1006", 10016),
        ("timeout-10000", "ERROR_1007", 10000),
        ("server-10016", "REFUSE_1001", 10016),
    )
    + rows(
        INJECT
        + "a SYNTHETIC REST answer: "
        + DOC_ERROR_WS_OE
        + " lists 10429 only as a WebSocket order-entry code, not a REST code",
        ("throttle-10429-synthetic", "REFUSE_1008", 10429),
    )
    + rows(
        "faults.py MV11 names; " + DOC_ERROR,
        ("region-10009", "REGION_RESTRICT", 10009),
        ("symbol-10029", "SYMBOL_RESTRICT", 10029),
        ("permission-10005", "PERMISSION_FLIP", 10005),
        ("key-expire-33004", "KEY_EXPIRE", 33004),
        ("clock-skew-10002", "CLOCK_SKEW", 10002),
        ("account-mode-flip-served", "ACCOUNT_MODE_FLIP", 0),
    )
    + rows(
        PLAN_MV11 + ": no Bybit read meaning (OKX key inactivity, OKX passphrase): fixture error",
        ("okx-inactivity-refused", "KEY_INACTIVITY_EXPIRE", -3),
        ("okx-passphrase-refused", "PASSPHRASE_WRONG", -3),
    )
    + rows(
        "faults.py FaultSchedule.take: a listenKey (Binance) or algo trigger (MV16) never "
        "reaches a Bybit read",
        ("listenkey-not-consumed", "LISTENKEY_EXPIRE", -4),
        ("algo-reject-not-consumed", "ALGO_REJECT", -4),
    )
)


@pytest.mark.parametrize("case", FAULTS, ids=cid)
def test_fault_schedule_on_a_signed_read(case: FidelityCase) -> None:
    venue, _ = bybit_world()
    kind = FaultKind(case.value)
    venue.faults.append(Fault(kind, value=-2000 if kind is FaultKind.CLOCK_SKEW else 0))
    request = signed(venue, WALLET, WALLET_PAIRS)
    if case.expected in {-1, -2}:
        with pytest.raises(WireFaultError) as raised:
            venue.handle(request)
        assert raised.value.phase == ("READ" if case.expected == -1 else "CONNECT")
        assert venue.log[-1].phase == ("READ" if case.expected == -1 else "CONNECT")
        return
    if case.expected == -3:
        with pytest.raises(ValueError, match="no FakeBybit read meaning"):
            venue.handle(request)
        assert not venue.log
        return
    reply = venue.handle(request)
    if case.expected == -4:
        assert ret(reply) == 0
        assert [fault.kind for fault in venue.faults.pending] == [kind]
        return
    if case.expected == 0:
        assert ret(reply) == 0
        assert venue.margin_mode == "REGULAR_MARGIN"
    elif case.expected < 600:
        assert reply.status == case.expected
        assert reply.body == b""
    else:
        assert ret(reply) == case.expected
    assert not venue.faults.pending
    assert not venue.log[-1].executed


def test_ban_fault_holds_ten_minutes() -> None:
    """faults.py BAN_418 mapped to the DOC v5/rate-limit 403 ban of at least 10 minutes."""
    venue, clock = bybit_world()
    venue.faults.append(Fault(FaultKind.BAN_418))
    assert venue.handle(public_get(TIME)).status == 403
    clock.advance_ns(599 * NS_PER_S)
    assert venue.handle(public_get(TIME)).status == 403
    clock.advance_ns(NS_PER_S)
    assert venue.handle(public_get(TIME)).status == 200


def test_query_lag_returns_the_prior_observation() -> None:
    """faults.py QUERY_LAG: the truth moves on, the answer is the previous one of that read."""
    venue, _ = bybit_world()
    first = query(venue, WALLET, WALLET_PAIRS)
    venue.wallet["USDT"] += Fraction(1, 2)
    venue.faults.append(Fault(FaultKind.QUERY_LAG))
    stale = query(venue, WALLET, WALLET_PAIRS)
    fresh = query(venue, WALLET, WALLET_PAIRS)
    assert stale.body == first.body
    assert fresh.body != first.body
    assert venue.wallet["USDT"] == Fraction(20001, 2)


MAINTENANCE: Final = rows(
    SWITCH + "MAINTENANCE_REPLY (default HTTP_503); status row names " + DOC_SYSTEM,
    ("maintenance-503", "HTTP_503", 503),
    ("maintenance-10016", "RET_10016", 10016),
)


@pytest.mark.parametrize("case", MAINTENANCE, ids=cid)
def test_maintenance_is_announced_and_refuses(case: FidelityCase) -> None:
    switches = BybitSwitches(
        maintenance_reply="HTTP_503" if case.value == "HTTP_503" else "RET_10016"
    )
    venue, clock = bybit_world(switches=switches)
    venue.faults.append(Fault(FaultKind.MAINTENANCE, path=SYSTEM_STATUS))
    status = asyncio.run(market(venue).fetch_system_status())
    assert len(status.entries) == 1
    assert status.entries[0].end_ms - status.entries[0].begin_ms == 3_600_000
    reply = query(venue, WALLET, WALLET_PAIRS)
    if case.expected == 503:
        assert reply.status == 503
    else:
        assert ret(reply) == 10016
    clock.advance_ns(3_600 * NS_PER_S)
    assert ret(query(venue, WALLET, WALLET_PAIRS)) == 0


# =============================================================================================
# The public linear stream (LIVE ws_control.json; DOC v5/ws/connect)
# =============================================================================================


def live_ack(req_id: str) -> dict[str, object]:
    return next(
        frame
        for frame in captured_frames("ws_control.json")
        if frame.get("req_id") == req_id and "success" in frame
    )


def frames(texts: tuple[str, ...]) -> list[dict[str, object]]:
    return [obj(json.loads(text)) for text in texts]


def args_chars(topics: list[str]) -> int:
    return len(json.dumps(topics, separators=(",", ":")))


def big_subscription(venue: FakeBybit) -> tuple[list[str], list[str]]:
    """publicTrade topics (no snapshot) up to 20,000 characters, then 100 more topics that pass
    the DOC 21,000-character args limit of one public connection."""
    topics: list[str] = []
    for symbol in sorted(venue.symbols):
        if args_chars([*topics, "publicTrade." + symbol]) > 20_000:
            break
        topics.append("publicTrade." + symbol)
    more = ["allLiquidation." + symbol for symbol in sorted(venue.symbols)[:100]]
    assert args_chars(topics) <= 21_000 < args_chars(topics + more)
    return topics, more


STREAM: Final = (
    rows(
        LIVE + "ws_control.json (ack, refusal, pong, unsubscribe)",
        ("subscribe-ack", "ack", 0),
        ("unknown-topic-refused", "bad", 0),
        ("ping-pong", "pong", 0),
        ("unsubscribe-ack-then-silence", "unsubscribe", 0),
    )
    + rows(
        LIVE + "ws_tickers_btcusdt.json (snapshot, then deltas of the changed fields only)",
        ("ticker-snapshot-then-delta", "ticker", 0),
    )
    + rows(
        DOC_WS.replace("ws/connect", "websocket/public/orderbook") + " (snapshot on subscribe)",
        ("orderbook-snapshot", "book", 0),
    )
    + rows(
        DOC_WS + ": cut after 10 minutes with no ping-pong and no data from the server",
        ("idle-open-at-9m59.999s", "idle:599999", 0),
        ("idle-cut-at-10m", "idle:600000", 1),
        ("ping-resets-idle", "ping_reset", 0),
        ("data-resets-idle", "data_reset", 0),
    )
    + rows(
        DOC_WS + ": args of one public connection at most 21,000 characters",
        ("args-over-21000-refused", "args", 0),
    )
)


@pytest.mark.parametrize("case", STREAM, ids=cid)
def test_public_stream(case: FidelityCase) -> None:  # noqa: PLR0911, PLR0915
    venue, clock = bybit_world()
    stream = venue.connect()
    kind, _, detail = case.value.partition(":")
    if kind == "ack":
        (ack, snapshot) = frames(
            stream.receive('{"op":"subscribe","req_id":"sub-tickers","args":["tickers.BTCUSDT"]}')
        )
        live = live_ack("sub-tickers")
        assert list(ack) == list(live)
        assert {k: v for k, v in ack.items() if k != "conn_id"} == {
            k: v for k, v in live.items() if k != "conn_id"
        }
        reply = decode_bybit_frame(json.dumps(ack))
        assert isinstance(reply, DialectReply)
        assert reply.kind is DialectReplyKind.ACK
        assert snapshot["type"] == "snapshot"
        return
    if kind == "bad":
        (refusal,) = frames(
            stream.receive('{"op":"subscribe","req_id":"sub-bad","args":["nosuchtopic.BTCUSDT"]}')
        )
        live = live_ack("sub-bad")
        assert (refusal["success"], refusal["ret_msg"]) == (live["success"], live["ret_msg"])
        assert stream.topics == []
        return
    if kind == "pong":
        (pong,) = frames(stream.receive('{"op":"ping","req_id":"ping-1"}'))
        live = live_ack("ping-1")
        assert {k: v for k, v in pong.items() if k != "conn_id"} == {
            k: v for k, v in live.items() if k != "conn_id"
        }
        decoded = decode_bybit_frame(stream.receive('{"op":"ping"}')[0])
        assert isinstance(decoded, DialectReply)
        assert decoded.kind is DialectReplyKind.PONG
        return
    if kind == "unsubscribe":
        stream.receive('{"op":"subscribe","req_id":"s","args":["tickers.BTCUSDT"]}')
        (ack,) = frames(
            stream.receive('{"op":"unsubscribe","req_id":"unsub-kline","args":["tickers.BTCUSDT"]}')
        )
        live = live_ack("unsub-kline")
        assert {k: v for k, v in ack.items() if k != "conn_id"} == {
            k: v for k, v in live.items() if k != "conn_id"
        }
        venue.publish_ticker("BTCUSDT", {"ask1Size": "1"})
        assert stream.poll() == ()
        return
    if kind == "ticker":
        texts = stream.receive('{"op":"subscribe","args":["tickers.BTCUSDT"]}')
        merger = BybitTickerMerger()
        first = decode_bybit_frame(texts[1])
        assert isinstance(first, BybitTickerEvent)
        live_data = obj(captured_frames("ws_tickers_btcusdt.json")[0]["data"])
        assert json.loads(texts[1])["data"] == live_data
        merger.apply(first)
        venue.publish_ticker("BTCUSDT", {"ask1Price": "82270.10", "ask1Size": "0.5"})
        (delta_text,) = stream.poll()
        assert obj(json.loads(delta_text)["data"]) == {
            "symbol": "BTCUSDT",
            "ask1Price": "82270.10",
            "ask1Size": "0.5",
        }
        delta = decode_bybit_frame(delta_text)
        assert isinstance(delta, BybitTickerEvent)
        merged = merger.apply(delta)
        assert merged is not None
        assert (merged.ask_price, merged.bid_price) == (Decimal("82270.10"), Decimal("82267.00"))
        return
    if kind == "book":
        texts = stream.receive('{"op":"subscribe","args":["orderbook.50.BTCUSDT"]}')
        event = decode_bybit_frame(texts[1])
        assert isinstance(event, BybitBookEvent)
        rest = captured_result("orderbook_btcusdt_l50.json")
        data = obj(json.loads(texts[1])["data"])
        assert (len(lst(data["b"])), data["u"], data["seq"]) == (50, rest["u"], rest["seq"])
        return
    if kind == "args":
        topics, more = big_subscription(venue)
        (ack,) = frames(stream.receive(json.dumps({"op": "subscribe", "args": topics})))
        assert ack["success"] is True
        (refusal,) = frames(stream.receive(json.dumps({"op": "subscribe", "args": more})))
        assert refusal["success"] is False
        assert stream.topics == topics
        return
    stream.receive('{"op":"subscribe","args":["publicTrade.BTCUSDT"]}')
    trade = {"topic": "publicTrade.BTCUSDT", "type": "snapshot", "ts": 1, "data": []}
    if kind == "idle":
        clock.advance_ns(int(detail) * NS_PER_MS)
        assert stream.poll() == ()
        assert stream.closed is bool(case.expected)
        return
    clock.advance_ns(500 * NS_PER_S)
    if kind == "ping_reset":
        stream.receive('{"op":"ping"}')
    else:
        venue.publish_frame("publicTrade.BTCUSDT", trade)
        assert len(stream.poll()) == 1
    clock.advance_ns(500 * NS_PER_S)
    assert stream.poll() == ()
    assert not stream.closed
    clock.advance_ns(100 * NS_PER_S)
    stream.poll()
    assert stream.closed


STREAM_SWITCHES: Final = (
    rows(
        SWITCH + "IDLE_COUNTS_CONTROL_FRAMES (default False)",
        ("subscribe-is-not-activity", "idle_control:False", 1),
        ("subscribe-is-activity", "idle_control:True", 0),
    )
    + rows(
        SWITCH
        + "PONG_FORM (default LIVE_LINEAR: LIVE and the "
        + DOC_WS
        + " Linear/Inverse pong, op ping; DOC_PRIVATE: the DOC private-channel pong, op pong with"
        + " args, a counterfactual here)",
        ("pong-doc-private-form", "pong:DOC_PRIVATE", 0),
    )
    + rows(
        SWITCH + "RESUBSCRIBE_REFUSED (default True)",
        ("resubscribe-refused", "resubscribe:True", 0),
        ("resubscribe-acked", "resubscribe:False", 1),
    )
    + rows(
        SWITCH + "ARGS_OVERFLOW (default REFUSE; the 21,000 limit is DOC)",
        ("args-overflow-closes", "args:CLOSE", 1),
    )
)


@pytest.mark.parametrize("case", STREAM_SWITCHES, ids=cid)
def test_public_stream_switches(case: FidelityCase) -> None:
    name, _, detail = case.value.partition(":")
    if name == "idle_control":
        switches = BybitSwitches(idle_counts_control_frames=detail == "True")
    elif name == "pong":
        switches = BybitSwitches(pong_form="DOC_PRIVATE")
    elif name == "resubscribe":
        switches = BybitSwitches(resubscribe_refused=detail == "True")
    else:
        switches = BybitSwitches(args_overflow="CLOSE")
    venue, clock = bybit_world(switches=switches)
    stream = venue.connect()
    if name == "idle_control":
        clock.advance_ns(500 * NS_PER_S)
        stream.receive('{"op":"subscribe","args":["publicTrade.BTCUSDT"]}')
        clock.advance_ns(100 * NS_PER_S)
        stream.poll()
        assert stream.closed is bool(case.expected)
    elif name == "pong":
        (pong,) = frames(stream.receive('{"op":"ping","req_id":"p"}'))
        assert (pong["op"], pong["req_id"], len(lst(pong["args"]))) == ("pong", "p", 1)
    elif name == "resubscribe":
        stream.receive('{"op":"subscribe","args":["publicTrade.BTCUSDT"]}')
        (again,) = frames(stream.receive('{"op":"subscribe","args":["publicTrade.BTCUSDT"]}'))
        assert again["success"] is bool(case.expected)
    else:
        topics, more = big_subscription(venue)
        stream.receive(json.dumps({"op": "subscribe", "args": topics}))
        assert stream.receive(json.dumps({"op": "subscribe", "args": more})) == ()
        assert (stream.closed, stream.close_code) == (True, 1008)


STREAM_FAULTS: Final = rows(
    "E6 stream fault injection (faults.py) on the public linear stream",
    ("stream-drop", "STREAM_DROP", 1),
    ("stream-dup", "STREAM_DUP", 3),
    ("stream-reorder", "STREAM_REORDER", 2),
    ("stream-delay", "STREAM_DELAY", 0),
    ("peer-disconnect", "DISCONNECT_24H", 0),
)


@pytest.mark.parametrize("case", STREAM_FAULTS, ids=cid)
def test_public_stream_faults(case: FidelityCase) -> None:
    venue, clock = bybit_world()
    stream = venue.connect()
    stream.receive('{"op":"subscribe","args":["tickers.BTCUSDT"]}')
    venue.publish_ticker("BTCUSDT", {"ask1Size": "1"})
    venue.publish_ticker("BTCUSDT", {"ask1Size": "2"})
    kind = FaultKind(case.value)
    venue.faults.append(Fault(kind, value=250 if kind is FaultKind.STREAM_DELAY else 0))
    sizes = [obj(frame["data"])["ask1Size"] for frame in frames(stream.poll())]
    assert len(sizes) == case.expected
    if kind is FaultKind.STREAM_REORDER:
        assert sizes == ["2", "1"]
    if kind is FaultKind.STREAM_DELAY:
        clock.advance_ns(250 * NS_PER_MS)
        assert [obj(frame["data"])["ask1Size"] for frame in frames(stream.poll())] == ["1", "2"]
    if kind is FaultKind.DISCONNECT_24H:
        assert (stream.closed, stream.close_code) == (True, 1001)
    assert not venue.faults.pending


# =============================================================================================
# Meta-mutations: each patched model must make its cited row FAIL
# =============================================================================================


def case_of(group: tuple[FidelityCase, ...], label: str) -> FidelityCase:
    return next(case for case in group if case.label == label)


def test_meta_fb05_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """FB-05 no IP ban."""

    def no_ban(self: FakeBybit, mono: int) -> None:
        del self, mono

    monkeypatch.setattr(FakeBybit, "_ban", no_ban)
    with pytest.raises(AssertionError):
        test_ip_pool_and_ban(case_of(IP_LIMIT, "601st-is-403"))
    with pytest.raises(AssertionError):
        test_ip_pool_and_ban(case_of(IP_LIMIT, "ban-holds-at-9m59.999s"))


def test_meta_fb06_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """FB-06 expiredAt ignored."""

    def never_expires(self: FakeBybit, server_ms: int) -> bool:
        del self, server_ms
        return False

    monkeypatch.setattr(FakeBybit, "_key_expired", never_expires)
    with pytest.raises(AssertionError):
        test_query_api_shape_and_expiry(case_of(QUERY_API_ROWS, "expired-key-is-refused"))
    with pytest.raises(AssertionError):
        test_signature_and_key_rules(case_of(AUTH, "day-90-expired"))


def test_meta_fb07_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """FB-07 ts = server + 1000 accepted."""

    def inclusive(timestamp: int, window: int, server: int) -> bool:
        return server - window <= timestamp <= server + FUTURE_TOLERANCE_MS

    monkeypatch.setattr(FakeBybit, "_window_ok", staticmethod(inclusive))
    with pytest.raises(AssertionError):
        test_recv_window_rule(case_of(WINDOW, "future-1000"))


def test_meta_fbm1_signature_unchecked_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def any_signature(
        self: FakeBybit, request: BybitRequest, stamp: str, window: str | None
    ) -> bool:
        del self, request, stamp, window
        return True

    monkeypatch.setattr(FakeBybit, "_signature_ok", any_signature)
    with pytest.raises(AssertionError):
        test_signature_and_key_rules(case_of(AUTH, "wrong-secret"))


def test_meta_fbm2_no_idle_cut_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def never_idle(self: PublicStream, now: int) -> bool:
        del self, now
        return False

    monkeypatch.setattr(PublicStream, "_idle", never_idle)
    with pytest.raises(AssertionError):
        test_public_stream(case_of(STREAM, "idle-cut-at-10m"))


def test_meta_fbm3_forbidden_path_served_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FakeBybit, "_forbidden", staticmethod(lambda _method, _path: False))
    with pytest.raises(AssertionError):
        test_forbidden_paths_are_recorded_never_served(case_of(FORBIDDEN, "asset-withdraw"))


def test_meta_fbm5_fault_taken_before_forbidden_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """The original order: the pending fault is taken first, so a CONNECT_FAIL turns the forbidden
    call into phase CONNECT and a path-less fault is used up by the 405."""
    original = FakeBybit.handle

    def fault_first(self: FakeBybit, request: BybitRequest) -> WireReply:
        fault = self.faults.take(request.method, request.path)
        if fault is not None and fault.kind is FaultKind.CONNECT_FAIL:
            self._record(request, None, "CONNECT")
            raise WireFaultError("CONNECT", "CONNECT_FAIL")
        return original(self, request)

    monkeypatch.setattr(FakeBybit, "handle", fault_first)
    with pytest.raises((AssertionError, WireFaultError)):
        test_forbidden_call_leaves_pending_faults(
            case_of(FORBIDDEN_FIRST, "connect-fault-not-taken")
        )
    with pytest.raises(AssertionError):
        test_forbidden_call_leaves_pending_faults(
            case_of(FORBIDDEN_FIRST, "pathless-rate-fault-not-taken")
        )


def test_meta_fbm4_no_uid_limit_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def unlimited(
        self: FakeBybit, path: str, server_ms: int, mono: int
    ) -> tuple[tuple[str, str], ...]:
        del self, path, server_ms, mono
        return ()

    monkeypatch.setattr(FakeBybit, "_uid_rate", unlimited)
    with pytest.raises(AssertionError):
        test_uid_limit_headers_and_10006(case_of(UID_LIMIT, "eleventh-10006"))


def test_row_inventory_is_read_side_and_cited() -> None:
    """Every row carries a citation that is a DOC URL, a LIVE capture, a SWITCH, the plan or the
    shared fault schedule; labels are unique per group."""
    groups = (
        WINDOW,
        AUTH,
        AUTH_HEADERS,
        AUTH_SWITCHES,
        SAFEBOX,
        IP_LIMIT,
        IP_SWITCH,
        UID_LIMIT,
        QUERY_API_ROWS,
        WALLET_ROWS,
        ACCOUNT_ROWS,
        ORDER_ROWS,
        MARKET,
        CURSOR_SWITCH,
        REAL_MARKET,
        FORBIDDEN,
        FORBIDDEN_RAW,
        FORBIDDEN_FIRST,
        FAULTS,
        MAINTENANCE,
        STREAM,
        STREAM_SWITCHES,
        STREAM_FAULTS,
    )
    for group in groups:
        assert len({case.label for case in group}) == len(group)
        for case in group:
            assert case.citation.startswith(
                ("https://bybit-exchange.github.io/docs/", "LIVE ", "SWITCH ", "E6 ", ".cache/")
            ) or case.citation.startswith(("faults.py",)), case.label
    assert sum(len(group) for group in groups) >= 90


# =============================================================================================
# MV16: the write side. Helpers
# =============================================================================================

ENTRY: Final = "mv16-entry"
STOP: Final = "mv16-stop"
BTC: Final = (("category", "linear"), ("symbol", "BTCUSDT"))
MARK: Final = "82262.63"
"""The LIVE BTCUSDT ticker markPrice (tickers_linear_all_selected.json); the best ask of the LIVE
book is 82262.70 (2.892) and the best bid 82262.60 (orderbook_btcusdt_l50.json)."""
DOC_REAL: Final = " driven by the REAL MV17 BybitTradeFace, SafeBox build and SI4 signer"


def order_body(**changes: object) -> dict[str, object]:
    """An entry as the product builds it (MV17: Limit + IOC + CancelTaker); None drops a key."""
    body: dict[str, object] = {
        "category": "linear",
        "symbol": "BTCUSDT",
        "side": "Buy",
        "orderType": "Limit",
        "qty": "0.01",
        "price": "82270",
        "timeInForce": "IOC",
        "orderLinkId": ENTRY,
        "positionIdx": 0,
        "reduceOnly": False,
        "smpType": "CancelTaker",
    }
    body.update(changes)
    return {name: value for name, value in body.items() if value is not None}


def stop_body(**changes: object) -> dict[str, object]:
    """A protective stop as the product builds it (MV17 VALID_STOP form)."""
    values: dict[str, object] = {
        "side": "Sell",
        "orderType": "Market",
        "price": None,
        "timeInForce": None,
        "triggerPrice": "80000",
        "triggerDirection": 2,
        "triggerBy": "MarkPrice",
        "reduceOnly": True,
        "closeOnTrigger": True,
        "orderLinkId": STOP,
        "smpType": "CancelMaker",
    }
    values.update(changes)
    return order_body(**values)


def level_body(**changes: object) -> dict[str, object]:
    """A position trading-stop body (DOC position/trading-stop)."""
    body: dict[str, object] = {
        "category": "linear",
        "symbol": "BTCUSDT",
        "tpslMode": "Full",
        "positionIdx": 0,
    }
    body.update(changes)
    return {name: value for name, value in body.items() if value is not None}


def market_sell(**changes: object) -> dict[str, object]:
    values: dict[str, object] = {
        "side": "Sell",
        "orderType": "Market",
        "price": None,
        "timeInForce": None,
        "reduceOnly": True,
        "smpType": "CancelMaker",
        "orderLinkId": "mv16-close",
    }
    values.update(changes)
    return order_body(**values)


def post(venue: FakeBybit, path: str, body: "Mapping[str, object]") -> WireReply:
    return venue.handle(signed_post(path, dict(body), timestamp_ms=venue.server_ms()))


def wait_lag(venue: FakeBybit, clock: ManualClock) -> None:
    clock.advance_ns(venue.settings.ack_lag_ms * NS_PER_MS)
    venue.settle()


def listed(reply: WireReply) -> list[dict[str, object]]:
    return [obj(row) for row in lst(result(reply)["list"])]


def realtime(venue: FakeBybit, *pairs: tuple[str, str]) -> list[dict[str, object]]:
    return listed(query(venue, REALTIME, BTC + pairs))


def by_link(venue: FakeBybit, link: str, store: str = "Order") -> dict[str, object] | None:
    found = realtime(venue, ("orderLinkId", link), ("orderFilter", store))
    assert len(found) <= 1
    return found[0] if found else None


def status(venue: FakeBybit, link: str, store: str = "Order") -> str:
    row = by_link(venue, link, store)
    return "" if row is None else str(row["orderStatus"])


def long(venue: FakeBybit, size: str = "0.01") -> None:
    venue.seed_position("BTCUSDT", size, side="Buy", entry="82000", mark=MARK)


def position_of(venue: FakeBybit) -> dict[str, object]:
    (row,) = listed(query(venue, POSITIONS, BTC))
    return row


def stop_rows(venue: FakeBybit) -> list[dict[str, object]]:
    return realtime(venue, ("orderFilter", "StopOrder"))


def tpsl(venue: FakeBybit, kind: str) -> dict[str, object]:
    """The newest system TP/SL order of ``kind`` (any status), by the venue's order id."""
    order = next(row for row in reversed(venue.orders) if row.stop_order_type == kind)
    (row,) = realtime(venue, ("orderId", order.order_id))
    return row


def wallet_row(venue: FakeBybit) -> dict[str, object]:
    (account,) = lst(result(query(venue, WALLET, WALLET_PAIRS))["list"])
    return obj(account)


def private(venue: FakeBybit, topics: tuple[str, ...] = PRIVATE_TOPICS) -> PrivateStream:
    stream = venue.connect_private()
    stream.receive(private_auth(venue.server_ms() + 10_000))
    stream.receive(json.dumps({"op": "subscribe", "args": list(topics)}))
    return stream


def topic_of(text: str) -> str:
    return str(obj(json.loads(text))["topic"])


def first_data(texts: tuple[str, ...], topic: str) -> dict[str, object]:
    frame = next(obj(json.loads(text)) for text in texts if topic_of(text) == topic)
    return obj(lst(frame["data"])[0])


def apart(clock: ManualClock) -> None:
    """Keep a burst of writes under the scenario's 10-a-second write lanes."""
    clock.advance_ns(200 * NS_PER_MS)


# =============================================================================================
# order/create is asynchronous (DOC order/create-order; PLAN MV16 ACK_LAG)
# =============================================================================================

ACK: Final = rows(
    DOC_CREATE_ASYNC,
    ("ack-carries-only-the-ids", "ack", 0),
    ("state-absent-inside-the-ack-lag", "absent", 0),
    ("state-present-after-the-ack-lag", "present", 0),
    ("stream-silent-inside-the-ack-lag", "stream", 0),
    ("history-absent-inside-the-ack-lag", "history", 0),
    ("log-accepted-is-not-filled", "log", 0),
) + rows(
    PLAN_MV16 + " ACK_LAG (setting ack_lag_ms, SYNTHETIC: " + DOC_CREATE_ASYNC + " states no time)",
    ("zero-lag-is-still-not-in-the-ack", "zero", 0),
)


@pytest.mark.parametrize("case", ACK, ids=cid)
def test_create_is_asynchronous(case: FidelityCase) -> None:
    settings = with_settings(ack_lag_ms=0) if case.value == "zero" else None
    venue, clock = bybit_world(settings=settings)
    stream = private(venue)
    found = result(post(venue, CREATE, order_body()))
    if case.value in {"ack", "zero"}:
        assert set(found) == {"orderId", "orderLinkId"}
        assert found["orderLinkId"] == ENTRY
        if case.value == "zero":
            assert status(venue, ENTRY) == "Filled"
        return
    if case.value == "log":
        assert (venue.log[-1].phase, venue.log[-1].executed, venue.log[-1].client_id) == (
            "WRITE",
            True,
            ENTRY,
        )
        assert (venue.orders, len(venue.inbox), venue.executions) == ([], 1, [])
        return
    if case.value == "stream":
        assert stream.poll() == ()
        wait_lag(venue, clock)
        assert [topic_of(text) for text in stream.poll()] == [
            "execution",
            "order",
            "position",
            "wallet",
        ]
        return
    if case.value == "history":
        assert listed(query(venue, HISTORY, BTC)) == []
        wait_lag(venue, clock)
        assert [row["orderLinkId"] for row in listed(query(venue, HISTORY, BTC))] == [ENTRY]
        return
    clock.advance_ns((venue.settings.ack_lag_ms - 1) * NS_PER_MS)
    assert status(venue, ENTRY) == ""
    if case.value == "present":
        clock.advance_ns(NS_PER_MS)
        row = by_link(venue, ENTRY)
        assert row is not None
        assert (row["orderId"], row["orderStatus"], row["cumExecQty"], row["avgPrice"]) == (
            found["orderId"],
            "Filled",
            "0.01",
            "82262.7",
        )


# =============================================================================================
# orderLinkId (DOC order/create-order; 110072)
# =============================================================================================

LINK: Final = (
    rows(
        DOC_CREATE_LINK + "; 10001 " + DOC_ERROR,
        ("link-36-characters", "x" * 36, 0),
        ("link-37-characters", "x" * 37, 10001),
        ("link-letters-digits-dash-underscore", "aZ-09_b", 0),
        ("link-dot-refused", "a.b", 10001),
        ("link-colon-refused", "a:b", 10001),
        ("link-non-ascii-refused", "€", 10001),
        ("link-absent-accepted", "", 0),
    )
    + rows(
        DOC_CREATE_LINK + "; 110072 " + DOC_ERROR,
        ("duplicate-of-a-resting-order", "dup:open", 110072),
        ("duplicate-inside-the-ack-lag", "dup:pending", 110072),
        ("duplicate-of-a-filled-order", "dup:filled", 110072),
    )
    + rows(
        SWITCH + "CLOSED_LINK_ID_REUSABLE (default False)",
        ("closed-link-reused", "reuse:filled", 0),
        ("open-link-never-reused", "reuse:open", 110072),
    )
)


@pytest.mark.parametrize("case", LINK, ids=cid)
def test_order_link_id(case: FidelityCase) -> None:
    kind, _, detail = case.value.partition(":")
    venue, clock = bybit_world(switches=BybitSwitches(closed_link_id_reusable=kind == "reuse"))
    if kind not in {"dup", "reuse"}:
        assert ret(post(venue, CREATE, order_body(orderLinkId=case.value or None))) == (
            case.expected
        )
        return
    resting = order_body(timeInForce="GTC", price="82000")
    assert ret(post(venue, CREATE, resting if detail == "open" else order_body())) == 0
    if detail != "pending":
        wait_lag(venue, clock)
        assert status(venue, ENTRY) == ("New" if detail == "open" else "Filled")
    reply = post(venue, CREATE, order_body())
    assert ret(reply) == case.expected
    assert venue.log[-1].executed is (case.expected == 0)


# =============================================================================================
# Market and limit orders (DOC order/create-order; DOC enum)
# =============================================================================================

MARKET_ROWS: Final = (
    rows(
        DOC_CREATE_MARKET,
        ("market-takes-the-best-ask", "buy:0.01", 0),
        ("market-walks-the-ask-levels", "buy:3", 0),
        ("market-is-always-ioc", "gtc", 0),
    )
    + rows(
        DOC_CREATE_MARKET + "; " + DOC_ENUM + " (Cancelled may carry an executed qty)",
        ("market-rest-cancelled-past-the-limit", "thin", 0),
        ("market-nothing-inside-the-limit", "none", 0),
    )
    + rows(
        SWITCH + "MARKET_SLIPPAGE (default RATIO_X: the LIVE instrument's priceLimitRatioX)",
        ("market-without-a-limit-takes-far-levels", "NONE", 0),
    )
)


@pytest.mark.parametrize("case", MARKET_ROWS, ids=cid)
def test_market_is_ioc_inside_the_slippage_limit(case: FidelityCase) -> None:
    kind, _, qty = case.value.partition(":")
    switches = BybitSwitches(market_slippage="NONE" if kind == "NONE" else "RATIO_X")
    venue, clock = bybit_world(
        switches=switches, settings=with_settings(wallet=(("USDT", "100000"),))
    )
    if kind in {"thin", "none", "NONE"}:
        near, far = ("82673.9", "0.01"), ("83907.9", "1")  # 1.005 and 1.02 x the mark
        venue.set_depth("BTCUSDT", bids=(), asks=(near, far) if kind != "none" else (far,))
        qty = "0.05"
    body = order_body(
        orderType="Market",
        price=None,
        timeInForce="GTC" if kind == "gtc" else None,
        qty=qty or "0.01",
    )
    assert ret(post(venue, CREATE, body)) == 0
    wait_lag(venue, clock)
    row = by_link(venue, ENTRY)
    assert row is not None
    assert row["timeInForce"] == "IOC"
    prices = [row["execPrice"] for row in venue.executions]
    expected: dict[str, tuple[object, ...]] = {
        "buy": ("Filled", qty or "0.01"),
        "gtc": ("Filled", "0.01"),
        "thin": ("Cancelled", "0.01"),
        "none": ("Cancelled", "0"),
        "NONE": ("Filled", "0.05"),
    }
    assert (row["orderStatus"], row["cumExecQty"]) == expected[kind]
    if qty == "3":
        assert prices == sorted(prices, key=lambda text: Fraction(str(text)))
        assert len(prices) == 6
    if kind == "none":
        assert (prices, row["rejectReason"]) == ([], "EC_NoImmediateQtyToFill")
    if kind in {"thin", "NONE"}:
        assert prices == (["82673.9"] if kind == "thin" else ["82673.9", "83907.9"])


LIMIT_ROWS: Final = (
    rows(
        DOC_CREATE + " (timeInForce GTC, IOC, FOK); " + DOC_ENUM,
        ("ioc-crossing-fills", "IOC:0.01:82270", 0),
        ("ioc-not-crossing-cancelled-unfilled", "IOC:0.01:82000", 0),
        ("gtc-not-crossing-rests-new", "GTC:0.01:82000", 0),
        ("gtc-partly-crossing-rests-partially-filled", "GTC:2.9:82262.7", 0),
        ("fok-short-cancelled-unfilled", "FOK:2.9:82262.7", 0),
        ("fok-enough-fills", "FOK:2.9:82270", 0),
    )
    + rows(
        DOC_CREATE_POST_ONLY + "; " + DOC_ENUM + " EC_PostOnlyWillTakeLiquidity",
        ("post-only-crossing-acked-then-cancelled", "PostOnly:0.01:82270", 0),
        ("post-only-not-crossing-rests-new", "PostOnly:0.01:82000", 0),
    )
    + rows(
        DOC_CREATE + "; 10001 " + DOC_ERROR,
        ("limit-price-required", "noprice", 10001),
        ("time-in-force-unknown", "tif", 10001),
        ("smp-type-unknown", "smp", 10001),
        ("hedge-position-index-refused", "idx", 10001),
    )
    + rows(
        LIVE + "instruments lotSizeFilter.minNotionalValue; 110094 " + DOC_ERROR,
        ("notional-below-the-minimum", "notional", 110094),
    )
    + rows(
        DOC_ERROR + " 110007 (SYNTHETIC margin arithmetic: qty x price / leverage 5)",
        ("available-balance-short", "margin", 110007),
    )
)
LIMIT_OUTCOME: Final = {
    "ioc-crossing-fills": ("Filled", "0.01", "EC_NoError"),
    "ioc-not-crossing-cancelled-unfilled": ("Cancelled", "0", "EC_NoImmediateQtyToFill"),
    "gtc-not-crossing-rests-new": ("New", "0", "EC_NoError"),
    "gtc-partly-crossing-rests-partially-filled": ("PartiallyFilled", "2.892", "EC_NoError"),
    "fok-short-cancelled-unfilled": ("Cancelled", "0", "EC_CancelForNoFullFill"),
    "fok-enough-fills": ("Filled", "2.9", "EC_NoError"),
    "post-only-crossing-acked-then-cancelled": ("Cancelled", "0", "EC_PostOnlyWillTakeLiquidity"),
    "post-only-not-crossing-rests-new": ("New", "0", "EC_NoError"),
}


@pytest.mark.parametrize("case", LIMIT_ROWS, ids=cid)
def test_limit_orders(case: FidelityCase) -> None:
    venue, clock = bybit_world(settings=with_settings(wallet=(("USDT", "100000"),)))
    if case.value.count(":") == 2:
        tif, qty, price = case.value.split(":")
        assert ret(post(venue, CREATE, order_body(timeInForce=tif, qty=qty, price=price))) == 0
        wait_lag(venue, clock)
        row = by_link(venue, ENTRY)
        assert row is not None
        assert (row["orderStatus"], row["cumExecQty"], row["rejectReason"]) == (
            LIMIT_OUTCOME[case.label]
        )
        return
    changes: dict[str, dict[str, object]] = {
        "noprice": {"price": None},
        "tif": {"timeInForce": "GTD"},
        "smp": {"smpType": "CancelAll"},
        "idx": {"positionIdx": 1},
        "notional": {"symbol": "PUFFERUSDT", "qty": "10", "price": "0.0498"},
        "margin": {"qty": "50", "timeInForce": "GTC", "price": "82000"},
    }
    reply = post(venue, CREATE, order_body(**changes[case.value]))
    assert ret(reply) == case.expected
    assert (venue.log[-1].executed, venue.inbox) == (False, [])


LIMIT_SWITCHES: Final = (
    rows(
        SWITCH + "LIMIT_PRICE_BAND (default RATIO_Y: mark x (1 + priceLimitRatioY); 110003 DOC)",
        ("price-over-the-band-110003", "band:RATIO_Y", 110003),
        ("price-band-off", "band:OFF", 0),
    )
    + rows(
        SWITCH + "PRICE_OFF_TICK (default REFUSE_10001; LIVE priceFilter.tickSize 0.10)",
        ("price-off-the-tick-refused", "tick:REFUSE_10001", 10001),
        ("price-off-the-tick-accepted", "tick:ACCEPT", 0),
    )
    + rows(
        SWITCH + "QTY_OFF_STEP (default TRUNCATE; LIVE qtyStep 0.001; zero is 110017 DOC)",
        ("qty-truncated-to-the-step", "step:TRUNCATE:0.0109", 0),
        ("qty-truncated-to-zero-110017", "step:TRUNCATE:0.0009", 110017),
        ("qty-off-the-step-refused", "step:REFUSE_10001:0.0109", 10001),
    )
)


@pytest.mark.parametrize("case", LIMIT_SWITCHES, ids=cid)
def test_limit_switches(case: FidelityCase) -> None:
    name, choice, *rest = case.value.split(":")
    if name == "band":
        switches = BybitSwitches(limit_price_band="OFF" if choice == "OFF" else "RATIO_Y")
        body = order_body(price="84800")  # above 82262.63 x 1.02
    elif name == "tick":
        switches = BybitSwitches(price_off_tick="ACCEPT" if choice == "ACCEPT" else "REFUSE_10001")
        body = order_body(price="82270.05")
    else:
        switches = BybitSwitches(
            qty_off_step="TRUNCATE" if choice == "TRUNCATE" else "REFUSE_10001"
        )
        body = order_body(qty=rest[0])
    venue, clock = bybit_world(switches=switches)
    assert ret(post(venue, CREATE, body)) == case.expected
    if name == "step" and not case.expected:
        wait_lag(venue, clock)
        row = by_link(venue, ENTRY)
        assert row is not None
        assert (row["qty"], row["cumExecQty"]) == ("0.01", "0.01")


# =============================================================================================
# reduceOnly never grows a position (DOC order/create-order; 110017)
# =============================================================================================

REDUCE: Final = rows(
    DOC_CREATE_REDUCE + "; 110017 " + DOC_ERROR,
    ("reduce-while-flat-110017", "flat", 110017),
    ("reduce-on-the-same-side-110017", "same", 110017),
    ("close-on-trigger-alone-reduces-only", "close_flag", 110017),
    ("reduce-capped-at-the-position", "capped", 0),
    ("resting-reduce-capped-when-the-position-shrinks", "resting", 0),
    ("reduce-with-take-profit-refused", "tpsl", 10001),
) + rows(
    SWITCH + "REDUCE_ONLY_EXCESS (default TRUNCATE)",
    ("reduce-excess-refused", "REJECT_110017", 110017),
)


@pytest.mark.parametrize("case", REDUCE, ids=cid)
def test_reduce_only_never_grows_a_position(case: FidelityCase) -> None:
    switches = BybitSwitches(
        reduce_only_excess="REJECT_110017" if case.value == "REJECT_110017" else "TRUNCATE"
    )
    venue, clock = bybit_world(switches=switches)
    if case.value not in {"flat", "close_flag"}:
        long(venue, "0.02" if case.value == "resting" else "0.01")
    bodies: dict[str, dict[str, object]] = {
        "same": order_body(reduceOnly=True),
        "close_flag": market_sell(reduceOnly=False, closeOnTrigger=True),
        "tpsl": market_sell(takeProfit="90000"),
        "resting": market_sell(orderType="Limit", price="82300", timeInForce="GTC", qty="0.02"),
    }
    reply = post(venue, CREATE, bodies.get(case.value, market_sell(qty="0.05")))
    assert ret(reply) == case.expected
    if case.expected:
        assert venue.inbox == []
        return
    wait_lag(venue, clock)
    if case.value == "resting":
        assert status(venue, "mv16-close") == "New"
        outside = market_sell(reduceOnly=False, qty="0.015", orderLinkId="mv16-out")
        assert ret(post(venue, CREATE, outside)) == 0
        wait_lag(venue, clock)
        venue.fill_resting("mv16-close", "0.02", "82300")
    row = by_link(venue, "mv16-close")
    assert row is not None
    expected = (
        ("Cancelled", "0.02", "0.005", "CancelByReduceOnly")
        if case.value == "resting"
        else ("Filled", "0.01", "0.01", "UNKNOWN")
    )
    assert (row["orderStatus"], row["qty"], row["cumExecQty"], row["cancelType"]) == expected
    position = position_of(venue)
    assert (position["size"], position["side"]) == ("0", "")


# =============================================================================================
# Conditional orders (DOC order/create-order; 110092, 110093, 110009)
# =============================================================================================

CONDITIONAL: Final = (
    rows(
        DOC_CREATE_CONDITIONAL,
        ("untriggered-in-the-stop-store-only", "rest", 0),
        ("falling-fires-on-a-fall", "fall_fires", 0),
        ("falling-holds-on-a-rise", "fall_holds", 0),
        ("rising-fires-on-a-rise", "rise_fires", 0),
        ("mark-trigger-ignores-the-last-price", "by_mark", 0),
        ("last-trigger-follows-the-last-price", "by_last", 0),
        ("no-margin-reserved-before-the-trigger", "no_margin", 0),
        ("short-margin-cancels-at-the-trigger", "margin_short", 0),
        ("close-on-trigger-executes-without-margin", "close_margin", 0),
        ("reduce-only-flat-at-the-trigger-cancelled", "flat_at_trigger", 0),
    )
    + rows(
        DOC_CREATE_CONDITIONAL + "; " + DOC_ENUM + " Deactivated; " + DOC_CANCEL,
        ("cancel-before-the-trigger-deactivates", "cancel", 0),
    )
    + rows(
        INJECT + "a refused trigger (ALGO_REJECT, method TRIGGER); Rejected is " + DOC_ENUM,
        ("algo-reject-at-the-trigger", "reject", 0),
    )
)


def conditional_world(case: FidelityCase) -> tuple[FakeBybit, ManualClock]:
    wallet = (("USDT", "1"),) if case.value == "close_margin" else (("USDT", "10000"),)
    venue, clock = bybit_world(settings=with_settings(wallet=wallet))
    if case.value == "rise_fires":
        venue.seed_position("BTCUSDT", "0.01", side="Sell", entry="82500", mark=MARK)
    elif case.value not in {"no_margin", "margin_short", "flat_at_trigger"}:
        long(venue)
    return venue, clock


def buy_trigger() -> dict[str, object]:
    """A NON-reducing conditional order (the product never sends one; DOC allows it)."""
    return stop_body(
        side="Buy",
        qty="10",
        triggerPrice="83000",
        triggerDirection=1,
        triggerBy="LastPrice",
        reduceOnly=False,
        closeOnTrigger=False,
        smpType="CancelTaker",
    )


@pytest.mark.parametrize("case", CONDITIONAL, ids=cid)
def test_conditional_orders(case: FidelityCase) -> None:
    venue, clock = conditional_world(case)
    body = {
        "rise_fires": stop_body(side="Buy", triggerPrice="85000", triggerDirection=1),
        "by_last": stop_body(triggerBy="LastPrice"),
        "no_margin": buy_trigger(),
        "margin_short": buy_trigger(),
    }.get(case.value, stop_body())
    assert ret(post(venue, CREATE, body)) == 0
    wait_lag(venue, clock)
    row = by_link(venue, STOP, "StopOrder")
    assert row is not None
    assert (row["orderStatus"], row["stopOrderType"]) == ("Untriggered", "Stop")
    if case.value == "rest":
        assert by_link(venue, STOP, "Order") is None
        assert (row["triggerDirection"], row["triggerBy"], row["triggerPrice"]) == (
            2,
            "MarkPrice",
            "80000",
        )
        assert [obj(item)["orderLinkId"] for item in stop_rows(venue)] == [STOP]
        return
    if case.value == "no_margin":
        account = wallet_row(venue)
        assert (account["totalAvailableBalance"], account["totalInitialMargin"]) == ("10000", "0")
        assert (
            ret(post(venue, CREATE, order_body(qty="0.5", timeInForce="GTC", price="82000"))) == 0
        )
        return
    if case.value == "cancel":
        cancel = {"category": "linear", "symbol": "BTCUSDT", "orderLinkId": STOP}
        assert ret(post(venue, CANCEL, cancel)) == 0
        wait_lag(venue, clock)
        found = by_link(venue, STOP, "StopOrder")
        assert found is not None
        assert (found["orderStatus"], found["cancelType"]) == ("Deactivated", "CancelByUser")
        return
    if case.value == "reject":
        venue.faults.append(Fault(FaultKind.ALGO_REJECT))
    moves: dict[str, tuple[dict[str, str], ...]] = {
        "fall_holds": ({"mark": "85000"},),
        "rise_fires": ({"mark": "85000"},),
        "by_mark": ({"last": "79000"}, {"mark": "79999.9"}),
        "by_last": ({"mark": "79000"}, {"last": "80000"}),
        "margin_short": ({"last": "83000"},),
    }
    for index, move in enumerate(moves.get(case.value, ({"mark": "79990"},))):
        venue.move("BTCUSDT", **move)
        if index == 0 and case.value in {"by_mark", "by_last"}:
            assert status(venue, STOP, "StopOrder") == "Untriggered"
    found = by_link(venue, STOP, "StopOrder")
    assert found is not None
    outcome = (found["orderStatus"], found["cancelType"], found["cumExecQty"])
    expected = {
        "fall_holds": ("Untriggered", "UNKNOWN", "0"),
        "margin_short": ("Cancelled", "UNKNOWN", "0"),
        "flat_at_trigger": ("Cancelled", "CancelByReduceOnly", "0"),
        "reject": ("Rejected", "UNKNOWN", "0"),
    }.get(case.value, ("Filled", "UNKNOWN", "0.01" if case.value != "margin_short" else "0"))
    assert outcome == expected
    if case.value == "reject":
        assert venue.faults.pending == []
    size = position_of(venue)["size"]
    assert size == ("0.01" if case.value in {"fall_holds", "reject"} else "0")


CONDITIONAL_REFUSALS: Final = (
    rows(
        DOC_CREATE_CONDITIONAL + "; 10001 " + DOC_ERROR,
        ("trigger-direction-required", "no_direction", 10001),
        ("trigger-by-unknown", "bad_by", 10001),
    )
    + rows(
        DOC_CREATE_CONDITIONAL + "; 110092 / 110093 " + DOC_ERROR,
        ("rising-trigger-below-the-current-110092", "rise_below", 110092),
        ("falling-trigger-above-the-current-110093", "fall_above", 110093),
        ("rising-trigger-at-the-current-110092", "rise_at", 110092),
    )
    + rows(
        DOC_CREATE_CONDITIONAL + "; 110009 " + DOC_ERROR,
        ("tenth-conditional-accepted", "cap:10", 0),
        ("eleventh-conditional-110009", "cap:11", 110009),
        ("conditional-cap-is-per-symbol", "cap:other", 0),
    )
    + rows(
        SWITCH + "CONDITIONAL_CAP_COUNTS_TPSL (default False)",
        ("cap-counts-the-position-tpsl", "cap_tpsl:True", 110009),
        ("cap-ignores-the-position-tpsl", "cap_tpsl:False", 0),
    )
)


@pytest.mark.parametrize("case", CONDITIONAL_REFUSALS, ids=cid)
def test_conditional_refusals(case: FidelityCase) -> None:
    kind, _, detail = case.value.partition(":")
    switches = BybitSwitches(conditional_cap_counts_tpsl=detail == "True")
    venue, clock = bybit_world(switches=switches)
    long(venue)
    venue.seed_position("ETHUSDT", "1", side="Buy", entry="2400", mark="2447.76")
    simple = {
        "no_direction": stop_body(triggerDirection=None),
        "bad_by": stop_body(triggerBy="Index"),
        "rise_below": stop_body(triggerDirection=1),
        "fall_above": stop_body(triggerPrice="85000"),
        "rise_at": stop_body(triggerDirection=1, triggerBy="LastPrice", triggerPrice="82262.7"),
    }
    if kind in simple:
        assert ret(post(venue, CREATE, simple[kind])) == case.expected
        assert venue.inbox == []
        return
    count = 10 if detail in {"11", "other"} else 9
    if kind == "cap_tpsl":
        assert ret(post(venue, TRADING_STOP, level_body(stopLoss="80000", takeProfit="85000"))) == 0
        count = 8
    for index in range(count):
        apart(clock)
        body = stop_body(orderLinkId=f"mv16-cap-{index}", triggerPrice=str(80000 - index))
        assert ret(post(venue, CREATE, body)) == 0
    apart(clock)
    last = stop_body(orderLinkId="mv16-cap-last")
    if detail == "other":
        last = stop_body(symbol="ETHUSDT", triggerPrice="2400", qty="1", orderLinkId="mv16-eth")
    assert ret(post(venue, CREATE, last)) == case.expected


# =============================================================================================
# Position TP/SL and trailing stop (DOC position/trading-stop; tpslMode on create)
# =============================================================================================

TPSL_ROWS: Final = (
    rows(
        DOC_TRADING_STOP + "; 10001 " + DOC_ERROR,
        ("trading-stop-on-a-flat-position-refused", "zero", 10001),
        ("trading-stop-mode-required", "no_mode", 10001),
        ("trading-stop-position-index-required", "no_idx", 10001),
        ("partial-sizes-must-be-equal", "partial_unequal", 10001),
    )
    + rows(
        DOC_TRADING_STOP,
        ("full-stop-loss-is-an-order-and-a-field", "full_sl", 0),
        ("full-stop-loss-closes-the-whole-position", "full_sl_fire", 0),
        ("full-stop-loss-zero-cancels-it", "full_sl_zero", 0),
        ("full-tpsl-qty-follows-the-position", "follow", 0),
        ("closed-position-clears-its-tpsl", "cleared", 0),
        ("flipped-position-clears-the-old-sides-tpsl", "flipped", 0),
        ("trailing-is-a-field-and-an-order", "ts_set", 0),
        ("trailing-zero-cancels-it", "ts_zero", 0),
        ("trailing-follows-the-high-and-fires", "ts_fire", 0),
        ("trailing-arms-at-the-active-price", "ts_arm", 0),
        ("trailing-keeps-the-fixed-stop", "ts_keeps", 0),
        ("partial-adds-a-sized-order", "partial", 0),
    )
    + rows(
        DOC_CREATE_TPSL,
        ("attached-full-tpsl-after-the-fill", "attach_full", 0),
        ("attached-partial-tpsl-has-the-filled-qty", "attach_partial", 0),
    )
    + rows(
        DOC_CREATE_TPSL + "; 10001 " + DOC_ERROR,
        ("attached-full-limit-refused", "attach_full_limit", 10001),
        ("attached-mode-unknown-refused", "attach_mode", 10001),
    )
)


def tpsl_world(case: FidelityCase) -> tuple[FakeBybit, ManualClock]:
    venue, clock = bybit_world()
    if case.value != "zero" and not case.value.startswith("attach"):
        long(venue)
    return venue, clock


def check_level_refusal(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock
    body = {
        "zero": level_body(stopLoss="80000"),
        "no_mode": level_body(tpslMode=None, stopLoss="80000"),
        "no_idx": level_body(positionIdx=None, stopLoss="80000"),
        "partial_unequal": level_body(
            tpslMode="Partial", stopLoss="80000", slSize="0.004", takeProfit="85000", tpSize="0.005"
        ),
    }[case.value]
    assert ret(post(venue, TRADING_STOP, body)) == case.expected
    assert [row for row in venue.orders if row.conditional] == []


def check_full_stop(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock
    changes = {"takeProfit": "85000"} if case.value == "full_sl_fire" else {}
    body = level_body(stopLoss="80000", slTriggerBy="MarkPrice", **changes)
    assert ret(post(venue, TRADING_STOP, body)) == 0
    row = tpsl(venue, "StopLoss")
    assert (row["orderStatus"], row["tpslMode"], row["qty"], row["triggerDirection"]) == (
        "Untriggered",
        "Full",
        "0.01",
        2,
    )
    assert position_of(venue)["stopLoss"] == "80000"
    if case.value == "full_sl_zero":
        assert ret(post(venue, TRADING_STOP, level_body(stopLoss="0"))) == 0
        assert (tpsl(venue, "StopLoss")["orderStatus"], position_of(venue)["stopLoss"]) == (
            "Deactivated",
            "0",
        )
    if case.value == "full_sl_fire":
        venue.move("BTCUSDT", mark="79990")
        assert (tpsl(venue, "StopLoss")["orderStatus"], tpsl(venue, "StopLoss")["cumExecQty"]) == (
            "Filled",
            "0.01",
        )
        take = tpsl(venue, "TakeProfit")
        assert (take["orderStatus"], take["cancelType"]) == ("Deactivated", "CancelByTpSlTsClear")
        assert position_of(venue)["size"] == "0"


def check_follow_and_clear(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    body = level_body(stopLoss="80000", slTriggerBy="MarkPrice", trailingStop="100")
    assert ret(post(venue, TRADING_STOP, body)) == 0
    if case.value == "follow":
        assert ret(post(venue, CREATE, order_body())) == 0
        wait_lag(venue, clock)
        assert (tpsl(venue, "StopLoss")["qty"], tpsl(venue, "TrailingStop")["qty"]) == (
            "0.02",
            "0.02",
        )
        return
    if case.value == "flipped":  # one Market sell of 0.03 turns the long 0.01 into a short 0.02
        venue.set_depth("BTCUSDT", bids=(("82262.6", "1"),), asks=())
        assert ret(post(venue, CREATE, market_sell(reduceOnly=False, qty="0.03"))) == 0
    else:
        assert ret(post(venue, CREATE, market_sell())) == 0
    wait_lag(venue, clock)
    for kind in ("StopLoss", "TrailingStop"):
        row = tpsl(venue, kind)
        assert (row["orderStatus"], row["cancelType"]) == ("Deactivated", "CancelByTpSlTsClear")
    position = position_of(venue)
    size, side = ("0.02", "Sell") if case.value == "flipped" else ("0", "")
    assert (position["size"], position["side"]) == (size, side)
    assert (position["stopLoss"], position["trailingStop"]) == ("0", "0")


def check_trailing(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock
    if case.value == "ts_keeps":
        assert ret(post(venue, TRADING_STOP, level_body(stopLoss="80000"))) == 0
    active = {"activePrice": "82500"} if case.value == "ts_arm" else {}
    assert ret(post(venue, TRADING_STOP, level_body(trailingStop="100", **active))) == 0
    row = tpsl(venue, "TrailingStop")
    assert (row["orderStatus"], row["tpslMode"], row["side"]) == ("Untriggered", "Full", "Sell")
    assert position_of(venue)["trailingStop"] == "100"
    if case.value == "ts_set":
        assert row["triggerPrice"] == "82162.7"  # the LIVE last price 82262.70 less 100
    elif case.value == "ts_zero":
        assert ret(post(venue, TRADING_STOP, level_body(trailingStop="0"))) == 0
        assert (tpsl(venue, "TrailingStop")["orderStatus"], position_of(venue)["trailingStop"]) == (
            "Deactivated",
            "0",
        )
    elif case.value == "ts_keeps":
        assert (tpsl(venue, "StopLoss")["orderStatus"], position_of(venue)["stopLoss"]) == (
            "Untriggered",
            "80000",
        )
    elif case.value == "ts_fire":
        venue.move("BTCUSDT", last="82400")
        venue.move("BTCUSDT", last="82310")
        assert tpsl(venue, "TrailingStop")["triggerPrice"] == "82300"
        assert tpsl(venue, "TrailingStop")["orderStatus"] == "Untriggered"
        venue.move("BTCUSDT", last="82300")
        assert tpsl(venue, "TrailingStop")["orderStatus"] == "Filled"
        assert position_of(venue)["size"] == "0"
    else:
        assert row["triggerPrice"] == "82500"
        venue.move("BTCUSDT", last="82450")
        assert tpsl(venue, "TrailingStop")["triggerPrice"] == "82500"
        venue.move("BTCUSDT", last="82500")
        assert tpsl(venue, "TrailingStop")["triggerPrice"] == "82400"
        venue.move("BTCUSDT", last="82400")
        assert tpsl(venue, "TrailingStop")["orderStatus"] == "Filled"


def check_partial(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    del clock, case
    body = level_body(tpslMode="Partial", stopLoss="80000", slSize="0.004")
    assert ret(post(venue, TRADING_STOP, body)) == 0
    row = tpsl(venue, "PartialStopLoss")
    assert (row["qty"], row["tpslMode"], row["orderStatus"]) == ("0.004", "Partial", "Untriggered")
    assert position_of(venue)["stopLoss"] == "0"


def check_attached(venue: FakeBybit, clock: ManualClock, case: FidelityCase) -> None:
    changes: dict[str, dict[str, object]] = {
        "attach_full": {"stopLoss": "80000", "tpslMode": "Full", "slTriggerBy": "MarkPrice"},
        "attach_partial": {
            "stopLoss": "80000",
            "tpslMode": "Partial",
            "slOrderType": "Limit",
            "slLimitPrice": "79900",
        },
        "attach_full_limit": {
            "stopLoss": "80000",
            "tpslMode": "Full",
            "slOrderType": "Limit",
            "slLimitPrice": "79900",
        },
        "attach_mode": {"stopLoss": "80000", "tpslMode": "Half"},
    }
    if case.value == "attach_partial":
        venue.set_depth("BTCUSDT", bids=(), asks=(("82262.7", "0.004"),))
    assert ret(post(venue, CREATE, order_body(**changes[case.value]))) == case.expected
    if case.expected:
        return
    wait_lag(venue, clock)
    if case.value == "attach_full":
        row = tpsl(venue, "StopLoss")
        assert (row["qty"], row["tpslMode"], position_of(venue)["stopLoss"]) == (
            "0.01",
            "Full",
            "80000",
        )
        return
    row = tpsl(venue, "PartialStopLoss")
    assert (row["qty"], row["orderType"], row["price"], row["tpslMode"]) == (
        "0.004",
        "Limit",
        "79900",
        "Partial",
    )


TPSL_CHECKS: Final = {
    "zero": check_level_refusal,
    "no_mode": check_level_refusal,
    "no_idx": check_level_refusal,
    "partial_unequal": check_level_refusal,
    "full_sl": check_full_stop,
    "full_sl_fire": check_full_stop,
    "full_sl_zero": check_full_stop,
    "follow": check_follow_and_clear,
    "cleared": check_follow_and_clear,
    "flipped": check_follow_and_clear,
    "ts_set": check_trailing,
    "ts_zero": check_trailing,
    "ts_fire": check_trailing,
    "ts_arm": check_trailing,
    "ts_keeps": check_trailing,
    "partial": check_partial,
    "attach_full": check_attached,
    "attach_partial": check_attached,
    "attach_full_limit": check_attached,
    "attach_mode": check_attached,
}


@pytest.mark.parametrize("case", TPSL_ROWS, ids=cid)
def test_position_tpsl_and_trailing(case: FidelityCase) -> None:
    venue, clock = tpsl_world(case)
    TPSL_CHECKS[case.value](venue, clock, case)


TPSL_SWITCHES: Final = (
    rows(
        SWITCH + "TPSL_SIDE_CHECK (default True)",
        ("stop-above-a-long-refused", "side:True", 10001),
        ("stop-above-a-long-unchecked", "side:False", 0),
    )
    + rows(
        SWITCH + "PARTIAL_SIZE_REQUIRED (default True)",
        ("partial-size-missing-refused", "size:True", 10001),
        ("partial-size-defaults-to-the-position", "size:False", 0),
    )
    + rows(
        SWITCH + "TRAILING_OFF_TICK (default ACCEPT; LIVE tickSize 0.10)",
        ("trailing-off-the-tick-accepted", "tick:ACCEPT", 0),
        ("trailing-off-the-tick-refused", "tick:REFUSE_10001", 10001),
    )
    + rows(
        SWITCH + "TRAILING_PRICE (default LastPrice)",
        ("trailing-follows-the-mark", "price:MarkPrice", 0),
    )
)


@pytest.mark.parametrize("case", TPSL_SWITCHES, ids=cid)
def test_tpsl_switches(case: FidelityCase) -> None:
    name, _, choice = case.value.partition(":")
    if name == "side":
        switches = BybitSwitches(tpsl_side_check=choice == "True")
        body = level_body(stopLoss="83000")
    elif name == "size":
        switches = BybitSwitches(partial_size_required=choice == "True")
        body = level_body(tpslMode="Partial", stopLoss="80000")
    elif name == "tick":
        switches = BybitSwitches(
            trailing_off_tick="ACCEPT" if choice == "ACCEPT" else "REFUSE_10001"
        )
        body = level_body(trailingStop="100.05")
    else:
        switches = BybitSwitches(trailing_price="MarkPrice")
        body = level_body(trailingStop="100")
    venue, _ = bybit_world(switches=switches)
    long(venue)
    assert ret(post(venue, TRADING_STOP, body)) == case.expected
    if name == "size" and not case.expected:
        assert tpsl(venue, "PartialStopLoss")["qty"] == "0.01"
    if name == "price":
        assert tpsl(venue, "TrailingStop")["triggerPrice"] == "82162.63"
        venue.move("BTCUSDT", mark="82400")
        venue.move("BTCUSDT", last="80000")
        assert tpsl(venue, "TrailingStop")["orderStatus"] == "Untriggered"
        venue.move("BTCUSDT", mark="82300")
        assert tpsl(venue, "TrailingStop")["orderStatus"] == "Filled"


# =============================================================================================
# set-leverage and cancel (DOC position/leverage; DOC order/cancel-order)
# =============================================================================================

LEVERAGE_ROWS: Final = (
    rows(
        DOC_LEVERAGE + "; 10001 " + DOC_ERROR,
        ("set-leverage-result-is-empty", "10:10", 0),
        ("buy-and-sell-leverage-must-match", "10:12", 10001),
        ("leverage-over-the-maximum", "151:151", 10001),
        ("leverage-zero", "0:0", 10001),
        ("position-row-shows-the-leverage", "position", 0),
    )
    + rows(
        DOC_LEVERAGE + "; 110043 " + DOC_ERROR,
        ("unchanged-leverage-110043", "5:5", 110043),
    )
    + rows(
        DOC_ERROR + " 110007 with the SYNTHETIC margin arithmetic",
        ("leverage-sets-the-margin", "margin", 110007),
    )
)


@pytest.mark.parametrize("case", LEVERAGE_ROWS, ids=cid)
def test_set_leverage(case: FidelityCase) -> None:
    venue, _ = bybit_world()
    pair = {"position": "10:10", "margin": "1:1"}.get(case.value, case.value)
    buy, sell = pair.split(":")
    if case.value == "position":
        long(venue)
    if case.value == "margin":
        assert ret(post(venue, CREATE, order_body(qty="0.5", orderLinkId="mv16-a"))) == 0
    body = {"category": "linear", "symbol": "BTCUSDT", "buyLeverage": buy, "sellLeverage": sell}
    reply = post(venue, SET_LEVERAGE, body)
    assert ret(reply) == (0 if case.value == "margin" else case.expected)
    if case.value == "position":
        assert position_of(venue)["leverage"] == "10"
    if case.value == "margin":
        assert ret(post(venue, CREATE, order_body(qty="0.5", orderLinkId="mv16-b"))) == (
            case.expected
        )
    if case.value == "10:10":
        assert result(reply) == {}


CANCEL_ROWS: Final = (
    rows(
        DOC_CANCEL,
        ("cancel-acked-then-cancelled-later", "link", 0),
        ("cancel-by-order-id", "id", 0),
        ("order-id-is-processed-first", "both", 0),
        ("cancel-needs-an-id", "none", 10001),
    )
    + rows(
        DOC_CANCEL + "; 110001 " + DOC_ERROR,
        ("cancel-of-an-unknown-order-110001", "unknown", 110001),
    )
    + rows(
        SWITCH + "CANCEL_FINISHED_CODE (default 110001)",
        ("cancel-of-a-filled-order", "filled:110001", 110001),
        ("cancel-of-a-filled-order-110008", "filled:110008", 110008),
    )
    + rows(
        SWITCH + "CANCEL_PENDING_CODE (default 110079)",
        ("cancel-inside-the-ack-lag", "pending:110079", 110079),
    )
)


@pytest.mark.parametrize("case", CANCEL_ROWS, ids=cid)
def test_cancel_order(case: FidelityCase) -> None:
    kind, _, code = case.value.partition(":")
    switches = BybitSwitches(cancel_finished_code=int(code) if kind == "filled" else 110001)
    venue, clock = bybit_world(switches=switches)
    resting = order_body(timeInForce="GTC", price="82000")
    first = result(post(venue, CREATE, order_body() if kind == "filled" else resting))
    if kind != "pending":
        wait_lag(venue, clock)
    if kind == "both":
        assert ret(post(venue, CREATE, resting | {"orderLinkId": "mv16-b"})) == 0
        wait_lag(venue, clock)
    targets: dict[str, dict[str, object]] = {
        "id": {"orderId": first["orderId"]},
        "both": {"orderId": first["orderId"], "orderLinkId": "mv16-b"},
        "none": {},
        "unknown": {"orderLinkId": "mv16-nothing"},
    }
    target = targets.get(kind, {"orderLinkId": ENTRY})
    reply = post(venue, CANCEL, {"category": "linear", "symbol": "BTCUSDT", **target})
    assert ret(reply) == case.expected
    if case.expected:
        return
    assert result(reply) == {"orderId": first["orderId"], "orderLinkId": ENTRY}
    assert status(venue, ENTRY) == "New"
    wait_lag(venue, clock)
    row = by_link(venue, ENTRY)
    assert row is not None
    assert (row["orderStatus"], row["cancelType"]) == ("Cancelled", "CancelByUser")
    if kind == "both":
        assert status(venue, "mv16-b") == "New"


# =============================================================================================
# The write pipeline: signing, permissions, JSON, lanes and faults (MV11 rules on a write)
# =============================================================================================

PIPELINE: Final = (
    rows(
        DOC_GUIDE + " (POST: the JSON body exactly as sent is signed)",
        ("signed-body-accepted", "ok", 0),
        ("body-changed-after-signing-10004", "changed", 10004),
        ("timestamp-past-the-window-10002", "late", 10002),
    )
    + rows(
        DOC_APIKEY + " readOnly; 10005 " + DOC_ERROR,
        ("read-only-key-10005", "read_only", 10005),
    )
    + rows(
        SWITCH + "WRITE_PERMISSION_BY_NAME (default True; DOC permission names)",
        ("order-write-needs-order", "perm:True", 10005),
        ("permission-map-off", "perm:False", 0),
    )
    + rows(
        SWITCH + "JSON_TYPES_STRICT (default True; DOC parameter types)",
        ("string-position-index-refused", "json:True", 10001),
        ("string-position-index-coerced", "json:False", 0),
    )
    + rows(
        DOC_CREATE + " (a JSON object body); 10001 " + DOC_ERROR,
        ("body-not-json-10001", "not_json", 10001),
    )
    + rows(
        DOC_RATE_API + " (the write lanes as scenario values: 10 a second)",
        ("eleventh-create-in-a-second-10006", "rate", 10006),
    )
    + rows(
        INJECT + "a lost or failed answer AFTER the venue executed the write",
        ("answer-dropped-after-execution", "DROP_RESPONSE", -1),
        ("server-error-after-execution", "ERROR_1006", 10016),
        ("http-503-after-execution", "HTTP_503_UNKNOWN", 503),
    )
    + rows(
        INJECT + "the " + DOC_RATE_IP + " ban on a write",
        ("ban-refuses-the-write", "BAN_418", 403),
    )
    + rows(
        SWITCH + "MAINTENANCE_REPLY (default HTTP_503) on a write",
        ("maintenance-refuses-the-write", "MAINTENANCE", 503),
    )
    + rows(
        PLAN_MV16 + ": order/amend is not modelled (the product never sends it): SYNTHETIC 404",
        ("amend-is-not-modelled", "amend", 404),
    )
)
_EXECUTED_FAULTS: Final = frozenset({"DROP_RESPONSE", "ERROR_1006", "HTTP_503_UNKNOWN"})


def pipeline_world(case: FidelityCase) -> tuple[FakeBybit, ManualClock]:
    name, _, choice = case.value.partition(":")
    if name == "read_only":
        key = replace(synthetic_key(), read_only=1)
        return bybit_world(settings=with_settings(key=key))
    if name == "perm":
        key = replace(synthetic_key(), permissions=(("ContractTrade", ("Position",)),))
        switches = BybitSwitches(write_permission_by_name=choice == "True")
        return bybit_world(switches=switches, settings=with_settings(key=key))
    if name == "json":
        return bybit_world(switches=BybitSwitches(json_types_strict=choice == "True"))
    return bybit_world()


@pytest.mark.parametrize("case", PIPELINE, ids=cid)
def test_write_pipeline(case: FidelityCase) -> None:  # noqa: PLR0912 - one branch per row
    venue, clock = pipeline_world(case)
    name = case.value.partition(":")[0]
    request = signed_post(CREATE, order_body(), timestamp_ms=venue.server_ms())
    if name == "changed":
        request = replace(request, body=request.body.replace(b'"0.01"', b'"0.02"'))
    elif name == "late":
        request = signed_post(CREATE, order_body(), timestamp_ms=venue.server_ms() - 5001)
    elif name == "json":
        request = signed_post(CREATE, order_body(positionIdx="0"), timestamp_ms=venue.server_ms())
    elif name == "not_json":
        request = signed_post(CREATE, b"category=linear", timestamp_ms=venue.server_ms())
    elif name == "amend":
        request = signed_post("/v5/order/amend", order_body(), timestamp_ms=venue.server_ms())
    elif name == "rate":
        for index in range(10):
            assert ret(post(venue, CREATE, order_body(orderLinkId=f"mv16-r{index}"))) == 0
    elif name in {"BAN_418", "MAINTENANCE"} | _EXECUTED_FAULTS:
        venue.faults.append(Fault(FaultKind(name), path=CREATE))
    if case.expected == -1:
        with pytest.raises(WireFaultError):
            venue.handle(request)
    else:
        reply = venue.handle(request)
        if case.expected in {403, 404, 503}:
            assert (reply.status, reply.body) == (case.expected, b"")
        else:
            assert (reply.status, ret(reply)) == (200, case.expected)
    executed = case.expected == 0 or name in _EXECUTED_FAULTS
    assert venue.log[-1].executed is executed
    assert venue.log[-1].phase == ("READ" if name == "amend" else "WRITE")
    if name in {"BAN_418", "MAINTENANCE"}:
        clock.advance_ns(3_600 * NS_PER_S)  # past the ban and the scripted maintenance hour
    wait_lag(venue, clock)
    assert status(venue, ENTRY) == ("Filled" if executed and name != "rate" else "")


# =============================================================================================
# The stores read back after writes (DOC open-order, order-list, execution, position, wallet)
# =============================================================================================

READ_BACK: Final = (
    rows(
        DOC_OPEN_ONLY,
        ("realtime-lists-open-orders-only", "open_only", 0),
        ("realtime-open-only-1-lists-closed-orders", "closed", 0),
        ("realtime-by-link-has-any-status", "by_link", 0),
        ("realtime-newest-first", "newest", 0),
    )
    + rows(DOC_OPEN_ORDER_PRIORITY, ("realtime-order-id-wins-over-order-link-id", "id_wins", 0))
    + rows(
        DOC_ORDER_RETENTION,
        ("history-lists-closed-orders", "history", 0),
        ("unfilled-cancel-kept-24-hours", "retention", 0),
        ("partly-filled-cancel-kept-after-24-hours", "partial_kept", 0),
        ("history-default-window-is-7-days", "window", 0),
    )
    + rows(
        SWITCH + "HISTORY_INCLUDES_OPEN (default False)",
        ("history-with-open-orders", "history_open", 0),
    )
    + rows(
        DOC_EXECUTION + "; " + DOC_WS_EXECUTION + " (the row names)",
        ("execution-list-rows", "executions", 0),
    )
    + rows(DOC_POSITION_FIELDS, ("position-trade-mode-is-always-0", "trade_mode", 0))
    + rows(
        DOC_WALLET + " (MV16: the margin of positions and open orders, SYNTHETIC arithmetic)",
        ("wallet-margin-and-available", "wallet", 0),
    )
)


def resting_and_filled(venue: FakeBybit, clock: ManualClock) -> None:
    assert ret(post(venue, CREATE, order_body(orderLinkId="mv16-filled"))) == 0
    apart(clock)
    resting = order_body(timeInForce="GTC", price="82000", orderLinkId="mv16-resting")
    assert ret(post(venue, CREATE, resting)) == 0
    wait_lag(venue, clock)


def links(found: list[dict[str, object]]) -> list[object]:
    return [row["orderLinkId"] for row in found]


@pytest.mark.parametrize("case", READ_BACK, ids=cid)
def test_reads_after_writes(case: FidelityCase) -> None:
    switches = BybitSwitches(history_includes_open=case.value == "history_open")
    venue, clock = bybit_world(
        switches=switches, settings=with_settings(wallet=(("USDT", "100000"),))
    )
    if case.value in {"retention", "partial_kept"}:
        qty, price = ("2.9", "82262.7") if case.value == "partial_kept" else ("0.01", "82000")
        body = order_body(timeInForce="GTC", qty=qty, price=price)
        assert ret(post(venue, CREATE, body)) == 0
        wait_lag(venue, clock)
        cancel = {"category": "linear", "symbol": "BTCUSDT", "orderLinkId": ENTRY}
        assert ret(post(venue, CANCEL, cancel)) == 0
        wait_lag(venue, clock)
        assert links(listed(query(venue, HISTORY, BTC))) == [ENTRY]
        clock.advance_ns((DAY_MS + 1) * NS_PER_MS)
        kept = [ENTRY] if case.value == "partial_kept" else []
        assert links(listed(query(venue, HISTORY, BTC))) == kept
        return
    if case.value == "executions":
        assert (
            ret(post(venue, CREATE, order_body(orderType="Market", price=None, qty="2.893"))) == 0
        )
        wait_lag(venue, clock)
        found = listed(query(venue, EXECUTIONS, BTC))
        assert [row["execQty"] for row in found] == ["0.001", "2.892"]
        assert set(found[0]) >= {
            "symbol",
            "orderId",
            "orderLinkId",
            "side",
            "execFee",
            "execId",
            "execPrice",
            "execQty",
            "execType",
            "execTime",
            "isMaker",
            "seq",
        }
        fills = asyncio.run(
            recon(venue).fills_since(
                InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT"),
                venue.server_ms() - 60_000,
                until_ms=venue.server_ms(),
                deadline_ns=DEADLINE,
            )
        )
        assert fills.snapshot is not None
        assert sorted(fill.quantity for fill in fills.snapshot) == [
            Decimal("0.001"),
            Decimal("2.892"),
        ]
        return
    if case.value == "trade_mode":
        long(venue)
        assert venue.margin_mode == "ISOLATED_MARGIN"
        assert position_of(venue)["tradeMode"] == 0
        assert venue.positions["BTCUSDT"].stream_row()["tradeMode"] == 0
        return
    if case.value == "wallet":
        body = order_body(timeInForce="GTC", price="82000", qty="0.5")
        assert ret(post(venue, CREATE, body)) == 0
        wait_lag(venue, clock)
        account = wallet_row(venue)
        coin = obj(lst(account["coin"])[0])
        assert (account["totalAvailableBalance"], coin["totalOrderIM"]) == ("91800", "8200")
        return
    resting_and_filled(venue, clock)
    if case.value == "newest":
        apart(clock)
        later = order_body(timeInForce="GTC", price="81990", orderLinkId="mv16-later")
        assert ret(post(venue, CREATE, later)) == 0
        wait_lag(venue, clock)
    if case.value == "window":
        clock.advance_ns(8 * DAY_MS * NS_PER_MS)
        assert listed(query(venue, HISTORY, BTC)) == []
        start = str(venue.orders[0].created_ms)
        assert links(listed(query(venue, HISTORY, (*BTC, ("startTime", start))))) == ["mv16-filled"]
        return
    found = {
        "open_only": lambda: realtime(venue),
        "closed": lambda: realtime(venue, ("openOnly", "1")),
        "by_link": lambda: realtime(venue, ("orderLinkId", "mv16-filled")),
        "newest": lambda: realtime(venue),
        "id_wins": lambda: realtime(
            venue,
            ("orderId", next(row.order_id for row in venue.orders if row.link_id == "mv16-filled")),
            ("orderLinkId", "mv16-resting"),
        ),
        "history": lambda: listed(query(venue, HISTORY, BTC)),
        "history_open": lambda: listed(query(venue, HISTORY, BTC)),
    }[case.value]()
    expected = {
        "open_only": ["mv16-resting"],
        "closed": ["mv16-filled"],
        "by_link": ["mv16-filled"],
        "newest": ["mv16-later", "mv16-resting"],
        "id_wins": ["mv16-filled"],
        "history": ["mv16-filled"],
        "history_open": ["mv16-resting", "mv16-filled"],
    }[case.value]
    assert links(found) == expected


# =============================================================================================
# The private stream (DOC v5/ws/connect; DOC v5/websocket/private/*)
# =============================================================================================

PRIVATE: Final = (
    rows(
        DOC_WS_PRIVATE,
        ("auth-success-form", "auth", 0),
        ("auth-wrong-signature-refused", "bad_sign", 1),
        ("auth-expires-in-the-past-refused", "expired", 1),
        ("auth-unknown-key-refused", "bad_key", 1),
        ("private-pong-form", "pong", 0),
        ("idle-cut-after-10-minutes", "idle", 0),
        ("ping-keeps-it-open", "ping_alive", 0),
    )
    + rows(
        SWITCH + "SUBSCRIBE_BEFORE_AUTH_REFUSED (default True; the refusal form is SYNTHETIC)",
        ("subscribe-before-auth-refused", "early:True", 1),
        ("subscribe-before-auth-allowed", "early:False", 0),
    )
    + rows(
        DOC_WS_ORDER + "; " + DOC_WS_EXECUTION + "; " + DOC_WS_POSITION + "; " + DOC_WS_WALLET,
        ("unknown-private-topic-refused", "bad_topic", 1),
        ("no-snapshot-on-subscribe", "no_snapshot", 0),
        ("frame-envelope-and-order-fields", "order_fields", 0),
        ("execution-fields", "exec_fields", 0),
        ("position-fields-entry-price-trade-mode-0", "position_fields", 0),
        ("wallet-pushed-after-a-fill", "wallet", 0),
        ("only-the-subscribed-topics", "subset", 0),
    )
    + rows(
        PLAN_MV16 + ": duplicate Filled messages are possible (FakeBybit.redeliver)",
        ("filled-message-redelivered", "redeliver", 0),
    )
    + rows(
        "E6 stream fault injection (faults.py) on the private stream",
        ("private-stream-dup", "STREAM_DUP", 0),
        ("private-stream-drop", "STREAM_DROP", 0),
    )
)
DOC_ORDER_FIELDS: Final = frozenset(
    {
        "category",
        "orderId",
        "orderLinkId",
        "symbol",
        "price",
        "qty",
        "side",
        "positionIdx",
        "orderStatus",
        "createType",
        "cancelType",
        "rejectReason",
        "avgPrice",
        "leavesQty",
        "cumExecQty",
        "cumExecValue",
        "cumExecFee",
        "timeInForce",
        "orderType",
        "stopOrderType",
        "triggerPrice",
        "tpslMode",
        "triggerDirection",
        "triggerBy",
        "reduceOnly",
        "closeOnTrigger",
        "smpType",
        "createdTime",
        "updatedTime",
    }
)
DOC_EXECUTION_FIELDS: Final = frozenset(
    {
        "category",
        "symbol",
        "orderId",
        "orderLinkId",
        "side",
        "orderPrice",
        "orderQty",
        "leavesQty",
        "orderType",
        "stopOrderType",
        "execFee",
        "execId",
        "execPrice",
        "execQty",
        "execPnl",
        "execType",
        "execValue",
        "execTime",
        "isMaker",
        "feeRate",
        "markPrice",
        "closedSize",
        "seq",
    }
)


def fill_frames(venue: FakeBybit, clock: ManualClock, stream: PrivateStream) -> tuple[str, ...]:
    assert ret(post(venue, CREATE, order_body())) == 0
    wait_lag(venue, clock)
    return stream.poll()


def check_auth(venue: FakeBybit, case: FidelityCase) -> None:
    stream = venue.connect_private()
    stamp = venue.server_ms()
    frame = {
        "auth": private_auth(stamp + 10_000),
        "bad_sign": private_auth(stamp + 10_000, secret=b"SYNTHETIC_WRONG"),
        "expired": private_auth(stamp),
        "bad_key": private_auth(stamp + 10_000, api_key="SYNTHETIC_OTHER"),
    }[case.value]
    (answer,) = [obj(json.loads(text)) for text in stream.receive(frame)]
    assert list(answer) == ["success", "ret_msg", "op", "conn_id"]
    assert (answer["success"], answer["op"]) == (case.expected == 0, "auth")
    if case.expected == 0:
        assert answer["ret_msg"] == ""
    (subscribed,) = [
        obj(json.loads(text)) for text in stream.receive('{"op":"subscribe","args":["order"]}')
    ]
    assert subscribed["success"] is (case.expected == 0)


@pytest.mark.parametrize("case", PRIVATE, ids=cid)
def test_private_stream(case: FidelityCase) -> None:  # noqa: C901, PLR0912, PLR0915 - one per row
    kind, _, choice = case.value.partition(":")
    switches = BybitSwitches(subscribe_before_auth_refused=choice != "False")
    venue, clock = bybit_world(switches=switches)
    if kind in {"auth", "bad_sign", "expired", "bad_key"}:
        check_auth(venue, case)
        return
    if kind == "early":
        stream = venue.connect_private()
        (answer,) = [
            obj(json.loads(text)) for text in stream.receive('{"op":"subscribe","args":["order"]}')
        ]
        assert answer["success"] is (case.expected == 0)
        return
    stream = private(venue, ("order",) if kind == "subset" else PRIVATE_TOPICS)
    if kind == "bad_topic":
        (answer,) = [
            obj(json.loads(text)) for text in stream.receive('{"op":"subscribe","args":["orders"]}')
        ]
        assert (answer["success"], answer["ret_msg"]) == (
            False,
            "error:handler not found,topic:orders",
        )
        return
    if kind == "pong":
        (pong,) = [obj(json.loads(text)) for text in stream.receive('{"req_id":"p1","op":"ping"}')]
        assert list(pong) == ["req_id", "op", "args", "conn_id"]
        assert (pong["op"], pong["args"]) == ("pong", [str(venue.server_ms())])
        return
    if kind in {"idle", "ping_alive"}:
        clock.advance_ns(500 * NS_PER_S)
        if kind == "ping_alive":
            stream.receive('{"op":"ping"}')
        clock.advance_ns(100 * NS_PER_S)
        stream.poll()
        assert stream.closed is (kind == "idle")
        return
    if kind == "no_snapshot":
        assert stream.poll() == ()
        long(venue)
        assert stream.poll() == ()
        return
    if kind in {"STREAM_DUP", "STREAM_DROP"}:
        venue.faults.append(Fault(FaultKind(kind), path=PRIVATE_PATH))
    texts = fill_frames(venue, clock, stream)
    frames = [obj(json.loads(text)) for text in texts]
    names = [str(frame["topic"]) for frame in frames]
    if kind == "STREAM_DUP":
        assert names == ["execution", "execution", "order", "position", "wallet"]
    elif kind == "STREAM_DROP":
        assert names == ["order", "position", "wallet"]
    elif kind == "subset":
        assert names == ["order"]
    elif kind == "order_fields":
        assert all(list(frame) == ["id", "topic", "creationTime", "data"] for frame in frames)
        row = first_data(texts, "order")
        assert set(row) >= DOC_ORDER_FIELDS
        assert (row["category"], row["orderStatus"], row["reduceOnly"]) == (
            "linear",
            "Filled",
            False,
        )
    elif kind == "exec_fields":
        row = first_data(texts, "execution")
        assert set(row) >= DOC_EXECUTION_FIELDS
        assert (row["execType"], row["isMaker"], row["leavesQty"]) == ("Trade", False, "0")
    elif kind == "position_fields":
        row = first_data(texts, "position")
        assert "avgPrice" not in row
        assert (row["entryPrice"], row["size"], row["tradeMode"], row["positionIdx"]) == (
            "82262.7",
            "0.01",
            0,
            0,
        )
    elif kind == "wallet":
        account = first_data(texts, "wallet")
        coin = obj(lst(account["coin"])[0])
        expected = Fraction(10000) - Fraction("0.01") * Fraction("82262.7") * Fraction("0.00055")
        assert Fraction(str(coin["walletBalance"])) == expected
    else:
        venue.redeliver("execution")
        again = stream.poll()
        (repeat,) = [obj(json.loads(text)) for text in again]
        original = next(frame for frame in frames if frame["topic"] == "execution")
        assert repeat["id"] != original["id"]
        assert repeat["data"] == original["data"]


# =============================================================================================
# The REAL product write path against FakeBybit (MV17 face, SafeBox build + SI4 signer, recon)
# =============================================================================================


class VenueGate:
    """A test gate.write: the REAL SafeBox allow-list builder and SI4 signer, answered by
    FakeBybit (the frame the face sends is what the SafeBox would sign and send)."""

    def __init__(self, venue: FakeBybit) -> None:
        self.venue = venue
        self.replies: list[WireReply] = []
        self.refused: list[str] = []

    async def write(
        self, request: WriteRequest, *, send_by_ns: int, deadline_ns: int
    ) -> GateOutcome:
        assert 0 < send_by_ns <= deadline_ns
        from trader_safebox.sign import bybit as safebox_bybit  # noqa: PLC0415 - Linux-only vault
        from trader_safebox.vault.keys import HmacSigningKey  # noqa: PLC0415
        from trader_safebox.vault.secret import Secret  # noqa: PLC0415
        from trader_safebox.venues import AllowlistRefusedError, build  # noqa: PLC0415
        from trader_safebox.wire import Venue  # noqa: PLC0415

        try:
            canonical = build(
                Venue(request.venue.value), request.segment, request.endpoint_id, request.params
            )
        except AllowlistRefusedError as error:
            self.refused.append(str(error))
            raise
        stamp = self.venue.server_ms()
        key = HmacSigningKey(Secret(SYNTHETIC_SECRET), SYNTHETIC_API, None)
        sent = safebox_bybit.sign(canonical, key, timestamp_ms=stamp, recv_window_ms=5000)
        reply = self.venue.handle(
            BybitRequest(sent.method, sent.path, sent.query, sent.body, sent.headers)
        )
        self.replies.append(reply)
        return GateOutcome(
            request_id=request.request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(
                status=reply.status, rate_headers={}, body=reply.body.decode("utf-8"), sign_ts=stamp
            ),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )


type Native = OrderRequest | AlgoRequest | CancelRequest | SettingRequest


def face_write(
    gate: VenueGate,
    operation: WriteOperation,
    request: Native,
    given: GateEnvelope | None = None,
) -> VenueResult[object]:
    """One write of the REAL MV17 BybitTradeFace (the MV17 test rig's DATA ports)."""
    from tests.unit.adapters import gate_face_support as support  # noqa: PLC0415 - safebox
    from tests.unit.execution.test_venue_models import dispatch_key  # noqa: PLC0415

    segment = ContractVenue.BYBIT_LINEAR
    face = BybitTradeFace(
        support.scope(segment),
        ManualClock(0),
        rows=WRITE_TABLE,
        gate=gate,
        registry=RegistryInput(support.RegistryData(WRITE_TABLE), support.PIN),
        contexts=support.ContextData(support.context_for(segment, operation, request, given)),
        lanes=support.LanesData(),
        licensing=support.licensing(VenueId.BYBIT),
        bands=support.BandData(PriceBand(Decimal(70000), Decimal(90000))),
    )
    verbs = {
        WriteOperation.ORDER_NEW: face.submit_order,
        WriteOperation.ALGO_NEW: face.submit_algo,
        WriteOperation.ORDER_CANCEL: face.cancel_order,
        WriteOperation.ALGO_CANCEL: face.cancel_algo,
        WriteOperation.LEVERAGE: face.set_leverage,
    }
    verb = cast("Callable[..., Coroutine[object, object, VenueResult[object]]]", verbs[operation])
    return asyncio.run(verb(DispatchToken(dispatch_key()), request, deadline_ns=DEADLINE))


REAL_WRITES: Final = (
    rows(
        DOC_CREATE_ASYNC + DOC_REAL + "; PLAN MV17 ASYNC_ACCEPT",
        ("real-entry-accepted-pending-then-filled", "entry", 0),
        ("real-unfilled-ioc-entry-cancelled", "entry_miss", 0),
        ("real-duplicate-entry-is-a-state-conflict", "duplicate", 0),
    )
    + rows(
        DOC_CREATE_REDUCE + DOC_REAL,
        ("real-reduce-closes-the-position", "reduce", 0),
        ("real-reduce-while-flat-rejected", "reduce_flat", 0),
    )
    + rows(
        DOC_CREATE_CONDITIONAL + DOC_REAL + " and the REAL recon reads",
        ("real-stop-untriggered-then-finished", "stop", 0),
        ("real-take-profit-rises", "take_profit", 0),
        ("real-stop-on-the-wrong-side-not-accepted", "stop_wrong", 0),
    )
    + rows(
        DOC_TRADING_STOP + DOC_REAL + " and the REAL recon reads (M17-2)",
        ("real-trailing-is-position-level", "trailing", 0),
        ("real-fixed-stop-survives-the-trailing", "both", 0),
    )
    + rows(DOC_CANCEL + DOC_REAL, ("real-cancel-of-a-resting-reduce", "cancel", 0))
    + rows(DOC_LEVERAGE + "; 110043" + DOC_REAL, ("real-leverage-then-no-op", "leverage", 0))
)


def recon_order(venue: FakeBybit, client_id: str) -> VenueResult[VenueOrder]:
    key = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
    return asyncio.run(recon(venue).order_by_client_id(key, client_id, deadline_ns=DEADLINE))


def recon_algo(venue: FakeBybit, client_id: str) -> VenueResult[VenueAlgo]:
    key = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
    return asyncio.run(recon(venue).algo_by_client_id(key, client_id, deadline_ns=DEADLINE))


@pytest.mark.parametrize("case", REAL_WRITES, ids=cid)
def test_real_write_path(case: FidelityCase) -> None:  # noqa: C901, PLR0912, PLR0915 - one per row
    from tests.unit.adapters import gate_face_support as support  # noqa: PLC0415 - safebox

    segment = ContractVenue.BYBIT_LINEAR
    venue, clock = bybit_world()
    gate = VenueGate(venue)
    if case.value not in {"entry", "entry_miss", "duplicate", "reduce_flat", "leverage"}:
        long(venue, "0.125")
    entry = support.entry(
        segment, price=Decimal("82270" if case.value != "entry_miss" else "82000")
    )
    entry_id = support.cid(ClientIdRole.ENT, segment)
    if case.value in {"entry", "entry_miss", "duplicate"}:
        sent = face_write(gate, WriteOperation.ORDER_NEW, entry)
        assert (sent.outcome.outcome_class, sent.snapshot) == (OutcomeClass.ACCEPTED, None)
        early = recon_order(venue, entry_id)
        assert (early.outcome.outcome_class, early.outcome.rule) == (
            OutcomeClass.STATE_CONFLICT,
            "read:not_found",
        )
        if case.value == "duplicate":
            again = face_write(gate, WriteOperation.ORDER_NEW, entry)
            assert again.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
            assert ret(gate.replies[-1]) == 110072
        wait_lag(venue, clock)
        late = recon_order(venue, entry_id)
        assert late.snapshot is not None
        assert (late.snapshot.status, late.snapshot.executed_quantity) == (
            (OrderStatus.CANCELED, Decimal(0))
            if case.value == "entry_miss"
            else (OrderStatus.FILLED, Decimal("0.125"))
        )
    elif case.value in {"reduce", "reduce_flat"}:
        sent = face_write(gate, WriteOperation.ORDER_NEW, support.reduce(segment))
        if case.value == "reduce_flat":
            assert (sent.outcome.outcome_class, ret(gate.replies[-1])) == (
                OutcomeClass.REJECTED,
                110017,
            )
        else:
            assert sent.outcome.outcome_class is OutcomeClass.ACCEPTED
            wait_lag(venue, clock)
            assert position_of(venue)["size"] == "0"
    elif case.value in {"stop", "take_profit", "stop_wrong"}:
        algo_type = (
            AlgoType.TAKE_PROFIT_MARKET if case.value == "take_profit" else AlgoType.STOP_MARKET
        )
        trigger = Decimal("80000" if case.value == "stop" else "85000")
        request = support.protect(segment, algo_type, trigger_price=trigger)
        sent = face_write(gate, WriteOperation.ALGO_NEW, request)
        if case.value == "stop_wrong":
            assert ret(gate.replies[-1]) == 110093
            assert sent.outcome.outcome_class is not OutcomeClass.ACCEPTED
            return
        assert sent.outcome.outcome_class is OutcomeClass.ACCEPTED
        wait_lag(venue, clock)
        role = ClientIdRole.TKP if case.value == "take_profit" else ClientIdRole.STP
        found = recon_algo(venue, support.cid(role, segment))
        assert found.snapshot is not None
        assert (found.snapshot.algo_type, found.snapshot.status, found.snapshot.quantity) == (
            algo_type,
            AlgoStatus.NEW,
            Decimal("0.125"),
        )
        assert found.snapshot.close_position is False
        if case.value == "take_profit":  # the scripted book follows the mark up
            venue.set_depth("BTCUSDT", bids=(("84999.9", "1"),), asks=(("85000.1", "1"),))
        venue.move("BTCUSDT", mark="79990" if case.value == "stop" else "85000")
        done = recon_algo(venue, support.cid(role, segment))
        assert done.snapshot is not None
        assert done.snapshot.status is AlgoStatus.FINISHED
        assert position_of(venue)["size"] == "0"
    elif case.value in {"trailing", "both"}:
        if case.value == "both":
            stop = support.protect(segment, trigger_price=Decimal(80000))
            assert face_write(gate, WriteOperation.ALGO_NEW, stop).outcome.outcome_class is (
                OutcomeClass.ACCEPTED
            )
            wait_lag(venue, clock)
        trailing = support.protect(
            segment, AlgoType.TRAILING_STOP_MARKET, activation_price=Decimal("82500.0")
        )
        sent = face_write(gate, WriteOperation.ALGO_NEW, trailing)
        assert sent.outcome.outcome_class is OutcomeClass.ACCEPTED
        assert position_of(venue)["trailingStop"] == "1237.5"
        trl = support.cid(ClientIdRole.TRL, segment)
        found = recon_algo(venue, trl)
        assert found.snapshot is not None
        assert found.snapshot.algo_type is AlgoType.TRAILING_STOP_MARKET
        if case.value == "both":
            scope = VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BYBIT, segment=segment)
            _, _, algos = asyncio.run(
                BybitReconReads(scope, FakeGate(venue)).working_book(None, deadline_ns=DEADLINE)
            )
            assert algos is not None
            assert sorted(algo.algo_type.value for algo in algos) == [
                "STOP_MARKET",
                "TRAILING_STOP_MARKET",
            ]
            return
        removal = support.cancel(segment, OrderStore.ALGO, ClientIdRole.TRL)
        assert face_write(gate, WriteOperation.ALGO_CANCEL, removal).outcome.outcome_class is (
            OutcomeClass.ACCEPTED
        )
        assert position_of(venue)["trailingStop"] == "0"
        gone = recon_algo(venue, trl)
        assert gone.outcome.rule == "read:not_found"
    elif case.value == "cancel":
        resting = support.reduce(
            segment, order_type=OrderType.LIMIT, price=Decimal(82300), tif=Tif.GTC
        )
        assert face_write(gate, WriteOperation.ORDER_NEW, resting).outcome.outcome_class is (
            OutcomeClass.ACCEPTED
        )
        wait_lag(venue, clock)
        red = support.cid(ClientIdRole.RED, segment)
        removal = support.cancel(segment, OrderStore.ORDER, ClientIdRole.RED)
        sent = face_write(gate, WriteOperation.ORDER_CANCEL, removal)
        assert sent.outcome.outcome_class is OutcomeClass.ACCEPTED
        early = recon_order(venue, red)
        assert early.snapshot is not None
        assert early.snapshot.status is OrderStatus.NEW
        wait_lag(venue, clock)
        late = recon_order(venue, red)
        assert late.snapshot is not None
        assert late.snapshot.status is OrderStatus.CANCELED
    else:
        setting, envelope = support.leverage(segment, 10)
        first = face_write(gate, WriteOperation.LEVERAGE, setting, envelope)
        second = face_write(gate, WriteOperation.LEVERAGE, setting, envelope)
        assert (first.outcome.rule, second.outcome.rule) == ("write:accepted", "write:noop")
        assert [ret(reply) for reply in gate.replies] == [0, 110043]
    assert gate.refused == []


REAL_STREAM: Final = rows(
    DOC_WS_EXECUTION + "; " + PLAN_MV16 + " duplicate Filled; decoded by the REAL MV19 stream",
    ("real-stream-decodes-every-topic", "decode", 0),
    ("real-stream-applies-a-redelivered-fill-once", "dedupe", 0),
)


@pytest.mark.parametrize("case", REAL_STREAM, ids=cid)
def test_real_user_stream(case: FidelityCase) -> None:
    from tests.unit.adapters.stream_support import (  # noqa: PLC0415 - product test rig
        CLOCK,
        LinkOpener,
        VenueLink,
        hub_of,
        next_event,
    )

    venue, clock = bybit_world()
    stream = private(venue)
    texts = fill_frames(venue, clock, stream)
    scope = VenueScope(
        book=RiskBook.LIVE, venue_id=VenueId.BYBIT, segment=ContractVenue.BYBIT_LINEAR
    )
    if case.value == "decode":
        verdicts = [
            decode_user_frame(
                text,
                scope=scope,
                listing=frozenset({"BTCUSDT"}),
                received_mono_ns=1,
                received_utc_ns=1,
            )
            for text in texts
        ]
        assert all(verdict.kind is DecodedKind.EVENT for verdict in verdicts)
        fill, order, position, wallet = (verdict.events[0] for verdict in verdicts)
        assert isinstance(fill, OrderEvent)
        assert (fill.status, fill.last_quantity, fill.last_price, fill.trade_id) == (
            OrderStatus.FILLED,
            Decimal("0.01"),
            Decimal("82262.7"),
            venue.executions[0]["execId"],
        )
        assert isinstance(order, OrderEvent)
        assert (order.status, order.client_id) == (OrderStatus.FILLED, ENTRY)
        assert isinstance(position, AccountEvent)
        assert position.positions is not None
        assert position.positions[0].signed_quantity == Decimal("0.01")
        assert isinstance(wallet, AccountEvent)
        assert wallet.balances is not None
        return
    venue.redeliver("execution")
    texts += stream.poll()

    async def scenario() -> None:
        link = VenueLink(VenueId.BYBIT)
        user = BybitUserStream(
            scope, hub=hub_of(LinkOpener(link)), clock=CLOCK, listing=frozenset({"BTCUSDT"})
        )
        events = user.events()
        await next_event(events)
        user.release(user.epoch)
        for text in texts:
            link.frame(text)
        got = [await next_event(events) for _ in range(4)]
        with pytest.raises(TimeoutError):
            await next_event(events, 0.3)
        trades = [event.trade_id for event in got if isinstance(event, OrderEvent)]
        assert trades.count(str(venue.executions[0]["execId"])) == 1
        assert user.counters.duplicates == 1
        user.close()

    asyncio.run(scenario())


# =============================================================================================
# MV16 meta-mutations: each patched model must make its cited row FAIL
# =============================================================================================


def test_meta_fb01_duplicate_link_accepted_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """FB-01 duplicate orderLinkId accepted."""

    def never_taken(self: FakeBybit, link: str) -> bool:
        del self, link
        return False

    monkeypatch.setattr(FakeBybit, "_link_taken", never_taken)
    with pytest.raises(AssertionError):
        test_order_link_id(case_of(LINK, "duplicate-of-a-resting-order"))
    with pytest.raises(AssertionError):
        test_order_link_id(case_of(LINK, "duplicate-inside-the-ack-lag"))


def test_meta_fb02_reduce_only_grows_the_position_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """FB-02 reduceOnly grows the position."""

    def uncapped(self: FakeBybit, symbol: str, side: str, wanted: Fraction) -> Fraction | None:
        del self, symbol, side
        return wanted

    monkeypatch.setattr(FakeBybit, "_reduce_cap", uncapped)
    with pytest.raises(AssertionError):
        test_reduce_only_never_grows_a_position(case_of(REDUCE, "reduce-capped-at-the-position"))
    with pytest.raises(AssertionError):
        test_reduce_only_never_grows_a_position(case_of(REDUCE, "reduce-while-flat-110017"))
    with pytest.raises(AssertionError):
        test_conditional_orders(case_of(CONDITIONAL, "reduce-only-flat-at-the-trigger-cancelled"))


def test_meta_fb03_ack_equals_filled_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """FB-03 ack equals FILLED: the order is matched inside the acknowledgement."""

    def filled_ack(self: FakeBybit, order: Order, mono: int) -> dict[str, object]:
        del mono
        self._process(order)
        return {
            "orderId": order.order_id,
            "orderLinkId": order.link_id,
            "orderStatus": order.status,
        }

    monkeypatch.setattr(FakeBybit, "_accept", filled_ack)
    with pytest.raises(AssertionError):
        test_create_is_asynchronous(case_of(ACK, "ack-carries-only-the-ids"))
    with pytest.raises(AssertionError):
        test_create_is_asynchronous(case_of(ACK, "state-absent-inside-the-ack-lag"))
    with pytest.raises(AssertionError):
        test_real_write_path(case_of(REAL_WRITES, "real-entry-accepted-pending-then-filled"))


def test_meta_fb04_trigger_direction_ignored_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """FB-04 trigger direction ignored: any trigger is accepted and fires at or above it."""

    def any_direction(direction: int, current: Fraction, trigger: Fraction) -> bool:
        del direction, current, trigger
        return True

    def rising_only(direction: int, price: Fraction, trigger: Fraction) -> bool:
        del direction
        return price >= trigger

    monkeypatch.setattr(FakeBybit, "_direction_valid", staticmethod(any_direction))
    monkeypatch.setattr(FakeBybit, "_direction_reached", staticmethod(rising_only))
    with pytest.raises(AssertionError):
        test_conditional_refusals(
            case_of(CONDITIONAL_REFUSALS, "falling-trigger-above-the-current-110093")
        )
    with pytest.raises(AssertionError):
        test_conditional_orders(case_of(CONDITIONAL, "falling-holds-on-a-rise"))
    with pytest.raises(AssertionError):
        test_conditional_orders(case_of(CONDITIONAL, "falling-fires-on-a-fall"))


def test_meta_fbm6_private_auth_unchecked_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def any_auth(self: PrivateStream, args: object) -> bool:
        del self, args
        return True

    monkeypatch.setattr(PrivateStream, "_auth_ok", any_auth)
    with pytest.raises(AssertionError):
        test_private_stream(case_of(PRIVATE, "auth-wrong-signature-refused"))


def test_meta_fbm7_post_only_takes_liquidity_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def never_takes(self: FakeBybit, order: Order) -> bool:
        del self, order
        return False

    monkeypatch.setattr(FakeBybit, "_would_take", never_takes)
    with pytest.raises(AssertionError):
        test_limit_orders(case_of(LIMIT_ROWS, "post-only-crossing-acked-then-cancelled"))


def test_meta_fbm8_conditional_reserves_margin_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def reserving(self: FakeBybit) -> tuple[Fraction, Fraction]:
        positions = sum(
            (row.initial_margin() for row in self.positions.values() if row.size), Fraction(0)
        )
        orders = sum(
            (
                self._order_margin(row.symbol, row.qty, self.marks[row.symbol])
                for row in self.orders
                if row.open
            ),
            Fraction(0),
        )
        return positions, orders

    monkeypatch.setattr(FakeBybit, "_margins", reserving)
    with pytest.raises(AssertionError):
        test_conditional_orders(case_of(CONDITIONAL, "no-margin-reserved-before-the-trigger"))


def test_meta_fbm9_no_short_retention_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def kept(order: Order, now: int) -> bool:
        del order, now
        return False

    monkeypatch.setattr(FakeBybit, "_retention_over", staticmethod(kept))
    with pytest.raises(AssertionError):
        test_reads_after_writes(case_of(READ_BACK, "unfilled-cancel-kept-24-hours"))


def test_write_row_inventory_is_cited() -> None:
    """MV16: about 90 write rows, each with a DOC URL, a SWITCH, the plan or the fault schedule."""
    groups = (
        ACK,
        LINK,
        MARKET_ROWS,
        LIMIT_ROWS,
        LIMIT_SWITCHES,
        REDUCE,
        CONDITIONAL,
        CONDITIONAL_REFUSALS,
        TPSL_ROWS,
        TPSL_SWITCHES,
        LEVERAGE_ROWS,
        CANCEL_ROWS,
        PIPELINE,
        READ_BACK,
        PRIVATE,
        REAL_WRITES,
        REAL_STREAM,
    )
    for group in groups:
        assert len({case.label for case in group}) == len(group)
        for case in group:
            assert case.citation.startswith(
                ("https://bybit-exchange.github.io/docs/", "LIVE ", "SWITCH ", "E6 ", ".cache/")
            ), case.label
    assert sum(len(group) for group in groups) >= 90
