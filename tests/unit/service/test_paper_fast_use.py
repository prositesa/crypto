"""Original durable PAPER accounting into FAST input; no native census acceptance."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal, localcontext
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.paper import DEADLINE, order
from tests.unit.paper.test_financial_root import counts, financial_rig, open_position
from tests.unit.risk.support import TRADE_ID
from trader.sys.service.paper_fast_use import (
    PaperFastTradeCensus,
    PaperFastUseBounds,
    PaperFastUseUnavailableError,
    paper_fast_book_use,
    paper_fast_financials,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.paper_financial import encode_financial
from trader_domain.risk_inputs import NativePaperSource, NativePaperSourceV2
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.venue_ports import DispatchToken

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.paper.test_financial_root import FinancialRig

_BOUNDS = PaperFastUseBounds(
    max_venues=4, max_open_trades=8, max_cash_nodes=10_000, max_source_chars=1_000_000
)


def _source(f: FinancialRig) -> NativePaperSource:
    cut = f.account().capture()
    return NativePaperSource(
        version=1,
        cut_json=encode_financial(cut).decode("utf-8"),
        policy_json=encode_financial(f.policy).decode("utf-8"),
    )


def _census(source: NativePaperSource) -> PaperFastTradeCensus:
    """Explicit public fixture census; this is not a claimed journal producer."""
    cut, _policy = source.validated_originals()
    return PaperFastTradeCensus(source.sha256, cut.inputs.utc_ns, (TRADE_ID,))


def test_actual_fast_fee_and_funding_are_reused_without_read_writes_or_restamping(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "original-fast-use") as f:
            request = order(f.r.settings.profiles[0])
            f.source.declare(request, fast=True)
            await f.r.venue.submit_order(
                DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE
            )
            f.r.inputs.publish()
            await f.r.venue.funding(
                request.key,
                "PUBLIC-PAPER-FAST-USE-FUNDING",
                Decimal("0.001"),
                utc_ns=f.r.clock.now_utc_ns(),
            )
            source = _source(f)
            census = _census(source)
            cut, _policy = source.validated_originals()
            before = counts(f)
            with localcontext() as context:
                context.prec = 2
                use = paper_fast_book_use(source, census=census, bounds=_BOUNDS)
            assert use.open_trades == 1
            assert use.day_loss_usd == Decimal("0.1505")
            assert use.day_start_equity_usd == Decimal(100000)
            assert use.as_of_utc_ns == cut.inputs.utc_ns
            assert cut.states[0].engines[0].income[0].amount == Decimal("-0.1")
            assert counts(f) == before
            assert encode_financial(f.account().capture()) == source.cut_json.encode()

    asyncio.run(scenario())


def test_actual_open_fast_position_does_not_substitute_for_missing_trade_census(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "missing-fast-census") as f:
            await open_position(f, fast=True)
            source = _source(f)
            cut, _policy = source.validated_originals()
            assert cut.account_graph.venues[0].positions[0].is_fast
            assert paper_fast_financials(source, bounds=_BOUNDS).day_loss_usd > 0
            with pytest.raises(
                PaperFastUseUnavailableError, match="COMPLETE_TRADE_CENSUS_REQUIRED"
            ):
                paper_fast_book_use(source, census=None, bounds=_BOUNDS)

    asyncio.run(scenario())


@pytest.mark.parametrize("change", ["source", "stamp", "bool-stamp", "duplicate", "invalid-id"])
def test_census_requires_its_original_cut_stamp_and_distinct_valid_trade_ids(
    tmp_path: Path, change: str
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / change) as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            source = _source(f)
            census = _census(source)
            if change == "source":
                census = replace(census, source_sha256="0" * 64)
            elif change == "stamp":
                census = replace(census, as_of_utc_ns=census.as_of_utc_ns + 1)
            elif change == "bool-stamp":
                census = replace(census, as_of_utc_ns=True)
            elif change == "duplicate":
                census = replace(census, entry_refs=(TRADE_ID, TRADE_ID))
            else:
                census = replace(census, entry_refs=("\x00",))
            with pytest.raises((PaperFastUseUnavailableError, ValidationError)):
                paper_fast_book_use(source, census=census, bounds=_BOUNDS)

    asyncio.run(scenario())


def test_explicit_empty_census_uses_actual_genesis_cash_but_missing_stays_unknown(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "actual-empty-book") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            source = _source(f)
            census = replace(_census(source), entry_refs=())
            use = paper_fast_book_use(source, census=census, bounds=_BOUNDS)
            assert use.open_trades == 0
            assert use.day_loss_usd == 0
            assert use.day_start_equity_usd == Decimal(100000)
            with pytest.raises(
                PaperFastUseUnavailableError, match="COMPLETE_TRADE_CENSUS_REQUIRED"
            ):
                paper_fast_book_use(source, census=None, bounds=_BOUNDS)

    asyncio.run(scenario())


@pytest.mark.parametrize("bound", ["cash", "source"])
def test_read_bounds_are_enforced_before_projecting_exact_accounting(
    tmp_path: Path, bound: str
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "bounded-fast-read") as f:
            await open_position(f, fast=True)
            source = _source(f)
            bounds = (
                replace(_BOUNDS, max_cash_nodes=1)
                if bound == "cash"
                else replace(_BOUNDS, max_source_chars=1)
            )
            with pytest.raises(PaperFastUseUnavailableError, match="READ_BOUND_EXCEEDED"):
                paper_fast_financials(source, bounds=bounds)

    asyncio.run(scenario())


def test_v2_risk_coordinates_need_their_own_same_source_census(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "v2-census") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            source = _source(f)
            cut, _policy = source.validated_originals()
            ledger = cut.inputs.reservation_ledger
            current = NativePaperSourceV2(
                version=2,
                economic_source=source,
                economic_event_id="1" * 64,
                economic_audit_sequence=1,
                risk_publication_id="2" * 64,
                risk_revision=ledger.revision,
                risk_audit_head="3" * 64,
                risk_ledger_json=canonical_bytes(
                    TypeAdapter(ReservationLedger).dump_python(ledger, mode="json")
                ).decode("ascii"),
            )
            census = replace(_census(source), entry_refs=())
            with pytest.raises(PaperFastUseUnavailableError, match="TRADE_CENSUS_CUT_CHANGED"):
                paper_fast_book_use(current, census=census, bounds=_BOUNDS)
            census = replace(census, source_sha256=current.sha256)
            use = paper_fast_book_use(current, census=census, bounds=_BOUNDS)
            assert use.as_of_utc_ns == cut.inputs.utc_ns
            assert use.open_trades == 0
            original = paper_fast_book_use(current, census=None, bounds=_BOUNDS)
            assert original == use

    asyncio.run(scenario())


@pytest.mark.parametrize("value", [0, -1, True])
def test_read_allocations_must_be_explicit_positive_integers(value: int) -> None:
    with pytest.raises(ValueError, match="EXPLICIT_POSITIVE_READ_BOUNDS"):
        replace(_BOUNDS, max_venues=value)
