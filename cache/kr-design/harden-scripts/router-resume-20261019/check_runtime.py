"""Run fixed offline checks and read public-recorder health, never edit router files."""
from __future__ import annotations
import json
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
REMOTE = r'''
import json, pathlib, subprocess, sys
result = {"checks": {}, "logs": {}, "mounts": []}
for path in sys.argv[1:]:
    p = pathlib.Path(path)
    if not p.is_file():
        result["checks"][path] = {"missing": True}
        continue
    run = subprocess.run([sys.executable,"-I",str(p),"--selftest"], capture_output=True, text=True, timeout=60)
    result["checks"][path] = {"exit": run.returncode,"stdout":run.stdout,"stderr":run.stderr}
for path in ("/data/tape/recorder.log", "/data/tape/xv/binance.log", "/data/tape/xv/bybit.log",
             "/data/tape/xv/okx.log", "/data/tape/xv/kraken.log", "/data/archive/venues.out"):
    p = pathlib.Path(path)
    if not p.is_file():
        continue
    with p.open("rb") as f:
        f.seek(max(0,p.stat().st_size-8192))
        lines=f.read().decode("utf-8",errors="replace").splitlines()[-12:]
    result["logs"][path] = lines
for line in pathlib.Path("/proc/mounts").read_text().splitlines():
    if " /data " in line:
        result["mounts"].append(line)
print(json.dumps(result,sort_keys=True))
'''
def main() -> int:
    label = sys.argv[1]
    if not label.replace("-","").isalnum():
        raise ValueError("invalid label")
    paths = sys.argv[2:] or ["/home/trader/kraken_key_check.py", "/data/archive/venues.py"]
    allowed = {"/home/trader/kraken_key_check.py", "/data/archive/venues.py",
               "/data/recorder/tape_recorder.py", "/data/recorder/xv_tops.py"}
    if not set(paths) <= allowed:
        raise ValueError("path outside fixed allowlist")
    command=shlex.join(["/data/recorder/venv/bin/python","-I","-",*paths])
    argv=["ssh","-i",str(Path.home()/".ssh"/"trader_vps_ed25519"),"-o","BatchMode=yes",
          "-o","ConnectTimeout=10","-o","StrictHostKeyChecking=yes","--","trader@172.31.0.2",command]
    done=subprocess.run(argv,input=REMOTE.encode(),capture_output=True,timeout=180)
    if done.returncode:
        print(f"remote check failed exit {done.returncode}")
        return done.returncode
    result=json.loads(done.stdout)
    dest=ROOT/(label+"-runtime.json")
    if dest.exists():
        raise ValueError("receipt already exists")
    dest.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2,sort_keys=True))
    return int(any(row.get("exit",1) for row in result["checks"].values()))
if __name__=="__main__":
    raise SystemExit(main())
