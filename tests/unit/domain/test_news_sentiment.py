"""Independent synthetic FinBERT DATA goldens; no model weights or inference are claimed.

Three zero logits give equal thirds with the single residual nanounit assigned in model order.
The third logit ln2 gives 1/4,1/4,1/2. These arithmetic answers and the distinct publisher label
maps are independent of product output. Identity, causal receipt, Unicode, token capacity and
the original deadline are real contracts; no defining-origin or own-code tamper fences.
"""

from dataclasses import replace
from decimal import Decimal, localcontext
from typing import Final

import pytest

from trader_domain.canonical_json import canonical_bytes
from trader_domain.news_sentiment import (
    ClassificationRequest,
    ClassifiedNews,
    LogitObservation,
    NewsAnalystDelivery,
    NewsBudget,
    NewsItem,
    SentimentLabel,
    SentimentModel,
    classified_evidence,
    normalized_sentiment,
    observation_audit,
)

LABELS: Final = (SentimentLabel.POSITIVE, SentimentLabel.NEGATIVE, SentimentLabel.NEUTRAL)
ZERO: Final = Decimal(0)
RUNTIME: Final = "4" * 64


def model() -> SentimentModel:
    return SentimentModel(
        model_id="synthetic/finbert",
        revision="1" * 40,
        artifact_sha256="2" * 64,
        tokenizer_sha256="3" * 64,
        labels=LABELS,
        language="en",
        max_positions=512,
    )


def item() -> NewsItem:
    return NewsItem(
        item_id="news:one",
        source_id="source:one",
        text="Revenue was unchanged.",
        language="en",
        received_utc_ns=100,
        published_utc_ns=99,
    )


def request() -> ClassificationRequest:
    return ClassificationRequest(item=item(), model=model(), as_of_utc_ns=100, deadline_ns=200)


def observation(value: ClassificationRequest) -> LogitObservation:
    return LogitObservation(
        request_ref=value.request_ref,
        content_sha256=value.item.content_sha256,
        model_revision=value.model.revision,
        artifact_sha256=value.model.artifact_sha256,
        tokenizer_sha256=value.model.tokenizer_sha256,
        runtime_sha256=RUNTIME,
        logits=(ZERO, ZERO, ZERO),
        tokens_used=7,
        truncated=False,
    )


def test_equal_logit_golden_and_publisher_index_mapping() -> None:
    assert normalized_sentiment((ZERO, ZERO, ZERO), LABELS) == (
        Decimal("0.333333334"),
        Decimal("0.333333333"),
        Decimal("0.333333333"),
    )
    other = (SentimentLabel.NEUTRAL, SentimentLabel.POSITIVE, SentimentLabel.NEGATIVE)
    assert normalized_sentiment((ZERO, ZERO, ZERO), other) == (
        Decimal("0.333333333"),
        Decimal("0.333333333"),
        Decimal("0.333333334"),
    )


def test_log_two_golden_and_ambient_precision_do_not_change_scores() -> None:
    logits = (ZERO, ZERO, Decimal("0.693147180559945309417232121458176568"))
    req = request()
    expected = canonical_bytes(
        classified_evidence(
            req,
            replace(observation(req), logits=logits),
            completed_utc_ns=110,
            completed_mono_ns=150,
        ).to_record()
    )
    with localcontext() as context:
        context.prec = 3
        assert normalized_sentiment(logits, LABELS) == (
            Decimal("0.25"),
            Decimal("0.25"),
            Decimal("0.5"),
        )
        evidence = classified_evidence(
            req,
            replace(observation(req), logits=logits),
            completed_utc_ns=110,
            completed_mono_ns=150,
        )
        assert evidence.label is SentimentLabel.NEUTRAL
        assert evidence.label_confidence == Decimal("0.5")
        assert evidence.sentiment_score == 0
        assert canonical_bytes(evidence.to_record()) == expected


def test_stable_softmax_extremes_do_not_overflow() -> None:
    assert normalized_sentiment((Decimal("1e30"), ZERO, Decimal("-1e30")), LABELS) == (
        Decimal(1),
        ZERO,
        ZERO,
    )


