"""Hostile inputs against the pure parts: origin normalisation, allow-list, StreamControl, limiter."""

import dataclasses
import json
import sys
from types import SimpleNamespace

from pydantic import ValidationError

from trader.adapters.base.transport import StreamSettings
from trader.adapters.base.transport.stream_policy import check_target, require_control
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.stream_seam import (
    ControlMethod,
    ControlRateLimiter,
    StreamControl,
    StreamRefusedError,
    StreamRoute,
    StreamTarget,
    encode_control,
    normalize_stream_origin,
)

FS = "wss://fstream.binance.com"
settings = StreamSettings.model_validate({"allowed_origins": frozenset({FS})})

print("=== normalize_stream_origin hostile matrix (expect ValueError unless marked OK)")
ORIGINS = [
    ("wss://fstream.binance.com", "OK"),
    ("WSS://FSTREAM.BINANCE.COM", "OK"),
    ("wss://fstream.binance.com:443", "OK"),
    ("wss://fstream.binance.com:0443", "?"),
    ("wss://fstream.binance.com:+443", "?"),
    ("wss://fstream.binance.com:４４３", "?"),
    ("wss://fstream.binance.com:443:443", "bad"),
    ("wss://fstream.binance.com:", "bad"),
    ("wss://fstream.binance.com./", "bad"),
    ("wss://fstream.binance.com.", "bad"),
    ("wss://.fstream.binance.com", "bad"),
    ("wss://fstream..binance.com", "bad"),
    ("wss://fstream.binance.com/", "OK"),
    ("wss://fstream.binance.com//", "bad"),
    ("wss://fstream.binance.com/public/../private", "bad"),
    ("wss://fstream.binance.com/public/stream", "bad"),
    ("wss://fstream.binance.com/%2e%2e/private", "bad"),
    ("wss://fstream.binance.com?x=1", "bad"),
    ("wss://fstream.binance.com/?x=1", "bad"),
    ("wss://fstream.binance.com#a", "bad"),
    ("wss://fstream.binance.com;a=1", "bad?"),
    ("wss://fstream.binance.com;/private", "bad?"),
    ("wss://user@fstream.binance.com", "bad"),
    ("wss://user:pw@fstream.binance.com", "bad"),
    ("wss://fstream.binance.com@evil.example", "bad"),
    ("wss://evil.example\\@fstream.binance.com", "bad"),
    ("wss://fstream.binance.com%40evil.example", "bad"),
    ("wss://fstream.binance.com%2fprivate", "bad"),
    ("wss://fstream.binance.com\t", "bad"),
    ("wss://fstream.binance.com\n", "bad"),
    ("wss://fstream.binance.com\u0000", "bad"),
    ("wss://fstream.binance.com ", "bad"),
    (" wss://fstream.binance.com", "bad"),
    ("wss://ｆstream.binance.com", "bad (fullwidth f)"),
    ("wss://fstream.binance.com", "bad (cyrillic a/e?)"),
    ("wss://fstream.bınance.com", "bad (dotless i)"),
    ("wss://fstream.binance.cοm", "bad (greek omicron)"),
    ("wss://fstream.binance.com\u200b", "bad (zero width)"),
    ("wss://fstreaM.binance.com", "OK"),
    ("wss://fstream.binance.cOm", "OK"),
    ("wss://İstream.binance.com", "bad (dotted I lower->i+dot)"),
    ("wss://fstream.binance.com\u212a", "bad"),
    ("wss://fstream.binance.\u212aom", "?? kelvin -> k (host 'kom')"),
    ("wss://fstream.binance.com:80", "OK non-default port"),
    ("wss://fstream.binance.com:65535", "OK"),
    ("wss://fstream.binance.com:65536", "bad"),
    ("wss://fstream.binance.com:-1", "bad"),
    ("wss://fstream.binance.com:1e3", "bad"),
    ("wss://fstream.binance.com:0x1bb", "bad"),
    ("wss:fstream.binance.com", "bad"),
    ("wss:/fstream.binance.com", "bad"),
    ("wss:///fstream.binance.com", "bad"),
    ("wss:////fstream.binance.com", "bad"),
    ("//fstream.binance.com", "bad"),
    ("ws://fstream.binance.com", "OK as origin (refused later)"),
    ("https://fstream.binance.com", "bad"),
    ("http://fstream.binance.com", "bad"),
    ("ftp://fstream.binance.com", "bad"),
    ("file:///c:/x", "bad"),
    ("wss+unix://x", "bad"),
    ("w ss://fstream.binance.com", "bad"),
    ("wss://[::1]", "OK"),
    ("wss://[::1]:9000", "OK"),
    ("wss://[::ffff:127.0.0.1]:9000", "?"),
    ("wss://[fe80::1%25eth0]", "bad?"),
    ("wss://[::1", "bad"),
    ("wss://::1", "bad"),
    ("wss://127.0.0.1", "OK"),
    ("wss://0x7f.0.0.1", "?"),
    ("wss://2130706433", "? decimal ip host"),
    ("wss://127.1", "?"),
    ("wss://localhost", "OK"),
    ("wss://-fstream.binance.com", "bad"),
    ("wss://fstream-.binance.com", "bad"),
    ("wss://" + "a" * 64 + ".com", "bad (label 64)"),
    ("wss://" + "a" * 63 + ".com", "OK (label 63)"),
    ("wss://" + "a." * 130 + "com", "bad (too long)"),
    ("wss://fstream.binance.com\x7f", "bad"),
    ("wss://fstream.binance.com\x85", "?"),
    ("wss://fstream.binance.com\u2028", "bad? (line sep)"),
    ("wss://fstream.binance.com\u00a0", "?"),
    ("wss://fstream.binance.com/\u00a0", "?"),
]
for text, expect in ORIGINS:
    try:
        out = normalize_stream_origin(text)
        print(f"  ACCEPT {text!r:60} -> {out!r}   [expect {expect}]")
    except ValueError as exc:
        print(f"  refuse {text!r:60} ({exc})   [expect {expect}]")

