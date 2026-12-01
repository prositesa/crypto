"""Nine fixed P8 synthetic filesystem transactions, for the official native Root case.

All three synthetic bundles pass the actual builder and streaming verifier. No
provider program, model inference, release approval, credential or cached venv is
used. The only native effects are under one owned root-private temporary tree.
"""

from __future__ import annotations

import dataclasses
import errno
import gzip
import hashlib
import json
import os
import stat
import struct
import sys
import tempfile
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from types import MappingProxyType, ModuleType
from typing import TYPE_CHECKING, Any, Final, Self

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping
    from types import TracebackType

CASE: Final = "ollama-model-store"
FORMAT: Final = "linux-gate.root-control.ollama-model-store.v1"
_PRIVATE_MODE: Final = 0o700
SOURCE_NAMES: Final = (
    "scripts/linux_ollama_model_store_control.py",
    "scripts/deploy/build_ollama_model_bundle.py",
    "scripts/deploy/verify_ollama_model_bundle.py",
    "scripts/deploy/ollama_model_store.py",
)
TRANSACTIONS: Final = (
    "llama-install-idempotent",
    "gemma-install-idempotent",
    "distilled-install-idempotent",
    "foreign-lease-refusal-retry",
    "lease-sync-failure-cleanup",
    "cross-device-refusal",
    "manifest-sync-failure-retains-debt",
    "stream-cancellation-cleanup",
    "post-commit-cancellation-result",
)
_MODELS: Final = (
    "llama3.2:3b",
    "gemma4:e4b",
    "hf.co/mradermacher/DeepSeek-V4-Pro-Qwen3.5-4B-GGUF:Q4_K_M",
)
_MANIFESTS: Final = (
    "manifests/registry.ollama.ai/library/llama3.2/3b",
    "manifests/registry.ollama.ai/library/gemma4/e4b",
    "manifests/hf.co/mradermacher/DeepSeek-V4-Pro-Qwen3.5-4B-GGUF/Q4_K_M",
)
_CONFIG_TYPE: Final = "application/vnd.docker.container.image.v1+json"
_MANIFEST_TYPE: Final = "application/vnd.docker.distribution.manifest.v2+json"
_MODEL_TYPE: Final = "application/vnd.ollama.image.model"
_PROJECTOR_TYPE: Final = "application/vnd.ollama.image.projector"
_DRAFT_TYPE: Final = "application/vnd.ollama.image.draft"
_TEMPLATE_TYPE: Final = "application/vnd.ollama.image.template"
_LICENSE_TYPE: Final = "application/vnd.ollama.image.license"
_PARAMS_TYPE: Final = "application/vnd.ollama.image.params"


class ModelStoreControlError(ValueError):
    """A fixed synthetic transaction or resource cleanup did not complete."""


def require(condition: object) -> None:
    if not condition:
        raise ModelStoreControlError("MODEL_STORE_NATIVE_CASE_REFUSED")


@dataclass(frozen=True, slots=True)
class _Runtime:
    builder: ModuleType
    verifier: ModuleType
    store: ModuleType


@dataclass(frozen=True, slots=True)
class _Clock:
    checkpoint: Callable[[], None]

    def monotonic_ns(self) -> int:
        self.checkpoint()
        return 1

    def now_utc_ns(self) -> int:
        return 1


@dataclass(frozen=True, slots=True)
class _Prepared:
    bundle: Path
    pin: Any
    expected: Mapping[str, bytes]
    manifest: Path
    target: Path
    quarantine: Path


class _Overrides:
    """Restore every temporary synthetic setting and injected syscall fault."""

    def __init__(self) -> None:
        self._stack = ExitStack()

    def set(self, owner: Any, name: str, value: object) -> None:  # noqa: ANN401 -- Fixed stdlib modules and actual fixture objects.
        original = getattr(owner, name)
        self._stack.callback(setattr, owner, name, original)
        setattr(owner, name, value)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        return self._stack.__exit__(kind, error, traceback)


@contextmanager
def _runtime(source: Mapping[str, bytes]) -> Iterator[_Runtime]:
    """Compile the captured stdlib-only closure before executing any of it.

    Temporary module namespaces resolve the builder/verifier sibling imports from
    these exact captured bytes. No filesystem import or cached interpreter runs as Root.
    """
    require(set(source) == set(SOURCE_NAMES))
    names = (
        "scripts.deploy.build_ollama_model_bundle",
        "scripts.deploy.verify_ollama_model_bundle",
        "scripts.deploy.ollama_model_store",
    )
    programs = {
        name: compile(source[path], path, "exec")
        for name, path in zip(names, SOURCE_NAMES[1:], strict=True)
    }
    saved = {name: sys.modules.get(name) for name in ("scripts", "scripts.deploy", *names)}
    loaded: dict[str, ModuleType] = {}
    try:
        for package in ("scripts", "scripts.deploy"):
            module = ModuleType(package)
            module.__path__ = []
            sys.modules[package] = module
        sys.modules["scripts"].__dict__["deploy"] = sys.modules["scripts.deploy"]
        for name, path in zip(names, SOURCE_NAMES[1:], strict=True):
            module = ModuleType(name)
            module.__file__ = path
            module.__package__ = "scripts.deploy"
            sys.modules[name] = module
            setattr(sys.modules["scripts.deploy"], name.rsplit(".", 1)[1], module)
            exec(programs[name], module.__dict__)  # noqa: S102 -- Only fixed captured Root-owned source, compiled above.
            loaded[name] = module
        yield _Runtime(*(loaded[name] for name in names))
    finally:
        for name, restored in saved.items():
            if restored is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = restored


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")


