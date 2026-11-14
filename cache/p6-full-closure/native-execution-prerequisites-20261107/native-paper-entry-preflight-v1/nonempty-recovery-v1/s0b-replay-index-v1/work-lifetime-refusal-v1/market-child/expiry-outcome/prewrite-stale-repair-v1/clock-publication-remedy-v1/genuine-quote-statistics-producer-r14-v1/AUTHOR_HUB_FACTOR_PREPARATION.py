
from pathlib import Path
import ast,copy,hashlib,json
R=Path(r'C:\Users\NSDAA\CRYPTO'); D=Path('\\\\?\\'+str(R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/genuine-quote-statistics-producer-r14-v1'))
p=D/'candidate/src/trader/marketdata/session.py';t=p.read_text(encoding='utf-8');tree=ast.parse(t); main=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_complete_quote_statistics_origins')
functions={n.name:n for n in main.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
builders=[]
configs={
'create':('originals: FunctionType, records: _StatisticsRegistry',"""
scope, error, fault_unreadable = globals(), MarketRestError, MarketRestFault.UNREADABLE
originals_code, snapshot, origin_kind = originals.__code__, _quote_statistics_object, _QuoteStatisticsOrigin
weak_map_kind, raw_ref = WeakKeyDictionary, ref
"""),
'require':('originals: FunctionType, records: _StatisticsRegistry',"""
scope, error, fault_unreadable = globals(), MarketRestError, MarketRestFault.UNREADABLE
originals_code, origin_kind = originals.__code__, _QuoteStatisticsOrigin
raw_get, raw_type, weak_map_kind, current = object.__getattribute__, type, WeakKeyDictionary, _quote_statistics_object_current
"""),
'fingerprint':('',"""
raw_type, error, fault_unreadable = type, MarketRestError, MarketRestFault.UNREADABLE
read_kind, observed_kind, statistics_kind = HubQuoteStatistics24hRead, QuoteStatistics24hObservation, UsdMQuoteStatistics24h
"""),
'quote_statistics_24h_snapshot':('require: FunctionType, fingerprint: FunctionType',"""
scope, error, fault_unreadable, fault_rejected = globals(), MarketRestError, MarketRestFault.UNREADABLE, MarketRestFault.REJECTED
raw_type, venue_usdm = type, ContractVenue.USD_M
require_code, fingerprint_code = require.__code__, fingerprint.__code__
read_kind, observed_kind = HubQuoteStatistics24hRead, QuoteStatistics24hObservation
"""),
'_quote_statistics_24h_metadata':('require: FunctionType',"""
scope, error, fault_unreadable = globals(), MarketRestError, MarketRestFault.UNREADABLE
require_code = require.__code__
"""),
'_validate_quote_statistics_24h_read':('require: FunctionType, fingerprint: FunctionType',"""
scope, error, fault_unreadable = globals(), MarketRestError, MarketRestFault.UNREADABLE
require_code, fingerprint_code, raw_any, raw_zip = require.__code__, fingerprint.__code__, any, zip
""")
}
builder_names={}
for key,(args,setup) in configs.items():
 fn=copy.deepcopy(functions[key])
 if key in ('quote_statistics_24h_snapshot','_quote_statistics_24h_metadata'):
  fn.args.args[0].annotation=ast.Name(id='MarketHub',ctx=ast.Load())
 if key=='quote_statistics_24h_snapshot': fn.returns=ast.Name(id='HubQuoteStatistics24hRead',ctx=ast.Load())
 # Actual model class annotations, not runtime local-variable type expressions.
 for arg in fn.args.args:
  if arg.annotation is not None and isinstance(arg.annotation,ast.Name) and arg.annotation.id=='read_kind':
   arg.annotation=ast.Name(id='HubQuoteStatistics24hRead',ctx=ast.Load())
 builder='_build_quote_statistics_'+key.strip('_')
 builder_names[key]=builder
 body=ast.parse(setup).body+[fn]+ast.parse('return cast("FunctionType", '+key+')').body
 module=ast.parse('def '+builder+'('+args+') -> FunctionType:\n    pass\n')
 module.body[0].body=body;ast.fix_missing_locations(module)
 builders.append(ast.unparse(module))
 # Replace original nested definition with one import-time builder call.
 args_calls={'create':'originals, records','require':'originals, records','fingerprint':'','quote_statistics_24h_snapshot':'require, fingerprint','_quote_statistics_24h_metadata':'require','_validate_quote_statistics_24h_read':'require, fingerprint'}[key]
 replacement=ast.parse(key+' = '+builder+'('+args_calls+')').body[0]
 idx=main.body.index(functions[key]);main.body[idx]=replacement
# locals used only in the extracted functions need not occupy original main statement budget.
# Original originals guard continues capturing the final immutable layouts cell.
module=ast.parse('from typing import cast\nfrom trader_domain.market_models import UsdMQuoteStatistics24h\n')
existing={(type(n).__name__,getattr(n,'module',None)) :n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom))}
for n in module.body:
 for old in tree.body:
  if isinstance(old,ast.ImportFrom) and old.module==n.module:
   for alias in n.names:
    if not any(a.name==alias.name for a in old.names):old.names.append(alias)
   break
 else:tree.body.insert(3,n)
# Group only new native optional fields so original __init__ remains within the old statement budget.
hub=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='MarketHub')
init=next(n for n in hub.body if isinstance(n,ast.FunctionDef) and n.name=='__init__')
for i,n in enumerate(init.body):
 if isinstance(n,ast.Assign) and any(isinstance(x,ast.Attribute) and x.attr=='_rest' for x in n.targets):
  old=init.body[i:i+3];assert len(old)==3
  assert [x.targets[0].attr for x in old]==['_rest','_stats','_statistics_origin']
  init.body[i:i+3]=[ast.Assign(targets=[ast.Tuple(elts=[x.targets[0] for x in old],ctx=ast.Store())],value=ast.Tuple(elts=[x.value for x in old],ctx=ast.Load()))];break
