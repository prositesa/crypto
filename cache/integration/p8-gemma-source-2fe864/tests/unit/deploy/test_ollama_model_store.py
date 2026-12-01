# ruff: noqa: INP001 - standalone deploy-test namespace.
"""Model-store unit controls; nine root transactions live in the closed native helper."""

import dataclasses
import hashlib
import os
from pathlib import Path
from threading import Event
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

import pytest
from scripts.deploy import ollama_model_store as store
from tests.unit.deploy import test_verify_ollama_model_bundle as fixture

from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable


def _prepared(
    tmp_path: Path, patch: pytest.MonkeyPatch, *, model: str = "llama3.2:3b"
) -> tuple[fixture.Built, store.ModelBundlePin]:
    constructors: dict[str, Callable[[Path, pytest.MonkeyPatch], fixture.Built]] = {
        "llama3.2:3b": fixture._built,
        "gemma4:e4b": fixture._gemma_built,
        fixture.DISTILLED: fixture._build_distilled,
    }
    built = constructors[model](tmp_path, patch)
    pin = store.ModelBundlePin(
        model,
        built.bundle.stat().st_size,
        hashlib.sha256(built.bundle.read_bytes()).hexdigest(),
        len(built.tar),
        hashlib.sha256(built.tar).hexdigest(),
        len(built.vendor),
        hashlib.sha256(built.vendor).hexdigest(),
    )
    patch.setattr(store, "_APPROVED_MODEL_BUNDLES", MappingProxyType({pin.model: pin}))
    return built, pin


def _clock() -> ManualClock:
    return ManualClock(1, start_monotonic_ns=1)


def test_real_approval_table_empty_and_unapproved_row_refuses_before_io(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert dict(store._APPROVED_MODEL_BUNDLES) == {}
    assert str(store._STORE_ROOT) == "/data/ollama/models"
    assert str(store._STAGE_ROOT) == "/data/brain/model-staging"
    assert store._OWNER == store._GROUP == 1109
    assert store._DIRECTORY_MODE == 0o700
    assert store._FILE_MODE == 0o600
    pin = store.ModelBundlePin("llama3.2:3b", 1, "a" * 64, 1, "b" * 64, 1, "c" * 64)

    def no_open(*_args: Any, **_kwargs: Any) -> int:
        pytest.fail("unapproved input reached filesystem")

    monkeypatch.setattr(os, "open", no_open)
    with pytest.raises(store.ModelStoreError) as caught_error:
        store.install_model_bundle(
            -1, model="llama3.2:3b", expected=pin, clock=_clock(), deadline_monotonic_ns=100
        )
    assert caught_error.value.code == "MODEL_NOT_APPROVED"


@pytest.mark.parametrize("model", ["llama3.2:3b", "gemma4:e4b", fixture.DISTILLED])
def test_all_three_reviewed_model_names_accept_only_their_explicit_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, model: str
) -> None:
    _, pin = _prepared(tmp_path, monkeypatch, model=model)
    assert store._approved(model, pin) == pin


