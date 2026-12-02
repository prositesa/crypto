"""The recorded synchronisation cases as replays (Phase 3, task T18, plan test d).

The seven captured cases of ``tests/unit/domain/data`` (a REST depth snapshot and the diff depth
events around it, from four captures of 2026-10-10) are played into the WHOLE hub: the events
become wire frames of a depth stream on the right connection (``fstream/public`` for USD-M,
``dstream/public`` for COIN-M), arrive 100 ms apart, and the snapshot answers the hub's read at the
place in the sequence where it arrived on the wire (``snapshot_after_events`` events were already
buffered; for a quiet symbol none, and the snapshot is read after the 5 s seeding wait). The rest of
the hub is the recorded weekend session (heartbeats, marks, proofs) for two symbols, so the links
live as they do in the other replays.

``spot_rule_syncs`` is the documented Spot procedure, written out as a reference (drop the events
with ``u <= L``, the first event must satisfy ``U <= L + 1 <= u``, every next event needs
``U == previous u + 1``). It is the rule that the plan's decision D2 says is WRONG for Futures; a
test counts how many recorded cases it fails.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any, Final

from tests.integration.marketdata.recording import (
    DEPTH_SUFFIX,
    DSTREAM_PUBLIC,
    FSTREAM_PUBLIC,
    CapturedSnapshot,
    Frame,
    Recording,
    load_recording,
    make_frame,
)
from tests.integration.marketdata.replay import Replay, ReplayResult
from tests.unit.domain.order_book_support import CASE_NAMES, Case, load_case
from trader_domain.contract_family import ContractVenue
from trader_domain.order_book import BookState

EVENT_SPACING_MS: Final = 100
FIRST_EVENT_MS: Final = 3_000
"""The first event of a case arrives here (the hub's links are live at 1 s)."""
QUIET_FIRST_EVENT_MS: Final = 9_000
"""For a quiet symbol the first event comes after the 5 s seeding wait and the snapshot."""
QUIET_SNAPSHOT_MS: Final = 7_000
TAIL_MS: Final = 4_000
COIN_M_CASE: Final = "btcusd_perp_coinm"
ANCHOR: Final = "ETHUSDT"
"""A second symbol that keeps the universe streams of the replay busy."""
COIN_M_ANCHOR: Final = "BTCUSD_PERP"
"""A listed COIN-M symbol: the exchange never answers an empty ``exchangeInfo`` of a host, and the
original read pipeline refuses one (``parse_listing``: ``symbols`` none parsed), so the restricted
universe of a USD-M case keeps one symbol of each host."""


@dataclass(frozen=True, slots=True)
class CaseReplay:
    """A case played into the hub: the case and the result."""

    case: Case
    result: ReplayResult
    frames: tuple[Frame, ...]

    @property
    def symbol(self) -> str:
        return self.case.symbol


def case_venue(case: Case) -> ContractVenue:
    """COIN-M for the one case of ``dstream``, USD-M for the rest."""
    return ContractVenue.COIN_M if case.name == COIN_M_CASE else ContractVenue.USD_M


def case_recording(case: Case) -> Recording:
    """A recording whose only per-symbol streams are the events and the snapshot of ``case``."""
    base = load_recording("weekend").restricted({ANCHOR, COIN_M_ANCHOR, case.symbol})
    venue = case_venue(case)
    link = DSTREAM_PUBLIC if venue is ContractVenue.COIN_M else FSTREAM_PUBLIC
    quiet = case.snapshot_after == 0
    start = QUIET_FIRST_EVENT_MS if quiet else FIRST_EVENT_MS
    frames = [
        frame
        for frame in base.frames
        if not (frame.symbol == case.symbol and frame.stream.endswith(DEPTH_SUFFIX))
    ]
    for index, event in enumerate(case.raw_events):
        frames.append(
            make_frame(start + index * EVENT_SPACING_MS, link, case.stream, event, "universe")
        )
    if quiet:
        response = QUIET_SNAPSHOT_MS
    else:
        response = start + (case.snapshot_after - 1) * EVENT_SPACING_MS + EVENT_SPACING_MS // 2
    last = start + len(case.raw_events) * EVENT_SPACING_MS
    snapshot = CapturedSnapshot(
        symbol=case.symbol,
        venue=venue,
        limit=case.requested_limit,
        response_ms=response,
        group="universe",
        body=case.raw_snapshot,
    )
    return replace(
        base,
        name=f"case:{case.name}",
        window_ms=last + TAIL_MS,
        frames=tuple(sorted(frames, key=lambda f: (f.t_ms, f.link, f.stream))),
        snapshots=(snapshot,),
        tracked=frozenset(),
        watch=(case.symbol,),
    )


def play_case(name: str) -> CaseReplay:
    """Play one captured case into the hub."""
    case = load_case(name)
    recording = case_recording(case)
    speed = int(case.stream.rsplit("@", 1)[1].removesuffix("ms"))
    replay = Replay(
        recording,
        settings_overrides={
            "book_snapshot_limit": case.requested_limit,
            "book_min_levels": 3,
            "depth_speed_ms": speed,
        },
        policy_overrides={"verify_interval_s": 10},
    )
    return CaseReplay(case, replay.run(), recording.frames)


def case_names() -> tuple[str, ...]:
    """The seven captured cases."""
    return CASE_NAMES


# ---------------------------------------------------------------------------------------------
# The Spot procedure as a reference
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SpotOutcome:
    """Whether the Spot procedure synchronises a sequence, and where it gives up."""

    synced: bool
    reason: str
    index: int | None


def spot_rule_syncs(snapshot_id: int, events: Sequence[dict[str, Any]]) -> SpotOutcome:
    """The Spot procedure over a sequence of ``depthUpdate`` objects, as it is documented.

    1. Drop every event with ``u <= L``.
    2. The first event kept must satisfy ``U <= L + 1 <= u``.
    3. Every later event must have ``U == previous u + 1``.
    """
    kept = [(index, event) for index, event in enumerate(events) if event["u"] > snapshot_id]
    if not kept:
        return SpotOutcome(synced=False, reason="no event past the snapshot", index=None)
    first_index, first = kept[0]
    if not first["U"] <= snapshot_id + 1 <= first["u"]:
        return SpotOutcome(
            synced=False, reason="the first event does not straddle L + 1", index=first_index
        )
    previous = first["u"]
    for index, event in kept[1:]:
        if event["U"] != previous + 1:
            return SpotOutcome(synced=False, reason="U is not previous u + 1", index=index)
        previous = event["u"]
    return SpotOutcome(synced=True, reason="synchronised", index=None)


def hub_book_state(replayed: CaseReplay) -> BookState:
    """The state of the hub's book of the case symbol at the end of the replay."""
    view = replayed.result.books.get(replayed.symbol)
    assert view is not None, replayed.symbol
    return view.state
