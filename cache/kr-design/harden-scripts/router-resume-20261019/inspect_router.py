"""Read-only fixed-allowlist router snapshot for the approved resume deployment."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
FILES = (
    "/home/trader/kraken_key_check.py",
    "/data/archive/venues.py",
    "/data/archive/start-venues.sh",
    "/data/archive/restart-venues.sh",
    "/data/archive/venues.enabled",
    "/data/recorder/tape_recorder.py",
    "/data/recorder/start-recorder.sh",
    "/data/recorder/restart-recorder.sh",
    "/data/recorder/xv_tops.py",
    "/data/recorder/setup.sh",
)
REMOTE = r'''
import base64, hashlib, importlib.metadata, json, os, pathlib, sys
files = json.loads(sys.argv[1])
result = {"python": sys.version, "files": {}, "locks": {}}
for name in files:
    p = pathlib.Path(name)
    if not p.exists():
        result["files"][name] = {"exists": False}
        continue
    data = p.read_bytes()
    result["files"][name] = {"exists": True, "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "base64": base64.b64encode(data).decode("ascii")}
try:
    result["websockets"] = importlib.metadata.version("websockets")
except importlib.metadata.PackageNotFoundError:
    result["websockets"] = None
v = os.statvfs("/data")
result["disk"] = {"total": v.f_blocks*v.f_frsize, "available": v.f_bavail*v.f_frsize}
for name in ("/data/tape/.lock", "/data/tape/.xv-binance.lock", "/data/tape/.xv-bybit.lock",
             "/data/tape/.xv-okx.lock", "/data/tape/.xv-kraken.lock",
             "/data/archive/.venues.lock", "/data/archive/.venues-loop.lock"):
    p = pathlib.Path(name)
    row = {"exists": p.exists()}
    if p.exists():
        line = p.read_text(errors="replace").splitlines()
        pid = line[0].strip() if line else ""
        row["pid"] = int(pid) if pid.isdigit() else None
        holders = []
        for proc in pathlib.Path("/proc").iterdir():
            if not proc.name.isdigit():
                continue
            try:
                if any(fd.is_symlink() and os.readlink(fd) == str(p.resolve())
                       for fd in (proc / "fd").iterdir()):
                    holders.append(int(proc.name))
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                pass
        row["holders"] = sorted(holders)
    result["locks"][name] = row
print(json.dumps(result, sort_keys=True))
'''

def main() -> int:
    label = sys.argv[1] if len(sys.argv) > 1 else "before"
    if not label.replace("-", "").isalnum():
        raise ValueError("invalid snapshot label")
    dest = ROOT / label
    dest.mkdir(parents=True, exist_ok=False)
    command = shlex.join(["/data/recorder/venv/bin/python", "-I", "-", json.dumps(FILES)])
    argv = ["ssh", "-i", str(Path.home()/".ssh"/"trader_vps_ed25519"),
            "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes",
            "--", "trader@172.31.0.2", command]
    done = subprocess.run(argv, input=REMOTE.encode(), capture_output=True, timeout=60)
    if done.returncode:
        (dest / "error.txt").write_bytes(done.stderr)
        print(f"snapshot failed exit {done.returncode}; error saved locally")
        return done.returncode
    result = json.loads(done.stdout)
    for name, row in result["files"].items():
        if not row["exists"]:
            continue
        data = base64.b64decode(row.pop("base64"), validate=True)
        if hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise ValueError("transport hash mismatch")
        target = dest / "files" / name.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (dest / "snapshot.json").write_text(json.dumps(result, indent=2, sort_keys=True)+"\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
