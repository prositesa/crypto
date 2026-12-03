"""PAPER operating facts carry exactly the injected AI-health producer (AI-HEALTH-PRODUCER).

The real NativePaperService factory path (actual Core, loopback public market) is the same as
test_native_paper_inputs; only the producer differs. The default stays unknown (None, None).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.service import test_native_paper_service as service_cases
from tests.unit.service.test_native_paper_fresh_bootstrap import _note_original_funding_pair_failure
from tests.unit.service.test_native_paper_initial_state import observe_original_setup_failure
from tests.unit.service.test_native_paper_inputs import _offloop_actual_core
from trader.sys.service import paper_inputs
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader.sys.service.paper_service import NativePaperService
from trader_domain.ai_health import AiHealthFacts
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


class _FixedAiHealth:
    """A stand-in producer with fixed facts; the real producer has its own brain tests."""

    def __init__(self, facts: AiHealthFacts) -> None:
        self.value = facts

    def facts(self) -> AiHealthFacts:
        return self.value


def test_real_paper_operating_facts_are_the_injected_producers_facts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    producer = _FixedAiHealth(AiHealthFacts(ai_available=True, malformed_ai_response=False))

    async def scenario() -> None:
        with loopback_rig() as rig, peer.LoopbackStreams() as streams:
            clock = rig.clock
            assert type(clock) is SystemClock
            async with (
                _offloop_actual_core(tmp_path, clock) as (settings, store, _core),
                service_cases._public(rig, streams, monkeypatch) as (source, parts, wiring),
            ):
                service = NativePaperService(
                    settings,
                    store,
                    public_source=source,
                    public_parts=parts,
                    wiring=wiring,
                    keys=(service_cases.BTC,),
                    ai_health=producer,
                )
                try:
                    with _note_original_funding_pair_failure(), observe_original_setup_failure():
                        assert type(await service.start()) is NativePaperRuntime
                    preview = service.preview_inputs
                    assert preview is not None
                    assert preview.parts.ai_health is producer
                    operating = preview.collector._operating
                    assert type(operating) is paper_inputs._Operating
                    assert preview.collector._ai_health is producer  # Unknown-facts fallback.
                    for produced in (
                        AiHealthFacts(ai_available=True, malformed_ai_response=False),
                        AiHealthFacts(ai_available=False, malformed_ai_response=True),
                        AiHealthFacts(ai_available=None, malformed_ai_response=None),
                    ):
                        producer.value = produced
                        facts = operating.operating()
                        assert facts is not None
                        assert (facts.ai_available, facts.malformed_ai_response) == (
                            produced.ai_available,
                            produced.malformed_ai_response,
                        )
                        assert facts.db_ok is True
                        assert facts.audit_ok is True
                finally:
                    await service.close()

    run_async(scenario())
