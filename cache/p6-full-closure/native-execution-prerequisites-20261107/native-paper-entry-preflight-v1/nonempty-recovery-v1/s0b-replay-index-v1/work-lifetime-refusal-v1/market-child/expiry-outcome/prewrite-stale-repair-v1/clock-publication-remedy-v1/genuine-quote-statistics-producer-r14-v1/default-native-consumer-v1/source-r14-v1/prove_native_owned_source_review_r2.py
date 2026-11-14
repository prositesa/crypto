from pathlib import Path
import ast,collections,copy,difflib,hashlib,json,datetime
B=Path(__file__).parent
R=B/'candidate-source-review-r2'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
original7=json.loads((B/'SOURCE_FREEZE_LOWER_PFS_WIP_S3.json').read_text(encoding='utf-8'))['files']

for entry in original7:
 if entry['logical'] in {'src/trader/risk/inputs.py','src/trader/sys/service/runtime_inputs.py','tests/unit/risk/test_collector.py'}:entry['changed_old_functions']=[]
rows=original7+[
 {'logical':'src/trader/risk/native_paper.py','original_sha256':'d8770d6a7096fdf53cc9b7996602a65bdc865718e88ff802c5ca26e9d8e56beb','changed_old_functions':['_make_system_execution_originals']},
 {'logical':'tests/architecture/test_venue_static.py','original_sha256':'9ec5ecf1b3f1d2a95e7663b99879136ae5c52f44be33b57e1308f5b4783f162b','changed_old_functions':['test_native_paper_guard_rows_are_exact_and_preserve_the_original_twenty']},
]
def functions(tree):
 found={};counts=collections.Counter()
 def visit(node,prefix=''):
  for n in ast.iter_child_nodes(node):
   if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
    name=prefix+n.name
    if not isinstance(n,ast.ClassDef):
     key=(name,counts[name]);counts[name]+=1;found[key]=n
    visit(n,name+'.')
   else:visit(n,prefix)
 visit(tree);return found
fail=[];proof=[];patch=[];same_total=0;trees={}
for row in rows:
 rel=row['logical'];oldpath=B/('original-r16-r7' if rel.endswith('risk/native_paper.py') else 'original')/rel
 ob=oldpath.read_bytes();cb=(R/rel).read_bytes();assert hashlib.sha256(ob).hexdigest()==row['original_sha256']
 ot,ct=ast.parse(ob.decode('utf-8')),ast.parse(cb.decode('utf-8'));trees[rel]=(ot,ct)
 ol,cl=ob.splitlines(keepends=True),cb.splitlines(keepends=True);of,cf=functions(ot),functions(ct);same=0;changed=[]
 for key,node in of.items():
  actual=cf.get(key)
  if actual is None:fail.append([rel,'MISSING',key]);continue
  raw=lambda ls,n:b''.join(ls[n.lineno-1:n.end_lineno])
  if ast.dump(node,include_attributes=False)==ast.dump(actual,include_attributes=False) and raw(ol,node)==raw(cl,actual):same+=1
  else:
   changed.append(key[0])
   if key[0] not in row.get('changed_old_functions',[]):fail.append([rel,'UNDECLARED_OLD_BODY_CHANGE',key])
 same_total+=same;ops=difflib.SequenceMatcher(a=ol,b=cl,autojunk=False).get_opcodes();inverse=list(cl)
 for tag,a,z,x,y in reversed(ops):
  if tag!='equal':inverse[x:y]=ol[a:z]
 assert b''.join(inverse)==ob
 additions=[line.decode('utf-8').strip() for tag,a,z,x,y in ops if tag!='equal' for line in cl[x:y] if b'noqa' in line and line not in ol[a:z]]
 if additions:fail.append([rel,'NEW_SUPPRESSION',additions])
 compile(cb.decode('utf-8'),rel,'exec')
 patch.extend(difflib.unified_diff(ob.decode('utf-8').splitlines(keepends=True),cb.decode('utf-8').splitlines(keepends=True),fromfile='a/'+rel,tofile='b/'+rel))
 proof.append({'logical':rel,'original_sha256':hashlib.sha256(ob).hexdigest(),'candidate_sha256':hashlib.sha256(cb).hexdigest(),'old_function_count':len(of),'old_functions_RAW_AST_exact':same,'explicit_changed_old_functions':changed,'whole_original_RAW_inverse':True,'new_suppressions':additions,'bytes':len(cb),'changed':ob!=cb})
