"""Intent intake contracts with real L0 payloads and an injected risk gate."""

import asyncio
from decimal import Decimal
from typing import Any, NoReturn, cast

import pytest

from tests.unit.risk.support import make_approval, make_intent, make_verdict
from tests.unit.risk.test_intent_schema import VALID_SHAPES
from tests.unit.risk.test_protection_approval import _approval as management_approval
from tests.unit.risk.test_protection_approval import _intent as management_intent
from tests.unit.risk.test_protection_approval import _verdict as management_verdict
from trader.execution.intake import IntakeResult, IntentIntake, OccupiedInstruments
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentAction, IntentOrigin, TradeIntent
from trader_domain.risk_ports import GateAnswer


def answer_for(intent: TradeIntent, *, forged: bool = False) -> GateAnswer:
    if intent.action is IntentAction.MOVE_PROTECTION:
        assert intent == management_intent()
        verdict = management_verdict()
        management = management_approval()
        if forged:
            stop = management.stop.model_copy(update={"trigger_price": Decimal("81518.7")})
            management = management.model_copy(update={"stop": stop})
        return GateAnswer(verdict=verdict, approval=None, protection_approval=management)
    verdict = make_verdict(
        intent_id=intent.intent_id,
        book=intent.book,
        venue=intent.venue,
    )
    approval = make_approval(
        intent_id=intent.intent_id,
        book=intent.book,
        venue=intent.venue,
        verdict_hash=verdict.verdict_hash,
    )
    if forged:
        approval = approval.model_copy(update={"quantity": Decimal("0.031")})
    return GateAnswer(verdict=verdict, approval=approval)


class SpyRiskGate:
    def __init__(self, *, forged: bool = False) -> None:
        self.forged = forged
        self.evaluated: list[TradeIntent] = []
        self.rechecked: list[tuple[TradeIntent, GateAnswer]] = []

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        self.evaluated.append(intent)
        await asyncio.sleep(0)
        return answer_for(intent, forged=self.forged)

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        self.rechecked.append((intent, prior))
        await asyncio.sleep(0)
        return answer_for(intent, forged=self.forged) if self.forged else prior

    async def dry_run(self, _intent: TradeIntent) -> NoReturn:
        raise AssertionError("intake must not dry-run an order")

    async def feasibility(self, _intent: TradeIntent) -> NoReturn:
        raise AssertionError("intake must not perform a feasibility check")


def empty_occupancy() -> OccupiedInstruments:
    return OccupiedInstruments({})


def manual(intent: TradeIntent) -> TradeIntent:
    return TradeIntent.model_validate(
        {
            **intent.model_dump(mode="json"),
            "origin": "MANUAL",
            "decision_id": None,
            "authority_ref": None,
            "authority_kind": None,
            "authority_valid_until_utc_ns": None,
            "authority_scope": None,
        }
    )


def test_concurrent_identical_intents_share_one_evaluation() -> None:
    async def run() -> None:
        gate = SpyRiskGate()
        intake = IntentIntake(gate)
        intent = make_intent()
        results = await asyncio.gather(
            *(intake.evaluate(intent, empty_occupancy()) for _ in range(20))
        )
        assert len(gate.evaluated) == 1
        assert not results[0].replayed
        assert all(result.replayed for result in results[1:])
        assert all(result.answer is results[0].answer for result in results)

    asyncio.run(run())


def test_same_intent_id_with_changed_payload_is_refused_without_reevaluation() -> None:
    async def run() -> None:
        gate = SpyRiskGate()
        intake = IntentIntake(gate)
        intent = make_intent()
        first = await intake.evaluate(intent, empty_occupancy())
        changed = make_intent(entry_price="82760.10")
        assert changed.intent_id == intent.intent_id
        replay = await intake.evaluate(changed, empty_occupancy())
        assert replay.refusal is RiskCode.DUPLICATE_INTENT
        assert replay.replayed
        assert replay.answer is None
        unchanged = await intake.evaluate(intent, empty_occupancy())
        assert unchanged.answer is first.answer
        assert unchanged.replayed
        assert gate.evaluated == [intent]

    asyncio.run(run())


