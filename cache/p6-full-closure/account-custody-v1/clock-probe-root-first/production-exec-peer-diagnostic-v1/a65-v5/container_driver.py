"""One production-shaped synthetic exec peer; diagnostic only, ROOT alone runs."""
from pathlib import Path
import ctypes,errno,hashlib,json,os,re,select,signal,socket,stat,struct,sys,time
assert sys.dont_write_bytecode is True
sys.path.insert(0,'/work')
PINS = {'deploy/router/brain_clock_probe.py': '25e0bbd1070fd2979fe12eeac5190eb730c35ce59f3c8e78e3f37a5c2fc2dd8d', 'deploy/router/brain_startup_coordinator.py': '1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f', 'deploy/router/brain_account_homes.py': '55fcccbc4c4ee6122328d29d0d5586543663525d89654feab32946c8599e9c08', 'deploy/router/brain_root_policy.py': '01b2f1d8477308d577ef76c02c1bff2b5d248c8569b5bafc7d93464bf8c2b0ef', 'deploy/router/supervisor.py': '6c020c566b8fa86180d57890946a192f63883936999f05e5b8c37058e9191688', 'deploy/router/supervisor_image.py': '056fd946d7cca08e16747c5e7178e8964c3dd6a5de52539a9dd5997f276262ae', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'scripts/linux-runner.Dockerfile': '23fd6428b283d635ec0d2557a2231a0419b03d392de72be14613f2bec2161edf'}
CLOSED_SOURCES = {'/work/deploy/router/brain_clock_probe.py': {'functions': ['<module>', '__init__', '__post_init__', '_alive', '_boot_id', '_clock_data', '_clock_domain', '_clock_feature_domain', '_clock_features', '_clock_identity', '_clock_mounts', '_clock_native', '_clock_proc_fd', '_clock_status', '_credentials', '_directory_identity', '_file_identity', '_guard_bytes', '_load_guard', '_mono', '_require', '_root', '_start_ticks', 'close', 'measure', 'observe_peer', 'snapshot'], 'lines': 394}, '/work/deploy/router/brain_startup_coordinator.py': {'functions': ['<module>', '__call__', '_boot_id', '_bounds', '_canonical', '_check_parents', '_clock_context', '_clock_data', '_clock_data_fd', '_clock_domain', '_clock_feature_domain', '_clock_features', '_clock_identity', '_clock_link', '_clock_link_fd', '_clock_mount_row', '_clock_mounts', '_clock_native', '_clock_ns_value', '_clock_offsets', '_clock_open_feature', '_clock_path', '_clock_proc_fd', '_clock_read_fd', '_clock_status', '_clock_under', '_dir_identity', '_directory', '_file', '_file_identity', '_identity', '_image', '_installed_due', '_installed_inputs', '_mono', '_object', '_observation', '_operation_context', '_operation_main', '_operational_row_failure', '_pairs', '_parent', '_projection_absent', '_projection_bytes', '_projection_rows', '_projection_structure', '_publication_directory', '_publication_parent', '_publish', '_read', '_read_entry', '_release_record', '_remove_temp', '_rename_new', '_replace_entry', '_root', '_row_structure', '_same_inputs', '_time_namespace', '_withdraw_expected', '_withdraw_installed_projection', '_withdraw_removed', '_write_all', 'coordinate', 'coordinate_installed', 'from_paths', 'fs_type', 'installed_providers', 'open_at', 'read_installed_projection', 'shared_mount', 'verify_installed_projection_absence'], 'lines': 1536}, '/usr/local/lib/trader-vps/brain_startup_coordinator.py': {'functions': ['<module>', '__call__', '_boot_id', '_bounds', '_canonical', '_check_parents', '_clock_context', '_clock_data', '_clock_data_fd', '_clock_domain', '_clock_feature_domain', '_clock_features', '_clock_identity', '_clock_link', '_clock_link_fd', '_clock_mount_row', '_clock_mounts', '_clock_native', '_clock_ns_value', '_clock_offsets', '_clock_open_feature', '_clock_path', '_clock_proc_fd', '_clock_read_fd', '_clock_status', '_clock_under', '_dir_identity', '_directory', '_file', '_file_identity', '_identity', '_image', '_installed_due', '_installed_inputs', '_mono', '_object', '_observation', '_operation_context', '_operation_main', '_operational_row_failure', '_pairs', '_parent', '_projection_absent', '_projection_bytes', '_projection_rows', '_projection_structure', '_publication_directory', '_publication_parent', '_publish', '_read', '_read_entry', '_release_record', '_remove_temp', '_rename_new', '_replace_entry', '_root', '_row_structure', '_same_inputs', '_time_namespace', '_withdraw_expected', '_withdraw_installed_projection', '_withdraw_removed', '_write_all', 'coordinate', 'coordinate_installed', 'from_paths', 'fs_type', 'installed_providers', 'open_at', 'read_installed_projection', 'shared_mount', 'verify_installed_projection_absence'], 'lines': 1536}, '/work/deploy/router/supervisor.py': {'functions': ['<module>', '__init__', '__post_init__', '__repr__', '_abort', '_brain_attestd_shape', '_brain_helper_shape', '_brain_listener_shape', '_brain_role_shape', '_brain_runner_shape', '_brain_ssh_shape', '_child_exec', '_close_child_channels', '_close_log', '_control_request', '_descendants', '_drain', '_exited', '_feed_log', '_fork_exec', '_generation', '_helper_allows', '_helper_consumers', '_helper_deadline', '_helper_endpoint', '_helper_file_identity', '_helper_live', '_helper_match', '_helper_tick', '_installation_begin', '_installation_cancel', '_installation_capture', '_installation_check', '_installation_drain', '_installation_due', '_installation_finish', '_installation_invalidate', '_installation_poll', '_installation_retry', '_installation_tick', '_invalidate_helper', '_json_object', '_object', '_on_signal', '_owned_pidfd', '_reap', '_require_directory_custody', '_require_helper_generation', '_require_installation', '_rotate', '_signal_descendants', '_signal_group', '_start_tick', '_state_owner', '_stop_tick', '_terminate', '_watchdog', 'accept', 'byte_patterns', 'check', 'clean', 'close', 'command', 'core_service', 'emit', 'environment', 'exited', 'harden_root', 'heartbeat_fresh', 'listen', 'mask_chunk', 'mono_ns', 'patterns', 'peer_allowed', 'pipe', 'poll', 'read', 'ready', 'request_restart', 'serve', 'start', 'status', 'stop', 'take_fifo', 'take_root_key', 'target', 'tick', 'wall_ns', 'write'], 'lines': 2055}}
CHILD_CODE='"""Frozen metadata-only synthetic peer; no authority/credential/provider operation."""\nimport ctypes\nimport hashlib\nimport json\nimport os\nimport re\nimport resource\nimport socket\nimport stat\nimport struct\nimport sys\n\nCAP=4096\n\ndef identity(info):\n    return [info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,info.st_nlink]\n\ndef feature(directory,name,link):\n    flags=(os.O_PATH if link else os.O_RDONLY|os.O_NONBLOCK)|os.O_NOFOLLOW|os.O_CLOEXEC\n    try: fd=os.open(name,flags,dir_fd=directory)\n    except FileNotFoundError: return None\n    try:\n        before=identity(os.fstat(fd))\n        if link:\n            assert stat.S_ISLNK(os.fstat(fd).st_mode)\n            value=os.readlink(\'\',dir_fd=fd)\n            assert re.fullmatch(r\'time:\\[[1-9][0-9]{0,19}\\]\',value)\n        else:\n            assert stat.S_ISREG(os.fstat(fd).st_mode)\n            data=os.read(fd,513)\n            assert len(data)<=512 and not os.read(fd,1)\n            value=hashlib.sha256(data).hexdigest()\n        assert identity(os.fstat(fd))==before\n        return value\n    finally: os.close(fd)\n\ndef facts():\n    pid=os.getpid()\n    fields={x.split(\':\',1)[0]:x.split(\':\',1)[1].strip() for x in open(\'/proc/self/status\',encoding=\'ascii\').read().splitlines() if \':\' in x}\n    uid=[int(x) for x in fields[\'Uid\'].split()];gid=[int(x) for x in fields[\'Gid\'].split()]\n    caps={n:fields[n] for n in (\'CapEff\',\'CapPrm\',\'CapInh\',\'CapAmb\',\'CapBnd\')}\n    assert uid==gid==[1120]*4 and os.getresuid()==os.getresgid()==(1120,)*3\n    assert all(re.fullmatch(\'[0-9a-f]{16}\',v) and int(v,16)==0 for v in caps.values())\n    assert fields[\'NoNewPrivs\']==\'1\' and sorted(os.getgroups())==[1110]\n    libc=ctypes.CDLL(None,use_errno=True)\n    libc.prctl.argtypes=[ctypes.c_int,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong]\n    libc.prctl.restype=ctypes.c_int\n    dumpable=libc.prctl(3,0,0,0,0)  # GET only; no credential or dumpable setter.\n    assert dumpable in (0,1,2)\n    flags=os.O_PATH|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC\n    process=os.open(\'/proc/\'+str(pid),flags)\n    try:\n        ns=os.open(\'ns\',flags,dir_fd=process)\n        try:\n            anchors=[identity(os.fstat(process)),identity(os.fstat(ns))]\n            features=[feature(ns,\'time\',True),feature(ns,\'time_for_children\',True),feature(process,\'timens_offsets\',False)]\n            statfd=os.open(\'stat\',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=process)\n            try: raw=os.read(statfd,4097);assert len(raw)<=4096 and not os.read(statfd,1)\n            finally:os.close(statfd)\n            assert raw.startswith(str(pid).encode()+b\' (\')\n            ticks=int(raw.rsplit(b\') \',1)[1].split()[19]);assert ticks>0\n            assert anchors==[identity(os.fstat(process)),identity(os.fstat(ns))]\n            assert anchors==[identity(os.stat(\'/proc/\'+str(pid),follow_symlinks=False)),identity(os.stat(\'ns\',dir_fd=process,follow_symlinks=False))]\n            core=resource.getrlimit(resource.RLIMIT_CORE);assert core==(0,0)\n            return {\'pid\':pid,\'start_ticks\':ticks,\'uid4\':uid,\'gid4\':gid,\'caps\':caps,\'nnp\':int(fields[\'NoNewPrivs\']),\'seccomp\':int(fields[\'Seccomp\']),\'groups\':sorted(os.getgroups()),\'dumpable\':dumpable,\'anchors\':anchors,\'features\':features,\'core_limits\':list(core)}\n        finally:os.close(ns)\n    finally:os.close(process)\n\nassert len(sys.argv)==3 and re.fullmatch(\'@brain-clock-exec-peer-fixture-[1-9][0-9]*\',sys.argv[1])\nroot_pid=int(sys.argv[2]);assert root_pid>0\nwith socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as channel:\n    channel.settimeout(10)\n    channel.connect(\'\\0\'+sys.argv[1][1:])\n    server=struct.unpack(\'3i\',channel.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))\n    assert server==(root_pid,0,0)\n    value=facts();assert facts()==value\n    raw=json.dumps(value,sort_keys=True,separators=(\',\',\':\'),ensure_ascii=True).encode(\'ascii\')\n    assert len(raw)<=CAP\n    channel.sendall(struct.pack(\'!I\',len(raw))+raw)\n    assert channel.recv(1)==b\'x\'\n'
_seen=set()
def diagnostic(error,status='ROOT_EXEC_PEER_DIAGNOSTIC'):
    records=[];seen=set();current=error;budget=24
    allowed={'ClockProbeHeldError','_ClockDomainError','OSError','PermissionError','FileNotFoundError','ProcessLookupError','NotADirectoryError','IsADirectoryError','InterruptedError','BlockingIOError','ValueError','RuntimeError','TypeError','AttributeError','ImportError','OverflowError','AssertionError','KeyboardInterrupt','SystemExit','TimeoutError'}
    while current is not None and len(records)<8 and id(current) not in seen:
        seen.add(id(current));name=type(current).__name__;number=current.errno if isinstance(current,OSError) else None;frames=[];tb=current.__traceback__;count=0
        while tb is not None and count<64:
            count+=1;code=tb.tb_frame.f_code;row=CLOSED_SOURCES.get(code.co_filename)
            if row is not None and code.co_name in row['functions'] and 1<=tb.tb_lineno<=row['lines']:
                frames.append({'source':code.co_filename,'function':code.co_name,'line':tb.tb_lineno})
            tb=tb.tb_next
        frames=frames[-min(budget,8):] if budget else [];budget-=len(frames)
        records.append({'exception_class':name if name in allowed else 'UNLISTED_EXCEPTION','errno':number if type(number) is int else None,'frames':frames,'depth':len(records)})
        current=current.__context__
    payload={'status':status,'case':'exec-peer','contexts':records,'truncated':current is not None,'classification':'DIAGNOSTIC_DATA_ONLY','target_or_P0_acceptance':False}
    data=json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=True);assert len(data.encode('ascii'))<=8192
    print(data,flush=True);_seen.add(id(error))
