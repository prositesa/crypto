import ast
import hashlib
import json
import pathlib
import subprocess

root = pathlib.Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-guard-group')
q = pathlib.Path('C:/Users/NSDAA/CRYPTO/.cache/hist227/guard-group/remedy-v3')
q.mkdir(exist_ok=True)
old = '070a2b0709ce7e7a50c5e26008f0f102060037d3'
def git(*args):
    return subprocess.check_output(['git', '-C', str(root), *args])
test = 'tests/unit/execution/test_guard_group.py'
before = ast.parse(git('show', old + ':' + test).decode('utf-8'))
after = ast.parse((root / test).read_text(encoding='utf-8'))
oldnodes = {n.name: ast.dump(n) for n in before.body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
newnodes = {n.name: ast.dump(n) for n in after.body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
assert all(newnodes[name] == body for name, body in oldnodes.items())
added = sorted(newnodes.keys() - oldnodes.keys())
assert added == ['test_completed_occurrence_reaches_overlap_observer_when_later_handler_is_cancelled', 'test_owner_change_during_handler_refuses_next_original_handler_and_retains_work']
for node in ast.walk(after):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        assert isinstance(node.args[0], ast.Constant) and 'request' not in node.args[0].value.split(',')
for path in ['src/trader/sys/service/guard_group.py', 'tests/unit/execution/test_guard_jobs.py', 'tests/hardening/h5/rows/protect.json']:
    assert (root / path).read_bytes() == git('show', old + ':' + path)
proof = {'old_frozen_head': old, 'old_product': 'e9f35fccaa765799b879531e8808a8777031759f', 'new_controls': added, 'old_whole_test_nodes_exact': len(oldnodes), 'original_guard_jobs_and_all222_rows_exact': True, 'scope': 'R1 live-observer completion retention and R2 before-handler metadata check only', 'native': 'UNRUN; original9 and fixture-only27 retained separately', 'pins': {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in ['src/trader/execution/guard.py', test]}}
(q / 'SOURCE_INVERSE_AND_SELECTORS.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
handoff = root / 'docs/HANDOFF.md'
current = handoff.read_text(encoding='utf-8')
start = 'E11 owns the finite scoped Guard group on codex/p5-native-guard-group'
lines = current.splitlines(keepends=True)
new = ('E11 owns the finite scoped Guard group on codex/p5-native-guard-group. '
       'Root integrated review found two source issues after the retained original9 passes and fixture-only27 passes. '
       'R1 could lose a completed result for an overlapping waiter when a later handler was cancelled. '
       'R2 checked captured owners only around the whole batch. Both are repaired in the same leased source: '
       'each actual completed occurrence is delivered immediately to live observers, and owner checks run before each next handler outside the fault/retry catcher. '
       'All uncompleted original work remains uncertain on refusal; no retry, effect replay, persistent result cache or new authority is added. '
       'Two real Task/barrier controls are authored and unrun. All prior whole test nodes, the original Guard tests and all 222 hardening rows remain exact. '
       'Ruff, format and strict mypy pass for three files. Evidence: .cache/hist227/guard-group/remedy-v3/SOURCE_INVERSE_AND_SELECTORS.json. '
       'Next: freeze this successor and qualify only the two new controls plus genuinely affected overlap/cancel cases, then close the same integrated review. '
       'Original9PASS27FAIL and failed27PASS remain separate evidence; no fresh36, native factory, PAPER custody, ARM, full-gate or phase acceptance is claimed.')
count = 0
for i, line in enumerate(lines):
    if start in line:
        at = line.index(start)
        tail = ' |\n' if line.rstrip().endswith('|') else '\n'
        lines[i] = line[:at] + new + tail
        count += 1
assert count == 3, count
handoff.write_text(''.join(lines), encoding='utf-8', newline='\n')
print(json.dumps(proof, indent=2))
