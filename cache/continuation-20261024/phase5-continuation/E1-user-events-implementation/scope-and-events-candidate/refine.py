from pathlib import Path
import ast
B=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/phase5-continuation/E1-user-events-implementation/scope-and-events-candidate')
p=B/'source/tests/architecture/test_tripwires.py';s=p.read_text(encoding='utf-8');(B/'proof/pre-style-tripwires.py').write_text(s,encoding='utf-8')
t=ast.parse(s);lines=s.splitlines(keepends=True);edits=[]
for fn in t.body:
 if not isinstance(fn,ast.FunctionDef) or not(fn.name.startswith('_e1_expiry') or fn.name.startswith('_assert_e1_expiry') or fn.name.startswith('test_e1_expiry')):continue
 for n in ast.walk(fn):
  if isinstance(n,ast.Assert) and isinstance(n.test,ast.BoolOp) and isinstance(n.test.op,ast.And):
   def parts(x):
    return [v for child in x.values for v in parts(child)] if isinstance(x,ast.BoolOp) and isinstance(x.op,ast.And) else [x]
   suffix='' if n.msg is None else ', '+ast.unparse(n.msg)
   new=''.join(' '*n.col_offset+'assert '+ast.unparse(v)+suffix+'\n' for v in parts(n.test))
   edits.append((n.lineno-1,n.end_lineno,new))
for lo,hi,new in sorted(edits,reverse=True):lines[lo:hi]=[new]
s=''.join(lines)
anchor='def _assert_e1_expiry_type_bindings(module: ast.Module) -> None:\n'
extra=r'''def _assert_e1_expiry_binding_surface(module: ast.Module, protected: set[str]) -> None:
    """Reject non-Name binders and executable module mutations as well as normal stores."""
    for node in ast.walk(module):
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            assert not protected.intersection(node.names), "no declared type rebinding"
        if isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar, ast.MatchMapping,
                             ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)):
            names = {v for key, v in ast.iter_fields(node) if key in {"name", "rest"} and isinstance(v, str)}
            assert not protected.intersection(names), "no indirect type binding"
    for statement in module.body:
        declarative = isinstance(statement, (ast.Import, ast.ImportFrom, ast.ClassDef, ast.TypeAlias))
        export = isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name) and statement.targets[0].id == "__all__"
        docstring = isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str)
        assert declarative or export or docstring, "no executable module binding surface"


'''
assert s.count(anchor)==1;s=s.replace(anchor,extra+anchor)
needle='    protected = set(owners) | own | {"UserEvent", "__all__"}\n';assert s.count(needle)==1;s=s.replace(needle,needle+'    _assert_e1_expiry_binding_surface(module, protected)\n')
needle=next(line for line in s.splitlines(keepends=True) if line.startswith('        "parameter-shadow":'))
assert s.count(needle)==1
s=s.replace(needle,needle+'''        "except-shadow": '\\ntry:\\n    do_something()\\nexcept Exception as Literal:\\n    pass\\n',
        "match-shadow": '\\nmatch value:\\n    case {"Literal": Literal}: pass\\n',
        "dynamic-rebind": '\\nglobals()["Literal"] = OtherType\\n',
''')
needle='        "parameter-shadow",\n';assert s.count(needle)==1;s=s.replace(needle,needle+'        "except-shadow",\n        "match-shadow",\n        "dynamic-rebind",\n')
ast.parse(s);p.write_text(s,encoding='utf-8',newline='\n')
print('split_asserts',len(edits),'source_only',True)