def _descriptor(media: str, data: bytes) -> dict[str, object]:
    return {"mediaType": media, "digest": "sha256:" + _sha(data), "size": len(data)}


def _gguf(tensors: int, values: int) -> bytes:
    return struct.pack("<4sIQQ", b"GGUF", 3, tensors, values) + bytes(range(1, 41))


def _synthetic(model_index: int) -> tuple[bytes, tuple[tuple[str, bytes], ...], bytes]:
    """Independent tiny vendor DATA; parsing remains entirely in the actual builder."""
    template, licence = b"{{ .System }} {{ .Prompt }}", b"synthetic licence\n"
    layers: tuple[tuple[str, bytes], ...]
    if model_index == 0:
        layers = (
            (_MODEL_TYPE, _gguf(255, 30)),
            (_TEMPLATE_TYPE, template),
            (_LICENSE_TYPE, licence),
            (_LICENSE_TYPE, b"synthetic policy\n"),
            (_PARAMS_TYPE, b'{"stop":["<|eot_id|>"]}'),
        )
        config = _json(
            {
                "model_format": "gguf",
                "model_family": "llama",
                "model_families": ["llama"],
                "model_type": "3.2B",
                "file_type": "Q4_K_M",
                "architecture": "amd64",
                "os": "linux",
                "rootfs": {
                    "type": "layers",
                    "diff_ids": ["sha256:" + _sha(body) for _, body in layers],
                },
            }
        )
    elif model_index == 1:
        layers = (
            (_MODEL_TYPE, _gguf(7, 5)),
            (_PROJECTOR_TYPE, _gguf(9, 4)),
            (_DRAFT_TYPE, _gguf(11, 6)),
            (_TEMPLATE_TYPE, template),
            (_LICENSE_TYPE, licence),
            (_PARAMS_TYPE, b'{"temperature":1}'),
        )
        config = _json(
            {
                "model_format": "gguf",
                "model_family": "gemma4",
                "model_families": ["gemma4"],
                "model_type": "7.5B",
                "file_type": "Q4_K_M",
                "renderer": "gemma4",
                "parser": "gemma4",
                "requires": "0.30.9",
                "draft": {"model_format": "gguf", "architecture": "gemma4-assistant"},
            }
        )
    else:
        require(model_index == len(_MODELS) - 1)
        layers = (
            (_MODEL_TYPE, _gguf(8, 6)),
            (_TEMPLATE_TYPE, template),
            (_PROJECTOR_TYPE, _gguf(9, 5)),
            (_PARAMS_TYPE, b'{"stop":["<think>"]}'),
        )
        config = _json(
            {
                "model_format": "gguf",
                "model_family": "qwen35",
                "model_families": ["qwen35"],
                "model_type": "4.33B",
                "file_type": "unknown",
                "architecture": "amd64",
                "os": "linux",
                "config": {
                    "format": "gguf",
                    "architecture": "qwen35",
                    "parameters": "4.33B",
                    "size": "2.78B",
                },
                "descriptor": {"created": "2026-08-02T05:40:26.000Z"},
                "rootfs": {
                    "type": "layers",
                    "diff_ids": ["sha256:" + _sha(layers[i][1]) for i in (0, 2, 1, 3)],
                },
            }
        )
    rows = [_descriptor(media, body) for media, body in layers]
    vendor: dict[str, object] = {
        "schemaVersion": 2,
        "mediaType": _MANIFEST_TYPE,
        "config": _descriptor(_CONFIG_TYPE, config),
        "layers": rows,
    }
    if model_index == 1:
        vendor.update(runner="llamacpp", format="gguf")
        for row in rows[:-1]:
            row["from"] = "gemma4-validation-20260929:e4b-imatrix-attention-q6-q8-draft2"
    return config, layers, _json(vendor)


