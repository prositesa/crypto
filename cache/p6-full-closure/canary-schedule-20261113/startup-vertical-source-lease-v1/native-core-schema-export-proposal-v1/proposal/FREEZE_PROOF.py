from pathlib import Path
from datetime import datetime,timezone
import ast,base64,difflib,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1';P=E/'proposal';F=P/'freeze-v1';F.mkdir(exist_ok=False)
def sha(x):return hashlib.sha256(x).hexdigest()
def readjson(p):return json.loads(p.read_text(encoding='utf-8'))
claimraw=(E/'root-before-cache-edit-claim-v1/CLAIM.json').read_bytes();assert sha(claimraw)=='cc5f5e49e6a1af0345c4977b8170d41a5d2e341068f11f2e7ea62da8d89eb299';claim=json.loads(claimraw)
pre=readjson(E/'preflight/BEFORE.json');supp=readjson(E/'preflight/BEFORE_SUPPLEMENT.json');census=readjson(P/'FUNCTION_CENSUS.json')
scope=set(claim['source5_before'])|set(claim['test6_before'])|set(claim['finite_companion4_before']);meta=set(supp['Meta_metadata10_public_paths']);paths=sorted(scope|meta)
assert len(scope)==15 and len(paths)==20
actual={p.relative_to(P/'target').as_posix() for p in (P/'target').rglob('*') if p.is_file()};assert actual==set(paths),actual^set(paths)
metadata=subprocess.run(['git','ls-tree',claim['base']['HEAD'],'--',*paths],cwd=R,capture_output=True,check=True).stdout.decode('utf-8').splitlines();oids={}
for line in metadata:
    info,name=line.split('\t',1);mode,kind,oid=info.split();assert kind=='blob' and not oid.startswith('007735');oids[name]={'mode':mode,'oid':oid}
base={};dep={};target={};snapshots={}
for name in paths:
    candidate=P/'base'/name
    if not candidate.exists():candidate=E/'preflight/before/P5_owner'/name
    if name in oids:
        assert candidate.exists(),name;base[name]=candidate.read_bytes()
    else:
        assert name in {'src/trader/store/market_schema.py','src/trader/store/migrations/0005_market.sql','tests/unit/store/test_market_schema.py'};base[name]=None
    d=P/'dependency/target'/name;dep[name]=d.read_bytes() if d.exists() else base[name]
    target[name]=(P/'target'/name).read_bytes()
    snapshots[name]={}
    for label,data in [('base',base[name]),('dependency',dep[name]),('target',target[name])]:
        snapshots[name][label]=None if data is None else {'sha256':sha(data),'bytes':len(data)}
        if data is not None:
            out=F/label/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data)
    if name in scope:
        pin=(claim['source5_before']|claim['test6_before']|claim['finite_companion4_before'])[name];assert sha(base[name])==pin['sha256'];assert oids[name]['oid']==pin['index_oid']
def inverse_pair(old,new):
    a=old or b'';b=new or b'';prefix=0
    for x,y in zip(a,b):
        if x!=y:break
        prefix+=1
    suffix=0
    while suffix<min(len(a)-prefix,len(b)-prefix) and a[len(a)-suffix-1]==b[len(b)-suffix-1]:suffix+=1
    ar=a[prefix:len(a)-suffix if suffix else len(a)];br=b[prefix:len(b)-suffix if suffix else len(b)]
    forward=a[:prefix]+br+(a[len(a)-suffix:] if suffix else b'');back=b[:prefix]+ar+(b[len(b)-suffix:] if suffix else b'')
    assert forward==b and back==a
    return {'before_absent':old is None,'after_absent':new is None,'before_sha256':None if old is None else sha(old),'after_sha256':None if new is None else sha(new),'prefix_bytes':prefix,'suffix_bytes':suffix,'before_segment_b64':base64.b64encode(ar).decode('ascii'),'after_segment_b64':base64.b64encode(br).decode('ascii'),'forward_inverse_exact':True}
