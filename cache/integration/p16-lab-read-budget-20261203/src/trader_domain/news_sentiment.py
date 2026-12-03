"""FinBERT news/post classification DATA, before the quarantined NEWS_ANALYST input.

LOCAL-BRAINS-ADD-20261201 and AI_AGENT I-2: sentiment is evidence, never a vote, availability,
authority or an order. Raw text stays in the news quarantine. These immutable records and exact
canonical statistics neither acquire nor enable a model. The model licence, lawful assets,
native CPU runtime and the P9 news consumer remain separate integration obligations.

The producer supplies its immutable input cutoff and all unspecified item/wire/selection bounds.
Model token capacity comes from its actual manifest. The existing statistics boundary is 1e-9:
stable Decimal softmax followed by largest-remainder allocation conserves exactly one. Ties use
the manifest's label order, including for the winning label; model families have different maps.
No confidence cutoff, neutral-only rejection or calibrated return probability is introduced.
"""

import hashlib
import re
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Context, Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from typing import Final, Literal

from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_pack import STAT_QUANTUM
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, to_decimal

SENTIMENT_SCHEMA: Final = "news.sentiment.v1"
_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
_REVISION: Final = re.compile(r"[0-9a-f]{40}")
_STAT_UNITS: Final = 1_000_000_000
_ARITHMETIC: Final = Context(prec=4 * DECIMAL_MAX_DIGITS)
_LABEL_COUNT: Final = 3
_BERT_SPECIAL_POSITIONS: Final = 2
_REFERENCE_LOW: Final = 0x21
_REFERENCE_HIGH: Final = 0x7E