# Registry alias has precise ownership and no strong value-to-owner cycle.
registry='_StatisticsRegistry = WeakKeyDictionary[object, tuple[ReferenceType[_QuoteStatisticsOrigin], ReferenceType[WeakKeyDictionary[HubQuoteStatistics24hRead, tuple[object, ...]]]]]\n'
# Replace annotation in main with same fixed alias.
for n in main.body:
 if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='records':n.annotation=ast.Name(id='_StatisticsRegistry',ctx=ast.Load())
prefix=t[:min(d.lineno for d in main.decorator_list or [main])-1] if False else None
# Preserve all old source bytes, replacing only newly authored main+adding new builders/alias.
start=main.lineno-1;end=main.end_lineno
lines=t.splitlines(keepends=True)
newmain=ast.unparse(ast.fix_missing_locations(main))
out=''.join(lines[:start])+registry+'\n\n'+'\n\n\n'.join(builders)+'\n\n\n'+newmain+'\n'+''.join(lines[end:])
# Apply import additions and the one authorized initializer grouping using freshly parsed coordinates.
fresh=ast.parse(out)
for old in [n for n in tree.body if isinstance(n,ast.ImportFrom) and n.module in ('typing','trader_domain.market_models')]:
 current=next(n for n in fresh.body if isinstance(n,ast.ImportFrom) and n.module==old.module)
 s=out.splitlines(keepends=True);out=''.join(s[:current.lineno-1])+ast.unparse(old)+'\n'+''.join(s[current.end_lineno:])
 fresh=ast.parse(out)
currenthub=next(n for n in fresh.body if isinstance(n,ast.ClassDef) and n.name=='MarketHub')
curinit=next(n for n in currenthub.body if isinstance(n,ast.FunctionDef) and n.name=='__init__')
# Initializer source replacement only three new/adjacent assignments, never rewrite old body.
group=next(n for n in init.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Tuple) and any(isinstance(x,ast.Attribute) and x.attr=='_stats' for x in n.targets[0].elts))
indices=[n for n in curinit.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Attribute) and x.attr in ('_rest','_stats','_statistics_origin') for x in n.targets)]
assert len(indices)==3
s=out.splitlines(keepends=True);out=''.join(s[:indices[0].lineno-1])+'        '+ast.unparse(ast.fix_missing_locations(group))+'\n'+''.join(s[indices[-1].end_lineno:])
ast.parse(out);compile(out,str(p),'exec');(D/'HUB_BEFORE_FACTOR_STATIC1.py').write_bytes(p.read_bytes());p.write_bytes(out.encode('utf-8'))
print(hashlib.sha256(p.read_bytes()).hexdigest())
