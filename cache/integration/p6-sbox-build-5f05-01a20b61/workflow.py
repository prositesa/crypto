"""ONE stdlib-only public bootstrap distribution from immutable5f05, never runtime."""
import ast
import base64
import csv
import fnmatch
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib
import zipfile

sys.dont_write_bytecode = True
C = Path('C:/Users/NSDAA/CRYPTO')
HEAD = '5f0516f2bd49c1e775f061e79847f0d28a5b5899'
OLD_HEAD = '2861f0a7c098f6673dd6b0edc0e08d7bc967f2e6'
O = Path(__file__).resolve().parent
W = C/'.claude/worktrees/p6-sbox-build-5f05-01a20b61'
P = C/'.claude/worktrees/p6-phase-join-01a20b61'
OLD = C/'.cache/integration/p6-default-native-control-01a20b61/v1/bootstrap-build-2861'
OLD_ARCHIVE = 'a5804fc4835e5b8c9af0636404be7401fb5749c79e6a1189a42d512754581765'
OLD_WHEEL = 'b7daa040e7ff1c6d630f5a179c746994a29f0553c9f3b2eb5ce3443da94d32d2'
ENV = {**os.environ, 'GIT_OPTIONAL_LOCKS':'0'}
MANIFEST = 'src/trader_safebox/data/MANIFEST.toml'
TOOLS = {'.gitignore','scripts/linux_gate.py','scripts/deploy/build_sbox_bootstrap.py'}
sha = lambda raw: hashlib.sha256(raw).hexdigest()
def git(*args, cwd=W, data=None):
    return subprocess.run(['git','-c','core.autocrlf=false','-C',str(cwd),*args],input=data,check=True,capture_output=True,env=ENV).stdout
def write(name,raw):
    target=O/name; target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb') as stream:stream.write(raw)
def dump(name,value):
    write(name,(json.dumps(value,indent=2,sort_keys=True)+'\n').encode())
def load(name,path):
    # Only the original stdlib host metadata/build tools, never product modules.
    parsed=ast.parse(path.read_bytes(),filename=str(path))
    for node in parsed.body:
        if isinstance(node,ast.Import):
            assert all(alias.name.split('.')[0] in sys.stdlib_module_names for alias in node.names)
        elif isinstance(node,ast.ImportFrom):
            assert node.module.split('.')[0] in sys.stdlib_module_names or node.module=='__future__'
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module;spec.loader.exec_module(module)
    return module
def blocked_name(name):
    return fnmatch.fnmatchcase(name.rsplit('/',1)[-1].lower(),'bootstrap*.toml')
def public_rows(gate):
    rows=gate._public_metadata_rows(git('ls-tree','-r','--full-tree','-z',HEAD))
    denied=frozenset(oid for name,_mode,oid in rows if blocked_name(name))
    safe=gate._public_metadata_filter(rows,b'',denied_oids=gate._PUBLIC_DENIED_OIDS|denied)
    assert not any(blocked_name(name) for name,_mode,_oid in safe)
    return rows,safe
def registrations():
    return [Path(line[9:]).resolve() for line in git('worktree','list','--porcelain',cwd=C).decode().splitlines() if line.startswith('worktree ')]
def verify_leaf():
    expected=(C/'.claude/worktrees/p6-sbox-build-5f05-01a20b61').resolve()
    assert W.resolve()==expected and W.resolve().is_relative_to((C/'.claude/worktrees').resolve())
    assert not W.is_symlink() and not W.is_junction()
    registered=registrations()
    assert W.resolve() in registered
    assert not any(path!=W.resolve() and W.resolve() in path.parents for path in registered)
    assert list(W.rglob('.git'))==[W/'.git']
    gitdir=Path(git('rev-parse','--absolute-git-dir').decode().strip())
    assert not (gitdir/'locked').exists()
    assert not (gitdir/'receipt-runs').exists() or not any((gitdir/'receipt-runs').iterdir())
    assert git('rev-parse','HEAD').decode().strip()==HEAD
    assert git('rev-parse','--abbrev-ref','HEAD').strip()==b'HEAD'
    assert not git('status','--porcelain').strip()
    return gitdir
