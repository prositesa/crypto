from pathlib import Path
import ast,hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/codex-p5-e1-vocabulary'
B=R/'.cache/continuation-20261024/phase5-continuation/E1-user-events-implementation/scope-and-events-candidate'
paths=['tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py'];expected=['400c6d92c79e048ffeac975738bbaebc4a6f1d2c7c835522ecf1966d3d43242d','3a7b1c8f18838665b4ccd74869a584bc40fb33d44e1632a20bfeb77398e80647']
for p,h in zip(paths,expected,strict=True):
 b=(W/p).read_bytes();assert hashlib.sha256(b).hexdigest()==h,p
 for prefix in ('preimages','source'):(B/prefix/Path(p).parent).mkdir(parents=True,exist_ok=True)
 (B/'preimages'/p).write_bytes(b)
(B/'proof').mkdir(parents=True,exist_ok=True)
s=(B/'preimages'/paths[0]).read_text(encoding='utf-8')
needle='''    Grant(
        "src/trader_domain/venue_ports.py",
        "SCOPE-TRADE",
        "defines submit_order",
        _PHASE_5 + " C-19; E1; AMEND5",
        "Pure Protocol declaration; exact abstract token-first body is guarded by AST.",
    ),
)'''
assert s.count(needle)==1
extra=''
for detail in ('identifier ListenKeyExpired',"literal 'ListenKeyExpired'","literal 'listenKeyExpired'"):
 extra+='''    Grant(
        "src/trader_domain/user_events.py",
        "SCOPE-STREAM",
        %s,
        _PHASE_5 + " E1/E3; PLAN 1061,1131,L-G; AMEND4/5",
        "Pure expiry notification type; exact export/class/kind/union AST context is guarded.",
    ),
'''%json.dumps(detail)
s=s.replace(needle,needle[:-1]+extra+')')
ast.parse(s);(B/'source'/paths[0]).write_text(s,encoding='utf-8',newline='\n')
s=(B/'preimages'/paths[1]).read_text(encoding='utf-8')
s=s.replace('import ast\n','import ast\nfrom copy import deepcopy\n',1)
rows='''    ("src/trader_domain/user_events.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
    ("src/trader_domain/user_events.py", "SCOPE-STREAM", "literal 'ListenKeyExpired'"),
    ("src/trader_domain/user_events.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
'''
anchor='PINNED_PHASE_5_RESTRICTED: tuple[tuple[str, str, str], ...] = (\n';assert s.count(anchor)==1;s=s.replace(anchor,anchor+rows)
assert s.count('    assert PINNED_PHASE_5_RESTRICTED == (\n')==1
s=s.replace('    assert PINNED_PHASE_5_RESTRICTED == (\n','    assert PINNED_PHASE_5_RESTRICTED == (\n'+''.join('    '+line+'\n' for line in rows.splitlines()),1)
s=s.replace('    assert len(PHASE_5_GRANTS) == 5\n','    assert len(PHASE_5_GRANTS) == 8\n',1)
s=s.replace('    assert {grant.rule for grant in PHASE_5_GRANTS} == {"SCOPE-TRADE"}\n','    assert {grant.rule for grant in PHASE_5_GRANTS} == {"SCOPE-TRADE", "SCOPE-STREAM"}\n',1)
s=s.replace('''    "listenKey" are prose (whitespace) and docstrings; they are not findings. The one exception
    is the pinned, identity-checked Kraken table (KR AMENDMENT 2026-10-23,
''','''    "listenKey" are prose (whitespace) and docstrings; they are not findings. Exceptions are
    the exact Phase5 expiry-notification type contexts guarded below and the pinned,
    identity-checked Kraken table (KR AMENDMENT 2026-10-23,
''',1)
s+=r'''


def _e1_expiry_source() -> str:
    return (PROJECT_ROOT / "src/trader_domain/user_events.py").read_text(encoding="utf-8")


def _assert_e1_expiry_classes(module: ast.Module) -> dict[str, ast.ClassDef]:
    expected = ast.parse(
        """class _EventRecord(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )
class EventStamp(_EventRecord):
    scope: VenueScope
    received_mono_ns: NonNegativeInt
    received_utc_ns: NonNegativeInt
    event_time_ms: TimeMs | None
    transaction_time_ms: TimeMs | None
class ListenKeyExpired(_EventRecord):
    kind: Literal["listenKeyExpired"]
    stamp: EventStamp
"""
    )
    classes = {}
    for shape in expected.body:
        assert isinstance(shape, ast.ClassDef)
        matches = [n for n in ast.walk(module) if isinstance(n, ast.ClassDef) and n.name == shape.name]
        assert len(matches) == 1 and matches[0] in module.body, "one top-level expiry type"
        actual = deepcopy(matches[0])
        if ast.get_docstring(actual) is not None:
            actual.body = actual.body[1:]
        assert ast.dump(actual) == ast.dump(shape), "exact frozen expiry class/base/stamp"
        classes[shape.name] = matches[0]
    return classes


def _assert_e1_expiry_type_bindings(module: ast.Module) -> None:
    owners = {
        "Literal": "typing", "Annotated": "typing", "BaseModel": "pydantic",
        "ConfigDict": "pydantic", "Field": "pydantic",
        "VenueScope": "trader_domain.venue_models",
        "TimeMs": "trader_domain.exchange_models",
        "NonNegativeInt": "trader_domain.exchange_models",
    }
    for name, owner in owners.items():
        matches = [
            (n, alias) for n in ast.walk(module) if isinstance(n, (ast.Import, ast.ImportFrom))
            for alias in n.names if (alias.asname or alias.name.split(".", 1)[0]) == name
        ]
        assert len(matches) == 1, "one canonical expiry type import"
        node, alias = matches[0]
        assert isinstance(node, ast.ImportFrom) and node in module.body
        assert node.level == 0 and node.module == owner and alias.name == name
        assert alias.asname is None, "canonical expiry type binding"
    own = {
        "_EventRecord", "EventStamp", "ListenKeyExpired", "OrderEvent", "AlgoEvent",
        "AccountEvent", "ConfigEvent", "MarginCallEvent", "TradeLiteHint", "StreamState",
    }
    protected = set(owners) | own | {"UserEvent", "__all__"}
    assert not any(
        alias.name == "*" or (alias.asname or alias.name.split(".", 1)[0]) in own | {"UserEvent", "__all__"}
        for node in ast.walk(module) if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    ), "no wildcard or expiry declaration import rebinding"
    allowed_stores = {
        id(n.name) for n in module.body if isinstance(n, ast.TypeAlias)
        and isinstance(n.name, ast.Name) and n.name.id == "UserEvent"
    }
    allowed_stores.update(
        id(t) for n in module.body if isinstance(n, ast.Assign)
        for t in n.targets if isinstance(t, ast.Name) and t.id == "__all__"
    )
    assert not any(
        isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del))
        and n.id in protected and id(n) not in allowed_stores for n in ast.walk(module)
    ), "no expiry type rebinding"
    assert not any(
        isinstance(n, ast.arg) and n.arg in protected for n in ast.walk(module)
    ), "no expiry type parameter shadowing"
    for name in set(owners) | own | {"UserEvent"}:
        definitions = [
            n for n in ast.walk(module) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.name == name
        ]
        assert len(definitions) == (1 if name in own else 0), "one native type declaration"
        assert all(n in module.body and isinstance(n, ast.ClassDef) for n in definitions)


def _e1_expiry_identifier_nodes(module: ast.Module) -> list[ast.AST]:
    fields = {"name", "id", "attr", "arg", "asname", "module", "rest"}
    matches = []
    for node in ast.walk(module):
        names = [v for field, v in ast.iter_fields(node) if field in fields and isinstance(v, str)]
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            names.extend(node.names)
        if isinstance(node, ast.MatchClass):
            names.extend(node.kwd_attrs)
        if "ListenKeyExpired" in names:
            matches.append(node)
    return matches


def _assert_e1_expiry_notification_context(source: str) -> None:
    module = ast.parse(source)
    classes = _assert_e1_expiry_classes(module)
    _assert_e1_expiry_type_bindings(module)
    exports = [n for n in module.body if isinstance(n, ast.Assign) and any(
        isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets
    )]
    assert len(exports) == 1 and len(exports[0].targets) == 1
    values = exports[0].value
    assert isinstance(values, ast.Tuple) and all(isinstance(n, ast.Constant) and isinstance(n.value, str) for n in values.elts)
    exported = [n for n in values.elts if isinstance(n, ast.Constant) and n.value == "ListenKeyExpired"]
    assert len(exported) == 1, "one literal expiry export"
    aliases = [n for n in ast.walk(module) if isinstance(n, ast.TypeAlias)
               and isinstance(n.name, ast.Name) and n.name.id == "UserEvent"]
    assert len(aliases) == 1 and aliases[0] in module.body
    expected = ast.parse("""type UserEvent = Annotated[
    OrderEvent | AlgoEvent | AccountEvent | ConfigEvent | MarginCallEvent
    | TradeLiteHint | ListenKeyExpired | StreamState, Field(discriminator="kind")]
""").body[0]
    assert ast.dump(aliases[0]) == ast.dump(expected), "exact eight-variant event union"
    references = [n for n in ast.walk(aliases[0]) if isinstance(n, ast.Name) and n.id == "ListenKeyExpired"]
    assert len(references) == 1 and isinstance(references[0].ctx, ast.Load)
    notification = classes["ListenKeyExpired"]
    assert {id(n) for n in _e1_expiry_identifier_nodes(module)} == {id(notification), id(references[0])}, "only declaration and union identifier roles"
    kind = next(n for n in notification.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == "kind")
    assert isinstance(kind.annotation, ast.Subscript) and isinstance(kind.annotation.slice, ast.Constant)
    expected_raw = sorted([
        (exported[0].lineno, "literal 'ListenKeyExpired'"),
        (notification.lineno, "identifier ListenKeyExpired"),
        (kind.annotation.slice.lineno, "literal 'listenKeyExpired'"),
        (references[0].lineno, "identifier ListenKeyExpired"),
    ])
    actual = scan_scope_law(module, "src/trader_domain/user_events.py")
    assert sorted((f.line, f.detail) for f in actual if f.rule == "SCOPE-STREAM") == expected_raw, "four actual private-word findings at exact type roles only"


@pytest.mark.parametrize("formatting", ["original", "unparsed"])
def test_e1_expiry_stream_grants_cover_only_the_actual_frozen_type_context(formatting: str) -> None:
    source = _e1_expiry_source()
    if formatting == "unparsed":
        source = ast.unparse(ast.parse(source)) + "\n"
    _assert_e1_expiry_notification_context(source)


def _e1_expiry_fault(source: str, fault: str) -> str:
    before, body = source.split("class ListenKeyExpired(_EventRecord):", 1)
    declaration, after = body.split("class StreamStateCause", 1)
    local = {
        "kind-default": ('kind: Literal["listenKeyExpired"]', 'kind: Literal["listenKeyExpired"] = "listenKeyExpired"'),
        "stamp-default": ("stamp: EventStamp", "stamp: EventStamp = Field(default=None)"),
        "stamp-optional": ("stamp: EventStamp", "stamp: EventStamp | None"),
        "extra-credential-field": ("stamp: EventStamp", "stamp: EventStamp\n    listen_key: str"),
        "method": ("stamp: EventStamp", "stamp: EventStamp\n    def send(self): return post_private()"),
    }
    if fault in local:
        old, new = local[fault]
        assert old in declaration
        return before + "class ListenKeyExpired(_EventRecord):" + declaration.replace(old, new, 1) + "class StreamStateCause" + after
    replacements = {
        "other-base": ("class ListenKeyExpired(_EventRecord):", "class ListenKeyExpired(BaseModel):"),
        "mutable-base": ('extra="forbid", frozen=True', 'extra="forbid", frozen=False'),
        "stamp-time-default": ("received_mono_ns: NonNegativeInt", "received_mono_ns: NonNegativeInt = 0"),
        "union-any": ("    | ListenKeyExpired\n", "    | object\n"),
        "union-discriminator": ('Field(discriminator="kind")', 'Field(discriminator="stamp")'),
        "foreign-field-binding": ("    Field,\n", "    Field as ForeignField,\n"),
        "decorator": ("class ListenKeyExpired(_EventRecord):", "@decorate_expiry\nclass ListenKeyExpired(_EventRecord):"),
    }
    if fault in replacements:
        old, new = replacements[fault]
        assert old in source
        return source.replace(old, new, 1)
    additions = {
        "payload": '\nframe = {"event": "listenKeyExpired"}\n',
        "folded-payload": '\nframe = {"event": "listen" + "KeyExpired"}\n',
        "fstring-payload": '\nframe = f"listenKeyExpired{suffix}"\n',
        "call-literal": '\nhandle_event("listenKeyExpired")\n',
        "constructor": '\nnotification = ListenKeyExpired()\n',
        "duplicate-class": '\nclass ListenKeyExpired(_EventRecord): pass\n',
        "identifier-import": '\nfrom somewhere import ListenKeyExpired\n',
        "identifier-store": '\nListenKeyExpired = OtherType\n',
        "literal-rebind": '\nLiteral = OtherType\n',
        "base-rebind": '\nBaseModel = OtherType\n',
        "field-rebind": '\nField = OtherType\n',
        "parameter-shadow": '\ndef change(Literal): return Literal\n',
    }
    assert fault in additions
    return source + additions[fault]


@pytest.mark.parametrize("fault", [
    "kind-default", "stamp-default", "stamp-optional", "extra-credential-field", "method",
    "other-base", "mutable-base", "stamp-time-default", "union-any", "union-discriminator",
    "foreign-field-binding", "decorator", "payload", "folded-payload", "fstring-payload",
    "call-literal", "constructor", "duplicate-class", "identifier-import", "identifier-store",
    "literal-rebind", "base-rebind", "field-rebind", "parameter-shadow",
])
def test_e1_expiry_name_grants_cannot_hide_payload_execution_or_type_shadowing(fault: str) -> None:
    source = _e1_expiry_source()
    changed = _e1_expiry_fault(source, fault)
    assert changed != source
    with pytest.raises(AssertionError):
        _assert_e1_expiry_notification_context(changed)


@pytest.mark.parametrize("extra", [
    'key = vault.fetch("listenKey")\n',
    'vault.store("listenKey", value)\n',
    'transport.request("POST", "/fapi/v1/listenKey")\n',
    'transport.request("PUT", "/fapi/v1/listenKey")\n',
])
def test_e1_expiry_type_rows_never_grant_real_listen_key_reads_writes_or_http(extra: str) -> None:
    source = _e1_expiry_source()
    changed = source + "\n" + extra
    findings = scan_scope_law(ast.parse(changed), "src/trader_domain/user_events.py")
    rows = tuple(g for g in PHASE_5_GRANTS if g.rule == "SCOPE-STREAM")
    assert [f for f in apply_grants(findings, rows) if f.rule == "SCOPE-STREAM"]
    with pytest.raises(AssertionError):
        _assert_e1_expiry_notification_context(changed)


def test_e1_expiry_stream_rows_cannot_be_copied_to_another_file() -> None:
    findings = scan_scope_law(ast.parse(_e1_expiry_source()), "src/trader_domain/copied_event.py")
    rows = tuple(g for g in PHASE_5_GRANTS if g.rule == "SCOPE-STREAM")
    stream = [f for f in findings if f.rule == "SCOPE-STREAM"]
    assert len(stream) == 4
    assert apply_grants(stream, rows) == stream
'''
ast.parse(s);(B/'source'/paths[1]).write_text(s,encoding='utf-8',newline='\n')
print(json.dumps({'candidate':str(B),'files':{p:hashlib.sha256((B/'source'/p).read_bytes()).hexdigest() for p in paths},'source_only':True},indent=2))
