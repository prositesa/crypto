"""Batch document wire/input controls using the original synthetic P12 producers.

The existing delivery fixture seals its original controlled records. These tests
establish document custody and input association, not backtest or phase acceptance.
"""

import hashlib
from decimal import Decimal
from typing import Literal

import pytest
from pydantic import ValidationError

from tests.unit.lab.test_lab_ledger import delivery, jobs
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_ledger import MAX_GRID_POINTS, FailedTrial, TrialDelivery, TrialOutcome
from trader_domain.lab_result_document import (
    BatchResultDocument,
    FailedOutcomeBinding,
    SealedOutcomeBinding,
)
from trader_domain.lab_spec import MAX_REGISTRATION_SOURCE_BYTES, RegistrationSource

BATCH_ID = hashlib.sha256(b"original registered batch").hexdigest()
OTHER_BATCH_ID = hashlib.sha256(b"another registered batch").hexdigest()
SOURCE_BYTES = b'{"registry":"original declaration"}'
RESULT_BYTES = b'{"original_result":["first","second"]}'


def original_document(data: bytes, *, kind: str, ref: str) -> RegistrationSource:
    return RegistrationSource(
        kind=kind,
        ref=ref,
        document_json=data.decode("utf-8"),
        sha256=hashlib.sha256(data).hexdigest(),
    )


def original_inputs() -> tuple[
    RegistrationSource, RegistrationSource, tuple[TrialDelivery, FailedTrial]
]:
    first, second = jobs()
    source = original_document(SOURCE_BYTES, kind="REGISTERED_SOURCE", ref="source-original")
    result = original_document(RESULT_BYTES, kind="ORIGINAL_RESULT", ref="result-original")
    outcomes = (
        delivery(first),
        FailedTrial(job=second, outcome="ABORTED", reason="original worker stopped"),
    )
    return source, result, outcomes


def test_batch_document_retains_exact_original_cells_and_canonical_document_bytes() -> None:
    source, result, outcomes = original_inputs()
    first, second = outcomes
    document = BatchResultDocument.for_inputs(
        batch_id=BATCH_ID,
        source=source,
        outcomes=tuple(reversed(outcomes)),
        document=result,
    )
    assert isinstance(document.outcomes[0], SealedOutcomeBinding)
    assert isinstance(document.outcomes[1], FailedOutcomeBinding)
    encoded = document.canonical_bytes()
    payload = loads_strict(encoded)
    assert isinstance(payload, dict)
    assert payload["outcomes"] == [
        {"job": first.job.digest(), "seal": first.seal.sha256},
        {"job": second.job.digest(), "outcome": "ABORTED", "reason": "original worker stopped"},
    ]
    assert document.source_sha256 == source.sha256
    assert document.batch_id == BATCH_ID
    assert document.document == result
    assert document.document.document_json.encode("utf-8") == RESULT_BYTES
    assert document.document.sha256 == hashlib.sha256(RESULT_BYTES).hexdigest()
    assert BatchResultDocument.from_bytes(encoded).canonical_bytes() == encoded
    document.require_inputs(batch_id=BATCH_ID, source=source, outcomes=outcomes)


@pytest.mark.parametrize("status", ["FAILED", "ABORTED"])
def test_original_failure_status_and_reason_are_retained_without_a_seal(
    status: Literal["FAILED", "ABORTED"],
) -> None:
    source, result, _ = original_inputs()
    first = jobs()[0]
    failed = FailedTrial(job=first, outcome=status, reason="original terminal reason")
    document = BatchResultDocument.for_inputs(
        batch_id=BATCH_ID, source=source, outcomes=(failed,), document=result
    )
    row = document.outcomes[0]
    assert isinstance(row, FailedOutcomeBinding)
    assert row.model_dump() == {
        "job": first.digest(),
        "outcome": status,
        "reason": "original terminal reason",
    }
    document.require_inputs(batch_id=BATCH_ID, source=source, outcomes=(failed,))


