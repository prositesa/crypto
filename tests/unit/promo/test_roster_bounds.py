"""The whole native candidate family fits its bounded original document closure."""

import pytest
from pydantic import ValidationError

from trader.learn.promote.models import (
    MAX_CANDIDATES,
    MAX_DOCUMENT_BYTES,
    MAX_PARTICIPANTS,
    MAX_SOURCES,
    ObserveStartInput,
    PromotionInput,
    PromotionNiche,
    PromotionParticipantSnapshot,
    PromotionSnapshot,
    SourceKind,
    SourceReference,
)
from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import EvaluationTrigger


def _version(index: int) -> str:
    return f"candidate{index:03}@v1.0#{index:08x}"


def _reference(kind: SourceKind, identity: str, sequence: int) -> SourceReference:
    return SourceReference(
        kind=kind, artifact_id=identity, audit_sequence=sequence, payload_sha256="1" * 64
    )


def test_whole_native_roster_and_every_member_document_fit_without_filtering() -> None:
    # Constructor DATA only: no registered strategy, statistical PASS or grant.
    roster = tuple(_version(index) for index in range(RETUNE_GRID_POLICY.max_candidates))
    sources = (
        _reference(SourceKind.FAMILY, "family:whole", 1),
        _reference(SourceKind.POLICY, "policy:whole", 2),
        *(
            _reference(SourceKind.STRATEGY, version, 3 + 2 * index)
            for index, version in enumerate(roster)
        ),
        *(
            _reference(SourceKind.PAPER_GATE, f"paper:{index}", 4 + 2 * index)
            for index in range(len(roster))
        ),
    )
    request = PromotionInput(
        version_id=roster[0],
        niche_id="niche:whole",
        trigger=EvaluationTrigger.STRATEGY_EVALUATION,
        gate=Gate.PAPER_TO_SHADOW,
        policy_ref="policy:whole",
        recorded_ns=0,
        family_id="family:whole",
        candidate_ids=roster,
        sources=sources,
    )
    assert RETUNE_GRID_POLICY.max_candidates == MAX_CANDIDATES
    assert len(request.sources) > 32
    assert len(request.sources) <= MAX_SOURCES
    assert len(request.canonical_bytes()) <= MAX_DOCUMENT_BYTES
    assert PromotionInput.from_bytes(request.canonical_bytes()) == request
    observe = ObserveStartInput(
        version_id=roster[0],
        niche_id=request.niche_id,
        policy_ref=request.policy_ref,
        recorded_ns=0,
        family_id=request.family_id,
        candidate_ids=roster,
        registration_ref=roster[0],
        readiness_ref=None,
        sources=tuple(source for source in sources if source.kind is not SourceKind.PAPER_GATE),
    )
    assert ObserveStartInput.from_bytes(observe.canonical_bytes()) == observe
    niche = PromotionNiche(niche_id=request.niche_id, challenger_ids=roster)
    assert PromotionNiche.from_bytes(niche.canonical_bytes()).challenger_ids == roster


def test_old_and_new_whole_cohort_union_fits_snapshot_but_excess_roster_still_refuses() -> None:
    # A new whole family can differ from the niche's entire retained old family.
    # These producer rosters are independent of the consumer participant bound.
    requested = tuple(_version(index) for index in range(RETUNE_GRID_POLICY.max_candidates))
    previous = tuple(
        _version(index)
        for index in range(RETUNE_GRID_POLICY.max_candidates, 2 * RETUNE_GRID_POLICY.max_candidates)
    )
    incumbent = _version(2 * RETUNE_GRID_POLICY.max_candidates)
    union = (set(requested) | set(previous) | {incumbent}) - {requested[0]}
    participants = tuple(
        PromotionParticipantSnapshot(version_id=version, revision=0, state=None)
        for version in sorted(union)
    )
    snapshot = PromotionSnapshot(
        revision=0, niche_revision=0, state=None, niche=None, participants=participants
    )
    assert len(snapshot.participants) == 2 * len(requested)
    assert len(snapshot.participants) <= MAX_PARTICIPANTS
    assert PromotionSnapshot.from_bytes(snapshot.canonical_bytes()) == snapshot
    with pytest.raises(ValidationError):
        PromotionNiche(
            niche_id="niche:whole",
            challenger_ids=tuple(_version(index) for index in range(MAX_CANDIDATES + 1)),
        )
    with pytest.raises(ValidationError):
        PromotionSnapshot.model_validate(
            {
                **snapshot.model_dump(mode="python"),
                "participants": (
                    *participants,
                    PromotionParticipantSnapshot(
                        version_id=_version(2 * RETUNE_GRID_POLICY.max_candidates + 1),
                        revision=0,
                        state=None,
                    ),
                    PromotionParticipantSnapshot(
                        version_id=_version(2 * RETUNE_GRID_POLICY.max_candidates + 2),
                        revision=0,
                        state=None,
                    ),
                ),
            },
            strict=True,
        )