class SentimentLabel(StrEnum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"


class NewsFilterStatus(StrEnum):
    CLASSIFIED = "CLASSIFIED"
    DUPLICATE = "DUPLICATE"
    AFTER_CUTOFF = "AFTER_CUTOFF"
    UNSUPPORTED_LANGUAGE = "UNSUPPORTED_LANGUAGE"
    INPUT_BUDGET = "INPUT_BUDGET"
    SELECTION_BUDGET = "SELECTION_BUDGET"
    UNAVAILABLE = "UNAVAILABLE"
    DEADLINE = "DEADLINE"
    CANCELLED = "CANCELLED"
    ERROR = "ERROR"


class SentimentUnavailable(StrEnum):
    LICENCE_UNRESOLVED = "LICENCE_UNRESOLVED"
    ASSET_NOT_ACQUIRED = "ASSET_NOT_ACQUIRED"
    RUNTIME_UNQUALIFIED = "RUNTIME_UNQUALIFIED"
    NO_BACKEND = "NO_BACKEND"


def _time(value: object, name: str) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ValueError(f"{name} must be an int in the native time range")
    return value


def _text(value: object, name: str, *, reference: bool = False) -> str:
    if type(value) is not str or not value or not value.strip() or "\x00" in value:
        raise ValueError(f"{name} must be non-empty text without NUL")
    if reference and (
        value != value.strip()
        or not all(_REFERENCE_LOW <= ord(c) <= _REFERENCE_HIGH for c in value)
    ):
        raise ValueError(f"{name} must be a printable reference")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError(f"{name} must be valid Unicode") from None
    return value


def _digest(value: str, name: str) -> None:
    if type(value) is not str or _DIGEST.fullmatch(value) is None:
        raise ValueError(f"{name} must be a SHA256 digest")


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class NewsItem:
    """Raw source text; publication time is source metadata, receipt owns causal availability."""

    item_id: str
    source_id: str
    text: str
    language: str
    received_utc_ns: int
    published_utc_ns: int | None

    def __post_init__(self) -> None:
        _text(self.item_id, "item_id", reference=True)
        _text(self.source_id, "source_id", reference=True)
        _text(self.text, "text")
        _text(self.language, "language", reference=True)
        _time(self.received_utc_ns, "received_utc_ns")
        if self.published_utc_ns is not None:
            _time(self.published_utc_ns, "published_utc_ns")

    @property
    def content_sha256(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()

    @property
    def identity(self) -> tuple[str, str]:
        """Same source/content, preserving independent sources as separate evidence."""
        return self.source_id, self.content_sha256

    def to_record(self) -> dict[str, object]:
        return {
            "item_id": self.item_id,
            "source_id": self.source_id,
            "text": self.text,
            "language": self.language,
            "received_utc_ns": self.received_utc_ns,
            "published_utc_ns": self.published_utc_ns,
            "content_sha256": self.content_sha256,
        }

    @classmethod
    def from_record(cls, value: object) -> "NewsItem":
        """Read the existing record shape at the untrusted process boundary."""
        row = _worker_record(
            value,
            {
                "item_id",
                "source_id",
                "text",
                "language",
                "received_utc_ns",
                "published_utc_ns",
                "content_sha256",
            },
        )
        published = row["published_utc_ns"]
        item = cls(
            item_id=_text(row["item_id"], "item_id"),
            source_id=_text(row["source_id"], "source_id"),
            text=_text(row["text"], "text"),
            language=_text(row["language"], "language"),
            received_utc_ns=_time(row["received_utc_ns"], "received_utc_ns"),
            published_utc_ns=None if published is None else _time(published, "published_utc_ns"),
        )
        if item.content_sha256 != row["content_sha256"]:
            raise ValueError("wire content digest differs from the decoded news text")
        return item


@dataclass(frozen=True, slots=True, kw_only=True)
class NewsBudget:
    """Explicit caller bounds; TOOL news item/list bounds are supplied by their original owner."""

    max_items: int
    max_history_items: int
    max_item_chars: int
    max_wire_bytes: int
    max_selected_items: int

    def __post_init__(self) -> None:
        for name in ("max_items", "max_history_items", "max_item_chars", "max_wire_bytes"):
            if _time(getattr(self, name), name) == 0:
                raise ValueError(f"{name} must be positive")
        if _time(self.max_selected_items, "max_selected_items") > self.max_items:
            raise ValueError("max_selected_items exceeds max_items")


@dataclass(frozen=True, slots=True, kw_only=True)
class SentimentModel:
    """Concrete immutable artifact coordinates; this record is no licence/runtime admission."""

    model_id: str
    revision: str
    artifact_sha256: str
    tokenizer_sha256: str
    labels: tuple[SentimentLabel, SentimentLabel, SentimentLabel]
    language: str
    max_positions: int

    def __post_init__(self) -> None:
        _text(self.model_id, "model_id", reference=True)
        if type(self.revision) is not str or _REVISION.fullmatch(self.revision) is None:
            raise ValueError("model revision must be an immutable 40-hex revision")
        _digest(self.artifact_sha256, "artifact_sha256")
        _digest(self.tokenizer_sha256, "tokenizer_sha256")
        labels: object = self.labels
        if (
            type(labels) is not tuple
            or len(labels) != _LABEL_COUNT
            or any(type(label) is not SentimentLabel for label in labels)
            or set(labels) != set(SentimentLabel)
        ):
            raise ValueError("model labels must map each sentiment exactly once")
        _text(self.language, "language", reference=True)
        if _time(self.max_positions, "max_positions") < _BERT_SPECIAL_POSITIONS:
            raise ValueError("model max_positions must include its special tokens")

    def to_record(self) -> dict[str, object]:
        return {
            "model_id": self.model_id,
            "revision": self.revision,
            "artifact_sha256": self.artifact_sha256,
            "tokenizer_sha256": self.tokenizer_sha256,
            "labels": self.labels,
            "language": self.language,
            "max_positions": self.max_positions,
        }

    @classmethod
    def from_record(cls, value: object) -> "SentimentModel":
        """Decode the original immutable model coordinates without choosing a variant."""
        row = _worker_record(
            value,
            {
                "model_id",
                "revision",
                "artifact_sha256",
                "tokenizer_sha256",
                "labels",
                "language",
                "max_positions",
            },
        )
        labels = row["labels"]
        if not isinstance(labels, list) or len(labels) != _LABEL_COUNT:
            raise ValueError("wire model labels require their original three-element order")
        return cls(
            model_id=_text(row["model_id"], "model_id"),
            revision=_text(row["revision"], "revision"),
            artifact_sha256=_text(row["artifact_sha256"], "artifact_sha256"),
            tokenizer_sha256=_text(row["tokenizer_sha256"], "tokenizer_sha256"),
            labels=(
                SentimentLabel(_text(labels[0], "label")),
                SentimentLabel(_text(labels[1], "label")),
                SentimentLabel(_text(labels[2], "label")),
            ),
            language=_text(row["language"], "language"),
            max_positions=_time(row["max_positions"], "max_positions"),
        )


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class ClassificationRequest:
    item: NewsItem
    model: SentimentModel
    as_of_utc_ns: int
    deadline_ns: int

    def __post_init__(self) -> None:
        if type(self.item) is not NewsItem or type(self.model) is not SentimentModel:
            raise TypeError("classification needs native item and model DATA")
        _time(self.as_of_utc_ns, "as_of_utc_ns")
        _time(self.deadline_ns, "deadline_ns")
        if self.item.received_utc_ns > self.as_of_utc_ns:
            raise ValueError("news was received after the input cutoff")

    @property
    def request_ref(self) -> str:
        return canonical_sha256(self.to_record())

    def to_record(self) -> dict[str, object]:
        return {
            "item": self.item.to_record(),
            "model": self.model.to_record(),
            "as_of_utc_ns": self.as_of_utc_ns,
            "deadline_ns": self.deadline_ns,
        }

    @classmethod
    def from_record(cls, value: object) -> "ClassificationRequest":
        """Decode the original request, preserving its cutoff and immutable deadline."""
        row = _worker_record(value, {"item", "model", "as_of_utc_ns", "deadline_ns"})
        return cls(
            item=NewsItem.from_record(row["item"]),
            model=SentimentModel.from_record(row["model"]),
            as_of_utc_ns=_time(row["as_of_utc_ns"], "as_of_utc_ns"),
            deadline_ns=_time(row["deadline_ns"], "deadline_ns"),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class LogitObservation:
    """Actual backend answer: logits, model files and the producing runtime manifest.

    ``runtime_sha256`` is the producer's declared verified-manifest identity, not proof of
    installed-provider admission or native runtime qualification.
    """

    request_ref: str
    content_sha256: str
    model_revision: str
    artifact_sha256: str
    tokenizer_sha256: str
    runtime_sha256: str
    logits: tuple[Decimal, Decimal, Decimal]
    tokens_used: int
    truncated: bool

    def __post_init__(self) -> None:
        for name in (
            "request_ref",
            "content_sha256",
            "artifact_sha256",
            "tokenizer_sha256",
            "runtime_sha256",
        ):
            _digest(getattr(self, name), name)
        if type(self.model_revision) is not str or _REVISION.fullmatch(self.model_revision) is None:
            raise ValueError("model revision must be immutable")
        if type(self.logits) is not tuple or len(self.logits) != _LABEL_COUNT:
            raise ValueError("exactly three logits are required")
        for value in self.logits:
            if type(value) is not Decimal or not value.is_finite():
                raise ValueError("logits must be finite native Decimals")
            to_decimal(value)
        if _time(self.tokens_used, "tokens_used") == 0 or type(self.truncated) is not bool:
            raise ValueError("token usage and truncation must be explicit")

    def to_record(self) -> dict[str, object]:
        """Exact existing observation fields; canonical JSON keeps Decimal strings."""
        return {
            "request_ref": self.request_ref,
            "content_sha256": self.content_sha256,
            "model_revision": self.model_revision,
            "artifact_sha256": self.artifact_sha256,
            "tokenizer_sha256": self.tokenizer_sha256,
            "runtime_sha256": self.runtime_sha256,
            "logits": self.logits,
            "tokens_used": self.tokens_used,
            "truncated": self.truncated,
        }

    @classmethod
    def from_record(cls, value: object) -> "LogitObservation":
        row = _worker_record(
            value,
            {
                "request_ref",
                "content_sha256",
                "model_revision",
                "artifact_sha256",
                "tokenizer_sha256",
                "runtime_sha256",
                "logits",
                "tokens_used",
                "truncated",
            },
        )
        logits = row["logits"]
        if not isinstance(logits, list) or len(logits) != _LABEL_COUNT:
            raise ValueError("wire logits require exactly three Decimal strings")
        return cls(
            request_ref=_text(row["request_ref"], "request_ref"),
            content_sha256=_text(row["content_sha256"], "content_sha256"),
            model_revision=_text(row["model_revision"], "model_revision"),
            artifact_sha256=_text(row["artifact_sha256"], "artifact_sha256"),
            tokenizer_sha256=_text(row["tokenizer_sha256"], "tokenizer_sha256"),
            runtime_sha256=_text(row["runtime_sha256"], "runtime_sha256"),
            logits=(
                to_decimal(_text(logits[0], "logit")),
                to_decimal(_text(logits[1], "logit")),
                to_decimal(_text(logits[2], "logit")),
            ),
            tokens_used=_time(row["tokens_used"], "tokens_used"),
            truncated=_worker_bool(row["truncated"]),
        )


def _worker_record(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("worker record requires exactly its existing named fields")
    return {name: value[name] for name in fields}


def _worker_bool(value: object) -> bool:
    if type(value) is not bool:
        raise TypeError("worker boolean must be explicit native DATA")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelWorkerReady:
    """Actual worker declaration; supervisor identity/admission is a separate obligation."""

    model: SentimentModel
    runtime_sha256: str
    worker_uid: int
    worker_pid: int
    max_request_bytes: int
    max_response_bytes: int

    def __post_init__(self) -> None:
        if type(self.model) is not SentimentModel:
            raise TypeError("worker readiness needs the actual loaded model coordinates")
        _digest(self.runtime_sha256, "runtime_sha256")
        for name in ("worker_uid", "worker_pid", "max_request_bytes", "max_response_bytes"):
            if _time(getattr(self, name), name) == 0:
                raise ValueError("worker UID/PID and frame bounds must be positive")

    def to_record(self) -> dict[str, object]:
        return {
            "kind": "news.sentiment.ready.v1",
            "model": self.model.to_record(),
            "runtime_sha256": self.runtime_sha256,
            "worker_uid": self.worker_uid,
            "worker_pid": self.worker_pid,
            "max_request_bytes": self.max_request_bytes,
            "max_response_bytes": self.max_response_bytes,
        }

    @classmethod
    def from_record(cls, value: object) -> "ModelWorkerReady":
        row = _worker_record(
            value,
            {
                "kind",
                "model",
                "runtime_sha256",
                "worker_uid",
                "worker_pid",
                "max_request_bytes",
                "max_response_bytes",
            },
        )
        if row["kind"] != "news.sentiment.ready.v1":
            raise ValueError("worker readiness kind differs")
        return cls(
            model=SentimentModel.from_record(row["model"]),
            runtime_sha256=_text(row["runtime_sha256"], "runtime_sha256"),
            worker_uid=_time(row["worker_uid"], "worker_uid"),
            worker_pid=_time(row["worker_pid"], "worker_pid"),
            max_request_bytes=_time(row["max_request_bytes"], "max_request_bytes"),
            max_response_bytes=_time(row["max_response_bytes"], "max_response_bytes"),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelWorkerFault:
    """Bounded exception kind, without raw text, assets, tracebacks or fabricated logits."""

    request_ref: str | None
    code: str

    def __post_init__(self) -> None:
        if self.request_ref is not None:
            _digest(self.request_ref, "request_ref")
        _text(self.code, "code", reference=True)

    def to_record(self) -> dict[str, object]:
        return {
            "kind": "news.sentiment.error.v1",
            "request_ref": self.request_ref,
            "code": self.code,
        }

    @classmethod
    def from_record(cls, value: object) -> "ModelWorkerFault":
        row = _worker_record(value, {"kind", "request_ref", "code"})
        if row["kind"] != "news.sentiment.error.v1":
            raise ValueError("worker fault kind differs")
        reference = row["request_ref"]
        return cls(
            request_ref=None if reference is None else _text(reference, "request_ref"),
            code=_text(row["code"], "code"),
        )


def model_worker_response_from_record(value: object) -> LogitObservation | ModelWorkerFault:
    """One shared transport decoder, retaining the original observation record shape."""
    if isinstance(value, dict) and value.get("kind") == "news.sentiment.error.v1":
        return ModelWorkerFault.from_record(value)
    return LogitObservation.from_record(value)


def _validate_observation_binding(
    request: ClassificationRequest, observation: LogitObservation
) -> None:
    if type(request) is not ClassificationRequest or type(observation) is not LogitObservation:
        raise TypeError("native classification request and observation are required")
    model, item = request.model, request.item
    if (
        observation.request_ref != request.request_ref
        or observation.content_sha256 != item.content_sha256
        or observation.model_revision != model.revision
        or observation.artifact_sha256 != model.artifact_sha256
        or observation.tokenizer_sha256 != model.tokenizer_sha256
    ):
        raise ValueError("classification observation identity differs")


@dataclass(frozen=True, slots=True, kw_only=True)
class SentimentObservationAudit:
    """Completed backend output, without raw text or any usable-evidence admission.

    Deadline-withheld work is retained separately from SentimentEvidence, delivery and history.
    The actual return times do not replace its immutable original cutoff or request deadline.
    """

    request_ref: str
    item_id: str
    source_id: str
    content_sha256: str
    model: SentimentModel
    as_of_utc_ns: int
    deadline_ns: int
    returned_utc_ns: int
    returned_mono_ns: int
    observation: LogitObservation

    def __post_init__(self) -> None:
        _digest(self.request_ref, "request_ref")
        _digest(self.content_sha256, "content_sha256")
        _text(self.item_id, "item_id", reference=True)
        _text(self.source_id, "source_id", reference=True)
        if type(self.model) is not SentimentModel or type(self.observation) is not LogitObservation:
            raise TypeError("observation audit requires native model and observation DATA")
        for name in ("as_of_utc_ns", "deadline_ns", "returned_utc_ns", "returned_mono_ns"):
            _time(getattr(self, name), name)
        if (
            self.observation.request_ref != self.request_ref
            or self.observation.content_sha256 != self.content_sha256
            or self.observation.model_revision != self.model.revision
            or self.observation.artifact_sha256 != self.model.artifact_sha256
            or self.observation.tokenizer_sha256 != self.model.tokenizer_sha256
        ):
            raise ValueError("observation audit identity differs")


def observation_audit(
    request: ClassificationRequest,
    observation: LogitObservation,
    *,
    returned_utc_ns: int,
    returned_mono_ns: int,
) -> SentimentObservationAudit:
    _validate_observation_binding(request, observation)
    return SentimentObservationAudit(
        request_ref=request.request_ref,
        item_id=request.item.item_id,
        source_id=request.item.source_id,
        content_sha256=request.item.content_sha256,
        model=request.model,
        as_of_utc_ns=request.as_of_utc_ns,
        deadline_ns=request.deadline_ns,
        returned_utc_ns=returned_utc_ns,
        returned_mono_ns=returned_mono_ns,
        observation=observation,
    )


def normalized_sentiment(
    logits: tuple[Decimal, Decimal, Decimal],
    labels: tuple[SentimentLabel, SentimentLabel, SentimentLabel],
) -> tuple[Decimal, Decimal, Decimal]:
    """Stable Decimal softmax, quantized by largest remainder in manifest order.

    The returned values are always positive/negative/neutral, regardless of backend index map.
    This is a deterministic model-class statistic, not a calibrated market probability.
    """
    if type(logits) is not tuple or len(logits) != _LABEL_COUNT:
        raise ValueError("exactly three logits are required")
    supplied_labels: object = labels
    if (
        type(supplied_labels) is not tuple
        or len(supplied_labels) != _LABEL_COUNT
        or any(type(label) is not SentimentLabel for label in supplied_labels)
        or set(supplied_labels) != set(SentimentLabel)
    ):
        raise ValueError("labels must map each sentiment exactly once")
    for value in logits:
        if type(value) is not Decimal or not value.is_finite():
            raise ValueError("logits must be finite native Decimals")
        to_decimal(value)
    with localcontext(_ARITHMETIC):
        high = max(logits)
        weights = [(value - high).exp() for value in logits]
        total = sum(weights, Decimal(0))
        scaled = [weight / total * _STAT_UNITS for weight in weights]
        units = [int(value.to_integral_value(rounding=ROUND_FLOOR)) for value in scaled]
        order = sorted(range(_LABEL_COUNT), key=lambda i: (-(scaled[i] - units[i]), i))
        for index in order[: _STAT_UNITS - sum(units)]:
            units[index] += 1
        probabilities = {label: Decimal(units[i]) * STAT_QUANTUM for i, label in enumerate(labels)}
    return (
        probabilities[SentimentLabel.POSITIVE],
        probabilities[SentimentLabel.NEGATIVE],
        probabilities[SentimentLabel.NEUTRAL],
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SentimentEvidence:
    """No raw text; actual completion times remain separate from the source input cutoff."""

    request_ref: str
    item_id: str
    source_id: str
    content_sha256: str
    model: SentimentModel
    runtime_sha256: str
    as_of_utc_ns: int
    deadline_ns: int
    completed_utc_ns: int
    completed_mono_ns: int
    positive: Decimal
    negative: Decimal
    neutral: Decimal
    label: SentimentLabel
    tokens_used: int
    truncated: bool

    def __post_init__(self) -> None:
        _digest(self.request_ref, "request_ref")
        _digest(self.content_sha256, "content_sha256")
        _digest(self.runtime_sha256, "runtime_sha256")
        _text(self.item_id, "item_id", reference=True)
        _text(self.source_id, "source_id", reference=True)
        if type(self.model) is not SentimentModel or type(self.label) is not SentimentLabel:
            raise TypeError("evidence requires native model and label DATA")
        for name in ("as_of_utc_ns", "deadline_ns", "completed_utc_ns", "completed_mono_ns"):
            _time(getattr(self, name), name)
        if self.completed_mono_ns >= self.deadline_ns:
            raise ValueError("evidence completed at or after its immutable deadline")
        values = (self.positive, self.negative, self.neutral)
        for value in values:
            if type(value) is not Decimal or not value.is_finite() or not 0 <= value <= 1:
                raise ValueError("probabilities must be normalized native 1e-9 Decimals")
            to_decimal(value)
            if (Fraction(value) * _STAT_UNITS).denominator != 1:
                raise ValueError("probabilities must lie on the native 1e-9 grid")
        if sum((Fraction(value) for value in values), Fraction()) != 1:
            raise ValueError("probabilities must sum to one")
        if not 0 < _time(self.tokens_used, "tokens_used") <= self.model.max_positions:
            raise ValueError("token usage exceeds the model capacity")
        if type(self.truncated) is not bool:
            raise ValueError("truncated must be a bool")
        by_label = dict(zip(SentimentLabel, values, strict=True))
        winner = max(self.model.labels, key=lambda label: by_label[label])
        if self.label is not winner:
            raise ValueError("label does not match the manifest-ordered probability maximum")

    @property
    def sentiment_score(self) -> Decimal:
        """Signed class balance, positive minus negative; never a return probability."""
        with localcontext(_ARITHMETIC):
            return self.positive - self.negative

    @property
    def label_confidence(self) -> Decimal:
        """Dominant-label model confidence, distinct from signed sentiment and calibration."""
        return max(self.positive, self.negative, self.neutral)

    def to_record(self) -> dict[str, object]:
        return {
            "schema_id": SENTIMENT_SCHEMA,
            "request_ref": self.request_ref,
            "item_id": self.item_id,
            "source_id": self.source_id,
            "content_sha256": self.content_sha256,
            "model": self.model.to_record(),
            "runtime_sha256": self.runtime_sha256,
            "as_of_utc_ns": self.as_of_utc_ns,
            "completed_utc_ns": self.completed_utc_ns,
            "deadline_ns": self.deadline_ns,
            "completed_mono_ns": self.completed_mono_ns,
            "positive": self.positive,
            "negative": self.negative,
            "neutral": self.neutral,
            "label": self.label,
            "sentiment_score": self.sentiment_score,
            "label_confidence": self.label_confidence,
            "tokens_used": self.tokens_used,
            "truncated": self.truncated,
        }


def classified_evidence(
    request: ClassificationRequest,
    observation: LogitObservation,
    *,
    completed_utc_ns: int,
    completed_mono_ns: int,
) -> SentimentEvidence:
    _validate_observation_binding(request, observation)
    model, item = request.model, request.item
    if _time(completed_mono_ns, "completed_mono_ns") >= request.deadline_ns:
        raise ValueError("classification completed at or after its immutable deadline")
    values = normalized_sentiment(observation.logits, model.labels)
    by_label = dict(zip(SentimentLabel, values, strict=True))
    return SentimentEvidence(
        request_ref=request.request_ref,
        item_id=item.item_id,
        source_id=item.source_id,
        content_sha256=item.content_sha256,
        model=model,
        runtime_sha256=observation.runtime_sha256,
        as_of_utc_ns=request.as_of_utc_ns,
        deadline_ns=request.deadline_ns,
        completed_utc_ns=completed_utc_ns,
        completed_mono_ns=completed_mono_ns,
        positive=values[0],
        negative=values[1],
        neutral=values[2],
        label=max(model.labels, key=lambda label: by_label[label]),
        tokens_used=observation.tokens_used,
        truncated=observation.truncated,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SeenNews:
    source_id: str
    content_sha256: str
    accepted_utc_ns: int

    def __post_init__(self) -> None:
        _text(self.source_id, "source_id", reference=True)
        _digest(self.content_sha256, "content_sha256")
        _time(self.accepted_utc_ns, "accepted_utc_ns")

    @property
    def identity(self) -> tuple[str, str]:
        return self.source_id, self.content_sha256


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class ClassifiedNews:
    item: NewsItem
    evidence: SentimentEvidence

    def __post_init__(self) -> None:
        if type(self.item) is not NewsItem or type(self.evidence) is not SentimentEvidence:
            raise TypeError("classified news requires native item and evidence DATA")
        if (self.item.item_id, *self.item.identity) != (
            self.evidence.item_id,
            self.evidence.source_id,
            self.evidence.content_sha256,
        ):
            raise ValueError("classified text and evidence identity differ")
        if self.item.received_utc_ns > self.evidence.as_of_utc_ns:
            raise ValueError("classified text was received after the evidence cutoff")
        original = ClassificationRequest(
            item=self.item,
            model=self.evidence.model,
            as_of_utc_ns=self.evidence.as_of_utc_ns,
            deadline_ns=self.evidence.deadline_ns,
        )
        if original.request_ref != self.evidence.request_ref:
            raise ValueError("classified text and original request identity differ")


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class NewsAnalystDelivery:
    """Raw-text delivery is explicitly NEWS_ANALYST-only, still untrusted and quarantined.

    The actual P9 role admission and L6 nonce envelope are not implemented by this DATA object.
    No other role can be named here; a structured sch.news projection remains its owner's seam.
    """

    as_of_utc_ns: int
    deadline_ns: int
    items: tuple[ClassifiedNews, ...]
    recipient: Literal["NEWS_ANALYST"] = "NEWS_ANALYST"
    taint: Literal["RAW_TEXT_EXPOSED"] = "RAW_TEXT_EXPOSED"

    def __post_init__(self) -> None:
        _time(self.as_of_utc_ns, "as_of_utc_ns")
        _time(self.deadline_ns, "deadline_ns")
        recipient: object = self.recipient
        taint: object = self.taint
        if recipient != "NEWS_ANALYST" or taint != "RAW_TEXT_EXPOSED":
            raise ValueError("raw sentiment text is NEWS_ANALYST-only untrusted DATA")
        supplied_items: object = self.items
        if type(supplied_items) is not tuple or any(
            type(item) is not ClassifiedNews for item in supplied_items
        ):
            raise TypeError("delivery requires a tuple of classified news")
        if any(item.evidence.as_of_utc_ns != self.as_of_utc_ns for item in self.items):
            raise ValueError("delivery contains another input cutoff")
        if any(item.evidence.deadline_ns != self.deadline_ns for item in self.items):
            raise ValueError("delivery changes an original classification deadline")

    def to_bytes(self) -> bytes:
        return canonical_bytes(
            {
                "recipient": self.recipient,
                "taint": self.taint,
                "as_of_utc_ns": self.as_of_utc_ns,
                "deadline_ns": self.deadline_ns,
                "items": [
                    {"item": item.item.to_record(), "evidence": item.evidence.to_record()}
                    for item in self.items
                ],
            }
        )
