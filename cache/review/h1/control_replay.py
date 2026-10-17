"""H1: control frames and replies in every capture: reply order, latency, LIST echo vs asked-for set."""

from __future__ import annotations

import glob
import gzip
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h1")
from loader import DESIGN  # noqa: E402


def sessions():
    """Yield (label, [events]) where an event is ('send', wall_ns, frame_dict) or ('reply', wall_ns, doc)."""
    # ws-streams
    for path in sorted(glob.glob(f"{DESIGN}/ws-streams/w*.jsonl.gz")):
        base = os.path.basename(path).replace(".jsonl.gz", "")
        meta = json.load(open(path.replace(".jsonl.gz", ".meta.json"), encoding="utf-8"))
        events = []
        for item in meta.get("sent", []):
            try:
                events.append(("send", item["wall_ns"], json.loads(item["payload"])))
            except (ValueError, TypeError):
                pass
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                obj = json.loads(line)
                m = obj["m"]
                if m.startswith('{"result"') or m.startswith('{"error"'):
                    events.append(("reply", obj["r"], json.loads(m)))
        events.sort(key=lambda e: e[1])
        yield "ws-streams/" + base, events
    # dq-rules
    for path in sorted(glob.glob(f"{DESIGN}/dq-rules/ws_c*.jsonl")):
        events = []
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                row = json.loads(line)
                if row.get("kind") == "send":
                    events.append(("send", row["wall_ns"], row["frame"]))
                elif row.get("kind") == "ctl":
                    events.append(("reply", row["rw"], row["j"]))
        events.sort(key=lambda e: e[1])
        yield "dq-rules/" + os.path.basename(path)[:-6], events
    # live-shapes
    for path in sorted(glob.glob(f"{DESIGN}/live-shapes/captures/c*.log")):
        events = []
        with open(path, "rb") as handle:
            for raw in handle:
                line = raw.decode("utf-8").rstrip("\n")
                if line.startswith("#\t"):
                    stamp, _, rest = line[2:].partition("\t")
                    try:
                        doc = json.loads(rest)
                    except ValueError:
                        continue
                    if doc.get("k") == "send":
                        try:
                            events.append(("send", int(stamp), json.loads(doc["frame"])))
                        except (ValueError, TypeError):
                            pass
                    continue
                stamp, _, text = line.partition("\t")
                if text.startswith('{"result"') or text.startswith('{"error"'):
                    events.append(("reply", int(stamp), json.loads(text)))
        events.sort(key=lambda e: e[1])
        yield "live-shapes/" + os.path.basename(path)[:-4], events
    # architect ws files have no sent frames; skip


def main() -> None:
    all_latencies = []
    for label, events in sessions():
        sends = [e for e in events if e[0] == "send"]
        replies = [e for e in events if e[0] == "reply"]
        if not sends and not replies:
            continue
        print(f"== {label}: {len(sends)} sends, {len(replies)} replies")
        pending = {}
        asked: dict[str, None] = {}
        order_ok = True
        in_flight_max = 0
        sent_order = []
        for kind, t, doc in events:
            if kind == "send":
                pending[doc.get("id")] = (t, doc)
                sent_order.append(doc.get("id"))
                in_flight_max = max(in_flight_max, len(pending))
                m = doc.get("method")
                if m == "SUBSCRIBE":
                    for name in doc.get("params", []):
                        if isinstance(name, str):
                            asked.setdefault(name, None)
                elif m == "UNSUBSCRIBE":
                    for name in doc.get("params", []):
                        asked.pop(name, None)
            else:
                rid = doc.get("id")
                if rid not in pending:
                    print(f"   reply id={rid!r} with no pending send: {json.dumps(doc)[:120]}")
                    continue
                t0, req = pending.pop(rid)
                lat = (t - t0) / 1e6
                all_latencies.append((req.get("method"), lat))
                # in-order check: was this the oldest pending?
                oldest = min([rid] + list(pending), key=lambda k: sent_order.index(k) if k in sent_order else 10**9)
                if oldest != rid:
                    order_ok = False
                    print(f"   OUT OF ORDER: reply to id {rid} arrived while older id {oldest} still pending")
                kind_txt = "error" if "error" in doc else ("list" if isinstance(doc.get("result"), list) else "ack")
                extra = ""
                if kind_txt == "list":
                    echoed = doc["result"]
                    expected = set(asked)
                    got = set(echoed)
                    dup = len(echoed) - len(got)
                    extra = f" echo={len(echoed)} asked={len(expected)} missing={sorted(expected - got)[:4]} extra={sorted(got - expected)[:4]} dup={dup}"
                    if expected != got or dup:
                        extra += " <-- MISMATCH"
                if kind_txt == "error":
                    extra = " " + json.dumps(doc["error"])
                print(f"   id={rid} {req.get('method')} -> {kind_txt} in {lat:.0f} ms{extra}")
        print(f"   in flight max {in_flight_max}; replies in order: {order_ok}; unanswered: {sorted(map(str, pending))}")
    print()
    by = defaultdict(list)
    for method, lat in all_latencies:
        by[method].append(lat)
    for method, values in by.items():
        values.sort()
        print(method, "n", len(values), "median ms", round(values[len(values) // 2]), "max ms", round(values[-1]))


if __name__ == "__main__":
    main()
