"""Recorded market sessions (Phase 3, task T18): the captured frames, snapshots and REST rows.

A ``Recording`` is public Binance Futures data captured on Saturday 2026-10-10 between 08:05 and
08:12 UTC from the user's PC (see ``data/README.md``): WebSocket frames of the four connections of
the hub (``fstream/public``, ``fstream/market``, ``dstream/public``, ``dstream/market``), the REST
depth snapshots that were taken beside them, and the REST ``bookTicker`` rows of the last pre-window
read. The frames come from several captures; each track keeps its own spacing and its own lag, and
is moved on the common time axis by a whole number of seconds (event times of the frames are moved
by the same amount, so the lag of every frame is the captured one). Times are milliseconds on that
axis: ``t_ms`` is the moment a frame ARRIVED at the user's PC, ``origin_utc_ms`` is the UTC reading
of the replay clock at ``t_ms == 0``, and the event times (``E``, ``T``) inside the frames are UTC
milliseconds on the same axis.

This module only reads and arranges the data; what the exchange would answer (``truth``), how the
hub is fed (``replay``) and which faults are injected (``faults``) are other modules.
"""

import gzip
import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path
from typing import Any, Final

from tests.conftest import PROJECT_ROOT
from trader_domain.contract_family import ContractVenue

DATA_DIR: Final = Path(__file__).resolve().parent / "data"
RECORDING_FILE: Final = DATA_DIR / "weekend.json.gz"
FAPI_INFO_FILE: Final = DATA_DIR / "exchange_info_fapi.json.gz"
KLINES_FILE: Final = DATA_DIR / "klines_btcusdt.json.gz"
KLINE_HISTORY_FILE: Final = (
    PROJECT_ROOT / "tests" / "unit" / "domain" / "data" / "klines_btcusdt_1m.json"
)
REST_DATA: Final = PROJECT_ROOT / "tests" / "unit" / "binance_market" / "rest_data"
DAPI_INFO_FILE: Final = DATA_DIR / "exchange_info_dapi.json.gz"
SCHEDULE_FILE: Final = REST_DATA / "trading_schedule.json"
EXPIRED_FAPI_FILE: Final = REST_DATA / "book_tickers_fapi.json"
EXPIRED_DAPI_FILE: Final = REST_DATA / "book_tickers_dapi.json"

FSTREAM_PUBLIC: Final = "fstream/public"
FSTREAM_MARKET: Final = "fstream/market"
DSTREAM_PUBLIC: Final = "dstream/public"
DSTREAM_MARKET: Final = "dstream/market"
ALL_BOOK_TICKER: Final = "!bookTicker"
ALL_MARK_PRICE: Final = "!markPrice@arr@1s"
TRADING_SESSION: Final = "tradingSession"
DEPTH_SUFFIX: Final = "@depth@100ms"
TICKER_SUFFIX: Final = "@bookTicker"

EXPIRED_SUFFIX: Final = "_260925"
"""The delivery contracts of September 2026 had expired on the day of the capture (decision D23)."""

GROUP_UNIVERSE: Final = "universe"
GROUP_USDM: Final = "usdm"
"""Frames of the heavy BTCUSDT tracks (50 messages a second): only the short ``usdm`` recording."""


@dataclass(frozen=True, slots=True)
class Frame:
    """One captured frame: when it arrived, on which connection, and its wire text."""

    t_ms: int
    link: str
    stream: str
    data: Any
    group: str
    text: str

    @property
    def symbol(self) -> str | None:
        """The symbol of a per-symbol stream or of a single-object frame, else None."""
        if isinstance(self.data, dict):
            found = self.data.get("s")
            return found if isinstance(found, str) else None
        return None

    @property
    def kind(self) -> str:
        """``bookTicker``, ``depthUpdate``, ``markPriceUpdate`` ... (``list`` for an array)."""
        if isinstance(self.data, dict):
            return str(self.data.get("e", ""))
        return "markPriceUpdate" if self.stream == ALL_MARK_PRICE else "list"


