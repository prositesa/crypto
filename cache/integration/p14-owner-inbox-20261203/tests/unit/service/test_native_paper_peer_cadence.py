"""Peer protocol DATA only: complete universe and real sockets, never native permission."""

from __future__ import annotations

import asyncio
import json
from typing import cast
from unittest.mock import patch

import pytest
from websockets.asyncio.client import connect

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.service import test_native_paper_order_records as original
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.market_models import StreamHost

Universe = dict[tuple[str, int], tuple[dict[str, object], dict[str, object]]]


@pytest.fixture
def universe() -> Universe:
    """The actual captured sixty remaining TRADING contracts; no Runtime or owner."""
    return original._declared_universe_payloads(1_794_200_000_000)


def _wire(topic: str, now_ms: int, sequence: int = 1) -> str:
    """Original peer JSON, with the default array's declared name only when requested."""
    actual_topic = "!markPrice@arr@1s" if topic == "!markPrice@arr" else topic
    wire = peer.synthetic_frame(actual_topic, now_ms, sequence)
    assert wire is not None
    document = json.loads(wire)
    document["stream"] = topic
    return json.dumps(document)


def _topics(wires: list[str]) -> list[str]:
    return [cast("str", json.loads(wire)["stream"]) for wire in wires]


@pytest.mark.parametrize(
    ("topic", "period_s", "rows"),
    [
        ("!bookTicker", 5, 61),
        ("!markPrice@arr@1s", 1, 1),
        ("!markPrice@arr", 3, 1),
        ("btcusd_perp@markPrice@1s", 1, 1),
    ],
)
def test_topic_is_immediate_then_due_at_the_exact_monotonic_boundary(
    universe: Universe, topic: str, period_s: int, rows: int
) -> None:
    due: dict[str, int] = {}
    anchor = 7 * NS_PER_S
    first = [_wire(topic, 1_794_200_000_000)]
    assert (
        len(
            original._expanded_universe_frames(
                first, 1_794_200_000_000, 1, universe, now_mono_ns=anchor, due=due
            )
        )
        == rows
    )
    later = [_wire(topic, 1_794_200_010_000, 2)]
    assert (
        original._expanded_universe_frames(
            later,
            1_794_200_010_000,
            2,
            universe,
            now_mono_ns=anchor + period_s * NS_PER_S - 1,
            due=due,
        )
        == []
    )
    eligible = original._expanded_universe_frames(
        later,
        1_794_200_010_000,
        2,
        universe,
        now_mono_ns=anchor + period_s * NS_PER_S,
        due=due,
    )
    assert len(eligible) == rows
    if topic in ("!markPrice@arr", "!markPrice@arr@1s"):
        assert len(json.loads(eligible[0])["data"]) == 61
    else:
        assert json.loads(eligible[0])["data"] == json.loads(later[0])["data"]


def test_topics_are_independent_and_other_frames_are_byte_exact(universe: Universe) -> None:
    due: dict[str, int] = {}
    untouched = [
        _wire("btcusd_perp@depth@100ms", 1000),
        json.dumps({"stream": "btcusdt@kline_1m", "data": {"e": "kline", "E": 1000}}),
    ]
    top = _wire("!bookTicker", 1000)
    mark = _wire("!markPrice@arr@1s", 1000)
    scalar = _wire("btcusd_perp@markPrice@1s", 1000)
    first = original._expanded_universe_frames(
        [top, mark, scalar, *untouched], 1000, 1, universe, now_mono_ns=0, due=due
    )
    assert first[-2:] == untouched
    blocked = original._expanded_universe_frames(
        [top, mark, scalar, *untouched],
        1200,
        2,
        universe,
        now_mono_ns=200 * NS_PER_MS,
        due=due,
    )
    assert blocked == untouched
    marks_due = original._expanded_universe_frames(
        [top, mark, scalar, *untouched], 2000, 3, universe, now_mono_ns=NS_PER_S, due=due
    )
    assert _topics(marks_due) == [
        "!markPrice@arr@1s",
        "btcusd_perp@markPrice@1s",
        *_topics(untouched),
    ]
    assert marks_due[-2:] == untouched


def test_new_connection_is_immediate_and_delayed_turn_never_catches_up(universe: Universe) -> None:
    first: dict[str, int] = {}
    second: dict[str, int] = {}
    wire = [_wire("!bookTicker", 1000)]
    for due in (first, second):
        assert (
            len(original._expanded_universe_frames(wire, 1000, 1, universe, now_mono_ns=0, due=due))
            == 61
        )
    assert (
        original._expanded_universe_frames(wire, 1001, 2, universe, now_mono_ns=1, due=first) == []
    )
    fresh = [_wire("!bookTicker", 31_000, 20)]
    caught = original._expanded_universe_frames(
        fresh, 31_000, 20, universe, now_mono_ns=30 * NS_PER_S, due=first
    )
    assert len(caught) == 61
    assert caught[0] == fresh[0]
    assert (
        original._expanded_universe_frames(
            fresh, 31_000, 20, universe, now_mono_ns=30 * NS_PER_S + 1, due=first
        )
        == []
    )


