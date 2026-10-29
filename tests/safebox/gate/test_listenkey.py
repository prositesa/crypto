"""sbox's own Binance listenKey against FakeBinance over TLS: create, keepalive, no DELETE (SI5)."""

import copy
import pickle
from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from tests.contract.venue.fixtures import SYNTHETIC_API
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
from trader_safebox.gate.weight import WeightBook
from trader_safebox.venues import Kind
from trader_safebox.wire import Venue

FB_UTC_NS = 1_790_000_000_000_000_000
MINUTE_NS = 60_000_000_000


@dataclass
class World:
    venue: DocFakeBinance
    server: HttpsFake
    keys: ListenKeys
    clock: VenueClock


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
    keys = ListenKeys(
        keys=source,
        opener=Connector(context=certs.client(), origins=origins, clock=clock),
        pool=pool,
        weights=WeightBook(),
        clock=clock,
    )
    yield World(venue, server, keys, clock)
    pool.stop()
    server.stop()


@pytest.fixture
def world(certs: Certs) -> Iterator[World]:
    yield from _world(certs, StaticKeys({Venue.BINANCE: binance_key()}))


def test_create_gives_an_opaque_key_from_a_parameter_free_post(world: World) -> None:
    key = world.keys.create("USD_M")
    assert key is not None
    (value,) = world.venue.listenkeys
    assert key.stream_path() == "/ws/" + value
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
            clock=clock,
        )
        assert [keys.create("USD_M") for _ in range(5)] == [None] * 5
        assert len(server.requests()) == 5
    finally:
        pool.stop()
        server.stop()
