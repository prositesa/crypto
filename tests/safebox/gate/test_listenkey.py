"""sbox's own Binance listenKey against FakeBinance over TLS: create, keepalive, no DELETE (SI5).

Its requests are G18 GUARD-lane requests on the Binance pool: costed, never sent during the
after-429 hold, and their 429 or 418 answers set that hold and raise HOLD_429 / BANNED_418.
"""

import copy
import pickle
from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from tests.contract.venue.faults import Fault, FaultKind
from tests.contract.venue.fixtures import SYNTHETIC_API
from tests.safebox.gate.fakes import Events
from tests.safebox.gate.loopback import (
    LOOPBACK,
    Certs,
    DocFakeBinance,
    HttpsFake,
    Seen,
    StaticKeys,
    VenueClock,
    binance_key,
    binance_model,
    fake_binance,
    make_certs,
)
from trader_safebox import venues
from trader_safebox.gate.http import Connector, rehearsal_origins
from trader_safebox.gate.listenkey import LISTEN_METHODS, ListenKey, ListenKeys
from trader_safebox.gate.senders import read_pool
from trader_safebox.gate.websock import STREAMS
from trader_safebox.gate.weight import WeightBook, WeightEvent
from trader_safebox.guard.rules import GUARD_LANE_MAX
from trader_safebox.venues import Kind, Minter
from trader_safebox.wire import Venue

FB_UTC_NS = 1_790_000_000_000_000_000
MINUTE_NS = 60_000_000_000
MS_NS = 1_000_000


@dataclass
class World:
    venue: DocFakeBinance
    server: HttpsFake
    keys: ListenKeys
    clock: VenueClock
    weights: WeightBook
    events: Events

    def now_ms(self) -> int:
        return self.clock.monotonic_ns() // MS_NS

    def guard_room(self) -> int:
        return self.weights.guard_room(Venue.BINANCE, now_ms=self.now_ms())


@pytest.fixture(scope="module")
def certs(tmp_path_factory: pytest.TempPathFactory) -> Certs:
    return make_certs(tmp_path_factory.mktemp("si5-certs"))


def _world(certs: Certs, source: StaticKeys) -> Iterator[World]:
    clock = VenueClock(utc_ns=FB_UTC_NS)
    venue = fake_binance(clock)
    server = HttpsFake(certs, binance_model(venue))
    origins = rehearsal_origins(
        dict.fromkeys(("fapi.binance.com", "dapi.binance.com"), (LOOPBACK, server.port))
    )
    pool = read_pool()
    weights = WeightBook()
    events = Events()
    keys = ListenKeys(
        keys=source,
        opener=Connector(context=certs.client(), origins=origins, clock=clock),
        pool=pool,
        weights=weights,
        events=events,
        clock=clock,
    )
    yield World(venue, server, keys, clock, weights, events)
    pool.stop()
    server.stop()


PATHS = {stream.segment: stream.path for stream in STREAMS if stream.venue is Venue.BINANCE}


@pytest.fixture
def world(certs: Certs) -> Iterator[World]:
    yield from _world(certs, StaticKeys({Venue.BINANCE: binance_key()}))


def test_create_gives_an_opaque_key_from_a_parameter_free_post(world: World) -> None:
    key = world.keys.create("USD_M")
    assert key is not None
    (value,) = world.venue.listenkeys
    assert key.stream_path(PATHS["USD_M"]) == "/private/ws/" + value  # USD-M (E9 DOC)
    for text in (repr(key), str(key), f"{key}", f"{key!r}"):
        assert value not in text
    with pytest.raises(TypeError):
        copy.copy(key)
    with pytest.raises(TypeError):
        pickle.dumps(key)
    (seen,) = world.server.requests()
    assert (seen.method, seen.path, seen.query, seen.body) == (
        "POST",
        "/fapi/v1/listenKey",
        "",
        b"",
    )
    assert seen.header("X-MBX-APIKEY") == SYNTHETIC_API
    assert seen.header("Authorization") is None


