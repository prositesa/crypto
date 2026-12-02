
from __future__ import annotations

import ast
from contextlib import suppress
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tomllib

CACHE = Path('C:/Users/NSDAA/CRYPTO/.cache')
AUTHOR = CACHE / 'pt-tmp/p9-charter-full-ffcc81-author'
RECIPIENT = CACHE / 'p9-current-main-carrier'
PACKAGE = CACHE / 'integration/p7-components-20261201/charter-product-integration-ecefe7-proposal'
FROZEN = PACKAGE / 'p9-single-native-charter-producer-complete-source'
FINAL = PACKAGE / 'p9-single-native-charter-producer-reviewed-successor'
PROJECTION = AUTHOR / 'exact-projection'
OWNER = AUTHOR / 'retirement-ledger-channel-overlay'
VPROJ = AUTHOR / 'image-verifier-applied-exact'
TESTS = AUTHOR / 'direct-deploy-tests'
TSTPRE = AUTHOR / 'test-fixture-exact-preimage'
PRE = AUTHOR / 'successor-exact-ffcc-preimage'
BASE = 'ffcc81aa86440a8751a5852fe5de5e4670a42e75'
DONOR = '42b48d359f6abe1a56161b8df9216d15efd1e907'
SERVER = 'src/trader_safebox/gate/server.py'
SBOX = 'src/trader_safebox/sbx.py'
BOOT = 'src/trader_safebox/bootstrap.py'
SUPERVISOR = 'deploy/router/supervisor_image.py'
CHECKS = 'scripts/container_checks.py'
CHANNEL = 'src/trader/sys/service/sbox_channel.py'
ROUTER = 'scripts/deploy/build_image_context.py'
DOCKERFILE = 'deploy/router/Dockerfile'
DOCKERIGNORE = 'deploy/router/.dockerignore'
RUFF = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'

def pin(data: bytes) -> dict[str, int | str]:
    return {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}

def blob(data: bytes) -> str:
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data, usedforsecurity=False).hexdigest()

def raw(ref: str, path: str, *, absent_ok: bool = False) -> bytes | None:
    result = subprocess.run(('git', '--no-optional-locks', 'show', f'{ref}:{path}'),
                            cwd=RECIPIENT, capture_output=True)
    if result.returncode:
        if absent_ok and b'does not exist' in result.stderr:
            return None
        if absent_ok and b'exists on disk, but not in' in result.stderr:
            return None
        raise RuntimeError((path, result.stderr.decode()))
    return result.stdout

def git_blob(ref: str, path: str) -> str:
    return subprocess.check_output(('git', '--no-optional-locks', 'rev-parse', f'{ref}:{path}'),
                                   cwd=RECIPIENT).decode().strip()

def write(fld: Path, path: str, data: bytes) -> None:
    dest = fld / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open('xb') as out:
        out.write(data)

def apply_git(patch: bytes, folder: Path, check: bool) -> None:
    command = ('git', '--no-optional-locks', '-c', 'core.autocrlf=false', '-c', 'core.eol=lf',
               'apply', '--whitespace=error', '--check', '-') if check else (
               'git', '--no-optional-locks', '-c', 'core.autocrlf=false', '-c', 'core.eol=lf',
               'apply', '--whitespace=error', '-')
    isolate = os.environ | {'GIT_CEILING_DIRECTORIES': str(AUTHOR.parent)}
    result = subprocess.run(command, input=patch, cwd=folder, env=isolate, capture_output=True)
    assert result.returncode == 0 and result.stderr == b'', result.stderr.decode()

def diff(path: str, old: bytes | None, new: bytes) -> bytes:
    if old is None:
        header = f'diff --git a/{path} b/{path}\nnew file mode 100644\n'
    else:
        header = f'diff --git a/{path} b/{path}\nindex {blob(old)}..{blob(new)} 100644\n'
    changes = difflib.unified_diff((old or b'').decode().splitlines(keepends=True),
                                   new.decode().splitlines(keepends=True),
                                   fromfile='/dev/null' if old is None else 'a/' + path,
                                   tofile='b/' + path)
    return (header + ''.join(changes)).encode()

