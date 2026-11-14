from pathlib import Path
import ast,datetime,hashlib,json
B=Path(__file__).parent
R=B/'candidate-source-review-r2'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
proof_path=B/'SOURCE_REVIEW_R2_FINAL_SCOPE_PROOF.json'
proof=json.loads(proof_path.read_text(encoding='utf-8'))
assert proof['status']=='PASS'
r1_path=B/'SOURCE_FREEZE_NATIVE_OWNED_S5_R1.json'
r1=json.loads(r1_path.read_text(encoding='utf-8'))
records=[*B.glob('NATIVE_OWNED_RELOCATION_CONFIGURED_STATIC*.json'),B/'LOWER_PFS_SOURCE_CONTROLS_STATIC6.json',B/'SOURCE_REVIEW_R2_CONFIGURED_STATIC2.json',B/'SOURCE_REVIEW_R2_FORMAT_IDENTITY_GAP_CHECK.json']
passes={}
for path in records:
 for row in json.loads(path.read_text(encoding='utf-8')):
  if row.get('exit')==0:
   passes[row['logical'],row['sha256'],row['action']]={'record':path.name,'record_sha256':sha(path),'exit':0}
files=[]
selectors=[]
for row in proof['rows']:
 rel=row['logical'];assert sha(R/rel)==row['candidate_sha256']
 entry=dict(row)
 entry['R1_sha256']=next(x['candidate_sha256'] for x in r1['files'] if x['logical']==rel)
 entry['R1_bytes_unchanged']=entry['R1_sha256']==entry['candidate_sha256']
 if row['changed']:
  entry['configured_static']={}
  for action in ['check','format']:
   key=rel,row['candidate_sha256'],action;assert key in passes,('MISSING_EXACT_STATIC_PASS',key)
   entry['configured_static'][action]=passes[key]
 else:entry['configured_static']='Entire original RAW bytes unchanged; no new check credit inferred'
 files.append(entry)
 if not rel.startswith('tests/') or not row['changed']:continue
 tree=ast.parse((R/rel).read_text(encoding='utf-8'))
 before=ast.parse((B/'original'/rel).read_text(encoding='utf-8'))
 old={n.name for n in before.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
 for node in tree.body:
  if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) or not node.name.startswith('test_'):continue
  if node.name in old and node.name not in row['explicit_changed_old_functions']:continue
  params=[]
  for dec in node.decorator_list:
   if not isinstance(dec,ast.Call) or not isinstance(dec.func,ast.Attribute) or dec.func.attr!='parametrize':continue
   names=ast.literal_eval(dec.args[0])
   names=[x.strip() for x in names.split(',')] if isinstance(names,str) else names
   assert 'request' not in names,('RESERVED_PARAMETRIZE',rel,node.name)
   try:values_count=len(ast.literal_eval(dec.args[1]))
   except (ValueError,TypeError):values_count=None
   params.append({'names':names,'literal_values_count':values_count,'values_AST':ast.unparse(dec.args[1]),'ids_AST':next((ast.unparse(k.value) for k in dec.keywords if k.arg=='ids'),None)})
  selectors.append({'selector':rel+'::'+node.name,'literal_parametrize':params,'runtime':'UNRUN'})
delivery=B/'delivery-native-owned-s5-r2'
assert not delivery.exists(),'REFUSE_OVERWRITE_IMMUTABLE_DELIVERY'
for row in files:
 p=delivery/row['logical'];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((R/row['logical']).read_bytes());assert sha(p)==row['candidate_sha256']
