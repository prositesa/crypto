"""Frame extraction from every capture under .cache/design (review scratch, not product code)."""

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
class Raw:
    src: str  # capture label
    idx: int  # 1-based line index in the file
    text: str  # exact frame text
    host: str  # fstream | dstream | unknown
    route: str  # public | market | legacy-stream | legacy-ws | unknown
    mode: str  # combined | raw   (what the URL promises)


def classify_url(url: str) -> tuple[str, str, str]:
    parts = urlsplit(url)
    host = parts.hostname or ""
    host = "fstream" if host.startswith("fstream") else "dstream" if host.startswith("dstream") else "unknown"
    path = parts.path
    if path.startswith("/public/stream"):
        return host, "public", "combined"
    if path.startswith("/market/stream"):
        return host, "market", "combined"
    if path.startswith("/public/ws") or path.startswith("/public"):
        return host, "public", "raw"
    if path.startswith("/market/ws") or path.startswith("/market"):
        return host, "market", "raw"
    if path.startswith("/stream"):
        return host, "legacy", "combined"
    if path.startswith("/ws"):
        return host, "legacy", "raw"
    return host, "unknown", "unknown"


def _ws_streams() -> Iterator[Raw]:
    for path in sorted(glob.glob(f"{DESIGN}/ws-streams/w*.jsonl.gz")):
        base = os.path.basename(path).replace(".jsonl.gz", "")
        meta = json.load(open(path.replace(".jsonl.gz", ".meta.json"), encoding="utf-8"))
        host, route, mode = classify_url(meta["url"])
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for number, line in enumerate(handle, 1):
                obj = json.loads(line)
                yield Raw(f"ws-streams/{base}", number, obj["m"], host, route, mode)


def _live_shapes_logs() -> Iterator[Raw]:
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
                yield Raw(f"live-shapes/{base}", number, text, host, route, mode)


# architect-module-plan: ws_ws1.. ; URL per file from the file name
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


def _architect() -> Iterator[Raw]:
    for path in sorted(glob.glob(f"{DESIGN}/architect-module-plan/ws_ws*.jsonl")):
        base = os.path.basename(path)[3:-6]
        host, route, mode = _ARCH_URL[base]
        with open(path, encoding="utf-8") as handle:
            for number, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                obj = json.loads(line)
                yield Raw(f"architect/{base}", number, obj["text"], host, route, mode)


def _coinm_dump() -> Iterator[Raw]:
    path = f"{DESIGN}/coinm/out/ws_c6_all_dump.jsonl"
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            yield Raw("coinm/ws_c6_all_dump", number, line.rstrip("\n"), "dstream", "unknown", "combined")


def _dq_rules() -> Iterator[Raw]:
    # Only the control replies ('ctl' lines carry the parsed reply 'j'); data rows are summaries.
    for path in sorted(glob.glob(f"{DESIGN}/dq-rules/ws_c*.jsonl")):
        base = os.path.basename(path)[:-6]
        url = ""
        with open(path, encoding="utf-8") as handle:
            for number, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                obj = json.loads(line)
                if obj.get("kind") == "open":
                    url = obj["url"]
                elif obj.get("kind") == "ctl":
                    host, route, mode = classify_url(url)
                    yield Raw(f"dq-rules/{base}#ctl", number, json.dumps(obj["j"], ensure_ascii=False), host, route, mode)


def _control_samples() -> Iterator[Raw]:
    path = f"{DESIGN}/live-shapes/samples/control-responses.jsonl"
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            obj = json.loads(line)
            if "response" in obj:
                yield Raw("live-shapes/control-responses", number, json.dumps(obj["response"], ensure_ascii=False), "unknown", "unknown", "combined")


def all_frames() -> Iterator[Raw]:
    yield from _ws_streams()
    yield from _live_shapes_logs()
    yield from _architect()
    yield from _coinm_dump()
    yield from _dq_rules()
    yield from _control_samples()


if __name__ == "__main__":
    import collections

    counts: collections.Counter[tuple[str, str, str, str]] = collections.Counter()
    for frame in all_frames():
        counts[(frame.src, frame.host, frame.route, frame.mode)] += 1
    total = 0
    for key, value in sorted(counts.items()):
        print(key, value)
        total += value
    print("total", total)
