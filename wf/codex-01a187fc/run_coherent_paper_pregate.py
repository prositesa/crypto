from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/default-consumer-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
head, packet_digest = sys.argv[1:3]
assert len(head) == 40 and len(packet_digest) == 64

def git(*args: str, cwd: Path = R) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=cwd)

packet_raw = (O / 'COPY_FUNDING_DEFAULT_UNION_PACKET.json').read_bytes()
assert hashlib.sha256(packet_raw).hexdigest() == packet_digest
packet = json.loads(packet_raw)
assert head in json.dumps(packet)
scope_raw = (O / 'NATIVE_COHORT_SCOPE_PREFLIGHT.json').read_bytes()
assert hashlib.sha256(scope_raw).hexdigest() == 'ac85376e58ecfb8d6842dbaa6183b16661106358af68f4768b5a222f3a8cef22'
scope = json.loads(scope_raw)
assert scope['literal_expected_cases'] == 93 and len(scope['selectors']) == 35
fixture = scope['fixture_head']
copy_head = scope['Field_supplier']
incoming = {'src/trader_domain/market_source.py', 'tests/unit/domain/test_checked_market_copy.py'}
docs = {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/spec/readme-answers.md'}

def table(commit: str) -> dict[str, tuple[str, str]]:
    rows = git('ls-tree', '-r', '-z', commit).split(b'\0')
    result = {}
    for raw in rows:
        if not raw:
            continue
        meta, name = raw.split(b'\t', 1)
        mode, kind, blob = meta.decode('ascii').split()
        assert kind == 'blob'
        result[name.decode('utf-8')] = (mode, blob)
    return result

before, after, supplier = table(fixture), table(head), table(copy_head)
for path in incoming:
    assert after[path] == supplier[path]
for path in (before.keys() | after.keys()) - incoming - docs:
    assert before.get(path) == after.get(path), path
F = R / '.claude/worktrees' / ('run-coherent-paper-' + head[:8] + '-arm')
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not git('status', '--porcelain', cwd=F)
for identity, qualified in scope['sources'].items():
    path = identity.split(':', 1)[1]
    actual = git('show', head + ':' + path)
    assert hashlib.sha256(actual).hexdigest() == qualified['git_source_sha256'], path
for selector in scope['selectors']:
    path, name = selector.split('::')
    name = name.split('[', 1)[0]
    tree = ast.parse((F / path).read_text(encoding='utf-8'))
    assert sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in tree.body) == 1, selector
gate = ast.parse((F / 'scripts/linux_gate.py').read_text(encoding='utf-8'))
values = {n.target.id: n.value for n in gate.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
assert isinstance(values['ROUTER_TEST_HOST'], ast.Constant) and values['ROUTER_TEST_HOST'].value == 'root@172.31.0.3'
assert isinstance(values['ROUTER_DEFAULT_PORT'], ast.Constant) and type(values['ROUTER_DEFAULT_PORT'].value) is int and values['ROUTER_DEFAULT_PORT'].value == 22
tool = R / '_wf/claude-85437152/pregate.py'
digest = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
assert hashlib.sha256(tool.read_bytes()).hexdigest() == digest
start = {'head': head, 'tree': git('rev-parse', head + '^{tree}').decode().strip(), 'worktree': str(F), 'cohort_packet_sha256': packet_digest, 'scope_sha256': hashlib.sha256(scope_raw).hexdigest(), 'actual_tracked': len(after), 'incoming_exact_copy': sorted(incoming), 'all_other_non_doc_inputs_exact_fixture0119': True, 'literal_cases': 93, 'selectors': scope['selectors'], 'tool_sha256': digest, 'status': 'DEFAULT_CURRENT_FULL_AFFECTED_PREGATE_RUNNING_NATIVE_NOT_STARTED'}
start_path = O / ('ROOT_COHERENT_' + head[:8] + '_START.json')
assert not start_path.exists()
start_path.write_text(json.dumps(start, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = R / 'docs/HANDOFF.md'
before_hf = hf.read_bytes()
s = before_hf.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/E11/UID/RECON: START official CURRENT default fullaffected pregate shared3da9 on own CLEAN detached {F.name}, exact coherent source{head}; no arbitrarybase/diagnostic bypass. Ordinary exactcopy2 e831 +Funding0b1 +fixture0119 union independently input-qualified, all other non-doc tracked inputs exact0119; all35 literal selectors/93cases hashqualified actualcandidate, originalrouter.3/root/int22 held. WholeNEW37+40, failed15-only and saved originalgenuineServicepositive1 remain nativeUNRUN; old26/5/29 notselected. No native yet; handle any new inbox/RouteBexclusive request before dispatch. Product clocks/history/financialmath/permissions held, old failures/CLEAN evidence retained, no SourceREADY/fullphase credit. Root next saves actualPG raw+identity then only ifGREEN dispatches finite93 via SAME official diagnostic wrapper.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
assert hf.read_bytes() == before_hf
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Qualify coherent PAPER candidate and start one current affected preflight'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
done = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(tool), str(F)], cwd=R, capture_output=True, text=True, encoding='utf-8')
prefix = O / ('ROOT_COHERENT_' + head[:8] + '_PG')
Path(str(prefix) + '.stdout.log').write_text(done.stdout, encoding='utf-8', newline='\n')
Path(str(prefix) + '.stderr.log').write_text(done.stderr, encoding='utf-8', newline='\n')
assert hashlib.sha256(tool.read_bytes()).hexdigest() == digest
assert not git('status', '--porcelain', cwd=F)
assert git('rev-parse', 'HEAD', cwd=F).decode().strip() == head
result = {'head': head, 'worktree': str(F), 'exit': done.returncode, 'tool_sha256': digest, 'identity_clean_and_unchanged': True, 'stdout_sha256': hashlib.sha256(done.stdout.encode('utf-8')).hexdigest(), 'stderr_sha256': hashlib.sha256(done.stderr.encode('utf-8')).hexdigest(), 'native_started': False}
Path(str(prefix) + '.RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
print(done.stdout[-3800:] + done.stderr[-1000:])
print('COHERENT_CURRENT_PREGATE_RESULT', json.dumps(result))
raise SystemExit(done.returncode)
