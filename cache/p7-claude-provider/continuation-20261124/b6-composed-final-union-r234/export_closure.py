from pathlib import Path
import ast,collections,hashlib,json,sys
R=Path(__file__).resolve().parent;S=R/'shadow';h=lambda b:hashlib.sha256(b).hexdigest()
def expr(source,key):
 for n in ast.parse(source).body:
  if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==key for t in n.targets):return n.value
  if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==key:return n.value
 raise KeyError(key)
def exports(source):
 fn=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='_b6_export');value=next(n.value for n in ast.walk(fn) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='tests');return {ast.literal_eval(expr(source,'B6_FIXTURE')) if isinstance(n,ast.Name) and n.id=='B6_FIXTURE' else ast.literal_eval(n) for n in value.elts}
root_source=(S/'scripts/linux_si9_root_control.py').read_text();declared=exports(root_source);old_declared=exports((R/'before/scripts/linux_si9_root_control.py').read_text());exported=declared|{p.relative_to(S).as_posix() for root in ['src/trader_domain','src/trader_harness','src/trader_safebox'] for p in (S/root).rglob('*') if p.is_file()};assert all((S/name).is_file() for name in exported)
module_files={}
for p in S.rglob('*.py'):
 parts=p.relative_to(S).with_suffix('').parts
 if parts[0]=='src':parts=parts[1:]
 if parts[-1]=='__init__':parts=parts[:-1]
 module_files['.'.join(parts)]=p.relative_to(S).as_posix()
queue=collections.deque(['tests/unit/deploy/test_brain_spawn_helper.py','src/trader_domain/clock.py']);seen=set();external=set()
def collect(tree):
 found=[]
 def walk(node):
  if isinstance(node,ast.If) and ((isinstance(node.test,ast.Name) and node.test.id=='TYPE_CHECKING') or (isinstance(node.test,ast.Attribute) and node.test.attr=='TYPE_CHECKING')):
   for child in node.orelse:walk(child)
   return
  if isinstance(node,(ast.Import,ast.ImportFrom)):found.append(node)
  for child in ast.iter_child_nodes(node):walk(child)
 walk(tree);return found
while queue:
 rel=queue.popleft()
 if rel in seen:continue
 seen.add(rel)
 for n in collect(ast.parse((S/rel).read_bytes())):
  if isinstance(n,ast.Import):names=[x.name for x in n.names]
  else:
   parts=Path(rel).with_suffix('').parts
   if parts[0]=='src':parts=parts[1:]
   package=parts[:-1]
   prefix='.'.join(package[:len(package)-n.level+1]) if n.level else ''
   base='.'.join(x for x in [prefix,n.module or ''] if x);names=[base,*[base+'.'+a.name for a in n.names if a.name!='*']]
  for name in names:
   target=module_files.get(name)
   if target:
    queue.append(target)
    parts=name.split('.')
    for end in range(1,len(parts)):
     ancestor=module_files.get('.'.join(parts[:end]))
     if ancestor and ancestor.endswith('/__init__.py'):queue.append(ancestor)
   elif name.split('.')[0] not in {'trader_domain','trader_harness','trader_safebox','tests','deploy','scripts'}:external.add(name.split('.')[0])
missing=sorted(seen-exported);assert not missing,missing;assert 'tests/conftest.py' not in seen
wheels=ast.literal_eval(expr(root_source,'B6_WHEELS'));expected_external={name.split('-')[0] for name in wheels};nonstdlib=sorted(external-set(sys.stdlib_module_names)-expected_external-{'brain_spawn_helper','brain_account_homes','brain_account_operations'});assert not nonstdlib,nonstdlib
gate=(S/'scripts/linux_gate.py').read_text();required=ast.literal_eval(expr(gate,'_BRAIN_COMPOSED_REQUIRED_SOURCE').args[0]);assert declared-old_declared<=required,sorted(declared-old_declared-required)
assert ast.literal_eval(expr(gate,'_BRAIN_COMPOSED_WHEELS'))==wheels
report={'format':'p7.b6.r234.current-export-import-closure.v1','base_git':'e191dd12a31089c465ce56c54016e378a58c9b56','computed_from_current_unified_source':True,'runtime_imports_executed':False,'exported_files':len(exported),'transitive_project_source_files':len(seen),'project_fixture_import_closure':sorted(seen),'missing_exported_dependencies':missing,'TYPE_CHECKING_branches_skipped':True,'all_function_and_class_bodies_scanned_for_imports':True,'optional_public_clock_seed':'original src/trader_domain/clock.py','external_import_names':sorted(external),'new_unpinned_nonstdlib_dependencies':nonstdlib,'existing_offline_wheels':len(wheels),'Gate_and_Root_wheel_pins_match':True,'new_explicit_exports_all_required_by_Gate':True,'inherited_export_names_not_explicitly_in_Gate_subset':sorted(declared-required),'tests_conftest_in_closure':False,'original_dynamic_IMAGE_sibling_fallbacks':['brain_spawn_helper','brain_account_homes','brain_account_operations'],'dynamic_fallback_authority':'unchanged original Role22/protected IMAGE owner, not a new source entry','selected_files_sha256':{rel:h((S/rel).read_bytes()) for rel in sorted(seen)}}
(R/'NATIVE_EXPORT_CLOSURE.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(json.dumps({'exported_files':len(exported),'fresh_project_closure':len(seen),'missing':missing,'new_nonstdlib':nonstdlib,'offline_wheels':len(wheels),'heavy_conftest':False},indent=2))
