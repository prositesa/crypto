"""Publish immutable CACHE composition and literal proof; no source or runtime."""
from pathlib import Path
from collections import Counter
import ast
import hashlib
import json
import zipfile

area=Path(__file__).resolve().parent
integration=area.parents[1]
sha=lambda raw:hashlib.sha256(raw).hexdigest()
def write(name,value):
    path=area/name
    path.write_bytes((json.dumps(value,indent=2,sort_keys=True)+'\n').encode())
    return sha(path.read_bytes())
guard=json.loads((area/'SOURCE-GUARD.json').read_text())
static=json.loads((area/'STATIC.json').read_text())
assert static['status']=='CACHE_STATIC_GREEN'
assert len([row for row in static['checks'] if row['tool']=='ruff'])==10
assert len([row for row in static['checks'] if row['tool']=='format'])==10
assert static['checks'][-1]['exit']==0
helper=area.parent/'keys-exit-inputs'
assert sha((helper/'MANIFEST.json').read_bytes())=='d8bb5d6d50739487b642b1bc221cf0cff9d89f8d27827e68b31b784d4ad04b20'
assert sha((helper/'KEY2-COMPONENT.json').read_bytes())=='3b6f03df9a341329690afc9e629407603e02d709426a8e0fbad78e8ba00b2492'
assert sha((helper/'EXIT-V2-COMPONENT.json').read_bytes())=='c95a99cd4434a63abf99adfe56723c522d2248fe0143859ffe30c4df076d754d'
assertions={}
for source in guard['files']:
    if not source.startswith('tests/'):
        continue
    old=(area/'before'/source).read_bytes()
    new=(area/'tree'/source).read_bytes()
    counts=lambda raw:Counter(ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(raw)) if isinstance(n,ast.Assert))
    before,after=counts(old),counts(new)
    missing=before-after
    rows=[]
    for node in ast.walk(ast.parse(old)):
        if isinstance(node,ast.Assert):
            key=ast.dump(node,include_attributes=False)
            if missing[key]:
                rows.append({'line':node.lineno,'AST':key,'source':ast.unparse(node)})
                missing[key]-=1
    if source.endswith('test_native_paper_receiver_reads.py'):
        assert len(rows)==3 and all('_RECEIVER_QUERIES' in row['source'] for row in rows)
        frozen=integration/'p6-hyg-owner-repair-01a20b61/assembly-v1/root/tree'/source
        existing=counts(frozen.read_bytes())
        assert sum(existing.values())==98
        assert not existing-after
        assert sum(before.values())-len(rows)==85
    else:
        assert not rows
    assertions[source]={'before_count':sum(before.values()),'after_count':sum(after.values()),'original_non_census_assertion_multiset_held':True,'retired_or_replaced_module_census_assertions_only':rows}
assert sum(v['before_count'] for v in assertions.values())==200
assert sum(v['after_count'] for v in assertions.values())==317
projection='src/trader/sys/service/paper_protection_source.py'
key_candidate=helper/'key2/candidate'/projection
if not key_candidate.exists():
    key_candidate=helper/'key2/after'/projection
key_proof=json.loads((helper/'KEY2-COMPONENT.json').read_text())
exit_proof=json.loads((helper/'EXIT-V2-COMPONENT.json').read_text())
# Exit final bytes are exactly the original successor, not a new registration design.
delivery=integration/'p6-exit-registration-01a20b61/v2-unicode-labels/DELIVERY.json'
for entry in json.loads(delivery.read_text())['files']:
    assert sha((area/'tree'/entry['path']).read_bytes())==entry['after_sha256']
