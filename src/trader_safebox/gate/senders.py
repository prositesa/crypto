"""The gate's senders: the venue keys, signing, the sender pools and the spares (SI5).

Owner document: .cache/si-design/PLAN.md 4.4 ("The sender", PLAT-12), 4.5 (no automatic
    retry), 6.D (the Kraken nonce keeps max(hwm + 1, basis)) and task SI5 (stdlib http.client TLS
    with single-use write connections, 2 spares per write host (GENERAL and PROTECT), the sender
    pools, RSA signing on a worker thread; mutations "a single sender thread", "an entry taking
    the PROTECT spare", "the replacement spare opened only after the write closes", "a retry on a
    WRITE fault", "a reused write connection").

* ``VaultKeys``: the venue keys of the SI4 ``KeyManager`` (Binance Ed25519 and Bybit RSA-2048
  key pairs, or HMAC; OKX HMAC with its passphrase; Kraken HMAC over a base64 secret). A venue
  whose key is missing is not ready (NOT_READY KEY_MISSING). No key byte leaves the holder.
* ``sign_request``: the SI4 signer of the venue with the gate's sign basis.
* ``SenderPool``: a bounded pool of sender threads. Each request runs on its own pool thread
  (so RSA signing never runs on a connection thread), at most ``per_host`` in flight per host,
  ``reserved`` threads usable only by the PROTECT queue, the PROTECT queue served first. A request
  that hangs until its timeout blocks only its own thread.
* ``Spares``: per write host one GENERAL and one PROTECT pre-opened connection that never carried
  a request. An entry never takes the PROTECT spare; a protective write takes the PROTECT spare,
  else the GENERAL one, else opens its own connection at once. When a spare is taken its
  replacement handshake starts at once. A spare older than the age limit, or found stale (P5 E7),
  is closed and never used.
* ``GateDispatcher``: the ``Dispatcher`` of gate.write (server.py). ``SignedReader``: signed reads
  on their own pool; a read never occupies a write thread and never sends a WRITE row.
"""

import threading
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol, cast

from trader_safebox.gate.conn import SPARES_PER_WRITE_HOST
from trader_safebox.gate.http import ConnectError, Connection
from trader_safebox.gate.server import (
    RESPONSE_BODY_CAP_BYTES,
    Delivered,
    ProtectedPermit,
    Undelivered,
)
from trader_safebox.sign import SignedRequest, SigningRefusedError, binance, bybit, kraken, okx
from trader_safebox.vault.clock import Clock
from trader_safebox.vault.errors import KeyMismatchError, VaultBusyError, VaultError
from trader_safebox.vault.keys import HmacSigningKey, KeyCustodyShape, KeyManager, SigningKey
from trader_safebox.vault.prepared import PreparedKeySource
from trader_safebox.venues import CanonicalRequest, Kind
from trader_safebox.wire import FaultPhase, Venue

WRITE_THREADS: Final = 12
WRITE_PER_HOST: Final = 3
WRITE_PROTECT_RESERVED: Final = 2
READ_THREADS: Final = 4
READ_PER_HOST: Final = 2
RECV_WINDOW_MS: Final = 5_000
REQUEST_TIMEOUT_S: Final = 10.0
"""The bound of one request's write and read on its connection (then WRITE or READ fault)."""
SPARE_MAX_AGE_S: Final = 30.0
"""The spare age limit until P10 measures exec.write.spare_max_age_s (4.4)."""
SPARE_REFRESH_S: Final = 1.0
WRITE_HOSTS: Final = (
    (Venue.BINANCE, "fapi.binance.com"),
    (Venue.BINANCE, "dapi.binance.com"),
    (Venue.BYBIT, "api.bybit.com"),
    (Venue.OKX, "www.okx.com"),
    (Venue.KRAKEN, "futures.kraken.com"),
)
"""The write hosts of 4.4 (Binance fapi and dapi, Bybit, OKX, Kraken), all in egress.toml."""
KEY_LABELS: Final = MappingProxyType(
    {
        Venue.BINANCE: "binance",
        Venue.BYBIT: "bybit",
        Venue.OKX: "okx",
        Venue.KRAKEN: "kraken",
    }
)
_CUSTODY_VENUES: Final = (Venue.BINANCE, Venue.BYBIT, Venue.OKX, Venue.KRAKEN)
_NS_PER_S: Final = 1_000_000_000
_CATALOG_READS: Final = frozenset(
    {
        (Venue.BINANCE, "USD_M", "fapi.binance.com", "/fapi/v1/exchangeInfo"),
        (Venue.BYBIT, "BYBIT_LINEAR", "api.bybit.com", "/v5/market/instruments-info"),
        (Venue.OKX, "OKX_SWAP", "www.okx.com", "/api/v5/public/instruments"),
        (Venue.KRAKEN, "KRAKEN_PF", "futures.kraken.com", "/derivatives/api/v3/instruments"),
    }
)

