"""Loader for every capture format under .cache/design (scratch, H4 review)."""

import gzip
import json
import os
from collections.abc import Iterator

D = "C:/Users/NSDAA/CRYPTO/.cache/design"


def _frames_from_text(text: str) -> Iterator[tuple[str | None, dict]]:
    try:
        obj = json.loads(text, parse_float=str)
    except ValueError:
        return
    if isinstance(obj, dict) and "stream" in obj and "data" in obj:
        d = obj["data"]
        if isinstance(d, list):
            d = {"e": "ARRAY", "rows": d}
        yield obj["stream"], d
    elif isinstance(obj, dict) and ("e" in obj or "result" in obj):
        yield None, obj
    elif isinstance(obj, list):
        yield None, {"e": "ARRAY", "rows": obj}


def load(path: str) -> Iterator[tuple[int, str | None, object]]:
    """(recv_wall_ns, stream, data) for every data frame of a capture file."""
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line:
                continue
            if line.startswith("#"):
                continue
            if line[0] == "{":
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get("kind") == "msg" and "rw" in rec:  # dq-rules flattened
                    data = {k: v for k, v in rec.items() if k not in ("kind", "rw", "rm", "st", "sz")}
                    yield rec["rw"], rec.get("st"), data
                    continue
                if rec.get("kind") in ("ctl", "open", "close", "send", "snapshot", "restbt"):
                    continue
                if "r" in rec and "m" in rec:  # ws-streams
                    ts, text = rec["r"], rec["m"]
                elif "wall_ns" in rec and "text" in rec:  # dq-rules / architect
                    ts, text = rec["wall_ns"], rec["text"]
                elif "wall_ns" in rec and "frame" in rec and rec.get("kind") == "recv":
                    ts, text = rec["wall_ns"], json.dumps(rec["frame"])
                else:
                    continue
                for stream, data in _frames_from_text(text):
                    yield ts, stream, data
            elif line[0].isdigit() and "\t" in line:  # live-shapes
                ts_s, _, text = line.partition("\t")
                for stream, data in _frames_from_text(text):
                    yield int(ts_s), stream, data


def files() -> list[str]:
    out = []
    for root, _dirs, names in os.walk(D):
        for n in names:
            p = os.path.join(root, n).replace("\\", "/")
            if (
                n.endswith(".jsonl.gz")
                or (n.startswith("ws_") and n.endswith(".jsonl"))
                or (n.startswith("c") and n.endswith(".log") and "live-shapes/captures" in p)
            ):
                out.append(p)
    return sorted(out)


if __name__ == "__main__":
    import collections

    for p in files():
        cnt = collections.Counter()
        first = last = None
        for ts, stream, data in load(p):
            if isinstance(data, dict):
                key = data.get("e") or ("result" if "result" in data else "?")
            else:
                key = "?"
            cnt[key] += 1
            first = ts if first is None else first
            last = ts
        span = 0 if first is None else (last - first) / 1e9
        print(p.replace(D + "/", ""), f"span={span:.0f}s", dict(cnt.most_common(8)))
