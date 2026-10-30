
from pathlib import Path
import errno,hashlib,json,os,runpy,stat,sys
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')

CLOSED_SOURCES=json.loads('{\n  "/usr/local/lib/trader-vps/brain_startup_coordinator.py": {\n    "functions": [\n      "<module>",\n      "__call__",\n      "_boot_id",\n      "_canonical",\n      "_check_parents",\n      "_clock_context",\n      "_clock_data",\n      "_clock_data_fd",\n      "_clock_domain",\n      "_clock_feature_domain",\n      "_clock_features",\n      "_clock_identity",\n      "_clock_link",\n      "_clock_link_fd",\n      "_clock_mount_row",\n      "_clock_mounts",\n      "_clock_native",\n      "_clock_ns_value",\n      "_clock_offsets",\n      "_clock_open_feature",\n      "_clock_path",\n      "_clock_proc_fd",\n      "_clock_read_fd",\n      "_clock_status",\n      "_clock_under",\n      "_dir_identity",\n      "_directory",\n      "_file",\n      "_file_identity",\n      "_identity",\n      "_image",\n      "_mono",\n      "_object",\n      "_observation",\n      "_pairs",\n      "_parent",\n      "_projection_structure",\n      "_publish",\n      "_read",\n      "_read_entry",\n      "_release_record",\n      "_remove_temp",\n      "_rename_new",\n      "_replace_entry",\n      "_root",\n      "_row_structure",\n      "_time_namespace",\n      "_write_all",\n      "coordinate",\n      "from_paths",\n      "fs_type",\n      "installed_providers",\n      "open_at",\n      "shared_mount"\n    ],\n    "lines": 1057\n  },\n  "/work/deploy/router/brain_clock_probe.py": {\n    "functions": [\n      "<module>",\n      "__init__",\n      "__post_init__",\n      "_alive",\n      "_boot_id",\n      "_clock_data",\n      "_clock_domain",\n      "_clock_feature_domain",\n      "_clock_features",\n      "_clock_identity",\n      "_clock_mounts",\n      "_clock_native",\n      "_clock_proc_fd",\n      "_clock_status",\n      "_credentials",\n      "_directory_identity",\n      "_file_identity",\n      "_guard_bytes",\n      "_load_guard",\n      "_mono",\n      "_require",\n      "_root",\n      "_start_ticks",\n      "close",\n      "measure",\n      "observe_peer",\n      "snapshot"\n    ],\n    "lines": 394\n  },\n  "/work/deploy/router/brain_startup_coordinator.py": {\n    "functions": [\n      "<module>",\n      "__call__",\n      "_boot_id",\n      "_canonical",\n      "_check_parents",\n      "_clock_context",\n      "_clock_data",\n      "_clock_data_fd",\n      "_clock_domain",\n      "_clock_feature_domain",\n      "_clock_features",\n      "_clock_identity",\n      "_clock_link",\n      "_clock_link_fd",\n      "_clock_mount_row",\n      "_clock_mounts",\n      "_clock_native",\n      "_clock_ns_value",\n      "_clock_offsets",\n      "_clock_open_feature",\n      "_clock_path",\n      "_clock_proc_fd",\n      "_clock_read_fd",\n      "_clock_status",\n      "_clock_under",\n      "_dir_identity",\n      "_directory",\n      "_file",\n      "_file_identity",\n      "_identity",\n      "_image",\n      "_mono",\n      "_object",\n      "_observation",\n      "_pairs",\n      "_parent",\n      "_projection_structure",\n      "_publish",\n      "_read",\n      "_read_entry",\n      "_release_record",\n      "_remove_temp",\n      "_rename_new",\n      "_replace_entry",\n      "_root",\n      "_row_structure",\n      "_time_namespace",\n      "_write_all",\n      "coordinate",\n      "from_paths",\n      "fs_type",\n      "installed_providers",\n      "open_at",\n      "shared_mount"\n    ],\n    "lines": 1057\n  },\n  "/work/tests/unit/deploy/test_brain_clock_probe.py": {\n    "functions": [\n      "<module>",\n      "__init__",\n      "_boot_id",\n      "_clock_domain",\n      "_inspect_native_peer",\n      "_mono",\n      "_native",\n      "_native_child",\n      "_reap_owned",\n      "absent",\n      "close",\n      "data_seams",\n      "denied",\n      "snapshot",\n      "stat_data",\n      "test_dead_reused_or_malformed_stat_data_refuses",\n      "test_fixed_guard_digest_is_checked_before_any_module_exec",\n      "test_foreign_or_non_native_credentials_never_open_peer_view",\n      "test_foreign_peer_current_domain_is_refused_before_root_monotonic_read",\n      "test_global_and_distinct_child_domain_reuse_exact_guard_rules",\n      "test_native_absence_requires_actual_enoent_not_permission_or_unknown_syscall",\n      "test_observation_returns_exact_peer_directory_anchors_after_domain_equality",\n      "test_post_stamp_mutation_is_refused_and_owned_view_closed",\n      "test_proc_stat_data_uses_field22_after_the_whole_comm",\n      "test_status_data_requires_every_native_credential_and_exact_process"\n    ],\n    "lines": 338\n  }\n}\n')
CLOSED_CLASSES={'ClockProbeHeldError','_ClockDomainError','OSError','PermissionError','FileNotFoundError','ProcessLookupError','NotADirectoryError','IsADirectoryError','InterruptedError','BlockingIOError','ValueError','RuntimeError','TypeError','AttributeError','ImportError','OverflowError','AssertionError','KeyboardInterrupt','SystemExit'}
_emitted=set()
def closed_diagnostic(error,status='ROOT_CLOCK_PEER_DIAGNOSTIC'):
    records=[]
    seen=set()
    current=error
    frame_budget=24
    while current is not None and len(records)<8 and id(current) not in seen:
        seen.add(id(current))
        kind=type(current).__name__
        kind=kind if kind in CLOSED_CLASSES else 'UNLISTED_EXCEPTION'
        number=current.errno if isinstance(current,OSError) else None
        number=number if type(number) is int else None
        frames=[]
        tb=current.__traceback__
        examined=0
        while tb is not None and examined<64:
            examined+=1
            code=tb.tb_frame.f_code
            row=CLOSED_SOURCES.get(code.co_filename)
            if row is not None and code.co_name in row['functions'] and type(tb.tb_lineno) is int and 1<=tb.tb_lineno<=row['lines']:
                frames.append({'source':code.co_filename,'function':code.co_name,'line':tb.tb_lineno})
            tb=tb.tb_next
        frames=frames[-min(8,frame_budget):] if frame_budget else []
        frame_budget-=len(frames)
        records.append({'context_depth':len(records),'exception_class':kind,'errno':number,'frames':frames})
        current=current.__context__
    payload={'status':status,'case':'peer','classification':'OBSERVED_EXCEPTION_DATA_ONLY','contexts':records,'chain_truncated':current is not None,'target_or_P0_acceptance':False}
    encoded=json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=True)
    if len(encoded.encode('ascii'))>8192:
        for record in records:record['frames']=[]
        payload['frames_removed_for_bound']=True
        encoded=json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=True)
    assert len(encoded.encode('ascii'))<=8192
    print(encoded,flush=True)
    _emitted.add(id(error))
