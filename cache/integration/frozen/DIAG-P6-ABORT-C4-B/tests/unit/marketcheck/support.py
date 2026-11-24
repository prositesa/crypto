"""Builders of the market check tests (Phase 3, task T15): healthy facts and the changes to them.

``healthy_facts()`` is a market check run in which everything is as it should be: the captured
listings of 2026-10-10 (35 USD-M and 30 COIN-M contracts, classification and filters real), REST
rows whose prices are SYNTHETIC but valid for the price filters of each contract, the four links
with all their probes answered, verdicts that are FRESH, healthy lag statistics and clean counters.
A test changes ONE thing with ``dataclasses.replace`` (or a builder with an override) and asserts
what the check says; every PASS of the healthy baseline is therefore a fact the tests rely on, and a
check that passes on a changed baseline is a check that cannot fail.

Times: monotonic readings are nanoseconds around ``NOW``; the exchange time of the run is a Monday
(``MONDAY_MS``) unless a test wants the weekend caveat (``SATURDAY_MS``).
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from decimal import Decimal
from functools import cache
from typing import Any, Final

from tests.unit.domain.market_support import FETCHED_UTC_NS, captured_listing
from tests.unit.domain.quality_support import global_inputs, lag_stats
from tests.unit.marketdata.support import estimate
from trader.marketdata.book_sync import BookHealth, SyncCounters
from trader.marketdata.candle_store import CandleCounters
from trader.marketdata.clock_sync import ClockSyncCounters
from trader.marketdata.feeds import FeedCounters
from trader.marketdata.health import HubHealth, RestPoolHealth, StoreCounters
from trader.marketdata.ingest import LinkCounters
from trader.marketdata.link import LinkFailure, LinkFailureKind
from trader.marketdata.reconcile import ReconcileCounters
from trader.marketdata.refresh import (
    FallbackCounters,
    ScheduleCounters,
    UniverseCounters,
)
from trader.marketdata.rotation import RotationCounters
from trader.marketdata.session import HubDiagnostics
from trader.marketdata.snapshots import SchedulerCounters
from trader.marketdata.supervisor import LinkStatus
from trader.sys.marketcheck.facts import (
    EXPECTED_CELLS,
    ConnectionFacts,
    MarketFacts,
    ProbeCell,
    RestRead,
    WatchFacts,
)
from trader.sys.preflight.model import CheckResult, CheckStatus
from trader_domain.clock import NS_PER_MS, NS_PER_S, ClockOffsetState
from trader_domain.contract_family import ContractRecord
from trader_domain.market_models import (
    BookTop,
    BookTopBatch,
    DataSource,
    Listing,
    StreamHost,
)
from trader_domain.market_quality import (
    Admission,
    ConnectionVerdict,
    DataState,
    GlobalVerdict,
    InputKind,
    InputVerdict,
    LinkPhase,
    Reason,
    SymbolRequirements,
    SymbolVerdict,
    WindowStats,
    aggregate_global,
    aggregate_symbol,
    excluded_verdict,
    status_of,
)
from trader_domain.order_book import BookState

S: Final = NS_PER_S
MS: Final = NS_PER_MS
NOW: Final = 10_000 * S
SATURDAY_MS: Final = FETCHED_UTC_NS // MS
"""2026-10-10 08:10:00 UTC, a Saturday: the moment of the captured listings."""
MONDAY_MS: Final = SATURDAY_MS + 2 * 86_400_000
"""2026-10-12 08:10:00 UTC, a Monday."""
WATCHED: Final = ("BTCUSDT", "ETHUSDT", "XAUUSDT", "BTCUSDT_261225", "BTCUSD_PERP")
"""The default reference set of the market check, found in the captured listings."""
LINKS: Final = ("fstream/public", "fstream/market", "dstream/public", "dstream/market")
WINDOW_S: Final = 60.0
TICKS_ABOVE_MINIMUM: Final = 1000


@cache
def listing_of(label: str) -> Listing:
    """The captured listing of one host: ``fapi`` (USD-M) or ``dapi`` (COIN-M)."""
    return captured_listing(label)


@cache
def record_of(symbol: str) -> ContractRecord:
    """The captured record of a symbol of either host."""
    for label in ("fapi", "dapi"):
        found = captured_listing(label).get(symbol)
        if found is not None:
            return found
    raise KeyError(symbol)


def top_of(record: ContractRecord, update_id: int, row_ms: int) -> BookTop:
    """A REST row of a contract: valid for its price filter, bid below ask, positive quantities."""
    bid = record.min_price + record.tick_size * TICKS_ABOVE_MINIMUM
    return BookTop(
        symbol=record.symbol,
        bid=bid,
        bid_qty=Decimal(5),
        ask=bid + record.tick_size,
        ask_qty=Decimal(6),
        update_id=update_id,
        event_ms=row_ms,
        tx_ms=row_ms,
        source=DataSource.REST,
    )


def book_batch(
    listing: Listing,
    *,
    row_ms: int = MONDAY_MS - 1_000,
    skip: Iterable[str] = (),
    extra: Iterable[BookTop] = (),
) -> BookTopBatch:
    """A REST all-symbol answer: one row for each TRADING contract (``skip`` leaves some out)."""
    skipped = set(skip)
    tops = [
        top_of(record, 1_000 + index, row_ms)
        for index, record in enumerate(listing.records)
        if record.is_trading and record.symbol not in skipped
    ]
    tops.extend(extra)
    return BookTopBatch(
        venue=listing.venue, tops=tuple(tops), rejected_rows=0, fetched_utc_ns=FETCHED_UTC_NS
    )


# --- verdicts -------------------------------------------------------------------------------------


def input_verdict(
    kind: InputKind,
    state: DataState = DataState.FRESH,
    *,
    reasons: tuple[Reason, ...] | None = None,
    evidence: tuple[tuple[str, int], ...] = (),
) -> InputVerdict:
    """An input verdict; a state that is not a PASS gets a stock reason (or ``reasons``)."""
    if reasons is None:
        reasons = () if status_of(state).value == "PASS" else (Reason.HEARTBEAT_MISSING,)
    return InputVerdict(
        kind=kind, state=state, status=status_of(state), reasons=reasons, evidence=evidence
    )


def global_verdict_of(
    *overrides: InputVerdict, connections: Iterable[ConnectionVerdict] | None = None
) -> GlobalVerdict:
    """A global verdict from FRESH global inputs (``overrides`` replace their kinds)."""
    inputs = {item.kind: item for item in global_inputs()}
    inputs[InputKind.REST_RTT] = input_verdict(
        InputKind.REST_RTT, evidence=(("rtt_fapi_ms", 292), ("rtt_dapi_ms", 185))
    )
    for replacement in overrides:
        inputs[replacement.kind] = replacement
    links = (
        [
            ConnectionVerdict(
                connection_id=name, verdict=input_verdict(InputKind.CONNECTION, DataState.FRESH)
            )
            for name in LINKS
        ]
        if connections is None
        else list(connections)
    )
    return aggregate_global(list(inputs.values()), links, ClockOffsetState.OK, NOW)


def scored_verdict(
    symbol: str,
    inputs: Iterable[InputVerdict] = (),
    *,
    global_verdict: GlobalVerdict | None = None,
    book: bool = True,
    candles: bool = True,
) -> SymbolVerdict:
    """The verdict of a symbol: FRESH on every input except those given in ``inputs``."""
    record = record_of(symbol)
    given = {item.kind: item for item in inputs}
    kinds = [InputKind.CONNECTION, InputKind.MARK, InputKind.BOOK_TOP, InputKind.PRICE]
    if book:
        kinds.append(InputKind.BOOK)
    if candles:
        kinds.append(InputKind.CANDLES)
    complete = [given.get(kind) or input_verdict(kind) for kind in kinds]
    return aggregate_symbol(
        record,
        Admission.SCORED,
        complete,
        SymbolRequirements(book=book, candles=candles),
        global_verdict if global_verdict is not None else global_verdict_of(),
        NOW,
    )


def excluded_of(symbol: str) -> SymbolVerdict:
    """The verdict of a symbol that is not TRADING."""
    record = record_of(symbol)
    return excluded_verdict(
        symbol,
        NOW,
        family=record.family,
        session_group=record.session_group,
        reason=Reason.STATUS_NOT_TRADING,
    )


# --- links ----------------------------------------------------------------------------------------


def cells_of(
    link: str, *, frames: int = 600, window_frames: int = 600, per_symbol: bool = True
) -> tuple[ProbeCell, ...]:
    """The probes of a link as the route table lists them; every cell answered by default."""
    host, route = link.split("/")
    return tuple(
        ProbeCell(
            host=spec.host,
            route=spec.route,
            kind=spec.kind,
            dense=spec.dense,
            carries_canary=spec.carries_canary,
            frames=frames,
            window_frames=window_frames,
        )
        for spec in EXPECTED_CELLS
        if spec.host == host and spec.route == route and (per_symbol or not spec.per_symbol)
    )


def link_facts(name: str, **overrides: Any) -> ConnectionFacts:
    """A LIVE link that delivered for the whole window, with every probe answered."""
    host, route = name.split("/")
    fields: dict[str, Any] = {
        "link": name,
        "host": host,
        "route": route,
        "phase": LinkPhase.LIVE,
        "streams": 30,
        "canary": "!bookTicker",
        "frames": 12_000,
        "window_frames": 12_000,
        "bytes_received": 2_400_000,
        "window_bytes": 2_400_000,
        "control_replies": 4,
        "canary_frames": 6_000,
        "sequence_gaps": 0,
        "reconnects_1h": 0,
        "last_frame_age_ms": 20,
        "last_canary_age_ms": 40,
        "compression": True,
        "failure": None,
        "failure_detail": "",
        "flags": (),
        "verdict": input_verdict(InputKind.CONNECTION, DataState.FRESH),
        "cells": cells_of(name),
    }
    fields.update(overrides)
    return ConnectionFacts(**fields)


@cache
def all_links() -> tuple[ConnectionFacts, ...]:
    """The four links of a healthy run."""
    return tuple(link_facts(name) for name in LINKS)


def replace_link(facts: MarketFacts, link: str, **overrides: Any) -> MarketFacts:
    """``facts`` with one link changed."""
    changed = tuple(
        replace(item, **overrides) if item.link == link else item for item in facts.connections
    )
    return replace(facts, connections=changed)


def replace_cell(facts: MarketFacts, link: str, kind: str, **overrides: Any) -> MarketFacts:
    """``facts`` with one probe cell of one link changed."""
    target = next(item for item in facts.connections if item.link == link)
    cells = tuple(
        replace(cell, **overrides) if cell.kind.value == kind else cell for cell in target.cells
    )
    return replace_link(facts, link, cells=cells)


def link_status(name: str = "fstream/public", **overrides: Any) -> LinkStatus:
    """A ``LinkStatus`` of the hub (counters are a fresh ``LinkCounters``)."""
    host_word, route = name.split("/")
    fields: dict[str, Any] = {
        "connection_id": name,
        "host": StreamHost(host_word),
        "route": route,
        "phase": LinkPhase.LIVE,
        "generation": 1,
        "streams": 30,
        "canary": "!bookTicker",
        "frames": 0,
        "bytes_received": 0,
        "sequence_gaps": 0,
        "reconnects_1h": 0,
        "last_frame_mono_ns": NOW - S,
        "last_canary_mono_ns": NOW - 2 * S,
        "compression": True,
        "attempts_1h": 1,
        "rotations": RotationCounters(),
        "counters": LinkCounters(),
        "last_failure": None,
        "flags": frozenset(),
    }
    fields.update(overrides)
    return LinkStatus(**fields)


# --- the hub's own pictures -----------------------------------------------------------------------


def book_health(symbol: str, link: str = "fstream/public", **overrides: Any) -> BookHealth:
    """A SYNCED book verified 5 s ago whose top check matched 40 times."""
    fields: dict[str, Any] = {
        "symbol": symbol,
        "link": link,
        "generation": 1,
        "standby": False,
        "state": BookState.SYNCED,
        "last_update_id": 5_000,
        "buffered_events": 0,
        "building": False,
        "verified_age_ms": 5_000,
        "resyncs_in_window": 0,
        "limited_until_mono_ns": None,
        "top_matched": 40,
        "top_mismatched": 0,
        "top_streak": 0,
        "last_anomaly": None,
    }
    fields.update(overrides)
    return BookHealth(**fields)


@cache
def healthy_books() -> tuple[BookHealth, ...]:
    """A book per watched symbol: COIN-M on dstream, the rest on fstream."""
    return tuple(
        book_health(symbol, "dstream/public" if symbol.endswith("_PERP") else "fstream/public")
        for symbol in WATCHED
    )


def make_diagnostics(**overrides: Any) -> HubDiagnostics:
    """The diagnostics of a healthy hub (candles kept, REST proven, nothing crashed)."""
    fields: dict[str, Any] = {
        "as_of_mono_ns": NOW,
        "links": (),
        "books": healthy_books(),
        "sync": SyncCounters(events_applied=900, book_tops_checked=200),
        "scheduler": SchedulerCounters(
            started=6,
            completed=6,
            failed=0,
            throttled=0,
            refused=0,
            skipped_unwanted=0,
            crashes=0,
            high_water=2,
        ),
        "reconcile": ReconcileCounters(passes=4, rows=120, current=110, seeded=10),
        "reconcile_pending": 0,
        "reconcile_tracked": 62,
        "clock": ClockSyncCounters(rounds=1, samples_accepted=8),
        "clock_estimate": estimate(-129, 146),
        "universe": UniverseCounters(listings=2),
        "schedule": ScheduleCounters(reads=1, applied=1),
        "fallback": FallbackCounters(),
        "publisher_passes": 60,
        "flags": frozenset(),
        "watched": WATCHED,
        "paused": (),
        "crash_count": 0,
        "crash_samples": (),
        "job_restarts": {},
        "resumes": 0,
        "leaked_tasks": 0,
        "candles": CandleCounters(),
        "keeper": None,
    }
    fields.update(overrides)
    return HubDiagnostics(**fields)


def make_health(**overrides: Any) -> HubHealth:
    """The health of a healthy hub: clean counters, healthy lag, a fraction of the REST pool."""
    fields: dict[str, Any] = {
        "as_of_mono_ns": NOW,
        "connections": (),
        "counters": StoreCounters(tops_applied=5_000, marks_applied=2_000),
        "resyncs": (),
        "feeds": FeedCounters(
            published=0,
            delivered=0,
            pending=0,
            conflated=0,
            dropped=0,
            rejected=0,
            high_water=0,
            refused_closed=0,
        ),
        "rest_pool": RestPoolHealth(
            used_estimate=40,
            limit_per_minute=2400,
            cap_non_protect=1200,
            own_in_window=40,
            banned=False,
            throttled=False,
        ),
        "lag": lag_stats(),
        "loop_lag": WindowStats(n=600, p50=1.0, p95=3.0, p99=5.0),
    }
    fields.update(overrides)
    return HubHealth(**fields)


# --- the whole run --------------------------------------------------------------------------------


@cache
def healthy_verdicts() -> tuple[SymbolVerdict, ...]:
    """FRESH watched symbols plus a QUIET-free universe and one EXCLUDED (SETTLING) symbol."""
    scored = [scored_verdict(symbol) for symbol in WATCHED]
    scored.extend(
        scored_verdict(record.symbol, book=False, candles=False)
        for record in listing_of("fapi").records
        if record.is_trading and record.symbol not in WATCHED
    )
    return (*scored, excluded_of("OMGUSDT"))


@cache
def healthy_book(label: str) -> BookTopBatch:
    """The REST rows of a healthy run for one host (one row per TRADING contract, a second old)."""
    return book_batch(listing_of(label))


def healthy_facts(**overrides: Any) -> MarketFacts:
    """A market check run in which everything is as it should be (see the module docstring)."""
    usdm, coinm = listing_of("fapi"), listing_of("dapi")
    fields: dict[str, Any] = {
        "observed_s": WINDOW_S,
        "created_utc_ns": FETCHED_UTC_NS + 2 * 86_400 * S,
        "exchange_ms": MONDAY_MS,
        "first_message_deadline_ms": 10_000,
        "ready": True,
        "ready_missing": (),
        "watch": WatchFacts(requested=(), watched=WATCHED),
        "clock": estimate(-129, 146),
        "usdm_listing": usdm,
        "coinm_listing": coinm,
        "usdm_book": RestRead(value=healthy_book("fapi")),
        "coinm_book": RestRead(value=healthy_book("dapi")),
        "connections": all_links(),
        "verdicts": healthy_verdicts(),
        "global_verdict": global_verdict_of(),
        "health": make_health(),
        "diagnostics": make_diagnostics(),
    }
    fields.update(overrides)
    return MarketFacts(**fields)


def by_id(results: Iterable[CheckResult]) -> dict[str, CheckResult]:
    """The checks by their id (ids are unique in a report: ``test_report`` asserts it)."""
    return {item.check_id: item for item in results}


def statuses(results: Iterable[CheckResult]) -> Counter[CheckStatus]:
    """How many checks ended in each status."""
    return Counter(item.status for item in results)


def link_failure(kind: LinkFailureKind, detail: str = "scripted") -> LinkFailure:
    """A ``LinkFailure`` of a kind."""
    return LinkFailure(kind, detail)
