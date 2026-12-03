"""Legacy imports and canonical records retain the original neutral DATA objects."""

import hashlib

from trader.learn.promote import models as legacy_models
from trader.learn.promote import strategy_registration as legacy_registration
from trader_domain import promotion_models, strategy_registration

_LEGACY_START_OBSERVE = (
    b'{"candidate_ids":["legacy@v1.0#aaaaaaaa"],"family_id":null,"kind":"START_OBSERVE",'
    b'"niche_id":"legacy:niche","policy_ref":"legacy:policy","readiness_ref":null,'
    b'"recorded_ns":0,"registration_ref":null,"sources":[],"version_id":"legacy@v1.0#aaaaaaaa"}'
)
_LEGACY_UNINITIALIZED_RESULT = (
    b'{"audit_sequence":1,"input_id":"legacy:input","kind":"UNINITIALIZED_HOLD",'
    b'"missing_owners":["legacy:source"],"niche_id":"legacy:niche","niche_revision":0,'
    b'"observed_utc_ns":0,"operation_id":"legacy:operation","reason":"legacy:missing",'
    b'"revision":0,"verdict":"HOLD","version_id":"legacy@v1.0#aaaaaaaa"}'
)


def test_legacy_promotion_imports_reexport_the_same_original_records_and_codecs() -> None:
    assert legacy_models.PromotionModel is promotion_models.PromotionModel
    assert legacy_models.PromotionInput is promotion_models.PromotionInput
    assert legacy_models.PolicyEntry is promotion_models.PolicyEntry
    assert legacy_models.SourceKind is promotion_models.SourceKind
    assert legacy_models.PromotionCommand is promotion_models.PromotionCommand
    assert legacy_models.StoredPromotionResult is promotion_models.StoredPromotionResult
    assert legacy_models.decode_promotion_input is promotion_models.decode_promotion_input
    assert legacy_models.decode_promotion_result is promotion_models.decode_promotion_result


def test_legacy_registration_imports_reexport_the_same_three_original_records() -> None:
    assert legacy_registration.RegisteredRuleSource is strategy_registration.RegisteredRuleSource
    assert legacy_registration.StrategyRegistration is strategy_registration.StrategyRegistration
    assert (
        legacy_registration.StrategyRegistrationReceipt
        is strategy_registration.StrategyRegistrationReceipt
    )


def test_legacy_start_observe_wire_and_digest_are_unchanged() -> None:
    legacy = legacy_models.decode_promotion_input(_LEGACY_START_OBSERVE)
    neutral = promotion_models.decode_promotion_input(_LEGACY_START_OBSERVE)
    assert legacy.canonical_bytes() == _LEGACY_START_OBSERVE
    assert neutral.canonical_bytes() == _LEGACY_START_OBSERVE
    assert legacy.digest() == hashlib.sha256(_LEGACY_START_OBSERVE).hexdigest()
    assert neutral.digest() == legacy.digest()


def test_legacy_uninitialized_result_wire_and_digest_are_unchanged() -> None:
    legacy = legacy_models.decode_promotion_result(_LEGACY_UNINITIALIZED_RESULT)
    neutral = promotion_models.decode_promotion_result(_LEGACY_UNINITIALIZED_RESULT)
    assert legacy.canonical_bytes() == _LEGACY_UNINITIALIZED_RESULT
    assert neutral.canonical_bytes() == _LEGACY_UNINITIALIZED_RESULT
    assert legacy.digest() == hashlib.sha256(_LEGACY_UNINITIALIZED_RESULT).hexdigest()
    assert neutral.digest() == legacy.digest()