def test_gemma_large_limits_come_only_from_exact_trusted_row_not_caller(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Synthetic approval/boundary DATA only; no multi-GiB file or measured bundle claim."""
    pin = store.ModelBundlePin(
        "gemma4:e4b",
        4 * 1024**3 + 1,
        "a" * 64,
        10 * 1024**3,
        "b" * 64,
        1552,
        "dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c",
    )
    assert store._MAX_BUNDLE == store._MAX_TAR == 3 * 1024**3
    with pytest.raises(store.ModelStoreError) as caught:
        store._approved(pin.model, pin)
    assert caught.value.code == "MODEL_NOT_APPROVED"
    monkeypatch.setattr(store, "_APPROVED_MODEL_BUNDLES", MappingProxyType({pin.model: pin}))
    assert store._approved(pin.model, pin) == pin
    changed = dataclasses.replace(pin, tar_bytes=pin.tar_bytes + 10240)
    with pytest.raises(store.ModelStoreError) as caught:
        store._approved(pin.model, changed)
    assert caught.value.code == "MODEL_NOT_APPROVED"


@pytest.mark.parametrize(
    ("field", "value"), [("bundle_bytes", 2**63), ("tar_bytes", 2**63), ("tar_bytes", 10241)]
)
def test_gemma_trusted_row_still_requires_integer_and_tar_record_framing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: int,
) -> None:
    _, pin = _prepared(tmp_path, monkeypatch, model="gemma4:e4b")
    changes: dict[str, Any] = {field: value}
    malformed = dataclasses.replace(pin, **changes)
    monkeypatch.setattr(store, "_APPROVED_MODEL_BUNDLES", {pin.model: malformed})
    with pytest.raises(store.ModelStoreError) as caught:
        store._approved(pin.model, malformed)
    assert caught.value.code == "MODEL_PIN"


def test_llama_retains_three_gib_bound_and_qwen2b_is_not_currently_approved(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, pin = _prepared(tmp_path, monkeypatch)
    oversized = dataclasses.replace(pin, tar_bytes=3 * 1024**3 + 1)
    monkeypatch.setattr(store, "_APPROVED_MODEL_BUNDLES", {pin.model: oversized})
    with pytest.raises(store.ModelStoreError) as caught:
        store._approved(pin.model, oversized)
    assert caught.value.code == "MODEL_PIN"
    retired = dataclasses.replace(pin, model="qwen3.5:2b-q4_K_M")
    monkeypatch.setattr(store, "_APPROVED_MODEL_BUNDLES", {retired.model: retired})
    with pytest.raises(store.ModelStoreError) as caught:
        store._approved(retired.model, retired)
    assert caught.value.code == "MODEL_NOT_APPROVED"


@pytest.mark.parametrize(
    ("field", "value"), [("bundle_bytes", True), ("tar_sha256", "bad"), ("model", "other")]
)
def test_malformed_pin_refuses_before_io(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str, value: object
) -> None:
    _, pin = _prepared(tmp_path, monkeypatch)
    changes: dict[str, Any] = {field: value}
    changed = dataclasses.replace(pin, **changes)
    with pytest.raises(store.ModelStoreError) as caught_error:
        store.install_model_bundle(
            -1, model=pin.model, expected=changed, clock=_clock(), deadline_monotonic_ns=100
        )
    assert caught_error.value.code == "MODEL_PIN"


@pytest.mark.parametrize("mode", [os.O_WRONLY, os.O_RDWR])
def test_source_requires_read_only_descriptor_and_keeps_caller_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: int
) -> None:
    built, pin = _prepared(tmp_path, monkeypatch)
    fd = os.open(built.bundle, mode)
    run = store._Run()
    try:
        with pytest.raises(store.ModelStoreError) as caught_error:
            store._source(fd, pin, run)
        assert caught_error.value.code == "SOURCE"
        os.fstat(fd)
    finally:
        store._retire(run, None)
        os.close(fd)


def test_source_rejects_hardlinks_before_staging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built, pin = _prepared(tmp_path, monkeypatch)
    os.link(built.bundle, tmp_path / "second-link")
    fd = os.open(built.bundle, os.O_RDONLY)
    run = store._Run()
    try:
        with pytest.raises(store.ModelStoreError) as caught_error:
            store._source(fd, pin, run)
        assert caught_error.value.code == "SOURCE"
    finally:
        store._retire(run, None)
        os.close(fd)


def test_original_deadline_and_cancellation_refuse_without_renewal() -> None:
    clock = _clock()
    deadline = store._Deadline(clock, 3, None)
    clock.advance_ns(2)
    with pytest.raises(store.ModelStoreError) as caught_error:
        deadline.check()
    assert caught_error.value.code == "DEADLINE"
    cancelled = Event()
    cancelled.set()
    with pytest.raises(store.ModelStoreError) as caught_error:
        store._Deadline(_clock(), 100, cancelled)
    assert caught_error.value.code == "CANCELLED"


def test_primary_base_exception_keeps_publication_debt_without_replacement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pin = store.ModelBundlePin("llama3.2:3b", 1, "a" * 64, 1, "b" * 64, 1, "c" * 64)
    primary = KeyboardInterrupt("original interruption")

    def admitted(_model: object, _expected: object) -> store.ModelBundlePin:
        return pin

    def interrupted(
        _fd: int, _pin: store.ModelBundlePin, _deadline: store._Deadline, run: store._Run
    ) -> store.ModelStoreReceipt:
        run.attempted.append("manifests/registry.ollama.ai/library/llama3.2/3b")
        run.publication_state = "MANIFEST_VISIBLE_DURABILITY_UNKNOWN"
        raise primary

    monkeypatch.setattr(store, "_approved", admitted)
    monkeypatch.setattr(store, "_install", interrupted)
    with pytest.raises(KeyboardInterrupt) as caught:
        store.install_model_bundle(
            -1, model=pin.model, expected=pin, clock=_clock(), deadline_monotonic_ns=100
        )
    assert caught.value is primary
    assert "MODEL_STORE_PUBLICATION_STATE:MANIFEST_VISIBLE_DURABILITY_UNKNOWN" in primary.__notes__
    assert (
        "MODEL_STORE_PUBLISHED_OR_ATTEMPTED:manifests/registry.ollama.ai/library/llama3.2/3b"
        in primary.__notes__
    )


def test_cleanup_close_failure_preserves_primary_and_records_debt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    primary = store.ModelStoreError("WRITE")
    run = store._Run(descriptors=[321])

    def close_failure(_fd: int) -> None:
        raise KeyboardInterrupt("controlled close")

    monkeypatch.setattr(os, "close", close_failure)
    store._retire(run, primary)
    assert primary.code == "WRITE"
    assert primary.residue == ("FD_CLOSE_UNKNOWN",)
