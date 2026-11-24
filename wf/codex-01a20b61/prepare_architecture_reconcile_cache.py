"""Concrete source-only candidate for measured architecture failures. No product imports."""
from pathlib import Path
import ast, difflib, hashlib, json, subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
O=C/'.cache/integration/p6-architecture-reconcile-01a20b61/candidate-v1'
HEAD='4c2399027f0b965601146b8a547e6bbeddbb40fd'
assert not O.exists()
O.mkdir(parents=True)
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args):return subprocess.check_output(['git','-C',str(R),*args])
assert git('rev-parse','HEAD').decode().strip()==HEAD
files={}
def get(path):
    raw=git('show',HEAD+':'+path)
    files[path]={'before':raw,'after':raw}
    return raw.decode()
def put(path,text):
    ast.parse(text)
    files.setdefault(path,{'before':None})['after']=text.encode()
def replace_once(text,a,b):
    assert text.count(a)==1, a[:100]
    return text.replace(a,b,1)

# A source-fence tuple was deleted; signing imports/functions/class remain byte exact.
oldpin='c70bd544547acff0b2e8ede26a485d15da1b2b725cfcce601f72331b327df147'
newpin='3a1c2a121ea0f427fffd9f8f969cea44d3828b2222a0e48b094b227e110ff32f'
for path in ('tests/architecture/rules/exec_static.py','tests/architecture/test_exec_static.py'):
    s=get(path);put(path,replace_once(s,oldpin,newpin))

# _typeshed is a static-only stdlib stub vocabulary, not an uninstalled runtime dependency.
path='tests/architecture/rules/imports.py';s=get(path)
helper='''def _type_checking_stub_lines(tree: ast.Module) -> set[int]:
    """Only _typeshed imports under an unrebound typing.TYPE_CHECKING guard are static."""
    resolver = Resolver(tree)
    rebound = {
        node.id for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }
    rebound.update(node.arg for node in ast.walk(tree) if isinstance(node, ast.arg))
    rebound.update(
        node.name for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
    )
    result = set()
    for guard in ast.walk(tree):
        if not isinstance(guard, ast.If) or resolver.qualified(guard.test) != "typing.TYPE_CHECKING":
            continue
        root = guard.test
        while isinstance(root, ast.Attribute):
            root = root.value
        if not isinstance(root, ast.Name) or root.id in rebound:
            continue
        for statement in guard.body:
            for node in ast.walk(statement):
                if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "_typeshed":
                    result.add(node.lineno)
                elif isinstance(node, ast.Import) and all(alias.name == "_typeshed" for alias in node.names):
                    result.add(node.lineno)
    return result


'''
idx=s.index('def scan_process_boundary(');s=s[:idx]+helper+s[idx:]
s=replace_once(s,'    imports, unanalysable = collect_imports(tree)\n','    imports, unanalysable = collect_imports(tree)\n    static_stubs = _type_checking_stub_lines(tree)\n')
s=replace_once(s,'        providers = distributions.get(top)\n','        if top == "_typeshed" and ref.line in static_stubs:\n            continue\n        providers = distributions.get(top)\n')
put(path,s)

path='tests/unit/boundary/test_type_checking_stub_rule.py'
put(path,'''"""The static-only _typeshed exemption never installs runtime or project permissions."""

import ast

import pytest

from tests.architecture.rules.imports import scan_process_boundary


@pytest.mark.parametrize(
    ("source", "rules"),
    [
        ("from typing import TYPE_CHECKING\\nif TYPE_CHECKING:\\n    from _typeshed import SupportsGetItem\\n", set()),
        ("import typing as t\\nif t.TYPE_CHECKING:\\n    import _typeshed\\n", set()),
        ("from _typeshed import SupportsGetItem\\n", {"IMP-3"}),
        ("if True:\\n    import _typeshed\\n", {"IMP-3"}),
        ("from typing import TYPE_CHECKING\\nTYPE_CHECKING = True\\nif TYPE_CHECKING:\\n    import _typeshed\\n", {"IMP-3"}),
        ("from typing import TYPE_CHECKING\\nif TYPE_CHECKING:\\n    pass\\nelse:\\n    import _typeshed\\n", {"IMP-3"}),
        ("from typing import TYPE_CHECKING\\nif TYPE_CHECKING:\\n    import not_installed_runtime_library\\n", {"IMP-3"}),
        ("from typing import TYPE_CHECKING\\nif TYPE_CHECKING:\\n    import trader\\n", {"IMP-2"}),
    ],
)
def test_only_real_static_typeshed_is_outside_the_runtime_lock(source: str, rules: set[str]) -> None:
    findings = scan_process_boundary(ast.parse(source), "src/trader_domain/example.py", "trader_domain", frozenset(), {})
    assert {finding.rule for finding in findings} == rules
''')