@pytest.mark.parametrize(
    ("intent_origin", "occupied_origin", "expected"),
    [
        (IntentOrigin.AI, IntentOrigin.MANUAL, RiskCode.SYMBOL_LOCKED_MANUAL),
        (IntentOrigin.MANUAL, IntentOrigin.AI, RiskCode.POSITION_CONFLICT),
        (IntentOrigin.AI, IntentOrigin.AI, RiskCode.POSITION_CONFLICT),
    ],
)
def test_ownership_and_second_entry_refusals_precede_risk(
    intent_origin: IntentOrigin,
    occupied_origin: IntentOrigin,
    expected: RiskCode,
) -> None:
    async def run() -> None:
        gate = SpyRiskGate()
        intake = IntentIntake(gate)
        intent = make_intent()
        if intent_origin is IntentOrigin.MANUAL:
            intent = manual(intent)
        occupancy = OccupiedInstruments({intent.instrument_key: occupied_origin})
        result = await intake.evaluate(intent, occupancy)
        assert result.refusal is expected
        assert result.answer is None
        assert not result.replayed
        assert gate.evaluated == []

    asyncio.run(run())


def test_same_symbol_on_another_venue_has_independent_ownership() -> None:
    async def run() -> None:
        gate = SpyRiskGate()
        intake = IntentIntake(gate)
        original = make_intent()
        other = make_intent(venue=ContractVenue.BYBIT_LINEAR.value)
        assert other.symbol == original.symbol
        assert other.instrument_key != original.instrument_key
        occupancy = OccupiedInstruments({original.instrument_key: IntentOrigin.MANUAL})
        result = await intake.evaluate(other, occupancy)
        assert result.answer is not None
        assert result.refusal is None
        assert gate.evaluated == [other]

    asyncio.run(run())


def test_recheck_uses_the_latest_answer_and_duplicate_returns_it() -> None:
    async def run() -> None:
        gate = SpyRiskGate()
        intake = IntentIntake(gate)
        intent = make_intent()
        first = await intake.evaluate(intent, empty_occupancy())
        assert first.answer is not None
        second = await intake.recheck(first, empty_occupancy())
        assert second.answer is first.answer
        assert not second.replayed
        assert gate.evaluated == [intent]
        assert gate.rechecked == [(intent, first.answer)]
        replay = await intake.evaluate(intent, empty_occupancy())
        assert replay.answer is second.answer
        assert replay.replayed
        assert len(gate.evaluated) == 1
        assert len(gate.rechecked) == 1

    asyncio.run(run())


def test_recheck_applies_changed_ownership_and_invalidates_stale_approval() -> None:
    async def run() -> None:
        gate = SpyRiskGate()
        intake = IntentIntake(gate)
        intent = make_intent()
        first = await intake.evaluate(intent, empty_occupancy())
        locked = OccupiedInstruments({intent.instrument_key: IntentOrigin.MANUAL})
        current = await intake.recheck(first, locked)
        assert current.refusal is RiskCode.SYMBOL_LOCKED_MANUAL
        assert current.answer is None
        with pytest.raises(ValueError, match="latest prior"):
            await intake.recheck(first, empty_occupancy())
        assert gate.rechecked == []

    asyncio.run(run())


def test_foreign_prior_result_cannot_be_rechecked() -> None:
    async def run() -> None:
        first_gate = SpyRiskGate()
        first = await IntentIntake(first_gate).evaluate(make_intent(), empty_occupancy())
        other_gate = SpyRiskGate()
        with pytest.raises(ValueError, match="does not hold"):
            await IntentIntake(other_gate).recheck(first, empty_occupancy())
        assert other_gate.rechecked == []

    asyncio.run(run())


@pytest.mark.parametrize("during_recheck", [False, True])
def test_unsealed_or_modified_approval_is_never_returned(during_recheck: bool) -> None:
    async def run() -> None:
        gate = SpyRiskGate()
        intake = IntentIntake(gate)
        intent = make_intent()
        prior = await intake.evaluate(intent, empty_occupancy())
        gate.forged = True
        if during_recheck:
            with pytest.raises(ValueError, match="approved order intent does not match its hash"):
                await intake.recheck(prior, empty_occupancy())
        else:
            other_intent = make_intent(trigger_ref="opp_01JD0000000000000000000000")
            with pytest.raises(ValueError, match="approved order intent does not match its hash"):
                await intake.evaluate(other_intent, empty_occupancy())
        assert gate.evaluated

    asyncio.run(run())