def test_signed_sentiment_is_distinct_from_dominant_confidence() -> None:
    req = request()
    evidence = classified_evidence(
        req,
        replace(
            observation(req), logits=(ZERO, Decimal("0.693147180559945309417232121458176568"), ZERO)
        ),
        completed_utc_ns=110,
        completed_mono_ns=150,
    )
    assert evidence.label is SentimentLabel.NEGATIVE
    assert evidence.label_confidence == Decimal("0.5")
    assert evidence.sentiment_score == Decimal("-0.25")
    assert "score" not in evidence.to_record()
    assert "text" not in evidence.to_record()


@pytest.mark.parametrize(
    "field", ["request_ref", "content_sha256", "artifact_sha256", "tokenizer_sha256"]
)
def test_result_identity_cannot_be_borrowed_from_another_request(field: str) -> None:
    req = request()
    original = observation(req)
    altered = replace(
        original,
        request_ref="f" * 64 if field == "request_ref" else original.request_ref,
        content_sha256="f" * 64 if field == "content_sha256" else original.content_sha256,
        artifact_sha256="f" * 64 if field == "artifact_sha256" else original.artifact_sha256,
        tokenizer_sha256="f" * 64 if field == "tokenizer_sha256" else original.tokenizer_sha256,
    )
    with pytest.raises(ValueError, match="identity differs"):
        classified_evidence(req, altered, completed_utc_ns=110, completed_mono_ns=150)


def test_result_deadline_edge_and_original_manifest_token_capacity() -> None:
    req = request()
    with pytest.raises(ValueError, match="immutable deadline"):
        classified_evidence(req, observation(req), completed_utc_ns=110, completed_mono_ns=200)
    with pytest.raises(ValueError, match="model capacity"):
        classified_evidence(
            req,
            replace(observation(req), tokens_used=513),
            completed_utc_ns=110,
            completed_mono_ns=150,
        )
    result = classified_evidence(
        req,
        replace(observation(req), tokens_used=512, truncated=True),
        completed_utc_ns=110,
        completed_mono_ns=199,
    )
    assert result.truncated is True
    assert result.deadline_ns == req.deadline_ns


def test_late_observation_audit_keeps_original_binding_without_admitting_evidence() -> None:
    req = request()
    output = observation(req)
    audit = observation_audit(req, output, returned_utc_ns=120, returned_mono_ns=201)
    assert audit.observation is output
    assert audit.observation.runtime_sha256 == "4" * 64
    assert audit.request_ref == req.request_ref
    assert audit.content_sha256 == req.item.content_sha256
    assert audit.model == req.model
    assert audit.as_of_utc_ns == 100
    assert audit.deadline_ns == 200
    assert audit.returned_utc_ns == 120
    assert audit.returned_mono_ns == 201
    with pytest.raises(ValueError, match="immutable deadline"):
        classified_evidence(req, output, completed_utc_ns=120, completed_mono_ns=201)
    with pytest.raises(ValueError, match="identity differs"):
        observation_audit(
            req,
            replace(output, request_ref="f" * 64),
            returned_utc_ns=120,
            returned_mono_ns=201,
        )


def test_causal_receipt_content_and_news_only_delivery() -> None:
    req = request()
    result = classified_evidence(req, observation(req), completed_utc_ns=110, completed_mono_ns=150)
    selected = ClassifiedNews(item=req.item, evidence=result)
    delivery = NewsAnalystDelivery(as_of_utc_ns=100, deadline_ns=200, items=(selected,))
    assert delivery.recipient == "NEWS_ANALYST"
    assert delivery.taint == "RAW_TEXT_EXPOSED"
    assert req.item.text.encode() in delivery.to_bytes()
    with pytest.raises(ValueError, match="received after"):
        replace(req, item=replace(req.item, received_utc_ns=101))
    with pytest.raises(ValueError, match="received after"):
        ClassifiedNews(item=replace(req.item, received_utc_ns=101), evidence=result)
    with pytest.raises(ValueError, match="original request identity"):
        ClassifiedNews(item=replace(req.item, received_utc_ns=99), evidence=result)
    with pytest.raises(ValueError, match="original request identity"):
        ClassifiedNews(item=replace(req.item, language="ar"), evidence=result)
    with pytest.raises(ValueError, match="original request identity"):
        ClassifiedNews(item=replace(req.item, published_utc_ns=98), evidence=result)
    with pytest.raises(ValueError, match="NEWS_ANALYST-only"):
        replace(delivery, recipient="FINAL_DECISION")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="original classification deadline"):
        replace(delivery, deadline_ns=201)


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        (Decimal("NaN"), "logits must be finite native Decimals"),
        (Decimal("Infinity"), "logits must be finite native Decimals"),
        (Decimal("1e31"), "number out of range"),
    ],
    ids=("bad0", "bad1", "bad2"),
)
def test_invalid_backend_numbers_remain_visible(bad: Decimal, message: str) -> None:
    with pytest.raises(ValueError, match=message) as failure:
        replace(observation(request()), logits=(bad, ZERO, ZERO))
    assert failure.value.args == (message,)


