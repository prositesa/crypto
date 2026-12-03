"""Original native key holders and sender admission; no Consent/native-peer claim.

All keys are generated in the original owned temporary FileVault. Loopback replies
are transport DATA only; these tests do not grant HUMAN or activation authority.
"""

import asyncio
import base64
import threading
from collections.abc import Mapping
from urllib.parse import parse_qsl

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.safebox.gate.fakes import Events, FakeClock
from tests.safebox.gate.loopback import LOOPBACK, Certs, HttpsFake, json_answer, make_certs
from tests.safebox.vault.test_writer_runtime import World, world
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox import venues
from trader_safebox.gate.http import egress, rehearsal_origins
from trader_safebox.gate.relay import Relay
from trader_safebox.gate.senders import SenderPool, VaultKeys, VenueKey
from trader_safebox.gate.server import Delivered, NoDispatcher, Undelivered
from trader_safebox.gate.venueio import KeyIoError, KeyIoHold, VenueIo
from trader_safebox.gate.weight import WeightBook
from trader_safebox.vault.clock import Clock, SystemClock
from trader_safebox.vault.keys import KeyManager
from trader_safebox.wire import FaultPhase, Venue

__all__ = ("world",)
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
FAPI = "fapi.binance.com"


@pytest.fixture(scope="module")
def certs(tmp_path_factory: pytest.TempPathFactory) -> Certs:
    return make_certs(tmp_path_factory.mktemp("candidate-io-certs"))


def composed_io(
    keys: VaultKeys | None,
    certs: Certs,
    *,
    ports: Mapping[str, int] | None = None,
    clock: Clock | None = None,
    relay: Relay | None = None,
) -> VenueIo:
    # Every allow-listed origin is loopback, including spare/background hosts.
    table = {host: (LOOPBACK, 1) for hosts in egress().hosts.values() for host in hosts}
    table.update({host: (LOOPBACK, port) for host, port in (ports or {}).items()})
    return VenueIo(
        keys=keys,
        dispatcher=NoDispatcher(),
        probe=lambda _venue: None,
        origins=rehearsal_origins(table),
        context=certs.client(),
        weights=WeightBook(),
        relay=relay or Relay(),
        events=Events(),
        clock=clock or SystemClock(),
    )


def deadlines(clock: Clock) -> dict[str, int]:
    deadline = clock.monotonic_ns() + WAIT_NS
    return {"operation_deadline_ns": deadline, "retirement_deadline_ns": deadline}


def _queued(pool: SenderPool, venue: Venue) -> None:
    clock = SystemClock()
    deadline = clock.monotonic_ns() + WAIT_NS
    with pool._cond:  # Observe actual queue admission, not a guessed sleep.
        while not any(job.venue is venue for job in pool._general):
            left = (deadline - clock.monotonic_ns()) / 1_000_000_000
            assert left > 0, "original pool did not admit the queued job"
            pool._cond.wait(left)


def test_candidate_reader_uses_same_native_io_without_publishing_candidate(
    world: World, certs: Certs
) -> None:
    manager = KeyManager(world.vault, world.clock)
    manager.generate("binance")
    manager.set_api_key_id("binance", "A" * 64)
    public = manager.generate("binance", staged=True)
    manager.set_api_key_id("binance", "B" * 64, staged=True)
    keys = VaultKeys(manager)
    active = keys.key(Venue.BINANCE)
    candidate = keys.prepare_staged(Venue.BINANCE)
    assert active is not None
    assert candidate is not None
    server = HttpsFake(certs, lambda _seen: json_answer({"synthetic": True}))
    io = composed_io(keys, certs, ports={FAPI: server.port})
    try:
        reader = io.candidate_reader(candidate)
        assert reader._opener is io._connector  # Actual original constructor reuse.
        assert reader._pool is io._reads
        assert reader._nonces is io._nonces
        request = venues.build_read(Venue.BINANCE, "USD_M", "/fapi/v3/account", {})
        reply = reader.read(Venue.BINANCE, request, sign_basis_ms=1_700_000_000_123)
        assert isinstance(reply, Delivered)
        (seen,) = server.requests()
        assert seen.header("X-MBX-APIKEY") == "B" * 64
        payload, signature = seen.query.rsplit("&signature=", 1)
        verifier = load_pem_public_key(public.public_key_pem.encode())
        assert isinstance(verifier, Ed25519PublicKey)
        verifier.verify(base64.b64decode(dict(parse_qsl("s=" + signature))["s"]), payload.encode())
        assert keys.key(Venue.BINANCE) is active
    finally:
        io.stop()
        candidate.close()
        keys.drop(Venue.BINANCE)
        server.stop()