def read_fn(data: bytes, name: str, cls: str | None = None) -> ast.FunctionDef:
    owner = ast.parse(data)
    if cls is not None:
        owner = next(x for x in owner.body if isinstance(x, ast.ClassDef) and x.name == cls)
    return next(x for x in owner.body if isinstance(x, ast.FunctionDef) and x.name == name)

def private_expr(node: ast.expr, context: dict[str, object]):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return context[node.id]
    if isinstance(node, ast.IfExp):
        branch = node.body if private_expr(node.test, context) else node.orelse
        return private_expr(branch, context)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return private_expr(node.left, context) + private_expr(node.right, context)
    if isinstance(node, ast.List):
        return [private_expr(item, context) for item in node.elts]
    if isinstance(node, ast.Dict):
        assert None not in node.keys
        return {private_expr(k, context): private_expr(v, context)
                for k, v in zip(node.keys, node.values, strict=True)}
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'str':
        return str(private_expr(node.args[0], context))
    raise ValueError(ast.dump(node))

raw_manifest = (FROZEN / 'manifest.json').read_bytes()
raw_patch = (FROZEN / 'source.patch').read_bytes()
assert pin(raw_manifest)['sha256'] == '81021d209daa23e2109064e7b305998cbdfce9ae05b0121950e1e1a4399b65b7'
assert pin(raw_patch)['sha256'] == '13a7eae16192d4eb3216a5f60590bc06da5be8624f3b2a4ab0de31944217a233'
initial = json.loads(raw_manifest)
sources = initial['path_sources']
updates = (SERVER, SBOX, BOOT, SUPERVISOR)
old: dict[str, bytes | None] = {}
new: dict[str, bytes] = {}
for path, row in sources.items():
    before = raw(BASE, path, absent_ok=row['before'] == 'ABSENT')
    if row['before'] == 'ABSENT':
        assert before is None
    else:
        assert pin(before) | {'git_blob': blob(before)} == row['before'], path
    old[path] = before
    exact = (PROJECTION / path).read_bytes()
    assert pin(exact) == row['candidate'], path
    new[path] = (OWNER / path).read_bytes() if path in updates else exact
    if path in updates:
        assert new[path] != exact
        row['predecessor_candidate'] = row['candidate']
        row['candidate'] = pin(new[path])
    if path in updates and path in initial['candidate_current_manifest_rows_owner_must_merge']:
        initial['candidate_current_manifest_rows_owner_must_merge'][path]['candidate_sha256'] = pin(new[path])['sha256']

old[CHECKS], new[CHECKS] = raw(BASE, CHECKS), (VPROJ / CHECKS).read_bytes()
assert pin(old[CHECKS])['sha256'] == '352d4b0b6e1a7c578f6015f87714fd4e6075e93a71dc27e35a9df24423c4e132'
assert pin(new[CHECKS])['sha256'] == '4e737c3d1354a9f52ae1441351eadb7805d1ea6dc717e02e469737f51d03702f'
sources[CHECKS] = {'before': pin(old[CHECKS]) | {'git_blob': blob(old[CHECKS])},
                  'candidate': pin(new[CHECKS]), 'role': 'Fixed five source, six installed, and three public artifact rows match current actual IMAGE builds.'}
test_pin_file = (TESTS / 'sha256.json').read_bytes()
test_pins = json.loads(test_pin_file)['files']
test_paths = tuple(sorted(test_pins))
TSTPRE.mkdir(exist_ok=False)
for path in test_paths:
    row = test_pins[path]
    before = raw(BASE, path)
    assert pin(before)['sha256'] == row['base_sha256']
    write(TSTPRE, path, before)
    old[path] = before

for path in test_paths:
    row = test_pins[path]
    patch = (TESTS / row['patch']).read_bytes()
    assert pin(patch)['sha256'] == row['patch_sha256']
    apply_git(patch, TSTPRE, True)
    apply_git(patch, TSTPRE, False)
    content = (TSTPRE / path).read_bytes()
    assert pin(content)['sha256'] == row['proposed_sha256']
    new[path] = content
    sources[path] = {'before': pin(old[path]) | {'git_blob': blob(old[path])},
                     'candidate': pin(content), 'role': 'Owned public source/tool fixture adaptation; maintain original refusal, alias and hash oracles.'}

