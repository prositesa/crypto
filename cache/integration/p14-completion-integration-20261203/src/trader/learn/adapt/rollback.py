"""Core's measured, component-wise rollback materialization; no I/O or writer is created."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.learn.adapt.book import control_of
from trader.learn.adapt.models import AdaptControl
from trader.learn.gate.models import GateInput, GateRun, MonitorInput, ProbationInput
from trader.store.repos.learn_adapt import AdaptConflictError, AdaptStoreError, GateRunRef
from trader_domain.canonical_json import canonical_bytes, content_id
from trader_domain.lab_vocab import LabModel
from trader_domain.learn_adapt import (
    STATE_FACTOR,
    AdaptationSet,
    CellBinding,
    CellChange,
    ChangeRecord,
    ExecChange,
    ParamChange,
    Proposal,
    Proposer,
    RefChange,
    RuleState,
    SymbolChange,
    apply_change,
)
from trader_domain.learn_admission import AdmissionScope
from trader_domain.learn_rollback import (
    ProbationFacts,
    RollbackAction,
    RollbackDecision,
    RollbackTrigger,
    TriggerStatus,
    rollback_triggers,
)
from trader_domain.learn_vocab import ChangeKind, Direction, FreezeMode, LearnLayer, ReasonCode
from trader_domain.risk_records import plain_object

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_adapt import AdaptSnapshot, LearnAdaptRepository
    from trader_domain.learn_adapt import ChangePayload, RuleVersion
    from trader_domain.risk_records import JsonObject


class RollbackHeldError(AdaptStoreError):
    """A measured request remains pending because its exact scoped effect is unavailable."""


@dataclass(frozen=True, slots=True)
class OriginalEffect:
    record: ChangeRecord
    before: AdaptationSet
    after: AdaptationSet
    scope: AdmissionScope
    before_versions: tuple[RuleVersion, ...]
    commit_sequence: int


@dataclass(frozen=True, slots=True)
class ScopedRollback:
    manifest: AdaptationSet
    run: GateRun
    event: JsonObject


_DECISION = TypeAdapter(RollbackDecision)


def _decode[T: LabModel](model: type[T], value: object) -> T:
    # JSON codecs preserve each original nested decimal/enum/dataclass contract.
    return model.model_validate_json(canonical_bytes(value), strict=True)


def original_effect(
    repository: LearnAdaptRepository, writer: WriterConnection, change_ref: str
) -> OriginalEffect:
    event = repository.event_pending(writer, change_ref)
    if event is None:
        raise RollbackHeldError("ADAPT_ROLLBACK_ORIGINAL_EFFECT_UNAVAILABLE")
    commit_sequence = event.get("sequence")
    if type(commit_sequence) is not int or commit_sequence < 1:
        raise AdaptStoreError("ADAPT_ROLLBACK_ORIGINAL_SEQUENCE_UNAVAILABLE")
    record = _decode(ChangeRecord, event.get("change"))
    proposal = _decode(Proposal, event.get("proposal"))
    scope = _decode(AdmissionScope, event.get("scope"))
    reference = event.get("gate")
    if type(reference) is not dict:
        raise RollbackHeldError("ADAPT_ROLLBACK_ORIGINAL_GATE_UNAVAILABLE")
    run_id, revision, state_hash = (
        reference.get("run_id"),
        reference.get("revision"),
        reference.get("state_hash"),
    )
    if type(run_id) is not str or type(revision) is not int or type(state_hash) is not str:
        raise AdaptStoreError("ADAPT_ROLLBACK_ORIGINAL_GATE_INVALID")
    run = GateRun.from_bytes(
        repository.original_gate_pending(writer, GateRunRef(run_id, revision, state_hash))
    )
    run.policies.require_bound()
    before_id, after_id = event.get("before_set_id"), event.get("after_set_id")
    if type(before_id) is not str or type(after_id) is not str:
        raise RollbackHeldError("ADAPT_ROLLBACK_ORIGINAL_SETS_UNAVAILABLE")
    before = repository.set_pending(writer, before_id)
    after = repository.set_pending(writer, after_id)
    if before is None or after is None or not before[1] or not after[1]:
        raise RollbackHeldError("ADAPT_ROLLBACK_ORIGINAL_VERSIONS_UNAVAILABLE")
    reproduced = apply_change(before[0], proposal, specs=run.policies.specs, versions=before[1])
    if (
        change_ref != record.change_id
        or event.get("kind") != record.kind.value
        or record != reproduced.record
        or after[0] != reproduced.manifest
        or record.before_hash != before[0].digest()
        or record.after_hash != after[0].digest()
        or run.proposal_id != record.proposal_id
        or run.before_hash != before[0].digest()
        or run.policies.content_hash != record.policy_hash
        or run.entry.candidate.scope != scope
        or run.entry.candidate.changes != (record.scope,)
        or (reproduced.new_rule_version is not None and reproduced.new_rule_version not in after[1])
        or (
            isinstance(record.scope, ParamChange)
            and record.scope.new_rule_version_id != run.variant_ref
        )
    ):
        raise AdaptConflictError("ADAPT_ROLLBACK_ORIGINAL_EFFECT_DISAGREES")
    return OriginalEffect(record, before[0], after[0], scope, before[1], commit_sequence)


def _replace_binding[T, K: (str, tuple[str, str, str], tuple[str, int])](
    values: tuple[T, ...], before: tuple[T, ...], after: tuple[T, ...], key: Callable[[T], K]
) -> tuple[T, ...]:
    """Restore only bindings whose original effect changed them; compare current after first."""
    result = list(values)
    old_map = {key(item): item for item in before}
    new_map = {key(item): item for item in after}
    for identity in old_map.keys() | new_map.keys():
        old, new = old_map.get(identity), new_map.get(identity)
        if old == new:
            continue
        current = next((item for item in result if key(item) == identity), None)
        if current != new:
            raise RollbackHeldError("ADAPT_ROLLBACK_CURRENT_COMPONENT_CHANGED")
        result = [item for item in result if key(item) != identity]
        if old is not None:
            result.append(old)
    return tuple(sorted(result, key=key))


def _inverse(
    current: AdaptationSet, original: OriginalEffect
) -> tuple[dict[str, object], ChangePayload]:
    before, after, payload = original.before, original.after, original.record.scope
    if current.release_id != before.release_id:
        raise RollbackHeldError("ADAPT_ROLLBACK_RELEASE_CHANGED")
    updates: dict[str, object]
    if isinstance(payload, ParamChange) or (
        isinstance(payload, RefChange) and payload.slot == "CHAMPION"
    ):
        # Exact original version/parent and all companion changes are proven by replay above.
        # Any later change of this component holds; other lineages/dimensions survive.
        updates = {
            "champions": _replace_binding(
                current.champions, before.champions, after.champions, lambda item: item.lineage_id
            ),
            "challengers": _replace_binding(
                current.challengers,
                before.challengers,
                after.challengers,
                lambda item: item.lineage_id,
            ),
            "cells": _replace_binding(
                current.cells, before.cells, after.cells, lambda item: item.cell.ordering_key()
            ),
        }
        if isinstance(payload, ParamChange):
            # This is the registered parent identity, not a fabricated fresh parameter version.
            parent = next(
                x for x in original.before_versions if x.rule_version_id == payload.rule_version_id
            )
            inverse: ChangePayload = ParamChange(
                rule_version_id=payload.new_rule_version_id,
                new_rule_version_id=payload.rule_version_id,
                new_version_label=parent.version_label,
                name=payload.name,
                old=payload.new,
                new=payload.old,
                predicted_frequency_before=payload.predicted_frequency_after,
                predicted_frequency_after=payload.predicted_frequency_before,
            )
        else:
            inverse = RefChange(
                slot=payload.slot, lineage_id=payload.lineage_id, old=payload.new, new=payload.old
            )
    elif isinstance(payload, CellChange):
        found = next((x for x in current.cells if x.cell == payload.cell), None)
        old = next((x for x in before.cells if x.cell == payload.cell), None)
        expected = next((x for x in after.cells if x.cell == payload.cell), None)
        if found is None or old is None or expected is None:
            raise RollbackHeldError("ADAPT_ROLLBACK_ORIGINAL_CELL_UNAVAILABLE")
        field = "m_state" if payload.field == "STATE" else "m_regime"
        if getattr(found, field) != getattr(expected, field) or (
            payload.field == "STATE" and found.state != expected.state
        ):
            raise RollbackHeldError("ADAPT_ROLLBACK_CURRENT_COMPONENT_CHANGED")
        restored = CellBinding(
            cell=found.cell,
            state=old.state if payload.field == "STATE" else found.state,
            m_state=old.m_state if payload.field == "STATE" else found.m_state,
            m_regime=old.m_regime if payload.field == "REGIME" else found.m_regime,
        )
        updates = {"cells": tuple(restored if x == found else x for x in current.cells)}
        inverse = CellChange(
            cell=payload.cell,
            field=payload.field,
            old=payload.new,
            new=payload.old,
            old_state=payload.new_state,
            new_state=payload.old_state,
        )
    elif isinstance(payload, ExecChange):
        updates = {
            "m_exec": _replace_binding(
                current.m_exec,
                before.m_exec,
                after.m_exec,
                lambda item: (item.family.value, item.tercile),
            )
        }
        inverse = ExecChange(
            family=payload.family, tercile=payload.tercile, old=payload.new, new=payload.old
        )
    elif isinstance(payload, SymbolChange):
        # Automatic symbol unthrottling is not a rollback grant (PLAN L7 expiry is separate).
        raise RollbackHeldError("ADAPT_ROLLBACK_SYMBOL_UNTHROTTLE_REQUIRES_ORIGINAL_EXPIRY")
    else:
        field = {
            "WEIGHTS": "brain_weights_ref",
            "CALIBRATION": "brain_calibration_ref",
            "ROUTING": "routing_ref",
            "COST": "cost_model_version",
        }[payload.slot]
        if getattr(current, field) != getattr(after, field):
            raise RollbackHeldError("ADAPT_ROLLBACK_CURRENT_COMPONENT_CHANGED")
        updates = {field: getattr(before, field)}
        inverse = RefChange(slot=payload.slot, lineage_id=None, old=payload.new, new=payload.old)
    return updates, inverse


def _down(
    current: AdaptationSet, scope: AdmissionScope, action: RollbackAction
) -> tuple[dict[str, object], tuple[CellChange, ...]]:
    matches = tuple(
        x
        for x in current.cells
        if x.cell.lineage_id == scope.lineage_id
        and (scope.family is None or x.cell.family is scope.family)
        and (scope.regime_bucket is None or x.cell.regime_bucket == scope.regime_bucket)
    )
    if not matches:
        raise RollbackHeldError("ADAPT_ROLLBACK_COMPONENT_CELLS_UNAVAILABLE")
    cells = list(current.cells)
    changes = []
    for cell in matches:
        state = RuleState.OFF if action is RollbackAction.OFF else RuleState.THROTTLED
        if cell.m_state <= STATE_FACTOR[state]:
            continue  # The original current scope is already at least this restrictive.
        changed = CellBinding(
            cell=cell.cell, state=state, m_state=STATE_FACTOR[state], m_regime=cell.m_regime
        )
        cells[cells.index(cell)] = changed
        changes.append(
            CellChange(
                cell=cell.cell,
                field="STATE",
                old=cell.m_state,
                new=changed.m_state,
                old_state=cell.state,
                new_state=state,
            )
        )
    if not changes:
        raise RollbackHeldError("ADAPT_ROLLBACK_RESTRICTED_WITHOUT_THIS_EFFECT_RECEIPT")
    return {"cells": tuple(cells)}, tuple(changes)


def _reason(decision: RollbackDecision) -> ReasonCode:
    fired = {row.trigger for row in decision.rows if row.status is TriggerStatus.FIRED}
    for trigger, reason in (
        (RollbackTrigger.RB7, ReasonCode.ROLLBACK_TRIP),
        (RollbackTrigger.RB6, ReasonCode.ROLLBACK_INCIDENT),
        (RollbackTrigger.RB9, ReasonCode.ROLLBACK_RUNAWAY),
        (RollbackTrigger.RB1, ReasonCode.ROLLBACK_PAIRED),
        (RollbackTrigger.RB4, ReasonCode.ROLLBACK_INCIDENT),
        (RollbackTrigger.RB5, ReasonCode.ROLLBACK_INCIDENT),
        (RollbackTrigger.RB8, ReasonCode.CALIBRATION_MAP),
        (RollbackTrigger.RB3, ReasonCode.DECAY_OFF),
    ):
        if trigger in fired:
            return reason
    return ReasonCode.ROLLBACK_CUSUM


def _eligible_target(
    original: OriginalEffect,
    current: AdaptationSet,
    decision: RollbackDecision,
    source: GateInput,
    target: str,
    facts: ProbationFacts,
    anchor: OriginalEffect,
) -> None:
    if (
        target not in current.change_ids
        or target not in source.original_refs
        or original.record.effect_ns > source.recorded_ns
    ):
        raise RollbackHeldError("ADAPT_ROLLBACK_TARGET_NOT_ORIGINAL_CURRENT_HISTORY")
    if target in facts.scope_probation_loosens and not original.scope.overlaps(anchor.scope):
        raise RollbackHeldError("ADAPT_ROLLBACK_TARGET_OUTSIDE_ORIGINAL_SCOPE")
    if target != decision.change_ref:
        probation = (
            original.record.effect_ns <= source.recorded_ns < original.record.probation_until_ns
        )
        if not probation:
            raise RollbackHeldError("ADAPT_ROLLBACK_TARGET_NOT_IN_PROBATION")
        # The original execution list has its own RB5 semantics. RB6/RB7 lists contain
        # only genuine still-probating increases; a cost raise is never an RB5 target.
        execution = target in facts.execution_changes_in_probation
        if execution and original.record.layer is not LearnLayer.COST_MODEL:
            raise RollbackHeldError("ADAPT_ROLLBACK_EXECUTION_TARGET_COMPONENT_UNAVAILABLE")
        if (
            not execution and original.record.direction not in (Direction.LOOSEN, Direction.MIXED)
        ) or (
            execution
            and original.record.layer is LearnLayer.COST_MODEL
            and original.record.direction is Direction.TIGHTEN
        ):
            raise RollbackHeldError("ADAPT_ROLLBACK_TARGET_NOT_ORIGINAL_PROBATION_LOOSEN")


def materialize(  # noqa: C901, PLR0912, PLR0915 -- One source-bound scoped transition.
    repository: LearnAdaptRepository,
    writer: WriterConnection,
    snapshot: AdaptSnapshot,
    run: GateRun,
    *,
    gate: GateRunRef,
    event_id: str,
    deadline_ns: int,
) -> ScopedRollback:
    repository._deadline(deadline_ns)  # noqa: SLF001 -- Preserve the original deadline within this same writer callback.
    control = control_of(snapshot)
    if control.effective_freeze in (None, FreezeMode.FULL, FreezeMode.REVERT_TO_BASELINE):
        raise RollbackHeldError("ADAPT_ROLLBACK_FROZEN")
    current = snapshot.manifest
    if current is None or not snapshot.rule_versions:
        raise RollbackHeldError("ADAPT_ROLLBACK_ORIGINAL_VERSIONS_UNAVAILABLE")
    run.policies.require_bound()
    if run.run_id != gate.run_id or run.status != "ROLLBACK_REQUIRED" or not run.pending_actions:
        raise RollbackHeldError("ADAPT_ROLLBACK_NO_PENDING_ACTION")
    pending = run.pending_actions[0]
    source = GateInput.from_bytes(repository.rollback_input_pending(writer, pending.input_id))
    payload = source.payload
    if (
        source.run_id != run.run_id
        or source.input_id not in run.input_ids
        or (source.source_event_id, source.source_sha256, source.recorded_ns)
        != (pending.source_event_id, pending.source_sha256, pending.recorded_ns)
        or not isinstance(payload, MonitorInput | ProbationInput)
        or (payload.proposal_id, payload.variant_ref) != (run.proposal_id, run.variant_ref)
        or payload.facts.change_ref not in source.original_refs
        or rollback_triggers(payload.facts, policy=run.policies.rollback) != pending.decision
    ):
        raise AdaptConflictError("ADAPT_ROLLBACK_PENDING_SOURCE_CHANGED")
    anchor = original_effect(repository, writer, payload.facts.change_ref)
    if (
        anchor.record.proposal_id != run.proposal_id
        or anchor.record.scope not in run.entry.candidate.changes
        or anchor.record.layer is not payload.facts.layer
        or anchor.record.direction is not payload.facts.direction
        or anchor.record.policy_hash != run.policies.content_hash
        or anchor.record.effect_ns > source.recorded_ns
    ):
        raise AdaptConflictError("ADAPT_ROLLBACK_MONITOR_NOT_ORIGINAL_COMPONENT")
    now_ns = repository.clock.now_utc_ns()
    pinned = any(pin.until_ns > now_ns and pin.scope.overlaps(anchor.scope) for pin in control.pins)
    decision = rollback_triggers(
        replace(payload.facts, human_pin=pinned), policy=run.policies.rollback
    )
    targets = dict.fromkeys(
        (*decision.rollback_refs, *decision.revert_refs), RollbackAction.ROLLBACK
    )
    if decision.component_action in (RollbackAction.OFF, RollbackAction.THROTTLE):
        targets[decision.change_ref] = decision.component_action
    prior_targets: set[str] = set()
    for previous in repository.rollback_acks_pending(writer, pending.digest()):
        ack = previous.get("rollback_ack")
        if type(ack) is not dict or ack.get("run_id") != run.run_id:
            raise AdaptConflictError("ADAPT_ROLLBACK_ACK_CHANGED")
        applied = ack.get("applied_targets")
        if type(applied) is not list or any(type(x) is not str for x in applied):
            raise AdaptStoreError("ADAPT_ROLLBACK_ACK_INVALID")
        prior_targets.update(x for x in applied if isinstance(x, str))
    applied_targets = []
    held = []
    effect_rows: list[tuple[OriginalEffect, ChangePayload]] = []
    values = {name: getattr(current, name) for name in type(current).model_fields}
    working = current
    resolved: list[tuple[int, str, RollbackAction, OriginalEffect]] = []
    for target, action in targets.items():
        repository._deadline(deadline_ns)  # noqa: SLF001 -- Same immutable deadline, no I/O is added.
        if target in prior_targets:
            continue
        try:
            original = original_effect(repository, writer, target)
            _eligible_target(original, current, decision, source, target, payload.facts, anchor)
            resolved.append((original.commit_sequence, target, action, original))
        except RollbackHeldError as error:
            held.append(f"{target}:{error}")
    # Reverse the original committed steps, including equal/backstepped raw UTC stamps.
    for _, target, action, original in sorted(resolved, key=lambda item: item[0], reverse=True):
        repository._deadline(deadline_ns)  # noqa: SLF001 -- Same original horizon for each scoped effect.
        try:
            if action in (RollbackAction.OFF, RollbackAction.THROTTLE):
                updates, cells = _down(working, original.scope, action)
                payloads: tuple[ChangePayload, ...] = cells
            else:
                updates, inverse = _inverse(working, original)
                payloads = (inverse,)
            values.update(updates)
            working = AdaptationSet.model_validate(values)
            effect_rows.extend((original, item) for item in payloads)
            applied_targets.append(target)
        except RollbackHeldError as error:
            held.append(f"{target}:{error}")
    if decision.raise_cost_model:
        held.append("ADAPT_ROLLBACK_COST_MODEL_SUPPLIER_UNAVAILABLE")
    if decision.pause_clock:
        held.append("ADAPT_ROLLBACK_PROBATION_PAUSE_SUPPLIER_UNAVAILABLE")
    original_targets = {*pending.decision.rollback_refs, *pending.decision.revert_refs}
    if pending.decision.component_action in (RollbackAction.OFF, RollbackAction.THROTTLE):
        original_targets.add(pending.decision.change_ref)
    if pinned and original_targets - targets.keys() - prior_targets:
        held.append("ADAPT_ROLLBACK_HUMAN_PIN_SUSPENDS_SOFT_ACTION")
    if not applied_targets:
        raise RollbackHeldError(held[0] if held else "ADAPT_ROLLBACK_EFFECT_ALREADY_ACKNOWLEDGED")
    identity = {"before": current.digest(), "event_id": event_id, "action": pending.digest()}
    change_ids = tuple(
        content_id("chg_", {**identity, "index": index}) for index in range(len(effect_rows))
    )
    values.update(
        adapt_set_id=content_id("ads_", identity),
        parent_ads_id=current.adapt_set_id,
        created_utc_ns=now_ns,
        change_ids=(*current.change_ids, *change_ids),
    )
    manifest = AdaptationSet.model_validate(values)
    records = tuple(
        ChangeRecord(
            change_id=change_id,
            release_id=current.release_id,
            proposal_id=original.record.proposal_id,
            kind=ChangeKind.OFF
            if isinstance(inverse, CellChange) and inverse.new_state is RuleState.OFF
            else ChangeKind.THROTTLE
            if isinstance(inverse, CellChange) and inverse.new_state is RuleState.THROTTLED
            else ChangeKind.ROLLBACK,
            layer=LearnLayer.RULE_STATE
            if isinstance(inverse, CellChange)
            else original.record.layer,
            scope=inverse,
            direction=Direction.TIGHTEN,
            before_hash=current.digest(),
            after_hash=manifest.digest(),
            reason_code=_reason(decision),
            evidence=original.record.evidence,
            proposer=Proposer(
                kind="CODE",
                provider=None,
                model=None,
                cli_version=None,
                episode_ref=None,
                actor_ref="CoreRollback",
            ),
            approver_ref="CoreRollback",
            effect_ns=now_ns,
            cooldown_until_ns=now_ns,
            probation_until_ns=now_ns,
            armed_trigger_refs=(),
            freeze=control.effective_freeze,
            policy_hash=run.policies.content_hash,
            gate_verdict_ref=f"gate:{gate.run_id}:{gate.revision}",
            human_confirmation_ref=None,
        )
        for change_id, (original, inverse) in zip(change_ids, effect_rows, strict=True)
    )
    remaining = run.pending_actions if held else run.pending_actions[1:]
    cause = f"rollback-pending:{run.run_id}"
    holds = set(control.safe_holds)
    if held or remaining:
        holds.add(cause)
    elif not remaining:
        holds.discard(cause)
    committed_control = AdaptControl(
        freeze=control.freeze,
        baseline_set_id=control.baseline_set_id,
        safe_holds=tuple(sorted(holds)),
        pins=control.pins,
    )
    updated = run.model_copy(
        update={
            "pending_actions": remaining,
            "rollback": remaining[0].decision if remaining else None,
            "status": "ROLLBACK_REQUIRED" if remaining else "REFUSED",
        }
    )
    event = plain_object(
        {
            "event_id": event_id,
            "sequence": snapshot.event_sequence + 1,
            "kind": "ROLLBACK",
            "control": committed_control.model_dump(mode="json"),
            "before_set_id": current.adapt_set_id,
            "after_set_id": manifest.adapt_set_id,
            "after_config_version": snapshot.config_version + 1,
            "changes": [record.model_dump(mode="json") for record in records],
            "rollback_ack": {
                "run_id": run.run_id,
                "run_revision": gate.revision,
                "ack_revision": gate.revision + 1,
                "action_digest": pending.digest(),
                "input_id": pending.input_id,
                "source_event_id": pending.source_event_id,
                "source_sha256": pending.source_sha256,
                "decision": pending.model_dump(mode="json")["decision"],
                "effective_decision": _DECISION.dump_python(decision, mode="json"),
                "applied_targets": applied_targets,
                "held": held,
                "complete": not held,
            },
        }
    )
    return ScopedRollback(manifest, updated, event)
