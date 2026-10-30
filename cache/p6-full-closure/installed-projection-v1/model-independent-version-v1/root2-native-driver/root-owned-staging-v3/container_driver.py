
from pathlib import Path
import errno,hashlib,json,os,runpy,shutil,stat,sys,tempfile
sys.dont_write_bytecode=True
def closed_hook(_kind,error,_tb):
    # Closed diagnostic only: never format exception values, arguments or locals.
    import ast
    known_classes={
        ('builtins',name):name for name in (
            'AssertionError','RuntimeError','OSError','PermissionError','FileNotFoundError',
            'ValueError','TypeError','KeyError','ImportError','ModuleNotFoundError',
            'AttributeError','KeyboardInterrupt','TimeoutError','ChildProcessError',
            'ProcessLookupError','BrokenPipeError','ConnectionResetError','EOFError')}
    known_classes.update({
        ('json.decoder','JSONDecodeError'):'JSONDecodeError',
        ('_pytest.outcomes','Failed'):'PytestFailed',
        ('_pytest.outcomes','Skipped'):'PytestSkipped',
        ('subprocess','CalledProcessError'):'CalledProcessError',
        ('subprocess','TimeoutExpired'):'TimeoutExpired',
        ('struct','error'):'StructError',
        ('tomllib','TOMLDecodeError'):'TOMLDecodeError',
        ('tomllib._parser','TOMLDecodeError'):'TOMLDecodeError',
        ('deploy.router.brain_startup','StartupHeldError'):'StartupHeldError',
        ('deploy.router.supervisor_image','ImageError'):'ImageError'})
    for name in ('HelperError','HeldError','NotSignedInError','AccountMetadataRefusedError',
                 'CleanupFailedError','WorkerShutdownError','RemoteRefusalError','RemoteFailureError'):
        known_classes[('deploy.router.brain_spawn_helper',name)]=name
    known_pins={
        'deploy/router/brain_root_policy.py':'da0082f91fa9873ccffb676cc85ea400b39d8dcf8423f4336b8249030c5bdf79',
        'deploy/router/brain_startup.py':'3149dec86f78ac836569c9a52939c62f48cfa3de7540a977163b6d59a0fa65d1',
        'deploy/router/supervisor_image.py':'340f8d1a7fccdda00352b17c3c8e8470bba07e1fd265b91990c70a227534a51c',
        'deploy/router/brain_spawn_helper.py':'8d14ef14c623aa941fb83135bb16ad5978c9d043be5a9905fb2435b0eae4ff8f',
        'deploy/router/supervisor.py':'788a29f54ee945d3e8327df116557dd1b169d9e47d2f1885bd999cd52ed6dd04',
        'scripts/linux_gate.py':'d51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67',
        'tests/unit/deploy/test_brain_version_startup.py':'c208531dd912758e9ee1f9e1a85aa7232dfbb0189bbd8dcb3bdf2ab453b3313a'}
    catalog={}
    def known_frame(frame,line):
        filename=frame.f_code.co_filename
        relative=None
        for candidate in known_pins:
            if filename in ('/work/'+candidate,'/src/'+candidate) or (globals().get('STAGE') is not None and filename==str(STAGE/candidate)):
                relative=candidate
                break
        if relative is None:return None
        if relative not in catalog:
            raw=(Path('/src')/relative).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=known_pins[relative]:return None
            tree=ast.parse(raw.decode('utf-8'))
            definitions=[(node.name,node.lineno,node.end_lineno) for node in ast.walk(tree)
                         if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))]
            catalog[relative]=(definitions,len(raw.splitlines()))
        definitions,total=catalog[relative]
        name=frame.f_code.co_name
        if name=='<module>' and 1<=line<=total:
            return {'file':relative,'function':'<module>','line':line,'source_sha256':known_pins[relative]}
        matches=[entry for entry in definitions if entry[0]==name and entry[1]<=line<=entry[2]]
        if not matches:return None
        match=min(matches,key=lambda entry:entry[2]-entry[1])
        return {'file':relative,'function':match[0],'line':line,'source_sha256':known_pins[relative]}
    queue=[error]
    seen={id(error):0}
    nodes=[]
    index=0
    while index<len(queue) and index<8:
        current=queue[index]
        cls=type(current)
        row={'index':index,'exception_class':known_classes.get((cls.__module__,cls.__name__),'UNLISTED_EXCEPTION'),
             'frames':[],'unknown_frames':0,'trace_truncated':False,
             'context_suppressed':current.__suppress_context__ is True}
        for label,linked in (('cause',current.__cause__),('context',current.__context__)):
            if linked is None:row[label]=None
            elif id(linked) in seen:row[label]=seen[id(linked)]
            elif len(queue)<8:
                seen[id(linked)]=len(queue)
                row[label]=len(queue)
                queue.append(linked)
            else:row[label]='CHAIN_LIMIT'
        trace=current.__traceback__
        count=0
        while trace is not None and count<32:
            try:metadata=known_frame(trace.tb_frame,trace.tb_lineno)
            except BaseException:metadata=None
            if metadata is None:row['unknown_frames']+=1
            else:row['frames'].append(metadata)
            trace=trace.tb_next
            count+=1
        row['trace_truncated']=trace is not None
        nodes.append(row)
        index+=1
    print(json.dumps({'status':'ROOT_VERSION_DRIVER_EXCEPTION_DIAGNOSTIC',
          'exception_chain':nodes,'chain_limit':8,'frame_limit_per_exception':32,
          'diagnostic_only':True,'qualified':False,'provider_calls':0,'phase_ready':False,
          'target_or_P0_acceptance':False}),flush=True)