# Compare the two policy BODY literals using only a closed AST evaluator over immutable data,
# without importing/executing product code or using an observed product response.
producer = read_fn(new[SUPERVISOR], '_channel_bytes')
pdict = next(n for n in ast.walk(producer) if isinstance(n, ast.Dict))
consumer = read_fn(raw(BASE, CHANNEL), '_policy_body')
cdict = next(n for n in ast.walk(consumer) if isinstance(n, ast.Dict))
const = {'_SOCKET': '/run/trader-sbox/sbox.sock', 'FRAME_CAP_BYTES': 65_536}
for status, extended in ((False, False), (True, False), (True, True)):
    flags = const | {'write_status': status, 'extended': extended, 'session_liveness': False}
    assert private_expr(pdict, flags) == private_expr(cdict, flags)
current = private_expr(pdict, flags)
assert current['format'] == 'trader.sbox-channel.policy.v3'
assert 'charter.get' in current['purposes'] and 'stream.session' not in current['purposes']
channel_body = (json.dumps(current, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
for patch_held in ('_ImageChannelPolicy',):
    ast_initial = ast.parse((PROJECTION / SUPERVISOR).read_bytes())
    ast_final = ast.parse(new[SUPERVISOR])
    methods = lambda tree: {fn.name: ast.dump(fn) for fn in next(x for x in tree.body
                          if isinstance(x, ast.ClassDef) and x.name == patch_held).body
                          if isinstance(fn, ast.FunctionDef)}
    prior, after = methods(ast_initial), methods(ast_final)
    assert set(prior) == set(after) and [k for k in prior if prior[k] != after[k]] == ['_read']

# Confirm changed ownership and early mismatch guard at the actual consumer.
serve = read_fn(new[SBOX], 'serve')
store = next(node for node in serve.body if isinstance(node, ast.Try))
guard = store.body[0]
assert isinstance(guard, ast.If)
assert isinstance(guard.body[0], ast.Expr)
assert isinstance(guard.body[0].value, ast.Call) and isinstance(guard.body[0].value.func, ast.Name)
assert guard.body[0].value.func.id == '_require_bound_ledger'
require = read_fn(new[SBOX], '_require_bound_ledger')
assert 'ledger.first_row()' in ast.unparse(require)
assert 'bound.binding.sbox_db_genesis_sha256' in ast.unparse(require)
assert bool([node for node in ast.walk(serve) if isinstance(node, ast.If) and
             ast.unparse(node.test) == 'start_attempted' and 'ledger.stop_run' in ast.unparse(node)])
assert 'if not owners_unretired:' in ast.unparse(read_fn(new[BOOT], 'main'))
assert 'sbx.bootstrap_retirement_unconfirmed(error)' in ast.unparse(read_fn(new[BOOT], 'main'))

ruff_args = ('--config', str(AUTHOR / 'pyproject.toml'), '--no-cache')
for path, contents in new.items():
    assert contents.endswith(b'\n') and b'\r' not in contents
    if path.endswith('.py'):
        compile(contents, path, 'exec', dont_inherit=True)
        for command in (('check',), ('format', '--check')):
            args = (RUFF, *command, *ruff_args, '--stdin-filename', path, '-')
            result = subprocess.run(args, input=contents, capture_output=True)
            assert result.returncode == 0, (path, result.stdout.decode(), result.stderr.decode())
    elif path.endswith('.toml'):
        tomllib.loads(contents.decode())
    elif path.endswith('.json'):
        json.loads(contents)
    print(path, flush=True)

assert len(new) == 46 and len(old) == 46 and set(new) == set(sources)
PRE.mkdir(exist_ok=False)
for path, before in old.items():
    if before is not None:
        write(PRE, path, before)
        assert (PRE / path).read_bytes() == before
        assert git_blob(BASE, path) == blob(before)

patch = b''.join(diff(path, old[path], new[path]) for path in sorted(new))
apply_git(patch, PRE, True)
apply_git(patch, PRE, False)
assert all((PRE / path).read_bytes() == data for path, data in new.items())

latest = subprocess.check_output(('git', '--no-optional-locks', 'rev-parse', 'HEAD'),
                                  cwd=RECIPIENT).decode().strip()
escalated = [path for path, before in old.items() if raw(latest, path, absent_ok=True) != before]
initial['candidate'] = 'Complete isolated P9 Charter native producer review successor. Runtime and build unrun.'
initial['predecessor'] = {'frozen_source_patch': pin(raw_patch), 'frozen_manifest': pin(raw_manifest)}
initial['actual_live_recipient_at_compose'] = latest
initial['actual_live_recipient_source_overlaps_needing_owner_resolution'] = escalated
initial['source_patch'] = pin(patch)
initial['apply_check'] = {'code': 0, 'stderr': [], 'scope': 'fresh excluded source-only raw ffcc preimage',
                          'exact_applied_bytes': True}
initial['frozen_temporary_projection'] = str(PRE)
initial['validation'] = [
    'All 46 actual raw source preimages and candidate SHA256 checked',
    'All changed Python compile and Ruff lint/format clean',
    'Fresh exact preimage git apply --check and byte-for-byte apply both PASS',
    'Retained predecessor source imports and ownership boundaries; revised imports refer to original SafeBox SystemClock and same-module typed physical debt',
    'Publisher v1/v2/v3 policy literal data matches exact untouched P9 consumer; v3 publishes charter.get without stream.session',
    'Actual reopened Ledger row 1 bound before journal setup/start/account/Guard; no stop row for refused unopened run',
    'Existing bounds of native accept/pending/live retirement retained via SystemClock; actual non-quiescence propagates across outer bootstrap without closing shared owners/intake',
    'Verifier four approved blocks cover actual frozen 26 router files, six new baked destinations, three real release artifacts, and two pre-existing Dockerignore exceptions',
]
initial['review_successor_scope'] = {
    'modified_predecessor_paths': list(updates),
    'new_existing_checker_path': CHECKS,
    'direct_fixtures': test_paths,
    'unchanged_predecessor_candidate_files': len(new) - len(updates) - 3,
    'public_test_patch_preimages': pin(test_pin_file),
    'published_exact_extended_policy_bytes': pin(channel_body),
    'held_exact_consumer': {CHANNEL: pin(raw(BASE, CHANNEL))},
    'unchanged_image_producer_inputs': {path: pin(new[path]) for path in (ROUTER, DOCKERFILE, DOCKERIGNORE)},
}
initial['remaining_owner_controls']['strict_image_receipt'] = (
    'Matching four checker scope blocks and paired public fixtures are in this successor. Owner adoption and Linux qualification pending.')
initial['remaining_owner_controls']['production_manifest'] = (
    'P9 owner must merge approved current FILE rows with live FINAL table; exact candidate SHA256 for every changed SafeBox source listed separately. No source adoption yet.')
initial['runtime'] = 'UNRUN'
initial['image_build'] = 'UNRUN'
initial['related_owner_leases'] = ('test_image_context.py rows are prepared direct fixture-only content for P9 claim; '
                                  'live adoption reserved to P9. For any live path overlap, apply bounded hunks preserving owner work.')

manifest = (json.dumps(initial, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode()
assert not FINAL.exists()
FINAL.mkdir(exist_ok=False)
write(FINAL, 'source.patch', patch)
write(FINAL, 'manifest.json', manifest)
assert (FROZEN / 'source.patch').read_bytes() == raw_patch
assert (FROZEN / 'manifest.json').read_bytes() == raw_manifest
print(json.dumps({'source_files': len(new), 'source_patch': pin(patch), 'manifest': pin(manifest),
                  'actual_live_overlap_paths': escalated, 'v3_policy_raw': pin(channel_body),
                  'updated_owner_manifest_rows': {p: sources[p]['candidate'] for p in updates},
                  'apply': 'PASS', 'frozen': str(FINAL)}))

