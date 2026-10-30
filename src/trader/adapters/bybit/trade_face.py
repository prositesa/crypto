"""MV17: the Bybit V5 linear trade face (VenueWrites) behind the venue licence and the SafeBox.

Owner document: .cache/mv-design/PLAN.md task MV17 (trade face, write table, outcome classes,
    budget lanes, "Every write is NOT_SENT without VenueLicence(BYBIT)") and section 4.6 (the
    licence); P5 AMENDMENT 5 (core is keyless; the SafeBox's BY-* rows build and sign).
Filled in: multi-venue task MV17.

The face is the shared keyless core (trader/adapters/base/gate_face.py) with the Bybit half:
the ONE frame builder ``trader_domain.bybit_write``, the write table ``trade_endpoints``, the E1
table ``outcomes.classify_bybit_write`` and the latch (a 403 stops writes for 600 s; a HALT code
stops them until a new composition). Bybit acknowledges asynchronously (ASYNC_ACCEPT): an ACCEPTED
answer is ACCEPTED_PENDING until the order stream or a query by orderLinkId confirms, and the face
never returns a snapshot, so an acknowledgement can never be taken for a fill (MV-M45).

Amend and margin type are refused locally (NOT_SENT): entries are IOC and never rest, and the
margin mode is account setup (MV22). Nothing here holds a key, signs, or opens a connection.
"""

from fractions import Fraction
from typing import Final

from trader.adapters.base.face_context import (
    DispatchContext,
    DispatchContextSource,
    GateWriter,
    RegistryInput,
)
from trader.adapters.base.gate_face import (
    GateFaceCore,
    PriceBandSource,
    VenueCodec,
    WriteLaneSource,
    build_frame,
)
from trader.adapters.base.license import VenueLicensing
from trader.adapters.base.write_lanes import LaneSpec
from trader.adapters.bybit.outcomes import bybit_write_latch, classify_bybit_write
from trader.adapters.bybit.trade_endpoints import WRITE_TABLE
from trader_domain import bybit_write
from trader_domain.clock import Clock
from trader_domain.guard_wire import WriteRequest
from trader_domain.linear_write import NativeRequest
from trader_domain.venue_models import (
    AckSemantics,
    AlgoRequest,
    AmendRequest,
    CancelRequest,
    CapabilityStatus,
    ConditionalStore,
    MarginModeScope,
    OrderRequest,
    SettingRequest,
    VenueAlgo,
    VenueCapabilities,
    VenueConfig,
    VenueOrder,
    VenueResult,
    VenueScope,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_write_binding import WriteOperation, WriteRow
from trader_domain.venues import VenueId

_HALF: Final = Fraction(1, 2)
WRITE_LANES: Final = {
    bybit_write.ORDER_CREATE: LaneSpec(10, 1, _HALF),
    bybit_write.ORDER_CANCEL: LaneSpec(10, 1, Fraction(0)),
    bybit_write.TRADING_STOP: LaneSpec(10, 1, Fraction(0)),
    bybit_write.SET_LEVERAGE: LaneSpec(10, 1, Fraction(0)),
}
"""MV17 per-UID lanes (DOC rate-limit): create 10/s with 50 % reserved for reduce-only orders;
cancel 10/s (a cancel is always reducing); the position settings (trading-stop, set-leverage)
10/s. Batch writes are never built (the 20-or-10 batch size stays UNVERIFIED)."""


def _build(
    operation: WriteOperation, request: NativeRequest, context: DispatchContext
) -> WriteRequest:
    return build_frame(bybit_write.build_write_request, operation, request, context)


CODEC: Final = VenueCodec(
    venue=VenueId.BYBIT,
    segment=bybit_write.SEGMENT,
    endpoint=bybit_write.endpoint_for,
    build=_build,
    classify_sent=classify_bybit_write,
    latch=bybit_write_latch,
)


def capabilities(scope: VenueScope) -> VenueCapabilities:
    """What the Bybit face declares (UNPROVEN facts stay False until the venue's drill)."""
    return VenueCapabilities(
        scope=scope,
        algo_query_by_id=True,
        close_position_stop=CapabilityStatus.REFUSED,
        amend=False,
        margin_mode_scope=MarginModeScope.ACCOUNT,
        ack_semantics=AckSemantics.ASYNC_ACCEPT,
        attached_stop=False,
        conditional_store=ConditionalStore.SAME_STORE,
        price_band=True,
    )


class BybitTradeFace:
    """One LIVE-book Bybit linear account; only the service composes production ports."""

    def __init__(  # noqa: PLR0913 - every producer explicit, none defaulted
        self,
        scope: VenueScope,
        clock: Clock,
        *,
        rows: tuple[WriteRow, ...] | None,
        gate: GateWriter | None,
        registry: RegistryInput | None,
        contexts: DispatchContextSource | None,
        lanes: WriteLaneSource | None,
        licensing: VenueLicensing | None,
        bands: PriceBandSource | None,
    ) -> None:
        self._core = GateFaceCore(
            CODEC,
            scope,
            clock,
            rows=rows,
            gate=gate,
            registry=registry,
            contexts=contexts,
            lanes=lanes,
            licensing=licensing,
            bands=bands,
        )

    @property
    def scope(self) -> VenueScope:
        return self._core.scope

    @property
    def halted(self) -> bool:
        return self._core.halted

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        outcome = await self._core.run(WriteOperation.ORDER_NEW, token, request, deadline_ns)
        return VenueResult(outcome, None)

    async def submit_algo(
        self, token: DispatchToken, request: AlgoRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        outcome = await self._core.run(WriteOperation.ALGO_NEW, token, request, deadline_ns)
        return VenueResult(outcome, None)

    async def cancel_order(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        outcome = await self._core.run(WriteOperation.ORDER_CANCEL, token, request, deadline_ns)
        return VenueResult(outcome, None)

    async def cancel_algo(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        outcome = await self._core.run(WriteOperation.ALGO_CANCEL, token, request, deadline_ns)
        return VenueResult(outcome, None)

    async def amend_order(
        self, token: DispatchToken, request: AmendRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        outcome = await self._core.run(WriteOperation.ORDER_AMEND, token, request, deadline_ns)
        return VenueResult(outcome, None)

    async def set_leverage(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        outcome = await self._core.run(WriteOperation.LEVERAGE, token, request, deadline_ns)
        return VenueResult(outcome, None)

    async def set_margin_type(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        outcome = await self._core.run(WriteOperation.MARGIN_TYPE, token, request, deadline_ns)
        return VenueResult(outcome, None)


def default_rows() -> tuple[WriteRow, ...]:
    """The face's write table (the composition passes it; no row is invented elsewhere)."""
    return WRITE_TABLE
