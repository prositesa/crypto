"""FN1's read-only adapter for kernel-identified portal requests.

The Core server owns framing/request decoding and native SO_PEERCRED. V2
carries the native InstrumentKey; original Universe bindings resolve it without
guessing or overwriting their reference mapping. The V1 entry remains explicit
about its missing context. This adapter has
no account getter, lease, order, authority, network client or financial writer.
"""

from typing import cast

from trader.marketdata.candles_read import CandleReadService, CandleReadUnavailableError
from trader_domain.admin_wire import (
    PORTAL_READ_VERBS,
    PORTAL_VERB_SPECS,
    MarketCandlesRequest,
    PortalReadReply,
    PortalRefusalCode,
    PortalRefusedReply,
    PortalReply,
    PortalRequest,
    PortalVerb,
    Row,
    encode_portal_reply,
)
from trader_domain.health_wire import WireError
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.portal_candle_reads import RateCapped
from trader_domain.portal_market_wire import (
    MarketCandlesRefusedV2,
    MarketCandlesReplyV2,
    MarketCandlesRequestV2,
    MarketCandlesResponseV2,
    encode_market_reply,
    validate_market_response,
)
from trader_domain.portal_rows import candle_row, validate_rows
from trader_domain.venues import InstrumentKey


def _refused(request: PortalRequest, code: PortalRefusalCode) -> PortalRefusedReply:
    return PortalRefusedReply(v=1, request_id=request.request_id, verb="refused", code=code)


class PortalReadApi:
    """One composed chart-read service shared by every admitted request."""

    def __init__(self, candles: CandleReadService) -> None:
        self._candles = candles

    async def handle_market_v2(
        self, uid: int, request: MarketCandlesRequestV2, *, deadline_ns: int
    ) -> MarketCandlesResponseV2:
        """Only the original portal peer can issue this closed DATA read shape."""
        refusal: PortalRefusalCode | None = None
        result = None
        if type(uid) is not int or uid not in PORTAL_VERB_SPECS[PortalVerb.MARKET_CANDLES].peers:
            refusal = PortalRefusalCode.PEER_REFUSED
        else:
            try:
                result = await self._candles.read_explicit(request, deadline_ns=deadline_ns)
            except (CandleReadUnavailableError, TimeoutError):
                refusal = PortalRefusalCode.UNAVAILABLE
            except MarketRestError as error:
                refusal = (
                    PortalRefusalCode.RATE_CAPPED
                    if error.fault is MarketRestFault.BUDGET_REFUSED
                    else PortalRefusalCode.UNAVAILABLE
                )
            except ValueError:
                refusal = PortalRefusalCode.BAD_REQUEST
        if isinstance(result, RateCapped):
            refusal = PortalRefusalCode.RATE_CAPPED
        if refusal is not None:
            return MarketCandlesRefusedV2(
                v=2, request_id=request.request_id, verb="refused", code=refusal
            )
        if result is None or isinstance(result, RateCapped):
            raise RuntimeError("the candle read produced no result")
        rows = tuple(candle_row(candle) for candle in result.candles)
        reply = MarketCandlesReplyV2(
            v=2,
            request_id=request.request_id,
            verb="market.candles",
            instrument=request.instrument,
            tf=request.tf,
            before_ms=request.before_ms,
            limit=request.limit,
            as_of_utc_ns=result.as_of_utc_ns,
            rows=cast("tuple[Row, ...]", rows),
        )
        try:
            validate_market_response(request, reply)
            encode_market_reply(reply)
        except WireError:
            return MarketCandlesRefusedV2(
                v=2, request_id=request.request_id, verb="refused", code=PortalRefusalCode.LIMIT
            )
        return reply

    async def handle(
        self,
        uid: int,
        request: PortalRequest,
        *,
        instrument: InstrumentKey | None,
        deadline_ns: int,
    ) -> PortalReply:
        """The UID comes from the server's native peer check, never request JSON.

        Unsupported reads explicitly remain unavailable. Non-read verbs are
        refused here; the existing manual/safe-box owners retain their effects.
        Cancellation and unexpected source errors propagate to the owning server.
        """
        verb = PortalVerb(request.verb)
        if type(uid) is not int or uid not in PORTAL_VERB_SPECS[verb].peers:
            return _refused(request, PortalRefusalCode.PEER_REFUSED)
        if verb not in PORTAL_READ_VERBS:
            return _refused(request, PortalRefusalCode.BAD_REQUEST)
        if not isinstance(request, MarketCandlesRequest) or instrument is None:
            return _refused(request, PortalRefusalCode.UNAVAILABLE)
        return await self._read(instrument, request, deadline_ns)

    async def _read(
        self, instrument: InstrumentKey, request: MarketCandlesRequest, deadline_ns: int
    ) -> PortalReply:
        try:
            result = await self._candles.read(instrument, request, deadline_ns=deadline_ns)
        except (CandleReadUnavailableError, TimeoutError):
            return _refused(request, PortalRefusalCode.UNAVAILABLE)
        except MarketRestError as error:
            code = (
                PortalRefusalCode.RATE_CAPPED
                if error.fault is MarketRestFault.BUDGET_REFUSED
                else PortalRefusalCode.UNAVAILABLE
            )
            return _refused(request, code)
        except ValueError:
            return _refused(request, PortalRefusalCode.BAD_REQUEST)
        if isinstance(result, RateCapped):
            return _refused(request, PortalRefusalCode.RATE_CAPPED)
        rows = tuple(candle_row(candle) for candle in result.candles)
        validate_rows(PortalVerb.MARKET_CANDLES, rows)
        reply = PortalReadReply(
            v=1,
            request_id=request.request_id,
            verb="market.candles",
            as_of_utc_ns=result.as_of_utc_ns,
            rows=cast("tuple[Row, ...]", rows),
        )
        try:
            encode_portal_reply(reply)
        except WireError:
            return _refused(request, PortalRefusalCode.LIMIT)
        return reply


class PortalReadDispatcher:
    """A concrete CoreServer read owner, shared across all native portal peers.

    Composition supplies the original service and its finite handler budget.
    One deadline is derived at admission from that service's injected Clock;
    no instrument selection, clock or authority comes from external globals.
    """

    def __init__(self, candles: CandleReadService, *, request_wait_ns: int) -> None:
        if type(request_wait_ns) is not int or not 0 < request_wait_ns <= 2**63 - 1:
            raise ValueError("the server request budget must be positive integer nanoseconds")
        self._candles, self._request_wait_ns = candles, request_wait_ns
        self._api = PortalReadApi(candles)

    async def handle_market_v2(
        self, uid: int, request: MarketCandlesRequestV2
    ) -> MarketCandlesResponseV2:
        deadline = self._candles.deadline_after(self._request_wait_ns)
        admitted = deadline - self._request_wait_ns
        reply = await self._api.handle_market_v2(uid, request, deadline_ns=deadline)
        if not self._candles.completion_current(admitted, deadline):
            return MarketCandlesRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=PortalRefusalCode.UNAVAILABLE,
            )
        return reply
