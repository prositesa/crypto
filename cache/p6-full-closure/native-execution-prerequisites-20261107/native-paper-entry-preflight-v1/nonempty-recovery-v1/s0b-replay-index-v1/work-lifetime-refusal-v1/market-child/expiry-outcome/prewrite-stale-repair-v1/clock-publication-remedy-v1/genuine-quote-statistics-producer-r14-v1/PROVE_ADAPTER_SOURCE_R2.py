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
assert sum(row['AST_cases'] for row in selectors)==49
(p/'ADAPTER_SELECTORS.json').write_text(json.dumps({'source_sha256':H(q.read_bytes()),'functions':selectors,'total_static_cases':49,'reserved_request':'ABSENT','dynamic_pytest_collection':'UNRUN','runtime':'UNRUN'},indent=2),encoding='utf-8')
proof={'source3':rows,'new_test':{'logical':newtest,'before':'ABSENT','after_sha256':H(q.read_bytes())},'original_whole_module_inverse':'PASS3_RAW_AND_AST','new_method':{'original_observed_pipeline_awaits':1,'new_retry':'NONE','exception_catch':'NONE_ORIGINAL_PROPAGATION','UTC_or_exchange_now':'NONE','sequence':'original GET observed -> authenticated parser -> authenticated actual mono -> authenticated Observation ctor; same checker7shape checked at EACH step'},'nested_closed_verifier_bytecode':zero,'helper_census_names':helpers,'authority':'TRANSIENT_CALLBACK_METADATA_DATA_ONLY; original Hub/Source custody must authenticate before first call; no issued origin/registry/Source or UTC grant','runtime':'UNRUN','Mypy':'HOLD_COMBINED12_ONLY','limitations':['Canonical Ruff/AST are source-only; no behavior or receipt qualification inferred.','New callback-custody refusal is a fixed MarketRestError.UNREADABLE raised without invoking mutable failure diagnostics; ordinary _whole/parser/HTTP failures retain original diagnostics/mapping.','Adapters preserve original body and exchange event time; freshness/window/currentness remain existing owner checks.']}
(p/'ADAPTER_SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2),encoding='utf-8');print('whole raw/AST inverse PASS3; original method bodies unchanged; closed verifier zero globals',len(zero),'selectors49')