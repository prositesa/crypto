"""Safe source-only migration: unrelated family backups must be outside rollback age."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
REMOTE = r'''
import hashlib,json,pathlib,time
expected={'restart-recorder.sh':'22ac23259f3775fbe209c556aeeee58bd922402068c717f2009f3ecdbce267ee',
'start-recorder.sh':'10c11650d449c2c45570f05c20aa7766dd6ada3d33fbd0ab317e98024e4cf12a',
'tape_recorder.py':'adc6e05314d3438db1e571e75fa71ae3ec87edfdca39ef09b07961525dc2ceca',
'xv_tops.py':'99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a'}
now=time.time_ns(); rows={}
for name,want in expected.items():
 p=pathlib.Path('/data/recorder')/name; backup=p.with_name(p.name+'.sync-prev')
 raw=p.read_bytes(); row={'sha256':hashlib.sha256(raw).hexdigest(),'expected':want,'backup_exists':backup.is_file()}
 if backup.is_file():
  stat=backup.stat(); row.update(backup_age_s=(now-stat.st_ctime_ns)/1e9,backup_sha256=hashlib.sha256(backup.read_bytes()).hexdigest())
 rows[name]=row
print(json.dumps({'at_ns':now,'files':rows}))
'''


def main():
    target = HERE / "binance16-deploy.json"
    assert not target.exists()
    assert json.loads((REPO / ".cache/sync-router/manifest.json").read_bytes())["auto_deploy"] is False
    command = shlex.join(["/data/recorder/venv/bin/python", "-I", "-B", "-"])
    ssh = ["ssh", "-T", "-i", str(Path.home() / ".ssh/trader_vps_ed25519"), "-o", "BatchMode=yes",
           "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes", "--", "trader@172.31.0.2", command]
    pre = subprocess.run(ssh, input=REMOTE.encode(), capture_output=True, check=True, timeout=30)
    data = json.loads(pre.stdout)
    with (HERE / "binance16-backup-preflight.json").open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(data, indent=2) + "\n")
    assert all(row["sha256"] == row["expected"] for row in data["files"].values()), "unexpected router drift"
    # xv itself will get a fresh previous-file backup during this deploy. The other
    # family backups must not be rolled into this different, source-only migration.
    for name in ("restart-recorder.sh", "start-recorder.sh", "tape_recorder.py"):
        row = data["files"][name]
        assert not row["backup_exists"] or row["backup_age_s"] > 1802, f"unrelated backup still inside1800s rollback window: {name}"
    argv = [sys.executable, "-I", "scripts/sync_state.py", "deploy", "--yes", "--only", "xv_tops", "xv_replay", "xv_split_replay"]
    receipt = {"command": argv, "started_utc": dt.datetime.now(dt.UTC).isoformat(), "preflight": "binance16-backup-preflight.json"}
    target.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    with (HERE / "binance16-deploy.log").open("wb") as output:
        done = subprocess.run(argv, cwd=REPO, stdout=output, stderr=subprocess.STDOUT, timeout=900)
    receipt.update(exit=done.returncode, finished_utc=dt.datetime.now(dt.UTC).isoformat())
    target.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"Binance16 synchronized deployment exit={done.returncode}", flush=True)
    return done.returncode


if __name__ == "__main__":
    main()