# Explicit strict ASCII is a portable, narrower encoding contract, never locale decoding.
path='tests/architecture/rules/encoding.py';s=get(path)
s=replace_once(s,'ALLOWED_ENCODINGS = frozenset({"utf-8", "utf8", "utf-8-sig"})','ALLOWED_ENCODINGS = frozenset({"utf-8", "utf8", "utf-8-sig"})\nSTRICT_ASCII_ENCODINGS = frozenset({"ascii", "us-ascii"})')
s=replace_once(s,'    text_needs_t: bool = False\n','    text_needs_t: bool = False\n    errors_position: int | None = None\n')
for a,b in {
'OpenApi(mode_position=1, encoding_position=3)':'OpenApi(mode_position=1, encoding_position=3, errors_position=4)',
'OpenApi(mode_position=1, encoding_position=3, binary_default=True, text_needs_t=True)':'OpenApi(mode_position=1, encoding_position=3, binary_default=True, text_needs_t=True, errors_position=4)',
'OpenApi(mode_position=None, encoding_position=2)':'OpenApi(mode_position=None, encoding_position=2, errors_position=4)',
'OpenApi(mode_position=None, encoding_position=4)':'OpenApi(mode_position=None, encoding_position=4, errors_position=6)',
'"codecs.open": OpenApi(mode_position=1, encoding_position=2),':'"codecs.open": OpenApi(mode_position=1, encoding_position=2, errors_position=3),',
'"io.TextIOWrapper": OpenApi(mode_position=None, encoding_position=1),':'"io.TextIOWrapper": OpenApi(mode_position=None, encoding_position=1, errors_position=2),',
'"open": OpenApi(mode_position=0, encoding_position=2),':'"open": OpenApi(mode_position=0, encoding_position=2, errors_position=3),',
'"read_text": OpenApi(mode_position=None, encoding_position=0),':'"read_text": OpenApi(mode_position=None, encoding_position=0, errors_position=1),',
'"write_text": OpenApi(mode_position=None, encoding_position=1),':'"write_text": OpenApi(mode_position=None, encoding_position=1, errors_position=2),',
}.items():s=replace_once(s,a,b)
a='    if literal is not None and literal.lower() not in ALLOWED_ENCODINGS:\n        return [Violation(label, call.lineno, "ENC-3", f"{name}(): encoding {literal!r}")]\n'
b='''    if literal is not None and literal.lower() in STRICT_ASCII_ENCODINGS:
        errors = argument(call, api.errors_position, "errors")
        if errors is None or _is_none(errors) or _literal_string(errors) == "strict":
            return []
        return [Violation(label, call.lineno, "ENC-3", f"{name}(): ASCII requires strict errors")]
    if literal is not None and literal.lower() not in ALLOWED_ENCODINGS:
        return [Violation(label, call.lineno, "ENC-3", f"{name}(): encoding {literal!r}")]
'''
s=replace_once(s,a,b);s=s.replace('ENC-3  ``encoding`` is a literal other than UTF-8','ENC-3  ``encoding`` is a literal other than UTF-8 or explicit strict ASCII')
s=s.replace('does not name UTF-8.','does not name UTF-8 or strict ASCII.')
put(path,s)
path='tests/unit/boundary/test_encoding_rule.py';s=get(path)
s=replace_once(s,'CLEAN: list[tuple[str, str]] = [\n','CLEAN: list[tuple[str, str]] = [\n    ("explicit ASCII OS contract", PATH + "Path(\'/proc/self/status\').read_text(encoding=\'ascii\')\\n"),\n    ("strict ASCII protocol fixture", PATH + "Path(\'f\').write_text(\'123\', encoding=\'ascii\', errors=\'strict\')\\n"),\n    ("positional strict ASCII", PATH + "Path(\'f\').read_text(\'ascii\', \'strict\')\\n"),\n')
s=replace_once(s,'VIOLATING: list[tuple[str, str, str]] = [\n','VIOLATING: list[tuple[str, str, str]] = [\n    ("ASCII ignore", PATH + "Path(\'f\').read_text(encoding=\'ascii\', errors=\'ignore\')\\n", "ENC-3"),\n    ("ASCII replace positional", PATH + "Path(\'f\').write_text(\'x\', \'ascii\', \'replace\')\\n", "ENC-3"),\n')
put(path,s)

