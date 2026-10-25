from pathlib import Path
import ast,hashlib
R=Path('C:/Users/NSDAA/CRYPTO');E=R/'.cache/continuation-20261024/phase5-continuation/E1-user-events-implementation'
OLD=E/'scope-and-events-candidate';B=E/'scope-and-events-candidate-v2'
assert hashlib.sha256((OLD/'proof/source-ready.json').read_bytes()).hexdigest()=='49d4479b15e9d12d3d487c1b11ac3ef0eb52e3563c1ac097906746d60e3849ab'
for p in ('tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py'):
 for root in ('preimages','source'):(B/root/Path(p).parent).mkdir(parents=True,exist_ok=True)
 (B/'preimages'/p).write_bytes((OLD/'source'/p).read_bytes());(B/'source'/p).write_bytes((OLD/'source'/p).read_bytes())
(B/'proof').mkdir(parents=True,exist_ok=True)
p=B/'source/tests/architecture/test_tripwires.py';s=p.read_text(encoding='utf-8')
old='''def test_no_table_but_the_pinned_kraken_rows_holds_a_stream_grant() -> None:
    """Even applying ALL_GRANTS to raw stream findings can exempt only the pinned Kraken rows."""
    exempt = pinned_kraken_stream_grants()
    rows = [grant for grant in ALL_GRANTS if grant.rule == "SCOPE-STREAM"]
    assert len(rows) == len(exempt)
    assert all(any(row is grant for grant in exempt) for row in rows)
'''
new='''def test_no_table_but_the_pinned_kraken_rows_holds_a_stream_grant() -> None:
    """Retain the Kraken identity oracle; only three guarded Phase5 type rows are additional."""
    exempt = pinned_kraken_stream_grants()
    phase5 = tuple(grant for grant in PHASE_5_GRANTS if grant.rule == "SCOPE-STREAM")
    assert tuple((grant.path, grant.rule, grant.detail) for grant in phase5) == (
        ("src/trader_domain/user_events.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
        ("src/trader_domain/user_events.py", "SCOPE-STREAM", "literal 'ListenKeyExpired'"),
        ("src/trader_domain/user_events.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
    )
    _assert_e1_expiry_notification_context(_e1_expiry_source())
    all_rows = [grant for grant in ALL_GRANTS if grant.rule == "SCOPE-STREAM"]
    rows = [row for row in all_rows if not any(row is owned for owned in phase5)]
    assert len(rows) == len(exempt)
    assert all(any(row is grant for grant in exempt) for row in rows)
    assert len(all_rows) == len(rows) + len(phase5)
    assert all(sum(row is owned for row in all_rows) == 1 for owned in phase5)
'''
assert s.count(old)==1;s=s.replace(old,new)
anchor='def _assert_e1_expiry_binding_surface(module: ast.Module, protected: set[str]) -> None:\n'
helpers=r'''def _assert_e1_expiry_inert_annotation(annotation: ast.expr | None) -> None:
    if annotation is None:
        return
    inert = (ast.Name, ast.Load, ast.Subscript, ast.Tuple, ast.Constant, ast.BinOp, ast.BitOr)
    assert all(isinstance(node, inert) for node in ast.walk(annotation)), "no evaluated type expression"


def _assert_e1_expiry_method_frontier(method: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
    """Definition-time expressions only; frozen legal validator bodies remain unexamined."""
    assert not method.args.defaults, "no evaluated method defaults"
    assert all(value is None for value in method.args.kw_defaults), "no evaluated keyword defaults"
    for argument in (*method.args.posonlyargs, *method.args.args, *method.args.kwonlyargs):
        _assert_e1_expiry_inert_annotation(argument.annotation)
    _assert_e1_expiry_inert_annotation(method.returns)
    for decorator in method.decorator_list:
        if isinstance(decorator, ast.Name):
            assert decorator.id == "classmethod", "canonical builtin method decorator"
            continue
        assert isinstance(decorator, ast.Call)
        assert isinstance(decorator.func, ast.Name)
        assert decorator.func.id in {"field_validator", "model_validator"}
        assert all(isinstance(value, ast.Constant) for value in decorator.args)
        assert all(keyword.arg is not None for keyword in decorator.keywords)
        assert all(isinstance(keyword.value, ast.Constant) for keyword in decorator.keywords)


def _assert_e1_expiry_class_frontier(module: ast.Module) -> None:
    """No import-time class execution may mutate the protected schema bindings."""
    bases = {"BaseModel", "_EventRecord", "_InstrumentRecord", "_InstrumentEvent", "StrEnum"}
    for cls in (node for node in module.body if isinstance(node, ast.ClassDef)):
        assert not cls.decorator_list, "no evaluated class decorators"
        assert not cls.keywords, "no custom metaclass or class keyword execution"
        assert len(cls.bases) == 1
        assert isinstance(cls.bases[0], ast.Name)
        assert cls.bases[0].id in bases
        for statement in cls.body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _assert_e1_expiry_method_frontier(statement)
            elif isinstance(statement, ast.AnnAssign):
                assert isinstance(statement.target, ast.Name)
                assert statement.value is None, "required typed fields only"
                _assert_e1_expiry_inert_annotation(statement.annotation)
            elif isinstance(statement, ast.Assign):
                assert all(isinstance(target, ast.Name) for target in statement.targets), "no class attribute/subscript mutation"
                if cls.name == "_EventRecord":
                    assert len(statement.targets) == 1
                    assert isinstance(statement.targets[0], ast.Name)
                    assert statement.targets[0].id == "model_config"
                    # The earlier whole-class AST pin validates this exact ConfigDict call.
                else:
                    assert cls.name == "StreamStateCause", "no executable class assignments"
                    assert isinstance(statement.value, ast.Constant)
                    assert isinstance(statement.value.value, str)
            else:
                assert isinstance(statement, ast.Expr)
                assert isinstance(statement.value, ast.Constant)
                assert isinstance(statement.value.value, str), "only inert class docstrings"


'''
assert s.count(anchor)==1;s=s.replace(anchor,helpers+anchor)
needle='''    for statement in module.body:
        declarative = isinstance(statement, (ast.Import, ast.ImportFrom, ast.ClassDef, ast.TypeAlias))
'''
# Formatter may have expanded the tuple; insert the frontier once at the next function boundary instead.
call='    _assert_e1_expiry_binding_surface(module, protected)\n';assert s.count(call)==1;s=s.replace(call,call+'    _assert_e1_expiry_class_frontier(module)\n')
s=s.replace('''        "NonNegativeInt": "trader_domain.exchange_models",
''','''        "NonNegativeInt": "trader_domain.exchange_models",
        "field_validator": "pydantic",
        "model_validator": "pydantic",
        "StrEnum": "enum",
''',1)
needle='''        "_EventRecord",
        "EventStamp",
''';assert s.count(needle)==1;s=s.replace(needle,'''        "_EventRecord",
        "_InstrumentRecord",
        "_InstrumentEvent",
        "EventStamp",
''',1)
s=s.replace('    protected = set(owners) | own | {"UserEvent", "__all__"}\n','    protected = set(owners) | own | {"UserEvent", "__all__", "classmethod"}\n',1)
s=s.replace('in own | {"UserEvent", "__all__"}\n','in own | {"UserEvent", "__all__", "classmethod"}\n',1)
s=s.replace('    for name in set(owners) | own | {"UserEvent"}:\n','    for name in set(owners) | own | {"UserEvent", "classmethod"}:\n',1)
# Add each direct import-time variant to the original source-bound negative matrix.
needle='        "dynamic-rebind": \'\\nglobals()["Literal"] = OtherType\\n\',\n'
if needle not in s:
 needle=next(line for line in s.splitlines(keepends=True) if line.startswith('        "dynamic-rebind":'))
