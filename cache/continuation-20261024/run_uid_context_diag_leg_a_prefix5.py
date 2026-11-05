"""Run only verified paths from an already pinned immutable source archive."""
import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
archive_dir = Path(sys.argv[1]).resolve()
label = sys.argv[2]
assert archive_dir.is_relative_to(root / '.cache/continuation-20261024')
assert label.replace('-', '').isalnum()
manifest = json.loads((archive_dir / 'manifest.json').read_text(encoding='utf-8'))
source = archive_dir / 'source'
pins = manifest['files']
def matches():
    return all((source / name).is_file() and hashlib.sha256((source / name).read_bytes()).hexdigest() == sha for name, sha in pins.items())
assert matches(), 'immutable source changed before run'

def _node_parts(text):
    result = []
    depth = 0
    start = 0
    i = 0
    while i < len(text):
        if text[i] == '[':
            depth += 1
        elif text[i] == ']':
            depth = max(0, depth - 1)
        elif depth == 0 and text[i:i + 2] == '::':
            result.append(text[start:i].split('[', 1)[0])
            start = i + 2
            i += 1
        i += 1
    result.append(text[start:].split('[', 1)[0])
    return result


def verify_selection(source, selection):
    path, separator, suffix = selection.partition('::')
    target = (source / path).resolve()
    assert target.is_relative_to(source.resolve()) and target.exists(), 'UNKNOWN_SELECTED_PATH'
    if target.suffix != '.py':
        assert not separator, 'NON_PYTHON_NODE_SELECTOR'
        return
    tree = ast.parse(target.read_text(encoding='utf-8'))
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in function.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                continue
            if decorator.func.attr != 'parametrize':
                continue
            names = decorator.args[0] if decorator.args else next(
                (k.value for k in decorator.keywords if k.arg == 'argnames'), None
            )
            if isinstance(names, ast.Constant) and isinstance(names.value, str):
                values = [x.strip() for x in names.value.split(',')]
            elif isinstance(names, (ast.List, ast.Tuple)):
                values = [x.value for x in names.elts if isinstance(x, ast.Constant)]
            else:
                continue  # Dynamic names are pytest's responsibility; no execution here.
            assert 'request' not in values, 'PYTEST_RESERVED_PARAMETRIZE_REQUEST'
    if separator:
        container = tree
        for part in _node_parts(suffix):
            assert isinstance(container, (ast.Module, ast.ClassDef)), 'NON_COLLECTIBLE_NESTED_NODE'
            found = [x for x in container.body if isinstance(
                x, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
            ) and x.name == part]
            assert len(found) == 1, 'UNKNOWN_SELECTED_NODE: ' + part
            container = found[0]


tests = sys.argv[3:]
assert tests, 'EMPTY_SELECTION'
assert manifest.get('diagnostic_overlay', {}).get('authority') == 'UNQUALIFIED_DIAGNOSTIC_ONLY'
assert tests == ['tests/unit/execution/test_native_oms_outcome.py::test_native_fill_commits_original_effects_and_complete_financial_successors', 'tests/unit/execution/test_native_oms_outcome.py::test_native_duplicate_uses_committed_effects_without_financial_or_sql_replay', 'tests/unit/execution/test_native_oms_outcome.py::test_actual_sql_failure_rolls_back_order_h1_effects_and_all_financial_steps[fill]'], 'EXACT_REVIEWED_LOCAL_PREFIX_ONLY'

for selection in tests:
    verify_selection(source, selection)
out = archive_dir / label
out.mkdir()
command = [sys.executable, '-I', str(source / 'scripts/linux_gate.py'), 'pytest', '--leg', 'A', '--label', label, '--', '-p', 'scripts.uid_failure_context_diag', *tests]
(out / 'selection.json').write_text(json.dumps({'head': manifest['head'], 'command': command, 'literal_node_names_preflighted': True}, indent=2), encoding='utf-8')
print('Pinned source', manifest['head'], 'verified', len(pins), 'files; paths verified', flush=True)
log = out / 'run.log'
with log.open('w', encoding='utf-8') as handle:
    done = subprocess.run(command, cwd=source, stdout=handle, stderr=subprocess.STDOUT)
result = {'diagnostic_only': True, 'phase_accepted': False, 'head': manifest['head'], 'exit': done.returncode, 'source_unchanged': matches(), 'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest()}
result['acceptance_exit'] = done.returncode if result['source_unchanged'] else 1
(out / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result), flush=True)
print(log.read_text(encoding='utf-8')[-9000:])
raise SystemExit(result['acceptance_exit'])