def test_keepalive_is_a_parameter_free_put_that_extends_the_key(world: World) -> None:
    key = world.keys.create("USD_M")
    assert key is not None
    world.clock.advance(50 * MINUTE_NS)
    assert world.keys.keepalive(key)
    world.clock.advance(50 * MINUTE_NS)
    assert world.keys.keepalive(key)  # 100 minutes after creation: it was extended
    seen = world.server.requests()
    assert [row.method for row in seen] == ["POST", "PUT", "PUT"]
    assert all((row.query, row.body) == ("", b"") for row in seen)


def test_a_lapsed_key_is_reported_gone(world: World) -> None:
    key = world.keys.create("USD_M")
    assert key is not None
    world.clock.advance(61 * MINUTE_NS)
    assert not world.keys.keepalive(key)


def test_coin_m_uses_its_own_dapi_row(world: World) -> None:
    key = world.keys.create("COIN_M")
    assert key is not None
    assert key.segment == "COIN_M"
    assert [row.path for row in world.server.requests()] == ["/dapi/v1/listenKey"]
    (value,) = world.venue.listenkeys
    assert key.stream_path(PATHS["COIN_M"]) == "/ws/" + value  # COIN-M: no /private route documented


def test_each_segment_has_its_documented_user_stream_path() -> None:
    """p5 PLAN E9 (DOC): USD-M /private/ws/<listenKey>; COIN-M /ws/<listenKey>."""
    spec = {stream.segment: stream for stream in STREAMS if stream.venue is Venue.BINANCE}
    assert (spec["USD_M"].host, spec["USD_M"].path) == ("fstream.binance.com", "/private/ws/")
    assert (spec["COIN_M"].host, spec["COIN_M"].path) == ("dstream.binance.com", "/ws/")
    assert ListenKey("USD_M", "k1").stream_path(PATHS["USD_M"]) == "/private/ws/k1"
    assert ListenKey("COIN_M", "k2").stream_path(PATHS["COIN_M"]) == "/ws/k2"
    for bad in ("ws", "/ws", "", "private/ws/"):
        with pytest.raises(ValueError, match="prefix"):
            ListenKey("USD_M", "k1").stream_path(bad)


def test_no_delete_is_sent_built_or_offered(world: World) -> None:
    key = world.keys.create("USD_M")
    assert key is not None
    world.keys.keepalive(key)
    assert {row.method for row in world.server.requests()} <= LISTEN_METHODS
    assert "DELETE" not in LISTEN_METHODS
    assert not [name for name in dir(ListenKeys) if "delete" in name.lower()]
    rows = venues.table(Venue.BINANCE).rows.values()
    listen = [row for row in rows if row.path.endswith("/listenKey")]
    assert len(listen) == 4
    assert all(row.kind is Kind.WRITE and row.method in LISTEN_METHODS for row in listen)
    for path in ("/fapi/v1/listenKey", "/dapi/v1/listenKey"):
        assert not venues.read_allowed(Venue.BINANCE, "DELETE", path)


def test_an_unknown_segment_or_a_missing_key_sends_nothing(certs: Certs) -> None:
    for world in _world(certs, StaticKeys({})):
        assert world.keys.create("USD_M") is None
        assert world.keys.create("BYBIT_LINEAR") is None
        assert not world.keys.keepalive("USD_M")  # type: ignore[arg-type]  # not a ListenKey
        assert world.server.requests() == []
        assert world.server.connections == 0


def test_a_key_is_refused_unless_it_is_a_plain_token() -> None:
    for value in ("", "a b", "a/b", "x" * 129, "é"):
        with pytest.raises(ValueError, match="listenKey refused"):
            ListenKey("USD_M", value)
    with pytest.raises(ValueError, match="listenKey refused"):
        ListenKey("BYBIT_LINEAR", "abc")


