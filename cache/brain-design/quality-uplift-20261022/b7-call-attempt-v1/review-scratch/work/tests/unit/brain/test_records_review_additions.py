"""Reviewer-proposed additions to tests/unit/brain/test_records.py (B7 CALL_ATTEMPT candidate).

Each test names the reviewer mutants (review_mutants.py, RMnn) it kills. They reuse the candidate
test module's builders; on adoption they belong in test_records.py itself.
"""

import json
from typing import Final

import pytest
from pydantic import ValidationError

from tests.unit.brain.discussion_builders import PACK_REF, SYMBOL
from tests.unit.brain.pack_builders import CYCLE, evidence_pack, symbol_facts
from tests.unit.brain.record_builders import OTHER_SHA, PACK_SHA, ai_call, call_result
from tests.unit.brain.test_records import (
    AGY_MODEL,
    BEGIN,
    BOUND,
    RESULT,
    R,
    S,
    ST,
    attempt_request,
    binding,
    forecaster,
    frame_of,
    refused,
)
from trader_domain.brain_catalog import ProviderId as P
from trader_domain.brain_catalog import Role
from trader_domain.brain_ids import cycle_id_of, episode_id_of, request_id_of
from trader_domain.brain_records import (
    AttemptBinding,
    AttemptError,
    AttemptFault,
    CallAttemptRecord,
    CheckStatus,
    attempt_states,
    text_pair_sha256,
)
from trader_domain.brain_wire import CallPurpose
from trader_domain.canonical_json import canonical_bytes

OTHER_SYMBOL: Final = "ETHUSDT"
ADVISOR_SCHEMA: Final = "brain.advisor.v1"


def advisor_request_id(round_no: int = 1, symbol: str = SYMBOL) -> str:
    return request_id_of(episode_id_of(CYCLE, symbol), Role.RISK, P.CODEX_CLI, 0, round_no=round_no)


ADVISOR: Final = binding(
    attempt_request(request_id=advisor_request_id(), role=Role.RISK, output_schema_id=ADVISOR_SCHEMA),
    provider=P.CODEX_CLI,
    symbol=SYMBOL,
    round_no=1,
)


def advisor_call(round_no: int = 1, symbol: str = SYMBOL):  # type: ignore[no-untyped-def]
    request = advisor_request_id(round_no, symbol)
    return ai_call(
        request_id=request, episode_id=episode_id_of(CYCLE, symbol), symbol=symbol, role=Role.RISK,
        round_no=round_no, output_schema_id=ADVISOR_SCHEMA,
        result=call_result(request_id=request, provider_id=P.CODEX_CLI),
        prompt_sha256=ADVISOR.text_pair_sha256,
    )  # fmt: skip


def forecast_call_as(role: Role, provider: P, cycle: str = CYCLE):  # type: ignore[no-untyped-def]
    request = request_id_of(cycle, role, provider, 0)
    return ai_call(
        request_id=request, cycle_id=cycle, role=role,
        result=call_result(request_id=request, provider_id=provider),
        prompt_sha256=BOUND.text_pair_sha256,
    )  # fmt: skip


# --- RM02..RM11: mismatches names exactly the fields that differ, also those not in request_id --


