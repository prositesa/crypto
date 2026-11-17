"""Root additional current203 fast-tool qualification OPTION; never execute without Root-P5 disposition."""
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
TOOLROOT = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/pregate-next206-fast-fence-v1'
T = TOOLROOT / 'src/pregate.py'
TSHA = 'e64257c0d6a1b8384973b2d5a08c3a18c8e523e223331210d308a805ffbf12d5'
PREP = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/safe-public-bootstrap-template-v1/pg4-fast-prep'
assert (HEAD, TREE, expected_count) == ('0a063a6629feb3bd5148e29b2c4b449602d4a766','51962f2ecfcac8c1abade3054b4c804fa81cff5d',2487)
assert work_name == 'p6-bootstrap203-fast-pg-v1'
assert N == extended_io(PREP / 'actual-pg', R / '.cache/p6-full-closure')
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def tool_identity():
    raw_pins = (PREP / 'TOOL_PINS.json').read_bytes()
    assert sha(raw_pins) == '367430034140721fbc1021d9e95a7f4c266e935217a5371fe46e550459e77bc5'
    pins = json.loads(raw_pins)
    assert str(TOOLROOT) == pins['root']
    for name, expected in pins['files'].items():
        assert sha((TOOLROOT / name).read_bytes()) == expected, name
    assert sha(T.read_bytes()) == TSHA

def root_git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env)

def parse_metadata(raw, index=False):
    assert raw and raw.endswith(b'\0') and b'\0\0' not in raw
    result, folded = {}, set()
    reserved = {'CON','PRN','AUX','NUL','CLOCK$','CONIN$','CONOUT$'} | {'COM'+str(i) for i in range(1,10)} | {'LPT'+str(i) for i in range(1,10)}
    for row in raw[:-1].split(b'\0'):
        fields, name_raw = row.split(b'\t',1)
        a,b,c = fields.decode('ascii').split()
        mode,kind,oid = (a,'blob',b) if index else (a,b,c)
        assert not index or c == '0'
        name = name_raw.decode('utf-8')
        assert re.fullmatch(r'[A-Za-z0-9_./\[\]-]+',name)
        assert all(p not in ('','.','..') and not p.endswith(('.', ' ')) and p.split('.',1)[0].upper() not in reserved for p in name.split('/'))
        assert mode in ('100644','100755') and kind == 'blob' and re.fullmatch('[0-9a-f]{40}',oid)
        assert oid != OID and name.rsplit('/',1)[-1].casefold() != 'bootstrap.toml'
        assert name not in result and name.casefold() not in folded
        result[name] = {'mode':mode,'git_blob':oid}; folded.add(name.casefold())
    return result

tool_identity()
assert not N.exists() and not F.exists()
# Complete target metadata and Win32/old7 fence before creating any checkout.
assert root_git('rev-parse',HEAD+'^{tree}').decode().strip() == TREE
metadata_raw = root_git('ls-tree','-r','-z',HEAD)
metadata_rows = parse_metadata(metadata_raw)
assert len(metadata_rows) == expected_count
# Actual launch origin is recorded now, not borrowed from preparation or old PG.
default_origin = root_git('rev-parse','origin/main').decode().strip()
default_base = root_git('merge-base',default_origin,HEAD).decode().strip()
assert all(re.fullmatch('[0-9a-f]{40}',v) for v in (default_origin,default_base))
N.mkdir()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), HEAD], cwd=R, env=env, check=True, stdout=subprocess.DEVNULL)

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env)

