"""The venue IO half of one sbox run (task SI5): sbx composes it when the vault holds a key.

Owner document: .cache/si-design/PLAN.md task SI5 and 4.4 "The sender": the TLS connector to the
egress.toml hosts, the GENERAL/PROTECT spares of every write host, the write pool (12 threads,
3 per host, 2 for PROTECT) and the read pool (4, 2 per host), the gate.write dispatcher, the
signed reader of gate.read, the keyless time probe of the exchange clocks, and the private
sessions of all four venues (with sbox's own listenKeys) relayed to stream.attach. With no key
source every part is a fail-closed stand-in: gate.write answers NOT_READY(KEY_MISSING) from
NoDispatcher, gate.read NOT_READY(KEY_MISSING) before any byte, and no probe runs.
"""

from __future__ import annotations

import ssl
import threading
from typing import TYPE_CHECKING

from trader_safebox.gate.http import Connector, Origins, venue_context
from trader_safebox.gate.senders import (
    WRITE_HOSTS,
    CatalogReader,
    GateDispatcher,
    KeySource,
    Nonces,
    SenderPool,
    SignedReader,
    Spares,
    VaultKeys,
    VenueKey,
    read_pool,
    write_pool,
)
from trader_safebox.gate.server import Delivered, Dispatcher, Events, Undelivered
from trader_safebox.gate.timeprobe import TimeProbe
from trader_safebox.gate.websock import Streams, private_streams
from trader_safebox.wire import FaultPhase, Venue

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_safebox.gate.clock import ExchangeClocks
    from trader_safebox.gate.relay import Relay
    from trader_safebox.gate.verbs import Reader
    from trader_safebox.gate.weight import WeightBook
    from trader_safebox.vault.clock import Clock
    from trader_safebox.vault.prepared import PreparedKeySource
    from trader_safebox.venues import CanonicalRequest

TlsContext = ssl.SSLContext
"""The TLS context type of the venue connections (venue_context() in production)."""


class NoReader:
    """No key: every gate.read is NOT_READY(KEY_MISSING) before any byte."""

    def ready(self, venue: Venue) -> bool:  # noqa: ARG002 - the seam's signature
        return False

    def read(
        self,
        venue: Venue,  # noqa: ARG002
        request: CanonicalRequest,  # noqa: ARG002
        *,
        sign_basis_ms: int,  # noqa: ARG002
    ) -> Delivered | Undelivered:
        return Undelivered(FaultPhase.CONNECT)

    def read_catalog(
        self,
        venue: Venue,  # noqa: ARG002
        request: CanonicalRequest,  # noqa: ARG002
        *,
        sign_basis_ms: int,  # noqa: ARG002
        body_cap_bytes: int | None,  # noqa: ARG002
    ) -> Delivered | Undelivered:
        return Undelivered(FaultPhase.CONNECT)


class KeyIoError(RuntimeError):
    """A fixed diagnostic; actual failed resource owners remain retained by VenueIo."""


def _deadlines(clock: Clock, operation_ns: int, retirement_ns: int) -> None:
    if (
        type(operation_ns) is not int
        or type(retirement_ns) is not int
        or operation_ns <= clock.monotonic_ns()
        or retirement_ns < operation_ns
    ):
        raise KeyIoError("KEY_IO_DEADLINE_UNAVAILABLE")


