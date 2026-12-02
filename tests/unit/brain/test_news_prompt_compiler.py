"""Synthetic retained-news DATA through the original pure P9 compiler.

No retention writer/receipt, model inference, provider request or runtime
admission is supplied by these controls.
"""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from typing import Literal

import pytest

from tests.unit.brain.pack_builders import evidence_pack
from tests.unit.brain.test_prompt_compiler import (
    CYCLE,
    DEADLINE_NS,
    call_of,
    envelope,
    episode_of,
    material_of,
    route,
)
from tests.unit.brain.test_prompt_compiler import stored_pack as stored_pack  # noqa: PLC0414 -- Reuse the genuine pack Store fixture.
from trader.agent.brain.news_materials import NewsMaterials, build_news_materials
from trader.agent.brain.prompts import compile_discussion_call, compile_forecast_call
from trader.intel.news_sentiment import NewsFilterBatch
from trader_domain.brain_pack import EvidencePack, pack_bytes
from trader_domain.brain_wire import request_sha256
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.news_sentiment import (
    ClassificationRequest,
    ClassifiedNews,
    NewsAnalystDelivery,
    NewsItem,
    SentimentEvidence,
    SentimentLabel,
    SentimentModel,
)
from trader_domain.risk_intent import RiskBook

type BatchState = Literal["COMPLETE", "DEADLINE", "CANCELLED", "FAILED"]


def _classified(item_id: str, text: str) -> ClassifiedNews:
    item = NewsItem(
        item_id=item_id,
        source_id="fixture:wire",
        text=text,
        language="en",
        received_utc_ns=90,
        published_utc_ns=None,
    )
    model = SentimentModel(
        model_id="fixture/sentiment",
        revision="b" * 40,
        artifact_sha256="c" * 64,
        tokenizer_sha256="d" * 64,
        labels=(SentimentLabel.POSITIVE, SentimentLabel.NEGATIVE, SentimentLabel.NEUTRAL),
        language="en",
        max_positions=512,
    )
    request = ClassificationRequest(item=item, model=model, as_of_utc_ns=100, deadline_ns=200)
    return ClassifiedNews(
        item=item,
        evidence=SentimentEvidence(
            request_ref=request.request_ref,
            item_id=item.item_id,
            source_id=item.source_id,
            content_sha256=item.content_sha256,
            model=model,
            runtime_sha256="e" * 64,
            as_of_utc_ns=100,
            deadline_ns=200,
            completed_utc_ns=101,
            completed_mono_ns=150,
            positive=Decimal("0.7"),
            negative=Decimal("0.2"),
            neutral=Decimal("0.1"),
            label=SentimentLabel.POSITIVE,
            tokens_used=8,
            truncated=False,
        ),
    )


def _materials(pack: EvidencePack, state: BatchState = "COMPLETE") -> NewsMaterials:
    selected = _classified("news:selected", "SELECTED RAW HEADLINE is untrusted source text.")
    unselected = _classified("news:unselected", "UNSELECTED RAW HEADLINE.")
    batch = NewsFilterBatch(
        state=state,
        delivery=NewsAnalystDelivery(as_of_utc_ns=100, deadline_ns=200, items=(selected,)),
        decisions=(),
        completed=(selected.evidence, unselected.evidence),
        late_observations=(),
        accepted=(),
        pending=(
            NewsItem(
                item_id="news:pending",
                source_id="fixture:wire",
                text="PENDING RAW HEADLINE.",
                language="en",
                received_utc_ns=90,
                published_utc_ns=None,
            ),
        ),
    )
    return build_news_materials(
        batch,
        pack=pack,
        retained_batch_ref="fixture-retained-batch:42",
        retained_batch_sha256="a" * 64,
    )


def test_forecast_news_uses_actual_selected_record_and_original_coordinates(
    stored_pack: EvidencePack,
) -> None:
    before = pack_bytes(stored_pack)
    materials = _materials(stored_pack)
    expected = canonical_bytes(materials.to_record_for(stored_pack))
    compiled = compile_forecast_call(
        route(), CYCLE, stored_pack, DEADLINE_NS, 0, None, news_materials=materials
    )
    request = compiled.prepared.outbound_request()
    assert compiled.original_news_document == expected
    assert compiled.original_news_sha256 == sha256(expected).hexdigest()
    row = envelope(request)["news"]
    assert row == loads_strict(expected)
    assert row["as_of_utc_ns"] == 100
    assert row["deadline_ns"] == 200
    assert request.deadline_utc_ns == DEADLINE_NS
    assert row["source_pack_as_of_exch_ms"] == stored_pack.as_of_exch_ms
    assert row["source_pack_ref"] == stored_pack.pack_ref
    assert row["source_pack_sha256"] == stored_pack.content_sha256()
    assert row["retained_batch_ref"] == "fixture-retained-batch:42"
    assert row["retained_batch_sha256"] == "a" * 64
    assert [item["item_id"] for item in row["items"]] == ["news:selected"]
    for forbidden in (
        "SELECTED RAW HEADLINE",
        "UNSELECTED RAW HEADLINE",
        "PENDING RAW HEADLINE",
        "news:unselected",
        "news:pending",
        "NEWS_ANALYST",
        "RAW_TEXT_EXPOSED",
    ):
        assert forbidden not in request.user_text
    assert request.pack_ref == stored_pack.pack_ref
    assert request.pack_sha256 == stored_pack.content_sha256()
    assert pack_bytes(stored_pack) == before
    assert compiled.original_material_document is None


