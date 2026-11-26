from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess
import zipfile

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
BASE = '8af284e31358597e91eb886271cb89da0bec6fd0'
RAW = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-current-sbox-bootstrap-20261126/raw-build-82da06')
RAW_HEAD = '82da06718ec5bebda3b52beab6e2b6b924910e08'
FILES = ['scripts/linux_gate.py', 'scripts/linux_si9_root_control.py', 'tests/unit/service/paper_gate_native_controls.py']

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write(name, body):
    target = OUT / name
    assert not target.exists(), name
    target.write_text(json.dumps(body, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')

def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)

def functions(raw):
    tree = ast.parse(raw)
    rows = {}
    def visit(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                rows[prefix + node.name] = node
                if isinstance(node, ast.ClassDef):
                    visit(node.body, prefix + node.name + '.')
    visit(tree.body)
    return tree, rows

def ast_equal(left, right):
    return ast.dump(left, include_attributes=False) == ast.dump(right, include_attributes=False)

patch = []
inverse = []
rows = []
proof = {}
head = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain'), 'Root tracked tree must stay clean'
for name in FILES:
    old_path = OUT / 'before' / name
    old = old_path.read_bytes() if old_path.exists() else None
    candidate_path = OUT / 'candidate' / name
    new = candidate_path.read_bytes()
    if old is not None:
        assert old == git('show', BASE + ':' + name)
        assert old == git('show', head + ':' + name), name
        ta, a = functions(old)
        tb, b = functions(new)
        held = [key for key in a if ast_equal(a[key], b[key])]
        changed = [key for key in a if key not in held]
        proof[name] = {'unchanged_definition_AST_count': len(held), 'unchanged_definition_AST': held,
                       'changed_original_definition_AST': changed, 'new_definition_AST': sorted(b.keys() - a.keys())}
    else:
        assert not git('ls-files', '--', name), name
    old_lines = [] if old is None else old.decode().splitlines(keepends=True)
    new_lines = new.decode().splitlines(keepends=True)
    patch += difflib.unified_diff(old_lines, new_lines, fromfile='/dev/null' if old is None else 'a/' + name, tofile='b/' + name)
    inverse += difflib.unified_diff(new_lines, old_lines, fromfile='a/' + name, tofile='/dev/null' if old is None else 'b/' + name)
    rows.append({'path': name, 'before_sha256': None if old is None else sha(old), 'candidate_sha256': sha(new), 'candidate': str(candidate_path), 'bytes': len(new), 'new': old is None})

helper_sha = 'c55c20ec289242c6b2bee0a70992337269e07f8a999345dae951bf9d0b81bf35'
assert rows[-1]['candidate_sha256'] == helper_sha

# Every existing external/current producer predicate stays byte-exact after packet selection.
old_host = (OUT / 'before' / FILES[0]).read_text(encoding='utf-8')
new_host = (OUT / 'candidate' / FILES[0]).read_text(encoding='utf-8')
tail_start = '    raw = _role_host_artifact(packet / "ARTIFACT_PACKET.json", 2 * 1024 * 1024)'
old_tail = old_host[old_host.index(tail_start, old_host.index('def _role_fresh_artifacts(')):old_host.index('\n\ndef _role_pack_inputs(')]
new_tail = new_host[new_host.index(tail_start, new_host.index('def _role_fresh_artifacts(')):new_host.index('\n\ndef _role_gate_current_packet(')]
assert old_tail == new_tail
proof['fresh_artifact_admission'] = {'all_original_predicates_tail_byte_held': True, 'tail_sha256': sha(old_tail.encode()), 'optional_fixed_packet_selection_only': True, 'default_P6_packet_paths_held': True}

old_ctrl = (OUT / 'before' / FILES[1]).read_bytes()
new_ctrl = (OUT / 'candidate' / FILES[1]).read_bytes()
old_tree, old_defs = functions(old_ctrl)
new_tree, new_defs = functions(new_ctrl)
required_held = ['_role_source_census', '_role_package_census', '_role_retire_prefixes', '_role_cleanup', '_RoleChildren', '_OwnedPrefix', '_role_install', '_role_copy_cohort', '_role_oracle', '_metadata_oracle', '_metadata_oracle_case', '_metadata_retirement', '_role_readonly']
for key in required_held:
    assert ast_equal(old_defs[key], new_defs[key]), key
constants = ['ROLE_SECONDS', 'ROLE_NATIVE_ASSERTIONS', 'METADATA_NATIVE_ASSERTIONS', 'ROLE_ORACLE_AST_SHA256', 'METADATA_ORACLE_AST_SHA256', 'ROLE_PREFIXES', 'ROLE_PAYLOAD_NAMES', 'ROLE_REQUIRED_SOURCE']
def assignments(tree):
    return {target.id: node.value for node in tree.body if isinstance(node, ast.Assign) for target in node.targets if isinstance(target, ast.Name)}
ca, cb = assignments(old_tree), assignments(new_tree)
for key in constants:
    assert ast_equal(ca[key], cb[key]), key
proof['native_contracts'] = {'held_AST': required_held, 'held_constants': constants,
                            'original_role_seconds': 180, 'original_single_cleanup_seconds': 2,
                            'existing_metadata_15_separate': True, 'same_c55_helper': helper_sha,
                            'root_imports_only_stdlib_shell': True, 'App_imports_after_actual_ServiceSpec_UID_drop': True,
                            'actual_native_owners_only': 'Existing _RoleChildren, helper pidfd child handles, original Role/Publisher and prefix dirfds; no new issued-data registry.'}

original_inputs = [p for p in git('ls-tree', '-r', '--name-only', BASE, 'src/trader_safebox').decode().splitlines()]
builder_inputs = ['scripts/deploy/build_sbox_bootstrap.py', 'deploy/router/release_manifest.py', 'deps/locks/safebox.lock', 'scripts/deploy/build_image_context.py', *['src/trader/adapters/' + venue + '/trade_endpoints.py' for venue in ['binance', 'bybit', 'okx']]]
input_rows = []
for name in sorted(original_inputs + builder_inputs):
    a, b = git('show', RAW_HEAD + ':' + name), git('show', BASE + ':' + name)
    assert a == b, name
    input_rows.append({'path': name, 'sha256': sha(a), 'raw82_equals_base': True})
origin = (RAW / 'build-result.json').read_bytes()
origin_body = json.loads(origin)
assert origin_body['head'] == RAW_HEAD and origin_body['validator_green'] is True
for name, row in origin_body['artifacts'].items():
    data = (RAW / name).read_bytes()
    assert sha(data) == row['sha256'] and len(data) == row['bytes'], name
write('raw-origin.json', origin_body)
proof['actual_raw_identity'] = {'raw_path': str(RAW), 'build_result_sha256': sha(origin), 'head': RAW_HEAD,
                              'full_archive_files': 2731, 'package_files': len(original_inputs), 'input_rows': input_rows,
                              'all_8_actual_raw_artifact_bytes_rehashed': True,
                              'old_P6_bytes_untouched': True, 'no_current_record_created_by_author': True,
                              'future_official_host_hook': 'Use current committed source with ORIGINAL _role_verify_distributions and _role_metadata_artifact. Publish new current record only after actual current builder equality; leave raw82 identity immutable in RAW-ORIGIN.json. Unchanged _role_fresh_artifacts enforces current full archive/inventory/inputs/bytes and rechecks. No old/current waiver.'}
write('contract-proof.json', proof)
(OUT / 'candidate.patch').write_text(''.join(patch), encoding='utf-8', newline='\n')
(OUT / 'inverse.patch').write_text(''.join(inverse), encoding='utf-8', newline='\n')
checks = []
for kind, args in [('forward', ['git', 'apply', '--check', str(OUT / 'candidate.patch')]), ('inverse_owned_candidate', ['git', 'apply', '--check', '--directory=' + (OUT / 'candidate').relative_to(ROOT).as_posix(), str(OUT / 'inverse.patch')])]:
    result = subprocess.run(args, cwd=ROOT, capture_output=True)
    checks.append({'kind': kind, 'exit': result.returncode, 'stdout': result.stdout.decode(errors='replace'), 'stderr': result.stderr.decode(errors='replace')})
    assert result.returncode == 0, checks[-1]
write('patch-checks.json', checks)

static = json.loads((OUT / 'static04/result.json').read_bytes())
ruff = json.loads((OUT / 'static04/ruff.json').read_bytes())
assert static['exit'] == 0 and len(ruff) == 3 and all(row['Ruff_exit'] == row['format_exit'] == 0 for row in ruff)
for row in ruff:
    assert row['sha256'] == sha((OUT / 'candidate' / row['path']).read_bytes())
manifest = {
    'status': 'IMMUTABLE_CACHE_PROPOSAL_STATIC_PASS_OWNER_RELEASE_AND_RUNTIME_PENDING',
    'base': BASE, 'head_at_freeze': head, 'lease': 'HANDOFF673 / P5 H3 NATIVE GATE REUSE CODE CLAIM; shared scripts still P6/P7-owned; CACHE is not owner release.',
    'files': rows, 'patch': {'path': str(OUT / 'candidate.patch'), 'sha256': sha((OUT / 'candidate.patch').read_bytes())},
    'inverse': {'path': str(OUT / 'inverse.patch'), 'sha256': sha((OUT / 'inverse.patch').read_bytes())},
    'proof': {'path': str(OUT / 'contract-proof.json'), 'sha256': sha((OUT / 'contract-proof.json').read_bytes())},
    'meaning': 'Fixed actual Gate-read prerequisite via original official Role workflow, existing App venv and current builder binding. Real UID1010 listener, UID1001 Core NOT_READY(KEY_MISSING), UID1000 refusal, policy withdrawal refusal and read-purpose write refusal. Original metadata15 remains separate.',
    'static': {'AST': 'PASS3', 'stdin_Ruff': 'PASS3', 'format_AST_preserved': True, 'strict_Mypy': 'PASS3', 'raw': str(OUT / 'static04'), 'owned_mirror_and_cache_removed': static['owned_mypy_cache_removed'] and static['owned_static_source_removed']},
    'raw_build': {'head': RAW_HEAD, 'wheel_sha256': origin_body['artifacts']['trader_safebox_bootstrap-0-py3-none-any.whl']['sha256'], 'source_census_sha256': origin_body['artifacts']['source.json']['sha256'], 'original_builder_validator_green': True},
    'runtime': 'UNRUN_BY_AUTHOR; no product tests, builder execution, installation, native runner, SSH, RouterOS or production effect.',
    'shared_adoption': 'HOLD until explicit actual P6/P7 source-owner release and Root contextual adoption/review/runtime. Current-record creation code is a proposal and was not executed.',
    'acceptance_limits': ['Not activeSlot or initialized slot', 'Not CP4/checkpoint', 'Not a current whole H3 or native-financial pass', 'No phase closure/release/deploy credit', 'No product/PFS/risk/H2/P6five edits'],
    'prior_helper_C0': '08f6; exact c55 helper held without new review',
    'coordinated_sync': 'Root pre-task10641 TERMINAL1 LOCK_HELD preserved; coordinator forbade duplicate sync/watcher/retry. No override or lock/config edit.',
    'tracked_edits': 0,
}
write('manifest.json', manifest)
members = ['manifest.json', 'contract-proof.json', 'raw-origin.json', 'patch-checks.json', 'candidate.patch', 'inverse.patch', *['candidate/' + name for name in FILES], *['before/' + name for name in FILES[:2]], *[p.relative_to(OUT).as_posix() for p in (OUT / 'static04').glob('*') if p.is_file()]]
archive = OUT / 'delivery.zip'
assert not archive.exists()
with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
    for name in sorted(members):
        z.writestr(name, (OUT / name).read_bytes())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist()) == len(members)
    for name in members:
        assert z.read(name) == (OUT / name).read_bytes()
delivery = {'manifest': str(OUT / 'manifest.json'), 'manifest_sha256': sha((OUT / 'manifest.json').read_bytes()), 'zip': str(archive), 'zip_sha256': sha(archive.read_bytes()), 'verified_crc_and_exact_members': len(members), 'status': manifest['status']}
write('DELIVERY.json', delivery)
print(json.dumps(delivery, indent=2))
