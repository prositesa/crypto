"""MV11 FakeBybit read-side fidelity rows. Every row cites a DOC section, a LIVE capture or a
named SWITCH (an UNVERIFIED behaviour with its default); none presents a switch as a vendor fact.

The meta-mutation tests (FB-05, FB-06, FB-07 of PLAN MV11, plus the FB-M rows of this file) patch
the model and prove that the cited row then FAILS. The product's own Bybit read clients are driven
against the model where a row says "real": they are never imported by the model itself.
"""

import asyncio
import json
import re
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Final

import pytest

from tests.contract.venue.bybit_server import ORIGIN, BybitTransport
from tests.contract.venue.bybit_venue import (
    ACCOUNT_INFO,
    EXECUTIONS,
    HISTORY,
    INSTRUMENTS,
    KLINE,
    ORDERBOOK,
    POSITIONS,
    QUERY_API,
    REALTIME,
    SYSTEM_STATUS,
    TICKERS,
    TIME,
    WALLET,
    FakeBybit,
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
    DOC_ERROR,
    DOC_ERROR_HTTP,
    DOC_ERROR_WS_OE,
    DOC_EXECUTION,
    DOC_FAQ,
    DOC_GUIDE,
    DOC_MARKET,
    DOC_OPEN_ORDER,
    DOC_ORDER_HISTORY,
    DOC_POSITION,
    DOC_RATE_API,
    DOC_RATE_IP,
    DOC_SYSTEM,
    DOC_WALLET,
    DOC_WS,
    EPOCH_TEXT,
    FUTURE_TOLERANCE_MS,
    KEY_VALIDITY_MS,
    LIVE,
    NS_PER_MS,
    NS_PER_S,
    PERMISSION_GROUPS,
    PLAN_MV11,
    SYNTHETIC_API,
    SYNTHETIC_SECRET,
    BybitRequest,
    BybitSwitches,
    captured_body,
    captured_frames,
    captured_result,
    public_get,
    query_text,
    signed_get,
)
from tests.contract.venue.faults import Fault, FaultKind, WireFaultError
from tests.contract.venue.fidelity_matrix import FidelityCase
from tests.contract.venue.wire_facts import WireReply
from trader.adapters.base.gate_read import ReadRequest
from trader.adapters.bybit.client import BybitReadClient
from trader.adapters.bybit.endpoints import OpenInterestInterval
from trader.adapters.bybit.key_reads import BybitKeyReads
from trader.adapters.bybit.market_client import BybitMarketClient
from trader.adapters.bybit.recon_reads import BybitReconReads
from trader.adapters.bybit.settings import BybitReadSettings
from trader.adapters.bybit.stream_codec import BybitBookEvent, BybitTickerEvent, BybitTickerMerger
from trader.adapters.bybit.stream_codec import decode_frame as decode_bybit_frame
from trader_domain.candles import Timeframe
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import GateOutcome, GateOutcomeKind, SentAnswer
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.stream_seam import DialectReply, DialectReplyKind
from trader_domain.venue_keys import KeyVerdict
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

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
    (balance,) = found.snapshot
    assert (balance.asset, balance.wallet_balance) == ("USDT", Decimal(10000))
    assert balance.unrealized_pnl == Decimal("2.626")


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
    filters = [dict(call.params)["orderFilter"] for call in gate.calls]
    assert filters == ["Order", "StopOrder"]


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
