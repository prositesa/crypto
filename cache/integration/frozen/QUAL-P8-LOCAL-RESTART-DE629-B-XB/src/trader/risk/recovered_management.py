"""Position-centred reduction rules and ordinary RiskCheckRecord construction.

These values are collected by the native Risk source and committed by the same
Risk repository as other decisions. They provide no execution or entry authority.
The native writer must still recheck current ownership, Guard and the original
operation horizon immediately before acting.
"""

from dataclasses import asdict, dataclass
from typing import Protocol, runtime_checkable

from trader.risk.memory_store import AdmissionStamp
from trader_domain.account_position_freshness import AccountPositionFreshnessSnapshot
from trader_domain.brain_ids import EvidenceRef
from trader_domain.manage_review import ReviewV2Action
from trader_domain.manage_vocab import ManageAction, ManageFilters, ManageStep
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.recovered_management import (
    RecoveredManagementRequest,
    normalize_recovered_review,
)
from trader_domain.recovered_primary import RecoveredAccountPosition
from trader_domain.risk_codes import RiskCode, catalogue_order
from trader_domain.risk_intent import IntentEffect
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import (
    RecordKind,
    RiskCheckRecord,
    content_hash,
    plain_object,
)
from trader_domain.risk_verdict import RiskVerdict, VerdictDecision


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveredRiskPacket:
    """Actual current position/evidence and distinct clock readings from one collection.

    None evidence means uncertainty, never a successful zero-position read. The
    physical Core UTC/monotonic stamps and original venue receipts stay unchanged;
    separate decision facts are read from the same Core clock and identity after
    collection. Corrected UTC is only the Risk audit moment. The packet carries
    no entry-only limits, market or strategy facts.
    """

    request: RecoveredManagementRequest
    expected: AdmissionStamp
    current: RecoveredAccountPosition | None
    current_evidence_ref: EvidenceRef | None
    core_utc_ns: int
    monotonic_ns: int
    boot_id: str
    time_namespace: str
    audit_utc_ns: int | None
    current_filters: ManageFilters | None = None
    account_freshness: AccountPositionFreshnessSnapshot | None = None
    account_max_age_ns: int | None = None
    decision_mono_ns: int | None = None
    decision_domain: tuple[str, str] | None = None
    oldest_scope_receipt_ns: int | None = None

    def __post_init__(self) -> None:
        if (
            type(self.request) is not RecoveredManagementRequest
            or type(self.expected) is not AdmissionStamp
            or (self.current is not None and type(self.current) is not RecoveredAccountPosition)
            or (
                self.current_filters is not None and type(self.current_filters) is not ManageFilters
            )
            or (
                self.account_freshness is not None
                and type(self.account_freshness) is not AccountPositionFreshnessSnapshot
            )
            or (
                self.account_max_age_ns is not None
                and (type(self.account_max_age_ns) is not int or self.account_max_age_ns <= 0)
            )
            or any(
                type(value) is not int or value < 0
                for value in (self.core_utc_ns, self.monotonic_ns)
            )
            or any(
                value is not None and (type(value) is not int or value < 0)
                for value in (self.decision_mono_ns, self.oldest_scope_receipt_ns)
            )
            or (
                self.decision_domain is not None
                and (
                    type(self.decision_domain) is not tuple
                    or any(type(value) is not str or not value for value in self.decision_domain)
                )
            )
            or (
                self.audit_utc_ns is not None
                and (type(self.audit_utc_ns) is not int or self.audit_utc_ns < 0)
            )
            or type(self.boot_id) is not str
            or type(self.time_namespace) is not str
            or (
                self.current_evidence_ref is not None
                and (type(self.current_evidence_ref) is not str or not self.current_evidence_ref)
            )
        ):
            raise ValueError("exact recovered Risk source facts required")


class RecoveredRiskUnstampedError(ValueError):
    """Unsigned source DATA reached the evaluator without its collector audit stamp."""


