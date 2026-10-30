"""Plain-text rendering of ``market watch`` and ``market book`` (pure).

Owner document: MARKET_INTELLIGENCE.md section 3 (the hub and its health) and section 11 (MD-30 to
    MD-35: how a local book is joined to its snapshot and kept right; MI-F09: the depth bands);
    research/binance.md BX-DC-19 (the local order book procedure), BX-ENV-07 (a symbol may hold any
    character); the Phase 3 design of 2026-10-10 (task T17: append-only ASCII lines, no cursor
    control; the step-by-step synchronisation of a book).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The rules of ``market_render`` apply: pure (no clock, no file, no network), ASCII only through
``render.finish``, at most 100 columns, at most 25 rows of a table, "not read" for what was not
read. ``market watch`` is APPEND-ONLY: a block of lines every few seconds and never an escape
sequence or a carriage return, because a console without VT support would print them as text.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from trader.admin.ctl.market_render import (
    NONE_TEXT,
    labelled,
    names_text,
    seconds_text,
    utc_text,
    wrapped,
)
from trader.admin.ctl.marketcheck.facts import MarketFacts, WatchFacts
from trader.admin.ctl.render import INDENT, MAX_ROWS, NOT_READ, finish, safe_text
from trader.marketdata.book_sync import BookHealth, SyncReason
from trader_domain.clock import utc_datetime_from_ns
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_quality import DataState, GlobalState, LinkPhase
from trader_domain.order_book import (
    BookJoin,
    BookSide,
    BookState,
    BookView,
    JoinRule,
    SyncOutcome,
    depth_within,
)
from trader_domain.venues import BINANCE_SEGMENTS, require_binance_segment

DEPTH_BANDS_BPS: Final = (5, 10, 25)
"""Depth within 5, 10 and 25 basis points of the touch (MARKET_INTELLIGENCE MI-F09)."""
BPS_PER_UNIT: Final = Decimal(10_000)
WORST_SHOWN: Final = 3
"""Symbols a watch block names as the worst (the plan of the task T17: the three worst)."""
BLOCK_INDENT: Final = " " * 9
"""Under the time of a watch block the other lines start here (the width of ``08:10:06 +`` ...)."""
DETAIL_LABEL_WIDTH: Final = 7
STEP_WIDTH: Final = 52
"""Column where the value of a synchronisation step starts."""
_PRICE_ROW_GAP: Final = "  |  "
_REST_HOST: Final = {ContractVenue.USD_M: "fapi", ContractVenue.COIN_M: "dapi"}
_RULE_TEXT: Final = {
    JoinRule.STRADDLE: "U <= L <= u (the snapshot lies inside the event)",
    JoinRule.SUCCESSOR: "pu == L (the event follows the snapshot directly; no event covers L)",
}


# --- market watch -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class WorstSymbol:
    """A symbol of a watch block: the worst states first, with the first rule behind the state."""

    symbol: str
    state: DataState
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LinkSample:
    """One WebSocket link at the moment of a sample: its phase and the frames it delivered."""

    link: str
    phase: LinkPhase
    frames: int


@dataclass(frozen=True, slots=True, kw_only=True)
class WatchSample:
    """What one block of ``market watch`` shows, taken from the hub (finished, immutable).

    ``counts`` lists every ``DataState`` with the number of scored symbols in it; ``excluded``
    counts the symbols that are not TRADING (shown, never scored). ``pool_used`` and
    ``pool_limit`` are the weight of the shared REST pool in the last minute and its limit
    (None: not reported). ``reconnects`` counts the unplanned reconnects of all links in the last
    hour and ``resyncs`` the books that were resynced since the hub started.
    """

    elapsed_s: float
    utc_ns: int
    global_state: GlobalState
    gate_open: bool
    counts: tuple[tuple[DataState, int], ...]
    excluded: int
    worst: tuple[WorstSymbol, ...]
    lag_p50: float | None
    lag_p95: float | None
    loop_p99: float | None
    links: tuple[LinkSample, ...]
    pool_used: int | None
    pool_limit: int | None
    reconnects: int
    resyncs: int


def _clock_text(utc_ns: int) -> str:
    return utc_datetime_from_ns(utc_ns).strftime("%H:%M:%S")


def _counts_line(sample: WatchSample) -> str:
    """FRESH and QUIET always, the other states only when a symbol is in them."""
    shown = [
        f"{state.value} {count}"
        for state, count in sample.counts
        if count or state in {DataState.FRESH, DataState.QUIET}
    ]
    return "  ".join(shown) + f" | EXCLUDED {sample.excluded}"


def _worst_text(sample: WatchSample) -> str:
    if not sample.worst:
        return "none (no symbol is worse than QUIET)"
    parts = [
        f"{safe_text(item.symbol)} {item.state.value}"
        + (f" ({item.reason})" if item.reason else "")
        for item in sample.worst
    ]
    return "; ".join(parts)


def _ms_text(value: float | None) -> str:
    return NOT_READ if value is None else f"{value:.0f} ms"


def _rates_text(sample: WatchSample, previous: WatchSample | None) -> str:
    """msgs/s of each link over the time since the previous block (the first: since the start)."""
    seconds = sample.elapsed_s - (0.0 if previous is None else previous.elapsed_s)
    before = {} if previous is None else {item.link: item.frames for item in previous.links}
    parts = []
    for item in sample.links:
        if item.phase is not LinkPhase.LIVE:
            parts.append(f"{item.link} {item.phase.value}")
        elif seconds > 0:
            rate = max(0, item.frames - before.get(item.link, 0)) / seconds
            parts.append(f"{item.link} {rate:.0f}/s")
        else:
            parts.append(f"{item.link} {NOT_READ}")
    return "  ".join(parts) if parts else "no WebSocket link"


def _rest_text(sample: WatchSample) -> str:
    if sample.pool_used is None:
        return f"REST weight {NOT_READ}"
    if not sample.pool_limit:
        return f"REST weight {sample.pool_used} a minute"
    percent = sample.pool_used * 100 / sample.pool_limit
    return f"REST weight {sample.pool_used} of {sample.pool_limit} a minute ({percent:.1f}%)"


def _detail(label: str, text: str) -> list[str]:
    """A line under the head of a block: the label in a column of its own, wrapped under itself."""
    prefix = BLOCK_INDENT + label.ljust(DETAIL_LABEL_WIDTH)
    return wrapped(text, indent=prefix, hanging=" " * len(prefix))


def watch_tick_lines(sample: WatchSample, previous: WatchSample | None) -> list[str]:
    """One block of ``market watch``: the time, the states, the worst symbols, the pipes.

    Append-only: no line is ever rewritten. ``previous`` is the block before (None for the first),
    from which the message rates of the links are computed.
    """
    gate = "OPEN" if sample.gate_open else "CLOSED"
    head = (
        f"{_clock_text(sample.utc_ns)} +{sample.elapsed_s:>4.0f} s  "
        f"{sample.global_state.value}  gate {gate}  {_counts_line(sample)}"
    )
    lines = wrapped(head, indent="", hanging=BLOCK_INDENT)
    lines += _detail("worst", _worst_text(sample))
    lines += _detail(
        "feed",
        f"lag p50 {_ms_text(sample.lag_p50)}  p95 {_ms_text(sample.lag_p95)}  "
        f"loop lag p99 {_ms_text(sample.loop_p99)}  msgs/s {_rates_text(sample, previous)}",
    )
    lines += _detail(
        "pipes",
        f"{_rest_text(sample)}  reconnects {sample.reconnects}  resyncs {sample.resyncs}",
    )
    return finish(lines)


def watch_header_lines(
    watch: WatchFacts, *, utc_ns: int, seconds: int, interval_s: int
) -> list[str]:
    """The lines that open ``market watch`` once the hub is up and the watch set is known."""
    moment = utc_text(utc_ns)
    lines = wrapped(
        f"MARKET WATCH {moment}  window {seconds} s, a block every {interval_s} s  "
        "public data, no key, read only",
        indent="",
        hanging=INDENT,
    )
    count = len(watch.watched)
    lines += labelled(
        "WATCH", f"{count} {'symbol' if count == 1 else 'symbols'}: {names_text(watch.watched)}"
    )
    for reason, names in (
        ("refused, not listed", watch.unknown),
        ("not watched, listing not read", watch.unread),
        ("refused, not TRADING", watch.not_trading),
        ("refused, over the limit", watch.over_limit),
    ):
        if names:
            lines += labelled("", f"{reason}: {names_text(names)}")
    lines += wrapped("Ctrl+C ends the window early; the verdict then covers the seconds observed.")
    return finish(lines)


def watch_end_lines(*, observed_s: float, interrupted: bool) -> list[str]:
    """The line between the last block and the final verdict: how the window ended."""
    how = "stopped by Ctrl+C" if interrupted else "the window elapsed"
    return finish(["", f"WATCH ENDED after {observed_s:.0f} s: {how}. Final verdict:", ""])


def watch_cancelled_lines() -> list[str]:
    """The sentence after a Ctrl+C that came before the window began (nothing was observed)."""
    return finish(
        wrapped(
            "Stopped by Ctrl+C before the first observation: nothing was observed, so nothing is "
            "verified."
        )
    )


# --- market book ------------------------------------------------------------------------------


def _step(number: int, text: str, value: str) -> list[str]:
    """One numbered step: the text, dots up to a column, then the value (wrapped under itself)."""
    left = f"{INDENT}{number}  {text} "
    dots = "." * max(3, STEP_WIDTH - len(left))
    return wrapped(f"{left}{dots} {value}", indent="", hanging=" " * (STEP_WIDTH + 1))


def _ids_text(join: BookJoin) -> str:
    return f"U {join.first_id}  u {join.last_id}  pu {join.prev_id}"


def _first_event_step(join: BookJoin) -> tuple[str, str]:
    """Step 4: the event that was tried first as the joining one (the ids it carried)."""
    if join.first_id is None:
        return "none yet", "no event had arrived when the snapshot was loaded"
    return "", _ids_text(join)


def _rule_step(join: BookJoin) -> str:
    """Step 5: the rule that matched, or why none did."""
    if join.rule is not None:
        return f"{join.rule.value}  {_RULE_TEXT[join.rule]}"
    if join.first_id is None:
        return "not yet: the book is SEEDED and waits for the first event with u >= L"
    return "none: U > L and pu != L, the snapshot is older than the events; a newer one is fetched"


_OUTCOME_TEXT: Final = {
    SyncOutcome.SYNCED: "SYNCED",
    SyncOutcome.SEEDED: "SEEDED (waiting for the first event)",
    SyncOutcome.NEEDS_NEW_SNAPSHOT: "NEEDS_NEW_SNAPSHOT",
    SyncOutcome.GAP: "GAP (the chain broke)",
    SyncOutcome.INVALID: "INVALID (the book was refused)",
}


def sync_lines(join: BookJoin | None, state: BookState) -> list[str]:
    """The synchronisation step by step: what was buffered, dropped and joined, by which rule."""
    lines = ["SYNC     how the book was joined to its REST snapshot (decision D2, Futures rule)"]
    if join is None:
        lines += wrapped(
            f"no snapshot was loaded in this window (the book is {state.value}): there is no join "
            "to show.",
            indent=INDENT,
        )
        return lines
    note, ids = _first_event_step(join)
    steps = [
        ("events buffered when the snapshot was loaded", str(join.buffered)),
        ("snapshot lastUpdateId L", str(join.snapshot_id)),
        ("events dropped, because u < L", str(join.dropped_old)),
        ("first event kept", ids if not note else f"{note}: {ids}"),
        ("rule that matched", _rule_step(join)),
        ("events applied after it (pu == last u)", str(join.replayed)),
        ("result of the join", _OUTCOME_TEXT[join.outcome]),
    ]
    for number, (text, value) in enumerate(steps, start=1):
        lines += _step(number, text, value)
    return lines


def _price(value: Decimal) -> str:
    return f"{value:f}"


def _top_lines(view: BookView) -> list[str]:
    bid, bid_qty = view.bids[0]
    ask, ask_qty = view.asks[0]
    spread = ask - bid
    mid = (ask + bid) / 2
    bps = spread * BPS_PER_UNIT / mid
    return labelled(
        "TOP",
        f"bid {_price(bid)} x {_price(bid_qty)}   ask {_price(ask)} x {_price(ask_qty)}   "
        f"spread {_price(spread)} ({float(bps):.2f} bps)",
    )


def _levels_lines(view: BookView, levels: int) -> list[str]:
    bids, asks = view.bids[:levels], view.asks[:levels]
    rows = max(len(bids), len(asks))
    width = max((len(_price(price)) for price, _ in (*bids, *asks)), default=1)
    qty_width = max((len(_price(qty)) for _, qty in (*bids, *asks)), default=1)
    lines = [f"LEVELS   top {rows} per side, best first: quantity and price of the bids | asks"]
    for index in range(rows):
        left = (
            f"{_price(bids[index][1]):>{qty_width}} {_price(bids[index][0]):>{width}}"
            if index < len(bids)
            else ""
        )
        right = (
            f"{_price(asks[index][0]):>{width}} {_price(asks[index][1]):>{qty_width}}"
            if index < len(asks)
            else ""
        )
        lines.append(f"{INDENT}{left:<{width + qty_width + 1}}{_PRICE_ROW_GAP}{right}")
    return lines


def _band_text(view: BookView, side: BookSide, bps: int) -> str:
    band = depth_within(view, side, bps)
    mark = "" if band.complete else " (at least)"
    return f"{bps} bps {_price(band.quantity)} / {band.notional:.0f}{mark}"


def _depth_lines(view: BookView, record: ContractRecord | None) -> list[str]:
    if record is not None:
        require_binance_segment(record.venue)  # the units below are those of the two Binance hosts
    unit = "contracts" if record is not None and record.venue is ContractVenue.COIN_M else "base"
    lines = labelled(
        "DEPTH",
        f"within the bands of the touch, {unit} quantity / price x quantity "
        '("at least": the band reaches beyond what the snapshot knows)',
    )
    for side, known in (
        (BookSide.BID, view.known_depth_bps_bid),
        (BookSide.ASK, view.known_depth_bps_ask),
    ):
        bands = "   ".join(_band_text(view, side, bps) for bps in DEPTH_BANDS_BPS)
        reach = "whole side known" if known is None else f"known to {known:.1f} bps"
        lines += wrapped(f"{side.value}  {bands}   [{reach}]", indent=INDENT)
    return lines


def _counts_lines(facts: MarketFacts, book: BookHealth | None) -> list[str]:
    sync = facts.diagnostics.sync
    chain = sync.desyncs.get(SyncReason.GAP.value, 0)
    lines = labelled(
        "CHAIN",
        f"depth events applied {sync.events_applied}  ignored as old {sync.events_ignored_old}  "
        f"pu chain breaks {chain}  resyncs scheduled {sync.resyncs_scheduled}  "
        f"snapshots loaded {sync.snapshots_loaded} (stale {sync.snapshots_stale})",
    )
    if book is None:
        return lines + labelled("TOPCHK", f"top cross-check {NOT_READ}: no book")
    return lines + labelled(
        "TOPCHK",
        f"top cross-check against bookTicker: matched {book.top_matched}  "
        f"mismatched {book.top_mismatched}  streak {book.top_streak}",
    )


def _book_head(
    symbol: str,
    record: ContractRecord | None,
    book: BookHealth | None,
    *,
    snapshot_limit: int,
    seconds: int,
    listings_read: bool,
) -> list[str]:
    name = safe_text(symbol)
    if record is None:
        # "not listed" only when both listings were read (M§73, hardening finding H7-F1)
        found = "not listed" if listings_read else "listing not read"
        return labelled("BOOK", f"{name}  {found}  window {seconds} s")
    host = _REST_HOST[require_binance_segment(record.venue)]
    where = NOT_READ if book is None else book.link
    text = (
        f"{name}  {record.venue.value} {record.family.user_group}  window {seconds} s  "
        f"streams on {where}  snapshot from {host} limit {snapshot_limit}"
    )
    lines = labelled("BOOK", text)
    if book is not None:
        age = NONE_TEXT if book.verified_age_ms is None else seconds_text(book.verified_age_ms)
        lines += labelled(
            "",
            f"state {book.state.value}  last update id {book.last_update_id}  generation "
            f"{book.generation}  resyncs in the last hour {book.resyncs_in_window}  "
            f"verified {age} ago",
        )
    return lines


def book_block_lines(
    facts: MarketFacts,
    *,
    symbol: str,
    record: ContractRecord | None,
    view: BookView | None,
    levels: int,
    snapshot_limit: int,
    seconds: int,
) -> list[str]:
    """Everything ``market book`` shows about the book of one symbol (before the checks)."""
    book = next(
        (item for item in facts.diagnostics.books if item.symbol == symbol and not item.standby),
        None,
    )
    lines = _book_head(
        symbol,
        record,
        book,
        snapshot_limit=snapshot_limit,
        seconds=seconds,
        listings_read=all(facts.listing_of(venue) is not None for venue in BINANCE_SEGMENTS),
    )
    lines += [
        "",
        *sync_lines(
            None if book is None else book.join, BookState.EMPTY if book is None else book.state
        ),
    ]
    lines.append("")
    if view is None:
        state = "none" if book is None else book.state.value
        lines += wrapped(f"BOOK     no usable book to show (state {state}).", indent="")
    else:
        lines += _top_lines(view)
        lines += _levels_lines(view, min(levels, MAX_ROWS))
        lines += _depth_lines(view, record)
    lines += _counts_lines(facts, book)
    if book is not None and book.last_anomaly:
        lines += labelled("NOTE", f"last anomaly of the book: {safe_text(book.last_anomaly)}")
    return finish(lines)
