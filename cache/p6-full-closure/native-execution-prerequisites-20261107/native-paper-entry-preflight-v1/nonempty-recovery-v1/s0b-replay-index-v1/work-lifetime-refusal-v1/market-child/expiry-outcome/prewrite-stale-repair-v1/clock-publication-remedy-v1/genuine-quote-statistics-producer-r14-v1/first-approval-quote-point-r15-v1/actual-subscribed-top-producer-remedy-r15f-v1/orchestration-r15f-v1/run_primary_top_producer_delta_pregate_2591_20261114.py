"""Root orchestration only: exact frozen input and the unchanged canonical pre-gate."""
from pathlib import Path
import hashlib
import json
import os
import re
import stat
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')

def extended_io(path, root=R / '.cache'):
    raw = str(path)
    if raw.startswith('\\\\?\\'):
        raw = raw[4:]
    normal = Path(raw)
    assert root.is_absolute() and root.is_relative_to(R) and '..' not in root.parts
    assert normal.is_absolute() and normal.is_relative_to(root) and '..' not in normal.parts
    return Path('\\\\?\\' + str(normal)) if sys.platform == 'win32' else normal

assert len(sys.argv) == 6
HEAD, TREE, count_text, evidence_rel, work_name = sys.argv[1:]
assert re.fullmatch('[0-9a-f]{40}', HEAD) and re.fullmatch('[0-9a-f]{40}', TREE)
assert re.fullmatch('[a-z0-9-]+', work_name)
expected_count = int(count_text)
assert expected_count in {2487, 2488, 2497, 2512, 2564, 2566, 2579, 2582, 2583, 2584, 2587, 2588, 2589, 2591}
N = extended_io(R / evidence_rel, R / '.cache/p6-full-closure')
F = R / '.claude/worktrees' / work_name
T = R / '_wf/claude-85437152/pregate.py'
TSHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert sha(T.read_bytes()) == TSHA and not N.exists() and not F.exists()
N.mkdir()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), HEAD], cwd=R, env=env, check=True, stdout=subprocess.DEVNULL)

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env)

def capture():
    assert git('rev-parse', 'HEAD').decode().strip() == HEAD
    assert git('rev-parse', 'HEAD^{tree}').decode().strip() == TREE
    assert not git('branch', '--show-current').strip()
    assert git('rev-parse', '--show-object-format').strip() == b'sha1'
    # Public physical cleanliness only; protected physical content obtains no credit.
    public_status = git('status', '--porcelain', '--', '.', ':(exclude)' + PROTECTED)
    assert not public_status
    entries = {}
    for value in git('ls-tree', '-r', '-z', HEAD).split(b'\0'):
        if not value:
            continue
        meta, name = value.split(b'\t', 1)
        mode, kind, oid = meta.decode('ascii').split()
        assert kind == 'blob' and mode in ('100644', '100755')
        entries[name.decode('utf-8')] = {'mode': mode, 'git_blob': oid}
    index = {}
    for value in git('ls-files', '--stage', '-z').split(b'\0'):
        if not value:
            continue
        meta, name = value.split(b'\t', 1)
        mode, oid, stage = meta.decode('ascii').split()
        assert stage == '0'
        index[name.decode('utf-8')] = {'mode': mode, 'git_blob': oid}
    assert entries == index and len(entries) == expected_count
    assert (PROTECTED in entries) is (expected_count in {2564, 2566, 2579, 2582, 2583, 2584, 2587, 2588, 2589, 2591})
    rows = {}
    for name, item in entries.items():
        if name == PROTECTED:
            assert item['git_blob'] == OID
            rows[name] = {**item, 'physical_status': 'UNREAD_UNQUALIFIED_NO_HASH_CREDIT'}
            continue
        path = F / name
        assert path.resolve().is_relative_to(F.resolve()) and stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink(), name
        raw = path.read_bytes()
        assert hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest() == item['git_blob'], name
        rows[name] = {**item, 'bytes': len(raw), 'sha256': sha(raw), 'physical_status': 'RAW_MATCHES_GIT_BLOB'}
    physical_count = sum(item['physical_status'] == 'RAW_MATCHES_GIT_BLOB' for item in rows.values())
    assert physical_count == expected_count - int(PROTECTED in entries)
    assert sha(T.read_bytes()) == TSHA
    return {'head': HEAD, 'tree': TREE, 'git_metadata_count': len(entries), 'physical_included_count': physical_count, 'protected_NAME': PROTECTED if PROTECTED in entries else None, 'protected_physical': 'UNREAD_UNQUALIFIED_NO_HASH_CREDIT' if PROTECTED in entries else None, 'files': rows, 'pregate_sha256': TSHA, 'public_scope_clean': True, 'detached': True, 'git_optional_locks': '0'}