def closed_excepthook(_kind,error,_traceback):
    if id(error) not in _emitted:
        closed_diagnostic(error,'ROOT_CLOCK_DRIVER_UNHANDLED_DIAGNOSTIC')
sys.excepthook=closed_excepthook

expected_manifest,expected_head,expected_archive=sys.argv[1:]
manifest_path=Path('/clock-frozen-manifest.json')
manifest_raw=manifest_path.read_bytes()
assert hashlib.sha256(manifest_raw).hexdigest()==expected_manifest
manifest=json.loads(manifest_raw.decode('utf-8'))
assert manifest['head']==expected_head and manifest['archive_sha256']==expected_archive
assert os.getresuid()==(0,0,0) and os.getresgid()==(0,0,0)
assert sys.version.split()[0]=='3.14.8' and os.uname().machine=='x86_64'
work=Path('/work')
assert hashlib.sha256((work/'deploy/router/brain_account_homes.py').read_bytes()).hexdigest()=='55fcccbc4c4ee6122328d29d0d5586543663525d89654feab32946c8599e9c08'
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def identity():
    changed=[name for name,pin in manifest['files'].items() if digest(work/name)!=pin]
    assert not changed,changed
    assert hashlib.sha256(manifest_path.read_bytes()).hexdigest()==expected_manifest
