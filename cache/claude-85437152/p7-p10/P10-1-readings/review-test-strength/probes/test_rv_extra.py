"""Reviewer probes (scratch copy only, never committed)."""

import pytest

from trader_domain.plan_eval import TriggerParams
from trader_domain.regime_v1 import FORMULA_TAG, RegimeParams, classifier_version


def test_rv_the_formula_tag_and_the_default_classifier_are_pinned() -> None:
    """Kills R10 (a FORMULA_TAG change, or a missing bump, goes unnoticed today). OP7-R re-pins
    both to regime_v1.labels.3 and its new rgm_ id."""
    assert FORMULA_TAG == "regime_v1.labels.2"
    assert classifier_version(RegimeParams()) == "rgm_K8CV2F1AVTWD1WGDGFZZNNCYNB"


@pytest.mark.parametrize("age", [70_001, 7_200_000])
def test_rv_the_btc_state_age_cannot_be_raised_above_70_s(age: int) -> None:
    """LR-4: 'a later binding may only lower it (upper bound 70,000)'."""
    with pytest.raises(ValueError):
        TriggerParams(btc_state_max_age_ms=age)