def recovered_audit_stamp(packet: RecoveredRiskPacket) -> int:
    """Require the actual collector stamp; never substitute Core UTC or zero."""
    stamp = packet.audit_utc_ns
    if type(stamp) is not int or stamp < 0:
        raise RecoveredRiskUnstampedError("recovered Risk packet lacks its collector audit stamp")
    return stamp


@runtime_checkable
class RecoveredRiskSource(Protocol):
    """An additional reduction read on the existing native collector."""

    async def collect_recovered(
        self, request: RecoveredManagementRequest, expected: AdmissionStamp
    ) -> RecoveredRiskPacket: ...


def _semantics(value: RecoveredAccountPosition) -> tuple[object, ...]:
    """Account-owner semantic fields; mark, receipt and clock movement are excluded."""
    protection = value.protection
    return (
        value.trade_ref,
        value.state_ver,
        value.position.scope,
        value.position.key,
        value.position.family,
        value.position.signed_quantity,
        value.position.entry_price,
        value.retired,
        value.stop_price,
        None if protection is None else protection.semantic_key(),
    )


def _codes(  # noqa: PLR0911 -- Distinct unknown, expired, stale and reduction refusals.
    request: RecoveredManagementRequest, packet: RecoveredRiskPacket
) -> tuple[RiskCode, ...]:
    horizon = request.horizon
    command = request.final_command
    if (
        command is None
        or horizon is None
        or packet.decision_mono_ns is None
        or packet.decision_domain is None
        or packet.decision_domain != (packet.boot_id, packet.time_namespace)
        or packet.decision_mono_ns < packet.monotonic_ns
        or (
            packet.boot_id,
            packet.time_namespace,
        )
        != (horizon.boot_id, horizon.time_namespace)
    ):
        return (RiskCode.STATE_NOT_RESTORED,)
    if (
        horizon.remaining_ns(
            monotonic_ns=packet.decision_mono_ns,
            boot_id=packet.boot_id,
            time_namespace=packet.time_namespace,
        )
        is None
    ):
        return (RiskCode.STALE_INTENT,)
    current = packet.current
    if current is None or packet.current_evidence_ref is None:
        return (RiskCode.UNKNOWN_POSITION_STATE,)
    if (
        packet.oldest_scope_receipt_ns is None
        or packet.account_max_age_ns is None
        or not 0
        <= packet.decision_mono_ns - packet.oldest_scope_receipt_ns
        <= packet.account_max_age_ns
    ):
        return (RiskCode.UNKNOWN_POSITION_STATE,)
    if (
        current.retired
        or _semantics(current) != _semantics(request.position)
        or packet.current_evidence_ref != request.scope.evidence_ref
    ):
        return (RiskCode.STALE_INTENT,)
    if command.action is ManageAction.TIGHTEN_STOP and not _current_algo_receipt(
        packet, current, horizon
    ):
        return (RiskCode.STATE_NOT_RESTORED,)
    return _command_codes(request, current, command, packet.current_filters)


def _current_algo_receipt(
    packet: RecoveredRiskPacket,
    current: RecoveredAccountPosition,
    horizon: ManagementOperationHorizonV1,
) -> bool:
    """A stop uses its actual account observation in the original native domain."""
    observed, max_age = packet.account_freshness, packet.account_max_age_ns
    decision_mono = packet.decision_mono_ns
    if (
        observed is None
        or max_age is None
        or observed.algo_received_ns is None
        or decision_mono is None
    ):
        return False
    return (
        (observed.scope, observed.trade_ref, observed.state_ver)
        == (current.position.scope, current.trade_ref, current.state_ver)
        and (observed.receive_boot_id, observed.time_namespace)
        == (horizon.boot_id, horizon.time_namespace)
        and max_age > 0
        and 0 <= decision_mono - observed.algo_received_ns <= max_age
    )


