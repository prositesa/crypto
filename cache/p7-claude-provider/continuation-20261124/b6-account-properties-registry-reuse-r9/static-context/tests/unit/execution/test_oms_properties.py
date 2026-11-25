"""P-file 1, OP-4: total write classification with independent success constraints.

No sender, journal or order adoption is simulated by this vocabulary property.
The cross-book oracle compares literal books and plain digest-suffix sets;
the remaining OMS properties have separate owners.
"""

import json
from decimal import Decimal
from fractions import Fraction
from typing import cast

from hypothesis import event, example, given
from hypothesis import strategies as st

from tests.unit.sim import core as sim_core
from tests.unit.sim import frame as sim_frame
from tests.unit.sim import order as sim_order
from tests.unit.sim import profile as sim_profile
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import Side as SimSide
from trader_domain.exchange_models import TimeInForce as SimTif
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    client_id,
)
from trader_domain.guard_wire import GateOutcome, GateOutcomeKind, SentAnswer
from trader_domain.outcomes import OutcomeClass, TransportPhase, classify_write_outcome

_MALFORMED = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.text(max_size=80),
    st.lists(st.integers(), max_size=3),
)
_SEGMENTS = st.one_of(st.sampled_from(list(ContractVenue)), st.text(max_size=20), st.none())
_RAW_CASES = st.one_of(
    st.tuples(
        st.sampled_from([ContractVenue.USD_M, ContractVenue.COIN_M]),
        st.sampled_from([200, 400, 418, 429, 503]),
        st.one_of(st.none(), st.integers(), st.sampled_from([200, -2010, -5028, -4188])),
        st.one_of(st.none(), st.text(max_size=80)),
        st.none(),
        st.just(value=False),
    ),
    st.tuples(
        _SEGMENTS,
        _MALFORMED,
        _MALFORMED,
        _MALFORMED,
        st.one_of(st.none(), st.sampled_from(list(TransportPhase)), st.text(max_size=20)),
        st.one_of(st.booleans(), st.integers(), st.text(max_size=10)),
    ),
)


@given(case=_RAW_CASES)
@example(case=(ContractVenue.USD_M, 200, None, None, None, False))
@example(case=(ContractVenue.COIN_M, 200, 200, None, None, False))
@example(case=(ContractVenue.USD_M, 200, -2010, None, None, False))
def test_op4_raw_classifier_is_total_and_success_requires_clean_http_200(
    case: tuple[object, object, object, object, object, object],
) -> None:
    segment, status, code, message, phase, refused = case
    result = classify_write_outcome(
        segment=cast("ContractVenue", segment),
        http_status=cast("int | None", status),
        exchange_code=cast("int | None", code),
        message=cast("str | None", message),
        fault_phase=cast("TransportPhase | str | None", phase),
        local_refused=cast("bool", refused),
    )
    assert isinstance(result.outcome_class, OutcomeClass)
    event(result.outcome_class.value)
    assert not result.read_retry_allowed
    if result.outcome_class is OutcomeClass.ACCEPTED:
        assert isinstance(segment, ContractVenue)
        assert segment in {ContractVenue.USD_M, ContractVenue.COIN_M}
        assert type(status) is int
        assert status == 200
        assert code is None or (type(code) is int and code == 200)
        assert message is None or isinstance(message, str)
        assert phase is None
        assert refused is False
    if result.outcome_class is OutcomeClass.NOT_SENT:
        assert status is None
        assert code is None
        assert message is None
        assert (refused is True and phase is None) or (
            refused is False and isinstance(phase, str) and phase == "CONNECT"
        )


