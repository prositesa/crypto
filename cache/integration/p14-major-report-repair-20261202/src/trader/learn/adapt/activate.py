"""The Core activation path: original gate, apply_change, FULL publication, cache swap."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from typing import TYPE_CHECKING

from trader.config.errors import ConfigError
from trader.config.keys import ADAPT_ACTIVE_SET_KEY, default_registry
from trader.config.rows import ActorRef, ConfigRow
from trader.config.settings import _check_row
from trader.config.vocab import ActorKind, KeyClass
from trader.learn.adapt.book import AdaptBook, AdaptView
from trader.learn.adapt.models import AdaptControl, HumanAdaptCommand, HumanPin
from trader.learn.adapt.rollback import materialize
from trader.learn.gate.models import GateRun
from trader.store.repos.learn_adapt import (
    AdaptConflictError,
    AdaptSnapshot,
    AdaptStoreError,
    GateRunRef,
    ScopedRollbackPublication,
)
from trader_domain.canonical_json import canonical_bytes, content_id
from trader_domain.learn_adapt import (
    AdaptationSet,
    ChangeRecord,
    EvidenceSnapshot,
    ParamChange,
    Proposal,
    RuleVersion,
    apply_change,
    classify_change,
)
from trader_domain.learn_admission import AdmissionFacts, AdmissionScope, evaluate_admission
from trader_domain.learn_gate import DAY_NS
from trader_domain.learn_stage import Stage
from trader_domain.learn_vocab import Direction, FreezeMode
from trader_domain.risk_records import canonical_json, plain_object

if TYPE_CHECKING:
    from trader.store.audit_db import AuditHead
    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_adapt import LearnAdaptRepository

type AdmissionSource = Callable[[WriterConnection, GateRun], AdmissionFacts | None]
type NativeHumanIngress = Callable[[WriterConnection, bytes], AuditHead]


def gate_reference(gate: GateRunRef) -> str:
    return f"gate:{gate.run_id}:{gate.revision}"


def evidence_from_gate(run: GateRun, release_id: str) -> EvidenceSnapshot:
    """Numbers come from the committed original study; missing study means no measured stats."""
    study = run.study
    identity = {"run": run.run_id, "snapshot": run.digest(), "release": release_id}
    return EvidenceSnapshot(
        snapshot_id=content_id("evs_", identity),
        release_id=release_id,
        n=0 if study is None else study.n,
        n_eff=None if study is None else study.n_eff,
        statistic=None if study is None else study.log_e,
        threshold=None if study is None else study.log_threshold,
        e_value=None if study is None else study.e_value,
        alpha_j=None if study is None else study.alpha_j,
        j=None if study is None else study.j,
        cs_lower=None if study is None else study.cs_lower,
        cs_upper=None if study is None else study.cs_upper,
        concentration_report_ref=None if study is None else run.run_id,
        excluded_counts=() if study is None else study.excluded_counts,
        window_start_ns=run.admission_facts.now_ns
        if study is None and run.admission_facts
        else (run.prereg.registered_ns if study is None else study.window_start_ns),
        window_end_ns=run.admission_facts.now_ns
        if study is None and run.admission_facts
        else (run.prereg.registered_ns if study is None else study.window_end_ns),
    )


class AdaptActivator:
    """One Core component owns config publication. No AI tool exposes this object.

    admission_source reads actual current P6 facts on the original writer. It is
    required for increases and is never replaced with a bool or the old snapshot.
    native_human is the original authenticated ingress operation; None holds all
    HUMAN-only effects until that service binding is available.
    """

    def __init__(
        self,
        repository: LearnAdaptRepository,
        book: AdaptBook,
        *,
        admission_source: AdmissionSource | None = None,
        native_human: NativeHumanIngress | None = None,
    ) -> None:
        if book.repository is not repository:
            raise AdaptStoreError("ADAPT_BOOK_STORE_OWNER_DIFFERS")
        self.repository, self.book = repository, book
        self.admission_source, self.native_human = admission_source, native_human
        self.registry = default_registry()

    def _row(
        self,
        manifest: AdaptationSet,
        version: int,
        *,
        actor: ActorKind,
        rationale: str,
        evidence_refs: tuple[str, ...],
    ) -> bytes:
        """Only this activation module constructs the class-S SYSTEM original row."""
        key = self.registry.resolve(ADAPT_ACTIVE_SET_KEY.name)
        value = canonical_json(manifest.adapt_set_id)
        self.registry.parse_value(key, value)
        row = ConfigRow(
            key=key.name,
            key_class=KeyClass.S,
            type_name=key.type_name,
            value_json=value,
            version=version,
            ts_utc_ns=self.repository.clock.now_utc_ns(),
            actor=ActorRef(kind=actor),
            rationale=rationale,
            evidence_refs=evidence_refs,
        )
        issues = _check_row(key, self.registry.rule_for(key.name), row)
        if issues:
            raise ConfigError(issues)
        return canonical_bytes(plain_object(row.model_dump(mode="json")))

    async def _complete(self, write: Coroutine[object, object, AdaptSnapshot]) -> AdaptView:
        """Cancellation retains the actual commit, updates readers and closes the child task."""
        task = asyncio.create_task(write, name="adapt-full-publication")
        try:
            committed = await asyncio.shield(task)
        except asyncio.CancelledError:
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    continue
                except BaseException:
                    self.book.hold("ADAPT_PUBLICATION_FAILED")
                    raise
            # A Store error remains the primary visible result, including on cancellation.
            try:
                committed = task.result()
            except BaseException:
                self.book.hold("ADAPT_PUBLICATION_FAILED")
                raise
            self.book.install(committed)
            raise
        except BaseException:
            self.book.hold("ADAPT_PUBLICATION_FAILED")
            raise
        return self.book.install(committed)

    async def initialize(
        self,
        manifest: AdaptationSet,
        *,
        operation_id: str,
        deadline_ns: int,
        rule_versions: tuple[RuleVersion, ...] | None = None,
    ) -> AdaptView:
        """Publish the explicit original producer's definitions under HOLD and probation."""
        expected = await self.repository.capture(deadline_ns=deadline_ns)
        if expected.manifest is not None:
            if expected.manifest != manifest:
                raise AdaptConflictError("ADAPT_ALREADY_INITIALIZED")
            if rule_versions is None:
                self.book.hold("ADAPT_ORIGINAL_RULE_VERSIONS_UNAVAILABLE")
                raise AdaptStoreError("ADAPT_ORIGINAL_RULE_VERSIONS_UNAVAILABLE")
            if tuple(sorted(rule_versions, key=lambda rule: rule.rule_version_id)) != (
                expected.rule_versions
            ):
                raise AdaptConflictError("ADAPT_ALREADY_INITIALIZED_WITH_OTHER_RULE_VERSIONS")
            return self.book.install(expected)
        control = AdaptControl(freeze=FreezeMode.HOLD, baseline_set_id=manifest.adapt_set_id)
        event_id = content_id("chg_", {"operation": operation_id, "genesis": manifest.digest()})
        event = plain_object(
            {
                "event_id": event_id,
                "sequence": expected.event_sequence + 1,
                "kind": "GENESIS",
                "operation_id": operation_id,
                "control": control.model_dump(mode="json"),
                "manifest_hash": manifest.digest(),
                "after_config_version": expected.config_version + 1,
            }
        )
        row = self._row(
            manifest,
            expected.config_version + 1,
            actor=ActorKind.SYSTEM,
            rationale="Initialize the immutable code-default adaptation set under HOLD",
            evidence_refs=(event_id,),
        )
        return await self._complete(
            self.repository.publish(
                expected=expected,
                manifest=manifest,
                original_row=row,
                event=event,
                candidate=None,
                gate=None,
                final_check=None,
                deadline_ns=deadline_ns,
                rule_versions=rule_versions,
            )
        )

    def _bind_gate(self, run: GateRun, proposal: Proposal, current: AdaptView) -> None:
        run.policies.require_bound()
        manifest = current.stored.manifest
        if manifest is None:
            raise AdaptStoreError("ADAPT_CURRENT_MANIFEST_UNAVAILABLE")
        if (
            run.proposal_id != proposal.proposal_id
            or run.before_hash != manifest.digest()
            or proposal.before_hash != manifest.digest()
            or proposal.policy_hash != run.policies.content_hash
            or run.entry.proposer != proposal.proposer
            or run.entry.candidate.changes != (proposal.payload,)
        ):
            raise AdaptConflictError("ADAPT_PROPOSAL_NOT_THE_ORIGINAL_GATE_CANDIDATE")
        if isinstance(proposal.payload, ParamChange) and (
            proposal.payload.new_rule_version_id != run.variant_ref
        ):
            raise AdaptConflictError("ADAPT_GATE_VARIANT_CHANGED")
        if run.status != "READY" or run.admission is None or not run.admission.admitted:
            raise AdaptStoreError("ADAPT_GATE_NOT_READY")
        direction = classify_change(proposal.payload, run.policies.specs)
        if direction is not Direction.TIGHTEN and run.stage.stage not in (
            Stage.S3_PROBATION,
            Stage.S4_ACTIVE,
        ):
            raise AdaptStoreError("ADAPT_FORWARD_LADDER_INCOMPLETE")
        if proposal.freeze is not current.control.effective_freeze:
            raise AdaptConflictError("ADAPT_FREEZE_OBSERVATION_CHANGED")
        if any(
            pin.until_ns > self.repository.clock.now_utc_ns()
            and pin.scope.overlaps(run.entry.candidate.scope)
            for pin in current.control.pins
        ):
            raise AdaptStoreError("ADAPT_HUMAN_PIN_HOLDS")
        if proposal.evidence != evidence_from_gate(run, manifest.release_id):
            raise AdaptConflictError("ADAPT_EVIDENCE_IS_NOT_THE_ORIGINAL_GATE_RESULT")

    async def activate(
        self,
        proposal: Proposal,
        *,
        gate: GateRunRef,
        deadline_ns: int,
    ) -> AdaptView:
        current = await self.book.recover(deadline_ns=deadline_ns)
        manifest = current.stored.manifest
        if manifest is None:
            raise AdaptStoreError("ADAPT_CURRENT_MANIFEST_UNAVAILABLE")
        if not current.stored.rule_versions:
            self.book.hold("ADAPT_ORIGINAL_RULE_VERSIONS_UNAVAILABLE")
            raise AdaptStoreError("ADAPT_ORIGINAL_RULE_VERSIONS_UNAVAILABLE")
        run = GateRun.from_bytes(await self.repository.gate_state(gate, deadline_ns=deadline_ns))
        self._bind_gate(run, proposal, current)
        if proposal.gate_verdict_ref != gate_reference(gate):
            raise AdaptConflictError("ADAPT_GATE_REFERENCE_CHANGED")
        candidate = apply_change(
            manifest,
            proposal,
            specs=run.policies.specs,
            versions=current.stored.rule_versions,
        )

        def recheck(writer: WriterConnection, snapshot: AdaptSnapshot) -> None:
            latest = GateRun.from_bytes(self.repository.gate_pending(writer, gate))
            self._bind_gate(latest, proposal, AdaptView(snapshot, current.control))
            increasing = candidate.record.direction in (Direction.LOOSEN, Direction.MIXED)
            facts = None if self.admission_source is None else self.admission_source(writer, latest)
            if facts is None:
                if increasing:
                    raise AdaptStoreError("ADAPT_CURRENT_NATIVE_ADMISSION_FACTS_UNAVAILABLE")
                facts = latest.admission_facts
            if facts is None:
                raise AdaptStoreError("ADAPT_NATIVE_ADMISSION_FACTS_UNAVAILABLE")
            verdict = evaluate_admission(
                latest.entry.candidate,
                facts,
                policy=latest.policies.admission,
                gate=latest.policies.gate,
                specs=latest.policies.specs,
                study=latest.study,
                budget=latest.budget_before.budget(),
            )
            if not verdict.admitted:
                raise AdaptStoreError("ADAPT_CURRENT_ADMISSION_REFUSED")

        event = plain_object(
            {
                "event_id": candidate.record.change_id,
                "sequence": current.stored.event_sequence + 1,
                "kind": candidate.record.kind.value,
                "control": current.control.model_dump(mode="json"),
                "gate": {
                    "run_id": gate.run_id,
                    "revision": gate.revision,
                    "state_hash": gate.state_hash,
                },
                "proposal": proposal.model_dump(mode="json"),
                "change": candidate.record.model_dump(mode="json"),
                "scope": run.entry.candidate.scope.model_dump(mode="json"),
                "before_set_id": manifest.adapt_set_id,
                "after_set_id": candidate.manifest.adapt_set_id,
                "after_config_version": current.stored.config_version + 1,
            }
        )
        row = self._row(
            candidate.manifest,
            current.stored.config_version + 1,
            actor=ActorKind.SYSTEM,
            rationale=candidate.record.reason_code.value,
            evidence_refs=(
                proposal.proposal_id,
                proposal.evidence.snapshot_id,
                candidate.record.change_id,
            ),
        )
        return await self._complete(
            self.repository.publish(
                expected=current.stored,
                manifest=candidate.manifest,
                original_row=row,
                event=event,
                candidate=candidate,
                gate=gate,
                final_check=recheck,
                deadline_ns=deadline_ns,
            )
        )

    async def safe_hold(self, cause: str, *, operation_id: str, deadline_ns: int) -> AdaptView:
        self.book.hold(cause)
        current = await self.book.recover(deadline_ns=deadline_ns)
        control = current.control
        if cause in control.safe_holds:
            return current
        held = AdaptControl(
            freeze=control.freeze,
            baseline_set_id=control.baseline_set_id,
            safe_holds=tuple(sorted({*control.safe_holds, cause})),
            pins=control.pins,
        )
        event = plain_object(
            {
                "event_id": content_id("chg_", {"operation": operation_id, "cause": cause}),
                "sequence": current.stored.event_sequence + 1,
                "kind": "SAFE_HOLD",
                "control": held.model_dump(mode="json"),
            }
        )
        return await self._complete(
            self.repository.control(
                expected=current.stored,
                event=event,
                restored=None,
                original_row=None,
                human_pending=None,
                deadline_ns=deadline_ns,
            )
        )

    def _prepare_rollback(
        self,
        writer: WriterConnection,
        snapshot: AdaptSnapshot,
        raw_gate: bytes,
        *,
        gate: GateRunRef,
        event_id: str,
        deadline_ns: int,
    ) -> ScopedRollbackPublication:
        scoped = materialize(
            self.repository,
            writer,
            snapshot,
            GateRun.from_bytes(raw_gate),
            gate=gate,
            event_id=event_id,
            deadline_ns=deadline_ns,
        )
        row = self._row(
            scoped.manifest,
            snapshot.config_version + 1,
            actor=ActorKind.SYSTEM,
            rationale="Apply the measured component rollback and acknowledge its original source",
            evidence_refs=(event_id, gate.run_id),
        )
        return ScopedRollbackPublication(
            scoped.manifest, row, scoped.event, scoped.run.canonical_bytes(), scoped.run.epoch_key
        )

    async def rollback(self, *, gate: GateRunRef, operation_id: str, deadline_ns: int) -> AdaptView:
        """Consume original pending effects; publication and its gate ACK share the same FULL."""
        current = await self.book.recover(deadline_ns=deadline_ns)
        event_id = content_id(
            "chg_",
            {
                "operation": operation_id,
                "rollback_gate": {
                    "run_id": gate.run_id,
                    "revision": gate.revision,
                    "state_hash": gate.state_hash,
                },
            },
        )

        def prepare(
            writer: WriterConnection, snapshot: AdaptSnapshot, raw_gate: bytes
        ) -> ScopedRollbackPublication:
            return self._prepare_rollback(
                writer,
                snapshot,
                raw_gate,
                gate=gate,
                event_id=event_id,
                deadline_ns=deadline_ns,
            )

        return await self._complete(
            self.repository.scoped_rollback(
                expected=current.stored,
                gate=gate,
                event_id=event_id,
                prepare=prepare,
                deadline_ns=deadline_ns,
            )
        )

    async def freeze(
        self, mode: FreezeMode, command: HumanAdaptCommand, *, deadline_ns: int
    ) -> AdaptView:
        """The original native HUMAN operation must authenticate the command first."""
        if self.native_human is None:
            self.book.hold("ADAPT_HUMAN_INGRESS_UNAVAILABLE")
            raise AdaptStoreError("ADAPT_NATIVE_HUMAN_INGRESS_UNAVAILABLE")
        current = await self.book.recover(deadline_ns=deadline_ns)
        control = AdaptControl(
            freeze=mode,
            baseline_set_id=current.control.baseline_set_id,
            safe_holds=current.control.safe_holds,
            pins=current.control.pins,
        )
        restored = None
        row = None
        if mode is FreezeMode.REVERT_TO_BASELINE:
            if control.baseline_set_id is None:
                raise AdaptStoreError("ADAPT_BASELINE_UNAVAILABLE")
            restored = await self.repository.stored_set(
                control.baseline_set_id, deadline_ns=deadline_ns
            )
            if restored is None:
                raise AdaptStoreError("ADAPT_BASELINE_UNAVAILABLE")
            control = AdaptControl(
                freeze=FreezeMode.FULL,
                baseline_set_id=control.baseline_set_id,
                safe_holds=control.safe_holds,
                pins=control.pins,
            )
            row = self._row(
                restored,
                current.stored.config_version + 1,
                actor=ActorKind.HUMAN,
                rationale=command.rationale,
                evidence_refs=(command.command_id,),
            )
        event = plain_object(
            {
                "event_id": content_id("chg_", {"command": command.digest(), "freeze": mode.value}),
                "sequence": current.stored.event_sequence + 1,
                "kind": "FREEZE",
                "control": control.model_dump(mode="json"),
                "command": command.model_dump(mode="json"),
            }
        )
        return await self._complete(
            self.repository.control(
                expected=current.stored,
                event=event,
                restored=restored,
                original_row=row,
                human_pending=self.native_human,
                deadline_ns=deadline_ns,
            )
        )

    async def restore(self, command: HumanAdaptCommand, *, deadline_ns: int) -> AdaptView:
        if self.native_human is None:
            self.book.hold("ADAPT_HUMAN_INGRESS_UNAVAILABLE")
            raise AdaptStoreError("ADAPT_NATIVE_HUMAN_INGRESS_UNAVAILABLE")
        if command.target_set_id is None or command.confirmation_ref is None:
            raise AdaptStoreError("ADAPT_ORIGINAL_RESTORE_CONFIRMATION_REQUIRED")
        current = await self.book.recover(deadline_ns=deadline_ns)
        restored = await self.repository.stored_set(command.target_set_id, deadline_ns=deadline_ns)
        if restored is None:
            raise AdaptStoreError("ADAPT_RESTORE_ORIGINAL_UNAVAILABLE")
        event = plain_object(
            {
                "event_id": content_id(
                    "chg_", {"command": command.digest(), "restore": restored.digest()}
                ),
                "sequence": current.stored.event_sequence + 1,
                "kind": "RESTORE",
                "control": current.control.model_dump(mode="json"),
                "command": command.model_dump(mode="json"),
                "after_config_version": current.stored.config_version + 1,
            }
        )
        row = self._row(
            restored,
            current.stored.config_version + 1,
            actor=ActorKind.HUMAN,
            rationale=command.rationale,
            evidence_refs=(command.command_id,),
        )
        return await self._complete(
            self.repository.control(
                expected=current.stored,
                event=event,
                restored=restored,
                original_row=row,
                human_pending=self.native_human,
                deadline_ns=deadline_ns,
            )
        )

    async def undo(self, command: HumanAdaptCommand, *, deadline_ns: int) -> AdaptView:
        """Undo one still-current original effect; Core derives its scope and seven-day pin."""
        if self.native_human is None:
            self.book.hold("ADAPT_HUMAN_INGRESS_UNAVAILABLE")
            raise AdaptStoreError("ADAPT_NATIVE_HUMAN_INGRESS_UNAVAILABLE")
        current = await self.book.recover(deadline_ns=deadline_ns)
        manifest = current.stored.manifest
        if manifest is None or manifest.parent_ads_id is None:
            raise AdaptStoreError("ADAPT_PREVIOUS_IMMUTABLE_SET_UNAVAILABLE")
        if command.confirmation_ref is None or command.change_ref is None:
            raise AdaptStoreError("ADAPT_ORIGINAL_UNDO_CONFIRMATION_AND_CHANGE_REQUIRED")
        if command.target_set_id != manifest.parent_ads_id:
            raise AdaptConflictError("ADAPT_UNDO_TARGET_CHANGED")
        original = await self.repository.event(command.change_ref, deadline_ns=deadline_ns)
        if original is None or type(original.get("change")) is not dict:
            raise AdaptStoreError("ADAPT_UNDO_ORIGINAL_EFFECT_UNAVAILABLE")
        record = ChangeRecord.model_validate_json(canonical_bytes(original["change"]), strict=True)
        if (
            record.change_id != command.change_ref
            or record.after_hash != manifest.digest()
            or original.get("before_set_id") != command.target_set_id
        ):
            raise AdaptConflictError("ADAPT_UNDO_ORIGINAL_EFFECT_CHANGED")
        target = await self.repository.stored_set(command.target_set_id, deadline_ns=deadline_ns)
        if target is None or target.digest() != record.before_hash:
            raise AdaptStoreError("ADAPT_PREVIOUS_IMMUTABLE_SET_UNAVAILABLE")
        scope = AdmissionScope.model_validate_json(
            canonical_bytes(original.get("scope")), strict=True
        )
        pin = HumanPin(scope=scope, until_ns=self.repository.clock.now_utc_ns() + 7 * DAY_NS)
        control = AdaptControl(
            freeze=current.control.freeze,
            baseline_set_id=current.control.baseline_set_id,
            safe_holds=current.control.safe_holds,
            pins=(*current.control.pins, pin),
        )
        event = plain_object(
            {
                "event_id": content_id(
                    "chg_", {"command": command.digest(), "undo": target.digest()}
                ),
                "sequence": current.stored.event_sequence + 1,
                "kind": "UNDO",
                "control": control.model_dump(mode="json"),
                "command": command.model_dump(mode="json"),
                "after_config_version": current.stored.config_version + 1,
            }
        )
        row = self._row(
            target,
            current.stored.config_version + 1,
            actor=ActorKind.HUMAN,
            rationale=command.rationale,
            evidence_refs=(command.command_id,),
        )
        return await self._complete(
            self.repository.control(
                expected=current.stored,
                event=event,
                restored=target,
                original_row=row,
                human_pending=self.native_human,
                deadline_ns=deadline_ns,
            )
        )