sys.excepthook=closed_hook
expected_manifest,expected_head,expected_archive,expected_count=sys.argv[1:]
manifest_path=Path('/root-version-frozen-manifest.json')
manifest_raw=manifest_path.read_bytes()
assert hashlib.sha256(manifest_raw).hexdigest()==expected_manifest
manifest=json.loads(manifest_raw.decode('utf-8'))
assert manifest['head']==expected_head and manifest['archive_sha256']==expected_archive and manifest['file_count']==int(expected_count)
assert sys.version.split()[0]=='3.14.8' and os.uname().machine=='x86_64'
work=Path('/work')
PINS={'deploy/router/brain_root_policy.py': 'da0082f91fa9873ccffb676cc85ea400b39d8dcf8423f4336b8249030c5bdf79', 'deploy/router/brain_startup.py': '3149dec86f78ac836569c9a52939c62f48cfa3de7540a977163b6d59a0fa65d1', 'deploy/router/supervisor_image.py': '340f8d1a7fccdda00352b17c3c8e8470bba07e1fd265b91990c70a227534a51c', 'deploy/router/brain_spawn_helper.py': '8d14ef14c623aa941fb83135bb16ad5978c9d043be5a9905fb2435b0eae4ff8f', 'deploy/router/supervisor.py': '788a29f54ee945d3e8327df116557dd1b169d9e47d2f1885bd999cd52ed6dd04', 'src/trader_safebox/attestd/data/deciders.toml': '6a217613c8f3e212a9d10ab005da95a42b156436f14e6946bc025c35f1ff7cea', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'tests/unit/deploy/test_brain_version_startup.py': 'c208531dd912758e9ee1f9e1a85aa7232dfbb0189bbd8dcb3bdf2ab453b3313a'}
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
# Wrapper-owned private stage only; never chmod/chown the input, /work or image.
STAGE=None
STAGE_ID=None
STAGE_BEFORE=None
STAGE_MODULES_BEFORE=None
STAGE_READY=False
STAGE_WORK_BEFORE=None
CWD_BEFORE=os.getcwd()
SYSPATH_BEFORE=tuple(sys.path)
_STAGE_PREFIX='p6-root-version-stage-'
def _entry_identity(info):
    return [info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,
            info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns,info.st_rdev]
def _ancestry(path):
    return [{'path':str(parent),'identity':_entry_identity(parent.lstat())}
            for parent in (*reversed(path.parents),path)]
def _safe_root_directory(path):
    entry=path.lstat()
    assert stat.S_ISDIR(entry.st_mode) and entry.st_uid==entry.st_gid==0
    assert stat.S_IMODE(entry.st_mode) in (0o711,0o755)
    descriptor=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:assert _entry_identity(os.fstat(descriptor))==_entry_identity(entry)==_entry_identity(path.lstat())
    finally:os.close(descriptor)
    return entry