class StreamPreparation:
    """Own the original candidate sessions, quarantined until the actual handoff."""

    def __init__(
        self,
        owner: VenueIo,
        venue: Venue,
        streams: Streams,
        *,
        operation_deadline_ns: int,
        retirement_deadline_ns: int,
    ) -> None:
        self._owner = owner
        self.venue = venue
        self.streams = streams
        self._operation = operation_deadline_ns
        self._retirement = retirement_deadline_ns
        self._transferred = False
        self._closed = False
        self.retained_failure: BaseException | None = None

    def wait_authenticated(
        self, *, operation_deadline_ns: int, retirement_deadline_ns: int
    ) -> None:
        if (
            self._closed
            or operation_deadline_ns != self._operation
            or retirement_deadline_ns != self._retirement
        ):
            raise KeyIoError("KEY_STREAM_DEADLINE_CHANGED")
        _deadlines(self._owner._clock, self._operation, self._retirement)  # noqa: SLF001 -- Same cohesive resource ownership unit.
        live = self.streams.liveness
        if live is None:
            raise KeyIoError("KEY_STREAM_AUTH_UNAVAILABLE")
        try:
            live.wait_authenticated(clock=self._owner._clock, deadline_ns=self._operation)  # noqa: SLF001 -- Same cohesive resource ownership unit.
        except BaseException as error:
            if self.retained_failure is None:
                failure = live.failure
                self.retained_failure = failure if failure is not None else error
            if not isinstance(error, Exception):
                raise
            raise KeyIoError("KEY_STREAM_AUTH_INCOMPLETE") from None

    def close(self, *, retirement_deadline_ns: int) -> None:
        if retirement_deadline_ns != self._retirement:
            raise KeyIoError("KEY_STREAM_DEADLINE_CHANGED")
        if self._transferred or self._closed:
            return
        try:
            self.streams.retire(
                self.venue,
                clock=self._owner._clock,  # noqa: SLF001 -- Same resource owner clock.
                deadline_ns=self._retirement,
            )
        except BaseException as error:
            if self.retained_failure is None:
                self.retained_failure = error
            if not isinstance(error, Exception):
                raise
            raise KeyIoError("KEY_STREAM_RETIREMENT_INCOMPLETE") from None
        self._closed = True
        with self._owner._resource_lock:  # noqa: SLF001 -- Same cohesive resource ownership unit.
            self._owner._preparations.discard(self)  # noqa: SLF001 -- Same cohesive resource ownership unit.