@given(
    status=st.one_of(_MALFORMED, st.sampled_from([200, 400, 503])),
    body=st.one_of(
        st.text(max_size=300),
        st.sampled_from(["{}", '{"code":200}', '{"code":-2010}', '{"status":"REJECTED"}']),
    ),
)
@example(status=200, body="{}")
@example(status=200, body='{"code":-2010}')
@example(status=200, body='{"status":"REJECTED"}')
def test_op4_native_sent_body_never_turns_parse_uncertainty_into_success(
    status: object, body: str
) -> None:
    gate = GateOutcome(
        request_id="op4",
        outcome=GateOutcomeKind.SENT,
        sent=SentAnswer(status=cast("int", status), rate_headers={}, body=body, sign_ts=1),
        refusal=None,
        not_ready=None,
        fault_phase=None,
    )
    result = classify_write_outcome(segment=ContractVenue.USD_M, gate_outcome=gate)
    assert isinstance(result.outcome_class, OutcomeClass)
    event(result.outcome_class.value)
    assert result.outcome_class is not OutcomeClass.NOT_SENT
    if result.outcome_class is OutcomeClass.ACCEPTED:
        assert type(status) is int
        assert status == 200
        assert result.exchange_code in {None, 200}
        payload = json.loads(body)
        assert isinstance(payload, dict)
        native_code = payload.get("code")
        assert "code" not in payload or (type(native_code) is int and native_code == 200)
        assert payload.get("status") != "REJECTED"
        assert payload.get("algoStatus") != "REJECTED"
    assert not result.read_retry_allowed


# Literal C-01/AMEND4 input domain; no product codec/hash/role-set oracle.
_CORE_MINT_ROLES = (
    "ent",
    "add",
    "rpl",
    "red",
    "cls",
    "stp",
    "tkp",
    "trl",
    "emg",
    "bkp",
    "brc",
    "lqr",
    "xsc",
    "kfl",
    "man",
    "drl",
    "lgu",
)


@given(
    intent_suffix=st.text(alphabet="0123456789ABCDEFGHJKMNPQRSTVWXYZ", min_size=26, max_size=26),
    role=st.sampled_from(_CORE_MINT_ROLES),
    purpose=st.sampled_from(list(DispatchPurpose)),
    venue=st.sampled_from(list(ContractVenue)),
    attempt=st.integers(min_value=0, max_value=99),
    slice_index=st.integers(min_value=0, max_value=2**63 - 1),
    revision=st.integers(min_value=0, max_value=2**63 - 1),
)
@example(
    intent_suffix="00000000000000000000000000",
    role="ent",
    purpose=DispatchPurpose.PRIMARY,
    venue=ContractVenue.USD_M,
    attempt=0,
    slice_index=0,
    revision=0,
)
def test_cross_book_client_ids_have_distinct_full_ids_and_digest_suffixes(
    intent_suffix: str,
    role: str,
    purpose: DispatchPurpose,
    venue: ContractVenue,
    attempt: int,
    slice_index: int,
    revision: int,
) -> None:
    """The book must affect the hash, beyond the visible book prefix (PLAN89)."""
    key = DispatchKey(
        intent_id="ti_" + intent_suffix,
        purpose=purpose,
        attempt=attempt,
        slice=slice_index,
    )
    client_ids = [
        client_id(key, ClientIdRole(role), BookLetter(book), venue, revision)
        for book in ("L", "P", "S", "B")
    ]
    assert len(set(client_ids)) == 4
    # AMEND4 has exactly role3 + book1 + attempt2 before its 26-character suffix.
    assert len({value[6:] for value in client_ids}) == 4


# E2 OP-1 suffix only. The qualified E1/OP-4 prefix above is byte-exact.
# isort: off
from tests.unit.execution import oms_normal_inputs as _op1_cases  # noqa: E402
from trader_domain import exec_machine as _op1_machine  # noqa: E402
from trader_domain.exchange_models import OrderStatus as _Op1Status  # noqa: E402
# isort: on


