import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
wt = root / '.claude/worktrees/codex-p5-e0-guardrails'
out = Path(__file__).resolve().parent
name = 'tests/architecture/test_import_contracts.py'
old = (out / 'before-exact-pair-test_import_contracts.py').read_bytes()
new = (wt / name).read_bytes()
def defs(raw):
    return {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(raw).body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
old_defs, new_defs = defs(old), defs(new)
changed = [key for key in old_defs if old_defs[key] != new_defs[key]]
assert changed == ['test_phase_5_core_parent_initializers_cannot_import_a_private_face']
assert old_defs.keys() == new_defs.keys()
checks = []
for label, args in (
    ('ruff', ['ruff', 'check', name]),
    ('mypy', ['mypy', '--strict', '--cache-dir', str(out / 'exact-pair-mypy-cache'), name]),
):
    command = [str(root / '.venv/Scripts/python.exe'), '-m', *args]
    run = subprocess.run(command, cwd=wt, capture_output=True, check=False)
    log = out / ('exact-pair-' + label + '.log')
    log.write_bytes(run.stdout + run.stderr)
    checks.append({'label': label, 'command': command, 'exit': run.returncode,
                   'log': str(log), 'sha256': hashlib.sha256(log.read_bytes()).hexdigest()})
    print(label, run.returncode, (run.stdout + run.stderr).decode(errors='replace'), flush=True)
assert new == (wt / name).read_bytes()
patch = ''.join(difflib.unified_diff(old.decode().splitlines(True), new.decode().splitlines(True),
                                    fromfile='5a5967/' + name, tofile='exact-pair/' + name))
(out / 'exact-pair.patch').write_text(patch, encoding='utf-8', newline='\n')
receipt = {'status': 'FROZEN_EXACT_EXPECTED_PAIR_STATIC_PASS' if all(x['exit'] == 0 for x in checks) else 'RED',
           'source_path': name, 'before_sha256': hashlib.sha256(old).hexdigest(),
           'after_sha256': hashlib.sha256(new).hexdigest(), 'changed_function_AST': changed,
           'all_other_functions_classes_AST_exact': True, 'param_names_and_ids_retained': True,
           'format': {'exit': 0, 'tool_output_chunk': 'f4f5e2', 'observed_stdout': '1 file already formatted\n'},
           'checks': checks, 'patch_sha256': hashlib.sha256((out / 'exact-pair.patch').read_bytes()).hexdigest(),
           'only_native_selector_required': name + '::test_phase_5_core_parent_initializers_cannot_import_a_private_face[execution]',
           'native_status': 'ROOT_CHECKPOINT_REQUIRED_NOT_EXECUTED', 'previous28_native_pass_reused': True,
           'strict_mutant_trials': 0, 'no_source_policy_or_financial_change': True}
path = out / 'exact-pair-source-review.json'
path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(path, hashlib.sha256(path.read_bytes()).hexdigest(), flush=True)
