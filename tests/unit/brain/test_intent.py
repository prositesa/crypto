"""Ordinary FINAL projection preserves financial requests and unsupported plan semantics."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.brain.pack_builders import (
    PRICE_CROSS,
    changed,
    decision_answer,
    evidence_pack,
    no_trade_answer,
    trigger,
)
from trader.agent.brain.intent import (
    CapturedEntryTerms,
    CoreIntentInputs,
    HeldIntent,
    IntentHold,
    MappedDecision,
    NoTrade,
    intent_of,
    preview_intent_of,
)
from trader_domain.brain_outputs import DecisionV1, DecisionV2
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import MarginType
from trader_domain.guard_wire import AuthorityKind, AuthoritySide, RegisteredAuthority
from trader_domain.risk_intent import IntentAction, RiskBook
from trader_domain.venues import InstrumentKey

DECISION_ID = "dec_01ARZ3NDEKTSV4RRFFQ69G5FAV"
OTHER_DECISION_ID = "dec_01ARZ3NDEKTSV4RRFFQ69G5FAW"
NOW = 1_700_000_000_000_000_000
UNTIL_MS = 1_800_000_000_000


def _decision(*, no_trade: bool = False) -> DecisionV2:
    pack = evidence_pack()
    raw = no_trade_answer(pack) if no_trade else decision_answer(pack)
    raw.update(schema_id="brain.decision.v2", book="PAPER")
    if no_trade:
        raw["authority"] = None
    else:
        raw = changed(raw, "entry.price_low", "66900")
        raw = changed(raw, "entry.price_high", "66900")
        raw = changed(raw, "entry.time_in_force", "GTX")
        raw["triggers"] = []
        raw["authority"] = {
            "kind": "PLAN",
            "symbols": ["BTCUSDT"],
            "families": [],
            "excluded_symbols": [],
            "exclude_venues": [],
            "sides": ["LONG"],
            "size_factor": "0.75",
            "valid_until_utc_ms": UNTIL_MS,
        }
    return DecisionV2.model_validate(raw)


def _core() -> CoreIntentInputs:
    return CoreIntentInputs(
        book=RiskBook.PAPER,
        strategy_version_id="ordinary_final@v1.0#1234abcd",
        decision_id=DECISION_ID,
        opportunity_id="opp_01ARZ3NDEKTSV4RRFFQ69G5FAV",
        trigger_ref=f"final:{DECISION_ID}:entry:0",
        instrument=InstrumentKey(ContractVenue.OKX_SWAP, "BTC-USDT-SWAP"),
        reference_symbol="BTCUSDT",
        contract_family=ContractFamily.CRYPTO_PERPETUAL,
        registered_authority=RegisteredAuthority(
            kind=AuthorityKind.PLAN,
            symbols=("BTCUSDT",),
            families=(),
            excluded_symbols=(),
            exclude_venues=(),
            sides=(AuthoritySide.LONG,),
            size_factor=Decimal("0.75"),
            valid_until_utc_ns=UNTIL_MS * 1_000_000,
        ),
        created_utc_ns=NOW,
        margin_type_pref=MarginType.ISOLATED,
        evidence_refs=("brain:decision:original", "pack:original"),
        risk_reward=None,
        expected_value_r=None,
    )


def _terms(answer: DecisionV1 | DecisionV2) -> CapturedEntryTerms:
    return CapturedEntryTerms(
        decision_id=DECISION_ID,
        entry_ttl_min=answer.entry.ttl_min,
        valid_for_min=answer.valid_for_min,
        max_hold_min=answer.horizon.max_hold_min,
        entry_expires_utc_ns=NOW + 1_800_000_000_000,
        dispatch_deadline_mono_ns=9_000_000_000,
    )


def _mapped(answer: DecisionV2, core: CoreIntentInputs | None = None) -> MappedDecision:
    result = intent_of(answer, core=core or _core(), entry_terms=_terms(answer))
    assert isinstance(result, MappedDecision), result
    return result


def test_mapping_keeps_actual_listing_core_metadata_and_original_unrepresented_terms() -> None:
    answer, core = _decision(), _core()
    terms = _terms(answer)
    result = intent_of(answer, core=core, entry_terms=terms)
    assert isinstance(result, MappedDecision)
    assert result.decision is answer
    assert result.entry_terms is terms
    intent = result.intent
    assert intent.book is RiskBook.PAPER
    assert intent.instrument_key == InstrumentKey(ContractVenue.OKX_SWAP, "BTC-USDT-SWAP")
    assert intent.reference_symbol == "BTCUSDT"
    assert intent.decision_id == DECISION_ID
    assert intent.strategy_version_id == "ordinary_final@v1.0#1234abcd"
    assert (intent.trade_ref, intent.target_ref, intent.leg) == ("NEW", "NONE", 0)
    assert intent.action is IntentAction.ENTER_LONG
    assert intent.created_utc_ns == NOW
    assert intent.trigger_ref == f"final:{DECISION_ID}:entry:0"
    assert intent.entry_price == Decimal(66900)
    assert intent.time_in_force == "GTX"
    assert intent.sizing is not None
    assert intent.sizing.value == Decimal("0.005")
    assert intent.protection is not None
    assert intent.protection.stop is not None
    assert intent.protection.stop.trigger_price == Decimal(66000)
    assert intent.protection.stop.working_type == "MARK_PRICE"
    assert [
        (item.trigger_price, item.fraction_of_position) for item in intent.protection.take_profits
    ] == [
        (Decimal(68000), Decimal("0.6")),
        (Decimal(69000), Decimal("0.4")),
    ]
    assert intent.protection.trailing is None
    assert intent.invalidation_price == Decimal(66200)
    assert intent.raw_confidence == Decimal("0.58")
    assert intent.risk_reward is None
    assert intent.expected_value_r is None
    assert intent.authority_ref == DECISION_ID
    assert intent.authority_valid_until_utc_ns == UNTIL_MS * 1_000_000
    assert intent.evidence_refs == core.evidence_refs
    assert (terms.entry_ttl_min, terms.valid_for_min, terms.max_hold_min) == (30, 120, 240)


def test_more_confidence_never_changes_requested_size_or_intent_identity() -> None:
    answer = _decision()
    raw = answer.model_dump(mode="json")
    raw["confidence_pct"], raw["probability_pct"] = 99, 99
    changed_answer = DecisionV2.model_validate(raw)
    first, second = _mapped(answer), _mapped(changed_answer)
    assert first.intent.sizing == second.intent.sizing
    assert first.intent.intent_id == second.intent.intent_id
    assert second.intent.raw_confidence == Decimal("0.99")
    assert second.intent.risk_reward is None
    assert second.intent.expected_value_r is None


def test_short_projection_preserves_short_stop_and_ordered_targets() -> None:
    raw = _decision().model_dump(mode="json")
    raw.update(action="ENTER_SHORT")
    raw = changed(raw, "stop.price", "68000")
    raw = changed(raw, "take_profits.0.price", "66000")
    raw = changed(raw, "take_profits.1.price", "65000")
    raw = changed(raw, "invalidation.price", "67000")
    raw = changed(raw, "authority.sides", ["SHORT"])
    answer = DecisionV2.model_validate(raw)
    core = _core()
    core = replace(
        core, registered_authority=replace(core.registered_authority, sides=(AuthoritySide.SHORT,))
    )
    result = _mapped(answer, core)
    assert result.intent.action is IntentAction.ENTER_SHORT
    assert result.intent.protection is not None
    assert result.intent.protection.stop is not None
    assert result.intent.protection.stop.trigger_price == Decimal(68000)
    assert tuple(item.trigger_price for item in result.intent.protection.take_profits) == (
        Decimal(66000),
        Decimal(65000),
    )


def test_replay_keeps_id_but_distinct_actual_occurrence_has_distinct_id() -> None:
    answer = _decision()
    first = _mapped(answer)
    assert _mapped(answer).intent.intent_id == first.intent.intent_id
    other = replace(
        _core(), decision_id=OTHER_DECISION_ID, trigger_ref=f"final:{OTHER_DECISION_ID}:entry:0"
    )
    terms = replace(_terms(answer), decision_id=OTHER_DECISION_ID)
    second = intent_of(answer, core=other, entry_terms=terms)
    assert isinstance(second, MappedDecision)
    assert second.intent.intent_id != first.intent.intent_id


@pytest.mark.parametrize(
    ("path", "value", "reason"),
    [
        ("entry.price_low", "66800", IntentHold.PRICE_ZONE_REQUIRES_PLAN),
        ("entry.time_in_force", "GTC", IntentHold.ENTRY_TIF_UNSUPPORTED),
        ("triggers", [trigger("PRICE_CROSS", **PRICE_CROSS)], IntentHold.CONDITIONAL_PLAN_REQUIRED),
    ],
)
def test_unsupported_decision_keeps_its_plan_instead_of_immediate_entry(
    path: str, value: object, reason: IntentHold
) -> None:
    raw = changed(_decision().model_dump(mode="json"), path, value)
    answer = DecisionV2.model_validate(raw)
    result = intent_of(answer, core=_core(), entry_terms=_terms(answer))
    assert result == HeldIntent(reason)


def test_no_trade_needs_no_entry_terms_and_does_not_mint_an_intent_or_verdict() -> None:
    answer = _decision(no_trade=True)
    result = intent_of(answer, core=_core(), entry_terms=None)
    assert isinstance(result, NoTrade)
    assert result.decision is answer


def test_missing_execution_terms_do_not_drop_duration() -> None:
    answer = _decision()
    assert intent_of(answer, core=_core(), entry_terms=None) == HeldIntent(
        IntentHold.ENTRY_TERMS_UNAVAILABLE
    )


def test_external_authority_statement_cannot_replace_the_registered_copy() -> None:
    answer, core = _decision(), _core()
    raw = changed(answer.model_dump(mode="json"), "authority.size_factor", "0.5")
    external_answer = DecisionV2.model_validate(raw)
    assert intent_of(external_answer, core=core, entry_terms=_terms(external_answer)) == HeldIntent(
        IntentHold.REGISTERED_AUTHORITY_MISMATCH
    )


def test_actual_core_ratios_are_retained() -> None:
    answer = _decision()
    core = replace(_core(), risk_reward=Decimal("1.7"), expected_value_r=Decimal("-0.2"))
    result = _mapped(answer, core)
    assert result.intent.risk_reward == Decimal("1.7")
    assert result.intent.expected_value_r == Decimal("-0.2")


def test_external_model_book_cannot_choose_the_core_execution_book() -> None:
    raw = _decision().model_dump(mode="json")
    raw["book"] = "SIMULATION"
    answer = DecisionV2.model_validate(raw)
    result = intent_of(answer, core=_core(), entry_terms=_terms(answer))
    assert result == HeldIntent(IntentHold.BOOK_MISMATCH)


def test_actual_v1_preview_retains_the_original_proposal_without_promoting_authority() -> None:
    raw = decision_answer(evidence_pack())
    raw = changed(raw, "entry.price_low", "66900")
    raw = changed(raw, "entry.price_high", "66900")
    raw = changed(raw, "entry.time_in_force", "GTX")
    raw["triggers"] = []
    answer = DecisionV1.model_validate(raw)
    result = preview_intent_of(answer, core=_core(), entry_terms=_terms(answer))
    assert isinstance(result, MappedDecision)
    assert result.decision is answer
    assert result.intent.book is RiskBook.PAPER
    assert result.intent.decision_id == DECISION_ID
    assert result.intent.authority_ref is None
    assert result.intent.authority_kind is None
    assert result.intent.authority_scope is None
    assert result.intent.authority_valid_until_utc_ns is None
    assert result.intent.sizing is not None
    assert result.intent.sizing.value == Decimal("0.005")
    assert result.entry_terms.max_hold_min == 240


def test_original_conditional_v1_preview_remains_with_the_plan_owner() -> None:
    answer = DecisionV1.model_validate(decision_answer(evidence_pack()))
    result = preview_intent_of(answer, core=_core(), entry_terms=_terms(answer))
    assert result == HeldIntent(IntentHold.CONDITIONAL_PLAN_REQUIRED)