VenueKey = SigningKey | HmacSigningKey


class PoolStoppedError(RuntimeError):
    """The pool is stopping: the request was not run (nothing left)."""


class PoolHeldError(PoolStoppedError):
    """This venue admission is held: no new work was queued."""


# ---------------------------------------------------------------------------------------------
# Keys and signing
# ---------------------------------------------------------------------------------------------


class KeySource(Protocol):
    def key(self, venue: Venue) -> VenueKey | None: ...


class CatalogReader(Protocol):
    """The guard's internal catalog read; its measured cap is absent from RPC READ."""

    def read_catalog(
        self,
        venue: Venue,
        request: CanonicalRequest,
        *,
        sign_basis_ms: int,
        body_cap_bytes: int | None,
    ) -> Delivered | Undelivered: ...


class VaultKeys:
    """The venue keys of the SI4 KeyManager, loaded once per venue; a missing key is None."""

    def __init__(self, manager: KeyManager, *, hmac_venues: frozenset[Venue] = frozenset()) -> None:
        if type(manager) is not KeyManager:
            raise TypeError("native SI4 KeyManager required")
        self._manager = manager
        self._hmac = hmac_venues | {Venue.OKX, Venue.KRAKEN}
        self._lock = threading.Lock()
        self._condition = threading.Condition(self._lock)
        self._keys: dict[Venue, VenueKey] = {}
        self._loading: set[Venue] = set()
        self._held: set[Venue] = set()

    def _load(self, venue: Venue) -> VenueKey:
        label = KEY_LABELS[venue]
        if self._manager.pending_activation(label) is not None:
            raise KeyMismatchError("pending key activation requires native recovery")
        if venue is Venue.OKX:
            return self._manager.hmac_signer(label, require_passphrase=True)
        if venue is Venue.KRAKEN:
            return self._manager.hmac_signer(label, base64_secret=True)
        if venue in self._hmac:
            return self._manager.hmac_signer(label)
        kind = self._manager.active_kind(label)
        if kind == "HMAC":
            return self._manager.hmac_signer(label)
        if kind != "ASYMMETRIC":
            raise KeyMismatchError("active key shape unavailable")
        return self._manager.signer(label)

    def key(self, venue: Venue) -> VenueKey | None:
        with self._condition:
            found = self._keys.get(venue)
            if found is not None:
                return found
            if venue in self._held or venue in self._loading:
                return None
            self._loading.add(venue)
        loaded: VenueKey | None = None
        try:
            try:
                loaded = self._load(venue)
                _ = loaded.api_key_id
            except (VaultError, ValueError):
                return None
            with self._condition:
                if venue not in self._held:
                    self._keys[venue] = loaded
                    found, loaded = loaded, None
                    return found
            return None
        finally:
            with self._condition:
                self._loading.discard(venue)
                self._condition.notify_all()
            if loaded is not None:
                loaded.close()

    def begin_handoff(self, venue: Venue) -> VenueKey | None:
        """Close native key-load admission before any publication or drain."""
        with self._condition:
            if venue in self._held:
                raise VaultBusyError
            self._held.add(venue)
            return self._keys.get(venue)

    def drain_handoff(self, venue: Venue, *, clock: Clock, deadline_ns: int) -> None:
        with self._condition:
            while venue in self._loading:
                left = (deadline_ns - clock.monotonic_ns()) / _NS_PER_S
                if left <= 0:
                    raise VaultBusyError
                self._condition.wait(left)

    def replace_held(self, venue: Venue, previous: VenueKey | None, holder: VenueKey) -> None:
        """Install only after the owner has physically drained old key use."""
        with self._condition:
            if venue not in self._held or self._keys.get(venue) is not previous:
                raise VaultBusyError
            self._keys[venue] = holder

    def remove_held(
        self, venue: Venue, previous: VenueKey | None, published: VenueKey | None
    ) -> VenueKey | None:
        """Detach only at the original IO owner's terminal physical drain."""
        with self._condition:
            found = self._keys.get(venue)
            if venue not in self._held or (found is not previous and found is not published):
                raise VaultBusyError
            return self._keys.pop(venue, None)

    def end_handoff(self, venue: Venue) -> None:
        with self._condition:
            self._held.discard(venue)
            self._condition.notify_all()

    def prepare_staged(self, venue: Venue) -> PreparedKeySource | None:
        """Load an asymmetric candidate for private checks without changing active keys."""
        if venue in self._hmac:
            return None
        holder: SigningKey | None = None
        candidate: PreparedKeySource | None = None
        try:
            holder = self._manager.signer(KEY_LABELS[venue], staged=True)
            candidate = PreparedKeySource(venue=venue, holder=holder)
        except (VaultError, ValueError):
            return None
        else:
            return candidate
        finally:
            if candidate is None and holder is not None:
                holder.close()

    def drop(self, venue: Venue) -> None:
        """Forget and wipe a venue's key (a rotation's safe point loads the new one)."""
        with self._lock:
            if venue in self._held:
                raise VaultBusyError
            found = self._keys.pop(venue, None)
        if found is not None:
            found.close()

    def custody_inventory(self) -> Mapping[str, str]:
        """Observe existing native custody without loading a key or holding its lock over I/O."""
        unknown = {venue.value: "UNKNOWN" for venue in _CUSTODY_VENUES}
        with self._lock:
            held = dict(self._keys)
        metadata = {
            venue: self._manager.custody_metadata(
                KEY_LABELS[venue],
                hmac=venue in self._hmac or isinstance(held.get(venue), HmacSigningKey),
                require_passphrase=venue is Venue.OKX,
            )
            for venue in _CUSTODY_VENUES
        }
        generations = {row.generation for row in metadata.values()}
        if None in generations or len(generations) != 1:
            return MappingProxyType(unknown)
        result = dict(unknown)
        with self._lock:
            for venue in _CUSTODY_VENUES:
                original = held.get(venue)
                current = self._keys.get(venue)
                row = metadata[venue]
                if original is not current or venue in self._held:
                    continue
                if row.shape is KeyCustodyShape.ABSENT:
                    if original is None:
                        result[venue.value] = "ABSENT"
                elif row.shape is KeyCustodyShape.COMPLETE and (
                    (
                        type(original) is HmacSigningKey
                        and original.load_generation == row.generation
                    )
                    or (
                        venue not in self._hmac
                        and type(original) is SigningKey
                        and original.load_generation == row.generation
                    )
                ):
                    result[venue.value] = "CONFIGURED"
        return MappingProxyType(result)


