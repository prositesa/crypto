"""Scratch: trim ws-streams/w1_public_ctl into the fixture of the throttled-grace replay (H1-01).

Keeps, of the one connection that carried BOTH the all-symbol !bookTicker and per-symbol real-time
bookTicker streams (08:02:59 UTC 2026-10-10):
* every !bookTicker row of a symbol that is TRADING in the trimmed listings of the T18 recordings;
* every real-time bookTicker row of TSLAUSDT, XAUUSDT and BTCUSD_PERP.
Rows are unedited; the arrival is milliseconds after the first frame of the capture.
Run: python -I -X utf8 build_throttled.py OUT_PATH
"""

import gzip
import json
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")

from tests.integration.marketdata.recording import dapi_info_body, fapi_info_body  # noqa: E402

SOURCE = "C:/Users/NSDAA/CRYPTO/.cache/design/ws-streams/w1_public_ctl.jsonl.gz"
REALTIME = ("TSLAUSDT", "XAUUSDT", "BTCUSD_PERP")


def main() -> None:
    out = sys.argv[1]
    fapi = {row["symbol"]: row["status"] for row in fapi_info_body()["symbols"]}
    dapi = {row["symbol"]: row["contractStatus"] for row in dapi_info_body()["symbols"]}
    trading = {symbol for symbol, status in {**fapi, **dapi}.items() if status == "TRADING"}
    first = None
    frames = []
    throttled = realtime = 0
    with gzip.open(SOURCE, "rt", encoding="utf-8") as handle:
        for line in handle:
            obj = json.loads(line)
            received_ms = obj["r"] // 1_000_000
            first = received_ms if first is None else first
            text = obj["m"]
            if not text.startswith('{"stream"'):
                continue
            doc = json.loads(text)
            data = doc["data"]
            if not (isinstance(data, dict) and data.get("e") == "bookTicker"):
                continue
            stream = doc["stream"]
            symbol = data["s"]
            if stream == "!bookTicker":
                if symbol not in trading:
                    continue
                throttled += 1
            else:
                if symbol not in REALTIME:
                    continue
                realtime += 1
            frames.append([received_ms - first, stream, data])
    document = {
        "meta": {
            "capture": "ws-streams/w1_public_ctl",
            "first_frame_utc_ms": first,
            "realtime": list(REALTIME),
        },
        "frames": frames,
    }
    text = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
    with gzip.open(out, "wt", encoding="utf-8", compresslevel=9) as handle:
        handle.write(text)
    print("frames", len(frames), "throttled", throttled, "realtime", realtime, "first", first)


if __name__ == "__main__":
    main()
