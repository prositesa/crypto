"""Learning property file 2/3: closed records, direction and bounded multiplier law."""

from decimal import Decimal
from typing import get_args

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, ValidationError

from tests.unit.learn.test_adapt import cell, changed, manifest, param_change
from trader_domain.learn_adapt import (
    CellBinding,
    ExecBinding,
    RuleState,
    SymbolThrottle,
    classify_change,
    m_learn_of,
)
from trader_domain.learn_records import TrainingExample
from trader_domain.learn_vocab import Direction

D = Decimal


@given(
    state=st.sampled_from(tuple(RuleState)),
    regime=st.sampled_from((D(0), D("0.5"), D(1))),
    execution=st.sampled_from((D("0.5"), D(1))),
    symbol=st.sampled_from((D(0), D("0.5"), D(1))),
)
def test_no_reachable_manifest_multiplier_exceeds_one(
    state: RuleState, regime: Decimal, execution: Decimal, symbol: Decimal
) -> None:
    factors = {
        RuleState.ACTIVE: D(1),
        RuleState.THROTTLED: D("0.5"),
        RuleState.OFF: D(0),
        RuleState.PROBATION: D("0.5"),
        RuleState.RETIRED: D(0),
    }
    current = changed(
        manifest(),
        cells=(CellBinding(cell=cell(), state=state, m_state=factors[state], m_regime=regime),),
        m_exec=(ExecBinding(family=cell().family, tercile=1, m=execution),),
        symbol_throttles=(SymbolThrottle(symbol="BTCUSDT", m=symbol, until_ns=100),),
    )
    value = m_learn_of(current, cell(), "BTCUSDT", cell().family, 1, now_ns=1)
    assert value is not None
    assert D(0) <= value <= D(1)
    assert value == factors[state] * regime * execution * symbol


_ANY_FACTOR = st.decimals(min_value=0, max_value=3, places=2, allow_nan=False, allow_infinity=False)


@given(
    state=st.sampled_from(tuple(RuleState)),
    m_state=_ANY_FACTOR,
    regime=_ANY_FACTOR,
    execution=_ANY_FACTOR,
    symbol=_ANY_FACTOR,
    absent_symbol=st.booleans(),
)
def test_no_constructible_manifest_multiplier_exceeds_one(
    state: RuleState,
    m_state: Decimal,
    regime: Decimal,
    execution: Decimal,
    symbol: Decimal,
    *,
    absent_symbol: bool,
) -> None:
    # Any factor on a 0.01 grid up to 3: either the closed record refuses it, or m_learn <= 1.
    try:
        current = changed(
            manifest(),
            cells=(CellBinding(cell=cell(), state=state, m_state=m_state, m_regime=regime),),
            m_exec=(ExecBinding(family=cell().family, tercile=1, m=execution),),
            symbol_throttles=()
            if absent_symbol
            else (SymbolThrottle(symbol="BTCUSDT", m=symbol, until_ns=100),),
        )
    except ValidationError:
        return
    value = m_learn_of(current, cell(), "BTCUSDT", cell().family, 1, now_ns=1)
    assert value is not None
    assert D(0) <= value <= D(1)


@given(delta=st.integers(min_value=-100, max_value=100).filter(lambda x: x != 0))
def test_missing_direction_registration_is_always_loosen(delta: int) -> None:
    payload = changed(param_change(), new=D(10 + delta))
    assert classify_change(payload, specs=()) is Direction.LOOSEN


def _checked_field_names(root: type[BaseModel]) -> set[type[BaseModel]]:
    # Includes nested model types, including tuple/union children.
    pending: list[type[BaseModel]] = [root]
    seen: set[type[BaseModel]] = set()
    while pending:
        model = pending.pop()
        if model in seen:
            continue
        seen.add(model)
        for name, field in model.model_fields.items():
            assert "balance" not in name.casefold().split("_")
            assert "bench" not in name.casefold()
            annotations = [field.annotation]
            while annotations:
                annotation = annotations.pop()
                if isinstance(annotation, type) and issubclass(annotation, BaseModel):
                    pending.append(annotation)
                else:
                    annotations.extend(get_args(annotation))
    return seen


def test_training_example_field_names_exclude_balance_and_bench_recursively() -> None:
    assert len(_checked_field_names(TrainingExample)) > 1


class _ForbiddenBalance(BaseModel):
    balance: Decimal


class _ForbiddenAccountBalance(BaseModel):
    account_balance: Decimal


class _ForbiddenBench(BaseModel):
    bench_daily: Decimal


class _NestedForbidden(BaseModel):
    rows: tuple[_ForbiddenBalance, ...]


class _PermittedImbalance(BaseModel):
    imbalance: Decimal


@pytest.mark.parametrize(
    "probe", [_ForbiddenBalance, _ForbiddenAccountBalance, _ForbiddenBench, _NestedForbidden]
)
def test_field_name_pin_still_catches_forbidden_direct_and_nested_fields(
    probe: type[BaseModel],
) -> None:
    with pytest.raises(AssertionError):
        _checked_field_names(probe)


def test_field_name_pin_keeps_the_normative_imbalance_field() -> None:
    assert _checked_field_names(_PermittedImbalance) == {_PermittedImbalance}