def hook(_type,error,_tb):
    if id(error) not in _seen:diagnostic(error,'ROOT_EXEC_UNHANDLED')
sys.excepthook=hook
manifest_sha,head,archive=sys.argv[1:]
manifest_path=Path('/clock-exec-frozen-manifest.json');manifest_raw=manifest_path.read_bytes();assert hashlib.sha256(manifest_raw).hexdigest()==manifest_sha
manifest=json.loads(manifest_raw.decode('utf-8'));assert manifest['head']==head and manifest['archive_sha256']==archive and manifest['file_count']==2022
assert sys.version.split()[0]=='3.14.8' and os.uname().machine=='x86_64'
work=Path('/work')
def identity():
    assert manifest_path.read_bytes()==manifest_raw
    assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==pin for n,pin in manifest['files'].items())
    assert all(hashlib.sha256((Path('/src')/n).read_bytes()).hexdigest()==pin for n,pin in PINS.items())
def root_identity():
    fields={x.split(':',1)[0]:x.split(':',1)[1].strip() for x in Path('/proc/self/status').read_text(encoding='ascii').splitlines() if ':' in x}
    uid=[int(x) for x in fields['Uid'].split()];gid=[int(x) for x in fields['Gid'].split()]
    assert uid==gid==[0]*4 and os.getresuid()==os.getresgid()==(0,)*3
    assert fields['CapEff']==fields['CapBnd']=='00000000a80425fb'
    caps={n:fields[n] for n in ('CapEff','CapPrm','CapInh','CapAmb','CapBnd')};assert all(re.fullmatch('[0-9a-f]{16}',x) for x in caps.values())
    libc=ctypes.CDLL(None,use_errno=True);libc.prctl.argtypes=[ctypes.c_int,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong];libc.prctl.restype=ctypes.c_int
    dumpable=libc.prctl(3,0,0,0,0);assert dumpable in (0,1,2)
    release=os.uname().release;assert re.fullmatch('[A-Za-z0-9._+-]{1,128}',release)
    return {'pid':os.getpid(),'uid4':uid,'gid4':gid,'caps':caps,'nnp':int(fields['NoNewPrivs']),'seccomp':int(fields['Seccomp']),'dumpable':dumpable,'kernel_release':release}
