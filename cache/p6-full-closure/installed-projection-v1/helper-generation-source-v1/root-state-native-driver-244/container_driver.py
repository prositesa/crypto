
from pathlib import Path
import errno,hashlib,json,os,runpy,stat,sys
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')
def closed_hook(_kind,error,_tb):
    name=type(error).__name__
    allowed={'AssertionError','RuntimeError','OSError','PermissionError','FileNotFoundError','ValueError','TypeError','KeyError','ImportError','AttributeError','KeyboardInterrupt'}
    print(json.dumps({'status':'ROOT_STATE_DRIVER_EXCEPTION','exception_class':name if name in allowed else 'UNLISTED_EXCEPTION','provider_calls':0,'phase_ready':False}),flush=True)
sys.excepthook=closed_hook
expected_manifest,expected_head,expected_archive=sys.argv[1:]
manifest_path=Path('/root-state-frozen-manifest.json')
manifest_raw=manifest_path.read_bytes()
assert hashlib.sha256(manifest_raw).hexdigest()==expected_manifest
manifest=json.loads(manifest_raw.decode('utf-8'))
assert manifest['head']==expected_head and manifest['archive_sha256']==expected_archive and manifest['file_count']==2018
assert sys.version.split()[0]=='3.14.8' and os.uname().machine=='x86_64'
work=Path('/work')
PINS={'deploy/router/supervisor.py': '9e17fd5e932b574fad5d7f9736bdc7f832dbc142781f25e2a0772f462fa4d248', 'deploy/router/supervisor_image.py': '93155c8ea66e51b9b1bcbfba075569d86f6d95e3655b22cc89828b219e54fdc7', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'tests/unit/deploy/test_brain_helper_barrier.py': '33863808fb9ac0b019ece31fbe9c2045f7e950899a93ebcfc7d85affe40e62e8', 'tests/unit/deploy/test_supervisor.py': 'aec6dd2055a359477ee237e2bdecd9c99869d9d829923f3c3856a46b86149bf6'}
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def identity():
    changed=[name for name,pin in manifest['files'].items() if digest(work/name)!=pin]
    assert not changed
    assert hashlib.sha256(manifest_path.read_bytes()).hexdigest()==expected_manifest
    for name,pin in PINS.items():assert digest(work/name)==pin and digest(Path('/src')/name)==pin
def root_identity():
    fields={line.split(':',1)[0]:line.split(':',1)[1].strip() for line in Path('/proc/self/status').read_text(encoding='ascii').splitlines() if ':' in line}
    assert os.getresuid()==(0,0,0) and os.getresgid()==(0,0,0)
    assert fields.get('CapEff')==fields.get('CapBnd')=='00000000a80425fb'
    return {'pid':os.getpid(),'uid':list(os.getresuid()),'gid':list(os.getresgid()),'cap_eff':fields['CapEff'],'cap_bnd':fields['CapBnd']}
def children():
    raw=Path(f'/proc/self/task/{os.getpid()}/children').read_text(encoding='ascii')
    return tuple(int(value) for value in raw.split())
def no_owned_waitable_children():
    try:observed=os.waitpid(-1,os.WNOHANG)
    except ChildProcessError:return
    raise AssertionError('owned waitable child remains')
def descriptor_identity():
    result={}
    vanished=[]
    for name in os.listdir('/proc/self/fd'):
        assert name.isascii() and name.isdecimal()
        fd=int(name)
        try:info=os.fstat(fd)
        except OSError as error:
            assert error.errno==errno.EBADF
            vanished.append(fd)
        else:result[str(fd)]=[info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,info.st_nlink,info.st_rdev]
    assert len(vanished)<=1  # the closed directory stream used by listdir itself
    return result
