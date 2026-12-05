"""Join original immutable Core owners inside the admitted promotion FULL.

Registry/family/policy and historical FIRSTLIVE evidence are DATA, never current
readiness, Risk, HUMAN or LIVE authority. Missing native ports remain MissingOwner.
No writer job, transaction, publisher, gate or statistic is created by this reader.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from trader.learn.promote.desk_sources import (
    DeskOwnerFacts,
    ForwardFamily,
    ForwardMember,
    MissingOwner,
    OwnerReceipt,
    RegisteredStrategy,
    UnwiredPromotionOwners,
)
from trader.learn.promote.first_live_source import FirstLiveSourceContext, load_first_live_source
from trader.learn.promote.models import (
    INT64_MAX,
    PromotionInput,
    SourceDocument,
    SourceKind,
)
from trader.learn.promote.policy_source import PolicyMember, PromotionPolicySource
from trader.store.audit_db import AuditLog
from trader.store.migrate import require_full
from trader.store.repos.base import RepositoryError
from trader.store.repos.lab import LabRepository
from trader.store.repos.promotion_policy import PromotionPolicyRepository
from trader.store.repos.strategy import StrategyRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_gate_report import LabGateOrigin, LabGateReportV1, decode_report
from trader_domain.lab_ledger import TrialDelivery
from trader_domain.paper_report import PaperGateArtifact
from trader_domain.promo_stage import Stage
from trader_domain.promotion_family import ForwardCohortArtifact

if TYPE_CHECKING:
    from trader.learn.promote.desk_sources import (
        EffectivePolicy,
        ForwardStageEvidence,
        PromotionOwnerPorts,
    )
    from trader.learn.promote.models import PromotionCommand, PromotionSnapshot
    from trader.learn.promote.strategy_registration import StrategyRegistrationReceipt
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread


class OriginalOwnersError(ValueError):
    """A known original source association differs; no HOLD hides malformed evidence."""


def _one(
    sources: tuple[SourceDocument, ...], kind: SourceKind, artifact_id: str | None = None
) -> SourceDocument | None:
    matches = tuple(
        document
        for document in sources
        if document.reference.kind is kind
        and (artifact_id is None or document.reference.artifact_id == artifact_id)
    )
    if len(matches) > 1:
        raise OriginalOwnersError("PROMOTION_ORIGINAL_SOURCE_SELECTION_AMBIGUOUS")
    return matches[0] if matches else None


def _lineage(native: StrategyRegistrationReceipt) -> str:
    body = loads_strict(native.definition_bytes)
    if type(body) is not dict:
        raise OriginalOwnersError("PROMOTION_ORIGINAL_DEFINITION_LINEAGE_REQUIRED")
    lineage = body.get("lineage_id")
    if type(lineage) is not str:
        raise OriginalOwnersError("PROMOTION_ORIGINAL_DEFINITION_LINEAGE_REQUIRED")
    return lineage


class OriginalPromotionOwners:
    def __init__(
        self,
        owner: WriterThread,
        *,
        max_definition_bytes: int,
        max_audit_rows: int,
        max_origin_records: int,
        max_origin_bytes: int,
        remaining: PromotionOwnerPorts | None = None,
    ) -> None:
        if (
            type(max_origin_records) is not int
            or not 0 <= max_origin_records <= INT64_MAX
            or type(max_origin_bytes) is not int
            or not 1 <= max_origin_bytes <= INT64_MAX
        ):
            raise OriginalOwnersError("PROMOTION_ORIGINAL_ORIGIN_ALLOCATIONS_REQUIRED")
        self.owner, self.clock = owner, owner.clock
        self.strategies = StrategyRepository(owner, max_definition_bytes=max_definition_bytes)
        self.policies = PromotionPolicyRepository(
            owner, max_definition_bytes=max_definition_bytes, max_audit_rows=max_audit_rows
        )
        self.lab = LabRepository(owner)
        self.max_origin_records, self.max_origin_bytes = max_origin_records, max_origin_bytes
        self.remaining = UnwiredPromotionOwners() if remaining is None else remaining

    def _check(self, writer: WriterConnection, deadline_ns: int) -> None:
        writer.check_read_budget()
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise OriginalOwnersError("PROMOTION_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("PROMOTION_ORIGINAL_DEADLINE_ENDED")

    def _time(self, writer: WriterConnection, document: SourceDocument, deadline_ns: int) -> int:
        self._check(writer, deadline_ns)
        rows = writer.query(
            "SELECT ts_utc_ns FROM audit_log WHERE seq=? AND payload_hash=? "
            "AND action=? AND actor=? LIMIT 1",
            (
                document.reference.audit_sequence,
                document.reference.payload_sha256,
                document.action,
                document.actor,
            ),
        )
        if len(rows) != 1 or type(rows[0][0]) is not int or rows[0][0] < 0:
            raise OriginalOwnersError("PROMOTION_ORIGINAL_SOURCE_AUDIT_TIME_REQUIRED")
        return rows[0][0]

    @staticmethod
    def _family(document: SourceDocument, request: PromotionCommand) -> ForwardCohortArtifact:
        artifact = ForwardCohortArtifact.from_bytes(document.payload_json.encode("ascii"))
        if (
            document.actor != "SYSTEM"
            or document.action != artifact.action
            or document.reference.artifact_id != artifact.family_id
            or artifact.family_id != request.family_id
            or artifact.request.niche_id != request.niche_id
            or artifact.request.policy_ref != request.policy_ref
            or tuple(sorted(member.strategy_version_id for member in artifact.registered_members))
            != request.candidate_ids
        ):
            raise OriginalOwnersError("PROMOTION_ORIGINAL_COHORT_ASSOCIATION_MISMATCH")
        return artifact

    @staticmethod
    def _registration(
        native: StrategyRegistrationReceipt, sources: tuple[SourceDocument, ...]
    ) -> SourceDocument | None:
        registration = native.registration
        document = _one(sources, SourceKind.STRATEGY, registration.strategy_version_id)
        if document is None:
            return None
        payload = loads_strict(document.payload_json.encode("ascii"))
        if (
            document.actor != "SYSTEM"
            or document.action != "STRATEGY_REGISTERED"
            or document.reference.audit_sequence != registration.audit_sequence
            or type(payload) is not dict
            or canonical_bytes(payload.get("strategy_registration"))
            != registration.canonical_bytes()
        ):
            raise OriginalOwnersError("PROMOTION_ORIGINAL_REGISTRATION_SOURCE_MISMATCH")
        return document

    @staticmethod
    def _paper_references(
        sources: tuple[SourceDocument, ...],
    ) -> dict[str, tuple[SourceDocument, PaperGateArtifact]]:
        found: dict[str, tuple[SourceDocument, PaperGateArtifact]] = {}
        for document in sources:
            if document.reference.kind is not SourceKind.PAPER_GATE:
                continue
            artifact = PaperGateArtifact.from_bytes(document.payload_json.encode("ascii"))
            if (
                document.actor != "SYSTEM"
                or document.action != artifact.kind
                or document.reference.artifact_id != artifact.artifact_id
                or artifact.bindings.version_id in found
            ):
                raise OriginalOwnersError("PROMOTION_ORIGINAL_PAPER_SOURCE_AMBIGUOUS_OR_MISMATCH")
            found[artifact.bindings.version_id] = document, artifact
        return found

    def _lab_references(
        self, sources: tuple[SourceDocument, ...]
    ) -> dict[str, tuple[SourceDocument, LabGateReportV1]]:
        found: dict[str, tuple[SourceDocument, LabGateReportV1]] = {}
        for document in sources:
            if document.reference.kind is not SourceKind.LAB_GATE:
                continue
            report = decode_report(
                document.payload_json.encode("ascii"), max_bytes=self.max_origin_bytes
            )
            version = report.snapshot.bindings.candidate_version
            if version is None:
                continue
            if version in found:
                raise OriginalOwnersError("PROMOTION_ORIGINAL_LAB_SOURCE_AMBIGUOUS")
            found[version] = document, report
        return found

    def _lab_origin(
        self,
        writer: WriterConnection,
        reports: dict[str, tuple[SourceDocument, LabGateReportV1]],
        native: StrategyRegistrationReceipt,
        deadline_ns: int,
    ) -> tuple[SourceDocument | None, LabGateOrigin | None]:
        selected = reports.get(native.registration.strategy_version_id)
        if selected is None:
            return None, None
        document, report = selected
        if (
            document.actor != "SYSTEM"
            or document.action != "LAB_GATE_EVALUATED_V1"
            or document.reference.artifact_id != report.artifact_id
            or report.snapshot.bindings.candidate_spec_sha256
            not in (None, native.registration.content_sha256)
        ):
            raise OriginalOwnersError("PROMOTION_ORIGINAL_LAB_SOURCE_MISMATCH")
        location = report.snapshot.origin
        try:
            actual = self.lab.origin_for_pending(
                writer,
                location.batch_id,
                location.trial_ref,
                max_records=self.max_origin_records,
                max_bytes=self.max_origin_bytes,
                deadline_ns=deadline_ns,
            )
        except RepositoryError as error:
            if str(error) not in {"LAB_UNREGISTERED_BATCH", "LAB_ORIGIN_NOT_COMMITTED"}:
                raise
            return None, None
        expected = LabGateOrigin(
            batch_id=actual.batch_id,
            trial_ref=actual.trial_ref,
            event_id=actual.event_id,
            ingest_audit_sequence=actual.ingest_audit.sequence,
            ingest_audit_hash=actual.ingest_audit.row_hash,
            ingested_utc_ns=actual.ingested_utc_ns,
            job=actual.outcome.job,
            seal=actual.outcome.seal if isinstance(actual.outcome, TrialDelivery) else None,
        )
        # Original LAB studies/trials are independent of the forward cohort.
        if expected != report.snapshot.origin:
            raise OriginalOwnersError("PROMOTION_ORIGINAL_LAB_ORIGIN_MISMATCH")
        return document, expected

    def _policy(
        self,
        writer: WriterConnection,
        request: PromotionCommand,
        sources: tuple[SourceDocument, ...],
        deadline_ns: int,
    ) -> EffectivePolicy | MissingOwner:
        document = _one(sources, SourceKind.POLICY, request.policy_ref)
        if document is None:
            return MissingOwner("EFFECTIVE_POLICY_OWNER")
        artifact = PromotionPolicySource.decode(document)
        identities = tuple((lane.version_id, lane.niche_id) for lane in artifact.semantic.lanes)
        if identities != tuple((version, request.niche_id) for version in request.candidate_ids):
            raise OriginalOwnersError("PROMOTION_ORIGINAL_POLICY_WHOLE_COHORT_REQUIRED")
        current = self.policies.current_pending(
            writer,
            reference=document.reference,
            member=PolicyMember(version_id=request.version_id, niche_id=request.niche_id),
            deadline_ns=deadline_ns,
        )
        return (
            MissingOwner("EFFECTIVE_POLICY_OWNER")
            if current is None
            else PromotionPolicySource.effective(current)
        )

    def _champion(
        self,
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        family: ForwardCohortArtifact,
        deadline_ns: int,
    ) -> str | MissingOwner | None:
        identity = family.request.champion_version_id
        if snapshot.niche is None:
            if identity is not None:
                return MissingOwner("CURRENT_NICHE_OWNER")
        elif snapshot.niche.champion_id != identity:
            return MissingOwner("CURRENT_COHORT_CHAMPION_CHANGED")
        if identity is None:
            return None
        champion = self.strategies.read_pending(
            writer, version_id=identity, deadline_ns=deadline_ns
        )
        return MissingOwner("CHAMPION_REGISTRY_OWNER") if champion is None else _lineage(champion)

    @staticmethod
    def _paper_member(
        selected: tuple[SourceDocument, PaperGateArtifact] | None,
        native: StrategyRegistrationReceipt,
        family: ForwardCohortArtifact,
        champion_ref: str | None,
    ) -> SourceDocument | None:
        if selected is None:
            return None
        document, artifact = selected
        bindings = artifact.bindings
        if (
            artifact.lineage_ref != _lineage(native)
            or bindings.spec_sha256 not in (None, native.registration.content_sha256)
            or bindings.niche_ref not in (None, family.request.niche_id)
            or bindings.policy_ref not in (None, family.request.policy_ref)
            or bindings.champion_ref not in (None, champion_ref)
            or bindings.champion_state
            not in (None, "ABSENT" if champion_ref is None else "PRESENT")
        ):
            raise OriginalOwnersError("PROMOTION_ORIGINAL_MEMBER_PAPER_BINDING_MISMATCH")
        if bindings.family is not None and (
            bindings.family.family_ref != family.family_id
            or (
                bindings.family.members is not None
                and tuple(sorted(member.version_id for member in bindings.family.members))
                != tuple(sorted(member.strategy_version_id for member in family.registered_members))
            )
        ):
            raise OriginalOwnersError("PROMOTION_ORIGINAL_MEMBER_PAPER_FAMILY_MISMATCH")
        return document

    def _stage(
        self,
        writer: WriterConnection,
        request: PromotionCommand,
        sources: tuple[SourceDocument, ...],
        kind: SourceKind,
        registry: RegisteredStrategy | MissingOwner,
        policy: EffectivePolicy | MissingOwner,
        deadline_ns: int,
    ) -> ForwardStageEvidence | MissingOwner:
        document = _one(sources, kind)
        if (
            document is None
            or not isinstance(request, PromotionInput)
            or isinstance(registry, MissingOwner)
            or isinstance(policy, MissingOwner)
        ):
            return MissingOwner(f"{kind.value}_EVIDENCE_OWNER")
        view = load_first_live_source(
            document,
            request,
            FirstLiveSourceContext(
                registry,
                policy.producer_policy_sha256,
                registry.champion_ref,
                self._time(writer, document, deadline_ns),
            ),
        )
        return view.projection

    def read(
        self,
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionCommand,
        sources: tuple[SourceDocument, ...],
        *,
        operation_id: str,
        deadline_ns: int,
    ) -> DeskOwnerFacts:
        self._check(writer, deadline_ns)
        if not self.owner.audit_connection_is_owned(writer) or not writer.transaction_active:
            raise OriginalOwnersError("PROMOTION_ORIGINAL_CALLER_FULL_REQUIRED")
        require_full(writer)
        AuditLog(
            writer, self.clock, abort_check=lambda: self._check(writer, deadline_ns)
        ).verify_new()
        remaining = self.remaining.read(
            writer, snapshot, request, sources, operation_id=operation_id, deadline_ns=deadline_ns
        )
        base = replace(
            remaining,
            registry=MissingOwner("STRATEGY_REGISTRY_OWNER"),
            family=MissingOwner("FORWARD_FAMILY_OWNER"),
            policy=MissingOwner("EFFECTIVE_POLICY_OWNER"),
            observe=MissingOwner("OBSERVE_EVIDENCE_OWNER"),
            shadow=MissingOwner("SHADOW_EVIDENCE_OWNER"),
        )
        document = _one(sources, SourceKind.FAMILY, request.family_id)
        if document is None:
            self._check(writer, deadline_ns)
            return base
        family = self._family(document, request)
        champion_ref = self._champion(writer, snapshot, family, deadline_ns)
        if isinstance(champion_ref, MissingOwner):
            self._check(writer, deadline_ns)
            return replace(base, family=champion_ref)
        policy = self._policy(writer, request, sources, deadline_ns)
        paper = self._paper_references(sources)
        lab = self._lab_references(sources)
        members = []
        missing_member = False
        registry: RegisteredStrategy | MissingOwner = base.registry
        for member in family.registered_members:
            self._check(writer, deadline_ns)
            native = self.strategies.read_pending(
                writer, version_id=member.strategy_version_id, deadline_ns=deadline_ns
            )
            if native is None:
                missing_member = True
                continue
            registration = native.registration
            strategy_document = self._registration(native, sources)
            if (
                member.content_sha256 != registration.content_sha256
                or member.registration_audit_sequence != registration.audit_sequence
                or member.registration_json.encode("ascii") != registration.canonical_bytes()
                or (
                    strategy_document is not None
                    and member.registration_payload_sha256
                    != strategy_document.reference.payload_sha256
                )
            ):
                raise OriginalOwnersError("PROMOTION_ORIGINAL_COHORT_REGISTRATION_MISMATCH")
            if strategy_document is None:
                missing_member = True
                continue
            lab_document, lab_origin = self._lab_origin(writer, lab, native, deadline_ns)
            paper_document = self._paper_member(
                paper.get(member.strategy_version_id), native, family, champion_ref
            )
            projected = RegisteredStrategy(
                receipt=OwnerReceipt(strategy_document.reference, registration.registered_utc_ns),
                version_id=registration.strategy_version_id,
                niche_id=family.request.niche_id,
                lineage_ref=_lineage(native),
                spec_sha256=registration.content_sha256,
                initial_stage=Stage(registration.origin_stage),
                registered_utc_ns=registration.registered_utc_ns,
                champion_ref=champion_ref,
                lab_reference=None if lab_document is None else lab_document.reference,
                lab_origin=lab_origin,
                paper_reference=None if paper_document is None else paper_document.reference,
            )
            members.append(ForwardMember(projected, projected.paper_reference))
            if projected.version_id == request.version_id:
                registry = projected
        forward: ForwardFamily | MissingOwner = MissingOwner("FORWARD_FAMILY_MEMBER_OWNER")
        if not missing_member:
            forward = ForwardFamily(
                OwnerReceipt(document.reference, family.registered_utc_ns),
                family.family_id,
                family.request.niche_id,
                family.request.champion_version_id,
                tuple(sorted(members, key=lambda item: item.strategy.version_id)),
            )
        observe = self._stage(
            writer, request, sources, SourceKind.OBSERVE, registry, policy, deadline_ns
        )
        shadow = self._stage(
            writer, request, sources, SourceKind.SHADOW, registry, policy, deadline_ns
        )
        self._check(writer, deadline_ns)
        return replace(
            base,
            registry=registry,
            policy=policy,
            family=forward,
            observe=observe,
            shadow=shadow,
        )
