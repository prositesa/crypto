"""Read-only observations of known public workers and stored public events."""
import collections
import datetime
import gzip
import hashlib
import json
import os
from pathlib import Path
import time

root = Path("/data/recorder")
now = time.time()
day = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")
scripts = (
    "public_market_recorder.py", "public_market_history.py",
    "public_market_reconcile.py", "public_deribit_recorder.py",
    "public_liquidation_recorder.py", "start-public-market.sh", "start-recorder.sh",
)
result = {"observed_utc": datetime.datetime.now(datetime.UTC).isoformat(),
          "loadavg": Path("/proc/loadavg").read_text().strip(), "source": {},
          "workers": [], "read_refusals": 0, "liquidations": {}, "logs": {}}
for name in scripts:
    try:
        result["source"][name] = hashlib.sha256((root / name).read_bytes()).hexdigest()
    except FileNotFoundError:
        result["source"][name] = None

for process in Path("/proc").iterdir():
    if not process.name.isdecimal():
        continue
    try:
        if process.stat().st_uid != os.getuid():
            continue
        argv = process.joinpath("cmdline").read_bytes().split(b"\0")[:-1]
        public = any(os.fsencode(root / name) in argv for name in scripts)
        if not public:
            continue
        fields = process.joinpath("stat").read_text().rsplit(") ", 1)[1].split()
        locks = []
        for fd in process.joinpath("fd").iterdir():
            try:
                target = os.readlink(fd)
                if not target.endswith(".lock"):
                    continue
                opened = fd.stat()
                info = process.joinpath("fdinfo", fd.name).read_text()
                locks.append({"path": target, "fd": fd.name, "dev": opened.st_dev,
                              "ino": opened.st_ino,
                              "flock_write": any(" FLOCK  ADVISORY  WRITE " in line or
                                                 line.split()[2:5] == ["FLOCK", "ADVISORY", "WRITE"]
                                                 for line in info.splitlines() if line.startswith("lock:"))})
            except (FileNotFoundError, ProcessLookupError):
                pass
        result["workers"].append({"pid": int(process.name), "argv": [os.fsdecode(a) for a in argv],
                                  "ppid": int(fields[1]), "pgrp": int(fields[2]), "sid": int(fields[3]),
                                  "locks": locks})
    except (FileNotFoundError, ProcessLookupError):
        pass
    except PermissionError:
        result["read_refusals"] += 1

def tail(path, limit):
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        stream.seek(max(0, size - limit))
        raw = stream.read(limit)
    lines = raw.splitlines()
    return size, lines[1:] if size > limit else lines

for area in ("bybit/linear", "bybit/inverse", "okx/all"):
    folder = Path("/data/tape/public-market/liquidations") / area / day
    paths = sorted(folder.glob("*.jsonl.gz"), key=lambda path: path.stat().st_mtime_ns)
    kinds = collections.Counter()
    latest = {}
    for path in paths[-120:]:
        with gzip.open(path, "rb") as stream:
            body = stream.read(32 * 1024 * 1024 + 1)
        if len(body) > 32 * 1024 * 1024:
            raise RuntimeError("bounded public observation exceeded")
        for line in body.splitlines():
            row = json.loads(line)
            kind = row["kind"]
            kinds[kind] += 1
            latest[kind] = {key: row[key] for key in ("ts", "source_timestamps_ms", "error", "observed_gap", "ready", "published_scope") if key in row}
    result["liquidations"][area] = {"day_files": len(paths), "inspected_last_files": min(120, len(paths)),
                                    "kinds": dict(kinds), "latest": latest}

for area in ("liquidations/um", "liquidations/cm", "kraken/trades"):
    path = Path("/data/tape") / area / (day + ".jsonl")
    try:
        size, lines = tail(path, 4 * 1024 * 1024)
        rows = [json.loads(line) for line in lines]
        types = collections.Counter()
        for row in rows:
            message = row.get("m", {})
            if isinstance(message, dict):
                feed = message.get("feed")
                for trade in message.get("trades", []):
                    types[str(trade.get("type"))] += 1
                if "type" in message:
                    types[str(message["type"])] += 1
        result["liquidations"][area] = {"bytes": size, "age_s": round(now - path.stat().st_mtime, 3),
                                        "tail_rows": len(rows), "tail_last_receive": rows[-1].get("rt") if rows else None,
                                        "kraken_trade_types_in_tail": dict(types)}
    except FileNotFoundError:
        result["liquidations"][area] = {"missing_today": True}

for mode in ("archive", "liquidations"):
    path = root / "public-market-run" / (mode + ".log")
    try:
        size, lines = tail(path, 16000)
        result["logs"][mode] = {"bytes": size, "tail": [line.decode("utf-8", "replace") for line in lines[-30:]]}
    except FileNotFoundError:
        result["logs"][mode] = {"missing": True}
print(json.dumps(result))