def asthash(raw):return None if raw is None else sha(ast.dump(ast.parse(raw.decode('utf-8')),include_attributes=False).encode('utf-8'))
boundaries={}
for label,left,right in [('P5_TO_METADATA_PLANNED',base,dep),('METADATA_TO_CORE_PROPOSAL',dep,target),('P5_TO_COMPOSED_PROPOSAL',base,target)]:
    edits={};patch=[]
    for name in paths:
        a,b=left[name],right[name];edit=inverse_pair(a,b)
        if name.endswith('.py'):
            edit['before_AST_sha256']=asthash(a);edit['after_AST_sha256']=asthash(b)
            restored=(b or b'')[:edit['prefix_bytes']]+base64.b64decode(edit['before_segment_b64'])+((b or b'')[len(b or b'')-edit['suffix_bytes']:] if edit['suffix_bytes'] else b'')
            assert asthash(restored if a is not None else None)==asthash(a);edit['whole_module_AST_inverse_exact']=True
        edits[name]=edit
        if a==b:continue
        for line in difflib.unified_diff((a or b'').decode('utf-8').splitlines(keepends=True),(b or b'').decode('utf-8').splitlines(keepends=True),fromfile='/dev/null' if a is None else 'a/'+name,tofile='/dev/null' if b is None else 'b/'+name,n=3):
            patch.append(line if line.endswith('\n') else line+'\n\\ No newline at end of file\n')
    (F/(label+'.BYTE_PATCH.json')).write_text(json.dumps(edits,indent=2)+'\n',encoding='utf-8')
    (F/(label+'.patch')).write_text(''.join(patch),encoding='utf-8',newline='')
    boundaries[label]={'changed_files':[n for n in paths if left[n]!=right[n]],'all20_byte_forward_inverse':True,'all_python_whole_AST_inverse':True,'structured_patch_sha256':sha((F/(label+'.BYTE_PATCH.json')).read_bytes()),'contextual_patch_sha256':sha((F/(label+'.patch')).read_bytes())}
assert len(boundaries['P5_TO_METADATA_PLANNED']['changed_files'])==7
assert len(boundaries['METADATA_TO_CORE_PROPOSAL']['changed_files'])==12
for name in ['src/trader/sys/service/app.py','tests/unit/service/test_app.py','tests/unit/store/test_execution_runtime.py']:assert base[name]==dep[name]==target[name]
allowed={
'src/trader/store/runtime.py':{'ExecutionStoreRuntime.__init__','ExecutionStoreRuntime.market_schema_fact','ExecutionStoreRuntime.close'},
'src/trader/sys/service/admin_reads.py':{'StoreAdminReads.__init__','StoreAdminReads._read','StoreAdminReads.read'},
'src/trader/sys/service/admin_composition.py':{'compose_admin','_AdminLifetime.__init__','_AdminLifetime._prepare','_AdminLifetime._prepare.initial_snapshot','_AdminLifetime._prepare.open_safety','_AdminLifetime._retire'},
'src/trader_domain/admin_wire.py':{'peer_may'},
'tests/unit/service/test_admin_wire.py':{'test_the_verb_list_is_pinned_to_4_3_as_amended','test_the_peer_matrix_is_exact'},
}
for name,row in census['functions'].items():assert set(row['old_changed'])==allowed.get(name,set()),(name,list(row['old_changed']))
assert census['old_test6_direct_count']==84 and census['new_direct_testfunctions']==18 and census['new_literal_cases']==78 and not census['new_dynamic_case_functions']
assert census['reserved_request_absent']
def named(tree,name):return next(n for n in tree.body if isinstance(n,(ast.Assign,ast.AnnAssign,ast.ClassDef)) and (isinstance(n,ast.ClassDef) and n.name==name or isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==name or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets)))
oldmig=ast.parse(base['src/trader/store/migrate.py'].decode());newmig=ast.parse(target['src/trader/store/migrate.py'].decode())
oldmap=named(oldmig,'_MIGRATIONS').value;newmap=named(newmig,'_MIGRATIONS').value
oldentries={ast.literal_eval(k):ast.dump(v,include_attributes=False) for k,v in zip(oldmap.keys,oldmap.values,strict=True)};newentries={ast.literal_eval(k):ast.dump(v,include_attributes=False) for k,v in zip(newmap.keys,newmap.values,strict=True)}
assert all(newentries[k]==v for k,v in oldentries.items());assert set(newentries)-set(oldentries)=={'market.db'}
core_versions=[ast.literal_eval(n.elts[0]) for n in newmap.values[list(ast.literal_eval(k) for k in newmap.keys).index('core.db')].elts];assert core_versions==[1,3,4,5]
wireold=ast.parse(base['tests/unit/service/test_admin_wire.py'].decode());wirenew=ast.parse(target['tests/unit/service/test_admin_wire.py'].decode());before_requests=named(wireold,'REQUESTS').value;after_requests=named(wirenew,'REQUESTS').value
assert len(before_requests.elts)==17 and len(after_requests.elts)==18
assert [ast.dump(n,include_attributes=False) for n in before_requests.elts]==[ast.dump(n,include_attributes=False) for n in after_requests.elts[:17]]
arch='tests/architecture/test_tripwires.py';assert target[arch].startswith(base[arch]);assert target['AGENTS.md'].startswith(base['AGENTS.md']);assert target['docs/spec/mistakes-ledger.md'].startswith(base['docs/spec/mistakes-ledger.md'])
for name in ['AGENTS.md','docs/spec/mistakes-ledger.md','docs/ARCHITECTURE.md']:
    addition=(P/'doc-appends'/name).read_text(encoding='utf-8').encode('utf-8');assert target[name]==dep[name]+addition,name
