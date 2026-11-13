from pathlib import Path
import ast,dataclasses,hashlib,json,collections
E=Path(__file__).parent;W=Path(r'\\?\C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_716d3a0b-6d1-1')
files=('src/trader/risk/native_paper.py','src/trader/store/repos/paper.py')
sources=W/'tests/architecture/rules/sources.py';hyg=W/'tests/architecture/rules/hygiene.py'
sb,hb=sources.read_bytes(),hyg.read_bytes();st,ht=ast.parse(sb.decode('utf-8')),ast.parse(hb.decode('utf-8'))
structs=[n for n in st.body if isinstance(n,ast.ClassDef)and n.name in {'Violation','Resolver'}];assert len(structs)==2
constants={'MUTABLE_CONSTRUCTORS','MUTABLE_DISPLAYS','EXEMPT_MODULE_NAMES','MUTATING_METHODS','_WORK_STATEMENTS'}
functions={'_is_main_guard','_is_container_display','_is_empty_or_constructed','_bound_names','_module_containers','_locally_bound','_mutated_names','_mutated_name','_statement_findings','scan_import_time_state'}
selected=[n for n in ht.body if(isinstance(n,ast.FunctionDef)and n.name in functions)or(isinstance(n,ast.Assign)and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)and n.targets[0].id in constants)]
assert len(selected)==len(constants)+len(functions)
assert not any(isinstance(n,(ast.Import,ast.ImportFrom))for top in structs+selected for n in ast.walk(top))
ns={'__name__':'__main__','ast':ast,'dataclass':dataclasses.dataclass};exec(compile(ast.Module(body=structs+selected,type_ignores=[]),'<retained-pure-AST-HYG-definitions>','exec'),ns)
rows={}
for prefix in('original','candidate'):
 rows[prefix]=[dataclasses.asdict(v)for name in files for v in ns['scan_import_time_state'](ast.parse((E/prefix/name).read_text(encoding='utf-8')),name)]
keys=lambda values:collections.Counter((r['path'],r['rule'],r['detail'])for r in values)
removed=keys(rows['original'])-keys(rows['candidate']);added=keys(rows['candidate'])-keys(rows['original'])
assert not added,added
assert sum(removed.values())==1 and next(iter(removed))[1]=='HYG-2' and '_QUERY_DISPOSITIONS' in next(iter(removed))[2],removed
assert sources.read_bytes()==sb and hyg.read_bytes()==hb
out={'status':'EXACT_EXISTING_RULE_TARGET_ONE_HYG2_REMOVED','mode':'retained pure AST metadata functions only; no product/test package imports/module execution or pytest','rules':{'tests/architecture/rules/sources.py':hashlib.sha256(sb).hexdigest(),'tests/architecture/rules/hygiene.py':hashlib.sha256(hb).hexdigest()},'before':rows['original'],'after':rows['candidate'],'removed':[{'path':k[0],'rule':k[1],'detail':k[2],'count':v}for k,v in removed.items()],'added':[],'all_other_stable_findings_exact':True,'source_pins':{name:{prefix:hashlib.sha256((E/prefix/name).read_bytes()).hexdigest()for prefix in('original','candidate')}for name in files},'runtime':'UNRUN','whole_gate':'OPEN','remaining_HYG':'Prior72 remain historical baseline; this single target statically removed, other live changes not recounted or accepted.'}
(E/'TARGET_HYG_AST_PROOF.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
T='tests/unit/service/test_native_paper_query_lifecycle.py';raw=(E/'candidate'/T).read_bytes();tree=ast.parse(raw.decode('utf-8'))
allnames={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
selected_names=('test_genuine_query_private_registry_keeps_debt_until_original_physical_reap','test_genuine_query_failure_uses_actual_rollback_or_committed_receipt','test_hostile_trust_cache_invalidation_requires_actual_budgeted_full_replay','test_query_cold_import_preserves_original_runtime_metadata_and_rejects_boot_role_donation')
params={}
for n in allnames.values():
 for decorator in n.decorator_list:
  if isinstance(decorator,ast.Call)and isinstance(decorator.func,ast.Attribute)and decorator.func.attr=='parametrize':
   names=ast.literal_eval(decorator.args[0]);values=ast.literal_eval(decorator.args[1]);names=[s.strip()for s in names.split(',')]if isinstance(names,str)else list(names)
   assert 'request'not in names;params.setdefault(n.name,[]).append({'names':names,'values':values,'cases':len(values)})
selectors=[]
for name in selected_names:
 assert name in allnames
 count=1
 for p in params.get(name,[]):count*=p['cases']
 selectors.append({'selector':T+'::'+name,'cases':count,'parameters':params.get(name,[]),'scope':'NEW'if name==selected_names[0]else'CHANGED_DEPENDENCY_AFFECTED_ORIGINAL'})
packet={'file_sha256':hashlib.sha256(raw).hexdigest(),'literal_parametrize_names_reserved_request_absent':True,'selectors':selectors,'selected_functions':len(selectors),'selected_cases':sum(v['cases']for v in selectors),'new_cases':1,'runtime':'UNRUN_ROOT_OWNS_ACTUAL_DISPATCH','meaning':'Suggested narrow new+genuinely affected old causal/full/cold controls, no whole phase or architecture qualification.'}
(E/'SELECTORS.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
(E/'SELECTOR_AST_PREFLIGHT.json').write_text(json.dumps({'file_sha256':packet['file_sha256'],'all_file_literal_parameters':params,'selected_functions_exist':selected_names,'runtime':'UNRUN','imports_executed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'target_removed':out['removed'],'added_findings':[],'selector_cases':packet['selected_cases'],'new_cases':1,'TARGET_HYG_AST_PROOF':hashlib.sha256((E/'TARGET_HYG_AST_PROOF.json').read_bytes()).hexdigest(),'SELECTORS':hashlib.sha256((E/'SELECTORS.json').read_bytes()).hexdigest()},indent=2))
