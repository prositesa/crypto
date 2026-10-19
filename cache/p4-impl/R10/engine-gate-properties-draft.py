"""Unapplied R10 property-file-3 draft; GatePolicy/shared gate_case are pending.

Proposed destination tests/unit/risk/test_engine_gate_properties.py. The helper
gate_case must prove its complete baseline gate report open and public approval;
root owns that fixture and the virtual producer. This draft has not run.
"""

from dataclasses import replace
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from tests.unit.risk.gate_support import (
    gate_case,
    projected_quality,
    with_candidate_quality,
)
from tests.unit.risk.input_support import (
    make_account,
    make_modes,
    make_operating,
    make_position,
    make_venue_operating,
)
from tests.unit.risk.support import TRADE_ID, make_intent
from trader_domain.exchange_models import PositionDirection
from trader_domain.market_quality import DataState, GlobalState, InputKind
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate, evaluate_gates
from trader_domain.risk_inputs import ReconciliationStatus
from trader_domain.risk_intent import IntentEffect
from trader_domain.risk_state import Trip, TripKind, TripSource
from trader_domain.risk_verdict import VerdictDecision

D = Decimal
GOOD_STATES = frozenset({DataState.FRESH, DataState.QUIET, DataState.LAGGING})
GOOD_GLOBALS = frozenset({GlobalState.OK, GlobalState.DEGRADED})


@given(
    state=st.sampled_from(tuple(DataState)),
    global_state=st.sampled_from(tuple(GlobalState)),
    forged_open=st.one_of(st.none(), st.booleans()),
)
def test_p3_real_aggregate_quality_and_forged_flags_obey_independent_gate(
    state: DataState,
    global_state: GlobalState,
    forged_open: bool | None,
) -> None:
    intent, inputs, limits, risk_state, derived, policy = gate_case()
    quality, feed = projected_quality(
        judged_utc_ns=inputs.now_utc_ns,
        states={InputKind.MARK: state},
        global_state=global_state,
        forged_gate_open=forged_open,
    )
    inputs = with_candidate_quality(inputs, quality, feed)
    # Literal sets form the oracle; neither implementation gate helper supplies it.
    expected = state in GOOD_STATES and global_state in GOOD_GLOBALS
    report = evaluate_gates(intent, inputs, limits, risk_state, policy)
    assert report.open is expected
    original_codes = {
        RiskCode(code.value) for code in (*quality.ntc_codes, *feed.ntc_codes)
    }
    assert original_codes <= set(report.codes)
    answer = evaluate(intent, inputs, limits, risk_state, derived, policy)
    if expected:
        assert answer.approval is not None
        assert answer.verdict.decision in {
            VerdictDecision.APPROVED,
            VerdictDecision.APPROVED_CLIPPED,
        }
    else:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.approval is None
        assert answer.protection_approval is None
        assert set(report.codes) <= set(answer.verdict.reason_codes)


@given(
    action=st.sampled_from(("REDUCE", "CLOSE", "MOVE_PROTECTION")),
    side=st.sampled_from((PositionDirection.LONG, PositionDirection.SHORT)),
    reduce_percent=st.integers(min_value=1, max_value=99),
)
def test_inverse_valid_reduction_ignores_all_ntcs_trips_nan_stats_and_guard(
    action: str,
    side: PositionDirection,
    reduce_percent: int,
) -> None:
    _, inputs, _limits, state, _, policy = gate_case()
    long = side is PositionDirection.LONG
    old_stop, tightened_stop = (D(81000), "81518.60") if long else (D(84000), "83000")
    held = make_position(direction=side, stop_price=old_stop)
    intent = make_intent(
        action=action,
        trade_ref=TRADE_ID,
        origin="MANUAL",
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        leg=2,
        sizing=None,
        leverage_request=None,
        margin_type_pref=None,
        invalidation_price=None,
        order_kind=None if action == "MOVE_PROTECTION" else "MARKET",
        entry_price=None,
        time_in_force=None,
        reduce_fraction=str(D(reduce_percent) / D(100)) if action == "REDUCE" else None,
        protection={
            "stop": {"trigger_price": tightened_stop, "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        }
        if action == "MOVE_PROTECTION"
        else None,
        timeframe="1h" if action == "MOVE_PROTECTION" else None,
    )
    quality, feed = projected_quality(
        judged_utc_ns=inputs.now_utc_ns,
        states={InputKind.MARK: DataState.INVALID, InputKind.BOOK: DataState.GAP},
        global_state=GlobalState.UNKNOWN,
    )
    inputs = with_candidate_quality(inputs, quality, feed)
    market = inputs.markets[0]
    assert market.mark is not None
    # Deliberately schema-invalid fault injection, not a supposedly valid sample.
    poisoned_mark = market.mark.model_copy(update={"mark_price": D("NaN"), "index_price": D("NaN")})
    inputs = inputs.model_copy(
        update={
            "accounts": (
                make_account(
                    positions=(held,),
                    reconciled=False,
                    modes=make_modes(one_way=False, single_asset_ok=False, trading_locked=True),
                ),
            ),
            "operating": make_operating(
                ai_available=False,
                db_ok=False,
                audit_ok=False,
                malformed_ai_response=True,
            ),
            "venue_operating": (
                make_venue_operating(
                    network_down=True,
                    exchange_degraded=True,
                    exchange_inconsistent=True,
                    reconciliation=ReconciliationStatus.FAILED,
                    unknown_position_symbols=(held.symbol,),
                    clock_usable=False,
                    withdrawal_permission_detected=True,
                ),
            ),
            "markets": (market.model_copy(update={"mark": poisoned_mark}),),
            "instruments": (),
            "brackets": (),
            "fees": (),
        }
    )
    state = state.model_copy(
        update={
            "trips": tuple(
                Trip(
                    trip_id=f"inverse-{kind.value}",
                    kind=kind,
                    source=TripSource.ENGINE,
                    scope=state.scope,
                    started_ns=inputs.now_utc_ns,
                    flatten=True,
                )
                for kind in TripKind
            ),
            "day": state.day.model_copy(update={"latched": True}),
        }
    )
    policy = replace(
        policy,
        gate_codes=tuple(code for code in RiskCode if code.value.startswith("NTC.")),
        guard=None,
        guard_leverage=None,
    )
    # Limits/statistics may be absent and the poisoned entry fields must not be read
    # or serialized on this path. The held target itself remains well formed.
    answer = evaluate(intent, inputs, None, state, None, policy)
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.reason_codes == ()
    assert answer.approval is None
    assert answer.protection_approval is None
    assert answer.verdict.reservation_id is None
    assert answer.verdict.limit_set_hash is None