@given(
    initial=st.sampled_from(["SENT", "ABSENT", "FILLED", "CANCELED", "EXPIRED", "REJECTED"]),
    facts=st.lists(
        st.tuples(
            st.sampled_from(["R", "S", "Q"]),
            st.sampled_from(
                ["NEW", "PARTIALLY_FILLED", "FILLED", "CANCELED", "EXPIRED", "UNKNOWN"]
            ),
            st.integers(min_value=0, max_value=10),
            st.one_of(st.none(), st.integers(min_value=0, max_value=20)),
        ),
        max_size=20,
    ),
)
def test_op1_normal_order_terminal_monotone_and_absence_rules(
    initial: str,
    facts: list[tuple[str, str, int, int | None]],
) -> None:
    # The oracle's literal terminal set deliberately does not use product TERMINAL.
    terminals = {"FILLED", "CANCELED", "EXPIRED", "REJECTED", "ABSENT"}
    current = _op1_cases.order(_op1_machine.OrderState(initial))
    for index, (source, status, quantity, timestamp) in enumerate(facts):
        previous = current
        evidence = _op1_cases.native(
            previous,
            _Op1Status(status),
            _op1_cases.D(quantity),
            source=_op1_machine.EvidenceSource(source),
            observed=_op1_cases.NOW + index,
            exchange_ms=timestamp,
        )
        current, effects = _op1_machine.apply_evidence(previous, evidence)
        assert current.cumulative_quantity >= previous.cumulative_quantity
        assert current.family is previous.family
        assert current.scope == previous.scope
        assert current.key == previous.key
        if previous.state is not None and previous.state.value in terminals - {"ABSENT"}:
            assert current.state is previous.state
        if (
            previous.state is not None
            and previous.state.value not in terminals
            and status == "UNKNOWN"
        ):
            # Literal OP-1 rule, independent of the machine's status-to-state table.
            assert current.state is _op1_machine.OrderState.UNKNOWN
            assert _op1_machine.EffectKind.FREEZE_ENTRY in {effect.kind for effect in effects}
        # No R/S/Q status fact can manufacture ABSENT; only structured O17 can.
        if current.state is _op1_machine.OrderState.ABSENT:
            assert previous.state is _op1_machine.OrderState.ABSENT
        if previous.state is _op1_machine.OrderState.ABSENT and source == "R":
            assert current.state is previous.state
        protected = sum(
            (
                effect.quantity
                for effect in effects
                if effect.kind is _op1_machine.EffectKind.PROTECT_FILL
                and effect.quantity is not None
            ),
            _op1_cases.D(0),
        )
        assert protected == current.cumulative_quantity - previous.cumulative_quantity


@given(
    first_source=st.sampled_from(["S", "R", "Q"]),
    incoming_source=st.sampled_from(["S", "R", "Q"]),
    native_time=st.integers(min_value=0, max_value=2**63 - 1),
)
@example(first_source="Q", incoming_source="R", native_time=0)
@example(first_source="Q", incoming_source="S", native_time=0)
@example(first_source="R", incoming_source="S", native_time=0)
@example(first_source="R", incoming_source="Q", native_time=0)
@example(first_source="S", incoming_source="Q", native_time=0)
@example(first_source="S", incoming_source="R", native_time=0)
def test_op1_literal_q_over_r_over_s_and_unknown_status_laws(
    first_source: str, incoming_source: str, native_time: int
) -> None:
    # These priorities are the PLAN 5.1 literals, never the product priority mapping.
    rank = {"S": 0, "R": 1, "Q": 2}
    own = _op1_cases.order()
    first, _ = _op1_machine.apply_evidence(
        own,
        _op1_cases.native(
            own,
            _Op1Status.NEW,
            _op1_cases.D(0),
            source=_op1_machine.EvidenceSource(first_source),
            observed=_op1_cases.NOW,
            exchange_ms=native_time,
        ),
    )
    changed, effects = _op1_machine.apply_evidence(
        first,
        _op1_cases.native(
            first,
            _Op1Status.CANCELED,
            _op1_cases.D(0),
            source=_op1_machine.EvidenceSource(incoming_source),
            observed=_op1_cases.NOW + 1,
            exchange_ms=native_time,
        ),
    )
    if rank[incoming_source] < rank[first_source]:
        assert changed.state is not None
        assert changed.state.value == "ACKED"
        assert changed.last_source is not None
        assert changed.last_source.value == first_source
        assert _op1_machine.EffectKind.RELEASE_UNFILLED not in {effect.kind for effect in effects}
    else:
        assert changed.state is not None
        assert changed.state.value == "CANCELED"
        assert changed.last_source is not None
        assert changed.last_source.value == incoming_source
    unknown, unknown_effects = _op1_machine.apply_evidence(
        first,
        _op1_cases.native(
            first,
            _Op1Status.UNKNOWN,
            _op1_cases.D(0),
            source=_op1_machine.EvidenceSource(incoming_source),
            observed=_op1_cases.NOW + 1,
            exchange_ms=native_time,
        ),
    )
    assert unknown.state is not None
    assert unknown.state.value == "UNKNOWN"
    assert {"FREEZE_ENTRY", "KEEP_RESERVATION", "VERIFY_ORDER"} <= {
        effect.kind.value for effect in unknown_effects
    }


