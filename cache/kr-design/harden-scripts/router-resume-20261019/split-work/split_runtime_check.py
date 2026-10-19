"""Bounded, read-only public recorder health snapshot; fixed SSH target and path allowlists.

Usage: python -I split_runtime_check.py LABEL [--baseline RECEIPT] [--require-interval]
The local receipt is never overwritten. --require-interval requires >=600s comparable evidence.
No router writes, service actions, source imports, secrets, network probes or unbounded tape reads.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parent
REMOTE = r'''
import datetime as dt, fcntl, hashlib, json, os, pathlib, re, time
P=pathlib.Path
TAPE=P('/data/tape')
WORKERS=('binance','bybit','okx','kraken-btc-eth','kraken-other')
MAJORS=('PF_XBTUSD','PF_ETHUSD')
OTHER=('PF_ZECUSD','PF_SOLUSD','PF_XRPUSD','PF_NEARUSD','PF_HYPEUSD','PF_DOGEUSD','PF_STRKUSD','PF_LINKUSD','PF_BNBUSD','PF_TAOUSD','PF_ADAUSD')
SOURCES={'/data/recorder/xv_tops.py':'99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a',
 '/data/recorder/start-recorder.sh':'10c11650d449c2c45570f05c20aa7766dd6ada3d33fbd0ab317e98024e4cf12a',
 '/data/recorder/restart-recorder.sh':'22ac23259f3775fbe209c556aeeee58bd922402068c717f2009f3ecdbce267ee',
 '/data/recorder/tape_recorder.py':'adc6e05314d3438db1e571e75fa71ae3ec87edfdca39ef09b07961525dc2ceca'}
LIMIT=4*1024*1024
day=dt.datetime.now(dt.UTC).date().isoformat()
result={'schema':1,'at_utc':dt.datetime.now(dt.UTC).isoformat(),'now_ns':time.time_ns(),
 'mono_ns':time.monotonic_ns(),'day':day,'boot_id':P('/proc/sys/kernel/random/boot_id').read_text().strip(),
 'read_bounds':{'raw_tail_bytes':LIMIT,'log_tail_bytes':65536,'source_bytes':1048576,'processes':4096,'fds_per_process':512},
 'processes':{},'locks':{},'workers':{},'sources':{},'inspection_errors':[]}
def stat(path):
    try:
        s=path.stat()
        return {'path':str(path),'exists':True,'bytes':s.st_size,'mtime_ns':s.st_mtime_ns}
    except FileNotFoundError:
        return {'path':str(path),'exists':False}
def tail(path,limit):
    info=stat(path)
    if not info['exists']: return info,[]
    with path.open('rb') as f:
        offset=max(0,info['bytes']-limit); f.seek(offset); raw=f.read(limit)
    lines=raw.splitlines()
    if offset and lines: lines=lines[1:]  # never parse a potentially partial first row
    info['tail_complete']=offset==0
    return info,lines
expected={'recorder':('/data/recorder/tape_recorder.py',[])}
for worker in WORKERS:
    expected[worker]=('/data/recorder/xv_tops.py',['--worker' if worker.startswith('kraken-') else '--venue',worker])
expected['legacy-kraken']=('/data/recorder/xv_tops.py',['--venue','kraken'])
lock_paths={'recorder':TAPE/'.lock','legacy-gate':TAPE/'.xv-kraken.lock'}
lock_paths.update({w:TAPE/('.xv-'+w+'.lock') for w in WORKERS})
resolved={str(path.resolve()):name for name,path in lock_paths.items()}
holders={name:set() for name in lock_paths}
procs=[p for p in P('/proc').iterdir() if p.name.isdigit()]
if len(procs)>4096: raise RuntimeError('process inventory exceeds bound; incomplete inventory is not healthy')
for proc in procs:
    pid=int(proc.name)
    try:
        with (proc/'cmdline').open('rb') as f:raw=f.read(4096)
        args=raw.decode('utf-8','replace').split('\0')
        if args and args[-1]=='':args.pop()
        roles=[]
        for role,(program,words) in expected.items():
            if program in args:
                at=args.index(program)
                if args[at+1:]==words and all(x in ('-I','-B','-u') for x in args[1:at]):roles.append(role)
        same_program=any(program.encode() in raw for program in ('/data/recorder/tape_recorder.py','/data/recorder/xv_tops.py'))
        if same_program:
            fields=(proc/'stat').read_text().rsplit(')',1)[1].split()
            row={'pid':pid,'roles':roles,'command_sha256':hashlib.sha256(raw).hexdigest(),
                 'cpu_s':(int(fields[11])+int(fields[12]))/os.sysconf('SC_CLK_TCK'),'start_ticks':int(fields[19]),
                 'started_at_ns_approx':time.time_ns()-time.clock_gettime_ns(time.CLOCK_BOOTTIME)+int(int(fields[19])*1e9/os.sysconf('SC_CLK_TCK'))}
            result['processes'][str(pid)]=row
        # Only fd links to the fixed public lock files are emitted. Never expose unrelated names/arguments.
        try:
            fds=list((proc/'fd').iterdir())
            if len(fds)>512: raise RuntimeError('fd inventory exceeds bound')
            for fd in fds:
                try:
                    name=resolved.get(os.readlink(fd))
                    if name:holders[name].add(pid)
                except FileNotFoundError:pass
        except PermissionError:
            # Root-owned unrelated /proc fds may be inaccessible; targeted process visibility is mandatory.
            if same_program:result['inspection_errors'].append({'pid':pid,'what':'target fd permission denied'})
    except (FileNotFoundError,ProcessLookupError):pass
    except PermissionError:pass
    except Exception as exc:result['inspection_errors'].append({'pid':pid,'what':type(exc).__name__})
def can_lock(path,mode):
    try:
        with path.open('rb') as f:
            try:fcntl.flock(f,mode|fcntl.LOCK_NB)
            except BlockingIOError:return False
            fcntl.flock(f,fcntl.LOCK_UN)
        return True
    except FileNotFoundError:return None
for name,path in lock_paths.items():
    row=stat(path); row['holders']=sorted(holders[name])
    if row['exists']:
        with path.open('rb') as f:line=f.readline(64).strip()
        row.update({'pid_line':int(line) if line.isdigit() else None,'exclusive_available':can_lock(path,fcntl.LOCK_EX),
                    'shared_available':can_lock(path,fcntl.LOCK_SH)})
    result['locks'][name]=row
for path,want in SOURCES.items():
    p=P(path); info=stat(p)
    if info['exists']:
        if info['bytes']>1048576:raise RuntimeError('fixed source exceeds read bound')
        info.update({'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'expected_sha256':want})
    result['sources'][path]=info
traffic_re=re.compile(r'traffic over ([0-9.]+) s: ([a-z-]+) ([0-9.]+) frames/s ([0-9.]+) kB/s; top rows ([0-9]+)(.*)')
offset=getattr(time.localtime(),'tm_gmtoff',-time.timezone)
for worker in WORKERS:
    venue='kraken' if worker.startswith('kraken-') else worker
    path=TAPE/'xv'/worker/(day+'.jsonl')
    info,lines=tail(path,LIMIT)
    rows=[]; invalid=0
    for line in lines:
        try:
            row=json.loads(line)
            if isinstance(row,dict):rows.append(row)
            else:invalid+=1
        except (ValueError,UnicodeError):invalid+=1
    own_process=[r for r in result['processes'].values() if worker in r['roles']]
    current_since=own_process[0]['started_at_ns_approx'] if len(own_process)==1 else result['now_ns']
    fresh=[r for r in rows if r.get('rt_ns',0)>=current_since]
    tops=[r for r in fresh if 'bid' in r and 'venue' in r]
    lag=[r for r in fresh if r.get('lag')==venue]
    historical_lag=[r for r in rows if r.get('lag')==venue]
    indexes=[r for r in fresh if 'index' in r]
    gaps=[r for r in rows if 'gap' in r]
    info.update({'parsed_tail_rows':len(rows),'invalid_tail_rows':invalid,'top_rows':len(tops),
                 'current_process_since_ns_approx':current_since,'historical_tail_lag_rows':len(historical_lag),
                 'historical_tail_loop_p99_max_ms':max((r.get('loop_p99_ms') for r in historical_lag if r.get('loop_p99_ms') is not None),default=None),
                 'symbols':sorted({r.get('symbol','') for r in tops}),
                 'index_symbols':sorted({r.get('symbol','') for r in indexes}),
                 'wrong_worker_rows':sum(r.get('worker')!=worker for r in rows) if venue=='kraken' else 0,
                 'unscoped_gap_rows':sum(r.get('symbol') is None for r in gaps) if venue=='kraken' else 0,
                 'last_lag':lag[-1] if lag else None,'lag_rows':len(lag),
                 'loop_p99_max_ms':max((r.get('loop_p99_ms') for r in lag if r.get('loop_p99_ms') is not None),default=None),
                 'unflagged_over20':sum(20<r.get('loop_p99_ms',0)<=50 for r in lag),
                 'flagged_over50':sum(r.get('loop_p99_ms',0)>50 for r in lag)})
    log_info,log_lines=tail(TAPE/'xv'/(worker+'.log'),65536)
    text=[line.decode('utf-8','replace') for line in log_lines]
    traffic=[]
    for line in text:
        m=traffic_re.search(line)
        if not m:continue
        stamp=None
        try:stamp=dt.datetime.strptime(line[:23],'%Y-%m-%d %H:%M:%S,%f').replace(tzinfo=dt.timezone(dt.timedelta(seconds=offset))).isoformat()
        except ValueError:pass
        traffic.append({'at':stamp,'span_s':float(m[1]),'venue':m[2],'frames_per_s':float(m[3]),
                        'kb_per_s':float(m[4]),'top_rows':int(m[5]),'paused':'disk reserve' in m[6]})
    current_traffic=[r for r in traffic if r['at'] and int(dt.datetime.fromisoformat(r['at']).timestamp()*1e9)>=current_since]
    log_info.update({'traffic':traffic[-4:],'current_process_traffic':current_traffic[-4:],
                     'errors':[line for line in text if 'ERROR' in line or 'Traceback' in line][-8:],
                     'last_lines':text[-4:],'logger_utc_offset_s':offset})
    result['workers'][worker]={'venue':venue,'raw':info,'log':log_info,
                              'summary_folder':str(TAPE/'xv-1s'/worker)}
result['legacy']={'current':stat(TAPE/'xv/kraken'/(day+'.jsonl')),
                  'raw_folder':str(TAPE/'xv/kraken'),'summary_folder':str(TAPE/'xv-1s/kraken'),
                  'finished_day_maintainer':'kraken-btc-eth'}
kr_starts=[r['started_at_ns_approx'] for r in result['processes'].values()
           if any(w in r['roles'] for w in ('kraken-btc-eth','kraken-other'))]
legacy_current=result['legacy']['current']
result['legacy']['current_raw_mtime_precedes_workers']=(legacy_current['mtime_ns']<=min(kr_starts)
    if legacy_current['exists'] and len(kr_starts)==2 else None)
print(json.dumps(result,sort_keys=True))
'''


def evaluate(snapshot: dict, baseline: dict | None, require_interval: bool = False) -> dict:
    problems = []
    roles = {role: [row for row in snapshot["processes"].values() if role in row["roles"]]
             for role in ("recorder", "binance", "bybit", "okx", "kraken-btc-eth", "kraken-other", "legacy-kraken")}
    for role, rows in roles.items():
        if len(rows) != (0 if role == "legacy-kraken" else 1):
            problems.append(f"{role}: unexpected process count {len(rows)}")
    if len(snapshot["processes"]) != 6 or any(not row["roles"] for row in snapshot["processes"].values()):
        problems.append("expected exactly six recognized recorder processes")
    for role in roles.keys() - {"legacy-kraken"}:
        lock = snapshot["locks"][role]
        pids = [row["pid"] for row in roles[role]]
        if not (len(pids) == 1 and lock.get("holders") == pids and lock.get("pid_line") == pids[0]
                and lock.get("exclusive_available") is False and lock.get("shared_available") is False):
            problems.append(f"{role}: exclusive pid-lock ownership mismatch")
    gate = snapshot["locks"]["legacy-gate"]
    expected_gate = sorted(row["pid"] for role in ("kraken-btc-eth", "kraken-other") for row in roles[role])
    if not (gate.get("holders") == expected_gate and len(expected_gate) == 2
            and gate.get("exclusive_available") is False and gate.get("shared_available") is True):
        problems.append("shared legacy compatibility gate mismatch")
    for path, info in snapshot["sources"].items():
        if info.get("sha256") != info.get("expected_sha256") or not info.get("exists"):
            problems.append(f"source hash mismatch: {path}")
    expected_books = {"kraken-btc-eth": {"PF_XBTUSD", "PF_ETHUSD"}, "kraken-other": {
        "PF_ZECUSD", "PF_SOLUSD", "PF_XRPUSD", "PF_NEARUSD", "PF_HYPEUSD", "PF_DOGEUSD", "PF_STRKUSD",
        "PF_LINKUSD", "PF_BNBUSD", "PF_TAOUSD", "PF_ADAUSD"}}
    for worker, row in snapshot["workers"].items():
        raw = row["raw"]
        if not raw.get("top_rows"):
            problems.append(f"{worker}: no top rows in bounded current-day tail")
        if not raw.get("lag_rows"):
            problems.append(f"{worker}: no current-process production lag row observed")
        if raw.get("wrong_worker_rows") or raw.get("unscoped_gap_rows"):
            problems.append(f"{worker}: worker metadata/gap ownership mismatch")
        if worker in expected_books and set(raw["symbols"]) != expected_books[worker]:
            problems.append(f"{worker}: owned book coverage incomplete")
        if set(raw["index_symbols"]) != ({"PF_USDTUSD"} if worker == "kraken-btc-eth" else set()):
            problems.append(f"{worker}: index ownership mismatch")
        if raw.get("unflagged_over20", 0):
            problems.append(f"{worker}: new process has unflagged loop p99 above20ms")
    if snapshot["inspection_errors"]:
        problems.append("target process inspection incomplete")
    if snapshot["legacy"].get("current_raw_mtime_precedes_workers") is False:
        problems.append("legacy current raw file was modified after split workers started")
    interval = {"available": baseline is not None, "growth": {}, "cpu": {}, "legacy_quiet": "unverified"}
    if baseline is not None:
        if baseline.get("schema") == 1 and "legacy" in baseline:
            before_legacy = baseline["legacy"]["current"]
        else:
            before_legacy = baseline.get("tapes", {}).get("xv/kraken", {})
        after_legacy = snapshot["legacy"]["current"]
        previous_roles = [role for row in baseline.get("processes", {}).values() for role in row.get("roles", [])]
        post_cutover_baseline = all(previous_roles.count(w) == 1 for w in ("kraken-btc-eth", "kraken-other")) and "legacy-kraken" not in previous_roles
        comparable = post_cutover_baseline and before_legacy.get("exists") and after_legacy.get("exists") and baseline.get("day") == snapshot["day"]
        if comparable:
            interval["legacy_quiet"] = (before_legacy.get("bytes"), before_legacy.get("mtime_ns")) == (after_legacy.get("bytes"), after_legacy.get("mtime_ns"))
            if not interval["legacy_quiet"]:
                problems.append("legacy current raw file changed after baseline")
        if baseline.get("boot_id") == snapshot.get("boot_id") and "mono_ns" in baseline:
            span = (snapshot["mono_ns"] - baseline["mono_ns"]) / 1e9
            interval["seconds"] = span
            for worker, row in snapshot["workers"].items():
                old = baseline.get("workers", {}).get(worker, {}).get("raw", {})
                current = row["raw"]
                if old.get("path") == current.get("path") and old.get("exists") and current.get("exists"):
                    interval["growth"][worker] = {"bytes": current["bytes"] - old["bytes"], "mtime_advanced": current["mtime_ns"] > old["mtime_ns"]}
                else:
                    interval["growth"][worker] = {"comparable": False}
            for role, rows in roles.items():
                if len(rows) != 1: continue
                current = rows[0]
                old = baseline.get("processes", {}).get(str(current["pid"]))
                if old and old.get("start_ticks") == current["start_ticks"] and span > 0:
                    interval["cpu"][role] = {"cores": (current["cpu_s"] - old["cpu_s"]) / span, "span_s": span}
        if require_interval:
            if interval.get("seconds", 0) < 600:
                problems.append("ten-minute interval not established")
            for worker in snapshot["workers"]:
                growth = interval["growth"].get(worker, {})
                if growth.get("bytes", 0) <= 0 or not growth.get("mtime_advanced"):
                    problems.append(f"{worker}: comparable positive growth not established")
                traffic = snapshot["workers"][worker]["log"].get("current_process_traffic", [])
                if not any(row["span_s"] >= 600 and row["top_rows"] > 0 for row in traffic):
                    problems.append(f"{worker}: nonzero ten-minute traffic line not established")
                used = interval["cpu"].get(worker)
                if not used or used["cores"] > 0.7:
                    problems.append(f"{worker}: comparable CPU<=0.7core not established")
            if interval["legacy_quiet"] is not True:
                problems.append("legacy quiet raw file not established for interval")
    elif require_interval:
        problems.append("interval baseline required")
    return {"current_and_requested_interval_pass": not problems, "problems": problems, "interval": interval,
            "acceptance": "INCOMPLETE: bounded snapshot is not full first-24-hour acceptance; all lag exceptions remain evidence"}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--require-interval", action="store_true")
    parser.add_argument("--expected-source-sha", default="99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a")
    args = parser.parse_args(argv)
    if not args.label.replace("-", "").isalnum() or len(args.label) > 64:
        parser.error("label must be a short alphanumeric/hyphen name")
    if len(args.expected_source_sha) != 64 or set(args.expected_source_sha) - set("0123456789abcdef"):
        parser.error("expected source SHA256 must be64 lowercase hexadecimal characters")
    destination = ROOT / "runtime" / (args.label + ".json")
    if destination.exists():
        parser.error("receipt already exists")
    baseline = json.loads(args.baseline.read_text()) if args.baseline else None
    command = shlex.join(["/data/recorder/venv/bin/python", "-I", "-B", "-"])
    ssh = ["ssh", "-T", "-i", str(Path.home() / ".ssh/trader_vps_ed25519"), "-o", "BatchMode=yes",
           "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes", "--", "trader@172.31.0.2", command]
    prior_pin = "99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a"
    assert REMOTE.count(prior_pin) == 1
    payload = REMOTE.replace(prior_pin, args.expected_source_sha)
    run = subprocess.run(ssh, input=payload.encode(), capture_output=True, timeout=90)
    if run.returncode:
        print(json.dumps({"ssh_exit": run.returncode, "snapshot_saved": False}))
        return run.returncode
    snapshot = json.loads(run.stdout)
    verdict = evaluate(snapshot, baseline, args.require_interval)
    snapshot["evaluation"] = verdict
    snapshot["checker_utc"] = dt.datetime.now(dt.UTC).isoformat()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf-8") as f:
        f.write(json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"receipt": str(destination), "at_utc": snapshot["at_utc"], "evaluation": verdict,
                      "workers": {w: {"top_rows": r["raw"]["top_rows"], "loop_p99_max_ms": r["raw"]["loop_p99_max_ms"],
                                      "unflagged_over20": r["raw"]["unflagged_over20"], "flagged_over50": r["raw"]["flagged_over50"]}
                                  for w, r in snapshot["workers"].items()}}, sort_keys=True))
    return 0 if verdict["current_and_requested_interval_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
