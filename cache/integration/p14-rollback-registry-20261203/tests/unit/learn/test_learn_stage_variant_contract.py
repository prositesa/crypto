"""External S0/S3 inputs and verdicts retain the exact registered variant identity."""

from decimal import Decimal
from typing import Any, Final

import pytest
from pydantic import ValidationError

from trader_domain.lab_vocab import LabModel
from trader_domain.learn_stage import (
    PairingKey,
    ProbationRecord,
    ProbationVerdict,
    ReplayResult,
    ReplayScreenVerdict,
)

VARIANT: Final = "rv_" + "1" * 26
DAY: Final = 86_400 * 10**9
PREREG_HASH: Final = "ab" * 32
POLICY_HASH: Final = "cd" * 32
SPAN: Final = {"start_ns": 100 * DAY, "end_ns": 105 * DAY}


@pytest.mark.parametrize(
    ("record_type", "fields"),
    [
        (
            ReplayResult,
            {
                "prereg_hash": PREREG_HASH,
                "pairing_key": PairingKey(kind="STUDY", ref="study-variant-contract"),
                "policy_hash": POLICY_HASH,
                "result_sha256": "ef" * 32,
                "cost_multiple": Decimal(2),
                "paired_mean_d": Decimal("0.01"),
                "own_expectancy": Decimal("0.03"),
            },
        ),
        (
            ReplayScreenVerdict,
            {
                "stage": "S0",
                "prereg_hash": PREREG_HASH,
                "policy_hash": POLICY_HASH,
                "result_sha256": "ef" * 32,
                "passed": True,
                "refusals": (),
                "cost_multiple": Decimal(2),
                "paired_mean_d": Decimal("0.01"),
                "own_expectancy": Decimal("0.03"),
            },
        ),
        (
            ProbationRecord,
            {
                "prereg_hash": PREREG_HASH,
                **SPAN,
                "book_trades": 50,
                "alarms": 0,
            },
        ),
        (
            ProbationVerdict,
            {
                "stage": "S3",
                "prereg_hash": PREREG_HASH,
                "policy_hash": POLICY_HASH,
                "passed": True,
                "refusals": (),
                "m_state": Decimal("0.5"),
                "book_trades": 50,
                "elapsed_ns": 5 * DAY,
                "alarms": 0,
                **SPAN,
            },
        ),
    ],
    ids=["replay-result", "replay-verdict", "probation-record", "probation-verdict"],
)
def test_s0_and_s3_external_records_require_the_exact_variant(
    record_type: type[LabModel], fields: dict[str, Any]
) -> None:
    row = record_type(**(fields | {"variant_ref": VARIANT}))
    assert row.model_dump()["variant_ref"] == VARIANT
    with pytest.raises(ValidationError, match=r"variant_ref"):
        record_type(**fields)
