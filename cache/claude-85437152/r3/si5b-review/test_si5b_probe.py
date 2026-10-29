"""SI5-b review probes (not for commit): each asserts the CORRECT behaviour; a FAIL shows a defect."""

import ssl
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import FakeClock
from tests.safebox.gate.loopback import (
    LOOPBACK,
    Certs,
    HttpsFake,
    StaticKeys,
    VenueClock,
    binance_key,
    binance_model,
    fake_binance,
    json_answer,
    make_certs,
)
from tests.safebox.gate.test_senders import FAPI, opener_for, wait_until, write
from trader_safebox.gate.http import Connector, rehearsal_origins
from trader_safebox.gate.listenkey import ListenKeys
from trader_safebox.gate.relay import Relay
from trader_safebox.gate.senders import PoolStoppedError, Nonces, SenderPool, SpareKind, Spares, read_pool, sign_request
from trader_safebox.gate.server import Delivered
from trader_safebox.gate.websock import STREAMS, PrivateSession, SessionError
from trader_safebox.gate.weight import WeightBook
from trader_safebox.guard.rules import Lane
from trader_safebox.wire import Venue

FB_UTC_NS = 1_790_000_000_000_000_000


@pytest.fixture(scope="module")
def certs(tmp_path_factory: pytest.TempPathFactory) -> Certs:
    return make_certs(tmp_path_factory.mktemp("si5b-probe"))


@pytest.fixture
def plain(certs: Certs) -> Iterator[HttpsFake]:
    server = HttpsFake(certs, lambda _seen: json_answer({}))
    yield server
    server.stop()


def test_probe_a_maintainer_pass_never_closes_a_spare_a_write_took(
    certs: Certs, plain: HttpsFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    plain.delay_s = 0.5
    spares = Spares(
        opener_for(certs, {FAPI: plain.port}), hosts=[(Venue.BINANCE, FAPI)], clock=FakeClock()
    )
    spares.start(maintain=False)
    signed = sign_request(
        Venue.BINANCE, write(Venue.BINANCE, FAPI), binance_key(), basis_ms=1, nonces=Nonces()
    )
    outcome: dict[str, object] = {}
    original = Spares._usable

    def racing(self: Spares, connection: object) -> bool:
        if "fired" not in outcome:
            outcome["fired"] = True
            taken = self.take(FAPI, protect=False)  # a write takes the spare mid-pass
            assert taken is not None
            with taken._lock:
                taken._carried = True  # exchange()'s first step; its bytes are not written yet
            outcome["taken"] = taken
        return original(self, connection)  # type: ignore[arg-type]

    try:
        assert wait_until(lambda: all(spares.ready(FAPI, kind) for kind in SpareKind))
        monkeypatch.setattr(Spares, "_usable", racing)
        spares.refresh()  # one maintainer pass
        taken = outcome["taken"]
        result = taken._exchange(signed, timeout_s=5, body_cap=65_536)  # the write goes on
        assert isinstance(result, Delivered), result
    finally:
        spares.stop()


def test_probe_a_private_session_refuses_a_context_without_certificate_checks(
    certs: Certs,
) -> None:
    unverified = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    unverified.check_hostname = False
    unverified.verify_mode = ssl.CERT_NONE
    spec = next(spec for spec in STREAMS if spec.venue is Venue.BYBIT)
    with pytest.raises((SessionError, ValueError)):
        PrivateSession(
            spec,
            keys=StaticKeys({}),
            relay=Relay(),
            context=unverified,
            origins=rehearsal_origins({}),
            stamp_ms=lambda: 0,
            clock=FakeClock(),
        )


def test_probe_a_protect_write_is_not_queued_behind_three_held_entries_on_its_host() -> None:
    pool = SenderPool("probe", threads=12, per_host=3, reserved=2)
    release = threading.Event()
    started: list[str] = []
    try:
        def quiet(protect: bool, work: object) -> None:
            try:
                pool.run("A", protect=protect, work=work)  # type: ignore[arg-type]
            except PoolStoppedError:
                return

        for index in range(3):
            threading.Thread(
                target=quiet,
                args=(False, lambda i=index: (started.append(f"e{i}"), release.wait(10))),
                daemon=True,
            ).start()
        assert wait_until(lambda: pool.in_flight("A") == 3)
        threading.Thread(
            target=quiet, args=(True, lambda: started.append("protect")), daemon=True
        ).start()
        assert wait_until(lambda: "protect" in started, timeout_s=1.0), started
    finally:
        release.set()
        pool.stop()


def test_probe_listen_key_requests_honour_a_binance_429_hold(certs: Certs) -> None:
    clock = VenueClock(utc_ns=FB_UTC_NS)
    venue = fake_binance(clock)
    server = HttpsFake(certs, binance_model(venue))
    weights = WeightBook()
    now_ms = clock.monotonic_ns() // 1_000_000
    weights.note_response(Venue.BINANCE, status=429, headers={}, now_ms=now_ms)
    pool = read_pool()
    try:
        keys = ListenKeys(
            keys=StaticKeys({Venue.BINANCE: binance_key()}),
            opener=Connector(
                context=certs.client(),
                origins=rehearsal_origins({FAPI: (LOOPBACK, server.port)}),
                clock=clock,
            ),
            pool=pool,
            weights=weights,
            clock=clock,
        )
        keys.create("USD_M")
        assert server.requests() == [], "a listenKey POST left during the after-429 hold"
    finally:
        pool.stop()
        server.stop()


def test_probe_a_418_answer_to_a_listen_key_request_reaches_the_weight_book(certs: Certs) -> None:
    server = HttpsFake(certs, lambda _seen: json_answer({"code": -1003}, status=418))
    clock = VenueClock(utc_ns=FB_UTC_NS)
    weights = WeightBook()
    pool = read_pool()
    try:
        keys = ListenKeys(
            keys=StaticKeys({Venue.BINANCE: binance_key()}),
            opener=Connector(
                context=certs.client(),
                origins=rehearsal_origins({FAPI: (LOOPBACK, server.port)}),
                clock=clock,
            ),
            pool=pool,
            weights=weights,
            clock=clock,
        )
        assert keys.create("USD_M") is None
        now_ms = clock.monotonic_ns() // 1_000_000
        code, _ = weights.check(Venue.BINANCE, Lane.CORE, 1, now_ms=now_ms, open_entry_cancel=False)
        assert code is not None, "a 418 on a listenKey request set no G18 hold"
    finally:
        pool.stop()
        server.stop()
