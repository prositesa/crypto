"""Read only public tape rows, storage metadata and process liveness."""
from __future__ import annotations
import json
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
REMOTE = r'''
import datetime as dt, json, os, pathlib, shutil, subprocess, time
now=time.time_ns()
day=dt.datetime.now(dt.UTC).date().isoformat()
result={"at_utc":dt.datetime.now(dt.UTC).isoformat(),"now_ns":now,"day":day,"tapes":{},"logs":{}}
for folder in ("kraken/trades","kraken/tickers","xv/binance","xv/bybit","xv/okx","xv/kraken"):
    p=pathlib.Path("/data/tape")/folder/(day+".jsonl")
    row={"exists":p.exists()}
    if p.exists():
        st=p.stat()
        with p.open("rb") as f:
            f.seek(max(0,st.st_size-4*1024*1024))
            lines=f.read().splitlines()
        samples=[]
        for raw in lines:
            try: samples.append(json.loads(raw))
            except (ValueError,UnicodeDecodeError): pass
        lag=[r for r in samples if isinstance(r,dict) and "lag" in r]
        tops=[r for r in samples if isinstance(r,dict) and "bid" in r and "venue" in r]
        row.update({"bytes":st.st_size,"mtime_ns":st.st_mtime_ns,"sample_rows":len(samples),
            "sample_top_rows":len(tops),"sample_lag_rows":len(lag),"tail_sample_complete":st.st_size<=4*1024*1024,
            "symbols":sorted({r.get("symbol","") for r in tops}),
            "last_lag":lag[-1] if lag else None,
            "loop_p99_max_ms":max((r["loop_p99_ms"] for r in lag if r.get("loop_p99_ms") is not None),default=None)})
    result["tapes"][folder]=row
for venue in ("binance","bybit","okx","kraken"):
    p=pathlib.Path("/data/tape/xv")/(venue+".log")
    if not p.exists(): continue
    with p.open("rb") as f:
        f.seek(max(0,p.stat().st_size-32768))
        lines=f.read().decode(errors="replace").splitlines()
    result["logs"][venue]={"traffic":[s for s in lines if "traffic" in s or "top rows" in s],
        "errors":[s for s in lines if "ERROR" in s or "Traceback" in s][-8:],
        "last_lines":lines[-4:]}
v=os.statvfs("/data")
result["disk"]={"total":v.f_blocks*v.f_frsize,"available":v.f_bavail*v.f_frsize,
    "free_including_root":v.f_bfree*v.f_frsize,"root_reserved":(v.f_bfree-v.f_bavail)*v.f_frsize}
tune=shutil.which("tune2fs") or next((p for p in ("/sbin/tune2fs","/usr/sbin/tune2fs") if pathlib.Path(p).is_file()),"tune2fs")
for argv,name in ((["du","-sk","/data/archive","/data/tape"],"sizes_kib"),
                  (["df","-B1","/data"],"df_bytes"),
                  ([tune,"-l","/dev/nvme0n1"],"tune2fs")):
    try:
        run=subprocess.run(argv,capture_output=True,text=True,timeout=45)
        if name=="tune2fs":
            lines=[s for s in run.stdout.splitlines() if any(k in s for k in
                ("Block count:","Reserved block count:","Block size:","Filesystem features:"))]
            result[name]={"exit":run.returncode,"lines":lines,"stderr":run.stderr.strip()}
        else: result[name]={"exit":run.returncode,"stdout":run.stdout.strip()}
    except (OSError,subprocess.TimeoutExpired) as exc:
        result[name]={"error":type(exc).__name__}
print(json.dumps(result,sort_keys=True))
'''
def main() -> int:
    label=sys.argv[1]
    if not label.replace("-","").isalnum(): raise ValueError("invalid label")
    argv=["ssh","-i",str(Path.home()/".ssh/trader_vps_ed25519"),"-o","BatchMode=yes",
          "-o","ConnectTimeout=10","-o","StrictHostKeyChecking=yes","--","trader@172.31.0.2",
          shlex.join(["/data/recorder/venv/bin/python","-I","-"])]
    run=subprocess.run(argv,input=REMOTE.encode(),capture_output=True,timeout=120)
    if run.returncode:
        print(f"health read failed exit {run.returncode}")
        return run.returncode
    result=json.loads(run.stdout)
    dest=ROOT/(label+"-growth.json")
    if dest.exists(): raise ValueError("receipt exists")
    dest.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    summary={"at_utc":result["at_utc"],"disk":result["disk"],"tune2fs":result["tune2fs"],"sizes_kib":result["sizes_kib"],"df_bytes":result["df_bytes"],
             "tapes":{k:{kk:vv for kk,vv in v.items() if kk not in {"last_lag","symbols"}} for k,v in result["tapes"].items()},
             "logs":result["logs"]}
    print(json.dumps(summary,indent=2,sort_keys=True))
    return 0
if __name__=="__main__": raise SystemExit(main())
