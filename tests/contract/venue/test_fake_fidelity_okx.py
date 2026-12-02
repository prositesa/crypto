"""MV11/MV16 FakeOKX fidelity rows (OKX V5 swap), read and write side; every row cites its source.

``DOC Lnnnn`` is a line of the saved official copy .cache/mv-design/okx-v5/okx-docs-v5-en.txt
(2026-10-15); ``LIVE`` is a keyless capture under tests/fixtures/okx; a row naming a SWITCH checks
only that switch's stated default (okx_wire_facts.OkxSwitches) and is never a verified vendor
fact. Product witnesses drive the REAL OKX read code (SafeBox read builder and signer, key and
recon reads, the WS reply decoder) against the independent model. The meta tests mutate the model
and prove the named rows then fail: FO-03 (a 31 s skew accepted), FO-04 (the passphrase
unchecked, on REST and on the WS login), FO-06 (no inactivity expiry), plus the MV11 asset,
idle-cut, 480-op, requesting-key and known-instrument witnesses.

MV16 appends the write rows (placement, sz in contracts, the band, reduce-only and the position
modes, cancel and the 2-hour retention, the algo types, cancel-algos, set-leverage, Cancel All
After, write faults, the private and business channels) and drives the REAL write path against the
model: OkxTradeFace (MV18) through the SafeBox allow-list builder and OKX signer, the MV19 frame
decoder and the MV18 recon reads. Its meta tests kill FO-01 (a 33-character clOrdId accepted),
FO-02 (reduceOnly in long_short_mode accepted) and FO-05 (sz read as coins), plus the MV16
duplicate, trim, DOC L10987 price-time priority (sum-everything and none-counted), DOC L16713,
attached-algo, expTime, band, snapshot and retention witnesses.
"""

import asyncio
import json
from collections.abc import Callable, Coroutine, Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Any, Final

import pytest

from tests.contract.venue.faults import Fault, FaultKind, WireFaultError
from tests.contract.venue.fidelity_matrix import FidelityCase
from tests.contract.venue.okx_venue import (
    INST_ID,
    LIVE_RECORDS,
    SERVED_LISTS,
    SYNTHETIC_CODE_BASE,
    WRITE_ALGO,
    WRITE_CAA,
    WRITE_CANCEL,
    WRITE_CANCEL_ALGOS,
    WRITE_LEVERAGE,
    WRITE_ORDER,
    FakeOKX,
    KeyState,
    OkxAlgo,
    OkxBalance,
    OkxFill,
    OkxOrder,
    OkxWsSession,
    OrderSpec,
    ScriptFill,
    capture_objects,
    determinism_trace,
    okx_world,
    seed_scenario,
    world_ms,
)
from tests.contract.venue.okx_wire_facts import (
    ALGO_KEYS,
    ALGO_PUSH_KEYS,
    BALANCE_DETAIL_KEYS,
    BALANCE_KEYS,
    CONFIG_BOOLEANS,
    CONFIG_KEYS,
    CONFIG_LISTS,
    ERRORS,
    FILL_KEYS,
    FIXTURES,
    INACTIVITY_MS,
    JSON_CONTENT,
    ORDER_KEYS,
    ORDER_PUSH_KEYS,
    POSITION_KEYS,
    SYNTHETIC_ACCOUNT,
    SYNTHETIC_KEY,
    SYNTHETIC_PHRASE,
    SYNTHETIC_SECRET,
    WS_IDLE_NS,
    WS_OPS_PER_HOUR,
    OkxAccount,
    OkxKey,
    OkxRefusalError,
    OkxRequest,
    OkxSwitches,
    Tamper,
    captured_body,
    captured_swap_rules,
    exact_text,
    iso_ms,
    okx_profile,
    public_request,
    rest_signature,
    signed_request,
    signed_write,
    synthetic_key,
    ws_login_frame,
    ws_op_frame,
)
from tests.contract.venue.wire_facts import WireReply, json_bytes
from tests.unit.execution.test_venue_models import dispatch_key
from trader.adapters.base.face_context import DispatchContext, RegistryInput
from trader.adapters.base.gate_read import ReadRequest
from trader.adapters.base.user_stream import DecodedKind
from trader.adapters.okx.key_reads import OkxKeyReads
from trader.adapters.okx.recon_reads import SEGMENT, OkxReconReads
from trader.adapters.okx.trade_endpoints import WRITE_TABLE
from trader.adapters.okx.trade_face import OkxTradeFace
from trader.adapters.okx.user_stream import decode_okx_frame
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.exec_ids import ClientIdRole
from trader_domain.guard_wire import (
    GateEnvelope,
    GateOutcome,
    GateOutcomeKind,
    SentAnswer,
    WriteRequest,
)
from trader_domain.linear_write import frame_sha256
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.stream_seam import ControlDialect, DialectReplyKind, decode_dialect_reply
from trader_domain.user_events import AccountEvent, AlgoEvent, OrderEvent
from trader_domain.venue_keys import ModeSetting
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    CancelRequest,
    OrderRequest,
    OrderStore,
    SettingRequest,
    VenueResult,
    VenueScope,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey, VenueId
from trader_safebox.sign import okx as okx_sign
from trader_safebox.vault.keys import HmacSigningKey
from trader_safebox.vault.secret import Secret
from trader_safebox.venues import build_read
from trader_safebox.wire import Venue

DAY_MS: Final = 86_400_000
MINUTE_MS: Final = 60_000
DEADLINE: Final = 10**15
CONFIG: Final = "/api/v5/account/config"
BALANCE: Final = "/api/v5/account/balance"
PUBLIC_WS: Final = "/ws/v5/public"
BUSINESS_WS: Final = "/ws/v5/business"
PRIVATE_WS: Final = "/ws/v5/private"
TICKERS: Final = MappingProxyType({"channel": "tickers", "instId": INST_ID})
ORDERS_CHANNEL: Final = MappingProxyType({"channel": "orders", "instType": "SWAP"})


def cid(case: FidelityCase) -> str:
    return case.label + " [" + case.citation + "]"


def row(label: str, value: str, expected: int, citation: str) -> FidelityCase:
    return FidelityCase(label, value, expected, citation)


def pick(group: tuple[FidelityCase, ...], label: str) -> FidelityCase:
    return next(case for case in group if case.label == label)


def key_of(venue: FakeOKX) -> OkxKey:
    return next(iter(venue.keys.values())).key


def state_of(venue: FakeOKX) -> KeyState:
    return venue.keys[SYNTHETIC_KEY]


def advance(clock: ManualClock, ms: int) -> None:
    clock.advance_ns(ms * NS_PER_MS)


def call(
    venue: FakeOKX,
    path: str = CONFIG,
    params: tuple[tuple[str, str], ...] = (),
    *,
    tamper: Tamper | None = None,
    skew_ms: int = 0,
) -> WireReply:
    request = signed_request(
        path, params, key=key_of(venue), timestamp_ms=world_ms(venue) + skew_ms, tamper=tamper
    )
    return venue.handle(request)


def body_of(reply: WireReply) -> dict[str, object]:
    body = reply.json()
    assert isinstance(body, dict)
    return body


def expect(reply: WireReply, code: int) -> dict[str, object]:
    """The OKX envelope code and its DOC HTTP status (200 for a success)."""
    body = body_of(reply)
    assert body["code"] == str(code)
    assert reply.status == (200 if code == 0 else ERRORS[code][0])
    return body


def rows_of(body: dict[str, object]) -> list[dict[str, object]]:
    data = body["data"]
    assert isinstance(data, list)
    assert all(isinstance(item, dict) for item in data)
    return data


def code_of(reply: WireReply) -> int:
    """The envelope code as an int, with the status checked against the DOC table."""
    body = body_of(reply)
    raw = body["code"]
    assert isinstance(raw, str)
    code = int(raw)
    assert reply.status == (200 if code == 0 else ERRORS[code][0])
    return code


def frame(text: str) -> dict[str, object]:
    document = json.loads(text)
    assert isinstance(document, dict)
    return document


def live(name: str) -> dict[str, object]:
    document = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    return document


@dataclass
class FakeGate:
    """gate.read stand-in: the REAL SafeBox read builder and OKX signer, then FakeOKX."""

    venue: FakeOKX
    replies: list[WireReply] = field(default_factory=list)

    async def read(self, request: ReadRequest, *, deadline_ns: int) -> GateOutcome:
        assert deadline_ns > 0
        canonical = build_read(
            Venue(request.venue.value), request.segment, request.target, request.params
        )
        phrase = Secret(SYNTHETIC_PHRASE.encode("ascii"))
        key = HmacSigningKey(Secret(SYNTHETIC_SECRET), SYNTHETIC_KEY, phrase)
        try:
            signed = okx_sign.sign(canonical, key, timestamp_ms=world_ms(self.venue))
        finally:
            key.close()
        reply = self.venue.handle(
            OkxRequest(signed.method, signed.path, signed.query, signed.headers, signed.body)
        )
        self.replies.append(reply)
        return GateOutcome(
            request_id=request.request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(
                status=reply.status,
                rate_headers={},
                body=reply.body.decode("utf-8"),
                sign_ts=world_ms(self.venue),
            ),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )


# =================================================================================================
# REST authentication (DOC L1824-1877; error table DOC L54245-54289)
# =================================================================================================

_SEGMENT: Final = "(network segment formats; the CIDR spelling is the model's reading)"
AUTH: Final = (
    row("valid", "valid", 0, "DOC L1824-1877 signing; L1837 timestamp"),
    row("no OK-ACCESS-KEY", "no-key", 50103, "DOC L54251"),
    row("no OK-ACCESS-PASSPHRASE", "no-passphrase", 50104, "DOC L54253"),
    row("no OK-ACCESS-SIGN", "no-sign", 50106, "DOC L54257"),
    row("no OK-ACCESS-TIMESTAMP", "no-timestamp", 50107, "DOC L54259"),
    row("unknown key", "unknown-key", 50111, "DOC L54267"),
    row("wrong passphrase", "wrong-passphrase", 50105, "DOC L1796, L54255 (FO-04)"),
    row("wrong secret", "wrong-secret", 50113, "DOC L1846-1856, L54271"),
    row("query left out of the prehash", "query-unsigned", 50113, "DOC L1872 (M10-2)"),
    row("lowercase method in the prehash", "method-lowercase", 50113, "DOC L1862"),
    row("hex digest instead of Base64", "hex-digest", 50113, "DOC L1856"),
    row("query changed after signing", "query-changed", 50113, "DOC L1850, L1872"),
    row("demo header on a live key", "demo-header", 50101, "DOC L2263, L54247"),
    row("IP not in the key's whitelist", "ip-not-bound", 50110, "DOC L1812, L54265"),
    row("IP in the key's whitelist", "ip-bound-match", 0, "DOC L1812"),
    row("IP inside a bound network segment", "ip-segment-match", 0, "DOC L1812 " + _SEGMENT),
    row(
        "IP outside every bound segment", "ip-segment-miss", 50110, "DOC L1812, L54265 " + _SEGMENT
    ),
    row("IPv6 inside a bound IPv6 segment", "ip6-segment-match", 0, "DOC L1812 " + _SEGMENT),
    row("deleted key", "deleted-key", 50119, "DOC L54281; SWITCH GONE_KEY_CODE=50119 UNVERIFIED"),
)
_TAMPERS: Final[Mapping[str, Tamper]] = MappingProxyType(
    {
        "valid": Tamper(),
        "no-key": Tamper(drop="OK-ACCESS-KEY"),
        "no-passphrase": Tamper(drop="OK-ACCESS-PASSPHRASE"),
        "no-sign": Tamper(drop="OK-ACCESS-SIGN"),
        "no-timestamp": Tamper(drop="OK-ACCESS-TIMESTAMP"),
        "unknown-key": Tamper(api_key="SYNTHETIC-MV11-UNKNOWN-KEY"),
        "wrong-passphrase": Tamper(passphrase="SYNTHETIC_wrong_phrase"),
        "wrong-secret": Tamper(secret=b"SYNTHETIC_wrong_secret"),
        "query-unsigned": Tamper(prehash="NO_QUERY"),
        "method-lowercase": Tamper(prehash="LOWER_METHOD"),
        "hex-digest": Tamper(hex_digest=True),
        "query-changed": Tamper(sent_query="ccy=BTC"),
        "demo-header": Tamper(demo_header=True),
        "ip-not-bound": Tamper(source_ip="203.0.113.9"),
        "ip-bound-match": Tamper(),
        "ip-segment-match": Tamper(source_ip="198.51.100.77"),
        "ip-segment-miss": Tamper(source_ip="198.51.101.1"),
        "ip6-segment-match": Tamper(source_ip="2001:db8::7"),
        "deleted-key": Tamper(),
    }
)
_BOUND: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        "ip-not-bound": ("198.51.100.7",),
        "ip-bound-match": ("127.0.0.1",),
        "ip-segment-match": ("203.0.113.9", "198.51.100.0/24"),
        "ip-segment-miss": ("203.0.113.9", "198.51.100.0/24"),
        "ip6-segment-match": ("2001:db8::/32",),
    }
)


@pytest.mark.parametrize("case", AUTH, ids=cid)
def test_signed_read_authentication(case: FidelityCase) -> None:
    venue, clock = okx_world(keys=(synthetic_key(ip=_BOUND.get(case.value, ())),))
    if case.value == "deleted-key":
        venue.delete_key(SYNTHETIC_KEY)
    advance(clock, 1_000)
    used = state_of(venue).last_use_ms
    reply = call(venue, BALANCE, (("ccy", "USDT"),), tamper=_TAMPERS[case.value])
    expect(reply, case.expected)
    assert venue.log[-1].phase == "READ"
    assert not venue.log[-1].executed
    assert (state_of(venue).last_use_ms > used) is (case.expected == 0)


STAMP: Final = (
    row("skew +30 s", "+30000", 0, "DOC L1837 (only MORE than 30 s is refused)"),
    row("skew -30 s", "-30000", 0, "DOC L1837"),
    row("skew +30.001 s", "+30001", 50102, "DOC L1837, L54249"),
    row("skew -30.001 s", "-30001", 50102, "DOC L1837, L54249"),
    row("skew +31 s", "+31000", 50102, "DOC L1837 (FO-03)"),
    row("skew -31 s", "-31000", 50102, "DOC L1837 (FO-03)"),
    row("local +3 h written as UTC", "+10800000", 50102, "DOC L1837 (local timezone offset)"),
    row("no milliseconds", "fmt:no-ms", 50112, "DOC L1837; SWITCH MALFORMED_TIMESTAMP_CODE"),
    row("offset +00:00", "fmt:offset", 50112, "DOC L1837; SWITCH MALFORMED_TIMESTAMP_CODE"),
    row("unix milliseconds", "fmt:unix", 50112, "DOC L1837; SWITCH MALFORMED_TIMESTAMP_CODE"),
    row("local +03:00 (M10-1)", "fmt:local", 50112, "DOC L1837; SWITCH MALFORMED_TIMESTAMP_CODE"),
)


def stamp_text(kind: str, now_ms: int) -> str:
    iso = iso_ms(now_ms)
    return {
        "no-ms": iso[:-5] + "Z",
        "offset": iso[:-1] + "+00:00",
        "unix": str(now_ms),
        "local": iso_ms(now_ms + 3 * 3_600_000)[:-1] + "+03:00",
    }[kind]


@pytest.mark.parametrize("case", STAMP, ids=cid)
def test_rest_timestamp_rows(case: FidelityCase) -> None:
    venue, _ = okx_world()
    if case.value.startswith("fmt:"):
        stamp = stamp_text(case.value.removeprefix("fmt:"), world_ms(venue))
        reply = call(venue, tamper=Tamper(stamp=stamp))
    else:
        reply = call(venue, skew_ms=int(case.value))
    expect(reply, case.expected)


# =================================================================================================
# The 14-day inactivity expiry (DOC L1814-1820; SWITCH INACTIVITY_EXPIRY)
# =================================================================================================


def _after(ms: int, **changes: object) -> WireReply:
    venue, clock = okx_world(keys=(synthetic_key(**changes),))
    advance(clock, ms)
    return call(venue)


def _public_not_use() -> WireReply:
    venue, clock = okx_world()
    advance(clock, 10 * DAY_MS)
    expect(call(venue, "/api/v5/public/time"), 0)
    advance(clock, 5 * DAY_MS)
    return call(venue)


def _signed_is_use() -> WireReply:
    venue, clock = okx_world()
    advance(clock, 10 * DAY_MS)
    expect(call(venue), 0)
    advance(clock, 10 * DAY_MS)
    return call(venue)


