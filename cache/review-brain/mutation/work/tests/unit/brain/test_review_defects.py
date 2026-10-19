"""Defect reproductions of the mutation review of brain Stage A (review scratch; NOT in the tree).

Each test states the behaviour the plan asks for and FAILS on the current code.
"""

from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.brain.discussion_builders import PACK
from tests.unit.brain.pack_builders import DECISION, call_request, changed, decision_answer, text
from trader_domain.brain_outputs import Abstain, parse_output
from trader_domain.brain_pack import Calibration, CalibrationBucket
from trader_domain.brain_wire import BrainReason


@pytest.mark.parametrize("index", [0, 1])
def test_d1_an_empty_take_profit_price_abstains_and_never_raises(index: int) -> None:
    """B2: parse_output never raises for any text; anything not schema-valid is an ABSTAIN."""
    answer: Any = changed(decision_answer(PACK), f"take_profits.{index}.price", "")
    result = parse_output(text(answer), DECISION, call_request(PACK, DECISION), PACK)
    assert isinstance(result, Abstain)
    assert result.reason is BrainReason.INVALID_OUTPUT


def test_d2_calibration_buckets_sharing_an_edge_overlap_and_are_refused() -> None:
    """Bucket bounds are inclusive (low_pct <= stated_pct <= high_pct): 79 lies in both."""
    with pytest.raises(ValidationError, match="overlap"):
        Calibration(
            n_eff=30,
            buckets=(
                CalibrationBucket(low_pct=70, high_pct=79, stated_pct=75, realised_pct=60, n=3),
                CalibrationBucket(low_pct=79, high_pct=89, stated_pct=79, realised_pct=60, n=3),
            ),
        )