def _build_input(
    runtime: _Runtime, home: Path, overrides: _Overrides, model_index: int
) -> tuple[Path, Any, Mapping[str, bytes]]:
    config, layers, vendor = _synthetic(model_index)
    model = _MODELS[model_index]
    blobs = home / "input-blobs"
    blobs.mkdir(mode=0o700)
    expected = {_MANIFESTS[model_index]: vendor}
    for body in (config, *(body for _, body in layers)):
        leaf = "sha256-" + _sha(body)
        (blobs / leaf).write_bytes(body)
        expected["blobs/" + leaf] = body
    manifest = home / "vendor.json"
    manifest.write_bytes(vendor)
    pin = dataclasses.replace(
        runtime.builder.PINS[model], manifest_bytes=len(vendor), manifest_sha256=_sha(vendor)
    )
    overrides.set(runtime.builder, "PINS", MappingProxyType({**runtime.builder.PINS, model: pin}))
    bundle = home / "model.tar.gz"
    report = runtime.builder.build_bundle(model, manifest, blobs, bundle)
    raw = bundle.read_bytes()
    tar = gzip.decompress(raw)
    require(report["bundle_sha256"] == _sha(raw) and report["tar_sha256"] == _sha(tar))
    verified = runtime.verifier.verify_bundle(bundle)
    require(verified["model"] == model and verified["installed"] is False)
    approved = runtime.store.ModelBundlePin(
        model, len(raw), _sha(raw), len(tar), _sha(tar), len(vendor), _sha(vendor)
    )
    overrides.set(runtime.store, "_APPROVED_MODEL_BUNDLES", MappingProxyType({model: approved}))
    return bundle, approved, expected


def _prepare(runtime: _Runtime, home: Path, overrides: _Overrides, model_index: int) -> _Prepared:
    bundle, approved, expected = _build_input(runtime, home, overrides, model_index)
    target, quarantine = home / "models", home / "quarantine"
    target.mkdir(mode=0o700)
    quarantine.mkdir(mode=0o700)
    os.chown(target, 1109, 1109)
    overrides.set(runtime.store, "_STORE_ROOT", target)
    overrides.set(runtime.store, "_STAGE_ROOT", quarantine)
    return _Prepared(
        bundle, approved, expected, target / _MANIFESTS[model_index], target, quarantine
    )


