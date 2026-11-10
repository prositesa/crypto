from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
HEAD = '6377513f9cfb01ed9f6e9f0861bfb78b6c4af045'
BASE = 'fb91585cf8644076610c1002ae37b4adc5198f01'
PACKET_SHA = '93d30d1815a284c4a12e456f56d485045f189d0d4f5dc51a7de6c4f961242770'
packet_raw = (B / 'UID_ROUTE_B_FINAL_SOURCE_PACKET.json').read_bytes()
assert hashlib.sha256(packet_raw).hexdigest() == PACKET_SHA
packet = json.loads(packet_raw)
assert packet['source']['head'] == HEAD

def git(*args: str, cwd: Path = R) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=cwd)

assert git('rev-parse', HEAD + '^{tree}').decode().strip() == packet['source']['tree']
sources = {}
for name, expected in packet['source']['files'].items():
    raw = git('show', HEAD + ':' + name)
    assert hashlib.sha256(raw).hexdigest() == expected['sha256']
    assert raw == Path(expected['archive']).read_bytes()
    sources[name] = raw
inverse_raw = Path(packet['source_inverse']['path']).read_bytes()
assert hashlib.sha256(inverse_raw).hexdigest() == packet['source_inverse']['sha256']
inverse = json.loads(inverse_raw)
counts = {'old_nodes': 0, 'old_exact': 0, 'changed': 0, 'removed': 0}
for name, expected in inverse['files'].items():
    old_tree = ast.parse(git('show', BASE + ':' + name).decode('utf-8'))
    new_tree = ast.parse(sources[name].decode('utf-8'))
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    old = {n.name: ast.dump(n, include_attributes=False) for n in old_tree.body if isinstance(n, kinds)}
    new = {n.name: ast.dump(n, include_attributes=False) for n in new_tree.body if isinstance(n, kinds)}
    changed = [n for n in old if n in new and old[n] != new[n]]
    exact = sum(n in new and old[n] == new[n] for n in old)
    removed = sorted(set(old) - set(new))
    assert set(changed) == set(expected['changed'])
    assert exact == expected['old_exact'] and len(old) == expected['old_nodes']
    assert removed == expected['removed'] == []
    counts['old_nodes'] += len(old)
    counts['old_exact'] += exact
    counts['changed'] += len(changed)

root_tree = ast.parse(sources['scripts/linux_si9_root_control.py'].decode('utf-8'))
constants = {}
for node in root_tree.body:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        if node.targets[0].id.startswith('ROUTE_B_'):
            value = node.value
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == 'frozenset':
                value = value.args[0]
            try:
                constants[node.targets[0].id] = ast.literal_eval(value)
            except ValueError:
                pass
test_tree = ast.parse(sources['tests/unit/deploy/test_si9_route_b_controls.py'].decode('utf-8'))
nodes = [n for n in test_tree.body if isinstance(n, ast.FunctionDef) and n.name in constants['ROUTE_B_ORACLE_NAMES']]
assert len(nodes) == len(constants['ROUTE_B_ORACLE_NAMES'])
assert all(not n.decorator_list for n in nodes)
module = ast.Module(body=nodes, type_ignores=[])
oracle_sha = hashlib.sha256(ast.dump(module, include_attributes=False).encode('utf-8')).hexdigest()
assert oracle_sha == constants['ROUTE_B_ORACLE_AST_SHA256'] == packet['native_oracle']['ast_sha256']
assertions = sum(isinstance(n, ast.Assert) for fn in nodes for n in ast.walk(fn))
assert assertions == constants['ROUTE_B_NATIVE_ASSERTIONS'] == 135
tables_raw = Path(packet['tables']['path']).read_bytes()
assert hashlib.sha256(tables_raw).hexdigest() == packet['tables']['sha256']
tables = json.loads(tables_raw)
assert len(tables['kit']) == 14 and tables['kit_stage1'] == ['01-setup.rsc']
for selector in packet['selector_scope']['literal_route_functions']:
    path, name = selector.split('::')
    tree = ast.parse(sources[path].decode('utf-8'))
    assert sum(isinstance(n, ast.FunctionDef) and n.name == name for n in tree.body) == 1
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant):
            assert 'request' not in [x.strip() for x in str(node.args[0].value).split(',')]
