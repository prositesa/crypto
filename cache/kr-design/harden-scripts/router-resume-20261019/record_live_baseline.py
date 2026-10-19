"""Read original live lag windows and backup age before any split migration."""
import json
from pathlib import Path
import shlex
import subprocess
import sys

HERE=Path(__file__).resolve().parent
REMOTE=r'''
import datetime as dt, hashlib, json, pathlib, time
now=time.time_ns()
day=dt.datetime.now(dt.UTC).date().isoformat()
result={"at_utc":dt.datetime.now(dt.UTC).isoformat(),"venues":{}}
for venue in ("binance","bybit","okx","kraken"):
    path=pathlib.Path("/data/tape/xv")/venue/(day+".jsonl")
    rows=[]
    if path.is_file():
        with path.open("rb") as stream:
            for line in stream:
                if b'"lag":' not in line: continue
                try: row=json.loads(line)
                except ValueError: continue
                if row.get("lag")==venue: rows.append(row)
    violations=[r for r in rows if r.get("loop_p99_ms") is not None and 20<r["loop_p99_ms"]<=50]
    flagged=[r for r in rows if r.get("loop_p99_ms") is not None and r["loop_p99_ms"]>50]
    result["venues"][venue]={"windows":len(rows),"unflagged_above20ms":len(violations),
        "flagged_above50ms":len(flagged),"max_p99_ms":max((r["loop_p99_ms"] for r in rows if r.get("loop_p99_ms") is not None),default=None),
        "violations":violations,"flagged":flagged,"all_lag_rows":rows}
p=pathlib.Path("/data/recorder/tape_recorder.py.sync-prev")
result["unrelated_tape_backup"]={"exists":p.is_file()}
if p.is_file():
    st=p.stat()
    result["unrelated_tape_backup"].update(ctime_ns=st.st_ctime_ns,age_s=(now-st.st_ctime_ns)/1e9,
        sha256=hashlib.sha256(p.read_bytes()).hexdigest())
print(json.dumps(result,sort_keys=True))
'''
def main():
    label=sys.argv[1]
    if not label.replace("-","").isalnum(): raise ValueError("invalid label")
    argv=["ssh","-i",str(Path.home()/".ssh/trader_vps_ed25519"),"-o","BatchMode=yes",
          "-o","ConnectTimeout=10","-o","StrictHostKeyChecking=yes","--","trader@172.31.0.2",
          shlex.join(["/data/recorder/venv/bin/python","-I","-"])]
    done=subprocess.run(argv,input=REMOTE.encode(),capture_output=True,timeout=60)
    if done.returncode: raise RuntimeError(f"readonly baseline failed exit{done.returncode}")
    result=json.loads(done.stdout)
    path=HERE/(label+"-live-baseline.json")
    assert not path.exists()
    path.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    summary={"at_utc":result["at_utc"],"unrelated_tape_backup":result["unrelated_tape_backup"],
        "venues":{k:{kk:vv for kk,vv in v.items() if kk not in {"violations","flagged","all_lag_rows"}} for k,v in result["venues"].items()}}
    print(json.dumps(summary,indent=2))
if __name__=="__main__": main()
