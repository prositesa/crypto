"""Bounded local FinBERT prefilter before any NEWS_ANALYST raw-text delivery.

This is the actual injected-port DATA pipeline: causal selection, same-source content dedupe,
classification, strict model/request binding and a NEWS_ANALYST-only quarantined delivery.
Neither an unavailable classifier nor an unsupported language becomes fake-neutral evidence.
No provider catalogue, availability counter, vote, brain pack or order path is imported.

The backend is owned by one prefilter. Its classify/retire transport remains the lawful,
qualified supervised CPU worker's responsibility. CpuBackend supplies synchronous local inference
inside that worker; no model downloader or inference thread is provided. retire confirms that
request work and pipes have ended before reuse. Its absolute
cleanup deadline is supplied by the caller, never invented or extended. Cancellation shields that
bounded retirement, preserves completed results, and exposes cleanup failures without reuse.
Actual model/runtime admission and the P9 role/nonce consumer remain OPEN.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import dataclass, replace
from decimal import Decimal
from importlib import import_module, metadata
from threading import Lock
from typing import TYPE_CHECKING, Final, Literal, Protocol, cast

from trader.intel.chronos import CPU_TORCH_VERSION, RuntimeWheel
from trader_domain.brain_ids import MAX_INT64
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S
from trader_domain.news_sentiment import (
    ClassificationRequest,
    ClassifiedNews,
    LogitObservation,
    NewsAnalystDelivery,
    NewsBudget,
    NewsFilterStatus,
    NewsItem,
    SeenNews,
    SentimentEvidence,
    SentimentModel,
    SentimentObservationAudit,
    SentimentUnavailable,
    classified_evidence,
    observation_audit,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from contextlib import AbstractContextManager
    from pathlib import Path

    from trader_domain.clock import Clock

_MODEL_FILES: Final = (
    "config.json",
    "model.safetensors",
    "special_tokens_map.json",
    "tokenizer_config.json",
    "vocab.txt",
)
_TOKENIZER_FILES: Final = ("special_tokens_map.json", "tokenizer_config.json", "vocab.txt")
_SPECIAL_TOKENS: Final = ("unk_token", "sep_token", "pad_token", "cls_token", "mask_token")
_CPU_PACKAGES: Final = frozenset({"torch", "transformers", "safetensors", "tokenizers"})
_MODEL_READ_SIZE: Final = 64 * 1024
_SHA256_HEX_LENGTH: Final = 64
_BERT_INPUT_RANK: Final = 2
_BERT_LABEL_COUNT: Final = 3


@dataclass(frozen=True, slots=True)
class SentimentFile:
    name: str
    size: int
    sha256: str

    def __post_init__(self) -> None:
        if self.name not in _MODEL_FILES or type(self.size) is not int or self.size <= 0:
            raise ValueError("sentiment file must name an exact positive local model payload")
        if type(self.sha256) is not str or len(self.sha256) != _SHA256_HEX_LENGTH:
            raise ValueError("sentiment file needs a SHA256 digest")
        if any(char not in "0123456789abcdef" for char in self.sha256):
            raise ValueError("sentiment file needs a SHA256 digest")


@dataclass(frozen=True, slots=True, kw_only=True)
class SentimentLocalManifest:
    """Caller-qualified lawful assets, not a licence, acquisition or runtime admission.

    Reuse the existing CPU wheel-pin DATA from Chronos. Its installer still owns complete
    transitive wheel/license verification; matching installed versions does not prove hashes.
    """

    model: SentimentModel
    files: tuple[SentimentFile, ...]
    runtime_wheels: tuple[RuntimeWheel, ...]

    def __post_init__(self) -> None:
        if type(self.model) is not SentimentModel or self.model.language.casefold() != "en":
            raise ValueError("local FinBERT manifest requires the explicit English model DATA")
        if type(self.files) is not tuple or any(
            type(row) is not SentimentFile for row in self.files
        ):
            raise TypeError("local model files must be native file-pin DATA")
        if tuple(row.name for row in self.files) != _MODEL_FILES:
            raise ValueError("local manifest must bind the five BERT payload files in order")
        if self.files[1].sha256 != self.model.artifact_sha256:
            raise ValueError("local weights differ from sentiment model identity")
        tokenizer = [
            (row.name, row.size, row.sha256) for row in self.files if row.name in _TOKENIZER_FILES
        ]
        if hashlib.sha256(canonical_bytes(tokenizer)).hexdigest() != self.model.tokenizer_sha256:
            raise ValueError("local tokenizer manifest differs from sentiment model identity")
        if type(self.runtime_wheels) is not tuple or any(
            type(row) is not RuntimeWheel for row in self.runtime_wheels
        ):
            raise TypeError("qualified runtime wheel-pin DATA is required")
        names = tuple(row.package for row in self.runtime_wheels)
        if len(set(names)) != len(names) or not set(names) >= _CPU_PACKAGES:
            raise ValueError("runtime manifest needs unique CPU classifier dependency pins")
        if next(row.version for row in self.runtime_wheels if row.package == "torch") != (
            CPU_TORCH_VERSION
        ):
            raise ValueError("local classifier requires the existing qualified CPU Torch build")

    @property
    def sha256(self) -> str:
        return hashlib.sha256(
            canonical_bytes(
                {
                    "model": self.model.to_record(),
                    "files": [(row.name, row.size, row.sha256) for row in self.files],
                    "runtime_wheels": [
                        (row.package, row.version, row.sha256) for row in self.runtime_wheels
                    ],
                }
            )
        ).hexdigest()


def _sentiment_file(root: Path, pin: SentimentFile) -> Path:
    path = root / pin.name
    if path.is_symlink() or not path.is_file() or path.stat().st_size != pin.size:
        raise ValueError(f"local sentiment file is missing, redirected or wrong size: {pin.name}")
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(_MODEL_READ_SIZE), b""):
            digest.update(block)
    if digest.hexdigest() != pin.sha256:
        raise ValueError(f"local sentiment file hash mismatch: {pin.name}")
    return path


def _model_json(path: Path, pin: SentimentFile) -> dict[str, object]:
    raw = path.read_bytes()
    if len(raw) != pin.size or hashlib.sha256(raw).hexdigest() != pin.sha256:
        raise ValueError(f"parsed sentiment bytes differ from manifest: {pin.name}")
    document = json.loads(raw)
    if not isinstance(document, dict):
        raise TypeError(f"sentiment metadata must be a JSON object: {pin.name}")
    return document


def verify_sentiment_artifacts(
    directory: Path, manifest: SentimentLocalManifest
) -> tuple[Path, dict[str, object], dict[str, object]]:
    """Only read the five named public asset files; tokenizer reads no adjacent HF files."""
    if type(manifest) is not SentimentLocalManifest:
        raise TypeError("native local sentiment manifest required")
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("sentiment model directory must be an actual local directory")
    root = directory.resolve(strict=True)
    paths = {pin.name: _sentiment_file(root, pin) for pin in manifest.files}
    pins = {pin.name: pin for pin in manifest.files}
    config = _model_json(paths["config.json"], pins["config.json"])
    model = manifest.model
    label_ids = config.get("label2id")
    if (
        config.get("architectures") != ["BertForSequenceClassification"]
        or config.get("model_type") != "bert"
        or type(config.get("max_position_embeddings")) is not int
        or config["max_position_embeddings"] != model.max_positions
        or config.get("id2label") != {str(i): label.value for i, label in enumerate(model.labels)}
        or type(label_ids) is not dict
        or any(type(value) is not int for value in label_ids.values())
        or config.get("label2id") != {label.value: i for i, label in enumerate(model.labels)}
    ):
        raise ValueError("local BERT config differs from sentiment capacity or label map")
    options = _model_json(paths["tokenizer_config.json"], pins["tokenizer_config.json"])
    special = _model_json(paths["special_tokens_map.json"], pins["special_tokens_map.json"])
    known_options = {
        *_SPECIAL_TOKENS,
        "do_lower_case",
        "tokenize_chinese_chars",
        "strip_accents",
        "model_max_length",
        "name_or_path",
    }
    if (
        not set(options) <= known_options
        or set(special) != set(_SPECIAL_TOKENS)
        or type(options.get("do_lower_case")) is not bool
        or type(options.get("tokenize_chinese_chars")) is not bool
        or "strip_accents" not in options
        or (options["strip_accents"] is not None and type(options["strip_accents"]) is not bool)
        or type(options.get("model_max_length")) is not int
        or options["model_max_length"] != model.max_positions
        or any(type(special.get(name)) is not str or not special[name] for name in _SPECIAL_TOKENS)
        or any(name in options and options[name] != special[name] for name in _SPECIAL_TOKENS)
    ):
        raise ValueError("local tokenizer metadata is inconsistent or unsupported")
    # Construct BERT directly from these exact inputs: no tokenizer.json/added-token file,
    # model-id fallback, remote-code loader or unverified neighbouring tokenization options.
    tokenizer_options = {
        name: options[name] for name in ("do_lower_case", "tokenize_chinese_chars", "strip_accents")
    }
    tokenizer_options.update({name: special[name] for name in _SPECIAL_TOKENS})
    tokenizer_options["model_max_length"] = model.max_positions
    return root, tokenizer_options, config


class _CpuTensor(Protocol):
    @property
    def shape(self) -> Sequence[int]: ...

    def tolist(self) -> object: ...


class _BertTokenizer(Protocol):
    def encode(self, text: str, **kwargs: object) -> list[int]: ...

    def __call__(self, text: str, **kwargs: object) -> Mapping[str, _CpuTensor]: ...


class _BertOutput(Protocol):
    @property
    def logits(self) -> _CpuTensor: ...


class _BertClassifier(Protocol):
    def to(self, **kwargs: object) -> object: ...

    def eval(self) -> object: ...

    def load_state_dict(self, state: object, *, strict: bool) -> object: ...

    def __call__(self, **inputs: _CpuTensor) -> _BertOutput: ...


class _BertFactory(Protocol):
    def __call__(self, config: object) -> _BertClassifier: ...


class CpuBackend:
    """Optional synchronous local-only engine for an existing supervised keyless worker.

    It implements actual Torch/Transformers inference, not ClassificationPort transport. The
    owner must invoke it inside its bounded worker and compose classify/retire IPC separately;
    the current generation-only BrainRunner session cannot already carry this request. Never
    invoke synchronous inference on Core's event loop. No thread/process/service is created.
    The worker owns cancellation/termination; a returned late observation remains auditable by
    the prefilter under its unchanged deadline. Licence/acquisition/native proof remain OPEN.
    """

    def __init__(self, directory: Path, manifest: SentimentLocalManifest, *, threads: int) -> None:
        if type(threads) is not int or threads <= 0:
            raise ValueError("threads needs the caller's measured positive worker allocation")
        root, tokenizer_options, config = verify_sentiment_artifacts(directory, manifest)
        for pin in manifest.runtime_wheels:
            if metadata.version(pin.package) != pin.version:
                raise ValueError(f"installed classifier runtime differs: {pin.package}")
        torch = import_module("torch")
        transformers = import_module("transformers")
        safetensors = import_module("safetensors.torch")
        cast("Callable[[int], None]", torch.set_num_threads)(threads)
        self._inference = cast("Callable[[], AbstractContextManager[object]]", torch.inference_mode)
        tokenizer = cast("Callable[..., _BertTokenizer]", transformers.BertTokenizer)
        self._tokenizer = tokenizer(vocab_file=str(root / "vocab.txt"), **tokenizer_options)
        factory = cast("_BertFactory", transformers.BertForSequenceClassification)
        make_config = cast(
            "Callable[[dict[str, object]], object]", transformers.BertConfig.from_dict
        )
        self._classifier = factory(make_config(config))
        self._classifier.to(device="cpu", dtype=torch.float32)
        load_state = cast("Callable[..., object]", safetensors.load_file)
        state = load_state(str(root / "model.safetensors"), device="cpu")
        # Exact state load avoids from_pretrained's optional adjacent PEFT discovery/redirect.
        # Every model parameter is required; no random/missing head or downloaded fallback.
        self._classifier.load_state_dict(state, strict=True)
        del state
        self._classifier.eval()
        self._model, self._runtime_sha256 = manifest.model, manifest.sha256
        self._guard, self._busy = Lock(), False

    @property
    def runtime_sha256(self) -> str:
        return self._runtime_sha256

    def classify(self, request: ClassificationRequest) -> LogitObservation:
        if type(request) is not ClassificationRequest or request.model != self._model:
            raise ValueError("CPU classification request differs from its loaded model")
        with self._guard:
            if self._busy:
                raise RuntimeError("CPU classifier already owns an in-flight request")
            self._busy = True
        try:
            full = self._tokenizer.encode(
                request.item.text, add_special_tokens=True, truncation=False
            )
            if type(full) is not list or any(type(value) is not int or value < 0 for value in full):
                raise ValueError("BERT tokenizer did not return native token ids")
            encoded = self._tokenizer(
                request.item.text,
                add_special_tokens=True,
                truncation=True,
                max_length=self._model.max_positions,
                padding=False,
                return_tensors="pt",
            )
            shape = tuple(encoded["input_ids"].shape)
            if (
                len(shape) != _BERT_INPUT_RANK
                or shape[0] != 1
                or type(shape[1]) is not int
                or shape[1] <= 0
                or shape[1] != min(len(full), self._model.max_positions)
            ):
                raise ValueError("BERT tokenizer returned an inconsistent bounded input shape")
            with self._inference():
                output = self._classifier(**encoded)
            if tuple(output.logits.shape) != (1, _BERT_LABEL_COUNT):
                raise ValueError("BERT classifier did not return one three-logit row")
            raw = output.logits.tolist()
            if not isinstance(raw, list) or len(raw) != 1:
                raise ValueError("BERT logits have the wrong batch shape")
            row = raw[0]
            if not isinstance(row, list) or len(row) != _BERT_LABEL_COUNT:
                raise ValueError("BERT logits have the wrong class shape")
            if any(type(value) not in (int, float, Decimal) for value in row):
                raise ValueError("BERT logits must be native finite numbers")
            values = [Decimal(str(value)) for value in row]
            return LogitObservation(
                request_ref=request.request_ref,
                content_sha256=request.item.content_sha256,
                model_revision=self._model.revision,
                artifact_sha256=self._model.artifact_sha256,
                tokenizer_sha256=self._model.tokenizer_sha256,
                logits=(values[0], values[1], values[2]),
                tokens_used=shape[1],
                truncated=len(full) > self._model.max_positions,
            )
        finally:
            with self._guard:
                self._busy = False


class ClassificationPort(Protocol):
    async def classify(self, request: ClassificationRequest) -> LogitObservation:
        """One original request under request.deadline_ns; no unbounded native thread."""
        ...

    async def retire(self, request_ref: str, *, deadline_ns: int) -> None:
        """Finish this request's supervised work and pipes, including after cancellation.

        Successful return confirms retirement, not merely a requested cancellation. The
        implementation must obey the unchanged deadline and remain cancellation-cooperative.
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class NewsFilterDecision:
    item_id: str
    source_id: str
    content_sha256: str
    status: NewsFilterStatus
    unavailable_reason: SentimentUnavailable | None = None


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class NewsFilterBatch:
    """Completed DATA survives cancellation/failure; pending raw text stays quarantined."""

    state: Literal["COMPLETE", "DEADLINE", "CANCELLED", "FAILED"]
    delivery: NewsAnalystDelivery
    decisions: tuple[NewsFilterDecision, ...]
    completed: tuple[SentimentEvidence, ...]
    late_observations: tuple[SentimentObservationAudit, ...]
    accepted: tuple[SeenNews, ...]
    pending: tuple[NewsItem, ...]


