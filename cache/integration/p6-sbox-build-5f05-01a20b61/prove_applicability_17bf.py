"""Read exact public Git objects only; never build, product import or native courier."""
import ast
import fnmatch
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

sys.dont_write_bytecode=True
C=Path('C:/Users/NSDAA/CRYPTO')
O=Path(__file__).resolve().parent
A=O/'applicability-17bf'
HEAD='17bf27b677050d2cad122af024bd452a0dfe43f0'
BUILD='5f0516f2bd49c1e775f061e79847f0d28a5b5899'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args,data=None):
    return subprocess.run(['git','-C',str(C),*args],input=data,check=True,capture_output=True).stdout
def dump(name,value):
    raw=(json.dumps(value,indent=2,sort_keys=True)+'\n').encode()
    with (A/name).open('xb') as stream:stream.write(raw)
    return sha(raw)
def load(name,path):
    tree=ast.parse(path.read_bytes())
    for node in tree.body:
        if isinstance(node,ast.Import):assert all(x.name.split('.')[0] in sys.stdlib_module_names for x in node.names)
        elif isinstance(node,ast.ImportFrom):assert node.module=='__future__' or node.module.split('.')[0] in sys.stdlib_module_names
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
    return module
def safe_rows(gate,raw):
    rows=gate._public_metadata_rows(raw)
    blocked=frozenset(oid for name,_mode,oid in rows if fnmatch.fnmatchcase(name.rsplit('/',1)[-1].lower(),'bootstrap*.toml'))
    safe=gate._public_metadata_filter(rows,b'',denied_oids=gate._PUBLIC_DENIED_OIDS|blocked)
    assert not any(fnmatch.fnmatchcase(name.rsplit('/',1)[-1].lower(),'bootstrap*.toml') for name,_mode,_oid in safe)
    return rows,{name:(mode,oid) for name,mode,oid in safe}
def blob(oid):
    assert len(oid)==40 and all(c in '0123456789abcdef' for c in oid)
    raw=git('cat-file','blob',oid)
    assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw,usedforsecurity=False).hexdigest()==oid
    return raw
