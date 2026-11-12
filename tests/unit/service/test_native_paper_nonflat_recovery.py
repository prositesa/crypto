"""Nonflat recovery DATA refusal controls, not an issued native S9 positive.

The existing execution fixture produces its real matched fills and verified
cover. These tests use that image only to exercise the new decoder/refusal
boundary. They never replace the required same-Writer native PAPER census,
receiver retirement or the operating/reopen integration test.
"""

import asyncio
from dataclasses import replace
from hashlib import sha256
from typing import cast

import pytest
from pydantic import TypeAdapter

from tests.unit.execution.e12_support import TRADE_ID, filled_rig
from trader.execution.protection import Cover, ProtectionStatus
from trader.risk.memory_store import AdmissionStamp
from trader.risk.native_paper import NativePaperMachineSnapshot
from trader.store.repos.paper import _NativeFlatHistory
from trader.store.repos.paper_protection import NativePaperProtectionCensus
from trader.sys.service.paper_recovery import (
    NativePaperRecoveryObservation,
    NativePaperRecoveryUnavailableError,
    _nonflat_covers,
    recovery_book_facts,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_intent import RiskBook

PUBLICATION = "a" * 64


def _image(cover: Cover) -> bytes:
    return canonical_bytes(loads_strict(TypeAdapter(Cover).dump_json(cover)))


@pytest.fixture(scope="module")
def verified_cover_image() -> bytes:
    rig = filled_rig()
    assert asyncio.run(rig.desk.protect(rig.binding, rig.fills)) is ProtectionStatus.VERIFIED
    return _image(rig.desk.cover(TRADE_ID))


def _census(image: bytes) -> NativePaperProtectionCensus:
    return NativePaperProtectionCensus(
        PUBLICATION, ((TRADE_ID, sha256(image).hexdigest(), image),), (), ()
    )


def _observation(
    census: NativePaperProtectionCensus | None,
) -> NativePaperRecoveryObservation:
    # Intentionally no actual history/read witness. Even well-formed checkpoint
    # DATA below MUST NOT be sufficient to call the original recovery math.
    return NativePaperRecoveryObservation(
        _NativeFlatHistory((), (), None, None, (0, 0)),
        NativePaperMachineSnapshot(PUBLICATION, "b" * 64, (), (), ()),
        AdmissionStamp(RiskBook.PAPER, 0, "c" * 64),
        (),
        (),
        (),
        (),
        0,
        census,
    )


def test_checkpoint_data_roundtrip_never_supplies_the_original_physical_census(
    verified_cover_image: bytes,
) -> None:
    observed = _observation(_census(verified_cover_image))
    decoded = _nonflat_covers(observed)
    assert len(decoded) == 1
    assert _image(decoded[0]) == verified_cover_image
    with pytest.raises(NativePaperRecoveryUnavailableError, match="COMPLETE_PHYSICAL_CENSUS"):
        recovery_book_facts(observed)


def test_nonflat_requires_the_original_optional_census_instead_of_empty_default() -> None:
    with pytest.raises(NativePaperRecoveryUnavailableError, match="PROTECTION_CENSUS_REQUIRED"):
        _nonflat_covers(_observation(None))


@pytest.mark.parametrize("changed", ["publication", "primary_debt", "dispatch_debt"])
def test_original_protection_debts_and_current_publication_are_required(
    verified_cover_image: bytes,
    changed: str,
) -> None:
    census = _census(verified_cover_image)
    if changed == "publication":
        census = replace(census, publication_id="d" * 64)
    elif changed == "primary_debt":
        census = replace(census, pending_primary=((PUBLICATION, 0),))
    else:
        dispatch = DispatchKey("ti_" + "0" * 26, DispatchPurpose.PROTECT_STOP, 0, 0)
        census = replace(census, unresolved_dispatches=(dispatch,))
    with pytest.raises(NativePaperRecoveryUnavailableError, match="PROTECTION_CLOSURE_REQUIRED"):
        _nonflat_covers(_observation(census))


@pytest.mark.parametrize("changed", ["empty", "duplicate", "hash", "trade"])
def test_checkpoint_census_cannot_drop_duplicate_or_relabel_original_images(
    verified_cover_image: bytes,
    changed: str,
) -> None:
    census = _census(verified_cover_image)
    cell = census.checkpoints[0]
    checkpoints: tuple[tuple[str, str, bytes], ...]
    if changed == "empty":
        checkpoints = ()
    elif changed == "duplicate":
        checkpoints = (cell, cell)
    elif changed == "hash":
        checkpoints = ((cell[0], "d" * 64, cell[2]),)
    else:
        checkpoints = (("trd_changed", cell[1], cell[2]),)
    with pytest.raises(NativePaperRecoveryUnavailableError):
        _nonflat_covers(_observation(replace(census, checkpoints=checkpoints)))


@pytest.mark.parametrize(
    "status",
    [
        ProtectionStatus.PENDING,
        ProtectionStatus.MISSING,
        ProtectionStatus.UNKNOWN,
        ProtectionStatus.CLOSING,
        ProtectionStatus.FLAT,
    ],
)
def test_nonclosed_or_inconsistent_cover_never_becomes_recovered_protection(
    verified_cover_image: bytes,
    status: ProtectionStatus,
) -> None:
    cover = TypeAdapter(Cover).validate_json(verified_cover_image, strict=True)
    changed = _image(replace(cover, status=status))
    with pytest.raises(NativePaperRecoveryUnavailableError, match="CURRENT_COVER_REQUIRED"):
        _nonflat_covers(_observation(_census(changed)))


def test_cover_retry_debt_is_not_cleared_by_a_verified_status(verified_cover_image: bytes) -> None:
    cover = TypeAdapter(Cover).validate_json(verified_cover_image, strict=True)
    changed = _image(replace(cover, retry_pending=True))
    with pytest.raises(NativePaperRecoveryUnavailableError, match="CURRENT_COVER_REQUIRED"):
        _nonflat_covers(_observation(_census(changed)))


def test_foreign_census_is_rejected_before_any_donated_field() -> None:
    class Donated:
        def __getattribute__(self, name: str) -> object:
            raise AssertionError(f"a donated census field was read: {name}")

    observed = _observation(cast("NativePaperProtectionCensus", Donated()))
    with pytest.raises(NativePaperRecoveryUnavailableError, match="PROTECTION_CLOSURE_REQUIRED"):
        _nonflat_covers(observed)
