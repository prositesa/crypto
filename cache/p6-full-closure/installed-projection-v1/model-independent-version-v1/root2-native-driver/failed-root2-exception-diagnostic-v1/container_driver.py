
from pathlib import Path
import errno,hashlib,json,os,runpy,stat,sys
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')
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
            if filename in ('/work/'+candidate,'/src/'+candidate):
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
        namespace=runpy.run_module(module,run_name='p6_frozen_model_free_version_control')
        control=namespace['_native_model_free_version_control']
        assert callable(control) and control.__code__.co_filename=='/work/tests/unit/deploy/test_brain_version_startup.py'
        assert Path(namespace['startup'].__file__).resolve()==work/'deploy/router/brain_startup.py'
        assert Path(namespace['helper'].__file__).resolve()==work/'deploy/router/brain_spawn_helper.py'
        assert Path(namespace['policy'].__file__).resolve()==work/'deploy/router/brain_root_policy.py'
        identity()
        control()  # The sole authored closed Root2 function, exactly once.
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
        fixture_absent=fixture_paths()==()
        identity()
        source_held=True
        protected_after=protected_identity()
        root_after=root_identity()
        fd_after=descriptor_identity()
        complete=(after_children==() and fixture_absent and source_held and protected_after==protected_before and root_after==root_before and fd_after==fd_before)
    except BaseException as cleanup_error:
        closed_hook(type(cleanup_error),cleanup_error,None)
    print(json.dumps({'status':'ROOT_VERSION_DRIVER_FINAL','authored_returned':authored_returned,'original_failure_reraised':had_failure,'controls_requested':2,'root_before':root_before,'root_after':root_after,'children_before':[],'children_after':None if after_children is None else list(after_children),'actual_child_wait_complete':complete,'fd_before':fd_before,'fd_after':fd_after,'fd_identity_held':fd_before==fd_after,'source_identity_held':source_held,'protected_source_identity_before':protected_before,'protected_source_identity_after':protected_after,'protected_source_identity_held':protected_after==protected_before,'fixture_removed':fixture_absent,'native_cleanup_complete':complete,'official_provider_calls':0,'synthetic_cli_only':True,'phase_ready':False,'target_or_P0_acceptance':False}),flush=True)
    if not had_failure and not complete:raise RuntimeError('ROOT_VERSION_CLEANUP_UNCONFIRMED')
