from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-checked-market-copy'
sys.path.insert(0, str(W / 'src'))
p = W / 'tests/unit/domain/test_checked_market_copy.py'
raw = p.read_bytes()
spec = importlib.util.spec_from_file_location('checked_copy_new_controls', p)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
assert 'tests.conftest' not in sys.modules
cold = ast.parse(module._COLD_DEFINITION)
definitions = [n for n in cold.body if isinstance(n, ast.FunctionDef) and n.name == 'donated_code']
assert len(definitions) == 1
home = {}
exec(compile(ast.Module(body=definitions, type_ignores=[]), '<actual-donor-builder>', 'exec'), home)
for size in range(33):
    code = home['donated_code'](type('Original', (), {'__closure__': (None,) * size})())
    assert len(code.co_freevars) == size
checks = []
for subject in ('instrument', 'schedule'):
    for damage in ('foreign_nested', 'bool_as_int', 'missing'):
        module.test_original_strict_fields_refuse_foreign_getters_and_restore(subject, damage)
        checks.append([subject, damage])
assert p.read_bytes() == raw
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/typed-kind-v1/strict-copy-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
result = {'grade': 'HOST_NEW_PURE_DATA_CONTROLS_ONLY_NOT_NATIVE', 'source_test_sha256': hashlib.sha256(raw).hexdigest(), 'new_six_actual_strict_refusal_and_restore': checks, 'cold_program': 'Actual literal AST parsed; actual donated_code builder executed with0..32 closure arities and every generated Code matchedarity;18 cold child cases stillUNRUN. No native/process/lifecycle claim.', 'old_seven': 'Reused prior HOST_REMEDY7/7mutant proof; not rerun.', 'source_held': True}
(O / 'HOST_NEW6_AND_COLD_AST.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('HOST_NEW6_CLEAN; ALL33_COLD_DONOR_CODE_ARITIES_MATCH; ACTUAL_COLD18_UNRUN')