def children():return tuple(int(x) for x in Path(f'/proc/self/task/{os.getpid()}/children').read_text(encoding='ascii').split())
def no_waitable():
    try:os.waitpid(-1,os.WNOHANG)
    except ChildProcessError:return
    raise AssertionError('OWNED_CHILD_REMAINED')
def fd_identity():
    result={};vanished=[]
    for name in os.listdir('/proc/self/fd'):
        assert name.isdecimal();fd=int(name)
        try:i=os.fstat(fd)
        except OSError as e:assert e.errno==errno.EBADF;vanished.append(fd)
        else:result[name]=[i.st_dev,i.st_ino,i.st_mode,i.st_uid,i.st_gid,i.st_nlink,i.st_rdev]
    assert len(vanished)<=1
    return result
def unix_entries():return tuple(x for x in Path('/proc/net/unix').read_text(encoding='ascii').splitlines() if '@brain-clock-exec-peer-fixture-' in x)
def entry(i):return [i.st_dev,i.st_ino,i.st_mode,i.st_uid,i.st_gid,i.st_nlink,i.st_size,i.st_mtime_ns,i.st_ctime_ns]
def protect_guard():
    target=Path('/usr/local/lib/trader-vps/brain_startup_coordinator.py')
    for p in reversed(target.parent.parents):
        i=p.lstat();assert stat.S_ISDIR(i.st_mode) and (i.st_uid,i.st_gid)==(0,0) and stat.S_IMODE(i.st_mode) in {0o711,0o755}
    if not os.path.lexists(target.parent):target.parent.mkdir(mode=0o755)
    i=target.parent.lstat();assert stat.S_ISDIR(i.st_mode) and (i.st_uid,i.st_gid)==(0,0) and stat.S_IMODE(i.st_mode) in {0o711,0o755}
    if not os.path.lexists(target):
        data=(work/'deploy/router/brain_startup_coordinator.py').read_bytes();fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o644)
        try:
            os.fchown(fd,0,0);os.fchmod(fd,0o644);view=memoryview(data)
            while view:n=os.write(fd,view);assert n>0;view=view[n:]
            os.fsync(fd)
        finally:os.close(fd)
        fd=os.open(target.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:os.fsync(fd)
        finally:os.close(fd)
    return target
def protected_identity():
    for p in (target.parent,*target.parent.parents):
        i=p.lstat();assert stat.S_ISDIR(i.st_mode) and (i.st_uid,i.st_gid)==(0,0) and stat.S_IMODE(i.st_mode) in {0o711,0o755}
    before=target.lstat();assert stat.S_ISREG(before.st_mode) and (before.st_uid,before.st_gid)==(0,0) and before.st_nlink==1 and stat.S_IMODE(before.st_mode)==0o644
    fd=os.open(target,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        assert entry(os.fstat(fd))==entry(before)
        with os.fdopen(fd,'rb',closefd=False) as stream:data=stream.read(1048577)
        assert len(data)==before.st_size and hashlib.sha256(data).hexdigest()==PINS['deploy/router/brain_startup_coordinator.py']
        assert entry(os.fstat(fd))==entry(before)==entry(target.lstat())
    finally:os.close(fd)
    other=(work/'deploy/router/brain_startup_coordinator.py').lstat();assert (other.st_dev,other.st_ino)!=(before.st_dev,before.st_ino)
    return entry(before)
def receive(connection,count):
    data=bytearray()
    while len(data)<count:
        part=connection.recv(count-len(data));assert part;data.extend(part)
    return bytes(data)
def pairs(items):
    result={}
    for name,value in items:assert name not in result;result[name]=value
    return result
identity();root_before=root_identity();target=protect_guard();protected_before=protected_identity()
from deploy.router import brain_clock_probe as probe
from deploy.router import supervisor as kernel
assert Path(probe.__file__).resolve()==work/'deploy/router/brain_clock_probe.py' and Path(kernel.__file__).resolve()==work/'deploy/router/supervisor.py'
assert hashlib.sha256(CHILD_CODE.encode('utf-8')).hexdigest()=='411f12523a254695e8221840e76c70e870ec80f5d1cff2778028de920126e174'
assert not children() and not unix_entries();no_waitable();fd_before=fd_identity()
print(json.dumps({'status':'ROOT_EXEC_PRECONDITIONS','root':root_before,'head':head,'archive':archive,'pins':PINS,'source_readonly':bool(os.statvfs('/src').f_flag&os.ST_RDONLY),'protected_identity':protected_before,'synthetic_peer':True,'provider_calls':0,'phase_ready':False}),flush=True)
assert os.statvfs('/src').f_flag&os.ST_RDONLY
pid=None;pidfd=None;connection=None;listener=None;null=None;wait_status=None;outcome='NOT_OBSERVED';metadata=None;failed=False;child_clean=False
try:
    address='@brain-clock-exec-peer-fixture-'+str(os.getpid())
    listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);listener.settimeout(10);listener.bind('\0'+address[1:]);listener.listen(1)
    argv=(sys.executable,'-I','-B','-c',CHILD_CODE,address,str(os.getpid()))
    spec=kernel.ServiceSpec('attestd',argv,Path('/'),(1110,),nproc=128)
    command=spec.command()
    expected=('/usr/bin/setpriv','--reuid=1120','--regid=1120','--groups=1110','--no-new-privs','--bounding-set=-all','--inh-caps=-all','--ambient-caps=-all','--','/usr/bin/prlimit','--core=0','--nproc=128','--',*argv)
    assert command==expected
    print(json.dumps({'status':'ROOT_EXEC_COMMAND','service':'attestd','command_prefix':list(command[:13]),'interpreter':sys.executable,'program_sha256':'411f12523a254695e8221840e76c70e870ec80f5d1cff2778028de920126e174','synthetic_metadata_program':True,'no_environment_output':True}),flush=True)
    null=os.open('/dev/null',os.O_RDWR|os.O_CLOEXEC)
    pid=os.fork()
    if pid==0:
        kernel._child_exec(command,spec.cwd,spec.environment(),(-1,null,null))
        os._exit(70)
    pidfd=os.pidfd_open(pid,0)
    connection,_=listener.accept();connection.settimeout(10)
    peer=struct.unpack('3i',connection.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12));assert peer==(pid,1120,1120)
    size=struct.unpack('!I',receive(connection,4))[0];assert 0<size<=4096
    data=receive(connection,size);metadata=json.loads(data.decode('ascii'),object_pairs_hook=pairs)
    assert json.dumps(metadata,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')==data
    assert set(metadata)=={'pid','start_ticks','uid4','gid4','caps','nnp','seccomp','groups','dumpable','anchors','features','core_limits'}
    assert type(metadata['pid']) is int and metadata['pid']==pid and metadata['uid4']==metadata['gid4']==[1120]*4
    assert type(metadata['start_ticks']) is int and 0<metadata['start_ticks']<=2**63-1 and type(metadata['nnp']) is int and metadata['nnp']==1 and metadata['groups']==[1110] and metadata['core_limits']==[0,0] and all(type(x) is int for x in metadata['core_limits'])
    assert set(metadata['caps'])=={'CapEff','CapPrm','CapInh','CapAmb','CapBnd'} and all(v=='0000000000000000' for v in metadata['caps'].values())
    assert type(metadata['dumpable']) is int and metadata['dumpable'] in (0,1,2) and type(metadata['seccomp']) is int and 0<=metadata['seccomp']<=2
    assert type(metadata['anchors']) is list and len(metadata['anchors'])==2 and all(type(a) is list and len(a)==6 and all(type(v) is int and v>=0 for v in a) for a in metadata['anchors'])
    assert type(metadata['features']) is list and len(metadata['features'])==3 and all(v is None or (type(v) is str and re.fullmatch(r'time:\[[1-9][0-9]{0,19}\]' if i<2 else '[0-9a-f]{64}',v)) for i,v in enumerate(metadata['features']))
    anchors=[Path('/proc/'+str(pid)).lstat(),Path('/proc/'+str(pid)+'/ns').lstat()]
    assert metadata['anchors']==[[i.st_dev,i.st_ino,i.st_mode,i.st_uid,i.st_gid,i.st_nlink] for i in anchors]
    poll=select.poll();poll.register(pidfd,select.POLLIN|select.POLLHUP|select.POLLERR|select.POLLNVAL);assert not poll.poll(0)
    print(json.dumps({'status':'ROOT_EXEC_PEER_FACTS','peer':list(peer),'peer_pidfd':pidfd,'metadata':metadata,'classification':'ACTUAL_SYNTHETIC_EXEC_PEER_DATA_NOT_PRODUCTION_AUTHORITY'}),flush=True)
    try:
        observed=probe.ClockProbe().observe_peer(*peer)  # ONE unchanged actual peer observation, no standalone measure replay.
        assert observed.peer_pid==pid and observed.peer_uid==1120 and observed.peer_start_ticks==metadata['start_ticks']
        assert (observed.peer_proc_dev,observed.peer_proc_ino)==tuple(metadata['anchors'][0][:2]) and (observed.peer_ns_dev,observed.peer_ns_ino)==tuple(metadata['anchors'][1][:2])
        outcome='RETURNED_DATA_ONLY'
        print(json.dumps({'status':'ROOT_EXEC_OBSERVATION_RETURNED','peer_pid':observed.peer_pid,'peer_start_ticks':observed.peer_start_ticks,'domain':observed.time_namespace,'target_or_P0_acceptance':False}),flush=True)
    except BaseException as error:
        failed=True;outcome='HELD' if type(error) is probe.ClockProbeHeldError else 'UNEXPECTED_FAILURE';diagnostic(error);raise
finally:
    cleanup_error=None;complete=False;source_held=False
    try:
        if connection is not None:
            try:connection.sendall(b'x')
            except OSError:pass
            connection.close()
        if listener is not None:listener.close()
        if null is not None:os.close(null)
        if pid is not None and pid>0:
            deadline=time.monotonic()+10
            while True:
                done,status=os.waitpid(pid,os.WNOHANG)
                if done:wait_status=status;break
                if time.monotonic()>=deadline:
                    os.kill(pid,signal.SIGKILL);done,wait_status=os.waitpid(pid,0);assert done==pid;break
                time.sleep(0.01)
            child_clean=os.WIFEXITED(wait_status) and os.WEXITSTATUS(wait_status)==0
        if pidfd is not None:os.close(pidfd)
        no_waitable();identity();source_held=True;after_root=root_identity();after_fd=fd_identity();after_protected=protected_identity()
        complete=(not children() and not unix_entries() and child_clean and after_root==root_before and after_fd==fd_before and after_protected==protected_before)
    except BaseException as error:
        cleanup_error=type(error).__name__;diagnostic(error,'ROOT_EXEC_CLEANUP_DIAGNOSTIC')
    print(json.dumps({'status':'ROOT_EXEC_FINAL','case':'exec-peer','observations_requested':1,'outcome':outcome,'original_observation_error_reraised':failed,'peer_pid':pid,'peer_wait_status':wait_status,'child_normal_exit0':child_clean,'children_after':list(children()),'abstract_fixtures_after':list(unix_entries()),'root_before':root_before,'root_after':root_identity(),'fd_before':fd_before,'fd_after':fd_identity(),'protected_before':protected_before,'protected_after':protected_identity(),'source_identity_held':source_held,'cleanup_complete':complete,'cleanup_error_class':cleanup_error,'qualified':False,'phase_ready':False,'provider_calls':0,'target_or_P0_acceptance':False}),flush=True)
    if not failed and not complete:raise RuntimeError('ROOT_EXEC_CLEANUP_UNCONFIRMED')
# A completed diagnostic always remains non-acceptance, including a returned stamp.
raise SystemExit(1)