def _write_stage_file(relative):
    parts=relative.split('/')
    assert parts and all(part not in ('','.','..') and '\x00' not in part for part in parts)
    destination=STAGE
    for part in parts[:-1]:
        destination=destination/part
        try:destination.mkdir(mode=0o755)
        except FileExistsError:pass
        else:destination.chmod(0o755)
        _safe_root_directory(destination)
    source=Path('/src')/relative
    assert source.resolve(strict=True)==source
    before=source.lstat()
    assert stat.S_ISREG(before.st_mode) and before.st_nlink==1
    read_fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    write_fd=None
    try:
        assert _entry_identity(os.fstat(read_fd))==_entry_identity(before)
        write_fd=os.open(STAGE/relative,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o644)
        os.fchmod(write_fd,0o644)
        copied=hashlib.sha256()
        while True:
            chunk=os.read(read_fd,65536)
            if not chunk:break
            copied.update(chunk)
            view=memoryview(chunk)
            while view:
                count=os.write(write_fd,view)
                assert count>0
                view=view[count:]
        assert copied.hexdigest()==manifest['files'][relative]
        os.fsync(write_fd)
        info=os.fstat(write_fd)
        assert stat.S_ISREG(info.st_mode) and info.st_uid==info.st_gid==0
        assert stat.S_IMODE(info.st_mode)==0o644 and info.st_nlink==1 and info.st_size==before.st_size
        assert _entry_identity(os.fstat(read_fd))==_entry_identity(before)==_entry_identity(source.lstat())
    finally:
        os.close(read_fd)
        if write_fd is not None:os.close(write_fd)
def _stage_snapshot():
    assert STAGE is not None and STAGE.parent==Path('/run') and STAGE.name.startswith(_STAGE_PREFIX)
    assert (STAGE.lstat().st_dev,STAGE.lstat().st_ino)==STAGE_ID
    assert stat.S_IMODE(STAGE.lstat().st_mode)==0o755
    for parent in (*reversed(STAGE.parents),STAGE):_safe_root_directory(parent)
    actual_files=set()
    actual_directories={'.'}
    inventory={'.':_entry_identity(STAGE.lstat())}
    for path in sorted(STAGE.rglob('*')):
        relative=path.relative_to(STAGE).as_posix()
        info=path.lstat()
        assert info.st_uid==info.st_gid==0
        if stat.S_ISDIR(info.st_mode):
            assert stat.S_IMODE(info.st_mode)==0o755
            actual_directories.add(relative)
            inventory[relative]=_entry_identity(info)
        else:
            assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode)==0o644 and info.st_nlink==1
            assert relative in manifest['files'] and path.resolve(strict=True)==path
            descriptor=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
            try:
                assert _entry_identity(os.fstat(descriptor))==_entry_identity(info)
                digest=hashlib.sha256()
                while True:
                    chunk=os.read(descriptor,65536)
                    if not chunk:break
                    digest.update(chunk)
                assert digest.hexdigest()==manifest['files'][relative]
                assert _entry_identity(os.fstat(descriptor))==_entry_identity(info)==_entry_identity(path.lstat())
            finally:os.close(descriptor)
            actual_files.add(relative)
            inventory[relative]=_entry_identity(info)
    expected_directories={'.'}
    for relative in manifest['files']:
        expected_directories.update(parent.as_posix() for parent in Path(relative).parents if parent.as_posix()!='.')
    assert actual_files==set(manifest['files']) and len(actual_files)==2019
    assert actual_directories==expected_directories
    encoded=json.dumps(inventory,sort_keys=True,separators=(',',':')).encode('ascii')
    return {'files':len(actual_files),'directories':len(actual_directories),
            'inventory_sha256':hashlib.sha256(encoded).hexdigest(),'all_file_hashes_exact':True,
            'all_files_root0644_nlink1':True,'all_directories_root0755':True,
            'stage_identity':_entry_identity(STAGE.lstat())}
def _stage_modules():
    measured={}
    for module in tuple(sys.modules.values()):
        filename=getattr(module,'__file__',None)
        if type(filename) is not str:continue
        assert not filename.startswith(('/work/','/src/'))
        if filename.startswith(str(STAGE)+'/'):
            path=Path(filename)
            assert path.resolve(strict=True)==path
            relative=path.relative_to(STAGE).as_posix()
            assert relative in manifest['files'] and digest(path)==manifest['files'][relative]
            measured[relative]=manifest['files'][relative]
    encoded=json.dumps(measured,sort_keys=True,separators=(',',':')).encode('ascii')
    return {'count':len(measured),'module_source_sha256':hashlib.sha256(encoded).hexdigest()}