def render(stream: str, data: Any) -> str:
    """The wire text of a combined-form frame (compact JSON, non-ASCII kept)."""
    return json.dumps({"stream": stream, "data": data}, ensure_ascii=False, separators=(",", ":"))


def make_frame(t_ms: int, link: str, stream: str, data: Any, group: str) -> Frame:
    """A frame with its wire text rendered."""
    return Frame(t_ms, link, stream, data, group, render(stream, data))


@dataclass(frozen=True, slots=True)
class CapturedSnapshot:
    """A REST depth body that was captured, and when its answer arrived (``response_ms``)."""

    symbol: str
    venue: ContractVenue
    limit: int
    response_ms: int
    group: str
    body: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class RecordingSpec:
    """Which groups of the file make a recording, and how long it runs."""

    groups: tuple[str, ...]
    window_ms: int


RECORDINGS: Final = {
    "weekend": RecordingSpec((GROUP_UNIVERSE,), 78_000),
    "usdm": RecordingSpec((GROUP_UNIVERSE, GROUP_USDM), 20_000),
}
"""``weekend``: the universe of 117 symbols for 78 s and the books of NVDAUSDT, NAVERUSDT and
BTCUSD_PERP. ``usdm``: the first 20 s of it plus the BTCUSDT book and its 50 messages a second."""


@dataclass(frozen=True, slots=True)
class Recording:
    """A recorded session on the replay time axis (see the module docstring)."""

    name: str
    origin_utc_ms: int
    window_ms: int
    frames: tuple[Frame, ...]
    snapshots: tuple[CapturedSnapshot, ...]
    pre_rest: Mapping[ContractVenue, tuple[dict[str, Any], ...]]
    shifts_ms: Mapping[str, int]
    ghosts: tuple[str, ...]
    tracked: frozenset[str] = field(default_factory=frozenset)
    """Symbols with a per-symbol ``bookTicker`` track (their rows are not in ``!bookTicker``)."""
    watch: tuple[str, ...] = ()
    """Symbols that have a depth track (the hub keeps a book for each)."""
    universe: frozenset[str] | None = None
    """The symbols that are listed (None: all of both hosts); see ``restricted``."""
    rest_tracks: frozenset[str] = field(default_factory=frozenset)
    """Symbols whose REST ``bookTicker`` rows come from their per-symbol real-time track although
    the hub gets only their rows of the throttled ``!bookTicker`` (the REST ``lastUpdateId`` is the
    real-time ``u``, decision D12; ``throttled.py``)."""

    def restricted(self, symbols: Collection[str]) -> "Recording":
        """The same session for fewer symbols: only they are listed, only their rows are kept.

        The mark price rows of the ghost symbols stay (the real arrays carry them all the time); a
        frame that is left without a row is kept empty, so the heartbeat of the arrays goes on.
        """
        keep = frozenset(symbols) | frozenset(self.ghosts)
        frames: list[Frame] = []
        for frame in self.frames:
            if frame.stream == ALL_MARK_PRICE:
                rows = [row for row in frame.data if row["s"] in keep]
                frames.append(make_frame(frame.t_ms, frame.link, frame.stream, rows, frame.group))
            elif frame.symbol is not None and frame.symbol not in keep:
                continue
            else:
                frames.append(frame)
        listed = frozenset(symbols)
        return replace(
            self,
            name=f"{self.name}[{len(listed)}]",
            frames=tuple(frames),
            snapshots=tuple(item for item in self.snapshots if item.symbol in listed),
            pre_rest={
                venue: tuple(row for row in rows if row["symbol"] in listed)
                for venue, rows in self.pre_rest.items()
            },
            tracked=self.tracked & listed,
            watch=tuple(symbol for symbol in self.watch if symbol in listed),
            universe=listed,
        )

    def paused(self, at_ms: int, gap_ms: int) -> "Recording":
        """The same session with a gap in it: the machine slept from ``at_ms`` for ``gap_ms``.

        Everything that arrives from ``at_ms`` on arrives ``gap_ms`` later, and so do the event
        times inside the frames (the lag of every frame is unchanged); the exchange has nothing to
        say during the gap (a quiet market), so ``Truth`` of the new recording answers the REST
        reads of the time after the gap with the state after it.
        """
        frames = [_moved(frame, gap_ms) if frame.t_ms >= at_ms else frame for frame in self.frames]
        snapshots = tuple(
            _moved_snapshot(item, gap_ms) if item.response_ms >= at_ms else item
            for item in self.snapshots
        )
        return replace(
            self,
            name=f"{self.name}+pause",
            window_ms=self.window_ms + gap_ms,
            frames=tuple(frames),
            snapshots=snapshots,
        )

    def frames_of(self, link: str) -> tuple[Frame, ...]:
        """The frames of one connection, in arrival order."""
        return tuple(frame for frame in self.frames if frame.link == link)


