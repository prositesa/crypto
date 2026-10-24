from pathlib import Path
import hashlib
import json

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024'
tree=root/'.claude/worktrees/codex-p5-e1-vocabulary'
out=base/'phase5-continuation/E1-scope-implementation'
proposal=base/'phase5-continuation/E1-scope-proposal/proposal.json'
assert hashlib.sha256(proposal.read_bytes()).hexdigest()=='a3f8a2032d124241ab55fc183e0ed89a681d18ebbdf8da5cdbce336d32368d14'
data=json.loads(proposal.read_text(encoding='utf-8'))
owned=['tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py']
assert not out.exists();out.mkdir()
raw={name:(tree/name).read_bytes() for name in owned}
for name in owned:
    assert hashlib.sha256(raw[name]).hexdigest()==data['source_pins'][name],name
    (out/(Path(name).name+'.before')).write_bytes(raw[name])
scope=raw[owned[0]].decode('utf-8'); trip=raw[owned[1]].decode('utf-8')
rows='PHASE_5_GRANTS: tuple[Grant, ...] = (\n'
for item in data['exact_five_grants']:
    rows+='    Grant(\n'
    for key in ('path','rule','detail'):
        rows+='        '+json.dumps(item[key])+',\n'
    rows+='        _PHASE_5 + " C-19; E1; AMEND5",\n'
    rows+='        "Pure Protocol declaration; exact abstract token-first body is guarded by AST.",\n'
    rows+='    ),\n'
rows+=')'
assert scope.count('PHASE_5_GRANTS: tuple[Grant, ...] = ()')==1
scope=scope.replace('PHASE_5_GRANTS: tuple[Grant, ...] = ()',rows,1)
trip=trip.replace('from pathlib import Path','import ast\nfrom pathlib import Path\n\nimport pytest',1)
pin='PINNED_PHASE_5_RESTRICTED: tuple[tuple[str, str, str], ...] = (\n'
for row in data['exact_sorted_restricted_pin']:
    pin+='    ('+', '.join(json.dumps(x) for x in row)+'),\n'
pin+=')'
trip=trip.replace('PINNED_PHASE_5_RESTRICTED: tuple[tuple[str, str, str], ...] = ()',pin,1)
trip=trip.replace('# E0 opens no write name; later tasks pin their full path/detail pairs explicitly.','# E1 owns only five abstract declarations; no runtime write call is granted.',1)
trip=trip.replace('    } == set()\n\n\ndef _may_hold_code',
'''    } == {
        ("src/trader_domain/venue_ports.py", "defines amend_order"),
        ("src/trader_domain/venue_ports.py", "defines cancel_order"),
        ("src/trader_domain/venue_ports.py", "defines set_leverage"),
        ("src/trader_domain/venue_ports.py", "defines set_margin_type"),
        ("src/trader_domain/venue_ports.py", "defines submit_order"),
    }


def _may_hold_code''',1)
trip=trip.replace('def test_phase_5_opens_exactly_its_named_homes_without_a_grant()',
                  'def test_phase_5_opens_exactly_its_named_homes_and_only_owned_declarations()',1)
trip=trip.replace('    assert PHASE_5_GRANTS == ()',
'''    assert len(PHASE_5_GRANTS) == 5
    assert {grant.rule for grant in PHASE_5_GRANTS} == {"SCOPE-TRADE"}''',1)
trip=trip.replace('    assert PINNED_PHASE_5_RESTRICTED == ()',
'''    assert PINNED_PHASE_5_RESTRICTED == (
        ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines amend_order"),
        ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines cancel_order"),
        ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines set_leverage"),
        ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines set_margin_type"),
        ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines submit_order"),
    )''',1)
