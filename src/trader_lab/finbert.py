"""Synchronous local FinBERT inference for a bounded keyless Lab worker.

Core owns its async ClassificationPort prefilter. This module implements only
the verified local model/runtime manifest and CPU inference inside the worker;
it creates no transport, thread, manager, service or network client. Worker
admission, complete dependency locks, resource measurements and native execution
remain integration requirements. It imports typed request/result DATA from L0,
never Core implementation. No model is acquired, installed or enabled here.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from importlib import import_module, metadata
from threading import Lock
from typing import TYPE_CHECKING, Final, Protocol, cast

from trader_domain.canonical_json import canonical_bytes
from trader_domain.news_sentiment import ClassificationRequest, LogitObservation, SentimentModel
from trader_lab.chronos import CPU_TORCH_VERSION, RuntimeWheel

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from contextlib import AbstractContextManager
    from pathlib import Path


_MODEL_FILES: Final = (
    "config.json",
    "model.safetensors",
    "special_tokens_map.json",
    "tokenizer_config.json",
    "vocab.txt",
)
_FAST_MODEL_FILES: Final = (
    "config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
)
_TOKENIZER_FILES: Final = ("special_tokens_map.json", "tokenizer_config.json", "vocab.txt")
_FAST_TOKENIZER_FILES: Final = ("tokenizer.json", "tokenizer_config.json")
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
        if (
            self.name not in (*_MODEL_FILES, "tokenizer.json")
            or type(self.size) is not int
            or self.size <= 0
        ):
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
        names = tuple(row.name for row in self.files)
        if names not in (_MODEL_FILES, _FAST_MODEL_FILES):
            raise ValueError("local manifest must bind an exact supported BERT payload layout")
        if self.files[1].sha256 != self.model.artifact_sha256:
            raise ValueError("local weights differ from sentiment model identity")
        tokenizer_files = _FAST_TOKENIZER_FILES if names == _FAST_MODEL_FILES else _TOKENIZER_FILES
        tokenizer = [
            (row.name, row.size, row.sha256) for row in self.files if row.name in tokenizer_files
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
    """Read only the exact named payload layout; never discover adjacent HF files."""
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
    fast = tuple(pin.name for pin in manifest.files) == _FAST_MODEL_FILES
    if fast:
        # The fast tokenizer owns parsing its exact verified pipeline; no vocabulary is invented.
        _model_json(paths["tokenizer.json"], pins["tokenizer.json"])
        special = {name: options.get(name) for name in _SPECIAL_TOKENS}
    else:
        special = _model_json(paths["special_tokens_map.json"], pins["special_tokens_map.json"])
    known_options = {
        *_SPECIAL_TOKENS,
        "do_lower_case",
        "tokenize_chinese_chars",
        "strip_accents",
        "model_max_length",
        "name_or_path",
    }
    if fast:
        # Saved loader metadata is checked but never forwarded as loading/network authority.
        known_options.update({"backend", "tokenizer_class", "is_local", "local_files_only"})
        if (
            options.get("backend") != "tokenizers"
            or options.get("tokenizer_class") not in ("BertTokenizer", "BertTokenizerFast")
            or any(
                name in options and type(options[name]) is not bool
                for name in ("is_local", "local_files_only")
            )
        ):
            raise ValueError("local tokenizer metadata is inconsistent or unsupported")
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
    # Only these semantic arguments reach either named BERT tokenizer. Its exact file is
    # supplied separately: no model-id fallback, remote loader or neighbouring options.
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

    def __call__(self, **inputs: _CpuTensor) -> _BertOutput: ...


class _BertFactory(Protocol):
    def from_pretrained(
        self, path: None, **kwargs: object
    ) -> tuple[_BertClassifier, dict[str, object]]: ...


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
        if tuple(pin.name for pin in manifest.files) == _FAST_MODEL_FILES:
            tokenizer = cast("Callable[..., _BertTokenizer]", transformers.BertTokenizerFast)
            self._tokenizer = tokenizer(
                tokenizer_file=str(root / "tokenizer.json"), **tokenizer_options
            )
        else:
            tokenizer = cast("Callable[..., _BertTokenizer]", transformers.BertTokenizer)
            self._tokenizer = tokenizer(vocab_file=str(root / "vocab.txt"), **tokenizer_options)
        factory = cast("_BertFactory", transformers.BertForSequenceClassification)
        make_config = cast(
            "Callable[[dict[str, object]], object]", transformers.BertConfig.from_dict
        )
        load_state = cast("Callable[..., object]", safetensors.load_file)
        state = load_state(str(root / "model.safetensors"), device="cpu")
        # No directory is passed for adjacent PEFT discovery. HF handles its known nonpersistent
        # buffers; every real learned-weight omission/mismatch still refuses admission below.
        # The published Prosus metadata has 512 I64 values, but its exact key/load is unproved.
        classifier, information = factory.from_pretrained(
            None,
            config=make_config(config),
            state_dict=state,
            torch_dtype=torch.float32,
            local_files_only=True,
            token=False,
            trust_remote_code=False,
            use_safetensors=True,
            ignore_mismatched_sizes=False,
            output_loading_info=True,
        )
        del state
        if any(
            not isinstance(information.get(name), list) or information[name]
            for name in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs")
        ):
            raise ValueError("BERT weights did not load completely from the named state")
        self._classifier = classifier
        self._classifier.to(device="cpu", dtype=torch.float32)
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
                runtime_sha256=self._runtime_sha256,
                logits=(values[0], values[1], values[2]),
                tokens_used=shape[1],
                truncated=len(full) > self._model.max_positions,
            )
        finally:
            with self._guard:
                self._busy = False
