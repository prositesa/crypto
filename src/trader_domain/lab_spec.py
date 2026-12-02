"""Original P12 canonical registration-source DATA, with its existing qualified name."""

import hashlib
from typing import Annotated, Self

from pydantic import Field, StrictStr, model_validator

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_vocab import LabModel, Ref
from trader_domain.risk_records import Sha256Hex

MAX_REGISTRATION_SOURCE_BYTES = 1_048_576
"""Allocation bound for an original registration document, independent of its schema."""


class RegistrationSource(LabModel):
    """Original canonical source retained with a batch; the hash is a corruption reference."""

    kind: Ref
    ref: Ref
    document_json: Annotated[
        StrictStr, Field(min_length=1, max_length=MAX_REGISTRATION_SOURCE_BYTES)
    ]
    sha256: Sha256Hex

    @model_validator(mode="after")
    def _canonical_document(self) -> Self:
        data = self.document_json.encode("utf-8")
        if len(data) > MAX_REGISTRATION_SOURCE_BYTES:
            raise ValueError("registration source exceeds its byte allocation")
        if canonical_bytes(loads_strict(data)) != data:
            raise ValueError("registration source must retain canonical JSON bytes")
        if hashlib.sha256(data).hexdigest() != self.sha256:
            raise ValueError("registration source content reference does not match")
        return self