# E2 intent/trade properties: original full dcc6 bytes above remain unchanged.
# isort: off
from tests.unit.execution import oms_property_inputs as _op2_cases  # noqa: E402
from tests.unit.execution import oms_property_inputs as _trade_cases  # noqa: E402
# isort: on


@given(
    repeats=st.integers(min_value=1, max_value=12),
    changed_size=st.integers(min_value=1, max_value=10),
    elapsed_ns=st.integers(min_value=0, max_value=4_000_000_000),
)
def test_op2_approved_payload_immutable_and_one_tx1_dispatch(
    repeats: int, changed_size: int, elapsed_ns: int
) -> None:
    current = _op2_cases.approved()
    assert current.approval is not None
    original = current.approval.model_dump()
    original_hash = current.approval.approval_hash
    evidence = _op2_cases.tx(current, elapsed_ns=elapsed_ns)
    dispatch_effects = 0
    for _ in range(repeats):
        current, effects = _op1_machine.intent_step(current, evidence)
        dispatch_effects += sum(effect.value == "DISPATCH_RECORDED" for effect in effects)
        assert current.state.value == "DISPATCHED"
        assert current.approval is not None
        assert current.approval.model_dump() == original
        assert current.approval.approval_hash == original_hash
        assert len(current.dispatch_keys) == 1
        assert current.dispatch_keys[0] == evidence.request.dispatch_key
    assert dispatch_effects == 1
    assert current.approval is not None
    assert current.verdict is not None
    replacement = current.approval.model_copy(
        update={"quantity": _op1_cases.D(changed_size) * current.approval.quantity_step}
    ).sealed()
    late = _op1_machine.IntentDecisionEvidence(current.created_utc_ns, current.verdict, replacement)
    unchanged, effects = _op1_machine.intent_step(current, late)
    assert unchanged == current
    assert [effect.value for effect in effects] == ["RISK.DUPLICATE_INTENT"]