def _install(
    runtime: _Runtime, prepared: _Prepared, clock: _Clock, cancelled: Event | None = None
) -> Any:  # noqa: ANN401 -- Actual library receipt; the helper never duplicates its schema.
    fd = os.open(prepared.bundle, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        return runtime.store.install_model_bundle(
            fd,
            model=prepared.pin.model,
            expected=prepared.pin,
            clock=clock,
            deadline_monotonic_ns=100,
            cancelled=cancelled,
        )
    finally:
        os.close(fd)


def _expect_refusal(
    runtime: _Runtime, prepared: _Prepared, clock: _Clock, code: str, cancelled: Event | None = None
) -> Any:  # noqa: ANN401 -- Actual library exception retained for its debt facts.
    try:
        _install(runtime, prepared, clock, cancelled)
    except runtime.store.ModelStoreError as error:
        require(error.code == code)
        return error
    raise ModelStoreControlError("MODEL_STORE_EXPECTED_REFUSAL_MISSING")


def _idempotent(runtime: _Runtime, prepared: _Prepared, clock: _Clock) -> None:
    receipt = _install(runtime, prepared, clock)
    require(
        receipt.manifest_state == "VERIFIED"
        and receipt.loaded is False
        and receipt.executed is False
    )
    require(receipt.installed_layout_measured is True)
    for name, raw in prepared.expected.items():
        path = prepared.target / name
        require(path.read_bytes() == raw)
        info = path.stat()
        require(
            (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_nlink)
            == (1109, 1109, 0o600, 1)
        )
    require(list(prepared.quarantine.iterdir()) == [])
    repeated = _install(runtime, prepared, clock)
    require(repeated.new_blobs == () and len(repeated.existing_blobs) == len(prepared.expected) - 1)
    require(list(prepared.quarantine.iterdir()) == [])


def _foreign_lease(runtime: _Runtime, prepared: _Prepared, clock: _Clock) -> None:
    lease = prepared.quarantine / "store.lease"
    lease.mkdir(mode=0o700)
    marker = lease / "operation.json"
    before = b'{"state":"IN_PROGRESS","token":"foreign"}\n'
    marker.write_bytes(before)
    _expect_refusal(runtime, prepared, clock, "STORE_BUSY")
    require(marker.read_bytes() == before and list(prepared.target.iterdir()) == [])
    require(list(prepared.quarantine.iterdir()) == [lease])
    marker.unlink()
    lease.rmdir()  # Only this fixture owner removes its synthetic lease before explicit retry.
    _idempotent(runtime, prepared, clock)


def _sync_fault(
    runtime: _Runtime, prepared: _Prepared, clock: _Clock, overrides: _Overrides, *, manifest: bool
) -> None:
    real_sync, fired = os.fsync, False

    def fail_once(fd: int) -> None:
        nonlocal fired
        if not fired and (not manifest or prepared.manifest.exists()):
            fired = True
            raise OSError(errno.EIO, "controlled model-store sync failure")
        real_sync(fd)

    overrides.set(os, "fsync", fail_once)
    error = _expect_refusal(runtime, prepared, clock, "IO")
    require(fired)
    if manifest:
        require(error.publication_state == "MANIFEST_VISIBLE_DURABILITY_UNKNOWN")
        require(prepared.manifest.read_bytes() == prepared.expected[_MANIFESTS[0]])
        require("STORE_LEASE_RETAINED" in error.residue)
        require((prepared.quarantine / "store.lease/operation.json").is_file())
    else:
        require(list(prepared.target.iterdir()) == [] and list(prepared.quarantine.iterdir()) == [])


def _cross_device(
    runtime: _Runtime, prepared: _Prepared, clock: _Clock, overrides: _Overrides
) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise OSError(errno.EXDEV, "controlled model-store cross-device link")

    overrides.set(os, "link", refuse)
    error = _expect_refusal(runtime, prepared, clock, "IO")
    require(isinstance(error.__cause__, OSError) and error.__cause__.errno == errno.EXDEV)
    require(not prepared.manifest.exists() and list(prepared.quarantine.iterdir()) == [])


def _cancel(
    runtime: _Runtime,
    prepared: _Prepared,
    clock: _Clock,
    overrides: _Overrides,
    *,
    after_commit: bool,
) -> None:
    cancelled = Event()
    if after_commit:
        real_sync = os.fsync

        def cancel_after_sync(fd: int) -> None:
            real_sync(fd)
            if prepared.manifest.exists():
                cancelled.set()

        overrides.set(os, "fsync", cancel_after_sync)
        receipt = _install(runtime, prepared, clock, cancelled)
        require(cancelled.is_set() and receipt.manifest_state == "VERIFIED")
        require(prepared.manifest.read_bytes() == prepared.expected[_MANIFESTS[0]])
    else:
        real_write = runtime.store._QuarantineSink.write  # noqa: SLF001 -- Actual cancellation boundary.

        def cancel_on_chunk(sink: object, data: memoryview) -> None:
            cancelled.set()
            real_write(sink, data)

        overrides.set(runtime.store._QuarantineSink, "write", cancel_on_chunk)  # noqa: SLF001 -- Actual cancellation boundary.
        _expect_refusal(runtime, prepared, clock, "CANCELLED", cancelled)
        require(not prepared.manifest.exists())
    require(list(prepared.quarantine.iterdir()) == [])


def run_transactions(
    source: Mapping[str, bytes], checkpoint: Callable[[], None], *, scratch: Path
) -> list[dict[str, str]]:
    """Run exactly the closed case list; native admission is owned by the SI9 entry."""
    details = scratch.lstat()
    require(stat.S_ISDIR(details.st_mode) and (details.st_uid, details.st_gid) == (0, 0))
    require(stat.S_IMODE(details.st_mode) == _PRIVATE_MODE)
    result: list[dict[str, str]] = []
    with _runtime(source) as runtime:
        require(dict(runtime.store._APPROVED_MODEL_BUNDLES) == {})  # noqa: SLF001 -- Confirm no operational approval was added.
        for index, name in enumerate(TRANSACTIONS):
            checkpoint()
            with tempfile.TemporaryDirectory(prefix="p8-model-store-", dir=scratch) as directory:
                home = Path(directory)
                with _Overrides() as overrides:
                    prepared = _prepare(
                        runtime, home, overrides, index if index < len(_MODELS) else 0
                    )
                    clock = _Clock(checkpoint)
                    if index < len(_MODELS):
                        _idempotent(runtime, prepared, clock)
                    elif name == "foreign-lease-refusal-retry":
                        _foreign_lease(runtime, prepared, clock)
                    elif name in {
                        "lease-sync-failure-cleanup",
                        "manifest-sync-failure-retains-debt",
                    }:
                        _sync_fault(
                            runtime,
                            prepared,
                            clock,
                            overrides,
                            manifest=name == "manifest-sync-failure-retains-debt",
                        )
                    elif name == "cross-device-refusal":
                        _cross_device(runtime, prepared, clock, overrides)
                    else:
                        _cancel(
                            runtime,
                            prepared,
                            clock,
                            overrides,
                            after_commit=name == "post-commit-cancellation-result",
                        )
            require(not home.exists())
            result.append({"name": name, "result": "PASS"})
            # The official bounded log retains completed cases even if later work is cancelled.
            print("OLLAMA-MODEL-STORE-PASS " + name, flush=True)
        require(dict(runtime.store._APPROVED_MODEL_BUNDLES) == {})  # noqa: SLF001 -- Confirm no operational approval was added.
    return result
