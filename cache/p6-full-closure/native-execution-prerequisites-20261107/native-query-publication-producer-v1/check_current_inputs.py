import ast
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent
original = json.loads((q / 'PREMOVE_INPUT_QUALIFICATION.json').read_text(encoding='utf-8'))
pins = original['config_package_grant_doc_lock_pins']
assert all(hashlib.sha256((root / name).read_bytes()).hexdigest() == sha for name, sha in pins.items())
diff = subprocess.check_output(['git', '-C', str(root), 'diff', '--name-only', 'd6dc7bc9c', 'HEAD']).decode().splitlines()
assert set(diff) == {'docs/HANDOFF.md', 'src/trader/execution/oms.py', 'tests/unit/execution/test_native_query_reconciliation.py'}
old = subprocess.check_output(['git', '-C', str(root), 'show', 'd6dc7bc9c:src/trader/execution/oms.py']).decode('utf-8')
new = (root / 'src/trader/execution/oms.py').read_text(encoding='utf-8')
def imports(text):
    return [ast.unparse(n) for n in ast.parse(text).body if isinstance(n, (ast.Import, ast.ImportFrom))]
new_imports = sorted(set(imports(new)) - set(imports(old)))
dependency = ast.parse((root / 'src/trader/store/repos/recon_runtime.py').read_text(encoding='utf-8'))
assert not any(isinstance(n, ast.ImportFrom) and n.module and n.module.startswith('trader.execution') for n in ast.walk(dependency))
result = {'source': 'facd48c5de2951c92dd6a4a835c0df3ad2056482',
          'unchanged_premove_input_pins': pins,
          'changed_paths': diff, 'new_top_level_import_statements': new_imports,
          'new_native_reception_dependency_has_no_execution_import': True,
          'grant': 'Existing OMS E11 Store/outbox evidence producer; no new network/process/sign/custody grants requested',
          'baseline_reuse': 'Actual d6dc1325 pre-move whole H1-H5; current new17 still UNRUN',
          'remaining': ['independent integrated source review', 'actual P6 Source consumed binding', 'first affected native17 after quiet release', 'affected architecture and required final gates']}
(q / 'CURRENT_SOURCE_INPUT_RELATION.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('Current package/config/grant/doc/locks exact; source delta closed to owned2 + HANDOFF; dependency import relation PASS')