@pytest.mark.parametrize("book", [None, RiskBook.PAPER, RiskBook.SIMULATION])
@pytest.mark.parametrize("attempt", [0, 1])
def test_discussion_news_keeps_original_final_book_repair_and_material(
    stored_pack: EvidencePack,
    book: RiskBook | None,
    attempt: int,
) -> None:
    episode = episode_of(stored_pack)
    material = material_of(episode)
    news = _materials(stored_pack)
    repair = None if attempt == 0 else "Original validator message: field is missing."
    compiled = compile_discussion_call(
        route(),
        episode,
        call_of(episode, material),
        material,
        stored_pack,
        DEADLINE_NS,
        attempt,
        repair,
        book=book,
        news_materials=news,
    )
    baseline = compile_discussion_call(
        route(),
        episode,
        call_of(episode, material),
        material,
        stored_pack,
        DEADLINE_NS,
        attempt,
        repair,
        book=book,
    )
    request = compiled.prepared.outbound_request()
    old_request = baseline.prepared.outbound_request()
    row = envelope(request, repair)
    row.pop("news")
    assert row == envelope(old_request, repair)
    assert request.system_text == old_request.system_text
    assert request.request_id == old_request.request_id
    assert request.output_schema_id == old_request.output_schema_id
    assert request.deadline_utc_ns == old_request.deadline_utc_ns == DEADLINE_NS
    assert (
        compiled.original_material_document
        == baseline.original_material_document
        == material.canonical()
    )
    assert compiled.original_material_sha256 == baseline.original_material_sha256
    assert compiled.original_pack_document == baseline.original_pack_document
    assert compiled.coordinator_work == baseline.coordinator_work
    assert compiled.original_news_document == canonical_bytes(news.to_record_for(stored_pack))


def test_none_news_path_omits_payload_and_preserves_original_forecast_bytes(
    stored_pack: EvidencePack,
) -> None:
    default = compile_forecast_call(route(), CYCLE, stored_pack, DEADLINE_NS, 0, None)
    explicit = compile_forecast_call(
        route(), CYCLE, stored_pack, DEADLINE_NS, 0, None, news_materials=None
    )
    request = default.prepared.outbound_request()
    assert request == explicit.prepared.outbound_request()
    assert "news" not in envelope(request)
    assert default.original_news_document is None
    assert default.original_news_sha256 is None
    assert envelope(request) == {
        "pack": loads_strict(pack_bytes(stored_pack)),
        "validator_message": None,
    }


@pytest.mark.parametrize("state", ["FAILED", "CANCELLED", "DEADLINE"])
def test_partial_news_status_and_completed_selection_remain_visible(
    stored_pack: EvidencePack,
    state: BatchState,
) -> None:
    materials = _materials(stored_pack, state)
    compiled = compile_forecast_call(
        route(), CYCLE, stored_pack, DEADLINE_NS, 0, None, news_materials=materials
    )
    row = envelope(compiled.prepared.outbound_request())["news"]
    assert row["state"] == state
    assert [item["item_id"] for item in row["items"]] == ["news:selected"]


def test_an_actual_different_pack_refuses_news_before_context_preparation(
    stored_pack: EvidencePack,
) -> None:
    materials = _materials(stored_pack)
    other = evidence_pack()
    assert other.content_sha256() != stored_pack.content_sha256()
    with pytest.raises(ValueError, match="another evidence pack"):
        compile_forecast_call(route(), CYCLE, other, DEADLINE_NS, 0, None, news_materials=materials)


def test_retained_batch_reference_is_bound_into_actual_request_hash(
    stored_pack: EvidencePack,
) -> None:
    first = _materials(stored_pack)
    # A second supplied retained record is ordinary DATA; neither reference proves publication.
    second = replace(
        first, retained_batch_ref="fixture-retained-batch:43", retained_batch_sha256="f" * 64
    )
    compiled = [
        compile_forecast_call(
            route(), CYCLE, stored_pack, DEADLINE_NS, 0, None, news_materials=materials
        )
        for materials in (first, second)
    ]
    requests = [value.prepared.outbound_request() for value in compiled]
    assert requests[0].request_id == requests[1].request_id
    assert requests[0].pack_sha256 == requests[1].pack_sha256
    assert compiled[0].original_news_sha256 != compiled[1].original_news_sha256
    assert request_sha256(requests[0]) != request_sha256(requests[1])