driver_raw = Path(packet['driver']['path']).read_bytes()
assert hashlib.sha256(driver_raw).hexdigest() == packet['driver']['sha256']
ast.parse(driver_raw.decode('utf-8'))
driver_proof_raw = Path(packet['driver']['proof']).read_bytes()
assert hashlib.sha256(driver_proof_raw).hexdigest() == packet['driver']['proof_sha256']
driver_proof = json.loads(driver_proof_raw)
assert driver_proof['two_pass_positive'] is True and len(driver_proof['mutants']) == 9
assert driver_proof['source']['head'] == HEAD
assert all(x.get('refused') is True or x.get('verdict') in {'RED', 'UNQUALIFIED'} for x in driver_proof['mutants'])
report = {
    'format': 'root.si9b.637.integrated-source-review.v1',
    'time_utc': datetime.datetime.now(datetime.UTC).isoformat(),
    'reviewer': 'Root nonauthor; same integrated batch continued from corrected fb91 review',
    'head': HEAD, 'tree': packet['source']['tree'], 'packet_sha256': PACKET_SHA,
    'disposition': 'CLOSED_ZERO_SOURCE_FINDINGS_ONLY_NOT_NATIVE_OR_KIT_OPERATOR_ACCEPTANCE',
    'independently_recomputed': {'archive_files_equal_actual_git_blobs': len(sources), 'inverse': counts, 'oracle_ast_sha256': oracle_sha, 'oracle_assertions': assertions, 'literal_route_functions': 36, 'tables_sha256': hashlib.sha256(tables_raw).hexdigest(), 'driver_sha256': hashlib.sha256(driver_raw).hexdigest()},
    'reviewed_actual_code': [
        'Closed canonical 65536 ASCII immutable ACK read, RouterJob codec/parser/fixed env and native actual source pins; only PRE_U2_KIT/RETIRE_O6, retirement missing ACK refuses.',
        'Original prepare owned.json O_EXCL and Root-only custody retained; native explicit precreated opaque top dirs only, original /data mode and transfer checks before effects; no image subtree adoption/walk/delete.',
        'Pre-U2 original prepare and final transfer join plus stage1/final KIT content and physical IDs; read-only native capture never grants ownership.',
        'Retirement joins original creation record, accepted actual O6 late-file ID9/directory ID5/fullnames before any unlink; opaque presence holds; original per-effect identity rechecks and all original directory cleanup retained.',
        'Duplicate mount destinations still refused before dictionary projection; U6 exact stdout/stderr frames and actual78; complete per-probe run/list log windows plus original stat/kernel/isolation oracles.',
        'Actual owned-child wait protocol preserves original payload including sleep60; original child completion is explicitly separate from whole-container exit evidence.',
        'Extra Q3 slots exact closed names/original prior capture/prepare/accepted transition; actual mode drift remains held, no silent restore permission.',
        'Read-only driver actual detached clean source identity + native full report grammar, exact original judges, original pre-retire bytes and every consumed input hash retained for retire replay; no operator ACK generated.',
    ],
    'retained_actual_supplier_evidence': {'modeled_data_two_pass': True, 'actual_mutant_refusals': 9, 'tracked_static_files_green': 4, 'standalone_driver_repository_ruff': '17 findings retained, not claimed GREEN'},
    'still_unrun_or_open': [
        'Current official fullaffected pregate and meaningful Linux/ARM changed controls, real child6 and immutable-file case.',
        'E11 exact successor rendered KIT rebind and independent complete rendered/effect-frontier review.',
        'Actual U0 logging retention/capability/census and U1 stopped/mount/root original physical IDs, mode protection and carrier both-census measurements.',
        'Actual source-qualified role/container/native init/restart/O6/U9/retirement evidence under protected .3 window; whole-container exit remains UNKNOWN until actual channel.',
        'Final integration into PR166 and current required gates, verified merges, release/deploy and full phases5/6 acceptance.',
    ],
    'actions': 'Readonly source/AST/Git artifact qualification; no imports of tests, Docker/native/router/user acts or source edits.'
}
review_path = B / 'ROOT_ROUTE_B_637_INTEGRATED_SOURCE_REVIEW.json'
assert not review_path.exists()
review_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8', newline='\n')
review_sha = hashlib.sha256(review_path.read_bytes()).hexdigest()
F = R / '.claude/worktrees/run-routeb-637-current-pg'
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), HEAD], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not git('status', '--porcelain', cwd=F)
for name, raw in sources.items():
    assert (F / name).read_bytes() == raw
