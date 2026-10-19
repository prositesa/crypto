"""Reproduce the deterministic gzip replay bundle from the fresh all-symbol public capture."""
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
CAPTURE = HERE.parent / "capture"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def build():
    receipt_raw = (CAPTURE / "capture-receipt.json").read_bytes()
    receipt = json.loads(receipt_raw)
    venues = {}
    for venue, evidence in receipt["capture_files"].items():
        path = CAPTURE / f"{venue}.jsonl"
        raw = path.read_bytes()
        assert sha(raw) == evidence["sha256"], f"{venue}: source changed"
        frames = []
        for line in raw.decode().splitlines():
            frame = json.loads(line)
            frame["sha256"] = sha(frame["raw"].encode())
            frames.append(frame)
        venues[venue] = {"source": {"path": path.relative_to(ROOT).as_posix(), "sha256": sha(raw)},
                          "encoding": "original captured UTF-8 raw text; no payload edits", "frames": frames}
    bundle = {"schema": 2, "built_utc_date": "2026-10-19", "venues": venues,
              "capture_receipt_sha256": sha(receipt_raw), "capture": receipt["meta"],
              "method": "Repeat complete genuine 10s capture cycles, including all13 initial Kraken snapshots. No sequence, timestamp, symbol or price rewriting.",
              "limitations": ["In-memory receive replay excludes network and WebSocket framing; report is a production pipeline capacity measurement.",
                              "Temporary output is on the tempfile filesystem, not necessarily production NVMe; production storage latency is not established by this replay.",
                              "Captured quiet-market 10s frame mix is repeated at cascade message rates; an actual cascade can have different message sizes and book depth.",
                              "Fresh capture covers all13 NAME_TABLE symbols each venue; full RC-KR4 acceptance also requires live first-day lag and nonzero data."]}
    raw = (json.dumps(bundle, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    packed = gzip.compress(raw, compresslevel=9, mtime=0)
    out = HERE / "xv_replay_frames.json.gz"
    out.write_bytes(packed)
    print(json.dumps({"path": str(out), "sha256": sha(packed), "bytes": len(packed), "uncompressed_bytes": len(raw),
                      "frames": {venue: len(data["frames"]) for venue, data in venues.items()}}))


if __name__ == "__main__":
    build()
