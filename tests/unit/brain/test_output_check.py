"""Core B8 call/receipt binding; every provider answer here is synthetic DATA.

These tests exercise the new Core boundary, not provider authentication, readiness,
attestation or an order path. Existing B2 builders/parser and B4 remain unchanged.
"""

import hashlib
from typing import Final

import pytest

from tests.unit.brain.pack_builders import (
    ADVISOR,
    AS_OF_MS,
    DECISION,
    FORECAST,
    call_request,
    changed,
    evidence_pack,
    symbol_facts,
    text,
    valid_answer,
)
from tests.unit.brain.record_builders import call_result
from trader.agent.brain.check import OutputCheck
from trader_domain.arming_output import ArmingOutput
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_outputs import (
    Abstain,
    AdvisorV1,
    DecisionV1,
    ForecastV1,
    Parsed,
    SchemaMode,
    parse_output,
)
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_wire import BrainCallRequest, BrainCallResult, BrainReason, CallOutcome
from trader_domain.clock import ManualClock

START_NS: Final = AS_OF_MS * 1_000_000 + 20_000_000_000
DURATION_NS: Final = 300_000_000_000
DEADLINE_NS: Final = START_NS + DURATION_NS
ANSWER_NS: Final = START_NS + 4_000_000_000
OTHER_ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"
PACK: Final = evidence_pack()
PROVIDER: Final = ProviderId.CLAUDE_CLI


def _call(schema_id: str = FORECAST, *, pack: EvidencePack = PACK) -> BrainCallRequest:
    original = call_request(pack, schema_id)
    fields = original.model_dump()
    fields["deadline_utc_ns"] = DEADLINE_NS
    return BrainCallRequest.model_validate(fields)


def _answer(
    call: BrainCallRequest,
    *,
    raw: str | None = None,
    received_ns: int = ANSWER_NS,
) -> BrainCallResult:
    output = text(valid_answer(PACK, call.output_schema_id)) if raw is None else raw
    return call_result(
        request_id=call.request_id,
        account_id=call.account_id,
        model=call.model_id,
        output_json=output,
        output_sha256=hashlib.sha256(output.encode("utf-8")).hexdigest(),
        started_utc_ns=START_NS,
        received_utc_ns=received_ns,
        latency_ms=(received_ns - START_NS) // 1_000_000,
    )


def _check(
    schema_id: str = FORECAST,
    *,
    symbol: str | None = None,
    mode: SchemaMode = SchemaMode.NATIVE,
) -> tuple[OutputCheck, ManualClock, BrainCallRequest]:
    call = _call(schema_id)
    clock = ManualClock(START_NS)
    checker = OutputCheck(call, PACK, clock, provider=PROVIDER, symbol=symbol, mode=mode)
    clock.advance_ns(ANSWER_NS - START_NS)
    return checker, clock, call


def _reason(outcome: Parsed | ArmingOutput | Abstain, expected: BrainReason) -> Abstain:
    assert isinstance(outcome, Abstain)
    assert outcome.reason is expected
    assert all(0x20 <= ord(char) <= 0x7E for char in outcome.message)
    assert len(outcome.message) <= 200
    return outcome


@pytest.mark.parametrize(
    ("schema_id", "symbol", "answer_type"),
    [
        (FORECAST, None, ForecastV1),
        (ADVISOR, "BTCUSDT", AdvisorV1),
        (DECISION, "BTCUSDT", DecisionV1),
    ],
)
def test_native_answers_reach_the_existing_semantic_models(
    schema_id: str, symbol: str | None, answer_type: type[ForecastV1 | AdvisorV1 | DecisionV1]
) -> None:
    checker, _, call = _check(schema_id, symbol=symbol)
    outcome = checker.check(_answer(call))
    assert isinstance(outcome, Parsed)
    assert type(outcome.answer) is answer_type
    assert outcome.schema_id.value == schema_id


def test_core_receipt_at_the_exact_deadline_still_counts() -> None:
    call = _call()
    clock = ManualClock(START_NS)
    checker = OutputCheck(call, PACK, clock, provider=PROVIDER)
    clock.advance_ns(DURATION_NS)
    outcome = checker.check(_answer(call, received_ns=DEADLINE_NS))
    assert isinstance(outcome, Parsed)


def test_early_runner_time_cannot_hide_a_late_core_receipt() -> None:
    checker, clock, call = _check()
    clock.advance_ns(DEADLINE_NS - ANSWER_NS + 1)
    _reason(checker.check(_answer(call)), BrainReason.LATE)


