from pathlib import Path
import ast,datetime,hashlib,json,subprocess,difflib
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-portal-arabic-assets'
A=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/arabic-http-actual16-architecture1-author-v1'
E=A/'review-guard-correction-v1';assert not E.exists();E.mkdir()
sha=lambda b:hashlib.sha256(b).hexdigest()
names=['tests/architecture/test_tripwires.py','AGENTS.md','docs/spec/mistakes-ledger.md']
before={n:(W/n).read_bytes() for n in names}
assert sha(before[names[0]])=='e7014d73cf1d4fb00a6164bf574ebec877e99b20fa7c87661273aa2ed453567c'
for n,b in before.items():(E/('BEFORE_'+Path(n).name)).write_bytes(b)
s=before[names[0]].decode('utf-8');tree=ast.parse(s)
def span(name):
 rows=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name];assert len(rows)==1
 n=rows[0];a=min([n.lineno]+[x.lineno for x in n.decorator_list]);ls=s.splitlines(keepends=True)
 return ''.join(ls[a-1:n.end_lineno])
old=span('_portal_static_decorated_function')
new='def _portal_static_decorated_function(owner: ast.ClassDef, name: str) -> ast.FunctionDef:\n    """Only the two original decorated static-portal contexts; plain selectors stay strict."""\n    decorators = {("_Input", "of"): "classmethod", ("PortalSecurity", "static"): "contextmanager"}\n    context = owner.name, name\n    assert context in decorators\n    rows = [\n        node\n        for node in owner.body\n        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name\n    ]\n    assert len(rows) == 1\n    selected = rows[0]\n    assert isinstance(selected, ast.FunctionDef)\n    assert not selected.type_params\n    assert [ast.dump(node) for node in selected.decorator_list] == [\n        ast.dump(ast.Name(decorators[context], ast.Load()))\n    ]\n    return selected\n'
assert s.count(old)==1;s=s.replace(old,new,1)
old=span('test_static_decorated_selectors_reject_same_source_decorator_drift')
new=old.replace('@pytest.mark.parametrize("fault", ["missing", "wrong", "extra"])','@pytest.mark.parametrize(\n    "fault", ["missing", "wrong", "extra", "type_parameters", "async_duplicate", "async_only"]\n)')
needle='    else:\n        selected.decorator_list.append(ast.Name("extra_guard_DATA", ast.Load()))\n'
replacement='    elif fault == "extra":\n        selected.decorator_list.append(ast.Name("extra_guard_DATA", ast.Load()))\n    elif fault == "type_parameters":\n        parameterized = ast.parse("def marker[StaticMemberDATA](): pass").body[0]\n        assert isinstance(parameterized, ast.FunctionDef)\n        selected.type_params[:] = parameterized.type_params\n    else:\n        declaration = ast.unparse(selected)\n        signature = f"def {member}("\n        assert declaration.count(signature) == 1\n        asynchronous = ast.parse(declaration.replace(signature, "async " + signature, 1)).body[0]\n        assert isinstance(asynchronous, ast.AsyncFunctionDef)\n        if fault == "async_duplicate":\n            owner.body.append(asynchronous)\n        else:\n            assert fault == "async_only"\n            owner.body[owner.body.index(selected)] = asynchronous\n'
assert old.count(needle)==1;new=new.replace(needle,replacement,1);assert new!=old;assert s.count(old)==1;s=s.replace(old,new,1)
aftertree=ast.parse(s);oldtree=ast.parse(before[names[0]].decode('utf-8'))
changed={'_portal_static_decorated_function','test_static_decorated_selectors_reject_same_source_decorator_drift'}
for oldnode,newnode in zip(oldtree.body,aftertree.body,strict=True):
 if getattr(oldnode,'name',None) not in changed:assert ast.dump(oldnode)==ast.dump(newnode)
assert all(not isinstance(x,ast.arg) or x.arg!='request' for n in aftertree.body if getattr(n,'name',None) in changed for x in ast.walk(n))
updates={names[0]:s.encode('utf-8')}
updates['AGENTS.md']=before['AGENTS.md']+b'\nA finite decorated selector keeps the original empty type-parameter guard and complete\nsync-plus-async duplicate-name census. Permit only its exact original decorator, and\nrequire the selected original synchronous declaration; causal controls cover each guard.\n'
updates['docs/spec/mistakes-ledger.md']=before['docs/spec/mistakes-ledger.md']+b'\nIndependent review of frozen6455/e701 found the decorated helper omitted the original\ntype-parameter guard and counted only synchronous declarations. This bounded source finding\nremains recorded as OPEN on that source. The correction preserves the generic helper, counts\nboth native AST declaration kinds, requires the single synchronous original and empty type\nparameters, and adds paired type-parameter, async-duplicate and async-only mutants. No product,\noriginal grant or actual HTTP payload changed. Static/source review and actual runtime remain\nseparate; the public-template alias blocker still prevents new full-snapshot gate preparation.\n'
(E/'CLAIM.json').write_text(json.dumps({'at':datetime.datetime.now(datetime.UTC).isoformat(),'status':'BEFORE_MINIMAL_GUARD_CORRECTION_SAME_ARCH1_CLAIM','source_before':'6455d4020b3729c3641966dcb1b3e44a85c53680','before':{n:sha(b) for n,b in before.items()},'scope':'same owned ARCH1+same-fix docs2; only decorated helper and its new causal test; product/generic/grants held','reason':'independent review OPEN1 type_params and async duplicate census','runtime':'UNRUN_REQUIRED_PUBLIC_INPUT_ALIAS_HOLD'},indent=2)+'\n',encoding='utf-8')
for n,b in before.items():assert (W/n).read_bytes()==b,n
for n,b in updates.items():(W/n).write_bytes(b)
(E/'SOURCE.patch').write_text(''.join(difflib.unified_diff(before[names[0]].decode('utf-8').splitlines(keepends=True),s.splitlines(keepends=True),fromfile='a/'+names[0],tofile='b/'+names[0])),encoding='utf-8')
result={'at':datetime.datetime.now(datetime.UTC).isoformat(),'status':'SOURCE_ONLY_APPLIED_RUNTIME_UNRUN','before':{n:sha(b) for n,b in before.items()},'after':{n:sha(b) for n,b in updates.items()},'only_two_AST_declarations_changed':True,'all_old_product_generic_grants_held':True}
rb=(json.dumps(result,indent=2)+'\n').encode('utf-8');(E/'RESULT.json').write_bytes(rb);print('APPLIED',sha(rb),result['after'])
