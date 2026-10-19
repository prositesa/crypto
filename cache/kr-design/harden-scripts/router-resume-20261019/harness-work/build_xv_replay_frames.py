"""Build an offline replay bundle from existing public capture evidence, never from invented frames."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
OUT = Path(__file__).with_name("xv_replay_frames.json")


def source(relative):
    path = ROOT / relative
    return path.read_bytes(), {"path": relative, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def frame(index, raw):
    return {"source_index": index, "raw": raw, "sha256": hashlib.sha256(raw.encode()).hexdigest()}


def build():
    venues = {}
    raw, origin = source(".cache/p10-design/marketdata-feasibility/cap/f_public.jsonl")
    selected = []
    for index, line in enumerate(raw.decode().splitlines()):
        row = json.loads(line)
        if "m" not in row:
            continue
        message = json.loads(row["m"])
        if message.get("data", {}).get("e") == "bookTicker" and not message.get("stream", "").startswith("!"):
            selected.append(frame(index, row["m"]))
        if len(selected) == 512:
            break
    venues["binance"] = {"source": origin, "encoding": "original captured raw UTF-8 text", "frames": selected}
    for venue, relative in (
        ("bybit", ".cache/mv-design/fixtures/raw/raw/bybit/ws_public_linear.json"),
        ("okx", ".cache/mv-design/fixtures/raw/raw/okx/ws_public.json"),
    ):
        raw, origin = source(relative)
        selected = []
        for index, row in enumerate(json.loads(raw)["frames"]):
            if row.get("dir") != "in":
                continue
            try:
                message = json.loads(row["raw"])
            except ValueError:
                continue
            relevant = (message.get("topic", "").startswith("orderbook.1.") if venue == "bybit"
                        else message.get("arg", {}).get("channel") == "bbo-tbt")
            if relevant:
                selected.append(frame(index, row["raw"]))
            if len(selected) == 512:
                break
        venues[venue] = {"source": origin, "encoding": "original captured raw UTF-8 text", "frames": selected}
    raw, origin = source(".cache/kr-design/kraken-api/live/ws_errors_and_book_sol.json")
    selected, previous = [], None
    for index, message in enumerate(json.loads(raw)):
        if message.get("feed") not in ("book_snapshot", "book") or "product_id" not in message:
            continue
        if previous is not None and message["seq"] != previous + 1:
            break  # capture has a final discontinuity; never fabricate missing deltas or renumber seq
        selected.append(frame(index, json.dumps(message, separators=(",", ":"))))
        previous = message["seq"]
    venues["kraken"] = {"source": origin,
                          "encoding": "captured decoded JSON reserialized compactly; numeric fields unchanged",
                          "frames": selected}
    document = {"schema": 1, "built_utc_date": "2026-10-19", "venues": venues,
                "method": "Repeat original captured frame cycles. Kraken starts every cycle with its captured snapshot; no sequence/timestamp/price edits.",
                "limitations": ["Capture symbol coverage is Binance BTC/SOL/DOGE, Bybit BTC, OKX BTC, Kraken SOL.",
                                "Kraken captured snapshot has 25 levels per side. This is not a captured 3000-level BTC cascade.",
                                "In-memory receive replay exercises production decode/feed/book/conflation/files/lag code; network and WebSocket framing are excluded."]}
    OUT.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "sha256": hashlib.sha256(OUT.read_bytes()).hexdigest(),
                      "frames": {venue: len(data["frames"]) for venue, data in venues.items()}}))


if __name__ == "__main__":
    build()
