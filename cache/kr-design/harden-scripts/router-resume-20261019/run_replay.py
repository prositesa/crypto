"""Run the deployed offline replay on actual router arm64; retain every raw result."""
from __future__ import annotations
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent

def main() -> int:
    label=sys.argv[1]
    if not label.replace("-","").isalnum(): raise ValueError("invalid label")
    venue=sys.argv[2] if len(sys.argv)>2 else "all"
    if venue not in {"all","binance","bybit","okx","kraken"}: raise ValueError("invalid venue")
    expected={"binance","bybit","okx","kraken"} if venue=="all" else {venue}
    dest=ROOT/"arm64-replay"/label
    dest.mkdir(parents=True,exist_ok=False)
    command=f"/data/recorder/venv/bin/python -I -B /data/recorder/xv_replay.py --venue {venue}"
    argv=["ssh","-i",str(Path.home()/".ssh/trader_vps_ed25519"),"-o","BatchMode=yes",
          "-o","ConnectTimeout=10","-o","StrictHostKeyChecking=yes",
          "-o","ServerAliveInterval=15","-o","ServerAliveCountMax=3",
          "--","trader@172.31.0.2",command]
    receipt={"command":argv,"expected_venues":sorted(expected),"started_utc":dt.datetime.now(dt.UTC).isoformat(),"results":[],"parse_errors":[]}
    (dest/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(f"Started actual router replay({venue}):120s per venue;6000 Kraken/3000 other frames/s",flush=True)
    with (dest/"stdout.jsonl").open("wb") as out,(dest/"stderr.log").open("wb") as err:
        proc=subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=err)
        assert proc.stdout is not None
        for line in proc.stdout:
            out.write(line)
            out.flush()
            try:
                row=json.loads(line)
                receipt["results"].append(row)
                name=row["venue"]
                (dest/(name+".json")).write_text(json.dumps(row,indent=2)+"\n",encoding="utf-8")
                summary={k:row.get(k) for k in ("venue","pipeline_pass","frames_processed","frames_required",
                    "elapsed_s","measured_frames_s","cpu_cores","loop_p99_ms","problems","full_duration_arm64")}
                print(json.dumps(summary),flush=True)
            except (ValueError,KeyError,TypeError) as exc:
                receipt["parse_errors"].append(type(exc).__name__)
                print("Non-result output preserved; no acceptance inferred",flush=True)
            (dest/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
        code=proc.wait()
    receipt["exit"]=code
    receipt["finished_utc"]=dt.datetime.now(dt.UTC).isoformat()
    receipt["complete"]=len(receipt["results"])==len(expected) and {r["venue"] for r in receipt["results"]}==expected
    receipt["scoped_pipeline_pass"]=receipt["complete"] and not receipt["parse_errors"] and all(
        r["pipeline_pass"] and r["full_duration_arm64"] for r in receipt["results"])
    receipt["full_rc_kr4_acceptance"]="INCOMPLETE: live timing violations/24h and replay scope exclusions remain"
    (dest/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(f"Replay finished exit={code}; scoped_pass={receipt['scoped_pipeline_pass']}; full RC-KR4 remains incomplete",flush=True)
    return code
if __name__=="__main__": raise SystemExit(main())