identity()
root_before=root_identity()
protected_before=protected_identity()
assert children()==()
no_owned_waitable_children()
def fixture_paths():return tuple(sorted(str(path) for path in Path('/run').glob('brain-version-fixture-*')))
assert fixture_paths()==()
fd_before=descriptor_identity()
print(json.dumps({'status':'ROOT_VERSION_PRECONDITIONS','root':root_before,'python':sys.version.split()[0],'machine':os.uname().machine,'source_head':expected_head,'source_archive':expected_archive,'test_sha256':PINS['tests/unit/deploy/test_brain_version_startup.py'],'helper_sha256':PINS['deploy/router/brain_spawn_helper.py'],'source_readonly':bool(os.statvfs('/src').f_flag & os.ST_RDONLY),'protected_source_identity':protected_before,'fixture_paths_before':[],'fixture_preexisting':False,'official_provider_calls':0,'synthetic_cli_cases_requested':2}),flush=True)
authored_returned=False
had_failure=False
module='tests.unit.deploy.test_brain_version_startup'
try:
    try:
        assert not tuple(Path('/run').glob(_STAGE_PREFIX+'*'))
        original_bridge=work/'deploy/router/brain_spawn_helper.py'
        STAGE_WORK_BEFORE=_ancestry(original_bridge)
        print(json.dumps({'status':'ROOT_VERSION_WORK_CUSTODY_OBSERVATION',
              'actual_root':root_identity(),'original_work_ancestry':STAGE_WORK_BEFORE,
              'helper_source_sha256':PINS['deploy/router/brain_spawn_helper.py'],
              'guard_called_yet':False,'native_measurement_only':True,'phase_ready':False}),flush=True)
        # Measure first; do not assume the Dockerfile predicts this runtime's metadata.
        original_work=work.lstat()
        assert stat.S_ISDIR(original_work.st_mode) and original_work.st_uid==1000
        assert stat.S_IMODE(original_work.st_mode)==0o755
        for entry in STAGE_WORK_BEFORE[:-1]:
            mode,uid=entry['identity'][2:4]
            assert stat.S_ISDIR(mode) and stat.S_IMODE(mode) in (0o711,0o755)
            assert uid==(1000 if entry['path']=='/work' else 0)
        bridge_info=original_bridge.lstat()
        assert stat.S_ISREG(bridge_info.st_mode) and bridge_info.st_uid==0
        assert stat.S_IMODE(bridge_info.st_mode)==0o644 and bridge_info.st_nlink==1
        root_identity()
        _safe_root_directory(Path('/'))
        _safe_root_directory(Path('/run'))
        STAGE=Path(tempfile.mkdtemp(prefix=_STAGE_PREFIX,dir='/run'))
        STAGE.chmod(0o755)
        STAGE_ID=(STAGE.lstat().st_dev,STAGE.lstat().st_ino)
        _safe_root_directory(STAGE)
        for relative in sorted(manifest['files']):_write_stage_file(relative)
        STAGE_BEFORE=_stage_snapshot()
        os.chdir(STAGE)
        sys.path[:]=[str(STAGE),str(STAGE/'src'),*(path for path in SYSPATH_BEFORE if path not in ('/work','/work/src','/src','/src/src'))]
        namespace=runpy.run_module(module,run_name='p6_frozen_model_free_version_control')
        control=namespace['_native_model_free_version_control']
        assert callable(control) and control.__code__.co_filename==str(STAGE/'tests/unit/deploy/test_brain_version_startup.py')
        assert Path(namespace['startup'].__file__).resolve()==STAGE/'deploy/router/brain_startup.py'
        assert Path(namespace['helper'].__file__).resolve()==STAGE/'deploy/router/brain_spawn_helper.py'
        assert Path(namespace['policy'].__file__).resolve()==STAGE/'deploy/router/brain_root_policy.py'
        actual_helper=namespace['helper']
        work_refused=False
        try:actual_helper._root_file(original_bridge)
        except actual_helper.HelperError:work_refused=True
        assert work_refused
        actual_helper._root_file(STAGE/'deploy/router/brain_spawn_helper.py')
        STAGE_MODULES_BEFORE=_stage_modules()
        identity()
        STAGE_READY=True
        print(json.dumps({'status':'ROOT_VERSION_STAGING_PRECONDITIONS',
              'actual_root':root_identity(),'original_work_ancestry':STAGE_WORK_BEFORE,
              'original_work_actual_uid':original_work.st_uid,'actual_unchanged_work_bridge_guard_refused':work_refused,
              'actual_unchanged_staged_bridge_guard_admitted':True,'stage':str(STAGE),
              'snapshot':STAGE_BEFORE,'modules':STAGE_MODULES_BEFORE,'cwd_is_stage':Path.cwd()==STAGE,
              'syspath_stage_first':sys.path[:2]==[str(STAGE),str(STAGE/'src')],
              'no_work_or_input_metadata_mutation':True,'synthetic_cli_only':True,'phase_ready':False}),flush=True)
        control()  # The sole authored closed Root2 function, exactly once.
        authored_returned=True
    except BaseException:
        had_failure=True
        raise
