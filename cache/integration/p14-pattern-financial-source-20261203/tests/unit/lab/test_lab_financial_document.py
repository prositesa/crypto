"""Pure external financial document codecs; fixture DATA attests no native execution or seal."""

from __future__ import annotations

from decimal import Decimal
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.lab import HASH_A, HASH_B, KEY, make_job
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import Side
from trader_domain.lab_financial_document import (
    FinancialEpisodeFill,
    FinancialEpisodeFunding,
    FinancialEpisodeMissing,
    LabFinancialEpisodeDocument,
    parse_financial_episode_document,
)
from trader_domain.lab_risk_unit import (
    FilledOriginalRiskUnitCandidate,
    OriginalEntryFill,
    OriginalRiskUnitCandidate,
)
from trader_domain.lab_spec import RegistrationSource
from trader_domain.latency_model import Profile
from trader_domain.learn_records import ExactRatio
from trader_domain.risk_intent import WorkingType

if TYPE_CHECKING:
    from trader_domain.risk_records import JsonObject

D = Decimal


def episode(**changes: object) -> LabFinancialEpisodeDocument:
    job = make_job()
    original = OriginalRiskUnitCandidate(
        job_sha256=job.digest(),
        batch_id=HASH_B,
        profile=Profile.BASE,
        decision_ns=10,
        key=KEY,
        side=Side.BUY,
        intent_id="original-accepted-intent",
        intent_sha256=HASH_A,
        verdict_hash=HASH_B,
        approval_hash=HASH_A,
        inputs_hash=HASH_B,
        limit_set_hash=job.context.limit_set_hash,
        instrument_sha256=HASH_A,
        instrument_as_of_ns=0,
        planned_entry=D(10),
        initial_stop=D(7),
        initial_stop_working_type=WorkingType.MARK_PRICE,
        approved_entry=D("10.5"),
        approved_stop=D("7.5"),
        approved_quantity=D(1),
        contract_multiplier=D(1),
        settlement_asset="USDT",
    )
    filled = FilledOriginalRiskUnitCandidate(
        original=original,
        order_id="original-entry-order",
        request_sha256=HASH_A,
        engine_profile_ref="original-base-profile",
        snapshot_sha256=HASH_B,
        entry_fills=(
            OriginalEntryFill(
                fill_index=0, fill_sha256=HASH_A, exchange_ns=20, quantity=D(1), price=D("10.5")
            ),
        ),
        actual_entry_quantity=ExactRatio(numerator=1, denominator=1),
        risk_unit=ExactRatio(numerator=3, denominator=1),
    )
    values: dict[str, object] = {
        "schema_version": 1,
        "kind": "LAB_CLOSED_FINANCIAL_EPISODE",
        "job": job,
        "batch_id": HASH_B,
        "profile": Profile.BASE,
        "registration_source": None,
        "original_risk": filled,
        "entry_quantity": ExactRatio(numerator=1, denominator=1),
        "exit_quantity": ExactRatio(numerator=1, denominator=1),
        "native_cash_change": ExactRatio(numerator=1, denominator=1),
        "net_r": ExactRatio(numerator=1, denominator=3),
        "cash_settlement_currency": "USDT",
        "commission_asset": "USDT",
        "trade_ref": None,
        "first_boundary": 2,
        "last_boundary": 9,
        "entry_fill_indices": (41,),
        "exit_fill_indices": (55,),
        "funding_indices": (7,),
        "fills": (
            FinancialEpisodeFill(
                source_fill_index=41,
                fill_sha256=HASH_A,
                order_id=filled.order_id,
                exchange_ns=20,
                quantity=D(1),
                price=D("10.5"),
                maker=True,
                commission=D("-0.01"),
                realized_pnl=D(0),
            ),
            FinancialEpisodeFill(
                source_fill_index=55,
                fill_sha256=HASH_B,
                order_id="original-exit-order",
                exchange_ns=30,
                quantity=D(1),
                price=D("11.51"),
                maker=False,
                commission=D("0.01"),
                realized_pnl=D("1.01"),
            ),
        ),
        "funding": (
            FinancialEpisodeFunding(
                source_income_index=7,
                income_sha256=HASH_A,
                transaction_id="original-funding-transaction",
                exchange_ns=25,
                amount=D("-0.01"),
                income_type="FUNDING_FEE",
            ),
        ),
        "opening_wallet": ExactRatio(numerator=100, denominator=1),
        "ending_wallet": ExactRatio(numerator=101, denominator=1),
        "paired_result_ref": None,
        "registered_pair_ref": None,
        "registered_pair_role_ref": None,
        "matched_stratum_ref": None,
        "cluster_ref": None,
        "dependence_lags": None,
        "fee_source_ref": None,
        "funding_source_ref": None,
        "cost_policy_ref": None,
        "source_ref": None,
        "source_sha256": None,
        "missing_bindings": ("NATIVE_TRADE_REFERENCE_MISSING",),
        "missing_facts": tuple(FinancialEpisodeMissing),
    }
    values.update(changes)
    return LabFinancialEpisodeDocument.model_validate(values)


