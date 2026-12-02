"""MV17/MV18: the face records and ports every keyless trade face shares (Binance, Bybit, OKX).

Owner document: .cache/mv-design/PLAN.md tasks MV17 and MV18 (the trade faces "send through the
    SafeBox" with the P5 durable context; the review finding: ONE durable producer, the service's
    ``StoreDispatchContexts``, feeds every face, so the records are not copied per face); P5
    AMENDMENT 5 and E8/E11 (the durable TX2 context the keyless face rebuilds and hashes).
Filled in: multi-venue tasks MV17 and MV18 (moved here from
    trader/adapters/binance/trade_face.py with PR52's ``send_by_ns`` send cutoff; the Bybit/OKX
    copies in gate_face.py are gone).

These are DATA and seams, never authentication, commit or permission proofs by themselves. The
face that receives a ``DispatchContext`` still rebuilds the frame with its ONE builder and refuses
it unless the rebuild hashes to ``gate_request_sha256``.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from trader_domain.exec_ids import DispatchKey
from trader_domain.guard_wire import GateEnvelope, GateOutcome, WriteRequest
from trader_domain.venue_amend import DurableAmendContext
from trader_domain.venue_models import VenueScope
from trader_domain.venue_write_binding import WriteRow
from trader_domain.venues import InstrumentKey


@dataclass(frozen=True, slots=True)
class RegistryBinding:
    row: WriteRow
    registry_sha256: str


class RegistrySource(Protocol):
    async def row(self, endpoint_id: str, *, deadline_ns: int) -> RegistryBinding | None: ...


@dataclass(frozen=True, slots=True)
class RegistryInput:
    """Explicit composition input, never an approval or runtime registry proof."""

    source: RegistrySource | None
    pin: str | None


@dataclass(frozen=True, slots=True)
class DispatchContext:
    """Existing dispatch context DATA; the owner must supply actual durable tx2 facts.

    ``stored_request`` is the canonical gate.write frame TX1 stored (the service decodes it from
    the dispatch row and checks it against ``gate_request_sha256``). A face reads only frame
    facts that are part of the hashed params from it (the OKX ``expTime``), so a wrong value
    cannot pass the rebuild-and-hash check. ``amendment`` is the Binance amend context.

    ``send_by_ns`` is the stored row's send cutoff (dispatch.send_window: the last signing
    time the stored horizon covers minus the gate write timeout). The gate may sign up to its
    timeout after it receives the frame (AMENDMENT 5), so the frame must reach it BEFORE this
    local monotonic time; the face bounds its whole preflight and the frame write by it.
    """

    key: DispatchKey
    scope: VenueScope
    instrument: InstrumentKey
    request_id: str
    client_id: str
    envelope: GateEnvelope | None
    gate_request_sha256: str
    send_by_ns: int
    amendment: DurableAmendContext | None = None
    stored_request: WriteRequest | None = None


class DispatchContextSource(Protocol):
    async def context(self, key: DispatchKey, *, deadline_ns: int) -> DispatchContext | None: ...


class BeforeSend(Protocol):
    """One bound local reservation consumed before the first frame byte."""

    @property
    def consumed(self) -> bool: ...

    def consume(self, data: bytes) -> None: ...


OutcomeObserver = Callable[[GateOutcome], None]


class GateWriter(Protocol):
    """No frame byte leaves at or after ``send_by_ns``; the reply wait ends at deadline_ns."""

    async def write(
        self,
        request: WriteRequest,
        *,
        send_by_ns: int,
        deadline_ns: int,
        before_send: BeforeSend | None = None,
        on_outcome: OutcomeObserver | None = None,
    ) -> GateOutcome: ...