refs={
    'HYG8_CACHE_review':integration/'p6-hyg-owner-repair-01a20b61/assembly-v1/CACHE-PROPOSAL-REVIEW.json',
    'HYG8_original_manifest':integration/'p6-hyg-owner-repair-01a20b61/assembly-v1/MANIFEST.json',
    'HYG8_original_source_guard':integration/'p6-hyg-owner-repair-01a20b61/assembly-v1/SOURCE-GUARD.json',
    'receiver_lifetime_original_manifest':integration/'p6-hyg-owner-repair-01a20b61/receiver-lifetime-supplement-v1/MANIFEST.json',
    'receiver_lifetime_original_guard':integration/'p6-hyg-owner-repair-01a20b61/receiver-lifetime-supplement-v1/SOURCE-GUARD.json',
    'projection_original_proof':integration/'p6-protection-projection-dependency-01a20b61/v1/PROOF.json',
    'exit_original_CACHE_review':integration/'p6-exit-registration-01a20b61/v1/CACHE-PROPOSAL-REVIEW.json',
    'exit_unicode_P3_closure':integration/'p6-exit-registration-01a20b61/v2-unicode-labels/P3-CLOSURE-RECORD.json',
    'exit_unicode_delivery':delivery,
    'current_7391_context_review':integration/'p6-current-main-01a20b61/v1/actual-main-context-review-7391.json',
    'contextual_key_exit_helper':helper/'MANIFEST.json',
    'contextual_key2_component':helper/'KEY2-COMPONENT.json',
    'contextual_exit_component':helper/'EXIT-V2-COMPONENT.json',
}
references={label:{'path':str(path),'sha256':sha(path.read_bytes())} for label,path in refs.items()}
assert references['HYG8_CACHE_review']['sha256']=='eef89b682d6838ee4f88faebb0080cad60e8a674ee1521152f0871b2ac5551c8'
assert references['exit_original_CACHE_review']['sha256']=='d978dc66766927d2f449af2ff34212403ea4ba38aeb579ec02da97d6c9bb0c15'
assert references['exit_unicode_P3_closure']['sha256']=='1fa66d30b5db302ce7990e575b954d6d3381bd1b77d5d6e87ae946285364404d'
proof_sha=write('ASSEMBLY-PROOF.json',{
    'status':'CACHE_ONLY_CURRENT_CONTEXT_COMPOSITION_STATIC_GREEN_NO_ACTUAL_SOURCE_GRANT',
    'base_head':guard['base_head'],'base_code':guard['base_code'],
    'all11_paths_current_before_after_pinned':True,
    'all4_components_reverse_exact_before_after':True,
    'combined_patch_and_whole_source_inverse_exact':True,
    'HYG8_current_before_bytes_exact_original_c7c_inputs':True,
    'projection2_HYG8_overlap_exactly_commutes':True,
    'receiver_supplement_after_HYG8_exact_original5cf8861e':True,
    'exit3_all_after_bytes_exact_original_v2':True,
    'unrelated_AST_proof':{'source_guard':sha((area/'SOURCE-GUARD.json').read_bytes()),'outside_original_component_definition_deltas_held':True,'all_extra_changes_in_composition':False},
    'assertions':assertions,'assertion_total_before':200,'assertion_total_after':317,
    'literal_assertion_count_not_runtime_case_count':True,
    'receiver_v1_all98_assertions_and_all_original_definitions_raw_bytes_held':True,
    'receiver_original_non_census85_assertions_held':True,
    'review_references':references,
    'review_limits':{'HYG8':'eef89 CACHE proposal only, not tracked source review or phase grant','exit':'d978 CACHE source review plus1fa Unicode correction; actual joined source review still required','projection2':'09d85 proves two original P5 actual1b6 assignments only; no new independent source review claimed','receiver_supplement':'test-only appended controls/static GREEN, runtime UNRUN','current7391':'5e21 reviews old integrated source context; does not review this unadopted combined11'},
    'source_ownership':'Root/P5 original owners; no source lease or branch/tracked write by this CACHE task',
    'runtime':'UNRUN',
})
sync_sha=write('SYNC-STATUS.json',{'start_session':5302,'terminal_exit':1,'actual_result':'LOCK_HELD','no_lock_override':True,'no_tracked_source_writes':True,'finish_sync':'Will be recorded separately after immutable publication; not claimed terminal here'})
manifest={
    'status':'IMMUTABLE_CACHE_COMBINED11_STATIC_GREEN_NOT_ADOPTED_RUNTIME_UNRUN',
    'base_head':guard['base_head'],'base_code':guard['base_code'],
    'exact11_paths':list(guard['files']),'Python_paths':10,'Markdown_paths':1,
    'scope':'Existing frozen native-key2 + HYG8 + receiver-lifetime3 + Phase6 exit-v2 only; overlaps contextually combined without new semantics',
    'patch':str(area/'CURRENT_ELEVEN_CONTEXTUAL.patch'),'patch_sha256':guard['combined_patch_sha256'],
    'files':guard['files'],
    'source_guard':{'path':str(area/'SOURCE-GUARD.json'),'sha256':sha((area/'SOURCE-GUARD.json').read_bytes())},
    'assembly_proof':{'path':str(area/'ASSEMBLY-PROOF.json'),'sha256':proof_sha},
    'static':{'path':str(area/'STATIC.json'),'sha256':sha((area/'STATIC.json').read_bytes()),'AST':10,'Ruff':10,'format':10,'normal_strict_Mypy':10,'Markdown':'strictUTF8 and byte-exact reviewed canonical11labels'},
    'review_references':references,
    'frozen_component_inputs_unchanged':True,'whole_per_component_inverses':'GREEN','unrelated_ASTs':'HELD',
    'assertions_measured':{'before':200,'combined':317,'config74_to101_all_held':True,'market38_to39_all_held':True,'receiver88_to177_only3_old_module_census_replaced_or_retired':True,'receiver_original85noncensus_and_v1_all98_held':True},
    'source_lease':'NONE; protected P5 source/regions require owner action',
    'tracked_source_branch_write':False,'new_gates_or_test_design':False,'runtime':'UNRUN',
    'limits':['Development static only; no official full preGate, runtime, Docker, native or SSH run','No actual source review/whole phase/native/merge/release/deploy acceptance','Receiver controls do not claim healthy READY/S9/reopen or isolation of map causality from other genuine debt'],
    'pending':['P5 exact bounded owner release/adoption','Root contextual tracked adoption and exact-source SAME review','Official affected/full Linux and native acceptance as required'],
    'sync_status_sha256':sync_sha,
}
manifest_sha=write('MANIFEST.json',manifest)
members=['MANIFEST.json','SOURCE-GUARD.json','ASSEMBLY-PROOF.json','STATIC.json','SYNC-STATUS.json','CURRENT_ELEVEN_CONTEXTUAL.patch','PREPARATION.json','compose.py','static_check.py','finalize.py','mypy.txt']
members += [row['log'] for row in static['checks'] if row['tool'] in {'ruff','format'}]
members += ['tree/'+path for path in guard['files']]
members += ['before/'+path for path,entry in guard['files'].items() if not entry['new_file']]
assert len(members)==len(set(members))
with zipfile.ZipFile(area/'COMBINED11.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
    for name in members:archive.write(area/name,name)
with zipfile.ZipFile(area/'COMBINED11.zip') as archive:
    assert archive.testzip() is None
    assert len(archive.namelist())==len(members)
    for name in members:assert archive.read(name)==(area/name).read_bytes(),name
write('ARCHIVE.json',{'path':str(area/'COMBINED11.zip'),'sha256':sha((area/'COMBINED11.zip').read_bytes()),'members':len(members),'CRC':'GREEN','each_member_bytes_verified':True,'manifest_sha256':manifest_sha})
print(json.dumps({'manifest_sha256':manifest_sha,'patch_sha256':guard['combined_patch_sha256'],'guard_sha256':sha((area/'SOURCE-GUARD.json').read_bytes()),'proof_sha256':proof_sha,'static_sha256':sha((area/'STATIC.json').read_bytes()),'ZIP_sha256':sha((area/'COMBINED11.zip').read_bytes()),'ZIP_members':len(members),'runtime':'UNRUN'}))