def children():
    raw=Path(f'/proc/self/task/{os.getpid()}/children').read_text(encoding='ascii')
    return tuple(int(value) for value in raw.split())
def unix_fixture_entries():
    return tuple(line for line in Path('/proc/net/unix').read_text(encoding='ascii').splitlines()
                 if '@brain-clock-probe-fixture-' in line)
def no_owned_waitable_children():
    try:observed=os.waitpid(-1,os.WNOHANG)
    except ChildProcessError:return
    raise AssertionError(('owned child remained',observed))
def root_identity():
    fields={line.split(':',1)[0]:line.split(':',1)[1].strip() for line in Path('/proc/self/status').read_text(encoding='ascii').splitlines() if ':' in line}
    assert os.getresuid()==(0,0,0) and os.getresgid()==(0,0,0)
    assert fields.get('CapEff')==fields.get('CapBnd')=='00000000a80425fb'
    return {'pid':os.getpid(),'uid':list(os.getresuid()),'gid':list(os.getresgid()),'cap_eff':fields['CapEff'],'cap_bnd':fields['CapBnd']}
def descriptor_identity():
    values={}
    vanished=[]
    for name in os.listdir('/proc/self/fd'):
        assert name.isascii() and name.isdecimal()
        descriptor=int(name)
        try:info=os.fstat(descriptor)
        except OSError as error:
            # os.listdir closes its own proc directory stream before returning.
            # A live leaked FD remains fstat-able and cannot disappear here in
            # this single-threaded fixed driver. Permit only that one transient.
            assert error.errno==errno.EBADF
            vanished.append(descriptor)
        else:values[str(descriptor)]=[info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,info.st_nlink,info.st_rdev]
    assert len(vanished)<=1
    return values
root_before=root_identity()
identity()
target=Path('/usr/local/lib/trader-vps/brain_startup_coordinator.py')
source=work/'deploy/router/brain_startup_coordinator.py'
pin='2449c4a20aadbaf06b96606118129074c56cf5d073bd9a912e390a8330b77111'
assert digest(source)==pin
parent_created=[]
for path in reversed(target.parent.parents):
    info=path.lstat()
    assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(0,0)
    assert stat.S_IMODE(info.st_mode) in {0o711,0o755}
if not os.path.lexists(target.parent):
    target.parent.mkdir(mode=0o755)
    os.chown(target.parent,0,0,follow_symlinks=False)
    target.parent.chmod(0o755,follow_symlinks=False)
    parent_created.append(str(target.parent))
parent=target.parent.lstat()
assert stat.S_ISDIR(parent.st_mode) and (parent.st_uid,parent.st_gid)==(0,0)
assert stat.S_IMODE(parent.st_mode) in {0o711,0o755}
existing=os.path.lexists(target)
if existing:
    info=target.lstat()
    assert stat.S_ISREG(info.st_mode) and (info.st_uid,info.st_gid)==(0,0)
    assert stat.S_IMODE(info.st_mode)==0o644 and info.st_nlink==1 and digest(target)==pin
