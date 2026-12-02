# ruff: noqa: INP001 - standalone deploy-test namespace, no new package marker.
"""Offline Ollama model bundle controls; synthetic manifests and blobs never qualify a release.

Every input here is synthetic: the pin table is monkeypatched to the synthetic vendor manifest
and no .cache artifact is opened. Every control in CONTROLS runs the builder on a concrete input
and compares the actual outcome with a fixed expectation;
test_named_mutant_turns_its_control_red runs the same control on an in-memory copy of the real
builder text with the control's one named mutant applied and requires a different outcome
(AGENTS lessons 46 and 81). Expected values are test literals or are derived here from the
synthetic inputs, never read from the builder's constants.
"""

import ast
import dataclasses
import gzip
import hashlib
import io
import json
import os
import struct
import sys
import tarfile
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Final, NoReturn

import pytest
from scripts.deploy import build_ollama_model_bundle as builder

from trader_domain.brain_catalog import ProviderId

MODEL = "llama3.2:3b"
VENDOR_PATH = "artifact/manifests/registry.ollama.ai/library/llama3.2/3b"
MANIFEST_TYPE = "application/vnd.docker.distribution.manifest.v2+json"
CONFIG_TYPE = "application/vnd.docker.container.image.v1+json"
MODEL_TYPE = "application/vnd.ollama.image.model"
TEMPLATE_TYPE = "application/vnd.ollama.image.template"
LICENSE_TYPE = "application/vnd.ollama.image.license"
PARAMS_TYPE = "application/vnd.ollama.image.params"
# RFC 1952 member header with no name, MTIME 0, XFL 2 (level 9) and OS 255.
GZIP_HEADER = b"\x1f\x8b\x08\x00" + bytes(4) + b"\x02\xff"
RECORD = 10240

type Layers = tuple[tuple[str, bytes], ...]
type Runner = Callable[[Path, pytest.MonkeyPatch, ModuleType], str]


def _gguf(magic: bytes = b"GGUF", version: int = 3, tensors: int = 255, values: int = 30) -> bytes:
    """A synthetic GGUF v3 header (magic, uint32 version, uint64 counts) and a short body."""
    return magic + struct.pack("<IQQ", version, tensors, values) + bytes(range(1, 41))


GGUF = _gguf()
TEMPLATE = b"{{ .System }}\n{{ .Prompt }}\n"
LICENCE = b"synthetic licence text\n"
POLICY = b"synthetic acceptable use text\n"
PARAMS = b'{"stop":["<|eot_id|>"]}'
PROJECTOR = b"synthetic projector layer\n"
LAYERS: Final[Layers] = (
    (MODEL_TYPE, GGUF),
    (TEMPLATE_TYPE, TEMPLATE),
    (LICENSE_TYPE, LICENCE),
    (LICENSE_TYPE, POLICY),
    (PARAMS_TYPE, PARAMS),
)
# A second, distinct model and params layer, and twelve distinct extra template layers (17 in all).
SECOND_GGUF = _gguf(tensors=7)
SECOND_PARAMS = b'{"num_ctx":4096}'
EXTRA_TEMPLATES: Final[Layers] = tuple(
    (TEMPLATE_TYPE, f"template {index}\n".encode("ascii")) for index in range(12)
)
# 64 KiB of padding: a JSON blob that carries it is larger than 64 KiB.
PADDING = "x" * 65536
OCI_MANIFEST_TYPE = "application/vnd.oci.image.manifest.v1+json"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _digest(data: bytes) -> str:
    return "sha256:" + _sha(data)


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _config(layers: Layers = LAYERS, **changes: object) -> bytes:
    """A config blob shaped like the measured llama3.2:3b one (its keys and facts)."""
    data: dict[str, object] = {
        "model_format": "gguf",
        "model_family": "llama",
        "model_families": ["llama"],
        "model_type": "3.2B",
        "file_type": "Q4_K_M",
        "architecture": "amd64",
        "os": "linux",
        "rootfs": {"type": "layers", "diff_ids": [_digest(content) for _, content in layers]},
    }
    data.update(changes)
    return json.dumps(data, separators=(",", ":")).encode("utf-8")


def _descriptor(media_type: str, content: bytes) -> dict[str, object]:
    return {"mediaType": media_type, "digest": _digest(content), "size": len(content)}


def _manifest(config: bytes, layers: Layers) -> bytes:
    """A vendor manifest shaped like the registry one: compact, no trailing LF."""
    data = {
        "schemaVersion": 2,
        "mediaType": MANIFEST_TYPE,
        "config": _descriptor(CONFIG_TYPE, config),
        "layers": [_descriptor(media_type, content) for media_type, content in layers],
    }
    return json.dumps(data, separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True, slots=True)
class Inputs:
    """One synthetic vendor manifest, its blob directory and the output path."""

    root: Path
    manifest: Path
    blobs: Path
    output: Path
    vendor: bytes
    config: bytes
    layers: Layers

    def blob(self, content: bytes) -> Path:
        return self.blobs / f"sha256-{_sha(content)}"

    def contents(self) -> list[tuple[str, bytes]]:
        """The config and every layer, in manifest order, as (media type, bytes)."""
        return [(CONFIG_TYPE, self.config), *self.layers]


def _prepare(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    module: ModuleType = builder,
    *,
    layers: Layers = LAYERS,
    config: bytes | None = None,
    edit: Callable[[bytes], bytes] | None = None,
) -> Inputs:
    """Write the synthetic manifest and blobs, and pin the approved row of ``module`` (the
    builder or an in-memory mutant of it) to that manifest; its other fields stay approved."""
    config_bytes = _config(layers) if config is None else config
    vendor = _manifest(config_bytes, layers)
    if edit is not None:
        vendor = edit(vendor)
    approved = module.PINS[MODEL]
    row = dataclasses.replace(approved, manifest_bytes=len(vendor), manifest_sha256=_sha(vendor))
    monkeypatch.setattr(module, "PINS", MappingProxyType({**module.PINS, MODEL: row}))
    blobs = root / "blobs"
    blobs.mkdir()
    for content in (config_bytes, *(content for _, content in layers)):
        (blobs / f"sha256-{_sha(content)}").write_bytes(content)
    manifest = root / "manifest.json"
    manifest.write_bytes(vendor)
    return Inputs(root, manifest, blobs, root / "out.tar.gz", vendor, config_bytes, layers)


class _ListingError(Exception):
    """Raised by a patched directory listing: the builder enumerated a directory."""


# AttributeError: a mutant that lets a non-object JSON value through fails on its first .get().
ESCAPES: Final = (
    OSError,
    ValueError,
    LookupError,
    TypeError,
    AttributeError,
    struct.error,
    _ListingError,
)


def _outcome(module: ModuleType, inputs: Inputs, model: str = MODEL) -> str:
    """The closed refusal code, the class of an escaped error, or BUILT: what a control compares
    when it runs on the builder or on an in-memory mutant of it."""
    try:
        module.build_bundle(model, inputs.manifest, inputs.blobs, inputs.output)
    except module.QualificationError as exc:
        return str(exc)
    except ESCAPES as exc:
        return type(exc).__name__
    return "BUILT"


def _expected_manifest(inputs: Inputs) -> dict[str, object]:
    """The bundle manifest the synthetic inputs must produce, written out from test literals."""
    contents = inputs.contents()
    return {
        "format": "trader.ollama-model-bundle.v1",
        "provider": "ollama",
        "version": "3b",
        "model": "llama3.2:3b",
        "licence": "Meta Llama 3.2 Community License",
        "source_url": "https://registry.ollama.ai/v2/library/llama3.2/manifests/3b",
        "artifact_path": VENDOR_PATH,
        "artifact_format": "ollama-registry-v2",
        "artifact_bytes": len(inputs.vendor),
        "artifact_sha256": _sha(inputs.vendor),
        "blobs": [
            {
                "path": f"artifact/blobs/sha256-{_sha(content)}",
                "bytes": len(content),
                "sha256": _sha(content),
                "mediaType": media_type,
            }
            for media_type, content in contents
        ],
        "config_facts": {
            "model_format": "gguf",
            "model_family": "llama",
            "file_type": "Q4_K_M",
            "architecture": "amd64",
            "os": "linux",
        },
        "gguf": {"version": 3, "tensor_count": 255, "kv_count": 30},
        "candidate_model_store": {
            "variable": "OLLAMA_MODELS",
            "root": "/data/ollama/models",
            "owner": "ai-local",
            "mode": "0700",
            "manifest": "manifests/registry.ollama.ai/library/llama3.2/3b",
            "blobs": [f"blobs/sha256-{_sha(content)}" for _, content in contents],
        },
        "installed_layout_measured": False,
        "open_reason": "MODEL_STORE_CONTRACT_OPEN",
        "qualification": "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN",
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "loaded": False,
    }


