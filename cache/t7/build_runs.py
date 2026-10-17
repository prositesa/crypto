import datetime
import gzip
import json
import os
import pickle
import sys

sys.path.insert(0, ".")
from inventory_lib import iter_texts

OUT = "C:/Users/NSDAA/CRYPTO/tests/unit/binance_market/data"
os.makedirs(OUT, exist_ok=True)


def iso(ns):
    return datetime.datetime.fromtimestamp(ns / 1e9, datetime.UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


frames = []
for src, t, text in iter_texts():
    if src in ("c3.log", "w3_allbook.jsonl.gz", "w4_allmarket.jsonl.gz", "ws_ws3_public_stream_combined.jsonl"):
        try:
            obj = json.loads(text)
        except Exception:
            obj = None
        frames.append((src, t, text, obj))
print("loaded", len(frames))

runs = {}


def run(name, src, pred, count, note, chain=False):
    picked = []
    for s, t, text, obj in frames:
        if s == src and isinstance(obj, dict) and "stream" in obj and pred(obj):
            if chain and picked:
                prev = json.loads(picked[-1]["text"])["data"]
                if obj["data"]["pu"] != prev["u"]:
                    picked = []  # restart the window at a clean chain start
            picked.append({"captured_utc": iso(t), "text": text})
            if len(picked) == count:
                break
    assert len(picked) == count, name
    runs[name] = {"source": src, "note": note, "frames": picked}
    print(name, count, sum(len(p["text"]) for p in picked))


run("btcusdt_depth_chain", "ws_ws3_public_stream_combined.jsonl", lambda o: o["stream"] == "btcusdt@depth@100ms", 20,
    "consecutive diff depth events of one stream: pu equals the previous u", chain=True)
run("btcusdt_book_ticker_run", "ws_ws3_public_stream_combined.jsonl", lambda o: o["stream"] == "btcusdt@bookTicker", 50,
    "consecutive bookTicker frames of one stream")
run("coinm_depth_chain", "c3.log", lambda o: o["stream"] == "btcusd_perp@depth@100ms", 20,
    "COIN-M diff depth events (dstream): pu equals the previous u", chain=True)
run("all_book_ticker_window", "w3_allbook.jsonl.gz", lambda o: o["stream"] == "!bookTicker", 150,
    "the first 150 rows of the aggregate stream: USD-M (st 1) and COIN-M (st 2) rows, mixed symbols")
with open(os.path.join(OUT, "stream_runs.json"), "w", encoding="utf-8", newline="\n") as fh:
    json.dump({"runs": runs}, fh, ensure_ascii=True, indent=0, sort_keys=True)
    fh.write("\n")

# the two big mark price arrays (once each)
arrays = []
seen = set()
for s, t, text, obj in frames:
    if s == "w4_allmarket.jsonl.gz" and isinstance(obj, dict) and obj.get("stream") == "!markPrice@arr@1s":
        n = len(obj["data"])
        if n not in seen:
            seen.add(n)
            arrays.append({"id": f"mark_array_{n}_rows", "source": s, "captured_utc": iso(t), "text": text})
        if len(arrays) == 2:
            break
print([(a["id"], len(a["text"])) for a in arrays])
payload = json.dumps({"frames": arrays}, ensure_ascii=True, sort_keys=True).encode("utf-8")
with open(os.path.join(OUT, "mark_arrays.json.gz"), "wb") as raw:
    with gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as gz:
        gz.write(payload)

chosen = pickle.load(open("chosen.pkl", "rb"))
with open(os.path.join(OUT, "stream_frames.json"), "w", encoding="utf-8", newline="\n") as fh:
    json.dump({"frames": chosen}, fh, ensure_ascii=True, indent=0, sort_keys=True)
    fh.write("\n")
for name in os.listdir(OUT):
    print(name, os.path.getsize(os.path.join(OUT, name)))