def capture():
    assert git('rev-parse', 'HEAD').decode().strip() == HEAD
    assert git('rev-parse', 'HEAD^{tree}').decode().strip() == TREE
    assert not git('branch', '--show-current').strip()
    assert git('rev-parse', '--show-object-format').strip() == b'sha1'
    entries_raw = git('ls-tree','-r','-z',HEAD)
    index_raw = git('ls-files','--stage','-z')
    entries = parse_metadata(entries_raw)
    index = parse_metadata(index_raw, True)
    assert entries == index == metadata_rows and len(entries) == expected_count
    # Names/OIDs are fully screened before status or physical path access.
    assert not git('status','--porcelain')
    rows = {}
    for name, item in entries.items():
        if name == PROTECTED:
            assert item['git_blob'] == OID
            rows[name] = {**item, 'physical_status': 'UNREAD_UNQUALIFIED_NO_HASH_CREDIT'}
            continue
        path = F
        for component in name.split('/'):
            path = path / component
            item_stat = path.lstat()
            assert not stat.S_ISLNK(item_stat.st_mode) and not (getattr(item_stat,'st_file_attributes',0) & 0x400), name
        assert stat.S_ISREG(item_stat.st_mode), name
        raw = path.read_bytes()
        assert hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest() == item['git_blob'], name
        rows[name] = {**item, 'bytes': len(raw), 'sha256': sha(raw), 'physical_status': 'RAW_MATCHES_GIT_BLOB'}
    physical_count = sum(item['physical_status'] == 'RAW_MATCHES_GIT_BLOB' for item in rows.values())
    assert physical_count == expected_count - int(PROTECTED in entries)
    assert git('ls-tree','-r','-z',HEAD) == entries_raw
    assert git('ls-files','--stage','-z') == index_raw
    assert git('rev-parse','HEAD').decode().strip() == HEAD
    tool_identity()
    assert root_git('rev-parse','origin/main').decode().strip() == default_origin
    assert root_git('merge-base',default_origin,HEAD).decode().strip() == default_base
    return {'head': HEAD, 'tree': TREE, 'git_metadata_count': len(entries), 'physical_included_count': physical_count, 'protected_NAME': PROTECTED if PROTECTED in entries else None, 'protected_physical': 'UNREAD_UNQUALIFIED_NO_HASH_CREDIT' if PROTECTED in entries else None, 'files': rows, 'pregate_sha256': TSHA, 'default_origin_main': default_origin, 'default_merge_base': default_base, 'metadata_sha256': sha(entries_raw), 'index_sha256': sha(index_raw), 'public_scope_clean': True, 'detached': True, 'git_optional_locks': '0'}

before = capture()
(N / 'LAUNCH_CONTEXT.json').write_text(json.dumps({'origin_main':default_origin,'default_merge_base':default_base,'head':HEAD,'tree':TREE,'metadata_sha256':sha(metadata_raw),'toolroot':str(TOOLROOT)},indent=2)+'\n',encoding='utf-8')
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'tree': TREE, 'worktree': str(F), 'tool_sha256': TSHA, 'mode': 'CURRENT_PRIVATE_HISTORY_POLICY_DEFAULT_FULL_AFFECTED_NO_OVERRIDES', 'default_origin_main': default_origin, 'default_merge_base': default_base, 'status': 'RUNNING_STATIC_ONLY_NO_TESTS_NATIVE_BUILD', 'protected_physical': before['protected_physical']}, indent=2) + '\n', encoding='utf-8')
print('CURRENT_SOURCE_DEFAULT_PG_RUNNING', HEAD, flush=True)
with (N / 'PREGATE.stdout.log').open('xb') as out, (N / 'PREGATE.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(T), str(F)], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'pregate_pid': child.pid}, indent=2) + '\n', encoding='utf-8')
    code = child.wait()
after = capture()
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
stdout = (N / 'PREGATE.stdout.log').read_text(encoding='utf-8')
affected = [json.loads(line.removeprefix('PREGATE-AFFECTED ')) for line in stdout.splitlines() if line.startswith('PREGATE-AFFECTED ')]
result = {'head': HEAD, 'tree': TREE, 'worktree': str(F), 'exit': code, 'included_RAW_and_all_metadata_before_after_exact': before == after, 'git_metadata_count': expected_count, 'physical_included_count': before['physical_included_count'], 'protected_physical': before['protected_physical'], 'tool_sha256': TSHA, 'default_origin_main':default_origin, 'default_merge_base':default_base, 'mode':'CURRENT_PRIVATE_HISTORY_POLICY_DEFAULT_FULL_AFFECTED_NO_OVERRIDES', 'stdout_sha256': sha((N / 'PREGATE.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'PREGATE.stderr.log').read_bytes()), 'before_sha256': sha((N / 'BEFORE.json').read_bytes()), 'after_sha256': sha((N / 'AFTER.json').read_bytes()), 'actual_affected_paths': affected[-1] if affected else [], 'status': 'TERMINAL_STATIC_ONLY_NO_RUNTIME_READY_OR_PHASE_ACCEPTANCE'}
(N / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('CURRENT_SOURCE_DEFAULT_PG_TERMINAL', json.dumps({key: result[key] for key in ['head', 'exit', 'included_RAW_and_all_metadata_before_after_exact', 'physical_included_count']}), 'affected', len(result['actual_affected_paths']), flush=True)
print(stdout[-1000:])
print((N / 'PREGATE.stderr.log').read_text(encoding='utf-8')[-1000:])
assert before == after
tool_identity()
raise SystemExit(code)