print()
print("=== allow-list: which of these canonicalise to the allowed origin FS?")
for text in [
    "WSS://FSTREAM.binance.com:443/",
    "wss://fstream.binance.com:0443",
    "wss://fstream.binance.com:+443",
    "wss://fstream.binance.com:４４３",
    "wss://fstream.binance.com./",
    "wss://FSTREAM.BINANCE.COM:443",
]:
    try:
        t = StreamTarget(text, StreamRoute.PUBLIC)
        try:
            check_target(t, settings)
            verdict = "ALLOWED -> " + t.url
        except StreamRefusedError as exc:
            verdict = "refused: " + exc.rule
    except (ValueError, TypeError) as exc:
        verdict = f"constructor refused: {exc}"
    print(f"  {text!r:50} {verdict}")

print()
print("=== StreamTarget: route as string / third route / path injection")
for route in ["PUBLIC", "/private", "/public/../private", "public", "/public/stream", None, 1, StreamRoute]:
    try:
        StreamTarget(FS, route)  # type: ignore[arg-type]
        print(f"  ACCEPT route={route!r}")
    except Exception as exc:
        print(f"  refuse route={route!r}: {type(exc).__name__}")
print("  StreamRoute members:", [m.value for m in StreamRoute], [m.path for m in StreamRoute])
try:
    StreamRoute("PRIVATE")
except ValueError as exc:
    print("  StreamRoute('PRIVATE') ->", exc)
try:
    StreamRoute.PUBLIC.path = "/private"  # type: ignore[misc]
    print("  ASSIGN PATH ok?!")
except Exception as exc:
    print("  assign .path ->", type(exc).__name__)
