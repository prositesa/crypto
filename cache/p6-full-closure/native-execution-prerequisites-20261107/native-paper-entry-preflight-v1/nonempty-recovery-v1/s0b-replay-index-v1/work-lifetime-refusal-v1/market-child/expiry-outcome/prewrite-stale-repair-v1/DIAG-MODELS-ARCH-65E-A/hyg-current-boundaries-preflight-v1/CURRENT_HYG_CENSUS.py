from pathlib import Path
import ast,dataclasses,datetime,hashlib,json
R=Path(r'C:\Users\NSDAA\CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
sources=W/'tests/architecture/rules/sources.py';hyg=W/'tests/architecture/rules/hygiene.py'
sb,hb=sources.read_bytes(),hyg.read_bytes();st,ht=ast.parse(sb.decode('utf-8')),ast.parse(hb.decode('utf-8'))
structs=[n for n in st.body if isinstance(n,ast.ClassDef)and n.name in {'Violation','Resolver'}];assert len(structs)==2
constants={'MUTABLE_CONSTRUCTORS','MUTABLE_DISPLAYS','EXEMPT_MODULE_NAMES','MUTATING_METHODS','_WORK_STATEMENTS'}
functions={'_is_main_guard','_is_container_display','_is_empty_or_constructed','_bound_names','_module_containers','_locally_bound','_mutated_names','_mutated_name','_statement_findings','scan_import_time_state'}
selected=[n for n in ht.body if (isinstance(n,ast.FunctionDef)and n.name in functions)or(isinstance(n,ast.Assign)and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)and n.targets[0].id in constants)]
assert len(selected)==len(constants)+len(functions)
assert not any(isinstance(n,(ast.Import,ast.ImportFrom))for top in structs+selected for n in ast.walk(top))
ns={'__name__':'__main__','ast':ast,'dataclass':dataclasses.dataclass}
exec(compile(ast.Module(body=structs+selected,type_ignores=[]),'<pure-retained-HYG-definitions>','exec'),ns)
paths=[p for p in sorted((W/'src').rglob('*.py'))if {'__pycache__','.venv','.cache','_wf'}.isdisjoint(p.relative_to(W).parts)]
loaded={p.relative_to(W).as_posix():p.read_bytes()for p in paths};before={n:sha(b)for n,b in loaded.items()};rows=[]
for name,b in loaded.items():
    rows.extend(dataclasses.asdict(v)for v in ns['scan_import_time_state'](ast.parse(b.decode('utf-8'),filename=name),name))
rows.sort(key=lambda x:(x['path'],x['line'],x['rule'],x['detail']))
after={p.relative_to(W).as_posix():sha(p.read_bytes())for p in paths}
log=(E.parent/'ACTUAL_pytest-A.log').read_text(encoding='utf-8').splitlines();oldline=next(s for s in log if s.startswith('E       AssertionError: assert [')and '[HYG-1]'in s)
old=ast.literal_eval(oldline.removeprefix('E       AssertionError: assert ').removesuffix(' == []'));oldkeys=set()
for row in old:
    path,rest=row.split(':',1);_ln,rest=rest.split(' ',1);rule,detail=rest.split('] ',1);oldkeys.add((path,rule.removeprefix('['),detail))
currentkeys={(r['path'],r['rule'],r['detail'])for r in rows}
marker=(W/'.git').read_text(encoding='utf-8').strip();gd=Path(marker.removeprefix('gitdir: '));head=(gd/'HEAD').read_text(encoding='utf-8').strip()
if head.startswith('ref: '):
    ref=head.removeprefix('ref: ');common=(gd/(gd/'commondir').read_text(encoding='utf-8').strip()).resolve();loose=[p for p in(gd/ref,common/ref)if p.exists()];assert loose;head=loose[0].read_text(encoding='utf-8').strip()
report={'utc':datetime.datetime.now(datetime.UTC).isoformat(),'status':'READONLY_CURRENT_RULE_AST_CENSUS_NOT_PYTEST_OR_GATE','head_read_from_metadata':head,'source_files':len(paths),'source_identity_before_after':before==after,'source_manifest':before,'rule_inputs':{'tests/architecture/rules/hygiene.py':sha(hb),'tests/architecture/rules/sources.py':sha(sb)},'retained_definitions':{'source_classes':['Violation','Resolver'],'hyg_constants':sorted(constants),'hyg_functions':sorted(functions)},'execution_safety':'Only retained pure AST metadata classes/functions and fixed rule constants executed with stdlib ast/dataclass, imports omitted; no product/test package imports or module execution, pytest, native, Git commands or source/scanner edits. SRC_CODE equivalent src/*.py same4 pruned directories.','current_count':len(rows),'current_by_rule':{k:sum(r['rule']==k for r in rows)for k in sorted({r['rule']for r in rows})},'findings':rows,'original65e_count':len(old),'old_stable_key_removed':sorted(oldkeys-currentkeys),'new_stable_key_added':sorted(currentkeys-oldkeys),'comparison_limit':'Stablekeys omit lines and collapse duplicates; current count is full actual rule result. Historical62 not promoted.','runtime_product_tests':'UNRUN'}
(E/'CURRENT_HYG_CENSUS.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:report[k]for k in('head_read_from_metadata','source_files','source_identity_before_after','current_count','current_by_rule','original65e_count','old_stable_key_removed','new_stable_key_added')}));print('RECEIPT_SHA256',sha((E/'CURRENT_HYG_CENSUS.json').read_bytes()))
assert before==after