def test_runner_receipt_after_deadline_is_dropped_even_before_core_deadline() -> None:
    checker, _, call = _check()
    _reason(checker.check(_answer(call, received_ns=DEADLINE_NS + 1)), BrainReason.LATE)


def test_wall_clock_step_cannot_extend_the_captured_monotonic_budget() -> None:
    checker, clock, call = _check()
    clock.advance_ns(DURATION_NS)
    clock.step_utc_ns(-DURATION_NS)
    _reason(checker.check(_answer(call)), BrainReason.LATE)


def test_core_wall_clock_regression_is_not_a_fresh_answer() -> None:
    checker, clock, call = _check()
    clock.step_utc_ns(-(ANSWER_NS - START_NS) - 1)
    _reason(checker.check(_answer(call)), BrainReason.STALE_RESPONSE)


def test_core_monotonic_regression_is_not_a_fresh_answer() -> None:
    class RegressingClock(ManualClock):
        reading: int = 1_000

        def monotonic_ns(self) -> int:
            return self.reading

    clock = RegressingClock(START_NS)
    clock.reading = 1_000
    call = _call()
    checker = OutputCheck(call, PACK, clock, provider=PROVIDER)
    clock.advance_ns(ANSWER_NS - START_NS)
    clock.reading = 999
    _reason(checker.check(_answer(call)), BrainReason.STALE_RESPONSE)


@pytest.mark.parametrize("field", ["started_utc_ns", "received_utc_ns"])
def test_runner_time_outside_this_call_is_not_accepted(field: str) -> None:
    checker, _, call = _check()
    value = START_NS - 1 if field == "started_utc_ns" else ANSWER_NS + 1
    result = _answer(call).model_copy(update={field: value})
    _reason(checker.check(result), BrainReason.STALE_RESPONSE)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("request_id", "req_00000000000000000000000000"),
        ("provider_id", ProviderId.CODEX_CLI),
        ("account_id", OTHER_ACCOUNT),
        ("model", "another-model"),
    ],
)
def test_an_otherwise_valid_result_of_another_call_is_refused(field: str, value: object) -> None:
    checker, _, call = _check()
    foreign = _answer(call).model_copy(update={field: value})
    _reason(checker.check(foreign), BrainReason.INVALID_OUTPUT)


@pytest.mark.parametrize(
    "why",
    [
        BrainReason.QUOTA_EXHAUSTED,
        BrainReason.NOT_SIGNED_IN,
        BrainReason.LOCKDOWN_VIOLATION,
        BrainReason.INVALID_OUTPUT,
        BrainReason.LATE,
    ],
)
def test_provider_abstention_preserves_its_reason_without_an_answer(why: BrainReason) -> None:
    checker, _, call = _check()
    abstention = _answer(call).model_copy(
        update={
            "outcome": CallOutcome.ABSTAIN,
            "reason": why,
            "output_json": None,
            "output_sha256": None,
            "lockdown_ok": why is not BrainReason.LOCKDOWN_VIOLATION,
        }
    )
    outcome = _reason(checker.check(abstention), why)
    assert outcome.message == "provider returned no answer"


def test_foreign_account_abstention_does_not_change_this_calls_reason() -> None:
    checker, _, call = _check()
    foreign = _answer(call).model_copy(
        update={
            "account_id": OTHER_ACCOUNT,
            "outcome": CallOutcome.ABSTAIN,
            "reason": BrainReason.QUOTA_EXHAUSTED,
            "output_json": None,
            "output_sha256": None,
        }
    )
    _reason(checker.check(foreign), BrainReason.INVALID_OUTPUT)


def test_unchecked_native_result_cannot_bypass_wire_validation_or_leak_payload() -> None:
    checker, _, call = _check()
    damaged = _answer(call).model_copy(update={"output_json": "sensitive synthetic payload"})
    outcome = _reason(checker.check(damaged), BrainReason.INVALID_OUTPUT)
    assert outcome.message == "invalid native result"
    assert "sensitive" not in repr(outcome)


def test_result_mapping_is_not_a_native_wire_result() -> None:
    checker, _, call = _check()
    _reason(checker.check(_answer(call).model_dump()), BrainReason.INVALID_OUTPUT)  # type: ignore[arg-type]


