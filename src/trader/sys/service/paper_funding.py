"""Owned public funding pair at one actual PAPER financial cut.

Only a current native STREAM estimate and a separately fetched latest settlement
form a pair. A REST lastFundingRate, copied DTO, guessed cadence, Special print,
stale publication or crossing settlement boundary never supplies either value.
The owner retains original reception facts; forecast UTC denotes the financial
cut after those facts are checked, rather than a new reception timestamp.
"""

# ruff: noqa: SLF001 -- Fixed original public Source/client/Clock/transport graph.

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, cast

from trader.adapters.base.transport import httpx2_transport as transport_package
from trader.admin.ctl.clock_service import (
    BinanceClockBundle,
    DurableBinanceClockBundle,
    _OwnedExchangeTime,
)
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.paper_clock_binding import (
    NativePaperMarketBundle,
    is_native_paper_market_bundle,
    native_paper_market_owned_reader,
)
from trader.risk.market_source import _market_blocked
from trader_domain.clock import NS_PER_MS, Clock, ClockOffsetSnapshot, SystemClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import DataSource, SymbolSnapshot
from trader_domain.market_quality import LinkPhase
from trader_domain.market_source import _SourceFamily
from trader_domain.paper_financial import PaperFundingForecast
from trader_domain.usdm_funding_history import UsdFundingHistoryObservation
from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment

if TYPE_CHECKING:
    from trader.adapters.base.transport.protocol import HttpTransport
    from trader.adapters.binance.client import ReadClient
    from trader.adapters.binance.market_client import BinanceMarketClient
    from trader.marketdata.session import MarketHub
    from trader.risk.memory_store import _Root


class PaperFundingUnavailableError(ValueError):
    """An original public fact or its actual ownership is unavailable."""


_SOURCE = "BINANCE_USD_M_NATIVE_STREAM_AND_SETTLEMENT"
_HISTORY_ROWS = 2


@dataclass(frozen=True, slots=True)
class _Point:
    utc_ns: int
    mono_ns: int
    clock_snapshot: ClockOffsetSnapshot
    source_root: _Root


@dataclass(frozen=True, slots=True)
class _History:
    observation: UsdFundingHistoryObservation
    next_funding_ms: int


@dataclass(frozen=True, slots=True)
class _Origin:
    source: BinanceMarketSource
    bundle: BinanceClockBundle | DurableBinanceClockBundle | NativePaperMarketBundle
    hub: MarketHub
    clock: SystemClock
    client: BinanceMarketClient
    raw: ReadClient
    transport: HttpTransport
    reader: _OwnedExchangeTime
    keys: tuple[InstrumentKey, ...]
    history: dict[InstrumentKey, _History] = field(default_factory=dict)
    active: dict[InstrumentKey, asyncio.Task[object]] = field(default_factory=dict)
    loop: list[asyncio.AbstractEventLoop] = field(default_factory=list)


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class NativePaperFundingCut:
    """DATA alone; its owner's validate judges it against the current state.

    ``periods`` holds, per selected key, the settled print time and the next
    settlement time the forecast belongs to; never a rate, mark or permission.
    """

    utc_ns: int
    mono_ns: int
    forecasts: tuple[PaperFundingForecast, ...]
    periods: tuple[tuple[int, int], ...]


def _bundle_reader(
    bundle: BinanceClockBundle | DurableBinanceClockBundle | NativePaperMarketBundle,
) -> _OwnedExchangeTime:
    if is_native_paper_market_bundle(bundle):
        try:
            return native_paper_market_owned_reader(bundle)
        except RuntimeError as exc:
            raise PaperFundingUnavailableError(
                "PAPER_FUNDING_ORIGINAL_PUBLIC_OWNERS_REQUIRED"
            ) from exc
    return cast("BinanceClockBundle | DurableBinanceClockBundle", bundle)._reader