def wire(record: LabFinancialEpisodeDocument) -> JsonObject:
    value = loads_strict(record.canonical_bytes())
    assert isinstance(value, dict)
    return value


def test_external_roundtrip_preserves_exact_original_cash_r_and_native_posted_rows() -> None:
    original = episode()
    decoded = parse_financial_episode_document(original.canonical_bytes())
    assert decoded == original
    assert decoded.canonical_bytes() == original.canonical_bytes()
    body = wire(decoded)
    assert body["native_cash_change"] == {"numerator": 1, "denominator": 1}
    assert body["net_r"] == {"numerator": 1, "denominator": 3}
    assert decoded.original_risk.risk_unit == ExactRatio(numerator=3, denominator=1)
    assert decoded.cash_settlement_currency == "USDT"
    assert decoded.commission_asset == "USDT"
    assert decoded.fills[0].commission == D("-0.01")
    assert decoded.fills[1].realized_pnl == D("1.01")
    assert decoded.funding[0].transaction_id == "original-funding-transaction"
    assert decoded.funding[0].exchange_ns == 25
    assert decoded.funding[0].amount == D("-0.01")
    assert decoded.funding[0].income_type == "FUNDING_FEE"


def test_global_source_index_and_order_local_entry_ordinal_remain_separate() -> None:
    record = episode()
    assert record.entry_fill_indices == (41,)
    assert record.original_risk.entry_fills[0].fill_index == 0
    assert record.fills[0].source_fill_index == 41
    assert record.fills[0].fill_sha256 == record.original_risk.entry_fills[0].fill_sha256
    assert record.original_risk.original.job_sha256 == record.job.digest()
    assert record.job.context.seed == 7
    assert record.job.experiment.window.start_ns == 0
    assert record.job.experiment.window.end_ns == 1000
    assert record.job.context.models.cost_model_version == "cost-v1"


def test_missing_comparison_facts_stay_null_with_literal_reasons_not_profile_roles() -> None:
    record = parse_financial_episode_document(episode().canonical_bytes())
    assert record.profile is Profile.BASE
    assert record.trade_ref is None
    assert record.registration_source is None
    assert record.paired_result_ref is None
    assert record.registered_pair_ref is None
    assert record.registered_pair_role_ref is None
    assert record.matched_stratum_ref is None
    assert record.cluster_ref is None
    assert record.dependence_lags is None
    assert tuple(reason.value for reason in record.missing_facts) == (
        "REGISTRATION_SOURCE_UNAVAILABLE",
        "TRADE_REFERENCE_UNAVAILABLE",
        "PAIRED_RESULT_REFERENCE_UNAVAILABLE",
        "REGISTERED_PAIR_REFERENCE_UNAVAILABLE",
        "REGISTERED_PAIR_ROLE_REFERENCE_UNAVAILABLE",
        "MATCHED_STRATUM_REFERENCE_UNAVAILABLE",
        "CLUSTER_REFERENCE_UNAVAILABLE",
        "DEPENDENCE_LAGS_UNAVAILABLE",
        "FEE_SOURCE_REFERENCE_UNAVAILABLE",
        "FUNDING_SOURCE_REFERENCE_UNAVAILABLE",
        "COST_POLICY_REFERENCE_UNAVAILABLE",
        "SOURCE_REFERENCE_UNAVAILABLE",
        "SOURCE_SHA256_UNAVAILABLE",
    )
    assert record.missing_bindings == ("NATIVE_TRADE_REFERENCE_MISSING",)


