import ast
import hashlib
import json
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/predispatch-context-v1/hot-owner-causal-v1/pregate-remedy-v1'
HEAD = '823b7161ba3c4487ce9152079093cfb8f86aa0fb'
FILE = 'tests/unit/service/test_runtime_inputs.py'
NAME = 'test_real_clock_predispatch_owner_check_keeps_loop_live_while_full_writer_is_held'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

out = Q / 'DIAGNOSTIC_ORIGINAL_GETTER_CAUSAL_READY.json'
assert not out.exists()
assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert not git('status', '--porcelain').strip()
receipt_path = Q / 'PRE_GATE_AFTER_INPUT_REPAIRS_RECEIPT.json'
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['exit'] == 0 and receipt['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert receipt['after']['head'] == HEAD
raw = (W / FILE).read_bytes()
assert sha(raw) == 'af52f2ebaad9835a5ceea6b0ec7f6249da7024edd58b2971b1e6a0e1c76198f7'
tree = ast.parse(raw.decode('utf-8'))
matches = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == NAME]
assert len(matches) == 1 and not matches[0].decorator_list
param_names = []
for call in ast.walk(tree):
    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize':
        names = ast.literal_eval(call.args[0])
        names = [n.strip() for n in names.split(',')] if isinstance(names, str) else names
        assert isinstance(names, (tuple, list)) and all(isinstance(n, str) for n in names)
        assert 'request' not in names
        param_names.extend(names)
products = {}
for path in ('src/trader/sys/service/runtime_inputs.py', 'src/trader/sys/service/order_records.py', 'src/trader/store/repos/order_machine.py'):
    current = (W / path).read_bytes()
    assert current == git('show', 'c0fa62e934fc4faffa5d15348bb4ad22cf7010e1:' + path)
    products[path] = sha(current)
label = 'E11-HOT-OWNER-CAUSE-823B'
command = ['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), label, 'pytest', '--leg', 'A', '--label', label, '--', FILE + '::' + NAME]
record = {'purpose': 'ROOT_COORDINATED_ORIGINAL_SOURCE_CAUSAL_DIAGNOSTIC_ONLY_NOT_ACCEPTANCE', 'head': HEAD, 'selector': FILE + '::' + NAME, 'literal_cases': 1, 'test_sha256': sha(raw), 'parametrize_names_checked_without_import': param_names, 'original_product_sha256': products, 'pregate_static_receipt_sha256': sha(receipt_path.read_bytes()), 'tool_sha256': receipt['after']['pregate_tool_sha256'], 'effective_base': receipt['after']['effective_merge_base'], 'all_owner_affected_paths_printed': 148, 'all_owner_affected_leg': 'PRINTED_ALL_OWNER_AFFECTED_LEG.txt, UNRUN; separate acceptance debt after measured source remedy, no whole/integration acceptance', 'existing_official_receipted_runner_argv': command, 'expected_diagnostic': 'Original unchanged getter may wait on actual held FULL Writer until external2s subject watchdog; preserve actual result/trace/source before any product fix. Never treat unrelated fixture error or missing identity as causal proof. No guessed code, reduced guard, widened timeout, extra native scope or replay1325.', 'actual_control_scope': 'Actual SystemClock, original Store/FULL Writer and restored Durable financial/clock/private reader constructors,20k actual audit rows, original hot owner call and loop heartbeat. Unsigned HTTP/registry fixture inputs explicitly DATA, no actual peer/Root/provider permission. Genuine pool/session/Writer ownership and unconditional release/join retained.', 'source_freeze': 'Current exact tree clean, no tracked change or run performed by this preparation. Root dispatches actual native command and owns resource/receipt checks. Preserve this frozen head through run.', 'native': 'UNRUN_BY_E11_PREPARATION'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print('DIAGNOSTIC_READY', sha(out.read_bytes()))
print('COMMAND', ' '.join(command))