# The reviewed 1010 CA owner gets exactly its two existing crypto imports, no new network grant.
rows='''    Grant(
        "src/trader_safebox/attestd/root_publish.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " 4.4 PA-1; Source17 original1010 default Portal CA",
        "Verify and publish the original vault-owned public CA only; no private key export or new sender.",
    ),
    Grant(
        "src/trader_safebox/vault/tls_ca.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " 4.4 tls.portal_leaf; Source17 original1010 default Portal CA",
        "Original vault-only CA/key/certificate operations with Bound/FileVault/PA1; no Core credential or network permission.",
    ),
'''
pins='''    ("src/trader_safebox/attestd/root_publish.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/vault/tls_ca.py", "SCOPE-CRED", "imports cryptography"),
'''
def append_to_tuple(s,node,extra):
    lines=s.splitlines(keepends=True);assert isinstance(node,ast.Tuple) and node.end_lineno
    assert lines[node.end_lineno-1].lstrip().startswith(')')
    lines.insert(node.end_lineno-1,extra);return ''.join(lines)
path='tests/architecture/rules/scope_sb.py';s=get(path)
for name,extra in [('SB_GRANTS',rows),('PINNED_SB_RESTRICTED',pins)]:
    t=ast.parse(s);n=next(n for n in t.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==name);s=append_to_tuple(s,n.value,extra)
put(path,s)

path='tests/architecture/test_tripwires.py';s=get(path);t=ast.parse(s)
fn=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='test_the_safe_box_adds_exactly_its_pinned_restricted_grants')
assertion=next(n for n in fn.body if isinstance(n,ast.Assert) and isinstance(n.test,ast.Compare) and isinstance(n.test.left,ast.Name) and n.test.left.id=='PINNED_SB_RESTRICTED')
s=append_to_tuple(s,assertion.test.comparators[0],pins)
t=ast.parse(s);fn=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='_assert_portal_listener_context');lines=s.splitlines(keepends=True)
replacement='''def _assert_portal_listener_context(source: str) -> None:
    tree = ast.parse(source)
    _portal_core_statements(tree.body, "_PORTAL_UID: Final = 1002")
    _portal_core_statements(tree.body, "_TLS_INPUT_FD: Final = 7")
    context_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and ast.unparse(node.func) == "ssl.SSLContext"
    ]
    assert len(context_calls) == 2
    assert all(ast.unparse(node) == "ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)" for node in context_calls)
    listener_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name) and node.func.value.id == "uvicorn"
    ]
    assert len(listener_calls) == 2
    tls = _portal_core_function(tree, "_tls_context")
    inherited = _portal_core_function(tree, "_inherited_tls_context")
    for factory in (tls, inherited):
        _portal_core_calls(factory, "ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)")
        _portal_core_calls(factory, "context.load_cert_chain") if False else None
        _portal_core_statements(list(ast.walk(factory)), "context.minimum_version = ssl.TLSVersion.TLSv1_2")
        _portal_core_statements(list(ast.walk(factory)), "context.options |= ssl.OP_NO_COMPRESSION")
    _portal_core_calls(tls, "_protected_file(directory / 'cert.pem', private=True)")
    _portal_core_calls(tls, "_protected_file(directory / 'key.pem', private=True)")
    scope = next(node for node in tls.body if isinstance(node, ast.With))
    _portal_core_calls(scope, "context.load_cert_chain(f'/proc/self/fd/{certificate}', f'/proc/self/fd/{key}')")
    _portal_core_calls(inherited, "os.fstat(_TLS_INPUT_FD)", 2)
    _portal_core_calls(inherited, "fcntl.fcntl(_TLS_INPUT_FD, fcntl.F_GETFL)")
    _portal_core_calls(inherited, "fcntl.fcntl(_TLS_INPUT_FD, fcntl.F_GET_SEALS)")
    _portal_core_calls(inherited, "os.memfd_create('portal-leaf-tls', os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)")
    _portal_core_calls(inherited, "context.load_cert_chain(f'/proc/self/fd/{staging}')")
    _portal_core_calls(inherited, "os.close(descriptor)")
    build = _portal_core_function(tree, "build_server")
    _portal_core_statements(build.body, "context = _tls_context(settings.tls_directory) if tls_context is None else tls_context")
    configs = _portal_core_calls(
        build,
        "uvicorn.Config(application, host=settings.host, port=settings.port, loop='asyncio', "
        "http='h11', ws='none', lifespan='on', interface='asgi3', workers=1, "
        "proxy_headers=False, forwarded_allow_ips='', access_log=False, log_config=None, "
        "log_level='critical', server_header=False, date_header=False, limit_concurrency=16, "
        "timeout_keep_alive=5, timeout_graceful_shutdown=20, "
        "h11_max_incomplete_event_size=8192, ssl_context_factory=selected_context)",
    )
    assert len(configs) == 1
    selected = next(node for node in build.body if isinstance(node, ast.FunctionDef) and node.name == "selected_context")
    _portal_core_statements(selected.body, "return context")
    _portal_core_calls(build, "config.load()")
    _portal_core_calls(build, "uvicorn.Server(config)")
    main = _portal_core_function(tree, "main")
    role = _portal_core_calls(
        main, "_require(condition=sys.platform == 'linux' and os.getresuid() == (_PORTAL_UID,) * 3 and os.getresgid() == (_PORTAL_UID,) * 3)"
    )[0]
    settings = _portal_core_calls(main, "read_settings(options.bootstrap)")[0]
    context = _portal_core_calls(main, "_inherited_tls_context()")[0]
    app = _portal_core_calls(main, "create_app(settings.core_path, settings.request_policy())")[0]
    run = _portal_core_calls(main, "build_server(settings, application, tls_context=context).run()")[0]
    assert role.lineno < settings.lineno < context.lineno < app.lineno < run.lineno
    imports = [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module == "starlette.types"]
    assert len(imports) == 1
    assert [alias.name for alias in imports[0].names] == ["ASGIApp"]
    annotations = next(node for node in tree.body if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING")
    assert imports[0] in annotations.body
'''
replacement=replacement.replace('        _portal_core_calls(factory, "context.load_cert_chain") if False else None\n','')
lines[fn.lineno-1:fn.end_lineno]=[replacement];s=''.join(lines);put(path,s)

