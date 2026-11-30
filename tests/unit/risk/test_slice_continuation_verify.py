"""Continuation DATA does not turn an ordinary answer into a native PAPER parent."""

from dataclasses import replace

import pytest

from tests.unit.risk.test_verify_independence import _case
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_continuation import SliceContinuation
from trader_domain.risk_verify import verify_approval, verify_slice_continuation


def test_an_ordinary_approval_still_verifies_but_is_not_a_native_continuation() -> None:
    case = _case()
    intent, *_rest, answer = case
    context = SliceContinuation(
        answer, DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 1)
    )
    assert verify_approval(*case)
    assert not verify_slice_continuation(*case, continuation=context)


@pytest.mark.parametrize(
    "key_change",
    [
        {"slice": 0},
        {"slice": 2},
        {"attempt": 1},
        {"purpose": DispatchPurpose.PROTECT_STOP},
        {"intent_id": "ti_01ARZ3NDEKTSV4RRFFQ69G5FAW"},
    ],
)
def test_a_constructible_context_never_grants_an_original_child_relationship(
    key_change: dict[str, object],
) -> None:
    case = _case()
    intent, *_rest, answer = case
    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 1)
    changed = replace(key, **key_change)
    assert not verify_slice_continuation(*case, continuation=SliceContinuation(answer, changed))


@pytest.mark.parametrize("context", [None, object(), {"prior": None, "key": None}])
def test_missing_or_untyped_parent_data_never_raises_or_approves(context: object) -> None:
    assert not verify_slice_continuation(*_case(), continuation=context)
