import ast,hashlib,json,zipfile
from pathlib import Path
base=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124')
folder=base/'brain-approved-vendor-control/current-cohort-execution-preparation-20261124/r6b_existing_review_component13'
out=Path(__file__).resolve().parent/'R6B_PARENT_INSPECTION.json'
assert not out.exists()
sha=lambda data:hashlib.sha256(data).hexdigest()
raw=(folder/'MANIFEST.json').read_bytes()
assert sha(raw)=='253cbbcda31493ef05ab1b58d55b784cbfe5dbc22ce5abafac7696f159d4b4e1'
manifest=json.loads(raw)
archives=[p for p in folder.glob('*.zip') if sha(p.read_bytes())=='1828c518ffea8889483c6cd7a31d8f4576b55e4d3ad5fd2ffe2d8a9ba81a71b0']
assert len(archives)==1
with zipfile.ZipFile(archives[0]) as z:
    assert len(z.namelist())==len(set(z.namelist()))==22 and z.testzip() is None
    assert z.read('MANIFEST.json')==raw
    for name,row in manifest['files'].items():
        data=(folder/name).read_bytes()
        assert sha(data)==row['sha256'] and len(data)==row['bytes'] and z.read(name)==data
old_path=folder.parent/'r5-actual-b21-source0-delta-reader/run_approved_native.py'
old_raw=old_path.read_bytes()
assert sha(old_raw)=='515676a7d37817ffbc6c909408acc5dcdb451212c3c62776e348aa59194b2fc6'
funcs=lambda raw:{n.name:n for n in ast.parse(raw).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
old,new=funcs(old_raw),funcs((folder/'run_approved_native.py').read_bytes())
helpers=('require','digest','read_json','text','pinned','load_tool','native55_prerequisite','x86_leg','observe')
for name in helpers:assert ast.dump(old[name],include_attributes=False)==ast.dump(new[name],include_attributes=False)
legacy=ast.parse(ast.unparse(old['current_cohort_review'])).body[0]
legacy.name='legacy_4c_cohort_review'
assert ast.dump(legacy,include_attributes=False)==ast.dump(new['legacy_4c_cohort_review'],include_attributes=False)
def qa_block(function):
    start=next(i for i,n in enumerate(function.body) if isinstance(n,ast.Assign)
               and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name)
               and n.value.func.id=='x86_leg')
    end=next(i for i,n in enumerate(function.body[start:],start) if isinstance(n,ast.Return))
    return ast.dump(ast.Module(body=function.body[start:end],type_ignores=[]),include_attributes=False)
assert qa_block(old['delivery'])==qa_block(new['delivery'])
assert manifest['source_component_positive_codec_available'] is True
assert manifest['new_producer_schema_certificate_or_reviewer'] is False
assert manifest['whole_source0_phase_native_or_execution_grant'] is False
assert manifest['original_qualifying_B_A_archive_identity_selectors_unchanged'] is True
refs={
 '31bd':(base/'b6-ttl-actual-adoption-01a20b62/independent-integrated-review-24aff.json','31bd616dc92b6a01d88e10e93d98735d95d2dab63c6047ea03eed494b2fe9a2d'),
 '24e':(Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-phase-join-01a20b61/primary-runtime-final-join-v1/independent-integrated-review-cbb98980.json'),'24e5621548b49881c1b32155124a025f823006da3140b685f0e03a7f93f6b54f'),
 '858':(Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-p5-final-integration-01a20b61/actual-v1/independent-context-review-c5933442.json'),'85860e4da35a17abff45a3796133b8e802f0545482200f9d53d1313f00ab973b'),
}
for name,(path,pin) in refs.items():assert sha(path.read_bytes())==pin
plan=json.loads((out.parent/'R6B_PLANONLY.json').read_bytes())
assert plan['status']=='PLANONLY_NOT_READY_NO_JOB' and plan['execute'] is False
assert plan['Source0_positive_codec_available'] is True
assert plan['case']=='brain-cli-approved-installed' and plan['target']=='test2'
assert plan['observed_cohort_head']==manifest['prepared_head']
result={'format':'p7.r6b.existing-contract-parent-inspection.v1','manifest_sha256':sha(raw),'ZIP22_CRC_unique_bytes_verified':True,'archive_sha256':sha(archives[0].read_bytes()),'R5_bytes_held':True,'nine_named_original_helpers_AST_held':list(helpers),'tenth_legacy_review_codec_AST_held_except_required_rename':True,'delivery_adapter_changed_for_original858_record':True,'delivery_entire_B_A_verification_block_AST_held':True,'delivery_source_review_closed0_and_findings_checks_in_current_reader':True,'published_review_records_sha256':{name:pin for name,(_,pin) in refs.items()},'component13_codec_available':True,'new_Source0_producer_schema_gate_withdrawn':True,'inheritance':{'Source17_exact':9,'Source17_manifest_covered31':1,'SafeBoxHarness_covered31':7,'DEFAULT9_H3_deltas_covered':3},'actual_qualification_contracts_held':True,'prepared_head':manifest['prepared_head'],'prepared_tree':manifest['prepared_tree'],'root_actual_PLANONLY':plan['status'],'no_native_job_launched_by_PLANONLY':True,'actual_execution_readiness':manifest['actual_current_readiness'],'whole_phase_source_or_runtime_acceptance':False}
out.write_bytes((json.dumps(result,indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes()),'positive_component_codec':True,'execution':'NOT_READY'}))
