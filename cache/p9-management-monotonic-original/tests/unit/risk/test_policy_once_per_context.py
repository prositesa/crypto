"""POLICY-ONCE-PER-CONTEXT-20261121 and the receipt fingerprint adapter.

Measured DIAG-NATIVE-CLAIM2-dc22ea40-B (trader-test): the TX1 entry lease, publication and claim
each rebuilt the evaluation policy of the same retained decision context (decoding the guard
record's native source every time) and fingerprinted the retained receipt with a freshly built
adapter, one loop block over 2.3 s that aged the quality verdict past its unchanged 3 s bound.
The policy is now derived once per context instance while it holds the same payload (RED if
every call derives it again); a copy with another payload derives its own; the memo takes no
part in model equality; the fingerprint reuses one adapter per exact type.
"""

from __future__ import annotations

import ast
import copy
import inspect
from typing import TYPE_CHECKING, Any, cast

from trader.risk import prepared
from trader_domain.risk_replay import DecisionContextV3

if TYPE_CHECKING:
    import pytest

    from trader_domain.risk_evaluate import EvaluationPolicy


def _context(payload: object) -> DecisionContextV3:
    return DecisionContextV3.model_construct(payload=cast("Any", payload), context_hash="0" * 64)


def test_one_context_derives_its_policy_once(monkeypatch: pytest.MonkeyPatch) -> None:
    derived: list[object] = []

    def full(self: DecisionContextV3) -> EvaluationPolicy:
        derived.append(self.payload)
        return cast("EvaluationPolicy", ("policy", id(self.payload)))

    monkeypatch.setattr(DecisionContextV3, "_evaluation_policy_full", full)
    payload, other = object(), object()
    context = _context(payload)
    first = context.evaluation_policy()
    assert context.evaluation_policy() is first
    assert derived == [payload]
    moved = context.model_copy(update={"payload": other})
    moved_policy: object = moved.evaluation_policy()
    assert moved_policy == ("policy", id(other))
    assert derived == [payload, other]
    deep = copy.deepcopy(context)
    deep.evaluation_policy()
    assert len(derived) == 3  # a deep copy holds another payload object: derived again
    assert context == _context(payload)  # the memo takes no part in equality


def test_the_fingerprint_reuses_one_adapter_per_exact_type() -> None:
    """Mutant: build TypeAdapter(type(value)) for every receipt again -> RED."""
    assert prepared._receipt_adapter() is prepared._receipt_adapter()
    assert prepared._decision_adapter() is prepared._decision_adapter()
    tree = ast.parse(inspect.getsource(prepared._fingerprint))
    called = [ast.unparse(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)]
    assert "_receipt_adapter().dump_json" in called
    assert "_decision_adapter().dump_json" in called
