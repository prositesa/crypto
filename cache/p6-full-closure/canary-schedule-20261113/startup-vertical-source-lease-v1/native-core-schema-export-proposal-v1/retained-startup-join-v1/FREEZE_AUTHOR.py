from pathlib import Path
from datetime import datetime,timezone
import ast,hashlib,json,sys
R=Path('C:/Users/NSDAA/CRYPTO');J=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/retained-startup-join-v1';A=J/'author-v1';F=J.parent/'proposal/freeze-v1';O=A/sys.argv[1];O.mkdir()
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(path):return {'path':str(path),'sha256':sha(path.read_bytes())}
def put(name,data):
    p=O/name;p.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8');return pin(p)
def frozen(source,relative):
    raw=source.read_bytes();dest=O/relative;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw);return pin(dest)
lease=json.loads((A/'LEASE.json').read_text(encoding='utf-8'));proof=json.loads((A/'proof-v5/SOURCE_PROOF.json').read_text(encoding='utf-8'))
assert json.loads((A/'static-current-r1/RESULT.json').read_text(encoding='utf-8'))['exit']==0
targets={};bases={}
for name,expected in lease['exact_cache_paths_before_sha256'].items():
    assert sha((A/'base'/name).read_bytes())==expected
    assert sha((R/'.claude/worktrees/wf_716d3a0b-6d1-1'/name).read_bytes())==expected
    assert sha((A/'target'/name).read_bytes())==proof['source3'][name]['after_sha256']
    targets[name]=frozen(A/'target'/name,'target/'+name);bases[name]=frozen(A/'base'/name,'base/'+name)
deps={}
for name,expected in json.loads((A/'static-current-r1/RESULT.json').read_text(encoding='utf-8'))['before_after5'].items():
    assert sha((R/'.claude/worktrees/wf_716d3a0b-6d1-1'/name).read_bytes())==expected
    deps[name]=frozen(A/'dependency-current'/name,'dependency-current/'+name)
old_manifest=json.loads((F/'MANIFEST.json').read_text(encoding='utf-8'))
old20={}
for name,stages in old_manifest['snapshots20'].items():
    actual=sha((F/'target'/name).read_bytes());assert actual==stages['target']['sha256'];old20[name]=actual
held={}
for name in ('src/trader/sys/service/app.py','tests/unit/service/test_app.py','tests/unit/store/test_execution_runtime.py'):
    raw=(J/'before/currentP5'/name).read_bytes();assert sha(raw)==old20[name];assert (A/'typed_inputs'/name).read_bytes()==raw
    held[name]=sha(raw)
effective=json.loads((J/'METADATA_START.json').read_text(encoding='utf-8'))['effective']
for name,row in effective.items():
    if name=='docs/spec/readme-answers.md':
        qualification=json.loads((A/'effective-current/QUALIFICATION.json').read_text(encoding='utf-8'))
        assert sha((R/name).read_bytes())==qualification['after_sha256']
        row['current_after_sha256']=qualification['after_sha256'];row['drift_qualification']=pin(A/'effective-current/QUALIFICATION.json')
    else:assert sha((R/name).read_bytes())==row['current_sha256'],(name,'changed effective input')
evidence={}
for relative in ('proof-v5/SOURCE_PROOF.json','proof-v5/WHOLE_BYTE_INVERSES.json','static-r2/RESULT.json','static-r3/RESULT.json','static-r4/RESULT.json','static-current-r1/RESULT.json'):
    evidence[relative]=frozen(A/relative,'evidence/'+relative)
for name in lease['exact_cache_paths_before_sha256']:
    relative='proof-v5/'+name.replace('/','_')+'.patch'
    short={'src/trader/store/runtime.py':'runtime.patch','src/trader/sys/service/execution_bootstrap.py':'bootstrap.patch','tests/unit/service/test_production_execution_inputs.py':'test.patch'}[name]
    evidence[relative]=frozen(A/relative,'patches/'+short)