def load_current_gate():
    gate=load('sbox5f05_exact_gate',W/'scripts/linux_gate.py')
    gate.ROOT=W
    sealed=gate._public_source_metadata(omit_bootstrap=True)
    assert sealed.head==HEAD and not git('status','--porcelain')
    return gate,sealed
def old_proofs():
    archive=(OLD/'PUBLIC-SOURCE-AND-BUILD.zip').read_bytes()
    assert sha(archive)==OLD_ARCHIVE
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        assert len(z.namelist())==len(set(z.namelist()))==360
        assert not any(blocked_name(n) for n in z.namelist())
        assert z.testzip() is None
        inv=z.read('source-input-inventory.json')
        req=z.read('BOOTSTRAP-BUILD-REQUIREMENTS.json')
        refs=z.read('APPROVED-WHEEL-REFERENCES.json')
        receipt=z.read('build-receipt.json')
        assert inv==(OLD/'source-input-inventory.json').read_bytes()
        assert req==(OLD/'BOOTSTRAP-BUILD-REQUIREMENTS.json').read_bytes()
        assert refs==(OLD/'APPROVED-WHEEL-REFERENCES.json').read_bytes()
        assert sha(z.read('trader_safebox_bootstrap-0-py3-none-any.whl'))==OLD_WHEEL
    return json.loads(inv),json.loads(req),json.loads(refs),json.loads(receipt)
