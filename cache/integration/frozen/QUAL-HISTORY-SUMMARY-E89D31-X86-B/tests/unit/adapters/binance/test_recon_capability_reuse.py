"""Reuse the existing Binance income port for approved USDC perpetual facts."""

import asyncio
from decimal import Decimal

from tests.unit.adapters.binance.test_recon_reads import DEADLINE, sent
from trader.adapters.base.sbox_verbs import GateReadRequest
from trader.adapters.binance.recon_reads import INCOME_PAGE, BinanceReconReads, ListedInstrument
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.guard_wire import GateOutcome
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueIncome, VenueResult, VenueScope
from trader_domain.venues import InstrumentKey, VenueId
from trader_safebox.venues import build_read
from trader_safebox.wire import Venue

NOW = 1_790_000_000_000
USDC = InstrumentKey(ContractVenue.USD_M, "BTCUSDC")


def income_row(identity: int, kind: str, amount: str) -> dict[str, object]:
    return {
        "symbol": "BTCUSDC",
        "tranId": identity,
        "incomeType": kind,
        "income": amount,
        "asset": "USDC",
        "time": NOW,
    }


class ExistingIncomeGate:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self.rows = rows
        self.calls: list[GateReadRequest] = []

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        assert deadline_ns == DEADLINE
        assert request.read_id == "BN-UM-R-INCOME"
        built = build_read(Venue.BINANCE, request.segment, request.read_id, dict(request.params))
        assert built.path == "/fapi/v1/income"
        self.calls.append(request)
        return sent(request.request_id, self.rows)


def read(
    rows: list[dict[str, object]],
) -> tuple[VenueResult[tuple[VenueIncome, ...]], ExistingIncomeGate]:
    gate = ExistingIncomeGate(rows)
    reader = BinanceReconReads(
        VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M),
        reader=gate,
        clock=ManualClock(NOW * 1_000_000),
        listing={USDC: ListedInstrument(ContractFamily.CRYPTO_PERPETUAL, "USDC")},
    )
    return asyncio.run(reader.income_window(NOW - 1, NOW + 1, deadline_ns=DEADLINE)), gate


def test_existing_usdm_income_retains_usdc_assets_and_separate_actual_cash_effects() -> None:
    result, gate = read(
        [
            income_row(1, "REALIZED_PNL", "2"),
            income_row(2, "FUNDING_FEE", "-0.125"),
            income_row(3, "COMMISSION", "-0.02"),
            income_row(4, "TRANSFER", "10") | {"symbol": ""},
        ]
    )
    assert result.snapshot is not None
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert {row.asset for row in result.snapshot} == {"USDC"}
    assert {row.key for row in result.snapshot} == {USDC, None}
    assert sum((row.amount for row in result.snapshot), Decimal(0)) == Decimal("11.855")
    assert len(gate.calls) == 1
    assert dict(gate.calls[0].params) == {
        "startTime": str(NOW - 1),
        "endTime": str(NOW + 1),
        "limit": str(INCOME_PAGE),
    }


def test_existing_bounded_page_refusal_and_unknown_income_type_are_preserved() -> None:
    full, gate = read([income_row(index, "FUNDING_FEE", "-0.1") for index in range(INCOME_PAGE)])
    assert full.snapshot is None
    assert full.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert full.outcome.rule == "read:partial_page"
    assert len(gate.calls) == 1
    unknown, _ = read([income_row(1, "NEW_UNCLASSIFIED_VENUE_TYPE", "1")])
    assert unknown.snapshot is not None
    assert unknown.snapshot[0].income_type == "NEW_UNCLASSIFIED_VENUE_TYPE"
