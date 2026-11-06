from pathlib import Path
import ast
import hashlib
import json
import zipfile

HERE=Path(__file__).resolve().parent
def sha(data):return hashlib.sha256(data).hexdigest()
test='tests/unit/deploy/test_account_operation_policy_projection.py'
old=(HERE/'late-accept-v2/files'/test).read_bytes()
new=(HERE/'files'/test).read_bytes()
assert sha(old)=='7d634afb6d517155b721e627fc2ebcfe5fcf3b03cd8c354ade02a936379e0af9'
review=json.loads((HERE/'FIXTURE_PATH_REMEDY_INDEPENDENT_REVIEW_E11.json').read_text(encoding='utf-8'))
assert sha(new)==review['corrected_whole_test_sha256']=='59b129803bc9c3b2b5d18ab7f2a75e812f0e2bf0b74b16cdb350c5cc5d845220'
old_ast=ast.parse(old.decode('utf-8'));new_ast=ast.parse(new.decode('utf-8'))
assert [ast.dump(n,include_attributes=False) for n in ast.walk(old_ast) if isinstance(n,ast.Assert)]==[ast.dump(n,include_attributes=False) for n in ast.walk(new_ast) if isinstance(n,ast.Assert)]
changed=0
for n in ast.walk(old_ast):
    if isinstance(n,ast.Constant) and n.value=='/fixture-DATA':
        n.value='/fixture-DATA/1.0.0-data';changed+=1
assert changed==1 and ast.dump(old_ast,include_attributes=False)==ast.dump(new_ast,include_attributes=False)
assert all(row['exit']==0 for row in json.loads((HERE/'policy-tests-static-fixture-path-v3.json').read_text(encoding='utf-8')))
out=HERE/'fixture-v3';out.mkdir()
results={}
for key,source_key in [('b185','original-b185'),('c6','reviewed-c6'),('remedy','remedy')]:
    previous=HERE/'late-accept-v2'/('native-'+source_key)
    manifest=json.loads((previous/'manifest.json').read_text(encoding='utf-8'))
    assert sha((previous/'frozen.zip').read_bytes())==manifest['archive_sha256']
    target=out/key;target.mkdir();source=target/'source';source.mkdir()
    pins={}
    with zipfile.ZipFile(previous/'frozen.zip') as base,zipfile.ZipFile(target/'frozen.zip','w',zipfile.ZIP_DEFLATED) as archive:
        assert {x.filename for x in base.infolist()}==set(manifest['files'])
        for name in sorted(manifest['files']):
            body=base.read(name)
            assert sha(body)==manifest['files'][name]
            if name==test:body=new
            dest=source/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(body)
            archive.writestr(name,body);pins[name]=sha(body)
    assert all(pins[n]==d for n,d in manifest['files'].items() if n!=test)
    manifest.update(files=pins,archive_sha256=sha((target/'frozen.zip').read_bytes()),
                    fixture_only_change='One invalid DATA BrainRelease path basename corrected to match same SV; all25 assertions/moduleAST/nativeguards exact. Prior runs failed BEFORE target, not causal publisher proof.',
                    previous_archive_sha256=sha((previous/'frozen.zip').read_bytes()))
    manifest['overlay_pins'][test]=sha(new)
    (target/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    results[key]={'archive_sha256':manifest['archive_sha256'],'file_count':manifest['file_count'],'publisher_sha256':pins['deploy/router/supervisor_image.py'],'test_sha256':sha(new)}
proof={'state':'FIXTURE_ONLY_REMEDY_FROZEN; native targets previously unexercised; no productionsource edit',
       'old_test_sha256':sha(old),'new_test_sha256':sha(new),'whole_module_normalized_AST_exact':True,'all25_asserts_exact':True,
       'independent_review':'ae9f33ad92689be0fc00cf389505da9cba4803b176182a46723393d0e059420f',
       'old_runs':{'DATA_R1':'15FAIL_BEFORE_TARGET log4e4f7021','ROOT_c6':'BEFORE_TARGET ImageError release identity, log4fa73c26; no finalfence causalproof','ROOT_b185':'pendingterminal; same frozen invalidfixture'},
       'prototypes':results,'authority':'X86_ONLY_DATA_OR_ROOT_FILESYSTEM_SUPPLEMENT; no topology/Clock/approval/ARM/release/phaseacceptance'}
(out/'SOURCE_READY.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