class KeyIoHold:
    """Admission/drain of the same pools and cache; never a compensating rollback."""

    def __init__(
        self,
        owner: VenueIo,
        venue: Venue,
        keys: VaultKeys,
        pools: tuple[SenderPool, SenderPool],
        *,
        operation_deadline_ns: int,
        retirement_deadline_ns: int,
    ) -> None:
        self._owner = owner
        self.venue = venue
        self._keys = keys
        self._requested_pools = pools
        self._pools: list[SenderPool] = []
        self._operation = operation_deadline_ns
        self._retirement = retirement_deadline_ns
        self._previous: VenueKey | None = None
        self._published: VenueKey | None = None
        self._keys_held = False
        self._publication_attempted = False
        self._installed = False
        self._committed = False
        self._closed = False
        self.retained_failure: BaseException | None = None

    def _remember(self, error: BaseException) -> None:
        if self.retained_failure is None:
            self.retained_failure = error

    def _begin(self) -> None:
        self._previous = self._keys.begin_handoff(self.venue)
        self._keys_held = True
        for pool in self._requested_pools:
            pool.hold(self.venue)
            self._pools.append(pool)
        self._drain(self._operation)

    def _drain(self, deadline_ns: int) -> None:
        for pool in self._pools:
            pool.drain(self.venue, clock=self._owner._clock, deadline_ns=deadline_ns)  # noqa: SLF001 -- Same cohesive resource ownership unit.
        if self._keys_held:
            self._keys.drain_handoff(
                self.venue,
                clock=self._owner._clock,  # noqa: SLF001 -- Same resource owner clock.
                deadline_ns=deadline_ns,
            )

    def load_published(self) -> None:
        """Only the native Consent ACK owner calls this; it supplies no fake receipt."""
        if self._closed or self._publication_attempted:
            raise KeyIoError("KEY_IO_PUBLICATION_UNAVAILABLE")
        _deadlines(self._owner._clock, self._operation, self._retirement)  # noqa: SLF001 -- Same cohesive resource ownership unit.
        self._publication_attempted = True
        try:
            self._drain(self._operation)
            self._published = self._keys._load(self.venue)  # noqa: SLF001 -- Same native loader, outside cache lock.
            _ = self._published.api_key_id
        except BaseException as error:
            self._remember(error)
            if not isinstance(error, Exception):
                raise
            raise KeyIoError("KEY_IO_PUBLICATION_LOAD_FAILED") from None

    def commit(self, streams: StreamPreparation) -> None:
        if (
            self._closed
            or self._committed
            or self._installed
            or self._published is None
            or streams._owner is not self._owner  # noqa: SLF001 -- Same cohesive resource ownership unit.
            or streams.venue is not self.venue
            or streams._closed  # noqa: SLF001 -- Same cohesive resource ownership unit.
            or streams._transferred  # noqa: SLF001 -- Same cohesive resource ownership unit.
        ):
            raise KeyIoError("KEY_IO_HANDOFF_UNAVAILABLE")
        try:
            self._drain(self._operation)
            _deadlines(self._owner._clock, self._operation, self._retirement)  # noqa: SLF001 -- Same immutable operation clock.
            live = streams.streams.liveness
            if live is None:
                raise KeyIoError("KEY_STREAM_AUTH_UNAVAILABLE")  # noqa: TRY301 -- Same retained handoff refusal.
            live.require_authenticated()
            with self._owner._resource_lock:  # noqa: SLF001 -- Same cohesive resource ownership unit.
                previous = tuple(self._owner._streams)  # noqa: SLF001 -- Same cohesive resource ownership unit.
            for group in previous:
                self._owner._retire_group(group, self.venue, deadline_ns=self._retirement)  # noqa: SLF001 -- Same cohesive resource ownership unit.
            # Retirement never extends authority to commit after its immutable operation deadline.
            _deadlines(self._owner._clock, self._operation, self._retirement)  # noqa: SLF001 -- Same immutable operation clock.
            live = streams.streams.liveness
            if live is None:
                raise KeyIoError("KEY_STREAM_AUTH_UNAVAILABLE")  # noqa: TRY301 -- Same retained handoff refusal.
            live.require_authenticated()
            live = streams.streams.liveness
            if live is None:
                raise KeyIoError("KEY_STREAM_AUTH_UNAVAILABLE")  # noqa: TRY301 -- Refusal participates in the same retained handoff failure.
            streams.streams.bind_keys(self._keys)
            self._keys.replace_held(self.venue, self._previous, self._published)
            self._installed = True
            with self._owner._resource_lock:  # noqa: SLF001 -- Same cohesive resource ownership unit.
                self._owner._streams.append(streams.streams)  # noqa: SLF001 -- Same cohesive resource ownership unit.
            live.promote(group.liveness for group in previous if group.liveness is not None)
            if self._previous is not None:
                self._previous.close()
            self._previous = None
            self._published = None  # Cache now owns this original native holder.
            streams._transferred = True  # noqa: SLF001 -- Same cohesive resource ownership unit.
            with self._owner._resource_lock:  # noqa: SLF001 -- Same cohesive resource ownership unit.
                self._owner._preparations.discard(streams)  # noqa: SLF001 -- Same cohesive resource ownership unit.
            self._committed = True
            # promote() already transferred the actual generation floor before old owners leave.
            self._owner._prune_retired_groups()  # noqa: SLF001 -- Same bounded resource ownership unit.
            self._release()
        except BaseException as error:
            self._remember(error)
            if not isinstance(error, Exception):
                raise
            raise KeyIoError("KEY_IO_HANDOFF_INCOMPLETE") from None

    def _release(self) -> None:
        for pool in self._pools:
            pool.release(self.venue)
        if self._keys_held:
            self._keys.end_handoff(self.venue)
            self._keys_held = False
        self._closed = True
        with self._owner._resource_lock:  # noqa: SLF001 -- Same cohesive resource ownership unit.
            if self._owner._holds.get(self.venue) is self:  # noqa: SLF001 -- Same cohesive resource ownership unit.
                del self._owner._holds[self.venue]  # noqa: SLF001 -- Same cohesive resource ownership unit.

    def close(self) -> None:
        if self._closed:
            return
        if self._publication_attempted or self._installed:
            # Native publication/ACK is not undone by wiping a cache or killing protection.
            raise KeyIoError("KEY_IO_HANDOFF_RETAINED")
        try:
            self._drain(self._retirement)
            self._release()
        except BaseException as error:
            self._remember(error)
            if not isinstance(error, Exception):
                raise
            raise KeyIoError("KEY_IO_RETIREMENT_INCOMPLETE") from None

    def _terminal_close(self) -> None:
        """Only VenueIo.stop calls this after stopping its original transports/pools."""
        if self._closed:
            return
        with self._owner._resource_lock:  # noqa: SLF001 -- Same terminal resource owner.
            if not self._owner._stopping:  # noqa: SLF001 -- Actual terminal owner phase.
                raise KeyIoError("KEY_IO_RETIREMENT_UNAVAILABLE")
            groups = tuple(self._owner._streams)  # noqa: SLF001 -- Same original session owners.
            groups += tuple(item.streams for item in self._owner._preparations)  # noqa: SLF001 -- Same retained candidate owners.
        for group in groups:
            self._owner._retire_group(group, self.venue, deadline_ns=self._retirement)  # noqa: SLF001 -- Physical join before any wipe.
        self._drain(self._retirement)
        cached = (
            self._keys.remove_held(self.venue, self._previous, self._published)
            if self._keys_held
            else None
        )
        holders: list[VenueKey] = []
        for holder in (cached, self._previous, self._published):
            if holder is not None and not any(holder is prior for prior in holders):
                holders.append(holder)
        errors: list[BaseException] = []
        for holder in holders:
            try:
                holder.close()
            except BaseException as error:  # noqa: BLE001 -- Finish all physically retired holder cleanup.
                self._remember(error)
                errors.append(error)
        if errors:
            raise BaseExceptionGroup("key holder retirement incomplete", errors)
        self._previous = self._published = None
        self._release()