def protected_identity():
    # The input is a real read-only /src mount. /work is the original gate's
    # disposable snapshot, never represented as product installation custody.
    assert os.statvfs('/src').f_flag & os.ST_RDONLY
    result={}
    for top in (Path('/src'),work):
        for name,pin in PINS.items():
            path=top/name
            assert path.resolve(strict=True)==path
            before=path.lstat()
            assert stat.S_ISREG(before.st_mode) and before.st_nlink==1 and 0<before.st_size<=1024*1024
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
            try:
                held=os.fstat(fd)
                key=lambda info:[info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns]
                assert key(held)==key(before)
                chunks=[]
                remaining=before.st_size
                while remaining:
                    part=os.read(fd,min(8192,remaining))
                    assert part
                    chunks.append(part)
                    remaining-=len(part)
                assert not os.read(fd,1)
                assert hashlib.sha256(b''.join(chunks)).hexdigest()==pin
                assert key(os.fstat(fd))==key(before)==key(path.lstat())
                result[str(path)]=key(before)
            finally:os.close(fd)
    return result
identity()
root_before=root_identity()
protected_before=protected_identity()
assert children()==()
no_owned_waitable_children()
fixture=Path(f"/run/brain-state-barrier-fixture-{os.getpid()}")
assert not os.path.lexists(fixture)
fd_before=descriptor_identity()
print(json.dumps({'status':'ROOT_STATE_PRECONDITIONS','root':root_before,'python':sys.version.split()[0],'machine':os.uname().machine,'source_head':expected_head,'source_archive':expected_archive,'test_sha256':PINS['tests/unit/deploy/test_brain_helper_barrier.py'],'kernel_sha256':PINS['deploy/router/supervisor.py'],'source_readonly':bool(os.statvfs('/src').f_flag & os.ST_RDONLY),'protected_source_identity':protected_before,'fixture_path':str(fixture),'fixture_preexisting':False,'provider_calls':0}),flush=True)
authored_returned=False
had_failure=False
module='tests.unit.deploy.test_brain_helper_barrier'
try:
    try:
        namespace=runpy.run_module(module,run_name='p6_frozen_root_state_control')
        control=namespace['_native_root_state_control']
        assert callable(control) and control.__code__.co_filename=='/work/tests/unit/deploy/test_brain_helper_barrier.py'
        assert Path(namespace['sup'].__file__).resolve()==work/'deploy/router/supervisor.py'
        assert Path(namespace['image'].__file__).resolve()==work/'deploy/router/supervisor_image.py'
        identity()
        control()  # exactly the original closed four-case function, not pytest
        authored_returned=True
    except BaseException:
        had_failure=True
        raise
finally:
    complete=False
    after_children=None
    fd_after=None
    root_after=None
    protected_after=None
    source_held=False
    fixture_absent=False
    try:
        after_children=children()
        no_owned_waitable_children()
        fixture_absent=not os.path.lexists(fixture)
        identity()
        source_held=True
        protected_after=protected_identity()
        root_after=root_identity()
        fd_after=descriptor_identity()
        complete=(after_children==() and fixture_absent and source_held and protected_after==protected_before and root_after==root_before and fd_after==fd_before)
    except BaseException as cleanup_error:
        closed_hook(type(cleanup_error),cleanup_error,None)
    print(json.dumps({'status':'ROOT_STATE_DRIVER_FINAL','authored_returned':authored_returned,'original_failure_reraised':had_failure,'controls_requested':4,'root_before':root_before,'root_after':root_after,'children_before':[],'children_after':None if after_children is None else list(after_children),'actual_child_wait_complete':complete,'fd_before':fd_before,'fd_after':fd_after,'fd_identity_held':fd_before==fd_after,'source_identity_held':source_held,'protected_source_identity_before':protected_before,'protected_source_identity_after':protected_after,'protected_source_identity_held':protected_after==protected_before,'fixture_removed':fixture_absent,'native_cleanup_complete':complete,'service_children_acceptance':False,'provider_calls':0,'phase_ready':False,'target_or_P0_acceptance':False}),flush=True)
    if not had_failure and not complete:raise RuntimeError('ROOT_STATE_CLEANUP_UNCONFIRMED')
