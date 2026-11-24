from __future__ import annotations

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61')
AREA = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61')
OUT = AREA / 'candidate-v1'
HEAD = '4c2399027f0b965601146b8a547e6bbeddbb40fd'
SHA = lambda data: hashlib.sha256(data).hexdigest()

path = OUT / 'source/tests/architecture/rules/imports.py'
text = path.read_text(encoding='utf-8').replace('    result = set()\n', '    result: set[int] = set()\n')
path.write_text(text, encoding='utf-8', newline='\n')

path = OUT / 'source/tests/architecture/test_tripwires.py'
text = path.read_text(encoding='utf-8')
text = text.replace('list(ast.walk(factory)),', '[node for node in ast.walk(factory) if isinstance(node, ast.stmt)],')
needle = '    _portal_core_calls(inherited, "os.fstat(_TLS_INPUT_FD)", 2)\n'
assert text.count(needle) == 1
extra = '''    _portal_core_statements(tree.body, "_TLS_INPUT_MODE: Final = 0o400")
    _portal_core_statements(tree.body, "_TLS_SEALS: Final = fcntl.F_SEAL_SEAL | fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK")
    inherited_statements = [node for node in ast.walk(inherited) if isinstance(node, ast.stmt)]
    _portal_core_statements(
        inherited_statements,
        "_require(condition=(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_gid == 0 "
        "and stat.S_IMODE(info.st_mode) == _TLS_INPUT_MODE and info.st_nlink == 0 "
        "and 0 < info.st_size <= _MAX_FILE_BYTES and flags & os.O_ACCMODE == os.O_RDONLY "
        "and not flags & os.O_PATH and fcntl.fcntl(_TLS_INPUT_FD, fcntl.F_GET_SEALS) == _TLS_SEALS))",
    )
    _portal_core_statements(inherited_statements, "_require(condition=_identity(os.fstat(_TLS_INPUT_FD)) == identity)")
    _portal_core_calls(inherited, "os.fchmod(staging, 0o400)")
    _portal_core_calls(inherited, "fcntl.fcntl(staging, fcntl.F_ADD_SEALS, _TLS_SEALS)")
    _portal_core_statements(inherited_statements, "material[:] = bytes(len(material))")
    _portal_core_calls(inherited, "reversed(owned)")
'''
text = text.replace(needle, extra + needle)
needle = '\n\n@pytest.mark.parametrize("fault", ["post-send", "idle", "query-cap", "join", "wait-type"])'
assert text.count(needle) == 1
extra = '''

@pytest.mark.parametrize(
    "fault", ["input-owner", "input-seals", "input-recheck", "staging-seals", "staging-path", "cleanup"]
)
def test_listener_grant_refuses_inherited_tls_boundary_corruptions(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/server.py").read_text(encoding="utf-8")
    _assert_portal_listener_context(source)
    replacements = {
        "input-owner": ("and info.st_uid == 0", "and info.st_uid == 1002"),
        "input-seals": ("fcntl.fcntl(_TLS_INPUT_FD, fcntl.F_GET_SEALS) == _TLS_SEALS", "True"),
        "input-recheck": ("_require(condition=_identity(os.fstat(_TLS_INPUT_FD)) == identity)", "pass"),
        "staging-seals": ("fcntl.fcntl(staging, fcntl.F_ADD_SEALS, _TLS_SEALS)", "pass"),
        "staging-path": ('f"/proc/self/fd/{staging}"', '"/data/portal/tls/key.pem"'),
        "cleanup": ("os.close(descriptor)", "pass"),
    }
    before, after = replacements[fault]
    changed = source.replace(before, after, 1)
    assert changed != source
    assert [
        (row.rule, row.detail)
        for row in scan_scope_law(ast.parse(changed), "src/trader_dash/server.py")
    ] == [
        (row.rule, row.detail)
        for row in scan_scope_law(ast.parse(source), "src/trader_dash/server.py")
    ]
    with pytest.raises((AssertionError, StopIteration)):
        _assert_portal_listener_context(changed)
'''
text = text.replace(needle, extra + needle)
path.write_text(text, encoding='utf-8', newline='\n')

# Formatting is static development work. stdin filenames retain the actual repository policy.
files = sorted((OUT / 'source').rglob('*.py'))
for path in files:
    rel = path.relative_to(OUT / 'source').as_posix()
    result = subprocess.run(
        ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'format', '--stdin-filename', rel, '-'],
        input=path.read_bytes(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT, check=True,
    )
    path.write_bytes(result.stdout)
    ast.parse(result.stdout, filename=rel)

manifest = json.loads((OUT / 'MANIFEST.json').read_bytes())
patch = []
for path in files:
    rel = path.relative_to(OUT / 'source').as_posix()
    old_result = subprocess.run(['git', 'show', f'{HEAD}:{rel}'], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    old = old_result.stdout if old_result.returncode == 0 else None
    new = path.read_bytes()
    patch.append(''.join(difflib.unified_diff((old or b'').decode().splitlines(True), new.decode().splitlines(True), fromfile='a/'+rel if old is not None else '/dev/null', tofile='b/'+rel)))
    manifest['files'][rel] = {'before_sha256': SHA(old) if old is not None else None, 'after_sha256': SHA(new), 'bytes': len(new)}
(OUT / 'CANDIDATE.patch').write_bytes(''.join(patch).encode())
manifest['patch_sha256'] = SHA((OUT / 'CANDIDATE.patch').read_bytes())
manifest['static_ast_and_format'] = 'GREEN'
(OUT / 'MANIFEST.json').write_bytes((json.dumps(manifest, indent=2, sort_keys=True)+'\n').encode())
print(json.dumps({'files': len(files), 'patch_sha256': manifest['patch_sha256'], 'static_ast_and_format': 'GREEN'}))