def prepare():
    assert not (O/'PREPARED.json').exists() and not (O/'REFUSAL.json').exists()
    assert not W.exists() and not W.is_symlink() and not W.is_junction()
    expected=W.resolve()
    assert expected.is_relative_to((C/'.claude/worktrees').resolve())
    assert not any(path==expected or expected in path.parents for path in registrations())
    old,req,refs,receipt=old_proofs()
    assert old['head']==req['head']==refs['head']==OLD_HEAD
    assert receipt['distribution_calls']==1 and receipt['wheel_sha256']==OLD_WHEEL
    # Trust only the existing original host metadata tool for the first NAME/OID pass.
    # Exact5f05 Gate is admitted by that pass, then runs its own complete seal.
    trusted=load('sbox5f05_initial_public_metadata',P/'scripts/linux_gate.py')
    trusted_sha=sha((P/'scripts/linux_gate.py').read_bytes())
    git('worktree','add','--detach','--no-checkout',str(W),HEAD,cwd=C)
    git('read-tree','HEAD')
    rows,safe=public_rows(trusted)
    initial={name:(mode,oid) for name,mode,oid in safe}
    assert TOOLS<=initial.keys()
    git('sparse-checkout','init','--no-cone')
    git('sparse-checkout','set','--no-cone','--stdin',data=''.join('/'+name+'\n' for name in sorted(TOOLS)).encode())
    git('restore','--worktree','--','.gitignore')
    for name in TOOLS:
        raw=(W/name).read_bytes()
        mode,oid=initial[name]
        assert mode in {'100644','100755'}
        assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw,usedforsecurity=False).hexdigest()==oid
    gate,sealed=load_current_gate()
    current_rows,current_safe=public_rows(gate)
    assert current_rows==rows
    current_initial={name:(mode,oid) for name,mode,oid in current_safe}
    assert all(current_initial[name]==initial[name] for name in TOOLS)
    admitted={name:(mode,oid) for name,mode,oid in sealed.public}
    source={}
    def capture(name):
        assert name in admitted and not blocked_name(name)
        gate._public_source_name(name)
        mode,oid=admitted[name]
        assert mode in {'100644','100755'}
        raw=gate._role_git_bytes('cat-file','blob',oid)
        assert len(raw)<=8*1024*1024
        assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw,usedforsecurity=False).hexdigest()==oid
        source[name]=raw;return raw
    document=tomllib.loads(capture(MANIFEST).decode('utf-8'))
    assert len(document['file'])==342 and len(document['lock'])==4
    package={name for name in admitted if name.startswith('src/trader_safebox/')}
    producers={name for name in req['input_pins'] if not name.startswith('src/trader_safebox/')}
    assert len(producers)==4 and len(package)==170
    names={row['path'] for row in document['file']}|{MANIFEST}|TOOLS|package|producers
    assert names<=admitted.keys() and not any(blocked_name(name) for name in names)
    for name in sorted(names-source.keys()):capture(name)
    assert gate._public_source_metadata(omit_bootstrap=True)==sealed
    selected={name:{'sha256':sha(raw),'size':len(raw),'git_blob':admitted[name][1],'mode':admitted[name][0]} for name,raw in sorted(source.items())}
    old_selected=old['selected']
    differences={name:{'old':old_selected.get(name),'current':selected.get(name)} for name in sorted(set(old_selected)|set(selected)) if old_selected.get(name)!=selected.get(name)}
    build_names=package|producers
    build_differences={name:{'old':req['input_pins'].get(name),'current':{k:selected[name][k] for k in ('sha256','size','git_blob')} if name in selected else None} for name in sorted(set(req['input_pins'])|build_names) if req['input_pins'].get(name)!=({k:selected[name][k] for k in ('sha256','size','git_blob')} if name in selected else None)}
    package_differences={name:row for name,row in build_differences.items() if name.startswith('src/trader_safebox/')}
    dump('changed-input-proof.json',{'source_head':HEAD,'old_source_head':OLD_HEAD,'old_wheel_sha256':OLD_WHEEL,'old_archive_sha256':OLD_ARCHIVE,'full_selected_old_count':len(old_selected),'full_selected_current_count':len(selected),'full_selected_differences':differences,'closed_build_inputs_old_count':len(req['input_pins']),'closed_build_inputs_current_count':len(build_names),'closed_build_input_differences':build_differences,'package_differences':package_differences,'build_required':bool(build_differences),'distribution_calls':0,'not_based_on_commit_difference_alone':True})
    dump('source-input-inventory.json',{'head':HEAD,'tree':sealed.tree,'selected':selected,'build_selected':{name:selected[name] for name in sorted(build_names)},'public_package_files':len(package),'public_package_bytes':sum(len(source[name]) for name in package),'complete_manifest_rows':342,'locks':4,'protected_name_and_oid_exclusion_before_capture':True,'protected_selected':0,'omitted_bootstrap_metadata_names':sum(blocked_name(name) for name,_mode,_oid in rows),'initial_original_metadata_tool_sha256':trusted_sha,'actual_original_metadata_tool_sha256':selected['scripts/linux_gate.py']['sha256']})
    if not build_differences:
        dump('TERMINAL.json',{'status':'OLD_BUILD_REUSED_NO_CHANGED_BUILD_INPUTS','source_head':HEAD,'old_wheel_sha256':OLD_WHEEL,'distribution_calls':0,'new_build':False})
        return
    git('sparse-checkout','set','--no-cone','--stdin',data=''.join('/'+name+'\n' for name in sorted(names)).encode())
    verify_leaf()
    assert gate._public_source_metadata(omit_bootstrap=True)==sealed
    for name,raw in source.items():
        assert (W/name).read_bytes()==raw
        write('public-source/'+name,raw)
    builder=load('sbox5f05_prepare_original_builder',W/'scripts/deploy/build_sbox_bootstrap.py')
    manifest,closure=builder._release_members(source)
    assert manifest==source[MANIFEST] and len(closure)==343
    assert sha(source['deps/locks/safebox.lock'])==refs['safebox_lock_sha256']
    assert len(refs['wheels'])==4
    approved=[]
    for row in refs['wheels']:
        path=Path(row['path'])
        assert path.name==row['name'] and not path.is_symlink() and not path.is_junction()
        raw=path.read_bytes()
        assert sha(raw)==row['sha256'] and row['sha256'].encode() in source['deps/locks/safebox.lock']
        with zipfile.ZipFile(io.BytesIO(raw)) as z:assert z.testzip() is None
        write('wheels/'+row['name'],raw)
        approved.append({'source':str(path),'artifact':'wheels/'+row['name'],'sha256':sha(raw),'size':len(raw),'reused_without_execution':True})
    dump('approved-wheels.json',{'source_head':HEAD,'old_reference_source_head':OLD_HEAD,'lock_sha256':sha(source['deps/locks/safebox.lock']),'wheels':approved,'no_install_or_execution':True})
    dump('manifest-closure-proof.json',{'manifest_sha256':sha(manifest),'file_rows':342,'lock_rows':4,'all_original_release_members_hashes_validated':True,'closure_count':len(closure),'closure':{name:sha(raw) for name,raw in sorted(closure.items())},'release_distribution_calls':0})
    dump('PREPARED.json',{'status':'PUBLIC_ONLY_CHANGED_INPUTS_READY_NO_BUILD_YET','head':HEAD,'tree':sealed.tree,'selected':len(selected),'closed_build_inputs':len(build_names),'package':len(package),'package_bytes':sum(len(source[name]) for name in package),'full_selected_changed':len(differences),'closed_build_changed':len(build_differences),'package_changed':len(package_differences),'manifest_rows':342,'locks':4,'distribution_calls':0,'source_clean_detached':True,'no_product_imports_tests_runtime_Docker_native_SSH':True})
    print(json.dumps(json.loads((O/'PREPARED.json').read_bytes())),flush=True)

