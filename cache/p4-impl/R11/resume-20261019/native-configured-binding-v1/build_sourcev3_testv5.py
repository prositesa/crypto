"""Cache-only exact numeric context comparison after measured canonical scale RED."""
from pathlib import Path
import ast
import hashlib
import json

HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
names = ('src/trader/risk/paper_config.py', 'src/trader/risk/memory_store.py', 'src/trader/admin/ctl/virtual_account.py')
for name in names:
    target = HERE / 'candidates-v3' / name
    assert not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((HERE / 'candidates-v2' / name).read_bytes())
target = HERE / 'candidates-v3' / names[0]
source = target.read_text()
helper = '''def _same_context_risk_value(left: object, right: object) -> bool:
    """Canonical replay preserves exact financial values, not Decimal scale.

    This comparison is off-lock and limited to existing finite risk model fields.
    Native source graph/storage/origin identity checks keep their stricter form.
    """
    if type(left) is not type(right):
        return False
    if type(left) is Decimal and type(right) is Decimal:
        return left.is_finite() and right.is_finite() and left == right
    for kind, names in _RISK_READ_MODEL_FIELDS:
        if type(left) is kind:
            mine = _risk_read_model_storage(left, kind, names)
            theirs = _risk_read_model_storage(right, kind, names)
            return all(_same_context_risk_value(mine[name], theirs[name]) for name in names)
    if type(left) is tuple and type(right) is tuple:
        return len(left) == len(right) and all(
            _same_context_risk_value(a, b) for a, b in zip(left, right, strict=True)
        )
    return _same_risk_native(left, right)


'''
anchor = 'def _risk_read_model_guards(\n'
assert source.count(anchor) == 1
source = source.replace(anchor, helper + anchor)
anchor = '            "_risk_read_model_storage",\n            "_same_risk_native",'
assert source.count(anchor) == 1
source = source.replace(anchor, '            "_risk_read_model_storage",\n            "_same_context_risk_value",\n            "_same_risk_native",')
for before, after in (
    ('not _same_risk_native(limits, owned.configured_limits)', 'not _same_context_risk_value(limits, owned.configured_limits)'),
    ('not _same_risk_native(policy.method, owned.method)', 'not _same_context_risk_value(policy.method, owned.method)'),
    ('not _same_risk_native(actual, expected) for actual, expected in pairs', 'not _same_context_risk_value(actual, expected) for actual, expected in pairs'),
):
    assert source.count(before) == 1
    source = source.replace(before, after)
ast.parse(source)
target.write_text(source, newline='\n')
target = HERE / 'candidates-v3' / names[2]
source = target.read_text()
anchor = '            "_risk_read_model_storage",\n            "_same_risk_native",'
assert source.count(anchor) == 1
source = source.replace(anchor, '            "_risk_read_model_storage",\n            "_same_context_risk_value",\n            "_same_risk_native",')
target.write_text(source, newline='\n')
tests = ('tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_policy_binding.py')
for name in tests:
    target = HERE / 'test-candidates-v5' / name
    assert not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((HERE / 'test-candidates-v4' / name).read_bytes())
target = HERE / 'test-candidates-v5' / tests[1]
source = target.read_text()
anchor = 'from trader.risk.paper_config import PaperConfigurationOwner'
assert source.count(anchor) == 1
source = source.replace(anchor, anchor + ', _same_context_risk_value')
anchor = '    if field == "method":'
assert source.count(anchor) == 1
source = source.replace(anchor, '''    if field == "decimal-limits":
        values = case[2].to_values()
        values[keys.RISK_MAX_NET_EXPOSURE_FRACTION.name] = (
            case[2].max_net_exposure_fraction - D(".001")
        )
        limits = RiskLimitSet.from_values(values, status=case[2].status)
        return case[0], case[1], limits, *case[3:]
''' + anchor)
anchor = '        "limits",\n        "method",'
assert source.count(anchor) == 1
source = source.replace(anchor, '        "limits",\n        "decimal-limits",\n        "method",')
source += '''

@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [
        (D("1.0"), D(1), True),
        (D("1.00"), D("1.000"), True),
        (D("-0"), D(0), True),
        (D(1), D("1.0000000000000000000000000001"), False),
        (D("NaN"), D("NaN"), False),
        (D("Infinity"), D("Infinity"), False),
        (D(1), 1, False),
        (True, 1, False),
    ],
)
def test_context_comparison_keeps_exact_value_finite_and_native_type(
    left: object, right: object, expected: bool
) -> None:
    assert _same_context_risk_value(left, right) is expected
'''
ast.parse(source)
target.write_text(source, newline='\n')
print(json.dumps({'source_paths': {n: sha(HERE / 'candidates-v3' / n) for n in names}, 'test_paths': {n: sha(HERE / 'test-candidates-v5' / n) for n in tests}, 'cache_only': True, 'new_cases': 36}))