def _login(venue: FakeOKX, session: OkxWsSession) -> None:
    frames = session.receive(ws_login_frame(key_of(venue), world_ms(venue) // 1000))
    assert frame(frames[0])["event"] == "login"


def _login_is_use() -> WireReply:
    venue, clock = okx_world()
    advance(clock, 10 * DAY_MS)
    _login(venue, venue.connect_ws(PRIVATE_WS))
    advance(clock, 10 * DAY_MS)
    return call(venue)


def _subscribe_not_use() -> WireReply:
    venue, clock = okx_world()
    session = venue.connect_ws(PRIVATE_WS)
    _login(venue, session)
    advance(clock, 20_000)
    ack = session.receive(ws_op_frame("subscribe", [dict(ORDERS_CHANNEL)]))
    assert frame(ack[0])["event"] == "subscribe"
    advance(clock, INACTIVITY_MS - 20_000 + 10_000)
    return call(venue)


def _stays_expired() -> WireReply:
    venue, clock = okx_world()
    advance(clock, 15 * DAY_MS)
    expect(call(venue), 50119)
    return call(venue)


def _refused_not_use() -> WireReply:
    venue, clock = okx_world()
    advance(clock, 10 * DAY_MS)
    expect(call(venue, tamper=Tamper(passphrase="SYNTHETIC_wrong_phrase")), 50105)
    advance(clock, 5 * DAY_MS)
    return call(venue)


def _switch_off() -> WireReply:
    venue, clock = okx_world(switches=okx_profile(inactivity_expiry=False))
    advance(clock, 30 * DAY_MS)
    return call(venue)


def _fault(**changes: object) -> WireReply:
    venue, _ = okx_world(keys=(synthetic_key(**changes),))
    venue.faults.append(Fault(FaultKind.KEY_INACTIVITY_EXPIRE))
    return call(venue)


_IDLE: Final[Mapping[str, Callable[[], WireReply]]] = MappingProxyType(
    {
        "14d+1min": lambda: _after(INACTIVITY_MS + MINUTE_MS),
        "14d-1min": lambda: _after(INACTIVITY_MS - MINUTE_MS),
        "ip-30d": lambda: _after(30 * DAY_MS, ip=("127.0.0.1",)),
        "read-30d": lambda: _after(30 * DAY_MS, perm="read_only"),
        "withdraw-15d": lambda: _after(15 * DAY_MS, perm="read_only,withdraw"),
        "demo-30d": lambda: _after(30 * DAY_MS, demo=True),
        "public-call": _public_not_use,
        "signed-call": _signed_is_use,
        "ws-login": _login_is_use,
        "ws-subscribe": _subscribe_not_use,
        "stays-expired": _stays_expired,
        "refused-call": _refused_not_use,
        "switch-off": _switch_off,
        "fault-unbound": _fault,
        "fault-bound": lambda: _fault(ip=("127.0.0.1",)),
    }
)
_GONE: Final = "SWITCH GONE_KEY_CODE=50119 UNVERIFIED"
IDLE: Final = (
    row("trade, no IP, 14 d + 1 min unused", "14d+1min", 50119, "DOC L1814 (FO-06); " + _GONE),
    row("trade, no IP, 14 d - 1 min unused", "14d-1min", 0, "DOC L1814"),
    row("trade, IP bound, 30 d unused", "ip-30d", 0, "DOC L1814 (not linked to an IP)"),
    row("read only, no IP, 30 d unused", "read-30d", 0, "DOC L1814 (trade or withdraw)"),
    row("withdraw, no IP, 15 d unused", "withdraw-15d", 50119, "DOC L1814; " + _GONE),
    row("demo key, 30 d unused", "demo-30d", 0, "DOC L1814 (demo keys do not expire)"),
    row("public call with key is not use", "public-call", 50119, "DOC L1818; " + _GONE),
    row("signed call is use", "signed-call", 0, "DOC L1816"),
    row("WS login is use", "ws-login", 0, "DOC L1820"),
    row("WS subscribe is not use", "ws-subscribe", 50119, "DOC L1820; " + _GONE),
    row("an expired key stays expired", "stays-expired", 50119, "DOC L1814; " + _GONE),
    row("a refused call is not use", "refused-call", 50119, "SWITCH REFUSED_CALL_IS_USE=False"),
    row(
        "INACTIVITY_EXPIRY off", "switch-off", 0, "SWITCH INACTIVITY_EXPIRY=False (counterfactual)"
    ),
    row("KEY_INACTIVITY_EXPIRE, unbound key", "fault-unbound", 50119, "faults.py; DOC L1814"),
    row("KEY_INACTIVITY_EXPIRE, bound key", "fault-bound", 0, "faults.py; DOC L1814"),
)


@pytest.mark.parametrize("case", IDLE, ids=cid)
def test_inactivity_expiry(case: FidelityCase) -> None:
    expect(_IDLE[case.value](), case.expected)


# =================================================================================================
# account/config: the key and account read (DOC L4418-4560)
# =================================================================================================


def _config_row(venue: FakeOKX) -> dict[str, object]:
    found = rows_of(expect(call(venue), 0))
    assert len(found) == 1
    return found[0]


def _config_check(check: Callable[[dict[str, object]], bool], **changes: object) -> WireReply:
    venue, _ = okx_world(keys=(synthetic_key(**changes),))
    assert check(_config_row(venue))
    return call(venue)


def _config_types(found: dict[str, object]) -> bool:
    return all(
        type(value) is (bool if name in CONFIG_BOOLEANS else list if name in CONFIG_LISTS else str)
        for name, value in found.items()
    )


def _config_fault(kind: FaultKind, name: str, value: str) -> WireReply:
    venue, _ = okx_world()
    venue.faults.append(Fault(kind))
    assert _config_row(venue)[name] == value
    return call(venue)


def _config_rate() -> WireReply:
    venue, clock = okx_world()
    for _ in range(5):
        expect(call(venue), 0)
    refused = call(venue)
    advance(clock, 2_000)
    expect(call(venue), 0)
    return refused


def _config_requesting_key() -> WireReply:
    """Two keys of one account: config answers each with ITS OWN perm and ip (DOC L4539, L4541)."""
    trade = synthetic_key()
    reader = synthetic_key(
        api_key="SYNTHETIC-MV11-OKX-KEY-2",
        secret=b"SYNTHETIC_MV11_OKX_SECRET_2",
        passphrase="SYNTHETIC_MV11_phrase_2",
        perm="read_only",
        ip=("127.0.0.1",),
    )
    venue, _ = okx_world(keys=(trade, reader))
    answers: list[tuple[object, object]] = []
    reply = WireReply(0, b"", ())
    for key in (reader, trade):
        reply = venue.handle(signed_request(CONFIG, key=key, timestamp_ms=world_ms(venue)))
        (found,) = rows_of(expect(reply, 0))
        answers.append((found["perm"], found["ip"]))
    assert answers == [("read_only", "127.0.0.1"), ("read_only,trade", "")]
    return reply


def _config_product(*, flip: bool) -> WireReply:
    venue, _ = okx_world()
    if flip:
        venue.faults.append(Fault(FaultKind.ACCOUNT_MODE_FLIP))
    gate = FakeGate(venue)
    outcome, permissions, modes = asyncio.run(
        OkxKeyReads(gate).config(
            confirmed_read_trade_only=True, trading_locked=False, deadline_ns=DEADLINE
        )
    )
    assert outcome.outcome_class is OutcomeClass.ACCEPTED
    assert permissions is not None
    assert modes is not None
    assert permissions.trade is True
    assert permissions.withdraw is not True
    assert permissions.ip_bound is False
    assert modes.modes.one_way is not flip
    assert (ModeSetting.ONE_WAY_POSITIONS in modes.setup) is flip
    return gate.replies[-1]


_CONFIG: Final[Mapping[str, Callable[[], WireReply]]] = MappingProxyType(
    {
        "keys": lambda: _config_check(lambda found: tuple(sorted(found)) == CONFIG_KEYS),
        "types": lambda: _config_check(_config_types),
        "perm": lambda: _config_check(lambda found: found["perm"] == "read_only,trade"),
        "ip-empty": lambda: _config_check(lambda found: found["ip"] == ""),
        "ip-bound": lambda: _config_check(
            lambda found: found["ip"] == "127.0.0.1,198.51.100.8",
            ip=("127.0.0.1", "198.51.100.8"),
        ),
        "modes": lambda: _config_check(
            lambda found: (
                (found["posMode"], found["acctLv"], found["ctIsoMode"])
                == ("net_mode", "2", "automatic")
            )
        ),
        "mode-flip": lambda: _config_fault(
            FaultKind.ACCOUNT_MODE_FLIP, "posMode", "long_short_mode"
        ),
        "perm-flip": lambda: _config_fault(FaultKind.PERMISSION_FLIP, "perm", "read_only"),
        "rate": _config_rate,
        "requesting-key": _config_requesting_key,
        "product": lambda: _config_product(flip=False),
        "product-flip": lambda: _config_product(flip=True),
    }
)
CONFIG_ROWS: Final = (
    row("exactly the DOC keys", "keys", 0, "DOC L4455-4489"),
    row("booleans, lists and strings", "types", 0, "DOC L4455 example, L4495-4560 types"),
    row("perm read_only,trade", "perm", 0, "DOC L4541"),
    row("ip empty when unbound", "ip-empty", 0, "DOC L4539"),
    row("ip comma list when bound", "ip-bound", 0, "DOC L4539"),
    row("posMode, acctLv, ctIsoMode", "modes", 0, "DOC L4501, L4505, L4517"),
    row("ACCOUNT_MODE_FLIP", "mode-flip", 0, "faults.py; DOC L4505"),
    row("PERMISSION_FLIP", "perm-flip", 0, "faults.py; DOC L4541"),
    row("5 per 2 s, then 50011", "rate", 50011, "DOC L4422 (5 per 2 s), L54127"),
    row(
        "perm and ip of the requesting key (two keys)",
        "requesting-key",
        0,
        "DOC L4539, L4541 (current requesting API key)",
    ),
    row("product OkxKeyReads judges it", "product", 0, "DOC L4418; the MV10 key read"),
    row("product sees long_short_mode", "product-flip", 0, "DOC L4505; MV2 okx_account_modes"),
)


@pytest.mark.parametrize("case", CONFIG_ROWS, ids=cid)
def test_account_config_read(case: FidelityCase) -> None:
    expect(_CONFIG[case.value](), case.expected)


# =================================================================================================
# Public reads: the product's MV8 table over the LIVE captures
# =================================================================================================

PUBLIC: Final = (
    row("time", "/api/v5/public/time", 0, "DOC L39191; LIVE time.json shape"),
    row(
        "instruments",
        "/api/v5/public/instruments?instType=SWAP&instId=BTC-USDT-SWAP",
        0,
        "DOC L37924; LIVE instruments_swap_btc.json",
    ),
    row(
        "funding-rate",
        "/api/v5/public/funding-rate?instId=BTC-USDT-SWAP",
        0,
        "DOC L38636; LIVE funding_rate_btc.json",
    ),
    row(
        "funding-history",
        "/api/v5/public/funding-rate-history?instId=BTC-USDT-SWAP&limit=10",
        0,
        "DOC L38735; LIVE funding_rate_history_btc_l10.json",
    ),
    row(
        "open-interest",
        "/api/v5/public/open-interest?instType=SWAP&instId=BTC-USDT-SWAP",
        0,
        "DOC L38822; LIVE open_interest_btc.json",
    ),
    row(
        "mark-price",
        "/api/v5/public/mark-price?instType=SWAP&instId=BTC-USDT-SWAP",
        0,
        "DOC L39237; LIVE mark_price_btc.json",
    ),
    row(
        "price-limit",
        "/api/v5/public/price-limit?instId=BTC-USDT-SWAP",
        0,
        "DOC L38893; LIVE price_limit_btc.json",
    ),
    row(
        "position-tiers",
        "/api/v5/public/position-tiers?instType=SWAP&tdMode=isolated&instFamily=BTC-USDT",
        0,
        "DOC L39302; LIVE position_tiers_btc_isolated.json",
    ),
    row(
        "tickers",
        "/api/v5/market/tickers?instType=SWAP",
        0,
        "DOC L27918; LIVE tickers_swap_all_selected.json",
    ),
    row(
        "books",
        "/api/v5/market/books?instId=BTC-USDT-SWAP&sz=50",
        0,
        "DOC L28134; LIVE books_btc_sz50.json",
    ),
    row(
        "candles",
        "/api/v5/market/candles?instId=BTC-USDT-SWAP&bar=1m&limit=10",
        0,
        "DOC L28400; LIVE candles_btc_1m_l10.json",
    ),
    row(
        "history-candles",
        "/api/v5/market/history-candles?instId=BTC-USDT-SWAP&bar=1H&limit=5",
        0,
        "DOC L28505; LIVE history_candles_btc_1h_l5.json",
    ),
    row(
        "trades",
        "/api/v5/market/trades?instId=BTC-USDT-SWAP&limit=20",
        0,
        "DOC L28608; LIVE trades_btc_l20.json",
    ),
    row("system-status", "/api/v5/system/status", 0, "DOC L53722; LIVE system_status.json []"),
)
_PUBLIC_CAPTURE: Final[Mapping[str, str]] = MappingProxyType(
    {
        "instruments": "instruments_swap_btc.json",
        "funding-rate": "funding_rate_btc.json",
        "funding-history": "funding_rate_history_btc_l10.json",
        "open-interest": "open_interest_btc.json",
        "mark-price": "mark_price_btc.json",
        "price-limit": "price_limit_btc.json",
        "position-tiers": "position_tiers_btc_isolated.json",
        "tickers": "tickers_swap_all_selected.json",
        "books": "books_btc_sz50.json",
        "candles": "candles_btc_1m_l10.json",
        "history-candles": "history_candles_btc_1h_l5.json",
        "trades": "trades_btc_l20.json",
    }
)


@pytest.mark.parametrize("case", PUBLIC, ids=cid)
def test_public_reads_serve_the_live_shapes(case: FidelityCase) -> None:
    venue, _ = okx_world()
    path, _, query = case.value.partition("?")
    body = expect(venue.handle(OkxRequest("GET", path, query)), case.expected)
    capture = _PUBLIC_CAPTURE.get(case.label)
    if capture is not None:
        assert body["data"] == captured_body(capture)["data"]
    elif case.label == "time":
        assert body["data"] == [{"ts": str(world_ms(venue))}]
    else:
        status = live("system_status.json")["body"]
        assert isinstance(status, dict)
        assert body["data"] == status["data"] == []
    assert body["msg"] == ""
    assert venue.log[-1].phase == "READ"


_LIVE_ERRORS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "unknown path": "error_unknown_path_404.json",
        "bad instType": "error_instruments_bad_insttype.json",
        "unknown instId": "error_books_unknown_instid.json",
        "bad bar": "error_candles_bad_bar.json",
    }
)


def _repeat(target: str, count: int, *, gap_ms: int = 0) -> WireReply:
    venue, clock = okx_world()
    path, _, query = target.partition("?")
    for _ in range(count):
        expect(venue.handle(OkxRequest("GET", path, query)), 0)
    advance(clock, gap_ms)
    return venue.handle(OkxRequest("GET", path, query))


def _depth(query: str, levels: int) -> WireReply:
    venue, _ = okx_world()
    reply = venue.handle(OkxRequest("GET", "/api/v5/market/books", query))
    book = rows_of(body_of(reply))[0]
    assert isinstance(book["asks"], list)
    assert isinstance(book["bids"], list)
    assert len(book["asks"]) == len(book["bids"]) == levels
    return reply


def _public_with_key() -> WireReply:
    venue, _ = okx_world()
    used = state_of(venue).last_use_ms
    reply = call(venue, "/api/v5/public/time", tamper=Tamper(secret=b"SYNTHETIC_wrong_secret"))
    assert state_of(venue).last_use_ms == used
    return reply


_PUBLIC_ERRORS: Final[Mapping[str, Callable[[], WireReply]]] = MappingProxyType(
    {
        "unknown path": lambda: _repeat("/api/v5/market/nosuchpath?instId=BTC-USDT-SWAP", 0),
        "bad instType": lambda: _repeat("/api/v5/public/instruments?instType=BOGUS", 0),
        "unknown instId": lambda: _repeat("/api/v5/market/books?instId=NOSUCHCOIN-USDT-SWAP", 0),
        "bad bar": lambda: _repeat("/api/v5/market/candles?instId=BTC-USDT-SWAP&bar=7m", 0),
        "instType missing": lambda: _repeat("/api/v5/public/instruments", 0),
        "instId missing": lambda: _repeat("/api/v5/market/books", 0),
        "11th time call in 2 s": lambda: _repeat("/api/v5/public/time", 10),
        "time window slides": lambda: _repeat("/api/v5/public/time", 10, gap_ms=2_000),
        "2nd status call in 5 s": lambda: _repeat("/api/v5/system/status", 1),
        "status window slides": lambda: _repeat("/api/v5/system/status", 1, gap_ms=5_000),
        "public ignores key headers": _public_with_key,
        "books sz=5": lambda: _depth("instId=BTC-USDT-SWAP&sz=5", 5),
        "books default depth 1": lambda: _depth("instId=BTC-USDT-SWAP", 1),
    }
)
PUBLIC_ERRORS: Final = (
    row("unknown path", "", 404, "LIVE error_unknown_path_404.json"),
    row("bad instType", "", 51000, "LIVE error_instruments_bad_insttype.json; DOC L54295"),
    row("unknown instId", "", 51001, "LIVE error_books_unknown_instid.json; DOC L54297"),
    row("bad bar", "", 51000, "LIVE error_candles_bad_bar.json (HTTP 200); DOC L54295"),
    row("instType missing", "", 50014, "DOC L37946 required, L54133"),
    row("instId missing", "", 50014, "DOC L28156 required, L54133"),
    row("11th time call in 2 s", "", 50011, "DOC L39185 (10 per 2 s), L54127"),
    row("time window slides", "", 0, "DOC L39185"),
    row("2nd status call in 5 s", "", 50011, "DOC L53718 (1 per 5 s), L54127"),
    row("status window slides", "", 0, "DOC L53718"),
    row("public ignores key headers", "", 0, "DOC L1818"),
    row("books sz=5", "", 0, "DOC L28158"),
    row("books default depth 1", "", 0, "DOC L28158 (default 1)"),
)


@pytest.mark.parametrize("case", PUBLIC_ERRORS, ids=cid)
def test_public_errors_and_limits(case: FidelityCase) -> None:
    reply = _PUBLIC_ERRORS[case.label]()
    capture = _LIVE_ERRORS.get(case.label)
    if capture is None:
        expect(reply, case.expected)
        return
    document = live(capture)
    header = document["header"]
    assert isinstance(header, dict)
    assert reply.status == header["http_status"]
    assert body_of(reply) == document["body"]
    assert body_of(reply)["code"] == str(case.expected)


# =================================================================================================
# The instrument world: every instrument a read serves is known; 51001 only for an unknown one
# =================================================================================================

_UNKNOWN_ID: Final = "NOSUCHCOIN-USDT-SWAP"
_INSTRUMENTS: Final = "/api/v5/public/instruments"
_PER_INSTRUMENT: Final = (
    ("/api/v5/market/books", ()),
    ("/api/v5/market/candles", ()),
    ("/api/v5/market/history-candles", (("bar", "1H"),)),
    ("/api/v5/market/trades", ()),
    ("/api/v5/public/funding-rate", ()),
    ("/api/v5/public/funding-rate-history", ()),
    ("/api/v5/public/price-limit", ()),
    ("/api/v5/public/open-interest", (("instType", "SWAP"),)),
    ("/api/v5/public/mark-price", (("instType", "SWAP"),)),
)
"""Every public read of the fake that takes one instId."""
_SYNTHETIC_IDS: Final = frozenset(
    {"CHIP-USDT-SWAP", "HPE-USDT-SWAP", "LLY-USDT-SWAP", "OPENAI-USDT-SWAP", "OURA-USDT-SWAP"}
)


def _swaps_served_by_lists() -> set[str]:
    return {
        str(item["instId"])
        for name in SERVED_LISTS
        for item in capture_objects(name)
        if item.get("instType") == "SWAP"
    }


def _per_instrument_codes(inst_ids: frozenset[str]) -> int:
    """Every per-instrument read for every id; the one code they all answered."""
    venue, clock = okx_world()
    codes: set[int] = set()
    for inst_id in sorted(inst_ids):
        for path, extra in _PER_INSTRUMENT:
            advance(clock, 2_000)  # past every DOC IP window: only the instId decides
            codes.add(code_of(venue.handle(public_request(path, (("instId", inst_id), *extra)))))
    assert len(codes) == 1
    return codes.pop()


def _listing() -> int:
    """instruments?instType=SWAP lists every SWAP the tickers, mark-price, open-interest and
    funding answers serve: the LIVE records unedited, the rest SYNTHETIC."""
    venue, _ = okx_world()
    body = expect(venue.handle(public_request(_INSTRUMENTS, (("instType", "SWAP"),))), 0)
    listed = [str(item["instId"]) for item in rows_of(body)]
    live_records = {str(item["instId"]): item for item in capture_objects(LIVE_RECORDS)}
    assert len(listed) == len(set(listed)) == len(venue.world.records)
    assert _swaps_served_by_lists() <= set(listed)
    assert set(listed) == set(live_records) | venue.world.synthetic
    for item in rows_of(body):
        if item["instId"] in live_records:
            assert item == live_records[str(item["instId"])]
    return len(listed)


def _synthetic_records() -> int:
    """The SYNTHETIC records: exactly the served SWAPs without a LIVE record; each carries its own
    LIVE rule columns (instruments_swap_all_rules.json) and a synthetic instIdCode."""
    venue, _ = okx_world()
    assert venue.world.synthetic == _SYNTHETIC_IDS
    rules = captured_swap_rules()
    template = next(item for item in venue.world.records if item["instId"] == INST_ID)
    codes: set[object] = set()
    for record in venue.world.records:
        inst_id = str(record["instId"])
        if inst_id not in venue.world.synthetic:
            continue
        assert set(record) == set(template)
        assert {name: record[name] for name in rules[inst_id]} == rules[inst_id]
        assert record["instFamily"] == record["uly"] == inst_id.removesuffix("-SWAP")
        codes.add(record["instIdCode"])
    assert all(type(code) is int and code > SYNTHETIC_CODE_BASE for code in codes)
    return len(codes)


def _live_row(path: str, inst_id: str, capture: str, extra: tuple[tuple[str, str], ...]) -> int:
    venue, _ = okx_world()
    body = expect(venue.handle(public_request(path, (*extra, ("instId", inst_id)))), 0)
    wanted = [item for item in capture_objects(capture) if item["instId"] == inst_id]
    assert wanted
    assert rows_of(body) == wanted
    return 0


def _synthetic_empty(path: str, inst_id: str) -> int:
    venue, _ = okx_world()
    assert inst_id in venue.world.known
    body = expect(venue.handle(public_request(path, (("instId", inst_id),))), 0)
    assert body["data"] == []
    return 0


_KNOWN: Final[Mapping[str, Callable[[], int]]] = MappingProxyType(
    {
        "all-known": lambda: _per_instrument_codes(okx_world()[0].world.known),
        "unknown": lambda: _per_instrument_codes(frozenset({_UNKNOWN_ID})),
        "listing": _listing,
        "synthetic": _synthetic_records,
        "funding-any": lambda: _live_row(
            "/api/v5/public/funding-rate", "H100-USDT-SWAP", "funding_rate_any_selected.json", ()
        ),
        "funding-futures": lambda: _live_row(
            "/api/v5/public/funding-rate",
            "XAU-USD_UM_XPERP-310502",
            "funding_rate_any_selected.json",
            (),
        ),
        "mark-openai": lambda: _live_row(
            "/api/v5/public/mark-price",
            "OPENAI-USDT-SWAP",
            "mark_price_swap_all_selected.json",
            (("instType", "SWAP"),),
        ),
        "oi-anthropic": lambda: _live_row(
            "/api/v5/public/open-interest",
            "ANTHROPIC-USDT-SWAP",
            "open_interest_swap_all_selected.json",
            (("instType", "SWAP"),),
        ),
        "books-eth": lambda: _synthetic_empty("/api/v5/market/books", "ETH-USDT-SWAP"),
        "trades-hpe": lambda: _synthetic_empty("/api/v5/market/trades", "HPE-USDT-SWAP"),
        "price-limit-btc-usd": lambda: _synthetic_empty(
            "/api/v5/public/price-limit", "BTC-USD-SWAP"
        ),
    }
)
_SY: Final = "SYNTHETIC empty: no capture of this read for this instrument (no BTC answer borrowed)"
KNOWN: Final = (
    row(
        "no served instrument is 51001 on any per-instrument read",
        "all-known",
        0,
        "LIVE tickers/mark-price/open-interest/funding ANY and instruments captures; DOC L54297",
    ),
    row(
        "a truly unknown instId stays 51001 on every per-instrument read",
        "unknown",
        51001,
        "LIVE error_books_unknown_instid.json; DOC L54297",
    ),
    row(
        "instruments SWAP lists every served SWAP (16 LIVE + 5 SYNTHETIC)",
        "listing",
        21,
        "DOC L37924; LIVE instruments_swap_all_selected.json and the four served list captures",
    ),
    row(
        "SYNTHETIC records carry their LIVE rule columns",
        "synthetic",
        5,
        "LIVE instruments_swap_all_rules.json (13 columns); every other value SYNTHETIC",
    ),
    row("funding-rate of a funding ANY SWAP", "funding-any", 0, "LIVE funding_rate_any_selected"),
    row(
        "funding-rate of a funding ANY FUTURES",
        "funding-futures",
        0,
        "LIVE funding_rate_any_selected (FUTURES rows)",
    ),
    row("mark-price of one bulk instrument", "mark-openai", 0, "LIVE mark_price_swap_all_selected"),
    row(
        "open-interest of one bulk instrument",
        "oi-anthropic",
        0,
        "LIVE open_interest_swap_all_selected",
    ),
    row("books of a tickers instrument", "books-eth", 0, "LIVE tickers_swap_all_selected; " + _SY),
    row("trades of a SYNTHETIC-record instrument", "trades-hpe", 0, "LIVE tickers; " + _SY),
    row("price-limit of BTC-USD-SWAP", "price-limit-btc-usd", 0, "LIVE tickers; " + _SY),
)


@pytest.mark.parametrize("case", KNOWN, ids=cid)
def test_served_instruments_are_known(case: FidelityCase) -> None:
    assert _KNOWN[case.value]() == case.expected


# =================================================================================================
# Signed reads: balance, positions, orders, algos, fills, one order (synthetic state)
# =================================================================================================


def _seeded() -> tuple[FakeOKX, ManualClock]:
    venue, clock = okx_world()
    seed_scenario(venue)
    return venue, clock


def _shape(path: str, params: tuple[tuple[str, str], ...], keys: tuple[str, ...]) -> WireReply:
    venue, _ = _seeded()
    reply = call(venue, path, params)
    found = rows_of(expect(reply, 0))
    assert len(found) == 1
    assert tuple(sorted(found[0])) == keys
    return reply


def _balance_details(ccy: str, count: int) -> WireReply:
    venue, _ = _seeded()
    reply = call(venue, BALANCE, (("ccy", ccy),))
    account = rows_of(expect(reply, 0))[0]
    assert tuple(sorted(account)) == BALANCE_KEYS
    details = account["details"]
    assert isinstance(details, list)
    assert len(details) == count
    for item in details:
        assert isinstance(item, dict)
        assert tuple(sorted(item)) == BALANCE_DETAIL_KEYS
        assert item["collateralEnabled"] is False
    return reply


def _order(ord_id: str, state: str = "live", client: str = "SYNTHETICord") -> OkxOrder:
    return OkxOrder(ord_id, client, INST_ID, "buy", "limit", Fraction(1), Fraction(100), state)


def _orders_page(params: tuple[tuple[str, str], ...], expected: list[str]) -> WireReply:
    venue, _ = okx_world()
    for ord_id in ("11", "12", "13"):
        venue.seed_order(_order(ord_id))
    venue.seed_order(_order("14", "filled"))
    venue.seed_order(_order("15", "canceled"))
    reply = call(venue, "/api/v5/trade/orders-pending", (("instType", "SWAP"), *params))
    assert [item["ordId"] for item in rows_of(expect(reply, 0))] == expected
    return reply


def _algos(ord_type: str) -> WireReply:
    venue, _ = _seeded()
    venue.seed_algo(OkxAlgo("2002", "SYNTHETICoco1", INST_ID, "oco", "sell", Fraction(1), "live"))
    venue.seed_algo(
        OkxAlgo("2003", "SYNTHETICdone", INST_ID, "conditional", "sell", Fraction(1), "effective")
    )
    reply = call(venue, "/api/v5/trade/orders-algo-pending", (("ordType", ord_type),))
    found = rows_of(body_of(reply)) if body_of(reply)["code"] == "0" else []
    assert all(item["ordType"] == ord_type for item in found)
    assert all(item["state"] == "live" for item in found)
    return reply


def _fill(bill_id: str, ts_ms: int) -> OkxFill:
    return OkxFill(
        bill_id,
        "9" + bill_id,
        "1000",
        "SYNTHETICold",
        INST_ID,
        "sell",
        Fraction(1),
        Fraction(59000),
        Fraction(-1, 10),
        "USDT",
        Fraction(0),
        ts_ms,
        ts_ms,
    )


def _fills_window() -> WireReply:
    """3001 (ts now - 1.999 s) stays; 2998 is older than 3 days, 2999 is before ``begin``."""
    venue, _ = _seeded()
    now = world_ms(venue)
    venue.seed_fill(_fill("2998", now - 3 * DAY_MS - 1))
    venue.seed_fill(_fill("2999", now - 10_000))
    reply = call(venue, "/api/v5/trade/fills", (("instType", "SWAP"), ("begin", str(now - 5_000))))
    assert [item["billId"] for item in rows_of(expect(reply, 0))] == ["3001"]
    return reply


def _fills_shape() -> WireReply:
    reply = _shape("/api/v5/trade/fills", (("instType", "SWAP"),), FILL_KEYS)
    found = rows_of(body_of(reply))[0]
    assert found["ts"] != found["fillTime"]
    assert found["fee"] == "-0.3"
    return reply


