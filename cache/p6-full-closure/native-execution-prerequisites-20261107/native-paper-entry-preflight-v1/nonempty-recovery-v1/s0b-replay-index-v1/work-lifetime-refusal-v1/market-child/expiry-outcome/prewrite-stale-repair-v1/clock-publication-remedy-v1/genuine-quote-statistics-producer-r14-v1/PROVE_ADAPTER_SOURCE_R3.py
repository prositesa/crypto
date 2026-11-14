from pathlib import Path
import ast,copy,dis,hashlib,json,types
p=Path(r'\\?\C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\native-execution-prerequisites-20261107\native-paper-entry-preflight-v1\nonempty-recovery-v1\s0b-replay-index-v1\work-lifetime-refusal-v1\market-child\expiry-outcome\prewrite-stale-repair-v1\clock-publication-remedy-v1\genuine-quote-statistics-producer-r14-v1')
H=lambda b:hashlib.sha256(b).hexdigest()
helpers=['_quote_statistics_callback_functions','_capture_quote_statistics_callbacks','_require_quote_statistics_callbacks','_build_quote_statistics_verify','_quote_statistics_boundary']
rows=[]
def block(s,node):return '\n'.join(s.splitlines()[node.lineno-1:node.end_lineno])
def restore_imports(s,old):
 original={n.module:ast.get_source_segment(old,n) for n in ast.parse(old).body if isinstance(n,ast.ImportFrom)}
 for n in reversed(ast.parse(s).body):
  if isinstance(n,ast.ImportFrom) and n.module in original:
   current=ast.get_source_segment(s,n)
   if current!=original[n.module]:
    assert s.count(current)==1
    s=s.replace(current,original[n.module])
 return s
for name in ['market_endpoints.py','parse_market_rest.py','market_client.py']:
 rel='src/trader/adapters/binance/'+name; before=(p/'adapter-original'/rel).read_bytes();after=(p/'adapter-candidate'/rel).read_bytes();old=before.decode();s=after.decode();a=ast.parse(s)
 if name=='market_endpoints.py':
  n=next(n for n in a.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='USD_M_QUOTE_STATISTICS_24H');raw=block(s,n)+'\n\n\n';assert s.count(raw)==1;s=s.replace(raw,'');assert s.count('            USD_M_QUOTE_STATISTICS_24H,\n')==1;s=s.replace('            USD_M_QUOTE_STATISTICS_24H,\n','');assert s.count('    "USD_M_QUOTE_STATISTICS_24H",\n')==1;s=s.replace('    "USD_M_QUOTE_STATISTICS_24H",\n','')
 elif name=='parse_market_rest.py':
  cut=s.index('\n\ndef parse_usdm_quote_statistics_24h(');s=s[:cut];s=restore_imports(s,old)
 else:
  n=next(n for n in ast.walk(a) if isinstance(n,ast.AsyncFunctionDef) and n.name=='fetch_usdm_quote_statistics_24h_observed');raw='\n'+block(s,n)+'\n';assert s.count(raw)==1;s=s.replace(raw,'')
  a=ast.parse(s);ns=[n for n in a.body if isinstance(n,ast.FunctionDef) and n.name in helpers];assert len(ns)==5;lo=min(n.lineno for n in ns);hi=max(n.end_lineno for n in ns);raw='\n\n'+'\n'.join(s.splitlines()[lo-1:hi])+'\n\n';assert s.count(raw)==1;s=s.replace(raw,'');s=restore_imports(s,old)
 if s.encode()!=before:
  (p/('FAILED_INVERSE_'+name)).write_bytes(s.encode());raise AssertionError('whole raw inverse failed '+name)
 assert ast.dump(ast.parse(s),include_attributes=False)==ast.dump(ast.parse(old),include_attributes=False)
 rows.append({'logical':rel,'before_sha256':H(before),'after_sha256':H(after),'whole_RAW_inverse':'EXACT','whole_AST_inverse':'EXACT','old_bytes':len(before),'new_bytes':len(after)})
# New function-specific syntax facts are inspected, never executed/imported.
client_path=p/'adapter-candidate/src/trader/adapters/binance/market_client.py';client=client_path.read_text(encoding='utf-8');tree=ast.parse(client);method=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef) and n.name=='fetch_usdm_quote_statistics_24h_observed');awaits=[n for n in ast.walk(method) if isinstance(n,ast.Await)];assert len(awaits)==1 and isinstance(awaits[0].value,ast.Call) and isinstance(awaits[0].value.func,ast.Attribute) and awaits[0].value.func.attr=='_get_observed';assert not any(isinstance(n,ast.Try) for n in ast.walk(method));assert not any(isinstance(n,ast.Attribute) and n.attr in {'now_utc_ns','now_utc','utc_now'} for n in ast.walk(method));assert not any(isinstance(n,ast.Name) and n.id=='_exchange_now' for n in ast.walk(method))
compiled=compile(client,'src/trader/adapters/binance/market_client.py','exec');codes=[]
def collect(code,path):
 for index,value in enumerate(code.co_consts):
  if isinstance(value,types.CodeType):
   nested=path+'/'+value.co_name+'#'+str(index);codes.append((nested,value));collect(value,nested)
