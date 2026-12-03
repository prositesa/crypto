"""Real MANAGEMENT codec boundaries, original facts and legacy compatibility."""

import hashlib
import json
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.brain.management_builders import (
    DEADLINE_NS,
    PROVIDER,
    management_pack,
    management_position,
    management_request,
    management_review_record,
)
from tests.unit.brain.management_builders import (
    management_reply as review_text,
)
from tests.unit.brain.test_invocation_wire import invocation
from tests.unit.brain.test_wire import call_request
from trader_domain.brain_ids import management_episode_id_of, management_request_id_of
from trader_domain.brain_invocation import InvocationKind, invocation_id_of
from trader_domain.brain_management import (
    ManagementHistoryV1,
    ManagementPresentV1,
    ManagementRiskV1,
    ManagementScopeV1,
    management_pack_from_bytes,
    management_scope_of,
    native_management_pack,
)
from trader_domain.brain_management_context import (
    PreparedManagementContext,
    management_result_of,
)
from trader_domain.brain_outputs import Abstain, Parsed, schema_bytes
from trader_domain.brain_records import (
    GENESIS_HASH,
    JournalEntry,
    ManagementReviewRecord,
    read_entry,
)
from trader_domain.brain_wire import (
    LINK_VERBS_TO_RUNNER,
    BrainCallRequest,
    BrainInvocationV1,
    InvocationMetadataV1,
    LinkFrame,
    LinkVerb,
    ManagementCallRequest,
    decode_frame,
    encode_frame,
    native_request,
    request_sha256,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.manage_review import ReviewV2, ReviewV2Action


def test_sparse_recovery_preserves_unknown_history_and_real_scope_identity() -> None:
    pack = management_pack()
    assert management_pack_from_bytes(pack.document) == pack
    assert set(pack.native_document().positions[0].history.model_dump().values()) == {"UNKNOWN"}
    scope = management_request(pack).scope
    assert scope.review_id.startswith("mrv_")
    assert scope.episode_id == management_episode_id_of(scope.review_id)
    assert management_request_id_of(scope.review_id, PROVIDER) != scope.review_id
    assert scope.positions[0].state_ver == 7
    changed = management_scope_of(
        pack, original_request_ref=scope.original_request_ref, deadline_utc_ns=DEADLINE_NS + 1
    )
    assert changed.review_id != scope.review_id
    assert changed.episode_id != scope.episode_id


def test_exchange_snapshot_is_not_compared_to_the_core_utc_domain() -> None:
    pack = management_pack(as_of_ns=DEADLINE_NS + 1000)
    request = management_request(pack)
    assert PreparedManagementContext(request, pack).pack == pack
    original = management_review_record()
    fields = {
        **original.model_dump(),
        "scope": request.scope,
        "request_id": request.request_id,
        "pack_document": request.user_text,
        "request_sha256": request_sha256(request),
    }
    assert ManagementReviewRecord.model_validate(fields).scope == request.scope


@pytest.mark.parametrize(
    "changed", ["producer_ref", "evidence_ref", "original_request_ref", "deadline_utc_ns"]
)
def test_original_scope_cannot_be_mutated_without_changing_its_identity(changed: str) -> None:
    original = management_request().scope
    fields = original.model_dump()
    fields[changed] = DEADLINE_NS + 1 if changed == "deadline_utc_ns" else "other:identity"
    with pytest.raises(ValidationError):
        ManagementScopeV1.model_validate(fields)


def test_management_request_round_trips_in_the_existing_final_native_composite() -> None:
    request = management_request()
    schema = schema_bytes("review.v2")
    digest = request_sha256(request)
    context = InvocationMetadataV1(
        v=1,
        provider_id=PROVIDER,
        runner_uid=1131,
        start_nonce="0" * 32,
        call_id=invocation_id_of("a" * 64, digest, InvocationKind.FINAL),
        episode_id=request.scope.episode_id,
        kind=InvocationKind.FINAL,
        probe_only=False,
        request_sha256=digest,
        dispatch_record_hash="a" * 64,
        scope_record_hash="b" * 64,
        issued_utc_ns=2000,
        deadline_utc_ns=DEADLINE_NS,
        output_schema_id="review.v2",
        schema_sha256=hashlib.sha256(schema).hexdigest(),
    )
    frame = LinkFrame(
        LinkVerb.CALL_INVOKE,
        BrainInvocationV1(
            context=context, request=request, output_schema_json=schema.decode("ascii")
        ),
    )
    restored = decode_frame(encode_frame(frame), accept=LINK_VERBS_TO_RUNNER)
    assert restored == frame
    assert isinstance(restored.body, BrainInvocationV1)
    assert type(restored.body.request) is ManagementCallRequest


def test_ordinary_wire_keeps_its_original_fields_and_cannot_accept_management_ids() -> None:
    old = call_request()
    assert native_request(old).model_dump() == old.model_dump()
    assert "scope" not in old.model_dump()
    frame = invocation()
    assert (
        decode_frame(
            encode_frame(LinkFrame(LinkVerb.CALL_INVOKE, frame)), accept=LINK_VERBS_TO_RUNNER
        ).body
        == frame
    )
    for field, value in (
        ("cycle_id", management_request().cycle_id),
        ("pack_ref", management_request().pack_ref),
        ("output_schema_id", "review.v2"),
    ):
        with pytest.raises(ValidationError):
            BrainCallRequest.model_validate({**old.model_dump(), field: value})


def test_prepared_context_binds_actual_prompt_pack_and_does_not_borrow_mutable_request() -> None:
    pack, request = management_pack(), management_request()
    prepared = PreparedManagementContext(request, pack)
    object.__setattr__(request, "user_text", "unrelated facts")
    assert prepared.request.user_text == pack.document.decode("ascii")
    with pytest.raises(ValueError, match="original pack"):
        PreparedManagementContext(request, pack)
    with pytest.raises(ValueError, match="instruction"):
        PreparedManagementContext(management_request(system_text="missing pack reference"), pack)
    object.__setattr__(request.scope, "deadline_utc_ns", DEADLINE_NS + 1)
    with pytest.raises(ValidationError):
        native_request(request)


def test_pack_hash_and_index_cannot_be_replaced_independently() -> None:
    pack = management_pack()
    object.__setattr__(pack, "pack_ref", "mpk_" + "1" * 26)
    with pytest.raises(ValueError, match="identity differs"):
        native_management_pack(pack)
    document = json.loads(management_pack().document)
    document["positions"][0]["state_ver"] = True
    with pytest.raises(ValidationError):
        management_pack_from_bytes(canonical_bytes(document))


def test_original_request_record_reads_back_and_refuses_a_foreign_pack() -> None:
    record = management_review_record()
    entry = JournalEntry.seal(GENESIS_HASH, record)
    assert read_entry(entry.line()) == entry
    changed = management_pack(evidence_ref="position:FULL:18")
    with pytest.raises(ValidationError):
        ManagementReviewRecord.model_validate(
            {**record.model_dump(), "pack_document": changed.document.decode("ascii")}
        )


@pytest.mark.parametrize("action", ["HOLD", "RE_STUDY"])
def test_sparse_semantic_results_and_replay_share_one_kernel(action: str) -> None:
    pack = management_pack()
    raw = review_text(pack.pack_ref, action=action)
    prepared = PreparedManagementContext(management_request(pack), pack)
    actual = prepared.validate_result(raw)
    assert actual == management_result_of(pack, raw)
    assert type(actual) is Parsed
    assert isinstance(actual.answer, ReviewV2)
    assert actual.answer.positions[0].action is ReviewV2Action(action)
    assert type(prepared.validate_result(review_text(pack.pack_ref, version=8))) is Abstain


@pytest.mark.parametrize("action", ["CLOSE", "TIGHTEN_STOP"])
def test_missing_present_facts_never_become_an_actionable_recovered_result(action: str) -> None:
    pack = management_pack()
    assert type(management_result_of(pack, review_text(pack.pack_ref, action=action))) is Abstain


@pytest.mark.parametrize("action", ["CLOSE", "REDUCE", "TIGHTEN_STOP"])
def test_present_facts_allow_semantic_proposals_without_inventing_unknown_original_loss(
    action: str,
) -> None:
    present = ManagementPresentV1.model_validate_json(
        canonical_bytes(
            {
                "mark_price": "100",
                "mark_observed_ns": 999,
                "protection": {
                    "status": "CONFIRMED",
                    "evidence_ref": "protection:1",
                    "order_ref": "order:1",
                    "stop_price": "90",
                    "quantity": "2",
                    "observed_ns": 999,
                },
                "instrument_terms": {
                    "evidence_ref": "terms:1",
                    "tick_size": "0.1",
                    "quantity_step": "0.01",
                    "min_quantity": "0.01",
                    "max_quantity": "100",
                    "min_notional": "5",
                },
                "risk": {
                    "evidence_ref": "risk:1",
                    "average_entry": "100",
                    "original_fill_loss_sum": "UNKNOWN",
                    "original_fill_loss_complete": False,
                    "loss_lower_bound": "UNKNOWN",
                    "approved_loss_limit": "10",
                    "fit": "UNKNOWN",
                },
            }
        )
    )
    pack = management_pack(positions=(management_position(present=present),))
    actual = management_result_of(pack, review_text(pack.pack_ref, action=action))
    assert type(actual) is Parsed
    assert isinstance(actual.answer, ReviewV2)
    assert actual.answer.positions[0].action is ReviewV2Action(action)
    assert pack.native_document().positions[0].history.initial_r == "UNKNOWN"


@pytest.mark.parametrize(
    ("total", "complete", "bound", "limit", "fit"),
    [
        ("UNKNOWN", False, "UNKNOWN", "10", "UNKNOWN"),
        ("8", False, "UNKNOWN", "10", "UNKNOWN"),
        ("8", True, "7", "10", "WITHIN"),
        ("UNKNOWN", False, "11", "10", "OVER"),
        ("12", True, "11", "10", "OVER"),
    ],
)
def test_risk_fit_uses_actual_original_fill_loss_not_average_entry(
    total: str, complete: bool, bound: str, limit: str, fit: str
) -> None:
    fields = {
        "evidence_ref": "risk:1",
        "average_entry": Decimal(100),
        "original_fill_loss_sum": total,
        "original_fill_loss_complete": complete,
        "loss_lower_bound": bound,
        "approved_loss_limit": limit,
        "fit": fit,
    }
    risk = ManagementRiskV1.model_validate(fields)
    assert risk.fit == fit
    with pytest.raises(ValidationError):
        ManagementRiskV1.model_validate(
            {**fields, "fit": "WITHIN" if fit != "WITHIN" else "UNKNOWN"}
        )


def test_temporary_protection_cannot_fill_in_original_risk_history() -> None:
    history = management_pack().native_document().positions[0].history
    assert history.initial_stop == "UNKNOWN"
    assert history.initial_r == "UNKNOWN"
    with pytest.raises(ValidationError):
        ManagementHistoryV1.model_validate({**history.model_dump(), "initial_r": Decimal("NaN")})