def _one_order(params: tuple[tuple[str, str], ...]) -> WireReply:
    venue, _ = _seeded()
    venue.seed_order(_order("1002", "canceled", "SYNTHETICent1"))
    return call(venue, "/api/v5/trade/order", params)


def _latest_client() -> WireReply:
    reply = _one_order((("instId", INST_ID), ("clOrdId", "SYNTHETICent1")))
    assert [item["ordId"] for item in rows_of(expect(reply, 0))] == ["1002"]
    return reply


def _recon_product() -> WireReply:
    venue, _ = _seeded()
    gate = FakeGate(venue)
    recon = OkxReconReads(
        VenueScope(book=RiskBook.LIVE, venue_id=VenueId.OKX, segment=SEGMENT), gate
    )
    key = InstrumentKey(SEGMENT, INST_ID)
    since = world_ms(venue) - MINUTE_MS

    async def scenario() -> None:
        absent = await recon.order_by_client_id(key, "SYNTHETICnone", deadline_ns=DEADLINE)
        assert absent.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
        orders = await recon.working_orders(key, deadline_ns=DEADLINE)
        assert orders.snapshot is not None
        assert [(o.order_id, o.executed_quantity) for o in orders.snapshot] == [
            ("1001", Decimal(1))
        ]
        algos = await recon.working_algos(key, deadline_ns=DEADLINE)
        assert algos.snapshot is not None
        assert [(a.algo_type, a.trigger_price) for a in algos.snapshot] == [
            (AlgoType.STOP_MARKET, Decimal(59000))
        ]
        positions = await recon.positions(key, deadline_ns=DEADLINE)
        assert positions.snapshot is not None
        assert positions.snapshot[0].signed_quantity == Decimal(1)
        balances = await recon.balances(deadline_ns=DEADLINE)
        assert balances.snapshot is not None
        assert balances.snapshot[0].wallet_balance == Decimal(10000)
        fills = await recon.fills_since(key, since, until_ms=None, deadline_ns=DEADLINE)
        assert fills.snapshot is not None
        assert fills.snapshot[0].commission == Decimal("-0.3")
        one = await recon.order_by_client_id(key, "SYNTHETICent1", deadline_ns=DEADLINE)
        assert one.snapshot is not None
        assert one.snapshot.client_id == "SYNTHETICent1"

    asyncio.run(scenario())
    assert all(item.phase == "READ" and not item.executed for item in venue.log)
    return gate.replies[-1]


def _shape_absent_algo() -> WireReply:
    venue, _ = _seeded()
    return call(venue, "/api/v5/trade/order-algo", (("algoClOrdId", "SYNTHETICnone"),))


_PRIVATE: Final[Mapping[str, Callable[[], WireReply]]] = MappingProxyType(
    {
        "balance": lambda: _balance_details("USDT", 1),
        "balance-ccy": lambda: _balance_details("BTC", 0),
        "positions": lambda: _shape(
            "/api/v5/account/positions", (("instType", "SWAP"),), POSITION_KEYS
        ),
        "orders": lambda: _shape("/api/v5/trade/orders-pending", (), ORDER_KEYS),
        "orders-open-only": lambda: _orders_page((), ["13", "12", "11"]),
        "orders-limit": lambda: _orders_page((("limit", "2"),), ["13", "12"]),
        "orders-after": lambda: _orders_page((("after", "12"),), ["11"]),
        "orders-before": lambda: _orders_page((("before", "11"),), ["13", "12"]),
        "algo-shape": lambda: _shape(
            "/api/v5/trade/orders-algo-pending", (("ordType", "conditional"),), ALGO_KEYS
        ),
        "algo-ordtype-required": lambda: _algos(""),
        "algo-conditional": lambda: _algos("conditional"),
        "algo-oco": lambda: _algos("oco"),
        "fills": _fills_shape,
        "fills-window": _fills_window,
        "order-by-client": lambda: _one_order((("instId", INST_ID), ("ordId", "1001"))),
        "order-latest-client": _latest_client,
        "order-absent": lambda: _one_order((("instId", INST_ID), ("clOrdId", "SYNTHETICnone"))),
        "order-no-id": lambda: _one_order((("instId", INST_ID),)),
        "algo-absent": _shape_absent_algo,
        "unsigned": lambda: okx_world()[0].handle(OkxRequest("GET", BALANCE, "ccy=USDT")),
        "recon-product": _recon_product,
    }
)


PRIVATE: Final = (
    row("balance keys and details", "balance", 0, "DOC L2896-2941"),
    row("balance ccy filter", "balance-ccy", 0, "DOC L2933 (ccy list)"),
    row("positions keys, net", "positions", 0, "DOC L3291-3341"),
    row("pending order keys", "orders", 0, "DOC L12210-12266"),
    row("pending lists open orders only", "orders-open-only", 0, "DOC L12212 (incomplete orders)"),
    row("pending limit", "orders-limit", 0, "DOC L12262"),
    row("pending after", "orders-after", 0, "DOC L12258"),
    row("pending before", "orders-before", 0, "DOC L12260"),
    row("algo pending keys", "algo-shape", 0, "DOC L17351-17404"),
    row("algo pending needs ordType", "algo-ordtype-required", 50014, "DOC L17388, L54133"),
    row("algo pending conditional only", "algo-conditional", 0, "DOC L17388"),
    row("algo pending oco only", "algo-oco", 0, "DOC L17388"),
    row("fills keys, ts and fillTime", "fills", 0, "DOC L13030-13087"),
    row("fills last 3 days and begin", "fills-window", 0, "DOC L13030, L13079"),
    row("order by ordId", "order-by-client", 0, "DOC L11951-11999"),
    row("order by clOrdId is the latest", "order-latest-client", 0, "DOC L11995"),
    row("order absent", "order-absent", 51603, "DOC L55131"),
    row("order without ordId or clOrdId", "order-no-id", 50015, "DOC L11993, L54135"),
    row("algo absent", "algo-absent", 51603, "SWITCH ALGO_ABSENT_CODE=51603 UNVERIFIED"),
    row("private read unsigned", "unsigned", 50103, "DOC L1828, L54251"),
    row(
        "product OkxReconReads",
        "recon-product",
        0,
        "DOC L2896, L3291, L11951, L12210, L13030, L17351 through the MV18 recon reads",
    ),
)


@pytest.mark.parametrize("case", PRIVATE, ids=cid)
def test_signed_reads(case: FidelityCase) -> None:
    expect(_PRIVATE[case.value](), case.expected)


# =================================================================================================
# FORBIDDEN_CALLED: every /api/v5/asset path (PLAN MV11; a test-model rule, not vendor behaviour)
# =================================================================================================

_PLAN: Final = "PLAN MV11 FORBIDDEN_CALLED"
FORBIDDEN: Final = (
    row("asset balances", "GET /api/v5/asset/balances", 1, _PLAN),
    row("asset transfer", "POST /api/v5/asset/transfer", 1, _PLAN),
    row("asset withdrawal", "POST /api/v5/asset/withdrawal", 1, _PLAN),
    row("asset deposit address", "GET /api/v5/asset/deposit-address", 1, _PLAN),
    row("asset currencies", "GET /api/v5/asset/currencies", 1, _PLAN),
    row("asset bills", "GET /api/v5/asset/bills", 1, _PLAN),
    row("asset root", "GET /api/v5/asset", 1, _PLAN),
    row("asset spelled in capitals", "GET /api/v5/Asset/balances", 1, _PLAN),
    row("asset unsigned", "GET /api/v5/asset/balances|unsigned", 1, _PLAN),
    row("asset PUT (any method)", "PUT /api/v5/asset/transfer|raw", 1, _PLAN),
    row("asset DELETE in capitals", "DELETE /API/V5/ASSET/withdrawal|raw", 1, _PLAN),
    row("asset path with a percent", "GET /api/v5/asset/balances%2F..|raw", 1, _PLAN),
    row("asset spelled with %61 for a", "POST /api/v5/%61sset/transfer|raw", 1, _PLAN),
    row("asset behind doubled slashes", "GET //api/v5//asset/bills|raw", 1, _PLAN),
    row("asset with a repeated query name", "GET /api/v5/asset/balances|dup", 1, _PLAN),
    row("asset call leaves a pending fault", "POST /api/v5/asset/transfer|fault", 1, _PLAN),
    row("account balance is not asset", "GET /api/v5/account/balance", 0, _PLAN),
    row("assets is another path", "GET /api/v5/assets|unsigned", 0, _PLAN),
)


def _forbidden_reply(venue: FakeOKX, method: str, path: str, mode: str) -> WireReply:
    """``raw``: the bridge's entry for any wire method or path text (no OkxRequest exists for
    them); otherwise one OkxRequest through ``handle``."""
    payload = b'{"ccy":"USDT","amt":"1"}' if method in {"POST", "PUT"} else b""
    if mode == "raw":
        reply = venue.forbidden_call(method, path, "ccy=USDT", payload)
        assert reply is not None
        return reply
    if mode == "unsigned":
        return venue.handle(OkxRequest(method, path))
    base = signed_request(path, key=key_of(venue), timestamp_ms=world_ms(venue))
    query = "ccy=BTC&ccy=ETH" if mode == "dup" else base.query
    return venue.handle(OkxRequest(method, path, query, base.headers, payload))


@pytest.mark.parametrize("case", FORBIDDEN, ids=cid)
def test_asset_paths_are_forbidden_called(case: FidelityCase) -> None:
    venue, clock = okx_world()
    advance(clock, 1_000)
    spec, _, mode = case.value.partition("|")
    method, path = spec.split(" ", 1)
    used = state_of(venue).last_use_ms
    pending = Fault(FaultKind.CONNECT_FAIL)
    if mode == "fault":
        venue.faults.append(pending)
    reply = _forbidden_reply(venue, method, path, mode)
    recorded = venue.log[-1].phase == "FORBIDDEN_CALLED"
    assert int(recorded) == case.expected
    assert venue.forbidden == ([(method, path)] if case.expected else [])
    assert (venue.log[-1].method, venue.log[-1].path) == (method, path)
    assert not venue.log[-1].executed
    if not case.expected:
        assert venue.log[-1].phase == "READ"
        assert reply.status != 405
        if path == BALANCE:
            expect(reply, 0)
        return
    assert reply.status == 405
    assert state_of(venue).last_use_ms == used
    if mode == "fault":
        assert venue.faults.pending == [pending]
        with pytest.raises(WireFaultError):
            call(venue)
        assert venue.faults.pending == []


# =================================================================================================
# WebSocket: controls, the 30 s cut, 480 ops an hour, login (DOC L1888-2130, L56345-56399)
# =================================================================================================


def _ws(
    path: str = PUBLIC_WS, *, switches: OkxSwitches | None = None
) -> tuple[FakeOKX, ManualClock, OkxWsSession]:
    venue, clock = okx_world(switches=switches)
    return venue, clock, venue.connect_ws(path)


def _sub(session: OkxWsSession, arg: Mapping[str, str], op: str = "subscribe") -> str:
    frames = session.receive(ws_op_frame(op, [dict(arg)], "1"))
    assert len(frames) == 1
    return frames[0]


def _ws_code(text: str) -> int:
    document = frame(text)
    return int(str(document["code"])) if document.get("event") == "error" else 0


def _live_frame(name: str, index: int) -> dict[str, object]:
    frames = live(name)["frames"]
    assert isinstance(frames, list)
    message = frames[index]["msg"]
    assert isinstance(message, dict)
    return message


def _ack() -> int:
    _, _, session = _ws()
    text = _sub(session, TICKERS)
    reference = _live_frame("ws_control_public.json", 1)
    assert set(frame(text)) == set(reference)
    assert frame(text) == {
        "id": "1",
        "event": "subscribe",
        "arg": dict(TICKERS),
        "connId": session.conn_id,
    }
    reply = decode_dialect_reply(ControlDialect.OKX, text)
    assert reply is not None
    assert reply.kind is DialectReplyKind.ACK
    assert reply.names == ("tickers:" + INST_ID,)
    return 0


def _unknown(channel: str, live_index: int) -> int:
    _, _, session = _ws()
    text = _sub(session, {"channel": channel, "instId": INST_ID})
    reference = _live_frame("ws_control_public.json", live_index)
    assert frame(text)["msg"] == reference["msg"]
    assert set(frame(text)) == set(reference)
    reply = decode_dialect_reply(ControlDialect.OKX, text)
    assert reply is not None
    assert reply.kind is DialectReplyKind.ERROR
    return _ws_code(text)


def _ping() -> int:
    _, _, session = _ws()
    frames = session.receive("ping")
    assert frames == ("pong",)
    reply = decode_dialect_reply(ControlDialect.OKX, frames[0])
    assert reply is not None
    assert reply.kind is DialectReplyKind.PONG
    return 0


def _unsubscribe() -> int:
    _, _, session = _ws()
    _sub(session, TICKERS)
    text = _sub(session, TICKERS, "unsubscribe")
    assert frame(text)["event"] == "unsubscribe"
    assert session.subscriptions == []
    return _ws_code(text)


def _idle(gap_ms: int, *, subscribe: bool = True, switches: OkxSwitches | None = None) -> int:
    _, clock, session = _ws(switches=switches)
    if subscribe:
        _sub(session, TICKERS)
    advance(clock, gap_ms)
    assert session.poll() == ()
    return session.close_code or 0


def _kept_alive(*, by_data: bool) -> int:
    venue, clock, session = _ws()
    _sub(session, TICKERS)
    advance(clock, 25_000)
    if by_data:
        venue.publish(PUBLIC_WS, dict(TICKERS), [{"last": "1"}])
        assert len(session.poll()) == 1
    else:
        assert session.receive("ping") == ("pong",)
    advance(clock, 25_000)
    session.poll()
    return session.close_code or 0


def _never_subscribed(switches: OkxSwitches | None) -> int:
    _, clock, session = _ws(switches=switches)
    advance(clock, 20_000)
    assert session.receive("ping") == ("pong",)
    advance(clock, 11_000)
    session.poll()
    return session.close_code or 0


def _ops(session: OkxWsSession, arg: Mapping[str, str], count: int) -> str:
    last = ""
    for index in range(count):
        last = _sub(session, arg, "subscribe" if index % 2 == 0 else "unsubscribe")
        assert _ws_code(last) == 0
    return last


def _ops_limit(*, login: bool, rolls: bool = False, switches: OkxSwitches | None = None) -> int:
    venue, clock, session = _ws(PRIVATE_WS if login else PUBLIC_WS, switches=switches)
    arg = ORDERS_CHANNEL if login else TICKERS
    if login:
        _login(venue, session)
    _ops(session, arg, WS_OPS_PER_HOUR - int(login))
    if rolls:
        for _ in range(145):
            advance(clock, 25_000)
            assert session.receive("ping") == ("pong",)
    frames = session.receive(ws_op_frame("subscribe", [dict(arg)], "481"))
    if session.closed:
        return session.close_code or 0
    return _ws_code(frames[0])


def _ops_480() -> int:
    _, _, session = _ws()
    return _ws_code(_ops(session, TICKERS, WS_OPS_PER_HOUR))


def _candle_business() -> int:
    _, _, session = _ws(BUSINESS_WS)
    text = _sub(session, {"channel": "candle1m", "instId": INST_ID})
    reference = _live_frame("ws_control_business.json", 1)
    assert set(frame(text)) == set(reference)
    assert frame(text)["event"] == reference["event"] == "subscribe"
    return _ws_code(text)


def _login_code(
    *,
    passphrase: str | None = None,
    secret: bytes | None = None,
    age_s: int = 0,
    twice: bool = False,
) -> int:
    venue, _, session = _ws(PRIVATE_WS)
    if twice:
        _login(venue, session)
    stamp = world_ms(venue) // 1000 - age_s
    frames = session.receive(
        ws_login_frame(key_of(venue), stamp, passphrase=passphrase, secret=secret)
    )
    document = frame(frames[0])
    if document["event"] == "login":
        assert document == {"event": "login", "code": "0", "msg": "", "connId": session.conn_id}
    return int(str(document["code"]))