ledger={
 'status':'SOURCE_STATIC_ONLY_REVIEW_TYPE_RUNTIME_OPEN','utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'baseline':{'R1_freeze':r1_path.name,'sha256':sha(r1_path),'disposition':'Historical SOURCE review OPEN2 retained; no R1 type/runtime pass'},
 'source_actions':[
 'Root withdrew full OLD RiskCollector._instrument factory relocation7753 as superseded/unimplemented; no method move authored',
 'Restore ENTIRE original risk.inputs and original test_collector; Durable RuntimeInputs stays ENTIRE original. All three RAW SHA verified, no automatic lower refresh seam remains',
 'In ONLY NEW Native selector factory retain defining actual gateway+Fn7; authenticate retained current and gateway metadata before invoking held gateway; never dynamically invoke mutable Native gateway alias',
 'Remove ONLY obsolete NEW quotes._pending assertion; original closure-scope retirement/cancellation controls remain',
 'NEW cache tests explicitly refresh genuine actual Source/Hub before original Collector. Added one genuine held-selector Native gateway alias donor0/refusal/restoration scenario; no automatic lower/default/factory claim',
 'Configured Ruff/format exact changed3 PASS; reuse exact-byte prior configured static only for unchanged PFS/Service/architecture',
 'Compile/AST only; original 821 function bodies RAW+AST exact, explicit old Service/census/architecture integration changes projected separately; all9 whole RAW inverse exact'
 ],
 'commands':[
 {'argv':['C:/Python314/python.exe','-I',str(B/'check_source_review_r2.py')],'exit':1,'evidence':'SOURCE_REVIEW_R2_CONFIGURED_STATIC1.json','scope':'New line lengths/format only'},
 {'argv':['C:/Python314/python.exe','-I',str(B/'check_source_review_r2_static2.py')],'exit':0,'evidence':'SOURCE_REVIEW_R2_CONFIGURED_STATIC2.json'},
 {'argv':['C:/Python314/python.exe','-I',str(B/'prove_native_owned_source_review_r2.py')],'exit':0,'evidence':proof_path.name},
 {'argv':['C:/Python314/python.exe','-I',str(B/'freeze_native_owned_source_review_r2.py')],'exit':0,'scope':'This immutable packet/delivery only'}
 ],
 'preserved_preparations':[
 'SOURCE_REVIEW_R2_STATIC_PREPARATION_FAIL1: guessed W/.venv path absent; WinError2 before Ruff launch. Canonical prior interpreter R/.venv restored, no source effect',
 'Bounded read preparation used nonexistent trader/domain path instead of actual trader_domain; corrected by rg --files. No source/product operation',
 'Freeze preparation refused historical pre-format input SHAs as final-byte proof; only exact missing format --check3 ran, no lint/source mutation',
 'STATIC1 RED E501/format preserved with exact source archive; equivalent wholemodule-AST format correction recorded in SOURCE_REVIEW_R2_FORMAT_AST',
 'All historical R1 static/preparation/review failures and rejected original-method relocation proposal retained, never accepted'
 ],
 'evidence':{p.name:sha(p) for p in [B/'SOURCE_REVIEW_R2_CONFIGURED_STATIC1.json',B/'SOURCE_REVIEW_R2_CONFIGURED_STATIC2.json',B/'SOURCE_REVIEW_R2_FORMAT_AST.json',B/'SOURCE_REVIEW_R2_STATIC_PREPARATION_FAIL1.json',B/'SOURCE_REVIEW_R2_FREEZE_PREPARATION_FAIL1.json',B/'SOURCE_REVIEW_R2_FORMAT_IDENTITY_GAP_CHECK.json',proof_path,B/'SOURCE_REVIEW_R2_FINAL.patch']},
 'forbidden_actions':{'W_physical_Git_HANDOFF':0,'Mypy':0,'product_imports_pytest_runtime':0,'Docker_SSH_Router_API':0,'old_method_moves_new_issuer_registry_financial_role':0}
}
ledger_path=B/'SOURCE_REVIEW_R2_ACTION_LEDGER.json';ledger_path.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
packet={
 'status':'IMMUTABLE_CACHE_COMPONENT_SOURCE_STATIC_ONLY_REVIEW_TYPE_RUNTIME_OPEN','utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'delivery':str(delivery),'files':files,'scope_counts':{'records':len(files),'changed_from_original':sum(x['changed'] for x in files),'entire_original_RAW':sum(not x['changed'] for x in files),'retained_component_paths':7,'additional_full_RAW_restores':2},
 'R1_historical_freeze':{'path':str(r1_path),'sha256':sha(r1_path)},
 'proof':{'path':str(proof_path),'sha256':sha(proof_path),'script_sha256':sha(B/'prove_native_owned_source_review_r2.py')},
 'patch':{'path':str(B/'SOURCE_REVIEW_R2_FINAL.patch'),'sha256':sha(B/'SOURCE_REVIEW_R2_FINAL.patch')},
 'ledger':{'path':str(ledger_path),'sha256':sha(ledger_path)},
 'claims':['c0682a73552d382f3553c0231a08ce241e7ba639bd5449946be2934ae4cb8447','dc13df21427115c427220403c745ecf541393df52e7cf31956d6720455d76c4a','12608006d3bac501c908b353ce684a1bf76e22ee51356562ef8d97ca78b3f875'],
 'Native_base_d877':'d8770d6a7096fdf53cc9b7996602a65bdc865718e88ff802c5ca26e9d8e56beb',
 'bounded_R2_repair':'QUOTE-DISPATCH-01: lower branch removed via entire original restore; held defining Native gateway Fn7 authenticated before callback. NEW obsolete _pending assertion removed, genuine original closure-scope retirement remains. No self-review acceptance inferred.',
 'selector_guard':'Current Fn7 and actual defining gateway Fn7 checked before held gateway; callback runs existing _observed_source -> canonical issued Source -> original Native census. Genuine alias donor0/restoration control is source authored/runtimeUNRUN.',
 'worlds':'Durable RuntimeInputs and risk.inputs entirely original; no PAPER cache borrow/financial injection. Component is genuine PAPER cache+Service only. NEW tests manually refresh actual Source before original Collector and assert cache DATA only.',
 'source_peer_required':{'freeze':'792635b9861ab3b58aa5faf2167b40a37230309a2afa5be1f342f11f8fd14d3a','postcondition':'Actual original Source validator -> quote statistics source check -> already-censed defining Hub/state view metadata before getter selection. Context alone is not grant. Must qualify exact peer integration/type/runtime; no acceptance from frozen candidate.'},
 'old_functions_RAW_AST_exact':proof['old_functions_RAW_AST_exact'],'old_changes':'Per-file explicit declarations/projections in proof; original Service _start allowed integration remains changed, never blanket RAW exact',
 'literal_selectors_AST_only_runtime_UNRUN':selectors,
 'next_required':'Root independent R2 delta review reusing R1 fullgraph evidence, then explicit fresh-context canonical Mypy release on actual changed6 with paired prerequisite context; no job from this author until release. Root actual Linux runtime/architecture/full gates follow.',
 'Mypy_target_candidates':[x['logical'] for x in files if x['changed']],
 'still_OPEN':[
 'Independent integrated source/control R2 delta review; historical IR616ed OPEN2 not relabelled',
 'Root-released canonical typing on fresh real W plus exact dependency overlay; no type check performed for R1 or R2',
 'All actual Linux component controls/architecture/full phase acceptance on these bytes UNRUN',
 'OLD MarketQuote/RepositoryClock formatting/clock pre-first-PFS independent origin remains explicit review debt, not granted by late matching metadata',
 'Genuine production PAPER PreviewSource/RiskCollector factory with async refresh orchestration is Root-owned OPEN; lower Collector/default end-to-end integration removed',
 'Actual PAPER guard/account producers and ages remain Root-owned OPEN; no TTL/age/deadline/funding/financial limit relaxation',
 'Phase5/full gate/review/verified merge/release acceptance OPEN'
 ],
 'no_authority_change':'No loader/frame/source-reading machinery, caller checker, registry/public issuer, financial role or financial/Root/retirement deadline change; original Source5/journal4/economic5/Native9-10-4-8 preserved',
}
p=B/'SOURCE_FREEZE_NATIVE_OWNED_S5_R2.json';assert not p.exists(),'REFUSE_OVERWRITE_FREEZE';p.write_text(json.dumps(packet,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print('FREEZE',sha(p));print('PATH',p);print('DELIVERY',delivery);print('FILES',len(files),'CHANGED',sum(x['changed'] for x in files),'SELECTORS',len(selectors));print('LEDGER',sha(ledger_path))
