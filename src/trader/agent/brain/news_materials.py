"""Structured FinBERT evidence beside the original market pack.

The original retention writer supplies its record reference and digest. This
projection creates neither a retention receipt nor another news store. Raw text
remains in the NEWS_ANALYST delivery; classification is DATA, never a vote.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from trader.intel.news_sentiment import NewsFilterBatch
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.news_sentiment import SentimentEvidence


@dataclass(frozen=True, slots=True, kw_only=True)
class NewsMaterials:
    source_pack_ref: str
    source_pack_sha256: str
    source_pack_as_of_exch_ms: int
    retained_batch_ref: str
    retained_batch_sha256: str
    state: Literal["COMPLETE", "DEADLINE", "CANCELLED", "FAILED"]
    as_of_utc_ns: int
    deadline_ns: int
    evidence: tuple[SentimentEvidence, ...]

    def to_record_for(self, pack: EvidencePack) -> dict[str, object]:
        """Bind the sidecar to the same original market content and clock coordinate."""
        if (
            pack.pack_ref != self.source_pack_ref
            or pack.content_sha256() != self.source_pack_sha256
            or pack.as_of_exch_ms != self.source_pack_as_of_exch_ms
        ):
            raise ValueError("news materials belong to another evidence pack")
        return {
            "schema_id": "brain.news_materials.v1",
            "source_pack_ref": self.source_pack_ref,
            "source_pack_sha256": self.source_pack_sha256,
            "source_pack_as_of_exch_ms": self.source_pack_as_of_exch_ms,
            "retained_batch_ref": self.retained_batch_ref,
            "retained_batch_sha256": self.retained_batch_sha256,
            "state": self.state,
            "as_of_utc_ns": self.as_of_utc_ns,
            "deadline_ns": self.deadline_ns,
            "items": [item.to_record() for item in self.evidence],
        }

    def to_bytes_for(self, pack: EvidencePack, *, max_bytes: int) -> bytes:
        """Use the caller's admitted allocation; never silently truncate evidence."""
        if type(max_bytes) is not int or max_bytes <= 0:
            raise ValueError("news materials need an explicit positive byte allocation")
        encoded = canonical_bytes(self.to_record_for(pack))
        if len(encoded) > max_bytes:
            raise ValueError("news materials exceed the admitted byte allocation")
        return encoded


def build_news_materials(
    batch: NewsFilterBatch,
    *,
    pack: EvidencePack,
    retained_batch_ref: str,
    retained_batch_sha256: str,
) -> NewsMaterials:
    """Project only the prefilter's selected delivery, preserving its original times.

    The caller binds the reference to its actual retained batch. A supplied
    reference alone does not prove persistence, readiness or model admission.
    Exchange milliseconds and news UTC nanoseconds stay separate.
    """
    if not retained_batch_ref.strip():
        raise ValueError("an original retained-batch reference is required")
    if re.fullmatch(r"[0-9a-f]{64}", retained_batch_sha256) is None:
        raise ValueError("the original retained-batch SHA-256 is required")
    delivery = batch.delivery
    return NewsMaterials(
        source_pack_ref=pack.pack_ref,
        source_pack_sha256=pack.content_sha256(),
        source_pack_as_of_exch_ms=pack.as_of_exch_ms,
        retained_batch_ref=retained_batch_ref,
        retained_batch_sha256=retained_batch_sha256,
        state=batch.state,
        as_of_utc_ns=delivery.as_of_utc_ns,
        deadline_ns=delivery.deadline_ns,
        evidence=tuple(item.evidence for item in delivery.items),
    )
