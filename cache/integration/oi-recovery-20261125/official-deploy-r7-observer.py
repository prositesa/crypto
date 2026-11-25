"""Bounded readonly production observation; no provider requests or mutations."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import time

ROOT = Path("/data/tape")
NOW = time.time_ns() // 1_000_000
EXPECTED_PUBLIC_WORKERS = [{'pid': 4774, 'lock_path': '/data/tape/public-market/.live.lock'}, {'pid': 4775, 'lock_path': '/data/tape/public-market/.ratios.lock'}, {'pid': 4771, 'lock_path': '/data/tape/public-market/.history.lock'}, {'pid': 10789, 'lock_path': '/data/archive/manifests/public-history/history.lock'}, {'pid': 4772, 'lock_path': '/data/tape/public-market/reconciliation/scheduler.lock'}, {'pid': 4766, 'lock_path': '/data/tape/public-market/.deribit-options.lock'}, {'pid': 11505, 'lock_path': '/data/tape/public-market/.liquidations.lock'}]  # populated from the last saved successful observation before SSH


def read_tail(path, limit=8192):
    try:
        with path.open("rb") as stream:
            stream.seek(0, 2)
            size = stream.tell()
            stream.seek(max(0, size - limit))
            raw = stream.read(limit)
        if size > limit:
            raw = raw.partition(b"\n")[2]
        return raw, {"size": size, "mtime_ms": path.stat().st_mtime_ns // 1_000_000}
    except OSError as exc:
        return b"", {"error": type(exc).__name__}


def process(pid, lock_path=None):
    folder = Path("/proc") / str(pid)
    try:
        before = (folder / "stat").read_text().rsplit(") ", 1)[1].split()
        argv = (folder / "cmdline").read_bytes().rstrip(b"\0").decode().split("\0")
        result = {"pid": pid, "uid": folder.stat().st_uid, "ppid": int(before[1]),
                  "pgrp": int(before[2]), "sid": int(before[3]),
                  "birth_ticks": int(before[19]), "argv": argv, "locks": []}
        if lock_path is not None:
            resource = lock_path.stat()
            descriptors = list((folder / "fd").iterdir())
            if len(descriptors) > 128:
                raise OSError("readonly descriptor bound exceeded")
            for descriptor in descriptors:
                try:
                    state = descriptor.stat()
                except FileNotFoundError:
                    continue
                if (state.st_dev, state.st_ino) == (resource.st_dev, resource.st_ino):
                    info = (folder / "fdinfo" / descriptor.name).read_text()
                    held = bool(re.search(r"^lock:\s+\d+: FLOCK\s+ADVISORY\s+WRITE\s+" + str(pid) + r"\s", info, re.M))
                    result["locks"].append({"path": str(lock_path), "fd": descriptor.name,
                                            "dev": state.st_dev, "ino": state.st_ino,
                                            "flock_write": held})
        after = (folder / "stat").read_text().rsplit(") ", 1)[1].split()
        result["same_birth_at_recheck"] = before[19] == after[19]
        return result
    except (OSError, ValueError, IndexError, UnicodeError) as exc:
        return {"pid": pid, "error": type(exc).__name__, "detail": str(exc)[:160]}


lock_text = (ROOT / ".lock").read_text(encoding="ascii").strip()
assert lock_text.isascii() and lock_text.isdecimal() and int(lock_text) > 1
tape = process(int(lock_text), ROOT / ".lock")
metrics = {}
for symbol in ("BTCUSDT", "ETHUSDT"):
    metrics[symbol] = {}
    for metric in ("open_interest", "taker_ratio", "basis"):
        path = ROOT / "futures_data" / metric / (symbol + ".jsonl")
        raw, meta = read_tail(path)
        rows = []
        for line in raw.splitlines():
            try:
                row = json.loads(line)
                if isinstance(row, dict) and isinstance(row.get("timestamp"), int):
                    rows.append(row)
            except (ValueError, UnicodeError):
                pass
        latest = max((row["timestamp"] for row in rows), default=0)
        try:
            with path.open("rb") as stream:
                prefix = stream.read(4096)
            prefix_sha = hashlib.sha256(prefix).hexdigest()
        except OSError:
            prefix_sha = None
        metrics[symbol][metric] = {**meta, "latest_ms": latest,
            "latest_utc": dt.datetime.fromtimestamp(latest / 1000, dt.UTC).isoformat() if latest else None,
            "prefix4096_sha256": prefix_sha, "tail_rows": rows[-2:]}
    gaps = {}
    for metric in ("open_interest", "taker_ratio"):
        path = ROOT / "futures_data/recovery_gaps" / (metric + "-" + symbol + ".jsonl")
        raw, meta = read_tail(path)
        gaps[metric] = {**meta, "tail": raw.decode("utf-8", "replace").splitlines()[-3:]}
    metrics[symbol]["recovery_gaps"] = gaps
inventory = []
for path in sorted((ROOT / "futures_data/open_interest").glob("*.jsonl")):
    raw, _ = read_tail(path, 1024)
    stamps = []
    for line in raw.splitlines():
        try:
            row = json.loads(line)
            if isinstance(row, dict) and isinstance(row.get("timestamp"), int):
                stamps.append(row["timestamp"])
        except (ValueError, UnicodeError):
            pass
    inventory.append({"symbol": path.stem, "latest_ms": max(stamps, default=0)})
log, log_meta = read_tail(ROOT / "recorder.log", 128 * 1024)
public = [process(row["pid"], Path(row["lock_path"])) for row in EXPECTED_PUBLIC_WORKERS]
xv = {}
for name in ("binance", "bybit", "okx", "kraken-btc-eth", "kraken-other"):
    path = ROOT / (".xv-" + name + ".lock")
    try:
        value = path.read_text(encoding="ascii").strip()
        xv[name] = process(int(value), path) if value.isdecimal() else {"non_pid_lock_text": True}
    except (OSError, ValueError) as exc:
        xv[name] = {"error": type(exc).__name__}
source_hashes = {}
for name in ("tape_recorder.py", "restart_tape_recorder.py"):
    path = Path("/data/recorder") / name
    source_hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
print(json.dumps({"observed_utc": dt.datetime.fromtimestamp(NOW / 1000, dt.UTC).isoformat(),
    "observed_ms": NOW, "uid": os.getuid(), "loadavg": Path("/proc/loadavg").read_text().strip(),
    "tape_worker": tape, "source_sha256": source_hashes, "metric_samples": metrics,
    "existing_oi_inventory": inventory, "fresh_existing_oi_le1h": sum(
        NOW - item["latest_ms"] <= 3600000 for item in inventory if item["latest_ms"]),
    "known_public_workers": public, "xv_workers": xv,
    "log": {**log_meta, "tail": log.decode("utf-8", "replace").splitlines()[-25:]},
    "scope": "readonly bounded known-PID/lock and file evidence; no provider requests, process signal or production test; historical OI filenames are not active catalogue"}))