class Nonces:
    """Kraken's nonce: max(hwm + 1, basis), strictly increasing across writes and reads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hwm = 0

    def next(self, basis_ms: int) -> int:
        with self._lock:
            self._hwm = max(self._hwm + 1, basis_ms)
            return self._hwm


def sign_request(
    venue: Venue,
    request: CanonicalRequest,
    key: VenueKey,
    *,
    basis_ms: int,
    nonces: Nonces,
) -> SignedRequest:
    """The venue's SI4 signature of ``request`` at ``basis_ms`` (SigningRefusedError)."""
    if venue is Venue.BINANCE:
        return binance.sign(request, key, timestamp_ms=basis_ms, recv_window_ms=RECV_WINDOW_MS)
    if venue is Venue.BYBIT:
        return bybit.sign(request, key, timestamp_ms=basis_ms, recv_window_ms=RECV_WINDOW_MS)
    if type(key) is not HmacSigningKey:
        raise SigningRefusedError
    if venue is Venue.OKX:
        return okx.sign(request, key, timestamp_ms=basis_ms)
    return kraken.sign(request, key, nonce=nonces.next(basis_ms))


# ---------------------------------------------------------------------------------------------
# The sender pools
# ---------------------------------------------------------------------------------------------


class _Job:
    __slots__ = ("done", "error", "host", "protect", "result", "venue", "work")

    def __init__(
        self, host: str, *, protect: bool, work: Callable[[], object], venue: Venue | None
    ) -> None:
        self.host = host
        self.venue = venue
        self.protect = protect
        self.work = work
        self.done = threading.Event()
        self.result: object = None
        self.error: BaseException | None = None