# Exact allowed Service _start projection. Every old callee/runtime/clock/Source
# operand remains in its original expression position; only retain the Source.
oldsvc,newsvc=trees['src/trader/sys/service/paper_service.py'];a=functions(oldsvc)[('NativePaperService._start',0)];n=copy.deepcopy(functions(newsvc)[('NativePaperService._start',0)])
old_names={x.id for x in ast.walk(a) if isinstance(x,ast.Name)}
assert '_quote_source' not in old_names
class StartProjection(ast.NodeTransformer):
 def visit_NamedExpr(self,node):
  if isinstance(node.target,ast.Name) and node.target.id=='_quote_source':return self.visit(node.value)
  return self.generic_visit(node)
 def visit_Return(self,node):
  if isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id=='_service_quote_inputs':
   args=node.value.args;assert len(args)==4 and [ast.unparse(x) for x in args]==['self','repository','_quote_source','runtime']
   return ast.Return(value=args[3])
  return self.generic_visit(node)
projected=StartProjection().visit(n);start_exact=ast.dump(a,include_attributes=False)==ast.dump(projected,include_attributes=False)
if not start_exact:fail.append(['Service_start_projection','NOT_EXACT'])
# Exact new metadata-only Native census inverse, no old algorithm altered.
oldnat,newnat=trees['src/trader/risk/native_paper.py'];on=functions(oldnat)[('_make_system_execution_originals',0)];nn=copy.deepcopy(functions(newnat)[('_make_system_execution_originals',0)])
newnames={'_native_quote_consumer_operation','_native_market_quotes','_native_market_quote_operation','_native_quote_class_functions','_native_quote_segment_guard'}
class NativeProjection(ast.NodeTransformer):
 def visit_Assign(self,node):
  if any(isinstance(x,ast.Name) and x.id=='quote_functions' for x in node.targets):return None
  return self.generic_visit(node)
 def visit_AugAssign(self,node):
  if isinstance(node.target,ast.Name) and node.target.id=='operating_closures':return None
  return self.generic_visit(node)
 def visit_IfExp(self,node):
  if isinstance(node.body,ast.Name) and node.body.id=='quote_functions':return self.visit(node.orelse)
  return self.generic_visit(node)
 def visit_Constant(self,node):
  if isinstance(node.value,str) and node.value in newnames:return None
  return node
 def visit_Tuple(self,node):
  node=self.generic_visit(node);node.elts=[x for x in node.elts if not (isinstance(x,ast.Name) and x.id=='NativeMarketQuotes')];return node
nprojected=NativeProjection().visit(nn);native_exact=ast.dump(on,include_attributes=False)==ast.dump(nprojected,include_attributes=False)
if not native_exact:fail.append(['Native_census_projection','NOT_EXACT'])
# Only one pending map; creation/removal/completion stay in the defining
# producer's real refresh finally, never in quiesce or a caller input.
nt=newnat;nf=functions(nt);complete=nf[('_complete_native_market_quotes',0)];refresh=nf[('_native_quote_refresher.refresh',0)];join=nf[('_native_quote_scope_joiner.join',0)]
map_defs=[x for x in ast.walk(complete) if isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=='pending' and isinstance(x.value,ast.Dict)]
assert len(map_defs)==1
assert not any(isinstance(x,ast.Attribute) and x.attr=='_pending' for x in ast.walk(complete))
assert not any(isinstance(x,ast.Attribute) and x.attr=='_pending' for x in ast.walk(refresh))
finally_nodes=[x for x in ast.walk(refresh) if isinstance(x,ast.Try) and x.finalbody]
assert len(finally_nodes)==1
assert any(isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='pop' and isinstance(x.func.value,ast.Name) and x.func.value.id=='pending' for s in finally_nodes[0].finalbody for x in ast.walk(s))
assert any(isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='set_result' for s in finally_nodes[0].finalbody for x in ast.walk(s))
assert [x.arg for x in join.args.args]==['owner']
assert not any(isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id in {'_getframe','currentframe','get_code','exec_module'} for x in ast.walk(nt) if getattr(x,'lineno',0)>5900 and getattr(x,'lineno',0)<nf[('_check_native_paper_observed',0)].lineno)

# Root rejected moving the OLD Collector method. Both lower changes are
# removed, with Durable RuntimeInputs independently retaining original bytes.
restored=[]
for rel in ['src/trader/risk/inputs.py','tests/unit/risk/test_collector.py','src/trader/sys/service/runtime_inputs.py']:
 assert (R/rel).read_bytes()==(B/'original'/rel).read_bytes(),('RESTORE_NOT_RAW_EXACT',rel)
 restored.append(rel)