def main():
    assert not A.exists();A.mkdir()
    inv_raw=(O/'source-input-inventory.json').read_bytes()
    inv=json.loads(inv_raw)
    terminal_raw=(O/'TERMINAL.json').read_bytes()
    terminal=json.loads(terminal_raw)
    assert inv['head']==terminal['source_head']==BUILD
    assert terminal['distribution_calls']==1 and terminal['owned_detached_build_worktree_removed']
    assert sha((O/'PUBLIC-SOURCE-AND-BUILD.zip').read_bytes())==terminal['archive_sha256']
    assert git('rev-parse',HEAD+'^{tree}').decode().strip()=='98d2167d74c3247c68d4edb775573dbe265bba71'
    oldgate=load('sbox5f05_original_public_filter_for17bf',O/'public-source/scripts/linux_gate.py')
    metadata=git('ls-tree','-r','--full-tree','-z',HEAD)
    rows,initial=safe_rows(oldgate,metadata)
    gate_path='scripts/linux_gate.py'
    assert gate_path in initial
    oldgate._public_source_name(gate_path)
    current_gate=blob(initial[gate_path][1])
    (A/'linux_gate_17bf_public_tool.py').write_bytes(current_gate)
    gate=load('sbox17bf_exact_original_public_filter',A/'linux_gate_17bf_public_tool.py')
    exact_rows,admitted=safe_rows(gate,metadata)
    assert rows==exact_rows
    assert set(inv['selected'])<=admitted.keys()
    assert len(inv['build_selected'])==174
    selected=inv['selected'];build=inv['build_selected']
    assert len(selected)==348 and sum(name.startswith('src/trader_safebox/') for name in build)==170
    for name in selected:gate._public_source_name(name)
    # Compare cheap immutable identities before touching approved current blob bytes.
    identity_differences={name:{'old_mode':pin['mode'],'old_git_blob':pin['git_blob'],'current_mode':admitted[name][0],'current_git_blob':admitted[name][1]} for name,pin in selected.items() if admitted[name]!=(pin['mode'],pin['git_blob'])}
    build_identity_differences={name:row for name,row in identity_differences.items() if name in build}
    assert not build_identity_differences, ('current artifact input drift',build_identity_differences)
    assert set(identity_differences)=={gate_path}, identity_differences
    # All names/OIDs have passed both original filters before this batch capture.
    names=sorted(build)
    oids=[admitted[name][1] for name in names]
    output=git('cat-file','--batch',data=''.join(oid+'\n' for oid in oids).encode())
    cursor=0;actual={};raw_package={}
    for name,oid in zip(names,oids):
        end=output.index(b'\n',cursor)
        parsed,kind,size=output[cursor:end].decode('ascii').split()
        assert parsed==oid and kind=='blob' and size.isdecimal()
        length=int(size);start=end+1;raw=output[start:start+length]
        assert len(raw)==length and output[start+length:start+length+1]==b'\n'
        cursor=start+length+1
        assert hashlib.sha1(b'blob '+str(length).encode()+b'\0'+raw,usedforsecurity=False).hexdigest()==oid
        pin={'git_blob':oid,'mode':admitted[name][0],'sha256':sha(raw),'size':length}
        assert pin==build[name], (name,pin,build[name])
        actual[name]=pin
        if name.startswith('src/trader_safebox/'):raw_package[name.removeprefix('src/')]=raw
    assert cursor==len(output)
    census_raw=(O/'source.json').read_bytes()
    assert sha(census_raw)==terminal['source_census_sha256']
    census=json.loads(census_raw)
    assert census['files']=={name:{'sha256':sha(raw),'size':len(raw)} for name,raw in sorted(raw_package.items())}
    assert census['source_files']==len(raw_package)==170
    assert census['source_bytes']==sum(len(raw) for raw in raw_package.values())==2421944
    closure=json.loads((O/'manifest-closure-proof.json').read_bytes())
    assert closure['closure_count']==343 and closure['file_rows']==342 and closure['lock_rows']==4
    assert set(closure['closure'])<=selected.keys()
    assert not (set(closure['closure']) & set(identity_differences))
    for name,digest in closure['closure'].items():
        assert admitted[name]==(selected[name]['mode'],selected[name]['git_blob'])
        assert digest==selected[name]['sha256']
    lock='deps/locks/safebox.lock';manifest='src/trader_safebox/data/MANIFEST.toml';builder='scripts/deploy/build_sbox_bootstrap.py'
    assert all(name in actual for name in (lock,manifest,builder))
    pins_sha=dump('CURRENT-BUILD-174-PINS.json',{'build_source_head':BUILD,'assessed_source_head':HEAD,'actual_current_Git_blob_SHA256_checked':174,'selected':actual,'package170_and_original_census_equal':True,'no_new_build':True})
    full_sha=dump('FULL-348-PROVENANCE.json',{'build_source_head':BUILD,'assessed_source_head':HEAD,'old_full_selected_sha256':sha(inv_raw),'old_count':348,'current_selected_count':348,'names_unchanged':True,'immutable_OID_mode_equal':347,'differing_source':identity_differences,'Gate_current_sha256':sha(current_gate),'Gate_build_sha256':selected[gate_path]['sha256'],'Gate_is_not_in_closed_build174_or_manifest_closure343':True,'not_a_current_native_courier_seal':True,'current_native_courier_wholeclosure_approval':'OPEN; this is immutable selected Git metadata only, no current index/worktree/courier/qualification receipt'})
    proof={'status':'PUBLIC_BUILD_INPUTS_EQUAL_AT_17BF_COMPONENT_REUSE_ONLY','build_source_head':BUILD,'assessed_source_head':HEAD,'assessed_source_tree':'98d2167d74c3247c68d4edb775573dbe265bba71','wheel_sha256':terminal['wheel_sha256'],'source_census_sha256':terminal['source_census_sha256'],'original_build_archive_sha256':terminal['archive_sha256'],'original_receipt_source_head_unchanged':True,'original_distribution_calls':1,'new_distribution_calls':0,'release_distribution_calls':0,'current_actual174_blob_SHA256_and_size_and_mode_equal':True,'current_package170_original_census_equal':True,'MF342_manifest_same_SHA256':actual[manifest]['sha256'],'all_original343_manifest_closure_OID_and_SHA256_pins_held':True,'original4lock_rows_and4wheels_reused_without_execution':True,'builder_same_SHA256':actual[builder]['sha256'],'safebox_lock_same_SHA256':actual[lock]['sha256'],'full348_provenance_Gate_different_explicit':True,'pins_sha256':pins_sha,'full_provenance_sha256':full_sha,'initial_and_current_original_public_name_OID_filter_before_blob_capture':True,'bootstrap_toml_content_reads':0,'new_source_leaf_or_tracked_source_write':False,'product_imports_tests_runtime_Linux_Docker_SSH_native_courier_deploy':0,'phase_current_native_courier_wholeclosure_release_approval':False,'limits':['Build receipt remains5f05; not relabeled as17bf runtime or acceptance','Gate metadata/tool source differs and needs fresh current native courier/source binding','Only artifact inputs and original public manifest byte closure are assessed; source review/whole B/A/native/phase/default/PAPER/release/deploy remain separate']}
    proof_sha=dump('APPLICABILITY.json',proof)
    members={path.name:path.read_bytes() for path in A.iterdir() if path.is_file()}
    with zipfile.ZipFile(A/'APPLICABILITY17BF.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,raw in sorted(members.items()):z.writestr(name,raw)
    with zipfile.ZipFile(A/'APPLICABILITY17BF.zip') as z:
        assert z.testzip() is None and set(z.namelist())==set(members)
        assert all(z.read(name)==raw for name,raw in members.items())
    dump('ARCHIVE.json',{'path':str(A/'APPLICABILITY17BF.zip'),'sha256':sha((A/'APPLICABILITY17BF.zip').read_bytes()),'members':len(members),'CRC_and_each_member_bytes_verified':True,'applicability_sha256':proof_sha})
    print(json.dumps({'status':proof['status'],'proof_sha256':proof_sha,'pins_sha256':pins_sha,'full_provenance_sha256':full_sha,'sidecar_archive_sha256':sha((A/'APPLICABILITY17BF.zip').read_bytes()),'archive_members':len(members),'new_build_calls':0}),flush=True)

if __name__=='__main__':
    try:main()
    except BaseException as error:
        if A.exists() and not (A/'REFUSAL.json').exists():dump('REFUSAL.json',{'type':type(error).__name__,'message':str(error)[:400],'no_new_build':True,'no_retry_or_bypass':True})
        raise