# Only two metadata source grammar islands may change migrate.py.
repaired=ast.parse(target['src/trader/store/migrate.py'].decode())
for symbol in ('_MIGRATIONS','SchemaKind'):
    node=named(repaired,symbol);original=named(oldmig,symbol);repaired.body[repaired.body.index(node)]=original
assert ast.dump(repaired,include_attributes=False)==ast.dump(oldmig,include_attributes=False)
static_refs={}
for name in ['static-source-r2/RESULT.json','static-changed-r1/RESULT.json','static-repaired3-final/RESULT.json','mypy-source-r1/RESULT.json','mypy-integrated9-r1/RESULT.json','mypy-integrated9-r2/RESULT.json','wire-notes.json','TYPED_INPUTS.json','TYPED_IMPORT_SUPPLEMENT.json','PURE_ARCH_RESULT_v2.json','FUNCTION_CENSUS.json','dependency/DOC_SCOPE_FINAL.json','dependency/MINIMUM_DISPOSITION.json','dependency/OVERLAY_PREPARATION.json']:
    static_refs[name]=sha((P/name).read_bytes())
mypy=readjson(P/'mypy-integrated9-r2/RESULT.json');assert mypy['exit']==0
for name,pin in mypy['target9'].items():assert sha(target[name])==pin,name
pure=readjson(P/'PURE_ARCH_RESULT_v2.json');assert all(sha(target[name])==pin for name,pin in pure['source_pins'].items());assert sha(target[arch])==pure['guard_source_sha256']
effective_current={}
for name,info in claim['effective'].items():
    raw=(R/name).read_bytes();effective_current[name]={'frozen_claim_sha256':info['sha256'],'observed_current_sha256':sha(raw),'current_exact':sha(raw)==info['sha256']}
out={'at':datetime.now(timezone.utc).isoformat(),'status':'FROZEN_CACHE_SOURCE_ONLY_PROOF_NOT_PHYSICAL_INTEGRATION_OR_RUNTIME_ACCEPTANCE','claim_sha256':sha(claimraw),'frozen_P5_base':claim['base'],'frozen_Meta':'e557f36fce496a8794a92ed7bc369de6d5edb917','paths20':snapshots,'boundaries':boundaries,'old_function_scope':{'all_common_function_changes_exact_allowlist':True,'test6_old84_direct':84,'old82_direct_testbodies_byte_AST_held':True,'wire2_minimal_list_matrix_companions_only':True,'old17_request_payload_AST_prefix_exact':True,'current_CORE_registry_exact_1_3_4_5_preserved':True,'migrate_only_MARKET_grammar_islands_inverse':True,'whole_oldARCH_prefix_byteheld':True,'app_testapp_runtimeunit_wholebyteheld':True,'R17_provider_completion_health_constructor_collector_outside_explicit_Meta_ctor_fields_held':True},'new_literals':{'direct_testfunctions':18,'cases':78,'reserved_request_absent':True,'runtime':'ALL_UNRUN; old dynamic AdminVerb/REQUESTS affected collection alsoUNRUN'},'static_evidence_sha256':static_refs,'effective_current':effective_current,'remaining_design_JOIN_OPEN':['Meta startup versus currentP5 retained native startup conflicts remain unapplied; app/test_app originalbyteheld, explicit fixture startup does not prove default integration.','Native relative APIs provide one outer result deadline plus retained cleanup, not invented absolute physical worker budget.','Module-completion operation witnesses cover qualified Core/service path; no declaring-export/allheap/standalone-origin claim.','Protected deployment/template aliases007735 unread; no fullsource/IMAGE/gate/native/default/fullPhase acceptance.'],'limitations':'No physical source/index/HF/PR/branch edits; all20 snapshots/patches here are local ignored cache derivatives only. Independent P5 review and exact future sourcelease/currentdependencies/currentPG/native/default/gates remain required. No productimports/pytest/PG/Docker/build/SSH/network/nativeRoot/router/LIVE. Last Root sync73287TERMINAL1LOCK_HELD; no mirrorcredit.'}
(F/'SOURCE_PROOF.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({'proof':str(F/'SOURCE_PROOF.json'),'sha256':sha((F/'SOURCE_PROOF.json').read_bytes()),'files':len(paths),'boundaries':{k:len(v['changed_files']) for k,v in boundaries.items()},'oldtestfunctions':84,'newfunctions':18,'newliteralcases':78,'effective_current_all_exact':all(x['current_exact'] for x in effective_current.values())},indent=2))