# Immutable R1 -> R2 is confined to one NEW Native family and NEW controls.
r1=B/'delivery-native-owned-s5-r1'
delta=[]
allowed={
 'src/trader/risk/native_paper.py':{'_native_quote_selector','_native_quote_selector.operation'},
 'tests/unit/service/test_runtime_inputs.py':{'test_original_hub_snapshot_reaches_native_cache_and_original_collector_without_publication','test_original_hub_snapshot_reaches_native_cache_and_original_collector_without_publication.scenario','test_original_hub_snapshot_reaches_native_cache_and_original_collector_without_publication.scenario.donor'},
 'tests/unit/service/test_native_paper_service.py':{'test_genuine_fresh_core_opens_paper_once_before_loader_and_returns_original_active_graph','test_genuine_fresh_core_opens_paper_once_before_loader_and_returns_original_active_graph.scenario'},
}
for row in proof:
 rel=row['logical'];before=(r1/rel).read_bytes();after=(R/rel).read_bytes()
 if rel in {'src/trader/risk/inputs.py','tests/unit/risk/test_collector.py'}:
  delta.append({'logical':rel,'change':'Entire original RAW restored; NEW lower orchestration removed'})
  continue
 bt,at=ast.parse(before.decode('utf-8')),ast.parse(after.decode('utf-8'));bf,af=functions(bt),functions(at)
 changed=[]
 for key,node in bf.items():
  actual=af.get(key)
  if actual is None or ast.dump(node,include_attributes=False)!=ast.dump(actual,include_attributes=False):
   changed.append(key[0]);assert key[0] in allowed.get(rel,set()),('R1_R2_UNRELATED_CHANGE',rel,key)
 if rel=='tests/unit/service/test_native_paper_service.py':
  assert after==before.replace(b'                    assert quotes._pending == {}\n',b'',1)
 delta.append({'logical':rel,'R1_sha256':hashlib.sha256(before).hexdigest(),'R2_sha256':hashlib.sha256(after).hexdigest(),'changed_R1_definitions':changed,'unchanged':before==after})
selector=nf[('_native_quote_selector',0)];operation=nf[('_native_quote_selector.operation',0)]
assert any(isinstance(x,ast.Assign) and any(isinstance(y,ast.Name) and y.id=='gateway' for y in x.targets) and isinstance(x.value,ast.Name) and x.value.id=='_native_quote_consumer_operation' for x in selector.body)
assert not any(isinstance(x,ast.Name) and x.id=='_native_quote_consumer_operation' for x in ast.walk(operation))
gateway_calls=[x for x in ast.walk(operation) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=='gateway']
assert len(gateway_calls)==1
assert any(isinstance(x,ast.If) and x.lineno<gateway_calls[0].lineno and any(isinstance(y,ast.Name) and y.id=='gateway_role' for y in ast.walk(x.test)) for x in ast.walk(operation))
assert any(isinstance(x,ast.If) and x.lineno<gateway_calls[0].lineno and any(isinstance(y,ast.Name) and y.id=='current_role' for y in ast.walk(x.test)) for x in ast.walk(operation))
service_after=(R/'tests/unit/service/test_native_paper_service.py').read_bytes()
assert b'quotes._pending' not in service_after

result={'status':'PASS' if not fail else 'FAIL','utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source_only':True,'rows':proof,'old_functions_RAW_AST_exact':same_total,'Service_original_start_AST_projection':start_exact,'Service_new_temp_absent_from_original':True,'Service_order':'original callee auth -> original runtime -> original clock -> same Source getter once -> unchanged bind -> old _current -> new cache -> exact runtime identity return','Native_original_census_AST_projection':native_exact,'pending_map_count':1,'pending_map_authority':'Physical scope debt only, never authenticity/financial admission; same original map rehomed, no new issuer/registry','Scope_retirement':'Original scope marker with actual owner+caller Task; created/stored/removed/completed only original refresh finally; observer shield/repeated cancel drain; no whole-caller Task join or child Task','Durable_RuntimeInputs_entire_original_bytes':sha(R/'src/trader/sys/service/runtime_inputs.py')=='56c83ff0498edc77fd3edd82a607ec43077b2744459348660a78f5cf69f90490','Root_original_RAW_restored':restored,'R1_R2_bounded_delta':delta,'Native_selector_held_gateway_before_callback':True,'lower_automatic_refresh':'Removed entirely; original Collector and Durable inputs RAW exact. NEW cache controls explicitly refresh via original Source/Native before original collect. Root production PAPER PreviewSource factory remains OPEN.','failures':fail,'no_product_imports_tests_Mypy_runtime':True}
(B/'SOURCE_REVIEW_R2_FINAL_SCOPE_PROOF.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print('STATUS',result['status'],'OLD_RAW_EXACT',same_total,'FAILS',len(fail));print(json.dumps(fail[:4]));print('PROOF',sha(B/'SOURCE_REVIEW_R2_FINAL_SCOPE_PROOF.json'))
if fail:raise SystemExit(1)
(B/'SOURCE_REVIEW_R2_FINAL.patch').write_text(''.join(patch),encoding='utf-8',newline='\n');print('PATCH',sha(B/'SOURCE_REVIEW_R2_FINAL.patch'))
