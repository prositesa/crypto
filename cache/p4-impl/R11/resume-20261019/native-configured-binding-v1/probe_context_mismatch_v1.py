"""Finite diagnostics only; original configured getters/context, no publications."""
import json
from dataclasses import fields, is_dataclass
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel
from tests.unit.ctl import test_native_risk_config_source as native_risk
from tests.unit.ctl.test_native_risk_policy_binding import _bound_case
from tests.unit.risk.test_memory_store import _unit
from trader_domain.paper_config import _same_risk_native
from trader_domain.risk_replay import DecisionContextV2

runtime = native_risk._runtime()
owner = runtime.configuration
assert owner is not None
case = _bound_case(runtime)
unit = _unit(runtime.clock_bundle.repository, case)
assert unit.context is not None
context = DecisionContextV2.from_bytes(unit.context.context_bytes, expected_context_hash=unit.context.context_hash)
policy = context.evaluation_policy()
selected = native_risk._private_selection(owner)
assert owner._binding is not None
original = owner._binding.risk_selection
owned = owner.risk_selection()
assert owned is not None
pairs = (
    ('active_vs_owned', selected, owned),
    ('original_vs_owned', original, owned),
    ('context_limits_vs_owned', context.payload.decision.limits, owned.configured_limits),
    ('context_method_vs_owned', policy.method, owned.method),
)
differences = []
def walk(path, left, right):
    if type(left) is not type(right):
        differences.append({'path': path, 'left_type': type(left).__name__, 'right_type': type(right).__name__})
    elif isinstance(left, BaseModel):
        for field in type(left).model_fields:
            walk(path + '.' + field, getattr(left, field), getattr(right, field))
    elif is_dataclass(left):
        for field in fields(left):
            walk(path + '.' + field.name, getattr(left, field.name), getattr(right, field.name))
    elif type(left) is tuple:
        assert len(left) == len(right)
        for i, (a, b) in enumerate(zip(left, right, strict=True)):
            walk(path + '[' + str(i) + ']', a, b)
    elif type(left) is Decimal:
        if left.as_tuple() != right.as_tuple():
            differences.append({'path': path, 'left_type': 'Decimal', 'right_type': 'Decimal', 'left_repr': repr(left), 'right_repr': repr(right), 'left_tuple': list(left.as_tuple()), 'right_tuple': list(right.as_tuple()), 'numeric_equal': left == right, 'both_finite': left.is_finite() and right.is_finite()})
    elif isinstance(left, Enum) or left is None or type(left) in (str, int, bool, float):
        if not _same_risk_native(left, right):
            differences.append({'path': path, 'left_repr': repr(left), 'right_repr': repr(right), 'type': type(left).__name__})
    else:
        raise TypeError('probe only finite declared fields:' + path)
for name, left, right in pairs:
    walk(name, left, right)
print('FINITE-CONTEXT-COMPARISON ' + json.dumps({'pairs': {name: _same_risk_native(left, right) for name, left, right in pairs}, 'differences': differences, 'financial_approval': unit.answer.approval is not None, 'no_commit': True}), flush=True)
