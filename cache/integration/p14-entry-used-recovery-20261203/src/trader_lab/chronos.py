"""Synchronous optional Chronos CPU inference for a bounded keyless Lab worker.

This module creates no thread, service, scheduler, subprocess or network client. The owning
worker must supply its immutable request deadline and Clock, and bound/terminate its session.
A synchronous model call cannot be interrupted here; a completed late result is retained with
LATE status and cannot be used as current evidence. No trading or brain-voting port exists.
Maintained worker dependency admission and its supervised request/result transport remain OPEN.

Real loading requires exact local model/config hashes and caller-qualified runtime wheel pins.
The config hash is mandatory: public metadata alone is not a verified local installation.
Only the known torch/chronos modules are imported, after artifact/runtime verification. There
is no HF/S3 identifier fallback, online download, trust_remote_code or model substitution.
"""

import hashlib
import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Context, Decimal
from importlib import import_module, metadata
from pathlib import Path
from threading import Lock
from typing import Final, Protocol, cast

from trader_domain.canonical_json import canonical_bytes
from trader_domain.chronos_forecast import (
    LIBRARY_SHA256,
    LIBRARY_VERSION,
    MAX_CONTEXT,
    MAX_HORIZON,
    MODEL_BYTES,
    MODEL_ID,
    MODEL_REVISION,
    MODEL_SHA256,
    QUANTILES,
    STAT_QUANTUM,
    ChronosForecast,
    ChronosRequest,
    ForecastOutcome,
    ForecastStatus,
    nonnegative_int,
    sha256_text,
)
from trader_domain.exchange_models import DECIMAL_MAX_EXPONENT

CPU_TORCH_VERSION: Final = "2.9.1+cpu"
RUNTIME_PACKAGES: Final = (
    "chronos-forecasting",
    "torch",
    "transformers",
    "accelerate",
    "numpy",
    "einops",
    "pandas",
    "safetensors",
)
_READ_SIZE: Final = 64 * 1024
_STAT_CONTEXT: Final = Context(prec=80)


