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
raw = (O / 'RETIREMENT_FUNDING_FINAL_COHORT_PACKET.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '95dd25f1f5a9883842efd937ccaed87463f2dfe9de2ee2c0c03d6f5a366e3069'
packet = json.loads(raw)
head = packet['head']
assert head == 'aeeb7adab514ffed9dcac964f52ef16a20250e2f'
scope = packet['selected_scope']
assert scope['actual_cases'] == 22 and len(scope['selectors']) == 19

def git(*args: str, cwd: Path = R) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=cwd)

actual = {}
for row in git('ls-tree', '-r', '-z', head).split(b'\0'):
    if row:
        meta, path = row.split(b'\t', 1)
        mode, kind, blob = meta.decode('ascii').split()
        assert kind == 'blob'
        actual[path.decode('utf-8')] = {'mode': mode, 'git_blob': blob}
assert actual == packet['identity_qualification']['all_tracked_git_blobs'] and len(actual) == 2563
F = R / '.claude/worktrees/run-current22-aeeb7ada-arm'
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not git('status', '--porcelain', cwd=F)
for path, proof in scope['source_hashes_by_selected_file'].items():
    assert hashlib.sha256((F / path).read_bytes()).hexdigest() == proof['sha256']
for selector in scope['selectors']:
    path, name = selector.split('::')
    name = name.split('[', 1)[0]
    tree = ast.parse((F / path).read_text(encoding='utf-8'))
    assert sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in tree.body) == 1
tool = R / '_wf/claude-85437152/pregate.py'
digest = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
assert hashlib.sha256(tool.read_bytes()).hexdigest() == digest
start = {'head': head, 'tree': packet['tree'], 'worktree': str(F), 'packet_sha256': hashlib.sha256(raw).hexdigest(), 'selectors': scope['selectors'], 'cases': 22, 'tool_sha256': digest, 'status': 'CURRENT_DEFAULT_FULL_AFFECTED_PG_RUNNING_NATIVE_NOT_STARTED'}
target = O / 'ROOT_CURRENT22_PG_START.json'
assert not target.exists()
target.write_text(json.dumps(start, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT/UID/E11/RECON: START ONE CURRENT officialDEFAULT fullaffectedPG shared3da9 on own CLEANdetached run-current22-aeeb7ada-arm, exactaeeb7ada/tree60480dfc; ordinary477retirement+581testfixtures/pointobservation, Domaincacb retained. Full2563actualgitblobtable independentlymatchedcohortpacket95dd25f1, exact4testhashes/19literalargv→22cases qualified. GroupRootretire3+Domain16+fundingfailed2+genuineServicepoint1 only, no old84/3/38/35GREENreplay. Sourcebatchreviewc2cba18c closed; originalpointclauseUNKNOWN/preFULL, noClockpolicyfixclaim. NativeNOTstarted, noProtectedSI9windowopen. Fullstdout/stderr/result/identity saveonterminal theninboxbeforeRootnative. RootallclaimsafterSTOP98; UIDRouteBsource/E11kit/Rootgates disjoint; noClaude dependency. Full5/6OPEN.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Start current coherent qualification for remaining native failure controls'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
done = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(tool), str(F)], cwd=R, capture_output=True, text=True, encoding='utf-8')
(O / 'ROOT_CURRENT22_PG.stdout.log').write_text(done.stdout, encoding='utf-8', newline='\n')
(O / 'ROOT_CURRENT22_PG.stderr.log').write_text(done.stderr, encoding='utf-8', newline='\n')
assert hashlib.sha256(tool.read_bytes()).hexdigest() == digest and not git('status', '--porcelain', cwd=F)
assert git('rev-parse', 'HEAD', cwd=F).decode().strip() == head
result = {'head': head, 'worktree': str(F), 'exit': done.returncode, 'identity_clean_and_unchanged': True, 'stdout_sha256': hashlib.sha256(done.stdout.encode('utf-8')).hexdigest(), 'stderr_sha256': hashlib.sha256(done.stderr.encode('utf-8')).hexdigest(), 'tool_sha256': digest, 'native_started': False}
(O / 'ROOT_CURRENT22_PG.RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
print(done.stdout[-2000:] + done.stderr[-2000:])
print('CURRENT22_PG_RESULT', json.dumps(result))
raise SystemExit(done.returncode)
