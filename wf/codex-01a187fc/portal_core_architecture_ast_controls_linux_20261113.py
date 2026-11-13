"""Linux only: call the new pure-AST controls through their actual defining module."""
from pathlib import Path
from dataclasses import asdict
import ast
import hashlib
import importlib
import json
import platform
import sys

R = Path('/src')
expected = json.loads(Path('/input/INPUTS.json').read_text(encoding='utf-8'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert platform.machine() == 'x86_64' and sys.version.split()[0] == '3.14.8'
before = {name: sha((R / name).read_bytes()) for name in expected['source_pins']}
assert before == expected['source_pins']
sys.path.insert(0, str(R))
module = importlib.import_module('tests.architecture.test_tripwires')
assert Path(module.__file__).resolve() == R / 'tests/architecture/test_tripwires.py'
scanner = importlib.import_module('tests.architecture.rules.scope')
assert scanner.scan_scope_law is module.scan_scope_law
assert scanner.scan_scope_law.__code__.co_filename == str(R / 'tests/architecture/rules/scope.py')
source = (R / 'src/trader_dash/core.py').read_text(encoding='utf-8')
findings = scanner.scan_scope_law(ast.parse(source), 'src/trader_dash/core.py')
positive_name = 'test_portal_core_network_grants_are_exact_live_and_context_bounded'
mutant_name = 'test_portal_core_import_grant_cannot_admit_a_changed_native_context'
tree = ast.parse((R / 'tests/architecture/test_tripwires.py').read_text(encoding='utf-8'))
function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == mutant_name)
assert len(function.decorator_list) == 1
decorator = function.decorator_list[0]
assert isinstance(decorator, ast.Call) and not decorator.keywords
assert ast.literal_eval(decorator.args[0]) == 'fault'
faults = ast.literal_eval(decorator.args[1])
assert isinstance(faults, list) and len(faults) == len(set(faults)) == 16
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
        if isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            assert 'request' not in {name.strip() for name in node.args[0].value.split(',')}
observations = []
failure = None
for name, arguments in [(positive_name, ())] + [(mutant_name, (fault,)) for fault in faults]:
    try:
        returned = getattr(module, name)(*arguments)
    except BaseException as error:
        observations.append({'function': name, 'arguments': arguments, 'exception': type(error).__name__, 'message': str(error)})
        failure = error
        break
    else:
        observations.append({'function': name, 'arguments': arguments, 'actual_return': repr(returned)})
loaded = {}
for name, local in tuple(sys.modules.items()):
    filename = getattr(local, '__file__', None)
    if filename is None:
        continue
    path = Path(filename).resolve()
    if path.is_relative_to(R):
        relative = path.relative_to(R).as_posix()
        assert relative in before, relative
        loaded[name] = {'path': relative, 'sha256': sha(path.read_bytes())}
assert not any(name == 'trader' or name.startswith(('trader.', 'trader_')) for name in sys.modules)
after = {name: sha((R / name).read_bytes()) for name in before}
assert after == before
result = {'source_pins_before': before, 'source_pins_after': after, 'loaded_local_modules': loaded,
          'machine': platform.machine(), 'python': sys.version.split()[0],
          'findings': [asdict(row) for row in findings], 'finding_count': len(findings),
          'grant_matches_per_row': [sum(row.matches(finding) for finding in findings) for row in module.PORTAL_CORE_GRANTS],
          'grant_occurrences_in_ALL_GRANTS': [sum(row is candidate for candidate in module.ALL_GRANTS) for row in module.PORTAL_CORE_GRANTS],
          'observations': observations, 'failure': None if failure is None else type(failure).__name__,
          'original_scanner_copied_or_changed': False, 'product_module_imported': False,
          'pytest_session_or_product_runtime_invoked': False,
          'scope': 'PURE_AST_SOURCE_CONTROLS_ONLY_NOT_PYTEST_GATE_RUNTIME_NATIVE_OR_PHASE_ACCEPTANCE'}
print(json.dumps(result, indent=2))
if failure is not None:
    raise failure