collect(compiled,'module');verify=[(name,code) for name,code in codes if '/_build_quote_statistics_verify#' in name and '/verify#' in name];assert verify
zero=[]
for name,code in verify:
 loads=[{'op':i.opname,'arg':i.argval} for i in dis.get_instructions(code) if i.opname in {'LOAD_GLOBAL','LOAD_NAME'}];assert not loads,(name,loads);zero.append({'code':name,'global_name_loads':0})
newtest='tests/unit/binance_market/test_quote_statistics_24h_observation.py';q=p/'adapter-candidate'/newtest;tests=ast.parse(q.read_text(encoding='utf-8'));selectors=[]
for n in tests.body:
 if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_'):
  count=1;params=[]
  for deco in n.decorator_list:
   if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='parametrize':
    names=ast.literal_eval(deco.args[0]);names=names.split(',') if isinstance(names,str) else list(names);names=[name.strip() for name in names];assert 'request' not in names;assert isinstance(deco.args[1],(ast.List,ast.Tuple));count*=len(deco.args[1].elts);params.append({'names':names,'static_entries':len(deco.args[1].elts),'value_expression':ast.unparse(deco.args[1])})
  selectors.append({'selector':newtest+'::'+n.name,'literal_parametrize':params,'AST_cases':count})
assert sum(row['AST_cases'] for row in selectors)==54
(p/'ADAPTER_SELECTORS_R2.json').write_text(json.dumps({'source_sha256':H(q.read_bytes()),'functions':selectors,'total_static_cases':54,'reserved_request':'ABSENT','dynamic_pytest_collection':'UNRUN','runtime':'UNRUN'},indent=2),encoding='utf-8')
proof={'source3':rows,'new_test':{'logical':newtest,'before':'ABSENT','after_sha256':H(q.read_bytes())},'original_whole_module_inverse':'PASS3_RAW_AND_AST','new_method':{'original_observed_pipeline_awaits':1,'new_retry':'NONE','exception_catch':'NONE_ORIGINAL_PROPAGATION','UTC_or_exchange_now':'NONE','sequence':'original GET observed -> authenticated parser -> authenticated actual mono -> authenticated Observation ctor; same checker7shape checked at EACH step'},'nested_closed_verifier_bytecode':zero,'helper_census_names':helpers,'authority':'TRANSIENT_CALLBACK_METADATA_DATA_ONLY; original Hub/Source custody must authenticate before first call; no issued origin/registry/Source or UTC grant','runtime':'UNRUN','Mypy':'HOLD_COMBINED12_ONLY','limitations':['Canonical Ruff/AST are source-only; no behavior or receipt qualification inferred.','New callback-custody refusal is a fixed MarketRestError.UNREADABLE raised without invoking mutable failure diagnostics; ordinary _whole/parser/HTTP failures retain original diagnostics/mapping.','Adapters preserve original body and exchange event time; freshness/window/currentness remain existing owner checks.']}
(p/'ADAPTER_SOURCE_PROOF_R2.json').write_text(json.dumps(proof,indent=2),encoding='utf-8');print('whole raw/AST inverse PASS3; original method bodies unchanged; closed verifier zero globals',len(zero),'selectors54')
# Independently restrict R1 -> R2 to actual retained-callback capture and new controls.
r1=p/'adapter-delivery-r1'
for name in ['market_endpoints.py','parse_market_rest.py']:
 logical='src/trader/adapters/binance/'+name
 assert (r1/logical).read_bytes()==(p/'adapter-candidate'/logical).read_bytes()
