"""Read-only AST/input qualification. Writes four ignored preparation files only."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import math
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-portal-disable'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
N=H/'composed-source9-remaining-preparation-v1'
HEAD='40c2c7a9603bd53464fc326a04c95eb7ef75c19b'
TREE='c4929b8191bc1f2862ea25edf59299b60b1698ec'
UPSTREAM='72c0db43a02c157e10201f62feb9fcc9067ad3f0'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env)
def text(*args): return git(*args).decode('utf-8').strip()
def dump(node): return ast.dump(node,include_attributes=False)
def funcs(raw):
    result={}
    def walk(body,prefix=''):
        for node in body:
            if isinstance(node,ast.ClassDef): walk(node.body,prefix+node.name+'.')
            elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)): result[prefix+node.name]=node
    walk(ast.parse(raw.decode('utf-8')).body)
    return result
def declaration(raw,name):
    found=[]
    for node in ast.parse(raw.decode('utf-8')).body:
        targets=[node.target] if isinstance(node,ast.AnnAssign) else node.targets if isinstance(node,ast.Assign) else []
        if any(isinstance(t,ast.Name) and t.id==name for t in targets): found.append(node)
    assert len(found)==1
    return found[0]
def selector_proof(selector,raw):
    path,name=selector.split('::')
    assert '[' not in selector and name in funcs(raw)
    node=funcs(raw)[name]
    names=[]; rows=[]; decorators=[]
    for d in node.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            assert len(d.args)>=2
            ns=ast.literal_eval(d.args[0])
            ns=ns.split(',') if isinstance(ns,str) else ns
            ns=[n.strip() for n in ns]
            assert all(isinstance(n,str) and n.isidentifier() for n in ns) and 'request' not in ns
            assert isinstance(d.args[1],(ast.Tuple,ast.List)) and d.args[1].elts
            names.append(ns); rows.append(len(d.args[1].elts)); decorators.append(dump(d))
    return {'literal_cases':math.prod(rows),'parameter_names':names,'literal_parameter_rows':rows,
            'parameter_decorators_AST_sha256':sha(json.dumps(decorators).encode('utf-8')),
            'function_AST_sha256':sha(dump(node).encode('utf-8')),'frozen_file_sha256':sha(raw),'line':node.lineno}

assert not N.exists()
old_path=H/'disable-remaining139-preparation-v1/QUALIFICATION.json'
old_selectors_path=H/'disable-remaining139-preparation-v1/SELECTORS.json'
old=json.loads(old_path.read_bytes())
remaining=json.loads(old_selectors_path.read_bytes())
assert sha(old_path.read_bytes())=='6f5be93cf7b4e2630727712a143f085c4573bdff6c8116b386358f31dfa801e1'
assert sha(old_selectors_path.read_bytes())=='8f3e5c82a2203cfed3d0c7bd13efa204a83e5ec154edacc3a2e95b4c01f9c585'
assert isinstance(remaining,list) and all(isinstance(s,str) for s in remaining) and len(remaining)==len(set(remaining))
catalogue_path=H/'disable-author-v1/FINAL_SELECTORS.json'
assert sha(catalogue_path.read_bytes())=='f40d284d02a390d76e48f7942b60351a55083c6aefaec62c6eeeae9e446ac0bc'
catalogue=json.loads(catalogue_path.read_bytes())
for key in ('new','old52','affected_original_architecture'):
    assert isinstance(catalogue[key],list) and all(isinstance(row,dict) and isinstance(row['selector'],str) for row in catalogue[key])
original_union={}
for group in ('new','old52','affected_original_architecture'):
    for row in catalogue[group]:
        assert row['selector'] not in original_union
        original_union[row['selector']]={**row,'group':group}
assert len(original_union)==45 and sum(row['literal_cases'] for row in original_union.values())==140
excluded_healthy=old['excluded']['selector']
assert set(remaining)==set(original_union)-{excluded_healthy}
ctor=[
 'tests/unit/dash/test_app.py::test_owner_initialization_refuses_changed_header_donor_before_foreign_call',
 'tests/unit/dash/test_app.py::test_owner_initialization_rejects_operand_drift_during_original_header_return',
]
current3=json.loads((H/'composed-source9-first3-preparation-v1/SELECTORS.json').read_bytes())
assert current3[0]==excluded_healthy
assert len(current3)==3 and not(set(current3)&set(remaining)) and not(set(current3)&set(ctor))
assert not(set(remaining)&set(ctor))
combined=remaining+ctor
assert len(combined)==len(set(combined))

cp_path=H/'disable-http-actual2-integration-author-v1/checkpoint-001-final-source9/CHECKPOINT.json'
review_path=H/'integrated-review-v1/COMPOSED_SOURCE9_REVIEW.json'
pg_path=H/'composed-source9-current-pregate-v1/RESULT.json'
assert sha(cp_path.read_bytes())=='daffccac065a41b641cb542c5c5bf05f2fa2ad8f0df384b50a3556f0f096cc16'
assert sha(review_path.read_bytes())=='2e75ef32d5ac52421f979f14d39297b05b7bd2b6c96c3eb10b3908cb85032c34'
assert sha(pg_path.read_bytes())=='f74e9ca06da0388eef75ab1f91bf03b72ef3cf60b1187cf8f725d1621cac2b9a'
cp=json.loads(cp_path.read_bytes()); review=json.loads(review_path.read_bytes()); pg=json.loads(pg_path.read_bytes())
pg_before=json.loads((pg_path.parent/'BEFORE.json').read_bytes())
pg_after=json.loads((pg_path.parent/'AFTER.json').read_bytes())
assert pg_before==pg_after and pg['exit']==0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['head']==review['source']['head']==HEAD and pg['tree']==review['source']['tree']==TREE
assert pg['physical_included_count']==pg['git_metadata_count']==review['source']['count']==2543
assert cp['sources']==review['source']['pins']
source_meta={}
for row in git('ls-tree','-r','-z',HEAD).split(b'\0'):
    if row:
        meta,name=row.split(b'\t',1); mode,kind,oid=meta.decode('ascii').split()
        assert kind=='blob'
        source_meta[name.decode('utf-8')]={'mode':mode,'git_blob':oid}
assert len(source_meta)==2543 and 'deploy/router/bootstrap.toml' not in source_meta
assert text('rev-parse',HEAD+'^{tree}')==TREE
input_paths=set(old['source_and_fixed_dependencies_before'])|set(old['package_grant_config_frozen_PG_pins'])|set(old['master_dev_error_before_after'])|set(cp['sources'])|{'AGENTS.md'}
assert 'deploy/router/bootstrap.toml' not in input_paths
tools=json.loads((H/'composed-source9-first3-preparation-v1/PREPARATION.json').read_bytes())['tool_pins']
plans=old['canonical_plan_pins_before']
related={
 'old139_qualification':old_path,'old139_selectors':old_selectors_path,'source7_catalogue':catalogue_path,
 'source9_checkpoint':cp_path,'source9_independent_review':review_path,'current_PG_result':pg_path,
 'current3_ROOT':H/'composed-source9-first3-preparation-v1/DIAG-P6-DISABLE-COMPOSED3-A/ROOT_ACTUAL_RESULT.json',
 'current3_clean_lease':H/'composed-source9-first3-preparation-v1/DIAG-P6-DISABLE-COMPOSED3-A/CLEAN_LEASE_RELEASE.json',
 'old_healthy1_ROOT':H/'disable-healthy1-preparation-v1/DIAG-P6-DISABLE-HEALTHY1-A/ROOT_ACTUAL_RESULT.json',
 'old_HTTP8_ROOT':H/'actual2-failed-new-affected8-preparation-v1/DIAG-P6-HTTP-ACTUAL2-REPAIR8-A/ROOT_ACTUAL_RESULT.json',
}
def actual_proof(path,expected_sha,head,label,passed):
    assert sha(path.read_bytes())==expected_sha
    value=json.loads(path.read_bytes()); folder=path.parent/'actual-results'
    for name in ['summary.json','receipt.json','pytest-A.log','ROOT_START.json','ROOT_BEFORE.json','ROOT_AFTER.json','ROOT_OUTER_RESULT.json']:
        raw=(folder/name).read_bytes(); entry=value['actual_artifacts'][name]
        assert sha(raw)==entry['sha256'] and len(raw)==entry['bytes']
    receipt=json.loads((folder/'receipt.json').read_bytes())
    summary=json.loads((folder/'summary.json').read_bytes()); step=summary['steps']['pytest-A']; report=step['report']
    assert value['head']==receipt['before']['head']==receipt['after']['head']==head
    assert value['label']==receipt['label']==label
    assert value['identity']==receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert value['scope']==receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
    assert value['exit']==receipt['exit']==step['exit']==report['exit_status']==0
    assert value['verdict']==summary['verdict']=='GREEN'
    assert value['outcomes']==report['outcomes']=={'passed':passed}
    assert value['failures']==report['failures']==[] and value['skips']==report['skips']=={}
    assert value['deselected']==report['deselected']==0 and report['skip_ids']=={}
    assert value['machine']==summary['machine']=='x86_64' and value['python']==summary['python']=='3.14.8'
    return {'path':str(path.relative_to(R)).replace('\\','/'),'sha256':expected_sha,'source_head':head,
            'label':label,'outcomes':value['outcomes'],'scope':'DIAGNOSTIC_NOT_QUALIFYING',
            'receipt_sha256':value['actual_artifacts']['receipt.json']['sha256'],
            'raw_sha256':value['actual_artifacts']['pytest-A.log']['sha256'],'archive_manifest_joins_verified':True}
actuals={
 'current3':actual_proof(related['current3_ROOT'],'75a09ebc4e756ad349f2e5be46c7dba2ed44e05eed9c39ae5bc7b66eb52aeb15',HEAD,'DIAG-P6-DISABLE-COMPOSED3-A',3),
 'old_healthy1':actual_proof(related['old_healthy1_ROOT'],'fae9308f180445f3d38820ea1d4f8eb117608f0cbdcefe33aac11523cd1e54d8','666535529600c3b90718638ba22c14b59cd53d60','DIAG-P6-DISABLE-HEALTHY1-A',1),
 'old_HTTP8':actual_proof(related['old_HTTP8_ROOT'],'98819bbeefa40616d7bc4525af2097db92e812f9cdf51582db76190b21e27259',UPSTREAM,'DIAG-P6-HTTP-ACTUAL2-REPAIR8-A',8),
}
def capture():
    head=text('rev-parse','HEAD'); tree=text('rev-parse','HEAD^{tree}')
    assert text('branch','--show-current')=='codex/p6-portal-disable'
    assert not text('status','--porcelain=v1') and not text('diff','--cached','--name-only')
    assert text('diff','--name-only',HEAD,head).splitlines()==['docs/HANDOFF.md']
    index_rows=git('ls-files','--stage','-z')
    inputs={p:sha((W/p).read_bytes()) for p in sorted(input_paths)}
    for path,pin in inputs.items(): assert pin==pg_after['files'][path]['sha256'],path
    assert {p:inputs[p] for p in cp['sources']}==cp['sources']
    canonical_plans={p:sha((R/p).read_bytes()) for p in plans}
    assert canonical_plans==plans
    for path,pin in plans.items():
        if not path.startswith('.cache/'): assert sha(git('show',HEAD+':'+path))==pin
    actual_tools={p:sha((R/p).read_bytes()) for p in tools}
    assert actual_tools==tools
    evidence={k:sha(p.read_bytes()) for k,p in related.items()}
    return {'doccarrier_head':head,'doccarrier_tree':tree,'source_head':HEAD,'source_tree':TREE,'count':2543,
            'source9':{p:inputs[p] for p in cp['sources']},'source_fixed_package_grant_config_inputs':inputs,
            'canonical_plan_pins':canonical_plans,'tool_pins':actual_tools,'related_evidence_sha256':evidence,
            'full_current_index_metadata_sha256':sha(index_rows),'source_Git_metadata_sha256':sha(json.dumps(source_meta,sort_keys=True).encode('utf-8'))}
before=capture()
raws={path:(W/path).read_bytes() for path in {s.split('::')[0] for s in combined}}
proofs={s:selector_proof(s,raws[s.split('::')[0]]) for s in combined}
for selector in remaining:
    now=proofs[selector]; earlier=old['selected_function_proof'][selector]
    assert now['function_AST_sha256']==earlier['function_AST_sha256']
    assert now['parameter_names']==earlier['parameter_names'] and now['literal_parameter_rows']==earlier['literal_parameter_rows']
    assert now['literal_cases']==earlier['literal_cases']==original_union[selector]['literal_cases']
    now.update({'membership_group':original_union[selector]['group'],'reason':'Existing exact139 catalogue; source9 constructor/source-capsule inputs changed; whole business/parameter AST preserved.'})
for path,raw in raws.items():
    for node in ast.walk(ast.parse(raw.decode('utf-8'))):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            for d in node.decorator_list:
                if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
                    names=ast.literal_eval(d.args[0]); names=names.split(',') if isinstance(names,str) else names
                    assert 'request' not in [s.strip() for s in names]
up_app=git('show',UPSTREAM+':src/trader_dash/app.py')
current_app=(W/'src/trader_dash/app.py').read_bytes()
up_security=git('show',UPSTREAM+':src/trader_dash/security.py')
current_security=(W/'src/trader_dash/security.py').read_bytes()
up_test=git('show',UPSTREAM+':tests/unit/dash/test_app.py')
up_f,current_f=funcs(up_app),funcs(current_app)
dependency_delta={}
for name in ['_sources','_initialize_safe_response']:
    old_node,new_node=up_f[name],current_f[name]
    assert dump(old_node)==dump(new_node)
    dependency_delta[name]={'upstream_AST_sha256':sha(dump(old_node).encode()),'current_AST_sha256':sha(dump(new_node).encode()),
                             'upstream_line':old_node.lineno,'current_line':new_node.lineno,'body':'UNCHANGED; consumed bindings below changed'}
for name in ['_SOURCES','_FUNCTIONS']:
    old_node,new_node=declaration(up_app,name),declaration(current_app,name)
    assert dump(old_node)!=dump(new_node)
    dependency_delta[name]={'upstream_AST_sha256':sha(dump(old_node).encode()),'current_AST_sha256':sha(dump(new_node).encode()),
                            'upstream_line':old_node.lineno,'current_line':new_node.lineno,
                            'upstream_source':ast.get_source_segment(up_app.decode('utf-8'),old_node),
                            'current_source':ast.get_source_segment(current_app.decode('utf-8'),new_node)}
old_guard=funcs(up_security)['http_source_declarations']; new_guard=funcs(current_security)['http_source_declarations']
assert dump(old_guard)!=dump(new_guard)
dependency_delta['security.http_source_declarations']={'upstream_AST_sha256':sha(dump(old_guard).encode()),'current_AST_sha256':sha(dump(new_guard).encode()),
    'upstream_line':old_guard.lineno,'current_line':new_guard.lineno,
    'actual_change':'Before header donor, now checks original WRITE body, paired_write closure identity/cardinality and exact original cell; emptycell becomes original CustodyHeldError. Existing JSON/header source checks retained.'}
ctor_reason=('Concrete expanded constructor dependency: _initialize_safe_response body and _sources body unchanged, '
             'but _sources consumes expanded original _SOURCES/_FUNCTIONS (paired_write/Core.disable/core._disable_sources/HTTP._disable/_request/_disable_route) '
             'and calls original security.http_source_declarations whose WRITE-body/closure/cell checks were added by Disable7. '
             'The two control functions must re-establish donor0/refusal/operand-drift-before-effects and healthy restoration against that new valid source chain. '
             'Their previous988 pass is source72c only; this is a concrete changed-input rerun, not blanket replay.')
for selector in ctor:
    path,name=selector.split('::'); upstream_node=funcs(up_test)[name]
    assert proofs[selector]['function_AST_sha256']==sha(dump(upstream_node).encode())
    proofs[selector].update({'membership_group':'upstream_ctor_controls_concretely_dependency_affected','reason':ctor_reason,
                             'prior_source':UPSTREAM,'prior_scope_ROOT':'98819bbeefa40616d7bc4525af2097db92e812f9cdf51582db76190b21e27259'})
remaining_count=sum(proofs[s]['literal_cases'] for s in remaining)
ctor_count=sum(proofs[s]['literal_cases'] for s in ctor)
combined_count=sum(proofs[s]['literal_cases'] for s in combined)
assert len(remaining)==44 and remaining_count==139
assert len(ctor)==2 and ctor_count==3
assert len(combined)==46 and combined_count==142
after=capture()
assert before==after
assert {p:(W/p).read_bytes() for p in raws}==raws
arrays={'REMAINING139_SELECTORS.json':remaining,'CTOR_AFFECTED3_SELECTORS.json':ctor,'COMBINED142_SELECTORS.json':combined}
serialized={name:(json.dumps(value,indent=2)+'\n').encode('utf-8') for name,value in arrays.items()}
record={'format':'p6.disable.composed-source9.remaining-preparation.v1','utc':datetime.now(timezone.utc).isoformat(),
        'status':'AST_SOURCE_INPUT_QUALIFIED142_PREPARATION_ONLY_RUNTIME_HOLD_WAIT_ROOT_RELEASE',
        'source_head':HEAD,'source_tree':TREE,'source_count':2543,
        'source9_checkpoint_sha256':sha(cp_path.read_bytes()),'source9_independent_C0_sha256':sha(review_path.read_bytes()),
        'current_PG':{'sha256':sha(pg_path.read_bytes()),'exit':0,'affected_paths':len(pg['actual_affected_paths']),'all2543_RAW_Git_index_before_after_exact':True},
        'arrays':{name:{'sha256':sha(serialized[name]),'plain_functions':len(values),'literal_cases':sum(proofs[s]['literal_cases'] for s in values),'schema':'list[str]','unique':True} for name,values in arrays.items()},
        'membership':{'remaining139_exact_old_array_order':True,'old139_catalogue_sha256':sha(old_path.read_bytes()),'old139_plain_array_sha256':sha(old_selectors_path.read_bytes()),
                      'source7_catalogue_sha256':sha(catalogue_path.read_bytes()),'old_union45fn140_minus_current_healthy1':True,
                      'ctor3_disjoint_from139':True,'combined_disjoint_from_current_first3':True,
                      'excluded_current3':current3,'exclusion_basis':'Current75a source40c actual3PASS/CLEAN, not borrowed old666/72c evidence'},
        'per_selector_AST_literal_parameter_membership':proofs,'ctor_inclusion_concrete_source_cause':ctor_reason,'dependency_delta':dependency_delta,
        'literal_reserved_request_absent_all_selected_test_files':True,'actuals_separate_original_sources':actuals,
        'before':before,'after':after,'all_captured_source9_effective6_tools_Git_metadata_receipts_inputs_before_after_exact':True,
        'effective_owner':'Same qualified e9b04/1a1fed sixplan/amendments; L12/B11 Phase6 basic consumer, P9/P17 unchanged. Real signins/Kimi/account probes blocked P7/P8.',
        'runtime_authorized':False,'runtime_executed':False,'pytest_product_imports_Docker_router_native_network':False,
        'no_replay':'No currenthealthy1/global2 repeat, no blanket passed-work replay; ctor3 concretely affected by new declaring chain. Original139 body/data AST fixed. No synthesized passedIDs or aggregate across666/72c/40c.',
        'old_whole_NORMAL66':'f8 RED12608PASS2FAIL/CLEAN/BSTOP unchanged, never upgraded by these diagnostics',
        'phase_default_native_cohort_IR_gates_verifiedmerge_release_deploy':'OPEN; Root separate actual-scope release required before execution',
        'protected_name':'bootstrap absent from source metadata; no physical stat/read/hash',
        'writes':'Only QUALIFICATION.json and three plain selector arrays under this ignored canonical preparation folder; no source/Git/index/HF/main edits'}
N.mkdir()
for name,raw in serialized.items(): (N/name).write_bytes(raw)
(N/'QUALIFICATION.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert {p:sha((W/p).read_bytes()) for p in cp['sources']}==cp['sources']
assert not text('status','--porcelain=v1')
print(json.dumps({'qualification_sha256':sha((N/'QUALIFICATION.json').read_bytes()),'arrays':record['arrays'],
                  'ctor_concrete_input_impact':True,'source_Git_HF_unchanged':True,'runtime_executed':False},indent=2))