@pytest.mark.parametrize(
    "different", ["batch", "source", "no_source", "sealed", "reason", "status", "missing"]
)
def test_document_requires_the_original_batch_source_and_every_original_terminal_outcome(
    different: str,
) -> None:
    source, result, outcomes = original_inputs()
    document = BatchResultDocument.for_inputs(
        batch_id=BATCH_ID, source=source, outcomes=outcomes, document=result
    )
    batch_id = BATCH_ID
    actual_source: RegistrationSource | None = source
    actual_outcomes: tuple[TrialOutcome, ...] = outcomes
    first, second = jobs()
    if different == "batch":
        batch_id = OTHER_BATCH_ID
    elif different == "source":
        actual_source = original_document(
            b'{"registry":"another declaration"}',
            kind="REGISTERED_SOURCE",
            ref="another-source",
        )
    elif different == "no_source":
        actual_source = None
    elif different == "sealed":
        actual_outcomes = (
            delivery(first, returns=(Decimal(1), Decimal(2), Decimal(3), Decimal(4))),
            outcomes[1],
        )
    elif different == "reason":
        actual_outcomes = (
            outcomes[0],
            FailedTrial(job=second, outcome="ABORTED", reason="another original terminal reason"),
        )
    elif different == "status":
        actual_outcomes = (
            outcomes[0],
            FailedTrial(job=second, outcome="FAILED", reason="original worker stopped"),
        )
    else:
        actual_outcomes = (outcomes[0],)
    with pytest.raises(ValueError, match="^LAB_RESULT_DOCUMENT_INPUT_MISMATCH$"):
        document.require_inputs(
            batch_id=batch_id, source=actual_source, outcomes=actual_outcomes
        )


@pytest.mark.parametrize("count", [0, MAX_GRID_POINTS + 1])
def test_factory_bounds_terminal_input_allocation_before_building_document(count: int) -> None:
    source, result, outcomes = original_inputs()
    boundary_input = (outcomes[0],) * count
    with pytest.raises(ValueError, match="^LAB_RESULT_DOCUMENT_OUTCOMES_REQUIRED$"):
        BatchResultDocument.for_inputs(
            batch_id=BATCH_ID, source=source, outcomes=boundary_input, document=result
        )


def test_factory_requires_an_immutable_original_terminal_input_tuple() -> None:
    source, result, outcomes = original_inputs()
    with pytest.raises(ValueError, match="^LAB_RESULT_DOCUMENT_OUTCOMES_REQUIRED$"):
        BatchResultDocument.for_inputs(
            batch_id=BATCH_ID,
            source=source,
            outcomes=list(outcomes),  # type: ignore[arg-type] -- Actual external wrong-type input.
            document=result,
        )


@pytest.mark.parametrize("count", [0, MAX_GRID_POINTS + 1])
def test_external_document_decoder_bounds_terminal_cell_allocation(count: int) -> None:
    source, result, outcomes = original_inputs()
    original = outcomes[0]
    encoded = canonical_bytes(
        {
            "batch_id": BATCH_ID,
            "source_sha256": source.sha256,
            "outcomes": [{"job": original.job.digest(), "seal": original.seal.sha256}] * count,
            "document": result.model_dump(),
        }
    )
    with pytest.raises(ValidationError):
        BatchResultDocument.from_bytes(encoded)


@pytest.mark.parametrize("data", [b"null", b"[]", b'{"reference":"original external payload"}'])
def test_document_reuses_generic_registration_source_without_a_result_grammar(data: bytes) -> None:
    source, _, outcomes = original_inputs()
    result = original_document(data, kind="EXTERNAL_RESULT", ref="original-external-result")
    document = BatchResultDocument.for_inputs(
        batch_id=BATCH_ID, source=source, outcomes=outcomes, document=result
    )
    restored = BatchResultDocument.from_bytes(document.canonical_bytes())
    assert restored.document.document_json.encode("utf-8") == data


@pytest.mark.parametrize(
    ("text", "hash_input", "reason"),
    [("[ ]", b"[ ]", "canonical JSON"), ("null", b"true", "content reference")],
)
def test_external_document_decoder_uses_existing_canonical_and_hash_validation(
    text: str, hash_input: bytes, reason: str
) -> None:
    source, _, outcomes = original_inputs()
    original = outcomes[0]
    encoded = canonical_bytes(
        {
            "batch_id": BATCH_ID,
            "source_sha256": source.sha256,
            "outcomes": [{"job": original.job.digest(), "seal": original.seal.sha256}],
            "document": {
                "kind": "EXTERNAL_RESULT",
                "ref": "external-result",
                "document_json": text,
                "sha256": hashlib.sha256(hash_input).hexdigest(),
            },
        }
    )
    with pytest.raises(ValidationError, match=reason):
        BatchResultDocument.from_bytes(encoded)


def test_embedded_document_keeps_the_existing_registration_source_byte_bound() -> None:
    source, _, outcomes = original_inputs()
    at_bound = b'"' + b"r" * (MAX_REGISTRATION_SOURCE_BYTES - 2) + b'"'
    result = original_document(at_bound, kind="EXTERNAL_RESULT", ref="allocated-result")
    document = BatchResultDocument.for_inputs(
        batch_id=BATCH_ID, source=source, outcomes=outcomes, document=result
    )
    assert document.document.document_json.encode("utf-8") == at_bound
    beyond_bound = b'"' + b"r" * (MAX_REGISTRATION_SOURCE_BYTES - 1) + b'"'
    with pytest.raises(ValidationError):
        original_document(beyond_bound, kind="EXTERNAL_RESULT", ref="oversized-result")