def _expected_members(inputs: Inputs) -> dict[str, bytes]:
    members = {
        "manifest.json": _canonical(_expected_manifest(inputs)),
        VENDOR_PATH: inputs.vendor,
    }
    for _, content in inputs.contents():
        members[f"artifact/blobs/sha256-{_sha(content)}"] = content
    return members


def _expected_tar(members: dict[str, bytes]) -> bytes:
    """The canonical serialisation written by tarfile itself, independent of the builder."""
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, payload in sorted(members.items()):
            entry = tarfile.TarInfo(name)
            entry.size = len(payload)
            entry.mode = 0o644
            entry.mtime = 0
            entry.uid = entry.gid = 0
            entry.uname = entry.gname = ""
            archive.addfile(entry, io.BytesIO(payload))
    return output.getvalue()


# --- control runners: each returns the actual outcome of one concrete build ---------------------


def _case(
    *,
    layers: Layers = LAYERS,
    config: bytes | None = None,
    edit: Callable[[bytes], bytes] | None = None,
    model: str = MODEL,
) -> Runner:
    def run(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
        inputs = _prepare(root, monkeypatch, module, layers=layers, config=config, edit=edit)
        return _outcome(module, inputs, model)

    return run


def _with_layer(index: int, content: bytes) -> Layers:
    media_type = LAYERS[index][0]
    return (*LAYERS[:index], (media_type, content), *LAYERS[index + 1 :])


def _config_size(text: str) -> Callable[[bytes], bytes]:
    """Replace the config descriptor's size (the one right before "layers") by raw JSON text."""

    def edit(vendor: bytes) -> bytes:
        size = len(_config())
        old = f'"size":{size}}},"layers"'.encode("ascii")
        assert vendor.count(old) == 1
        return vendor.replace(old, f'"size":{text}}},"layers"'.encode("ascii"))

    return edit


def _duplicate_key(vendor: bytes) -> bytes:
    old = b'{"schemaVersion":2,'
    assert vendor.count(old) == 1
    return vendor.replace(old, b'{"schemaVersion":2,"schemaVersion":2,')


def _replaced(data: bytes, old: str, new: str) -> bytes:
    """``data`` with its one occurrence of the ASCII fragment ``old`` replaced by ``new``."""
    before, after = old.encode("ascii"), new.encode("ascii")
    assert before != after
    assert data.count(before) == 1, old
    return data.replace(before, after)


def _swap(old: str, new: str) -> Callable[[bytes], bytes]:
    """An edit of the synthetic vendor manifest that replaces one exact unique fragment."""

    def edit(vendor: bytes) -> bytes:
        return _replaced(vendor, old, new)

    return edit


def _template_digest(text: str) -> Callable[[bytes], bytes]:
    """Replace the template layer's digest in the vendor manifest by ``text``."""
    return _swap(_digest(TEMPLATE), text)


def _config_edit(old: str, new: str) -> bytes:
    """The measured-shape config blob with one exact unique fragment replaced."""
    return _replaced(_config(), old, new)


def _counting_parses(monkeypatch: pytest.MonkeyPatch, module: ModuleType, inputs: Inputs) -> str:
    """The outcome and the number of strict JSON parses the build performed."""
    original = module._strict_json
    calls: list[int] = []

    def counted(content: bytes, codes: object) -> object:
        calls.append(len(content))
        return original(content, codes)

    monkeypatch.setattr(module, "_strict_json", counted)
    return f"{_outcome(module, inputs)} parses={len(calls)}"


def _manifest_sha_pin(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    inputs = _prepare(root, monkeypatch, module)
    row = dataclasses.replace(module.PINS[MODEL], manifest_sha256="0" * 64)
    monkeypatch.setattr(module, "PINS", MappingProxyType({**module.PINS, MODEL: row}))
    return _counting_parses(monkeypatch, module, inputs)


def _manifest_size_pin(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    inputs = _prepare(root, monkeypatch, module)
    pinned = module.PINS[MODEL]
    row = dataclasses.replace(pinned, manifest_bytes=pinned.manifest_bytes + 1)
    monkeypatch.setattr(module, "PINS", MappingProxyType({**module.PINS, MODEL: row}))
    return _counting_parses(monkeypatch, module, inputs)


def _manifest_symlink(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    inputs = _prepare(root, monkeypatch, module)
    original = root / "manifest.original"
    inputs.manifest.rename(original)
    inputs.manifest.symlink_to(original)
    return _outcome(module, inputs)


def _manifest_replaced_at_open(
    root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType
) -> str:
    """Put a same-byte replacement at the manifest path only around its open, then put the
    original back: only the descriptor identity comparisons can see it."""
    inputs = _prepare(root, monkeypatch, module)
    manifest = inputs.manifest
    replacement, stash = root / "replacement.json", root / "stash.json"
    replacement.write_bytes(inputs.vendor)
    original_open = os.open
    swaps: list[Path] = []

    def swap_around_open(path: Path, flags: int) -> int:
        if path != manifest or swaps:
            return original_open(path, flags)
        swaps.append(path)
        manifest.replace(stash)
        replacement.replace(manifest)
        try:
            return original_open(path, flags)
        finally:
            stash.replace(manifest)

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", swap_around_open)
        outcome = _outcome(module, inputs)
    return f"{outcome} swaps={len(swaps)}"


def _manifest_replaced_after_read(
    root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType
) -> str:
    """Put a same-byte replacement at the manifest path right after the post-read fstat: only
    the final path re-check can see it."""
    inputs = _prepare(root, monkeypatch, module)
    manifest = inputs.manifest
    replacement = root / "replacement.json"
    replacement.write_bytes(inputs.vendor)
    before = manifest.lstat()
    original_fstat = os.fstat
    seen: list[int] = []

    def replace_after_second_fstat(descriptor: int) -> os.stat_result:
        result = original_fstat(descriptor)
        if (result.st_dev, result.st_ino) == (before.st_dev, before.st_ino):
            seen.append(descriptor)
            if len(seen) == 2:
                replacement.replace(manifest)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(os, "fstat", replace_after_second_fstat)
        outcome = _outcome(module, inputs)
    return f"{outcome} fstats={len(seen)}"


def _blobs_dir_symlink(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    inputs = _prepare(root, monkeypatch, module)
    real = root / "real-blobs"
    inputs.blobs.rename(real)
    inputs.blobs.symlink_to(real, target_is_directory=True)
    return _outcome(module, inputs)


def _missing_blob(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    inputs = _prepare(root, monkeypatch, module)
    inputs.blob(POLICY).unlink()
    return _outcome(module, inputs)


def _symlink_blob(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    inputs = _prepare(root, monkeypatch, module)
    outside = root / "outside-licence"
    inputs.blob(LICENCE).rename(outside)
    inputs.blob(LICENCE).symlink_to(outside)
    return _outcome(module, inputs)


def _blob_longer(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    inputs = _prepare(root, monkeypatch, module)
    inputs.blob(TEMPLATE).write_bytes(TEMPLATE + b"x")
    return _outcome(module, inputs)


def _blob_other_bytes(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    inputs = _prepare(root, monkeypatch, module)
    inputs.blob(TEMPLATE).write_bytes(bytes(len(TEMPLATE)))
    return _outcome(module, inputs)


def _changed_in_place(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    """Rewrite the qualified template blob in place, same size and restored mtime, when its copy
    starts: its identity is unchanged, so only the re-hash of the copy can see it."""
    inputs = _prepare(root, monkeypatch, module)
    target = inputs.blob(TEMPLATE)
    original = module._copy_blob
    changed: list[Path] = []

    def change_then_copy(
        sink: object, name: str, path: Path, blob: object, identity: object
    ) -> None:
        if path == target and not changed:
            before = target.stat()
            target.write_bytes(bytes(len(TEMPLATE)))
            os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))
            changed.append(path)
        original(sink, name, path, blob, identity)

    monkeypatch.setattr(module, "_copy_blob", change_then_copy)
    return f"{_outcome(module, inputs)} changed={len(changed)}"


def _replaced_before_copy(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    """Replace the qualified template blob by a new inode with the same bytes when its copy
    starts: the re-hash still matches, so only the qualified identity can see it."""
    inputs = _prepare(root, monkeypatch, module)
    target = inputs.blob(TEMPLATE)
    original = module._copy_blob
    replaced: list[Path] = []

    def replace_then_copy(
        sink: object, name: str, path: Path, blob: object, identity: object
    ) -> None:
        if path == target and not replaced:
            fresh = root / "fresh-template"
            fresh.write_bytes(TEMPLATE)
            fresh.replace(target)
            replaced.append(path)
        original(sink, name, path, blob, identity)

    monkeypatch.setattr(module, "_copy_blob", replace_then_copy)
    return f"{_outcome(module, inputs)} replaced={len(replaced)}"


def _output_exists(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    inputs = _prepare(root, monkeypatch, module)
    inputs.output.write_bytes(b"keep")
    outcome = _outcome(module, inputs)
    return f"{outcome} kept={inputs.output.read_bytes() == b'keep'}"


def _output_dangling_symlink(
    root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType
) -> str:
    inputs = _prepare(root, monkeypatch, module)
    target = root / "symlink-target"
    inputs.output.symlink_to(target)
    outcome = _outcome(module, inputs)
    return f"{outcome} target={target.exists()}"


def _never_listed(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    """Build with every directory listing refused and a stray blob the manifest does not name."""
    inputs = _prepare(root, monkeypatch, module)
    stray = b"a stray blob that the manifest does not name\n"
    (inputs.blobs / f"sha256-{_sha(stray)}").write_bytes(stray)

    def refuse(*_args: object, **_kwargs: object) -> NoReturn:
        raise _ListingError

    listings = (
        (os, "listdir"),
        (os, "scandir"),
        (os, "walk"),
        (Path, "iterdir"),
        (Path, "glob"),
        (Path, "rglob"),
        (Path, "walk"),
    )
    with monkeypatch.context() as patch:
        for owner, name in listings:
            patch.setattr(owner, name, refuse)
        outcome = _outcome(module, inputs)
    if outcome != "BUILT":
        return outcome
    with tarfile.open(inputs.output, mode="r:gz") as archive:
        names = archive.getnames()
    return f"BUILT stray={f'artifact/blobs/sha256-{_sha(stray)}' in names}"


def _bounded_reads(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    """Build with an 8-byte chunk bound and record the size of every read request."""
    inputs = _prepare(root, monkeypatch, module)
    monkeypatch.setattr(module, "CHUNK_BYTES", 8)
    original_read = os.read
    sizes: list[int] = []

    def recording(descriptor: int, size: int) -> bytes:
        sizes.append(size)
        return original_read(descriptor, size)

    with monkeypatch.context() as patch:
        patch.setattr(os, "read", recording)
        outcome = _outcome(module, inputs)
    return f"{outcome} largest-read={max(sizes, default=0)}"


def _rebuild(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    inputs = _prepare(root, monkeypatch, module)
    first, second = root / "first.tar.gz", root / "second.tar.gz"
    one = module.build_bundle(MODEL, inputs.manifest, inputs.blobs, first)
    two = module.build_bundle(MODEL, inputs.manifest, inputs.blobs, second)
    same = one == two and first.read_bytes() == second.read_bytes()
    return "IDENTICAL" if same else "DIFFERENT"


def _canonical_stream(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    """Compare the bundle with tarfile's own serialisation of the expected members, framed as
    one gzip member with the fixed header."""
    inputs = _prepare(root, monkeypatch, module)
    outcome = _outcome(module, inputs)
    if outcome != "BUILT":
        return outcome
    bundle = inputs.output.read_bytes()
    engine = zlib.decompressobj(wbits=31)
    tar = engine.decompress(bundle)
    differences = [
        name
        for name, same in (
            ("header", bundle[:10] == GZIP_HEADER),
            ("one-member", engine.eof and not engine.unused_data),
            ("tar", tar == _expected_tar(_expected_members(inputs))),
        )
        if not same
    ]
    return "CANONICAL" if not differences else "DIFFERS:" + ",".join(differences)


def _bundle_manifest(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    inputs = _prepare(root, monkeypatch, module)
    outcome = _outcome(module, inputs)
    if outcome != "BUILT":
        return outcome
    with tarfile.open(inputs.output, mode="r:gz") as archive:
        member = archive.extractfile("manifest.json")
        content = b"" if member is None else member.read()
    return "EXPECTED" if content == _canonical(_expected_manifest(inputs)) else "DIFFERENT"


@dataclass(frozen=True, slots=True)
class Control:
    """One control: its runner, the outcome the real builder must give, and the named mutant
    that must change that outcome. ``leaves_output`` is False when no output may exist."""

    run: Runner
    expected: str
    mutant: str
    leaves_output: bool = False


CONTROLS: Final[Mapping[str, Control]] = MappingProxyType(
    {
        # The manifest pin is compared before the first parse: zero parses on a wrong pin.
        "manifest-sha-pin": Control(
            _manifest_sha_pin, "MANIFEST_PIN parses=0", "parse-before-manifest-sha"
        ),
        "manifest-size-pin": Control(
            _manifest_size_pin, "MANIFEST_PIN parses=0", "drop-manifest-size-pin"
        ),
        "manifest-symlink": Control(_manifest_symlink, "MANIFEST_NOT_REGULAR", "stat-follows-link"),
        "manifest-replaced-at-open": Control(
            _manifest_replaced_at_open, "MANIFEST_CHANGED swaps=1", "drop-descriptor-identities"
        ),
        "manifest-replaced-after-read": Control(
            _manifest_replaced_after_read, "MANIFEST_CHANGED fstats=2", "drop-path-recheck"
        ),
        "manifest-duplicate-key": Control(
            _case(edit=_duplicate_key), "MANIFEST_DUPLICATE_KEY", "drop-duplicate-key-check"
        ),
        "manifest-nan": Control(
            _case(edit=_config_size("NaN")), "MANIFEST_NON_FINITE", "drop-constant-hook"
        ),
        "manifest-infinity": Control(
            _case(edit=_config_size("Infinity")), "MANIFEST_NON_FINITE", "drop-constant-hook"
        ),
        "manifest-float-overflow": Control(
            _case(edit=_config_size("1e999")), "MANIFEST_NON_FINITE", "drop-float-hook"
        ),
        "manifest-huge-integer": Control(
            _case(edit=_config_size("9" * 23)), "MANIFEST_INTEGER", "drop-integer-hook"
        ),
        # 2**63 has 19 digits: only the range check, not the digit bound, refuses it.
        "manifest-integer-range": Control(
            _case(edit=_config_size("9223372036854775808")),
            "MANIFEST_INTEGER",
            "drop-integer-range",
        ),
        "manifest-invalid-json": Control(
            _case(edit=lambda vendor: vendor + b"}"), "MANIFEST_JSON", "drop-json-decode-code"
        ),
        "manifest-not-object": Control(
            _case(edit=lambda vendor: b"[" + vendor + b"]"), "MANIFEST_SCHEMA", "drop-object-kind"
        ),
        # The manifest is schemaVersion 2 as an integer, the Docker v2 media type and the closed
        # key set.
        "manifest-schema-version": Control(
            _case(edit=_swap('{"schemaVersion":2,', '{"schemaVersion":1,')),
            "MANIFEST_SCHEMA",
            "drop-schema-version",
        ),
        "manifest-schema-version-float": Control(
            _case(edit=_swap('{"schemaVersion":2,', '{"schemaVersion":2.0,')),
            "MANIFEST_SCHEMA",
            "drop-schema-version-type",
        ),
        "manifest-media-type": Control(
            _case(edit=_swap(MANIFEST_TYPE, OCI_MANIFEST_TYPE)),
            "MANIFEST_SCHEMA",
            "drop-manifest-media-type",
        ),
        "manifest-extra-key": Control(
            _case(edit=_swap('{"schemaVersion":2,', '{"schemaVersion":2,"annotations":{},')),
            "MANIFEST_SCHEMA",
            "drop-manifest-key-set",
        ),
        "descriptor-extra-key": Control(
            _case(
                edit=_swap(
                    '{"mediaType":"' + TEMPLATE_TYPE + '",',
                    '{"annotations":{},"mediaType":"' + TEMPLATE_TYPE + '",',
                )
            ),
            "MANIFEST_SCHEMA",
            "drop-descriptor-key-set",
        ),
        # The config descriptor is the image-config type, not another JSON blob type.
        "config-media-type": Control(
            _case(
                edit=_swap(
                    '"config":{"mediaType":"' + CONFIG_TYPE, '"config":{"mediaType":"' + PARAMS_TYPE
                )
            ),
            "MANIFEST_CONFIG",
            "drop-config-media-type",
        ),
        # Exactly one model and one params layer, and at most 16 layers.
        "two-model-layers": Control(
            _case(layers=(*LAYERS, (MODEL_TYPE, SECOND_GGUF))),
            "MANIFEST_LAYER_COUNT",
            "drop-model-layer-count",
        ),
        "no-model-layer": Control(
            _case(layers=LAYERS[1:]), "MANIFEST_LAYER_COUNT", "drop-model-layer-count"
        ),
        "two-params-layers": Control(
            _case(layers=(*LAYERS, (PARAMS_TYPE, SECOND_PARAMS))),
            "MANIFEST_LAYER_COUNT",
            "drop-params-layer-count",
        ),
        "no-params-layer": Control(
            _case(layers=LAYERS[:4]), "MANIFEST_LAYER_COUNT", "drop-params-layer-count"
        ),
        "seventeen-layers": Control(
            _case(layers=(*LAYERS, *EXTRA_TEMPLATES)), "MANIFEST_LAYER_COUNT", "drop-layer-bound"
        ),
        # Every digest is "sha256:" plus exactly 64 lowercase hex digits.
        "digest-uppercase-hex": Control(
            _case(edit=_template_digest("sha256:" + _sha(TEMPLATE).upper())),
            "MANIFEST_DIGEST",
            "widen-digest-case",
        ),
        "digest-sha512": Control(
            _case(edit=_template_digest("sha512:" + _sha(TEMPLATE))),
            "MANIFEST_DIGEST",
            "any-digest-algorithm",
        ),
        "digest-short": Control(
            _case(edit=_template_digest(_digest(TEMPLATE)[:-1])),
            "MANIFEST_DIGEST",
            "widen-digest-length",
        ),
        "digest-trailing": Control(
            _case(edit=_template_digest(_digest(TEMPLATE) + "0")),
            "MANIFEST_DIGEST",
            "digest-prefix-match",
        ),
        # Every size is an integer (not a bool) above zero that a USTAR header can hold.
        "size-zero": Control(
            _case(edit=_config_size("0")), "MANIFEST_SIZE", "drop-size-lower-bound"
        ),
        "size-negative": Control(
            _case(edit=_config_size("-1")), "MANIFEST_SIZE", "drop-size-lower-bound"
        ),
        "size-true": Control(
            _case(edit=_config_size("true")), "MANIFEST_SIZE", "size-accepts-bool"
        ),
        # 8**11 is one more than the 11 octal digits of the USTAR size field hold.
        "size-over-ustar": Control(
            _case(edit=_config_size("8589934592")), "MANIFEST_SIZE", "drop-ustar-bound"
        ),
        "unknown-layer-type": Control(
            _case(layers=(*LAYERS, ("application/vnd.ollama.image.projector", PROJECTOR))),
            "MANIFEST_LAYER_TYPE",
            "drop-layer-type-set",
        ),
        "duplicate-digest": Control(
            _case(layers=_with_layer(3, LICENCE)),
            "MANIFEST_DIGEST_DUPLICATE",
            "drop-digest-uniqueness",
        ),
        "blobs-dir-symlink": Control(_blobs_dir_symlink, "BLOBS_DIR", "drop-blobs-dir-check"),
        "missing-blob": Control(_missing_blob, "BLOB_MISSING", "missing-blob-escapes"),
        "symlink-blob": Control(_symlink_blob, "BLOB_NOT_REGULAR", "stat-follows-link"),
        "blob-size": Control(_blob_longer, "BLOB_SIZE", "drop-size-compare"),
        "blob-digest": Control(_blob_other_bytes, "BLOB_DIGEST", "drop-qualification-digest"),
        "blob-changed-in-place": Control(
            _changed_in_place, "COPY_DIGEST changed=1", "drop-copy-rehash", leaves_output=True
        ),
        "blob-replaced-before-copy": Control(
            _replaced_before_copy,
            "BLOB_CHANGED replaced=1",
            "drop-cross-pass-identity",
            leaves_output=True,
        ),
        "gguf-magic": Control(
            _case(layers=_with_layer(0, _gguf(magic=b"GGUX"))), "GGUF_MAGIC", "drop-gguf-magic"
        ),
        "gguf-version": Control(
            _case(layers=_with_layer(0, _gguf(version=2))), "GGUF_VERSION", "drop-gguf-version"
        ),
        "gguf-short": Control(
            _case(layers=_with_layer(0, b"GGUF\x03\x00")), "GGUF_HEADER", "drop-gguf-length"
        ),
        "config-file-type": Control(
            _case(config=_config(LAYERS, file_type="Q8_0")), "CONFIG_FACTS", "drop-config-facts"
        ),
        "config-diff-ids-order": Control(
            _case(
                config=_config(
                    LAYERS,
                    rootfs={
                        "type": "layers",
                        "diff_ids": [_digest(content) for _, content in reversed(LAYERS)],
                    },
                )
            ),
            "CONFIG_DIFF_IDS",
            "drop-diff-ids",
        ),
        # The config states model_format gguf, the pinned family and rootfs.type layers.
        "config-model-format": Control(
            _case(config=_config(LAYERS, model_format="ggml")), "CONFIG_FACTS", "drop-model-format"
        ),
        "config-model-family": Control(
            _case(config=_config(LAYERS, model_family="qwen2")),
            "CONFIG_FACTS",
            "drop-model-family",
        ),
        "config-rootfs-type": Control(
            _case(
                config=_config(
                    LAYERS,
                    rootfs={"type": "foo", "diff_ids": [_digest(content) for _, content in LAYERS]},
                )
            ),
            "CONFIG_DIFF_IDS",
            "drop-rootfs-type",
        ),
        # The config blob is strict JSON with its own closed codes.
        "config-duplicate-key": Control(
            _case(
                config=_config_edit(
                    '{"model_format":"gguf",', '{"model_format":"gguf","model_format":"gguf",'
                )
            ),
            "CONFIG_DUPLICATE_KEY",
            "config-plain-json",
        ),
        "config-nan": Control(
            _case(config=_config_edit('"model_type":"3.2B"', '"model_type":NaN')),
            "CONFIG_NON_FINITE",
            "config-plain-json",
        ),
        "config-invalid-json": Control(
            _case(config=_config()[:-1]), "CONFIG_JSON", "config-plain-json"
        ),
        "config-not-object": Control(_case(config=b'["gguf"]'), "CONFIG_TYPE", "drop-object-kind"),
        # A JSON blob (config or params) larger than 64 KiB is refused before it is read.
        "config-over-64k": Control(
            _case(config=_config(LAYERS, padding=PADDING)),
            "JSON_BLOB_SIZE",
            "drop-json-blob-bound",
        ),
        "params-over-64k": Control(
            _case(layers=_with_layer(4, f'{{"padding":"{PADDING}"}}'.encode("ascii"))),
            "JSON_BLOB_SIZE",
            "drop-json-blob-bound",
        ),
        "params-not-object": Control(
            _case(layers=_with_layer(4, b'["<|eot_id|>"]')), "PARAMS_TYPE", "drop-params-check"
        ),
        "params-invalid-json": Control(
            _case(layers=_with_layer(4, b'{"stop":')), "PARAMS_JSON", "drop-params-check"
        ),
        "params-duplicate-key": Control(
            _case(layers=_with_layer(4, b'{"stop":["<|eot_id|>"],"stop":["<|end|>"]}')),
            "PARAMS_DUPLICATE_KEY",
            "drop-params-check",
        ),
        "output-exists": Control(
            _output_exists, "OUTPUT_EXISTS kept=True", "output-truncates", leaves_output=True
        ),
        "output-dangling-symlink": Control(
            _output_dangling_symlink,
            "OUTPUT_EXISTS target=False",
            "output-truncates",
            leaves_output=True,
        ),
        "unknown-model-case": Control(
            _case(model="LLAMA3.2:3B"), "MODEL_UNKNOWN", "normalise-model"
        ),
        "unknown-model-tag": Control(
            _case(model="llama3.2:1b"), "MODEL_UNKNOWN", "drop-closed-model-set"
        ),
        "never-enumerated": Control(
            _never_listed, "BUILT stray=False", "enumerate-blobs-dir", leaves_output=True
        ),
        "bounded-reads": Control(
            _bounded_reads, "BUILT largest-read=8", "unbounded-read", leaves_output=True
        ),
        "rebuild-identical": Control(
            _rebuild, "IDENTICAL", "mtime-from-output-name", leaves_output=True
        ),
        "canonical-stream": Control(
            _canonical_stream, "CANONICAL", "drop-record-fill", leaves_output=True
        ),
        "bundle-manifest": Control(
            _bundle_manifest, "EXPECTED", "store-mode-0755", leaves_output=True
        ),
    }
)

# The builder's digest grammar as written in its source; three mutants widen it.
DIGEST_RULE = 're.compile(r"sha256:([0-9a-f]{64})")'

# In-memory edits of the real builder text: (exact unique original, replacement).
MUTANTS: Final[Mapping[str, tuple[tuple[str, str], ...]]] = MappingProxyType(
    {
        "parse-before-manifest-sha": (
            (
                "    if hashlib.sha256(content).hexdigest() != row.manifest_sha256:",
                (
                    "    _strict_json(content, _MANIFEST_JSON)\n"
                    "    if hashlib.sha256(content).hexdigest() != row.manifest_sha256:"
                ),
            ),
        ),
        "drop-manifest-size-pin": (
            (
                "before = _observe(path, row.manifest_bytes, _MANIFEST_CUSTODY)",
                "before = _observe(path, path.lstat().st_size, _MANIFEST_CUSTODY)",
            ),
        ),
        "stat-follows-link": (("before = path.lstat()", "before = path.stat()"),),
        "drop-descriptor-identities": (
            (
                "not stat.S_ISREG(opened.st_mode) or _identity(opened) != _identity(before)",
                "not stat.S_ISREG(opened.st_mode)",
            ),
            ("or _identity(after) != _identity(before)", "or False"),
        ),
        "drop-path-recheck": (("or _identity(path.lstat()) != _identity(before)", "or False"),),
        "drop-duplicate-key-check": (("if key in result:", "if False:"),),
        "drop-constant-hook": (("parse_constant=hooks.constant,", ""),),
        "drop-float-hook": (("parse_float=hooks.real,", ""),),
        "drop-integer-hook": (("parse_int=hooks.integer,", ""),),
        "drop-integer-range": (("if abs(value) > MAX_JSON_INTEGER:", "if False:"),),
        "drop-json-decode-code": (
            (
                "except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:",
                "except (UnicodeDecodeError, RecursionError) as exc:",
            ),
        ),
        "drop-object-kind": (("raise QualificationError(codes.kind)", "pass"),),
        "drop-schema-version": (("or version != MANIFEST_SCHEMA_VERSION", "or False"),),
        "drop-schema-version-type": (("or type(version) is not int", "or False"),),
        "drop-manifest-media-type": (('or data["mediaType"] != MANIFEST_MEDIA_TYPE', "or False"),),
        "drop-manifest-key-set": (("set(data) != MANIFEST_KEYS", "False"),),
        "drop-descriptor-key-set": (
            (
                "if type(value) is not dict or set(value) != DESCRIPTOR_KEYS:",
                "if type(value) is not dict:",
            ),
        ),
        "drop-config-media-type": (("if config.media_type != CONFIG_MEDIA_TYPE:", "if False:"),),
        "drop-model-layer-count": (
            (
                "kinds.count(MODEL_MEDIA_TYPE) != 1 or kinds.count(PARAMS_MEDIA_TYPE) != 1",
                "kinds.count(PARAMS_MEDIA_TYPE) != 1",
            ),
        ),
        "drop-params-layer-count": (
            (
                "kinds.count(MODEL_MEDIA_TYPE) != 1 or kinds.count(PARAMS_MEDIA_TYPE) != 1",
                "kinds.count(MODEL_MEDIA_TYPE) != 1",
            ),
        ),
        "drop-layer-bound": (("not 0 < len(value) <= MAX_LAYERS", "not 0 < len(value)"),),
        "widen-digest-case": ((DIGEST_RULE, 're.compile(r"sha256:([0-9a-fA-F]{64})")'),),
        "any-digest-algorithm": ((DIGEST_RULE, 're.compile(r"sha[0-9]+:([0-9a-f]{64})")'),),
        "widen-digest-length": ((DIGEST_RULE, 're.compile(r"sha256:([0-9a-f]{1,64})")'),),
        "digest-prefix-match": (("_DIGEST.fullmatch(digest)", "_DIGEST.match(digest)"),),
        "drop-size-lower-bound": (
            ("not 0 < size <= MAX_BLOB_BYTES", "not size <= MAX_BLOB_BYTES"),
        ),
        "drop-ustar-bound": (("not 0 < size <= MAX_BLOB_BYTES", "not 0 < size"),),
        "size-accepts-bool": (("if type(size) is not int or", "if not isinstance(size, int) or"),),
        "drop-json-blob-bound": (("if blob.size > MAX_JSON_BLOB_BYTES:", "if False:"),),
        "drop-model-format": (('config.get("model_format") != MODEL_FORMAT', "False"),),
        "drop-model-family": (('config.get("model_family") != row.model_family', "False"),),
        "drop-rootfs-type": (('or rootfs.get("type") != ROOTFS_TYPE', "or False"),),
        "config-plain-json": (
            ("config = _strict_json(content, _CONFIG_JSON)", "config = json.loads(content)"),
        ),
        "drop-layer-type-set": (
            (
                "if any(layer.media_type not in LAYER_MEDIA_TYPES for layer in layers):",
                "if False:",
            ),
        ),
        "drop-digest-uniqueness": (("if len(set(digests)) != len(digests):", "if False:"),),
        "drop-blobs-dir-check": (("if not stat.S_ISDIR(info.st_mode):", "if False:"),),
        "missing-blob-escapes": (("raise QualificationError(codes.missing) from exc", "raise"),),
        "drop-size-compare": (("if before.st_size != size:", "if False:"),),
        "drop-qualification-digest": (('raise QualificationError("BLOB_DIGEST")', "pass"),),
        "drop-copy-rehash": (('raise QualificationError("COPY_DIGEST")', "pass"),),
        "drop-cross-pass-identity": (("if _identity(before) != identity:", "if False:"),),
        "drop-gguf-magic": (("if magic != GGUF_MAGIC:", "if False:"),),
        "drop-gguf-version": (("if version != GGUF_VERSION:", "if False:"),),
        "drop-gguf-length": (("if len(head) < GGUF_HEADER.size:", "if False:"),),
        "drop-config-facts": (('raise QualificationError("CONFIG_FACTS")', "pass"),),
        "drop-diff-ids": (('or rootfs.get("diff_ids") != diff_ids', "or False"),),
        "drop-params-check": (("_strict_json(heads[params.sha256], _PARAMS_JSON)", "pass"),),
        "output-truncates": (
            ('with output.open("xb") as stream:', 'with output.open("wb") as stream:'),
        ),
        "normalise-model": (("row = _row(model)", "row = _row(model.lower())"),),
        "drop-closed-model-set": (('raise QualificationError("MODEL_UNKNOWN")', "pass"),),
        "enumerate-blobs-dir": (
            (
                '"""The blob directory is a real directory; it is checked, never listed."""',
                '"""Mutant: the directory is listed."""\n    list(path.iterdir())',
            ),
        ),
        "unbounded-read": (
            (
                "chunk = os.read(descriptor, min(CHUNK_BYTES, remaining))",
                "chunk = os.read(descriptor, remaining)",
            ),
        ),
        "mtime-from-output-name": (
            ("entry.mtime = 0", "entry.mtime = len(str(self._stream.name))"),
        ),
        "drop-record-fill": (("self.write(bytes(-self._tar_bytes % tarfile.RECORDSIZE))", "pass"),),
        "store-mode-0755": (('"mode": MODEL_STORE_MODE,', '"mode": "0755",'),),
    }
)


def _builder_text() -> str:
    return Path(builder.__file__).read_text(encoding="utf-8")


def _mutation_subject(source: str, mutant: str) -> tuple[str, str, str]:
    """Keep the original config-media mutation within its Llama parser boundary."""
    if mutant != "drop-config-media-type":
        return "", source, ""
    subject = next(
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name == "_parse_manifest"
    )
    lines = source.splitlines(keepends=True)
    start, stop = subject.lineno - 1, subject.end_lineno
    return "".join(lines[:start]), "".join(lines[start:stop]), "".join(lines[stop:])


def _mutant_module(monkeypatch: pytest.MonkeyPatch, mutant: str) -> ModuleType:
    """An executed copy of the real builder text with one named mutant applied in memory."""
    filename = builder.__file__
    source = _builder_text()
    for old, new in MUTANTS[mutant]:
        prefix, subject, suffix = _mutation_subject(source, mutant)
        assert subject.count(old) == 1, (mutant, old)
        source = prefix + subject.replace(old, new, 1) + suffix
    name = builder.__name__ + "_mutant"
    module = ModuleType(name)
    module.__file__ = filename
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source, filename, "exec"), module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


def test_every_named_mutant_belongs_to_a_control_and_applies_once() -> None:
    source = _builder_text()
    assert {control.mutant for control in CONTROLS.values()} == set(MUTANTS)
    for mutant, edits in MUTANTS.items():
        _, subject, _ = _mutation_subject(source, mutant)
        for old, new in edits:
            assert subject.count(old) == 1, old
            assert old != new


@pytest.mark.parametrize("case", sorted(CONTROLS))
def test_control_on_the_builder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    control = CONTROLS[case]
    assert control.run(tmp_path, monkeypatch, builder) == control.expected
    if not control.leaves_output:
        # A refusal before the output is created leaves no file, link or partial bundle.
        assert not (tmp_path / "out.tar.gz").exists(follow_symlinks=False)


@pytest.mark.parametrize("case", sorted(CONTROLS))
def test_named_mutant_turns_its_control_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    # Lessons 46 and 81: the same control, input and comparison run on the real builder and on
    # the builder text with the control's named mutant; the mutant must change the outcome.
    control = CONTROLS[case]
    healthy, changed = tmp_path / "healthy", tmp_path / "mutant"
    healthy.mkdir()
    changed.mkdir()
    assert control.run(healthy, monkeypatch, builder) == control.expected
    mutant = _mutant_module(monkeypatch, control.mutant)
    assert control.run(changed, monkeypatch, mutant) != control.expected


def test_approved_pin_is_the_measured_download() -> None:
    # RED if any approved value moves: the PROVENANCE.json local-model row of 2026-11-12 and the
    # measured config facts of its config blob.
    distilled = "hf.co/mradermacher/DeepSeek-V4-Pro-Qwen3.5-4B-GGUF:Q4_K_M"
    assert ("llama3.2:3b", "gemma4:e4b", distilled) == builder.MODELS
    assert {
        "llama3.2:3b": builder.ModelPin(
            model="llama3.2:3b",
            provider="ollama",
            source_url="https://registry.ollama.ai/v2/library/llama3.2/manifests/3b",
            manifest_bytes=1005,
            manifest_sha256="a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72",
            licence="Meta Llama 3.2 Community License",
            model_family="llama",
            file_type="Q4_K_M",
        ),
        "gemma4:e4b": builder.ModelPin(
            model="gemma4:e4b",
            provider="ollama",
            source_url="https://registry.ollama.ai/v2/library/gemma4/manifests/e4b",
            manifest_bytes=1552,
            manifest_sha256="dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c",
            licence="Apache-2.0",
            model_family="gemma4",
            file_type="Q4_K_M",
        ),
        distilled: builder.ModelPin(
            model=distilled,
            provider="ollama",
            source_url="https://huggingface.co/v2/mradermacher/DeepSeek-V4-Pro-Qwen3.5-4B-GGUF/manifests/Q4_K_M",
            manifest_bytes=863,
            manifest_sha256="97774855e4614551cafba03a44076b4982f17a0eaa1da866e944597bfb62d331",
            licence="Apache-2.0",
            model_family="qwen35",
            file_type="unknown",
        ),
    } == builder.PINS


def test_provider_is_the_catalog_ollama_id() -> None:
    # RED if the provider leaves the closed ProviderId catalogue (e.g. "local" or "llama").
    assert builder.PINS[MODEL].provider == ProviderId.OLLAMA.value == "ollama"
    assert ProviderId(builder.PINS[MODEL].provider) is ProviderId.OLLAMA


def test_bundle_members_are_verbatim_with_fixed_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # RED if a member is re-encoded, renamed, unsorted or carries host metadata, if a blob the
    # manifest names is missing, or if the bundle claims an IMAGE CLI tree for the model store.
    inputs = _prepare(tmp_path, monkeypatch)
    builder.build_bundle(MODEL, inputs.manifest, inputs.blobs, inputs.output)
    expected = _expected_members(inputs)
    with tarfile.open(inputs.output, mode="r:gz") as archive:
        members = archive.getmembers()
        assert [member.name for member in members] == sorted(expected)
        for member in members:
            assert member.isreg()
            assert (member.uid, member.gid, member.mtime, member.mode) == (0, 0, 0, 0o644)
            assert member.uname == member.gname == ""
            stream = archive.extractfile(member)
            assert stream is not None
            assert stream.read() == expected[member.name]
    manifest = expected["manifest.json"]
    assert b"brain.cli.tree" not in manifest
    assert b"tree_sha256" not in manifest
    assert json.loads(manifest)["installed_layout_measured"] is False


def test_report_states_the_identity_and_no_claims(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # RED if tar_sha256 is not the uncompressed stream, a count is wrong, or a no-claim flag
    # (signature, executed, installed, loaded, measured layout) turns true.
    inputs = _prepare(tmp_path, monkeypatch)
    report = builder.build_bundle(MODEL, inputs.manifest, inputs.blobs, inputs.output)
    bundle = inputs.output.read_bytes()
    tar = gzip.decompress(bundle)
    contents = [content for _, content in inputs.contents()]
    assert report == {
        "status": "BUNDLE_BUILT_RUNTIME_OPEN",
        "format": "trader.ollama-model-bundle.v1",
        "provider": "ollama",
        "model": "llama3.2:3b",
        "version": "3b",
        "tar_bytes": len(tar),
        "tar_sha256": _sha(tar),
        "bundle_bytes": len(bundle),
        "bundle_sha256": _sha(bundle),
        "artifact_sha256": _sha(inputs.vendor),
        "blob_count": 6,
        "blob_bytes": sum(len(content) for content in contents),
        "installed_layout_measured": False,
        "open_reason": "MODEL_STORE_CONTRACT_OPEN",
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "loaded": False,
    }
    assert len(tar) % RECORD == 0
    # The fixed header equals the one gzip.GzipFile writes with no name, MTIME 0 and level 9,
    # as the other bundle builders use it.
    reference = io.BytesIO()
    with gzip.GzipFile(fileobj=reference, mode="wb", filename="", mtime=0) as zipped:
        zipped.write(b"")
    assert bundle[:10] == GZIP_HEADER == reference.getvalue()[:10]


def test_two_builds_are_byte_identical_with_equal_tar_sha256(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # RED if host data reaches the stream (mtime-from-output-name, executed in CONTROLS).
    inputs = _prepare(tmp_path, monkeypatch)
    first, second = tmp_path / "first.tar.gz", tmp_path / "second.tar.gz"
    one = builder.build_bundle(MODEL, inputs.manifest, inputs.blobs, first)
    two = builder.build_bundle(MODEL, inputs.manifest, inputs.blobs, second)
    assert first.read_bytes() == second.read_bytes()
    assert one["tar_sha256"] == two["tar_sha256"] == _sha(gzip.decompress(first.read_bytes()))
    assert one == two


def test_a_refusal_during_the_copy_leaves_no_complete_gzip_member(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # RED if the refusal path still ends the member (a finally that writes the trailer): the
    # partial stream would then decompress as a complete gzip file.
    assert _changed_in_place(tmp_path, monkeypatch, builder) == "COPY_DIGEST changed=1"
    partial = (tmp_path / "out.tar.gz").read_bytes()
    assert partial[:10] == GZIP_HEADER
    engine = zlib.decompressobj(wbits=31)
    engine.decompress(partial)
    assert not engine.eof
    with pytest.raises(EOFError):
        gzip.decompress(partial)


@pytest.mark.parametrize(
    "change",
    [
        # RED if a table holding a second, unapproved model is accepted.
        pytest.param(
            lambda row: {MODEL: row, "llama3.2:1b": dataclasses.replace(row, model="llama3.2:1b")},
            id="extra-row",
        ),
        # RED if the row is not compared with the model it is filed under.
        pytest.param(
            lambda row: {MODEL: dataclasses.replace(row, model="llama3.2:1b")}, id="foreign-row"
        ),
        # RED if the provider is not the catalogue's ollama id.
        pytest.param(
            lambda row: {MODEL: dataclasses.replace(row, provider="local")}, id="provider"
        ),
        # RED if the source URL may name another tag.
        pytest.param(
            lambda row: {
                MODEL: dataclasses.replace(row, source_url=row.source_url.replace("/3b", "/1b"))
            },
            id="source-url",
        ),
        # RED if the manifest pin is not checked as lowercase hex before it is compared.
        pytest.param(
            lambda row: {
                MODEL: dataclasses.replace(row, manifest_sha256=row.manifest_sha256.upper())
            },
            id="upper-hex",
        ),
        # RED if an empty licence label is accepted.
        pytest.param(lambda row: {MODEL: dataclasses.replace(row, licence="")}, id="licence"),
    ],
)
def test_pin_table_is_closed_and_bound_to_its_model(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: Callable[[builder.ModelPin], dict[str, builder.ModelPin]],
) -> None:
    inputs = _prepare(tmp_path, monkeypatch)
    table = {**builder.PINS, **change(builder.PINS[MODEL])}
    monkeypatch.setattr(builder, "PINS", MappingProxyType(table))
    assert _outcome(builder, inputs) == "PIN_TABLE"
    assert not inputs.output.exists(follow_symlinks=False)


def test_main_reports_and_refuses_with_closed_reasons(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _prepare(tmp_path, monkeypatch)
    source = [
        "--model",
        MODEL,
        "--manifest",
        str(inputs.manifest),
        "--blobs-dir",
        str(inputs.blobs),
    ]
    args = [*source, "--output", str(inputs.output)]
    assert builder.main(args) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "BUNDLE_BUILT_RUNTIME_OPEN"
    before = inputs.output.read_bytes()
    # RED if a second run overwrites the bundle or reports it as built.
    assert builder.main(args) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "OUTPUT_EXISTS"}
    assert inputs.output.read_bytes() == before
    # RED if a model outside the closed table (the approved but OPEN Qwen) is built.
    assert builder.main(["--model", "qwen3.5:other", *source[2:], *args[6:]]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "MODEL_UNKNOWN"}
    # RED if an OS error's text (here a path) is echoed instead of the closed reason.
    hidden = tmp_path / "no-such-directory-7f3a" / "out.tar.gz"
    assert builder.main([*source, "--output", str(hidden)]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"status": "REFUSED", "reason": "INPUT_INVALID"}
    assert "no-such-directory" not in captured.out + captured.err


# Qwen's original registry shape differs from Llama: one projector, explicit origins,
# runner/format fields, and no rootfs in the config. These are independent fixture literals.
QWEN = "qwen3.5:2b-q4_K_M"
QWEN_PROJECTOR_TYPE = "application/vnd.ollama.image.projector"
QWEN_MODEL_BYTES = b"GGUF" + struct.pack("<IQQ", 3, 7, 5) + b"synthetic qwen weights"
QWEN_PROJECTOR_BYTES = b"GGUF" + struct.pack("<IQQ", 3, 9, 4) + b"synthetic qwen projector"
QWEN_CONFIG = (
    b'{"model_format":"gguf","model_family":"qwen35","model_families":["qwen35"],'
    b'"model_type":"1.9B","file_type":"Q4_K_M","renderer":"qwen3.5",'
    b'"parser":"qwen3.5","requires":"0.30.0"}'
)
QWEN_LAYERS: Final[Layers] = (
    (QWEN_PROJECTOR_TYPE, QWEN_PROJECTOR_BYTES),
    (MODEL_TYPE, QWEN_MODEL_BYTES),
    (TEMPLATE_TYPE, b"qwen template"),
    (LICENSE_TYPE, b"synthetic Apache-2.0"),
    (PARAMS_TYPE, b'{"temperature":1}'),
)


def _qwen_inputs(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    config: bytes = QWEN_CONFIG,
    layers: Layers = QWEN_LAYERS,
    edit: Callable[[dict[str, object]], None] | None = None,
) -> Inputs:
    data: dict[str, object] = {
        "schemaVersion": 2,
        "mediaType": MANIFEST_TYPE,
        "config": _descriptor(CONFIG_TYPE, config),
        "layers": [
            {
                **_descriptor(media, body),
                **({"from": "mmproj.gguf" if index == 0 else "model.gguf"} if index < 2 else {}),
            }
            for index, (media, body) in enumerate(layers)
        ],
        "runner": "llamacpp",
        "format": "gguf",
    }
    if edit is not None:
        edit(data)
    vendor = json.dumps(data, separators=(",", ":")).encode("ascii")
    # Explicit historical codec fixture; Qwen2B is absent from the selected public catalogue.
    row = builder.ModelPin(
        QWEN,
        "ollama",
        "https://registry.ollama.ai/v2/library/qwen3.5/manifests/2b-q4_K_M",
        len(vendor),
        _sha(vendor),
        "Apache-2.0",
        "qwen35",
        "Q4_K_M",
    )
    monkeypatch.setattr(builder, "MODELS", (*builder.MODELS, QWEN))
    monkeypatch.setattr(builder, "PINS", MappingProxyType({**builder.PINS, QWEN: row}))
    blobs = root / "blobs"
    blobs.mkdir()
    for body in (config, *(body for _, body in layers)):
        (blobs / f"sha256-{_sha(body)}").write_bytes(body)
    manifest = root / "vendor.json"
    manifest.write_bytes(vendor)
    return Inputs(root, manifest, blobs, root / "out.tar.gz", vendor, config, layers)


def test_qwen_historical_codec_is_not_a_selected_public_model() -> None:
    """Historical codec controls do not restore the retired Qwen2B public selection."""
    assert builder.QWEN_MODEL == QWEN == "qwen3.5:2b-q4_K_M"
    assert QWEN not in builder.MODELS
    assert QWEN not in builder.PINS
    with pytest.raises(builder.QualificationError) as caught:
        builder._row(QWEN)
    assert caught.value.args == ("MODEL_UNKNOWN",)


def test_qwen_build_keeps_original_vendor_and_both_gguf_heads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dropping projector data or rewriting from/runner metadata changes the observed bundle."""
    inputs = _qwen_inputs(tmp_path, monkeypatch)
    report = builder.build_bundle(QWEN, inputs.manifest, inputs.blobs, inputs.output)
    with tarfile.open(inputs.output, mode="r:gz") as archive:
        content = {}
        for member in archive.getmembers():
            stream = archive.extractfile(member)
            assert stream is not None
            content[member.name] = stream.read()
    assert (
        content["artifact/manifests/registry.ollama.ai/library/qwen3.5/2b-q4_K_M"] == inputs.vendor
    )
    data = json.loads(content["manifest.json"])
    assert data["gguf"] == {"version": 3, "tensor_count": 7, "kv_count": 5}
    assert data["projector_gguf"] == {"version": 3, "tensor_count": 9, "kv_count": 4}
    assert data["config_facts"] == {
        "model_format": "gguf",
        "model_family": "qwen35",
        "file_type": "Q4_K_M",
        "architecture": None,
        "os": None,
    }
    assert (
        data["installed"],
        data["loaded"],
        data["executed"],
        data["installed_layout_measured"],
    ) == (False, False, False, False)
    assert report["blob_count"] == 6
    again = tmp_path / "again.tar.gz"
    second = builder.build_bundle(QWEN, inputs.manifest, inputs.blobs, again)
    assert again.read_bytes() == inputs.output.read_bytes()
    assert second["tar_sha256"] == report["tar_sha256"]


@pytest.mark.parametrize(("field", "value"), [("runner", "other"), ("format", "onnx")])
def test_qwen_refuses_changed_vendor_dialect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str, value: str
) -> None:
    """A parser that ignores the Qwen runner/format fields admits these re-pinned fixtures."""
    inputs = _qwen_inputs(tmp_path, monkeypatch, edit=lambda data: data.__setitem__(field, value))
    assert _outcome(builder, inputs, QWEN) == "MANIFEST_SCHEMA"
    assert not inputs.output.exists()


@pytest.mark.parametrize(
    ("index", "origin"), [(0, "model.gguf"), (1, "mmproj.gguf"), (0, "../mmproj.gguf")]
)
def test_qwen_refuses_wrong_layer_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, index: int, origin: str
) -> None:
    """Accepting an arbitrary from field fails this original layer-origin contract."""

    def change(data: dict[str, object]) -> None:
        layers = data["layers"]
        assert isinstance(layers, list)
        layers[index]["from"] = origin

    inputs = _qwen_inputs(tmp_path, monkeypatch, edit=change)
    assert _outcome(builder, inputs, QWEN) == "MANIFEST_SCHEMA"
    assert not inputs.output.exists()


def test_qwen_refuses_projector_with_wrong_gguf_magic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Removing the separate projector check admits a re-pinned corrupt projector."""
    layers = ((QWEN_PROJECTOR_TYPE, b"BAD!" + QWEN_PROJECTOR_BYTES[4:]), *QWEN_LAYERS[1:])
    inputs = _qwen_inputs(tmp_path, monkeypatch, layers=layers)
    assert _outcome(builder, inputs, QWEN) == "GGUF_MAGIC"
    assert not inputs.output.exists()


def test_qwen_requires_exact_config_fields(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The legacy rootfs config path must not bypass Qwen's exact config facts."""
    config = json.loads(QWEN_CONFIG)
    config["rootfs"] = {"type": "layers", "diff_ids": []}
    inputs = _qwen_inputs(tmp_path, monkeypatch, config=json.dumps(config).encode("ascii"))
    assert _outcome(builder, inputs, QWEN) == "QWEN_CONFIG_FACTS"
    assert not inputs.output.exists()


@pytest.mark.parametrize("change", ["missing-projector", "extra-projector", "missing-from"])
def test_qwen_requires_one_projector_with_its_original_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    """Ignoring projector count or origin must not admit a re-pinned manifest variant."""

    def edit(data: dict[str, object]) -> None:
        layers = data["layers"]
        assert isinstance(layers, list)
        if change == "missing-projector":
            layers.pop(0)
        elif change == "extra-projector":
            layers.insert(0, dict(layers[0]))
        else:
            layers[0].pop("from")

    inputs = _qwen_inputs(tmp_path, monkeypatch, edit=edit)
    expected = "MANIFEST_SCHEMA" if change == "missing-from" else "MANIFEST_LAYER_COUNT"
    assert _outcome(builder, inputs, QWEN) == expected
    assert not inputs.output.exists()


def test_qwen_projector_control_detects_the_removed_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Execute the same corrupt-projector input with the actual decoding line removed."""
    inputs = _qwen_inputs(
        tmp_path,
        monkeypatch,
        layers=((QWEN_PROJECTOR_TYPE, b"BAD!" + QWEN_PROJECTOR_BYTES[4:]), *QWEN_LAYERS[1:]),
    )
    assert _outcome(builder, inputs, QWEN) == "GGUF_MAGIC"
    source = _builder_text()
    anchor = "projector = _gguf(heads[projectors[0].sha256]) if projectors else None"
    assert source.count(anchor) == 1
    mutant = ModuleType(builder.__name__ + "_qwen_projector_mutant")
    mutant.__file__ = str(builder.__file__)
    monkeypatch.setitem(sys.modules, mutant.__name__, mutant)
    exec(  # noqa: S102 - exact source mutant
        compile(
            source.replace(anchor, "projector = {} if projectors else None"),
            str(builder.__file__),
            "exec",
        ),
        mutant.__dict__,
    )
    historical = builder.PINS[QWEN]
    row = mutant.ModelPin(
        model=historical.model,
        provider=historical.provider,
        source_url=historical.source_url,
        manifest_bytes=len(inputs.vendor),
        manifest_sha256=_sha(inputs.vendor),
        licence=historical.licence,
        model_family=historical.model_family,
        file_type=historical.file_type,
    )
    monkeypatch.setattr(mutant, "MODELS", (*mutant.MODELS, QWEN))
    monkeypatch.setattr(mutant, "PINS", MappingProxyType({**mutant.PINS, QWEN: row}))
    assert _outcome(mutant, inputs, QWEN) == "BUILT"


# Original small public metadata only; no GGUF weight bytes or cache dependency.
GEMMA_ORIGINAL_MANIFEST = (
    b'{"schemaVersion":2,"mediaType":"application/vnd.docker.distribution.manifest.v2+json"'
    b',"config":{"mediaType":"application/vnd.docker.container.image.v1+json","digest":"sha'
    b'256:7ca1ae564b24fefd47da34cc579b906b75024860ed4e5bfbfa6d6cbd9777cee5","size":241},"la'
    b'yers":[{"mediaType":"application/vnd.ollama.image.model","digest":"sha256:370c2879f17'
    b'648d337b0ab4e208fdce348e24d1060064e93d7645daafd56d39c","size":5493439296,"from":"gemm'
    b'a4-validation-20260929:e4b-imatrix-attention-q6-q8-draft2"},{"mediaType":"application'
    b'/vnd.ollama.image.projector","digest":"sha256:4cb21b935cd7e79daed76f3154e82f2f160ad7a'
    b'9d8d22cb5f14c7b93d5fb38ba","size":991552256,"from":"gemma4-validation-20260929:e4b-im'
    b'atrix-attention-q6-q8-draft2"},{"mediaType":"application/vnd.ollama.image.draft","dig'
    b'est":"sha256:05612e54110f8f68bade01dfcc546cdc6914d11dde0b650a65f263f0f87bbbd2","size"'
    b':98653280,"from":"gemma4-validation-20260929:e4b-imatrix-attention-q6-q8-draft2"},{"m'
    b'ediaType":"application/vnd.ollama.image.template","digest":"sha256:b507b9c2f6ca642bff'
    b'cd06665ea7c91f235fd32daeefdf875a0f938db05fb315","size":13,"from":"gemma4-validation-2'
    b'0260929:e4b-imatrix-attention-q6-q8-draft2"},{"mediaType":"application/vnd.ollama.ima'
    b'ge.license","digest":"sha256:7339fa418c9ad3e8e12e74ad0fd26a9cc4be8703f9c110728a992b19'
    b'3be85cb2","size":11355,"from":"gemma4-validation-20260929:e4b-imatrix-attention-q6-q8'
    b'-draft2"},{"mediaType":"application/vnd.ollama.image.params","digest":"sha256:2365fbb'
    b'6d97bf654fdda0353b7505baa2254c662122cff0f153e4b47e6220ded","size":64}],"runner":"llam'
    b'acpp","format":"gguf"}'
)
GEMMA_ORIGINAL_CONFIG = (
    b'{"model_format":"gguf","model_family":"gemma4","model_families":["gemma4"],"model_typ'
    b'e":"7.5B","file_type":"Q4_K_M","renderer":"gemma4","parser":"gemma4","requires":"0.30'
    b'.9","draft":{"model_format":"gguf","architecture":"gemma4-assistant"}}\n'
)


def test_gemma_exact_original_metadata_and_large_descriptors_are_pinned() -> None:
    assert len(GEMMA_ORIGINAL_MANIFEST) == 1552
    assert (
        _sha(GEMMA_ORIGINAL_MANIFEST)
        == "dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c"
    )
    assert len(GEMMA_ORIGINAL_CONFIG) == 241
    assert (
        _sha(GEMMA_ORIGINAL_CONFIG)
        == "7ca1ae564b24fefd47da34cc579b906b75024860ed4e5bfbfa6d6cbd9777cee5"
    )
    row = builder._row("gemma4:e4b")
    blobs = builder._model_manifest(GEMMA_ORIGINAL_MANIFEST, row)
    assert len(blobs) == 7
    assert sum(blob.size for blob in blobs) == 6_583_656_505
    assert [blob.size for blob in blobs[1:4]] == [5_493_439_296, 991_552_256, 98_653_280]
    assert blobs[5].media_type == "application/vnd.ollama.image.license"
    assert (blobs[5].size, blobs[5].sha256) == (
        11355,
        "7339fa418c9ad3e8e12e74ad0fd26a9cc4be8703f9c110728a992b193be85cb2",
    )
    assert row.licence == "Apache-2.0"
    assert builder._config_facts(GEMMA_ORIGINAL_CONFIG, blobs[1:], row) == {
        "model_format": "gguf",
        "model_family": "gemma4",
        "file_type": "Q4_K_M",
        "architecture": None,
        "os": None,
    }
    assert "rootfs" not in json.loads(GEMMA_ORIGINAL_CONFIG)
    assert builder._retained(blobs[3]) == 24