def test_closed_label_map_native_types_and_explicit_budgets() -> None:
    with pytest.raises(ValueError, match="labels"):
        replace(model(), labels=(SentimentLabel.POSITIVE,) * 3)
    with pytest.raises(ValueError, match="Decim"):
        normalized_sentiment((0.0, ZERO, ZERO), LABELS)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="labels"):
        normalized_sentiment((ZERO, ZERO, ZERO), ("positive", "negative", "neutral"))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="positive"):
        NewsBudget(
            max_items=1,
            max_history_items=1,
            max_item_chars=0,
            max_wire_bytes=1,
            max_selected_items=1,
        )
    with pytest.raises(ValueError, match="max_items"):
        NewsBudget(
            max_items=1,
            max_history_items=1,
            max_item_chars=1,
            max_wire_bytes=1,
            max_selected_items=2,
        )
    with pytest.raises(ValueError, match="Unicode"):
        replace(item(), text="\ud800")


def test_quantized_evidence_validation_is_exact() -> None:
    req = request()
    result = classified_evidence(req, observation(req), completed_utc_ns=110, completed_mono_ns=150)
    with pytest.raises(ValueError, match="sum to one"):
        replace(result, positive=Decimal("0.4"))
    with pytest.raises(ValueError, match="grid"):
        replace(result, positive=Decimal("0.3333333333"))


@pytest.mark.parametrize(
    "invalid", [None, b"a" * 64, "", "unknown", "a" * 63, "a" * 65, "A" * 64, "g" * 64]
)
def test_runtime_manifest_digest_is_required_on_output_and_evidence(invalid: object) -> None:
    req = request()
    output = observation(req)
    with pytest.raises(ValueError, match="runtime_sha256 must be a SHA256 digest"):
        replace(output, runtime_sha256=invalid)  # type: ignore[arg-type]
    result = classified_evidence(req, output, completed_utc_ns=110, completed_mono_ns=150)
    with pytest.raises(ValueError, match="runtime_sha256 must be a SHA256 digest"):
        replace(result, runtime_sha256=invalid)  # type: ignore[arg-type]


def test_runtime_provenance_survives_normalization_and_serialization_without_restamping() -> None:
    req = request()
    first = classified_evidence(req, observation(req), completed_utc_ns=110, completed_mono_ns=150)
    second = classified_evidence(
        req,
        replace(observation(req), runtime_sha256="5" * 64),
        completed_utc_ns=110,
        completed_mono_ns=150,
    )
    records = (first.to_record(), second.to_record())
    assert records[0]["runtime_sha256"] == "4" * 64
    assert records[1]["runtime_sha256"] == "5" * 64
    assert first.request_ref == second.request_ref == req.request_ref
    assert first.deadline_ns == second.deadline_ns == 200
    assert first.as_of_utc_ns == second.as_of_utc_ns == 100
    assert first.completed_utc_ns == second.completed_utc_ns == 110
    assert first.completed_mono_ns == second.completed_mono_ns == 150
    assert (first.positive, first.negative, first.neutral) == (
        Decimal("0.333333334"),
        Decimal("0.333333333"),
        Decimal("0.333333333"),
    )
    assert (second.positive, second.negative, second.neutral) == (
        Decimal("0.333333334"),
        Decimal("0.333333333"),
        Decimal("0.333333333"),
    )
    assert canonical_bytes(records[0]) != canonical_bytes(records[1])
    for evidence, runtime in ((first, "4" * 64), (second, "5" * 64)):
        delivery = NewsAnalystDelivery(
            as_of_utc_ns=100,
            deadline_ns=200,
            items=(ClassifiedNews(item=req.item, evidence=evidence),),
        )
        assert ('"runtime_sha256":"' + runtime + '"').encode() in delivery.to_bytes()