class NewsFilterError(RuntimeError):
    def __init__(
        self,
        partial: NewsFilterBatch,
        error: BaseException | None,
        retirement_error: BaseException | None,
    ) -> None:
        super().__init__(
            "news classifier failed; completed DATA retained; original errors attached"
        )
        self.partial, self.error, self.retirement_error = partial, error, retirement_error


class NewsFilterCancelledError(asyncio.CancelledError):
    def __init__(
        self, partial: NewsFilterBatch, retirement_error: BaseException | None = None
    ) -> None:
        super().__init__("news classifier cancelled; completed DATA retained")
        self.partial, self.retirement_error = partial, retirement_error


@dataclass(frozen=True, slots=True)
class _Attempt:
    evidence: SentimentEvidence | None
    late_observation: SentimentObservationAudit | None
    error: BaseException | None
    retirement_error: BaseException | None
    cancelled: bool
    deadline: bool


def _native_time(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ValueError("news time/deadline must be an int in the native range")
    return value


def _decision(
    item: NewsItem, status: NewsFilterStatus, unavailable: SentimentUnavailable | None = None
) -> NewsFilterDecision:
    return NewsFilterDecision(
        item_id=item.item_id,
        source_id=item.source_id,
        content_sha256=item.content_sha256,
        status=status,
        unavailable_reason=unavailable,
    )


class NewsSentimentPrefilter:
    """One caller-owned classification port, explicit budgets and no hidden history or locks."""

    def __init__(
        self,
        backend: ClassificationPort | None,
        model: SentimentModel | None,
        clock: Clock,
        *,
        budget: NewsBudget,
        unavailable_reason: SentimentUnavailable | None = None,
    ) -> None:
        if type(budget) is not NewsBudget:
            raise TypeError("an explicit native NewsBudget is required")
        if model is not None and type(model) is not SentimentModel:
            raise TypeError("a native sentiment model is required")
        if unavailable_reason is not None and type(unavailable_reason) is not SentimentUnavailable:
            raise TypeError("unavailable reason must be closed DATA")
        self._backend, self._model, self._clock, self._budget = backend, model, clock, budget
        self._unavailable = unavailable_reason
        if self._unavailable is None:
            if backend is None:
                self._unavailable = SentimentUnavailable.NO_BACKEND
            elif model is None:
                self._unavailable = SentimentUnavailable.ASSET_NOT_ACQUIRED
        self._active = False
        self._retirement_failed = False

    def _now(self) -> int:
        return _native_time(self._clock.monotonic_ns())

    async def _retire(
        self, request: ClassificationRequest, cleanup_deadline_ns: int
    ) -> tuple[bool, BaseException | None]:
        backend = self._backend
        if backend is None:
            raise RuntimeError("actual classifier backend is unavailable")

        async def bounded() -> None:
            remaining = cleanup_deadline_ns - self._now()
            if remaining <= 0:
                raise TimeoutError("original news retirement deadline expired")
            async with asyncio.timeout(remaining / NS_PER_S):
                await backend.retire(request.request_ref, deadline_ns=cleanup_deadline_ns)
            if self._now() >= cleanup_deadline_ns:
                raise TimeoutError("news retirement completed after its original deadline")

        task = asyncio.create_task(bounded())
        cancelled = False
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                cancelled = True
            except Exception:  # noqa: BLE001 - observe the owned task's original error below.
                break  # The original retirement error is observed below.
        try:
            task.result()
        except BaseException as error:  # noqa: BLE001 - retain cancellation and all cleanup failures.
            self._retirement_failed = True
            return cancelled, error
        return cancelled, None

    async def _classify(self, request: ClassificationRequest, cleanup_deadline_ns: int) -> _Attempt:
        backend = self._backend
        if backend is None:
            raise RuntimeError("actual classifier backend is unavailable")
        evidence: SentimentEvidence | None = None
        late_observation: SentimentObservationAudit | None = None
        error: BaseException | None = None
        cancelled = deadline = False
        remaining = request.deadline_ns - self._now()
        if remaining <= 0:
            return _Attempt(
                evidence=None,
                late_observation=None,
                error=None,
                retirement_error=None,
                cancelled=False,
                deadline=True,
            )
        boundary = asyncio.timeout(remaining / NS_PER_S)
        owner = asyncio.current_task()
        if owner is None:
            raise RuntimeError("news classification requires its owning async task")
        cancellations = owner.cancelling()
        try:
            async with boundary:
                observation = await backend.classify(request)
            # Timeout removes its own cancellation on exit. A backend may validly return a
            # just-completed result while swallowing caller cancellation; the batch must stop.
            cancelled = owner.cancelling() > cancellations
            returned_mono = self._now()
            returned_utc = _native_time(self._clock.now_utc_ns())
            audit = observation_audit(
                request,
                observation,
                returned_utc_ns=returned_utc,
                returned_mono_ns=returned_mono,
            )
            if boundary.expired() or returned_mono >= request.deadline_ns:
                late_observation = audit
                deadline = True
            else:
                evidence = classified_evidence(
                    request,
                    observation,
                    completed_utc_ns=returned_utc,
                    completed_mono_ns=returned_mono,
                )
                # Conversion/validation also finishes under the original request deadline.
                completed = self._now()
                if completed >= request.deadline_ns:
                    late_observation = audit
                    evidence, deadline = None, True
                else:
                    evidence = replace(
                        evidence,
                        completed_mono_ns=completed,
                        completed_utc_ns=_native_time(self._clock.now_utc_ns()),
                    )
        except asyncio.CancelledError as fault:
            error, cancelled = fault, True
        except TimeoutError as fault:
            if boundary.expired():
                deadline = True
            else:
                error = fault
        except BaseException as fault:  # noqa: BLE001 - retire before exposing the original failure.
            error = fault
        retirement_cancelled, retirement_error = await self._retire(request, cleanup_deadline_ns)
        return _Attempt(
            evidence,
            late_observation,
            error,
            retirement_error,
            cancelled or retirement_cancelled,
            deadline,
        )

    async def process(  # noqa: C901, PLR0912, PLR0915 - one bounded ordered batch
        self,
        items: Sequence[NewsItem],
        *,
        as_of_utc_ns: int,
        deadline_ns: int,
        cleanup_deadline_ns: int,
        seen: Sequence[SeenNews] = (),
    ) -> NewsFilterBatch:
        """Classify then select; return only a typed NEWS_ANALYST raw-text delivery.

        Preserve caller order, retain neutral items, and dedupe same-source identical content.
        Previously accepted history from after this cutoff cannot alter a historical replay.
        Cleanup failure refuses reuse; cancellation/failure exposes immutable completed results.
        The actual consumer must still recheck this delivery's unchanged deadline and I-2 role.
        """
        if self._active or self._retirement_failed:
            raise RuntimeError("news classifier is busy or its retirement is unproven")
        _native_time(as_of_utc_ns)
        _native_time(deadline_ns)
        if _native_time(cleanup_deadline_ns) < deadline_ns:
            raise ValueError("cleanup deadline cannot precede the original request deadline")
        if len(items) > self._budget.max_items or len(seen) > self._budget.max_history_items:
            raise ValueError("news batch/history exceeds its caller item budget")
        if any(type(item) is not NewsItem for item in items) or any(
            type(row) is not SeenNews for row in seen
        ):
            raise TypeError("news items/history must be native DATA")
        source = tuple(items)
        known = {row.identity for row in seen if row.accepted_utc_ns <= as_of_utc_ns}
        decisions: list[NewsFilterDecision] = []
        selected: list[ClassifiedNews] = []
        completed: list[SentimentEvidence] = []
        late_observations: list[SentimentObservationAudit] = []
        accepted: list[SeenNews] = []

        def batch(
            state: Literal["COMPLETE", "DEADLINE", "CANCELLED", "FAILED"],
            pending: tuple[NewsItem, ...],
        ) -> NewsFilterBatch:
            return NewsFilterBatch(
                state=state,
                delivery=NewsAnalystDelivery(
                    as_of_utc_ns=as_of_utc_ns, deadline_ns=deadline_ns, items=tuple(selected)
                ),
                decisions=tuple(decisions),
                completed=tuple(completed),
                late_observations=tuple(late_observations),
                accepted=tuple(accepted),
                pending=pending,
            )

        self._active = True
        try:
            for index, item in enumerate(source):
                if self._now() >= deadline_ns:
                    return batch("DEADLINE", source[index:])
                if item.received_utc_ns > as_of_utc_ns:
                    decisions.append(_decision(item, NewsFilterStatus.AFTER_CUTOFF))
                    continue
                if item.identity in known:
                    decisions.append(_decision(item, NewsFilterStatus.DUPLICATE))
                    continue
                if len(item.text) > self._budget.max_item_chars:
                    decisions.append(_decision(item, NewsFilterStatus.INPUT_BUDGET))
                    continue
                if self._unavailable is not None:
                    decisions.append(
                        _decision(item, NewsFilterStatus.UNAVAILABLE, self._unavailable)
                    )
                    continue
                model = self._model
                if model is None:
                    raise RuntimeError("actual classifier model is unavailable")
                if item.language.split("-", 1)[0].casefold() != model.language.casefold():
                    decisions.append(_decision(item, NewsFilterStatus.UNSUPPORTED_LANGUAGE))
                    continue
                if len(selected) >= self._budget.max_selected_items:
                    decisions.append(_decision(item, NewsFilterStatus.SELECTION_BUDGET))
                    continue
                request = ClassificationRequest(
                    item=item,
                    model=model,
                    as_of_utc_ns=as_of_utc_ns,
                    deadline_ns=deadline_ns,
                )
                if len(canonical_bytes(request.to_record())) > self._budget.max_wire_bytes:
                    decisions.append(_decision(item, NewsFilterStatus.INPUT_BUDGET))
                    continue
                attempt = await self._classify(request, cleanup_deadline_ns)
                if attempt.late_observation is not None:
                    late_observations.append(attempt.late_observation)
                if attempt.evidence is not None:
                    result = attempt.evidence
                    completed.append(result)
                    candidate = ClassifiedNews(item=item, evidence=result)
                    delivery = NewsAnalystDelivery(
                        as_of_utc_ns=as_of_utc_ns,
                        deadline_ns=deadline_ns,
                        items=(*selected, candidate),
                    )
                    if len(delivery.to_bytes()) > self._budget.max_wire_bytes:
                        decisions.append(_decision(item, NewsFilterStatus.SELECTION_BUDGET))
                    else:
                        selected.append(candidate)
                        known.add(item.identity)
                        accepted.append(
                            SeenNews(
                                source_id=item.source_id,
                                content_sha256=item.content_sha256,
                                accepted_utc_ns=result.completed_utc_ns,
                            )
                        )
                        decisions.append(_decision(item, NewsFilterStatus.CLASSIFIED))
                else:
                    status = NewsFilterStatus.ERROR
                    if attempt.cancelled:
                        status = NewsFilterStatus.CANCELLED
                    elif attempt.deadline:
                        status = NewsFilterStatus.DEADLINE
                    decisions.append(_decision(item, status))
                pending = source[index + 1 :]
                if attempt.cancelled:
                    raise NewsFilterCancelledError(
                        batch("CANCELLED", pending), attempt.retirement_error
                    ) from attempt.error
                if attempt.error is not None or attempt.retirement_error is not None:
                    raise NewsFilterError(
                        batch("FAILED", pending), attempt.error, attempt.retirement_error
                    ) from (
                        attempt.error if attempt.error is not None else attempt.retirement_error
                    )
                if attempt.deadline:
                    return batch("DEADLINE", pending)
            return batch("COMPLETE", ())
        finally:
            self._active = False
