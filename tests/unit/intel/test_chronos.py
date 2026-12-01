"""Injected inference/deadline and optional offline CPU loader controls; Linux pending.

These tests load no package, model weight, network endpoint or real credential. The small file
hash tests exercise actual file integrity; loader tests separately inject the artifact/runtime
seams to check the exact upstream offline arguments without a190MB synthetic weight file.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from importlib import metadata
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Final, cast

import pytest

from tests.unit.domain.test_chronos_forecast import request
from trader.intel import chronos
from trader.intel.chronos import (
    CPU_TORCH_VERSION,
    RUNTIME_PACKAGES,
    ChronosAdapter,
    CpuBackend,
    LocalManifest,
    RuntimeWheel,
    parse_forecast,
    verify_local_artifacts,
)
from trader_domain.chronos_forecast import (
    LIBRARY_SHA256,
    LIBRARY_VERSION,
    MODEL_BYTES,
    MODEL_SHA256,
    ChronosRequest,
    ForecastStatus,
)

RUNTIME: Final = "a" * 64


def raw(horizon: int = 2) -> list[list[list[float]]]:
    return [[[1 + index / 100] * horizon for index in range(1, 10)]]


class FakeBackend:
    runtime_sha256 = RUNTIME

    def __init__(self) -> None:
        self.calls: list[ChronosRequest] = []
        self.action: Callable[[], object] = raw

    def predict(self, item: ChronosRequest) -> object:
        self.calls.append(item)
        return self.action()


def ticks(*values: int) -> Callable[[], int]:
    return iter(values).__next__


def test_fake_backend_outputs_are_decimal_data_bound_to_the_causal_request() -> None:
    backend = FakeBackend()
    item = request()
    result = ChronosAdapter(backend).predict(item, monotonic_ns=ticks(1, 2, 3))
    assert result.status is ForecastStatus.READY
    assert backend.calls == [item]
    assert result.forecast is not None
    assert result.forecast.move_quantiles == tuple(
        (Decimal(index) / 100,) * 2 for index in range(1, 10)
    )
    assert result.forecast.request.input_sha256 == item.input_sha256


def test_expired_requests_never_call_backend_and_dispatch_rechecks_the_original_deadline() -> None:
    backend = FakeBackend()
    adapter = ChronosAdapter(backend)
    assert adapter.predict(request(), monotonic_ns=ticks(100)).status is ForecastStatus.EXPIRED
    assert adapter.predict(request(), monotonic_ns=ticks(99, 100)).status is ForecastStatus.EXPIRED
    assert not backend.calls


def test_late_completion_is_retained_with_its_original_deadline() -> None:
    result = ChronosAdapter(FakeBackend()).predict(request(), monotonic_ns=ticks(1, 2, 100))
    assert result.status is ForecastStatus.LATE
    assert result.forecast is not None
    assert result.forecast.request.deadline_monotonic_ns == 100


@pytest.mark.parametrize(
    "output",
    [
        [],
        raw(3),
        [raw()[0][:8]],
        [raw()[0], raw()[0]],
        [[[float("nan")] * 2] * 9],
        [[[float("inf")] * 2] * 9],
        [[[True] * 2] * 9],
        [[[0] * 2] * 9],
        [[["1.1"] * 2] * 9],
    ],
)
def test_bad_shape_and_nonfinite_or_non_numeric_outputs_are_not_repaired(output: object) -> None:
    with pytest.raises(ValueError, match=r"shape|numeric|finite"):
        parse_forecast(request(), RUNTIME, output)


def test_crossing_output_is_visible_and_never_silently_sorted() -> None:
    output = raw()
    output[0].reverse()
    with pytest.raises(ValueError, match=r"crossing"):
        parse_forecast(request(), RUNTIME, output)


def test_backend_failure_and_overlap_release_ownership_without_hiding_errors() -> None:
    backend = FakeBackend()
    adapter = ChronosAdapter(backend)

    def fail() -> object:
        raise ArithmeticError("model failure")

    backend.action = fail
    with pytest.raises(ArithmeticError, match=r"model failure"):
        adapter.predict(request(), monotonic_ns=ticks(1, 2))

    def overlap() -> object:
        adapter.predict(request(), monotonic_ns=ticks(3))
        return raw()

    backend.action = overlap
    with pytest.raises(RuntimeError, match=r"in-flight"):
        adapter.predict(request(), monotonic_ns=ticks(1, 2))
    backend.action = raw
    assert adapter.predict(request(), monotonic_ns=ticks(1, 2, 3)).status is ForecastStatus.READY


def test_monotonic_reversal_is_visible_and_does_not_make_a_ready_result() -> None:
    with pytest.raises(ValueError, match=r"backwards"):
        ChronosAdapter(FakeBackend()).predict(request(), monotonic_ns=ticks(2, 1))


def manifest() -> LocalManifest:
    versions = {"chronos-forecasting": LIBRARY_VERSION, "torch": CPU_TORCH_VERSION}
    return LocalManifest(
        config_sha256="b" * 64,
        config_bytes=1120,
        runtime_wheels=tuple(
            RuntimeWheel(
                name,
                versions.get(name, "test-qualified-version"),
                LIBRARY_SHA256 if name == "chronos-forecasting" else "c" * 64,
            )
            for name in RUNTIME_PACKAGES
        ),
    )


def test_manifest_requires_qualified_config_and_exact_model_cpu_package_pins() -> None:
    item = manifest()
    assert len(item.sha256) == 64
    assert replace(item).sha256 == item.sha256
    with pytest.raises(ValueError, match=r"SHA-256"):
        replace(item, config_sha256="")
    with pytest.raises(ValueError, match=r"official model"):
        replace(item, model_sha256="d" * 64)
    with pytest.raises(ValueError, match=r"CPU Torch"):
        replace(
            item,
            runtime_wheels=tuple(
                replace(pin, version="2.9.1") if pin.package == "torch" else pin
                for pin in item.runtime_wheels
            ),
        )


def test_actual_public_file_hash_size_and_symlink_checks(tmp_path: Path) -> None:
    contents = b"small public fixture"
    path = tmp_path / "config.json"
    path.write_bytes(contents)
    digest = hashlib.sha256(contents).hexdigest()
    assert chronos._verified_file(tmp_path, path.name, len(contents), digest) == path
    with pytest.raises(ValueError, match=r"wrong size"):
        chronos._verified_file(tmp_path, path.name, len(contents) + 1, digest)
    with pytest.raises(ValueError, match=r"hash mismatch"):
        chronos._verified_file(tmp_path, path.name, len(contents), "d" * 64)
    link = tmp_path / "model.safetensors"
    link.symlink_to(path)
    with pytest.raises(ValueError, match=r"redirected"):
        chronos._verified_file(tmp_path, link.name, len(contents), digest)


def test_local_config_contract_is_checked_after_named_artifact_verification(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = tmp_path / "config.json"
    document = {
        "architectures": ["ChronosBoltModelForForecasting"],
        "chronos_pipeline_class": "ChronosBoltPipeline",
        "chronos_config": {
            "context_length": 2048,
            "prediction_length": 64,
            "input_patch_size": 16,
            "input_patch_stride": 16,
            "quantiles": [index / 10 for index in range(1, 10)],
            "use_reg_token": True,
        },
    }
    config.write_text(json.dumps(document), encoding="utf-8")
    config_bytes = config.read_bytes()
    item = replace(
        manifest(),
        config_sha256=hashlib.sha256(config_bytes).hexdigest(),
        config_bytes=len(config_bytes),
    )
    calls: list[tuple[str, int, str]] = []

    def verified(root: Path, name: str, size: int, digest: str) -> Path:
        calls.append((name, size, digest))
        return root / name

    monkeypatch.setattr(chronos, "_verified_file", verified)
    assert verify_local_artifacts(tmp_path, item) == tmp_path.resolve()
    assert calls == [
        ("config.json", len(config_bytes), item.config_sha256),
        ("model.safetensors", MODEL_BYTES, MODEL_SHA256),
    ]
    document["chronos_config"] = {}
    config.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError, match=r"parsed config bytes"):
        verify_local_artifacts(tmp_path, item)


class Tensor:
    def __init__(self, values: object, shape: tuple[int, ...]) -> None:
        self.values = values
        self.shape = shape

    def tolist(self) -> object:
        return self.values


@pytest.mark.parametrize(
    "bad_information", [None, "missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs"]
)
def test_optional_loader_uses_explicit_verified_config_and_state_without_directory_discovery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    bad_information: str | None,
) -> None:
    item = manifest()
    calls: list[tuple[object, object]] = []
    dtype = object()
    configuration, state, loaded_model = object(), object(), object()
    # Adjacent metadata must not participate in the model/config/state selection.
    (tmp_path / "adapter_config.json").write_text(
        '{"base_model_name_or_path":"unrelated-local-model"}', encoding="utf-8"
    )

    class Config:
        @staticmethod
        def from_dict(document: dict[str, object]) -> object:
            assert document == {"model_type": "t5"}
            return configuration

    def load_state(filename: str, *, device: str) -> object:
        calls.append(("state", (filename, device)))
        return state

    class Pipeline:
        def __init__(self, *, model: object) -> None:
            assert model is loaded_model

        def predict(self, inputs: object, **kwargs: object) -> Tensor:
            calls.append(("predict", kwargs))
            assert isinstance(inputs, Tensor)
            return Tensor(raw(), (1, 9, 2))

    class Factory:
        @staticmethod
        def from_pretrained(path: None, **kwargs: object) -> tuple[object, dict[str, object]]:
            assert path is None
            calls.append((path, kwargs))
            information: dict[str, object] = {
                "missing_keys": [],
                "unexpected_keys": [],
                "mismatched_keys": [],
                "error_msgs": [],
            }
            if bad_information is not None:
                information[bad_information] = ["unloaded-or-extra-weight"]
            return loaded_model, information

    def tensor(values: object, **kwargs: object) -> Tensor:
        calls.append(("tensor", kwargs))
        return Tensor(values, (1, 3))

    def threads(value: int) -> None:
        calls.append(("threads", value))

    def module(name: str) -> ModuleType:
        calls.append(("import", name))
        modules = {
            "torch": SimpleNamespace(float32=dtype, tensor=tensor, set_num_threads=threads),
            "transformers": SimpleNamespace(T5Config=Config),
            "chronos.chronos_bolt": SimpleNamespace(
                ChronosBoltModelForForecasting=Factory, ChronosBoltPipeline=Pipeline
            ),
            "safetensors.torch": SimpleNamespace(load_file=load_state),
        }
        return cast("ModuleType", modules[name])

    monkeypatch.setattr(
        chronos,
        "_verified_artifacts",
        lambda directory, _: (directory.resolve(), b'{"model_type":"t5"}'),
    )
    monkeypatch.setattr(
        metadata,
        "version",
        lambda package: next(pin.version for pin in item.runtime_wheels if pin.package == package),
    )
    monkeypatch.setattr(chronos, "import_module", module)
    if bad_information is not None:
        with pytest.raises(ValueError, match=r"did not load completely"):
            CpuBackend(tmp_path, item, threads=2)
        return
    backend = CpuBackend(tmp_path, item, threads=2)
    assert backend.runtime_sha256 == item.sha256
    assert (
        None,
        {
            "config": configuration,
            "state_dict": state,
            "device_map": "cpu",
            "torch_dtype": dtype,
            "local_files_only": True,
            "token": False,
            "trust_remote_code": False,
            "use_safetensors": True,
            "output_loading_info": True,
        },
    ) in calls
    assert ("state", (str(tmp_path.resolve() / "model.safetensors"), "cpu")) in calls
    assert ("threads", 2) in calls
    assert backend.predict(request()) == raw()
    assert ("predict", {"prediction_length": 2, "limit_prediction_length": True}) in calls


def test_missing_local_directory_cannot_fall_back_to_hub_or_import_runtime(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(_: str) -> ModuleType:
        pytest.fail("runtime imported before local artifacts were verified")

    monkeypatch.setattr(chronos, "import_module", forbidden)
    with pytest.raises(ValueError, match=r"actual local directory"):
        CpuBackend(tmp_path / "amazon" / "chronos-bolt-small", manifest(), threads=1)


@pytest.mark.parametrize("value", [float("inf"), float("nan"), 0.0])
def test_actual_float32_input_boundary_rejects_overflow_or_underflow(value: float) -> None:
    with pytest.raises(ValueError, match=r"overflowed|underflowed"):
        chronos._positive_finite_input([[value]], 1)
