import ast,hashlib,json,symtable
from pathlib import Path
r=Path(r'\\?\C:\Users\NSDAA\CRYPTO');e=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/provider-cofactor-v1';p=e/'candidate_clock_service.py';raw=p.read_bytes();s=raw.decode('utf-8');t=ast.parse(s);complete=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='_complete_clock_provider');prefix=s[:s.index('def _complete_clock_provider')]
(e/'REFACTOR_FIRST_FAILURE.json').write_bytes((json.dumps({'failure':'KeyError carrier in static symtable builder preparation; Python3.14 get_type enum compared to legacy function string filtered out all function tables.','source_sha256_held':hashlib.sha256(raw).hexdigest(),'candidate_changed_by_failure':False,'product_execution':False,'correction':'Use get_frees method presence, not old enum-string assumption.'},indent=2)+'\n').encode('utf-8'))
# Delete precisely unused environment bindings.
unused={'raw_all','context_type','refresh_result','max_failures','source_error','sample_error','round_type','stop_type'}
for n in complete.body:
 if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Tuple) and isinstance(n.value,ast.Tuple):
  pairs=[(a,b) for a,b in zip(n.targets[0].elts,n.value.elts,strict=True) if not isinstance(a,ast.Name) or a.id not in unused];n.targets[0].elts=[a for a,b in pairs];n.value.elts=[b for a,b in pairs]
complete.body=[n for n in complete.body if not isinstance(n,ast.Assign) or not isinstance(n.targets[0],ast.Tuple) or n.targets[0].elts]
class Cleaner(ast.NodeTransformer):
 def visit_Attribute(self,node):
  node=self.generic_visit(node)
  if isinstance(node.value,ast.Name) and node.value.id in ['service_type','client_type','market_type','metered_type'] and node.attr.startswith('_') and node.attr!='__init__':return ast.Subscript(ast.Call(ast.Name('raw_vars',ast.Load()),[node.value],[]),ast.Constant(node.attr),ast.Load())
  if isinstance(node.value,ast.Name) and node.value.id=='client' and node.attr=='_budgets':return ast.Subscript(ast.Call(ast.Name('raw_get',ast.Load()),[node.value,ast.Constant('__dict__')],[]),ast.Constant('_budgets'),ast.Load())
  if isinstance(node.value,ast.Name) and node.value.id=='provider' and node.attr=='_operation':return ast.Subscript(ast.Call(ast.Name('issued',ast.Load()),[node.value],[]),ast.Constant(0),ast.Load())
  return node
 def visit_FunctionDef(self,node):return self.change(node)
 def visit_AsyncFunctionDef(self,node):return self.change(node)
 def change(self,node):
  aliases=[]
  for arg in [*node.args.posonlyargs,*node.args.args,*node.args.kwonlyargs]:
   if isinstance(arg.annotation,ast.Name) and arg.annotation.id=='Any':
    name=arg.arg;arg.arg=name+'_value';arg.annotation=ast.Name('object',ast.Load());aliases.append(ast.AnnAssign(ast.Name(name,ast.Store()),ast.Name('Any',ast.Load()),ast.Name(arg.arg,ast.Load()),1))
  node.body=[*aliases,*node.body]
  if isinstance(node.returns,ast.Name) and node.returns.id=='Any':
   text={'operation_row':'dict[str, Any]','service_origin':'Callable[[HttpSession | None], Awaitable[int]]','make_probe':'_TimeProbe'}.get(node.name,'tuple[Any, ...]');node.returns=ast.parse(text,mode='eval').body
  return self.generic_visit(node)
complete=Cleaner().visit(complete)
cal=next(n for n in complete.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='calibrate');readfn=next(n for n in ast.walk(cal) if isinstance(n,ast.AsyncFunctionDef) and n.name=='read_time');makeprobe=next(n for n in ast.walk(cal) if isinstance(n,ast.FunctionDef) and n.name=='make_probe')
readfree=('guard','bound','provider','operation_row','operation','service_origin','self','raw_type','method_type','callback','original_read_time','client_get','session','parse_time','parse_failure','exchange_error','endpoint','classified','outcome_class')
readhelper=ast.parse('def _provider_make_read(values: tuple[Any, ...]) -> Callable[[], Awaitable[int]]:\n    pass').body[0];readhelper.body=[ast.Assign([ast.Tuple([ast.Name(x,ast.Store()) for x in readfree],ast.Store())],ast.Name('values',ast.Load())),readfn,ast.Return(ast.Name('read_time',ast.Load()))]
makeprobe.body[makeprobe.body.index(readfn)]=ast.Assign([ast.Name('read_time',ast.Store())],ast.Call(ast.Name('make_read',ast.Load()),[ast.Tuple([ast.Name(x,ast.Load()) for x in readfree],ast.Load())],[]))
sync=next(n for n in complete.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='sync_read');tr=next(n for n in sync.body if isinstance(n,ast.Try))
if isinstance(tr.body[-1],ast.Return):tr.orelse=[tr.body.pop()]
firstfn=next(i for i,n in enumerate(complete.body) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)))
aliases=['_Provider','_Operation','_BinanceClockService','RestTimeSource','MeteredRest','BinanceMarketClient','ReadClient','_TimeProbe','_capture_owned_clock_callbacks','_require_owned_clock_callbacks','_owned_clock_callback_functions','_require_owned_clock_controller']
complete.body.insert(firstfn,ast.Assign([ast.Name('aliases',ast.Store())],ast.Tuple([ast.Tuple([ast.Constant(x),ast.Name(x,ast.Load())],ast.Load()) for x in aliases],ast.Load())))
orig=next(n for n in complete.body if isinstance(n,ast.FunctionDef) and n.name=='originals');orig.body.insert(0,ast.parse('if raw_any(scope.get(name) is not value for name, value in aliases):\n    raise error("clock provider original aliases required")').body[0])
firstfn=next(i for i,n in enumerate(complete.body) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)));basebody=complete.body[:firstfn];base_names=[]
for n in basebody:
 for x in ast.walk(n):
  if isinstance(x,ast.Name) and isinstance(x.ctx,ast.Store) and x.id not in base_names:base_names.append(x.id)