@dataclass(frozen=True, slots=True)
class RuntimeWheel:
    """An exact wheel from the caller's qualified, architecture-specific dependency manifest."""

    package: str
    version: str
    sha256: str

    def __post_init__(self) -> None:
        if not self.package or not self.version:
            raise ValueError("runtime wheel needs package and version")
        sha256_text(self.sha256, "wheel.sha256")


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalManifest:
    config_sha256: str
    config_bytes: int
    runtime_wheels: tuple[RuntimeWheel, ...]
    model_sha256: str = MODEL_SHA256
    model_bytes: int = MODEL_BYTES
    model_id: str = MODEL_ID
    model_revision: str = MODEL_REVISION

    def __post_init__(self) -> None:
        sha256_text(self.config_sha256, "config_sha256")
        if type(self.config_bytes) is not int or self.config_bytes <= 0:
            raise ValueError("config_bytes needs the qualified exact local file size")
        if (self.model_id, self.model_revision, self.model_sha256, self.model_bytes) != (
            MODEL_ID,
            MODEL_REVISION,
            MODEL_SHA256,
            MODEL_BYTES,
        ):
            raise ValueError("manifest does not name the pinned official model")
        wheels: object = self.runtime_wheels
        if (
            not isinstance(wheels, tuple)
            or tuple(pin.package for pin in self.runtime_wheels) != RUNTIME_PACKAGES
        ):
            raise ValueError(
                "runtime_wheels must name each required package once in manifest order"
            )
        by_name = {pin.package: pin for pin in self.runtime_wheels}
        if (by_name["chronos-forecasting"].version, by_name["chronos-forecasting"].sha256) != (
            LIBRARY_VERSION,
            LIBRARY_SHA256,
        ) or by_name["torch"].version != CPU_TORCH_VERSION:
            raise ValueError("manifest requires the pinned Chronos package and CPU Torch build")

    def to_record(self) -> dict[str, object]:
        """The exact original runtime SHA input, retaining package row order."""
        return {
            "model_id": self.model_id,
            "revision": self.model_revision,
            "weights_sha256": self.model_sha256,
            "weights_bytes": self.model_bytes,
            "config_sha256": self.config_sha256,
            "config_bytes": self.config_bytes,
            "runtime_wheels": [
                (pin.package, pin.version, pin.sha256) for pin in self.runtime_wheels
            ],
        }

    @classmethod
    def from_record(cls, value: object) -> "LocalManifest":
        if type(value) is not dict or set(value) != {
            "model_id",
            "revision",
            "weights_sha256",
            "weights_bytes",
            "config_sha256",
            "config_bytes",
            "runtime_wheels",
        }:
            raise ValueError("Chronos manifest fields differ from the original identity record")
        row = cast("dict[str, object]", value)
        for name in ("model_id", "revision", "weights_sha256", "config_sha256"):
            if type(row[name]) is not str:
                raise TypeError("manifest identity fields must be native text")
        for name in ("weights_bytes", "config_bytes"):
            if type(row[name]) is not int:
                raise TypeError("manifest sizes must be native integers")
        if type(row["runtime_wheels"]) is not list:
            raise TypeError("manifest wheel rows must be an array")
        wheels = []
        for pin in cast("list[object]", row["runtime_wheels"]):
            if (
                type(pin) is not list
                or len(pin) != len(RuntimeWheel.__dataclass_fields__)
                or any(type(item) is not str for item in pin)
            ):
                raise ValueError("wheel row must retain three native text fields")
            wheels.append(RuntimeWheel(*pin))
        return cls(
            model_id=cast("str", row["model_id"]),
            model_revision=cast("str", row["revision"]),
            model_sha256=cast("str", row["weights_sha256"]),
            model_bytes=cast("int", row["weights_bytes"]),
            config_sha256=cast("str", row["config_sha256"]),
            config_bytes=cast("int", row["config_bytes"]),
            runtime_wheels=tuple(wheels),
        )

    @property
    def sha256(self) -> str:
        return hashlib.sha256(
            canonical_bytes(
                {
                    "model_id": self.model_id,
                    "revision": self.model_revision,
                    "weights_sha256": self.model_sha256,
                    "weights_bytes": self.model_bytes,
                    "config_sha256": self.config_sha256,
                    "config_bytes": self.config_bytes,
                    "runtime_wheels": [
                        (pin.package, pin.version, pin.sha256) for pin in self.runtime_wheels
                    ],
                }
            )
        ).hexdigest()


def _verified_file(root: Path, name: str, size: int, digest: str) -> Path:
    path = root / name
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        raise ValueError(f"local model file is missing, redirected or has wrong size: {name}")
    actual = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(_READ_SIZE), b""):
            actual.update(block)
    if actual.hexdigest() != digest:
        raise ValueError(f"local model file hash mismatch: {name}")
    return path


def _verified_artifacts(directory: Path, manifest: LocalManifest) -> tuple[Path, bytes]:
    """Verify only the two named public model files; never inventory/read other local files."""
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("model directory must be an actual local directory")
    root = directory.resolve(strict=True)
    config = _verified_file(root, "config.json", manifest.config_bytes, manifest.config_sha256)
    _verified_file(root, "model.safetensors", manifest.model_bytes, manifest.model_sha256)
    config_bytes = config.read_bytes()
    if (
        len(config_bytes) != manifest.config_bytes
        or hashlib.sha256(config_bytes).hexdigest() != manifest.config_sha256
    ):
        raise ValueError("parsed config bytes differ from the qualified manifest")
    document = json.loads(config_bytes, parse_float=Decimal)
    if not isinstance(document, dict):
        raise TypeError("model config must be a JSON object")
    expected = {
        "context_length": MAX_CONTEXT,
        "prediction_length": MAX_HORIZON,
        "input_patch_size": 16,
        "input_patch_stride": 16,
        "quantiles": list(QUANTILES),
        "use_reg_token": True,
    }
    if (
        document.get("chronos_config") != expected
        or document.get("architectures") != ["ChronosBoltModelForForecasting"]
        or document.get("chronos_pipeline_class") != "ChronosBoltPipeline"
    ):
        raise ValueError("local config is not the pinned Chronos-Bolt Small contract")
    return root, config_bytes