def build():
    assert (O/'PREPARED.json').exists() and not (O/'DISTRIBUTION-ATTEMPT.json').exists()
    verify_leaf()
    gate,sealed=load_current_gate()
    inv=json.loads((O/'source-input-inventory.json').read_bytes())
    change=json.loads((O/'changed-input-proof.json').read_bytes())
    assert change['build_required'] and change['closed_build_input_differences']
    assert inv['head']==HEAD and inv['tree']==sealed.tree
    admitted={name:(mode,oid) for name,mode,oid in sealed.public}
    source={}
    for name,pin in inv['selected'].items():
        assert name in admitted and not blocked_name(name)
        gate._public_source_name(name)
        assert admitted[name]==(pin['mode'],pin['git_blob'])
        raw=(O/'public-source'/name).read_bytes()
        assert sha(raw)==pin['sha256'] and len(raw)==pin['size'] and raw==(W/name).read_bytes()
        source[name]=raw
    assert gate._public_source_metadata(omit_bootstrap=True)==sealed
    builder=load('sbox5f05_build_original_builder',W/'scripts/deploy/build_sbox_bootstrap.py')
    manifest,closure=builder._release_members(source)
    assert len(closure)==343 and manifest==source[MANIFEST]
    dump('DISTRIBUTION-ATTEMPT.json',{'head':HEAD,'calls_authorized':1,'release_distribution_calls':0,'builder_sha256':sha(source['scripts/deploy/build_sbox_bootstrap.py']),'changed_input_proof_sha256':sha((O/'changed-input-proof.json').read_bytes()),'product_imports_tests_runtime':0})
    # Exactly ONE invocation of the original public pure bytes distribution API.
    wheel,census=builder.distribution(source)
    write(builder.WHEEL_NAME,wheel);write('source.json',census)
    write('safebox.lock',source['deps/locks/safebox.lock'])
    package={name for name in source if name.startswith('src/trader_safebox/')}
    c=json.loads(census)
    assert c['source_files']==len(package)==170
    assert c['source_bytes']==sum(len(source[name]) for name in package)
    dist='trader_safebox_bootstrap-0.dist-info/'
    records={}
    with zipfile.ZipFile(io.BytesIO(wheel)) as z:
        assert z.testzip() is None
        assert len(z.namelist())==len(set(z.namelist()))==174
        assert z.namelist()==sorted(z.namelist())
        for name in package:assert z.read(name.removeprefix('src/'))==source[name]
        assert z.read(dist+'bootstrap-source.json')==census
        record=list(csv.reader(io.StringIO(z.read(dist+'RECORD').decode())))
        assert len(record)==174 and {row[0] for row in record}==set(z.namelist())
        for name,digest,size in record:
            if name==dist+'RECORD':assert not digest and not size;continue
            raw=z.read(name)
            assert digest=='sha256='+base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b'=').decode() and size==str(len(raw))
            records[name]={'sha256':sha(raw),'size':len(raw)}
        for info in z.infolist():
            assert info.date_time==(1980,1,1,0,0,0) and info.create_system==3 and info.external_attr==0o100444<<16 and info.compress_type==zipfile.ZIP_STORED
    dump('wheel-member-proof.json',{'wheel_sha256':sha(wheel),'source_census_sha256':sha(census),'members':174,'RECORD_checked':174,'CRC':'GREEN','package_members_byte_matched':170,'members_except_RECORD':records,'determinism':'fixed sorted member bytes/names/timestamp/mode/Unix creator/STORE compression; no second build'})
    verify_leaf()
    assert gate._public_source_metadata(omit_bootstrap=True)==sealed
    dump('source-guard.json',{'source_head':HEAD,'source_tree':sealed.tree,'clean_detached_before_after':True,'all_selected_materialized_bytes_equal_admitted_immutable_OIDs':True,'public_selected':len(source),'package170':True,'manifest342_all_hashes_and4locks':True,'bootstrap_toml_content_reads':0,'product_imports_tests_runtime_Docker_Linux_native_SSH':0,'source_rewrite_or_tracked_branch':False,'original_builder_sha256':sha(source['scripts/deploy/build_sbox_bootstrap.py']),'metadata_gate_sha256':sha(source['scripts/linux_gate.py']),'release_distribution_calls':0})
    dump('build-receipt.json',{'status':'PUBLIC_BOOTSTRAP_BUILD_ONLY','source_head':HEAD,'source_tree':sealed.tree,'distribution_calls':1,'release_distribution_calls':0,'product_execution_tests_native_network':0,'manifest_rows':342,'package_files':170,'package_bytes':c['source_bytes'],'wheel':builder.WHEEL_NAME,'wheel_sha256':sha(wheel),'census':'source.json','census_sha256':sha(census),'selected_input_count':len(source),'closed_build_input_count':len(inv['build_selected']),'changed_input_proof_sha256':sha((O/'changed-input-proof.json').read_bytes()),'approved_wheels':json.loads((O/'approved-wheels.json').read_bytes())['wheels'],'image_release_deploy_native_default_approval':False})
    members={path.relative_to(O).as_posix():path.read_bytes() for path in O.rglob('*') if path.is_file() and path.name not in {'PUBLIC-SOURCE-AND-BUILD.zip','FINAL-SYNC.json'}}
    archive=O/'PUBLIC-SOURCE-AND-BUILD.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,raw in sorted(members.items()):z.writestr(name,raw)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None and set(z.namelist())==set(members)
        assert all(z.read(name)==raw for name,raw in members.items())
    # Cleanup only the verified clean owned detached leaf, after verified archive.
    verify_leaf()
    assert gate._public_source_metadata(omit_bootstrap=True)==sealed
    git('worktree','remove',str(W),cwd=C)
    assert not W.exists() and W.resolve() not in registrations()
    terminal={'status':'BUILD_ONLY_TERMINAL','source_head':HEAD,'source_tree':sealed.tree,'distribution_calls':1,'wheel_sha256':sha(wheel),'source_census_sha256':sha(census),'archive_sha256':sha(archive.read_bytes()),'archive_members_crc_and_bytes_verified':len(members),'owned_detached_build_worktree_removed':True,'source_inputs':len(source),'closed_build_inputs':len(inv['build_selected']),'package_files':170,'package_bytes':c['source_bytes'],'manifest_rows':342,'approved_wheels':4,'image_release_deploy_native_default_approval':False}
    dump('TERMINAL.json',terminal)
    print(json.dumps(terminal),flush=True)

if __name__=='__main__':
    phase=sys.argv[1]
    try:
        assert phase in {'prepare','build'}
        (prepare if phase=='prepare' else build)()
    except BaseException as error:
        if not (O/'REFUSAL.json').exists():
            dump('REFUSAL.json',{'phase':phase,'type':type(error).__name__,'message':str(error)[:400],'distribution_attempt_recorded':(O/'DISTRIBUTION-ATTEMPT.json').exists(),'source_or_output_preserved':True,'no_retry_or_bypass':True})
        raise
