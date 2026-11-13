"""Only new Portal Core tripwire definitions: repair reviewed provenance gaps."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-runtime-next-v1/root-architecture-client-v1/review-repair-v1'
P = W / 'tests/architecture/test_tripwires.py'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
claimpath = E.parent / 'review-repair-claim-v1/CLAIM.json'
claim = json.loads(claimpath.read_bytes())
assert claim['before_sha256'] == 'dc96343157020b39f718a3d6b816e600d292c9fe6035875fcd166a14049d6519'
findingpath = B / 'portal-runtime-next-v1/integrated-review-v1/ARCHITECTURE2_SOURCE_FINDING_01.json'
assert sha(findingpath.read_bytes()) == claim['source_finding'] == 'da7fa995b067fefb985eaa566e9c966faee54dad329e85007da5bcfcf475bc9c'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip() == '151f96099db569992c3495a399f178cbc5dbf8d7'
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W, env=env).strip()
raw = P.read_bytes()
assert sha(raw) == claim['before_sha256']
assert sha((W / 'tests/architecture/rules/scope_portal.py').read_bytes()) == '4e0993d8303b3f524c46930985c9decf64d2fa16f568cfab3de65f123efe72db'
assert sha((W / 'src/trader_dash/core.py').read_bytes()) == 'ccc57bab969b22af7726f2b7bc728e9f4e1ed018cb3d78d61047601756ede0ec'
assert not E.exists()
E.mkdir()
(E / 'BEFORE.py').write_bytes(raw)
text = raw.decode('utf-8').replace('\r\n', '\n')
helper = r'''
def _portal_core_single_local_binding(
    tree: ast.Module, owner: ast.AsyncFunctionDef, name: str, source: str
) -> None:
    """Seal the actual consumed local, including all Store/Del binding shapes."""
    assignment = _portal_core_statements(owner.body, source)[0]
    assert isinstance(assignment, ast.Assign)
    assert len(assignment.targets) == 1
    target = assignment.targets[0]
    assert isinstance(target, ast.Name)
    assert target.id == name
    stores = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Name) and node.id == name
        and isinstance(node.ctx, (ast.Store, ast.Del))
    ]
    assert len(stores) == 1
    assert stores[0] is target
    assert not any(
        isinstance(node, ast.arg) and node.arg == name
        or isinstance(node, (ast.Global, ast.Nonlocal)) and name in node.names
        for node in ast.walk(tree)
    )


def _assert_portal_core_frame_provenance(tree: ast.Module, read: ast.AsyncFunctionDef) -> None:
    _portal_core_single_local_binding(
        tree, read, "native_query",
        "native_query = PortalRead.model_validate({name: getattr(query, name) "
        "for name in PortalRead.model_fields}, strict=True)",
    )
    _portal_core_single_local_binding(
        tree, read, "message",
        'message = aw.AdminPortalReadV2(v=2, request_id=os.urandom(16).hex(), '
        'verb="brain.status", projection="private-portal/v1", query=native_query)',
    )
    _portal_core_single_local_binding(tree, read, "frame", "frame = aw.encode_request(message)")


'''
edits = [
    ('    _portal_core_statements(require.body, "if not condition:\\n    raise PortalCoreRefusedError")\n',
     '    expected_require = ast.parse(\n'
     '        "def _require(*, condition: bool) -> None:\\n"\n'
     '        "    if not condition:\\n        raise PortalCoreRefusedError\\n"\n'
     '    ).body[0]\n'
     '    assert ast.dump(require) == ast.dump(expected_require)\n'),
    ('def _assert_portal_core_request(client: ast.ClassDef) -> ast.AsyncFunctionDef:\n',
     helper.lstrip('\n') + 'def _assert_portal_core_request(client: ast.ClassDef) -> ast.AsyncFunctionDef:\n'),
    ('    _portal_core_calls(owned[0].handlers[0], "self._finish(writer, endpoint)")\n',
     '    expected_failure = ast.parse(\n'
     '        "try:\\n    pass\\n"\n'
     '        "except BaseException as primary:\\n"\n'
     '        "    try:\\n        await self._finish(writer, endpoint)\\n"\n'
     '        "    except BaseException as secondary:\\n"\n'
     '        "        raise primary from secondary\\n    raise\\n"\n'
     '    ).body[0]\n'
     '    assert isinstance(expected_failure, ast.Try)\n'
     '    assert ast.dump(owned[0].handlers[0]) == ast.dump(expected_failure.handlers[0])\n'),
    ('    read = _assert_portal_core_request(client)\n    _assert_portal_core_exchange(tree, read)\n',
     '    read = _assert_portal_core_request(client)\n'
     '    _assert_portal_core_frame_provenance(tree, read)\n'
     '    _assert_portal_core_exchange(tree, read)\n'),
    ('        "unowned_cleanup",\n',
     '        "unowned_cleanup",\n        "condition_neutralized",\n'
     '        "frame_replaced",\n        "cleanup_unawaited",\n'),
    ('    }\n    if fault in {"inet", "extra_socket"}:\n',
     '        "condition_neutralized": (\n'
     '            "def _require(*, condition: bool) -> None:\\n    if not condition:",\n'
     '            "def _require(*, condition: bool) -> None:\\n    condition = True\\n    if not condition:",\n'
     '        ),\n'
     '        "frame_replaced": (\n'
     '            "frame = aw.encode_request(message)",\n'
     '            \'frame = aw.encode_request(message)\\n        frame = b"FOREIGN_FRAME_DATA"\',\n'
     '        ),\n'
     '        "cleanup_unawaited": (\n'
     '            "                await self._finish(writer, endpoint)",\n'
     '            "                self._finish(writer, endpoint)",\n'
     '        ),\n'
     '    }\n    if fault in {"inet", "extra_socket"}:\n'),
]
for old, new in edits:
    assert text.count(old) == 1, old
    text = text.replace(old, new, 1)
ast.parse(text)
newline = '\r\n' if b'\r\n' in raw else '\n'
updated = text.replace('\n', newline).encode('utf-8')
assert P.read_bytes() == raw
P.write_bytes(updated)
(E / 'INITIAL.py').write_bytes(updated)
(E / 'EDITS.json').write_text(json.dumps({'claim_sha256': sha(claimpath.read_bytes()), 'before_sha256': sha(raw), 'initial_after_sha256': sha(updated), 'edits': [{'before': old, 'after': new} for old, new in edits]}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'before': sha(raw), 'after': sha(updated), 'edits': len(edits), 'scope': 'NEW_GUARDS_AND_MUTANTS_ONLY_NO_GIT_OR_OTHER_SOURCE_EDITS'}))
