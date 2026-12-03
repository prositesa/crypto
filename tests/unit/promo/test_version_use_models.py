"""Version-use DATA over original intent/major reducers; no native admission claim."""

from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.learn import test_learn_major as major
from tests.unit.learn.runtime import test_monitor_actions as monitor
from tests.unit.risk.support import make_intent
from trader_domain.learn_adapt import STATE_FACTOR, RuleState
from trader_domain.learn_rollback import HOUR_NS, MajorCondition, MajorDurationFact, RollbackAction
from trader_domain.promo_stage import Stage
from trader_domain.promotion_mode import StageUseSnapshot
from trader_domain.promotion_version_use import (
    PaperVersionEffectReceipt,
    VersionEffectIntent,
    VersionUseProjection,
    VersionUseReference,
    VersionUseRegistration,
    VersionUseRequest,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId


def request() -> VersionUseRequest:
    return VersionUseRequest(intent=make_intent(), niche_id="niche:version-use")


def source(value: VersionUseRequest) -> StageUseSnapshot:
    return StageUseSnapshot(
        version_id=value.intent.strategy_version_id,
        niche_id=value.niche_id,
        stage=Stage.PAPER,
        stage_entered_ns=100,
        revision=3,
        current_niche_revision=5,
        original_audit_sequence=7,
        payload_sha256="ab" * 32,
        prm_record_id="prm_" + "1" * 26,
        observed_utc_ns=200,
    )


def reference() -> VersionUseReference:
    return VersionUseReference(key=request().key, audit_sequence=8, payload_sha256="cd" * 32)


def intent(*, throttle: bool = False) -> VersionEffectIntent:
    decision = monitor.off()
    if throttle:
        facts = major.major_facts()
        decision = major.evaluate(
            replace(
                facts,
                data_quality=MajorDurationFact(
                    major.source("dq"),
                    MajorCondition.FAILED,
                    major.source("dq").observed_ns - 12 * HOUR_NS,
                ),
            )
        )
    pending = monitor.required_action(monitor.observation(decision))
    return VersionEffectIntent(
        assignment=reference(),
        pending=pending,
        promotion_operation_id="operation:original-promotion",
        policy_packet_sha256="ef" * 32,
        expected_revision=3,
        expected_niche_revision=5,
        previous_effect_id=None,
    )


def test_key_uses_original_native_intent_book_and_account_without_niche_guess() -> None:
    value = request()
    assert value.key.version_id == value.intent.strategy_version_id
    assert value.key.book is RiskBook.PAPER
    assert value.key.venue is VenueId.BINANCE
    changed_niche = VersionUseRequest(intent=value.intent, niche_id="niche:other-venue-name")
    assert changed_niche.key.venue is VenueId.BINANCE
    assert changed_niche.key.assignment_id != value.key.assignment_id
    assert VersionUseRequest.from_bytes(value.canonical_bytes()) == value


def test_registration_keeps_original_intent_and_actual_stage_data_separate() -> None:
    value = request()
    registration = VersionUseRegistration(
        request=value,
        stage_source=source(value),
        strategy_audit_sequence=2,
        strategy_payload_sha256="12" * 32,
        strategy_content_sha256="34" * 32,
    )
    assert registration.request.intent == value.intent
    assert registration.stage_source == source(value)
    assert registration.assignment_id == value.key.assignment_id
    assert VersionUseRegistration.from_bytes(registration.canonical_bytes()) == registration
    wrong = source(value).model_copy(update={"niche_id": "niche:other"})
    with pytest.raises(ValidationError, match="STAGE_SCOPE_MISMATCH"):
        VersionUseRegistration(**{**dict(registration), "stage_source": wrong})


@pytest.mark.parametrize("throttle", [False, True], ids=["off", "throttle"])
def test_native_major_action_uses_existing_shared_state_factor(throttle: bool) -> None:
    value = intent(throttle=throttle)
    expected = RuleState.THROTTLED if throttle else RuleState.OFF
    assert value.pending.decision.component_action is (
        RollbackAction.THROTTLE if throttle else RollbackAction.OFF
    )
    assert value.target_state is expected
    assert value.factor == STATE_FACTOR[expected] == (Decimal("0.5") if throttle else Decimal(0))
    assert VersionEffectIntent.from_bytes(value.canonical_bytes()) == value
    projection = VersionUseProjection(assignment=value.assignment, restriction=value)
    assert VersionUseProjection.from_bytes(projection.canonical_bytes()) == projection


def test_unknown_or_other_action_is_not_an_applied_version_restriction() -> None:
    value = intent()
    clear = major.evaluate(major.major_facts())
    pending = value.pending.model_copy(update={"decision": clear})
    with pytest.raises(ValidationError, match="ORIGINAL_RESTRICTION_REQUIRED"):
        VersionEffectIntent(**{**dict(value), "pending": pending})
    unknown = VersionUseProjection(assignment=value.assignment, restriction=None)
    assert unknown.restriction is None
    other = reference().model_copy(update={"payload_sha256": "56" * 32})
    with pytest.raises(ValidationError, match="TARGET_MISMATCH"):
        VersionUseProjection(assignment=other, restriction=value)


def test_paper_metadata_can_never_decode_as_a_live_effect_receipt() -> None:
    value = intent()
    receipt = PaperVersionEffectReceipt(
        effect_id=value.effect_id,
        assignment=value.assignment,
        publication_sequence=1,
        publication_id="publication:actual-native-data",
        risk_revision=3,
        risk_audit_head="78" * 32,
        risk_root_sha256="90" * 32,
        projection_sha256="ab" * 32,
    )
    assert receipt.namespace == "paper.db"
    with pytest.raises(ValidationError):
        PaperVersionEffectReceipt(**{**dict(receipt), "namespace": "core.db"})
    with pytest.raises(ValidationError):
        VersionUseReference(key=value.assignment.key, audit_sequence=True, payload_sha256="cd" * 32)