def test_occupancy_requires_native_instrument_keys_and_origins() -> None:
    with pytest.raises(ValueError, match="InstrumentKey"):
        OccupiedInstruments(cast("Any", {"BTCUSDT": IntentOrigin.AI}))
    with pytest.raises(ValueError, match="native origin"):
        OccupiedInstruments(cast("Any", {make_intent().instrument_key: "AI"}))


def test_intake_result_cannot_contain_both_answer_and_refusal() -> None:
    intent = make_intent()
    with pytest.raises(ValueError, match="exactly one"):
        IntakeResult(
            intent,
            answer=answer_for(intent),
            refusal=RiskCode.POSITION_CONFLICT,
        )


def test_modified_protection_approval_is_never_returned() -> None:
    async def run() -> None:
        gate = SpyRiskGate()
        intake = IntentIntake(gate)
        intent = management_intent()
        first = await intake.evaluate(intent, empty_occupancy())
        assert first.answer is not None
        assert first.answer.protection_approval is not None
        gate.forged = True
        with pytest.raises(ValueError, match="approved protection intent does not match its hash"):
            await intake.recheck(first, empty_occupancy())
        assert gate.evaluated == [intent]
        assert len(gate.rechecked) == 1

    asyncio.run(run())


class _Reached(Exception):  # noqa: N818 - a marker, not an error condition
    """The intent passed every local ownership rule and reached the RiskGate."""


class ReachGate(SpyRiskGate):
    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        self.evaluated.append(intent)
        raise _Reached


def _intent_for(action: IntentAction, origin: IntentOrigin) -> TradeIntent:
    shaped = (
        make_intent()
        if action is IntentAction.ENTER_LONG
        else TradeIntent.model_validate(VALID_SHAPES[action.value])
    )
    assert shaped.action is action
    return manual(shaped) if origin is IntentOrigin.MANUAL else shaped


def _expected_refusal(
    action: IntentAction, intent_origin: IntentOrigin, owner: IntentOrigin | None
) -> RiskCode | None:
    if owner is None:
        return None
    if intent_origin is IntentOrigin.AI and owner is IntentOrigin.MANUAL:
        return RiskCode.SYMBOL_LOCKED_MANUAL
    if intent_origin is IntentOrigin.MANUAL and owner is IntentOrigin.AI:
        reducing = {IntentAction.CLOSE, IntentAction.REDUCE, IntentAction.CANCEL_ENTRY}
        return None if action in reducing else RiskCode.POSITION_CONFLICT
    entries = {IntentAction.ENTER_LONG, IntentAction.ENTER_SHORT}
    return RiskCode.POSITION_CONFLICT if action in entries else None


@pytest.mark.parametrize("owner", [None, IntentOrigin.AI, IntentOrigin.MANUAL])
@pytest.mark.parametrize("intent_origin", list(IntentOrigin))
@pytest.mark.parametrize("action", list(IntentAction))
def test_every_action_and_owner_pair_follows_the_manual_close_rule(
    action: IntentAction, intent_origin: IntentOrigin, owner: IntentOrigin | None
) -> None:
    """Q17: he may close or reduce a brain-managed position; he may never add to it or move
    its stop from intake; the AI never touches his symbol; a second entry is refused."""

    async def run() -> None:
        gate = ReachGate()
        intake = IntentIntake(gate)
        intent = _intent_for(action, intent_origin)
        owners = {} if owner is None else {intent.instrument_key: owner}
        expected = _expected_refusal(action, intent_origin, owner)
        if expected is None:
            with pytest.raises(_Reached):
                await intake.evaluate(intent, OccupiedInstruments(owners))
            assert gate.evaluated == [intent]
            return
        result = await intake.evaluate(intent, OccupiedInstruments(owners))
        assert result.refusal is expected
        assert result.answer is None
        assert gate.evaluated == []

    asyncio.run(run())