@given(
    actions=st.lists(
        st.sampled_from(["timer", "unknown", "verify", "ordinary", "emergency"]),
        min_size=1,
        max_size=12,
    )
)
def test_op1_trade_alarm_can_only_be_discharged_by_verified_cover_or_emergency(
    actions: list[str],
) -> None:

    current = _trade_cases.trade(_op1_machine.TradeState.OPEN_UNPROTECTED)
    deadline = current.protection_deadline_mono_ns
    for index, action in enumerate(actions):
        before = current
        now = _trade_cases.DEADLINE + index + 1
        evidence: _op1_machine.TradeEvidence
        if action == "timer":
            evidence = _op1_machine.TimerEvidence(now)
        elif action == "unknown":
            evidence = _op1_machine.TradeCommandEvidence(
                _op1_machine.TradeAction.UNCERTAIN, None, now, None
            )
        elif action == "verify":
            evidence = _op1_machine.TradeReconcileEvidence(
                _trade_cases.proof(current, now=now), None, None
            )
        else:
            kind = (
                _op1_machine.TradeAction.CLOSE
                if action == "ordinary"
                else _op1_machine.TradeAction.EMERGENCY_CLOSE
            )
            evidence = _op1_machine.TradeCommandEvidence(
                kind, _trade_cases.close_request(current), now, None
            )
        try:
            current, effects = _op1_machine.trade_step(before, evidence)
        except ValueError:
            # The literal illegal-edge oracle does not read a product transition table.
            # An ordinary close needs verified cover; the emergency close that the timer asks
            # for in OPEN_UNPROTECTED and UNKNOWN must be recordable there (and when covered).
            assert action in {"ordinary", "emergency"}
            if action == "ordinary":
                assert before.state.value != "OPEN_PROTECTED"
            else:
                assert before.state.value not in {"OPEN_PROTECTED", "OPEN_UNPROTECTED", "UNKNOWN"}
            continue
        assert current.protection_deadline_mono_ns == deadline
        if action == "emergency" and before.state.value in {"OPEN_UNPROTECTED", "UNKNOWN"}:
            assert current.state.value == "CLOSING"
        if before.state.value == "OPEN_UNPROTECTED" and current.state.value != "OPEN_UNPROTECTED":
            assert (
                (action == "verify" and current.state.value == "OPEN_PROTECTED")
                or (action == "emergency" and current.state.value == "CLOSING")
                or (action == "unknown" and current.state.value == "UNKNOWN")
            )
        if action == "timer" and before.state.value in {"OPEN_UNPROTECTED", "UNKNOWN"}:
            assert "EMERGENCY_CLOSE" in {effect.value for effect in effects}


_OP3_PROFILE = sim_profile()


@given(
    quantity=st.integers(min_value=1, max_value=8),
    liquidity=st.integers(min_value=1, max_value=10),
    buy=st.booleans(),
    extra=st.integers(min_value=0, max_value=8),
)
def test_op3_fills_conserve_quantity_prices_reduce_only_and_linear_fees(
    quantity: int,
    liquidity: int,
    buy: bool,
    extra: int,
) -> None:
    """P5§8/OP3 literal and rational oracle; no product arithmetic is used as oracle."""
    engine, _ = sim_core(_OP3_PROFILE)
    engine.observe(sim_frame(bids=(("99", str(liquidity)),), asks=(("101", str(liquidity)),)))
    side = SimSide.BUY if buy else SimSide.SELL
    limit = "101" if buy else "99"
    req = sim_order(_OP3_PROFILE, quantity=str(quantity), side=side, price=limit, tif=SimTif.IOC)
    result = engine.accept(req)
    expected = min(quantity, liquidity)
    assert sum(Fraction(fill.quantity) for fill in result.fills) == expected
    assert result.executed_quantity <= quantity
    for fill in result.fills:
        assert fill.price <= Decimal(limit) if buy else fill.price >= Decimal(limit)
        assert Decimal(95) <= fill.price <= Decimal(105)
        assert Fraction(fill.commission) == Fraction(fill.quantity) * Fraction(
            fill.price
        ) * Fraction(1, 2000)
    before = engine.quantity
    close = sim_order(
        _OP3_PROFILE,
        serial=2,
        quantity=str(expected + extra),
        side=SimSide.SELL if buy else SimSide.BUY,
        reduce_only=True,
    )
    closing = engine.accept(close)
    assert abs(engine.quantity) <= abs(before)
    assert engine.quantity * before >= 0
    assert closing.executed_quantity <= abs(before)
    assert all(
        Fraction(fill.commission)
        == Fraction(fill.quantity) * Fraction(fill.price) * Fraction(1, 2000)
        for fill in closing.fills
    )