def verify_local_artifacts(directory: Path, manifest: LocalManifest) -> Path:
    """Validate the named public inputs without discovering adjacent model metadata."""
    return _verified_artifacts(directory, manifest)[0]


class Backend(Protocol):
    """Injected numeric inference seam; production uses the verified CpuBackend below."""

    @property
    def runtime_sha256(self) -> str: ...

    def predict(self, request: ChronosRequest) -> object: ...


class _Tensor(Protocol):
    @property
    def shape(self) -> Sequence[int]: ...

    def tolist(self) -> object: ...


class _TensorFactory(Protocol):
    def __call__(self, values: object, **kwargs: object) -> _Tensor: ...


class _Pipeline(Protocol):
    def predict(self, inputs: _Tensor, **kwargs: object) -> _Tensor: ...


class _ConfigurationFactory(Protocol):
    def from_dict(self, document: dict[str, object]) -> object: ...


class _ModelFactory(Protocol):
    def from_pretrained(self, path: None, **kwargs: object) -> tuple[object, dict[str, object]]: ...


class _PipelineFactory(Protocol):
    def __call__(self, *, model: object) -> _Pipeline: ...


class _StateLoader(Protocol):
    def __call__(self, filename: str, *, device: str) -> object: ...


class CpuBackend:
    """Optional official-library CPU backend, loaded once in its owner's bounded worker.

    No default thread budget is guessed. The caller supplies its measured worker allocation.
    Runtime pins attest the qualified wheelhouse; version checks here detect a changed install,
    and do not pretend to replace the installer's complete transitive hash/license checks.
    """

    def __init__(self, directory: Path, manifest: LocalManifest, *, threads: int) -> None:
        if type(threads) is not int or threads < 1:
            raise ValueError("threads needs the caller's positive worker CPU allocation")
        root, config_bytes = _verified_artifacts(directory, manifest)
        for pin in manifest.runtime_wheels:
            if metadata.version(pin.package) != pin.version:
                raise ValueError(f"installed runtime version differs from manifest: {pin.package}")
        torch_module = import_module("torch")
        transformers_module = import_module("transformers")
        chronos_module = import_module("chronos.chronos_bolt")
        safetensors_module = import_module("safetensors.torch")
        set_threads = cast("Callable[[int], None]", torch_module.set_num_threads)
        set_threads(threads)
        self._dtype: object = torch_module.float32
        self._tensor = cast("_TensorFactory", torch_module.tensor)
        configuration = cast("_ConfigurationFactory", transformers_module.T5Config)
        # These are the same verified config bytes, parsed into the upstream JSON numeric
        # types. Passing no directory prevents HF's adjacent PEFT/base-model discovery.
        config = configuration.from_dict(cast("dict[str, object]", json.loads(config_bytes)))
        load_state = cast("_StateLoader", safetensors_module.load_file)
        state = load_state(str(root / "model.safetensors"), device="cpu")
        factory = cast("_ModelFactory", chronos_module.ChronosBoltModelForForecasting)
        model, information = factory.from_pretrained(
            None,
            config=config,
            state_dict=state,
            device_map="cpu",
            torch_dtype=self._dtype,
            local_files_only=True,
            token=False,
            trust_remote_code=False,
            use_safetensors=True,
            output_loading_info=True,
        )
        if any(
            not isinstance(information.get(name), list) or information[name]
            for name in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs")
        ):
            raise ValueError("Chronos weights did not load completely from the named state")
        pipeline = cast("_PipelineFactory", chronos_module.ChronosBoltPipeline)
        self._pipeline = pipeline(model=model)
        self._runtime_sha256 = manifest.sha256

    @property
    def runtime_sha256(self) -> str:
        return self._runtime_sha256

    def predict(self, request: ChronosRequest) -> object:
        indices = [float(value) for value in request.scaled_context]
        if any(not math.isfinite(value) or value <= 0 for value in indices):
            raise ValueError("price-index conversion is not finite and positive")
        tensor = self._tensor([indices], dtype=self._dtype, device="cpu")
        # Float64 conversion can still overflow/underflow at the actual float32 boundary.
        _positive_finite_input(tensor.tolist(), len(indices))
        result = self._pipeline.predict(
            tensor,
            prediction_length=request.horizon,
            limit_prediction_length=True,
        )
        if tuple(result.shape) != (1, len(QUANTILES), request.horizon):
            raise ValueError("backend tensor shape differs from1x9xhorizon")
        return result.tolist()