class SenderPool:
    """A bounded pool of sender threads with a per-host cap and threads reserved for PROTECT."""

    def __init__(self, name: str, *, threads: int, per_host: int, reserved: int) -> None:
        if not 0 <= reserved < threads or per_host < 1:
            raise ValueError("sender pool bounds refused")
        self._threads = threads
        self._per_host = per_host
        self._general_cap = threads - reserved
        self._cond = threading.Condition()
        self._protect: deque[_Job] = deque()
        self._general: deque[_Job] = deque()
        self._busy_general = 0
        self._host_busy: dict[str, int] = {}
        self._stopping = False
        self._held: set[Venue] = set()
        self._running: set[_Job] = set()
        self._workers = tuple(
            threading.Thread(target=self._work, name=f"sbox-{name}-{index}", daemon=True)
            for index in range(threads)
        )
        for worker in self._workers:
            worker.start()

    @property
    def size(self) -> int:
        return self._threads

    def in_flight(self, host: str) -> int:
        with self._cond:
            return self._host_busy.get(host, 0)

    def run[T](
        self, host: str, *, protect: bool, work: Callable[[], T], venue: Venue | None = None
    ) -> T:
        """Run ``work`` on a pool thread when the caps allow it; wait for its result."""
        job = _Job(host, protect=protect, work=work, venue=venue)
        with self._cond:
            if self._stopping:
                raise PoolStoppedError("sender pool stopped")
            if venue in self._held:
                raise PoolHeldError("venue IO admission held")
            (self._protect if protect else self._general).append(job)
            self._cond.notify_all()
        job.done.wait()
        if job.error is not None:
            raise job.error
        return cast("T", job.result)

    def hold(self, venue: Venue) -> None:
        with self._cond:
            if self._stopping or venue in self._held:
                raise PoolHeldError("venue IO hold unavailable")
            self._held.add(venue)

    def drain(self, venue: Venue, *, clock: Clock, deadline_ns: int) -> None:
        """Drain already admitted work, including queued jobs and native key use."""
        with self._cond:
            while any(
                job.venue is venue for job in (*self._protect, *self._general, *self._running)
            ):
                left = (deadline_ns - clock.monotonic_ns()) / _NS_PER_S
                if left <= 0:
                    raise PoolHeldError("venue IO retirement timed out")
                self._cond.wait(left)

    def release(self, venue: Venue) -> None:
        with self._cond:
            self._held.discard(venue)
            self._cond.notify_all()

    def _take(self) -> _Job | None:
        for job in self._protect:
            if self._host_busy.get(job.host, 0) < self._per_host:
                self._protect.remove(job)
                return job
        if self._busy_general < self._general_cap:
            for job in self._general:
                if self._host_busy.get(job.host, 0) < self._per_host:
                    self._general.remove(job)
                    return job
        return None

    def _work(self) -> None:
        while True:
            with self._cond:
                job = self._take()
                while job is None:
                    if self._stopping:
                        return
                    self._cond.wait()
                    job = self._take()
                self._running.add(job)
                self._host_busy[job.host] = self._host_busy.get(job.host, 0) + 1
                if not job.protect:
                    self._busy_general += 1
            try:
                job.result = job.work()
            except BaseException as error:  # noqa: BLE001 - handed back to the caller's thread
                job.error = error
            finally:
                with self._cond:
                    self._running.discard(job)
                    self._host_busy[job.host] -= 1
                    if not job.protect:
                        self._busy_general -= 1
                    self._cond.notify_all()
                job.done.set()

    def stop(self) -> None:
        with self._cond:
            self._stopping = True
            pending = [*self._protect, *self._general]
            self._protect.clear()
            self._general.clear()
            self._cond.notify_all()
        for job in pending:
            job.error = PoolStoppedError("sender pool stopped")
            job.done.set()


