"""Capture the identical failing native check through the synchronizer, preserving its exit."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]


def main():
    path = REPO / ".cache/sync-router/manifest.json"
    original = path.read_bytes()
    manifest = json.loads(original)
    assert manifest["auto_deploy"] is False
    row = next(row for row in manifest["entries"] if row["name"] == "xv_split_replay")
    assert row["after"] == ["/data/recorder/venv/bin/python", "-I", "-B", "/data/recorder/xv_split_replay.py", "--selftest"]
    backup = HERE / "manifest-before-counter-native-capture.json"
    assert not backup.exists()
    code = """import json,pathlib,subprocess,sys
paths={n:pathlib.Path('/tmp/crypto-xv-counter-selftest.'+n) for n in ('stdout','stderr')}
if any(p.exists() for p in paths.values()):raise RuntimeError('preserve previous counter diagnostic')
p=subprocess.run([sys.executable,'-I','-B','/data/recorder/xv_split_replay.py','--selftest'],capture_output=True,text=True,timeout=90)
for n,target in paths.items():
 with target.open('x',encoding='utf-8') as f:f.write(getattr(p,n))
lines=[x for x in p.stdout.splitlines() if x.startswith('{')]
if lines:
 r=json.loads(lines[0]); summary={'exit':p.returncode,'problems':r.get('problems'),'errors':r.get('errors'),'workers':{w:{k:v.get(k) for k in ('problems','cpu_cores','loop_p99_ms','received','frames_required')} for w,v in r.get('workers',{}).items()}}
else:summary={'exit':p.returncode,'stderr':p.stderr[-300:]}
print(json.dumps(summary,separators=(',',':')))
sys.exit(p.returncode)
"""
    compile(code, "counter-native-after", "exec")
    backup.write_bytes(original)
    row["after"] = ["/data/recorder/venv/bin/python", "-I", "-B", "-c", code]
    assert path.read_bytes() == original
    path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    argv = [sys.executable, "-I", "scripts/sync_state.py", "deploy", "--yes", "--only", "xv_split_replay"]
    target = HERE / "report-counter-capture-deploy.json"
    assert not target.exists()
    receipt = {"command": argv, "started_utc": dt.datetime.now(dt.UTC).isoformat(),
               "scope": "identical10s native tool check; original failure retained; no live source update"}
    target.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    with (HERE / "report-counter-capture-deploy.log").open("wb") as f:
        done = subprocess.run(argv, cwd=REPO, stdout=f, stderr=subprocess.STDOUT, timeout=900)
    receipt.update(exit=done.returncode, finished_utc=dt.datetime.now(dt.UTC).isoformat())
    target.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"Native counter diagnostic check exit={done.returncode}; originalFAIL retained")
    return done.returncode


if __name__ == "__main__":
    raise SystemExit(main())
