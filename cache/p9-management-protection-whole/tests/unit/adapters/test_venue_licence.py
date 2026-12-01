"""MV 4.6: VenueLicence(v) = the software live lock AND v's verifier row, minted only in
trader/adapters/base/license.py, re-minted for every write; anything else is VENUE_LOCKED."""

import ast
import asyncio
from pathlib import Path

import pytest

from tests.unit.adapters.gate_face_support import RowsData, SoftwareData
from trader.adapters.base.license import (
    VENUE_VERIFIER_ROWS,
    VenueLicence,
    VenueLicensing,
    VenueLockedError,
)
from trader_domain.venues import VenueId

ROOT = Path(__file__).resolve().parents[3]
DEADLINE = 1_000_000_000


def mint(licensing: VenueLicensing, venue: VenueId = VenueId.BYBIT) -> VenueLicence:
    return asyncio.run(licensing.mint(venue, deadline_ns=DEADLINE))


@pytest.mark.parametrize("venue", [VenueId.BINANCE, VenueId.BYBIT, VenueId.OKX])
def test_the_lock_and_the_venue_row_mint_that_venue_only(venue: VenueId) -> None:
    licence = mint(VenueLicensing(SoftwareData(), RowsData((VENUE_VERIFIER_ROWS[venue],))), venue)
    assert licence.venue is venue
    others = [other for other in VENUE_VERIFIER_ROWS if other is not venue]
    for other in others:
        with pytest.raises(VenueLockedError):
            mint(VenueLicensing(SoftwareData(), RowsData((VENUE_VERIFIER_ROWS[venue],))), other)


def test_the_verifier_rows_are_the_plan_rows() -> None:
    assert dict(VENUE_VERIFIER_ROWS) == {
        VenueId.BINANCE: "MV-V-BN",
        VenueId.BYBIT: "MV-V-BY",
        VenueId.OKX: "MV-V-OK",
    }


@pytest.mark.parametrize(
    ("software", "rows"),
    [
        (None, RowsData(("MV-V-BY",))),
        (SoftwareData(), None),
        (SoftwareData(value=False), RowsData(("MV-V-BY",))),
        (SoftwareData(1), RowsData(("MV-V-BY",))),
        (SoftwareData("True"), RowsData(("MV-V-BY",))),
        (SoftwareData(RuntimeError("producer")), RowsData(("MV-V-BY",))),
        (SoftwareData(), RowsData(None)),
        (SoftwareData(), RowsData(())),
        (SoftwareData(), RowsData(["MV-V-BY"])),
        (SoftwareData(), RowsData(("MV-V-OK", "MV-V-BN"))),
        (SoftwareData(), RowsData(("mv-v-by",))),
        (SoftwareData(), RowsData((b"MV-V-BY",))),
    ],
)
def test_every_missing_or_wrong_producer_is_venue_locked(software: object, rows: object) -> None:
    with pytest.raises(VenueLockedError):
        mint(VenueLicensing(software, rows))  # type: ignore[arg-type]


def test_kraken_has_no_verifier_row_and_is_never_licensed() -> None:
    with pytest.raises(VenueLockedError):
        mint(
            VenueLicensing(SoftwareData(), RowsData(tuple(VENUE_VERIFIER_ROWS.values()))),
            VenueId.KRAKEN,
        )


def test_the_row_is_not_read_while_the_lock_is_closed() -> None:
    class Never(RowsData):
        async def verifier_rows(self, *, deadline_ns: int) -> tuple[str, ...] | None:  # noqa: ARG002
            raise AssertionError("read while closed")

    with pytest.raises(VenueLockedError):
        mint(VenueLicensing(SoftwareData(value=False), Never(None)))


def test_a_licence_cannot_be_constructed_outside_the_mint() -> None:
    with pytest.raises(VenueLockedError):
        VenueLicence(VenueId.BYBIT, object())


def test_only_the_licence_module_constructs_a_venue_licence() -> None:
    """MV 4.6: VenueLicence is minted only in trader/adapters/base/license.py."""
    callers = []
    for path in sorted((ROOT / "src").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = (
                    node.func.id
                    if isinstance(node.func, ast.Name)
                    else getattr(node.func, "attr", None)
                )
                if name == "VenueLicence":
                    callers.append(path.relative_to(ROOT).as_posix())
    assert callers == ["src/trader/adapters/base/license.py"]
