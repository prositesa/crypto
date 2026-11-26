from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess
import zipfile

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='59d24ea4979f4a0fa790bce995a4c0d464bfd25f'
P6='8fc49877567ebf9f05362be66a931586be0b91ba'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
dump=lambda n:ast.dump(n,include_attributes=False)
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
def write(name,data):(OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def defs(tree):return {n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
def span(raw,node):
    lines=raw.decode().splitlines(keepends=True)
    start=min([node.lineno,*[d.lineno for d in node.decorator_list]])-1
    return ''.join(lines[start:node.end_lineno]).encode()
CHANGED={
 'src/trader/sys/service/selfcheck.py':{'check'},
 'tests/unit/service/test_selfcheck.py':set(),
 'tests/unit/service/test_admin_composition.py':{'test_release_schema_audit_failure_withdraws_the_actual_native_admin_lifetime','test_schema_metadata_keeps_financial_integrity_at_the_actual_order_read'},
 'tests/unit/service/test_app.py':{'test_native_default_public_reads_survive_missing_execution_without_effect_authority'},
 'tests/unit/service/test_production_execution_inputs.py':{'test_service_pending_observation_retains_same_startup_on_cancel_until_release'},
 'tests/unit/service/test_operating_reader.py':{'test_the_module_reaches_no_store_brain_vault_or_socket','test_operating_reader_reaches_no_brain_vault_or_socket'},
}
patch='';inverse='';files=[];preservation=[]
for name,changed in CHANGED.items():
    old=(OUT/'before'/name).read_bytes();new=(OUT/'candidate'/name).read_bytes()
    assert git('show',BASE+':'+name)==old and git('show','HEAD:'+name)==old and (ROOT/name).read_bytes()==old
    assert git('show',P6+':'+name)==new,'Candidate must be exact already-corrected P6 content'
    a,b=ast.parse(old),ast.parse(new);aa,bb=defs(a),defs(b)
    for key in (set(aa)|set(bb))-changed:
        assert key in aa and key in bb and dump(aa[key])==dump(bb[key])
        assert span(old,aa[key])==span(new,bb[key])
    if name.endswith('selfcheck.py') and name.startswith('src/'):
        old_check=aa['check'];new_check=bb['check']
        first=old_check.body[1]
        assert isinstance(first,ast.Try) and len(first.body)==4
        removed=first.body[1:3]
        assert all(isinstance(n,ast.If) for n in removed)
        del first.body[1:3]
        a.body=[n for n in a.body if not isinstance(n,ast.ImportFrom) or n.module!='trader_domain.health_wire']
        assert dump(a)==dump(b),'Only two canceled census ifs and unused import may change'
    elif name.endswith(('test_app.py','test_production_execution_inputs.py')):
        target=next(iter(changed));fixed=bb[target];count=0
        waits={'safety_requested','execution_created'} if name.endswith('test_app.py') else {'observed'}
        for n in ast.walk(fixed):
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='wait_for' and n.args:
                arg=n.args[0]
                if isinstance(arg,ast.Call) and isinstance(arg.func,ast.Attribute) and isinstance(arg.func.value,ast.Name) and arg.func.value.id in waits:
                    kw=next(k for k in n.keywords if k.arg=='timeout')
                    assert isinstance(kw.value,ast.BinOp) and isinstance(kw.value.op,ast.Div)
                    kw.value=ast.Constant(value=5);count+=1
        assert count==len(waits) and dump(aa[target])==dump(fixed)
    elif name.endswith('test_admin_composition.py'):
        old_fn=aa['test_release_schema_audit_failure_withdraws_the_actual_native_admin_lifetime']
        new_fn=bb['test_schema_metadata_keeps_financial_integrity_at_the_actual_order_read']
        old_asserts=[dump(n) for n in ast.walk(old_fn) if isinstance(n,ast.Assert)]
        new_asserts=[dump(n) for n in ast.walk(new_fn) if isinstance(n,ast.Assert)]
        assert len(old_asserts)==10 and len(new_asserts)==12
        index=0
        for assertion in old_asserts:
            index=new_asserts.index(assertion,index)+1
    if old!=new:
        patch+=''.join(difflib.unified_diff(old.decode().splitlines(keepends=True),new.decode().splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
        inverse+=''.join(difflib.unified_diff(new.decode().splitlines(keepends=True),old.decode().splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
    files.append({'path':name,'before_sha256':sha(old),'candidate_sha256':sha(new),'changed':old!=new,'candidate':str(OUT/'candidate'/name),'exact_P6_source':P6})
    preservation.append({'path':name,'every_other_definition_AST_and_bytes_held':True,'changed_definitions':sorted(changed)})
assert sum(row['changed'] for row in files)==5
(OUT/'candidate.patch').write_text(patch,encoding='utf-8',newline='\n')
(OUT/'inverse.patch').write_text(inverse,encoding='utf-8',newline='\n')
checks=[]
for extra,name in [([], 'candidate.patch'),(['--directory',str((OUT/'candidate').relative_to(ROOT)).replace('\\','/')],'inverse.patch')]:
    args=['git','apply','--check',*extra,str(OUT/name)];p=subprocess.run(args,cwd=ROOT,capture_output=True)
    assert p.returncode==0,p.stderr.decode()
    checks.append({'args':args,'exit':p.returncode,'read_only':True})
write('patch-check.json',checks)
write('preservation.json',{
 'paths':preservation,'all_candidates_exact_prior_P6_source':True,
 'direct_selfcheck_tests_byte_held':True,
 'selfcheck_only_two_canceled_runtime_census_ifs_and_import_removed':True,
 'vault_metadata_bootstrap_guard_noFD_noecho_all_AST_and_bytes_held':True,
 'app_only_original_two_observer_wait_constants_changed_to_functional_wait':True,
 'pending_only_original_observed_wait_constant_changed_noHub_factory_rewrite':True,
 'admin_all10original_assertions_in_order_plus_original_P6_two_metadata_checks':True,
 'operating_only_retired_inventory_assertion_replaced_by_prior_actual_forbidden_boundaries':True,
 'new_tests_runtime_reviewer_or_product_deadline_changes':False,
 'Root_other_owned_healthwire_UTF8_receiver_financial_paths_not_touched':True,
})
prior=[
 Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-phase-join-01a20b61/MEASURED-UNION-8FC.json'),
 Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-schema-failure-reconcile-01a20b61/final-source-delivery/independent-selfcheck-review-b32.json'),
 Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-schema-failure-reconcile-01a20b61/actual-adoption/SOURCE-DELIVERY.json'),
 Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-schema-failure-reconcile-01a20b61/actual-app-adoption/SOURCE-DELIVERY.json'),
 Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-schema-failure-reconcile-01a20b61/residual-v1/TERMINAL-CAUSES.json'),
 Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-schema-failure-reconcile-01a20b61/residual-v2/SOURCE-PROOF.json'),
]
refs=[]
for path in prior:
    raw=path.read_bytes();refs.append({'path':str(path),'sha256':sha(raw)})
assert refs[0]['sha256']=='82431f2a91545b12fcfd8cc22b582a3d9e028dd37446cf1af6f3cba0c8ce9701'
review=json.loads(prior[1].read_text())
assert review['source_sha256']==next(r['candidate_sha256'] for r in files if r['path'].startswith('src/'))
write('prior-evidence.json',{
 'P6_code':P6,'P6_docs_only':'f6f239c02184088cefeafcc9753ea1f789212484',
 'original_source_C0':'a607ca8b234a19a7957f792179978db7654ce82428fc915c42ab1d1d38834f56; same exact selfcheck product bytes',
 'original_test_only_successor':'d48a620244ff9755e6dbd91a0a8dac4fbc0df7b1',
 'original_runtime':'14PASS on D48/f7f2 as recorded in byte-pinned P6 MEASURED-UNION; no author replay or current Root pass asserted',
 'reuse_limit':'Different Root context gets source-only real-path static here. Root owns same integrated source review, original affected qualification and actual adoption after explicit P6 RETURN.',
 'references':refs,
})
index=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/B22-actual-failures-20261126/complete-index.json')
document=json.loads(index.read_text());cases=[]
for row in document['cases']:
    if row['case'] in {2,3,4,5,8,9,10,11}:
        assert sha(Path(row['path']).read_bytes())==row['sha256'];cases.append(row)
assert len(cases)==8
write('measured-context.json',{
 'old_original_B22':'10be terminal4074PASS11FAIL/archive98f8dcda8f061645c8dca8dc103fc37c3edbf1aa4b48ec423cbbf80189098449',
 'complete_index':{'path':str(index),'sha256':sha(index.read_bytes())},'reused_failed_cases':cases,
 'same_causes':['release.schemas is metadata-only, actual orders.list is the existing financial-integrity observer','Public read fixtures wait5s before actual original startup observation8s, so only functional observer waits change','Pending wrongHub in cleanup is secondary after premature5s wait failure; existing same original cancellation schedule/hub closure remains byte-held','Exact own-code import inventory and runtime public-verb/CoreHealth field censuses are canceled; actual forbidden imports and OS metadata boundaries remain'],
 'renamed_tests':{
  'test_release_schema_audit_failure_withdraws_the_actual_native_admin_lifetime':'test_schema_metadata_keeps_financial_integrity_at_the_actual_order_read',
  'test_the_module_reaches_no_store_brain_vault_or_socket':'test_operating_reader_reaches_no_brain_vault_or_socket',
 },
 'explicit_RETURN':'PENDING; this author prepared CACHE only, no tracked adoption or owner release inferred from historical14PASS/C0.',
})
result=json.loads((OUT/'static02/result.json').read_text());assert result['exit']==0
ruff=json.loads((OUT/'static02/ruff.json').read_text());assert len(ruff)==6 and all(r['Ruff_exit']==0 for r in ruff)
assert {r['path']:r['sha256'] for r in ruff}=={r['path']:r['candidate_sha256'] for r in files}
(OUT/'lesson.txt').write_text('Reuse the already-measured P6 service fixes on the exact current Root context rather than rediscovering them. Preserve metadata-only release.schemas, inspect actual financial corruption at orders.list, let functional observers await the original8s startup budget, and remove canceled own-code censuses without repinning them. A cleanup Hub assertion following an earlier observer timeout is secondary, not authority to rewrite that fixture. Existing C0/14PASS does not itself grant owner RETURN or current Root runtime credit.\n',encoding='utf-8')
manifest={
 'status':'IMMUTABLE_CONTEXTUAL_P6_SERVICE_REUSE_STATIC_PASS_EXPLICIT_RETURN_PENDING',
 'base':BASE,'incoming_P6':P6,'head_at_freeze':git('rev-parse','HEAD').decode().strip(),
 'files':files,'changed_files':5,'leased_paths':6,'context_conflicts':[],
 'patch':{'path':str(OUT/'candidate.patch'),'sha256':sha((OUT/'candidate.patch').read_bytes())},
 'inverse':{'path':str(OUT/'inverse.patch'),'sha256':sha((OUT/'inverse.patch').read_bytes())},
 'static':{'AST':'PASS6 preservation','Ruff':'PASS6','strict_Mypy':'PASS6','raw':str(OUT/'static02'),'owned_source_mirror_and_mypy_cache_removed':True,'initial_prep_only':'static01 Mypy mirror omitted deploy import; exact-base deploy included in final static02, no code/test change'},
 'runtime':'UNRUN_BY_AUTHOR; prior P6 C0/14PASS reused as bounded cause/source evidence, no new reviewer or runtime.',
 'adoption':'Root only after explicit P6 RETURN; CACHE preparation is not tracked adoption or owner permission.',
 'normal_sync':'One own normal initial attempt refused canonical safe.directory; coordinator63073 already running per claim, no watcher/config/lock override or retry.',
 'tracked_edits':0,'new_tests_or_framework':False,'evidence':[],
}
for name in ['patch-check.json','preservation.json','prior-evidence.json','measured-context.json','lesson.txt','static02/ruff.json','static02/result.json','static02/mypy-plan.json','static02/mypy.stdout','static02/mypy.stderr']:
    manifest['evidence'].append({'path':str(OUT/name),'sha256':sha((OUT/name).read_bytes())})
write('manifest.json',manifest)
archive=OUT/'B22-EXISTING-SERVICE-REUSE.zip'
members=['manifest.json','candidate.patch','inverse.patch',*['candidate/'+r['path'] for r in files],*[str(Path(r['path']).relative_to(OUT)).replace('\\','/') for r in manifest['evidence']]]
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for name in members:z.write(OUT/name,name)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert all(z.read(name)==(OUT/name).read_bytes() for name in members)
delivery={'manifest':str(OUT/'manifest.json'),'manifest_sha256':sha((OUT/'manifest.json').read_bytes()),'zip':str(archive),'zip_sha256':sha(archive.read_bytes()),'members':len(members),'CRC_and_bytes_verified':True}
write('DELIVERY.json',delivery)
print(json.dumps(delivery,indent=2))
