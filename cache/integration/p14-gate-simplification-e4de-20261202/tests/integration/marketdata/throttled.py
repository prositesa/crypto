"""The throttled feed beside the real-time truth: a recording for the replays of task T18.

Added by the hardening fix of finding H1-01 (2026-10-15).

The weekend recording cannot show how far the all-symbol ``!bookTicker`` lags the exchange: its
per-symbol tracks and its ``!bookTicker`` track come from captures made minutes apart, so a symbol
keeps one of the two, and ``Truth`` answers a REST read from the track the hub receives. The capture
``ws-streams/w1_public_ctl`` (08:02:59 UTC 2026-10-10) is the one connection that carried BOTH: the
``!bookTicker`` of the universe and the real-time ``bookTicker`` of nine symbols. Its trimmed copy
``data/throttled_w1.json.gz`` keeps the ``!bookTicker`` rows of the symbols that are TRADING in the
listings of the recordings and the real-time rows of TSLAUSDT, XAUUSDT and BTCUSD_PERP, unedited,
with their arrival in milliseconds after the first frame of the capture.

``throttled_recording`` lays that track on the weekend recording in place of its ``fstream/public``
frames (the mark price arrays, the trading sessions and the ``dstream`` canaries stay, so every link
lives; the ``dstream`` real-time ``bookTicker`` of BTCUSD_PERP goes, it is of another minute). The
three symbols are ``rest_tracks``: the exchange answers their REST reads from their real-time rows,
which the hub never receives (it watches no symbol), exactly as for the some 800 symbols of the real
universe that only ``!bookTicker`` feeds. The marks are of another minute than the book tops, so the
price deviation of a symbol (rule MD-24) means nothing here; the tests read the book top only.
"""

import gzip
import json
from dataclasses import replace
from functools import cache
from typing import Any, Final

from tests.integration.marketdata.recording import (
    DATA_DIR,
    DSTREAM_PUBLIC,
    FSTREAM_PUBLIC,
    GROUP_UNIVERSE,
    TICKER_SUFFIX,
    Recording,
    load_recording,
    make_frame,
)
from trader_domain.contract_family import ContractVenue

THROTTLED_FILE: Final = DATA_DIR / "throttled_w1.json.gz"
WINDOW_MS: Final = 66_000
"""The replay runs this long (the capture holds 73 s; the track starts ``shift_ms`` into it)."""


@cache
def _raw() -> dict[str, Any]:
    with gzip.open(THROTTLED_FILE, "rt", encoding="utf-8") as handle:
        document: dict[str, Any] = json.loads(handle.read())
    return document


def captured_first_utc_ms() -> int:
    """The UTC arrival of the first frame of the capture (milliseconds)."""
    first: int = _raw()["meta"]["first_frame_utc_ms"]
    return first


def realtime_symbols() -> frozenset[str]:
    """The symbols whose real-time rows the trimmed capture keeps (the ``rest_tracks``)."""
    return frozenset(_raw()["meta"]["realtime"])


@cache
def throttled_recording(shift_ms: int) -> Recording:
    """The capture from ``shift_ms`` after its first frame, on the axis of the weekend recording.

    A frame that arrived ``shift_ms + t`` after the first frame of the capture arrives at ``t``; its
    event times move by as much as its arrival, so the lag of every frame is the captured one.
    """
    base = load_recording("weekend")
    move_ms = base.origin_utc_ms - captured_first_utc_ms() - shift_ms
    frames = [
        frame
        for frame in base.frames
        if frame.link != FSTREAM_PUBLIC
        and not (frame.link == DSTREAM_PUBLIC and frame.stream.endswith(TICKER_SUFFIX))
    ]
    for arrived_ms, stream, data in _raw()["frames"]:
        t_ms = arrived_ms - shift_ms
        if 0 <= t_ms <= WINDOW_MS:
            moved = {**data, "E": data["E"] + move_ms, "T": data["T"] + move_ms}
            frames.append(make_frame(t_ms, FSTREAM_PUBLIC, stream, moved, GROUP_UNIVERSE))
    frames.sort(key=lambda frame: (frame.t_ms, frame.link, frame.stream))
    return replace(
        base,
        name=f"throttled+{shift_ms}",
        window_ms=WINDOW_MS,
        frames=tuple(frames),
        snapshots=(),
        pre_rest=dict.fromkeys(ContractVenue, ()),  # the read of 08:05 is AFTER the capture
        tracked=frozenset(),
        watch=(),
        rest_tracks=realtime_symbols(),
    )