def test_mismatches_names_exactly_the_fields_that_differ() -> None:
    pair = BOUND.text_pair_sha256
    # Not derived from request_id: a result for another schema must never close the BEGIN (RM02).
    other_schema = ai_call(prompt_sha256=pair, output_schema_id=ADVISOR_SCHEMA)
    assert BOUND.mismatches(other_schema) == ("output_schema_id",)
    with pytest.raises(AttemptError) as broken:
        attempt_states([BEGIN, other_schema])
    assert (broken.value.position, broken.value.fault) == (1, AttemptFault.RESULT_MISMATCH)
    # Another market pack (RM04, RM05) and a PROBE result for a DECISION BEGIN (RM03).
    other = evidence_pack(symbol_facts())
    moved = ai_call(prompt_sha256=pair, pack_sha256=other.content_sha256(), pack_ref=other.pack_ref)
    assert BOUND.mismatches(moved) == ("pack_sha256", "pack_ref")
    probe = ai_call(
        prompt_sha256=pair, purpose=CallPurpose.PROBE, pack_sha256=None, pack_ref=None,
        check=CheckStatus.NOT_CHECKED,
    )  # fmt: skip
    assert BOUND.mismatches(probe) == ("purpose", "pack_sha256", "pack_ref")
    # Fields folded into request_id are still named (RM06, RM07, RM08).
    assert BOUND.mismatches(forecast_call_as(Role.FORECASTER, P.AGY_CLI)) == (
        "request_id", "provider_id",
    )  # fmt: skip
    assert BOUND.mismatches(forecast_call_as(Role.SCREENER, P.CLAUDE_CLI)) == ("request_id", "role")
    later_cycle = cycle_id_of(1_792_001_700_000)
    assert later_cycle != CYCLE
    assert BOUND.mismatches(forecast_call_as(Role.FORECASTER, P.CLAUDE_CLI, later_cycle)) == (
        "request_id", "cycle_id",
    )  # fmt: skip
    # A discussion BEGIN: round, episode and symbol (RM09, RM10, RM11).
    assert ADVISOR.mismatches(advisor_call()) == ()
    assert ADVISOR.mismatches(advisor_call(round_no=2)) == ("request_id", "round_no")
    assert ADVISOR.mismatches(advisor_call(symbol=OTHER_SYMBOL)) == (
        "request_id", "episode_id", "symbol",
    )  # fmt: skip


# --- RM01: a BEGIN holds the binding only (every refusal field, not just stage) ---------------


def test_a_begin_refuses_every_refusal_field() -> None:
    body = json.loads(canonical_bytes(BEGIN.body()))
    extras = (
        {"stage": "ADMISSION"}, {"reason": "NO_RESPONSE"}, {"handoff": "ATTEMPTED"},
        {"handoff": "NOT_ATTEMPTED"}, {"response_frame_sha256": OTHER_SHA},
    )  # fmt: skip
    for extra in extras:
        with pytest.raises(ValidationError, match="binding only"):
            CallAttemptRecord.model_validate_json(canonical_bytes({**body, **extra}))


# --- RM12, RM13, RM14, RM29: a stored binding keeps its scope and pack rules ---------------------


def test_a_stored_binding_keeps_its_scope_round_and_pack_rules() -> None:
    data = dict(BOUND)
    with pytest.raises(ValidationError, match="names its episode"):
        AttemptBinding.model_validate({**data, "symbol": SYMBOL})
    with pytest.raises(ValidationError, match="forecast call is round 0"):
        AttemptBinding.model_validate({**data, "round_no": 1})
    other_episode = episode_id_of(CYCLE, OTHER_SYMBOL)
    forged = {
        **dict(ADVISOR),
        "episode_id": other_episode,
        "request_id": request_id_of(other_episode, Role.RISK, P.CODEX_CLI, 0, round_no=1),
    }
    with pytest.raises(ValidationError, match="episode_id is not the id"):
        AttemptBinding.model_validate(forged)
    probe_request = attempt_request(purpose=CallPurpose.PROBE, pack_sha256=None, pack_ref=None)
    probe = dict(binding(probe_request, pack=None))
    for extra in ({"full_pack_sha256": OTHER_SHA}, {"pack_sha256": PACK_SHA, "pack_ref": PACK_REF}):
        with pytest.raises(ValidationError, match="market pack"):
            AttemptBinding.model_validate({**probe, **extra})


# --- RM18, RM19: a DUPLICATE refusal never closes nor downgrades an open attempt -----------------


