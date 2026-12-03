"""Actual ceiling documents retain their original hash across the Core wire."""

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from tests.safebox.consent.support import book
from trader.adapters.base.sbox_verbs import VerbRefusedError, _decode_ceiling_view
from trader_domain.canonical_json import canonical_bytes
from trader_safebox.consent.ceilings import image_defaults


def _answer(document: dict[str, object]) -> bytes:
    return canonical_bytes({"v": 1, "verb": "ceilings.get", "payload": document})


def _rehash(document: dict[str, object]) -> None:
    numbers, constants, view = document["numbers"], document["constants"], document["view"]
    assert isinstance(view, dict)
    view["sha256"] = hashlib.sha256(
        canonical_bytes({"numbers": numbers, "constants": constants})
    ).hexdigest()


@pytest.mark.parametrize("legacy", [False, True])
def test_actual_ceiling_document_wire(legacy: bool, tmp_path: Path) -> None:
    defaults, _ = image_defaults()
    seed = replace(defaults, brain_charter_max_bytes=None) if legacy else defaults
    with book(tmp_path, seed=seed) as owner:
        document = owner.consent.ceilings.view_document()
        view = _decode_ceiling_view(_answer(document))
        assert view.sha256 == owner.consent.ceilings.current().sha256
        numbers = document["numbers"]
        assert isinstance(numbers, dict)
        assert ("brain_charter_max_bytes" in numbers) is not legacy
        # The unchanged digest covers the complete original document.
        numbers["gap_budget"] = not numbers["gap_budget"]
        with pytest.raises(VerbRefusedError):
            _decode_ceiling_view(_answer(document))


@pytest.mark.parametrize("value", [1024, 16384])
def test_actual_ceiling_document_accepts_charter_boundaries(value: int, tmp_path: Path) -> None:
    with book(tmp_path) as owner:
        document = owner.consent.ceilings.view_document()
        numbers = document["numbers"]
        assert isinstance(numbers, dict)
        numbers["brain_charter_max_bytes"] = value
        _rehash(document)
        view = document["view"]
        assert isinstance(view, dict)
        assert _decode_ceiling_view(_answer(document)).sha256 == view["sha256"]


@pytest.mark.parametrize("value", [True, 1023, 16385, "3072", None])
def test_actual_ceiling_document_rejects_invalid_charter_limit(
    value: object, tmp_path: Path
) -> None:
    with book(tmp_path) as owner:
        document = owner.consent.ceilings.view_document()
        numbers = document["numbers"]
        assert isinstance(numbers, dict)
        numbers["brain_charter_max_bytes"] = value
        _rehash(document)
        with pytest.raises(VerbRefusedError):
            _decode_ceiling_view(_answer(document))


def test_actual_ceiling_document_rejects_unknown_field(tmp_path: Path) -> None:
    with book(tmp_path) as owner:
        document = owner.consent.ceilings.view_document()
        numbers = document["numbers"]
        assert isinstance(numbers, dict)
        numbers["unknown"] = 1
        _rehash(document)
        with pytest.raises(VerbRefusedError):
            _decode_ceiling_view(_answer(document))