logical='src/trader/adapters/binance/market_client.py'
old=(r1/logical).read_text(encoding='utf-8');new=(p/'adapter-candidate'/logical).read_text(encoding='utf-8')
old_nodes={node.name:node for node in ast.parse(old).body if isinstance(node,ast.FunctionDef)}
new_nodes={node.name:node for node in ast.parse(new).body if isinstance(node,ast.FunctionDef)}
dump=lambda value:ast.dump(value,include_attributes=False)
copy_capture=copy.deepcopy(new_nodes['_capture_quote_statistics_callbacks'])
old_capture=old_nodes['_capture_quote_statistics_callbacks']
find_assignment=lambda node,name:next(item for item in node.body if isinstance(item,ast.Assign) and any(isinstance(target,ast.Name) and target.id==name for target in item.targets))
assignment=find_assignment(copy_capture,'callbacks')
assert isinstance(assignment.value,ast.BinOp) and isinstance(assignment.value.left,ast.BinOp)
extra_value=assignment.value.left.left
assert isinstance(extra_value,ast.IfExp) and ast.unparse(extra_value)=='(value,) if type(value) in (FunctionType, MethodType) else ()'
assignment.value=copy.deepcopy(find_assignment(old_capture,'callbacks').value)
assert dump(copy_capture)==dump(old_capture)
copy_boundary=copy.deepcopy(new_nodes['_quote_statistics_boundary']);old_boundary=old_nodes['_quote_statistics_boundary']
clock_capture=find_assignment(copy_boundary,'clock_snapshot');retained=find_assignment(copy_boundary,'mono')
assert ast.unparse(clock_capture.value)=="capture(clock, ('monotonic_ns',))"
assert ast.unparse(retained.value)=='clock.monotonic_ns'
assert sum(isinstance(node,ast.Attribute) and isinstance(node.value,ast.Name) and node.value.id=='clock' and node.attr=='monotonic_ns' for node in ast.walk(copy_boundary))==1
copy_boundary.body.remove(clock_capture);copy_boundary.body.remove(retained)
snapshots=find_assignment(copy_boundary,'snapshots').value;assert isinstance(snapshots,ast.Tuple)
assert ast.unparse(snapshots.elts[1])=='clock_snapshot'
assert ast.unparse(snapshots.elts[2])=="capture(mono, ('__call__',))"
snapshots.elts[1]=copy.deepcopy(clock_capture.value);snapshots.elts.pop(2)
returned=copy_boundary.body[-1];assert isinstance(returned,ast.Return) and isinstance(returned.value,ast.Tuple) and ast.unparse(returned.value.elts[1])=='mono'
returned.value.elts[1]=copy.deepcopy(retained.value)
assert dump(copy_boundary)==dump(old_boundary)
raw_inverse=new
for name in ['_quote_statistics_boundary','_capture_quote_statistics_callbacks']:
 current=block(new,new_nodes[name]);original=block(old,old_nodes[name]);assert raw_inverse.count(current)==1;raw_inverse=raw_inverse.replace(current,original)
assert raw_inverse.encode()==old.encode()
test_relative='tests/unit/binance_market/test_quote_statistics_24h_observation.py'
old_test=(r1/test_relative).read_text(encoding='utf-8');new_test=(p/'adapter-candidate'/test_relative).read_text(encoding='utf-8')
restored=new_test[:new_test.index('\n\n_PROPERTY_DONOR_CALLS:')]
restored=restored.replace('from datetime import datetime\n','').replace('from types import CodeType, FunctionType','from types import CodeType').replace('from trader_domain.clock import NS_PER_S, Clock','from trader_domain.clock import NS_PER_S')
assert restored.encode()==old_test.encode()
old_tests={node.name:node for node in ast.parse(old_test).body if isinstance(node,ast.FunctionDef) and node.name.startswith('test_')};new_tests={node.name:node for node in ast.parse(new_test).body if isinstance(node,ast.FunctionDef) and node.name.startswith('test_')}
assert len(old_tests)==14 and len(new_tests)==16
assert all(dump(node)==dump(new_tests[name]) for name,node in old_tests.items())
delta={'status':'NARROW_RETAINED_MONO_CALLBACK_METADATA_CLOSED','R1_immutable_source_freeze_sha256':H((p/'ADAPTER_SOURCE_FREEZE_R1.json').read_bytes()),'endpoint_parser_R1_bytes_unchanged':True,'client_whole_RAW_R1_inverse_exact':True,'capture_callback_AST_delta':'Only prepend actual snapshot value when native FunctionType/MethodType; existing collector unwraps actual Method.__func__; metadata only','boundary_AST_delta':'Capture originalClock lookup, obtain mono ONCE, add actualmono snapshot, return retainedmono; all other AST exact','clock_monotonic_getter_expressions':1,'test_whole_RAW_R1_inverse_exact':'Only3newimports+appended property controls removed','old_14_functions_49_cases':'WHOLE_AST_AND_PAYLOAD_ASSERTIONS_EXACT','new_property_cases':5,'new_property_tests':{'unchanged_positive':['method','function'],'actual_original_HTTP_return_Code_donor0_restore':['same_property_getter','returned_method_function','returned_function_closure']},'getter_and_read_controls':'positive lookup1/callback1; refusallookup1/callback0; restoredlookup2/callback1; no UTC/Clockresample/newGET/retry/grant','source3_original_RAW_AST_inverse':'PASS3_REUSED_SCRIPT_ON_ACTUAL_R2','Mypy':'HOLD_COMBINED12','runtime':'UNRUN'}
(p/'ADAPTER_CLOCK_DELTA_PROOF_R2.json').write_text(json.dumps(delta,indent=2),encoding='utf-8')
print('R1 whole RAW/AST restricted inverse PASS; old49 intact; property extra5; onegetter')
