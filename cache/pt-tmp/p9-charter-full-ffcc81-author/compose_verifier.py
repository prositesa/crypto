
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shlex
import subprocess

CACHE = Path('C:/Users/NSDAA/CRYPTO/.cache')
AUTHOR = CACHE / 'pt-tmp/p9-charter-full-ffcc81-author'
LIVE = CACHE / 'p9-current-main-carrier'
PARENT = CACHE / ('integration/p7-components-20261201/charter-product-integration-ecefe7-proposal/'
                  'p9-single-native-charter-producer-complete-source')
SEAM = 'scripts/container_checks.py'
BASE = 'ffcc81aa86440a8751a5852fe5de5e4670a42e75'
INC = ('safebox_tls.py', 'safebox_web.py', 'sbox_release.py', 'sbox_tls_control.py', 'sbox_health.py')
RELEASE = ('release.tar', 'MANIFEST.toml', 'release.json')

def git(*args: str, cwd: Path = LIVE) -> bytes:
    return subprocess.check_output(('git', '--no-optional-locks', '-c', 'core.autocrlf=false', '-c', 'core.eol=lf', *args), cwd=cwd, env=os.environ | {'GIT_CEILING_DIRECTORIES': str(AUTHOR.parent)} if cwd != LIVE else None)

def pin(data: bytes) -> dict[str, int | str]:
    return {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}

def blob(data: bytes) -> str:
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data, usedforsecurity=False).hexdigest()

def change(source: str, anchor: str, replacement: str) -> str:
    assert source.count(anchor) == 1, anchor
    return source.replace(anchor, replacement, 1)

def definitions(tree: ast.Module) -> dict[str, ast.stmt]:
    result = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            result[node.target.id] = node
        elif isinstance(node, ast.FunctionDef):
            result[node.name] = node
    return result

def value(defs: dict[str, ast.stmt], name: str):
    entry = defs[name]
    assert isinstance(entry, ast.AnnAssign)
    return ast.literal_eval(entry.value)

def modify(source: str) -> str:
    source = change(source,
        '    "deploy/router/safebox_state.py",\n)\nBAKED_FILES: Final = {\n',
        '    "deploy/router/safebox_state.py",\n'
        + ''.join(f'    "deploy/router/{name}",\n' for name in INC)
        + ')\nBAKED_FILES: Final = {\n')
    source = change(source,
        '    "/usr/local/sbin/trader-brain": "deploy/router/wrappers.sh",\n',
        '    "/usr/local/sbin/trader-brain": "deploy/router/wrappers.sh",\n'
        '    "/usr/local/sbin/trader-safebox": "deploy/router/wrappers.sh",\n')
    source = change(source,
        '    "/usr/local/lib/trader-vps/safebox_state.py": "deploy/router/safebox_state.py",\n}\n',
        '    "/usr/local/lib/trader-vps/safebox_state.py": "deploy/router/safebox_state.py",\n'
        + ''.join(f'    "/usr/local/lib/trader-vps/{name}": "deploy/router/{name}",\n' for name in INC[:-1])
        + '    "/usr/local/bin/trader-sbox-health": "deploy/router/sbox_health.py",\n}\n')
    source = change(source,
        '    """Closed COPY census, including every wrapper alias and all eight artifacts."""',
        '    """Bind COPY destinations to the fixed router and bootstrap context inputs."""')
    source = change(source,
        '    expected["/opt/sbox-bootstrap/source.json"] = "sbox-bootstrap/source.json"\n',
        '    expected["/opt/sbox-bootstrap/source.json"] = "sbox-bootstrap/source.json"\n'
        '    for name in ("release.tar", "MANIFEST.toml", "release.json"):\n'
        '        expected["/opt/sbox-bootstrap/" + name] = "sbox-bootstrap/" + name\n')
    source = change(source,
        '            "sbox-bootstrap/source.json",\n            context_builder.CORE_SUBSETS,\n',
        '            "sbox-bootstrap/source.json",\n'
        + ''.join(f'            "sbox-bootstrap/{name}",\n' for name in RELEASE)
        + '            context_builder.CORE_SUBSETS,\n')
    return change(source,
        '    baked["/opt/sbox-bootstrap/source.json"] = checked["sbox-bootstrap/source.json"]\n',
        '    baked["/opt/sbox-bootstrap/source.json"] = checked["sbox-bootstrap/source.json"]\n'
        '    for name in ("release.tar", "MANIFEST.toml", "release.json"):\n'
        '        baked["/opt/sbox-bootstrap/" + name] = checked["sbox-bootstrap/" + name]\n')

