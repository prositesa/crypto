from pathlib import Path
import os,sys,subprocess,json,hashlib,time,importlib.util,signal,stat,io
ROOT=Path('/data/releases/native-core-check')
PY=ROOT/'venv/bin/python'
ENV={'PATH':'/usr/local/bin:/usr/bin:/bin','LANG':'C.UTF-8','TZ':'UTC','PYTHONUTF8':'1'}
def command(argv):
    result=subprocess.run(argv,env=ENV,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=240,check=False)
    if result.returncode:
        print(json.dumps({'stage':'COMMAND_REFUSED','argv_kind':argv[0].rsplit('/',1)[-1],'exit':result.returncode,'diagnostic':result.stdout.decode('utf-8',errors='replace')[-4000:]}),flush=True)
        raise RuntimeError('CLOSED_COMMAND_FAILURE')
    return result.stdout
# The actual IMAGE module verifies its frozen supervisor source before providing the launcher.
spec=importlib.util.spec_from_file_location('image_native_check','/usr/local/lib/trader-vps/supervisor_image.py');image=importlib.util.module_from_spec(spec);sys.modules[spec.name]=image;spec.loader.exec_module(image)
k=image.load_kernel();k.harden_root()
for p,uid,gid,mode in [(Path('/run/native-core-check'),0,0,0o700),(Path('/data/native-core-control-e9de9c719ad6'),0,0,0o700)]:
    p.mkdir(mode=mode);os.chown(p,uid,gid);os.chmod(p,mode)
run=k.SafeDirectory(Path('/run/native-core-check'),0);logs=k.SafeDirectory(Path('/data/native-core-control-e9de9c719ad6'),0);state=k.SafeDirectory(Path('/data/state'),1001);heartbeat=k.SafeDirectory(Path('/run/trader-core'),1001)
keys=k.KeyPayload(bytearray())
output=io.StringIO()
core=k.ServiceSpec('core',(str(PY),'-I','-m','trader.sys.service','--bootstrap','/etc/trader/bootstrap.toml','--vault-key-fd','3'),ROOT,(1004,))
services=(k.ServiceSpec('sshd',('/usr/sbin/sshd','-D','-e'),Path('/')),core)
owner=k.Supervisor(services,clock=k.NativeClock(),keys=keys,run=run,logs=k.LogSink(logs,keys,output),state=state,heartbeat=heartbeat,build_utc_ns=0,watchdog_poll_s=30)
row=owner.services['core'];report={'v':1,'scope':'ACTUAL_CORE_PROFILE_KEY_MISSING_PREPARATION','phase_complete':False,'production_activation':False,'stub_core':False,'not_measured':['PID1_CORE_RELEASE_SELECTION','C5_WRONG_KEY','C6','C7','FULL_L9','CURRENT_B7_E4_INTEGRATION'],'inputs':{'candidate_version':'0.0.0.dev0','master':'ABSENT','primary':'ABSENT','provider_accounts':'NONE'}}
try:
    now=owner.clock.mono_ns();owner.start(row,now)
    assert row.child is not None
    pid=row.child.pid
    report['actual_spawn_pid']=pid
    report['launcher_environment_clean']=all('KEY' not in n and 'TOKEN' not in n and 'SECRET' not in n for n in core.environment())
    limit=time.monotonic()+75
    observed=None
    while time.monotonic()<limit:
        owner._drain(row,owner.clock.mono_ns())
        try:
            raw=heartbeat.read('core.alive',65536)
            if raw is not None:
                value=json.loads(raw)
                if type(value.get('ts_mono_ns')) is int and row.started <= value['ts_mono_ns'] <= owner.clock.mono_ns():
                    observed=value
                    break
        except (OSError,ValueError):pass
        ended,status=os.waitpid(pid,os.WNOHANG)
        if ended:
            owner._exited(row,owner.clock.mono_ns(),os.waitstatus_to_exitcode(status))
            report['core_exit_before_heartbeat']=os.waitstatus_to_exitcode(status)
            break
        time.sleep(0.25)
    if observed is not None:
        status={}
        for line in Path(f'/proc/{pid}/status').read_text().splitlines():
            key,sep,val=line.partition(':')
            if sep and key in {'Uid','Gid','Groups','NoNewPrivs','CapEff','CapBnd'}:status[key]=val.strip()
        report['core_profile']=status
        report['actual_heartbeat']=observed
        report['profile_qualified']=status.get('Uid','').split()==['1001']*4 and status.get('Gid','').split()==['1001']*4 and status.get('NoNewPrivs')=='1' and int(status.get('CapEff','1'),16)==0 and int(status.get('CapBnd','1'),16)==0
        report['target_start_ticks']=image._proc(pid)[2]
        report['namespaces']={n:os.readlink('/proc/self/ns/'+n) for n in ('user','pid')}
        ready=Path('/run/native-kernel-client-ready.json')
        ready.write_text(json.dumps(report,sort_keys=True),encoding='utf-8')
        os.chmod(ready,0o600)
        print(json.dumps({'stage':'REAL_CORE_READY_FOR_NATIVE_CLIENT','pid':pid}),flush=True)
        finish=Path('/run/native-kernel-client-finished')
        deadline=time.monotonic()+120
        while not finish.exists() and time.monotonic()<deadline:
            owner._drain(row,owner.clock.mono_ns())
            time.sleep(0.2)
        report['client_handshake_finished']=finish.exists()
        report['outcome']='CORE_PROFILE_OBSERVED_NATIVE_CLIENT_RESULT_SEPARATE'
    else:report['outcome']='UNQUALIFIED_CORE_STARTUP'
    owner._drain(row,owner.clock.mono_ns())
    safe=output.getvalue();report['sanitized_product_log']=safe[-16000:]
finally:
    # Same actual kernel owns and reaps only this controller's children.
    if any(r.child is not None for r in owner.services.values()):owner._abort()
    owner.close()
    for h in (run,logs,state,heartbeat):h.close()
print(json.dumps(report,sort_keys=True),flush=True)