def test_hold_closes_admission_and_drains_pending_reads_and_writes(  # noqa: PLR0915 -- One causal ownership/drain schedule.
    world: World, certs: Certs, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = KeyManager(world.vault, world.clock)
    manager.generate("binance")
    manager.set_api_key_id("binance", "A" * 64)
    keys = VaultKeys(manager)
    io = composed_io(keys, certs)
    reads, writes = io._reads, io._writes  # Observe the actual production pools.
    assert reads is not None
    assert writes is not None
    release = threading.Event()
    started = [threading.Event() for _ in range(3)]
    marked, completed = threading.Event(), threading.Event()
    results: list[KeyIoHold] = []
    failures: list[BaseException] = []
    original_hold = reads.hold

    def hold(venue: Venue) -> None:
        original_hold(venue)
        marked.set()

    monkeypatch.setattr(reads, "hold", hold)

    def work(event: threading.Event) -> object:
        event.set()
        assert release.wait(WAIT_S)
        return None

    def job(pool: SenderPool, event: threading.Event) -> None:
        try:
            pool.run(FAPI, protect=False, work=lambda: work(event), venue=Venue.BINANCE)
        except BaseException as error:  # noqa: BLE001 -- Retain child-thread failures for this test.
            failures.append(error)

    jobs = [
        threading.Thread(target=job, args=(reads, started[0])),
        threading.Thread(target=job, args=(reads, started[1])),
        threading.Thread(target=job, args=(writes, started[2])),
    ]
    queued = threading.Thread(target=job, args=(reads, threading.Event()))
    bounds = deadlines(SystemClock())

    def acquire() -> None:
        try:
            results.append(io.hold_key_io(Venue.BINANCE, **bounds))
        except BaseException as error:  # noqa: BLE001 -- Retain the original owner result.
            failures.append(error)
        finally:
            completed.set()

    owner = threading.Thread(target=acquire)
    try:
        for thread in jobs:
            thread.start()
        assert all(event.wait(WAIT_S) for event in started)
        queued.start()
        _queued(reads, Venue.BINANCE)
        owner.start()
        assert marked.wait(WAIT_S)
        assert not completed.is_set()
        request = venues.build_read(Venue.BINANCE, "USD_M", "/fapi/v3/account", {})
        assert io.reader.read(Venue.BINANCE, request, sign_basis_ms=1) == Undelivered(
            FaultPhase.CONNECT
        )
        release.set()
        assert completed.wait(WAIT_S)
        assert len(results) == 1
        assert not failures
        results[0].close()
    finally:
        release.set()
        for thread in (*jobs, queued, owner):
            if thread.ident is not None:
                thread.join(WAIT_S)
                assert not thread.is_alive()
        io.stop()
        keys.drop(Venue.BINANCE)
    assert not failures


def test_publication_load_keeps_old_holder_and_retains_handoff_until_terminal_stop(
    world: World, certs: Certs, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = KeyManager(world.vault, world.clock)
    manager.generate("binance")
    manager.set_api_key_id("binance", "A" * 64)
    keys = VaultKeys(manager)
    io = composed_io(keys, certs)
    previous = keys.key(Venue.BINANCE)
    observed: list[Venue] = []
    original = keys._load  # Observer delegates to the real native loader.

    def load(venue: Venue) -> VenueKey:
        assert keys._lock.acquire(blocking=False)  # No cache lock across native IO.
        keys._lock.release()
        observed.append(venue)
        return original(venue)

    monkeypatch.setattr(keys, "_load", load)
    held = io.hold_key_io(Venue.BINANCE, **deadlines(SystemClock()))
    try:
        # This resource test calls the post-ACK owner port; it makes no Consent claim.
        held.load_published()
        assert observed == [Venue.BINANCE]
        assert keys.key(Venue.BINANCE) is previous
        assert keys.custody_inventory()[Venue.BINANCE.value] == "UNKNOWN"
        with pytest.raises(KeyIoError, match="KEY_IO_HANDOFF_RETAINED"):
            held.close()
        assert keys.key(Venue.BINANCE) is previous
    finally:
        io.stop()  # The original terminal owner physically drains before wiping holders.
    assert keys.custody_inventory()[Venue.BINANCE.value] == "UNKNOWN"


def test_expiry_does_not_load_or_replace_native_holder(world: World, certs: Certs) -> None:
    manager = KeyManager(world.vault, world.clock)
    manager.generate("binance")
    manager.set_api_key_id("binance", "A" * 64)
    keys = VaultKeys(manager)
    clock = FakeClock()
    io = composed_io(keys, certs, clock=clock)
    previous = keys.key(Venue.BINANCE)
    limit = clock.monotonic_ns() + 1  # Explicit subject: the immutable deadline.
    held = io.hold_key_io(Venue.BINANCE, operation_deadline_ns=limit, retirement_deadline_ns=limit)
    try:
        clock.advance(1)
        with pytest.raises(KeyIoError, match="KEY_IO_DEADLINE_UNAVAILABLE"):
            held.load_published()
        assert keys.key(Venue.BINANCE) is previous
        held.close()
    finally:
        io.stop()
        keys.drop(Venue.BINANCE)


def test_keyless_composition_does_not_allocate_a_fake_producer(certs: Certs) -> None:
    io = composed_io(None, certs)
    try:
        with pytest.raises(KeyIoError, match="KEY_IO_UNAVAILABLE"):
            io.hold_key_io(Venue.BINANCE, **deadlines(SystemClock()))
        assert not io.reader.ready(Venue.BINANCE)
    finally:
        io.stop()


def test_cancelled_drain_retains_owner_until_real_terminal_cleanup(
    world: World, certs: Certs, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = KeyManager(world.vault, world.clock)
    manager.generate("binance")
    manager.set_api_key_id("binance", "A" * 64)
    keys = VaultKeys(manager)
    io = composed_io(keys, certs)
    reads = io._reads
    assert reads is not None
    original_drain = reads.drain
    cancellation = asyncio.CancelledError()

    def cancelled(venue: Venue, *, clock: Clock, deadline_ns: int) -> None:
        original_drain(venue, clock=clock, deadline_ns=deadline_ns)
        raise cancellation

    monkeypatch.setattr(reads, "drain", cancelled)
    try:
        with pytest.raises(asyncio.CancelledError):
            io.hold_key_io(Venue.BINANCE, **deadlines(SystemClock()))
        held = io._holds[Venue.BINANCE]
        assert held.retained_failure is cancellation
        assert keys.custody_inventory()[Venue.BINANCE.value] == "UNKNOWN"
    finally:
        monkeypatch.setattr(reads, "drain", original_drain)
        io.stop()
    assert Venue.BINANCE not in io._holds
