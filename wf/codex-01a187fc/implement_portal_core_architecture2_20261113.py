"""Root-delegated two-file append; preserve raw originals and exact inverse edits."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-runtime-next-v1/root-architecture-client-v1'
C = E / 'claim-v1/CLAIM.json'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
claim = json.loads(C.read_bytes())
assert claim['effective_answers_qualification'] == 'd4cce6873a5d7d48bf9426a8288527439171bf2c05506e31aaab05aeb2fc02fb'
assert sha((B / 'answers-reconciliation-v2/QUALIFICATION.json').read_bytes()) == claim['effective_answers_qualification']
assert sha((W / 'docs/spec/readme-answers.md').read_bytes()) == '2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip() == '323fb51810d9975d307c29212ac8a5dfd620654d'
client = W / 'src/trader_dash/core.py'
assert sha(client.read_bytes()) == claim['client'] == 'ccc57bab969b22af7726f2b7bc728e9f4e1ed018cb3d78d61047601756ede0ec'
before = {name: (W / name).read_bytes() for name in claim['paths']}
assert {name: sha(raw) for name, raw in before.items()} == claim['before']
saved = E / 'before-v1'
assert not saved.exists()
saved.mkdir()
for name, raw in before.items():
    dest = saved / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)

grants = r'''


# L12/B11: one native read of the closed private Core display family.
# Identity/count, endpoint, peer-before-bytes, frame/EOF and cleanup guards are
# mandatory in test_tripwires; the socket import grants no second transport.
PORTAL_CORE_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader_dash/core.py",
        "SCOPE-NET",
        "imports socket",
        EARLY_PORTAL_PLANS[0] + " L12; " + EARLY_PORTAL_PLANS[1] + " B11",
        "Only SO_PEERCRED for actual Core UID1001 from actual portal UID1002; protected "
        "selected core.sock and native descriptor identity precede private request bytes.",
    ),
    Grant(
        "src/trader_dash/core.py",
        "SCOPE-NET",
        "calls open_unix_connection",
        EARLY_PORTAL_PLANS[0] + " L12; " + EARLY_PORTAL_PLANS[1] + " B11",
        "One selected protected native Core Unix endpoint; exact private-portal/v1 read, "
        "bounded existing framing, correlation, EOF, peer rechecks and owned cleanup.",
    ),
)
'''

controls = r'''


def _portal_core_class(tree: ast.Module, name: str) -> ast.ClassDef:
    rows = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name]
    assert len(rows) == 1
    assert not rows[0].bases and not rows[0].keywords and not rows[0].type_params
    return rows[0]


def _portal_core_function(
    owner: ast.Module | ast.ClassDef, name: str
) -> ast.FunctionDef | ast.AsyncFunctionDef:
    rows = [
        node
        for node in owner.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
    ]
    assert len(rows) == 1 and not rows[0].decorator_list and not rows[0].type_params
    return rows[0]


def _portal_core_statements(
    body: list[ast.stmt], source: str, count: int = 1
) -> list[ast.stmt]:
    expected = ast.parse(source).body
    assert len(expected) == 1
    rows = [node for node in body if ast.dump(node) == ast.dump(expected[0])]
    assert len(rows) == count
    return rows


def _portal_core_calls(node: ast.AST, source: str, count: int = 1) -> list[ast.Call]:
    expected = ast.parse(source, mode="eval").body
    assert isinstance(expected, ast.Call)
    rows = [
        call
        for call in ast.walk(node)
        if isinstance(call, ast.Call) and ast.dump(call) == ast.dump(expected)
    ]
    assert len(rows) == count
    return rows


def _assert_portal_core_bindings(tree: ast.Module) -> None:
    bindings = [
        (0, "", alias.name, alias.asname)
        if isinstance(node, ast.Import)
        else (node.level, node.module, alias.name, alias.asname)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    ]
    expected = {
        (0, "__future__", "annotations", None),
        *((0, "", name, None) for name in ("asyncio", "os", "socket", "stat", "struct")),
        (0, "dataclasses", "dataclass", None),
        (0, "dataclasses", "field", None),
        (0, "pathlib", "Path", None),
        (0, "typing", "Final", None),
        (0, "trader_domain", "brain_adminwire", "aw"),
        (0, "trader_domain.brain_portal_view", "BrainPortalView", None),
        (0, "trader_domain.brain_portal_view", "PortalRead", None),
        (0, "trader_domain.health_wire", "FRAME_HEADER_BYTES", None),
        (0, "trader_domain.health_wire", "WireError", None),
        (0, "trader_domain.health_wire", "frame_length", None),
    }
    assert len(bindings) == len(expected) and set(bindings) == expected
    protected = {alias or name for _, _, name, alias in expected}
    assert not any(
        isinstance(node, ast.Name)
        and isinstance(node.ctx, (ast.Store, ast.Del))
        and node.id in protected
        or isinstance(node, ast.arg)
        and node.arg in protected
        or isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and node.name in protected
        for node in ast.walk(tree)
    )
    socket_names = [node for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id == "socket"]
    socket_attrs = [
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "socket"
    ]
    assert len(socket_names) == len(socket_attrs) == 2
    assert sorted(socket_attrs) == ["SOL_SOCKET", "SO_PEERCRED"]


def _assert_portal_core_roles(tree: ast.Module) -> None:
    values = {
        node.target.id: node.value
        for node in tree.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }
    for name, expected in {"_CORE_UID": 1001, "_PORTAL_UID": 1002, "_SOCKET_MODE": 0o660, "_VERSION": 2}.items():
        assert values[name] is not None and ast.literal_eval(values[name]) == expected
    flags = ast.parse("os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC", mode="eval")
    directory_flags = values["_DIRECTORY"]
    assert directory_flags is not None and ast.dump(directory_flags) == ast.dump(flags.body)
    _portal_core_calls(tree, 'struct.Struct("3i")')
    require = _portal_core_function(tree, "_require")
    _portal_core_statements(require.body, "if not condition:\n    raise PortalCoreRefusedError")
    identity = _portal_core_function(tree, "_identity")
    _portal_core_statements(identity.body, "return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid")
    directory = _portal_core_function(tree, "_directory")
    _portal_core_statements(directory.body, "_require(condition=stat.S_ISDIR(info.st_mode) and info.st_uid in (0, _CORE_UID) and stat.S_IMODE(info.st_mode) & 0o022 == 0)")


def _assert_portal_core_endpoint(tree: ast.Module) -> None:
    endpoint = _portal_core_class(tree, "_Endpoint")
    assert len(endpoint.decorator_list) == 1 and ast.dump(endpoint.decorator_list[0]) == ast.dump(ast.Name(id="dataclass", ctx=ast.Load()))
    opened = _portal_core_function(endpoint, "open")
    _portal_core_statements(opened.body, '_require(condition=not self.directories and self.path.is_absolute() and self.path.name == "core.sock" and ".." not in self.path.parts)')
    _portal_core_statements(opened.body, "info = os.stat(self.path.name, dir_fd=descriptor, follow_symlinks=False)")
    _portal_core_statements(opened.body, "_require(condition=stat.S_ISSOCK(info.st_mode) and info.st_uid == _CORE_UID and stat.S_IMODE(info.st_mode) == _SOCKET_MODE and info.st_nlink == 1)")
    _portal_core_statements(opened.body, "self.socket_identity = _identity(info)")
    _portal_core_statements(opened.body, "self.check()")
    directory = _portal_core_function(endpoint, "_open_directory")
    _portal_core_statements(directory.body, "descriptor = os.open(name, _DIRECTORY, dir_fd=parent)")
    _portal_core_calls(directory, "os.fstat(descriptor)")
    _portal_core_statements(directory.body, "self.directories.append((descriptor, _identity(info)))")
    _portal_core_statements(directory.body, "_directory(info)")
    check = _portal_core_function(endpoint, "check")
    _portal_core_statements(check.body, "_require(condition=os.geteuid() == _PORTAL_UID and bool(self.directories))")
    loops = [node for node in check.body if isinstance(node, ast.For)]
    assert len(loops) == 1
    _portal_core_calls(loops[0], "enumerate(self.directories)")
    _portal_core_statements(loops[0].body, "info = os.fstat(descriptor)")
    _portal_core_statements(loops[0].body, "_directory(info)")
    _portal_core_statements(loops[0].body, "_require(condition=_identity(info) == original)")
    _portal_core_calls(loops[0], 'Path("/").stat(follow_symlinks=False)')
    _portal_core_calls(loops[0], "os.stat(self.path.parts[index], dir_fd=self.directories[index - 1][0], follow_symlinks=False)")
    _portal_core_statements(loops[0].body, "_require(condition=_identity(path_info) == original)")
    _portal_core_statements(check.body, "info = os.stat(self.path.name, dir_fd=self.directories[-1][0], follow_symlinks=False)")
    _portal_core_statements(check.body, "_require(condition=self.socket_identity is not None and _identity(info) == self.socket_identity and stat.S_ISSOCK(info.st_mode) and info.st_nlink == 1)")


def _assert_portal_core_peer(tree: ast.Module) -> None:
    peer = _portal_core_function(tree, "_peer")
    _portal_core_statements(peer.body, "endpoint.check()")
    _portal_core_statements(peer.body, 'native = writer.get_extra_info("socket")')
    _portal_core_statements(peer.body, "_require(condition=native is not None)")
    _portal_core_statements(peer.body, "pid, uid, gid = _PEER.unpack(native.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size))")
    _portal_core_statements(peer.body, "info = os.fstat(native.fileno())")
    _portal_core_statements(peer.body, "_require(condition=pid > 0 and uid == _CORE_UID and gid >= 0 and stat.S_ISSOCK(info.st_mode) and native.getpeername() == str(endpoint.path))")
    _portal_core_statements(peer.body, "return native, native.fileno(), _identity(info), pid, uid, gid")


def _assert_portal_core_request(client: ast.ClassDef) -> ast.AsyncFunctionDef:
    assert not client.decorator_list
    constructor = _portal_core_function(client, "__init__")
    _portal_core_statements(constructor.body, "_require(condition=isinstance(raw_path, Path))")
    _portal_core_statements(constructor.body, '_require(condition=raw_path.is_absolute() and raw_path.name == "core.sock")')
    _portal_core_statements(constructor.body, "self._path = raw_path")
    read = _portal_core_function(client, "read")
    assert isinstance(read, ast.AsyncFunctionDef)
    _portal_core_statements(read.body, "_require(condition=not self._closed and not self._busy and self._cleanup is None and os.geteuid() == _PORTAL_UID and type(query) is PortalRead)")
    _portal_core_calls(read, "PortalRead.model_validate({name: getattr(query, name) for name in PortalRead.model_fields}, strict=True)")
    _portal_core_calls(read, 'aw.AdminPortalReadV2(v=2, request_id=os.urandom(16).hex(), verb="brain.status", projection="private-portal/v1", query=native_query)')
    _portal_core_statements(read.body, "frame = aw.encode_request(message)")
    _portal_core_statements(read.body, "endpoint = _Endpoint(self._path)")
    return read


def _assert_portal_core_exchange(tree: ast.Module, read: ast.AsyncFunctionDef) -> None:
    connections = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr == "open_unix_connection"
    ]
    assert len(connections) == 1
    assert connections == _portal_core_calls(read, "asyncio.open_unix_connection(self._path)")
    deadline = _portal_core_calls(read, "asyncio.timeout(_TIMEOUT_S)")[0]
    protected = [
        node for node in ast.walk(read) if isinstance(node, ast.AsyncWith)
        and len(node.items) == 1 and node.items[0].context_expr is deadline
    ]
    assert len(protected) == 1
    body = protected[0].body
    critical = (
        "endpoint.open()",
        "reader, writer = await asyncio.open_unix_connection(self._path)",
        "original = _peer(writer, endpoint)",
        "writer.write(frame)",
        "await writer.drain()",
        "header = await reader.readexactly(FRAME_HEADER_BYTES)",
        "body = await reader.readexactly(frame_length(header))",
        "reply = aw.decode_reply(header + body)",
        "_require(condition=reply.request_id == message.request_id and reply.v == _VERSION)",
        "_require(condition=type(reply) is aw.AdminPortalStateV2)",
        "_require(condition=reply.query == native_query)",
        '_require(condition=await reader.read(1) == b"")',
        "result = reply.view",
    )
    positions = [_portal_core_statements(body, source)[0].lineno for source in critical]
    assert positions == sorted(positions)
    checks = _portal_core_statements(body, "_require(condition=_peer(writer, endpoint) == original)", 2)
    assert positions[4] < checks[0].lineno < positions[5]
    assert positions[-2] < checks[1].lineno < positions[-1]
    _portal_core_calls(read, "_peer(writer, endpoint)", 3)
    assert len([n for n in ast.walk(read) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "write"]) == 1


def _assert_portal_core_cleanup(tree: ast.Module, client: ast.ClassDef, read: ast.AsyncFunctionDef) -> None:
    exchange = _portal_core_function(tree, "_close_exchange")
    _portal_core_calls(exchange, "writer.close()")
    _portal_core_calls(exchange, "writer.wait_closed()")
    closing = [node for node in exchange.body if isinstance(node, ast.Try)]
    assert len(closing) == 1 and len(closing[0].handlers) == 1
    _portal_core_calls(closing[0].handlers[0], "endpoint.close()")
    _portal_core_statements(closing[0].orelse, "endpoint.close()")
    endpoint = _portal_core_class(tree, "_Endpoint")
    close = _portal_core_function(endpoint, "close")
    _portal_core_calls(close, "reversed(self.directories)")
    _portal_core_calls(close, "_require(condition=_identity(os.fstat(descriptor)) == original)")
    _portal_core_calls(close, "os.close(descriptor)")
    finish = _portal_core_function(client, "_finish")
    _portal_core_statements(finish.body, "task = asyncio.create_task(_close_exchange(writer, endpoint))")
    _portal_core_statements(finish.body, "self._cleanup = task")
    _portal_core_calls(finish, "asyncio.shield(task)", 2)
    final = [node for node in finish.body if isinstance(node, ast.Try)]
    assert len(final) == 1
    _portal_core_statements(final[0].finalbody, "if task.done() and not task.cancelled() and task.exception() is None:\n    self._cleanup = None")
    owned = [node for node in read.body if isinstance(node, ast.Try)]
    assert len(owned) == 1 and len(owned[0].handlers) == 1
    _portal_core_calls(owned[0].handlers[0], "self._finish(writer, endpoint)")
    _portal_core_statements(owned[0].orelse, "await self._finish(writer, endpoint)")
    _portal_core_statements(owned[0].orelse, "return result")


def _assert_portal_core_network_context(source: str) -> None:
    """A finite native read boundary, independent of whole-file bytes or formatting."""
    tree = ast.parse(source)
    _assert_portal_core_bindings(tree)
    _assert_portal_core_roles(tree)
    _assert_portal_core_endpoint(tree)
    _assert_portal_core_peer(tree)
    client = _portal_core_class(tree, "PortalCoreClient")
    read = _assert_portal_core_request(client)
    _assert_portal_core_exchange(tree, read)
    _assert_portal_core_cleanup(tree, client, read)


def test_portal_core_network_grants_are_exact_live_and_context_bounded() -> None:
    source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    _assert_portal_core_network_context(source)
    _assert_portal_core_network_context(ast.unparse(ast.parse(source)))
    findings = scan_scope_law(ast.parse(source), "src/trader_dash/core.py")
    assert [(row.path, row.rule, row.detail) for row in PORTAL_CORE_GRANTS] == [
        ("src/trader_dash/core.py", "SCOPE-NET", "imports socket"),
        ("src/trader_dash/core.py", "SCOPE-NET", "calls open_unix_connection"),
    ]
    assert len(findings) == 2
    assert [sum(row.matches(finding) for finding in findings) for row in PORTAL_CORE_GRANTS] == [1, 1]
    assert apply_grants(findings, PORTAL_CORE_GRANTS) == []
    assert new_restricted_grants(BEFORE_EARLY_PORTAL_GRANTS, PORTAL_CORE_GRANTS) == []
    assert all(sum(row is grant for grant in ALL_GRANTS) == 1 for row in PORTAL_CORE_GRANTS)
    assert all(all(plan in row.document for plan in EARLY_PORTAL_PLANS) and row.reason for row in PORTAL_CORE_GRANTS)
    assert all(all(row is not old for old in PORTAL_HTTP_GRANTS + EARLY_PORTAL_GRANTS) for row in PORTAL_CORE_GRANTS)


@pytest.mark.parametrize(
    "fault",
    [
        "inet", "extra_socket", "other_path", "portal_role", "core_role", "peer_option",
        "peer_uid", "no_first_peer", "write_verb", "mixed_tag", "skip_eof", "correlation",
        "unsafe_parent_flags", "unsafe_parent_mode", "follow_socket", "unowned_cleanup",
    ],
)
def test_portal_core_import_grant_cannot_admit_a_changed_native_context(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    replacements = {
        "other_path": ("asyncio.open_unix_connection(self._path)", 'asyncio.open_unix_connection(Path("/run/foreign.sock"))'),
        "portal_role": ("_PORTAL_UID: Final = 1002", "_PORTAL_UID: Final = 0"),
        "core_role": ("_CORE_UID: Final = 1001", "_CORE_UID: Final = 1002"),
        "peer_option": ("socket.SO_PEERCRED, _PEER.size", "socket.SO_TYPE, _PEER.size"),
        "peer_uid": ("and uid == _CORE_UID", "and uid == _PORTAL_UID"),
        "no_first_peer": ("original = _peer(writer, endpoint)", "original = None"),
        "write_verb": ('verb="brain.status"', 'verb="brain.signin.start"'),
        "mixed_tag": ('projection="private-portal/v1"', 'projection="other-family/v1"'),
        "skip_eof": ('_require(condition=await reader.read(1) == b"")', "_require(condition=True)"),
        "correlation": ("reply.request_id == message.request_id", "reply.request_id == reply.request_id"),
        "unsafe_parent_flags": ("os.O_DIRECTORY | os.O_NOFOLLOW", "os.O_DIRECTORY | os.O_CREAT"),
        "unsafe_parent_mode": ("stat.S_IMODE(info.st_mode) & 0o022 == 0", "stat.S_IMODE(info.st_mode) & 0o000 == 0"),
        "follow_socket": ("os.stat(self.path.name, dir_fd=descriptor, follow_symlinks=False)", "os.stat(self.path.name, dir_fd=descriptor, follow_symlinks=True)"),
        "unowned_cleanup": ("asyncio.create_task(_close_exchange(writer, endpoint))", "asyncio.create_task(_close_exchange(None, endpoint))"),
    }
    if fault in {"inet", "extra_socket"}:
        family = "AF_INET" if fault == "inet" else "AF_UNIX"
        changed = source + f"\nforeign = socket.socket(socket.{family}, socket.SOCK_STREAM)\n"
    else:
        before, after = replacements[fault]
        assert source.count(before) == 1
        changed = source.replace(before, after, 1)
    assert changed != source
    # The original scanner and these two rows alone cannot enforce native context.
    findings = scan_scope_law(ast.parse(changed), "src/trader_dash/core.py")
    assert apply_grants(findings, PORTAL_CORE_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_portal_core_network_context(changed)
'''

updates = {}
for name, raw in before.items():
    newline = b'\r\n' if b'\r\n' in raw else b'\n'
    assert raw.replace(newline, b'').find(b'\r') == -1
    if name.endswith('scope_portal.py'):
        updated = raw + grants.lstrip('\n').join(['\n\n', '']).encode('utf-8').replace(b'\n', newline)
        operations = []
    else:
        operations = [
            (b'    PORTAL_HTTP_GRANTS,' + newline, b'    PORTAL_CORE_GRANTS,' + newline + b'    PORTAL_HTTP_GRANTS,' + newline),
            (b'ALL_GRANTS += EARLY_PORTAL_GRANTS' + newline, b'ALL_GRANTS += EARLY_PORTAL_GRANTS' + newline + b'ALL_GRANTS += PORTAL_CORE_GRANTS' + newline),
        ]
        updated = raw
        for old, new in operations:
            assert updated.count(old) == 1
            updated = updated.replace(old, new, 1)
        updated += controls.lstrip('\n').join(['\n\n', '']).encode('utf-8').replace(b'\n', newline)
    ast.parse(updated.decode('utf-8'))
    updates[name] = updated
    (saved / (Path(name).name + '.edits.json')).write_text(json.dumps({'newline': newline.decode('ascii'), 'operations': [{'before': old.decode('utf-8'), 'after': new.decode('utf-8')} for old, new in operations], 'before_sha256': sha(raw), 'initial_after_sha256': sha(updated)}, indent=2) + '\n', encoding='utf-8')
for name, raw in before.items():
    assert (W / name).read_bytes() == raw
assert sha(client.read_bytes()) == claim['client']
for name, raw in updates.items():
    (W / name).write_bytes(raw)
print(json.dumps({'sources': {name: sha(raw) for name, raw in updates.items()}, 'old_raw_preserved': True, 'scope': 'SOURCE2_ONLY_NO_GIT_TEST_OR_GATE'}))