finally:
    stage_after=None
    stage_modules_after=None
    stage_removed=False
    stage_work_held=False
    stage_held=False
    try:
        if STAGE_READY:
            assert children()==()
            no_owned_waitable_children()
            stage_after=_stage_snapshot()
            stage_modules_after=_stage_modules()
            assert stage_after==STAGE_BEFORE
            # Additional imports during the control are allowed only from the same
            # protected stage; module source identity is checked in _stage_modules.
            stage_work_held=_ancestry(work/'deploy/router/brain_spawn_helper.py')==STAGE_WORK_BEFORE
            assert stage_work_held
            os.chdir(CWD_BEFORE)
            sys.path[:]=SYSPATH_BEFORE
            # Only this exclusive, exact-inventory Root-owned stage is removed.
            assert STAGE.parent==Path('/run') and STAGE.name.startswith(_STAGE_PREFIX)
            assert (STAGE.lstat().st_dev,STAGE.lstat().st_ino)==STAGE_ID
            shutil.rmtree(STAGE)
            stage_removed=not STAGE.exists() and not tuple(Path('/run').glob(_STAGE_PREFIX+'*'))
            stage_held=stage_removed
    except BaseException as stage_error:
        closed_hook(type(stage_error),stage_error,None)
    finally:
        os.chdir(CWD_BEFORE)
        sys.path[:]=SYSPATH_BEFORE
    print(json.dumps({'status':'ROOT_VERSION_STAGING_FINAL','stage_ready':STAGE_READY,
          'snapshot_before':STAGE_BEFORE,'snapshot_after':stage_after,
          'snapshot_identity_held':stage_after==STAGE_BEFORE and STAGE_BEFORE is not None,
          'modules_before':STAGE_MODULES_BEFORE,'modules_after':stage_modules_after,
          'original_work_ancestry_held':stage_work_held,'stage_removed':stage_removed,
          'stage_cleanup_complete':stage_held,'source_readonly_unchanged':True,'phase_ready':False}),flush=True)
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
        fixture_absent=fixture_paths()==()
        identity()
        source_held=True
        protected_after=protected_identity()
        root_after=root_identity()
        fd_after=descriptor_identity()
        complete=(after_children==() and fixture_absent and source_held and protected_after==protected_before and root_after==root_before and fd_after==fd_before and stage_held)
    except BaseException as cleanup_error:
        closed_hook(type(cleanup_error),cleanup_error,None)
    print(json.dumps({'status':'ROOT_VERSION_DRIVER_FINAL','authored_returned':authored_returned,'original_failure_reraised':had_failure,'controls_requested':2,'root_before':root_before,'root_after':root_after,'children_before':[],'children_after':None if after_children is None else list(after_children),'actual_child_wait_complete':complete,'fd_before':fd_before,'fd_after':fd_after,'fd_identity_held':fd_before==fd_after,'source_identity_held':source_held,'protected_source_identity_before':protected_before,'protected_source_identity_after':protected_after,'protected_source_identity_held':protected_after==protected_before,'fixture_removed':fixture_absent,'native_cleanup_complete':complete,'official_provider_calls':0,'synthetic_cli_only':True,'phase_ready':False,'target_or_P0_acceptance':False}),flush=True)
    if not had_failure and not complete:raise RuntimeError('ROOT_VERSION_CLEANUP_UNCONFIRMED')