try:
    StreamRoute._member_map_["X"] = 1  # noqa
    print("  _member_map_ mutable (stdlib behaviour)")
except Exception as exc:
    print("  member map ->", type(exc).__name__)

print()
print("=== forging a StreamTarget around its constructor")
t = StreamTarget(FS, StreamRoute.PUBLIC)
for field, value in [("origin", "wss://evil.example"), ("route", "/private/stream"), ("origin", "wss://fstream.binance.com/private")]:
    forged = StreamTarget(FS, StreamRoute.PUBLIC)
    object.__setattr__(forged, field, value)
    try:
        check_target(forged, settings)
        print(f"  FORGED {field}={value!r} passed check_target -> url {forged.url!r}")
    except StreamRefusedError as exc:
        print(f"  forged {field}={value!r}: refused ({exc.rule})")


class EvilTarget(StreamTarget):
    @property
    def url(self) -> str:  # type: ignore[override]
        return "wss://fstream.binance.com/private/ws?listenKey=abc"


try:
    ev = EvilTarget(FS, StreamRoute.PUBLIC)
    ok = check_target(ev, settings)
    print(f"  SUBCLASS EvilTarget passed check_target; url used by transport = {ok.url!r}")
except Exception as exc:
    print("  subclass EvilTarget refused:", type(exc).__name__, exc)