def test_manual_close_of_an_ai_position_reaches_risk_with_the_ai_symbol_still_owned() -> None:
    async def run() -> None:
        gate = ReachGate()
        intake = IntentIntake(gate)
        for action in (IntentAction.CLOSE, IntentAction.REDUCE):
            intent = _intent_for(action, IntentOrigin.MANUAL)
            occupancy = OccupiedInstruments({intent.instrument_key: IntentOrigin.AI})
            with pytest.raises(_Reached):
                await intake.evaluate(intent, occupancy)
        assert [intent.action for intent in gate.evaluated] == [
            IntentAction.CLOSE,
            IntentAction.REDUCE,
        ]

    asyncio.run(run())


class _RestrictiveDataFence:
    """Scheduler-only DATA seam; returning None supplies no risk or startup authority."""

    def __init__(self) -> None:
        self.failure: RuntimeError | None = None
        self.checked: list[TradeIntent] = []

    def check(self, intent: TradeIntent) -> None:
        self.checked.append(intent)
        if self.failure is not None:
            raise self.failure


def test_bound_refusal_rechecks_after_real_await_and_does_not_cache_a_late_answer() -> None:
    """Original intake/SpyRisk DATA; no native account or restored-factory claim."""

    async def run() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        class PausedGate(SpyRiskGate):
            async def evaluate(self, intent: TradeIntent) -> GateAnswer:
                self.evaluated.append(intent)
                entered.set()
                await release.wait()
                return answer_for(intent)

        gate = PausedGate()
        fence = _RestrictiveDataFence()
        intake = IntentIntake(gate)
        intake.bind_entry_refusal(fence)
        intent = make_intent()
        pending = asyncio.create_task(intake.evaluate(intent, empty_occupancy()))
        try:
            await entered.wait()
            failure = RuntimeError("DECLARED_REVOKED_DATA")
            fence.failure = failure
        finally:
            release.set()
        with pytest.raises(RuntimeError) as caught:
            await pending
        assert caught.value is failure
        assert intake.latest(intent) is None
        assert gate.evaluated == [intent]
        assert len(fence.checked) >= 2

    asyncio.run(run())


def test_bound_refusal_cannot_be_replaced_and_blocks_cached_entry_without_risk_replay() -> None:
    async def run() -> None:
        gate = SpyRiskGate()
        fence = _RestrictiveDataFence()
        intake = IntentIntake(gate)
        intake.bind_entry_refusal(fence)
        intent = make_intent()
        original = await intake.evaluate(intent, empty_occupancy())
        assert original.answer is not None
        failure = RuntimeError("DECLARED_CURRENT_STARTUP_HELD_DATA")
        fence.failure = failure
        with pytest.raises(ValueError, match="FENCE_BINDING_REFUSED"):
            intake.bind_entry_refusal(_RestrictiveDataFence())
        with pytest.raises(RuntimeError) as caught:
            await intake.evaluate(intent, empty_occupancy())
        assert caught.value is failure
        assert gate.evaluated == [intent]
        assert intake.latest(intent) is original

    asyncio.run(run())


@pytest.mark.parametrize(
    "action",
    [
        IntentAction.CLOSE,
        IntentAction.REDUCE,
        IntentAction.CANCEL_ENTRY,
        IntentAction.MOVE_PROTECTION,
    ],
)
def test_new_entry_refusal_does_not_intercept_original_reduction_or_protection_risk(
    action: IntentAction,
) -> None:
    async def run() -> None:
        gate = ReachGate()
        fence = _RestrictiveDataFence()
        fence.failure = RuntimeError("MUST_NOT_REPLACE_REDUCTION_OR_PROTECTION_GUARDS")
        intake = IntentIntake(gate)
        intake.bind_entry_refusal(fence)
        intent = _intent_for(action, IntentOrigin.AI)
        with pytest.raises(_Reached):
            await intake.evaluate(intent, empty_occupancy())
        assert gate.evaluated == [intent]
        assert fence.checked == []

    asyncio.run(run())


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert IntentAction.CANCEL_ENTRY.value == "CANCEL_ENTRY"
    assert IntentAction.CLOSE.value == "CLOSE"
    assert IntentAction.MOVE_PROTECTION.value == "MOVE_PROTECTION"
    assert IntentAction.REDUCE.value == "REDUCE"