before = capture()
# Exact previously GREEN qualified DELTA pre-gate, chained to original full f041 evidence.
BASE_HEAD = '76b8a3897e391d6dfe04ed10eddd2bf3c91ccbe6'
BASE_PG_REL = '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/current-gate-facts-delta-pregate-r15-5'
BASE_PG_SHA = '942a22a1a483557da508b7bfaca568dc531d06937ed1dd1e820426afa8d4d182'
TARGET = 'tests/unit/service/test_native_paper_order_records.py'
OLD_TARGET_SHA = '73dff9faa282d018fdf5c7672ac0400ba687ee6b78a6fd2aef4ca9397c5d0925'
NEW_TARGET_SHA = '4ebb59721a9726d4492432c9f341871096484d10b5c5b4a1b0de746139476408'
BASE_P = extended_io(R / BASE_PG_REL, R / '.cache/p6-full-closure')
base_result_bytes = (BASE_P / 'RESULT.json').read_bytes()
assert sha(base_result_bytes) == BASE_PG_SHA
base_result = json.loads(base_result_bytes)
assert base_result['head'] == BASE_HEAD and base_result['exit'] == 0
assert base_result['included_RAW_and_all_metadata_before_after_exact']
assert base_result['git_metadata_count'] == 2591 and base_result['physical_included_count'] == 2590
base_after_bytes = (BASE_P / 'AFTER.json').read_bytes()
assert sha(base_after_bytes) == base_result['after_sha256']
assert sha((BASE_P / 'BEFORE.json').read_bytes()) == base_result['before_sha256']
base_after = json.loads(base_after_bytes)
assert base_after == json.loads((BASE_P / 'BEFORE.json').read_bytes())
assert base_after['head'] == BASE_HEAD and base_after['pregate_sha256'] == TSHA
assert before['files'].keys() == base_after['files'].keys()
assert base_after['files'][TARGET]['sha256'] == OLD_TARGET_SHA
assert before['files'][TARGET]['sha256'] == NEW_TARGET_SHA

# Source1 and the prior qualified DELTA chain remain exact; no fresh full-gate credit.
SOURCE1 = 'tests/unit/service/test_native_paper_primary_effect_receiver.py'
assert before['files'][SOURCE1]['sha256'] == base_after['files'][SOURCE1]['sha256'] == 'fa40af7dc5289d73dd0a96dc9b519d677043e8c6e4c0b982afdcb9dc3b54235e'
assert base_result['scope'] == 'DELTA_STATIC_DIAGNOSTIC_NOT_WHOLE_GATE'
assert base_result['base'] == 'f04169e4ff5e42d404f19519897ec36c8a9c34fb'
prior_mapping_bytes = (BASE_P / 'REUSED_FULL_PG_INPUT_MAPPING.json').read_bytes()
assert sha(prior_mapping_bytes) == base_result['reused_full_pg_input_mapping_sha256'] == '9df157361c2ce8bd9a0233cdddd19b9820d99d310dc8d99060c9847c7eba67b4'
prior_mapping = json.loads(prior_mapping_bytes)
assert prior_mapping['unchanged_code_config_exact'] and prior_mapping['no_skip_override_flags']
assert prior_mapping['base_head'] == base_result['base']
assert prior_mapping['base_result_sha256'] == 'f7e7b8f62f042a11c0f9d53990237f11035b4e2a54a191e5bfad883c774d17a4'
full_pg = extended_io(R / BASE_PG_REL.replace('current-gate-facts-delta-pregate-r15-5', 'current-retry-exception-pregate-r15-2'), R / '.cache/p6-full-closure')
full_result_bytes = (full_pg / 'RESULT.json').read_bytes()
assert sha(full_result_bytes) == prior_mapping['base_result_sha256']
full_result = json.loads(full_result_bytes)
assert full_result['head'] == prior_mapping['base_head'] and full_result['exit'] == 0
assert full_result['included_RAW_and_all_metadata_before_after_exact']
assert full_result['git_metadata_count'] == 2591 and full_result['physical_included_count'] == 2590
assert sha((full_pg / 'AFTER.json').read_bytes()) == prior_mapping['base_after_sha256'] == full_result['after_sha256']
assert sha((full_pg / 'BEFORE.json').read_bytes()) == full_result['before_sha256']
delta_names = sorted(name for name in before['files'] if before['files'][name] != base_after['files'][name])
assert TARGET in delta_names
doc_names = [name for name in delta_names if name != TARGET]
assert all(name.endswith('.md') for name in doc_names), doc_names
code_config_names = sorted(name for name in before['files'] if name != TARGET and not name.endswith('.md'))
assert all(before['files'][name] == base_after['files'][name] for name in code_config_names)
delta_mapping = {
    'base_head': BASE_HEAD, 'base_result_sha256': BASE_PG_SHA,
    'base_after_sha256': base_result['after_sha256'], 'base_actual_affected_count': len(base_result['actual_affected_paths']),
    'unchanged_code_config_names': code_config_names,
    'unchanged_code_config_exact': True, 'changed_source_only': TARGET,
    'changed_rows': {name: {'before': base_after['files'][name], 'after': before['files'][name]} for name in delta_names},
    'docs_delta_names': doc_names, 'scope': 'DELTA_STATIC_DIAGNOSTIC_NOT_WHOLE_GATE',
    'canonical_default_base': BASE_HEAD, 'no_skip_override_flags': True,
    'base_scope': base_result['scope'], 'base_is_fresh_full_gate': False,
    'prior_delta_mapping_sha256': sha(prior_mapping_bytes),
    'original_full_pg_head': full_result['head'], 'original_full_pg_result_sha256': sha(full_result_bytes),
    'unchanged_Source1_sha256': before['files'][SOURCE1]['sha256'],
}
(N / 'REUSED_QUALIFIED_PG_INPUT_MAPPING.json').write_text(json.dumps(delta_mapping, indent=2) + '\n', encoding='utf-8')
delta_mapping_sha256 = sha((N / 'REUSED_QUALIFIED_PG_INPUT_MAPPING.json').read_bytes())

