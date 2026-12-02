"""SI5 senders on loopback: FakeBinance and the minimal Bybit/OKX fakes over real TLS.

What is shown: gate.write signs with the SI4 key and sends once on a single-use connection; a
refusal sends zero bytes; a fault is never retried; the PROTECT spare is never taken by an entry
and is replaced at once; writes to different hosts and signed reads never wait for each other.
"""

import base64
import json
import threading
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast
from urllib.parse import parse_qsl

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.safebox import guard_support as gs
from tests.safebox.allowlist_samples import SAMPLES
from tests.safebox.gate.fakes import (
    BOOT_A,
    Events,
    FakeClock,
    known_clocks,
    limit_entry,
    own_id,
    write_request,
)
from tests.safebox.gate.loopback import (
    CLOCK,
    LOOPBACK,
    Certs,
    HttpsFake,
    Seen,
    StaticKeys,
    VenueBook,
    VenueClock,
    binance_key,
    binance_model,
    bybit_key,
    bybit_model,
    fake_binance,
    json_answer,
    kraken_key,
    make_certs,
    okx_key,
    okx_model,
)
from tests.safebox.guard.fakes import FakeVenue
from tests.safebox.guard.test_lost_primary_cold_production import NativeReads
from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox import sbx, venues, wire
from trader_safebox.gate.http import Connection, Connector, rehearsal_origins
from trader_safebox.gate.journal import Journal, StatusKind, WriteKey
from trader_safebox.gate.senders import (
    WRITE_HOSTS,
    GateDispatcher,
    Nonces,
    PoolStoppedError,
    SenderPool,
    SignedReader,
    SpareKind,
    Spares,
    VaultKeys,
    read_pool,
    sign_request,
    write_pool,
)
from trader_safebox.gate.server import (
    Delivered,
    GateWrite,
    NoView,
    RiskIncreasingRefused,
    Undelivered,
)
from trader_safebox.gate.weight import RateBook, WeightBook
from trader_safebox.guard.shell import (
    GUARD_READS,
    GuardProtectSteps,
    ShellParts,
    SignedGuardReader,
    _BoundProtectPermit,
    compose_guard,
)
from trader_safebox.guard.view import ReadKind, parse_kraken_maker_protected
from trader_safebox.ledger import Ledger
from trader_safebox.sign import SigningRefusedError
from trader_safebox.vault.keys import KeyAlgorithm, KeyManager, SigningKey
from trader_safebox.venues import CanonicalRequest, Kind
from trader_safebox.wire import CeilingKey, FaultPhase, GateOutcomeKind, NotReadyReason, Venue

if TYPE_CHECKING:
    from trader_safebox.guard.backstops import SqliteStars

__all__ = ("world",)

FB_UTC_NS = 1_790_000_000_000_000_000
FAPI = "fapi.binance.com"
FORM = (("Content-Type", "application/x-www-form-urlencoded"),)
JSON = (("Content-Type", "application/json"),)


def wait_until(check: Callable[[], bool], timeout_s: float = 5.0) -> bool:
    deadline = CLOCK.monotonic_ns() + int(timeout_s * 1e9)
    pause = threading.Event()
    while not check():
        if CLOCK.monotonic_ns() > deadline:
            return False
        pause.wait(0.005)
    return True


def pause(seconds: float) -> None:
    threading.Event().wait(seconds)


@pytest.fixture(scope="module")
def certs(tmp_path_factory: pytest.TempPathFactory) -> Certs:
    return make_certs(tmp_path_factory.mktemp("si5-certs"))


@pytest.fixture
def plain(certs: Certs) -> Iterator[HttpsFake]:
    server = HttpsFake(certs, lambda _seen: json_answer({}))
    yield server
    server.stop()


def opener_for(certs: Certs, ports: dict[str, int], clock: FakeClock | None = None) -> Connector:
    origins = rehearsal_origins({host: (LOOPBACK, port) for host, port in ports.items()})
    return Connector(context=certs.client(), origins=origins, clock=clock or FakeClock())


def all_hosts(port: int) -> dict[str, int]:
    return {host: port for _, host in WRITE_HOSTS}


def keys() -> StaticKeys:
    return StaticKeys(
        {
            Venue.BINANCE: binance_key(),
            Venue.BYBIT: bybit_key(),
            Venue.OKX: okx_key(),
            Venue.KRAKEN: kraken_key(),
        }
    )


def write(venue: Venue, host: str) -> CanonicalRequest:
    """A synthetic WRITE of each venue's form (only the sender is under test here)."""
    path, body, headers = {
        Venue.BINANCE: ("/fapi/v1/order", b"symbol=BTCUSDT", FORM),
        Venue.BYBIT: ("/v5/order/create", b'{"symbol":"BTCUSDT"}', JSON),
        Venue.OKX: ("/api/v5/trade/order", b'{"instId":"BTC-USDT-SWAP"}', JSON),
        Venue.KRAKEN: ("/derivatives/api/v3/sendorder", b"symbol=PF_XBTUSD", FORM),
    }[venue]
    return CanonicalRequest("POST", host, path, "", body, headers, None, "UNIT", Kind.WRITE, "U", 1)


class Delayed:
    """An opener that adds a handshake delay (the injected round trips of the SI5 test)."""

    def __init__(self, inner: Connector, delay_s: float) -> None:
        self.inner = inner
        self.delay_s = delay_s
        self.opens = 0
        self.gate = threading.Event()
        self.gate.set()
        self._lock = threading.Lock()

    def open(self, venue: Venue, host: str) -> Connection:
        with self._lock:
            self.opens += 1
        self.gate.wait(10)
        pause(self.delay_s)
        return self.inner.open(venue, host)


