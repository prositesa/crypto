"""H1: timed frame loader for the captures (review scratch, not product code)."""

from __future__ import annotations

import glob
import gzip
import json
import os
from collections.abc import Iterator
from dataclasses import dataclass
from urllib.parse import urlsplit

DESIGN = "C:/Users/NSDAA/CRYPTO/.cache/design"


@dataclass(frozen=True)
class TFrame:
    src: str  # capture label
    idx: int  # line index in the capture
    r_ns: int  # wall clock ns at reception (0 if unknown)
    host: str
    route: str
    mode: str
    text: str


def classify_url(url: str) -> tuple[str, str, str]:
    parts = urlsplit(url)
    host = parts.hostname or ""
    host = "fstream" if host.startswith("fstream") else "dstream" if host.startswith("dstream") else "unknown"
    path = parts.path
    if path.startswith("/public/stream"):
        return host, "public", "combined"
    if path.startswith("/market/stream"):
        return host, "market", "combined"
    if path.startswith("/public"):
        return host, "public", "raw"
    if path.startswith("/market"):
        return host, "market", "raw"
    if path.startswith("/stream"):
        return host, "legacy", "combined"
    if path.startswith("/ws"):
        return host, "legacy", "raw"
    return host, "unknown", "unknown"


def ws_streams() -> Iterator[TFrame]:
    for path in sorted(glob.glob(f"{DESIGN}/ws-streams/w*.jsonl.gz")):
        base = os.path.basename(path).replace(".jsonl.gz", "")
        meta = json.load(open(path.replace(".jsonl.gz", ".meta.json"), encoding="utf-8"))
        host, route, mode = classify_url(meta["url"])
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for number, line in enumerate(handle, 1):
                obj = json.loads(line)
                yield TFrame(f"ws-streams/{base}", number, obj.get("r", 0), host, route, mode, obj["m"])


def live_shapes() -> Iterator[TFrame]:
    for path in sorted(glob.glob(f"{DESIGN}/live-shapes/captures/c*.log")):
        base = os.path.basename(path).replace(".log", "")
        meta_path = f"{DESIGN}/live-shapes/out/{base}-meta.json"
        if os.path.exists(meta_path):
            meta = json.load(open(meta_path, encoding="utf-8"))
            host, route, mode = classify_url(meta["url"])
        else:
            host, route, mode = "unknown", "unknown", "combined"
        with open(path, "rb") as handle:
            for number, raw in enumerate(handle, 1):
                line = raw.decode("utf-8").rstrip("\n")
                if line.startswith("#\t"):
                    continue
                stamp, _, text = line.partition("\t")
                yield TFrame(f"live-shapes/{base}", number, int(stamp) if stamp.isdigit() else 0, host, route, mode, text)


_ARCH_URL = {
    "ws1_public_ws": ("fstream", "public", "raw"),
    "ws2_market_ws": ("fstream", "market", "raw"),
    "ws3_public_stream_combined": ("fstream", "public", "combined"),
    "ws4_dstream_public_ws": ("dstream", "public", "raw"),
    "ws5_dstream_market_ws": ("dstream", "market", "raw"),
    "ws6_dstream_legacy_ws": ("dstream", "legacy", "raw"),
    "ws7_dstream_market_kline_agg": ("dstream", "market", "unknown"),
    "ws8_public_families": ("fstream", "public", "unknown"),
}


def architect() -> Iterator[TFrame]:
    for path in sorted(glob.glob(f"{DESIGN}/architect-module-plan/ws_ws*.jsonl")):
        base = os.path.basename(path)[3:-6]
        host, route, mode = _ARCH_URL[base]
        with open(path, encoding="utf-8") as handle:
            for number, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                obj = json.loads(line)
                yield TFrame(f"architect/{base}", number, obj.get("wall_ns", 0), host, route, mode, obj["text"])


def coinm_dump() -> Iterator[TFrame]:
    path = f"{DESIGN}/coinm/out/ws_c6_all_dump.jsonl"
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if line.strip():
                yield TFrame("coinm/ws_c6_all_dump", number, 0, "dstream", "unknown", "combined", line.rstrip("\n"))


def all_timed() -> Iterator[TFrame]:
    yield from ws_streams()
    yield from live_shapes()
    yield from architect()
    yield from coinm_dump()
