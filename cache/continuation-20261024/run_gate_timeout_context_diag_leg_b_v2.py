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
assert archive_dir == Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\continuation-20261024\\linux-archives\\P5-GATE-TIMEOUT-LEG-B-CONTEXT-DIAGNOSTIC-V2').resolve(), 'EXACT_DIAGNOSTIC_ARCHIVE_ONLY'
assert label.replace('-', '').isalnum()
manifest = json.loads((archive_dir / 'manifest.json').read_text(encoding='utf-8'))
source = archive_dir / 'source'
pins = manifest['files']
def matches():
    return all((source / name).is_file() and hashlib.sha256((source / name).read_bytes()).hexdigest() == sha for name, sha in pins.items())
assert hashlib.sha256((archive_dir / 'manifest.json').read_bytes()).hexdigest() == 'a5ece54eea7d768d23546b77fbcada1846c5498aa2eaee623674fa69e8d1f0b6', 'MANIFEST_CHANGED'
assert hashlib.sha256((archive_dir / 'source.zip').read_bytes()).hexdigest() == '80fcbf430a7fbaddc365768b7b3b63075f57988f41f5f880339c525f07db6f14', 'ARCHIVE_CHANGED'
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
EXPECTED = ['tests/unit/execution/test_dispatch_runtime.py::test_changed_original_record_is_refused_by_actual_store_even_with_same_key', 'tests/unit/execution/test_dispatch_runtime.py::test_actual_risk_prepared_native_tx1_then_exclusive_tx2_and_one_handoff', 'tests/unit/execution/test_oms.py::test_acknowledgement_commits_state_evidence_audit_and_outbox_together']
assert tests == EXPECTED, 'EXACT_THREE_ORIGINAL_FAILED_NODES_IN_ORDER_ONLY'
assert manifest.get('diagnostic_overlay', {}).get('authority') == 'UNQUALIFIED_DIAGNOSTIC_ONLY'
assert manifest['diagnostic_overlay']['leg'] == 'B'
for selection in tests:
    verify_selection(source, selection)
out = archive_dir / label
out.mkdir()
command = [sys.executable, '-I', str(source / 'scripts/linux_gate.py'), 'pytest', '--leg', 'B', '--label', label, '--', '-p', 'scripts.uid_failure_context_diag', *tests]
(out / 'selection.json').write_text(json.dumps({'head': manifest['head'], 'diagnostic_only': True, 'phase_accepted': False, 'command': command, 'literal_node_names_preflighted': True, 'original_source_files': 2048, 'overlay_files': 2049}, indent=2), encoding='utf-8')
log = out / 'run.log'
with log.open('w', encoding='utf-8') as handle:
    done = subprocess.run(command, cwd=source, stdout=handle, stderr=subprocess.STDOUT)
source_held = matches()
archive_held = hashlib.sha256((archive_dir / 'source.zip').read_bytes()).hexdigest() == '80fcbf430a7fbaddc365768b7b3b63075f57988f41f5f880339c525f07db6f14'
manifest_held = hashlib.sha256((archive_dir / 'manifest.json').read_bytes()).hexdigest() == 'a5ece54eea7d768d23546b77fbcada1846c5498aa2eaee623674fa69e8d1f0b6'
contexts = None
capture_ok = False
marker = 'UNQUALIFIED-SUPPRESSED-CONTEXT '
for line in log.read_text(encoding='utf-8').splitlines():
    if line.startswith(marker):
        try:
            observed = json.loads(line[len(marker):])
            if isinstance(observed, list):
                contexts = observed
                capture_ok = all(isinstance(x, dict) and 'exception_types' in x for x in observed)
        except (ValueError, TypeError):
            pass
identity_held = source_held and archive_held and manifest_held
classification = 'DIAGNOSTIC_CAPTURE_UNKNOWN'
if not identity_held:
    classification = 'IDENTITY_FAILURE_UNQUALIFIED'
elif done.returncode == 0:
    classification = 'NONREPRODUCTION_CONTEXT_UNKNOWN'
elif capture_ok and contexts:
    classification = 'FAILURE_CONTEXT_TYPES_CAPTURED_CAUSE_UNQUALIFIED'
result = {'diagnostic_only': True, 'phase_accepted': False, 'original_gate_still_red': True, 'head': manifest['head'], 'exit': done.returncode, 'source_unchanged': source_held, 'archive_unchanged': archive_held, 'manifest_unchanged': manifest_held, 'context_capture_ok': capture_ok, 'context_unknown': not bool(capture_ok and contexts), 'classification': classification, 'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest(), 'original_failure_log_sha256': manifest['diagnostic_overlay']['prior_failure_log_sha256']}
result['acceptance_exit'] = done.returncode if identity_held else 1
(out / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result), flush=True)
raise SystemExit(result['acceptance_exit'])