# Retire exactly two canceled own-Code receiver/method substitutions, not actual held-slot controls.
path='tests/unit/service/test_binance_capabilities.py';s=get(path)
s=replace_once(s,'"replacement", ["approval-copy", "result-after-await", "risk-owner", "risk-method"]','"replacement", ["approval-copy", "result-after-await"]')
block='''                elif replacement == "risk-owner":
                    intake._risk_gate = RiskEngine(
                        source._bundle.repository,
                        HandoffSource(current.world, source._bundle.repository),
                        release_sha256=RELEASE,
                    )
                elif replacement == "risk-method":
                    monkeypatch.setattr(plans._risk, "evaluate", plans._risk.recheck)
'''
s=replace_once(s,block,'');put(path,s)

patch=[];manifest={}
for path,row in sorted(files.items()):
    out=O/'source'/path;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(row['after'])
    old=row['before'];new=row['after'];patch.append(''.join(difflib.unified_diff((old or b'').decode().splitlines(True),new.decode().splitlines(True),fromfile='a/'+path if old else '/dev/null',tofile='b/'+path)))
    manifest[path]={'before_sha256':sha(old) if old is not None else None,'after_sha256':sha(new),'bytes':len(new)}
(O/'CANDIDATE.patch').write_bytes(''.join(patch).encode())
record={'status':'CACHE_CONCRETE_CANDIDATE_AST_ONLY_RUNTIME_UNRUN_NOT_ADOPTED','source_head':HEAD,'files':manifest,'protected_product_source_changed':False,'tracked_files_written':False,'windows_product_imports_or_tests':False,'unresolved':['ActualP5 import cycles/config-risk-store; no contract waiver','ProtectedP5 HYG registries/import registration require producer ownership repair; no blanket grant'],'remaining':['Ruff/format/strictMypy candidate only','SAME integrated guard review after owner adoption','Official affected Linux positive/negative controls; Root current fullB terminal first']}
(O/'MANIFEST.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'status':record['status'],'files':len(files),'patch_sha256':sha((O/'CANDIDATE.patch').read_bytes())}))
