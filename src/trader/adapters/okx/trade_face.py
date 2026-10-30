"""MV18: the OKX V5 swap trade face (VenueWrites) behind the venue licence and the SafeBox.

Owner document: .cache/mv-design/PLAN.md task MV18 (trade face, write table, outcome classes,
    "Every write is NOT_SENT without VenueLicence(OKX)") and section 4.6 (the licence); P5
    AMENDMENT 5 (core is keyless; the SafeBox's OK-* rows build and sign).
Filled in: multi-venue task MV18.

The shared keyless core (trader/adapters/base/gate_face.py) with the OKX half: the ONE frame
builder ``trader_domain.okx_write`` (the expTime header is the one TX1 stored in the hashed frame
the durable context carries), the write table ``trade_endpoints``, the E1 table
``outcomes.classify_okx_write`` (per-item sCode) and the HALT latch. The order's px is checked
against [sellLmt, buyLmt] before RPC (M18-4).

Amend and margin type are refused locally (NOT_SENT). Nothing here holds a key or signs.
"""

import re
from typing import Final

from trader.adapters.base.face_context import (
    DispatchContext,
    DispatchContextSource,
    GateWriter,
    RegistryInput,
)
from trader.adapters.base.gate_face import (
    GateFaceCore,
    GateFaceRefusedError,
    PriceBandSource,
    VenueCodec,
    WriteLaneSource,
    build_frame,
)
from trader.adapters.base.license import VenueLicensing
from trader.adapters.okx.outcomes import classify_okx_write, okx_write_latch
from trader.adapters.okx.trade_endpoints import WRITE_TABLE
from trader_domain import okx_write
from trader_domain.clock import Clock
from trader_domain.contract_family import QuantityUnit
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

_EXPIRY_PARAM: Final = "expTime"
_EXPIRY_TEXT: Final = re.compile(r"[1-9][0-9]{0,18}")


def stored_expiry_ms(context: DispatchContext) -> int | None:
    """The expTime TX1 stored in the hashed frame (None when the frame has none).

    It is read from the stored canonical frame, never a separate field: the rebuilt frame must
    still hash to gate_request_sha256, so a wrong value is refused before RPC.
    """
    stored = context.stored_request
    if stored is None:
        return None
    value = stored.params.get(_EXPIRY_PARAM)
    if value is None:
        return None
    if type(value) is not str or _EXPIRY_TEXT.fullmatch(value) is None:
        raise GateFaceRefusedError("TRADE_STORED_EXPIRY_REFUSED")
    return int(value)


def _build(
    operation: WriteOperation, request: NativeRequest, context: DispatchContext
) -> WriteRequest:
    return build_frame(
        okx_write.build_write_request,
        operation,
        request,
        context,
        not_after_ms=stored_expiry_ms(context),
    )


CODEC: Final = VenueCodec(
    venue=VenueId.OKX,
    segment=okx_write.SEGMENT,
    endpoint=okx_write.endpoint_for,
    build=_build,
    classify_sent=classify_okx_write,
    latch=okx_write_latch,
)


def capabilities(scope: VenueScope) -> VenueCapabilities:
    """What the OKX face declares (UNPROVEN facts stay False until the venue's drill)."""
    return VenueCapabilities(
        scope=scope,
        algo_query_by_id=True,
        close_position_stop=CapabilityStatus.UNVERIFIED,
        amend=False,
        margin_mode_scope=MarginModeScope.PER_ORDER,
        ack_semantics=AckSemantics.ASYNC_ACCEPT,
        attached_stop=False,
        conditional_store=ConditionalStore.SEPARATE_ALGO,
        qty_unit=QuantityUnit.CONTRACT_LINEAR,
        price_band=True,
    )


class OkxTradeFace:
    """One LIVE-book OKX swap account; only the service composes production ports."""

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
