"""Shared helpers of the stream decoder tests: the captured frames of the data directory.

The files are CAPTURED public Binance Futures frames (see data/README.md). This module loads them
and offers the small JSON edits that the rejection tests use; it does not decode anything itself.
"""

import copy
import gzip
import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Final

DATA_DIR: Final = Path(__file__).resolve().parent / "data"
README: Final = DATA_DIR / "README.md"
MAX_DATA_BYTES: Final = 300_000
"""The plan limit for the fixtures of one task (G8): about 300 KB."""

COMPACT: Final = (",", ":")


@dataclass(frozen=True)
class Sample:
    """One captured frame: its wire text and where it came from."""

    id: str
    family: str
    source: str
    captured_utc: str
    stream: str | None
    note: str
    text: str


@cache
def load_samples() -> dict[str, Sample]:
    """Every sample frame of ``stream_frames.json`` by id."""
    document = json.loads((DATA_DIR / "stream_frames.json").read_text(encoding="utf-8"))
    return {entry["id"]: Sample(**entry) for entry in document["frames"]}


def text_of(sample_id: str) -> str:
    """The wire text of one sample frame."""
    return load_samples()[sample_id].text


def family(name: str) -> list[Sample]:
    """The sample frames of one family, in file order."""
    return [item for item in load_samples().values() if item.family == name]


@cache
def load_runs() -> dict[str, list[str]]:
    """The consecutive frames of each run of ``stream_runs.json`` (wire texts, arrival order)."""
    document = json.loads((DATA_DIR / "stream_runs.json").read_text(encoding="utf-8"))
    return {
        name: [frame["text"] for frame in run["frames"]] for name, run in document["runs"].items()
    }


@cache
def load_mark_arrays() -> dict[str, str]:
    """The two big mark price arrays (wire texts) by id: ``mark_array_745_rows``, ``..217_rows``."""
    with gzip.open(DATA_DIR / "mark_arrays.json.gz", "rt", encoding="utf-8") as stream:
        document = json.load(stream)
    return {entry["id"]: entry["text"] for entry in document["frames"]}


def data_dir_bytes() -> int:
    """The size of every committed fixture file."""
    return sum(path.stat().st_size for path in DATA_DIR.iterdir() if path.is_file())


def dump(document: Any) -> str:
    """Compact JSON text, non-ASCII kept (the form of a wire frame)."""
    return json.dumps(document, ensure_ascii=False, separators=COMPACT)


def edited(text: str, path: tuple[str | int, ...], value: Any) -> str:
    """``text`` with the value at ``path`` replaced (a missing last key is added)."""
    document = json.loads(text)
    target = document
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = value
    return dump(document)


def without(text: str, path: tuple[str | int, ...]) -> str:
    """``text`` with the key at ``path`` removed."""
    document = json.loads(text)
    target = document
    for step in path[:-1]:
        target = target[step]
    del target[path[-1]]
    return dump(document)


def with_stream(text: str, stream: str) -> str:
    """``text`` (an envelope) put on another stream name."""
    return edited(text, ("stream",), stream)


def data_object(text: str) -> dict[str, Any]:
    """The ``data`` object of an envelope frame (a copy)."""
    loaded: dict[str, Any] = copy.deepcopy(json.loads(text)["data"])
    return loaded


def bare(text: str) -> str:
    """The payload of an envelope frame without the envelope (the raw ``/ws`` form)."""
    return dump(json.loads(text)["data"])


def envelope(stream: str, data: Any) -> str:
    """A data frame text around ``data``."""
    return dump({"stream": stream, "data": data})