(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'tree': TREE, 'worktree': str(F), 'tool_sha256': TSHA, 'mode': 'CANONICAL_DEFAULT_BASE_76B8_CHAINED_DELTA_DIAGNOSTIC_NO_SKIP_OVERRIDES', 'base': BASE_HEAD, 'reused_qualified_pg_input_mapping_sha256': delta_mapping_sha256, 'status': 'RUNNING_STATIC_ONLY_NO_TESTS_NATIVE_BUILD', 'protected_physical': before['protected_physical']}, indent=2) + '\n', encoding='utf-8')
print('CURRENT_SOURCE_DEFAULT_PG_RUNNING', HEAD, flush=True)
with (N / 'PREGATE.stdout.log').open('xb') as out, (N / 'PREGATE.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(T), str(F), '--base', BASE_HEAD], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'pregate_pid': child.pid}, indent=2) + '\n', encoding='utf-8')
    code = child.wait()
after = capture()
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
stdout = (N / 'PREGATE.stdout.log').read_text(encoding='utf-8')
affected = [json.loads(line.removeprefix('PREGATE-AFFECTED ')) for line in stdout.splitlines() if line.startswith('PREGATE-AFFECTED ')]
result = {'head': HEAD, 'tree': TREE, 'worktree': str(F), 'exit': code, 'included_RAW_and_all_metadata_before_after_exact': before == after, 'git_metadata_count': expected_count, 'physical_included_count': before['physical_included_count'], 'protected_physical': before['protected_physical'], 'tool_sha256': TSHA, 'stdout_sha256': sha((N / 'PREGATE.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'PREGATE.stderr.log').read_bytes()), 'before_sha256': sha((N / 'BEFORE.json').read_bytes()), 'after_sha256': sha((N / 'AFTER.json').read_bytes()), 'actual_affected_paths': affected[-1] if affected else [], 'base': BASE_HEAD, 'reused_qualified_pg_input_mapping_sha256': delta_mapping_sha256, 'scope': 'DELTA_STATIC_DIAGNOSTIC_NOT_WHOLE_GATE', 'status': 'TERMINAL_STATIC_ONLY_NO_RUNTIME_READY_OR_PHASE_ACCEPTANCE'}
(N / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('CURRENT_SOURCE_DEFAULT_PG_TERMINAL', json.dumps({key: result[key] for key in ['head', 'exit', 'included_RAW_and_all_metadata_before_after_exact', 'physical_included_count']}), 'affected', len(result['actual_affected_paths']), flush=True)
print(stdout[-1000:])
print((N / 'PREGATE.stderr.log').read_text(encoding='utf-8')[-1000:])
assert before == after
assert sha((BASE_P / 'RESULT.json').read_bytes()) == BASE_PG_SHA
assert sha((BASE_P / 'AFTER.json').read_bytes()) == base_result['after_sha256']
assert sha((BASE_P / 'REUSED_FULL_PG_INPUT_MAPPING.json').read_bytes()) == sha(prior_mapping_bytes)
assert sha((full_pg / 'RESULT.json').read_bytes()) == sha(full_result_bytes)
raise SystemExit(code)
