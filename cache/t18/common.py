"""Scratch (T18): readers of the design captures. Run with python -I -X utf8."""

import gzip
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ROOT = Path("C:/Users/NSDAA/CRYPTO")
DESIGN = ROOT / ".cache" / "design"


def read_w(name: str) -> Iterator[tuple[int, str]]:
    """Frames of a ws-streams capture: (receive wall ns, wire text)."""
    with gzip.open(DESIGN / "ws-streams" / name, "rt", encoding="utf-8") as handle:
        for line in handle:
            item = json.loads(line)
            if item.get("k") == "t":
                yield item["r"], item["m"]


def read_log(name: str) -> tuple[list[tuple[int, dict[str, Any]]], list[tuple[int, str]]]:
    """A live-shapes capture: (control lines as (ns, dict), frames as (ns, text))."""
    control: list[tuple[int, dict[str, Any]]] = []
    frames: list[tuple[int, str]] = []
    with open(DESIGN / "live-shapes" / "captures" / name, encoding="utf-8") as handle:
        for raw in handle:
            line = raw.rstrip("\n")
            if line.startswith("#"):
                parts = line.split("\t", 2)
                control.append((int(parts[1]), json.loads(parts[2])))
            else:
                stamp, _, frame = line.partition("\t")
                frames.append((int(stamp), frame))
    return control, frames
