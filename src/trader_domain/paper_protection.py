"""Closed protection journal DATA shared by native calculation and replay.

This codec has no Source, Store, actor, clock, lock or publication authority.
Its caller must join these bytes to the original committed PRIMARY obligation.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from pydantic import TypeAdapter

from trader_domain.binance_write import build_write_request, frame_sha256
from trader_domain.brain_ids import MAX_INT64, EvidenceRef
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import OrderKind as JournalOrderKind
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import TradeAction, TradeCommandEvidence, TradeRecord, trade_step
from trader_domain.exec_plan import PlanFacts
from trader_domain.financial_job_scope import once_by_bytes
from trader_domain.guard_wire import GateEffect, GateOrigin, WriteRequest, decode, encode
from trader_domain.manage_vocab import ManageAction
from trader_domain.management_command import ManagementRequest
from trader_domain.plan_fire import split_plan_origin
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_records import RiskCheckRecord, plain_object
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict, VerdictDecision
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    CancelRequest,
    OrderRequest,
    OrderStore,
    OrderType,
)
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from collections.abc import Callable

_PUBLICATION_HEX_LENGTH = 64


@dataclass(frozen=True, slots=True)
class PrimaryPlanFields:
    """Strictly decoded immutable PRIMARY plan DATA, never current origin authority."""

    approval: ApprovedOrderIntent
    spec: InstrumentRiskSpec
    facts: PlanFacts
    request: OrderRequest
    management_entry_json: str | None = None


@dataclass(slots=True)
class _LastPlanFields:
    text: str | None = None
    value: PrimaryPlanFields | None = None


def primary_plan_fields(text: str, build: Callable[[], PrimaryPlanFields]) -> PrimaryPlanFields:
    """Reuse only the last exact plan's immutable fields inside this owned job.

    One constant-key slot replaces its previous value, including during full
    recovery; it never retains every historical plan. Outside the existing
    financial job scope each call builds afresh. A failed build installs nothing.
    """
    last = once_by_bytes("paper_protection.primary_plan_fields_last", "", _LastPlanFields)
    if last.text == text and last.value is not None:
        return last.value
    value = build()
    last.text, last.value = text, value
    return value


@dataclass(frozen=True, slots=True)
class ProtectionJournalData:
    phase: str
    primary_publication_id: str
    event_ordinal: int
    plan_json: str
    boot_id: str
    cover_json: str
    request: AlgoRequest | OrderRequest | CancelRequest
    record: DispatchRecord
    outcome_json: str | None
    management_command: ManagementRequest | None = None
    management_risk_check: RiskCheckRecord | None = None
    management_risk_prior_record_hash: str | None = None
    core_record_ref: str | None = None
    core_record_revision: int | None = None
    core_record_sha256: str | None = None
    replacement_deadline_mono_ns: int | None = None


_MANAGEMENT_FIELDS = frozenset(
    {
        "management_command_json",
        "management_risk_check_json",
        "management_risk_prior_record_hash",
        "core_record_ref",
        "core_record_revision",
        "core_record_sha256",
        "replacement_deadline_mono_ns",
    }
)


def _management_header(data: dict[str, Any]) -> tuple[ManagementRequest, RiskCheckRecord]:
    """Decode existing command/check families; these DATA never issue an action."""
    command_json, check_json = data["management_command_json"], data["management_risk_check_json"]
    if type(command_json) is not str or type(check_json) is not str:
        raise ValueError("PAPER_MANAGEMENT_ORIGINAL_COMMAND_CHECK_REQUIRED")
    adapter = TypeAdapter(ManagementRequest)
    command = adapter.validate_json(command_json, strict=True)
    check = RiskCheckRecord.from_json(check_json)
    if (
        canonical_bytes(loads_strict(adapter.dump_json(command))) != command_json.encode("ascii")
        or check.to_json() != check_json
        or command.operation_horizon is None
        or command.intent.book is not RiskBook.PAPER
        or check.book is not RiskBook.PAPER
        or canonical_bytes(check.intent) != canonical_bytes(plain_object(command.intent))
    ):
        raise ValueError("PAPER_MANAGEMENT_CANONICAL_ORIGINAL_COMMAND_REQUIRED")
    verdict = RiskVerdict.from_record(check.verdict)
    if (
        verdict.intent_id != command.intent.intent_id
        or verdict.book is not RiskBook.PAPER
        or verdict.venue is not command.intent.venue
        or verdict.dry_run
        or verdict.effect is not IntentEffect.RISK_REDUCING
        or verdict.decision is not VerdictDecision.APPROVED
    ):
        raise ValueError("PAPER_MANAGEMENT_ACTUAL_REDUCING_CHECK_REQUIRED")
    TypeAdapter(EvidenceRef).validate_python(data["core_record_ref"], strict=True)
    if type(data["core_record_revision"]) is not int or data["core_record_revision"] < 0:
        raise ValueError("PAPER_MANAGEMENT_ORIGINAL_CORE_REVISION_REQUIRED")
    for name in ("core_record_sha256", "management_risk_prior_record_hash"):
        value = data[name]
        if value is None and name == "management_risk_prior_record_hash":
            continue
        if (
            type(value) is not str
            or len(value) != _PUBLICATION_HEX_LENGTH
            or any(c not in "0123456789abcdef" for c in value)
        ):
            raise ValueError("PAPER_MANAGEMENT_ORIGINAL_RECORD_HASH_REQUIRED")
    cap = data["replacement_deadline_mono_ns"]
    if cap is not None and (
        type(cap) is not int
        or cap <= command.operation_horizon.issued_mono_ns
        or cap > command.operation_horizon.deadline_mono_ns
    ):
        raise ValueError("PAPER_MANAGEMENT_ORIGINAL_REPLACEMENT_CAP_REQUIRED")
    if command.step.action is ManageAction.TIGHTEN_STOP and cap is None:
        raise ValueError("PAPER_MANAGEMENT_ORIGINAL_REPLACEMENT_CAP_REQUIRED")
    return command, check


def _document(raw: str) -> dict[str, Any]:
    if type(raw) is not str:
        raise ValueError("PAPER_PROTECTION_CANONICAL_JSON_REQUIRED")
    data = loads_strict(raw.encode("ascii"))
    if type(data) is not dict or canonical_bytes(data) != raw.encode("ascii"):
        raise ValueError("PAPER_PROTECTION_CANONICAL_OBJECT_REQUIRED")
    return data


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperStopAdjustmentPreparation:
    """An unexecuted stop transition and its original bounded preparation DATA.

    These bytes prove neither placement nor a verified replacement. The actual
    Writer must still join the current predecessor and original Risk/Core rows.
    """

    primary_publication_id: str
    event_ordinal: int
    before_cover_json: str
    before: TradeRecord
    evidence: TradeCommandEvidence
    moved: TradeRecord
    management_command: ManagementRequest
    management_risk_check: RiskCheckRecord
    management_risk_prior_record_hash: str | None
    core_record_ref: str
    core_record_revision: int
    core_record_sha256: str
    prepared_mono_ns: int
    boot_id: str
    time_namespace: str
    replace_max_gap_ms: int
    window_deadline_mono_ns: int
    replacement_deadline_mono_ns: int

    def __post_init__(self) -> None:
        _check_stop_adjustment_preparation(self)


_STOP_ADJUSTMENT_PREPARATION_FORMAT = "trader.native-paper-stop-adjustment.v1"
_STOP_ADJUSTMENT_PREPARATION_FIELDS = frozenset(
    {
        "format",
        "primary_publication_id",
        "event_ordinal",
        "before_cover_json",
        "before_json",
        "evidence_json",
        "moved_json",
        "management_command_json",
        "management_risk_check_json",
        "management_risk_prior_record_hash",
        "core_record_ref",
        "core_record_revision",
        "core_record_sha256",
        "prepared_mono_ns",
        "boot_id",
        "time_namespace",
        "replace_max_gap_ms",
        "window_deadline_mono_ns",
        "replacement_deadline_mono_ns",
    }
)


def _stop_adjustment_preparation_payload(value: PaperStopAdjustmentPreparation) -> dict[str, Any]:
    return {
        "format": _STOP_ADJUSTMENT_PREPARATION_FORMAT,
        "primary_publication_id": value.primary_publication_id,
        "event_ordinal": value.event_ordinal,
        "before_cover_json": value.before_cover_json,
        "before_json": canonical_bytes(
            loads_strict(TypeAdapter(TradeRecord).dump_json(value.before))
        ).decode("ascii"),
        "evidence_json": canonical_bytes(
            loads_strict(TypeAdapter(TradeCommandEvidence).dump_json(value.evidence))
        ).decode("ascii"),
        "moved_json": canonical_bytes(
            loads_strict(TypeAdapter(TradeRecord).dump_json(value.moved))
        ).decode("ascii"),
        "management_command_json": canonical_bytes(
            loads_strict(TypeAdapter(ManagementRequest).dump_json(value.management_command))
        ).decode("ascii"),
        "management_risk_check_json": value.management_risk_check.to_json(),
        "management_risk_prior_record_hash": value.management_risk_prior_record_hash,
        "core_record_ref": value.core_record_ref,
        "core_record_revision": value.core_record_revision,
        "core_record_sha256": value.core_record_sha256,
        "prepared_mono_ns": value.prepared_mono_ns,
        "boot_id": value.boot_id,
        "time_namespace": value.time_namespace,
        "replace_max_gap_ms": value.replace_max_gap_ms,
        "window_deadline_mono_ns": value.window_deadline_mono_ns,
        "replacement_deadline_mono_ns": value.replacement_deadline_mono_ns,
    }


def _check_stop_adjustment_bounds(value: PaperStopAdjustmentPreparation) -> None:
    for name in (
        "prepared_mono_ns",
        "window_deadline_mono_ns",
        "replacement_deadline_mono_ns",
    ):
        moment = getattr(value, name)
        if type(moment) is not int or not 0 < moment <= MAX_INT64:
            raise ValueError("PAPER_STOP_ADJUSTMENT_ORIGINAL_BOUNDS_REQUIRED")
    if type(value.replace_max_gap_ms) is not int or value.replace_max_gap_ms <= 0:
        raise ValueError("PAPER_STOP_ADJUSTMENT_ORIGINAL_GAP_REQUIRED")
    horizon = value.management_command.operation_horizon
    if (
        horizon is None
        or (value.boot_id, value.time_namespace) != (horizon.boot_id, horizon.time_namespace)
        or not horizon.issued_mono_ns <= value.prepared_mono_ns < value.replacement_deadline_mono_ns
        or value.replacement_deadline_mono_ns
        != min(horizon.deadline_mono_ns, value.window_deadline_mono_ns)
        or value.window_deadline_mono_ns
        > value.prepared_mono_ns + value.replace_max_gap_ms * NS_PER_MS
        or type(value.evidence.observed_mono_ns) is not int
        or not horizon.issued_mono_ns <= value.evidence.observed_mono_ns <= value.prepared_mono_ns
    ):
        raise ValueError("PAPER_STOP_ADJUSTMENT_ORIGINAL_DOMAIN_CAP_REQUIRED")


def _check_stop_adjustment_transition(value: PaperStopAdjustmentPreparation) -> None:
    command, before, evidence, moved = (
        value.management_command,
        value.before,
        value.evidence,
        value.moved,
    )
    protection = command.intent.protection
    if (
        command.step.action is not ManageAction.TIGHTEN_STOP
        or command.step.stop is None
        or protection is None
        or protection.stop is None
        or protection.stop.trigger_price != command.step.stop
        or command.intent.trade_ref != before.trade_id
        or command.intent.instrument_key != before.key
        or command.intent.book is not before.scope.book
        or command.intent.venue is not before.scope.segment
        or evidence.action is not TradeAction.ADJUST
        or type(evidence.request) is not AlgoRequest
        or moved.stop.trigger_price != command.step.stop
        or (
            moved.stop.trigger_price <= before.stop.trigger_price
            if before.entry_side is Side.BUY
            else moved.stop.trigger_price >= before.stop.trigger_price
        )
        or trade_step(before, evidence)[0] != moved
    ):
        raise ValueError("PAPER_STOP_ADJUSTMENT_ORIGINAL_TRANSITION_REQUIRED")


def _check_stop_adjustment_preparation(value: PaperStopAdjustmentPreparation) -> None:
    if (
        type(value.before) is not TradeRecord
        or type(value.evidence) is not TradeCommandEvidence
        or type(value.moved) is not TradeRecord
        or type(value.management_command) is not ManagementRequest
        or type(value.management_risk_check) is not RiskCheckRecord
    ):
        raise TypeError("PAPER_STOP_ADJUSTMENT_NATIVE_MODELS_REQUIRED")
    if (
        type(value.primary_publication_id) is not str
        or len(value.primary_publication_id) != _PUBLICATION_HEX_LENGTH
        or any(c not in "0123456789abcdef" for c in value.primary_publication_id)
        or type(value.event_ordinal) is not int
        or value.event_ordinal < 0
        or type(value.boot_id) is not str
        or type(value.time_namespace) is not str
    ):
        raise ValueError("PAPER_STOP_ADJUSTMENT_ORIGINAL_PUBLICATION_REQUIRED")
    payload = _stop_adjustment_preparation_payload(value)
    value.management_risk_check.verify()
    _management_header(payload)
    if value.management_risk_check.intent_id != value.management_command.intent.intent_id:
        raise ValueError("PAPER_STOP_ADJUSTMENT_ORIGINAL_RISK_INTENT_REQUIRED")
    cover = _document(value.before_cover_json)
    if canonical_bytes(cover.get("trade")) != payload["before_json"].encode("ascii"):
        raise ValueError("PAPER_STOP_ADJUSTMENT_ORIGINAL_COVER_REQUIRED")
    _check_stop_adjustment_bounds(value)
    _check_stop_adjustment_transition(value)


def stop_adjustment_preparation_bytes(value: PaperStopAdjustmentPreparation) -> bytes:
    """Encode only the strict factual preparation; no legacy/default completion."""
    if type(value) is not PaperStopAdjustmentPreparation:
        raise TypeError("PAPER_STOP_ADJUSTMENT_NATIVE_PREPARATION_REQUIRED")
    _check_stop_adjustment_preparation(value)
    return canonical_bytes(_stop_adjustment_preparation_payload(value))


def stop_adjustment_preparation(raw: bytes | str) -> PaperStopAdjustmentPreparation:
    """Decode this one closed preparation family through the existing model codecs."""
    if type(raw) is bytes:
        text = raw.decode("ascii")
    elif type(raw) is str:
        text = raw
    else:
        raise TypeError("PAPER_STOP_ADJUSTMENT_CANONICAL_JSON_REQUIRED")
    data = _document(text)
    if (
        set(data) != _STOP_ADJUSTMENT_PREPARATION_FIELDS
        or data["format"] != _STOP_ADJUSTMENT_PREPARATION_FORMAT
        or any(
            type(data[name]) is not str for name in ("before_json", "evidence_json", "moved_json")
        )
    ):
        raise ValueError("PAPER_STOP_ADJUSTMENT_CLOSED_FIELDS_REQUIRED")
    command, check = _management_header(data)
    value = PaperStopAdjustmentPreparation(
        primary_publication_id=data["primary_publication_id"],
        event_ordinal=data["event_ordinal"],
        before_cover_json=data["before_cover_json"],
        before=TypeAdapter(TradeRecord).validate_json(data["before_json"], strict=True),
        evidence=TypeAdapter(TradeCommandEvidence).validate_json(
            data["evidence_json"], strict=True
        ),
        moved=TypeAdapter(TradeRecord).validate_json(data["moved_json"], strict=True),
        management_command=command,
        management_risk_check=check,
        management_risk_prior_record_hash=data["management_risk_prior_record_hash"],
        core_record_ref=data["core_record_ref"],
        core_record_revision=data["core_record_revision"],
        core_record_sha256=data["core_record_sha256"],
        prepared_mono_ns=data["prepared_mono_ns"],
        boot_id=data["boot_id"],
        time_namespace=data["time_namespace"],
        replace_max_gap_ms=data["replace_max_gap_ms"],
        window_deadline_mono_ns=data["window_deadline_mono_ns"],
        replacement_deadline_mono_ns=data["replacement_deadline_mono_ns"],
    )
    if stop_adjustment_preparation_bytes(value) != text.encode("ascii"):
        raise ValueError("PAPER_STOP_ADJUSTMENT_CANONICAL_MODEL_REQUIRED")
    return value


def primary_plan_document(text: str) -> dict[str, Any]:
    """Lossless reader view of v1/v2 inside an unchanged original v3 envelope.

    This only checks the original closed wire shape. Original financial models,
    seals, currentness and same-Writer admission remain with their validators.
    Callers keep text as their stored/cache/history coordinate, never this view.
    """
    legacy, _pending_fire = split_plan_origin(text.encode("ascii"))
    plan = _document(legacy.decode("ascii"))
    plan_fields = {
        "format",
        "approval_json",
        "spec_json",
        "facts_json",
        "request_json",
        "record_json",
    }
    if plan.get("format") == "trader.native-plan-origin.v2":
        plan_fields.add("management_entry_json")
        management_entry_json = plan.get("management_entry_json")
        if type(management_entry_json) is not str:
            raise ValueError("PAPER_PROTECTION_ORIGINAL_MANAGEMENT_ENTRY_REQUIRED")
        _document(management_entry_json)
    if set(plan) != plan_fields or plan.get("format") not in {
        "trader.native-plan-origin.v1",
        "trader.native-plan-origin.v2",
    }:
        raise ValueError("PAPER_PROTECTION_ORIGINAL_PLAN_REQUIRED")

    return plan


def protection_journal_data(text: str) -> ProtectionJournalData:
    """Decode equal immutable protection DATA once inside this synchronous job."""
    return once_by_bytes(
        "paper_protection.protection_journal_data",
        text,
        lambda: _protection_journal_data_full(text),
    )


def _protection_journal_data_full(text: str) -> ProtectionJournalData:  # noqa: C901, PLR0912, PLR0915 -- One closed schema joins the original plan, cover and immutable SYSTEM wire.
    data = _document(text)
    fields = {
        "format",
        "phase",
        "primary_publication_id",
        "event_ordinal",
        "plan_json",
        "boot_id",
        "cover_json",
        "request_json",
        "record_json",
        "outcome_json",
    }
    management = data.get("format") == "trader.native-paper-protection-origin.v2"
    base_fields = fields.copy()
    if management:
        fields.update(_MANAGEMENT_FIELDS)
    if (
        set(data) != fields
        or data["format"]
        not in {
            "trader.native-paper-protection-origin.v1",
            "trader.native-paper-protection-origin.v2",
        }
        or data["phase"] not in {"TX1", "TX2", "O2", "PROTECTION_OUTCOME"}
        or type(data["event_ordinal"]) is not int
        or data["event_ordinal"] < 0
        or any(
            type(data[name]) is not str for name in base_fields - {"event_ordinal", "outcome_json"}
        )
        or len(data["primary_publication_id"]) != _PUBLICATION_HEX_LENGTH
        or any(c not in "0123456789abcdef" for c in data["primary_publication_id"])
        or not data["boot_id"]
        or ((data["phase"] == "PROTECTION_OUTCOME") != (data["outcome_json"] is not None))
        or (data["outcome_json"] is not None and type(data["outcome_json"]) is not str)
    ):
        raise ValueError("PAPER_PROTECTION_CLOSED_ORIGIN_FIELDS_REQUIRED")
    command, management_check = _management_header(data) if management else (None, None)
    plan = primary_plan_document(data["plan_json"])
    cover = _document(data["cover_json"])
    management_entry_json = plan.get("management_entry_json")

    def build_plan() -> PrimaryPlanFields:
        approval = TypeAdapter(ApprovedOrderIntent).validate_json(
            plan["approval_json"], strict=True
        )
        spec = TypeAdapter(InstrumentRiskSpec).validate_json(plan["spec_json"], strict=True)
        facts = TypeAdapter(PlanFacts).validate_json(plan["facts_json"], strict=True)
        entry = TypeAdapter(OrderRequest).validate_json(plan["request_json"], strict=True)
        approval.verify()
        return PrimaryPlanFields(approval, spec, facts, entry, management_entry_json)

    decoded_plan = primary_plan_fields(data["plan_json"], build_plan)
    approval, spec, facts, entry = (
        decoded_plan.approval,
        decoded_plan.spec,
        decoded_plan.facts,
        decoded_plan.request,
    )
    primary = DispatchRecord.from_body(_document(plan["record_json"]))
    record = DispatchRecord.from_body(_document(data["record_json"]))
    trade = TypeAdapter(TradeRecord).validate_json(canonical_bytes(cover["trade"]), strict=True)
    binding = cover["binding"]
    if type(binding) is not dict or entry.envelope is None:
        raise ValueError("PAPER_PROTECTION_ORIGINAL_COVER_BINDING_REQUIRED")
    original_trade = TypeAdapter(TradeRecord).validate_json(
        canonical_bytes(binding["trade"]), strict=True
    )
    if (
        primary.key.purpose is not DispatchPurpose.PRIMARY
        or primary.scope.book is not RiskBook.PAPER
        or primary.tx2_boot_id != data["boot_id"]
        or record.scope != primary.scope
        or record.instrument != primary.instrument
        or record.family != primary.family
        or record.key.intent_id
        != (primary.key.intent_id if command is None else command.intent.intent_id)
        or record.origin is not GateOrigin.SYSTEM
        or record.trade_id != trade.trade_id
        or trade.trade_id != "trd_" + primary.key.intent_id.removeprefix("ti_")
        or trade.scope != primary.scope
        or trade.key != primary.instrument
        or trade.family != primary.family
        or (command is None and trade.stop != approval.stop)
        or original_trade.stop != approval.stop
        or trade.entry_client_ids != (primary.client_id,)
        or original_trade.entry_client_ids != trade.entry_client_ids
        or trade.first_fill_mono_ns != original_trade.first_fill_mono_ns
        or (
            command is None
            and (
                trade.protection_deadline_mono_ns != original_trade.protection_deadline_mono_ns
                or cover["deadline_mono_ns"] != original_trade.protection_deadline_mono_ns
            )
        )
        or binding["intent_id"] != primary.key.intent_id
        or canonical_bytes(binding["spec"])
        != canonical_bytes(loads_strict(TypeAdapter(InstrumentRiskSpec).dump_json(spec)))
        or canonical_bytes(binding["capabilities"])
        != canonical_bytes(
            loads_strict(TypeAdapter(type(facts.capabilities)).dump_json(facts.capabilities))
        )
        or trade.reference_price != facts.reference_price
    ):
        raise ValueError("PAPER_PROTECTION_IMMUTABLE_PLAN_TRADE_CHANGED")
    if command is not None and (
        command.intent.trade_ref != trade.trade_id
        or command.intent.instrument_key != trade.key
        or command.intent.venue is not trade.scope.segment
    ):
        raise ValueError("PAPER_MANAGEMENT_ORIGINAL_TRADE_SCOPE_REQUIRED")
    envelope = replace(
        entry.envelope,
        origin=GateOrigin.SYSTEM,
        effect=GateEffect.RISK_REDUCING,
        authority_ref=None,
        authority_kind=None,
        worst_entry_price=None,
        target_leverage=None,
        margin_type=None,
    )
    request: AlgoRequest | OrderRequest | CancelRequest
    if record.key.purpose is DispatchPurpose.PROTECT_STOP:
        request = TypeAdapter(AlgoRequest).validate_json(data["request_json"], strict=True)
        algo = cover.get("algo")
        if (
            type(algo) is not dict
            or canonical_bytes(algo["request"]) != data["request_json"].encode("ascii")
            or request.envelope != envelope
            or record.kind is not JournalOrderKind.ALGO
            or not (request.reduce_only or request.close_position)
            or (
                command is not None
                and (
                    command.step.action is not ManageAction.TIGHTEN_STOP
                    or record.safety_exit
                    or command.step.stop is None
                    or request.trigger_price != command.step.stop
                    or (
                        data["phase"] == "TX1"
                        and (
                            trade.stop.trigger_price != command.step.stop
                            or trade.protection_deadline_mono_ns
                            != data["replacement_deadline_mono_ns"]
                            or cover["deadline_mono_ns"] != data["replacement_deadline_mono_ns"]
                        )
                    )
                )
            )
        ):
            raise ValueError("PAPER_PROTECTION_ORIGINAL_STOP_REQUEST_REQUIRED")
        verb = WriteOperation.ALGO_NEW
    elif command is not None and record.key.purpose is DispatchPurpose.PROTECT_TRAIL:
        request = TypeAdapter(AlgoRequest).validate_json(data["request_json"], strict=True)
        if (
            command.step.action is not ManageAction.ADD_TRAIL
            or record.kind is not JournalOrderKind.ALGO
            or request.algo_type is not AlgoType.TRAILING_STOP_MARKET
            or record.safety_exit
            or not request.reduce_only
            or request.envelope != envelope
            or command.step.quantity is None
            or request.quantity != command.step.quantity
            or command.step.callback_rate is None
            or request.callback_rate != command.step.callback_rate * 100
            or request.activation_price != command.step.activate_price
        ):
            raise ValueError("PAPER_MANAGEMENT_EXACT_ADDITIVE_TRAIL_REQUIRED")
        verb = WriteOperation.ALGO_NEW
    elif command is not None and record.key.purpose in {
        DispatchPurpose.MANAGEMENT_CLOSE,
        DispatchPurpose.MANAGEMENT_REDUCE,
    }:
        request = TypeAdapter(OrderRequest).validate_json(data["request_json"], strict=True)
        expected_action = (
            ManageAction.CLOSE
            if record.key.purpose is DispatchPurpose.MANAGEMENT_CLOSE
            else ManageAction.REDUCE
        )
        if (
            command.step.action is not expected_action
            or record.kind is not JournalOrderKind.ORDER
            or record.safety_exit
            or not request.reduce_only
            or request.order_type is not OrderType.MARKET
            or request.envelope != envelope
            or request.side == entry.side
            or command.step.quantity is None
            or request.quantity != command.step.quantity
            or (
                data["phase"] == "TX1"
                and (
                    request.quantity > trade.open_quantity
                    or (
                        expected_action is ManageAction.CLOSE
                        and request.quantity != trade.open_quantity
                    )
                    or (
                        expected_action is ManageAction.REDUCE
                        and request.quantity >= trade.open_quantity
                    )
                )
            )
        ):
            raise ValueError("PAPER_MANAGEMENT_EXACT_ORDINARY_EXIT_REQUIRED")
        verb = WriteOperation.ORDER_NEW
    elif record.key.purpose in {
        DispatchPurpose.EMERGENCY,
        DispatchPurpose.OUTAGE_CLOSE,
        DispatchPurpose.KILL_FLATTEN,
        DispatchPurpose.LIQ_REDUCE,
        DispatchPurpose.EXCESS_CLOSE,
    }:
        request = TypeAdapter(OrderRequest).validate_json(data["request_json"], strict=True)
        if (
            command is not None
            or record.kind is not JournalOrderKind.ORDER
            or not record.safety_exit
            or not request.reduce_only
            or request.order_type is not OrderType.MARKET
            or request.envelope != envelope
            or request.side == entry.side
        ):
            raise ValueError("PAPER_PROTECTION_TRUE_REDUCING_MARKET_EXIT_REQUIRED")
        verb = WriteOperation.ORDER_NEW
    elif record.key.purpose in {DispatchPurpose.CLEANUP, DispatchPurpose.CANCEL_ENTRY}:
        request = TypeAdapter(CancelRequest).validate_json(data["request_json"], strict=True)
        own = set(trade.entry_client_ids)
        for algo in (cover.get("algo"), *cover.get("retired", ())):
            if algo is not None:
                own.add(algo["request"]["client_id"])
        own.update(client for _store, client in cover.get("extras", ()))
        if (
            record.kind is not None
            or record.reduce_only
            or (command is not None and record.safety_exit)
            or request.client_id not in own
            or request.venue_order_id is not None
            or (
                command is not None
                and record.key.purpose is DispatchPurpose.CANCEL_ENTRY
                and (
                    command.step.action is not ManageAction.CANCEL_ENTRY
                    or request.client_id != trade.entry_client_id
                )
            )
        ):
            raise ValueError("PAPER_PROTECTION_OWN_CANCEL_TARGET_REQUIRED")
        verb = (
            WriteOperation.ALGO_CANCEL
            if request.store is OrderStore.ALGO
            else WriteOperation.ORDER_CANCEL
        )
    else:
        raise ValueError("PAPER_PROTECTION_DISTINCT_SYSTEM_ROLE_REQUIRED")
    if (
        request.scope != record.scope
        or request.key != record.instrument
        or request.dispatch_key != record.key
    ):
        raise ValueError("PAPER_PROTECTION_EXACT_REQUEST_SCOPE_REQUIRED")
    wire = decode(WriteRequest, record.canonical_request)
    rebuilt = build_write_request(
        verb,
        request,
        endpoint_id=wire.endpoint_id,
        request_id=wire.request_id,
        client_id=wire.client_id,
        envelope=None if isinstance(request, CancelRequest) else envelope,
    )
    if (
        encode(rebuilt) != record.canonical_request
        or frame_sha256(wire) != record.request_hash
        or record.request_hash != record.gate_request_sha256
        or (
            isinstance(request, (AlgoRequest, OrderRequest))
            and (
                record.client_id != request.client_id
                or record.side != request.side
                or record.quantity != request.quantity
                or record.reduce_only != request.reduce_only
            )
        )
        or (
            isinstance(request, CancelRequest)
            and any(value is not None for value in (record.client_id, record.side, record.quantity))
        )
    ):
        raise ValueError("PAPER_PROTECTION_ORIGINAL_CANONICAL_FRAME_REQUIRED")
    result = ProtectionJournalData(
        data["phase"],
        data["primary_publication_id"],
        data["event_ordinal"],
        data["plan_json"],
        data["boot_id"],
        data["cover_json"],
        request,
        record,
        data["outcome_json"],
    )
    if command is not None:
        result = replace(
            result,
            management_command=command,
            management_risk_check=management_check,
            management_risk_prior_record_hash=data["management_risk_prior_record_hash"],
            core_record_ref=data["core_record_ref"],
            core_record_revision=data["core_record_revision"],
            core_record_sha256=data["core_record_sha256"],
            replacement_deadline_mono_ns=data["replacement_deadline_mono_ns"],
        )
    return result
