"""Pinned selected-card DATA composed through the original LE11 pack builder.

This adapter consumes already supplied bytes in memory. The original loader
checks exact batch/artifact hashes and lints raw text before stripping; the
original domain builder alone selects and fences pack sections. Source refs
and hashes retain content provenance, never HUMAN identity or authority.
Missing supply holds; a verified empty batch remains a valid empty selection.
No supplier, Store, prompt dispatch, filesystem or network owner is introduced.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pydantic import TypeAdapter

from trader.config.secret_scan import looks_like_secret
from trader.learn.memory.cards import CardBatchHoldCode, CardBatchHoldError, load_card_batch
from trader.obs.sink_scanner import scan_text
from trader_domain.lab_vocab import Ref
from trader_domain.learn_pack import build_learning_pack

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from trader_domain.learn_adapt import AdaptationSet, CellKey
    from trader_domain.learn_memory import Lesson
    from trader_domain.learn_pack import ChampionEvidence, LearningPack, RoleOutcomes
    from trader_domain.risk_records import Sha256Hex

_REF: Final[TypeAdapter[str]] = TypeAdapter(Ref)


@dataclass(frozen=True, slots=True, repr=False)
class KnowledgeBatch:
    """Explicit supplied DATA; the raw payload is excluded from the default repr."""

    source_ref: Ref
    raw_batch: bytes | None
    expected_batch_sha256: Sha256Hex
    original_card_bytes: Mapping[Ref, bytes]


@dataclass(frozen=True, slots=True)
class KnowledgePack:
    """Verified batch provenance and the actual original domain pack, DATA only."""

    source_ref: Ref
    batch_sha256: Sha256Hex
    pack: LearningPack


def _source_ref(value: Ref) -> Ref | None:
    try:
        return _REF.validate_python(value, strict=True)
    except (TypeError, ValueError):
        return None


def _ref_has_secret(value: Ref) -> bool:
    try:
        return looks_like_secret(value) or bool(scan_text(value))
    except Exception:  # noqa: BLE001 -- Scanner errors refuse metadata without exposing their payload.
        return True


def build_knowledge_pack(
    manifest: AdaptationSet,
    *,
    candidate: CellKey,
    evidence: Sequence[ChampionEvidence],
    outcomes: Sequence[RoleOutcomes],
    lessons: Sequence[Lesson],
    batch: KnowledgeBatch | None,
    at_ns: int,
) -> KnowledgePack:
    """Reuse exact card admission, then compose the original pack without fallback.

    Missing supply and invalid metadata use the original fixed hold codes.
    Card refusals, including REVIEW_REQUIRED, propagate unchanged. Domain input
    errors remain visible. A missing batch never becomes an empty pack.
    """
    if batch is None or batch.raw_batch is None:
        raise CardBatchHoldError(CardBatchHoldCode.SOURCE_UNAVAILABLE)
    source_ref = _source_ref(batch.source_ref)
    if source_ref is None:
        raise CardBatchHoldError(CardBatchHoldCode.INPUT_REFUSED)
    if _ref_has_secret(source_ref):
        raise CardBatchHoldError(CardBatchHoldCode.SECRET_REFUSED)
    cards = load_card_batch(
        batch.raw_batch,
        expected_batch_sha256=batch.expected_batch_sha256,
        original_card_bytes=batch.original_card_bytes,
    )
    pack = build_learning_pack(
        manifest,
        candidate=candidate,
        evidence=evidence,
        outcomes=outcomes,
        lessons=lessons,
        cards=cards,
        at_ns=at_ns,
    )
    return KnowledgePack(source_ref=source_ref, batch_sha256=batch.expected_batch_sha256, pack=pack)