failure_history=[
{'step':'BEGIN_AUTHOR','result':'REFUSED before target write','reason':'R16 import context differed; exact current contextual imports composed without whole-file transplant'},
{'step':'CONTINUE_AUTHOR first','result':'REFUSED before target write','reason':'Explicit CRLF anchor on LF bytes; corrected helper preserves actual LF'},
{'step':'static-r1','result':'Ruff test RED7; source2 PASS','reason':'collapsible if/composite assertions/blind catch; minimal repair only; original logs retained'},
{'step':'static-r2','result':'Mypy RED1','reason':'unreachable after negative workers_retired cached assertion; changed actual assertion to original preflight physical_reaped'},
{'step':'proof-v1-v4','result':'REFUSED','reason':'Proof whitelist initially omitted original market_schema_fact replacement and collector skipped definitions nested under if. Fixed proof description/traversal, no product waiver. source3 old body census now exact.'},
{'step':'static-r3 repeated directory','result':'REFUSED before run','reason':'mkdir preserved existing result; separate r4 used for test cleanup repair'},
{'step':'empty apply_patch/read typo','result':'REFUSED no write','reason':'one empty helper hunk and one optional wrong read path; no product effect; tool outputs retained'},
{'step':'freeze-v1','result':'REFUSED before checkpoint','reason':'Current readme changed after preflight; exactraw and normalized append delta qualified under effective-current. No source/static changes or acceptance waiver.'},
{'step':'freeze-v2','result':'REFUSED before checkpoint','reason':'Windows output pathname too long for verbose patch name; source/evidence retained. Use short patch filenames in immutable package without changing payload.'},
]
hist=put('FAILURE_HISTORY.json',failure_history)
test='tests/unit/service/test_production_execution_inputs.py'
affected=[name for name in proof['old4tests_byte_AST_held'] if name.startswith('test_') and ('preflight' in name or 'service_pending' in name)]
plan=put('AFFECTED_SELECTORS.json',{
    'new5_ALL_UNRUN':proof['actual_selectors_new'],
    'old4_raw_AST_held':proof['old4tests_byte_AST_held'],
    'concretely_affected_retained_startup_existing':[test+'::'+name for name in affected],
    'existing_default_native_fullflow':'tests/unit/service/test_app.py::test_native_default_public_reads_survive_missing_execution_without_effect_authority (3 original literals; app/test_app unchanged, behaviour changes because defaultprepare now opens actualMarket)',
    'other_existing_affected':'Review current constructor/source capsule dependencies and Admin factory default startup vs new Runtime and retained bootstrap before expensive gates. Root chooses failed/new/concretely affected exact scope; no whole46/native44 automatic replay.',
    'literal_reserved_request':proof['literal_parametrize'],
    'scope':'AST selectors only. No collection/runtime/native execution claimed.'})
manifest=put('MANIFEST.json',{
    'at':datetime.now(timezone.utc).isoformat(),'status':'FROZEN_CURRENT_P5_META_RETAINED_STARTUP_CACHE_PROPOSAL3_SOURCE_ONLY',
    'lease':pin(A/'LEASE.json'),'preflight':pin(J/'PRE_EDIT_PREFLIGHT.json'),'source_basis':{'original_product':'728eb914894c75f79c0d9c050ecfb8d3e88b5c27','Root_current_metadata_carrier':'878034bf6824dd666333eb283c92d1c145c139f0','source3_physical_unchanged':True},
    'base3':bases,'target3':targets,'current_dependency5':deps,'old20_readonly_targets_verified':old20,'held3':held,'effective6':effective,
    'static':'AST/Ruff/format exact3 PASS; strict Mypy exact3 PASS after current5overlay; cached historical closure retained for remaining named dependencies. No full current tree acceptance.',
    'evidence':evidence,'failure_history':hist,'selectors':plan,
    'proof_scope':'Wholebyte+AST inverse source3; all original test4 raw/AST held +new5; originalR16 helper bodies byteheld; original runtime changed only __init__/market_schema_fact/close per minimal reviewed Meta dependency, bootstrap prepare only. 6 causal AST mutants rejected; no product execution.',
    'remaining':['Independent current composition review','Root physical ownership/integration claim and current closure qualification','Actual new/affected retained/default native runtime tests','Current whole5/6 acceptance gates/merges/release'],
    'design_limits':['Meta genuine owner is S1 prerequisite, not a dependency on Root export or a financial readiness claim.','Midflight revocation retains actual nativework; does not promise physical cancellation at logical revocation.','No actual AdminServerFactory call in new direct-reader test; original app/test_app default flow stays concretely affected and UNRUN.','New badpath test checks actual primary refusal and physical retirement; combined primary+cleanup injected failures remain inherited original Meta controls, not new observed runtime proof.'],
    'no_physical_or_oldfreeze_edits':True,'no_runtime_native_productimports_git_network':True})
cp=put('CHECKPOINT.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'SOURCE3_CACHE_FROZEN_RETURNED_TO_ROOT_REVIEW_AND_PHYSICAL_CUSTODY','manifest':manifest,'source3':targets,'proof':evidence['proof-v5/SOURCE_PROOF.json'],'static_current':evidence['static-current-r1/RESULT.json'],'prior_immutable_CP':pin(F/'CHECKPOINT.json'),'old_review':pin(J.parent/'independent-review-v1/SOURCE_REVIEW.json'),'acceptance':'Source-only proposed join; phase5/6/default native/gates OPEN; no more author edits until exact review repair claim.'})
print(json.dumps({'checkpoint':cp,'manifest':manifest,'targets':targets,'selectors':plan},indent=2))