def _moved(frame: Frame, gap_ms: int) -> Frame:
    """A frame that arrives ``gap_ms`` later, with its event times moved by as much."""
    data = frame.data
    if isinstance(data, list):  # a mark array: E of every row (T is the next funding time)
        moved: Any = [{**row, "E": row["E"] + gap_ms} for row in data]
    else:
        kind = data.get("e")
        moved = dict(data)
        if "E" in moved:
            moved["E"] += gap_ms
        if kind in ("bookTicker", "depthUpdate") and "T" in moved:
            moved["T"] += gap_ms
    return make_frame(frame.t_ms + gap_ms, frame.link, frame.stream, moved, frame.group)


def _moved_snapshot(item: CapturedSnapshot, gap_ms: int) -> CapturedSnapshot:
    body = {**item.body, "E": item.body["E"] + gap_ms, "T": item.body["T"] + gap_ms}
    return replace(item, response_ms=item.response_ms + gap_ms, body=body)


@cache
def _raw() -> dict[str, Any]:
    with gzip.open(RECORDING_FILE, "rt", encoding="utf-8") as handle:
        document: dict[str, Any] = json.loads(handle.read())
    return document


@dataclass(frozen=True, slots=True)
class KlineRecording:
    """The 1m kline stream of BTCUSDT and the REST page that ends just before it.

    ``frames`` are ``(arrival ms after origin_utc_ms, data of the kline message)``; the stream is
    the capture of 08:05:56 to 08:07:15 moved back by five minutes (the event times and the bar
    times inside it with it), so that its first bar, 08:00, follows the last CLOSED bar of the
    captured REST page (07:59, fetched at 08:00:31; its last row is the forming bar of 08:00 and is
    left out). ``history_rows`` are the 498 closed 12-slot rows of that page, unedited.
    """

    origin_utc_ms: int
    frames: tuple[tuple[int, dict[str, Any]], ...]
    history_rows: tuple[list[Any], ...]


@cache
def load_klines() -> KlineRecording:
    """The kline recording (see ``KlineRecording``)."""
    with gzip.open(KLINES_FILE, "rt", encoding="utf-8") as handle:
        raw: dict[str, Any] = json.loads(handle.read())
    page: dict[str, Any] = json.loads(KLINE_HISTORY_FILE.read_text(encoding="utf-8"))
    return KlineRecording(
        origin_utc_ms=raw["origin_utc_ms"],
        frames=tuple((t_ms, data) for t_ms, data in raw["frames"]),
        history_rows=tuple(page["rows"][:-1]),
    )


def fapi_info_body() -> dict[str, Any]:
    """The trimmed ``exchangeInfo`` body of USD-M (real rows, fewer of them)."""
    with gzip.open(FAPI_INFO_FILE, "rt", encoding="utf-8") as handle:
        body: dict[str, Any] = json.loads(handle.read())
    return body


def dapi_info_body() -> dict[str, Any]:
    """The trimmed ``exchangeInfo`` body of COIN-M (real rows, fewer of them)."""
    with gzip.open(DAPI_INFO_FILE, "rt", encoding="utf-8") as handle:
        body: dict[str, Any] = json.loads(handle.read())
    return body


def schedule_body() -> dict[str, Any]:
    """The captured ``tradingSchedule`` body."""
    body: dict[str, Any] = json.loads(SCHEDULE_FILE.read_text(encoding="utf-8"))
    return body