def test_original_overrate_control_and_complete_eligible_payloads(universe: Universe) -> None:
    due: dict[str, int] = {}
    old_top_count = new_top_count = old_mark_rows = new_mark_rows = 0
    for turn in range(5):
        now_ms = 1_794_200_000_000 + 200 * turn
        wires = [_wire("!bookTicker", now_ms, turn + 1), _wire("!markPrice@arr@1s", now_ms)]
        # Independent old-recipe control: every0.2s turn selected all61 rows.
        old_top_count += 1 + len(universe)
        old_mark_rows += len(json.loads(wires[1])["data"]) + len(universe)
        selected = original._expanded_universe_frames(
            wires, now_ms, turn + 1, universe, now_mono_ns=turn * 200 * NS_PER_MS, due=due
        )
        new_top_count += _topics(selected).count("!bookTicker")
        new_mark_rows += sum(
            len(json.loads(wire)["data"])
            for wire in selected
            if json.loads(wire)["stream"] == "!markPrice@arr@1s"
        )
        if turn == 0:
            original._check_declared_universe_wire(selected, universe)
    assert old_top_count == old_mark_rows == 305
    assert new_top_count == new_mark_rows == 61


def test_original_peer_real_clock_preserves_all61_and_independent_topic_schedules() -> None:
    """Real original server/thread/control/socket; fixture DATA, no Source or risk permission."""
    clock = SystemClock()
    universe = original._declared_universe_payloads(clock.now_utc_ns() // NS_PER_MS)
    old_frames = peer.synthetic_frames
    held: dict[int, tuple[dict[str, int], dict[str, int]]] = {}
    sent: dict[str, list[int]] = {"!bookTicker": [], "!markPrice@arr@1s": []}

    def frames(names: list[str], now_ms: int, counters: dict[str, int]) -> list[str]:
        connection = held.setdefault(id(counters), (counters, {}))
        assert connection[0] is counters
        now = clock.monotonic_ns()
        result = original._expanded_universe_frames(
            old_frames(names, now_ms, counters),
            now_ms,
            counters.get("!bookTicker", 0),
            universe,
            now_mono_ns=now,
            due=connection[1],
        )
        selected = set(_topics(result))
        for topic, moments in sent.items():
            if topic in selected:
                moments.append(now)
        return result

    async def receive(origin: str) -> None:
        tops: dict[int, set[tuple[str, int]]] = {}
        marks: list[set[tuple[str, int]]] = []
        depths = 0
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), connect(origin) as socket:
            await socket.send(
                json.dumps(
                    {
                        "method": "SUBSCRIBE",
                        "params": ["!bookTicker", "!markPrice@arr@1s", "btcusd_perp@depth@100ms"],
                        "id": 1,
                    }
                )
            )
            assert json.loads(await socket.recv()) == {"result": None, "id": 1}
            while len(tops) < 2 or min(map(len, tops.values()), default=0) < 61:
                document = json.loads(await socket.recv())
                topic = document["stream"]
                data = document["data"]
                if topic == "!bookTicker":
                    tops.setdefault(data["E"], set()).add((data["s"], data["st"]))
                elif topic == "!markPrice@arr@1s":
                    marks.append({(row["s"], row["st"]) for row in data})
                else:
                    assert topic == "btcusd_perp@depth@100ms"
                    depths += 1
        expected = {("BTCUSDT", 1), *universe}
        assert len(expected) == 61
        assert all(members == expected for members in tops.values())
        assert len(marks) >= 2
        assert all(members == expected for members in marks)
        assert depths > len(marks)  # Original0.2s healthy depth loop was not gated by mark/top.

    # Fixture creation stays outside the running test loop; original server cleanup owns threads.
    with peer.LoopbackStreams() as servers, patch.object(peer, "synthetic_frames", frames):
        asyncio.run(receive(servers.origins[StreamHost.FSTREAM]))
    assert peer.synthetic_frames is old_frames
    assert len(sent["!bookTicker"]) >= 2
    assert all(
        b - a >= 5 * NS_PER_S
        for a, b in zip(sent["!bookTicker"], sent["!bookTicker"][1:], strict=False)
    )
    assert all(
        b - a >= NS_PER_S
        for a, b in zip(sent["!markPrice@arr@1s"], sent["!markPrice@arr@1s"][1:], strict=False)
    )
    held.clear()
