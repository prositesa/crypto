from pathlib import Path
from datetime import datetime, timezone
import ast, hashlib, json, os, re, subprocess, sys, time
R = Path('C:/Users/NSDAA/CRYPTO')
W = R/'.claude/worktrees/wf_716d3a0b-6d1-1'
D = R/'.cache/p5-default-execution-bootstrap-union7-first-type'
P = R/'.cache/p5-default-execution-bootstrap-union7-first-type-preparation/INPUT_JOIN_FINAL.json'
sha = lambda b: hashlib.sha256(b).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def xp(value):
    path = Path(value)
    if str(path).startswith('\\\\?\\'):
        return path
    assert path.is_absolute(), 'only absolute original paths are accepted'
    return Path('\\\\?\\'+str(path))
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)
def load_exact(path, expected):
    raw = xp(path).read_bytes()
    assert sha(raw) == expected, str(path)
    return json.loads(raw)
def save(name, data):
    with (D/name).open('xb') as handle:
        handle.write(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8'))
    return sha((D/name).read_bytes())
assert len(sys.argv) == 2 and re.fullmatch('[0-9a-f]{40}', sys.argv[1]), 'Root must supply the exact current authorized HEAD'
expected_head = sys.argv[1]
plan = load_exact(P, '49ebc5145b21596bf178fcb49a4356bf3729f45de08949623849817f9f493145')
assert not D.exists(), 'unique output directory required; never overwrite a result'
# NAME/OID-only discovery is complete before reading ANY W source bytes.
meta = git('ls-files', '-s', '-z')
names, aliases = [], []
for item in meta.split(b'\0'):
    if not item:
        continue
    fields, name = item.split(b'\t', 1)
    name = name.decode('utf-8')
    assert fields.split()[2] == b'0'
    if fields.split()[1] == b'007735c8c2f6a76bc7e5788597dbf8b32228b47f':
        aliases.append(name)
    if name.endswith('.py') or name.endswith('/py.typed') or name in ('pyproject.toml', 'requirements.lock', 'requirements-dev.lock'):
        assert name != 'deploy/router/bootstrap.toml'
        names.append(name)
assert aliases == ['deploy/router/bootstrap.toml'] and len(names) == 2112
source_head = git('rev-parse', 'HEAD').decode().strip()
source_tree = git('rev-parse', 'HEAD^{tree}').decode().strip()
source_status = git('status', '--porcelain=v1', '-z', '--untracked-files=no')
assert source_head == expected_head
base = load_exact(plan['base_map_path'], plan['base_map_sha256'])['physical2112']
assert set(base) == set(names)
D.mkdir()
M = D/'frozen-static-inputs'
M.mkdir()
physical = {}
for name in names:
    assert name != 'deploy/router/bootstrap.toml'
    raw = xp(W/name).read_bytes()
    physical[name] = {'sha256': sha(raw), 'bytes': len(raw)}
    assert physical[name] == base[name], name
    target = M/name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
# Source-family packet and real manifests, rather than stale intermediate before hashes.
load_exact(plan['birth_packet_path'], plan['birth_packet_sha256'])
load_exact(plan['system_freeze_path'], plan['system_freeze_sha256'])
for evidence_path, evidence_sha in plan['evidence_inputs'].items():
    assert sha(xp(evidence_path).read_bytes()) == evidence_sha
expected, long_rows = dict(physical), {}
for name, row in plan['rows'].items():
    if row['before'] is None:
        assert name not in physical and not git('ls-files', '--', name).strip()
    else:
        assert physical[name] == row['before']
    raw = xp(row['path']).read_bytes()
    assert sha(raw) == row['sha256'] and len(raw) == row['bytes']
    ast.parse(raw.decode('utf-8'))
    target = M/name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    expected[name] = {'sha256': sha(raw), 'bytes': len(raw)}
    long_rows[name] = {'path': row['path'], **expected[name]}
assert len(long_rows) == 7 and len(expected) == 2115
assert len(set(expected)-set(physical)) == 3
tools = load_exact(plan['tool_manifest_path'], plan['tool_manifest_sha256'])
fh = save('FROZEN_SOURCE.json', {'source_head_at_copy': source_head, 'source_tree_at_copy': source_tree, 'source_git_metadata_sha256': sha(meta), 'source_status_sha256': sha(source_status), 'base2112': physical, 'effective2115': expected, 'overlay7': long_rows, 'input_join_sha256': '49ebc5145b21596bf178fcb49a4356bf3729f45de08949623849817f9f493145', 'birth_freeze_sha256': plan['birth_freeze_sha256'], 'system_freeze_sha256': plan['system_freeze_sha256'], 'tool_manifest_sha256': plan['tool_manifest_sha256'], 'source_review': plan['review_evidence'], 'protected': 'NAME/OID only; all aliases refused before W IO; no protected content/stat/hash', 'purpose': 'First combined seven strict static targets; immutable public mirror only; not runtime, a worktree or authoritative gate'})
def capture():
    assert git('rev-parse', 'HEAD').decode().strip() == source_head
    assert git('rev-parse', 'HEAD^{tree}').decode().strip() == source_tree
    assert git('ls-files', '-s', '-z') == meta
    assert git('status', '--porcelain=v1', '-z', '--untracked-files=no') == source_status
    names_now = {p.relative_to(M).as_posix() for p in M.rglob('*') if p.is_file()}
    assert names_now == set(expected), 'static archive inventory changed'
    got = {}
    for name in sorted(names_now):
        raw = (M/name).read_bytes()
        got[name] = {'sha256': sha(raw), 'bytes': len(raw)}
    assert got == expected
    live = {}
    for name in sorted(names):
        assert name != 'deploy/router/bootstrap.toml'
        raw = xp(W/name).read_bytes()
        live[name] = {'sha256': sha(raw), 'bytes': len(raw)}
    assert live == physical
    held = {}
    for name, row in long_rows.items():
        raw = xp(row['path']).read_bytes()
        assert sha(raw) == row['sha256'] and raw == (M/name).read_bytes()
        held[name] = {'sha256': sha(raw), 'bytes': len(raw)}
    actual_tools = {}
    for name, row in tools['files'].items():
        raw = xp(name).read_bytes()
        actual_tools[name] = {'sha256': sha(raw), 'bytes': len(raw)}
        assert actual_tools[name] == row, name
    assert sha(P.read_bytes()) == '49ebc5145b21596bf178fcb49a4356bf3729f45de08949623849817f9f493145'
    assert sha((D/'FROZEN_SOURCE.json').read_bytes()) == fh
    load_exact(plan['birth_packet_path'], plan['birth_packet_sha256'])
    load_exact(plan['system_freeze_path'], plan['system_freeze_sha256'])
    evidence_now = {name: sha(xp(name).read_bytes()) for name in plan['evidence_inputs']}
    assert evidence_now == plan['evidence_inputs']
    return {'author_evidence': evidence_now, 'archive2115': got, 'physical2112': live, 'long_short7': held, 'tools': actual_tools, 'source_head': source_head, 'source_tree': source_tree, 'source_metadata_sha256': sha(meta), 'source_status_sha256': sha(source_status), 'frozen_source_manifest_sha256': fh, 'runner_sha256': sha(Path(__file__).read_bytes())}
before = capture()
bh = save('INPUTS_BEFORE.json', before)
started = time.time()
argv = [tools['python_executable'], '-I', '-B', '-X', 'utf8', '-m', 'mypy', '--config-file', 'pyproject.toml', '--no-incremental', '--cache-dir', str(D/'private-cache'), *sorted(long_rows)]
save('START.json', {'at': datetime.now(timezone.utc).isoformat(), 'status': 'FIRST_COMBINED_STRICT_TYPES7_RUNNING', 'argv': argv, 'cwd': str(M), 'source_head_at_copy': source_head, 'before_sha256': bh, 'runtime': False, 'authoritative_gate': False, 'phase5': 'OPEN'})
with (D/'MYPY.stdout.txt').open('xb') as out, (D/'MYPY.stderr.txt').open('xb') as err:
    child = subprocess.Popen(argv, cwd=M, env=env, stdout=out, stderr=err)
    save('PROCESS.json', {'pid': child.pid})
    code = child.wait()
after = capture()
ah = save('INPUTS_AFTER.json', after)
identity = before == after
rh = save('RESULT.json', {'status': 'PASS' if code == 0 and identity else 'RED' if identity else 'UNQUALIFIED_IDENTITY_FAILURE', 'process_exit': code, 'all_public_archive2115_physical2112_long7_tools_identity': identity, 'source_head_at_copy': source_head, 'before_sha256': bh, 'after_sha256': ah, 'input_join_sha256': '49ebc5145b21596bf178fcb49a4356bf3729f45de08949623849817f9f493145', 'targets': sorted(long_rows), 'stdout_sha256': sha((D/'MYPY.stdout.txt').read_bytes()), 'stderr_sha256': sha((D/'MYPY.stderr.txt').read_bytes()), 'elapsed_seconds': round(time.time()-started, 3), 'runtime': False, 'authoritative_gate': False, 'phase5': 'OPEN'})
print('RESULT', rh, 'EXIT', code, 'IDENTITY', identity, flush=True)
raise SystemExit(0 if code == 0 and identity else 1)
