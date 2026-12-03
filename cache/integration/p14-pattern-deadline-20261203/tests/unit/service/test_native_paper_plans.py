"""Real Store/Runtime negative custody controls, not G1/S9/approved plan proof.

The shared economic fixture is explicitly legacy declared DATA. No real native
financial source, ACTIVE read or approval is fabricated to obtain a positive.
Actual owned G1/S9/ACTIVE+Engine final-plan integration remains required.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.risk import test_native_paper_prepared_entry as prepared_cases
from trader.execution.intake import IntentIntake
from trader.sys.service.paper_plans import NativePaperPlans, NativePaperPlanUnavailableError
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.risk.engine import RiskEngine
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource
    from trader.sys.service.paper_runtime import NativePaperRuntime

native_financial_case = prepared_cases.financial_case
_SCOPE = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)


def _unsupported_source_inputs(
    runtime: NativePaperRuntime, engine: RiskEngine, financial: object
) -> dict[str, object]:
    # Unsupported financial-source input is rejected before the clock/market inputs.
    # The genuine supported Source/market path is covered by economic integration.
    return {
        "runtime": runtime,
        "financial": financial,
        "clock_bundle": object(),
        "market": object(),
        "intake": IntentIntake(engine),
        "scope": _SCOPE,
    }


def _attempt(values: dict[str, object]) -> NativePaperPlans:
    return NativePaperPlans(
        runtime=cast("NativePaperRuntime", values["runtime"]),
        financial=cast("NativePaperFinancialSource", values["financial"]),
        clock_bundle=cast("NativePaperClockBundle", values["clock_bundle"]),
        market=cast("BinanceMarketSource", values["market"]),
        intake=cast("IntentIntake", values["intake"]),
        scope=cast("VenueScope", values["scope"]),
    )


def test_paper_plans_real_started_owner_requires_genuine_financial_source(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            engine,
            _,
        ):
            before = repository._capture_root()
            with pytest.raises(
                NativePaperPlanUnavailableError, match=r"^PAPER_PLAN_FINANCIAL_SOURCE_REQUIRED$"
            ):
                _attempt(_unsupported_source_inputs(runtime, engine, native_financial_case.source))
            assert repository._capture_root() is before
            assert runtime.require_started_repository() is repository

    asyncio.run(scenario())