def test_known_registration_and_source_references_are_retained_as_data_without_new_roles() -> None:
    raw = b'{"original_batch":"observed-batch"}'
    registration = RegistrationSource(
        kind="ORIGINAL_RESEARCH_SOURCE",
        ref="source-original",
        document_json=raw.decode("ascii"),
        sha256=sha256(raw).hexdigest(),
    )
    record = episode(
        registration_source=registration,
        fee_source_ref="observed-fee-policy",
        funding_source_ref="observed-funding-source",
        source_ref="original-closed-row",
        source_sha256=HASH_A,
        missing_facts=(
            FinancialEpisodeMissing.TRADE_REFERENCE,
            FinancialEpisodeMissing.PAIRED_RESULT_REFERENCE,
            FinancialEpisodeMissing.REGISTERED_PAIR_REFERENCE,
            FinancialEpisodeMissing.REGISTERED_PAIR_ROLE_REFERENCE,
            FinancialEpisodeMissing.MATCHED_STRATUM_REFERENCE,
            FinancialEpisodeMissing.CLUSTER_REFERENCE,
            FinancialEpisodeMissing.DEPENDENCE_LAGS,
            FinancialEpisodeMissing.COST_POLICY_REFERENCE,
        ),
    )
    decoded = parse_financial_episode_document(record.canonical_bytes())
    assert decoded.registration_source == registration
    assert decoded.registration_source.document_json == raw.decode("ascii")
    assert decoded.fee_source_ref == "observed-fee-policy"
    assert decoded.funding_source_ref == "observed-funding-source"
    assert decoded.source_sha256 == HASH_A
    assert decoded.registered_pair_role_ref is None


@pytest.mark.parametrize("field", ["cash_settlement_currency", "commission_asset"])
def test_currency_is_required_on_the_external_document_without_a_usd_default(field: str) -> None:
    raw = wire(episode())
    del raw[field]
    with pytest.raises(ValidationError, match=field):
        parse_financial_episode_document(canonical_bytes(raw))


def test_new_trade_sentinel_is_not_an_actual_closed_trade_reference() -> None:
    raw = wire(episode())
    raw["trade_ref"] = "NEW"
    with pytest.raises(ValidationError, match="absent native trade reference"):
        parse_financial_episode_document(canonical_bytes(raw))


@pytest.mark.parametrize("fault", ["job", "batch", "profile", "ledger-domain"])
def test_external_cross_binding_mismatch_never_joins_another_episode(fault: str) -> None:
    raw = wire(episode())
    if fault == "job":
        assert isinstance(raw["job"], dict)
        raw["job"]["trial_ref"] = "a-different-original-job"
    elif fault == "batch":
        raw["batch_id"] = HASH_A
    elif fault == "profile":
        raw["profile"] = "STRESS"
    else:
        raw["entry_fill_indices"] = [0]
    with pytest.raises(ValidationError):
        parse_financial_episode_document(canonical_bytes(raw))


@pytest.mark.parametrize("suffix", [b"\n", b" "])
def test_parser_requires_canonical_external_bytes(suffix: bytes) -> None:
    with pytest.raises(ValueError, match="canonical JSON bytes"):
        parse_financial_episode_document(episode().canonical_bytes() + suffix)


def test_parser_does_not_accept_duplicate_json_fields() -> None:
    raw = episode().canonical_bytes()
    duplicate = b'{"schema_version":1,' + raw[1:]
    with pytest.raises(ValueError, match="occurs twice"):
        parse_financial_episode_document(duplicate)
