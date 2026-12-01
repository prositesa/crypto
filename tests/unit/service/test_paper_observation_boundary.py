"""The PAPER observation error boundary keeps the original physical owner and refusals."""

import asyncio
from typing import cast

import pytest

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.support import make_intent
from tests.unit.risk.test_engine_evaluate import _rig, _world
from tests.unit.service.test_native_paper_fresh_bootstrap import _note_original_funding_pair_failure
from tests.unit.service.test_native_paper_initial_state import (
    InitialInputs,
    actual_initial_case,
    initial_inputs,
)
from trader.risk.engine import PreviewSource, RiskEngine
from trader.risk.native_paper import NativePaperRiskRepository
from trader.sys.service.paper_financial_source import NativePaperFinancialUnavailableError
from trader.sys.service.paper_recovery import (
    NativePaperRecoveryHeldError,
    NativePaperRecoveryUnavailableError,
)
from trader_domain.paper_observation import (
    PaperFinancialUnavailableError,
    PaperObservationHeldError,
)
from trader_domain.risk_codes import RiskCode

__all__ = ["initial_inputs"]


def test_actual_service_errors_keep_their_original_type_and_parent_contracts() -> None:
    held = NativePaperRecoveryHeldError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
    unavailable = NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
    assert type(held) is NativePaperRecoveryHeldError
    assert isinstance(held, NativePaperRecoveryUnavailableError)
    assert isinstance(held, PaperObservationHeldError)
    assert isinstance(held, RuntimeError)
    assert str(held) == "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
    assert type(unavailable) is NativePaperFinancialUnavailableError
    assert isinstance(unavailable, PaperFinancialUnavailableError)
    assert isinstance(unavailable, ValueError)
    assert str(unavailable) == "PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED"


def test_actual_paper_repository_observation_preserves_hold_and_other_failures(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            engine = RiskEngine(case.owner, cast("PreviewSource", object()))
            failure: list[Exception] = []
            received: list[int] = []

            async def observe(
                repository: NativePaperRiskRepository, *, deadline_ns: int
            ) -> tuple[()]:
                assert repository is case.owner
                received.append(deadline_ns)
                raise failure[0]

            with monkeypatch.context() as patch:
                patch.setattr(NativePaperRiskRepository, "observe_state_async", observe)
                failure[:] = [
                    NativePaperRecoveryHeldError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
                ]
                answer = await engine.evaluate(make_intent())
                assert answer.verdict.reason_codes == (RiskCode.STATE_NOT_RESTORED,)
                assert answer.approval is None
                assert len(received) == 1

                failure[:] = [
                    NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
                ]
                assert (
                    await engine._observe_native_state()
                    == "PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED"
                )

                other = NativePaperFinancialUnavailableError("OTHER_FINANCIAL_FAILURE")
                failure[:] = [other]
                with pytest.raises(NativePaperFinancialUnavailableError) as raised:
                    await engine._observe_native_state()
                assert raised.value is other

                plain = ValueError("unrelated value error")
                failure[:] = [plain]
                with pytest.raises(ValueError, match="unrelated value error") as raised_plain:
                    await engine._observe_native_state()
                assert raised_plain.value is plain

                failure[:] = [TimeoutError()]
                assert await engine._observe_native_state() == "PAPER_STATE_OBSERVATION_DEADLINE"
                count = len(received)
                assert (
                    await engine._observe_native_state(deadline_ns=0)
                    == "PAPER_STATE_OBSERVATION_DEADLINE"
                )
                assert len(received) == count

    with _note_original_funding_pair_failure():
        asyncio.run(scenario())


def test_non_native_paper_repository_never_observes_a_paper_full(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def unexpected(*_args: object, **_kwargs: object) -> tuple[()]:
        raise AssertionError("non-native repository started PAPER observation")

    monkeypatch.setattr(NativePaperRiskRepository, "observe_state_async", unexpected)
    engine = _rig(_world(entry_case())).engine
    assert asyncio.run(engine._observe_native_state()) is None