def gate_with(directory: Path, clock: FakeClock, dispatcher: GateDispatcher) -> GateWrite:
    directory.mkdir(parents=True, exist_ok=True)
    return GateWrite(
        journal=Journal(directory, boot_id=BOOT_A, clock=clock),
        clocks=known_clocks(clock, offset_ms=0),
        weights=WeightBook(),
        rates=RateBook(),
        guard=RiskIncreasingRefused(),
        dispatcher=dispatcher,
        view=NoView(),
        events=Events(),
        clock=clock,
    )


def timed(action: Callable[[], object]) -> tuple[object, float]:
    started = CLOCK.monotonic_ns()
    result = action()
    return result, (CLOCK.monotonic_ns() - started) / 1e9


@pytest.mark.parametrize("invalidate", ["policy", "cancel"])
def test_sender_worker_consumes_one_shot_permit_after_queue(
    certs: Certs, plain: HttpsFake, monkeypatch: pytest.MonkeyPatch, invalidate: str
) -> None:
    """A changed queued intent never reaches the real signer or opens a connection."""
    from trader_safebox.gate import senders  # noqa: PLC0415 -- spy on the actual worker boundary

    pool = SenderPool("permit", threads=1, per_host=1, reserved=0)
    opener = Delayed(opener_for(certs, {FAPI: plain.port}), 0)
    dispatcher = GateDispatcher(keys=keys(), opener=opener, spares=None, pool=pool, nonces=Nonces())
    request = write(Venue.BINANCE, FAPI)
    key = WriteKey(Venue.BINANCE.value, request.segment, "BTCUSDT", own_id("gps", 20))
    unchanged = {"value": True}
    permit = _BoundProtectPermit(key, request, lambda: unchanged["value"])
    sign_calls: list[bool] = []
    original_sign = senders.sign_request

    def counted_sign(*args: object, **kwargs: object) -> object:
        sign_calls.append(True)
        return original_sign(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(senders, "sign_request", counted_sign)
    entered, release = threading.Event(), threading.Event()

    def held_work() -> bool:
        entered.set()
        return release.wait(10)

    first = threading.Thread(target=lambda: pool.run(FAPI, protect=True, work=held_work))
    results: list[object] = []
    queued = threading.Thread(
        target=lambda: results.append(
            dispatcher.send_protected(
                Venue.BINANCE, request, sign_basis_ms=FB_UTC_NS // 1_000_000, permit=permit
            )
        )
    )
    try:
        first.start()
        assert entered.wait(5)
        queued.start()

        def waiting() -> bool:
            with pool._cond:
                return bool(pool._protect)

        assert wait_until(waiting)
        if invalidate == "policy":
            unchanged["value"] = False
        else:
            pool.stop()
        release.set()
        queued.join(10)
        first.join(10)
        assert not queued.is_alive()
        assert not first.is_alive()
        assert results == [Undelivered(FaultPhase.CONNECT)]
        assert not sign_calls
        assert opener.opens == 0
        assert not plain.requests()
        assert not permit.consume(Venue.BINANCE, request)
    finally:
        release.set()
        pool.stop()
        first.join(10)
        if queued.ident is not None:
            queued.join(10)


def test_sender_worker_uses_an_unchanged_permit_only_once(certs: Certs, plain: HttpsFake) -> None:
    pool = write_pool()
    try:
        dispatcher = GateDispatcher(
            keys=keys(),
            opener=opener_for(certs, {FAPI: plain.port}),
            spares=None,
            pool=pool,
            nonces=Nonces(),
        )
        request = write(Venue.BINANCE, FAPI)
        key = WriteKey(Venue.BINANCE.value, request.segment, "BTCUSDT", own_id("gps", 21))
        permit = _BoundProtectPermit(key, request, lambda: True)
        first = dispatcher.send_protected(
            Venue.BINANCE, request, sign_basis_ms=FB_UTC_NS // 1_000_000, permit=permit
        )
        second = dispatcher.send_protected(
            Venue.BINANCE, request, sign_basis_ms=FB_UTC_NS // 1_000_000, permit=permit
        )
        assert isinstance(first, Delivered)
        assert second == Undelivered(FaultPhase.CONNECT)
        assert len(plain.requests()) == 1
    finally:
        pool.stop()


def test_sender_worker_refuses_a_request_different_from_its_bound_intent(
    certs: Certs, plain: HttpsFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trader_safebox.gate import senders  # noqa: PLC0415 -- verify the real signing boundary

    pool = write_pool()
    calls: list[bool] = []
    original = senders.sign_request

    def counted(*args: object, **kwargs: object) -> object:
        calls.append(True)
        return original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(senders, "sign_request", counted)
    try:
        dispatcher = GateDispatcher(
            keys=keys(),
            opener=opener_for(certs, {FAPI: plain.port}),
            spares=None,
            pool=pool,
            nonces=Nonces(),
        )
        request = write(Venue.BINANCE, FAPI)
        key = WriteKey(Venue.BINANCE.value, request.segment, "BTCUSDT", own_id("gps", 22))
        permit = _BoundProtectPermit(key, request, lambda: True)
        different = replace(request, body=b"symbol=ETHUSDT")
        assert dispatcher.send_protected(
            Venue.BINANCE, different, sign_basis_ms=FB_UTC_NS // 1_000_000, permit=permit
        ) == Undelivered(FaultPhase.CONNECT)
        assert dispatcher.send_protected(
            Venue.BINANCE, request, sign_basis_ms=FB_UTC_NS // 1_000_000, permit=permit
        ) == Undelivered(FaultPhase.CONNECT)
        assert not calls
        assert not plain.requests()
    finally:
        pool.stop()


def test_guard_policy_change_in_actual_worker_queue_retires_original_intent(  # noqa: PLR0915 -- Keep the measured lifecycle in one operation
    tmp_path: Path, certs: Certs, plain: HttpsFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real GuardShell, journal, dispatcher and TLS sender see a changed queued policy."""
    from decimal import Decimal  # noqa: PLC0415 -- keep this fixture's amounts exact

    from trader_safebox.gate import senders  # noqa: PLC0415 -- spy on production signing

    pool = SenderPool("guard-permit", threads=1, per_host=1, reserved=0)
    clock = FakeClock()
    journal_dir = tmp_path / "journal"
    journal_dir.mkdir()
    journal = Journal(journal_dir, boot_id=BOOT_A, clock=clock)
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    account = FakeVenue(venue=Venue.BINANCE, balance=Decimal(200))
    account.open(gs.SYMBOL, "0.5", "100", leverage=10, liq="90")
    opener = Delayed(opener_for(certs, {FAPI: plain.port}), 0)
    dispatcher = GateDispatcher(keys=keys(), opener=opener, spares=None, pool=pool, nonces=Nonces())
    weights = WeightBook()
    config = replace(sbx.production_guard_config(gs.ceilings()), stars_path=tmp_path / "stars.db")
    shell = compose_guard(
        config,
        ShellParts(
            journal=journal,
            dispatcher=dispatcher,
            reader=NativeReads(account),  # type: ignore[arg-type]
            clocks=known_clocks(clock),
            weights=weights,
            events=Events(),
            clock=clock,
            streams={},
            economic_ledger=ledger,
        ),
    )
    sign_calls: list[bool] = []
    original_sign = senders.sign_request

    def counted(*args: object, **kwargs: object) -> object:
        sign_calls.append(True)
        return original_sign(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(senders, "sign_request", counted)
    entered, release = threading.Event(), threading.Event()

    def held_work() -> bool:
        entered.set()
        return release.wait(10)

    blocker = threading.Thread(target=lambda: pool.run(FAPI, protect=True, work=held_work))
    run: threading.Thread | None = None
    try:
        assert GuardProtectSteps(shell).restore(Venue.BINANCE).value == "RESTORED"
        shell.sync(shell.now_ns())
        read = shell.b1.listen_after_protect((Venue.BINANCE, gs.SYMBOL))
        blocker.start()
        assert entered.wait(5)
        run = threading.Thread(target=lambda: shell.protect_now(read, shell.now_ns()))
        run.start()

        def waiting() -> bool:
            with pool._cond:
                return bool(pool._protect)

        assert wait_until(waiting)
        with shell.runtime.locked():
            old = shell.runtime.ceilings
            values = dict(old.values)
            values[CeilingKey.RISK_PER_TRADE] = Decimal("0.00001")
            shell.runtime.ceilings = replace(old, values=values)
        release.set()
        run.join(10)
        blocker.join(10)
        assert not run.is_alive()
        assert not blocker.is_alive()
        assert not sign_calls
        assert opener.opens == 0
        assert not plain.requests()
        ((_action, client_id),) = shell.writer.sent  # type: ignore[attr-defined]
        assert journal.status(client_id, BOOT_A).kind is StatusKind.NEVER_SENT
        assert not journal.unresolved()
        assert abs(account.positions[gs.SYMBOL].qty) == Decimal("0.5")
    finally:
        release.set()
        pool.stop()
        if run is not None:
            run.join(10)
        if blocker.ident is not None:
            blocker.join(10)
        cast("SqliteStars", shell.b1.stars()).close()
        journal.close()
        ledger.close()


# --- gate.write against FakeBinance --------------------------------------------------------------


def binance_close(client_id: str) -> wire.WriteRequest:
    return write_request(
        "BN-UM-ORDER-NEW",
        {
            "symbol": "BTCUSDT",
            "side": "SELL",
            "type": "MARKET",
            "quantity": "0.001",
            "reduceOnly": "true",
            "newClientOrderId": client_id,
            "selfTradePreventionMode": "EXPIRE_MAKER",
        },
        client_id=client_id,
    )


def test_a_reduce_only_close_is_signed_and_sent_once_to_fake_binance(
    tmp_path: Path, certs: Certs
) -> None:
    clock = VenueClock(utc_ns=FB_UTC_NS)
    venue = fake_binance(clock)
    venue.seed_position("fapi", "BTCUSDT", "0.002", entry_price="60000")
    server = HttpsFake(certs, binance_model(venue))
    pool = write_pool()
    try:
        dispatcher = GateDispatcher(
            keys=keys(),
            opener=opener_for(certs, {FAPI: server.port}, clock),
            spares=None,
            pool=pool,
            nonces=Nonces(),
        )
        cid = own_id()
        outcome = gate_with(tmp_path / "j", clock, dispatcher).handle(
            binance_close(cid), role="core"
        )
        assert outcome.outcome is GateOutcomeKind.SENT, outcome
        assert outcome.sent is not None
        assert outcome.sent.status == 200, outcome.sent.body
        assert json.loads(outcome.sent.body)["clientOrderId"] == cid
        (seen,) = server.requests()
        assert seen.header("X-MBX-APIKEY") == binance_key().api_key_id
        params = dict(parse_qsl(seen.query + "&" + seen.body.decode()))
        assert params["timestamp"] == str(FB_UTC_NS // 1_000_000)
        assert outcome.sent.sign_ts == FB_UTC_NS // 1_000_000
        assert [row.path for row in venue.log] == ["/fapi/v1/order"]
    finally:
        pool.stop()
        server.stop()


def test_a_refused_entry_and_a_missing_key_send_zero_bytes(
    tmp_path: Path, certs: Certs, plain: HttpsFake
) -> None:
    clock = FakeClock(utc_ns=FB_UTC_NS)
    pool = write_pool()
    try:
        opener = opener_for(certs, {FAPI: plain.port}, clock)
        dispatcher = GateDispatcher(
            keys=keys(), opener=opener, spares=None, pool=pool, nonces=Nonces()
        )
        refused = gate_with(tmp_path / "a", clock, dispatcher).handle(limit_entry(), role="core")
        assert refused.outcome is GateOutcomeKind.REFUSED
        keyless = GateDispatcher(
            keys=StaticKeys({}), opener=opener, spares=None, pool=pool, nonces=Nonces()
        )
        missing = gate_with(tmp_path / "b", clock, keyless).handle(
            binance_close(own_id()), role="core"
        )
        assert missing.not_ready is NotReadyReason.KEY_MISSING
        assert keyless.send(
            Venue.BINANCE, write(Venue.BINANCE, FAPI), sign_basis_ms=1, protect=True
        ) == Undelivered(FaultPhase.CONNECT)
        assert plain.requests() == []
        assert plain.connections == 0
    finally:
        pool.stop()


def test_a_read_fault_is_never_retried(certs: Certs, plain: HttpsFake) -> None:
    plain.no_answer = True
    pool = write_pool()
    try:
        dispatcher = GateDispatcher(
            keys=keys(),
            opener=opener_for(certs, {FAPI: plain.port}),
            spares=None,
            pool=pool,
            nonces=Nonces(),
        )
        result = dispatcher.send(
            Venue.BINANCE, write(Venue.BINANCE, FAPI), sign_basis_ms=1, protect=True
        )
        assert result == Undelivered(FaultPhase.READ)
        assert len(plain.requests()) == 1
        assert plain.connections == 1
    finally:
        pool.stop()


@pytest.mark.parametrize(
    ("venue", "host", "segment", "row", "model", "path"),
    [
        (Venue.BYBIT, "api.bybit.com", "BYBIT_LINEAR", "BY-ORDER-CREATE", bybit_model,
         "/v5/order/create"),
        (Venue.OKX, "www.okx.com", "OKX_SWAP", "OK-ORDER", okx_model, "/api/v5/trade/order"),
    ],
)  # fmt: skip
def test_bybit_and_okx_writes_are_signed_and_accepted_by_the_minimal_fakes(
    certs: Certs,
    venue: Venue,
    host: str,
    segment: str,
    row: str,
    model: Callable[[VenueBook], Callable[[Seen], object]],
    path: str,
) -> None:
    book = VenueBook()
    server = HttpsFake(certs, model(book))  # type: ignore[arg-type]
    pool = write_pool()
    try:
        canonical = venues.build(venue, segment, row, dict(SAMPLES[venue][row]))
        dispatcher = GateDispatcher(
            keys=keys(),
            opener=opener_for(certs, {host: server.port}),
            spares=None,
            pool=pool,
            nonces=Nonces(),
        )
        result = dispatcher.send(venue, canonical, sign_basis_ms=1_790_000_000_000, protect=False)
        assert isinstance(result, Delivered)
        assert result.status == 200
        assert book.refused == 0
        assert [entry[0] for entry in book.accepted] == [path]
    finally:
        pool.stop()
        server.stop()


def test_a_signed_read_never_sends_a_write_row(certs: Certs, plain: HttpsFake) -> None:
    pool = read_pool()
    try:
        reader = SignedReader(
            keys=keys(),
            opener=opener_for(certs, {FAPI: plain.port}),
            pool=pool,
            nonces=Nonces(),
        )
        write_row = venues.build(
            Venue.BINANCE,
            "USD_M",
            "BN-UM-ORDER-NEW",
            dict(SAMPLES[Venue.BINANCE]["BN-UM-ORDER-NEW"]),
        )
        assert reader.read(Venue.BINANCE, write_row, sign_basis_ms=1) == Undelivered(
            FaultPhase.CONNECT
        )
        read_row = venues.build_read(Venue.BINANCE, "USD_M", "/fapi/v3/account", {})
        result = reader.read(Venue.BINANCE, read_row, sign_basis_ms=1)
        assert isinstance(result, Delivered)
        (seen,) = plain.requests()
        assert (seen.method, seen.path) == ("GET", "/fapi/v3/account")
    finally:
        pool.stop()


def catalog_request(venue: Venue) -> CanonicalRequest:
    segment, path, params = {
        Venue.BINANCE: ("USD_M", "/fapi/v1/exchangeInfo", {}),
        Venue.BYBIT: (
            "BYBIT_LINEAR",
            "/v5/market/instruments-info",
            {"category": "linear"},
        ),
        Venue.OKX: ("OKX_SWAP", "/api/v5/public/instruments", {"instType": "SWAP"}),
        Venue.KRAKEN: ("KRAKEN_PF", "/derivatives/api/v3/instruments", {}),
    }[venue]
    return venues.build_read(venue, segment, path, params)


@pytest.mark.parametrize("venue", tuple(Venue))
@pytest.mark.parametrize("extra_byte", [False, True])
def test_internal_catalog_uses_exact_byte_cap_and_ordinary_read_keeps_32k(
    certs: Certs, venue: Venue, extra_byte: bool
) -> None:
    # Recorded Binance catalog size is test DATA here; production has no guessed default.
    measured_bytes = 44_626
    body = b"x" * (measured_bytes + int(extra_byte))
    server = HttpsFake(certs, lambda _seen: (200, [], body))
    pool = read_pool()
    request = catalog_request(venue)
    try:
        reader = SignedReader(
            keys=keys(),
            opener=opener_for(certs, {request.host: server.port}),
            pool=pool,
            nonces=Nonces(),
        )
        result = reader.read_catalog(
            venue, request, sign_basis_ms=FB_UTC_NS // 1_000_000, body_cap_bytes=measured_bytes
        )
        if extra_byte:
            assert result == Undelivered(FaultPhase.READ)
        else:
            assert isinstance(result, Delivered)
            assert result.body == body
        assert reader.read(venue, request, sign_basis_ms=FB_UTC_NS // 1_000_000) == Undelivered(
            FaultPhase.READ
        )
        assert len(server.requests()) == 2
        assert all(seen.path == request.path for seen in server.requests())
    finally:
        pool.stop()
        server.stop()


@pytest.mark.parametrize("cap", [None, False, True, 0, -1])
def test_internal_catalog_unknown_or_invalid_byte_budget_sends_nothing(
    certs: Certs, plain: HttpsFake, cap: int | None
) -> None:
    pool = read_pool()
    try:
        reader = SignedReader(
            keys=keys(),
            opener=opener_for(certs, {FAPI: plain.port}),
            pool=pool,
            nonces=Nonces(),
        )
        assert reader.read_catalog(
            Venue.BINANCE, catalog_request(Venue.BINANCE), sign_basis_ms=1, body_cap_bytes=cap
        ) == Undelivered(FaultPhase.CONNECT)
        assert not plain.requests()
        assert plain.connections == 0
    finally:
        pool.stop()


@pytest.mark.parametrize("extra_byte", [False, True])
def test_kraken_scheduled_instruments_without_economic_cap_keeps_rpc_limit(
    certs: Certs, extra_byte: bool
) -> None:
    instrument = b'{"symbol":"PF_XBTUSD","tradeable":true,"makerProtectionMillis":100}'
    catalog = b'{"result":"success","instruments":[' + instrument + b"]}"
    body = catalog.ljust(32_769, b" ") if extra_byte else catalog
    request = catalog_request(Venue.KRAKEN)
    server = HttpsFake(certs, lambda _seen: (200, [], body))
    pool = read_pool()
    clock = FakeClock()
    try:
        reader = SignedReader(
            keys=keys(),
            opener=opener_for(certs, {request.host: server.port}, clock),
            pool=pool,
            nonces=Nonces(),
        )
        guard = SignedGuardReader(
            reader=reader,
            clocks=known_clocks(clock),
            weights=WeightBook(),
            clock=clock,
            catalog_reader=reader,
        )
        ordinary = GUARD_READS[Venue.KRAKEN][ReadKind.BRACKETS]
        catalog_result = guard.read(Venue.KRAKEN, replace(ordinary, economic_catalog=True))
        result = guard.read(Venue.KRAKEN, ordinary)
        assert len(server.requests()) == 2
        if extra_byte:
            assert catalog_result is None
            assert result is None
        else:
            assert catalog_result is not None
            assert result is not None
            assert catalog_result.body == result.body
            assert parse_kraken_maker_protected(result.body) == frozenset({"PF_XBTUSD"})
    finally:
        pool.stop()
        server.stop()


def test_catalog_capacity_does_not_raise_write_response_bound(certs: Certs) -> None:
    server = HttpsFake(certs, lambda _seen: (200, [], b"x" * 44_626))
    pool = write_pool()
    try:
        dispatcher = GateDispatcher(
            keys=keys(),
            opener=opener_for(certs, {FAPI: server.port}),
            spares=None,
            pool=pool,
            nonces=Nonces(),
        )
        assert dispatcher.send(
            Venue.BINANCE,
            write(Venue.BINANCE, FAPI),
            sign_basis_ms=FB_UTC_NS // 1_000_000,
            protect=False,
        ) == Undelivered(FaultPhase.READ)
        assert len(server.requests()) == 1
    finally:
        pool.stop()
        server.stop()


@pytest.mark.parametrize(
    "changed", ["write", "method", "body", "account", "host", "segment", "venue"]
)
def test_internal_catalog_budget_cannot_widen_another_request_role(
    certs: Certs, plain: HttpsFake, changed: str
) -> None:
    request = catalog_request(Venue.BINANCE)
    venue = Venue.BINANCE
    if changed == "write":
        request = write(Venue.BINANCE, FAPI)
    elif changed == "method":
        request = replace(request, method="POST")
    elif changed == "body":
        request = replace(request, body=b"symbol=BTCUSDT")
    elif changed == "account":
        request = venues.build_read(Venue.BINANCE, "USD_M", "/fapi/v3/account", {})
    elif changed == "host":
        request = replace(request, host="dapi.binance.com")
    elif changed == "segment":
        request = replace(request, segment="COIN_M")
    else:
        venue = Venue.BYBIT
    pool = read_pool()
    try:
        reader = SignedReader(
            keys=keys(),
            opener=opener_for(certs, {FAPI: plain.port}),
            pool=pool,
            nonces=Nonces(),
        )
        assert reader.read_catalog(
            venue, request, sign_basis_ms=1, body_cap_bytes=44_626
        ) == Undelivered(FaultPhase.CONNECT)
        if changed == "write":
            assert reader.read(venue, request, sign_basis_ms=1) == Undelivered(FaultPhase.CONNECT)
        assert not plain.requests()
        assert plain.connections == 0
    finally:
        pool.stop()


# --- the sender pools ----------------------------------------------------------------------------


def test_at_most_three_in_flight_per_host_and_two_threads_kept_for_protect() -> None:
    pool = SenderPool("unit", threads=12, per_host=3, reserved=2)
    release = threading.Event()
    started: list[str] = []
    lock = threading.Lock()

    def job(tag: str) -> Callable[[], str]:
        def work() -> str:
            with lock:
                started.append(tag)
            release.wait(10)
            return tag

        return work

    def submit(host: str, tag: str, *, protect: bool = False) -> threading.Thread:
        options = {"protect": protect, "work": job(tag)}
        thread = threading.Thread(target=pool.run, args=(host,), kwargs=options, daemon=True)
        thread.start()
        return thread

    threads = [submit("A", f"a{index}") for index in range(4)]
    assert wait_until(lambda: pool.in_flight("A") == 3)
    threads += [submit(host, f"{host}{index}") for host in "BC" for index in range(3)]
    threads.append(submit("D", "d0"))
    assert wait_until(lambda: len(started) == 10)
    threads.append(submit("E", "general-11th"))
    pause(0.2)
    assert len(started) == 10  # the general queue may use 10 threads only
    threads.append(submit("E", "protect", protect=True))
    assert wait_until(lambda: "protect" in started)
    assert "general-11th" not in started
    assert "a3" not in started
    release.set()
    for thread in threads:
        thread.join(5)
    assert sorted(started) == sorted(
        [f"a{i}" for i in range(4)]
        + [f"{h}{i}" for h in "BC" for i in range(3)]
        + ["d0", "general-11th", "protect"]
    )
    pool.stop()


def test_a_failing_job_raises_in_its_caller_only() -> None:
    pool = SenderPool("unit", threads=2, per_host=1, reserved=0)

    def boom() -> None:
        raise ValueError("job failed")

    with pytest.raises(ValueError, match="job failed"):
        pool.run("A", protect=False, work=boom)
    assert pool.run("A", protect=False, work=lambda: 7) == 7
    pool.stop()


# --- the spares ----------------------------------------------------------------------------------


def test_a_taken_spare_is_replaced_at_once_before_its_write(certs: Certs, plain: HttpsFake) -> None:
    spares = Spares(
        opener_for(certs, {FAPI: plain.port}), hosts=[(Venue.BINANCE, FAPI)], clock=FakeClock()
    )
    spares.start(maintain=False)
    try:
        assert wait_until(lambda: all(spares.ready(FAPI, kind) for kind in SpareKind))
        taken = spares.take(FAPI, protect=False)
        assert taken is not None
        assert not taken.carried
        assert wait_until(lambda: spares.ready(FAPI, SpareKind.GENERAL))
        assert plain.requests() == []  # the replacement is open while the first is unused
        assert plain.connections == 3
        taken.close()
    finally:
        spares.stop()


def test_an_entry_never_takes_the_protect_spare(certs: Certs, plain: HttpsFake) -> None:
    opener = Delayed(opener_for(certs, {FAPI: plain.port}), 0)
    spares = Spares(opener, hosts=[(Venue.BINANCE, FAPI)], clock=FakeClock())
    spares.start(maintain=False)
    try:
        assert wait_until(lambda: all(spares.ready(FAPI, kind) for kind in SpareKind))
        opener.gate.clear()  # no replacement completes from here on
        general = spares.take(FAPI, protect=False)
        assert general is not None
        assert spares.take(FAPI, protect=False) is None
        assert spares.ready(FAPI, SpareKind.PROTECT)
        protect = spares.take(FAPI, protect=True)
        assert protect is not None
        assert spares.take(FAPI, protect=True) is None
        general.close()
        protect.close()
    finally:
        opener.gate.set()
        spares.stop()


def test_an_aged_spare_is_closed_and_never_used(certs: Certs, plain: HttpsFake) -> None:
    clock = FakeClock()
    spares = Spares(
        opener_for(certs, {FAPI: plain.port}, clock),
        hosts=[(Venue.BINANCE, FAPI)],
        clock=clock,
        max_age_s=30,
    )
    spares.start(maintain=False)
    try:
        assert wait_until(lambda: spares.ready(FAPI, SpareKind.GENERAL))
        clock.advance(31 * 1_000_000_000)
        assert spares.take(FAPI, protect=False) is None
        assert wait_until(lambda: spares.ready(FAPI, SpareKind.GENERAL))
        fresh = spares.take(FAPI, protect=False)
        assert fresh is not None
        assert fresh.opened_ns == clock.monotonic_ns()
        fresh.close()
    finally:
        spares.stop()


def test_the_maintainer_replaces_aged_spares_without_a_write(
    certs: Certs, plain: HttpsFake
) -> None:
    clock = FakeClock()
    spares = Spares(
        opener_for(certs, {FAPI: plain.port}, clock),
        hosts=[(Venue.BINANCE, FAPI)],
        clock=clock,
        max_age_s=30,
    )
    spares.start()  # with its maintainer
    try:
        assert wait_until(lambda: all(spares.ready(FAPI, kind) for kind in SpareKind))
        assert plain.connections == 2
        clock.advance(31 * 1_000_000_000)
        assert wait_until(lambda: plain.connections == 4)  # one pass replaced both
        assert wait_until(lambda: all(spares.ready(FAPI, kind) for kind in SpareKind))
        for protect in (False, True):
            fresh = spares.take(FAPI, protect=protect)
            assert fresh is not None
            assert fresh.opened_ns == clock.monotonic_ns()
            fresh.close()
        assert plain.requests() == []
    finally:
        spares.stop()


def test_a_maintainer_pass_never_closes_a_spare_a_write_took(
    certs: Certs, plain: HttpsFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A write takes the GENERAL spare while a pass judges the spares; its exchange has begun
    (the connection is carried) and no byte is written yet. The pass must not close it."""
    spares = Spares(
        opener_for(certs, {FAPI: plain.port}), hosts=[(Venue.BINANCE, FAPI)], clock=FakeClock()
    )
    spares.start(maintain=False)
    signed = sign_request(
        Venue.BINANCE, write(Venue.BINANCE, FAPI), binance_key(), basis_ms=1, nonces=Nonces()
    )
    taken: list[Connection] = []
    writers: list[threading.Thread] = []
    judged = Spares._usable

    def take_and_begin() -> None:
        connection = spares.take(FAPI, protect=False)
        assert connection is not None
        with connection._lock:
            connection._carried = True  # exchange()'s first step: the bytes follow
        taken.append(connection)

    def racing(self: Spares, connection: Connection) -> bool:
        if not writers:
            writers.append(threading.Thread(target=take_and_begin, daemon=True))
            writers[0].start()
            writers[0].join(0.5)  # the write runs while the pass judges (or waits for it)
        return judged(self, connection)

    try:
        assert wait_until(lambda: all(spares.ready(FAPI, kind) for kind in SpareKind))
        monkeypatch.setattr(Spares, "_usable", racing)
        spares.refresh()  # one maintainer pass
        writers[0].join(5)
        (connection,) = taken
        try:
            result = connection._exchange(signed, timeout_s=5, body_cap=65_536)  # the write goes on
        finally:
            connection.close()
        assert isinstance(result, Delivered), result
        assert len(plain.requests()) == 1
        assert spares.ready(FAPI, SpareKind.PROTECT)
    finally:
        spares.stop()


def test_a_protect_write_190_ms_after_an_entry_leaves_on_the_protect_spare(
    certs: Certs, plain: HttpsFake
) -> None:
    plain.delay_s = 0.15  # the injected round trip; a fresh handshake costs two (0.3 s)
    opener = Delayed(opener_for(certs, {FAPI: plain.port}), 0.3)
    spares = Spares(opener, hosts=[(Venue.BINANCE, FAPI)], clock=FakeClock())
    spares.start(maintain=False)
    pool = write_pool()
    try:
        assert wait_until(lambda: all(spares.ready(FAPI, kind) for kind in SpareKind))
        dispatcher = GateDispatcher(
            keys=keys(), opener=opener, spares=spares, pool=pool, nonces=Nonces()
        )
        request = write(Venue.BINANCE, FAPI)
        entry = threading.Thread(
            target=dispatcher.send,
            args=(Venue.BINANCE, request),
            kwargs={"sign_basis_ms": 1, "protect": False},
            daemon=True,
        )
        entry.start()
        assert wait_until(lambda: len(plain.requests()) == 1)
        assert spares.ready(FAPI, SpareKind.PROTECT)
        pause(0.19)
        result, elapsed = timed(
            lambda: dispatcher.send(Venue.BINANCE, request, sign_basis_ms=1, protect=True)
        )
        assert isinstance(result, Delivered)
        assert elapsed < 0.3, elapsed  # no handshake was waited for
        entry.join(5)
    finally:
        pool.stop()
        spares.stop()


def test_ten_protect_writes_across_five_hosts_never_wait_for_each_other(
    certs: Certs, plain: HttpsFake
) -> None:
    plain.delay_s = 0.15
    opener = Delayed(opener_for(certs, all_hosts(plain.port)), 0.3)
    spares = Spares(opener, hosts=WRITE_HOSTS, clock=FakeClock())
    spares.start(maintain=False)
    pool = write_pool()
    try:
        assert wait_until(
            lambda: all(spares.ready(host, kind) for _, host in WRITE_HOSTS for kind in SpareKind),
            timeout_s=10,
        )
        dispatcher = GateDispatcher(
            keys=keys(), opener=opener, spares=spares, pool=pool, nonces=Nonces()
        )
        elapsed: list[float] = []
        lock = threading.Lock()

        def one(venue: Venue, host: str) -> None:
            result, seconds = timed(
                lambda: dispatcher.send(venue, write(venue, host), sign_basis_ms=1, protect=True)
            )
            assert isinstance(result, Delivered)
            with lock:
                elapsed.append(seconds)

        threads = [
            threading.Thread(target=one, args=(venue, host), daemon=True)
            for venue, host in WRITE_HOSTS
            for _ in range(2)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        assert len(elapsed) == 10
        assert max(elapsed) < 0.3, elapsed  # none waited for another write's answer
        assert len(plain.requests()) == 10
    finally:
        pool.stop()
        spares.stop()


def test_a_held_host_and_a_signed_read_in_flight_delay_no_write(certs: Certs) -> None:
    held = threading.Event()

    def model(seen: Seen) -> tuple[int, list[tuple[str, str]], bytes]:
        if seen.method == "GET" or seen.path.startswith("/fapi/"):
            held.wait(10)
        return json_answer({})

    server = HttpsFake(certs, model)
    writes, reads = write_pool(), read_pool()
    try:
        opener = opener_for(certs, all_hosts(server.port))
        dispatcher = GateDispatcher(
            keys=keys(), opener=opener, spares=None, pool=writes, nonces=Nonces(), timeout_s=5
        )
        reader = SignedReader(keys=keys(), opener=opener, pool=reads, nonces=Nonces(), timeout_s=5)
        stuck = [
            threading.Thread(
                target=dispatcher.send,
                args=(Venue.BINANCE, write(Venue.BINANCE, FAPI)),
                kwargs={"sign_basis_ms": 1, "protect": False},
                daemon=True,
            ),
            threading.Thread(
                target=reader.read,
                args=(
                    Venue.BINANCE,
                    venues.build_read(Venue.BINANCE, "COIN_M", "/dapi/v1/account", {}),
                ),
                kwargs={"sign_basis_ms": 1},
                daemon=True,
            ),
        ]
        for thread in stuck:
            thread.start()
        assert wait_until(lambda: len(server.requests()) == 2)
        result, seconds = timed(
            lambda: dispatcher.send(
                Venue.BYBIT, write(Venue.BYBIT, "api.bybit.com"), sign_basis_ms=1, protect=False
            )
        )
        assert isinstance(result, Delivered)
        assert seconds < 1.0, seconds
        held.set()
        for thread in stuck:
            thread.join(10)
    finally:
        held.set()
        writes.stop()
        reads.stop()
        server.stop()


# --- the SI4 keys --------------------------------------------------------------------------------


def test_vault_keys_sign_with_the_si4_key_manager(world: World) -> None:
    manager = KeyManager(world.vault, world.clock)
    public = manager.generate("binance")
    manager.set_api_key_id("binance", "A" * 64)
    manager.generate("bybit", KeyAlgorithm.RSA_2048)  # no API key id yet: not ready
    source = VaultKeys(manager)
    key = source.key(Venue.BINANCE)
    assert isinstance(key, SigningKey)
    assert source.key(Venue.BINANCE) is key
    assert source.key(Venue.BYBIT) is None
    assert source.key(Venue.OKX) is None
    assert source.key(Venue.KRAKEN) is None
    request = venues.build_read(Venue.BINANCE, "USD_M", "/fapi/v3/account", {})
    signed = sign_request(Venue.BINANCE, request, key, basis_ms=1_700_000_000_123, nonces=Nonces())
    payload, signature = signed.query.rsplit("&signature=", 1)
    verifier = load_pem_public_key(public.public_key_pem.encode())
    assert isinstance(verifier, Ed25519PublicKey)
    verifier.verify(base64.b64decode(dict(parse_qsl("s=" + signature))["s"]), payload.encode())
    for venue in (Venue.OKX, Venue.KRAKEN):
        with pytest.raises(SigningRefusedError):
            sign_request(venue, request, key, basis_ms=1, nonces=Nonces())
    source.drop(Venue.BINANCE)
    assert source.key(Venue.BINANCE) is not key


def test_kraken_nonces_only_increase() -> None:
    nonces = Nonces()
    assert [nonces.next(basis) for basis in (100, 100, 50, 300)] == [100, 101, 102, 300]


def test_every_dispatcher_and_reader_refusal_sends_zero_bytes(
    certs: Certs, plain: HttpsFake
) -> None:
    closed = Connector(
        context=certs.client(),
        origins=rehearsal_origins({"api.bybit.com": (LOOPBACK, 1)}),
        clock=FakeClock(),
    )
    writes, reads = write_pool(), read_pool()
    try:
        opener = opener_for(certs, {FAPI: plain.port})
        dispatcher = GateDispatcher(
            keys=keys(), opener=opener, spares=None, pool=writes, nonces=Nonces()
        )
        connect = Undelivered(FaultPhase.CONNECT)
        read_row = venues.build_read(Venue.BINANCE, "USD_M", "/fapi/v3/account", {})
        assert dispatcher.send(Venue.BINANCE, read_row, sign_basis_ms=1, protect=False) == connect
        patch = write(Venue.BINANCE, FAPI)
        patch = CanonicalRequest(
            "PATCH", FAPI, patch.path, "", patch.body, FORM, None, "U", Kind.WRITE, "U", 1
        )
        assert dispatcher.send(Venue.BINANCE, patch, sign_basis_ms=1, protect=False) == connect
        unreachable = GateDispatcher(
            keys=keys(), opener=closed, spares=None, pool=writes, nonces=Nonces()
        )
        bybit = write(Venue.BYBIT, "api.bybit.com")
        assert unreachable.send(Venue.BYBIT, bybit, sign_basis_ms=1, protect=True) == connect
        keyless = SignedReader(keys=StaticKeys({}), opener=opener, pool=reads, nonces=Nonces())
        assert keyless.read(Venue.BINANCE, read_row, sign_basis_ms=1) == connect
        blind = SignedReader(keys=keys(), opener=closed, pool=reads, nonces=Nonces())
        bybit_read = venues.build_read(Venue.BYBIT, "BYBIT_LINEAR", "/v5/position/list", {})
        assert blind.read(Venue.BYBIT, bybit_read, sign_basis_ms=1) == connect
        assert plain.requests() == []
    finally:
        writes.stop()
        reads.stop()


def test_pool_bounds_a_stopped_pool_and_a_foreign_key_manager_are_refused(certs: Certs) -> None:
    with pytest.raises(ValueError, match="bounds"):
        SenderPool("x", threads=2, per_host=1, reserved=2)
    with pytest.raises(ValueError, match="bounds"):
        SenderPool("x", threads=2, per_host=0, reserved=0)
    pool = SenderPool("x", threads=1, per_host=1, reserved=0)
    pool.stop()
    with pytest.raises(PoolStoppedError):
        pool.run("A", protect=True, work=lambda: 1)
    stopped = GateDispatcher(
        keys=keys(),
        opener=opener_for(certs, {}),
        spares=None,
        pool=pool,
        nonces=Nonces(),
    )
    assert stopped.send(
        Venue.BINANCE, write(Venue.BINANCE, FAPI), sign_basis_ms=1, protect=True
    ) == Undelivered(FaultPhase.CONNECT)
    reader = SignedReader(keys=keys(), opener=opener_for(certs, {}), pool=pool, nonces=Nonces())
    read_row = venues.build_read(Venue.BINANCE, "USD_M", "/fapi/v3/account", {})
    assert reader.read(Venue.BINANCE, read_row, sign_basis_ms=1) == Undelivered(FaultPhase.CONNECT)
    with pytest.raises(TypeError):
        VaultKeys(object())  # type: ignore[arg-type]