print()
print("=== StreamControl hostile inputs")
M = ControlMethod
cases = [
    ("method str 'order.place'", lambda: StreamControl("order.place", ("a",), 1)),  # type: ignore[arg-type]
    ("method str 'SUBSCRIBE'", lambda: StreamControl("SUBSCRIBE", ("a",), 1)),  # type: ignore[arg-type]
    ("method None", lambda: StreamControl(None, ("a",), 1)),  # type: ignore[arg-type]
    ("GET_PROPERTY via enum?", lambda: M("GET_PROPERTY")),
    ("SET_PROPERTY via enum?", lambda: M("SET_PROPERTY")),
    ("params list", lambda: StreamControl(M.SUBSCRIBE, ["a"], 1)),  # type: ignore[arg-type]
    ("params str", lambda: StreamControl(M.SUBSCRIBE, "abc", 1)),  # type: ignore[arg-type]
    ("params tuple of int", lambda: StreamControl(M.SUBSCRIBE, (1,), 1)),  # type: ignore[arg-type]
    ("params tuple of bytes", lambda: StreamControl(M.SUBSCRIBE, (b"a",), 1)),  # type: ignore[arg-type]
    ("params tuple of None", lambda: StreamControl(M.SUBSCRIBE, (None,), 1)),  # type: ignore[arg-type]
    ("params str subclass", lambda: StreamControl(M.SUBSCRIBE, (type("S", (str,), {})("a"),), 1)),
    ("params empty", lambda: StreamControl(M.SUBSCRIBE, (), 1)),
    ("unsubscribe empty", lambda: StreamControl(M.UNSUBSCRIBE, (), 1)),
    ("50 params", lambda: StreamControl(M.SUBSCRIBE, tuple(f"s{i}@x" for i in range(50)), 1)),
    ("51 params", lambda: StreamControl(M.SUBSCRIBE, tuple(f"s{i}@x" for i in range(51)), 1)),
    ("1000 params", lambda: StreamControl(M.SUBSCRIBE, tuple(f"s{i}@x" for i in range(1000)), 1)),
    ("duplicate params", lambda: StreamControl(M.SUBSCRIBE, ("a@x", "a@x"), 1)),
    ("128 chars", lambda: StreamControl(M.SUBSCRIBE, ("a" * 128,), 1)),
    ("129 chars", lambda: StreamControl(M.SUBSCRIBE, ("a" * 129,), 1)),
    ("space", lambda: StreamControl(M.SUBSCRIBE, ("a b",), 1)),
    ("tab", lambda: StreamControl(M.SUBSCRIBE, ("a\tb",), 1)),
    ("newline", lambda: StreamControl(M.SUBSCRIBE, ("a\nb",), 1)),
    ("nbsp", lambda: StreamControl(M.SUBSCRIBE, ("a\u00a0b",), 1)),
    ("zero width space", lambda: StreamControl(M.SUBSCRIBE, ("a\u200bb",), 1)),
    ("bidi override", lambda: StreamControl(M.SUBSCRIBE, ("a\u202eb",), 1)),
    ("BOM", lambda: StreamControl(M.SUBSCRIBE, ("\ufeffa",), 1)),
    ("NUL", lambda: StreamControl(M.SUBSCRIBE, ("a\x00b",), 1)),
    ("DEL", lambda: StreamControl(M.SUBSCRIBE, ("a\x7fb",), 1)),
    ("C1 control", lambda: StreamControl(M.SUBSCRIBE, ("a\x85b",), 1)),
    ("double quote", lambda: StreamControl(M.SUBSCRIBE, ('a"b',), 1)),
    ("backslash", lambda: StreamControl(M.SUBSCRIBE, ("a\\b",), 1)),
    ("single quote", lambda: StreamControl(M.SUBSCRIBE, ("a'b",), 1)),
    ("json injection", lambda: StreamControl(M.SUBSCRIBE, ('a"],"method":"x',), 1)),
    ("comma", lambda: StreamControl(M.SUBSCRIBE, ("a,b",), 1)),
    ("brace/bracket", lambda: StreamControl(M.SUBSCRIBE, ("a]b{c}",), 1)),
    ("path-ish /private", lambda: StreamControl(M.SUBSCRIBE, ("/private/x",), 1)),
    ("upper case stream name", lambda: StreamControl(M.SUBSCRIBE, ("BTCUSDT@bookTicker",), 1)),
    ("chinese", lambda: StreamControl(M.SUBSCRIBE, ("币安人生usdt@bookTicker",), 1)),
    ("emoji", lambda: StreamControl(M.SUBSCRIBE, ("a\U0001f600",), 1)),
    ("lone surrogate", lambda: StreamControl(M.SUBSCRIBE, ("a\ud800",), 1)),
    ("unassigned codepoint", lambda: StreamControl(M.SUBSCRIBE, ("a\u0378",), 1)),
    ("private-use", lambda: StreamControl(M.SUBSCRIBE, ("a\ue000",), 1)),
    ("combining mark", lambda: StreamControl(M.SUBSCRIBE, ("a\u0301",), 1)),
    ("id 0", lambda: StreamControl(M.SUBSCRIBE, ("a",), 0)),
    ("id -1", lambda: StreamControl(M.SUBSCRIBE, ("a",), -1)),
    ("id True", lambda: StreamControl(M.SUBSCRIBE, ("a",), True)),  # type: ignore[arg-type]
    ("id 1.0", lambda: StreamControl(M.SUBSCRIBE, ("a",), 1.0)),  # type: ignore[arg-type]
    ("id '1'", lambda: StreamControl(M.SUBSCRIBE, ("a",), "1")),  # type: ignore[arg-type]
    ("id None", lambda: StreamControl(M.SUBSCRIBE, ("a",), None)),  # type: ignore[arg-type]
    ("id 2**53-1", lambda: StreamControl(M.SUBSCRIBE, ("a",), 2**53 - 1)),
    ("id 2**53", lambda: StreamControl(M.SUBSCRIBE, ("a",), 2**53)),
    ("id int subclass", lambda: StreamControl(M.SUBSCRIBE, ("a",), type("I", (int,), {})(5))),
    ("LIST with params", lambda: StreamControl(M.LIST_SUBSCRIPTIONS, ("a",), 1)),
    ("LIST ok", lambda: StreamControl(M.LIST_SUBSCRIPTIONS, (), 7)),
    ("tuple subclass params", lambda: StreamControl(M.SUBSCRIBE, type("T", (tuple,), {})(("a@x",)), 1)),
]
for name, make in cases:
    try:
        c = make()
        print(f"  ACCEPT  {name:28} -> {encode_control(c)[:100]!r}")
    except Exception as exc:
        print(f"  refuse  {name:28} {type(exc).__name__}: {str(exc)[:70]}")