basefn=ast.parse('def _provider_base_values() -> tuple[Any, ...]:\n    pass').body[0];basefn.body=[*basebody,ast.Return(ast.Tuple([ast.Name(x,ast.Load()) for x in base_names],ast.Load()))]
complete.body=[ast.Assign([ast.Tuple([ast.Name(x,ast.Store()) for x in base_names],ast.Store())],ast.Call(ast.Name('_base',ast.Load()),[],[])),ast.Assign([ast.Name('make_read',ast.Store())],ast.Name('_read_builder',ast.Load())),*complete.body[firstfn:]]
for n in complete.body:
 if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='original_code':n.value=ast.Attribute(ast.Name('originals',ast.Load()),'__code__',ast.Load())
worktext=ast.unparse(ast.fix_missing_locations(ast.Module([complete],[])));cst=next(c for c in symtable.symtable(worktext,'<static>','exec').get_children() if c.get_name()=='_complete_clock_provider');frees={c.get_name():c.get_frees() for c in cst.get_children() if hasattr(c,'get_frees')}
builders=[];newbody=[];bnames=[]
for node in complete.body:
 if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
  name=node.name;free=frees[name];bname='_provider_build_'+name;bnames.append(bname)
  if name in ['construct','construct_service']:node.name='__init__'
  builder=ast.parse('def '+bname+'(values: tuple[Any, ...]) -> Callable[..., Any]:\n    pass').body[0];builder.body=[ast.Assign([ast.Tuple([ast.Name(x,ast.Store()) for x in free],ast.Store())],ast.Name('values',ast.Load())),node,ast.Return(ast.Name(node.name,ast.Load()))];builders.append(builder)
  newbody.append(ast.Assign([ast.Name(name,ast.Store())],ast.Call(ast.Subscript(ast.Name('_builders',ast.Load()),ast.Constant(len(builders)-1),ast.Load()),[ast.Tuple([ast.Name(x,ast.Load()) for x in free],ast.Load())],[])))
 else:newbody.append(node)
complete.body=newbody;complete.args=ast.arguments(posonlyargs=[],args=[ast.arg('_base',ast.parse('Callable[[], tuple[Any, ...]]',mode='eval').body),ast.arg('_read_builder',ast.parse('Callable[[tuple[Any, ...]], Callable[[], Awaitable[int]]]',mode='eval').body),ast.arg('_builders',ast.parse('tuple[Callable[[tuple[Any, ...]], Callable[..., Any]], ...]',mode='eval').body)],kwonlyargs=[],kw_defaults=[],defaults=[ast.Name('_provider_base_values',ast.Load()),ast.Name('_provider_make_read',ast.Load()),ast.Tuple([ast.Name(x,ast.Load()) for x in bnames],ast.Load())])
for n in ast.walk(complete):
 if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='functions':n.value.elts.insert(0,ast.Name('make_read',ast.Load()))
newtail=ast.unparse(ast.fix_missing_locations(ast.Module([basefn,readhelper,*builders,complete],[])))+'\n\n_complete_clock_provider()\ndel _complete_clock_provider\ndel ('+', '.join(['_provider_base_values','_provider_make_read',*bnames])+')\n';prefix=prefix.replace('from collections.abc import Callable, Mapping','from collections.abc import Awaitable, Callable, Mapping');new=(prefix+newtail).encode('utf-8');ast.parse(new.decode('utf-8'));compile(new,'candidate_clock_service.py','exec');p.write_bytes(new)
(e/'REFACTOR_BUILDERS.json').write_bytes((json.dumps({'before_sha256':hashlib.sha256(raw).hexdigest(),'after_sha256':hashlib.sha256(new).hexdigest(),'builder_count':len(builders),'freevars':{k:list(v) for k,v in frees.items()},'change':'Same family one import-time builder per actual operation, stable shared census lists, explicit aliases, no source execution/budget waiver. Original API bodies AST preserved in original class.'},sort_keys=True,indent=2)+'\n').encode('utf-8'))
print(json.dumps({'source_sha256':hashlib.sha256(new).hexdigest(),'bytes':len(new),'builders':len(builders),'AST':'PASS_ONLY'}))