assert s.count(needle)==1
extras={
 'class-global-field':'\nclass _ExpiryBindingMutation(_EventRecord):\n    globals()["Field"] = lambda *args, **kwargs: None\n',
 'class-model-config':'\nclass _ExpirySchemaMutation(_EventRecord):\n    _EventRecord.model_config["frozen"] = False\n',
 'class-call':'\nclass _ExpiryBindingMutation(_EventRecord):\n    setattr(_EventRecord, "model_config", {})\n',
}
# Insert extra classes BEFORE the alias, matching the actual import-time attack order.
local_map={
 'existing-class-subscript':('class _InstrumentRecord(_EventRecord):','class _InstrumentRecord(_EventRecord):\n    globals()["Field"] = lambda *args, **kwargs: None'),
 'class-field-default':('    asset: Text\n','    asset: Text = change_schema()\n'),
 'class-annotation-call':('    asset: Text\n','    asset: change_schema()\n'),
 'class-method-default':('def _detach_key(cls, value: InstrumentKey)', 'def _detach_key(cls, value: InstrumentKey = change_schema())'),
 'class-method-decorator':('    @field_validator("key")','    @change_schema()\n    @field_validator("key")'),
 'class-metaclass':('class _InstrumentRecord(_EventRecord):','class _InstrumentRecord(_EventRecord, metaclass=change_schema()):'),
 'class-base-call':('class _InstrumentRecord(_EventRecord):','class _InstrumentRecord(change_schema()):'),
}
anchor='    before, body = source.split("class ListenKeyExpired(_EventRecord):", 1)\n'
assert s.count(anchor)==1
insert='    class_additions = '+repr(extras)+'\n    class_changes = '+repr(local_map)+'''\n    if fault in class_additions:
        return source.replace("type UserEvent =", class_additions[fault] + "\\ntype UserEvent =", 1)
    if fault in class_changes:
        old, new = class_changes[fault]
        assert old in source
        return source.replace(old, new, 1)
'''
s=s.replace(anchor,insert+anchor)
needle='        "dynamic-rebind",\n';assert s.count(needle)==1
s=s.replace(needle,needle+''.join('        '+repr(name)+',\n' for name in [*extras,*local_map]))
ast.parse(s);p.write_text(s,encoding='utf-8',newline='\n')
print('V2 cache only, V1 frozen; direct class controls',len(extras)+len(local_map))