def test_an_answer_that_is_not_exactly_one_plain_key_gives_no_key(certs: Certs) -> None:
    bodies = iter(
        [
            (200, b'{"listenKey":"a b"}'),
            (200, b"not json"),
            (200, b'{"listenKey":"abc","extra":1}'),
            (200, b'["abc"]'),
            (400, b'{"listenKey":"abc"}'),
        ]
    )

    def model(_seen: Seen) -> tuple[int, list[tuple[str, str]], bytes]:
        status, body = next(bodies)
        return status, [], body

    server = HttpsFake(certs, model)
    pool = read_pool()
    clock = VenueClock(utc_ns=FB_UTC_NS)
    try:
        keys = ListenKeys(
            keys=StaticKeys({Venue.BINANCE: binance_key()}),
            opener=Connector(
                context=certs.client(),
                origins=rehearsal_origins({"fapi.binance.com": (LOOPBACK, server.port)}),
                clock=clock,
            ),
            pool=pool,
            weights=WeightBook(),
            events=Events(),
            clock=clock,
        )
        assert [keys.create("USD_M") for _ in range(5)] == [None] * 5
        assert len(server.requests()) == 5
    finally:
        pool.stop()
        server.stop()


# --- G18 ------------------------------------------------------------------------------------------


def _row_weight(row: str) -> int:
    return venues.build(Venue.BINANCE, "USD_M", row, {}, minter=Minter.GUARD).weight


def test_each_request_is_costed_in_the_guard_lane(world: World) -> None:
    new, keep = _row_weight("BN-UM-LISTEN-KEY-NEW"), _row_weight("BN-UM-LISTEN-KEY-KEEP")
    assert new >= 1
    assert keep >= 1
    assert world.guard_room() == GUARD_LANE_MAX
    key = world.keys.create("USD_M")
    assert key is not None
    assert world.guard_room() == GUARD_LANE_MAX - new
    assert world.keys.keepalive(key)
    assert world.guard_room() == GUARD_LANE_MAX - new - keep
    assert world.events.rows == []


def test_no_request_leaves_during_the_after_429_hold(world: World) -> None:
    key = world.keys.create("USD_M")
    assert key is not None
    events = world.weights.note_response(
        Venue.BINANCE, status=429, headers={}, now_ms=world.now_ms()
    )
    assert events == (WeightEvent.HOLD_429,)
    room = world.guard_room()
    assert world.keys.held_ms() == 60_000
    assert world.keys.create("USD_M") is None
    assert world.keys.create("COIN_M") is None  # fapi and dapi are one pool
    assert not world.keys.keepalive(key)
    assert [row.method for row in world.server.requests()] == ["POST"]
    assert world.server.connections == 1
    assert world.guard_room() == room  # a request held back costs nothing
    world.clock.advance(60_000 * MS_NS)
    assert world.keys.held_ms() == 0
    assert world.keys.keepalive(key)
    assert [row.method for row in world.server.requests()] == ["POST", "PUT"]


@pytest.mark.parametrize(
    ("kind", "raised"),
    [
        (FaultKind.RATE_429, ["HOLD_429"]),
        (FaultKind.BAN_418, ["HOLD_429", "BANNED_418"]),
    ],
)
def test_a_429_or_418_answer_sets_the_hold_and_raises_its_event(
    world: World, kind: FaultKind, raised: list[str]
) -> None:
    world.venue.faults.append(Fault(kind, path="/fapi/v1/listenKey", method="POST"))
    assert world.keys.create("USD_M") is None
    assert world.events.kinds() == raised
    assert all(fields == {"venue": "BINANCE"} for _, fields in world.events.rows)
    assert world.keys.held_ms() == 60_000  # no Retry-After: the default 60 s
    assert world.keys.create("USD_M") is None
    assert world.keys.create("COIN_M") is None
    assert len(world.server.requests()) == 1  # nothing else left during the hold


def test_a_429_answer_to_a_keepalive_sets_the_hold_and_keeps_the_key(world: World) -> None:
    key = world.keys.create("USD_M")
    assert key is not None
    world.venue.faults.append(Fault(FaultKind.RATE_429, path="/fapi/v1/listenKey", method="PUT"))
    assert not world.keys.keepalive(key)
    assert world.events.kinds() == ["HOLD_429"]
    assert world.keys.held_ms() > 0  # a hold, not a lapsed key: the session waits it out
    world.clock.advance(60_000 * MS_NS)
    assert world.keys.keepalive(key)