def test_a_duplicate_refusal_never_closes_or_downgrades_an_attempt() -> None:
    duplicate = refused(S.ADMISSION, R.DUPLICATE_REQUEST)
    (status,) = attempt_states([BEGIN, duplicate])
    assert (status.state, status.positions) == (ST.OPEN_MAYBE_SENT, (0, 1))
    (status,) = attempt_states([BEGIN, duplicate, RESULT])
    assert (status.state, status.positions) == (ST.RESULT, (0, 1, 2))
    (status,) = attempt_states([BEGIN, duplicate, refused(S.EXCHANGE, R.NO_RESPONSE)])
    assert status.state is ST.REFUSED_MAYBE_SENT
    (status,) = attempt_states([BEGIN, refused(S.EXCHANGE, R.LINK_FAILED), duplicate])
    assert status.state is ST.REFUSED_MAYBE_SENT


# --- RM20: only DUPLICATE_REQUEST may follow a used id, an ADMISSION-only id included ------------


def test_a_second_admission_refusal_of_a_used_id_is_a_duplicate_or_a_fault() -> None:
    deadline = refused(S.ADMISSION, R.DEADLINE_EXHAUSTED)
    (status,) = attempt_states([deadline, refused(S.ADMISSION, R.DUPLICATE_REQUEST)])
    assert (status.state, status.positions) == (ST.REFUSED_BEFORE_BEGIN, (0, 1))
    with pytest.raises(AttemptError) as broken:
        attempt_states([deadline, deadline])
    assert (broken.value.position, broken.value.fault) == (1, AttemptFault.ADMISSION_AFTER_USE)


# --- RM22: ids come back in the order of their first record, whatever their values --------------


def test_attempt_states_keeps_the_order_of_first_records() -> None:
    codex = forecaster(P.CODEX_CLI, "gpt-5-codex")
    gemini = forecaster(P.AGY_CLI, AGY_MODEL)
    records = [
        refused(S.ADMISSION, R.DEADLINE_EXHAUSTED, codex),
        BEGIN,
        CallAttemptRecord.begin(gemini, at_utc_ns=BEGIN.at_utc_ns),
    ]
    expected = [codex.request_id, BOUND.request_id, gemini.request_id]
    assert [status.request_id for status in attempt_states(records)] == expected
    assert [status.request_id for status in attempt_states(records[::-1])] == expected[::-1]


# --- RM23, RM24: the nested binding is as strict as the record --------------------------------


def test_the_nested_binding_refuses_an_unknown_field_a_float_and_a_numeric_string() -> None:
    body = json.loads(canonical_bytes(BEGIN.body()))
    inner = body["binding"]
    forged = (
        canonical_bytes({**body, "binding": {**inner, "note": "x"}}),
        canonical_bytes({**body, "binding": {**inner, "received_utc_ns": BEGIN.at_utc_ns}}),
        json.dumps({**body, "binding": {**inner, "attempt": 0.0}}).encode("ascii"),
        json.dumps({**body, "binding": {**inner, "round_no": "0"}}).encode("ascii"),
    )
    for line in forged:
        with pytest.raises(ValidationError):
            CallAttemptRecord.model_validate_json(line)


# --- RM15, RM16: the documented TypeErrors ----------------------------------------------------


def test_the_hash_helpers_refuse_values_of_another_type() -> None:
    request = attempt_request()
    with pytest.raises(TypeError, match="texts are str"):
        text_pair_sha256(b"charter", request.user_text)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="BrainCallRequest"):
        AttemptBinding.of_call(
            request.model_dump(), frame_of(request), None,  # type: ignore[arg-type]
            provider_id=P.CLAUDE_CLI, symbol=None, round_no=0, attempt=0,
        )  # fmt: skip


# --- RM25, RM35: a LOCAL_REFUSAL always names its handoff (a missing one never reads NOT SENT) --


def test_a_refusal_without_its_handoff_is_refused() -> None:
    body = json.loads(canonical_bytes(refused(S.EXCHANGE, R.NO_RESPONSE).body()))
    with pytest.raises(ValidationError, match="names its stage, reason and handoff"):
        CallAttemptRecord.model_validate_json(canonical_bytes({**body, "handoff": None}))