tool = R / '_wf/claude-85437152/pregate.py'
tool_sha = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
assert hashlib.sha256(tool.read_bytes()).hexdigest() == tool_sha
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/RECON: Root independent SAMEbatch source review actual6377513f9/tree83b251b4 CLOSED0_SOURCE_ONLY receipt{review_sha}; five Git/blob/archive hashes and545oldnodes506exact39declaredchanges/no removals independently recomputed; actual native oracle0f9fc394/135 and final14/stage1only01/driver910ae811 held. Late-leaf O6-before-effect, original owned.json/RootACK/stagedKIT/opaque no-native-delete/closedQ3/original child wait+full log windows/report-input binding reviewed. Old rename hypothesis stays withdrawn. Supplier modeled driver two-pass+9mutants and tracked4statics retained; ignored driver17repositoryRuff findings not GREEN. START ONE CURRENTDEFAULT fullaffectedPG shared3da9 on OWN CLEANdetached run-routeb-637-current-pg; no arbitrarybase, native/roles/userkit/RootACK notstarted or accepted. E11 exactrebind+UID independentKIT review inparallel; Recon failed3ordinaryseparate. Wholephases5/6OPEN.\n'
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Review frozen SI9 source and start current affected qualification'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
start = {'head': HEAD, 'tree': packet['source']['tree'], 'review_sha256': review_sha, 'worktree': str(F), 'tool_sha256': tool_sha, 'status': 'RUNNING_CURRENT_DEFAULT_FULLAFFECTED_STATIC_ONLY'}
(B / 'ROOT_ROUTE_B_637_PG_START.json').write_text(json.dumps(start, indent=2) + '\n', encoding='utf-8', newline='\n')
done = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(tool), str(F)], cwd=R, capture_output=True, text=True, encoding='utf-8')
(B / 'ROOT_ROUTE_B_637_PG.stdout.log').write_text(done.stdout, encoding='utf-8', newline='\n')
(B / 'ROOT_ROUTE_B_637_PG.stderr.log').write_text(done.stderr, encoding='utf-8', newline='\n')
assert hashlib.sha256(tool.read_bytes()).hexdigest() == tool_sha and not git('status', '--porcelain', cwd=F)
assert git('rev-parse', 'HEAD', cwd=F).decode().strip() == HEAD
result = {**start, 'status': 'TERMINAL', 'exit': done.returncode, 'identity_clean_unchanged': True, 'stdout_sha256': hashlib.sha256(done.stdout.encode('utf-8')).hexdigest(), 'stderr_sha256': hashlib.sha256(done.stderr.encode('utf-8')).hexdigest(), 'native_started': False}
(B / 'ROOT_ROUTE_B_637_PG.RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
print(done.stdout[-3000:] + done.stderr[-2000:])
print('ROOT_ROUTE_B_637_PG', json.dumps(result))
raise SystemExit(done.returncode)