def expired_rows(venue: ContractVenue) -> tuple[dict[str, Any], ...]:
    """The captured REST ``bookTicker`` rows of EXPIRED delivery contracts (zero prices, D23)."""
    path = EXPIRED_FAPI_FILE if venue is ContractVenue.USD_M else EXPIRED_DAPI_FILE
    rows: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    return tuple(row for row in rows if row["symbol"].endswith(EXPIRED_SUFFIX))


def _mark_frames(raw: dict[str, Any]) -> list[Frame]:
    """The mark price arrays of the file (stored by column) as frames of ``fstream/market``."""
    marks = raw["marks"]
    rows_by_frame: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for group in ("a", "b"):
        for symbol in marks["order"][group]:
            series = marks["series"][symbol]
            for position, index in enumerate(series["n"]):
                rows_by_frame.setdefault((group, index), []).append(
                    {
                        "e": series["e"],
                        "E": marks["frames"][group][index][1],
                        "s": symbol,
                        "p": series["p"][position],
                        "ap": series["p"][position],
                        "P": series["P"][position],
                        "i": series["i"][position],
                        "r": series["r"][position],
                        "T": series["T"],
                        "st": series["st"],
                    }
                )
    frames: list[Frame] = []
    for group in ("a", "b"):
        for index, (t_ms, _) in enumerate(marks["frames"][group]):
            rows = rows_by_frame.get((group, index), [])
            frames.append(make_frame(t_ms, FSTREAM_MARKET, ALL_MARK_PRICE, rows, GROUP_UNIVERSE))
    return frames


def _per_symbol_symbols(frames: list[Frame]) -> tuple[frozenset[str], tuple[str, ...]]:
    """The symbols with a per-symbol ``bookTicker`` track, and those with a depth track."""
    tracked: set[str] = set()
    watch: dict[str, None] = {}
    for frame in frames:
        symbol = frame.symbol
        if symbol is None:
            continue
        if frame.stream.endswith(TICKER_SUFFIX) and frame.stream != ALL_BOOK_TICKER:
            tracked.add(symbol)
        if frame.stream.endswith(DEPTH_SUFFIX):
            watch.setdefault(symbol)
    return frozenset(tracked), tuple(watch)


@cache
def load_recording(name: str) -> Recording:
    """The recording ``name`` (``weekend`` or ``usdm``); cached, it is immutable."""
    spec = RECORDINGS[name]
    raw = _raw()
    meta = raw["meta"]
    frames: list[Frame] = []
    for t_ms, link, stream, data, group in raw["frames"]:
        if group in spec.groups and t_ms <= spec.window_ms:
            frames.append(make_frame(t_ms, link, stream, data, group))
    frames.extend(frame for frame in _mark_frames(raw) if frame.t_ms <= spec.window_ms)
    tracked, watch = _per_symbol_symbols(frames)
    kept = [
        frame
        for frame in frames
        if not (frame.stream == ALL_BOOK_TICKER and frame.symbol in tracked)
    ]
    kept.sort(key=lambda frame: (frame.t_ms, frame.link, frame.stream))
    snapshots = tuple(
        CapturedSnapshot(
            symbol=item["symbol"],
            venue=ContractVenue[item["venue"]],
            limit=item["limit"],
            response_ms=item["response_ms"],
            group=item["group"],
            body=item["body"],
        )
        for item in raw["snapshots"]
        if item["group"] in spec.groups and item["symbol"] in watch
    )
    pre = raw["pre_rest"]
    return Recording(
        name=name,
        origin_utc_ms=meta["origin_utc_ms"],
        window_ms=spec.window_ms,
        frames=tuple(kept),
        snapshots=snapshots,
        pre_rest={
            ContractVenue.USD_M: tuple(pre["fapi"]),
            ContractVenue.COIN_M: tuple(pre["dapi"]),
        },
        shifts_ms=dict(meta["shifts_ms"]),
        ghosts=tuple(meta["ghosts"]),
        tracked=tracked,
        watch=watch,
    )
