"""The actual selected-evidence projection keeps raw and unselected news out."""

import json
from dataclasses import replace
from typing import Literal

import pytest

from tests.unit.brain.pack_builders import evidence_pack
from tests.unit.domain.test_news_sentiment import observation, request
from trader.agent.brain.news_materials import NewsMaterials, build_news_materials
from trader.intel.news_sentiment import NewsFilterBatch
from trader_domain.news_sentiment import ClassifiedNews, NewsAnalystDelivery, classified_evidence


def _batch() -> NewsFilterBatch:
    original = request()
    selected = classified_evidence(
        original, observation(original), completed_utc_ns=101, completed_mono_ns=150
    )
    unselected = replace(selected, item_id="news:unselected")
    return NewsFilterBatch(
        state="COMPLETE",
        delivery=NewsAnalystDelivery(
            as_of_utc_ns=100,
            deadline_ns=200,
            items=(ClassifiedNews(item=original.item, evidence=selected),),
        ),
        decisions=(),
        completed=(selected, unselected),
        late_observations=(),
        accepted=(),
        pending=(replace(original.item, item_id="news:pending", text="Unclassified raw text."),),
    )


def _materials(batch: NewsFilterBatch) -> NewsMaterials:
    return build_news_materials(
        batch,
        pack=evidence_pack(),
        retained_batch_ref="original-retention:42",
        retained_batch_sha256="a" * 64,
    )


def test_only_selected_original_evidence_reaches_the_structured_sidecar() -> None:
    batch = _batch()
    materials = _materials(batch)
    row = json.loads(materials.to_bytes_for(evidence_pack(), max_bytes=10_000))
    assert materials.evidence == (batch.delivery.items[0].evidence,)
    assert materials.evidence[0] is batch.delivery.items[0].evidence
    assert row["items"][0]["item_id"] == "news:one"
    encoded = materials.to_bytes_for(evidence_pack(), max_bytes=10_000)
    assert b"Revenue was unchanged" not in encoded
    assert b"Unclassified raw text" not in encoded
    assert b"news:unselected" not in encoded
    assert b"news:pending" not in encoded
    assert row["as_of_utc_ns"] == 100
    assert row["deadline_ns"] == 200
    assert row["source_pack_as_of_exch_ms"] == evidence_pack().as_of_exch_ms
    assert row["retained_batch_ref"] == "original-retention:42"
    assert row["retained_batch_sha256"] == "a" * 64


@pytest.mark.parametrize("state", ["FAILED", "CANCELLED", "DEADLINE"])
def test_partial_status_stays_visible_without_exposing_pending_raw_text(
    state: Literal["FAILED", "CANCELLED", "DEADLINE"],
) -> None:
    batch = _batch()
    partial = replace(batch, state=state)
    row = _materials(partial).to_record_for(evidence_pack())
    assert row["state"] == state
    assert row["items"] == [batch.delivery.items[0].evidence.to_record()]


def test_sidecar_rejects_another_pack_and_preserves_the_original_pack_bytes() -> None:
    pack = evidence_pack()
    original = pack.model_dump_json()
    materials = _materials(_batch())
    with pytest.raises(ValueError, match="another evidence pack"):
        materials.to_record_for(evidence_pack(as_of_ms=pack.as_of_exch_ms + 1))
    assert pack.model_dump_json() == original


def test_original_byte_allocation_is_enforced_without_truncating_evidence() -> None:
    materials = _materials(_batch())
    pack = evidence_pack()
    encoded = materials.to_bytes_for(pack, max_bytes=10_000)
    assert materials.to_bytes_for(pack, max_bytes=len(encoded)) == encoded
    with pytest.raises(ValueError, match="exceed"):
        materials.to_bytes_for(pack, max_bytes=len(encoded) - 1)
    with pytest.raises(ValueError, match="positive"):
        materials.to_bytes_for(pack, max_bytes=0)


def test_mutating_a_rendered_document_does_not_mutate_the_next_call() -> None:
    materials = _materials(_batch())
    first = materials.to_record_for(evidence_pack())
    first["items"] = []
    assert materials.to_record_for(evidence_pack())["items"] != []
