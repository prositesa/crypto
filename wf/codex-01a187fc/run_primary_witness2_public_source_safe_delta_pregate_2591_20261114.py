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
assert HEAD == "22fd5117aa7d041147ad07dfd6af647694238e27" and TREE == "172532ca288feeb2ef04b77f047c26b6ace7f31c" and expected_count == 2591
assert expected_count in {2487, 2488, 2497, 2512, 2564, 2566, 2579, 2582, 2583, 2584, 2587, 2588, 2589, 2591}
N = extended_io(R / evidence_rel, R / '.cache/p6-full-closure')
F = R / '.claude/worktrees' / work_name
T = R / '_wf/codex-01a187fc/pregate_public_source_safe_r3_candidate_20261114.py'
TSHA = '8c6ff00bde9f8059eaf5806725433d9d02d1cf862634bf95fce0b58686f111bc'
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
# Exact changed2 qualification from actual public-safe source6 PG, no runtime GREEN credit.
BASE_HEAD = 'a618140d2328c24efea4d1c5e31164d294a61b30'
BASE_PG_REL = '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/current-custody5-delta-pregate-r16-1'
BASE_PG_SHA = '27dbc62105b1919af9d7e7a7f66a81574573df79e3080dd5954b4e3ab916d21c'
ORIGINAL_TOOL_SHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
OLD_TARGETS = {'src/trader/risk/paper_prepared.py': '718e2ca3b9345e119a1c2ea9cced1ab9fd52049adad56914013f44b8a9818fae', 'tests/unit/risk/test_native_paper_prepared_entry.py': '566addc53fbb9033b9f9403b75e762533ef5aca6294f1099dc29b31d558ecbcb'}
NEW_TARGETS = {'src/trader/risk/paper_prepared.py': 'ab6d7cd6380f56e14354a15d5f307babd0f943e98a36c823cd4c035c985469c7', 'tests/unit/risk/test_native_paper_prepared_entry.py': 'adbedbf715859da3de83bd9c6f52742ee423f1c5f1ed499ee65c086f7a93a561'}
REQUIRED_AFFECTED = ['tests/architecture']
ACTOR = 'tests/unit/service/test_native_paper_order_records.py'
ACTOR_SHA = '389621347e101ee9539aae31a73f37485f8cdc4ddf0e92565fb17e4faff8ae53'
BASE_P = extended_io(R / BASE_PG_REL, R / '.cache/p6-full-closure')
base_result_bytes = (BASE_P / 'RESULT.json').read_bytes()
assert sha(base_result_bytes) == BASE_PG_SHA
base_result = json.loads(base_result_bytes)
assert base_result['head'] == BASE_HEAD and base_result['exit'] == 0
assert base_result['included_RAW_and_all_metadata_before_after_exact']
assert base_result['git_metadata_count'] == 2591 and base_result['physical_included_count'] == 2590
assert base_result['tool_sha256'] == TSHA
assert base_result['scope'] == 'PUBLIC_SOURCE_SAFE_DELTA_STATIC_DIAGNOSTIC_NOT_WHOLE_GATE'
assert base_result['required_affected_obligations_present'] is True
assert base_result['affected_runtime_status'] == 'UNRUN_ROOT_OWNED_REQUIRED_BEFORE_FULL_GATE'
base_after_bytes = (BASE_P / 'AFTER.json').read_bytes()
assert sha(base_after_bytes) == base_result['after_sha256']
assert sha((BASE_P / 'BEFORE.json').read_bytes()) == base_result['before_sha256']
base_after = json.loads(base_after_bytes)
assert base_after == json.loads((BASE_P / 'BEFORE.json').read_bytes())
assert base_after['head'] == BASE_HEAD and base_after['pregate_sha256'] == TSHA
assert before['files'].keys() == base_after['files'].keys()
assert set(OLD_TARGETS) == set(NEW_TARGETS) and len(NEW_TARGETS) == 2
for name, expected in OLD_TARGETS.items():
    assert base_after['files'][name]['sha256'] == expected, name
    assert before['files'][name]['sha256'] == NEW_TARGETS[name], name
