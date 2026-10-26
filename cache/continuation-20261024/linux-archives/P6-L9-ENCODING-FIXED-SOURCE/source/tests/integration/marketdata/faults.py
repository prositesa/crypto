"""Faults for the replay (Phase 3, task T18): what goes wrong between the exchange and the hub.

A fault changes what the hub is DELIVERED (frames dropped, repeated, reordered or rewritten), the
connections (a socket cut), or the REST side; it never changes the exchange (``Truth``): the
exchange still has the event that was lost. Each builder takes the recording and returns a
``Fault``: the delivered timeline, a ``setup`` that registers actions on the ``Replay`` (a socket
cut, an outage), and ``facts``: what exactly was done (which event, at which replay time), for the
test to check the hub's answer against.

An event for a fault is CHOSEN from the recording so that the fault is clean: a top corruption lands
on an event that touches the best price and stays there for two more events (the cross-check needs
two mismatches in a row), a deep corruption lands on a level that no later event rewrites, and so
on.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Final

from tests.integration.marketdata.recording import (
    ALL_MARK_PRICE,
    DEPTH_SUFFIX,
    TICKER_SUFFIX,
    Frame,
    Recording,
    make_frame,
)
from tests.integration.marketdata.replay import KEYS, Replay, ReplayResult
from tests.integration.marketdata.truth import EventInfo, Truth
from trader_domain.market_ports import MarketRestError, MarketRestFault

if TYPE_CHECKING:
    from tests.integration.marketdata.replay_rest import ReplayRest

DEEP_RANK: Final = 30
"""A level is DEEP when it lies beyond the 30th best price of its side (and within the first 60,
which the scan keeps, so that it is inside the 100 levels that a test compares)."""
PERSISTENCE: Final = 2
"""Events after the corrupted one that must leave the corrupted level and the touch alone."""
DELIVERY_MARGIN_MS: Final = 1_500
"""A fault is applied at least this long before the end of the replay (the hub has handled it)."""
SHIFT_FACTOR: Final = Decimal("1.012")
"""120 basis points: a mark price moved up by 1.2 percent."""
BAND_FACTOR: Final = Decimal("1.0075")
"""75 basis points: above the warning of ``data.warn_dev_bps`` (50), below the limit (100)."""
LATE_E_MS: Final = 3_500
"""The event time of a late frame is this far behind its arrival."""


@dataclass(frozen=True, slots=True)
class Fault:
    """One fault: the timeline that is delivered, what to register on the replay, what was done."""

    name: str
    frames: tuple[Frame, ...]
    setup: Callable[[Replay], None]
    facts: Mapping[str, Any]


def _nothing(replay: Replay) -> None:
    del replay


def with_data(frame: Frame, data: Any) -> Frame:
    """A copy of ``frame`` carrying other data (the wire text is rendered again)."""
    return make_frame(frame.t_ms, frame.link, frame.stream, data, frame.group)


def depth_stream(symbol: str) -> str:
    """The name of the diff depth stream of a symbol."""
    return symbol.lower() + DEPTH_SUFFIX


def ticker_stream(symbol: str) -> str:
    """The name of the per-symbol ``bookTicker`` stream."""
    return symbol.lower() + TICKER_SUFFIX


def depth_events(recording: Recording, symbol: str) -> list[Frame]:
    """The recorded depth events of a symbol, in the order of their update ids."""
    found = [f for f in recording.frames if f.stream == depth_stream(symbol)]
    return sorted(found, key=lambda frame: frame.data["u"])


def _index_after(frames: Sequence[Frame], onset_ms: int) -> int:
    for index, frame in enumerate(frames):
        if frame.t_ms >= onset_ms:
            return index
    raise AssertionError("no frame after the onset")


def _timeline(recording: Recording) -> list[Frame]:
    return list(recording.frames)


def _facts(frame: Frame, **more: Any) -> dict[str, Any]:
    return {
        "onset_ms": frame.t_ms,
        "first_id": frame.data.get("U"),
        "last_id": frame.data.get("u"),
        "prev_id": frame.data.get("pu"),
        **more,
    }


# ---------------------------------------------------------------------------------------------
# Depth stream faults: drop, repeat, swap
# ---------------------------------------------------------------------------------------------


def drop_event(recording: Recording, victim: str, onset_ms: int) -> Fault:
    """Drop one depth event: the next one carries a ``pu`` that does not chain (GAP)."""
    events = depth_events(recording, victim)
    target = events[_index_after(events, onset_ms)]
    timeline = [frame for frame in _timeline(recording) if frame is not target]
    return Fault("drop", tuple(timeline), _nothing, _facts(target, victim=victim))


def repeat_event(recording: Recording, victim: str, onset_ms: int) -> Fault:
    """Deliver one depth event twice in a row (a duplicate: IGNORED_OLD, no change of state)."""
    events = depth_events(recording, victim)
    target = events[_index_after(events, onset_ms)]
    timeline = _timeline(recording)
    timeline.insert(timeline.index(target) + 1, target)
    return Fault("repeat", tuple(timeline), _nothing, _facts(target, victim=victim))


def swap_events(recording: Recording, victim: str, onset_ms: int) -> Fault:
    """Deliver two consecutive depth events in the wrong order (the later first: GAP)."""
    events = depth_events(recording, victim)
    position = _index_after(events, onset_ms)
    while events[position + 1].t_ms <= events[position].t_ms:
        position += 1
    first, second = events[position], events[position + 1]
    swapped_second = replace(second, t_ms=first.t_ms)
    swapped_first = replace(first, t_ms=second.t_ms)
    timeline = [f for f in _timeline(recording) if f is not first and f is not second]
    timeline.extend((swapped_second, swapped_first))
    return Fault(
        "swap",
        tuple(sorted(timeline, key=lambda frame: frame.t_ms)),
        _nothing,
        _facts(first, victim=victim, second_last_id=second.data["u"]),
    )


# ---------------------------------------------------------------------------------------------
# Depth content faults: the top, a deep level, a crossed book
# ---------------------------------------------------------------------------------------------


def _levels_of(frame: Frame, side: str) -> list[list[str]]:
    return [list(level) for level in frame.data[side]]


def _plus_one(quantity: str) -> str:
    return str(Decimal(quantity) + 1)


def _touch_event(infos: Sequence[EventInfo], onset_ms: int) -> tuple[int, str, int] | None:
    """The first event after the onset that rewrites the best price of one side and leaves it alone
    for the next ``PERSISTENCE`` events: (position, side, level index in the event)."""
    for position, info in enumerate(infos):
        if info.frame.t_ms < onset_ms or info.top is None:
            continue
        later = infos[position + 1 : position + 1 + PERSISTENCE]
        if len(later) < PERSISTENCE:
            return None
        for side, price in (("b", info.top.bid), ("a", info.top.ask)):
            levels = info.frame.data[side]
            found = [i for i, level in enumerate(levels) if Decimal(level[0]) == price]
            if not found or Decimal(levels[found[0]][1]) == 0:
                continue
            steady = all(
                next_info.top is not None
                and (next_info.top.bid if side == "b" else next_info.top.ask) == price
                and all(Decimal(level[0]) != price for level in next_info.frame.data[side])
                for next_info in later
            )
            if steady:
                return position, side, found[0]
    return None


def corrupt_top(recording: Recording, truth: Truth, victim: str, onset_ms: int) -> Fault:
    """Change the quantity of the best bid (or ask) in one depth event, the ``pu`` chain intact."""
    infos = truth.scan(victim)
    chosen = _touch_event(infos, onset_ms)
    if chosen is None:
        raise AssertionError(f"{victim}: no event that touches the top after {onset_ms} ms")
    position, side, index = chosen
    target = infos[position].frame
    data = dict(target.data)
    levels = _levels_of(target, side)
    original = levels[index][1]
    levels[index][1] = _plus_one(original)
    data[side] = levels
    corrupted = with_data(target, data)
    timeline = [corrupted if frame is target else frame for frame in _timeline(recording)]
    return Fault(
        "corrupt_top",
        tuple(timeline),
        _nothing,
        _facts(target, victim=victim, side=side, price=levels[index][0], quantity=original),
    )


def _deep_event(
    infos: Sequence[EventInfo], onset_ms: int, until_ms: int
) -> tuple[int, str, int] | None:
    """An event after the onset with a level beyond the 30th price whose price no later event
    mentions before ``until_ms`` (so the corruption stays in the book to the end of the replay)."""
    mentioned_later: dict[tuple[str, str], int] = {}
    for position, info in enumerate(infos):
        if info.frame.t_ms > until_ms:
            break
        for side in ("b", "a"):
            for level in info.frame.data[side]:
                mentioned_later[(side, level[0])] = position
    for position, info in enumerate(infos):
        if info.frame.t_ms < onset_ms or len(info.bid_levels) < DEEP_RANK:
            continue
        if info.frame.t_ms > until_ms - DELIVERY_MARGIN_MS:
            break
        for side, prices in (("b", info.bid_levels), ("a", info.ask_levels)):
            edge, last = prices[DEEP_RANK - 1], prices[-1]
            for i, level in enumerate(info.frame.data[side]):
                price = Decimal(level[0])
                inside = last <= price < edge if side == "b" else edge < price <= last
                if (
                    inside
                    and Decimal(level[1]) > 0
                    and mentioned_later[(side, level[0])] == position
                ):
                    return position, side, i
    return None


def corrupt_deep(
    recording: Recording, truth: Truth, victim: str, onset_ms: int, until_ms: int
) -> Fault:
    """Change the quantity of a deep level in one depth event, the ``pu`` chain intact."""
    infos = truth.scan(victim)
    chosen = _deep_event(infos, onset_ms, until_ms)
    if chosen is None:
        raise AssertionError(f"{victim}: no deep level to corrupt after {onset_ms} ms")
    position, side, index = chosen
    target = infos[position].frame
    data = dict(target.data)
    levels = _levels_of(target, side)
    original = levels[index][1]
    levels[index][1] = _plus_one(original)
    data[side] = levels
    timeline = [
        with_data(target, data) if frame is target else frame for frame in _timeline(recording)
    ]
    return Fault(
        "corrupt_deep",
        tuple(timeline),
        _nothing,
        _facts(target, victim=victim, side=side, price=levels[index][0], quantity=original),
    )


def crossed_book(recording: Recording, truth: Truth, victim: str, onset_ms: int) -> Fault:
    """Add to one depth event a bid at the price of the best ask: the book is crossed."""
    infos = truth.scan(victim)
    position = next(
        i for i, info in enumerate(infos) if info.frame.t_ms >= onset_ms and info.ask_levels
    )
    info = infos[position]
    target = info.frame
    data = dict(target.data)
    bids = _levels_of(target, "b")
    ask = str(info.ask_levels[0])
    bids = [level for level in bids if level[0] != ask] + [[ask, "1"]]
    data["b"] = bids
    timeline = [
        with_data(target, data) if frame is target else frame for frame in _timeline(recording)
    ]
    return Fault("crossed_book", tuple(timeline), _nothing, _facts(target, victim=victim, ask=ask))


def crossed_ticker(recording: Recording, victim: str, onset_ms: int) -> Fault:
    """Swap the bid and the ask of one ``bookTicker`` row: a crossed top."""
    rows = [f for f in recording.frames if f.stream == ticker_stream(victim)]
    target = rows[_index_after(rows, onset_ms)]
    data = dict(target.data)
    data["b"], data["B"], data["a"], data["A"] = (
        target.data["a"],
        target.data["A"],
        target.data["b"],
        target.data["B"],
    )
    timeline = [
        with_data(target, data) if frame is target else frame for frame in _timeline(recording)
    ]
    return Fault(
        "crossed_ticker",
        tuple(timeline),
        _nothing,
        {"onset_ms": target.t_ms, "victim": victim, "last_id": target.data["u"]},
    )


# ---------------------------------------------------------------------------------------------
# A stream that stops, a socket that is cut, marks that freeze or shift, a lag
# ---------------------------------------------------------------------------------------------


def stop_symbol(recording: Recording, victim: str, onset_ms: int) -> Fault:
    """Stop every stream frame of one symbol from the onset on (the exchange goes on)."""
    kept = [
        frame
        for frame in _timeline(recording)
        if not (
            frame.t_ms >= onset_ms and frame.stream != ALL_MARK_PRICE and frame.symbol == victim
        )
    ]
    return Fault("stop_symbol", tuple(kept), _nothing, {"onset_ms": onset_ms, "victim": victim})


def cut_socket(recording: Recording, link: str, onset_ms: int) -> Fault:
    """Reset the TCP connection of one link at the onset."""

    def setup(replay: Replay) -> None:
        def reset(running: Replay) -> None:
            for peer in running.rig.peers(KEYS[link]):
                peer.reset_peer()

        replay.at(onset_ms, f"reset {link}", reset)

    return Fault(
        "cut_socket", tuple(_timeline(recording)), setup, {"onset_ms": onset_ms, "link": link}
    )


def _without_symbol(frame: Frame, victim: str) -> Frame:
    rows = [row for row in frame.data if row["s"] != victim]
    return with_data(frame, rows)


def freeze_marks(recording: Recording, victim: str, onset_ms: int) -> Fault:
    """Drop the mark price rows of one symbol from the onset on; the arrays go on without it."""
    timeline = [
        _without_symbol(frame, victim)
        if frame.stream == ALL_MARK_PRICE and frame.t_ms >= onset_ms
        else frame
        for frame in _timeline(recording)
    ]
    last = max(
        (
            f.t_ms
            for f in recording.frames
            if f.stream == ALL_MARK_PRICE
            and f.t_ms < onset_ms
            and any(row["s"] == victim for row in f.data)
        ),
        default=0,
    )
    return Fault(
        "freeze_marks",
        tuple(timeline),
        _nothing,
        {"onset_ms": onset_ms, "victim": victim, "last_row_ms": last},
    )


def shift_marks(
    recording: Recording,
    victim: str,
    onset_ms: int,
    duration_ms: int,
    label: str,
    *,
    factor: Decimal = SHIFT_FACTOR,
) -> Fault:
    """Move the mark price of one symbol by ``factor`` (120 bps unless told otherwise).

    The rows whose event time is in ``[E0, E0 + duration_ms)`` are moved, where ``E0`` is the event
    time of the first row after the onset."""
    arrays = [f for f in recording.frames if f.stream == ALL_MARK_PRICE and f.t_ms >= onset_ms]
    rows = [(f, row) for f in arrays for row in f.data if row["s"] == victim]
    first_event = rows[0][1]["E"]
    shifted: dict[int, Frame] = {}
    count = 0
    for frame, row in rows:
        if row["E"] < first_event + duration_ms:
            data = [dict(item) for item in frame.data]
            for item in data:
                if item["s"] == victim:
                    price = Decimal(row["p"])
                    moved = (price * factor).quantize(price)
                    item["p"] = item["ap"] = format(moved, "f")
            shifted[id(frame)] = with_data(frame, data)
            count += 1
    timeline = [shifted.get(id(frame), frame) for frame in _timeline(recording)]
    return Fault(
        label,
        tuple(timeline),
        _nothing,
        {
            "onset_ms": rows[0][0].t_ms,
            "victim": victim,
            "rows_shifted": count,
            "duration_ms": duration_ms,
        },
    )


def late_events(recording: Recording, onset_ms: int, duration_ms: int) -> Fault:
    """Make the event time of the ticker, depth and session frames that arrive in the span
    ``LATE_E_MS`` older than it was (a feed that is late by 3.5 s). The mark arrays are left alone:
    the store refuses a mark whose event time goes back (a regression), which would be a second
    fault."""
    timeline: list[Frame] = []
    changed = 0
    for frame in _timeline(recording):
        in_span = onset_ms <= frame.t_ms < onset_ms + duration_ms
        if (
            in_span
            and isinstance(frame.data, dict)
            and "E" in frame.data
            and frame.stream != ALL_MARK_PRICE
        ):
            data = dict(frame.data)
            data["E"] -= LATE_E_MS
            if "T" in data and frame.data.get("e") in ("bookTicker", "depthUpdate"):
                data["T"] -= LATE_E_MS
            timeline.append(with_data(frame, data))
            changed += 1
        else:
            timeline.append(frame)
    return Fault(
        "late_events",
        tuple(timeline),
        _nothing,
        {"onset_ms": onset_ms, "duration_ms": duration_ms, "frames_changed": changed},
    )


def reconcile_outage(recording: Recording) -> Fault:
    """The REST ``bookTicker`` read fails from the start: no proof is ever taken."""

    def setup(replay: Replay) -> None:
        rest: ReplayRest = replay.rest
        rest.broken["book_tickers"] = MarketRestError(MarketRestFault.TIMEOUT, "scripted outage")

    return Fault("reconcile_outage", tuple(_timeline(recording)), setup, {"onset_ms": 0})


def run_fault(recording: Recording, fault: Fault, **options: Any) -> ReplayResult:
    """Play ``recording`` with ``fault`` delivered; ``options`` go to ``Replay``."""
    replay = Replay(recording, frames=fault.frames, **options)
    fault.setup(replay)
    return replay.run()
