from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-checked-market-copy'
sys.path.insert(0, str(W / 'src'))
path = W / 'tests/unit/domain/test_checked_market_copy.py'
raw = path.read_bytes()
spec = importlib.util.spec_from_file_location('root_checked_copy_baseline', path)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
from trader_domain import market_source as original  # noqa: E402
assert Path(original.__file__).resolve() == W / 'src/trader_domain/market_source.py'
source = Path(original.__file__).read_bytes()
checks = []
subjects = []
for subject in ('instrument', 'schedule'):
    for wrapped in (False, True):
        subjects.append((f'counter:{subject}:{wrapped}', module.test_checked_copy_detaches_full_values_with_exact_original_constructor_count, (subject, wrapped)))
subjects.extend((
    ('contract_and_mark_detachment', module.test_original_and_independent_capture_cannot_mutate_each_others_contract_or_mark, ()),
    ('full147_schedule_detachment', module.test_full_147_session_schedule_and_receipts_are_detached_in_both_directions, ()),
    ('all61_native_contracts', module.test_61_distinct_contract_values_keep_every_declared_original_without_sharing, ()),
))
operation = original._copy_market_value
before_code = operation.__code__
assert operation.__closure__ is None
def shared_mutant(value: object, _kind: type) -> object:
    return value
for name, function, arguments in subjects:
    function(*arguments)
    caught = False
    try:
        operation.__code__ = shared_mutant.__code__
        try:
            function(*arguments)
        except AssertionError:
            caught = True
    finally:
        operation.__code__ = before_code
    assert caught, name
    assert operation.__code__ is before_code
    checks.append({'subject': name, 'real_input_executed': True, 'no_copy_mutant_caught': caught})
assert path.read_bytes() == raw and Path(original.__file__).read_bytes() == source
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--name-only', '--', 'src'], cwd=W).decode().strip() == 'src/trader_domain/market_source.py'
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/typed-kind-v1/strict-copy-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
result = {'grade': 'HOST_PURE_DATA_CHANGED_COPY_ONLY_NOT_NATIVE_OR_PERFORMANCE_ACCEPTANCE', 'python': sys.version.split()[0], 'product_unchanged': False, 'product_sha256': hashlib.sha256(source).hexdigest(), 'test_sha256': hashlib.sha256(raw).hexdigest(), 'subjects': checks, 'count': len(checks), 'observed_constructor_count': 'Terminal OwnedInstrument/Schedule one; wrapped plain carriers also one. Actual same four original Code counters. Actual original PY_START Code counter assertions executed on all four concrete inputs.', 'payloads': 'Full captured147session schedule+selected original receipts,61distinct synthetic crypto contract DATA, original coefficient/exponent/reception facts; no fake Source/Clock/permission.', 'mutant': 'In-memory original copier Code returns its input without copying; every real control rejects it. Original Code restored after each, source bytes never edited.', 'limits': 'Pure Domain/parser imports and real sys.monitoring on Windows CP3.14.6; no project runtime/service/test-conftest imports, SQL/network/native/ARM qualification or speed claim.'}
(O / 'HOST_REMEDY.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('ACTUAL_HOST_REMEDY_7_AND_7_MUTANT_REJECTIONS', hashlib.sha256(raw).hexdigest())
