"""Root private Native201 preparation: unchanged new safety pair, precontent metadata fence. Prepared only; execution requires Root review and safe default-history qualification."""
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
assert expected_count in {2487, 2488, 2492, 2495, 2497, 2498, 2499, 2501, 2503, 2504, 2511, 2512, 2513, 2539, 2542, 2543, 2544, 2546, 2551, 2564, 2566, 2579, 2582, 2583, 2584}
N = extended_io(R / evidence_rel, R / '.cache/p6-full-closure')
F = R / '.claude/worktrees' / work_name
PREPARATION = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/shared-tool-identity-refusal-20261117/provenance-audit-v1/private-current-pg-preparation-v1'
T = PREPARATION / 'tools/pregate.py'
H = T.with_name('self_oracle_guard.py')
TSHA = '42f09de2ed39fcfc74b8e9bc51a6e4c424839bcb1abd65dec5f89db8a07d2ae9'
HSHA = 'd01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58'
assert (HEAD, TREE, expected_count) == ('c5028d2cc45e417cda3f160e72505b688f371681', '0ba4f7ef7c76b58504d30d04e0dcc36dfddb6159', 2546)
assert N == extended_io(PREPARATION / 'actual-current-pg-v2', R / '.cache/p6-full-closure')
assert work_name == 'p6-native-source3-current-safe-input-pg-oracle'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def pair_identity():
    assert sha(T.read_bytes()) == TSHA
    assert sha(H.read_bytes()) == HSHA


def root_git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env)


def metadata_rows(raw):
    assert raw.endswith(b'\0') and b'\0\0' not in raw
    rows, folded = {}, set()
    for record in raw[:-1].split(b'\0'):
        meta, name_raw = record.split(b'\t', 1)
        mode, kind, oid = meta.decode('ascii').split()
        name = name_raw.decode('utf-8')
        parts = name.split('/')
        assert mode in ('100644', '100755') and kind == 'blob'
        assert re.fullmatch('[0-9a-f]{40}', oid)
        assert name and all(part not in ('', '.', '..') for part in parts)
        assert not any(c in name for c in ('\\', ':', '\r', '\n'))
        assert name not in rows and name.casefold() not in folded
        rows[name] = {'mode': mode, 'git_blob': oid}
        folded.add(name.casefold())
    return rows


def precontent_metadata():
    # Metadata only: no cat-file/show/archive/status/checkout/source stat here.
    assert root_git('rev-parse', HEAD + '^{tree}').decode().strip() == TREE
    target_raw = root_git('ls-tree', '-r', '-z', HEAD)
    target = metadata_rows(target_raw)
    assert len(target) == expected_count
    default_ref = root_git('rev-parse', 'origin/main').decode().strip()
    base = root_git('merge-base', 'origin/main', HEAD).decode().strip()
    base_raw = root_git('ls-tree', '-r', '-z', base)
    base_rows = metadata_rows(base_raw)
    history = root_git('log', '--raw', '--no-abbrev', '--format=', base + '..' + HEAD)
    refused = []
    for source, rows in [('target', target), ('default_merge_base', base_rows)]:
        for name, item in rows.items():
            if name.rsplit('/', 1)[-1].casefold() == 'bootstrap.toml' or item['git_blob'] == OID:
                refused.append({'source': source, 'name': name, 'git_blob': item['git_blob']})
    # Default step 5b requests prior OIDs, including removed/replaced aliases.
    for line in history.decode('utf-8').splitlines():
        if not line.startswith(':'):
            continue
        meta, separator, name = line.partition('\t')
        fields = meta.split()
        assert separator and len(fields) >= 5
        assert all(re.fullmatch('[0-9a-f]{40}', value) for value in fields[2:4])
        if OID in fields[2:4] or any(piece.rsplit('/', 1)[-1].casefold() == 'bootstrap.toml' for piece in name.split('\t')):
            refused.append({'source': 'default_history_metadata', 'metadata_row': line})
    return {'head': HEAD, 'tree': TREE, 'count': expected_count, 'default_origin_main': default_ref, 'default_merge_base': base, 'target_metadata_sha256': sha(target_raw), 'base_metadata_sha256': sha(base_raw), 'history_metadata_sha256': sha(history), 'refused': refused, 'no_protected_content_access': True}