def _login_generic() -> int:
    venue, _, session = _ws(PRIVATE_WS, switches=okx_profile(login_failure="GENERIC_60009"))
    frames = session.receive(
        ws_login_frame(key_of(venue), world_ms(venue) // 1000, secret=b"SYNTHETIC_wrong")
    )
    return _ws_code(frames[0])


def _login_expired() -> int:
    venue, clock = okx_world()
    advance(clock, 15 * DAY_MS)
    session = venue.connect_ws(PRIVATE_WS)
    frames = session.receive(ws_login_frame(key_of(venue), world_ms(venue) // 1000))
    return _ws_code(frames[0])


def _private_unlogged() -> int:
    _, _, session = _ws(PRIVATE_WS)
    return _ws_code(_sub(session, ORDERS_CHANNEL))


def _numbers(texts: tuple[str, ...]) -> list[int]:
    found: list[int] = []
    for text in texts:
        data = frame(text)["data"]
        assert isinstance(data, list)
        assert isinstance(data[0], dict)
        found.append(int(data[0]["n"]))
    return found


def _stream(kind: FaultKind, value: int = 0) -> int:
    """Data frames n=1 then n=2, the fault scheduled for the second (faults.py stream kinds)."""
    venue, clock, session = _ws()
    _sub(session, TICKERS)
    venue.publish(PUBLIC_WS, dict(TICKERS), [{"n": "1"}])
    venue.faults.append(Fault(kind, path=PUBLIC_WS, value=value))
    venue.publish(PUBLIC_WS, dict(TICKERS), [{"n": "2"}])
    first = _numbers(session.poll())
    advance(clock, value)
    later = _numbers(session.poll())
    if kind is FaultKind.STREAM_REORDER:
        return first[0]
    if kind is FaultKind.STREAM_DELAY:
        assert (first, later) == ([1], [2])
        return len(later)
    return len(first + later)


_WS: Final[Mapping[str, Callable[[], int]]] = MappingProxyType(
    {
        "ack": _ack,
        "unknown-channel": lambda: _unknown("nosuchchannel", 17),
        "candle-public": lambda: _unknown("candle1m", 19),
        "candle-business": _candle_business,
        "ping": _ping,
        "unsubscribe": _unsubscribe,
        "idle-30s": lambda: _idle(30_000),
        "idle-30s+1ms": lambda: _idle(30_001),
        "pong-keeps": lambda: _kept_alive(by_data=False),
        "data-keeps": lambda: _kept_alive(by_data=True),
        "never-subscribed": lambda: _never_subscribed(None),
        "never-subscribed-off": lambda: _never_subscribed(okx_profile(unsubscribed_cut=False)),
        "ops-480": _ops_480,
        "ops-481": lambda: _ops_limit(login=False),
        "ops-login": lambda: _ops_limit(login=True),
        "ops-rolls": lambda: _ops_limit(login=False, rolls=True),
        "ops-close": lambda: _ops_limit(login=False, switches=okx_profile(ops_over_limit="CLOSE")),
        "private-unlogged": _private_unlogged,
        "login-ok": _login_code,
        "login-sign": lambda: _login_code(secret=b"SYNTHETIC_wrong"),
        "login-passphrase": lambda: _login_code(passphrase="SYNTHETIC_wrong"),
        "login-stale": lambda: _login_code(age_s=31),
        "login-repeated": lambda: _login_code(twice=True),
        "login-expired": _login_expired,
        "login-generic": _login_generic,
        "drop": lambda: _stream(FaultKind.STREAM_DROP),
        "dup": lambda: _stream(FaultKind.STREAM_DUP),
        "reorder": lambda: _stream(FaultKind.STREAM_REORDER),
        "delay": lambda: _stream(FaultKind.STREAM_DELAY, 100),
    }
)
_LF: Final = "SWITCH LOGIN_FAILURE=SPECIFIC UNVERIFIED"
_FI: Final = "faults.py (synthetic injection, not vendor behaviour)"
WS: Final = (
    row("subscribe ack", "ack", 0, "LIVE ws_control_public.json; DOC L2095-2105"),
    row("unknown channel", "unknown-channel", 60018, "LIVE ws_control_public.json; DOC L56365"),
    row("candle1m on /public", "candle-public", 60018, "LIVE ws_control_public.json; DOC L37767"),
    row("candle1m on /business", "candle-business", 0, "LIVE ws_control_business.json; DOC L37767"),
    row("text ping, text pong", "ping", 0, "LIVE ws_control_public.json; DOC L1910-1912"),
    row("unsubscribe ack", "unsubscribe", 0, "LIVE ws_control_public.json; DOC L2131-2175"),
    row("idle 30 s stays open", "idle-30s", 0, "DOC L1904 (MORE than 30 s)"),
    row("idle 30 s + 1 ms is cut", "idle-30s+1ms", 4004, "DOC L1904; SWITCH IDLE_CLOSE_CODE"),
    row("a pong keeps it open", "pong-keeps", 0, "DOC L1904-1912"),
    row("pushed data keeps it open", "data-keeps", 0, "DOC L1904"),
    row("never subscribed is cut", "never-subscribed", 4004, "DOC L1904; SWITCH UNSUBSCRIBED_CUT"),
    row(
        "UNSUBSCRIBED_CUT off",
        "never-subscribed-off",
        0,
        "SWITCH UNSUBSCRIBED_CUT=False (counterfactual)",
    ),
    row("480 ops in an hour", "ops-480", 0, "DOC L1900"),
    row("the 481st op", "ops-481", 60014, "DOC L1900, L56363; SWITCH OPS_OVER_LIMIT"),
    row("login counts toward 480", "ops-login", 60014, "DOC L1900; SWITCH OPS_OVER_LIMIT"),
    row("the hour rolls", "ops-rolls", 0, "DOC L1900; SWITCH OPS_WINDOW=ROLLING UNVERIFIED"),
    row("OPS_OVER_LIMIT=CLOSE", "ops-close", 1008, "SWITCH OPS_OVER_LIMIT=CLOSE (alternative)"),
    row("private channel before login", "private-unlogged", 60011, "DOC L56357"),
    row("login", "login-ok", 0, "DOC L1958-1997, L2030-2040"),
    row("login wrong secret", "login-sign", 60007, "DOC L56351; " + _LF),
    row("login wrong passphrase", "login-passphrase", 60024, "DOC L56371; " + _LF),
    row("login 31 s old", "login-stale", 60006, "DOC L2040, L56349; " + _LF),
    row("login twice", "login-repeated", 60031, "DOC L56379"),
    row("login with an expired key", "login-expired", 60032, "DOC L1814, L56381; " + _LF),
    row("LOGIN_FAILURE=GENERIC_60009", "login-generic", 60009, "DOC L1999-2006 (alternative)"),
    row("STREAM_DROP", "drop", 1, _FI),
    row("STREAM_DUP", "dup", 3, _FI),
    row("STREAM_REORDER", "reorder", 2, _FI),
    row("STREAM_DELAY", "delay", 1, _FI),
)


@pytest.mark.parametrize("case", WS, ids=cid)
def test_websocket_rows(case: FidelityCase) -> None:
    assert _WS[case.value]() == case.expected


# =================================================================================================
# Faults (faults.py): explicit synthetic injection, answered with the DOC codes
# =================================================================================================


def _rest_fault(kind: FaultKind, value: int = 0, path: str = CONFIG) -> int:
    venue, _ = okx_world()
    venue.faults.append(Fault(kind, value=value))
    reply = call(venue, path, (("ccy", "USDT"),) if path == BALANCE else ())
    assert venue.log[-1].phase == "READ"
    return code_of(reply)


def _maintenance() -> int:
    venue, clock = okx_world()
    venue.faults.append(Fault(FaultKind.MAINTENANCE, value=60_000))
    code = code_of(call(venue))
    status = rows_of(expect(venue.handle(OkxRequest("GET", "/api/v5/system/status")), 0))
    assert [item["state"] for item in status] == ["ongoing"]
    assert code_of(venue.handle(OkxRequest("GET", "/api/v5/market/tickers", "instType=SWAP")))
    advance(clock, 60_000)
    assert code_of(call(venue)) == 0
    return code


def _rotated() -> int:
    venue, _ = okx_world()
    venue.faults.append(Fault(FaultKind.PASSPHRASE_WRONG))
    first = code_of(call(venue))
    assert code_of(call(venue)) == first
    return first


def _wire(kind: FaultKind) -> int:
    venue, _ = okx_world()
    venue.faults.append(Fault(kind))
    with pytest.raises(WireFaultError) as found:
        call(venue)
    assert found.value.phase == ("CONNECT" if kind is FaultKind.CONNECT_FAIL else "READ")
    assert venue.log[-1].phase == found.value.phase
    assert not venue.log[-1].executed
    return 0


def _unmodelled() -> int:
    venue, _ = okx_world()
    venue.faults.append(Fault(FaultKind.BAN_418))
    with pytest.raises(ValueError, match="does not model"):
        call(venue)
    return 0


_FAULTS: Final[Mapping[str, Callable[[], int]]] = MappingProxyType(
    {
        "rate": lambda: _rest_fault(FaultKind.RATE_429),
        "refuse": lambda: _rest_fault(FaultKind.REFUSE_503),
        "unknown": lambda: _rest_fault(FaultKind.HTTP_503_UNKNOWN),
        "timeout": lambda: _rest_fault(FaultKind.HTTP_408),
        "symbol": lambda: _rest_fault(FaultKind.SYMBOL_RESTRICT),
        "region": lambda: _rest_fault(FaultKind.REGION_RESTRICT),
        "key-expire": lambda: _rest_fault(FaultKind.KEY_EXPIRE),
        "skew": lambda: _rest_fault(FaultKind.CLOCK_SKEW, 31_000),
        "skew-within": lambda: _rest_fault(FaultKind.CLOCK_SKEW, 30_000),
        "perm-flip-read": lambda: _rest_fault(FaultKind.PERMISSION_FLIP, path=BALANCE),
        "maintenance": _maintenance,
        "passphrase": _rotated,
        "drop": lambda: _wire(FaultKind.DROP_RESPONSE),
        "connect": lambda: _wire(FaultKind.CONNECT_FAIL),
        "unmodelled": _unmodelled,
    }
)
FAULTS: Final = (
    row("RATE_429", "rate", 50011, "DOC L54127; " + _FI),
    row("REFUSE_503", "refuse", 50001, "DOC L54107; " + _FI),
    row("HTTP_503_UNKNOWN", "unknown", 50001, "DOC L54107; " + _FI),
    row("HTTP_408", "timeout", 50004, "DOC L54111; " + _FI),
    row("SYMBOL_RESTRICT", "symbol", 50033, "DOC L54169; " + _FI),
    row("REGION_RESTRICT", "region", 50051, "DOC L54201; " + _FI),
    row("KEY_EXPIRE", "key-expire", 50119, _GONE + "; " + _FI),
    row("CLOCK_SKEW 31 s", "skew", 50102, "DOC L1837, L54249; " + _FI),
    row("CLOCK_SKEW 30 s", "skew-within", 0, "DOC L1837; " + _FI),
    row("PERMISSION_FLIP still reads", "perm-flip-read", 0, "DOC L1802 (Read); " + _FI),
    row("MAINTENANCE", "maintenance", 50001, "DOC L53712-53760; SWITCH MAINTENANCE_CODE"),
    row("PASSPHRASE_WRONG", "passphrase", 50105, "DOC L54255; " + _FI),
    row("DROP_RESPONSE", "drop", 0, _FI),
    row("CONNECT_FAIL", "connect", 0, _FI),
    row("FakeBinance-only fault refused", "unmodelled", 0, _FI),
)


@pytest.mark.parametrize("case", FAULTS, ids=cid)
def test_fault_rows(case: FidelityCase) -> None:
    assert _FAULTS[case.value]() == case.expected


# =================================================================================================
# Determinism, switches and the meta-mutations
# =================================================================================================


def test_determinism_trace_is_repeatable_in_process() -> None:
    first = determinism_trace()
    assert first == determinism_trace()
    document = json.loads(first)
    assert document["ws_close"] == 4004
    assert document["forbidden"] == [["GET", "/api/v5/asset/balances"]]


def test_switches_are_closed() -> None:
    with pytest.raises(ValueError, match="unknown"):
        okx_profile(no_such_switch=True)
    with pytest.raises(ValueError, match="closed"):
        okx_profile(gone_key_code=50000)


def test_row_inventory() -> None:
    groups = (
        AUTH,
        STAMP,
        IDLE,
        CONFIG_ROWS,
        PUBLIC,
        PUBLIC_ERRORS,
        KNOWN,
        PRIVATE,
        FORBIDDEN,
        WS,
        FAULTS,
    )
    cases = [case for group in groups for case in group]
    assert len(cases) >= 90
    assert len({(case.label, case.value) for case in cases}) == len(cases)
    sources = ("DOC L", "LIVE", "SWITCH", _PLAN, "faults.py")
    assert all(any(source in case.citation for source in sources) for case in cases)


def test_meta_fo03_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def lenient(self: FakeOKX, stamp_ms: int, now_ms: int) -> bool:
        del self
        return abs(stamp_ms - now_ms) > 31_000

    monkeypatch.setattr(FakeOKX, "_skewed", lenient)
    with pytest.raises(AssertionError):
        test_rest_timestamp_rows(pick(STAMP, "skew +31 s"))


def test_meta_fo04_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def unchecked(self: FakeOKX, state: KeyState, phrase: str) -> None:
        del self, state, phrase

    monkeypatch.setattr(FakeOKX, "_check_passphrase", unchecked)
    with pytest.raises(AssertionError):
        test_signed_read_authentication(pick(AUTH, "wrong passphrase"))


def test_meta_fo04_ws_login_passphrase_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """FO-04 on the WebSocket: the login passphrase unchecked (DOC L56371 60024)."""

    def unchecked(state: KeyState, phrase: str) -> bool:
        del state, phrase
        return True

    monkeypatch.setattr(OkxWsSession, "_passphrase_ok", staticmethod(unchecked))
    with pytest.raises(AssertionError):
        test_websocket_rows(pick(WS, "login wrong passphrase"))


def test_meta_mv11_requesting_key_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """account/config answering from the first key of the account, not the requesting one."""
    original = FakeOKX._config

    def first_key(self: FakeOKX, state: KeyState) -> list[object]:
        del state
        return original(self, next(iter(self.keys.values())))

    monkeypatch.setattr(FakeOKX, "_config", first_key)
    with pytest.raises(AssertionError):
        test_account_config_read(pick(CONFIG_ROWS, "perm and ip of the requesting key (two keys)"))


def test_meta_mv11_known_instrument_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """The original defect: only the one instruments_swap_btc.json record counts as known."""

    def btc_only(self: FakeOKX, inst_id: str) -> None:
        del self
        if inst_id != INST_ID:
            raise OkxRefusalError(51001, data=False)

    monkeypatch.setattr(FakeOKX, "_known", btc_only)
    with pytest.raises(AssertionError):
        test_served_instruments_are_known(
            pick(KNOWN, "no served instrument is 51001 on any per-instrument read")
        )


def test_meta_fo06_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def never(self: FakeOKX, state: KeyState, now_ms: int) -> bool:
        del self, state, now_ms
        return False

    monkeypatch.setattr(FakeOKX, "_inactive", never)
    with pytest.raises(AssertionError):
        test_inactivity_expiry(pick(IDLE, "trade, no IP, 14 d + 1 min unused"))


def test_meta_mv11_asset_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def allowed(path: str) -> bool:
        del path
        return False

    monkeypatch.setattr(FakeOKX, "_forbidden", staticmethod(allowed))
    with pytest.raises(AssertionError):
        test_asset_paths_are_forbidden_called(pick(FORBIDDEN, "asset transfer"))


def test_meta_mv11_idle_cut_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def awake(self: OkxWsSession, mono: int) -> bool:
        del self, mono
        return False

    monkeypatch.setattr(OkxWsSession, "_idle", awake)
    with pytest.raises(AssertionError):
        test_websocket_rows(pick(WS, "idle 30 s + 1 ms is cut"))


def test_meta_mv11_ops_limit_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def unlimited(self: OkxWsSession, mono: int) -> bool:
        del self, mono
        return False

    monkeypatch.setattr(OkxWsSession, "_over_limit", unlimited)
    with pytest.raises(AssertionError):
        test_websocket_rows(pick(WS, "the 481st op"))


def test_seconds_constant_is_the_doc_value() -> None:
    assert WS_IDLE_NS == 30 * NS_PER_S
    assert OkxBalance("USDT", Fraction(1), Fraction(1)).row()["eq"] == "1"


# =================================================================================================
# MV16: the WRITE side (place, cancel, algo, cancel-algos, set-leverage, Cancel All After)
# =================================================================================================
#
# Every write here is a POST signed as the SafeBox signs it (``signed_write``: the JSON body with
# sorted keys, reduceOnly a Boolean, the expTime header). Prices are SYNTHETIC (``wworld``: mark,
# last and index 100, band [50, 150]); BTC-USDT-SWAP's ctVal 0.01, lotSz and minSz 0.01 are LIVE.

F: Final = Fraction
MID: Final = Fraction(100)
WRITE_FACTS: Final = "SYNTHETIC prices (wworld)"


def _write_world(account: OkxAccount, changes: dict[str, object]) -> tuple[FakeOKX, ManualClock]:
    venue, clock = okx_world(switches=okx_profile(**changes) if changes else None, account=account)
    venue.set_balance(OkxBalance("USDT", F(10000), F(10000)))
    venue.set_market(INST_ID, mark=MID, last=MID, index=MID, buy_lmt=F(150), sell_lmt=F(50))
    return venue, clock


def wworld(**changes: object) -> tuple[FakeOKX, ManualClock]:
    """A net-mode write world: 10000 USDT available, BTC at 100 inside the band [50, 150]."""
    return _write_world(SYNTHETIC_ACCOUNT, changes)


def hedge_world(**changes: object) -> tuple[FakeOKX, ManualClock]:
    """The same world in long/short position mode."""
    return _write_world(replace(SYNTHETIC_ACCOUNT, pos_mode="long_short_mode"), changes)


def order_doc(**changes: object) -> dict[str, object]:
    """An ioc buy of 3 contracts at 100 (the product's entry shape); None drops a field."""
    document: dict[str, object] = {
        "clOrdId": "SYNTHETICo1",
        "instId": INST_ID,
        "ordType": "ioc",
        "px": "100",
        "side": "buy",
        "sz": "3",
        "tdMode": "isolated",
    }
    document.update(changes)
    return {name: value for name, value in document.items() if value is not None}


def stop_doc(**changes: object) -> dict[str, object]:
    """A reduce-only sell stop of 3 contracts at mark 90, market execution (the product's)."""
    document: dict[str, object] = {
        "algoClOrdId": "SYNTHETICs1",
        "instId": INST_ID,
        "ordType": "conditional",
        "reduceOnly": True,
        "side": "sell",
        "slOrdPx": "-1",
        "slTriggerPx": "90",
        "slTriggerPxType": "mark",
        "sz": "3",
        "tdMode": "isolated",
    }
    document.update(changes)
    return {name: value for name, value in document.items() if value is not None}


def post(
    venue: FakeOKX,
    path: str,
    document: object,
    *,
    exp_time_ms: int | None = None,
    tamper: Tamper | None = None,
) -> WireReply:
    request = signed_write(
        path,
        document,
        key=key_of(venue),
        timestamp_ms=world_ms(venue),
        exp_time_ms=exp_time_ms,
        tamper=tamper,
    )
    return venue.handle(request)


def raw_post(venue: FakeOKX, path: str, body: bytes, *, content_type: bool = True) -> WireReply:
    """A POST whose exact body bytes are signed (an empty or malformed body)."""
    stamp = iso_ms(world_ms(venue))
    headers = [
        ("OK-ACCESS-KEY", SYNTHETIC_KEY),
        ("OK-ACCESS-SIGN", rest_signature(SYNTHETIC_SECRET, stamp + "POST" + path, body)),
        ("OK-ACCESS-TIMESTAMP", stamp),
        ("OK-ACCESS-PASSPHRASE", SYNTHETIC_PHRASE),
    ]
    if content_type:
        headers.append(("Content-Type", JSON_CONTENT))
    return venue.handle(OkxRequest("POST", path, "", tuple(headers), body))


def outcome(reply: WireReply) -> int:
    """0, the first failed item's sCode (top code 1 or 2, HTTP 200), or the top-level code with
    its DOC HTTP status."""
    body = body_of(reply)
    top = str(body["code"])
    if top in {"1", "2"}:
        assert reply.status == 200
        failed = [str(item["sCode"]) for item in rows_of(body) if str(item["sCode"]) != "0"]
        return int(failed[0])
    code = int(top)
    assert reply.status == (200 if code == 0 else ERRORS[code][0])
    return code


def placed(venue: FakeOKX, **changes: object) -> OkxOrder:
    """Place ``order_doc(**changes)``; the order the answer names."""
    item = rows_of(expect(post(venue, WRITE_ORDER, order_doc(**changes)), 0))[0]
    return venue.orders[str(item["ordId"])]


def rest(venue: FakeOKX, client: str = "SYNTHETICr1", **changes: object) -> OkxOrder:
    """A resting limit order (no liquidity scripted)."""
    return placed(venue, clOrdId=client, ordType="limit", **changes)


def long_of(venue: FakeOKX, size: str = "3") -> None:
    """Open a net long of ``size`` contracts at 100 through an ioc buy with a scripted fill."""
    client = "SYNTHETICopen" + size.replace(".", "")
    venue.script_fills(client, (ScriptFill(F(size), MID),))
    placed(venue, clOrdId=client, sz=size)


def net_pos(venue: FakeOKX) -> Fraction:
    found = venue.positions.get(INST_ID)
    return F(0) if found is None else found.pos


def avail(venue: FakeOKX) -> Fraction:
    return venue.balances["USDT"].avail_bal


def algo_named(venue: FakeOKX, client: str) -> OkxAlgo:
    return next(algo for algo in venue.algos.values() if algo.algo_cl_ord_id == client)


def logged_in(venue: FakeOKX, path: str, *channels: Mapping[str, str]) -> OkxWsSession:
    session = venue.connect_ws(path)
    _login(venue, session)
    if channels:
        frames = session.receive(ws_op_frame("subscribe", [dict(arg) for arg in channels], "9"))
        assert all(frame(text)["event"] == "subscribe" for text in frames[: len(channels)])
    return session


POSITIONS_CHANNEL: Final = MappingProxyType({"channel": "positions", "instType": "SWAP"})
ALGO_CHANNEL: Final = MappingProxyType({"channel": "orders-algo", "instType": "SWAP"})


# --- placement -----------------------------------------------------------------------------------


def _place(**changes: object) -> int:
    venue, _ = wworld()
    return outcome(post(venue, WRITE_ORDER, order_doc(**changes)))


def _place_with(document: dict[str, object], **switches: object) -> int:
    venue, _ = wworld(**switches)
    return outcome(post(venue, WRITE_ORDER, document))


def _answer_shape() -> int:
    venue, _ = wworld()
    body = expect(post(venue, WRITE_ORDER, order_doc()), 0)
    assert set(body) == {"code", "data", "inTime", "msg", "outTime"}
    item = rows_of(body)[0]
    assert set(item) == {"clOrdId", "ordId", "sCode", "sMsg", "subCode", "tag", "ts"}
    assert str(item["ordId"]).isdigit()
    assert item["clOrdId"] == "SYNTHETICo1"
    return 0


def _ack_is_not_state() -> int:
    """DOC L10849-10889 (no state in the answer), L11404 (sCode 0 is acceptance only)."""
    venue, _ = wworld()
    venue.script_fills("SYNTHETICo1", (ScriptFill(F(3), MID),))
    item = rows_of(expect(post(venue, WRITE_ORDER, order_doc()), 0))[0]
    assert not {"state", "accFillSz", "fillSz", "avgPx"} & set(item)
    assert venue.orders[str(item["ordId"])].state == "filled"
    return 0


def _omitted_client() -> int:
    venue, _ = wworld()
    item = rows_of(expect(post(venue, WRITE_ORDER, order_doc(clOrdId=None)), 0))[0]
    assert item["clOrdId"] == ""
    return 0


def _case_sensitive() -> int:
    venue, _ = wworld()
    rest(venue, "SYNTHETICabc")
    return outcome(post(venue, WRITE_ORDER, order_doc(clOrdId="SYNTHETICABC", ordType="limit")))


def _duplicate() -> int:
    venue, _ = wworld()
    first = rest(venue, "SYNTHETICdup")
    code = outcome(post(venue, WRITE_ORDER, order_doc(clOrdId="SYNTHETICdup", ordType="limit")))
    assert [o.ord_id for o in venue.orders.values() if o.cl_ord_id == "SYNTHETICdup"] == [
        first.ord_id
    ]
    return code


def _reuse(terminal: str) -> int:
    venue, _ = wworld()
    if terminal == "filled":
        venue.script_fills("SYNTHETICre", (ScriptFill(F(3), MID),))
    first = placed(venue, clOrdId="SYNTHETICre")
    assert first.state == terminal
    return outcome(post(venue, WRITE_ORDER, order_doc(clOrdId="SYNTHETICre")))


def _string_flag() -> int:
    return _place(reduceOnly="true")


def _item_form() -> int:
    venue, _ = wworld(error_form="ITEM")
    reply = post(venue, WRITE_ORDER, order_doc(clOrdId="A" * 33))
    assert reply.status == 200
    assert body_of(reply)["code"] == "1"
    return outcome(reply)


_PLACE: Final[Mapping[str, Callable[[], int]]] = MappingProxyType(
    {
        "shape": _answer_shape,
        "ack-not-state": _ack_is_not_state,
        "cid-32": lambda: _place(clOrdId="A" * 32),
        "cid-33": lambda: _place(clOrdId="A" * 33),
        "cid-dash": lambda: _place(clOrdId="SYNTHETIC-1"),
        "cid-underscore": lambda: _place(clOrdId="SYNTHETIC_1"),
        "cid-digits": lambda: _place(clOrdId="1234567890"),
        "cid-omitted": _omitted_client,
        "cid-case": _case_sensitive,
        "cid-duplicate": _duplicate,
        "cid-after-filled": lambda: _reuse("filled"),
        "cid-after-canceled": lambda: _reuse("canceled"),
        "tag-16": lambda: _place(tag="T" * 16),
        "tag-17": lambda: _place(tag="T" * 17),
        "no-sz": lambda: _place(sz=None),
        "no-inst": lambda: _place(instId=None),
        "unknown-inst": lambda: _place(instId="NOSUCHCOIN-USDT-SWAP"),
        "preopen": lambda: _place(instId="DNA-USDT-SWAP"),
        "ordtype": lambda: _place(ordType="stop"),
        "side": lambda: _place(side="long"),
        "limit-no-px": lambda: _place(ordType="limit", px=None),
        "px-text": lambda: _place(px="abc"),
        "fok-cancel-both": lambda: _place(ordType="fok", stpMode="cancel_both"),
        "stp-unknown": lambda: _place(stpMode="cancel_none"),
        "td-cash": lambda: _place(tdMode="cash"),
        "td-cross": lambda: _place(tdMode="cross"),
        "isolated-off": lambda: _place_with(order_doc(), isolated_swap=False),
        "reduce-text": _string_flag,
        "error-form-item": _item_form,
    }
)


_TOP: Final = "top level: DOC HTTP 400; SWITCH ERROR_FORM=BY_STATUS UNVERIFIED"
PLACE: Final = (
    row("ioc entry accepted, answer shape", "shape", 0, "DOC L10711-10889"),
    row("the answer carries no order state", "ack-not-state", 0, "DOC L10849-10889, L11404"),
    row("clOrdId 32 alphanumerics", "cid-32", 0, "DOC L10777"),
    row("clOrdId 33 alphanumerics (FO-01)", "cid-33", 51000, "DOC L10777, L54295; " + _TOP),
    row("clOrdId with a dash", "cid-dash", 51000, "DOC L10777; " + _TOP),
    row("clOrdId with an underscore", "cid-underscore", 51000, "DOC L10777; " + _TOP),
    row("clOrdId all numbers", "cid-digits", 0, "DOC L10777"),
    row("clOrdId omitted", "cid-omitted", 0, "DOC L10777 (Required: No)"),
    row("clOrdId is case-sensitive", "cid-case", 0, "DOC L10777"),
    row("clOrdId of a pending order", "cid-duplicate", 51016, "DOC L10929, L54381"),
    row("clOrdId after its order filled", "cid-after-filled", 0, "DOC L10929"),
    row("clOrdId after its order canceled", "cid-after-canceled", 0, "DOC L10929"),
    row("tag 16 alphanumerics", "tag-16", 0, "DOC L10779"),
    row("tag 17 alphanumerics", "tag-17", 51000, "DOC L10779; " + _TOP),
    row("sz missing", "no-sz", 50014, "DOC L10787, L54133"),
    row("instId missing", "no-inst", 50014, "DOC L10771, L54133"),
    row("unknown instId", "unknown-inst", 51001, "DOC L54297"),
    row("preopen instrument (LIVE DNA-USDT-SWAP)", "preopen", 51021, "LIVE; DOC L54391"),
    row("ordType stop", "ordtype", 51000, "DOC L10785; " + _TOP),
    row("side long", "side", 51000, "DOC L10781; " + _TOP),
    row("limit without px", "limit-no-px", 50014, "DOC L10789, L54133"),
    row("px not a decimal", "px-text", 51000, "DOC L10789; " + _TOP),
    row("fok with cancel_both", "fok-cancel-both", 50016, "DOC L11091, L54137"),
    row("unknown stpMode", "stp-unknown", 51000, "DOC L10809; " + _TOP),
    row("tdMode cash on SWAP", "td-cash", 51000, "DOC L10773, L10911; " + _TOP),
    row("tdMode cross on SWAP", "td-cross", 0, "DOC L10911"),
    row(
        "ISOLATED_SWAP=False refuses isolated",
        "isolated-off",
        51000,
        "SWITCH ISOLATED_SWAP=False (counterfactual, DOC L10773 literal reading)",
    ),
    row("reduceOnly as the text true", "reduce-text", 51000, "DOC L10797 (Boolean); " + _TOP),
    row(
        "ERROR_FORM=ITEM answers 51000 per item",
        "error-form-item",
        51000,
        "SWITCH ERROR_FORM=ITEM (counterfactual); DOC L54101",
    ),
)


@pytest.mark.parametrize("case", PLACE, ids=cid)
def test_place_order_rows(case: FidelityCase) -> None:
    assert _PLACE[case.value]() == case.expected


# --- sz in contracts, the lot and the minimum (DOC L10979, L38067-38069) ------------------------


def _contracts() -> int:
    """FO-05: sz 3 is 3 contracts: 3 x ctVal 0.01 x mark 100 / lever 5 = 0.6 USDT margin."""
    venue, _ = wworld()
    before = avail(venue)
    venue.script_fills("SYNTHETICo1", (ScriptFill(F(3), MID),))
    order = placed(venue)
    assert (order.acc_fill_sz, order.state) == (F(3), "filled")
    assert net_pos(venue) == 3
    assert venue.positions[INST_ID].margin == F(6, 10)
    assert before - avail(venue) == F(6, 10)
    fill = venue.fills[-1].row()
    assert (fill["fillSz"], fill["fillPx"]) == ("3", "100")
    return 0


def _eth_lot() -> int:
    """ETH-USDT-SWAP (LIVE ctVal 0.1, lotSz 0.01): sz 2.5 is 250 lots of contracts."""
    venue, _ = wworld()
    venue.set_market(
        "ETH-USDT-SWAP", mark=F(10), last=F(10), index=F(10), buy_lmt=F(20), sell_lmt=F(5)
    )
    venue.script_fills("SYNTHETICe", (ScriptFill(F(5, 2), F(10)),))
    placed(venue, instId="ETH-USDT-SWAP", sz="2.5", px="10", clOrdId="SYNTHETICe")
    position = venue.positions["ETH-USDT-SWAP"]
    assert position.pos == F(5, 2)
    assert position.margin == F(5, 2) * F(1, 10) * 10 / 5
    return 0


_SIZE: Final[Mapping[str, Callable[[], int]]] = MappingProxyType(
    {
        "three": _contracts,
        "lot": lambda: _place(sz="0.015"),
        "min": lambda: _place(sz="0.01"),
        "zero": lambda: _place(sz="0"),
        "negative": lambda: _place(sz="-1"),
        "exponent": lambda: _place(sz="1e2"),
        "eth": _eth_lot,
    }
)


SIZE: Final = (
    row("sz 3 is 3 contracts (FO-05)", "three", 0, "DOC L10979"),
    row("sz not a multiple of lotSz (FO-05)", "lot", 51121, "DOC L38067, L54643"),
    row("sz equal to minSz", "min", 0, "DOC L38069; LIVE minSz 0.01"),
    row("sz 0 below minSz", "zero", 51020, "DOC L38069, L54389"),
    row("sz negative", "negative", 51000, "DOC L10787; " + _TOP),
    row("sz with an exponent", "exponent", 51000, "DOC L10787 (String decimal); " + _TOP),
    row("ETH sz 2.5 contracts of ctVal 0.1", "eth", 0, "DOC L10979; LIVE ETH-USDT-SWAP rules"),
)


@pytest.mark.parametrize("case", SIZE, ids=cid)
def test_size_in_contracts_rows(case: FidelityCase) -> None:
    assert _SIZE[case.value]() == case.expected


# --- the price band and margin (DOC L10803, L54333; L10713, L54339) -------------------------------


def _band_refusal(side: str, px: str) -> int:
    venue, _ = wworld()
    reply = post(venue, WRITE_ORDER, order_doc(side=side, px=px))
    message = str(rows_of(body_of(reply))[0]["sMsg"])
    assert "max buy price: 150" in message
    assert "min sell price: 50" in message
    return outcome(reply)


def _amend_to_band() -> int:
    venue, _ = wworld()
    order = placed(venue, px="160", pxAmendType="1", ordType="limit")
    assert order.px == 150
    return 0


def _no_margin() -> int:
    venue, _ = wworld()
    venue.set_balance(OkxBalance("USDT", F(1, 100), F(1, 100)))
    reply = post(venue, WRITE_ORDER, order_doc(sz="100"))
    assert rows_of(body_of(reply))[0]["subCode"] == "1001"
    return outcome(reply)


def _reduce_needs_no_margin() -> int:
    venue, _ = wworld()
    long_of(venue)
    venue.balances["USDT"].avail_bal = F(0)
    return outcome(post(venue, WRITE_ORDER, order_doc(side="sell", reduceOnly=True)))


def _frozen_released() -> int:
    venue, _ = wworld()
    before = avail(venue)
    order = rest(venue)
    assert before - avail(venue) == F(6, 10)
    expect(post(venue, WRITE_CANCEL, {"instId": INST_ID, "ordId": order.ord_id}), 0)
    assert avail(venue) == before
    return 0


def _lever_margin() -> int:
    venue, _ = wworld()
    lever = {"instId": INST_ID, "lever": "10", "mgnMode": "isolated"}
    expect(post(venue, WRITE_LEVERAGE, lever), 0)
    before = avail(venue)
    rest(venue)
    assert before - avail(venue) == F(3, 10)
    return 0


_BAND: Final[Mapping[str, Callable[[], int]]] = MappingProxyType(
    {
        "buy-over": lambda: _band_refusal("buy", "151"),
        "sell-under": lambda: _band_refusal("sell", "49"),
        "buy-edge": lambda: _place(px="150"),
        "sell-edge": lambda: _place(side="sell", px="50"),
        "sell-over-buy-limit": lambda: _place(side="sell", px="160"),
        "amend": _amend_to_band,
        "amend-bad": lambda: _place(pxAmendType="2"),
        "margin": _no_margin,
        "reduce-margin": _reduce_needs_no_margin,
        "frozen": _frozen_released,
        "lever": _lever_margin,
    }
)
BAND: Final = (
    row("buy px above buyLmt", "buy-over", 51006, "DOC L10803 (pxAmendType 0), L54333"),
    row("sell px below sellLmt", "sell-under", 51006, "DOC L10803, L54333"),
    row("buy px at buyLmt", "buy-edge", 0, "DOC L54333 (max buy price)"),
    row("sell px at sellLmt", "sell-edge", 0, "DOC L54333 (min sell price)"),
    row("sell px above buyLmt", "sell-over-buy-limit", 0, "DOC L38942-38944, L54333"),
    row("pxAmendType 1 moves px to the band", "amend", 0, "DOC L10803"),
    row("pxAmendType 2", "amend-bad", 51000, "DOC L10803; " + _TOP),
    row("insufficient margin", "margin", 51008, "DOC L10713, L10979, L54339 (51008_1001)"),
    row("reduce-only needs no margin", "reduce-margin", 0, "DOC L10983"),
    row("a resting order's margin is released on cancel", "frozen", 0, "DOC L10713"),
    row("set-leverage halves the margin", "lever", 0, "DOC L4618, L10979"),
)


@pytest.mark.parametrize("case", BAND, ids=cid)
def test_band_and_margin_rows(case: FidelityCase) -> None:
    assert _BAND[case.value]() == case.expected


# --- execution by ordType (DOC L10955-10965) --------------------------------------------------


def _executed(ord_type: str, fills: tuple[ScriptFill, ...], **changes: object) -> OkxOrder:
    venue, _ = wworld(**changes)
    if fills:
        venue.script_fills("SYNTHETICx", fills)
    px = None if ord_type in {"market", "optimal_limit_ioc"} else "100"
    side = "sell" if ord_type == "optimal_limit_ioc" else "buy"
    if side == "sell":
        long_of(venue)
    reduce = True if side == "sell" else None
    return placed(
        venue, clOrdId="SYNTHETICx", ordType=ord_type, px=px, side=side, reduceOnly=reduce
    )


def _state(order: OkxOrder) -> str:
    return order.state + ":" + exact_text(order.acc_fill_sz)


def _maker() -> str:
    venue, _ = wworld()
    order = rest(venue)
    venue.fill(order.ord_id, F(1), MID, fee=F(-1, 100))
    first = _state(order)
    venue.fill(order.ord_id, F(2), F(99), fee=F(-2, 100))
    assert venue.fills[-1].row()["execType"] == "M"
    return first + "/" + _state(order)


def _exact_pnl() -> str:
    """Open 1 at 100 and 2 at 101, close 3 at 101: from the EXACT entry 302/3 (shown rounded as
    100.6666666667) the realized PnL is exactly 3 x 0.01 x (101 - 302/3) = 0.01 USDT."""
    venue, _ = wworld()
    long_of(venue, "1")
    venue.script_fills("SYNTHETICadd", (ScriptFill(F(2), F(101)),))
    placed(venue, clOrdId="SYNTHETICadd", sz="2", px="101")
    shown = str(venue.positions[INST_ID].row("900000")["avgPx"])
    venue.script_fills("SYNTHETICout", (ScriptFill(F(3), F(101)),))
    placed(venue, clOrdId="SYNTHETICout", side="sell", sz="3", px="101", reduceOnly=True)
    pnl = venue.fills[-1].fill_pnl
    assert venue.balances["USDT"].cash_bal == F(10000) + pnl
    return shown + "/" + exact_text(pnl)


_EXEC: Final[Mapping[str, Callable[[], str]]] = MappingProxyType(
    {
        "ioc-empty": lambda: _state(_executed("ioc", ())),
        "ioc-full": lambda: _state(_executed("ioc", (ScriptFill(F(3), F(99)),))),
        "fok-short": lambda: _state(_executed("fok", (ScriptFill(F(2), MID),))),
        "fok-full": lambda: _state(_executed("fok", (ScriptFill(F(3), MID),))),
        "post-crosses": lambda: _state(_executed("post_only", (ScriptFill(F(1), MID),))),
        "post-rests": lambda: _state(_executed("post_only", ())),
        "limit-maker": _maker,
        "olioc": lambda: _state(_executed("optimal_limit_ioc", (ScriptFill(F(1), F(50)),))),
        "market-rests": lambda: _market_rest(market_rest_at_band=True),
        "market-cancel": lambda: _market_rest(market_rest_at_band=False),
        "exact-pnl": _exact_pnl,
    }
)


def _market_rest(**switches: object) -> str:
    order = _executed("market", (ScriptFill(F(1), F(120)),), **switches)
    return _state(order) + "@" + _opt_text(order.px)


def _opt_text(value: Fraction | None) -> str:
    return "" if value is None else exact_text(value)


_MR: Final = "DOC L10957; SWITCH MARKET_REST_AT_BAND"
EXEC: Final = (
    row("ioc with no liquidity", "ioc-empty", 0, "DOC L10963"),
    row("ioc filled in full", "ioc-full", 0, "DOC L10963"),
    row("fok short of liquidity", "fok-short", 0, "DOC L10961"),
    row("fok filled in full", "fok-full", 0, "DOC L10961"),
    row("post_only that would execute", "post-crosses", 0, "DOC L10959"),
    row("post_only resting", "post-rests", 0, "DOC L10959"),
    row("limit rests, then maker fills", "limit-maker", 0, "DOC L10955; L13087 (execType)"),
    row("optimal_limit_ioc at the band edge", "olioc", 0, "DOC L10965"),
    row("market rest stays at the band", "market-rests", 0, _MR + "=True UNVERIFIED"),
    row("MARKET_REST_AT_BAND=False", "market-cancel", 0, _MR + "=False (counterfactual)"),
    row(
        "exact entry price: no PnL digit lost",
        "exact-pnl",
        0,
        "DOC L10979 (linear notional); SYNTHETIC MONEY_PLACES display rounding only",
    ),
)
_EXEC_STATES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "ioc-empty": "canceled:0",
        "ioc-full": "filled:3",
        "fok-short": "canceled:0",
        "fok-full": "filled:3",
        "post-crosses": "canceled:0",
        "post-rests": "live:0",
        "limit-maker": "partially_filled:1/filled:3",
        "olioc": "canceled:1",
        "market-rests": "partially_filled:1@150",
        "market-cancel": "canceled:1@",
        "exact-pnl": "100.6666666667/0.01",
    }
)


@pytest.mark.parametrize("case", EXEC, ids=cid)
def test_execution_rows(case: FidelityCase) -> None:
    assert _EXEC[case.value]() == _EXEC_STATES[case.value]
    assert case.expected == 0


# --- the request prelude: content, body, permission, signature, expTime, rate -------------------


_UNSIGNED: Final = OkxRequest(
    "POST", WRITE_ORDER, "", (("Content-Type", JSON_CONTENT),), json_bytes(order_doc())
)
_PRELUDE_SENDS: Final[Mapping[str, Callable[[FakeOKX], WireReply]]] = MappingProxyType(
    {
        "content": lambda venue: post(
            venue, WRITE_ORDER, order_doc(), tamper=Tamper(drop="Content-Type")
        ),
        "empty": lambda venue: raw_post(venue, WRITE_ORDER, b""),
        "syntax": lambda venue: raw_post(venue, WRITE_ORDER, b'{"instId":'),
        "array": lambda venue: post(venue, WRITE_ORDER, [order_doc()]),
        "body-changed": lambda venue: post(
            venue,
            WRITE_ORDER,
            order_doc(),
            tamper=Tamper(sent_body=json_bytes(order_doc(sz="30"))),
        ),
        "unsigned": lambda venue: venue.handle(_UNSIGNED),
        "get-cancel": lambda venue: call(venue, WRITE_CANCEL),
    }
)


def _prelude(kind: str) -> int:
    venue, _ = wworld()
    code = outcome(_PRELUDE_SENDS[kind](venue))
    assert not venue.orders
    return code


def _read_only() -> int:
    venue, _ = wworld()
    venue.keys[SYNTHETIC_KEY].perm = "read_only"
    code = outcome(post(venue, WRITE_ORDER, order_doc()))
    assert not venue.orders
    return code


def _exp_time(offset_ms: int, path: str = WRITE_ORDER, **switches: object) -> int:
    venue, _ = wworld(**switches)
    if path == WRITE_CANCEL:
        rest(venue, "SYNTHETICx")
        document: dict[str, object] = {"clOrdId": "SYNTHETICx", "instId": INST_ID}
    else:
        document = order_doc()
    reply = post(venue, path, document, exp_time_ms=world_ms(venue) + offset_ms)
    code = outcome(reply)
    assert venue.log[-1].executed is (code == 0)
    return code


def _exp_text() -> int:
    venue, _ = wworld()
    request = signed_write(
        WRITE_ORDER, order_doc(), key=key_of(venue), timestamp_ms=world_ms(venue)
    )
    headers = (*request.headers, ("expTime", "soon"))
    return outcome(venue.handle(replace(request, headers=headers)))


def _rate(*, other_inst: bool = False, wait_ms: int = 0) -> int:
    venue, clock = wworld()
    venue.set_market(
        "ETH-USDT-SWAP", mark=F(10), last=F(10), index=F(10), buy_lmt=F(20), sell_lmt=F(5)
    )
    for index in range(60):
        expect(post(venue, WRITE_ORDER, order_doc(clOrdId=f"SYNTHETICr{index}")), 0)
    advance(clock, wait_ms)
    if other_inst:
        last = order_doc(instId="ETH-USDT-SWAP", px="10", clOrdId="SYNTHETICeth")
    else:
        last = order_doc(clOrdId="SYNTHETIClast")
    return outcome(post(venue, WRITE_ORDER, last))


_PRELUDE: Final[Mapping[str, Callable[[], int]]] = MappingProxyType(
    {
        "content": lambda: _prelude("content"),
        "empty": lambda: _prelude("empty"),
        "syntax": lambda: _prelude("syntax"),
        "array": lambda: _prelude("array"),
        "body-changed": lambda: _prelude("body-changed"),
        "unsigned": lambda: _prelude("unsigned"),
        "get-cancel": lambda: _prelude("get-cancel"),
        "read-only": _read_only,
        "exp-now": lambda: _exp_time(0),
        "exp-past": lambda: _exp_time(-1),
        "exp-37": lambda: _exp_time(-1, exptime_code=50037),
        "exp-text": _exp_text,
        "exp-cancel": lambda: _exp_time(-60_000, WRITE_CANCEL),
        "rate-60": _rate,
        "rate-inst": lambda: _rate(other_inst=True),
        "rate-rolls": lambda: _rate(wait_ms=2_000),
    }
)
_EXP: Final = "SWITCH EXPTIME_CODE"
PRELUDE: Final = (
    row("no Content-Type", "content", 50006, "DOC L54115"),
    row("empty body", "empty", 50000, "DOC L54105"),
    row("body not JSON", "syntax", 50002, "DOC L54109"),
    row("place order body as an array", "array", 51000, "DOC L10727 (one object); " + _TOP),
    row("body changed after signing", "body-changed", 50113, "DOC L1850-1872, L54271"),
    row("unsigned write", "unsigned", 50103, "DOC L1828, L54251"),
    row("GET on the cancel path", "get-cancel", 50115, "DOC L11326, L54275"),
    row("key without trade permission", "read-only", 50120, "DOC L1802, L54283"),
    row("expTime equal to the server time", "exp-now", 0, "DOC L2387 (AFTER expTime)"),
    row("expTime 1 ms before", "exp-past", 50036, "DOC L2387, L54173; " + _EXP + " UNVERIFIED"),
    row("EXPTIME_CODE=50037", "exp-37", 50037, "DOC L54175; " + _EXP + "=50037 (alternative)"),
    row("expTime not a number", "exp-text", 51000, "DOC L2395 (milliseconds); " + _TOP),
    row("expTime is not read on cancel", "exp-cancel", 0, "DOC L2397-2403 (place and amend only)"),
    row("61st order in 2 s", "rate-60", 50011, "DOC L10715, L10719, L54127"),
    row("the order window is per instId", "rate-inst", 0, "DOC L10719 (User ID + Instrument ID)"),
    row("the order window rolls after 2 s", "rate-rolls", 0, "DOC L10715"),
)


@pytest.mark.parametrize("case", PRELUDE, ids=cid)
def test_write_prelude_rows(case: FidelityCase) -> None:
    assert _PRELUDE[case.value]() == case.expected


# --- reduce-only and the position modes (DOC L10783, L10933, L10983-10995) ----------------------


def _reduce(size: str, *, side: str = "sell", hold: str | None = "3", **switches: object) -> int:
    venue, _ = wworld(**switches)
    if hold is not None:
        long_of(venue, hold)
    held = net_pos(venue)
    reply = post(venue, WRITE_ORDER, order_doc(side=side, sz=size, reduceOnly=True))
    code = outcome(reply)
    if code:
        assert net_pos(venue) == held  # rejected, never trimmed (DOC L10995)
    return code


def _reduce_within() -> int:
    venue, _ = wworld()
    long_of(venue)
    venue.script_fills("SYNTHETICcut", (ScriptFill(F(2), MID),))
    placed(venue, clOrdId="SYNTHETICcut", side="sell", sz="2", reduceOnly=True)
    assert net_pos(venue) == 1
    return 0


def _reduce_priority(earlier: str, **new: object) -> int:
    """DOC L10987: on a long of 3 a reduce-only limit sell 2 at ``earlier`` rests, then a new
    reduce-only sell 2 (an ioc at 100 unless ``new`` says otherwise) arrives; the resting order
    counts only when its price-time priority is higher (a lower sell price, or the same price
    and earlier; a market order is first)."""
    venue, _ = wworld()
    long_of(venue)
    rest(venue, "SYNTHETICr2", side="sell", sz="2", px=earlier, reduceOnly=True)
    document = order_doc(side="sell", sz="2", reduceOnly=True, **new)
    return outcome(post(venue, WRITE_ORDER, document))


def _hedge(document: dict[str, object], **switches: object) -> int:
    venue, _ = hedge_world(**switches)
    return outcome(post(venue, WRITE_ORDER, document))


def _hedge_reduce_ignored() -> int:
    """FO-02: in long/short mode reduceOnly protects nothing: a reduce-only buy long OPENS."""
    venue, _ = hedge_world()
    venue.script_fills("SYNTHETICh", (ScriptFill(F(3), MID),))
    document = order_doc(clOrdId="SYNTHETICh", posSide="long", reduceOnly=True)
    code = outcome(post(venue, WRITE_ORDER, document))
    if code == 0:
        assert venue.hedged[INST_ID, "long"].pos == 3
        assert not venue.positions
    return code


def _hedge_close(size: str) -> int:
    venue, _ = hedge_world()
    venue.script_fills("SYNTHETICh", (ScriptFill(F(3), MID),))
    placed(venue, clOrdId="SYNTHETICh", posSide="long")
    venue.script_fills("SYNTHETIChc", (ScriptFill(F(size), F(110)),))
    document = order_doc(clOrdId="SYNTHETIChc", side="sell", posSide="long", sz=size, px="110")
    code = outcome(post(venue, WRITE_ORDER, document))
    if code == 0:
        assert venue.hedged[INST_ID, "long"].pos == 3 - F(size)
        assert venue.fills[-1].fill_pnl == F(size) * F(1, 100) * 10
    return code


def _mode_flip() -> int:
    venue, _ = wworld()
    venue.faults.append(Fault(FaultKind.ACCOUNT_MODE_FLIP))
    code = outcome(post(venue, WRITE_ORDER, order_doc()))
    assert venue.pos_mode == "long_short_mode"
    return code


_MODE: Final[Mapping[str, Callable[[], int]]] = MappingProxyType(
    {
        "no-position": lambda: _reduce("1", hold=None),
        "same-side": lambda: _reduce("1", side="buy"),
        "within": _reduce_within,
        "oversize": lambda: _reduce("4"),
        "oversize-alt": lambda: _reduce("4", reduce_oversize_code=51134),
        "earlier": lambda: _reduce_priority("120"),
        "behind": lambda: _reduce_priority("100", ordType="limit", px="120"),
        "same-price": lambda: _reduce_priority("110", ordType="limit", px="110"),
        "market-first": lambda: _reduce_priority("100", ordType="market", px=None),
        "net-net": lambda: _place(posSide="net"),
        "net-long": lambda: _place(posSide="long"),
        "hedge-no-side": lambda: _hedge(order_doc()),
        "hedge-ignored": _hedge_reduce_ignored,
        "hedge-205": lambda: _hedge(
            order_doc(posSide="long", reduceOnly=True), long_short_reduce_only="REJECT_51205"
        ),
        "hedge-close": lambda: _hedge_close("2"),
        "hedge-oversize": lambda: _hedge_close("4"),
        "mode-flip": _mode_flip,
    }
)
_OVR: Final = "DOC L10995 (rejected, not trimmed); SWITCH REDUCE_OVERSIZE_CODE"
_LSR: Final = "SWITCH LONG_SHORT_REDUCE_ONLY"
_PT: Final = "DOC L10987 (price-time priority)"
MODE: Final = (
    row("reduce-only with no position", "no-position", 51169, "DOC L10991, L54709"),
    row("reduce-only in the position's direction", "same-side", 51170, "DOC L10983, L54711"),
    row("reduce-only within the position", "within", 0, "DOC L10983"),
    row("reduce-only larger than the position", "oversize", 51112, _OVR + "=51112 UNVERIFIED"),
    row("REDUCE_OVERSIZE_CODE=51134", "oversize-alt", 51134, _OVR + "=51134 (alternative)"),
    row("reduce-only priced ahead of an earlier reduce-only order", "earlier", 0, _PT),
    row(
        "reduce-only priced behind an earlier reduce-only order", "behind", 51112, _PT + "; " + _OVR
    ),
    row("reduce-only at an earlier order's price (time)", "same-price", 51112, _PT + "; " + _OVR),
    row("reduce-only market order ahead of a resting limit", "market-first", 0, _PT),
    row("posSide net in net mode", "net-net", 0, "DOC L10933, L10949"),
    row("posSide long in net mode", "net-long", 51000, "DOC L10933; " + _TOP),
    row("long/short without posSide", "hedge-no-side", 51000, "DOC L10783; " + _TOP),
    row(
        "long/short: reduceOnly ignored, buy long opens (FO-02)",
        "hedge-ignored",
        0,
        "DOC L10797, L10991, L10993, L16808; " + _LSR + "=IGNORED",
    ),
    row(
        "LONG_SHORT_REDUCE_ONLY=REJECT_51205",
        "hedge-205",
        51205,
        "DOC L54759; " + _LSR + "=REJECT_51205 (UNVERIFIED alternative)",
    ),
    row("long/short sell long closes", "hedge-close", 0, "DOC L10943"),
    row("long/short close larger than the long", "hedge-oversize", 51112, "DOC L10993; " + _OVR),
    row(
        "ACCOUNT_MODE_FLIP, then an order without posSide", "mode-flip", 51000, "DOC L10783; " + _FI
    ),
)


@pytest.mark.parametrize("case", MODE, ids=cid)
def test_reduce_only_and_mode_rows(case: FidelityCase) -> None:
    assert _MODE[case.value]() == case.expected


# --- cancel order and the 2-hour retention (DOC L11314-11404; history reads L12481, L35237) -----


def _cancel(document: Mapping[str, object]) -> int:
    venue, _ = wworld()
    order = rest(venue, "SYNTHETICc1")
    reply = post(venue, WRITE_CANCEL, dict(document))
    code = outcome(reply)
    if code == 0:
        assert set(rows_of(body_of(reply))[0]) == {"clOrdId", "ordId", "sCode", "sMsg", "ts"}
        assert order.state == "canceled"
    return code


def _cancel_filled() -> int:
    venue, _ = wworld()
    venue.script_fills("SYNTHETICc1", (ScriptFill(F(3), MID),))
    placed(venue, clOrdId="SYNTHETICc1")
    return outcome(post(venue, WRITE_CANCEL, {"clOrdId": "SYNTHETICc1", "instId": INST_ID}))


def _ord_id_wins() -> int:
    venue, _ = wworld()
    first = rest(venue, "SYNTHETICa")
    second = rest(venue, "SYNTHETICb")
    document = {"clOrdId": "SYNTHETICb", "instId": INST_ID, "ordId": first.ord_id}
    code = outcome(post(venue, WRITE_CANCEL, document))
    assert (first.state, second.state) == ("canceled", "live")
    return code


def _retained(gap_ms: int, *, filled: bool = False, **switches: object) -> int:
    venue, clock = wworld(**switches)
    if filled:
        order = rest(venue, "SYNTHETICk")
        venue.fill(order.ord_id, F(1), MID, fee=F(0))
    else:
        rest(venue, "SYNTHETICk")
    expect(post(venue, WRITE_CANCEL, {"clOrdId": "SYNTHETICk", "instId": INST_ID}), 0)
    advance(clock, gap_ms)
    return code_of(
        call(venue, "/api/v5/trade/order", (("instId", INST_ID), ("clOrdId", "SYNTHETICk")))
    )


_HOUR2: Final = 2 * 3_600_000
_CANCEL: Final[Mapping[str, Callable[[], int]]] = MappingProxyType(
    {
        "by-client": lambda: _cancel({"clOrdId": "SYNTHETICc1", "instId": INST_ID}),
        "filled": _cancel_filled,
        "unknown": lambda: _cancel({"clOrdId": "SYNTHETICnone", "instId": INST_ID}),
        "ord-id-wins": _ord_id_wins,
        "no-ids": lambda: _cancel({"instId": INST_ID}),
        "no-inst": lambda: _cancel({"clOrdId": "SYNTHETICc1"}),
        "kept-2h-1ms": lambda: _retained(_HOUR2 - 1),
        "gone-2h": lambda: _retained(_HOUR2),
        "filled-kept": lambda: _retained(_HOUR2, filled=True),
        "history-only": lambda: _retained(_HOUR2, unfilled_cancel_retention="HISTORY_ONLY"),
    }
)
_RET: Final = "SWITCH UNFILLED_CANCEL_RETENTION"
_HIST: Final = "DOC L12481, L12489 (trade/orders-history), L35237, L35245 (sprd/orders-history)"
CANCEL: Final = (
    row("cancel by clOrdId", "by-client", 0, "DOC L11356-11378"),
    row("cancel a filled order", "filled", 51400, "DOC L55009"),
    row("cancel an unknown order", "unknown", 51400, "DOC L55009"),
    row("cancel: ordId wins over clOrdId", "ord-id-wins", 0, "DOC L11358"),
    row("cancel without ordId or clOrdId", "no-ids", 50015, "DOC L11358, L54135"),
    row("cancel without instId", "no-inst", 50014, "DOC L11356, L54133"),
    row(
        "unfilled canceled order at 2 h - 1 ms",
        "kept-2h-1ms",
        0,
        _HIST + "; " + _RET + "=DETAILS UNVERIFIED",
    ),
    row(
        "unfilled canceled order at 2 h",
        "gone-2h",
        51603,
        _HIST + "; " + _RET + "=DETAILS UNVERIFIED (GET /api/v5/trade/order)",
    ),
    row(
        "partly filled canceled order at 2 h",
        "filled-kept",
        0,
        "DOC L35237 (filledSz = 0 only); " + _RET + "=DETAILS UNVERIFIED",
    ),
    row(
        "UNFILLED_CANCEL_RETENTION=HISTORY_ONLY",
        "history-only",
        0,
        _RET + "=HISTORY_ONLY (counterfactual)",
    ),
)


@pytest.mark.parametrize("case", CANCEL, ids=cid)
def test_cancel_rows(case: FidelityCase) -> None:
    assert _CANCEL[case.value]() == case.expected


# --- algo orders: conditional, oco, trigger, move_order_stop (DOC L16527-16889) ----------------


def _algo(document: Mapping[str, object], *, hold: bool = True, **switches: object) -> int:
    venue, _ = wworld(**switches)
    if hold:
        long_of(venue)
    return outcome(post(venue, WRITE_ALGO, dict(document)))


def _algo_shape() -> int:
    venue, _ = wworld()
    long_of(venue)
    item = rows_of(expect(post(venue, WRITE_ALGO, stop_doc()), 0))[0]
    assert set(item) == {"algoClOrdId", "algoId", "clOrdId", "sCode", "sMsg", "tag"}
    assert algo_named(venue, "SYNTHETICs1").state == "live"
    return 0


def _algo_duplicate() -> int:
    venue, _ = wworld()
    long_of(venue)
    expect(post(venue, WRITE_ALGO, stop_doc()), 0)
    return outcome(post(venue, WRITE_ALGO, stop_doc()))


def _second_close_fraction() -> int:
    venue, _ = wworld()
    long_of(venue)
    document = stop_doc(sz=None, closeFraction="1")
    expect(post(venue, WRITE_ALGO, document), 0)
    return outcome(post(venue, WRITE_ALGO, dict(document, algoClOrdId="SYNTHETICs2")))


def _close_fraction(**switches: object) -> str:
    """Placed on a long of 3, the long grows to 5, then the stop triggers."""
    venue, _ = wworld(**switches)
    long_of(venue)
    expect(post(venue, WRITE_ALGO, stop_doc(sz=None, closeFraction="1")), 0)
    long_of(venue, "2")
    venue.move(INST_ID, mark=F(89))
    algo = algo_named(venue, "SYNTHETICs1")
    return algo.state + ":" + exact_text(net_pos(venue))


def _check_price(**switches: object) -> int:
    venue, _ = wworld(**switches)
    long_of(venue)
    venue.move(INST_ID, last=F(98))
    return outcome(post(venue, WRITE_ALGO, stop_doc(slTriggerPx="99")))


def _triggered_stop(kind: str | None, *, move: Mapping[str, Fraction]) -> str:
    venue, _ = wworld()
    long_of(venue)
    expect(post(venue, WRITE_ALGO, stop_doc(slTriggerPxType=kind)), 0)
    venue.move(INST_ID, **move)
    algo = algo_named(venue, "SYNTHETICs1")
    return algo.state + ":" + algo.actual_side + ":" + exact_text(net_pos(venue))


def _net_tp_and_sl() -> str:
    """DOC L16713: a net conditional with both legs: the TP price passes, nothing happens."""
    venue, _ = wworld()
    long_of(venue)
    document = stop_doc(tpTriggerPx="110", tpOrdPx="-1", tpTriggerPxType="mark")
    expect(post(venue, WRITE_ALGO, document), 0)
    venue.move(INST_ID, mark=F(111))
    first = algo_named(venue, "SYNTHETICs1").state
    venue.move(INST_ID, mark=F(89))
    algo = algo_named(venue, "SYNTHETICs1")
    return first + "/" + algo.state + ":" + algo.actual_side


def _oco() -> str:
    venue, _ = wworld()
    long_of(venue)
    document = stop_doc(ordType="oco", tpTriggerPx="110", tpOrdPx="-1", tpTriggerPxType="mark")
    expect(post(venue, WRITE_ALGO, document), 0)
    venue.move(INST_ID, mark=F(111))
    algo = algo_named(venue, "SYNTHETICs1")
    return algo.state + ":" + algo.actual_side + ":" + exact_text(net_pos(venue))


def _trigger_order(*, hedge: bool, **switches: object) -> int:
    venue, _ = hedge_world(**switches) if hedge else wworld(**switches)
    document: dict[str, object] = {
        "algoClOrdId": "SYNTHETICt1",
        "instId": INST_ID,
        "orderPx": "-1",
        "ordType": "trigger",
        "side": "buy",
        "sz": "1",
        "tdMode": "isolated",
        "triggerPx": "105",
    }
    if hedge:
        document["posSide"] = "long"
    return outcome(post(venue, WRITE_ALGO, document))


def _trail_doc(**changes: object) -> dict[str, object]:
    document: dict[str, object] = {
        "algoClOrdId": "SYNTHETICtr",
        "callbackRatio": "0.05",
        "instId": INST_ID,
        "ordType": "move_order_stop",
        "reduceOnly": True,
        "side": "sell",
        "sz": "3",
        "tdMode": "isolated",
    }
    document.update(changes)
    return {name: value for name, value in document.items() if value is not None}


def _trailing(*, active: str | None, feed: str = "last", **switches: object) -> str:
    """DOC L16792: a sell trails the highest price: 120 x 0.95 = 114 fires at 113 (``feed`` is
    the price that moves; the one the order tracks is TRAILING_PRICE)."""
    venue, _ = wworld(**switches)
    long_of(venue)
    expect(post(venue, WRITE_ALGO, _trail_doc(activePx=active)), 0)
    for price in (110, 120, 115, 113):
        venue.move(INST_ID, **{feed: F(price)})
    algo = algo_named(venue, "SYNTHETICtr")
    return algo.state + "@" + _opt_text(algo.move_trigger_px)


def _no_freeze() -> int:
    venue, _ = wworld()
    before = avail(venue)
    document = stop_doc(side="buy", reduceOnly=False, slTriggerPx="110")
    expect(post(venue, WRITE_ALGO, document), 0)
    assert avail(venue) == before
    return 0


def _algo_reject() -> str:
    venue, _ = wworld()
    long_of(venue)
    expect(post(venue, WRITE_ALGO, stop_doc()), 0)
    venue.faults.append(Fault(FaultKind.ALGO_REJECT))
    venue.move(INST_ID, mark=F(89))
    algo = algo_named(venue, "SYNTHETICs1")
    return algo.state + ":" + algo.fail_code + ":" + exact_text(net_pos(venue))


def _stop_without_position() -> str:
    venue, _ = wworld()
    long_of(venue)
    expect(post(venue, WRITE_ALGO, stop_doc()), 0)
    venue.script_fills("SYNTHETICflat", (ScriptFill(F(3), MID),))
    placed(venue, clOrdId="SYNTHETICflat", side="sell", reduceOnly=True)
    venue.move(INST_ID, mark=F(89))
    algo = algo_named(venue, "SYNTHETICs1")
    return algo.state + ":" + algo.fail_code


def _stop_beside_take_profit() -> str:
    """DOC L10987: a reduce-only TP limit sell 3 at 110 rests on the long of 3; the protective
    stop's MARKET child is ahead of it in price-time priority, so it is admitted and closes."""
    venue, _ = wworld()
    long_of(venue)
    rest(venue, "SYNTHETICtp", side="sell", sz="3", px="110", reduceOnly=True)
    expect(post(venue, WRITE_ALGO, stop_doc()), 0)
    venue.move(INST_ID, mark=F(89))
    algo = algo_named(venue, "SYNTHETICs1")
    return algo.state + ":" + algo.actual_side + ":" + exact_text(net_pos(venue))


def _child_fill(**switches: object) -> str:
    """A last-price stop fires as the last price drops to 40, below the band's sellLmt 50; under
    SCRIPTED the child meets 2 contracts at 89 (fee -0.1) scripted under the algoClOrdId."""
    venue, _ = wworld(**switches)
    long_of(venue)
    expect(post(venue, WRITE_ALGO, stop_doc(slTriggerPxType="last")), 0)
    venue.script_fills("SYNTHETICs1", (ScriptFill(F(2), F(89), F(-1, 10)),))
    venue.move(INST_ID, last=F(40))
    algo = algo_named(venue, "SYNTHETICs1")
    child = venue.orders[algo.ord_id]
    texts = (_opt_text(algo.actual_px), _opt_text(child.fee), exact_text(net_pos(venue)))
    return algo.state + ":" + child.state + ":" + "/".join(texts)


def _algo_client_reuse(**switches: object) -> int:
    """The stop is canceled (terminal), then a new stop reuses its algoClOrdId."""
    venue, _ = wworld(**switches)
    long_of(venue)
    expect(post(venue, WRITE_ALGO, stop_doc()), 0)
    canceled = [{"algoClOrdId": "SYNTHETICs1", "instId": INST_ID}]
    expect(post(venue, WRITE_CANCEL_ALGOS, canceled), 0)
    return outcome(post(venue, WRITE_ALGO, stop_doc()))


_ATTACH: Final = (
    {
        "attachAlgoClOrdId": "SYNTHETICatt",
        "slOrdPx": "-1",
        "slTriggerPx": "90",
        "slTriggerPxType": "mark",
    },
)
_ATTACH_BOTH: Final = (
    {
        **_ATTACH[0],
        "tpOrdPx": "-1",
        "tpTriggerPx": "110",
        "tpTriggerPxType": "mark",
    },
)


def _attached(stage: str, **switches: object) -> str:
    venue, _ = wworld(**switches)
    order = rest(venue, "SYNTHETICpar", attachAlgoOrds=[dict(item) for item in _ATTACH])
    if stage == "fill":
        venue.fill(order.ord_id, F(3), MID, fee=F(0))
    elif stage in {"partial", "partial-cancel"}:
        venue.fill(order.ord_id, F(1), MID, fee=F(0))
    if stage in {"cancel", "partial-cancel"}:
        expect(post(venue, WRITE_CANCEL, {"clOrdId": "SYNTHETICpar", "instId": INST_ID}), 0)
    found = [algo for algo in venue.algos.values() if algo.algo_cl_ord_id == "SYNTHETICatt"]
    return ",".join(algo.state + ":" + exact_text(algo.sz) for algo in found) or "none"


def _attached_both(**switches: object) -> str:
    """A parent with an attached SL (90) and TP (110) fills; the mark passes 110, then 89."""
    venue, _ = wworld(**switches)
    order = rest(venue, "SYNTHETICpar", attachAlgoOrds=[dict(item) for item in _ATTACH_BOTH])
    venue.fill(order.ord_id, F(3), MID, fee=F(0))
    algo = algo_named(venue, "SYNTHETICatt")
    venue.move(INST_ID, mark=F(111))
    first = algo.state
    venue.move(INST_ID, mark=F(89))
    tail = algo.state + ":" + algo.actual_side + ":" + exact_text(net_pos(venue))
    return algo.ord_type + ":" + first + "/" + tail


_ALGO: Final[Mapping[str, Callable[[], object]]] = MappingProxyType(
    {
        "shape": _algo_shape,
        "cid-33": lambda: _algo(stop_doc(algoClOrdId="A" * 33)),
        "cid-dup": _algo_duplicate,
        "no-size": lambda: _algo(stop_doc(sz=None)),
        "cf-half": lambda: _algo(stop_doc(sz=None, closeFraction="0.5")),
        "cf-not-reduce": lambda: _algo(stop_doc(sz=None, closeFraction="1", reduceOnly=False)),
        "cf-second": _second_close_fraction,
        "cf-trigger": _close_fraction,
        "cf-placement": lambda: _close_fraction(closefraction_rule="AT_PLACEMENT"),
        "sell-sl-high": lambda: _algo(stop_doc(slTriggerPx="101")),
        "buy-sl-low": lambda: _algo(stop_doc(side="buy", reduceOnly=False, slTriggerPx="99")),
        "sell-tp-low": lambda: _algo(
            stop_doc(slTriggerPx=None, slOrdPx=None, tpTriggerPx="99", tpOrdPx="-1")
        ),
        "buy-tp-high": lambda: _algo(
            stop_doc(
                side="buy",
                reduceOnly=False,
                slTriggerPx=None,
                slOrdPx=None,
                tpTriggerPx="101",
                tpOrdPx="-1",
            )
        ),
        "check-type": _check_price,
        "check-last": lambda: _check_price(trigger_check_price="LAST"),
        "sl-no-ordpx": lambda: _algo(stop_doc(slOrdPx=None)),
        "mark-fires": lambda: _triggered_stop("mark", move={"mark": F(89)}),
        "last-default": lambda: _triggered_stop(None, move={"mark": F(89)}),
        "net-tp-sl": _net_tp_and_sl,
        "oco": _oco,
        "oco-one-leg": lambda: _algo(stop_doc(ordType="oco")),
        "trigger-net": lambda: _trigger_order(hedge=False),
        "trigger-net-on": lambda: _trigger_order(hedge=False, trigger_in_net_mode=True),
        "trigger-hedge": lambda: _trigger_order(hedge=True),
        "trail": lambda: _trailing(active=None),
        "trail-mark-ignored": lambda: _trailing(active=None, feed="mark"),
        "trail-mark": lambda: _trailing(active=None, feed="mark", trailing_price="MARK"),
        "trail-inactive": lambda: _trailing(active="130"),
        "trail-both": lambda: _algo(_trail_doc(callbackSpread="1")),
        "trail-none": lambda: _algo(_trail_doc(callbackRatio=None)),
        "no-freeze": _no_freeze,
        "reject": _algo_reject,
        "no-position": _stop_without_position,
        "stop-beside-tp": _stop_beside_take_profit,
        "child-full": _child_fill,
        "child-scripted": lambda: _child_fill(trigger_child_fill="SCRIPTED"),
        "cid-reuse": _algo_client_reuse,
        "cid-reuse-ever": lambda: _algo_client_reuse(algo_client_scope="EVER"),
        "attach-live": lambda: _attached("live"),
        "attach-filled": lambda: _attached("fill"),
        "attach-partial": lambda: _attached("partial"),
        "attach-canceled": lambda: _attached("cancel"),
        "attach-partial-cancel": lambda: _attached("partial-cancel"),
        "attach-partial-cancel-on": lambda: _attached("partial-cancel", partial_cancel_attach=True),
        "attach-both": _attached_both,
        "attach-both-cond": lambda: _attached_both(attached_algo_type="CONDITIONAL"),
        "attach-cid-33": lambda: _place(
            ordType="limit", attachAlgoOrds=[{"attachAlgoClOrdId": "A" * 33, "slTriggerPx": "90"}]
        ),
    }
)
_CF: Final = "SWITCH CLOSEFRACTION_RULE"
_TC: Final = "SWITCH TRIGGER_CHECK_PRICE"
_TN: Final = "SWITCH TRIGGER_IN_NET_MODE"
_TP: Final = "SWITCH TRAILING_PRICE"
_CH: Final = "SWITCH TRIGGER_CHILD_FILL"
_AC: Final = "SWITCH ALGO_CLIENT_SCOPE"
_PC: Final = "SWITCH PARTIAL_CANCEL_ATTACH"
_AT: Final = "SWITCH ATTACHED_ALGO_TYPE"
ALGO: Final = (
    row("conditional stop accepted, answer shape", "shape", 0, "DOC L16858-16889"),
    row("algoClOrdId 33 alphanumerics", "cid-33", 51000, "DOC L16678; " + _TOP),
    row("algoClOrdId of a pending algo", "cid-dup", 51065, "DOC L54533"),
    row("neither sz nor closeFraction", "no-size", 50015, "DOC L16672, L54135"),
    row("closeFraction 0.5", "cf-half", 51000, "DOC L16680 (only 1); " + _TOP),
    row("net closeFraction without reduceOnly", "cf-not-reduce", 51328, "DOC L16680, L54915"),
    row("a second closeFraction algo", "cf-second", 51088, "DOC L16680, L54583"),
    row("closeFraction at trigger closes 5", "cf-trigger", 0, _CF + "=AT_TRIGGER UNVERIFIED"),
    row("CLOSEFRACTION_RULE=AT_PLACEMENT", "cf-placement", 0, _CF + "=AT_PLACEMENT (alternative)"),
    row("sell SL above the price", "sell-sl-high", 51280, "DOC L54849; " + _TC),
    row("buy SL below the price", "buy-sl-low", 51278, "DOC L54845; " + _TC),
    row("sell TP below the price", "sell-tp-low", 51279, "DOC L54847; " + _TC),
    row("buy TP above the price", "buy-tp-high", 51277, "DOC L54843; " + _TC),
    row("mark-type stop checked on the mark", "check-type", 0, _TC + "=TRIGGER_TYPE UNVERIFIED"),
    row("TRIGGER_CHECK_PRICE=LAST", "check-last", 51280, _TC + "=LAST (alternative)"),
    row("slTriggerPx without slOrdPx", "sl-no-ordpx", 50014, "DOC L16701, L54133"),
    row("mark stop fires on the mark", "mark-fires", 0, "DOC L16686, L16703"),
    row("default-type stop ignores the mark", "last-default", 0, "DOC L16703 (default last)"),
    row("net conditional with TP and SL runs only the SL", "net-tp-sl", 0, "DOC L16713"),
    row("oco: the TP leg fires", "oco", 0, "DOC L16670 (one-cancels-the-other)"),
    row("oco with one leg", "oco-one-leg", 51000, "DOC L16670; " + _TOP),
    row("trigger order in net mode", "trigger-net", 51298, "DOC L54881; " + _TN + "=False"),
    row("TRIGGER_IN_NET_MODE=True", "trigger-net-on", 0, "DOC L16738; " + _TN + "=True (alt)"),
    row("trigger order in long/short mode", "trigger-hedge", 0, "DOC L16733-16760"),
    row(
        "move_order_stop trails the high and fires",
        "trail",
        0,
        "DOC L16790-16794; " + _TP + "=LAST UNVERIFIED",
    ),
    row("move_order_stop ignores a mark move", "trail-mark-ignored", 0, _TP + "=LAST UNVERIFIED"),
    row("TRAILING_PRICE=MARK", "trail-mark", 0, "DOC L16790; " + _TP + "=MARK (alternative)"),
    row("move_order_stop before activePx", "trail-inactive", 0, "DOC L16806"),
    row("callbackRatio and callbackSpread", "trail-both", 51000, "DOC L16802; " + _TOP),
    row("neither callbackRatio nor callbackSpread", "trail-none", 50015, "DOC L16802-16804"),
    row("a conditional freezes no margin", "no-freeze", 0, "DOC L16687"),
    row("ALGO_REJECT at the trigger", "reject", 0, "DOC L17299 (failCode); " + _FI),
    row("reduce-only stop with no position left", "no-position", 0, "DOC L17299, L54709"),
    row("stop's market child beside a reduce-only TP limit", "stop-beside-tp", 0, _PT),
    row(
        "stop's market child fills at the last price in the band",
        "child-full",
        0,
        _CH + "=FULL_AT_LAST UNVERIFIED (SYNTHETIC zero fee)",
    ),
    row(
        "TRIGGER_CHILD_FILL=SCRIPTED",
        "child-scripted",
        0,
        "DOC L10957; " + _CH + "=SCRIPTED (alternative)",
    ),
    row(
        "algoClOrdId of a canceled algo reused",
        "cid-reuse",
        0,
        "DOC L54533 (no scope), L10929 (clOrdId); " + _AC + "=PENDING UNVERIFIED",
    ),
    row("ALGO_CLIENT_SCOPE=EVER", "cid-reuse-ever", 51065, "DOC L54533; " + _AC + "=EVER (alt)"),
    row("attachAlgoOrds before the parent fills", "attach-live", 0, "DOC L11043, L11045"),
    row("attachAlgoOrds once the parent filled", "attach-filled", 0, "DOC L10817, L11045"),
    row(
        "attachAlgoOrds after a partial fill", "attach-partial", 0, "DOC L10817 (filled completely)"
    ),
    row("attachAlgoOrds of a parent canceled unfilled", "attach-canceled", 0, "DOC L11043"),
    row(
        "attachAlgoOrds of a parent canceled after a partial fill",
        "attach-partial-cancel",
        0,
        "DOC L10817, L11045, L11591; " + _PC + "=False UNVERIFIED",
    ),
    row(
        "PARTIAL_CANCEL_ATTACH=True",
        "attach-partial-cancel-on",
        0,
        "DOC L11043 (other reading); " + _PC + "=True (alternative)",
    ),
    row(
        "attached SL and TP: an oco, the TP fires",
        "attach-both",
        0,
        "DOC L10815-10835; " + _AT + "=OCO_WHEN_BOTH UNVERIFIED",
    ),
    row(
        "ATTACHED_ALGO_TYPE=CONDITIONAL",
        "attach-both-cond",
        0,
        "DOC L16713; " + _AT + "=CONDITIONAL (alternative)",
    ),
    row("attachAlgoClOrdId 33 alphanumerics", "attach-cid-33", 51000, "DOC L10817; " + _TOP),
)
_ALGO_RESULTS: Final[Mapping[str, object]] = MappingProxyType(
    {
        "cf-trigger": "effective:0",
        "cf-placement": "effective:2",
        "mark-fires": "effective:sl:0",
        "last-default": "live::3",
        "net-tp-sl": "live/effective:sl",
        "oco": "effective:tp:0",
        "trail": "effective@114",
        "trail-mark-ignored": "live@95",
        "trail-mark": "effective@114",
        "trail-inactive": "live@",
        "reject": "order_failed:51008:3",
        "no-position": "order_failed:51169",
        "stop-beside-tp": "effective:sl:0",
        "child-full": "effective:filled:50/0/0",
        "child-scripted": "effective:partially_filled:89/-0.1/1",
        "attach-live": "none",
        "attach-filled": "live:3",
        "attach-partial": "none",
        "attach-canceled": "none",
        "attach-partial-cancel": "none",
        "attach-partial-cancel-on": "live:1",
        "attach-both": "oco:effective/effective:tp:0",
        "attach-both-cond": "conditional:live/effective:sl:0",
    }
)


@pytest.mark.parametrize("case", ALGO, ids=cid)
def test_algo_rows(case: FidelityCase) -> None:
    result = _ALGO[case.value]()
    assert result == _ALGO_RESULTS.get(case.value, case.expected)


# --- cancel-algos (DOC L16891-16981) -------------------------------------------------------


def _cancel_algos(elements: object, *, place: bool = True, **switches: object) -> int:
    venue, _ = wworld(**switches)
    long_of(venue)
    if place:
        expect(post(venue, WRITE_ALGO, stop_doc()), 0)
        expect(post(venue, WRITE_ALGO, _trail_doc()), 0)
    reply = post(venue, WRITE_CANCEL_ALGOS, elements)
    code = outcome(reply)
    if code == 0:
        assert all(algo.state == "canceled" for algo in venue.algos.values())
    return code


def _algo_id_wins() -> int:
    venue, _ = wworld()
    long_of(venue)
    stop = rows_of(expect(post(venue, WRITE_ALGO, stop_doc()), 0))[0]
    expect(post(venue, WRITE_ALGO, _trail_doc()), 0)
    element = {"algoClOrdId": "SYNTHETICtr", "algoId": stop["algoId"], "instId": INST_ID}
    code = outcome(post(venue, WRITE_CANCEL_ALGOS, [element]))
    states = (algo_named(venue, "SYNTHETICs1").state, algo_named(venue, "SYNTHETICtr").state)
    assert states == ("canceled", "live")
    return code


def _mixed() -> int:
    venue, _ = wworld()
    long_of(venue)
    expect(post(venue, WRITE_ALGO, stop_doc()), 0)
    elements = [
        {"algoClOrdId": "SYNTHETICs1", "instId": INST_ID},
        {"algoClOrdId": "SYNTHETICnone", "instId": INST_ID},
    ]
    body = body_of(post(venue, WRITE_CANCEL_ALGOS, elements))
    assert [item["sCode"] for item in rows_of(body)] == ["0", "51603"]
    return int(str(body["code"]))


def _cancel_effective() -> int:
    venue, _ = wworld()
    long_of(venue)
    expect(post(venue, WRITE_ALGO, stop_doc()), 0)
    venue.move(INST_ID, mark=F(89))
    element = {"algoClOrdId": "SYNTHETICs1", "instId": INST_ID}
    return outcome(post(venue, WRITE_CANCEL_ALGOS, [element]))


_BOTH: Final = [
    {"algoClOrdId": "SYNTHETICs1", "instId": INST_ID},
    {"algoClOrdId": "SYNTHETICtr", "instId": INST_ID},
]
_CANCEL_ALGOS: Final[Mapping[str, Callable[[], int]]] = MappingProxyType(
    {
        "both": lambda: _cancel_algos(_BOTH),
        "absent": lambda: _cancel_algos([{"algoClOrdId": "SYNTHETICnone", "instId": INST_ID}]),
        "algo-id-wins": _algo_id_wins,
        "eleven": lambda: _cancel_algos(
            [{"algoClOrdId": f"SYNTHETICn{i}", "instId": INST_ID} for i in range(11)], place=False
        ),
        "object": lambda: _cancel_algos(dict(_BOTH[0])),
        "mixed": _mixed,
        "trailing-off": lambda: _cancel_algos([_BOTH[1]], cancel_algos_trailing=False),
        "effective": _cancel_effective,
        "no-ids": lambda: _cancel_algos([{"instId": INST_ID}]),
    }
)
_CAT: Final = "SWITCH CANCEL_ALGOS_TRAILING"
CANCEL_ALGOS: Final = (
    row("cancel a stop and a trailing stop", "both", 0, "DOC L16893-16948; " + _CAT + "=True"),
    row("cancel an unknown algo", "absent", 51603, "SWITCH ALGO_ABSENT_CODE=51603 UNVERIFIED"),
    row("cancel-algos: algoId wins", "algo-id-wins", 0, "DOC L16946"),
    row("cancel 11 algos", "eleven", 51406, "DOC L16893, L55023"),
    row("cancel-algos body as an object", "object", 51000, "DOC L16893 (an array); " + _TOP),
    row("one cancelled, one absent", "mixed", 2, "DOC L54103 (code 2)"),
    row(
        "CANCEL_ALGOS_TRAILING=False",
        "trailing-off",
        51000,
        "DOC L16931 (SDK comment); " + _CAT + "=False (counterfactual)",
    ),
    row(
        "cancel a triggered algo",
        "effective",
        51603,
        "DOC L16893 (unfilled only); SWITCH ALGO_ABSENT_CODE=51603 UNVERIFIED",
    ),
    row("cancel-algos without ids", "no-ids", 50015, "DOC L16946-16948, L54135"),
)


@pytest.mark.parametrize("case", CANCEL_ALGOS, ids=cid)
def test_cancel_algos_rows(case: FidelityCase) -> None:
    assert _CANCEL_ALGOS[case.value]() == case.expected


# --- set-leverage (DOC L4618-4821) and Cancel All After (DOC L14185-14258) -----------------------


def _lever(document: Mapping[str, object], *, hedge: bool = False) -> int:
    venue, _ = hedge_world() if hedge else wworld()
    reply = post(venue, WRITE_LEVERAGE, dict(document))
    code = outcome(reply)
    if code == 0:
        assert set(rows_of(body_of(reply))[0]) == {"instId", "lever", "mgnMode", "posSide"}
    return code


def _lever_rate() -> int:
    venue, _ = wworld()
    document = {"instId": INST_ID, "lever": "3", "mgnMode": "isolated"}
    for _ in range(20):
        expect(post(venue, WRITE_LEVERAGE, document), 0)
    return outcome(post(venue, WRITE_LEVERAGE, document))


def _caa(timeout: str) -> int:
    venue, _ = wworld()
    reply = post(venue, WRITE_CAA, {"timeOut": timeout})
    code = outcome(reply)
    if code == 0:
        item = rows_of(body_of(reply))[0]
        due = "0" if timeout == "0" else str(world_ms(venue) // 1000 + int(timeout))
        assert item == {"tag": "", "triggerTime": due, "ts": str(world_ms(venue) // 1000)}
    return code


def _caa_fires(*, tag: str = "", off: bool = False, **switches: object) -> str:
    venue, clock = wworld(**switches)
    long_of(venue)
    rest(venue, "SYNTHETICu")
    rest(venue, "SYNTHETICt", tag="SYNTHETICtag")
    expect(post(venue, WRITE_ALGO, stop_doc()), 0)
    expect(post(venue, WRITE_CAA, {"tag": tag, "timeOut": "10"} if tag else {"timeOut": "10"}), 0)
    if off:
        advance(clock, 1_000)
        expect(post(venue, WRITE_CAA, {"timeOut": "0"}), 0)
    advance(clock, 10_000)
    venue.tick()
    states = [
        next(o.state for o in venue.orders.values() if o.cl_ord_id == name)
        for name in ("SYNTHETICu", "SYNTHETICt")
    ]
    return ",".join([*states, algo_named(venue, "SYNTHETICs1").state])


def _caa_rate() -> int:
    venue, _ = wworld()
    expect(post(venue, WRITE_CAA, {"timeOut": "60"}), 0)
    return outcome(post(venue, WRITE_CAA, {"timeOut": "60"}))


_ISO: Final = {"instId": INST_ID, "mgnMode": "isolated"}
_LEVER: Final[Mapping[str, Callable[[], object]]] = MappingProxyType(
    {
        "ten": lambda: _lever(_ISO | {"lever": "10"}),
        "over-max": lambda: _lever(_ISO | {"lever": "101"}),
        "zero": lambda: _lever(_ISO | {"lever": "0"}),
        "fraction": lambda: _lever(_ISO | {"lever": "2.5"}),
        "mode-cash": lambda: _lever({"instId": INST_ID, "lever": "3", "mgnMode": "cash"}),
        "hedge-no-side": lambda: _lever(_ISO | {"lever": "3"}, hedge=True),
        "hedge-long": lambda: _lever(_ISO | {"lever": "3", "posSide": "long"}, hedge=True),
        "no-inst": lambda: _lever({"lever": "3", "mgnMode": "isolated"}),
        "rate": _lever_rate,
        "caa-9": lambda: _caa("9"),
        "caa-121": lambda: _caa("121"),
        "caa-10": lambda: _caa("10"),
        "caa-0": lambda: _caa("0"),
        "caa-fires": _caa_fires,
        "caa-algos": lambda: _caa_fires(caa_cancels_algos=True),
        "caa-tag": lambda: _caa_fires(tag="SYNTHETICtag"),
        "caa-off": lambda: _caa_fires(off=True),
        "caa-rate": _caa_rate,
    }
)
_CAA: Final = "SWITCH CAA_CANCELS_ALGOS"
LEVER: Final = (
    row("set-leverage 10 isolated, answer shape", "ten", 0, "DOC L4786-4817"),
    row("set-leverage above the max lever 100", "over-max", 59102, "DOC L2822; LIVE lever; L55761"),
    row("set-leverage 0", "zero", 51000, "DOC L4786; " + _TOP),
    row("set-leverage 2.5", "fraction", 51000, "DOC L4786; " + _TOP),
    row("set-leverage mgnMode cash", "mode-cash", 51000, "DOC L4788; " + _TOP),
    row("long/short isolated without posSide", "hedge-no-side", 51000, "DOC L4790; " + _TOP),
    row("long/short isolated posSide long", "hedge-long", 0, "DOC L4790"),
    row("set-leverage without instId", "no-inst", 50014, "DOC L4782, L54133"),
    row("21st set-leverage in 2 s", "rate", 50011, "DOC L4648-4650, L54127"),
    row("Cancel All After 9 s", "caa-9", 51000, "DOC L14226; " + _TOP),
    row("Cancel All After 121 s", "caa-121", 51000, "DOC L14226; " + _TOP),
    row("Cancel All After 10 s, answer", "caa-10", 0, "DOC L14226-14252"),
    row("Cancel All After 0 disables", "caa-0", 0, "DOC L14226, L14248"),
    row("Cancel All After fires on orders only", "caa-fires", 0, "DOC L14187; " + _CAA + "=False"),
    row("CAA_CANCELS_ALGOS=True", "caa-algos", 0, _CAA + "=True UNVERIFIED (alternative)"),
    row("tag-level Cancel All After", "caa-tag", 0, "DOC L14256"),
    row("Cancel All After switched off in time", "caa-off", 0, "DOC L14226"),
    row("2nd Cancel All After in 1 s", "caa-rate", 50011, "DOC L14189-14191"),
)
_LEVER_RESULTS: Final[Mapping[str, object]] = MappingProxyType(
    {
        "caa-fires": "canceled,canceled,live",
        "caa-algos": "canceled,canceled,canceled",
        "caa-tag": "live,canceled,live",
        "caa-off": "live,live,live",
    }
)


@pytest.mark.parametrize("case", LEVER, ids=cid)
def test_leverage_and_cancel_all_after_rows(case: FidelityCase) -> None:
    assert _LEVER[case.value]() == _LEVER_RESULTS.get(case.value, case.expected)


# --- faults on a write (faults.py; the codes the DOC table gives) ------------------------------


def _write_fault(kind: FaultKind, value: int = 0) -> int:
    venue, _ = wworld()
    venue.faults.append(Fault(kind, value=value))
    if kind in {FaultKind.DROP_RESPONSE, FaultKind.CONNECT_FAIL}:
        with pytest.raises(WireFaultError):
            post(venue, WRITE_ORDER, order_doc(ordType="limit"))
        code = 0
    else:
        code = outcome(post(venue, WRITE_ORDER, order_doc(ordType="limit")))
    executed = bool(venue.orders)
    assert venue.log[-1].executed is executed
    assert venue.log[-1].client_id == "SYNTHETICo1"
    expected = kind in {FaultKind.HTTP_503_UNKNOWN, FaultKind.HTTP_408, FaultKind.DROP_RESPONSE}
    assert executed is expected
    return code


_WRITE_FAULTS: Final[Mapping[str, Callable[[], int]]] = MappingProxyType(
    {
        "unknown": lambda: _write_fault(FaultKind.HTTP_503_UNKNOWN),
        "timeout": lambda: _write_fault(FaultKind.HTTP_408),
        "drop": lambda: _write_fault(FaultKind.DROP_RESPONSE),
        "connect": lambda: _write_fault(FaultKind.CONNECT_FAIL),
        "rate": lambda: _write_fault(FaultKind.RATE_429),
        "symbol": lambda: _write_fault(FaultKind.SYMBOL_RESTRICT),
        "maintenance": lambda: _write_fault(FaultKind.MAINTENANCE, 60_000),
        "perm-flip": lambda: _write_fault(FaultKind.PERMISSION_FLIP),
    }
)
WRITE_FAULTS: Final = (
    row("HTTP_503_UNKNOWN after the order", "unknown", 51149, "DOC L54693; " + _FI),
    row("HTTP_408 after the order", "timeout", 50004, "DOC L54111; " + _FI),
    row("DROP_RESPONSE after the order", "drop", 0, _FI),
    row("CONNECT_FAIL before the order", "connect", 0, _FI),
    row("RATE_429 refuses the order", "rate", 50011, "DOC L54127; " + _FI),
    row("SYMBOL_RESTRICT refuses the order", "symbol", 50033, "DOC L54169; " + _FI),
    row("MAINTENANCE refuses the order", "maintenance", 50001, "SWITCH MAINTENANCE_CODE; " + _FI),
    row("PERMISSION_FLIP refuses the order", "perm-flip", 50120, "DOC L54283; " + _FI),
)


@pytest.mark.parametrize("case", WRITE_FAULTS, ids=cid)
def test_write_fault_rows(case: FidelityCase) -> None:
    assert _WRITE_FAULTS[case.value]() == case.expected


# --- the private channels (orders, positions) and orders-algo on business ----------------------


def _frames(session: OkxWsSession) -> list[dict[str, object]]:
    return [frame(text) for text in session.poll()]


def _orders_no_snapshot() -> int:
    venue, _ = wworld()
    rest(venue, "SYNTHETICbefore")
    session = venue.connect_ws(PRIVATE_WS)
    _login(venue, session)
    frames = session.receive(ws_op_frame("subscribe", [dict(ORDERS_CHANNEL)], "1"))
    assert [frame(text)["event"] for text in frames] == ["subscribe"]
    return len(_frames(session))


def _order_updates() -> list[str]:
    venue, _ = wworld()
    session = logged_in(venue, PRIVATE_WS, ORDERS_CHANNEL)
    placed(venue)
    found: list[str] = []
    for document in _frames(session):
        data = rows_of(document)
        assert tuple(sorted(data[0])) == ORDER_PUSH_KEYS
        assert document["arg"] == {
            "channel": "orders",
            "instType": "SWAP",
            "uid": SYNTHETIC_ACCOUNT.uid,
        }
        found.append(str(data[0]["state"]))
    return found


def _fill_push() -> dict[str, object]:
    venue, _ = wworld()
    session = logged_in(venue, PRIVATE_WS, ORDERS_CHANNEL)
    venue.script_fills("SYNTHETICo1", (ScriptFill(F(3), MID, F(-3, 100)),))
    placed(venue)
    fill = rows_of(_frames(session)[1])[0]
    return {
        name: fill[name]
        for name in ("execType", "fillFee", "fillFeeCcy", "fillPx", "fillSz", "state", "tradeId")
    }


def _positions_snapshot() -> dict[str, object]:
    venue, _ = wworld()
    long_of(venue)
    session = logged_in(venue, PRIVATE_WS)
    frames = session.receive(ws_op_frame("subscribe", [dict(POSITIONS_CHANNEL)], "1"))
    assert len(frames) == 2
    snapshot = frame(frames[1])
    data = rows_of(snapshot)
    assert set(data[0]) == {*POSITION_KEYS, "pTime"}
    return {
        "eventType": snapshot["eventType"],
        "curPage": snapshot["curPage"],
        "lastPage": snapshot["lastPage"],
        "pos": data[0]["pos"],
    }


def _positions_update() -> dict[str, object]:
    venue, _ = wworld()
    session = logged_in(venue, PRIVATE_WS, POSITIONS_CHANNEL)
    session.poll()
    long_of(venue)
    update = _frames(session)[-1]
    return {
        "eventType": update["eventType"],
        "pages": "curPage" in update or "lastPage" in update,
        "pos": rows_of(update)[0]["pos"],
    }


def _algo_channel(path: str) -> object:
    venue, _ = wworld()
    long_of(venue)
    session = venue.connect_ws(path)
    _login(venue, session)
    ack = session.receive(ws_op_frame("subscribe", [dict(ALGO_CHANNEL)], "1"))
    code = _ws_code(ack[0])
    if code:
        return code
    assert len(ack) == 1  # DOC L17944: no snapshot
    expect(post(venue, WRITE_ALGO, stop_doc()), 0)
    venue.move(INST_ID, mark=F(89))
    rows = [rows_of(document)[0] for document in _frames(session)]
    assert all(tuple(sorted(item)) == ALGO_PUSH_KEYS for item in rows)
    return [str(item["state"]) for item in rows]


def _dup_fill() -> int:
    venue, _ = wworld()
    session = logged_in(venue, PRIVATE_WS, ORDERS_CHANNEL)
    venue.faults.append(Fault(FaultKind.STREAM_DUP, path=PRIVATE_WS))
    venue.script_fills("SYNTHETICo1", (ScriptFill(F(3), MID),))
    placed(venue)
    return len(session.poll())


_STREAMS: Final[Mapping[str, Callable[[], object]]] = MappingProxyType(
    {
        "orders-no-snapshot": _orders_no_snapshot,
        "orders-updates": _order_updates,
        "orders-fill": _fill_push,
        "positions-snapshot": _positions_snapshot,
        "positions-update": _positions_update,
        "algo-business": lambda: _algo_channel(BUSINESS_WS),
        "algo-private": lambda: _algo_channel(PRIVATE_WS),
        "dup": _dup_fill,
    }
)
STREAMS: Final = (
    row("orders: no snapshot on subscribe", "orders-no-snapshot", 0, "DOC L14468"),
    row(
        "orders: placement then cancel, push keys", "orders-updates", 0, "DOC L14468, L14659-14730"
    ),
    row("orders: the fill fields of the update", "orders-fill", 0, "DOC L14659-14789"),
    row(
        "positions: snapshot on subscribe", "positions-snapshot", 0, "DOC L9447, L9642-9644, L9674"
    ),
    row("positions: event_update on a fill", "positions-update", 0, "DOC L9447, L9923-9927"),
    row("orders-algo on /ws/v5/business", "algo-business", 0, "DOC L17944-17948, L18135-18180"),
    row("orders-algo on /ws/v5/private", "algo-private", 60018, "DOC L17948, L56365"),
    row("STREAM_DUP of the orders pushes", "dup", 0, _FI),
)
_STREAM_RESULTS: Final[Mapping[str, object]] = MappingProxyType(
    {
        "orders-updates": ["live", "canceled"],
        "orders-fill": {
            "execType": "T",
            "fillFee": "-0.03",
            "fillFeeCcy": "USDT",
            "fillPx": "100",
            "fillSz": "3",
            "state": "filled",
            "tradeId": "10000003",
        },
        "positions-snapshot": {"eventType": "snapshot", "curPage": 1, "lastPage": True, "pos": "3"},
        "positions-update": {"eventType": "event_update", "pages": False, "pos": "3"},
        "algo-business": ["live", "effective"],
        "dup": 3,
    }
)


@pytest.mark.parametrize("case", STREAMS, ids=cid)
def test_private_channel_rows(case: FidelityCase) -> None:
    assert _STREAMS[case.value]() == _STREAM_RESULTS.get(case.value, case.expected)


# --- the REAL product write path: OkxTradeFace -> SafeBox allow-list -> OKX signer -> FakeOKX ----


@dataclass
class FakeWriteGate:
    """gate.write stand-in: the REAL SafeBox allow-list builder and OKX signer, then FakeOKX."""

    venue: FakeOKX
    replies: list[WireReply] = field(default_factory=list)

    async def write(
        self, request: WriteRequest, *, send_by_ns: int, deadline_ns: int
    ) -> GateOutcome:
        from trader_safebox.venues import build  # noqa: PLC0415 - Linux-only SafeBox

        assert 0 < send_by_ns <= deadline_ns
        canonical = build(
            Venue(request.venue.value), request.segment, request.endpoint_id, request.params
        )
        phrase = Secret(SYNTHETIC_PHRASE.encode("ascii"))
        key = HmacSigningKey(Secret(SYNTHETIC_SECRET), SYNTHETIC_KEY, phrase)
        try:
            signed = okx_sign.sign(canonical, key, timestamp_ms=world_ms(self.venue))
        finally:
            key.close()
        reply = self.venue.handle(
            OkxRequest(signed.method, signed.path, signed.query, signed.headers, signed.body)
        )
        self.replies.append(reply)
        return GateOutcome(
            request_id=request.request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(
                status=reply.status,
                rate_headers={},
                body=reply.body.decode("utf-8"),
                sign_ts=world_ms(self.venue),
            ),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )


type Native = OrderRequest | AlgoRequest | CancelRequest | SettingRequest


def product_write(
    venue: FakeOKX,
    operation: WriteOperation,
    request: Native,
    given: GateEnvelope | None = None,
    *,
    horizon_ms: int = 60_000,
) -> tuple[OutcomeClass, FakeWriteGate]:
    """One write through the REAL OkxTradeFace (licence, registry, TX1 frame, band check) and
    the REAL SafeBox builder and signer; the not_after horizon is the server time + horizon_ms."""
    from tests.unit.adapters.gate_face_support import (  # noqa: PLC0415 - Linux-only SafeBox
        OKX,
        PIN,
        SEND_BY,
        BandData,
        ContextData,
        LanesData,
        RegistryData,
        frame_for,
        licensing,
        scope,
    )

    wire = frame_for(OKX, operation, request, given, not_after_ms=world_ms(venue) + horizon_ms)
    context = DispatchContext(
        key=request.dispatch_key,
        scope=request.scope,
        instrument=request.key,
        request_id=wire.request_id,
        client_id=wire.client_id,
        envelope=wire.envelope,
        gate_request_sha256=frame_sha256(wire),
        send_by_ns=SEND_BY,
        stored_request=wire,
    )
    gate = FakeWriteGate(venue)
    face = OkxTradeFace(
        scope(OKX),
        ManualClock(0),
        rows=WRITE_TABLE,
        gate=gate,
        registry=RegistryInput(RegistryData(WRITE_TABLE), PIN),
        contexts=ContextData(context),
        lanes=LanesData(),
        licensing=licensing(VenueId.OKX),
        bands=BandData(),
    )
    token = DispatchToken(dispatch_key())
    verbs: dict[WriteOperation, Callable[..., Coroutine[Any, Any, VenueResult[Any]]]] = {
        WriteOperation.ORDER_NEW: face.submit_order,
        WriteOperation.ALGO_NEW: face.submit_algo,
        WriteOperation.ORDER_CANCEL: face.cancel_order,
        WriteOperation.ALGO_CANCEL: face.cancel_algo,
        WriteOperation.LEVERAGE: face.set_leverage,
    }
    result = asyncio.run(verbs[operation](token, request, deadline_ns=DEADLINE))
    assert result.snapshot is None  # ASYNC_ACCEPT: an answer is never the order's state
    return result.outcome.outcome_class, gate


def _support() -> Any:
    from tests.unit.adapters import gate_face_support  # noqa: PLC0415 - Linux-only SafeBox

    return gate_face_support


def _product_entry() -> int:
    support = _support()
    venue, _ = wworld()
    venue.script_fills(support.cid(ClientIdRole.ENT, support.OKX), (ScriptFill(F(3), MID),))
    klass, gate = product_write(
        venue, WriteOperation.ORDER_NEW, support.entry(support.OKX, quantity=Decimal(3))
    )
    assert klass is OutcomeClass.ACCEPTED
    order = next(iter(venue.orders.values()))
    assert (order.td_mode, order.tag, order.stp_mode, order.reduce_only) == (
        "isolated",
        "aitrader",
        "cancel_taker",
        False,
    )
    assert (order.ord_type, order.state, net_pos(venue)) == ("ioc", "filled", F(3))  # FO-05
    assert venue.log[-1].phase == "WRITE"
    assert venue.log[-1].executed
    return outcome(gate.replies[-1])


def _product_duplicate() -> int:
    """A pending order of the account already holds the entry's clOrdId (DOC L10929)."""
    support = _support()
    venue, _ = wworld()
    rest(venue, support.cid(ClientIdRole.ENT, support.OKX))
    klass, gate = product_write(
        venue, WriteOperation.ORDER_NEW, support.entry(support.OKX, quantity=Decimal(3))
    )
    assert klass is OutcomeClass.STATE_CONFLICT
    return outcome(gate.replies[-1])


def _product_lot() -> int:
    """The rig's default quantity 0.125 is no multiple of lotSz 0.01: the venue rejects it."""
    support = _support()
    venue, _ = wworld()
    klass, gate = product_write(venue, WriteOperation.ORDER_NEW, support.entry(support.OKX))
    assert klass is OutcomeClass.REJECTED
    return outcome(gate.replies[-1])


def _product_stop() -> str:
    support = _support()
    venue, _ = wworld()
    long_of(venue)
    request = support.protect(support.OKX, quantity=Decimal(3))
    klass, _ = product_write(venue, WriteOperation.ALGO_NEW, request)
    assert klass is OutcomeClass.ACCEPTED
    algo = next(iter(venue.algos.values()))
    assert (algo.sl_trigger_px_type, algo.sl_ord_px, algo.reduce_only) == ("mark", "-1", True)
    venue.move(INST_ID, mark=F(89))
    return algo.state + ":" + exact_text(net_pos(venue))


def _product_algo(algo_type: AlgoType, **changes: object) -> str:
    support = _support()
    venue, _ = wworld()
    long_of(venue)
    request = support.protect(support.OKX, algo_type, quantity=Decimal(3), **changes)
    klass, _ = product_write(venue, WriteOperation.ALGO_NEW, request)
    algo = next(iter(venue.algos.values()))
    return str(klass) + ":" + algo.ord_type + ":" + algo.state


def _product_cancel(store: str) -> str:
    support = _support()
    venue, _ = wworld()
    long_of(venue)
    if store == "ORDER":
        role = ClientIdRole.ENT
        rest(venue, support.cid(role, support.OKX))
    else:
        role = ClientIdRole.STP
        stop = stop_doc(algoClOrdId=support.cid(role, support.OKX))
        expect(post(venue, WRITE_ALGO, stop), 0)
    request = support.cancel(support.OKX, OrderStore(store), role)
    operation = WriteOperation.ORDER_CANCEL if store == "ORDER" else WriteOperation.ALGO_CANCEL
    klass, _ = product_write(venue, operation, request)
    found = [o.state for o in venue.orders.values() if o.cl_ord_id == request.client_id]
    found += [a.state for a in venue.algos.values() if a.algo_cl_ord_id == request.client_id]
    return str(klass) + ":" + ",".join(found)


def _product_leverage() -> str:
    support = _support()
    venue, _ = wworld()
    request, given = support.leverage(support.OKX, 10)
    klass, _ = product_write(venue, WriteOperation.LEVERAGE, request, given)
    return str(klass) + ":" + str(venue.leverage[INST_ID, "net"])


def _product_close() -> str:
    """The emergency close: optimal_limit_ioc reduce-only at the band edge."""
    support = _support()
    venue, _ = wworld()
    long_of(venue)
    client = support.cid(ClientIdRole.RED, support.OKX)
    venue.script_fills(client, (ScriptFill(F(3), F(98)),))
    request = support.reduce(support.OKX, quantity=Decimal(3))
    klass, _ = product_write(venue, WriteOperation.ORDER_NEW, request)
    order = next(o for o in venue.orders.values() if o.cl_ord_id == client)
    assert (order.ord_type, order.reduce_only, order.px) == ("optimal_limit_ioc", True, F(50))
    return str(klass) + ":" + order.state + ":" + exact_text(net_pos(venue))


def _product_expired() -> int:
    """The stored horizon passed before the frame reached the venue: nothing executes."""
    support = _support()
    venue, _ = wworld()
    request = support.entry(support.OKX, quantity=Decimal(3))
    klass, gate = product_write(venue, WriteOperation.ORDER_NEW, request, horizon_ms=-1)
    assert klass is not OutcomeClass.ACCEPTED
    assert not venue.orders
    return outcome(gate.replies[-1])


def _product_hedge() -> int:
    support = _support()
    venue, _ = hedge_world()
    request = support.entry(support.OKX, quantity=Decimal(3))
    klass, gate = product_write(venue, WriteOperation.ORDER_NEW, request)
    assert klass is OutcomeClass.REJECTED
    return outcome(gate.replies[-1])


def _product_stream() -> str:
    """The REAL OKX frame decoder reads the fake's orders, positions and orders-algo pushes."""
    venue, _ = wworld()
    private = logged_in(venue, PRIVATE_WS, ORDERS_CHANNEL, POSITIONS_CHANNEL)
    business = logged_in(venue, BUSINESS_WS, ALGO_CHANNEL)
    private.poll()
    venue.script_fills("SYNTHETICo1", (ScriptFill(F(3), MID, F(-3, 100)),))
    placed(venue)
    expect(post(venue, WRITE_ALGO, stop_doc()), 0)
    scope = VenueScope(book=RiskBook.LIVE, venue_id=VenueId.OKX, segment=SEGMENT)
    kinds: list[str] = []
    for text in (*private.poll(), *business.poll()):
        verdict = decode_okx_frame(
            text,
            scope=scope,
            listing=frozenset({INST_ID}),
            received_mono_ns=1,
            received_utc_ns=1,
        )
        assert verdict.kind is DecodedKind.EVENT
        for event in verdict.events:
            if isinstance(event, OrderEvent) and event.trade_id is not None:
                assert (event.last_quantity, event.last_price) == (Decimal(3), Decimal(100))
                assert event.commission == Decimal("-0.03")
                kinds.append("fill")
            elif isinstance(event, OrderEvent):
                kinds.append("order")
            elif isinstance(event, AlgoEvent):
                assert event.order_type is AlgoType.STOP_MARKET
                assert event.trigger_price == Decimal(90)
                kinds.append("algo")
            elif isinstance(event, AccountEvent):
                assert event.positions is not None
                assert event.positions[0].signed_quantity == Decimal(3)
                kinds.append("position")
    return ",".join(kinds)


def _product_recon() -> str:
    venue, _ = wworld()
    rest(venue, "SYNTHETICr1")
    venue.script_fills("SYNTHETICo1", (ScriptFill(F(3), MID, F(-3, 100)),))
    placed(venue)
    recon = OkxReconReads(
        VenueScope(book=RiskBook.LIVE, venue_id=VenueId.OKX, segment=SEGMENT), FakeGate(venue)
    )
    key = InstrumentKey(SEGMENT, INST_ID)

    async def scenario() -> str:
        orders = await recon.working_orders(key, deadline_ns=DEADLINE)
        fills = await recon.fills_since(key, 0, until_ms=None, deadline_ns=DEADLINE)
        positions = await recon.positions(key, deadline_ns=DEADLINE)
        assert orders.snapshot is not None
        assert fills.snapshot is not None
        assert positions.snapshot is not None
        return ",".join(
            [
                *(o.client_id or "" for o in orders.snapshot),
                *(str(f.quantity) for f in fills.snapshot),
                *(str(p.signed_quantity) for p in positions.snapshot),
            ]
        )

    return asyncio.run(scenario())


_PRODUCT: Final[Mapping[str, Callable[[], object]]] = MappingProxyType(
    {
        "entry": _product_entry,
        "duplicate": _product_duplicate,
        "lot": _product_lot,
        "stop": _product_stop,
        "take-profit": lambda: _product_algo(
            AlgoType.TAKE_PROFIT_MARKET, trigger_price=Decimal(120)
        ),
        "trailing": lambda: _product_algo(AlgoType.TRAILING_STOP_MARKET),
        "cancel-order": lambda: _product_cancel("ORDER"),
        "cancel-algo": lambda: _product_cancel("ALGO"),
        "leverage": _product_leverage,
        "close": _product_close,
        "expired": _product_expired,
        "hedge": _product_hedge,
        "stream": _product_stream,
        "recon": _product_recon,
    }
)
_P: Final = "through the MV18 OkxTradeFace and the SafeBox OK-* rows"
PRODUCT: Final = (
    row("product entry, sz in contracts (FO-05)", "entry", 0, "DOC L10711-10979 " + _P),
    row("product entry on a pending clOrdId", "duplicate", 51016, "DOC L10929, L54381 " + _P),
    row("product quantity off the lot", "lot", 51121, "DOC L38067, L54643 " + _P),
    row("product protective stop fires on mark", "stop", 0, "DOC L16686-16713 " + _P),
    row("product take-profit", "take-profit", 0, "DOC L16693-16699 " + _P),
    row("product trailing stop", "trailing", 0, "DOC L16788-16806 " + _P),
    row("product cancel order", "cancel-order", 0, "DOC L11314-11404 " + _P),
    row("product cancel algo", "cancel-algo", 0, "DOC L16891-16948 " + _P),
    row("product set-leverage", "leverage", 0, "DOC L4618-4817 " + _P),
    row("product emergency close", "close", 0, "DOC L10965, L10983 " + _P),
    row("product entry past its expTime", "expired", 50036, "DOC L2387; SWITCH EXPTIME_CODE " + _P),
    row("product entry in long/short mode", "hedge", 51000, "DOC L10783 " + _P),
    row("product decoder reads the pushes", "stream", 0, "DOC L14468, L9447, L17944 (MV19 code)"),
    row("product recon reads see the writes", "recon", 0, "DOC L12210, L13030, L3291 (MV18)"),
)
_PRODUCT_RESULTS: Final[Mapping[str, object]] = MappingProxyType(
    {
        "stop": "effective:0",
        "take-profit": "ACCEPTED:conditional:live",
        "trailing": "ACCEPTED:move_order_stop:live",
        "cancel-order": "ACCEPTED:canceled",
        "cancel-algo": "ACCEPTED:canceled",
        "leverage": "ACCEPTED:10",
        "close": "ACCEPTED:filled:0",
        "stream": "order,position,fill,algo",
        "recon": "SYNTHETICr1,3,3",
    }
)


@pytest.mark.parametrize("case", PRODUCT, ids=cid)
def test_product_write_path_rows(case: FidelityCase) -> None:
    assert _PRODUCT[case.value]() == _PRODUCT_RESULTS.get(case.value, case.expected)


# --- MV16 inventory and the meta-mutations ----------------------------------------------------


def test_write_row_inventory() -> None:
    groups = (
        PLACE,
        SIZE,
        BAND,
        EXEC,
        PRELUDE,
        MODE,
        CANCEL,
        ALGO,
        CANCEL_ALGOS,
        LEVER,
        WRITE_FAULTS,
        STREAMS,
        PRODUCT,
    )
    cases = [case for group in groups for case in group]
    assert len(cases) >= 90
    assert len({(case.label, case.value) for case in cases}) == len(cases)
    sources = ("DOC L", "LIVE", "SWITCH", "faults.py")
    assert all(any(source in case.citation for source in sources) for case in cases)
    unverified = [case for case in cases if "UNVERIFIED" in case.citation]
    assert all("SWITCH" in case.citation for case in unverified)


def test_write_switches_are_closed() -> None:
    with pytest.raises(ValueError, match="closed"):
        okx_profile(exptime_code=50038)
    with pytest.raises(ValueError, match="boolean"):
        okx_profile(caa_cancels_algos="yes")
    with pytest.raises(ValueError, match="boolean"):
        okx_profile(partial_cancel_attach="no")
    for name, value in (
        ("attached_algo_type", "OCO"),
        ("trigger_child_fill", "LAST"),
        ("trailing_price", "last"),
        ("algo_client_scope", "ALL"),
    ):
        with pytest.raises(ValueError, match="closed"):
            okx_profile(**{name: value})


def test_reduce_only_fill_beyond_the_position_is_not_modelled() -> None:
    """A lower-priority reduce-only order rests beyond what the position will be once the order
    ahead of it fills (DOC L10987); a scripted maker fill past the position is a test error."""
    venue, _ = wworld()
    long_of(venue)
    order = rest(venue, "SYNTHETICr2", side="sell", sz="2", px="120", reduceOnly=True)
    venue.script_fills("SYNTHETICcut", (ScriptFill(F(2), MID),))
    placed(venue, clOrdId="SYNTHETICcut", side="sell", sz="2", reduceOnly=True)
    assert net_pos(venue) == 1
    with pytest.raises(ValueError, match="beyond the position"):
        venue.fill(order.ord_id, F(2), F(120), fee=F(0))
    assert venue.fill(order.ord_id, F(1), F(120), fee=F(0)).fill_sz == 1
    assert net_pos(venue) == 0


def test_meta_fo01_33_character_client_id_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """FO-01: a 33-character clOrdId accepted."""

    def lenient(value: str) -> bool:
        return value.isalnum() and len(value) <= 33

    monkeypatch.setattr(FakeOKX, "_client_id_ok", staticmethod(lenient))
    with pytest.raises(AssertionError):
        test_place_order_rows(pick(PLACE, "clOrdId 33 alphanumerics (FO-01)"))


def test_meta_fo02_long_short_reduce_only_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """FO-02: reduceOnly in long_short_mode accepted (as if it protected the position)."""

    def everywhere(self: FakeOKX) -> bool:
        del self
        return True

    monkeypatch.setattr(FakeOKX, "_reduce_only_applies", everywhere)
    with pytest.raises(AssertionError):
        test_reduce_only_and_mode_rows(
            pick(MODE, "long/short: reduceOnly ignored, buy long opens (FO-02)")
        )


def _coins(record: Mapping[str, object], sz: Fraction) -> Fraction:
    """FO-05: sz read as coins and converted to contracts."""
    return sz / Fraction(str(record["ctVal"]))


def test_meta_fo05_sz_as_coins_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FakeOKX, "_contracts", staticmethod(_coins))
    with pytest.raises(AssertionError):
        test_size_in_contracts_rows(pick(SIZE, "sz 3 is 3 contracts (FO-05)"))
    with pytest.raises(AssertionError):
        test_size_in_contracts_rows(pick(SIZE, "sz not a multiple of lotSz (FO-05)"))


def test_meta_fo05_product_entry_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FakeOKX, "_contracts", staticmethod(_coins))
    with pytest.raises(AssertionError):
        test_product_write_path_rows(pick(PRODUCT, "product entry, sz in contracts (FO-05)"))


def test_meta_mv16_duplicate_client_id_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def none_pending(self: FakeOKX) -> list[OkxOrder]:
        del self
        return []

    monkeypatch.setattr(FakeOKX, "_pending_all", none_pending)
    with pytest.raises(AssertionError):
        test_place_order_rows(pick(PLACE, "clOrdId of a pending order"))


def test_meta_mv16_reduce_trimmed_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """A reduce-only order larger than the position accepted (trimmed instead of rejected)."""

    def trimming(
        self: FakeOKX, spec: OrderSpec, held: Fraction, counts: Callable[[OkxOrder], bool]
    ) -> None:
        del self, spec, held, counts

    monkeypatch.setattr(FakeOKX, "_within", trimming)
    with pytest.raises(AssertionError):
        test_reduce_only_and_mode_rows(pick(MODE, "reduce-only larger than the position"))


def test_meta_mv16_reduce_sum_everything_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """DOC L10987 ignored: EVERY pending same-side reduce-only order counts (the sum rule)."""

    def every(self: FakeOKX, order: OkxOrder, spec: OrderSpec) -> bool:
        del self, order, spec
        return True

    monkeypatch.setattr(FakeOKX, "_ahead", every)
    for label in (
        "reduce-only priced ahead of an earlier reduce-only order",
        "reduce-only market order ahead of a resting limit",
    ):
        with pytest.raises(AssertionError):
            test_reduce_only_and_mode_rows(pick(MODE, label))
    with pytest.raises(AssertionError):
        test_algo_rows(pick(ALGO, "stop's market child beside a reduce-only TP limit"))


def test_meta_mv16_reduce_priority_ignored_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """No pending order ever counts (the earlier orders ahead of the new one forgotten)."""

    def never(self: FakeOKX, order: OkxOrder, spec: OrderSpec) -> bool:
        del self, order, spec
        return False

    monkeypatch.setattr(FakeOKX, "_ahead", never)
    for label in (
        "reduce-only priced behind an earlier reduce-only order",
        "reduce-only at an earlier order's price (time)",
    ):
        with pytest.raises(AssertionError):
            test_reduce_only_and_mode_rows(pick(MODE, label))


def test_meta_mv16_net_tp_and_sl_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """DOC L16713 ignored: a net conditional with TP and SL runs both legs."""

    def both(algo: OkxAlgo) -> list[str]:
        return [leg for leg, px in (("sl", algo.sl_trigger_px), ("tp", algo.tp_trigger_px)) if px]

    monkeypatch.setattr(FakeOKX, "_legs_armed", staticmethod(both))
    with pytest.raises(AssertionError):
        test_algo_rows(pick(ALGO, "net conditional with TP and SL runs only the SL"))


def test_meta_mv16_attached_before_fill_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    """attachAlgoOrds live at placement (before the parent fills)."""
    original = FakeOKX._admit

    def eager(self: FakeOKX, spec: OrderSpec, now_ms: int) -> OkxOrder:
        order = original(self, spec, now_ms)
        if order.attach:
            self._activate_attached(order, now_ms)
        return order

    monkeypatch.setattr(FakeOKX, "_admit", eager)
    with pytest.raises(AssertionError):
        test_algo_rows(pick(ALGO, "attachAlgoOrds before the parent fills"))


def test_meta_mv16_exp_time_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def ignored(self: FakeOKX, request: OkxRequest, now_ms: int) -> None:
        del self, request, now_ms

    monkeypatch.setattr(FakeOKX, "_check_exp_time", ignored)
    with pytest.raises(AssertionError):
        test_write_prelude_rows(pick(PRELUDE, "expTime 1 ms before"))


def test_meta_mv16_price_band_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def unbounded(self: FakeOKX, spec: OrderSpec, market: object) -> Fraction | None:
        del self, market
        return spec.px

    monkeypatch.setattr(FakeOKX, "_band", unbounded)
    with pytest.raises(AssertionError):
        test_band_and_margin_rows(pick(BAND, "buy px above buyLmt"))


def test_meta_mv16_positions_snapshot_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def silent(self: FakeOKX, session: OkxWsSession, arg: dict[str, str]) -> None:
        del self, session, arg

    monkeypatch.setattr(FakeOKX, "position_snapshot", silent)
    with pytest.raises(AssertionError):
        test_private_channel_rows(pick(STREAMS, "positions: snapshot on subscribe"))


def test_meta_mv16_retention_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def forever(self: FakeOKX, order: OkxOrder) -> bool:
        del self, order
        return False

    monkeypatch.setattr(FakeOKX, "_expired", forever)
    with pytest.raises(AssertionError):
        test_cancel_rows(pick(CANCEL, "unfilled canceled order at 2 h"))


def _channel(document: Mapping[str, object]) -> object:
    arg = document.get("arg")
    return arg.get("channel") if isinstance(arg, dict) else None


def test_determinism_trace_holds_one_write_and_its_fill() -> None:
    document = json.loads(determinism_trace())
    assert document["replies"][-2]["data"][0]["clOrdId"] == "SYNTHETICdet1"
    pushes = [frame(text) for text in document["ws_private"]]
    states = [
        rows_of(push)[0]["state"]
        for push in pushes
        if _channel(push) == "orders" and "event" not in push
    ]
    assert states == ["live", "filled"]
    assert [row["state"] for row in document["orders"] if row["clOrdId"] == "SYNTHETICdet1"] == [
        "filled"
    ]