assert before['files'][ACTOR]['sha256'] == base_after['files'][ACTOR]['sha256'] == ACTOR_SHA
base_mapping_bytes = (BASE_P / 'REUSED_QUALIFIED_PG_INPUT_MAPPING.json').read_bytes()
assert sha(base_mapping_bytes) == base_result['reused_qualified_pg_input_mapping_sha256'] == '5d223ff596569fc96cc473e3af265964957f2a4f88f4529f4bd32740d9c289ec'
base_mapping = json.loads(base_mapping_bytes)
assert base_mapping['unchanged_code_config_exact'] and base_mapping['no_skip_override_flags']
assert base_mapping['safe_tool_sha256'] == TSHA
assert base_mapping['base_head'] == '191a30d05ae35e36a789d83f4f87a6b187c021ca'
assert base_mapping['base_result_sha256'] == '14b8f0cef90d75cf10408d8d18c722eead684df9a4a8ebc0bd529eb8c87b97a7'
# Actual runtime on BASE_HEAD was collection RED (0 tests), never reused as runtime acceptance.
delta_names = sorted(name for name in before['files'] if before['files'][name] != base_after['files'][name])
assert set(NEW_TARGETS) <= set(delta_names)
doc_names = [name for name in delta_names if name not in NEW_TARGETS]
assert all(name.endswith('.md') for name in doc_names), doc_names
code_config_names = sorted(name for name in before['files'] if name not in NEW_TARGETS and not name.endswith('.md'))
assert all(before['files'][name] == base_after['files'][name] for name in code_config_names)
delta_mapping = {
    'base_head': BASE_HEAD, 'base_result_sha256': BASE_PG_SHA,
    'base_after_sha256': base_result['after_sha256'], 'base_actual_affected_count': len(base_result['actual_affected_paths']),
    'unchanged_code_config_names': code_config_names, 'unchanged_code_config_exact': True,
    'changed_source_only': sorted(NEW_TARGETS),
    'changed_rows': {name: {'before': base_after['files'][name], 'after': before['files'][name]} for name in delta_names},
    'docs_delta_names': doc_names, 'scope': 'PUBLIC_SOURCE_SAFE_DELTA_STATIC_DIAGNOSTIC_NOT_WHOLE_GATE',
    'safe_tool_sha256': TSHA, 'original_tool_sha256': ORIGINAL_TOOL_SHA,
    'tool_kind': 'NARROW_PUBLIC_SOURCE_SAFE_REVISION_NOT_EXECUTED_ORIGINAL3DA9',
    'default_base': BASE_HEAD, 'no_skip_override_flags': True,
    'base_scope': base_result['scope'], 'base_is_fresh_full_gate': False,
    'base_delta_mapping_sha256': sha(base_mapping_bytes), 'prior_delta_mapping_sha256': base_mapping['prior_delta_mapping_sha256'],
    'original_full_pg_head': base_mapping['original_full_pg_head'], 'original_full_pg_result_sha256': base_mapping['original_full_pg_result_sha256'],
    'unchanged_actor_sha256': ACTOR_SHA, 'required_affected_obligations': REQUIRED_AFFECTED,
    'affected_runtime_status': 'UNRUN_ROOT_OWNED_REQUIRED_BEFORE_FULL_GATE',
    'protected_qualification': 'NAME/OID_METADATA_ONLY_UNREAD_CONTENT_BASE_HISTORY_EXCLUDED_NO_HASH_CREDIT',
    'old3da9_unread_capture_credit': 'CAPTURE_ROUTINE_ONLY_NOT_A_WHOLE_TOOL_PROTECTED_READ_PROOF',
}
(N / 'REUSED_QUALIFIED_PG_INPUT_MAPPING.json').write_text(json.dumps(delta_mapping, indent=2) + '\n', encoding='utf-8')
delta_mapping_sha256 = sha((N / 'REUSED_QUALIFIED_PG_INPUT_MAPPING.json').read_bytes())
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'tree': TREE, 'worktree': str(F), 'tool_sha256': TSHA, 'original_tool_sha256': ORIGINAL_TOOL_SHA, 'mode': 'PUBLIC_SOURCE_SAFE_REVISION_FROM3DA9_DEFAULT_BASEA618_DELTA_NO_SKIP_OVERRIDES', 'base': BASE_HEAD, 'reused_qualified_pg_input_mapping_sha256': delta_mapping_sha256, 'required_affected_obligations': REQUIRED_AFFECTED, 'status': 'RUNNING_STATIC_ONLY_NO_TESTS_NATIVE_BUILD', 'protected_physical': before['protected_physical'], 'protected_tool_scope': delta_mapping['protected_qualification']}, indent=2) + '\n', encoding='utf-8')
print('CURRENT_PUBLIC_SOURCE_SAFE_PG_RUNNING', HEAD, flush=True)
with (N / 'PREGATE.stdout.log').open('xb') as out, (N / 'PREGATE.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(T), str(F), '--base', BASE_HEAD], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'pregate_pid': child.pid}, indent=2) + '\n', encoding='utf-8')
    code = child.wait()
after = capture()
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
stdout = (N / 'PREGATE.stdout.log').read_text(encoding='utf-8')
affected = [json.loads(line.removeprefix('PREGATE-AFFECTED ')) for line in stdout.splitlines() if line.startswith('PREGATE-AFFECTED ')]
affected_paths = affected[-1] if affected else []
obligations_present = all(name in affected_paths for name in REQUIRED_AFFECTED)
qualified_code = code if code != 0 else (0 if obligations_present else 1)
result = {'head': HEAD, 'tree': TREE, 'worktree': str(F), 'exit': qualified_code, 'pregate_process_exit': code, 'included_RAW_and_all_metadata_before_after_exact': before == after, 'git_metadata_count': expected_count, 'physical_included_count': before['physical_included_count'], 'protected_physical': before['protected_physical'], 'protected_tool_scope': delta_mapping['protected_qualification'], 'tool_sha256': TSHA, 'original_tool_sha256': ORIGINAL_TOOL_SHA, 'tool_kind': delta_mapping['tool_kind'], 'stdout_sha256': sha((N / 'PREGATE.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'PREGATE.stderr.log').read_bytes()), 'before_sha256': sha((N / 'BEFORE.json').read_bytes()), 'after_sha256': sha((N / 'AFTER.json').read_bytes()), 'actual_affected_paths': affected_paths, 'required_affected_obligations': REQUIRED_AFFECTED, 'required_affected_obligations_present': obligations_present, 'affected_runtime_status': delta_mapping['affected_runtime_status'], 'base': BASE_HEAD, 'reused_qualified_pg_input_mapping_sha256': delta_mapping_sha256, 'scope': delta_mapping['scope'], 'status': 'TERMINAL_STATIC_ONLY_NO_RUNTIME_READY_OR_PHASE_ACCEPTANCE'}
(N / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('CURRENT_PUBLIC_SOURCE_SAFE_PG_TERMINAL', json.dumps({key: result[key] for key in ['head', 'exit', 'included_RAW_and_all_metadata_before_after_exact', 'physical_included_count']}), 'affected', len(affected_paths), flush=True)
print(stdout[-1000:])
print((N / 'PREGATE.stderr.log').read_text(encoding='utf-8')[-1000:])
assert before == after
assert sha((BASE_P / 'RESULT.json').read_bytes()) == BASE_PG_SHA
assert sha((BASE_P / 'AFTER.json').read_bytes()) == base_result['after_sha256']
assert sha((BASE_P / 'REUSED_QUALIFIED_PG_INPUT_MAPPING.json').read_bytes()) == sha(base_mapping_bytes)
raise SystemExit(qualified_code)