pair_identity()
assert not N.exists() and not F.exists()
metadata = precontent_metadata()
if metadata['refused']:
    refusal = PREPARATION / 'PRELAUNCH_METADATA_REFUSAL.json'
    with refusal.open('x', encoding='utf-8') as stream:
        json.dump({'status': 'REFUSED_BEFORE_MATERIALIZATION_OR_PG', 'metadata': metadata}, stream, indent=2)
        stream.write('\n')
    raise SystemExit('Refused: default source/history includes a denied name or OID; no worktree or PG launched')
N.mkdir()
(N / 'PRECONTENT_METADATA.json').write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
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
    assert (PROTECTED in entries) is (expected_count in {2564, 2566, 2579, 2582, 2583, 2584})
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
    pair_identity()
    assert root_git('rev-parse', 'origin/main').decode().strip() == metadata['default_origin_main']
    assert precontent_metadata() == metadata
    return {'head': HEAD, 'tree': TREE, 'git_metadata_count': len(entries), 'physical_included_count': physical_count, 'protected_NAME': PROTECTED if PROTECTED in entries else None, 'protected_physical': 'UNREAD_UNQUALIFIED_NO_HASH_CREDIT' if PROTECTED in entries else None, 'files': rows, 'pregate_sha256': TSHA, 'self_oracle_helper_sha256': HSHA, 'public_scope_clean': True, 'detached': True, 'git_optional_locks': '0'}

before = capture()
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'tree': TREE, 'worktree': str(F), 'tool_sha256': TSHA, 'helper_sha256': HSHA, 'mode': 'CURRENT_PRIVATE_EXACT_PAIR_DEFAULT_FULL_AFFECTED_NO_OVERRIDES', 'status': 'RUNNING_STATIC_ONLY_NO_TESTS_NATIVE_BUILD', 'protected_physical': before['protected_physical']}, indent=2) + '\n', encoding='utf-8')
print('CURRENT_SOURCE_DEFAULT_PG_RUNNING', HEAD, flush=True)
with (N / 'PREGATE.stdout.log').open('xb') as out, (N / 'PREGATE.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(T), str(F)], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'pregate_pid': child.pid}, indent=2) + '\n', encoding='utf-8')
    code = child.wait()
after = capture()
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
stdout = (N / 'PREGATE.stdout.log').read_text(encoding='utf-8')
affected = [json.loads(line.removeprefix('PREGATE-AFFECTED ')) for line in stdout.splitlines() if line.startswith('PREGATE-AFFECTED ')]
result = {'head': HEAD, 'tree': TREE, 'worktree': str(F), 'exit': code, 'included_RAW_and_all_metadata_before_after_exact': before == after, 'git_metadata_count': expected_count, 'physical_included_count': before['physical_included_count'], 'protected_physical': before['protected_physical'], 'tool_sha256': TSHA, 'helper_sha256': HSHA, 'stdout_sha256': sha((N / 'PREGATE.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'PREGATE.stderr.log').read_bytes()), 'before_sha256': sha((N / 'BEFORE.json').read_bytes()), 'after_sha256': sha((N / 'AFTER.json').read_bytes()), 'actual_affected_paths': affected[-1] if affected else [], 'status': 'TERMINAL_STATIC_ONLY_NO_RUNTIME_READY_OR_PHASE_ACCEPTANCE'}
(N / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('CURRENT_SOURCE_DEFAULT_PG_TERMINAL', json.dumps({key: result[key] for key in ['head', 'exit', 'included_RAW_and_all_metadata_before_after_exact', 'physical_included_count']}), 'affected', len(result['actual_affected_paths']), flush=True)
print(stdout[-1000:])
print((N / 'PREGATE.stderr.log').read_text(encoding='utf-8')[-1000:])
assert before == after
raise SystemExit(code)