def checked_input(source: str, file: str) -> str:
    ruff = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
    flags = ('--config', str(AUTHOR / 'pyproject.toml'), '--no-cache', '--stdin-filename', file, '-')
    fmt = subprocess.run((ruff, 'format', *flags), input=source.encode(), capture_output=True, check=True)
    source = fmt.stdout.decode().replace('\r\n', '\n')
    for command in (('check',), ('format', '--check')):
        result = subprocess.run((ruff, *command, *flags), input=source.encode(), capture_output=True)
        assert result.returncode == 0, (result.stdout.decode(), result.stderr.decode())
    compile(source, file, 'exec', dont_inherit=True)
    return source

def diff_path(path: str, before: bytes, after: bytes) -> bytes:
    delta = difflib.unified_diff(before.decode().splitlines(keepends=True),
                                 after.decode().splitlines(keepends=True),
                                 fromfile='a/' + path, tofile='b/' + path)
    return (f'diff --git a/{path} b/{path}\n'
            f'index {blob(before)}..{blob(after)} 100644\n' + ''.join(delta)).encode()

before = git('show', f'{BASE}:{SEAM}')
assert git('rev-parse', f'{BASE}:{SEAM}').decode().strip() == blob(before)
assert b'\r' not in before
after = checked_input(modify(before.decode()), SEAM).encode()
source_before = ast.parse(before)
source_after = ast.parse(after)
before_defs = definitions(source_before)
after_defs = definitions(source_after)
allowed = ('SOURCE_FILES', 'BAKED_FILES', '_context_baked', '_report_context')
assert [key for key in before_defs if ast.dump(before_defs[key]) != ast.dump(after_defs[key])] == list(allowed)
for tree in (source_before, source_after):
    tree.body = [entry for entry in tree.body
                 if all(entry is not definitions(tree).get(key) for key in allowed)]
assert ast.dump(source_before) == ast.dump(source_after)

parent_patch_bytes = (PARENT / 'source.patch').read_bytes()
parent_manifest_bytes = (PARENT / 'manifest.json').read_bytes()
assert pin(parent_patch_bytes)['sha256'] == '13a7eae16192d4eb3216a5f60590bc06da5be8624f3b2a4ab0de31944217a233'
assert pin(parent_manifest_bytes)['sha256'] == '81021d209daa23e2109064e7b305998cbdfce9ae05b0121950e1e1a4399b65b7'
tree = AUTHOR / 'exact-projection'
routes = 'scripts/deploy/build_image_context.py'
dockerfile = 'deploy/router/Dockerfile'
dockerignore = 'deploy/router/.dockerignore'

scope = value(after_defs, 'SOURCE_FILES')
prior_scope = value(before_defs, 'SOURCE_FILES')
assert set(scope) - set(prior_scope) == {'deploy/router/' + name for name in INC}
assert len(scope) == len(set(scope)) and set(prior_scope) <= set(scope)
builder_defs = definitions(ast.parse((tree / routes).read_bytes()))
producer_scope = {'deploy/router/' + name for name in value(builder_defs, 'ROUTER_FILES')}
assert producer_scope == set(scope)
installed = value(after_defs, 'BAKED_FILES')
observed: dict[str, str] = {}
observed_artifacts: dict[str, str] = {}
for line in (tree / dockerfile).read_text(encoding='utf-8').splitlines():
    if not line.startswith('COPY '):
        continue
    options = shlex.split(line)
    inputs = [word for word in options[1:] if not word.startswith('--')]
    for name in inputs[:-1]:
        dest = inputs[-1]
        if dest.endswith('/'):
            dest += PurePosixPath(name).name
        target = observed_artifacts if name.startswith(('safe-box-wheels/', 'sbox-bootstrap/')) or name == 'core-builder-subsets.json' else observed
        assert dest not in target
        target[dest] = name
