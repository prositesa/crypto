"""Isolated HOST DATA comparison; no tracked source or runtime owner is changed."""
from pathlib import Path
import ast
import hashlib
import json
import statistics
import sys
import time

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-native-contract-price'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/primitive-cost-host-v1'
Q.mkdir(parents=True,exist_ok=True)
sys.path[:0]=[str(W/'src'),str(W)]
import trader_domain.market_source as m
from tests.unit.domain.market_support import book_top, captured_listing, mark_tick
from trader_domain.market_models import SymbolSnapshot

assert Path(m.__file__).resolve()==(W/'src/trader_domain/market_source.py').resolve()
records=tuple(row for label in ('fapi','dapi') for row in captured_listing(label).records)
assert len(records)>=61
# Pure L0 DATA only: the World fixture imports Linux runtime/fcntl and is not
# a valid HOST Windows dependency. No stub or emulated runtime is installed.
snapshots=tuple(SymbolSnapshot(record=row,top=book_top(symbol=row.symbol),mark=mark_tick(symbol=row.symbol),top_received_mono_ns=1,mark_received_mono_ns=1) for row in records)
values=[m.OwnedInstrument(row,None,None,None,1,1.0,1) for row in snapshots]
original=m._typed
source=(W/'src/trader_domain/market_source.py').read_text(encoding='utf-8'); tree=ast.parse(source)
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_typed')
old_ast=ast.dump(node,include_attributes=False)
fast=ast.parse('''if annotation is str or annotation is int or annotation is bool or annotation is float or annotation is Decimal or annotation is type(None):
    if type(value) is not annotation:
        raise TypeError("an exact original native field type is required")
    return _clone(value)
''').body[0]
node.body.insert(1,fast); module=ast.Module(body=[node],type_ignores=[]); ast.fix_missing_locations(module)
namespace={}; exec(compile(module,'<HOST_DATA_PRIMITIVE_PROTOTYPE>','exec'),m.__dict__,namespace)
prototype=namespace['_typed']
def copies(fn):
    m._typed=fn
    return tuple(m._copy_market_value(value,type(value)) for value in values)
samples={'original':[],'prototype':[]}
checks=[]
try:
    old=copies(original); new=copies(prototype)
    assert all(m._same_native(a,b) for a,b in zip(old,new,strict=True))
    assert all(a is not raw and b is not raw for a,b,raw in zip(old,new,values,strict=True))
    for value,annotation in ((True,int),(1,bool),('1',int),(1.0,int),(float('nan'),float),(float('inf'),float),(None,int),(1,str)):
        outcomes=[]
        for fn in (original,prototype):
            m._typed=fn
            try: result=fn(value,annotation)
            except (TypeError,ValueError) as exc: outcomes.append((type(exc).__name__,str(exc)))
            else: outcomes.append(('VALUE',type(result).__name__))
        assert outcomes[0]==outcomes[1]; checks.append(outcomes[0][0])
    for repeat in range(7):
        order=(('original',original),('prototype',prototype)) if repeat%2==0 else (('prototype',prototype),('original',original))
        for name,fn in order:
            start=time.perf_counter_ns(); result=copies(fn); elapsed=time.perf_counter_ns()-start
            assert len(result)==len(values); samples[name].append(elapsed)
finally:
    m._typed=original
assert m._typed is original
node.body.pop(1); assert ast.dump(node,include_attributes=False)==old_ast
medians={name:statistics.median(data) for name,data in samples.items()}
doc={'grade':'HOST_DATA_COST_COMPARISON_ONLY_NOT_NATIVE_NOT_APPLIED','source':str(W),'actual_import_origin':str(Path(m.__file__).resolve()),'source_sha256':hashlib.sha256((W/'src/trader_domain/market_source.py').read_bytes()).hexdigest(),'captured_contract_rows':len(records),'bundle_values':len(values),'candidate':'strict primitive annotation branch before typing reflection; all original nonprimitive body and clone calls retained','outputs_deep_native_equal':True,'input_detachment_held':True,'invalid_primitive_exact_errors':checks,'prototype_restored':True,'samples_ns':samples,'median_ns':medians,'median_saved_fraction':1-medians['prototype']/medians['original'],'limit':'Synthetic host DATA top/mark wrappers with actual captured contract metadata, no quality pass/producer/Root owner or target latency/throughput acceptance; no product source changed; Linux World fixture deliberately not imported'}
out=Q/'RESULT.json'; assert not out.exists(); out.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8'); print(json.dumps(doc))
