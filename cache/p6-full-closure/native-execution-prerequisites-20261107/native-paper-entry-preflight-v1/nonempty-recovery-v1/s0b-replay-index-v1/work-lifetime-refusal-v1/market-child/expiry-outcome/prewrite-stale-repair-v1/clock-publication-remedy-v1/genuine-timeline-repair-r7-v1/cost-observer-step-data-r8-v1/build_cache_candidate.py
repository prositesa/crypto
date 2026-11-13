"""Build cache-only R8 candidate through exact original function-scoped offsets."""
from pathlib import Path
import ast
import hashlib
import json
D = Path(__file__).parent
raw = (D / 'original_primary_test.py').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '227e9346e476a5df78ae7617752897dadaaea170455904b066f98d5017dcfeba'
s = raw.decode('utf-8')
tree = ast.parse(s)
lines = s.splitlines(keepends=True)
starts = [0]
for line in lines:
    starts.append(starts[-1] + len(line))
selected_names = ['test_genuine_prewrite_metadata_stale_has_no_full_retires_and_recollects_current_decision', 'test_genuine_stale_refusal_matrix_retires_without_recollection']
edits = []
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in selected_names:
        calls = [c for c in ast.walk(node) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and isinstance(c.func.value, ast.Name) and c.func.value.id == 'system_cases' and c.func.attr == '_actual_setting_chain']
        assert len(calls) == 1 and not calls[0].keywords
        call = calls[0]
        assert call.lineno == call.end_lineno
        start = starts[call.lineno - 1] + call.col_offset
        end = starts[call.end_lineno - 1] + call.end_col_offset
        original_call = s[start:end]
        assert original_call == ast.get_source_segment(s, call)
        edits.append((start, end, original_call[:-1] + ', observe_cost=False)', node.name))
assert len(edits) == 2
for start, end, replacement, name in sorted(edits, reverse=True):
    s = s[:start] + replacement + s[end:]
helper = (D / 'STEP_DATA_FRAGMENT.py.txt').read_text(encoding='utf-8')
anchor = 'async def _one_original_decision_commit(\n'
assert s.count(anchor) == 1
s = s.replace(anchor, helper + anchor, 1)
node = next(n for n in ast.parse(s).body if isinstance(n, ast.AsyncFunctionDef) and n.name == '_one_original_decision_commit')
body = ast.get_source_segment(s, node)
anchor = '        step = await original.risk._decide(original.intent)\n'
assert body.count(anchor) == 1
s = s.replace(body, body.replace(anchor, anchor + '        _observe_original_decision_step(step)\n', 1), 1)
ast.parse(s)
compile(s, '<R8-candidate-NOT-EXECUTED>', 'exec')
b = s.encode('utf-8')
(D / 'candidate_primary_test.py').write_bytes(b)
(D / 'AUTHOR_ADDITIONS.json').write_bytes((json.dumps({'function_scoped_kwargs': [e[3] for e in edits], 'original_call': 'system_cases._actual_setting_chain(active, initial_inputs)', 'new_call': 'system_cases._actual_setting_chain(active, initial_inputs, observe_cost=False)', 'helper_name': '_observe_original_decision_step', 'driver_call': '        _observe_original_decision_step(step)\n'}, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'candidate_sha256': hashlib.sha256(b).hexdigest(), 'bytes': len(b), 'compile': 'PASS_NOT_EXECUTED', 'runtime': 'UNRUN'}))