guard='''

def _assert_e1_declarative_write_ports(source: str) -> None:
    """A name-only scope grant cannot also shelter a concrete or duplicate implementation."""
    module = ast.parse(source)
    expected = ast.parse(
        """class VenueWrites(Protocol):
    @property
    def scope(self) -> VenueScope: ...
    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]: ...
    async def submit_algo(
        self, token: DispatchToken, request: AlgoRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]: ...
    async def cancel_order(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]: ...
    async def cancel_algo(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]: ...
    async def amend_order(
        self, token: DispatchToken, request: AmendRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]: ...
    async def set_leverage(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]: ...
    async def set_margin_type(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]: ...
"""
    ).body[0]
    classes = [node for node in ast.walk(module) if isinstance(node, ast.ClassDef)
               and node.name == "VenueWrites"]
    assert len(classes) == 1 and classes[0] in module.body, "one top-level VenueWrites"
    actual = classes[0]
    if ast.get_docstring(actual) is not None:
        actual.body = actual.body[1:]
    assert ast.dump(actual) == ast.dump(expected), "exact abstract token-first write ports"
    verbs = {"submit_order", "submit_algo", "cancel_order", "cancel_algo", "amend_order",
             "set_leverage", "set_margin_type"}
    for verb in verbs:
        definitions = [node for node in ast.walk(module)
                       if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                       and node.name == verb]
        assert len(definitions) == 1 and definitions[0] in actual.body, "unique write definition"
    owners = {"Protocol": "typing", "InstrumentKey": "trader_domain.venues"}
    owners.update({name: "trader_domain.venue_models" for name in (
        "OrderRequest", "AlgoRequest", "CancelRequest", "AmendRequest", "SettingRequest",
        "VenueScope", "VenueResult", "VenueOrder", "VenueAlgo", "VenueConfig",
    )})
    for name, owner in owners.items():
        bindings = [(node, alias) for node in ast.walk(module)
                    if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names
                    if (alias.asname or alias.name.split(".", 1)[0]) == name]
        assert len(bindings) == 1, "one canonical port type binding"
        node, alias = bindings[0]
        assert isinstance(node, ast.ImportFrom) and node in module.body
        assert node.level == 0 and node.module == owner and alias.name == name
        assert alias.asname is None
    protected = set(owners) | {"DispatchToken", "VenueWrites"}
    assert not any(isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
                   and node.id in protected for node in ast.walk(module)), "no type rebinding"
    for name in protected:
        definitions = [node for node in ast.walk(module)
                       if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                       and node.name == name]
        allowed = 1 if name in {"DispatchToken", "VenueWrites"} else 0
        assert len(definitions) == allowed, "canonical declaration binding"
        if allowed:
            assert definitions[0] in module.body


def test_e1_write_name_grants_cover_only_exact_abstract_token_first_ports() -> None:
    source = (PROJECT_ROOT / "src/trader_domain/venue_ports.py").read_text(encoding="utf-8")
    _assert_e1_declarative_write_ports(source)


@pytest.mark.parametrize("fault", ["concrete", "duplicate", "token_order", "algo_body", "rebind"])
def test_e1_declaration_grants_cannot_hide_implementation_or_type_rebinding(fault: str) -> None:
    source = (PROJECT_ROOT / "src/trader_domain/venue_ports.py").read_text(encoding="utf-8")
    if fault == "concrete":
        changed = source.replace(
            ") -> VenueResult[VenueOrder]: ...",
            ") -> VenueResult[VenueOrder]:\\n        return send_order()",
            1,
        )
    elif fault == "duplicate":
        changed = source + "\\nasync def submit_order(): return send_order()\\n"
    elif fault == "token_order":
        changed = source.replace(
            "self, token: DispatchToken, request: OrderRequest",
            "self, request: OrderRequest, token: DispatchToken",
            1,
        )
    elif fault == "algo_body":
        changed = source.replace(
            ") -> VenueResult[VenueAlgo]: ...",
            ") -> VenueResult[VenueAlgo]:\\n        return send_order()",
            1,
        )
    else:
        changed = source + "\\nProtocol = object\\n"
    assert changed != source
    with pytest.raises(AssertionError):
        _assert_e1_declarative_write_ports(changed)
'''
marker='\n\ndef test_phase_5_later_class_homes_are_closed()'
assert marker in trip
trip=trip.replace(marker,guard+marker,1)
for name,text in zip(owned,(scope,trip),strict=True):
    assert (tree/name).read_bytes()==raw[name]
    (tree/name).write_text(text,encoding='utf-8',newline='\n')
receipt={'claim':'7a1638c5bbe0f590f3348e2d8bf85790257641c4','release_sync':'93261 EXIT0 up13/down0/conflicts0 canonical4d297e99','owned_pins':{name:hashlib.sha256((tree/name).read_bytes()).hexdigest() for name in owned},'proposal_sha256':hashlib.sha256(proposal.read_bytes()).hexdigest(),'native_runs':0,'scope_scanner_and_Phase2_READ_identity_negative':'unchanged'}
(out/'source-written.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(receipt),flush=True)
