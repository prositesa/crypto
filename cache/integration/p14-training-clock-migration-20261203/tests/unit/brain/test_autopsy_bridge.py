"""Closed AUTOPSY DTO and owner-refusal controls; no native publication is fabricated."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.learn.test_records import training_example
from trader.agent.brain.autopsy import AutopsyClient, AutopsyHeldError, AutopsyHoldReason
from trader.agent.brain.runtime import RuntimeRefusedError
from trader_domain.brain_autopsy import (
    PASS1,
    PASS2,
    AutopsyCompletion,
    AutopsyCoreRequest,
    AutopsyExampleRef,
    AutopsyPass1Completion,
    AutopsyPass1Input,
    AutopsyStorePass1Ref,
    autopsy_blind_input,
    autopsy_schema_bytes,
    autopsy_schema_id,
)
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import ManualClock
from trader_domain.learn_autopsy import (
    BudgetDecision,
    Pass1Record,
    require_outcome_blind,
)

if TYPE_CHECKING:
    from trader_domain.brain_autopsy import AutopsyPass

D = Decimal
HORIZON = 100
REVIEW_LIMIT = 20


def example_ref() -> AutopsyExampleRef:
    return AutopsyExampleRef.of(training_example())


def budget(example: AutopsyExampleRef) -> BudgetDecision:
    return BudgetDecision(
        trade_id=example.trade_id,
        provider=training_example().brains[0].provider,
        priority="LOWEST",
        used_today=0,
        max_per_day=REVIEW_LIMIT,
        decided_ns=10,
    )


def pass1_request(*, horizon: int = HORIZON) -> AutopsyCoreRequest:
    original = training_example()
    example = AutopsyExampleRef.of(original)
    return AutopsyCoreRequest.build(
        request_key=original.example_id + ":pass1",
        example=example,
        budget=budget(example),
        deadline_ns=horizon,
        wire=AutopsyPass1Input(blind=autopsy_blind_input(original)),
    )


def test_first_pass_wire_is_only_the_original_outcome_blind_projection() -> None:
    request = pass1_request()
    require_outcome_blind(AutopsyPass1Input)
    body = loads_strict(request.wire_bytes())
    assert isinstance(body, dict)
    assert set(body) == {"pass_no", "blind"}
    assert body["pass_no"] == PASS1
    assert set(AutopsyPass1Input.model_fields) == {"pass_no", "blind"}
    assert request.example == example_ref()
    assert request.budget.trade_id == request.example.trade_id
    assert "prior" not in body
    assert "budget" not in body
    assert "example" not in body


@pytest.mark.parametrize(
    ("pass_no", "schema_id", "fields"),
    [
        (PASS1, "brain.autopsy.pass1.v1", {"text"}),
        (
            PASS2,
            "brain.autopsy.pass2.v1",
            {"primary_cause", "contributing_causes", "loss_class", "text"},
        ),
    ],
)
def test_dedicated_closed_response_schemas(
    pass_no: AutopsyPass, schema_id: str, fields: set[str]
) -> None:
    assert autopsy_schema_id(pass_no) == schema_id
    schema = loads_strict(autopsy_schema_bytes(pass_no))
    assert isinstance(schema, dict)
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == fields


@pytest.mark.parametrize("bad_pass", [True, False, "1", 1.0])
def test_closed_pass_tag_requires_a_native_integer(bad_pass: object) -> None:
    with pytest.raises(ValidationError):
        AutopsyPass1Input.model_validate(
            {"pass_no": bad_pass, "blind": autopsy_blind_input(training_example())}
        )


def test_recovery_horizon_does_not_mint_another_work_id_or_rewrite_the_original() -> None:
    original = pass1_request()
    recovered = pass1_request(horizon=HORIZON * 2)
    assert original.request_id == recovered.request_id
    assert original.same_work(recovered)
    assert original.deadline_mono_ns == HORIZON
    assert recovered.deadline_mono_ns == HORIZON * 2


class OriginalStoreData:
    def __init__(self) -> None:
        self.example = example_ref()
        self.read_deadlines: list[int] = []
        self.ack_deadlines: list[int] = []

    async def autopsy_example_ref(
        self, example_id: str, *, deadline_ns: int
    ) -> AutopsyExampleRef | None:
        self.read_deadlines.append(deadline_ns)
        assert example_id == self.example.example_id
        return self.example

    async def autopsy_pass1_ref(
        self, example_id: str, pass1_record_sha256: str, *, deadline_ns: int
    ) -> AutopsyStorePass1Ref | None:
        del example_id, pass1_record_sha256
        self.ack_deadlines.append(deadline_ns)
        return None


class RefusingOriginalOwner:
    def __init__(self) -> None:
        self.error = RuntimeRefusedError("REQ2_WIRE_JOURNAL_CAPABILITY_UNAVAILABLE")
        self.reserve_deadlines: list[int] = []
        self.submit_deadlines: list[int] = []
        self.read_deadlines: list[int] = []

    async def reserve_autopsy(
        self, example: AutopsyExampleRef, *, deadline_ns: int
    ) -> BudgetDecision:
        self.reserve_deadlines.append(deadline_ns)
        return budget(example)

    async def submit_autopsy(
        self, request: AutopsyCoreRequest, *, deadline_ns: int
    ) -> AutopsyCompletion:
        del request
        self.submit_deadlines.append(deadline_ns)
        raise self.error

    async def read_pass1_original(
        self, example: AutopsyExampleRef, record: Pass1Record, *, deadline_ns: int
    ) -> AutopsyPass1Completion | None:
        del example, record
        self.read_deadlines.append(deadline_ns)
        return None


def test_missing_original_owner_holds_before_any_store_or_budget_operation() -> None:
    store = OriginalStoreData()
    client = AutopsyClient(ManualClock(0), store=store)
    with pytest.raises(AutopsyHeldError) as held:
        asyncio.run(client.reserve(store.example.example_id, deadline_ns=HORIZON))
    assert held.value.reason is AutopsyHoldReason.ORIGINAL_OWNER_UNAVAILABLE
    assert store.read_deadlines == []


def test_missing_original_store_cannot_spend_the_original_budget() -> None:
    original = RefusingOriginalOwner()
    client = AutopsyClient(ManualClock(0), owner=original)
    with pytest.raises(AutopsyHeldError) as held:
        asyncio.run(client.reserve(example_ref().example_id, deadline_ns=HORIZON))
    assert held.value.reason is AutopsyHoldReason.ORIGINAL_STORE_UNAVAILABLE
    assert original.reserve_deadlines == []


def test_original_refusal_and_unchanged_deadline_survive_the_bridge() -> None:
    async def scenario() -> None:
        clock = ManualClock(1000)
        store, original = OriginalStoreData(), RefusingOriginalOwner()
        client = AutopsyClient(clock, owner=original, store=store)
        reserved = await client.reserve(store.example.example_id, deadline_ns=HORIZON)
        request = await client.prepare_pass1(
            store.example.example_id,
            autopsy_blind_input(training_example()),
            reserved,
            request_key=store.example.example_id + ":pass1",
            deadline_ns=HORIZON,
        )
        clock.step_utc_ns(-1000)
        with pytest.raises(RuntimeRefusedError) as refused:
            await client.submit(request, deadline_ns=HORIZON)
        assert refused.value is original.error
        assert request.deadline_mono_ns == HORIZON
        assert store.read_deadlines == [HORIZON, HORIZON, HORIZON]
        assert original.reserve_deadlines == [HORIZON]
        assert original.submit_deadlines == [HORIZON]
        assert original.read_deadlines == []

    asyncio.run(scenario())
