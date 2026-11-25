"""Publish one-hunk CACHE proposal metadata; no source adoption or runtime."""
from pathlib import Path
import hashlib
import json
import zipfile

O=Path(__file__).resolve().parent
sha=lambda raw:hashlib.sha256(raw).hexdigest()
def write(name,value):
    raw=(json.dumps(value,indent=2,sort_keys=True)+'\n').encode();(O/name).write_bytes(raw);return sha(raw)
guard=json.loads((O/'SOURCE-GUARD.json').read_bytes())
static=json.loads((O/'STATIC.json').read_bytes())
assert static['status']=='CACHE_DEVELOPMENT_STATIC_GREEN'
assert all(row['exit']==0 for row in static['checks'])
guard['status']='CACHE_ONLY_ONE_RELEASED_RUNTIME_HUNK_SOURCE_PROOF_GREEN_NOT_ADOPTED'
guard['development_static_sha256']=sha((O/'STATIC.json').read_bytes())
guard_sha=write('SOURCE-GUARD.json',guard)
manifest={
    'status':'IMMUTABLE_CACHE_ONE_RUNTIME_HUNK_READY_STATIC_GREEN_NOT_ADOPTED',
    'base_root_head':guard['root_head'],'base_root_code':'3cd (exact source is pinned by12d6 HEAD and full before SHA256)',
    'P5_before':guard['P5_before'],'P5_after':guard['P5_after'],'P5_author':guard['P5_author'],
    'path':guard['path'],'before_sha256':guard['before_sha256'],'after_sha256':guard['after_sha256'],
    'candidate':str(O/'candidate'/guard['path']),
    'patch':str(O/'RUNTIME_OBSERVE_PHYSICAL_REAP.patch'),'patch_sha256':guard['patch_sha256'],
    'scope':'ONLY NativePaperRuntime._observe terminal-outcome-error await: full Runtime retirement await becomes existing exact RetainedJob.reap physical pool join, with P5 author comments. No whole-file or test/fixture/Store copy.',
    'whole_byte_inverse':True,'whole_AST_inverse':True,'only_one_await_expression_semantic_delta':True,
    'all_Root_outside_hunk_bytes_held':True,'entire_candidate_Runtime_byte_exact_P5_42f4':guard['Root_candidate_entire_Runtime_equals_P5_after'],
    'RetainedJob_entire_current_Root_P5_before_after_byte_exact':True,
    'external_full_Protection_Source_Store_loan_retirement_functions_held':True,
    'source_guard':{'path':str(O/'SOURCE-GUARD.json'),'sha256':guard_sha},
    'API_contract':{'path':str(O/'API-CONTRACT.json'),'sha256':sha((O/'API-CONTRACT.json').read_bytes())},
    'development_static':{'path':str(O/'STATIC.json'),'sha256':sha((O/'STATIC.json').read_bytes()),'AST':1,'Ruff':1,'format':1,'normal_strict_Mypy':1,'runtime':'UNRUN'},
    'P5_actual_evidence':guard['P5_references'],
    'P5_causal':guard['actual_P5_causal_result'],
    'current_control_limit':{'literal_P5_causal_case_in_Root':False,'Root_initial_fixture_equal_P5':False,'same_Runtime_RetainedJob_boundary_after_candidate':True,'Root_case_or_full_P5_context_PASS_claimed':False,'unchanged_successful_case_replayed':False,'needed':'Actual Root claim/adoption then SAME joined review and official affected current-context Linux; existing P5 GREEN remains its exact scope only'},
    'source_lease':'NONE transferred; conditional P5 hunk adoption permission only. Root still claims its own current source before tracked adoption.',
    'tracked_source_docs_or_branch_writes':False,'Store7bca_or_financial_wholefile_copy':False,'P7_active_R8_six_or_protected11_writes':False,
    'runtime_tests_native_Docker_SSH':False,'phase_or_performance_or_qualified_head_approval':False,
    'initial_sync':{'session':60127,'exit':1,'result':'LOCK_HELD','no_override':True},
    'finish_sync':'Recorded separately after immutable publication, not claimed complete here',
}
manifest_sha=write('MANIFEST.json',manifest)
members=['MANIFEST.json','SOURCE-GUARD.json','API-CONTRACT.json','STATIC.json','RUNTIME_OBSERVE_PHYSICAL_REAP.patch','P5-CAUSAL-REFERENCE.py.txt','ruff.txt','format.txt','mypy.txt','prepare.py','static_check.py','finalize.py','candidate/'+guard['path'],'before/'+guard['path']]
with zipfile.ZipFile(O/'RUNTIME_HUNK_PROPOSAL.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
    for name in members:z.write(O/name,name)
with zipfile.ZipFile(O/'RUNTIME_HUNK_PROPOSAL.zip') as z:
    assert z.testzip() is None and set(z.namelist())==set(members)
    assert all(z.read(name)==(O/name).read_bytes() for name in members)
archive_sha=sha((O/'RUNTIME_HUNK_PROPOSAL.zip').read_bytes())
write('ARCHIVE.json',{'path':str(O/'RUNTIME_HUNK_PROPOSAL.zip'),'sha256':archive_sha,'members':len(members),'CRC_and_each_member_byte_verified':True,'manifest_sha256':manifest_sha})
print(json.dumps({'manifest_sha256':manifest_sha,'patch_sha256':guard['patch_sha256'],'source_guard_sha256':guard_sha,'API_sha256':sha((O/'API-CONTRACT.json').read_bytes()),'static_sha256':sha((O/'STATIC.json').read_bytes()),'archive_sha256':archive_sha,'members':len(members),'runtime':'UNRUN'}))
