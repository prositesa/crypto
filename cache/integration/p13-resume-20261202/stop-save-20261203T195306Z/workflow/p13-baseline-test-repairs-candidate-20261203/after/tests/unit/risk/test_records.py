"""Canonical JSON, the hash-chained records, the verdict and the approval (plan task R2).

The canonical text is checked against its definition (GLOSSARY 0.5: sorted keys, no white space,
no float; plus ASCII and the canonical decimal text of the plan), the records round-trip through
their JSON and every change, removal or reordering in a chain is detected. The verdict refuses to
contradict itself, ``ApprovedOrderIntent.verify`` refuses a hand-built or altered approval, and the
AI's view of a verdict has no money-named and no benchmark field.
"""

import hashlib
import json
from decimal import Decimal
from enum import StrEnum
from typing import Any, Final

import pytest
from pydantic import BaseModel, ValidationError

from tests.architecture.rules.money import is_money_name
from tests.unit.risk.support import (
    HASH_A,
    HASH_B,
    HASH_C,
    approval_fields,
    make_approval,
    make_intent,
    make_limits,
    make_verdict,
    verdict_fields,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_limits import LimitSetStatus, limit_set_record
from trader_domain.risk_records import (
    GENESIS_HASH,
    UNSEALED,
    CapitalAllocationChanged,
    ChainedRecord,
    EventKind,
    JsonObject,
    KillSwitchEngaged,
    KillSwitchReleased,
    LimitBreached,
    LimitsChanged,
    RecordIntegrityError,
    RecordKind,
    ReleaseCause,
    RiskEvent,
    RiskEventRecord,
    RiskLimitSetRecord,
    ScenarioSetRecord,
    TradeApproved,
    TradeRejected,
    canonical_json,
    content_hash,
    plain,
    verify_chain,
)
from trader_domain.risk_state import LiveCapitalState
from trader_domain.risk_verdict import (
    AiRiskView,
    ApprovedOrderIntent,
    FeasibilityAnswer,
    LimitHeadroom,
    RiskVerdict,
    VerdictDecision,
    check_record,
)
from trader_domain.venues import VenueId

D = Decimal
SCENARIOS: Final[JsonObject] = {"days": 2, "symbols": ["BTCUSDT"], "losses": ["0.012", "-0.004"]}


class _Colour(StrEnum):
    RED = "RED"


# --- canonical JSON ------------------------------------------------------------------------------


def test_the_canonical_text_sorts_keys_and_has_no_white_space() -> None:
    value = {"b": 1, "a": {"d": [True, None], "c": "x"}}
    assert canonical_json(value) == '{"a":{"c":"x","d":[true,null]},"b":1}'
    assert canonical_json(dict(reversed(list(value.items())))) == canonical_json(value)


def test_the_canonical_text_is_ascii_and_escapes_the_rest() -> None:
    assert canonical_json({"symbol": "币安USDT"}) == '{"symbol":"\\u5e01\\u5b89USDT"}'


@pytest.mark.parametrize(
    ("number", "text"),
    [
        (D("0.10"), "0.1"),
        (D("0.1"), "0.1"),
        (D("1E+2"), "100"),
        (D("-0"), "0"),
        (D("0.000"), "0"),
        (D("-12.500"), "-12.5"),
        (D("1E-8"), "0.00000001"),
        (
            D("100000000.12345678901234567890123456789"),
            "100000000.12345678901234567890123456789",
        ),
    ],
)
def test_a_decimal_is_written_as_its_canonical_text(number: Decimal, text: str) -> None:
    assert plain(number) == text
    assert canonical_json({"x": number}) == f'{{"x":"{text}"}}'


def test_an_enum_is_its_value_a_tuple_is_a_list_and_a_model_is_its_fields() -> None:
    class Item(BaseModel):
        colour: _Colour
        sizes: tuple[Decimal, ...]

    item = Item(colour=_Colour.RED, sizes=(D("1.50"), D(2)))
    assert plain(item) == {"colour": "RED", "sizes": ["1.5", "2"]}
    assert plain((1, "a", False)) == [1, "a", False]


@pytest.mark.parametrize(
    "value",
    [{"x": 0.5}, [1.0], {1: "a"}, {_Colour.RED: "a"}, {"x": object()}, b"bytes"],
    ids=["float", "float in list", "int key", "enum key", "object", "bytes"],
)
def test_floats_and_values_of_no_json_kind_are_refused(value: object) -> None:
    with pytest.raises(TypeError):
        canonical_json(value)


@pytest.mark.parametrize("number", [D("NaN"), D("Infinity"), D("-Infinity")])
def test_a_non_finite_decimal_is_refused(number: Decimal) -> None:
    with pytest.raises(ValueError, match="finite"):
        canonical_json({"x": number})


def test_the_content_hash_is_the_sha256_of_the_canonical_text() -> None:
    value = {"b": [1, D("2.0")], "a": "z"}
    expected = hashlib.sha256(b'{"a":"z","b":[1,"2"]}').hexdigest()
    assert content_hash(value) == expected
    assert content_hash(dict(reversed(list(value.items())))) == expected


# --- records and chains --------------------------------------------------------------------------


def _event(event: Any, prev_hash: str, at: int) -> RiskEventRecord:
    return RiskEventRecord(
        record_kind=RecordKind.RISK_EVENT, prev_hash=prev_hash, at_utc_ns=at, event=event
    ).sealed()


def _scenario_record(prev_hash: str, at: int) -> ScenarioSetRecord:
    return ScenarioSetRecord(
        record_kind=RecordKind.SCENARIO_SET,
        prev_hash=prev_hash,
        at_utc_ns=at,
        scenario_set_hash=content_hash(SCENARIOS),
        scenario_set=SCENARIOS,
    ).sealed()


def _rejection() -> TradeRejected:
    return TradeRejected(
        event_kind=EventKind.TRADE_REJECTED,
        book=RiskBook.PAPER,
        intent_id=make_intent().intent_id,
        symbol="BTCUSDT",
        reason_codes=(RiskCode.NO_STOP, RiskCode.STOP_TOO_TIGHT),
        binding_constraint=None,
        limit_set_hash=HASH_A,
        verdict_hash=HASH_B,
    )


def _chain() -> list[ChainedRecord]:
    first = check_record(make_intent(), make_verdict(), prev_hash=GENESIS_HASH, at_utc_ns=1)
    second = _event(_rejection(), first.record_hash, 2)
    third = limit_set_record(make_limits(), prev_hash=second.record_hash, at_utc_ns=3)
    fourth = _scenario_record(third.record_hash, 4)
    return [first, second, third, fourth]


def test_a_chain_of_every_record_kind_verifies() -> None:
    chain = _chain()
    verify_chain(chain)
    assert [record.record_kind for record in chain] == [
        RecordKind.RISK_CHECK,
        RecordKind.RISK_EVENT,
        RecordKind.RISK_LIMIT_SET,
        RecordKind.SCENARIO_SET,
    ]


@pytest.mark.parametrize("index", range(4))
def test_every_record_reads_back_from_its_json(index: int) -> None:
    record = _chain()[index]
    again = type(record).from_json(record.to_json())
    assert again == record
    assert again.to_json() == record.to_json()


def test_the_check_record_gives_back_the_intent_and_the_verdict() -> None:
    record = check_record(make_intent(), make_verdict(), prev_hash=GENESIS_HASH, at_utc_ns=7)
    assert TradeIntent.model_validate(record.intent) == make_intent()
    assert RiskVerdict.from_record(record.verdict) == make_verdict()
    assert record.intent_id == make_intent().intent_id


def test_a_check_record_refuses_a_verdict_about_another_intent() -> None:
    other = make_verdict(intent_id=make_intent(symbol="ETHUSDT").intent_id)
    with pytest.raises(ValueError, match="not about this intent"):
        check_record(make_intent(), other, prev_hash=GENESIS_HASH, at_utc_ns=1)


def test_a_check_record_refuses_a_verdict_of_another_listing_segment() -> None:
    """Multi-venue task MV1: a verdict names the segment of its intent."""
    other_segment = make_verdict(venue=ContractVenue.BYBIT_LINEAR)
    with pytest.raises(ValueError, match="not about this intent"):
        check_record(make_intent(), other_segment, prev_hash=GENESIS_HASH, at_utc_ns=1)
    bybit = make_intent(venue="BYBIT_LINEAR")
    record = check_record(
        bybit,
        make_verdict(intent_id=bybit.intent_id, venue=ContractVenue.BYBIT_LINEAR),
        prev_hash=GENESIS_HASH,
        at_utc_ns=1,
    )
    assert record.intent_id == bybit.intent_id


def test_a_changed_record_breaks_the_chain_at_its_position() -> None:
    chain = _chain()
    changed = chain[1].model_copy(update={"at_utc_ns": 99})
    with pytest.raises(RecordIntegrityError, match="record 1 does not match"):
        verify_chain([chain[0], changed, *chain[2:]])


def test_a_removed_or_reordered_record_breaks_the_chain() -> None:
    chain = _chain()
    with pytest.raises(RecordIntegrityError, match="record 1 does not link"):
        verify_chain([chain[0], *chain[2:]])
    with pytest.raises(RecordIntegrityError, match="record 0 does not link"):
        verify_chain([chain[1], chain[0], *chain[2:]])
    with pytest.raises(RecordIntegrityError, match="record 0 does not link"):
        verify_chain(chain, start=HASH_C)


def test_an_unsealed_record_never_verifies() -> None:
    record = _chain()[0].model_copy(update={"record_hash": UNSEALED})
    with pytest.raises(RecordIntegrityError):
        record.verify()


def test_a_tampered_json_text_is_refused_on_reading() -> None:
    record = _chain()[1]
    text = record.to_json().replace('"RISK.STOP_TOO_TIGHT"', '"RISK.STALE_INTENT"')
    assert text != record.to_json()
    with pytest.raises(RecordIntegrityError):
        RiskEventRecord.from_json(text)


def test_a_read_back_record_too_deep_to_hash_is_an_integrity_error() -> None:
    """Review of the merge 2026-10-16: the one encoder refuses nesting deeper than 32 levels; a
    stored record that holds such a value (a damaged or foreign store) must fail as an integrity
    error at its position, not as a bare encoder error a Phase 5 reader would not catch."""
    record = _chain()[0]
    document = json.loads(record.to_json())
    deep: dict[str, Any] = {"leaf": 1}
    for _ in range(40):
        deep = {"a": deep}
    document["intent"] = deep
    text = json.dumps(document)
    with pytest.raises(RecordIntegrityError, match="cannot be hashed"):
        type(record).from_json(text)
    damaged = type(record).model_validate_json(text)
    with pytest.raises(RecordIntegrityError, match="record 0 does not match its hash"):
        verify_chain([damaged])


def test_a_scenario_set_is_named_by_its_content() -> None:
    with pytest.raises(ValidationError):
        ScenarioSetRecord(
            record_kind=RecordKind.SCENARIO_SET,
            prev_hash=GENESIS_HASH,
            at_utc_ns=0,
            scenario_set_hash=HASH_A,
            scenario_set=SCENARIOS,
        )


def _limit_set_record(limit_set_hash: str, limit_set: JsonObject) -> RiskLimitSetRecord:
    return RiskLimitSetRecord(
        record_kind=RecordKind.RISK_LIMIT_SET,
        prev_hash=GENESIS_HASH,
        at_utc_ns=1,
        limit_set_hash=limit_set_hash,
        limit_set=limit_set,
    )


def test_a_limit_set_record_is_named_by_its_content() -> None:
    """Review finding F3: a record that names the confirmed set's hash while it carries a looser
    set (leverage 50) is refused when it is built, so it can never be sealed into a chain."""
    confirmed = make_limits(status=LimitSetStatus.USER_SET)
    looser = make_limits({"risk.limits.max_leverage": 50}, status=LimitSetStatus.USER_SET)
    assert looser.content_hash != confirmed.content_hash
    _limit_set_record(looser.content_hash, looser.to_record()).sealed().verify()
    with pytest.raises(ValidationError, match="not the hash the limit set names"):
        _limit_set_record(confirmed.content_hash, looser.to_record())


def test_a_limit_set_record_whose_object_names_another_hash_is_refused() -> None:
    """The object names the hash of the confirmed set while its values are the looser set's."""
    confirmed = make_limits(status=LimitSetStatus.USER_SET)
    looser = make_limits({"risk.limits.max_leverage": 50}, status=LimitSetStatus.USER_SET)
    carried = {**looser.to_record(), "limit_set_hash": confirmed.content_hash}
    with pytest.raises(ValidationError, match="not the hash of the limit values"):
        _limit_set_record(confirmed.content_hash, carried)


def test_a_limit_set_record_whose_object_was_edited_is_refused() -> None:
    record = make_limits().to_record()
    edited = {**record, "status": LimitSetStatus.LIVE_CONFIRMED.value}
    limit_set_hash = record["limit_set_hash"]
    assert isinstance(limit_set_hash, str)
    with pytest.raises(ValidationError, match="object hash"):
        _limit_set_record(limit_set_hash, edited)


def test_a_record_holds_no_float() -> None:
    with pytest.raises(ValidationError):
        ScenarioSetRecord.model_validate(
            {
                "record_kind": RecordKind.SCENARIO_SET,
                "prev_hash": GENESIS_HASH,
                "at_utc_ns": 0,
                "scenario_set_hash": HASH_A,
                "scenario_set": {"x": 0.5},
            }
        )


# --- event payloads ------------------------------------------------------------------------------


def test_every_event_kind_has_a_payload_that_chains() -> None:
    approved = TradeApproved(
        event_kind=EventKind.TRADE_APPROVED,
        book=RiskBook.PAPER,
        intent_id=make_intent().intent_id,
        symbol="BTCUSDT",
        clipped=True,
        reason_codes=(RiskCode.LIMIT_POSITION_NOTIONAL, RiskCode.SIZE_CLIPPED),
        binding_constraint=RiskCode.LIMIT_POSITION_NOTIONAL,
        approved_quantity=D("0.03"),
        limit_set_hash=HASH_A,
        verdict_hash=HASH_B,
        valid_until_utc_ns=10,
        reservation_id="rsv-1",
    )
    events: list[RiskEvent] = [
        approved,
        _rejection(),
        LimitBreached(
            event_kind=EventKind.LIMIT_BREACHED,
            book=RiskBook.PAPER,
            code=RiskCode.LIMIT_DAILY_LOSS,
            used=D("0.021"),
            limit=D("0.02"),
        ),
        LimitsChanged(
            event_kind=EventKind.LIMITS_CHANGED,
            old_hash=None,
            new_hash=HASH_A,
            changed_keys=("risk.limits.max_leverage",),
        ),
        KillSwitchEngaged(
            event_kind=EventKind.KILL_SWITCH_ENGAGED,
            book=RiskBook.LIVE,
            trip_id="trip-1",
            reason_codes=(RiskCode.LIMIT_DRAWDOWN, RiskCode.KILL_SWITCH_ACTIVE),
            flatten=True,
        ),
        KillSwitchReleased(
            event_kind=EventKind.KILL_SWITCH_RELEASED,
            book=RiskBook.LIVE,
            trip_id="trip-1",
            cause=ReleaseCause.USER_RESUME,
        ),
        CapitalAllocationChanged(
            event_kind=EventKind.CAPITAL_ALLOCATION_CHANGED,
            book=RiskBook.LIVE,
            actor="SYSTEM",
            venue=VenueId.BINANCE,
            prior_unit_ref=None,
            prior_revision=0,
            capital=LiveCapitalState(
                mode="LADDER",
                rung=D("0.10"),
                ai_share=None,
                source_ref="capital-unit-1",
                revision=1,
                ai_source_ref=None,
                step_started_exchange_ms=0,
                drawdown_trip_id=None,
                drawdown_resume_ref=None,
                step_facts_ref=None,
            ).model_dump(mode="json"),
        ),
    ]
    assert {event.event_kind for event in events} == set(EventKind)
    chain: list[ChainedRecord] = []
    for at, event in enumerate(events):
        chain.append(_event(event, chain[-1].record_hash if chain else GENESIS_HASH, at))
    verify_chain(chain)
    for record in chain:
        assert RiskEventRecord.from_json(record.to_json()) == record


def test_an_engaged_kill_switch_names_itself() -> None:
    with pytest.raises(ValidationError):
        KillSwitchEngaged(
            event_kind=EventKind.KILL_SWITCH_ENGAGED,
            book=RiskBook.PAPER,
            trip_id="trip-1",
            reason_codes=(RiskCode.LIMIT_DRAWDOWN,),
            flatten=False,
        )


def test_payload_codes_come_once_in_catalogue_order() -> None:
    with pytest.raises(ValidationError):
        TradeRejected.model_validate(
            {
                **_rejection().model_dump(),
                "reason_codes": (RiskCode.STOP_TOO_TIGHT, RiskCode.NO_STOP),
            }
        )
    with pytest.raises(ValidationError):
        TradeRejected.model_validate({**_rejection().model_dump(), "reason_codes": ()})


def test_a_recorded_number_is_a_decimal_or_its_text_never_a_float() -> None:
    fields = {
        "event_kind": "LIMIT_BREACHED",
        "book": "PAPER",
        "code": "RISK.LIMIT_DAILY_LOSS",
        "used": "0.021",
        "limit": D("0.02"),
    }
    assert LimitBreached.model_validate(fields).used == D("0.021")
    for bad in (0.021, 1, "2.1E-2", " 0.021"):
        with pytest.raises(ValidationError):
            LimitBreached.model_validate({**fields, "used": bad})


# --- the verdict ---------------------------------------------------------------------------------

_NO_SIZE: Final[dict[str, Any]] = {
    "approved_quantity": None,
    "approved_notional_usd": None,
    "approved_notional_fraction": None,
    "effective_leverage": None,
    "margin_type": None,
    "margin_asset": None,
    "valid_until_utc_ns": None,
    "reservation_id": None,
}
_CLIPPED: Final[dict[str, Any]] = {
    "decision": VerdictDecision.APPROVED_CLIPPED,
    "reason_codes": (RiskCode.LIMIT_POSITION_NOTIONAL, RiskCode.SIZE_CLIPPED),
    "binding_constraint": RiskCode.LIMIT_POSITION_NOTIONAL,
}
_REJECTED: Final[dict[str, Any]] = {
    **_NO_SIZE,
    "decision": VerdictDecision.REJECTED,
    "reason_codes": (RiskCode.NO_STOP,),
}

VALID_VERDICTS: Final[dict[str, dict[str, Any]]] = {
    "approved entry": {},
    "clipped entry": _CLIPPED,
    "rejected entry": _REJECTED,
    "approved reduction": {**_NO_SIZE, "effect": IntentEffect.RISK_REDUCING},
    "rejected reduction": {
        **_REJECTED,
        "effect": IntentEffect.RISK_REDUCING,
        "reason_codes": (RiskCode.REDUCE_ONLY_REQUIRED,),
    },
    "probe size without an edge in PAPER": {"reason_codes": (RiskCode.KELLY_NO_EDGE,)},
    "no edge rejects in LIVE": {
        **_REJECTED,
        "book": RiskBook.LIVE,
        "reason_codes": (RiskCode.KELLY_NO_EDGE,),
    },
    "a dry run": {"dry_run": True, "reservation_id": None},
}


@pytest.mark.parametrize("case", list(VALID_VERDICTS))
def test_a_consistent_verdict_is_accepted_and_reads_back(case: str) -> None:
    verdict = make_verdict(**VALID_VERDICTS[case])
    assert RiskVerdict.from_record(verdict.to_record()) == verdict
    assert RiskVerdict.from_record(json.loads(canonical_json(verdict))) == verdict


INVALID_VERDICTS: Final[dict[str, dict[str, Any]]] = {
    "a rejection without a code": {**_REJECTED, "reason_codes": ()},
    "a rejection with only information": {**_REJECTED, "reason_codes": (RiskCode.SIZE_CLIPPED,)},
    "a rejection with a size": {**_REJECTED, "approved_quantity": D("0.03")},
    "a rejection with a reservation": {**_REJECTED, "reservation_id": "rsv-1"},
    "an approval with a rejecting code": {"reason_codes": (RiskCode.NO_STOP,)},
    "an approval with a clip code": {"reason_codes": (RiskCode.LIMIT_POSITION_NOTIONAL,)},
    "no edge approved in LIVE": {"book": RiskBook.LIVE, "reason_codes": (RiskCode.KELLY_NO_EDGE,)},
    "a clip without SIZE_CLIPPED": {
        **_CLIPPED,
        "reason_codes": (RiskCode.LIMIT_POSITION_NOTIONAL,),
    },
    "a clip without its binding code": {**_CLIPPED, "binding_constraint": None},
    "a clip bound by a code that cannot clip": {
        **_CLIPPED,
        "reason_codes": (RiskCode.LIMIT_DAILY_LOSS, RiskCode.SIZE_CLIPPED),
        "binding_constraint": RiskCode.LIMIT_DAILY_LOSS,
    },
    "a clip of a reduction": {**_CLIPPED, **_NO_SIZE, "effect": IntentEffect.RISK_REDUCING},
    "an entry approved without a size": {"approved_quantity": None},
    "an entry approved without a lifetime": {"valid_until_utc_ns": None},
    "an approved reduction with a size": {"effect": IntentEffect.RISK_REDUCING},
    "a dry run holding a reservation": {"dry_run": True},
    "codes out of catalogue order": {
        **_REJECTED,
        "reason_codes": (RiskCode.STOP_TOO_TIGHT, RiskCode.NO_STOP),
    },
    "a repeated code": {**_REJECTED, "reason_codes": (RiskCode.NO_STOP, RiskCode.NO_STOP)},
    "a zero quantity": {"approved_quantity": D(0)},
    "a float amount": {"approved_notional_usd": 2482.8},
    "an unknown margin type": {"margin_type": "UNKNOWN"},
    "a malformed hash": {"inputs_hash": "ABC"},
}


@pytest.mark.parametrize("case", list(INVALID_VERDICTS))
def test_a_verdict_that_contradicts_itself_is_refused(case: str) -> None:
    with pytest.raises(ValidationError):
        RiskVerdict(**verdict_fields(**INVALID_VERDICTS[case]))


def test_the_verdict_hash_names_its_content() -> None:
    verdict = make_verdict()
    assert verdict.verdict_hash == content_hash(verdict.to_record())
    assert make_verdict(dry_run=True, reservation_id=None).verdict_hash != verdict.verdict_hash


# --- the approved order intent -------------------------------------------------------------------


def test_a_sealed_approval_verifies_and_reads_back() -> None:
    approval = make_approval()
    approval.verify()
    again = ApprovedOrderIntent.model_validate(json.loads(canonical_json(approval)))
    assert again == approval
    again.verify()


def test_a_hand_built_approval_with_a_wrong_hash_is_refused() -> None:
    forged = ApprovedOrderIntent(**approval_fields(approval_hash=HASH_A))
    with pytest.raises(RecordIntegrityError):
        forged.verify()
    with pytest.raises(RecordIntegrityError):
        ApprovedOrderIntent(**approval_fields()).verify()


def test_an_approval_changed_after_sealing_is_refused() -> None:
    approval = make_approval()
    larger = approval.model_copy(update={"quantity": D("0.300")})
    with pytest.raises(RecordIntegrityError):
        larger.verify()
    resealed_off_step = approval.model_copy(update={"quantity": D("0.0305")}).sealed()
    with pytest.raises(RecordIntegrityError, match="rules"):
        resealed_off_step.verify()


INVALID_APPROVALS: Final[dict[str, dict[str, Any]]] = {
    "a quantity off the step": {"quantity": D("0.0305")},
    "an entry price off the tick": {"entry_price": D("82760.05")},
    "a MARKET order with a price": {"order_kind": "MARKET"},
    "a LIMIT order without a time in force": {"time_in_force": None},
    "a reduce-only entry": {"reduce_only": True},
    "an unknown side": {"side": "UNKNOWN"},
    "an unknown family": {"family": "UNKNOWN"},
    "an unknown target margin type": {"target_margin_type": "UNKNOWN"},
    "leverage above the exchange maximum": {"target_leverage": 126},
    "a repeated precondition": {
        "preconditions": ("FLAT_FOR_MARGIN_TYPE_CHANGE", "FLAT_FOR_MARGIN_TYPE_CHANGE")
    },
    "four take-profits": {
        "take_profits": [
            {"order_type": "TAKE_PROFIT_MARKET", "trigger_price": "90000.0", "quantity": "0.001"}
        ]
        * 4
    },
    "take-profits larger than the entry": {
        "take_profits": [
            {"order_type": "TAKE_PROFIT_MARKET", "trigger_price": "90000.0", "quantity": "0.020"}
        ]
        * 2
    },
}


@pytest.mark.parametrize("case", list(INVALID_APPROVALS))
def test_a_malformed_approval_is_refused(case: str) -> None:
    with pytest.raises(ValidationError):
        ApprovedOrderIntent(**approval_fields(**INVALID_APPROVALS[case]))


def test_a_stop_closes_the_position_or_a_quantity_never_both() -> None:
    stop = make_approval().stop
    with pytest.raises(ValidationError):
        type(stop).model_validate({**stop.model_dump(), "quantity": D("0.03")})
    partial = type(stop).model_validate(
        {**stop.model_dump(), "close_position": False, "quantity": D("0.03")}
    )
    make_approval(stop=partial).verify()


# --- what the AI sees ----------------------------------------------------------------------------


@pytest.mark.parametrize("model", [AiRiskView, LimitHeadroom, FeasibilityAnswer])
def test_the_ai_view_has_no_money_named_and_no_benchmark_field(model: type[BaseModel]) -> None:
    for name in model.model_fields:
        assert not is_money_name(name), name
        assert "bench" not in name.lower(), name
        assert "key" not in name.lower(), name


def test_the_ai_view_of_a_verdict_carries_fractions_r_and_headroom() -> None:
    verdict = make_verdict(**_CLIPPED)
    view = AiRiskView.of(verdict)
    assert view.decision is VerdictDecision.APPROVED_CLIPPED
    assert view.reason_codes == verdict.reason_codes
    assert view.binding_constraint is RiskCode.LIMIT_POSITION_NOTIONAL
    assert view.approved_risk_fraction == verdict.max_loss_fraction
    assert view.worst_case_loss_r == verdict.worst_case_loss_r
    assert view.headroom == tuple(
        LimitHeadroom(code=use.code, headroom=use.headroom_after) for use in verdict.utilization
    )
    assert "notional_usd" not in canonical_json(view)


def test_feasibility_follows_the_decision() -> None:
    assert FeasibilityAnswer.of(make_verdict()).feasible
    rejected = FeasibilityAnswer.of(make_verdict(**_REJECTED))
    assert not rejected.feasible
    assert rejected.reason_codes == (RiskCode.NO_STOP,)