def write_pool() -> SenderPool:
    """12 threads, at most 3 in flight per write host, 2 reserved for the PROTECT queue."""
    return SenderPool(
        "write", threads=WRITE_THREADS, per_host=WRITE_PER_HOST, reserved=WRITE_PROTECT_RESERVED
    )


def read_pool() -> SenderPool:
    """4 threads, at most 2 in flight per host; never a write thread."""
    return SenderPool("read", threads=READ_THREADS, per_host=READ_PER_HOST, reserved=0)


# ---------------------------------------------------------------------------------------------
# The spares
# ---------------------------------------------------------------------------------------------


class Opener(Protocol):
    def open(self, venue: Venue, host: str) -> Connection: ...


class SpareKind(StrEnum):
    GENERAL = "GENERAL"
    PROTECT = "PROTECT"


class Spares:
    """One GENERAL and one PROTECT pre-opened connection per write host (4.4)."""

    def __init__(
        self,
        opener: Opener,
        *,
        hosts: Iterable[tuple[Venue, str]],
        clock: Clock,
        max_age_s: float = SPARE_MAX_AGE_S,
    ) -> None:
        self._opener = opener
        self._venues = {host: venue for venue, host in hosts}
        self._clock = clock
        self._max_age_ns = int(max_age_s * _NS_PER_S)
        self._lock = threading.Lock()
        self._ready: dict[tuple[str, SpareKind], Connection] = {}
        self._opening: set[tuple[str, SpareKind]] = set()
        self._stopping = threading.Event()
        self._maintainer: threading.Thread | None = None
        if len(SpareKind) != SPARES_PER_WRITE_HOST:
            raise ValueError("spare count refused")

    def start(self, *, maintain: bool = True) -> None:
        """Open every spare; with ``maintain``, replace aged, stale or missing ones every 1 s."""
        self.refresh()
        if maintain and self._maintainer is None:
            self._maintainer = threading.Thread(
                target=self._maintain, name="sbox-spares", daemon=True
            )
            self._maintainer.start()

    def _maintain(self) -> None:
        while not self._stopping.wait(SPARE_REFRESH_S):
            self.refresh()

    def ready(self, host: str, kind: SpareKind) -> bool:
        with self._lock:
            return (host, kind) in self._ready

    def _usable(self, connection: Connection) -> bool:
        age = self._clock.monotonic_ns() - connection.opened_ns
        return age < self._max_age_ns and not connection.stale()

    def refresh(self) -> None:
        """Close aged or stale spares and start a handshake for every missing one.

        Each spare is judged and removed under the lock, one slot at a time, so a spare that a
        write has taken (and may be writing on) is never judged or closed here: this pass closes
        only the connections it removed itself.
        """
        with self._lock:
            slots = list(self._ready)
        removed: list[Connection] = []
        for slot in slots:
            with self._lock:
                connection = self._ready.get(slot)
                if connection is None or self._usable(connection):
                    continue
                del self._ready[slot]
            removed.append(connection)
        for connection in removed:
            connection.close()
        for host in self._venues:
            for kind in SpareKind:
                self._refill(host, kind)

    def take(self, host: str, *, protect: bool) -> Connection | None:
        """A usable spare for one write, or None (the write opens its own at once)."""
        kinds = (SpareKind.PROTECT, SpareKind.GENERAL) if protect else (SpareKind.GENERAL,)
        for kind in kinds:
            with self._lock:
                connection = self._ready.pop((host, kind), None)
            if connection is None:
                continue
            self._refill(host, kind)  # the replacement handshake starts now, not after the write
            if self._usable(connection):
                return connection
            connection.close()
        return None

    def _refill(self, host: str, kind: SpareKind) -> None:
        slot = (host, kind)
        with self._lock:
            if (
                self._stopping.is_set()
                or host not in self._venues
                or slot in self._ready
                or slot in self._opening
            ):
                return
            self._opening.add(slot)
        threading.Thread(
            target=self._open, args=(slot,), name=f"sbox-spare-{kind.value}", daemon=True
        ).start()

    def _open(self, slot: tuple[str, SpareKind]) -> None:
        host, _ = slot
        connection: Connection | None
        try:
            connection = self._opener.open(self._venues[host], host)
        except ConnectError:
            connection = None
        with self._lock:
            self._opening.discard(slot)
            if connection is not None and not self._stopping.is_set():
                self._ready[slot] = connection
                connection = None
        if connection is not None:
            connection.close()

    def stop(self) -> None:
        self._stopping.set()
        with self._lock:
            ready = list(self._ready.values())
            self._ready.clear()
        for connection in ready:
            connection.close()


