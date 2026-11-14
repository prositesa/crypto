from pathlib import Path
import ast,difflib,hashlib,json,datetime,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-portal-arabic-assets'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'arabic-http-actual16-architecture1-author-v1';assert not E.exists()
sha=lambda b:hashlib.sha256(b).hexdigest()
assert not subprocess.check_output(['git','-C',str(W),'status','--porcelain=v1']).strip()
claim=json.loads((H/'arabic-http-actual16-architecture1-claim-v1/CLAIM.json').read_text(encoding='utf-8'))
for n,d in claim['before'].items():assert sha((W/n).read_bytes())==d,n
path=W/'tests/architecture/test_tripwires.py';old=path.read_bytes();text=old.decode('utf-8')
helper='''def _portal_static_decorated_function(owner: ast.ClassDef, name: str) -> ast.FunctionDef:
    """Only the two original decorated static-portal contexts; plain selectors stay strict."""
    decorators = {("_Input", "of"): "classmethod", ("PortalSecurity", "static"): "contextmanager"}
    context = owner.name, name
    assert context in decorators
    rows = [node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(rows) == 1
    assert [ast.dump(node) for node in rows[0].decorator_list] == [
        ast.dump(ast.Name(decorators[context], ast.Load()))
    ]
    return rows[0]


def _portal_static_source_grants(relative: str) -> tuple[Grant, ...]:
    """Select existing identity-owned subject rows; this defines no new permission."""
    assert relative in {"src/trader_dash/app.py", "src/trader_dash/security.py"}
    original = (
        PORTAL_APP_GRANTS + PORTAL_DISABLE_GRANTS
        if relative == "src/trader_dash/app.py"
        else PORTAL_HTTP_GRANTS
    )
    rows = tuple(grant for grant in original if grant.path == relative)
    assert len(rows) == (3 if relative == "src/trader_dash/app.py" else 1)
    return rows


'''
anchor='def _portal_static_routes(app_tree: ast.Module, asset_tree: ast.Module) -> None:\n'
assert text.count(anchor)==1;text=text.replace(anchor,helper+anchor,1)
pairs=[
('_assert_portal_static_app','_portal_core_function(_portal_core_class(tree, "_Input"), "of")','_portal_static_decorated_function(_portal_core_class(tree, "_Input"), "of")'),
('test_static_http_refuses_same_raw_context_mutants','_portal_core_function(_portal_core_class(tree, "_Input"), "of")','_portal_static_decorated_function(_portal_core_class(tree, "_Input"), "of")'),
('test_static_resumed_security_refuses_same_raw_delegate_mutants','_portal_core_function(owner, "static")','_portal_static_decorated_function(owner, "static")')]
for name,before,after in pairs:
 tree=ast.parse(text);nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name];assert len(nodes)==1
 node=nodes[0];assert node.end_lineno is not None;lines=text.splitlines(keepends=True);span=''.join(lines[node.lineno-1:node.end_lineno]);assert span.count(before)==1
 text=''.join(lines[:node.lineno-1])+span.replace(before,after,1)+''.join(lines[node.end_lineno:])
changes={
 'test_static_http_refuses_same_raw_context_mutants':'_portal_static_source_grants("src/trader_dash/app.py")',
 'test_static_failure_producers_refuse_same_raw_native_and_fallback_mutants':'_portal_static_source_grants("src/" + relative)',
 'test_static_capture_cycle_refuses_same_raw_order_and_importer_mutants':'_portal_static_source_grants(relative)',
 'test_http_operation_graph_refuses_same_raw_forward_capture_mutants':'_portal_static_source_grants("src/trader_dash/app.py")',
}
for name,argument in changes.items():
 tree=ast.parse(text);nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name];assert len(nodes)==1
 node=nodes[0];assert node.end_lineno is not None;lines=text.splitlines(keepends=True);span=''.join(lines[node.lineno-1:node.end_lineno]);before='apply_grants(findings, PORTAL_HTTP_GRANTS)';assert span.count(before)==1;newspan=span.replace(before,'apply_grants(findings, '+argument+')',1);text=''.join(lines[:node.lineno-1])+newspan+''.join(lines[node.end_lineno:])
