"""BT1 strict data/labels and canonical round trips, independent of any producer."""

from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.lab import make_context
from trader_domain.canonical_json import CanonicalJsonError
from trader_domain.lab_vocab import CalibrationLabel, LabLabel, ResultContext
from trader_domain.risk_intent import RiskBook


def test_result_context_round_trips_with_every_explicit_s8_field() -> None:
    context = make_context()
    assert ResultContext.from_bytes(context.canonical_bytes()) == context
    assert context.digest() == ResultContext.from_bytes(context.canonical_bytes()).digest()
    assert b'"hypothetical":true' in context.canonical_bytes()


@pytest.mark.parametrize(
    "changes",
    [
        {"seed": True},
        {"seed": -1},
        {"seed": 1 << 64},
        {"book": RiskBook.LIVE},
        {"hypothetical": False},
        {"hypothetical": 1},
        {"labels": (LabLabel.SAMPLE, LabLabel.ESTIMATE)},
        {"labels": (LabLabel.ESTIMATE, LabLabel.ESTIMATE)},
        {"calibration": CalibrationLabel.CALIBRATED_LIVE},
        {"calibration_ref": "unproved"},
        {"extra": None},
        {"data_manifest_hash": "f" * 63},
    ],
)
def test_invalid_or_misleading_context_is_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ResultContext.model_validate({**make_context().model_dump(), **changes})


def test_calibration_label_requires_an_explicit_reference_without_claiming_proof() -> None:
    context = ResultContext.model_validate(
        {
            **make_context().model_dump(),
            "calibration": CalibrationLabel.CALIBRATED_PRELIVE,
            "calibration_ref": "synthetic-book-walk-ref",
        }
    )
    assert context.calibration_ref == "synthetic-book-walk-ref"
    assert context.hypothetical is True


@pytest.mark.parametrize(
    "data", [b'{"seed":1,"seed":2}', b'{"seed":1.5}', b'{"seed":NaN}', b"\xef\xbb\xbf{}"]
)
def test_wire_reader_rejects_duplicate_or_noncanonical_numeric_json_before_model(
    data: bytes,
) -> None:
    with pytest.raises(CanonicalJsonError):
        ResultContext.from_bytes(data)


def test_context_is_frozen_and_revalidates_a_native_corruption() -> None:
    context = make_context()
    with pytest.raises(ValidationError):
        field_name = "seed"
        setattr(context, field_name, 4)
    broken = context.model_copy(update={"seed": Decimal(7)})
    with pytest.raises(ValidationError):
        ResultContext.model_validate(broken)