def _sequence(value: object, length: int, name: str) -> Sequence[object]:
    if not isinstance(value, list | tuple) or len(value) != length:
        raise ValueError(f"{name} has the wrong shape")
    return value


def _number(value: object) -> Decimal:
    if type(value) not in (int, float, Decimal):
        raise ValueError("backend values must be numeric, never bool or text")
    result = value if isinstance(value, Decimal) else Decimal(str(value))
    if not result.is_finite() or result <= 0 or abs(result.adjusted()) > DECIMAL_MAX_EXPONENT:
        raise ValueError("backend price-index values must be finite, positive and bounded")
    return result


def _positive_finite_input(value: object, length: int) -> None:
    (row,) = _sequence(value, 1, "input batch")
    for item in _sequence(row, length, "input observations"):
        # Input ratios may exceed the output statistic bounds, but float32 must retain them.
        if (
            type(item) not in (float, int)
            or not math.isfinite(cast("float", item))
            or cast("float", item) <= 0
        ):
            raise ValueError("float32 price-index conversion overflowed or underflowed")


def parse_forecast(request: ChronosRequest, runtime_sha256: str, raw: object) -> ChronosForecast:
    (batch,) = _sequence(raw, 1, "forecast batch")
    quantiles = _sequence(batch, len(QUANTILES), "forecast quantiles")
    values = tuple(
        tuple(
            _STAT_CONTEXT.subtract(_number(item), Decimal(1)).quantize(
                STAT_QUANTUM,
                context=_STAT_CONTEXT,
            )
            for item in _sequence(row, request.horizon, "forecast horizon")
        )
        for row in quantiles
    )
    return ChronosForecast(request=request, runtime_sha256=runtime_sha256, move_quantiles=values)


class ChronosAdapter:
    """One non-overlapping inference owner; locks protect ownership, never backend I/O/work."""

    def __init__(self, backend: Backend) -> None:
        sha256_text(backend.runtime_sha256, "runtime_sha256")
        self._backend = backend
        self._guard = Lock()
        self._busy = False

    def predict(
        self, request: ChronosRequest, *, monotonic_ns: Callable[[], int]
    ) -> ForecastOutcome:
        start = nonnegative_int(monotonic_ns(), "monotonic_ns")
        if start >= request.deadline_monotonic_ns:
            return ForecastOutcome(
                status=ForecastStatus.EXPIRED,
                request=request,
                observed_monotonic_ns=start,
                forecast=None,
            )
        with self._guard:
            if self._busy:
                raise RuntimeError("ChronosAdapter already owns an in-flight request")
            self._busy = True
        try:
            dispatch = nonnegative_int(monotonic_ns(), "monotonic_ns")
            if dispatch < start:
                raise ValueError("monotonic clock moved backwards")
            if dispatch >= request.deadline_monotonic_ns:
                return ForecastOutcome(
                    status=ForecastStatus.EXPIRED,
                    request=request,
                    observed_monotonic_ns=dispatch,
                    forecast=None,
                )
            raw = self._backend.predict(request)
            forecast = parse_forecast(request, self._backend.runtime_sha256, raw)
            end = nonnegative_int(monotonic_ns(), "monotonic_ns")
            if end < dispatch:
                raise ValueError("monotonic clock moved backwards")
            return ForecastOutcome(
                status=ForecastStatus.READY
                if end < request.deadline_monotonic_ns
                else ForecastStatus.LATE,
                request=request,
                observed_monotonic_ns=end,
                forecast=forecast,
            )
        finally:
            with self._guard:
                self._busy = False