def _transport_state(transport: object) -> tuple[Clock, bool]:
    """The transport's clock and closed flag, read by the transport package's own readonly
    role: no concrete transport class is imported or named outside its package (h3)."""
    try:
        return transport_package._original_paper_funding_transport_state(transport)
    except TypeError as error:
        raise PaperFundingUnavailableError(
            "PAPER_FUNDING_ORIGINAL_PUBLIC_OWNERS_REQUIRED"
        ) from error
    except ValueError as error:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_GRAPH_CHANGED") from error


def _check(origin: _Origin) -> None:
    if _transport_state(origin.transport)[1]:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_GRAPH_CHANGED")


def _point(origin: _Origin) -> _Point:
    _check(origin)
    root = origin.source._controller._capture()
    held = origin.reader._owner.capture()
    bracket = origin.clock.read_bracket()
    projected = held.snapshot.project_bracket(
        host_utc_ns=bracket.host_utc_ns,
        monotonic_before_ns=bracket.monotonic_before_ns,
        monotonic_after_ns=bracket.monotonic_after_ns,
    )
    before, after = projected.before.estimate, projected.after.estimate
    if (
        held.source is not VenueId.BINANCE
        or not projected.selection_stable
        or not projected.usable_membership_stable
        or not projected.state_reasons_stable
        or not before.usable_for_signing
        or not after.usable_for_signing
        or before.offset_ns is None
        or before.offset_ns != after.offset_ns
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_OWNED_CLOCK_UNAVAILABLE")
    return _Point(
        bracket.host_utc_ns + before.offset_ns, bracket.monotonic_after_ns, held.snapshot, root
    )


def _snapshot(origin: _Origin, key: InstrumentKey, point: _Point) -> SymbolSnapshot:
    if type(key) is not InstrumentKey or key not in origin.keys:
        raise PaperFundingUnavailableError("PAPER_FUNDING_EXACT_SELECTED_KEY_REQUIRED")
    # A raw hub DTO or historical frame cannot replace actual private-root
    # publication, its connection generation or its current closure lineage.
    market = point.source_root.market
    if market is None or _market_blocked(market, _SourceFamily.INSTRUMENT, (key.symbol,)):
        raise PaperFundingUnavailableError("PAPER_FUNDING_PUBLISHED_INSTRUMENT_REQUIRED")
    instrument = market.observations.instruments.get(key)
    if instrument is None or instrument.mark_connection is None:
        raise PaperFundingUnavailableError("PAPER_FUNDING_PUBLISHED_INSTRUMENT_REQUIRED")
    connection = market.observations.connections.get(instrument.mark_connection)
    if (
        connection is None
        or connection.generation is None
        or connection.facts.phase is not LinkPhase.LIVE
        or _market_blocked(market, _SourceFamily.CONNECTION, (instrument.mark_connection,))
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_NATIVE_CONNECTION_REQUIRED")
    snapshot = instrument.snapshot
    try:
        require_binance_segment(snapshot.record.venue)
    except ValueError:
        raise PaperFundingUnavailableError(
            "PAPER_FUNDING_NATIVE_STREAM_ESTIMATE_REQUIRED"
        ) from None
    if (
        snapshot.record.venue is not ContractVenue.USD_M
        or snapshot.record.symbol != key.symbol
        or snapshot.record.family is not ContractFamily.CRYPTO_PERPETUAL
        or snapshot.record.margin_asset != "USDT"
        or not snapshot.record.is_trading
        or snapshot.mark is None
        or snapshot.mark.source is not DataSource.STREAM
        or snapshot.mark.funding_rate is None
        or snapshot.mark_received_mono_ns is None
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_NATIVE_STREAM_ESTIMATE_REQUIRED")
    return snapshot


def _forecast(
    origin: _Origin, key: InstrumentKey, point: _Point, max_age_ns: int
) -> PaperFundingForecast:
    snapshot = _snapshot(origin, key, point)
    mark, received = snapshot.mark, snapshot.mark_received_mono_ns
    if mark is None or received is None or mark.funding_rate is None:
        raise PaperFundingUnavailableError("PAPER_FUNDING_NATIVE_STREAM_ESTIMATE_REQUIRED")
    history = origin.history.get(key)
    if history is None:
        raise PaperFundingUnavailableError("PAPER_FUNDING_SETTLEMENT_READ_REQUIRED")
    observation = history.observation
    if type(observation) is not UsdFundingHistoryObservation:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_OBSERVATION_REQUIRED")
    rows = observation.page.rows
    if len(rows) == _HISTORY_ROWS and not (
        rows[0].funding_time_ms < rows[1].funding_time_ms
        and all(row.rate_type in (None, "Regular") for row in rows)
        and history.next_funding_ms == mark.next_funding_ms
        and mark.next_funding_ms - rows[1].funding_time_ms
        == rows[1].funding_time_ms - rows[0].funding_time_ms
        and rows[1].funding_time_ms <= mark.event_ms < mark.next_funding_ms
        and mark.next_funding_ms * NS_PER_MS > point.utc_ns
        and 0 <= point.mono_ns - received <= max_age_ns
        and 0 <= point.utc_ns - mark.event_ms * NS_PER_MS <= max_age_ns
        and observation.body_available_mono_ns <= observation.page_accepted_mono_ns <= point.mono_ns
        and observation.page.request.symbol == key.symbol
        and observation.page.request.venue is key.segment
    ):
        print(  # noqa: T201 -- DIAG (temporary, to be reverted)
            "DIAG_FUNDING_PAIR",
            {
                "rows_ordered": rows[0].funding_time_ms < rows[1].funding_time_ms,
                "rate_types_ok": all(row.rate_type in (None, "Regular") for row in rows),
                "next_same": history.next_funding_ms == mark.next_funding_ms,
                "period_regular": mark.next_funding_ms - rows[1].funding_time_ms
                == rows[1].funding_time_ms - rows[0].funding_time_ms,
                "event_in_period": rows[1].funding_time_ms <= mark.event_ms < mark.next_funding_ms,
                "next_after_point": mark.next_funding_ms * NS_PER_MS > point.utc_ns,
                "received_age_ms": (point.mono_ns - received) / 1e6,
                "event_age_ms": (point.utc_ns - mark.event_ms * NS_PER_MS) / 1e6,
                "max_age_ms": max_age_ns / 1e6,
                "page_order_ok": observation.body_available_mono_ns
                <= observation.page_accepted_mono_ns
                <= point.mono_ns,
                "symbol_ok": observation.page.request.symbol == key.symbol,
                "venue_ok": observation.page.request.venue is key.segment,
            },
            flush=True,
        )
    if (
        len(rows) != _HISTORY_ROWS
        or rows[0].funding_time_ms >= rows[1].funding_time_ms
        or any(row.rate_type not in (None, "Regular") for row in rows)
        or history.next_funding_ms != mark.next_funding_ms
        or mark.next_funding_ms - rows[1].funding_time_ms
        != rows[1].funding_time_ms - rows[0].funding_time_ms
        or not rows[1].funding_time_ms <= mark.event_ms < mark.next_funding_ms
        or mark.next_funding_ms * NS_PER_MS <= point.utc_ns
        or not 0 <= point.mono_ns - received <= max_age_ns
        or not 0 <= point.utc_ns - mark.event_ms * NS_PER_MS <= max_age_ns
        or not observation.body_available_mono_ns
        <= observation.page_accepted_mono_ns
        <= point.mono_ns
        or observation.page.request.symbol != key.symbol
        or observation.page.request.venue is not key.segment
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_CURRENT_PAIR_UNAVAILABLE")
    return PaperFundingForecast(
        key=key,
        predicted_rate=mark.funding_rate,
        last_rate=rows[1].funding_rate,
        utc_ns=point.utc_ns,
        source=_SOURCE,
    )


def _period(origin: _Origin, key: InstrumentKey) -> tuple[int, int]:
    """Settled print and next settlement of a pair ``_forecast`` has just accepted."""
    history = origin.history[key]
    return history.observation.page.rows[-1].funding_time_ms, history.next_funding_ms


def _age(value: object) -> int:
    if type(value) is not int or value <= 0:
        raise PaperFundingUnavailableError("PAPER_FUNDING_APPROVED_AGE_REQUIRED")
    return value


class NativePaperFunding:
    """One finite actual public source graph; never a financial or ENTRY grant."""

    def __init__(self, source: BinanceMarketSource, keys: tuple[InstrumentKey, ...]) -> None:
        if "_origin" in vars(self) or type(source) is not BinanceMarketSource:
            # A closed or live owner is never rebound by re-running __init__.
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_CONSTRUCTION_REQUIRED")
        if (
            type(keys) is not tuple
            or not keys
            or any(type(k) is not InstrumentKey for k in keys)
            or len(set(keys)) != len(keys)
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_EXACT_SELECTED_KEY_REQUIRED")
        try:
            _ = (*(require_binance_segment(k.segment) for k in keys),)
        except ValueError:
            raise PaperFundingUnavailableError(
                "PAPER_FUNDING_EXACT_SELECTED_KEY_REQUIRED"
            ) from None
        if any(k.segment is not ContractVenue.USD_M for k in keys):
            raise PaperFundingUnavailableError("PAPER_FUNDING_EXACT_SELECTED_KEY_REQUIRED")
        bundle, hub = source._bundle, source._hub_required()
        if (
            type(bundle) not in (BinanceClockBundle, DurableBinanceClockBundle)
            and not is_native_paper_market_bundle(bundle)
        ) or type(bundle._clock) is not SystemClock:
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PUBLIC_OWNERS_REQUIRED")
        reader, transport, raw = _bundle_reader(bundle), bundle._transport, bundle._raw_client
        # One Store/backend: _point pairs the market controller's Root with this
        # reader's clock, so both must be owned by the bundle's one repository.
        if (
            type(reader) is not _OwnedExchangeTime
            or _transport_state(transport)[0] is not bundle._clock
            or raw._signer is not None
            or reader._owner._repository is not bundle._repository
            or reader._owner is not bundle._repository._clock_controller
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PUBLIC_OWNERS_REQUIRED")
        origin = _Origin(
            source,
            bundle,
            hub,
            bundle._clock,
            bundle._market,
            raw,
            transport,
            reader,
            keys,
        )
        _check(origin)
        self._closed = False
        self._origin = origin

    def _require_open(self) -> _Origin:
        if vars(self).get("_origin") is None or self._closed:
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_OWNER_REQUIRED")
        _check(self._origin)
        return self._origin

    async def refresh(self, key: InstrumentKey, *, deadline_ns: int, max_age_ns: int) -> None:
        origin = self._require_open()
        age = _age(max_age_ns)
        point = _point(origin)
        snapshot = _snapshot(origin, key, point)
        if type(deadline_ns) is not int or point.mono_ns >= deadline_ns:
            raise PaperFundingUnavailableError("PAPER_FUNDING_REFRESH_DEADLINE_EXPIRED")
        try:
            _forecast(origin, key, point, age)
        except PaperFundingUnavailableError:
            pass
        else:
            return  # Latest settled print is still proven for this same actual period.
        task, loop = asyncio.current_task(), asyncio.get_running_loop()
        if task is None or key in origin.active or (origin.loop and origin.loop[0] is not loop):
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_REFRESH_TASK_REQUIRED")
        if not origin.loop:
            origin.loop.append(loop)
        origin.active[key] = task
        try:
            observed = await origin.client.fetch_usdm_funding_history_observed(
                symbol=key.symbol, limit=_HISTORY_ROWS
            )
            self._require_open()
            after = _point(origin)
            current = _snapshot(origin, key, after)
            if snapshot.mark is None or current.mark is None:
                raise PaperFundingUnavailableError("PAPER_FUNDING_NATIVE_STREAM_ESTIMATE_REQUIRED")
            if (
                origin.active.get(key) is not task
                or asyncio.current_task() is not task
                or after.mono_ns >= deadline_ns
                or current.mark.next_funding_ms != snapshot.mark.next_funding_ms
                or observed.body_available_mono_ns < point.mono_ns
                or observed.page_accepted_mono_ns > after.mono_ns
            ):
                raise PaperFundingUnavailableError("PAPER_FUNDING_REFRESH_CUT_CHANGED")
            candidate = _History(observed, current.mark.next_funding_ms)
            previous = origin.history.get(key)
            origin.history[key] = candidate
            try:
                _forecast(origin, key, after, age)
            except BaseException:
                if previous is None:
                    origin.history.pop(key, None)
                else:
                    origin.history[key] = previous
                raise
        finally:
            if origin.active.get(key) is task:
                origin.active.pop(key)

    def capture(self, *, max_age_ns: int) -> NativePaperFundingCut:
        origin = self._require_open()
        age = _age(max_age_ns)
        point = _point(origin)
        forecasts = tuple(_forecast(origin, key, point, age) for key in origin.keys)
        latest = replace(point, source_root=origin.source._controller._capture())
        if (
            origin.reader._owner.capture().snapshot != point.clock_snapshot
            or tuple(_forecast(origin, key, latest, age) for key in origin.keys) != forecasts
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_CLOCK_CHANGED_DURING_CUT")
        periods = tuple(_period(origin, key) for key in origin.keys)
        return NativePaperFundingCut(point.utc_ns, point.mono_ns, forecasts, periods)

    def require_source(self, source: BinanceMarketSource, keys: tuple[InstrumentKey, ...]) -> None:
        origin = self._require_open()
        if (
            source is not origin.source
            or type(keys) is not tuple
            or any(type(key) is not InstrumentKey for key in keys)
            or keys != origin.keys
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_EXPECTED_SOURCE_REQUIRED")

    def validate(self, cut: NativePaperFundingCut, *, max_age_ns: int) -> None:
        origin = self._require_open()
        age = _age(max_age_ns)
        if (
            type(cut) is not NativePaperFundingCut
            or tuple(row.key for row in cut.forecasts) != origin.keys
            or len(cut.periods) != len(origin.keys)
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_CUT_REQUIRED")
        current = _point(origin)
        # The original cut can be young while the settlement boundary has
        # already passed. Check the pair at NOW too, without refreshing its
        # original mark/history reception times or rewriting the issued cut.
        for key in origin.keys:
            _forecast(origin, key, current, age)
        # Moved rates, marks or connections never invalidate a cut; its age and
        # its settlement period (no newer settled print, same next settlement) do.
        if (
            not 0 <= current.mono_ns - cut.mono_ns <= age
            or tuple(_period(origin, key) for key in origin.keys) != cut.periods
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_CUT_NO_LONGER_CURRENT")

    def close(self) -> None:
        self._closed = True


def same_restore_period(restored: NativePaperFundingCut, fresh: NativePaperFundingCut) -> None:
    """FRESH-FACTS-AT-RESTORE-20261121: a fresh restore cut keeps the restored funding period.

    A settlement that passed between the restore cut and the final check refuses, exactly as
    the restored cut's own period check would have.
    """
    if fresh.periods != restored.periods:
        raise PaperFundingUnavailableError("PAPER_FUNDING_CUT_NO_LONGER_CURRENT")


# SHIM-UNTIL-S13/S14: paper_financial_source._FUNDING (read by paper_inputs and
# paper_service) is this plain name-to-function table; it carries no check. Read-only, so it
# is a constant and not mutable global state (HYG-2).
_OWNER_METHODS = MappingProxyType(
    {
        name: vars(NativePaperFunding)[name]
        for name in ("__init__", "refresh", "capture", "require_source", "validate", "close")
    }
)
