"""Independent inverse of three declared source deltas; AST/hash only, no imports/tests."""
import ast
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[5]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
dump=lambda n:ast.dump(n,include_attributes=False)
pins=read(BASE/'candidate-pins.json')
pre=read(BASE/'preimage-pins.json')
assert len(pins)==len(pre)==3 and set(pins)==set(pre)
for rel,h in pins.items(): assert sha(BASE/'candidate'/rel)==h
for rel,h in pre.items(): assert sha(ROOT/rel)==sha(BASE/'preimages'/rel)==h
trees={rel:ast.parse((BASE/'candidate'/rel).read_bytes()) for rel in pins}
olds={rel:ast.parse((BASE/'preimages'/rel).read_bytes()) for rel in pins}
domain='src/trader_domain/funding_history.py'
t=trees[domain]
imports=[n for n in t.body if isinstance(n,ast.ImportFrom) and n.module=='trader_domain.venues']
assert len(imports)==1 and [(n.name,n.asname) for n in imports[0].names]==[('require_binance_segment',None)]
t.body.remove(imports[0])
old_function=next(n for n in olds[domain].body if isinstance(n,ast.FunctionDef) and n.name=='_instrument')
function=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='_instrument')
expected=ast.parse('''def _instrument(venue: object, symbol: object) -> None:
    """Refuse foreign types before invoking symbol protocols."""
    if type(venue) is not ContractVenue:
        raise ValueError("funding history requires COIN-M")
    try:
        require_binance_segment(venue)
    except ValueError:
        raise ValueError("funding history requires COIN-M") from None
    if venue is not ContractVenue.COIN_M:
        raise ValueError("funding history requires COIN-M")
''').body[0]
assert dump(ast.Module(body=function.body[:4],type_ignores=[]))==dump(ast.Module(body=expected.body,type_ignores=[]))
function.body[1:4]=[copy.deepcopy(old_function.body[1])]
assert dump(t)==dump(olds[domain])

venue='tests/architecture/test_venue_static.py'
t=trees[venue]
var=lambda tree,name:next(n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==name)
guarded=var(t,'GUARDED_BRANCHES').value.args[0]
assert isinstance(guarded,ast.Set) and len(guarded.elts)==15
added=ast.parse("('src/trader_domain/funding_history.py', '_instrument')",mode='eval').body
assert sum(dump(n)==dump(added) for n in guarded.elts)==1
guarded.elts=[n for n in guarded.elts if dump(n)!=dump(added)]
bad=var(t,'VIOLATING').value
good=var(t,'CLEAN').value
assert isinstance(bad,ast.List) and isinstance(good,ast.List)
expected_bad=[
 ('funding-history listed site without its guard','src/trader_domain/funding_history.py','def _instrument(venue, symbol):\n    return venue is not ContractVenue.COIN_M\n','VEN-1'),
 ('funding-history guard on the wrong operand','src/trader_domain/funding_history.py','def _instrument(venue, symbol):\n    require_binance_segment(symbol)\n    return venue is not ContractVenue.COIN_M\n','VEN-1'),
]
expected_good=('funding-history exact operand is guarded before its branch','src/trader_domain/funding_history.py','def _instrument(venue, symbol):\n    require_binance_segment(venue)\n    return venue is not ContractVenue.COIN_M\n')
assert [ast.literal_eval(n) for n in bad.elts[:2]]==expected_bad
assert ast.literal_eval(good.elts[0])==expected_good
del bad.elts[:2]
del good.elts[0]
name='test_every_listed_branch_still_exists_so_that_no_row_can_hide_a_new_one'
inventory=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==name)
changed=[n for n in ast.walk(inventory) if isinstance(n,ast.Constant) and type(n.value)is int and n.value==15]
assert len(changed)==1
changed[0].value=14
assert dump(t)==dump(olds[venue])

test='tests/unit/domain/test_funding_history.py'
t=trees[test]
name='test_only_the_explicit_native_coin_m_venue_is_accepted'
function=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==name)
assert len(function.decorator_list)==1
dec=function.decorator_list[0]
assert isinstance(dec,ast.Call) and isinstance(dec.args[1],ast.List)
values=dec.args[1].elts
assert len(values)==6
assert [ast.unparse(n) for n in values[:3]]==['ContractVenue.USD_M','ContractVenue.BYBIT_LINEAR','ContractVenue.OKX_SWAP']
del values[1:3]
assert dump(t)==dump(olds[test])

records={}
for rel in pins:
    original=olds[rel]
    new=ast.parse((BASE/'candidate'/rel).read_bytes())
    old_asserts=Counter(dump(n) for n in ast.walk(original) if isinstance(n,ast.Assert))
    new_asserts=Counter(dump(n) for n in ast.walk(new) if isinstance(n,ast.Assert))
    if rel==venue:
        old_expr=ast.parse('assert len(GUARDED_BRANCHES) == 14').body[0]
        new_expr=ast.parse('assert len(GUARDED_BRANCHES) == 15').body[0]
        assert old_asserts[dump(old_expr)]==new_asserts[dump(new_expr)]==1
        new_asserts.subtract({dump(new_expr):1});new_asserts.update({dump(old_expr):1})
        new_asserts=+new_asserts
    assert old_asserts==new_asserts
    records[rel]={'preimage_sha256':pre[rel],'candidate_sha256':pins[rel],'whole_module_inverse_exact':True,'original_assert_multiplicity_retained_except_declared_inventory14to15_only':True,'assert_count':sum(old_asserts.values())}
result={'status':'CLEAR_DECLARED_THREE_PATH_SOURCE_DELTA_INDEPENDENT_AST_ONLY','reviewer':'/root/r11_feasibility','candidate_pins':pins,'preimage_pins':pre,'modules':records,'source_semantics':'Native ContractVenue exact-type refusal precedes original require_binance_segment; non-Binance ValueError maps to unchanged fixed text, then COIN-M restriction and all original symbol/number/time/page logic exact. No limit, math, parser, endpoint or authority change.','architecture_semantics':'Original _branches/_guards/_guarded/scan_branches and ALL other scanner/test functions wholeAST exact; original14 guarded sites retained plus only exact new source._instrument site. Missing-guard/wrong-operand snippets fail the original mechanism; same-operand earlier guard is positive. Only original inventory assert changes14to15.','domain_tests':'Original request+row refusal assertions are wholeAST exact; only native BYBIT_LINEAR+OKX_SWAP cases added. No suppression/coercion/catch weakening.','functional_runs_or_collection_by_reviewer':0,'static_packet_review_pending':True,'whole_or_full_R11_acceptance':False,'auditor_sha256':sha(Path(__file__))}
out=BASE/'source-three-inverse-independent-peer-r11-v1.json'
assert not out.exists()
out.write_bytes((json.dumps(result,indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out),'status':result['status']}))
