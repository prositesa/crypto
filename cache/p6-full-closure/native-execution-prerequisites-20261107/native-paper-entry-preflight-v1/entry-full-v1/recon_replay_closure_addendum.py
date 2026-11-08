import ast
import hashlib
import json
import subprocess
from pathlib import Path

Q = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-plans')
HEAD = 'c1d051b4ce51e2137d273a7d11231ef8af4281cc'
CARRIER = '33a889fa2e5cc26dab8f65933392667fa8deed47'
path = 'src/trader_domain/risk_replay.py'
raw = subprocess.check_output(['git', 'show', HEAD + ':' + path], cwd=W)
assert raw == subprocess.check_output(['git', 'show', CARRIER + ':' + path], cwd=W)
tree = ast.parse(raw.decode('utf-8'))
kind = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'DecisionContextV3')
names = {'to_bytes', 'from_bytes', 'replay', 'cited_record', 'checked_answer', '_replay_checked', 'record_for_answer'}
nodes = {n.name: {'line': n.lineno, 'AST_sha256': hashlib.sha256(ast.dump(n, include_attributes=False).encode('utf-8')).hexdigest()} for n in kind.body if isinstance(n, ast.FunctionDef) and n.name in names}
assert nodes.keys() == names
packet = {
    'grade': 'READONLY_ORIGINAL_REPLAY_CLOSURE_SOURCE_ADDENDUM',
    'original_triage_sha256': hashlib.sha256((Q / 'RECON_NATIVE31_CPU_SOURCE_TRIAGE.json').read_bytes()).hexdigest(),
    'original_source_unchanged_c1_and_actual33a_carrier': True,
    'nodes': nodes,
    'closure': [
        'DecisionContextV3.replay serializes current context, calls original from_bytes, then _replay_checked once.',
        'from_bytes strict-validates JSON and checks canonical equality using to_bytes; to_bytes strict-validates JSON again and emits canonical DATA. These are finite repeated full validations, not a call back to from_bytes or ENTRY.',
        '_replay_checked validates original external references, calls checked_answer once and reconstructs its record.',
        'checked_answer calls original evaluate_stored once and, for an executable approval, original verify_approval. No new ENTRY/replay self-call is present in these original methods.',
        'Original cited_record also performs to_bytes/from_bytes then checked_answer. The pre-existing fixture therefore already repeats validation/evaluation before the six added ENTRY replay executions.',
    ],
    'disposition': 'Static finite replay/validation multiplication confirmed; no NEW unbounded recursion found. Actual active native CPU point and timing cause still UNKNOWN; no cache/guard/deadline or diagnostic change authorized/inferred.',
    'no_runtime_import_native_SSH_or_source_change': True,
}
out = Q / 'RECON_NATIVE31_REPLAY_CLOSURE_ADDENDUM.json'
out.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print(hashlib.sha256(out.read_bytes()).hexdigest())
