# ruff: noqa: INP001 - standalone deploy-test namespace.
"""Closed model-store source controls; no production approval, install or model call."""

import dataclasses
import errno
import hashlib
import os
import stat
import sys
import tempfile
from pathlib import Path
from threading import Event
from types import MappingProxyType
from typing import Any

import pytest

# Direct isolated native fixture uses only this checked repository root.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.deploy import ollama_model_store as store
from tests.unit.deploy import test_verify_ollama_model_bundle as fixture

from trader_domain.clock import ManualClock


def _prepared(
    tmp_path: Path, patch: pytest.MonkeyPatch, *, model: str = "llama3.2:3b"
) -> tuple[fixture.Built, store.ModelBundlePin]:
    constructors = {
        "llama3.2:3b": fixture._built,
        "qwen3.5:2b-q4_K_M": fixture._qwen_built,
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


@pytest.mark.parametrize("model", ["llama3.2:3b", "qwen3.5:2b-q4_K_M", fixture.DISTILLED])
def test_all_three_reviewed_model_names_accept_only_their_explicit_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, model: str
) -> None:
    _, pin = _prepared(tmp_path, monkeypatch, model=model)
    assert store._approved(model, pin) == pin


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


def _native_roots(tmp_path: Path, patch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    # The actual uid0 Linux gate owns this supplemental install scope.
    assert os.geteuid() == 0, "run this owned scope in the explicit native root leg"
    target, quarantine = tmp_path / "models", tmp_path / "quarantine"
    target.mkdir(mode=0o700)
    quarantine.mkdir(mode=0o700)
    os.chown(target, 1109, 1109)
    patch.setattr(store, "_STORE_ROOT", target)
    patch.setattr(store, "_STAGE_ROOT", quarantine)
    return target, quarantine


def _native_manifest_published_after_all_verified_blobs_and_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, model: str
) -> None:
    built, pin = _prepared(tmp_path, monkeypatch, model=model)
    target, quarantine = _native_roots(tmp_path, monkeypatch)
    calls: list[str] = []
    real_link = os.link

    def linked(src: str, dst: str, **kwargs: Any) -> None:
        calls.append(dst)
        real_link(src, dst, **kwargs)

    monkeypatch.setattr(os, "link", linked)
    fd = os.open(built.bundle, os.O_RDONLY)
    try:
        receipt = store.install_model_bundle(
            fd, model=pin.model, expected=pin, clock=_clock(), deadline_monotonic_ns=100
        )
        assert receipt.loaded is False
        assert receipt.executed is False
        assert receipt.installed_layout_measured is True
        expected = {
            name.removeprefix("artifact/"): payload
            for name, payload in built.members()
            if name != "manifest.json"
        }
        assert (
            calls[-1]
            == {
                "llama3.2:3b": "3b",
                "qwen3.5:2b-q4_K_M": "2b-q4_K_M",
                fixture.DISTILLED: "Q4_K_M",
            }[model]
        )
        for name, raw in expected.items():
            path = target / name
            assert path.read_bytes() == raw
            info = path.stat()
            assert (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_nlink) == (
                1109,
                1109,
                0o600,
                1,
            )
        assert list(quarantine.iterdir()) == []
        calls.clear()
        again = store.install_model_bundle(
            fd, model=pin.model, expected=pin, clock=_clock(), deadline_monotonic_ns=100
        )
        assert calls == []
        assert again.new_blobs == ()
        assert len(again.existing_blobs) == len(built.contents())
    finally:
        os.close(fd)


def _native_foreign_lease_refuses_without_modifying_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built, pin = _prepared(tmp_path, monkeypatch)
    target, quarantine = _native_roots(tmp_path, monkeypatch)
    lease = quarantine / "store.lease"
    lease.mkdir(mode=0o700)
    marker = lease / "operation.json"
    marker.write_bytes(b'{"state":"IN_PROGRESS","token":"foreign"}\n')
    before = marker.read_bytes()
    fd = os.open(built.bundle, os.O_RDONLY)
    try:
        with pytest.raises(store.ModelStoreError) as caught_error:
            store.install_model_bundle(
                fd, model=pin.model, expected=pin, clock=_clock(), deadline_monotonic_ns=100
            )
        assert caught_error.value.code == "STORE_BUSY"
        assert marker.read_bytes() == before
        assert list(target.iterdir()) == []
        assert list(quarantine.iterdir()) == [lease]
        # Only this fixture's owner releases its synthetic lease before an explicit retry.
        marker.unlink()
        lease.rmdir()
        receipt = store.install_model_bundle(
            fd, model=pin.model, expected=pin, clock=_clock(), deadline_monotonic_ns=100
        )
        assert receipt.manifest_state == "VERIFIED"
        assert list(quarantine.iterdir()) == []
    finally:
        os.close(fd)


def _native_cross_filesystem_link_failure_never_publishes_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built, pin = _prepared(tmp_path, monkeypatch)
    target, _ = _native_roots(tmp_path, monkeypatch)

    def cross_device(*_args: Any, **_kwargs: Any) -> None:
        raise OSError(errno.EXDEV, "controlled")

    monkeypatch.setattr(os, "link", cross_device)
    fd = os.open(built.bundle, os.O_RDONLY)
    try:
        with pytest.raises(store.ModelStoreError) as error:
            store.install_model_bundle(
                fd, model=pin.model, expected=pin, clock=_clock(), deadline_monotonic_ns=100
            )
        assert error.value.code == "IO"
        assert isinstance(error.value.__cause__, OSError)
        assert not (target / "manifests/registry.ollama.ai/library/llama3.2/3b").exists()
    finally:
        os.close(fd)


