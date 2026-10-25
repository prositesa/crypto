"""Literal intent table guards on native approval/verdict/request records."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.execution import test_order_table as normal
from tests.unit.execution.test_plan import approval, dispatch, facts
from tests.unit.risk.support import make_verdict
from trader_domain import exec_machine as m
from trader_domain.guard_wire import GateOrigin
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect
from trader_domain.risk_verdict import VerdictDecision


def received() -> m.IntentRecord:
    native = approval()
    inputs = facts(native)
    return m.IntentRecord(
        intent_id=native.intent_id,
        scope=inputs.scope,
        key=native.key,
        family=native.family,
        origin=GateOrigin.MANUAL,
        created_utc_ns=native.valid_until_utc_ns - 5_000_000_000,
        ttl_ns=60_000_000_000,
        state=m.IntentState.RECEIVED,
        verdict=None,
        approval=None,
        dispatch_keys=(),
        request=None,
        protected_quantity=Decimal(0),
    )


def approved() -> m.IntentRecord:
    own = received()
    native = approval()
    result, _ = m.intent_step(
        own, m.IntentDecisionEvidence(own.created_utc_ns, make_verdict(), native)
    )
    assert result.state is m.IntentState.APPROVED
    return result


def tx(own: m.IntentRecord) -> m.IntentDispatchEvidence:
    return m.IntentDispatchEvidence(
        own.created_utc_ns + 1,
        own.created_utc_ns,
        5_000_000_000,
        make_verdict(),
        dispatch().request,
    )


def test_received_approval_is_native_and_dispatched_once_after_tx1() -> None:
    own = approved()
    assert own.approval is not None
    before = own.approval.model_dump()
    sent, effects = m.intent_step(own, tx(own))
    assert sent.state is m.IntentState.DISPATCHED
    assert effects == (m.IntentEffectKind.DISPATCH_RECORDED,)
    assert sent.approval is not None
    assert sent.approval.model_dump() == before
    assert len(sent.dispatch_keys) == 1
    duplicate, effects = m.intent_step(sent, tx(own))
    assert duplicate == sent
    assert effects == (RiskCode.DUPLICATE_INTENT,)


def test_approved_and_dispatched_never_accept_a_revised_payload() -> None:
    own = approved()
    native = approval().model_copy(update={"quantity": Decimal("0.001")}).sealed()
    changed, effects = m.intent_step(
        own, m.IntentDecisionEvidence(own.created_utc_ns, make_verdict(), native)
    )
    assert changed == own
    assert effects == (RiskCode.DUPLICATE_INTENT,)


@pytest.mark.parametrize("kind", ["age", "hash", "reject"])
def test_dispatch_recheck_failure_rejects_and_releases(kind: str) -> None:
    own = approved()
    evidence = tx(own)
    if kind == "age":
        evidence = replace(
            evidence, observed_utc_ns=evidence.verdict_observed_utc_ns + 2, max_verdict_age_ns=1
        )
    elif kind == "hash":
        evidence = replace(evidence, recheck=make_verdict(inputs_hash="f" * 64))
    else:
        evidence = replace(
            evidence,
            recheck=make_verdict(
                effect=IntentEffect.RISK_REDUCING,
                decision=VerdictDecision.REJECTED,
                reason_codes=(RiskCode.CALC_FAILURE,),
                binding_constraint=None,
                approved_quantity=None,
                approved_notional_usd=None,
                approved_notional_fraction=None,
                effective_leverage=None,
                margin_type=None,
                margin_asset=None,
                max_loss_fraction=None,
                worst_case_loss_r=None,
                risk_reward_net=None,
                liq_price_estimate=None,
                liq_distance_fraction=None,
                liq_required_fraction=None,
                cvar_contribution_fraction=None,
                valid_until_utc_ns=None,
                reservation_id=None,
            ),
        )
    rejected, effects = m.intent_step(own, evidence)
    assert rejected.state is m.IntentState.REJECTED
    assert effects == (m.IntentEffectKind.RELEASE_RESERVATION,)


def test_approval_expiry_is_not_a_second_dispatch_or_silent_refresh() -> None:
    own = approved()
    expired, effects = m.intent_step(own, m.IntentTimeEvidence(own.created_utc_ns + own.ttl_ns))
    assert expired.state is m.IntentState.EXPIRED
    assert effects == (m.IntentEffectKind.RELEASE_RESERVATION,)
    assert m.intent_step(expired, tx(own))[1] == (RiskCode.DUPLICATE_INTENT,)


def test_unknown_primary_keeps_intent_dispatched_and_reservation_frozen() -> None:
    own = approved()
    sent, _ = m.intent_step(own, tx(own))
    assert sent.request is not None
    primary = normal.order(m.OrderState.UNKNOWN, client_id=sent.request.client_id)
    result, effects = m.intent_step(
        sent, m.IntentOrderEvidence(primary, None, approval().stop, None)
    )
    assert result.state is m.IntentState.DISPATCHED
    assert effects == (m.IntentEffectKind.KEEP_FROZEN_RESERVATION,)


def test_positive_fill_cannot_complete_without_verified_protection_query() -> None:
    own = approved()
    sent, _ = m.intent_step(own, tx(own))
    assert sent.request is not None
    primary = normal.order(
        m.OrderState.FILLED, client_id=sent.request.client_id, last_source=m.EvidenceSource.QUERY
    )
    result, effects = m.intent_step(
        sent, m.IntentOrderEvidence(primary, None, approval().stop, None)
    )
    assert result.state is m.IntentState.DISPATCHED
    assert effects == (m.IntentEffectKind.VERIFY_PROTECTION,)


@pytest.mark.parametrize("state", [m.OrderState.REJECTED, m.OrderState.ABSENT])
def test_zero_fill_failed_primary_is_failed_not_completed(state: m.OrderState) -> None:
    own = approved()
    sent, _ = m.intent_step(own, tx(own))
    assert sent.request is not None
    primary = normal.order(state, client_id=sent.request.client_id)
    failed, _ = m.intent_step(sent, m.IntentOrderEvidence(primary, None, approval().stop, None))
    assert failed.state is m.IntentState.FAILED
