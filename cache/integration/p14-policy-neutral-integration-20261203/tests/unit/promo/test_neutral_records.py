"""Original promotion import objects and canonical DATA survive neutral extraction."""

from trader.learn.promote import (
    catalogue,
    models,
    policy_source,
    policy_values,
    strategy_registration,
)
from trader.store import promotion_catalogue, promotion_policy_records
from trader.store.audit_db import AuditHead
from trader_domain import promotion_models
from trader_domain import promotion_policy_values as neutral_values
from trader_domain import strategy_registration as neutral_strategy


def test_existing_promotion_apis_reexport_the_same_records_and_codecs() -> None:
    assert models.PromotionState is promotion_models.PromotionState
    assert models.PromotionMonitorInput is promotion_models.PromotionMonitorInput
    assert models.PromotionMonitorMetadata is promotion_models.PromotionMonitorMetadata
    assert models.SourceReference is promotion_models.SourceReference
    assert models.StoredPromotionCommand is promotion_models.StoredPromotionCommand
    assert models.decode_promotion_input is promotion_models.decode_promotion_input
    assert models.decode_promotion_result is promotion_models.decode_promotion_result
    assert strategy_registration.RegisteredRuleSource is neutral_strategy.RegisteredRuleSource
    assert strategy_registration.StrategyRegistration is neutral_strategy.StrategyRegistration
    assert (
        strategy_registration.StrategyRegistrationReceipt
        is neutral_strategy.StrategyRegistrationReceipt
    )
    assert catalogue.CataloguePage is promotion_catalogue.CataloguePage
    assert catalogue.PromotionCatalogueSource is promotion_catalogue.PromotionCatalogueSource
    assert catalogue.AuditHead is AuditHead
    assert policy_source.PromotionPolicyArtifact is promotion_policy_records.PromotionPolicyArtifact
    assert policy_source.StoredPromotionPolicy is promotion_policy_records.StoredPromotionPolicy
    assert policy_source.lane_values is promotion_policy_records.lane_values
    assert policy_source.lane_digest is promotion_policy_records.lane_digest
    assert policy_values.criterion_policy_values is neutral_values.criterion_policy_values


def test_current_native_evidence_reference_keeps_exact_canonical_wire() -> None:
    wire = (
        b'{"artifact_id":"paper@report/native#1","audit_sequence":7,'
        b'"kind":"PAPER_GATE","payload_sha256":"' + b"ab" * 32 + b'"}'
    )
    legacy = models.SourceReference.from_bytes(wire)
    neutral = promotion_models.SourceReference.from_bytes(wire)
    assert legacy == neutral
    assert legacy.canonical_bytes() == wire
    assert neutral.canonical_bytes() == wire
    assert legacy.digest() == neutral.digest()


def test_original_catalogue_data_keeps_exact_canonical_wire() -> None:
    cut = AuditHead(database_name="core.db", sequence=7, row_hash="ab" * 32)
    legacy = catalogue.CataloguePage(cut=cut, items=(), next_after=None, has_more=False)
    neutral = promotion_catalogue.CataloguePage(cut=cut, items=(), next_after=None, has_more=False)
    wire = (
        b'{"cut":{"database_name":"core.db","row_hash":"'
        + b"ab" * 32
        + b'","sequence":7},"has_more":false,"items":[],"next_after":null}'
    )
    assert legacy.canonical_bytes() == wire
    assert neutral.canonical_bytes() == wire