# ---------------------------------------------------------------------------------------------
# gate.write and signed reads
# ---------------------------------------------------------------------------------------------


class GateDispatcher:
    """gate.write's Dispatcher: sign with the SI4 key, send once on a single-use connection."""

    def __init__(
        self,
        *,
        keys: KeySource,
        opener: Opener,
        spares: Spares | None,
        pool: SenderPool,
        nonces: Nonces,
        timeout_s: float = REQUEST_TIMEOUT_S,
        body_cap: int = RESPONSE_BODY_CAP_BYTES,
    ) -> None:
        self._keys = keys
        self._opener = opener
        self._spares = spares
        self._pool = pool
        self._nonces = nonces
        self._timeout = timeout_s
        self._cap = body_cap

    def ready(self, venue: Venue) -> bool:
        return self._keys.key(venue) is not None

    def send(
        self,
        venue: Venue,
        request: CanonicalRequest,
        *,
        sign_basis_ms: int,
        protect: bool,
    ) -> Delivered | Undelivered:
        try:
            return self._pool.run(
                request.host,
                protect=protect,
                work=lambda: self._send(venue, request, sign_basis_ms, protect=protect),
                venue=venue,
            )
        except PoolStoppedError:
            return Undelivered(FaultPhase.CONNECT)  # sbox is stopping: nothing left

    def send_protected(
        self,
        venue: Venue,
        request: CanonicalRequest,
        *,
        sign_basis_ms: int,
        permit: ProtectedPermit,
    ) -> Delivered | Undelivered:
        """Consume the one-shot authorization on the worker, immediately before signing."""
        try:
            return self._pool.run(
                request.host,
                protect=True,
                work=lambda: self._send(venue, request, sign_basis_ms, protect=True, permit=permit),
                venue=venue,
            )
        except PoolStoppedError:
            return Undelivered(FaultPhase.CONNECT)
        finally:
            permit.retire()

    def _send(
        self,
        venue: Venue,
        request: CanonicalRequest,
        basis_ms: int,
        *,
        protect: bool,
        permit: ProtectedPermit | None = None,
    ) -> Delivered | Undelivered:
        if request.kind is not Kind.WRITE:
            return Undelivered(FaultPhase.CONNECT)
        key = self._keys.key(venue)
        if key is None:
            return Undelivered(FaultPhase.CONNECT)
        if permit is not None and not permit.consume(venue, request):
            return Undelivered(FaultPhase.CONNECT)
        try:
            signed = sign_request(venue, request, key, basis_ms=basis_ms, nonces=self._nonces)
        except (SigningRefusedError, VaultError):
            return Undelivered(FaultPhase.CONNECT)
        connection = (
            self._spares.take(request.host, protect=protect) if self._spares is not None else None
        )
        if connection is None:
            try:
                connection = self._opener.open(venue, request.host)
            except ConnectError:
                return Undelivered(FaultPhase.CONNECT)
        return connection.exchange(signed, timeout_s=self._timeout, body_cap=self._cap)