else:
    data=source.read_bytes()
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o644)
    try:
        os.fchown(fd,0,0)
        os.fchmod(fd,0o644)
        remaining=memoryview(data)
        while remaining:
            count=os.write(fd,remaining)
            assert count>0
            remaining=remaining[count:]
        os.fsync(fd)
    finally:os.close(fd)
    fd=os.open(target.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:os.fsync(fd)
    finally:os.close(fd)
def protected_identity():
    for path in (target.parent,*target.parent.parents):
        info=path.lstat()
        assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(0,0)
        assert stat.S_IMODE(info.st_mode) in {0o711,0o755}
    info=target.lstat()
    assert stat.S_ISREG(info.st_mode) and (info.st_uid,info.st_gid)==(0,0)
    assert stat.S_IMODE(info.st_mode)==0o644 and info.st_nlink==1 and digest(target)==pin
    assert target.resolve(strict=True)==target
    original=source.lstat()
    assert (info.st_dev,info.st_ino)!=(original.st_dev,original.st_ino)
    return [info.st_dev,info.st_ino,info.st_uid,info.st_gid,info.st_mode,info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns]
protected_before=protected_identity()
status={line.split(':',1)[0]:line.split(':',1)[1].strip()
        for line in Path('/proc/self/status').read_text(encoding='ascii').splitlines() if ':' in line}
print(json.dumps({'status':'ROOT_CLOCK_PRECONDITIONS','uid':list(os.getresuid()),'gid':list(os.getresgid()),
 'machine':os.uname().machine,'python':sys.version.split()[0],'pid':os.getpid(),'protected_path':str(target),
 'coordinator_sha256':pin,'protected_identity':protected_before,'preexisting_identical':existing,
 'new_parents':parent_created,'source_alias':False,'cap_eff':status.get('CapEff'),
 'cap_bnd':status.get('CapBnd'),'source_head':expected_head}),flush=True)
assert children()==() and unix_fixture_entries()==()
no_owned_waitable_children()

module='tests.unit.deploy.test_brain_clock_probe'
case='peer'
case_ok=False
had_failure=False
before_children=children()
before_unix=unix_fixture_entries()
assert before_children==() and before_unix==()
fd_before=descriptor_identity()
identity()
assert protected_identity()==protected_before
assert root_identity()==root_before
sys.argv=[module,'--root-native-clock','peer']
try:
    try:
        # The exact frozen authored peer case performs its own measure/fork/
        # SO_PEERCRED/observe/finally-reap. No test or syscall is replaced.
        runpy.run_module(module,run_name='__main__')
        case_ok=True
    except BaseException as error:
        had_failure=True
        closed_diagnostic(error)
        raise
finally:
    cleanup_ok=False
    after_children=None
    after_unix=None
    fd_after=None
    root_after=None
    identity_held=False
    protected_held=False
    try:
        after_children=children()
        after_unix=unix_fixture_entries()
        no_owned_waitable_children()
        identity()
        identity_held=True
        protected_held=protected_identity()==protected_before
        root_after=root_identity()
        fd_after=descriptor_identity()
        cleanup_ok=(after_children==before_children and after_unix==before_unix and protected_held and root_after==root_before and fd_after==fd_before)
    except BaseException as cleanup_error:
        closed_diagnostic(cleanup_error,'ROOT_CLOCK_CLEANUP_DIAGNOSTIC')
    print(json.dumps({'status':'ROOT_CLOCK_CASE_DRIVER','case':'peer','authored_case_returned':case_ok,'children_before':list(before_children),'children_after':None if after_children is None else list(after_children),'abstract_fixtures_before':list(before_unix),'abstract_fixtures_after':None if after_unix is None else list(after_unix),'actual_child_wait_complete':cleanup_ok,'protected_identity_held':protected_held,'source_identity_held':identity_held,'root_identity_before':root_before,'root_identity_after':root_after,'fd_identity_before':fd_before,'fd_identity_after':fd_after,'fd_identity_held':fd_after==fd_before}),flush=True)
    print(json.dumps({'status':'ROOT_CLOCK_DIAGNOSTIC_FINAL','cases_requested':1,'case':'peer','authored_case_returned':case_ok,'original_exception_reraised':had_failure,'cleanup_complete':cleanup_ok,'source_identity_held':identity_held,'protected_identity_held':protected_held,'root_identity_held':root_after==root_before,'fd_identity_held':fd_after==fd_before,'provider_calls':0,'target_or_P0_acceptance':False}),flush=True)
    if not had_failure and not cleanup_ok:
        raise RuntimeError('ROOT_CLOCK_DIAGNOSTIC_CLEANUP_UNCONFIRMED')
# A returned peer is retained as unexpected diagnostic evidence, never qualified.
