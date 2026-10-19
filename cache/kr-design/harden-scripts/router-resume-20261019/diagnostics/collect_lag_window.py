"""Read-only fixed public-tape diagnostic. No producer/source changes or router writes.

Recover the exact saved snapshot range even after later appends. --full-ledger additionally
scans each fixed raw file up to one frozen stat size (max2GiB/file), retaining EVERY new-PID
lag row. Book JSON is decoded only until all current-PID coverage/index evidence is found.
Usage: python -I -B collect_lag_window.py LABEL [--full-ledger]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ANCHOR = BASE / "split-work/runtime/after-split.json"
SCAN = r'''
import json,re
RT=re.compile(rb'"rt_ns"\s*:\s*(\d+)')
def scan(handle,start,end,since,required,index_required,anchor_start,anchor_end,owner=None):
    handle.seek(start)
    result={'range_start':start,'range_end':end,'bytes_read':0,'lines':0,'lag_rows':[],
      'anchored_lag_rows':[],'anchored_gap_rows':[],'symbols':{},'index':None,'index_symbols':{},
      'wrong_worker_rows':[],'unexpected_index_rows':[],
      'parse_errors':[],'missing_rt_rows':0,'partial_final_row':False,'read_complete':False}
    offset=start
    if start:
        handle.seek(start-1)
        if handle.read(1)!=b'\n':
            skipped=handle.readline(end-start+1)
            offset=start+len(skipped)
        else:handle.seek(start)
    while offset<end:
        # Bound each line too. A larger frame must be explicit incomplete evidence.
        raw=handle.readline(min(8*1024*1024,end-offset))
        if not raw:break
        begin=offset; offset+=len(raw); result['bytes_read']+=len(raw)
        if not raw.endswith(b'\n'):
            result['partial_final_row']=True
            if offset<end:result['parse_errors'].append({'byte_start':begin,'error':'line exceeds8MiB bound'})
            break
        result['lines']+=1
        match=RT.search(raw)
        if match is None:
            result['missing_rt_rows']+=1
            continue
        stamp=int(match[1]); new=stamp>=since
        is_lag=b'"lag"' in raw
        is_gap=b'"gap"' in raw
        need_top=new and len(result['symbols'])<len(required) and b'"bid"' in raw
        # FX ownership must also detect an unexpected index in any non-owner file.
        need_index=new and b'"index"' in raw
        anchored=begin>=anchor_start and offset<=anchor_end
        if not (is_lag or (is_gap and anchored) or need_top or need_index):continue
        try:row=json.loads(raw)
        except (ValueError,UnicodeError):
            result['parse_errors'].append({'byte_start':begin,'error':'selected JSON row invalid'})
            continue
        if not isinstance(row,dict) or row.get('rt_ns')!=stamp:
            result['parse_errors'].append({'byte_start':begin,'error':'selected row is not an object with matching rt_ns'})
            continue
        wrapped={'byte_start':begin,'byte_end':offset,'row':row}
        if new and owner is not None:
            expected_worker=owner if owner.startswith('kraken-') else None
            if row.get('worker')!=expected_worker:
                result['wrong_worker_rows'].append(wrapped)
        if is_lag and 'lag' in row:
            if new:result['lag_rows'].append(wrapped)
            if anchored:result['anchored_lag_rows'].append(wrapped)
        if is_gap and 'gap' in row and anchored:result['anchored_gap_rows'].append(wrapped)
        if need_top and 'bid' in row and row.get('symbol') in required:
            result['symbols'].setdefault(row['symbol'],{'rt_ns':stamp,'worker':row.get('worker')})
        if need_index and 'index' in row:
            result['index_symbols'].setdefault(row.get('symbol'),{'rt_ns':stamp,'worker':row.get('worker')})
            if index_required and row.get('symbol')=='PF_USDTUSD':
                if result['index'] is None:result['index']={'rt_ns':stamp,'worker':row.get('worker')}
            else:result['unexpected_index_rows'].append(wrapped)
    result['last_read_offset']=offset
    result['read_complete']=offset==end and not result['partial_final_row'] and not result['parse_errors'] and not result['missing_rt_rows']
    result['json_validation_scope']='Every candidate lag, anchored gap and current-PID index row; current-PID book rows only until coverage. Other rows receive timestamp checks only.'
    return result
'''

REMOTE = SCAN + r'''
import datetime as dt,hashlib,os,pathlib,sys,time
P=pathlib.Path
request=json.loads(sys.argv[1]); day=request['day']
if not re.fullmatch(r'20\d\d-\d\d-\d\d',day):raise ValueError('invalid fixed UTC day')
OWNERS=('binance','bybit','okx','kraken-btc-eth','kraken-other')
if set(request['workers'])!=set(OWNERS):raise ValueError('wrong fixed worker set')
ALL={'BTC','ETH','ZEC','SOL','XRP','NEAR','HYPE','DOGE','STRK','LINK','BNB','TAO','ADA'}
def products(owner):
    if owner=='kraken-btc-eth':return {'PF_XBTUSD','PF_ETHUSD'}
    if owner=='kraken-other':return {'PF_'+s+'USD' for s in ALL-{'BTC','ETH'}}
    if owner=='okx':return {s+'-USDT-SWAP' for s in ALL}
    return {s+'USDT' for s in ALL}
CAP=2*1024*1024*1024
result={'schema':1,'at_utc':dt.datetime.now(dt.UTC).isoformat(),'mode':'full_new_pid_ledger' if request['full'] else 'saved_snapshot_ranges',
 'anchor_at_utc':request['anchor_at_utc'],'workers':{},'logs':{},'source_hashes':{},
 'limits':{'file_bytes':CAP,'line_bytes':8*1024*1024,'saved_tail_bytes':4*1024*1024,'log_bytes':65536},'complete':True}
for owner in OWNERS:
    config=request['workers'][owner]
    pid=config['pid']; since=config['since_ns']; old_end=config['saved_end']
    if not isinstance(pid,int) or not 0<pid<2**31 or not isinstance(old_end,int) or not 0<=old_end<=CAP:raise ValueError('invalid fixed pid/range')
    path=P('/data/tape/xv')/owner/(day+'.jsonl')
    st=path.stat(); end=st.st_size if request['full'] else old_end
    if end>CAP or st.st_size<old_end:
        result['workers'][owner]={'complete':False,'error':'file exceeds bound or was truncated below saved end','stat_bytes':st.st_size}
        result['complete']=False
        continue
    saved_start=max(0,old_end-4*1024*1024)
    start=0 if request['full'] else saved_start
    with path.open('rb') as handle:
        opened=os.fstat(handle.fileno())
        row=scan(handle,start,end,since,products(owner),owner=='kraken-btc-eth',saved_start,old_end,owner)
        # Exact anchored byte fingerprint preserves what was actually inspected.
        handle.seek(saved_start); anchored=handle.read(old_end-saved_start)
        row['saved_range_sha256']=hashlib.sha256(anchored).hexdigest()
        closed=os.fstat(handle.fileno())
    after=path.stat()
    row.update({'path':str(path),'pid':pid,'pid_start_threshold_ns_approx':since,'stat_end_bytes':end,
      'inode_unchanged':(opened.st_ino,opened.st_dev)==(after.st_ino,after.st_dev),
      'not_truncated_during_read':closed.st_size>=end and after.st_size>=end,
      'required_symbols':sorted(products(owner))})
    try:
        stat_fields=P('/proc')/str(pid)/'stat'
        fields=stat_fields.read_text().rsplit(')',1)[1].split()
        row['same_pid_still_live']=int(fields[19])==config['start_ticks']
    except (FileNotFoundError,ProcessLookupError):row['same_pid_still_live']=False
    row['complete']=row['read_complete'] and row['inode_unchanged'] and row['not_truncated_during_read']
    row['coverage_complete']=set(row['symbols'])==products(owner) and (owner!='kraken-btc-eth' or row['index'] is not None)
    row['ownership_checks_pass']=not row['wrong_worker_rows'] and not row['unexpected_index_rows']
    result['workers'][owner]=row
    result['complete']&=row['complete']
    log=P('/data/tape/xv')/(owner+'.log')
    if log.is_file():
        size=log.stat().st_size
        requested_saved=config['saved_log_end']; saved=min(requested_saved,size)
        with log.open('rb') as f:
            f.seek(max(0,saved-65536)); old=f.read(min(65536,saved))
            f.seek(max(0,size-65536)); current=f.read(min(65536,size))
        result['logs'][owner]={'path':str(log),'requested_saved_end':requested_saved,'saved_end':saved,
                              'saved_range_complete':size>=requested_saved,'saved_lines':old.decode('utf-8','replace').splitlines(),
                              'current_end':size,'current_lines':current.decode('utf-8','replace').splitlines()}
for name in ('xv_tops.py','start-recorder.sh','restart-recorder.sh'):
    p=P('/data/recorder')/name
    if p.stat().st_size>1048576:raise ValueError('fixed source too large')
    result['source_hashes'][name]=hashlib.sha256(p.read_bytes()).hexdigest()
print(json.dumps(result,sort_keys=True))
'''


def utc(ns):
    return dt.datetime.fromtimestamp(ns / 1e9, dt.UTC).isoformat()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("--full-ledger", action="store_true")
    parser.add_argument("--anchor", type=Path, default=ANCHOR)
    args = parser.parse_args(argv)
    if not args.label.replace("-", "").isalnum() or len(args.label) > 64:
        parser.error("short alphanumeric/hyphen label required")
    destination = HERE / (args.label + ".json")
    if destination.exists():parser.error("receipt already exists")
    anchor_raw = args.anchor.read_bytes()
    anchor = json.loads(anchor_raw)
    request = {"day": anchor["day"], "anchor_at_utc": anchor["at_utc"], "full": args.full_ledger, "workers": {}}
    for owner, worker in anchor["workers"].items():
        proc = next(row for row in anchor["processes"].values() if owner in row["roles"])
        request["workers"][owner] = {"pid": proc["pid"], "start_ticks": proc["start_ticks"],
            "since_ns": proc["started_at_ns_approx"], "saved_end": worker["raw"]["bytes"],
            "saved_log_end": worker["log"]["bytes"]}
    command = shlex.join(["/data/recorder/venv/bin/python", "-I", "-B", "-", json.dumps(request, separators=(",", ":"))])
    ssh = ["ssh", "-T", "-i", str(Path.home() / ".ssh/trader_vps_ed25519"), "-o", "BatchMode=yes",
           "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes", "--", "trader@172.31.0.2", command]
    run = subprocess.run(ssh, input=REMOTE.encode(), capture_output=True, timeout=180)
    if run.returncode:
        print(json.dumps({"ssh_exit": run.returncode, "saved": False}))
        return run.returncode
    result = json.loads(run.stdout)
    result["anchor_sha256"] = hashlib.sha256(anchor_raw).hexdigest()
    result["request"] = request
    result["local_context"] = {}
    for name in ("split-deployment.json", "final-pre-split-live-baseline.json"):
        value = json.loads((BASE / name).read_bytes())
        if name == "split-deployment.json":
            result["local_context"][name] = {key: value[key] for key in ("started_utc", "finished_utc", "exit")}
        else:
            result["local_context"][name] = {"at_utc": value["at_utc"], "venues": {
                venue: {"lag_rows": len(row.get("all_lag_rows", [])),
                        "unflagged_over20": sum(20 < lag.get("loop_p99_ms", 0) <= 50 for lag in row.get("all_lag_rows", [])),
                        "flagged_over50": sum(lag.get("loop_p99_ms", 0) > 50 for lag in row.get("all_lag_rows", []))}
                for venue, row in value["venues"].items()}}
    failures = {}
    for owner, worker in result["workers"].items():
        failures[owner] = []
        previous = None
        for wrapped in worker.get("lag_rows", []):
            row = wrapped["row"]
            if row.get("loop_p99_ms", 0) > 20:
                failures[owner].append({"end_utc": utc(row["rt_ns"]),
                    "previous_lag_end_utc": utc(previous) if previous else None,
                    "nominal_start_utc": utc(row["rt_ns"] - 10_000_000_000),
                    "p99_ms": row["loop_p99_ms"], "max_ms": row["loop_max_ms"], "frames": row["frames"],
                    "cpu_s": row["cpu_s"], "flagged_over50": row["loop_p99_ms"] > 50,
                    "byte_start": wrapped["byte_start"], "byte_end": wrapped["byte_end"]})
            previous = row["rt_ns"]
    result["new_pid_threshold_exceptions"] = failures
    with destination.open("x", encoding="utf-8") as f:
        f.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"receipt": str(destination), "mode": result["mode"], "complete": result["complete"],
        "new_pid_threshold_exceptions": failures, "note": "Timing correlation is diagnostic only; startup/aftercheck overlap does not waive a retained failure."}, sort_keys=True))
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