def _command_codes(
    request: RecoveredManagementRequest,
    current: RecoveredAccountPosition,
    command: ManageStep,
    filters: ManageFilters | None,
) -> tuple[RiskCode, ...]:
    held = current.position.signed_quantity.copy_abs()
    quantity = command.quantity
    if quantity is None or not 0 < quantity <= held:
        return (RiskCode.REDUCE_ONLY_REQUIRED,)
    mark = current.position.mark_price
    if request.action.action is not ReviewV2Action.CLOSE and (filters is None or mark is None):
        return (RiskCode.STATE_NOT_RESTORED,)
    # Verify the already fixed command against current facts. Never substitute
    # this result, resize it or promote a REDUCE into a CLOSE after Risk.
    expected = normalize_recovered_review(current, request.action, filters, mark=mark)
    return () if expected == command else (RiskCode.REDUCE_ONLY_REQUIRED,)


def recovered_answer(
    request: RecoveredManagementRequest,
    packet: RecoveredRiskPacket | None,
    *,
    engine_version: str,
    codes: tuple[RiskCode, ...] | None = None,
) -> GateAnswer:
    """Risk's reduction verdict: no entry size, reservation or executable approval.

    The caller binds the source packet to the request/stamp before reaching here.
    Explicit codes are reserved for engine collection faults and request conflicts.
    """
    if packet is not None:
        recovered_audit_stamp(packet)
    reasons = _codes(request, packet) if codes is None and packet is not None else codes
    if reasons is None:
        raise ValueError("a recovered Risk decision requires current facts or fault codes")
    verdict = RiskVerdict(
        intent_id=request.intent_id,
        book=request.book,
        venue=request.position.position.scope.segment,
        effect=IntentEffect.RISK_REDUCING,
        decision=VerdictDecision.REJECTED if reasons else VerdictDecision.APPROVED,
        reason_codes=catalogue_order(reasons),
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
        utilization=(),
        limit_set_hash=None,
        limit_set_status=None,
        valid_until_utc_ns=None,
        # Risk's canonical encoder deliberately accepts no arbitrary dataclass.
        # Project this source DATA recursively, including the current recovered
        # position and admission stamp, without changing the shared encoder.
        inputs_hash=content_hash({"request": request, "current": _packet_inputs(packet)}),
        derived_hash=None,
        engine_version=engine_version,
        dry_run=False,
        reservation_id=None,
    )
    return GateAnswer(verdict=verdict, approval=None)


def _packet_inputs(packet: RecoveredRiskPacket | None) -> dict[str, object] | None:
    if packet is None:
        return None
    fields = asdict(packet)
    if packet.current_filters is None:
        fields.pop("current_filters")
    if packet.account_freshness is None:
        fields.pop("account_freshness")
    if packet.account_max_age_ns is None:
        fields.pop("account_max_age_ns")
    for name in ("decision_mono_ns", "decision_domain", "oldest_scope_receipt_ns"):
        if fields[name] is None:
            fields.pop(name)
    return fields


def recovered_check_record(
    request: RecoveredManagementRequest,
    verdict: RiskVerdict,
    *,
    prev_hash: str,
    at_utc_ns: int,
) -> RiskCheckRecord:
    """Seal the real position request in the existing audit record schema."""
    if (
        verdict.intent_id != request.intent_id
        or verdict.book is not request.book
        or verdict.venue is not request.position.position.scope.segment
        or verdict.effect is not IntentEffect.RISK_REDUCING
        or verdict.management_action is not None
        or verdict.reservation_id is not None
    ):
        raise ValueError("the reducing verdict is not about this recovered request")
    return RiskCheckRecord(
        record_kind=RecordKind.RISK_CHECK,
        prev_hash=prev_hash,
        at_utc_ns=at_utc_ns,
        book=request.book,
        intent_id=request.intent_id,
        intent=plain_object(request),
        verdict=verdict.to_record(),
    ).sealed()
