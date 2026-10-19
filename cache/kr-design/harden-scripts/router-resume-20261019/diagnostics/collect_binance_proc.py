"""Bounded read-only live Binance main-thread sampler. Root executes after benchmarks.

Usage: python -I -B collect_binance_proc.py LABEL
No source hook, ptrace, live lock acquisition, sysctl change or remote file write.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

HERE = Path(__file__).resolve().parent
ANCHOR = HERE.parent / 'split-work/runtime/after-binance16.json'
SOURCE_SHA = '87ed3190102123f274ac01da09b30b684f5547de73307fc0ddb9d8e6055e4d03'

REMOTE = r'''
import collections,datetime as dt,hashlib,json,os,pathlib,platform,re,sys,time
P=pathlib.Path
SOURCE_SHA='87ed3190102123f274ac01da09b30b684f5547de73307fc0ddb9d8e6055e4d03'
PERIOD_NS=20_000_000
DURATION_NS=30_000_000_000
def read(path,cap):
    try:
        with P(path).open('rb') as handle: raw=handle.read(cap+1)
        if len(raw)>cap:return {'available':False,'error':'bounded_read_exceeded'}
        return {'available':True,'text':raw.decode('ascii')}
    except (OSError,UnicodeError) as exc:
        return {'available':False,'error':type(exc).__name__,'errno':getattr(exc,'errno',None)}
def stat_fields(text):
    fields=text.rsplit(')',1)[1].split()
    return {'state':fields[0],'utime_ticks':int(fields[11]),'stime_ticks':int(fields[12]),
      'threads':int(fields[17]),'start_ticks':int(fields[19]),'processor':int(fields[36]),
      'blkio_ticks':int(fields[39]) if len(fields)>39 else None}
def sched_fields(text):
    values=[int(value) for value in text.split()]
    if len(values)!=3 or min(values)<0:raise ValueError('invalid schedstat')
    return dict(zip(('cpu_ns','runqueue_wait_ns','timeslices'),values))
def io_fields(text):
    expected={'rchar','wchar','syscr','syscw','read_bytes','write_bytes','cancelled_write_bytes'}
    result={}
    for line in text.splitlines():
        key,value=line.split(':',1)
        if key in expected:
            number=int(value)
            if number<0:raise ValueError('negative io counter')
            result[key]=number
    if set(result)!=expected:raise ValueError('missing io field')
    return result
def syscall_fields(text,machine):
    fields=text.split()
    if fields==['running']:return {'state':'running','number':None,'name':None,'fd':None}
    if not fields:raise ValueError('empty syscall')
    number=int(fields[0])
    name={82:'fsync',83:'fdatasync'}.get(number) if machine in {'aarch64','arm64'} else None
    # Never emit register values, pointers, memory, or arguments other than an fsync FD.
    fd=int(fields[1],0) if name is not None and len(fields)>1 else None
    if fd is not None and not 0<=fd<1048576:raise ValueError('invalid bounded fd')
    return {'state':'kernel' if number>=0 else 'not_in_syscall','number':number,'name':name,'fd':fd}
def parsed(path,cap,parser):
    value=read(path,cap)
    if not value['available']:return value
    try:return {'available':True,'value':parser(value['text'])}
    except (ValueError,IndexError,KeyError):return {'available':False,'error':'unrecognized_format'}
def next_deadline(deadline,now):
    missed=max(0,(now-deadline)//PERIOD_NS)
    return deadline+(missed+1)*PERIOD_NS,missed
def read_lags(path,start,end,cap,since):
    result={'start':start,'end':end,'rows':[],'complete':False,'partial_final_row':False,'errors':[]}
    if end<start or end-start>cap:
        result['errors'].append('range_exceeds_bound_or_truncated');return result
    with P(path).open('rb') as handle:
        handle.seek(start)
        if start:
            handle.seek(start-1)
            if handle.read(1)!=b'\n':handle.readline(end-start+1)
        while handle.tell()<end:
            begin=handle.tell(); raw=handle.readline(min(1024*1024,end-begin))
            if not raw:break
            if not raw.endswith(b'\n'):
                result['partial_final_row']=True;break
            if b'"lag"' not in raw:continue
            try:row=json.loads(raw)
            except (ValueError,UnicodeError):result['errors'].append('lag_json_invalid');continue
            if isinstance(row,dict) and row.get('lag')=='binance' and row.get('rt_ns',0)>=since:
                result['rows'].append({'byte_start':begin,'byte_end':handle.tell(),'row':row})
        result['last_offset']=handle.tell()
    result['complete']=result['last_offset']==end and not result['partial_final_row'] and not result['errors']
    return result
def source_hash():
    path=P('/data/recorder/xv_tops.py')
    if path.stat().st_size>524288:raise ValueError('source exceeds bound')
    return hashlib.sha256(path.read_bytes()).hexdigest()
def observe(pid,start_ticks,machine,raw_path):
    base=P('/proc')/str(pid); before=time.monotonic_ns(); wall=time.time_ns()
    first=parsed(base/'stat',16384,stat_fields)
    if not first['available'] or first['value']['start_ticks']!=start_ticks:
        return {'identity_ok':False,'stat':first,'mono_start_ns':before,'utc_start_ns':wall}
    sched=parsed(base/'schedstat',512,sched_fields)
    wait=parsed(base/'wchan',256,lambda text:text.strip() if re.fullmatch(r'[A-Za-z0-9_.]+',text.strip()) else None)
    io=parsed(base/'io',4096,io_fields)
    syscall=parsed(base/'syscall',1024,lambda text:syscall_fields(text,machine))
    if syscall['available'] and syscall['value']['name'] is not None:
        try:
            target=(base/'fd'/str(syscall['value']['fd'])).readlink()
            syscall['value']['fd_matches_raw_day']=target==raw_path
        except OSError as exc:
            syscall['value']['fd_matches_raw_day']=None
            syscall['value']['fd_lookup_error']=type(exc).__name__
    last=parsed(base/'stat',16384,stat_fields)
    return {'identity_ok':last['available'] and last['value']['start_ticks']==start_ticks,
      'mono_start_ns':before,'mono_end_ns':time.monotonic_ns(),'utc_start_ns':wall,'utc_end_ns':time.time_ns(),
      'stat':first,'stat_after':last,'schedstat':sched,'wchan':wait,'io':io,'syscall':syscall}
def audit(event,args):
    if event in {'socket.connect','socket.bind','socket.sendto','socket.getaddrinfo','fcntl.flock',
                 'os.mkdir','os.remove','os.rmdir','os.rename','os.chmod','os.chown','os.kill'}:
        raise AssertionError('read-only sampler refused mutation/network/lock')
    if event=='open' and args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
        raise AssertionError('read-only sampler refused file write')
def main(request):
    total_cpu_start=time.process_time_ns()
    pid,start_ticks,day=request['pid'],request['start_ticks'],request['day']
    if not isinstance(pid,int) or not 0<pid<2**31 or not isinstance(start_ticks,int) or start_ticks<=0:
        raise ValueError('invalid pinned identity')
    if not re.fullmatch(r'20\d\d-\d\d-\d\d',day):raise ValueError('invalid fixed day')
    sys.addaudithook(audit)
    lock=P('/data/tape/.xv-binance.lock')
    lock_before=read(lock,64)
    if not lock_before['available'] or lock_before['text'].strip()!=str(pid):raise ValueError('own lock PID changed')
    initial_hash=source_hash()
    if initial_hash!=SOURCE_SHA:raise ValueError('frozen87 source mismatch')
    machine=platform.machine()
    if machine not in {'aarch64','arm64'}:raise ValueError('native router architecture required')
    boot_before=read('/proc/sys/kernel/random/boot_id',128)
    raw=P('/data/tape/xv/binance')/(day+'.jsonl')
    initial_stat=raw.stat(); initial_end=initial_stat.st_size
    before_lags=read_lags(raw,max(0,initial_end-524288),initial_end,524288,request['since_ns'])
    configs={name:read(P('/proc/sys/kernel')/name,64) for name in ('sched_schedstats','task_delayacct')}
    samples=[]; missed_total=0; complete=True; stop_reason=None
    start=time.monotonic_ns(); wall_start=time.time_ns(); deadline=start; sampling_cpu_start=time.process_time_ns()
    while len(samples)<1500:
        now=time.monotonic_ns()
        if now>=start+DURATION_NS:break
        if now<deadline:time.sleep((deadline-now)/1e9)
        now=time.monotonic_ns()
        if now>=start+DURATION_NS:break
        scheduled=deadline; deadline,missed=next_deadline(deadline,now); missed_total+=missed
        sample=observe(pid,start_ticks,machine,raw)
        sample.update({'scheduled_mono_ns':scheduled,'late_ns':max(0,now-scheduled),'missed_slots':missed})
        samples.append(sample)
        if not sample['identity_ok']:
            complete=False;stop_reason='PID exited or start_ticks changed';break
    if complete:
        remaining=start+DURATION_NS-time.monotonic_ns()
        if remaining>0:time.sleep(remaining/1e9)
    sampling_cpu=time.process_time_ns()-sampling_cpu_start
    stopped=time.monotonic_ns(); wall_stop=time.time_ns()
    after_stat=raw.stat(); final_end=after_stat.st_size
    after_lags=read_lags(raw,max(0,initial_end-65536),final_end,8*1024*1024,request['since_ns'])
    lock_after=read(lock,64); final_hash=source_hash(); boot_after=read('/proc/sys/kernel/random/boot_id',128)
    identity_after=parsed(P('/proc')/str(pid)/'stat',16384,stat_fields)
    same_identity=identity_after['available'] and identity_after['value']['start_ticks']==start_ticks
    same_lock=lock_after['available'] and lock_after['text'].strip()==str(pid)
    same_inode=(initial_stat.st_ino,initial_stat.st_dev)==(after_stat.st_ino,after_stat.st_dev)
    complete=complete and same_identity and same_lock and same_inode and final_end>=initial_end and final_hash==SOURCE_SHA and boot_before==boot_after
    # A full duration may have fewer than1500 samples because missed cadence is retained.
    # No catch-up burst or hidden dropped sample is used to conceal sampler delays.
    if stopped-start<DURATION_NS and len(samples)<1500 and stop_reason is None:
        complete=False;stop_reason='sampler ended before bounded duration'
    waits=collections.Counter(); unavailable=collections.Counter(); fsync=[]; d_states=0
    sched_rows=[]
    for sample in samples:
        for key in ('schedstat','wchan','io','syscall'):
            value=sample.get(key,{'available':False,'error':'identity_lost'})
            if not value['available']:unavailable[key+':'+value.get('error','unknown')]+=1
        if sample.get('wchan',{}).get('available'):waits[str(sample['wchan']['value'])]+=1
        if sample.get('stat',{}).get('available') and sample['stat']['value']['state']=='D':d_states+=1
        call=sample.get('syscall',{})
        if call.get('available') and call['value']['name'] in {'fsync','fdatasync'}:
            fsync.append({'utc_start_ns':sample['utc_start_ns'],**call['value']})
        if sample.get('schedstat',{}).get('available'):sched_rows.append(sample['schedstat']['value'])
    sched_delta={}
    if len(sched_rows)>=2:
        sched_delta={key:sched_rows[-1][key]-sched_rows[0][key] for key in sched_rows[0]}
    result={'schema':1,'at_utc':dt.datetime.now(dt.UTC).isoformat(),'request':request,'pid':pid,'start_ticks':start_ticks,
      'source_sha256_before':initial_hash,'source_sha256_after':final_hash,'boot_before':boot_before,'boot_after':boot_after,
      'machine':machine,'complete':bool(complete),'stop_reason':stop_reason,'same_pid_after':same_identity,
      'same_lock_pid_after':same_lock,'same_raw_inode':same_inode,'kernel_configs':configs,
      'sampling':{'duration_s':(stopped-start)/1e9,'utc_start_ns':wall_start,'utc_end_ns':wall_stop,
        'period_ns':PERIOD_NS,'samples':len(samples),'missed_slots':missed_total,'cpu_s':sampling_cpu/1e9,
        'cpu_cores':sampling_cpu/max(1,stopped-start),'max_lateness_ms':max((r['late_ns'] for r in samples),default=0)/1e6,
        'max_read_span_ms':max((r.get('mono_end_ns',r['mono_start_ns'])-r['mono_start_ns'] for r in samples),default=0)/1e6},
      'observed':{'D_state_samples':d_states,'wchan_sample_counts':dict(waits),'fsync_syscall_samples':fsync,
        'optional_unavailable_counts':dict(unavailable),'schedstat_observed_delta':sched_delta},
      'lag_before':before_lags,'lag_after':after_lags,'raw_initial_end':initial_end,'raw_final_end':final_end,
      'samples':samples,'probe_total_cpu_s_before_serialization':(time.process_time_ns()-total_cpu_start)/1e9,
      'acceptance_evaluation':False,
      'scope':'Main-thread instantaneous samples only; no ptrace/source hook, kernel setting change or remote file writes. Zero/denied optional counters are unknown; write syscall/byte counters are not fsync counts. Samples cannot measure exact syscall duration or prove absence of short waits, executor I/O, transport work, or CPU contention. Lag ranges may end in a partial live row; their completeness is reported separately. No retained lag failure is waived.'}
    return result
if __name__=='__main__':print(json.dumps(main(json.loads(sys.argv[1])),sort_keys=True))
'''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label')
    args = parser.parse_args(argv)
    if not args.label.replace('-', '').isalnum() or len(args.label)>64:
        parser.error('short alphanumeric/hyphen label required')
    destination=HERE/(args.label+'.json')
    if destination.exists():parser.error('receipt already exists')
    anchor_raw=ANCHOR.read_bytes(); anchor=json.loads(anchor_raw)
    candidates=[row for row in anchor['processes'].values() if row['roles']==['binance']]
    if len(candidates)!=1:raise ValueError('anchor must identify exactly one Binance process')
    process=candidates[0]
    request={'pid':process['pid'],'start_ticks':process['start_ticks'],'since_ns':process['started_at_ns_approx'],
      'day':anchor['day'],'anchor_at_utc':anchor['at_utc']}
    command=shlex.join(['/data/recorder/venv/bin/python','-I','-B','-',json.dumps(request,separators=(',',':'))])
    argv=['ssh','-T','-i',str(Path.home()/'.ssh/trader_vps_ed25519'),'-o','BatchMode=yes','-o','ConnectTimeout=10',
      '-o','StrictHostKeyChecking=yes','--','trader@172.31.0.2',command]
    run=subprocess.run(argv,input=REMOTE.encode(),capture_output=True,timeout=60)
    result={'collector_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
      'anchor_sha256':hashlib.sha256(anchor_raw).hexdigest(),'ssh_exit':run.returncode,
      'remote':json.loads(run.stdout) if run.returncode==0 else None,
      'error_stderr':run.stderr.decode('utf-8','replace') if run.returncode else None}
    with destination.open('x',encoding='utf-8') as handle:json.dump(result,handle,indent=2,sort_keys=True);handle.write('\n')
    remote=result['remote']
    print(json.dumps({'receipt':str(destination),'ssh_exit':run.returncode,'complete':remote['complete'] if remote else False,
      'sampling':remote['sampling'] if remote else None,'observed':remote['observed'] if remote else None,
      'scope':'Read-only diagnostic; no acceptance/causality inference.'},sort_keys=True))
    return 0 if run.returncode==0 and remote['complete'] else 1


if __name__=='__main__':raise SystemExit(main())