class VenueIo:
    """The composed venue IO half, or its fail-closed stand-ins (no key source)."""

    def __init__(  # noqa: PLR0913 - every seam explicit
        self,
        *,
        keys: KeySource | None,
        dispatcher: Dispatcher,
        probe: Callable[[Venue], None],
        origins: Origins,
        context: TlsContext | None,
        weights: WeightBook,
        relay: Relay,
        events: Events,
        clock: Clock,
    ) -> None:
        self._clock = clock
        self._resource_lock = threading.Lock()
        self._stopping = False
        self._keys = keys
        self._connector: Connector | None = None
        self._reads: SenderPool | None = None
        self._writes: SenderPool | None = None
        self._nonces: Nonces | None = None
        self._context: TlsContext | None = None
        self._origins = origins
        self._weights = weights
        self._relay = relay
        self._events = events
        self._streams: list[Streams] = []
        self._failed_retirements: set[Streams] = set()
        self._preparations: set[StreamPreparation] = set()
        self._holds: dict[Venue, KeyIoHold] = {}
        self.dispatcher: Dispatcher = dispatcher
        self.reader: Reader = NoReader()
        self.catalog_reader: CatalogReader = NoReader()
        self.probe: Callable[[Venue], None] = probe
        self._time: TimeProbe | None = None
        self._starters: list[Callable[[], None]] = []
        self._stoppers: list[Callable[[], None]] = []
        if keys is None:
            return
        tls = context or venue_context()
        connector = Connector(context=tls, origins=origins, clock=clock)
        writes, reads = write_pool(), read_pool()
        spares = Spares(connector, hosts=WRITE_HOSTS, clock=clock)
        nonces = Nonces()
        self._connector, self._reads, self._writes = connector, reads, writes
        self._nonces, self._context = nonces, tls
        self.dispatcher = GateDispatcher(
            keys=keys, opener=connector, spares=spares, pool=writes, nonces=nonces
        )
        signed_reader = SignedReader(keys=keys, opener=connector, pool=reads, nonces=nonces)
        self.reader = signed_reader
        self.catalog_reader = signed_reader
        self._time = TimeProbe(
            opener=connector, pool=reads, weights=weights, events=events, clock=clock
        )
        self.probe = self._time
        streams = private_streams(
            keys=keys,
            relay=relay,
            context=tls,
            origins=origins,
            clock=clock,
            opener=connector,
            pool=reads,
            weights=weights,
            events=events,
        )
        self._streams.append(streams)
        self._starters = [spares.start, streams.start]
        self._stoppers = [self._stop_streams, spares.stop, reads.stop, writes.stop]

    def candidate_reader(self, source: PreparedKeySource) -> SignedReader:
        if self._connector is None or self._reads is None or self._nonces is None:
            raise KeyIoError("KEY_IO_UNAVAILABLE")
        return SignedReader(
            keys=source, opener=self._connector, pool=self._reads, nonces=self._nonces
        )

    def prepare_key_streams(
        self,
        venue: Venue,
        source: PreparedKeySource,
        *,
        operation_deadline_ns: int,
        retirement_deadline_ns: int,
    ) -> StreamPreparation:
        _deadlines(self._clock, operation_deadline_ns, retirement_deadline_ns)
        if self._connector is None or self._reads is None or self._context is None:
            raise KeyIoError("KEY_IO_UNAVAILABLE")
        streams = private_streams(
            keys=source,
            relay=self._relay,
            context=self._context,
            origins=self._origins,
            clock=self._clock,
            opener=self._connector,
            pool=self._reads,
            weights=self._weights,
            events=self._events,
            venue=venue,
            quarantined=True,
            operation_deadline_ns=operation_deadline_ns,
        )
        result = StreamPreparation(
            self,
            venue,
            streams,
            operation_deadline_ns=operation_deadline_ns,
            retirement_deadline_ns=retirement_deadline_ns,
        )
        with self._resource_lock:
            if self._stopping:
                raise KeyIoError("KEY_IO_STOPPING")
            self._preparations.add(result)
        try:
            streams.start()
        except BaseException as error:
            result.retained_failure = error
            if not isinstance(error, Exception):
                raise
            raise KeyIoError("KEY_STREAM_START_INCOMPLETE") from None
        return result

    def hold_key_io(
        self, venue: Venue, *, operation_deadline_ns: int, retirement_deadline_ns: int
    ) -> KeyIoHold:
        _deadlines(self._clock, operation_deadline_ns, retirement_deadline_ns)
        keys = self._keys
        if not isinstance(keys, VaultKeys) or self._reads is None or self._writes is None:
            raise KeyIoError("KEY_IO_UNAVAILABLE")
        result = KeyIoHold(
            self,
            venue,
            keys,
            (self._reads, self._writes),
            operation_deadline_ns=operation_deadline_ns,
            retirement_deadline_ns=retirement_deadline_ns,
        )
        with self._resource_lock:
            if self._stopping:
                raise KeyIoError("KEY_IO_STOPPING")
            if venue in self._holds:
                raise KeyIoError("KEY_IO_ALREADY_HELD")
            self._holds[venue] = result
        try:
            result._begin()  # noqa: SLF001 -- Same cohesive resource ownership unit.
        except BaseException as error:
            result._remember(error)  # noqa: SLF001 -- Same cohesive resource ownership unit.
            if not isinstance(error, Exception):
                raise
            raise KeyIoError("KEY_IO_DRAIN_INCOMPLETE") from None
        return result

    def _retire_group(self, group: Streams, venue: Venue, *, deadline_ns: int) -> None:
        try:
            group.retire(venue, clock=self._clock, deadline_ns=deadline_ns)
            failure = group.liveness.failure if group.liveness is not None else None
            if failure is not None:
                raise failure  # noqa: TRY301 -- Preserve the actual joined worker error in the same HOLD.
        except BaseException:
            with self._resource_lock:
                self._failed_retirements.add(group)
            raise

    def _prune_retired_groups(self) -> None:
        """Drop only fully joined healthy owners; never active, partial or failed groups."""
        with self._resource_lock:
            kept: list[Streams] = []
            for group in self._streams:
                owners = tuple(group._threads)  # noqa: SLF001 -- Actual original thread/stop ownership.
                fully_retired = (
                    len(owners) == len(group._sessions)  # noqa: SLF001 -- An unstarted/partial group is still owned.
                    and all(
                        stop.is_set() and not thread.is_alive() for _session, stop, thread in owners
                    )
                )
                failed = group.liveness is not None and group.liveness.failure is not None
                if group in self._failed_retirements or failed or not fully_retired:
                    kept.append(group)
            self._streams = kept

    def _stop_streams(self) -> None:
        errors: list[BaseException] = []
        with self._resource_lock:
            preparations, groups = tuple(self._preparations), tuple(self._streams)
        for preparation in preparations:
            try:
                preparation.close(retirement_deadline_ns=preparation._retirement)  # noqa: SLF001 -- Same cohesive resource ownership unit.
            except BaseException as error:  # noqa: BLE001 -- Retain all owned cleanup failures, including cancellation.
                errors.append(error)
        for group in groups:
            try:
                group.stop()
            except BaseException as error:  # noqa: BLE001 -- Retain all owned cleanup failures, including cancellation.
                errors.append(error)
        if errors:
            raise BaseExceptionGroup("private stream retirement incomplete", errors)

    def attach(self, clocks: ExchangeClocks) -> None:
        if self._time is not None:
            self._time.attach(clocks)

    def start(self) -> None:
        for start in self._starters:
            start()

    def stop(self) -> None:
        with self._resource_lock:
            self._stopping = True
        errors: list[BaseException] = []
        for stop in self._stoppers:
            try:
                stop()
            except BaseException as error:  # noqa: BLE001 -- Retain all owned cleanup failures, including cancellation.
                errors.append(error)
        with self._resource_lock:
            holds = tuple(self._holds.values())
        for hold in holds:
            try:
                hold._terminal_close()  # noqa: SLF001 -- Original VenueIo.stop owns terminal drain.
            except BaseException as error:  # noqa: BLE001 -- Retain all owned cleanup failures, including cancellation.
                errors.append(error)
        if errors:
            raise BaseExceptionGroup("venue IO retirement incomplete", errors)