def _native_manifest_fsync_failure_retains_visible_manifest_as_debt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built, pin = _prepared(tmp_path, monkeypatch)
    target, _ = _native_roots(tmp_path, monkeypatch)
    real_sync = os.fsync
    manifest = target / "manifests/registry.ollama.ai/library/llama3.2/3b"
    fired = False

    def fail_after_manifest(fd: int) -> None:
        nonlocal fired
        if manifest.exists() and not fired:
            fired = True
            raise OSError(errno.EIO, "controlled")
        real_sync(fd)

    monkeypatch.setattr(os, "fsync", fail_after_manifest)
    fd = os.open(built.bundle, os.O_RDONLY)
    try:
        with pytest.raises(store.ModelStoreError) as error:
            store.install_model_bundle(
                fd, model=pin.model, expected=pin, clock=_clock(), deadline_monotonic_ns=100
            )
        assert error.value.code == "IO"
        assert error.value.publication_state == "MANIFEST_VISIBLE_DURABILITY_UNKNOWN"
        assert manifest.read_bytes() == built.vendor
        assert "manifests/registry.ollama.ai/library/llama3.2/3b" in error.value.residue
        assert "STORE_LEASE_RETAINED" in error.value.residue
        lease = tmp_path / "quarantine" / "store.lease"
        assert (lease / "operation.json").is_file()
    finally:
        os.close(fd)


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


def _native_cancellation_in_stream_never_publishes_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built, pin = _prepared(tmp_path, monkeypatch)
    target, quarantine = _native_roots(tmp_path, monkeypatch)
    cancelled = Event()
    original = store._QuarantineSink.write

    def cancel_on_chunk(sink: store._QuarantineSink, data: memoryview) -> None:
        cancelled.set()
        original(sink, data)

    monkeypatch.setattr(store._QuarantineSink, "write", cancel_on_chunk)
    fd = os.open(built.bundle, os.O_RDONLY)
    try:
        with pytest.raises(store.ModelStoreError) as caught_error:
            store.install_model_bundle(
                fd,
                model=pin.model,
                expected=pin,
                clock=_clock(),
                deadline_monotonic_ns=100,
                cancelled=cancelled,
            )
        assert caught_error.value.code == "CANCELLED"
        assert not (target / "manifests/registry.ollama.ai/library/llama3.2/3b").exists()
        assert list(quarantine.iterdir()) == []
    finally:
        os.close(fd)


def _native_cancellation_after_durable_manifest_returns_completed_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built, pin = _prepared(tmp_path, monkeypatch)
    target, quarantine = _native_roots(tmp_path, monkeypatch)
    manifest = target / "manifests/registry.ollama.ai/library/llama3.2/3b"
    cancelled = Event()
    real_sync = os.fsync

    def cancel_after_sync(fd: int) -> None:
        real_sync(fd)
        if manifest.exists():
            cancelled.set()

    monkeypatch.setattr(os, "fsync", cancel_after_sync)
    fd = os.open(built.bundle, os.O_RDONLY)
    try:
        receipt = store.install_model_bundle(
            fd,
            model=pin.model,
            expected=pin,
            clock=_clock(),
            deadline_monotonic_ns=100,
            cancelled=cancelled,
        )
        assert cancelled.is_set()
        assert receipt.manifest_state == "VERIFIED"
        assert manifest.read_bytes() == built.vendor
        assert list(quarantine.iterdir()) == []
    finally:
        os.close(fd)


def _native_lease_setup_failure_cleans_owned_admission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built, pin = _prepared(tmp_path, monkeypatch)
    target, quarantine = _native_roots(tmp_path, monkeypatch)
    real_sync = os.fsync
    fired = False

    def fail_once(fd: int) -> None:
        nonlocal fired
        if not fired:
            fired = True
            raise OSError(errno.EIO, "controlled lease sync failure")
        real_sync(fd)

    monkeypatch.setattr(os, "fsync", fail_once)
    fd = os.open(built.bundle, os.O_RDONLY)
    try:
        with pytest.raises(store.ModelStoreError) as caught_error:
            store.install_model_bundle(
                fd, model=pin.model, expected=pin, clock=_clock(), deadline_monotonic_ns=100
            )
        assert caught_error.value.code == "IO"
        assert fired
        assert list(target.iterdir()) == []
        assert list(quarantine.iterdir()) == []
    finally:
        os.close(fd)


if __name__ == "__main__":
    if sys.argv[1:] != ["--native-model-store"] or os.geteuid() != 0:
        raise RuntimeError("explicit root --native-model-store required")
    cases: tuple[tuple[Any, str | None], ...] = (
        (_native_manifest_published_after_all_verified_blobs_and_idempotent, "llama3.2:3b"),
        (_native_manifest_published_after_all_verified_blobs_and_idempotent, "qwen3.5:2b-q4_K_M"),
        (_native_manifest_published_after_all_verified_blobs_and_idempotent, fixture.DISTILLED),
        (_native_foreign_lease_refuses_without_modifying_it, None),
        (_native_lease_setup_failure_cleans_owned_admission, None),
        (_native_cross_filesystem_link_failure_never_publishes_manifest, None),
        (_native_manifest_fsync_failure_retains_visible_manifest_as_debt, None),
        (_native_cancellation_in_stream_never_publishes_manifest, None),
        (_native_cancellation_after_durable_manifest_returns_completed_result, None),
    )
    for function, local_model in cases:
        with (
            tempfile.TemporaryDirectory(prefix="model-store-native-", dir="/root") as directory,
            pytest.MonkeyPatch.context() as local_patch,
        ):
            if local_model is None:
                function(Path(directory), local_patch)
            else:
                function(Path(directory), local_patch, local_model)
