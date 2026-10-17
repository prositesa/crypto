"""Summarise the capture: frames, bytes, rows, venues, lags per stream; deflate estimate."""

import json
import statistics
import zlib
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
CAP = HERE / "cap"
OFFSET_MS = statistics.median(r["offset_ms"] for r in json.loads((HERE / "rest" / "time.json").read_text()))


def pct(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    return s[min(len(s) - 1, int(q * len(s)))]


def main() -> None:
    report = {}
    for path in sorted(CAP.glob("*.jsonl")):
        lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
        events = [x for x in lines if "event" in x]
        frames = [x for x in lines if "m" in x]
        per = defaultdict(lambda: {"frames": 0, "bytes": 0, "rows": 0, "st": Counter(), "syms": set(),
                                    "lag": [], "zbytes": 0, "rt": []})
        comp = defaultdict(lambda: zlib.compressobj(6, zlib.DEFLATED, -15))
        t_first = None
        for fr in frames:
            text = fr["m"]
            doc = json.loads(text)
            if "stream" in doc:
                stream, data = doc["stream"], doc["data"]
            elif "result" in doc or "error" in doc:
                stream, data = "_control", doc
            else:
                stream, data = "_raw", doc
            p = per[stream]
            p["frames"] += 1
            p["bytes"] += len(text.encode("utf-8"))
            c = comp[stream]
            p["zbytes"] += len(c.compress(text.encode("utf-8")) + c.flush(zlib.Z_SYNC_FLUSH))
            p["rt"].append(fr["rt"])
            rows = data if isinstance(data, list) else [data]
            for row in rows:
                if not isinstance(row, dict):
                    continue
                inner = row.get("o") if isinstance(row.get("o"), dict) else row
                p["rows"] += 1
                if "st" in row:
                    p["st"][row["st"]] += 1
                sym = inner.get("s")
                if sym:
                    p["syms"].add(sym)
                e = row.get("E")
                if isinstance(e, int):
                    p["lag"].append(fr["rt"] + OFFSET_MS - e)
        out = {}
        for stream, p in sorted(per.items()):
            dur = (max(p["rt"]) - min(p["rt"])) / 1000 if len(p["rt"]) > 1 else float("nan")
            gaps = [b - a for a, b in zip(p["rt"], p["rt"][1:])]
            out[stream] = {
                "frames": p["frames"],
                "span_s": round(dur, 1),
                "frames_per_s": round(p["frames"] / dur, 2) if dur == dur and dur > 0 else None,
                "bytes_per_frame": round(p["bytes"] / max(1, p["frames"])),
                "payload_KBps": round(p["bytes"] / 1024 / dur, 2) if dur == dur and dur > 0 else None,
                "deflate_est_KBps": round(p["zbytes"] / 1024 / dur, 2) if dur == dur and dur > 0 else None,
                "rows": p["rows"],
                "rows_per_frame": round(p["rows"] / max(1, p["frames"]), 1),
                "symbols": len(p["syms"]),
                "st": dict(p["st"]),
                "lag_ms_p50_p95_max": [round(pct(p["lag"], 0.5)) if p["lag"] else None, round(pct(p["lag"], 0.95)) if p["lag"] else None,
                                       round(max(p["lag"])) if p["lag"] else None],
                "max_gap_s": round(max(gaps) / 1000, 2) if gaps else None,
            }
        report[path.stem] = {"events": events, "streams": out}
    (HERE / "capture-summary.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1)[:12000])
    print("offset_ms used", OFFSET_MS)


main()