def test_exact_existing_validator_message_is_retained_for_a_repair_owner() -> None:
    checker, _, call = _check()
    raw = "{}"
    expected = parse_output(raw, FORECAST, call, PACK)
    outcome = checker.check(_answer(call, raw=raw))
    assert isinstance(expected, Abstain)
    assert outcome == expected


def test_wrong_pack_in_answer_is_dropped_by_the_original_grounding_check() -> None:
    checker, _, call = _check()
    raw = text(changed(valid_answer(PACK, FORECAST), "pack_hash", "pk_0000000000000000"))
    _reason(checker.check(_answer(call, raw=raw)), BrainReason.UNGROUNDED_OUTPUT)


def test_discussion_answer_must_name_the_bound_candidate() -> None:
    checker, _, call = _check(ADVISOR, symbol="ETHUSDT")
    _reason(checker.check(_answer(call)), BrainReason.UNGROUNDED_OUTPUT)


def test_extract_mode_uses_the_existing_parser_instead_of_searching_free_text() -> None:
    checker, _, call = _check(mode=SchemaMode.EXTRACT)
    raw = "preface " + text(valid_answer(PACK, FORECAST))
    _reason(checker.check(_answer(call, raw=raw)), BrainReason.AMBIGUOUS_OUTPUT)


def test_unchecked_request_is_revalidated_before_a_context_is_held() -> None:
    call = _call().model_copy(update={"deadline_utc_ns": True})
    with pytest.raises(ValueError, match="invalid native brain data"):
        OutputCheck(call, PACK, ManualClock(START_NS), provider=PROVIDER)


def test_request_mapping_is_not_accepted_by_shape() -> None:
    with pytest.raises(ValueError, match="invalid native brain data"):
        OutputCheck(_call().model_dump(), PACK, ManualClock(START_NS), provider=PROVIDER)  # type: ignore[arg-type]


def test_unsealed_native_pack_cannot_bypass_original_pack_validation() -> None:
    damaged = PACK.model_copy(update={"sections": ()})
    with pytest.raises(ValueError, match="invalid native brain data"):
        OutputCheck(_call(), damaged, ManualClock(START_NS), provider=PROVIDER)


def test_a_request_cannot_be_rebound_to_another_sealed_pack() -> None:
    other = evidence_pack(symbol_facts(mark="68000"))
    with pytest.raises(ValueError, match="request and evidence pack differ"):
        OutputCheck(_call(), other, ManualClock(START_NS), provider=PROVIDER)


@pytest.mark.parametrize("symbol", [None, "SOLUSDT", ""])
def test_discussion_context_requires_one_real_pack_candidate(symbol: str | None) -> None:
    with pytest.raises(ValueError, match="discussion checks one candidate"):
        OutputCheck(_call(ADVISOR), PACK, ManualClock(START_NS), provider=PROVIDER, symbol=symbol)


def test_forecast_context_cannot_silently_drop_the_other_pack_symbols() -> None:
    with pytest.raises(ValueError, match="forecast checks the whole pack"):
        OutputCheck(_call(), PACK, ManualClock(START_NS), provider=PROVIDER, symbol="BTCUSDT")


def test_a_mismatched_role_and_schema_cannot_produce_a_parsed_answer() -> None:
    call = _call().model_copy(update={"role": Role.BULL})
    clock = ManualClock(START_NS)
    checker = OutputCheck(call, PACK, clock, provider=PROVIDER)
    clock.advance_ns(ANSWER_NS - START_NS)
    outcome = _reason(checker.check(_answer(call)), BrainReason.INVALID_OUTPUT)
    assert outcome.message == "call context is inconsistent"


def test_caller_mutation_cannot_replace_the_contexts_original_account_binding() -> None:
    call = _call()
    original_result = _answer(call)
    clock = ManualClock(START_NS)
    checker = OutputCheck(call, PACK, clock, provider=PROVIDER)
    object.__setattr__(call, "account_id", OTHER_ACCOUNT)
    clock.advance_ns(ANSWER_NS - START_NS)
    assert isinstance(checker.check(original_result), Parsed)


def test_invalid_core_receipt_reading_cannot_be_treated_as_on_time() -> None:
    class InvalidReceiptClock(ManualClock):
        invalid = False

        def now_utc_ns(self) -> int:
            return True if self.invalid else super().now_utc_ns()

    call = _call()
    clock = InvalidReceiptClock(START_NS)
    checker = OutputCheck(call, PACK, clock, provider=PROVIDER)
    clock.invalid = True
    _reason(checker.check(_answer(call)), BrainReason.STALE_RESPONSE)
