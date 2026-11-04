"""MV11 FakeOKX read-side fidelity rows (OKX V5 swap); every row cites its source.

``DOC Lnnnn`` is a line of the saved official copy .cache/mv-design/okx-v5/okx-docs-v5-en.txt
(2026-10-15); ``LIVE`` is a keyless capture under tests/fixtures/okx; a row naming a SWITCH checks
only that switch's stated default (okx_wire_facts.OkxSwitches) and is never a verified vendor
fact. Product witnesses drive the REAL OKX read code (SafeBox read builder and signer, key and
recon reads, the WS reply decoder) against the independent model. The meta tests mutate the model
and prove the named rows then fail: FO-03 (a 31 s skew accepted), FO-04 (the passphrase
unchecked, on REST and on the WS login), FO-06 (no inactivity expiry), plus the MV11 asset,
idle-cut, 480-op, requesting-key and known-instrument witnesses.
"""

import asyncio
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Final

import pytest

from tests.contract.venue.faults import Fault, FaultKind, WireFaultError
from tests.contract.venue.fidelity_matrix import FidelityCase
from tests.contract.venue.okx_venue import (
    INST_ID,
    LIVE_RECORDS,
    SERVED_LISTS,
    SYNTHETIC_CODE_BASE,
    FakeOKX,
    KeyState,
    OkxAlgo,
    OkxBalance,
    OkxFill,
    OkxOrder,
    OkxWsSession,
    capture_objects,
    determinism_trace,
    okx_world,
    seed_scenario,
    world_ms,
)
from tests.contract.venue.okx_wire_facts import (
    ALGO_KEYS,
    BALANCE_DETAIL_KEYS,
    BALANCE_KEYS,
    CONFIG_BOOLEANS,
    CONFIG_KEYS,
    CONFIG_LISTS,
    ERRORS,
    FILL_KEYS,
    FIXTURES,
    INACTIVITY_MS,
    ORDER_KEYS,
    POSITION_KEYS,
    SYNTHETIC_KEY,
    SYNTHETIC_PHRASE,
    SYNTHETIC_SECRET,
    WS_IDLE_NS,
    WS_OPS_PER_HOUR,
    OkxKey,
    OkxRefusalError,
    OkxRequest,
    OkxSwitches,
    Tamper,
    captured_body,
    captured_swap_rules,
    iso_ms,
    okx_profile,
    public_request,
    signed_request,
    synthetic_key,
    ws_login_frame,
    ws_op_frame,
)
from tests.contract.venue.wire_facts import WireReply
from trader.adapters.base.gate_read import ReadRequest
from trader.adapters.okx.key_reads import OkxKeyReads
from trader.adapters.okx.recon_reads import SEGMENT, OkxReconReads
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.guard_wire import GateOutcome, GateOutcomeKind, SentAnswer
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.stream_seam import ControlDialect, DialectReplyKind, decode_dialect_reply
from trader_domain.venue_keys import ModeSetting
from trader_domain.venue_models import AlgoType, VenueScope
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