print()
print("=== forging a StreamControl around its constructor (send path)")
c = StreamControl(M.SUBSCRIBE, ("a@x",), 1)
forged_params = StreamControl(M.SUBSCRIBE, ("a@x",), 1)
object.__setattr__(forged_params, "params", tuple(f"s{i}" for i in range(500)))
try:
    require_control(forged_params)
    text = encode_control(forged_params)
    print(f"  FORGED params (500 names) accepted by require_control; encoded {len(text)} bytes")
except Exception as exc:
    print("  forged params refused:", type(exc).__name__)
forged_method = StreamControl(M.SUBSCRIBE, ("a@x",), 1)
object.__setattr__(forged_method, "method", SimpleNamespace(value="order.place"))
try:
    require_control(forged_method)
    print("  FORGED method passed require_control; encode ->", encode_control(forged_method))
except Exception as exc:
    print("  forged method refused:", type(exc).__name__, exc)


class EvilControl(StreamControl):
    def __post_init__(self) -> None:  # skips the validation
        return None


try:
    evil = EvilControl(SimpleNamespace(value="order.place"), ('x" y',), 1)  # type: ignore[arg-type]
    require_control(evil)
    print("  SUBCLASS EvilControl passed require_control; encode ->", encode_control(evil))
except Exception as exc:
    print("  subclass EvilControl refused:", type(exc).__name__, exc)

print()
print("=== encode_control exact bytes")
print("  ", encode_control(StreamControl(M.SUBSCRIBE, ("币安人生usdt@bookTicker", "btcusdt@depth@100ms"), 12)))
print("  ", encode_control(StreamControl(M.LIST_SUBSCRIPTIONS, (), 3)))
print("  ", repr(json.loads(encode_control(StreamControl(M.UNSUBSCRIBE, ("a@x",), 9)))))

print()
print("=== rate limiter boundaries")
for rate in [0, -1, 1, 4, 10, 11, True, 2.0, None]:
    try:
        ControlRateLimiter(ManualClock(0), rate)  # type: ignore[arg-type]
        print(f"  rate {rate!r}: accepted")
    except Exception as exc:
        print(f"  rate {rate!r}: refused ({type(exc).__name__})")
clock = ManualClock(0, start_monotonic_ns=10 * NS_PER_S)
lim = ControlRateLimiter(clock, 4)
seq = [lim.try_acquire() for _ in range(6)]
print("  first 6 at t0:", seq)
clock.advance_ns(NS_PER_S - 1)
print("  at t0+1s-1ns:", lim.try_acquire())
clock.advance_ns(1)
print("  at t0+1s (4 grants expire):", [lim.try_acquire() for _ in range(5)])
# staggered
clock2 = ManualClock(0, start_monotonic_ns=10 * NS_PER_S)
lim2 = ControlRateLimiter(clock2, 4)
out = []
for step in range(12):
    out.append(lim2.try_acquire())
    clock2.advance_ns(NS_PER_S // 4 - 1)  # slightly faster than 4/s
print("  staggered at 4.000001/s:", out)
# monotonic going backwards
clock3 = ManualClock(0, start_monotonic_ns=10 * NS_PER_S)
lim3 = ControlRateLimiter(clock3, 4)
for _ in range(4):
    lim3.try_acquire()
try:
    clock3.advance_ns(-5 * NS_PER_S)
    print("  backwards clock: 5th acquire ->", lim3.try_acquire())
except Exception as exc:
    print("  clock cannot go backwards:", type(exc).__name__)
sys.stdout.flush()
