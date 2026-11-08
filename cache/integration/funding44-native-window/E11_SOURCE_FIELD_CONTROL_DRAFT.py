"""UNRUN genuine native metadata control for Root's owned funding test module.

When appending the function there, reuse its existing actual_public_owner/BTC/
run_async imports. No source mutation is proposed. Product getter cause must be
observed on original549 before any producer remedy.
"""

import json

import pytest

from tests.unit.marketdata.support import run_async
from tests.unit.service.test_paper_funding import BTC, actual_public_owner
from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.sys.service.paper_funding import NativePaperFunding, PaperFundingUnavailableError
from trader_domain.clock import NS_PER_S


@pytest.mark.parametrize("attribute", ["_bundle", "_hub"])
@pytest.mark.parametrize("phase", ["constructor", "current"])
def test_actual_source_field_property_refuses_before_its_getter(
    monkeypatch: pytest.MonkeyPatch, attribute: str, phase: str
) -> None:
    async def scenario() -> None:
        async with actual_public_owner() as (source, owner):
            original_value = getattr(source, attribute)
            transport = source._bundle._transport
            assert type(transport) is Httpx2Transport
            assert transport._in_flight == 0
            calls = 0
            candidate: NativePaperFunding | None = None
            refusal: str | None = None

            def donated(actual: object) -> object:
                nonlocal calls
                assert actual is source
                calls += 1
                return original_value

            try:
                with monkeypatch.context() as patch:
                    # These are genuine original instance fields. A new class
                    # descriptor must not run before the original-source fence.
                    patch.setattr(BinanceMarketSource, attribute, property(donated), raising=False)
                    try:
                        if phase == "constructor":
                            candidate = NativePaperFunding(source, (BTC,))
                        else:
                            owner.capture(max_age_ns=NS_PER_S)
                    except PaperFundingUnavailableError as error:
                        refusal = str(error)
            finally:
                # The class property is restored before actual owner/HTTP
                # cleanup. Preserve a constructed original candidate, if any.
                if candidate is not None:
                    candidate.close()

            diagnostic = {
                "attribute": attribute,
                "phase": phase,
                "donated_calls": calls,
                "candidate_constructed": candidate is not None,
                "refusal": refusal,
            }
            assert calls == 0, "FUNDING-SOURCE-FIELD-DIAGNOSTIC " + json.dumps(
                diagnostic, sort_keys=True
            )
            assert refusal == "PAPER_FUNDING_ORIGINAL_SOURCE_CHANGED"
            owner.require_source(source, (BTC,))
            with pytest.raises(
                PaperFundingUnavailableError,
                match=r"^PAPER_FUNDING_OWNED_CLOCK_UNAVAILABLE$",
            ):
                # Healthy restoration is only the original unstarted-clock
                # refusal. It never substitutes for the source-census oracle.
                owner.capture(max_age_ns=NS_PER_S)
            assert transport._in_flight == 0

    run_async(scenario())