assert installed == {dst: 'deploy/router/' + name for dst, name in observed.items()}
assert {dst: name for dst, name in observed_artifacts.items() if name.startswith('sbox-bootstrap/') and PurePosixPath(name).name in RELEASE} == {
    '/opt/sbox-bootstrap/' + name: 'sbox-bootstrap/' + name for name in RELEASE
}

ignored_lines = (tree / dockerignore).read_text(encoding='utf-8').splitlines()
fixed_admitted = {line[1:] for line in ignored_lines if line.startswith('!')}
assert set(observed.values()) | set(observed_artifacts.values()) <= fixed_admitted
explicit_existing = ('safebox_state.py', 'brain_account_operations.py')
assert all(ignored_lines.count('!' + name) == 1 for name in explicit_existing)
release_exclusions = ignored_lines.index('sbox-bootstrap/*')
assert all(ignored_lines.index('!sbox-bootstrap/' + name) > release_exclusions for name in RELEASE)

patch = diff_path(SEAM, before, after)
draft = AUTHOR / 'image-verifier-applied-exact'
draft.mkdir(exist_ok=False)
(draft / 'scripts').mkdir()
(draft / SEAM).write_bytes(before)
local_patch = draft / 'source.patch'
local_patch.write_bytes(patch)
assert git('apply', '--check', str(local_patch), cwd=draft) == b''
assert git('apply', str(local_patch), cwd=draft) == b''
assert (draft / SEAM).read_bytes() == after

report = {
    'candidate': 'isolated P9 Charter image verifier rows only',
    'base': BASE,
    'depends_on': {'source_patch': pin(parent_patch_bytes), 'manifest': pin(parent_manifest_bytes)},
    'patch': pin(patch),
    'source': {SEAM: {
        'before': pin(before) | {'git_blob': blob(before)},
        'after': pin(after) | {'git_blob': blob(after)}
    }},
    'scope': {'changed_python_definitions': allowed,
              'router_source_rows': ['deploy/router/' + name for name in INC],
              'exact_installed_rows': {dst: name for dst, name in installed.items()
                                       if dst not in value(before_defs, 'BAKED_FILES')},
              'release_members': ['sbox-bootstrap/' + name for name in RELEASE],
              'explicit_existing_dockerignore_copy_exceptions': explicit_existing,
              'other_functions_and_legacy_tuple_ast_unchanged': True},
    'frozen_producer_bytes': {name: pin((tree / name).read_bytes())
                              for name in (routes, dockerfile, dockerignore)},
    'static': {'syntax_compile': 'PASS', 'ruff_check': 'PASS', 'ruff_format_check': 'PASS',
               'exact_clean_preimage_apply_check': 'PASS', 'applied_bytes_match': 'PASS',
               'source_constants_equal_producer_router_files': 'PASS',
               'installed_constants_equal_frozen_copy_rows': 'PASS',
               'all_frozen_copy_sources_admitted_by_dockerignore': 'PASS',
               'original_release_members_have_exact_copy_targets': 'PASS'},
    'runtime': 'UNRUN',
    'image_build': 'UNRUN',
    'activation_timing': 'unchanged operational HOLD',
    'production_manifest': 'P9 owner applies current FILE rows from frozen 43-file manifest',
    'direct_fixture_impact': {
        'tests/unit/deploy/test_container_checks.py': [
            'context_report_data: missing all three release fixtures in context and baked maps',
            'test_copy_census_includes_all_seven_binary_context_inputs: missing all three release fixtures and digests',
        ],
        'tests/unit/deploy/test_image_context.py': [
            'test producing synthetic.context binds original router and generated file sets',
            'original selective pins must be assessed against exact frozen changed router artifacts',
        ],
    },
}
print(json.dumps(report))

