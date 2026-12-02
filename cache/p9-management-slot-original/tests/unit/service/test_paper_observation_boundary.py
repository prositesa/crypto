"""The PAPER observation error boundary keeps the original physical owner and refusals."""

import asyncio
import json
from contextlib import suppress
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.support import make_intent
from tests.unit.risk.test_engine_evaluate import _rig, _world
from tests.unit.service.test_native_paper_fresh_bootstrap import (
    _note_original_funding_pair_failure,
    _published_mark_reception,
)
from tests.unit.service.test_native_paper_initial_state import (
    InitialInputs,
    actual_initial_case,
    initial_inputs,
)
from tests.unit.service.test_paper_funding_current_full import (
    _fresh_same_period,
    _hold_actual_writer,
)
from trader.risk.engine import PreviewSource, RiskEngine
from trader.risk.native_paper import NativePaperRiskRepository
from trader.sys.service.paper_financial_source import NativePaperFinancialUnavailableError
from trader.sys.service.paper_funding import PaperFundingUnavailableError
from trader.sys.service.paper_recovery import (
    NativePaperRecoveryHeldError,
    NativePaperRecoveryUnavailableError,
)
from trader_domain.clock import NS_PER_S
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
        async with actual_initial_case(initial_inputs, monkeypatch, keep_peer_live=True) as case:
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


@pytest.mark.parametrize("live_peer", [False, True], ids=["quiet", "live"])
def test_actual_observation_startup_requires_fresh_peer_across_full(  # noqa: PLR0915 - Keep the bounded original writer and peer lifetime together.
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, live_peer: bool
) -> None:
    """Hold the real writer past the same original age bound with a quiet or live peer."""

    async def scenario() -> None:  # noqa: PLR0915 - Keep owned task cleanup with the real writer hold.
        emitting = [True]
        with _hold_actual_writer("after_full") as (entered, release, observed):

            async def start() -> None:
                with _note_original_funding_pair_failure():
                    async with actual_initial_case(
                        initial_inputs, monkeypatch, peer_emitting=emitting
                    ):
                        pass

            task = asyncio.create_task(start())
            reached = asyncio.create_task(entered.wait())
            try:
                done, _ = await asyncio.wait(
                    (task, reached),
                    timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if reached not in done:
                    if task in done:
                        await task
                    raise AssertionError("original Writer boundary not reached")
                assert observed["full_returned"]
                origin = observed["origin"]
                received = _published_mark_reception(origin.market)
                assert received is not None
                if live_peer:
                    emitting[0] = True
                    facts = await _fresh_same_period(observed)
                    fresh_ns, cut_ns = facts["fresh_mono_ns"], facts["cut_mono_ns"]
                    assert type(fresh_ns) is int
                    assert type(cut_ns) is int
                    assert fresh_ns - cut_ns > origin.max_age_ns
                else:
                    assert not emitting[0]
                    until_expiry = received + origin.max_age_ns + 1 - origin.clock.monotonic_ns()
                    if until_expiry > 0:
                        await asyncio.wait_for(
                            asyncio.sleep(until_expiry / NS_PER_S),
                            FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
                        )
                    assert _published_mark_reception(origin.market) == received
                    assert origin.clock.monotonic_ns() - received > origin.max_age_ns
                release.set()
                if live_peer:
                    await task
                else:
                    with pytest.raises(PaperFundingUnavailableError) as raised:
                        await task
                    notes = getattr(raised.value, "__notes__", ())
                    prefix = "GENESIS-FUNDING-PAIR-DIAGNOSTIC "
                    matches = [
                        json.loads(note[len(prefix) :]) for note in notes if note.startswith(prefix)
                    ]
                    assert len(matches) == 1
                    assert matches[0]["matched_original_frame"]
                    assert "monotonic_fresh" in matches[0]["false_conditions"]
                    assert matches[0]["monotonic_age_ns"] > matches[0]["maximum_age_ns"]
            finally:
                release.set()
                if not reached.done():
                    reached.cancel()
                    with suppress(asyncio.CancelledError):
                        await reached
                if not task.done():
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task

    asyncio.run(scenario())