class SignedReader:
    """Signed reads (gate.read, sbox's own reads) on the read pool, each on a fresh connection."""

    def __init__(
        self,
        *,
        keys: KeySource,
        opener: Opener,
        pool: SenderPool,
        nonces: Nonces,
        timeout_s: float = REQUEST_TIMEOUT_S,
        body_cap: int = RESPONSE_BODY_CAP_BYTES,
    ) -> None:
        self._keys = keys
        self._opener = opener
        self._pool = pool
        self._nonces = nonces
        self._timeout = timeout_s
        self._cap = body_cap

    def ready(self, venue: Venue) -> bool:
        return self._keys.key(venue) is not None

    def read(
        self, venue: Venue, request: CanonicalRequest, *, sign_basis_ms: int
    ) -> Delivered | Undelivered:
        """One signed read; a WRITE row is never sent here (CONNECT: zero bytes)."""
        if request.kind is not Kind.READ:
            return Undelivered(FaultPhase.CONNECT)
        try:
            return self._pool.run(
                request.host,
                protect=False,
                work=lambda: self._read(venue, request, sign_basis_ms),
                venue=venue,
            )
        except PoolStoppedError:
            return Undelivered(FaultPhase.CONNECT)

    def read_catalog(
        self,
        venue: Venue,
        request: CanonicalRequest,
        *,
        sign_basis_ms: int,
        body_cap_bytes: int | None,
    ) -> Delivered | Undelivered:
        """One internal catalog GET at its measured bound; unknown capacity sends no bytes."""
        if (
            type(body_cap_bytes) is not int
            or body_cap_bytes <= 0
            or request.kind is not Kind.READ
            or request.method != "GET"
            or request.body
            or (venue, request.segment, request.host, request.path) not in _CATALOG_READS
        ):
            return Undelivered(FaultPhase.CONNECT)
        try:
            return self._pool.run(
                request.host,
                protect=False,
                work=lambda: self._read(
                    venue, request, sign_basis_ms, body_cap_bytes=body_cap_bytes
                ),
                venue=venue,
            )
        except PoolStoppedError:
            return Undelivered(FaultPhase.CONNECT)

    def _read(
        self,
        venue: Venue,
        request: CanonicalRequest,
        basis_ms: int,
        *,
        body_cap_bytes: int | None = None,
    ) -> Delivered | Undelivered:
        key = self._keys.key(venue)
        if key is None:
            return Undelivered(FaultPhase.CONNECT)
        try:
            signed = sign_request(venue, request, key, basis_ms=basis_ms, nonces=self._nonces)
            # Snapshot the SAME successfully used resource while this pool job owns key use.
            signing_fingerprint = key.fingerprint_sha256 if isinstance(key, SigningKey) else None
            signing_generation = key.load_generation
            connection = self._opener.open(venue, request.host)
        except (SigningRefusedError, VaultError, ConnectError):
            return Undelivered(FaultPhase.CONNECT)
        answer = connection.exchange(
            signed,
            timeout_s=self._timeout,
            body_cap=self._cap if body_cap_bytes is None else body_cap_bytes,
        )
        if isinstance(answer, Delivered):
            # Bind metadata to the exact opaque key used above, not the response or a
            # separately loaded key. HMAC uses the signed response's account UID.
            return replace(
                answer,
                signing_fingerprint_sha256=signing_fingerprint,
                signing_load_generation=signing_generation,
                signing_source=key,
            )
        return answer