new_tests='''

@pytest.mark.parametrize(
    ("module", "owner_name", "member"),
    [("app", "_Input", "of"), ("security", "PortalSecurity", "static")],
)
@pytest.mark.parametrize("fault", ["missing", "wrong", "extra"])
def test_static_decorated_selectors_reject_same_source_decorator_drift(
    module: str, owner_name: str, member: str, fault: str
) -> None:
    relative = "src/trader_dash/" + module + ".py"
    source = (SRC_ROOT / "trader_dash" / (module + ".py")).read_text(encoding="utf-8")
    tree = ast.parse(source)
    owner = _portal_core_class(tree, owner_name)
    selected = _portal_static_decorated_function(owner, member)
    original = scan_scope_law(tree, relative)
    if fault == "missing":
        selected.decorator_list.clear()
    elif fault == "wrong":
        selected.decorator_list[:] = [ast.Name("staticmethod", ast.Load())]
    else:
        selected.decorator_list.append(ast.Name("extra_guard_DATA", ast.Load()))
    changed = ast.unparse(ast.fix_missing_locations(tree))
    findings = scan_scope_law(ast.parse(changed), relative)
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    with pytest.raises(AssertionError):
        _portal_static_decorated_function(_portal_core_class(ast.parse(changed), owner_name), member)


@pytest.mark.parametrize("relative", ["src/trader_dash/app.py", "src/trader_dash/security.py"])
def test_static_source_rows_are_original_subject_grants_without_new_authority(relative: str) -> None:
    rows = _portal_static_source_grants(relative)
    original = PORTAL_APP_GRANTS + PORTAL_DISABLE_GRANTS + PORTAL_HTTP_GRANTS
    assert all(any(row is old for old in original) and row.path == relative for row in rows)
    assert [(row.rule, row.detail) for row in rows] == (
        [("SCOPE-NET", "imports fastapi"), ("SCOPE-NET", "imports starlette"),
         ("SCOPE-STREAM", "identifier POST")]
        if relative == "src/trader_dash/app.py"
        else [("SCOPE-STREAM", "identifier POST")]
    )
    with pytest.raises(AssertionError):
        _portal_static_source_grants("src/trader_dash/foreign.py")
'''
text+=new_tests
tree0=ast.parse(old.decode('utf-8'));tree1=ast.parse(text)
def decls(t):return {n.name:ast.dump(n,include_attributes=False) for n in t.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
d0,d1=decls(tree0),decls(tree1);changed={n for n in d0 if d0[n]!=d1[n]};expected={'_assert_portal_static_app','test_static_resumed_security_refuses_same_raw_delegate_mutants',*changes};assert changed==expected,changed
added=set(d1)-set(d0);assert added=={'_portal_static_decorated_function','_portal_static_source_grants','test_static_decorated_selectors_reject_same_source_decorator_drift','test_static_source_rows_are_original_subject_grants_without_new_authority'}
assert d0['_portal_core_function']==d1['_portal_core_function']
for node in ast.walk(tree1):
 if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
  try:v=ast.literal_eval(node.args[0])
  except (ValueError,TypeError):continue
  v=v.split(',') if isinstance(v,str) else v;assert 'request' not in [x.strip() for x in v]
E.mkdir();(E/'BEFORE_ARCH.py').write_bytes(old);new=text.encode('utf-8');(E/'SOURCE1.patch').write_bytes(''.join(difflib.unified_diff(old.decode('utf-8').splitlines(keepends=True),text.splitlines(keepends=True),fromfile='a/tests/architecture/test_tripwires.py',tofile='b/tests/architecture/test_tripwires.py')).encode('utf-8'))
assert path.read_bytes()==old;path.write_bytes(new)
lesson='''

2026-11-14 static-portal architecture fixtures: A generic plain-function selector remains strict.
Select the original _Input.of classmethod and PortalSecurity.static contextmanager only through
their two finite exact decorator contexts. Match raw app findings against the existing APP and
DISABLE rows, and security findings against its existing HTTP policy row; a similarly named
grant table is not interchangeable. Check the actual original scanner/table path before claiming
same-RAW causal proof. Correct the fixture without adding permissions or changing product bodies.
'''
ledger='''

### 2026-11-14 Root: static architecture callers selected the wrong decorator and grant table

Original HTTP remaining108 on54165 was RED92PASS16FAIL/CLEAN7b789805. All16 failures were in
architecture controls: seven selected a genuine classmethod with a plain-function helper, one
did the same for a contextmanager, and eight used the browser-policy table for app imports/POST
instead of the existing APP+DISABLE rows. The narrow repair keeps the generic selector, scanner,
all original grants, all product bodies and actual HTTP test payloads unchanged. It selects only
the two exact decorated contexts and existing identity-owned rows for the measured subject, with
causal decorator drift and no-new-authority controls. Original failure receipts and passing92
remain source-specific. Static/runtime acceptance of this correction is pending at source edit;
evidence is under portal-http-runtime-next-v1/arabic-http-actual16-architecture1-author-v1.
'''
for rel,addition in [('AGENTS.md',lesson),('docs/spec/mistakes-ledger.md',ledger)]:
 p=W/rel;raw=p.read_bytes();assert sha(raw)==claim['before'][rel];(E/('BEFORE_'+p.name)).write_bytes(raw);p.write_bytes(raw+addition.encode('utf-8'))
proof={'at':datetime.datetime.now(datetime.UTC).isoformat(),'status':'SOURCE_APPLIED_STATIC_RUNTIME_PENDING','before_ARCH_sha256':sha(old),'after_ARCH_sha256':sha(new),'changed_existing_declarations':sorted(changed),'added_declarations':sorted(added),'all_other_old_declarations_AST_exact':True,'generic_plain_function_selector_byte_AST_held':True,'all_original_product_and_grants_untouched':True,'new_causal_cases':8,'docs2_append_only':True,'source_patch_sha256':sha((E/'SOURCE1.patch').read_bytes()),'runtime':'UNRUN_ON_THIS_CORRECTION','original_remaining108':'RED92P16F_7b78_PRESERVED'}
(E/'SOURCE_APPLIED.json').write_bytes((json.dumps(proof,indent=2)+'\n').encode('utf-8'));print('SOURCE_APPLIED',sha(new),'PROOF',sha((E/'SOURCE_APPLIED.json').read_bytes()),flush=True)
