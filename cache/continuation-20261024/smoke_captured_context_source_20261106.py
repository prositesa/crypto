from pathlib import Path
import hashlib,importlib.util,json,sys
R=Path('C:/Users/NSDAA/CRYPTO');T=R/'.claude/worktrees/p6-image-input-identity'
C=R/'.cache/p6-full-closure/image-input-identity-20261106/source-capture-smoke-v3-99d1'
C.mkdir()
F=R/'.cache/p6-full-closure/image-input-identity-20261106/increment1-native'
meta=json.loads((F/'manifest.json').read_text(encoding='utf-8'))
record={k:meta[k] for k in ['head','files','archive_sha256']}
path=C/'manifest.json';path.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
module_path=T/'scripts/container_checks.py';before=module_path.read_bytes()
spec=importlib.util.spec_from_file_location('image_identity_context_source_smoke',module_path)
assert spec and spec.loader
module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
snapshot=module.frozen_context_source(path,F/'frozen.zip')
assert snapshot.head==meta['head'] and snapshot.archive_sha256==meta['archive_sha256']
assert {n:hashlib.sha256(b).hexdigest() for n,b in snapshot.files.items()}==meta['files']
checks=[]
for name,mutate in [
    ('unknown_field',lambda d:d.update(accepted=True)),
    ('wrong_archive',lambda d:d.update(archive_sha256='0'*64)),
    ('unknown_commit',lambda d:d.update(head='0'*40)),
    ('missing_member',lambda d:d['files'].pop(next(iter(d['files'])))),
]:
    value=json.loads(json.dumps(record));mutate(value)
    source=C/(name+'.json');source.write_text(json.dumps(value)+'\n',encoding='utf-8')
    try:module.frozen_context_source(source,F/'frozen.zip')
    except module.ControlError as error:checks.append({'name':name,'closed_refusal':str(error)})
    else:raise AssertionError(name)
assert module_path.read_bytes()==before
result={'status':'HOST_PURE_SOURCE_CAPTURE_SMOKE_ONLY_NOT_NATIVE_IMAGE_OR_DEPLOY_APPROVAL','head':snapshot.head,'files':len(snapshot.files),'source_zip_sha256':snapshot.archive_sha256,'script_sha256':hashlib.sha256(before).hexdigest(),'actual_Git_tree_and_all_captured_ZIP_blobs_verified':True,'negative_cases':checks,'not_yet':'Helper not wired into manifest/runtime; V2typedcontext/4ARMwheels/SBwheel/nativecensus/receipts/gates/review remainOPEN. No packagebuild/download/nativeRoot/RouterOS orsecretread.'}
(C/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
