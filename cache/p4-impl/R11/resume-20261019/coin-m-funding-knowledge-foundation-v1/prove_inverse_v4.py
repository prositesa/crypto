"""Exact whole-module inverse AST proof; no product import or runtime."""
import ast
import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE, PRE = HERE/'candidates-v4', HERE/'preimages'
sha = lambda b: hashlib.sha256(b).hexdigest()
dump = lambda n: ast.dump(n,include_attributes=False)
records = []
new_names = {'_ObservedJson','FundingHistoryObservation','_BODY_SHA256_HEX_CHARS',
             'RULE_OBSERVATION_MISSING','RULE_OBSERVATION_SIGNED'}
new_methods = {'get_observed','fetch_coin_m_funding_history_observed','_get_observed'}
imports = {'dataclass','sha256','FundingHistoryObservation','_ObservedJson'}
for path in sorted(PRE.rglob('*.py')):
    name = path.relative_to(PRE).as_posix()
    before, after = ast.parse(path.read_bytes()), ast.parse((CANDIDATE/name).read_bytes())
    transformed = copy.deepcopy(after)
    removed = []
    for node in list(transformed.body):
        named = getattr(node,'name',None)
        target = node.target.id if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) else None
        if named in new_names or target in new_names:
            transformed.body.remove(node);removed.append(named or target);continue
        if isinstance(node,ast.ImportFrom):
            # Domain already imported dataclass, and MarketClient already imported dataclass.
            allowed = imports - ({'dataclass'} if not name.endswith('/client.py') else set())
            node.names = [a for a in node.names if a.name not in allowed]
            if not node.names:transformed.body.remove(node)
    for kind in [n for n in transformed.body if isinstance(n,ast.ClassDef)]:
        kind.body = [n for n in kind.body if getattr(n,'name',None) not in new_methods]
        if kind.name == 'HttpResponse':
            kind.body = [n for n in kind.body if not (isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='body_available_mono_ns')]
        if kind.name not in {'Httpx2Transport','StdlibHttpTransport'}:continue
        collect = next(n for n in kind.body if getattr(n,'name',None)=='_collect')
        added = [n for n in collect.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in {'frozen_body','body_available_mono_ns'}]
        assert len(added)==2
        assert dump(added[0].value)==dump(ast.parse('bytes(body)',mode='eval').body)
        assert dump(added[1].value)==dump(ast.parse('self._clock.monotonic_ns()',mode='eval').body)
        collect.body = [n for n in collect.body if n not in added]
        ret = collect.body[-1]
        assert isinstance(ret,ast.Return) and isinstance(ret.value,ast.Call)
        call = ret.value
        body = next(k for k in call.keywords if k.arg=='body')
        assert dump(body.value)==dump(ast.Name(id='frozen_body',ctx=ast.Load()))
        body.value = ast.parse('bytes(body)',mode='eval').body
        elapsed = next(k for k in call.keywords if k.arg=='elapsed_ms')
        assert isinstance(elapsed.value,ast.BinOp) and isinstance(elapsed.value.left,ast.BinOp)
        assert dump(elapsed.value.left.left)==dump(ast.Name(id='body_available_mono_ns',ctx=ast.Load()))
        elapsed.value.left.left = ast.parse('self._clock.monotonic_ns()',mode='eval').body
        extra = next(k for k in call.keywords if k.arg=='body_available_mono_ns')
        assert dump(extra.value)==dump(ast.Name(id='body_available_mono_ns',ctx=ast.Load()))
        call.keywords.remove(extra)
    if name.startswith('tests/'):
        count = 0
        for node in ast.walk(transformed):
            if isinstance(node,ast.Set):
                xs = [n for n in node.elts if isinstance(n,ast.Constant) and n.value=='fetch_coin_m_funding_history_observed']
                count += len(xs)
                node.elts = [n for n in node.elts if n not in xs]
        assert count==1
    assert dump(transformed)==dump(before),name
    original_asserts = [dump(n) for n in ast.walk(before) if isinstance(n,ast.Assert)]
    final_asserts = [dump(n) for n in ast.walk(transformed) if isinstance(n,ast.Assert)]
    assert original_asserts==final_asserts
    records.append({'path':name,'preimage_sha256':sha(path.read_bytes()),
                    'candidate_sha256':sha((CANDIDATE/name).read_bytes()),
                    'whole_module_inverse_ast_exact':True,'original_asserts':len(original_asserts)})
tests = []
for path in sorted((CANDIDATE/'tests').rglob('*.py')):
    name=path.relative_to(CANDIDATE).as_posix()
    if (PRE/name).exists():continue
    tree=ast.parse(path.read_bytes()); functions=[]
    for n in tree.body:
        if not isinstance(n,ast.FunctionDef) or not n.name.startswith('test_'):continue
        count=2 if any(a.arg=='harness' for a in n.args.args) else 1
        for deco in n.decorator_list:
            if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='parametrize':
                assert isinstance(deco.args[1],(ast.List,ast.Tuple))
                count*=len(deco.args[1].elts)
        functions.append({'name':n.name,'cases_forecast_not_collected':count})
    tests.append({'path':name,'sha256':sha(path.read_bytes()),'functions':functions,
                  'case_forecast_not_runtime':sum(x['cases_forecast_not_collected'] for x in functions),
                  'assertions':sum(isinstance(x,ast.Assert) for x in ast.walk(tree))})
receipt={'status':'AUTHOR_WHOLE_AST_INVERSE_EXACT_NO_RUNTIME', 'records':records,'new_tests':tests,
         'helper_sha256':sha(Path(__file__).read_bytes()),'no_product_imports':True}
out=HERE/'inverse-ast-v4.json'
assert not out.exists();out.write_bytes((json.dumps(receipt,indent=2)+'\n').encode())
print(json.dumps({'receipt_sha256':sha(out.read_bytes()),'old_modules_exact':len(records),
                  'new_forecast':sum(t['case_forecast_not_runtime'] for t in tests),
                  'new_assertions':sum(t['assertions'] for t in tests)}))
