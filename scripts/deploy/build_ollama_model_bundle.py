"""Qualify the selected Llama, Jackrong and Gemma models into offline B10/B14 bundles.

Phase 8 follows P8-LOCAL-MODELS-LLAMA-JACKRONG-GEMMA4E4B-20261201. Brain plan B10/B14
delivers the model data through three closed pin rows. The original Llama/Jackrong provenance
is retained. Gemma's manifest/config/license pins come from the small public discovery record
under .cache/integration/p8-resume-20261201/model-proof/gemma4-e4b-discovery; its large weights
are qualified only when their actual bytes pass the streaming checks.
The Gemma4 E4B row binds its original llamacpp/GGUF child, including the projector, external
draft and literal from fields. The Ollama server is separate; this tool does not install it.
The distilled Qwen 4B row binds the approved Hugging Face registry manifest, including the
publisher's projector, template and params verbatim. Its candidate store uses the hf.co name.

Qualification, all of it before the output file exists:
- The vendor manifest is one no-follow snapshot: lstat regular, O_NOFOLLOW open, fstat identity
  at open and after the read, and a path re-check. Its exact size and SHA256 equal the pin BEFORE
  it is parsed. It is then strict JSON (duplicate keys, NaN/Infinity and out-of-range numbers are
  refused with closed codes), a Docker image manifest v2 whose config is the image-config
  descriptor and whose layers come only from the selected row's closed metadata shape,
  with exactly one model and one params layer. Gemma additionally binds its original
  projector/draft and runner/format/from metadata. Every digest is sha256 plus
  64 lowercase hex
  and unique; every size is an integer above zero that a USTAR header can hold.
- Only the blobs the manifest names are opened, as <blobs-dir>/sha256-<hex>; the directory is
  checked with lstat and never enumerated. Each blob gets the same custody, its exact size and a
  streaming SHA256 equal to its digest; no blob is read whole (the model layer is 2,019,377,376
  bytes).
- The config blob is strict JSON stating model_format gguf and the pinned family and file type,
  under that row's original config shape. Architecture and os are recorded as DATA only
  (the original bytes are already pinned by digest).
- The model layer starts with the GGUF magic and version 3; its tensor and KV counts are DATA
  (read-only measurement of 2026-11-12: version 3, 255 tensors, 30 KV). The params blob is a
  strict JSON object.

Bundle: one deterministic USTAR stream (sorted names, regular 0644 members, mtime 0, uid/gid 0,
empty owner names, two end blocks and the 10240-byte record fill of tarfile), written once in
bounded chunks into one gzip member with the fixed header (no name, MTIME 0, XFL 2, OS 255).
Members: manifest.json (the bundle manifest), the vendor manifest verbatim at
artifact/manifests/registry.ollama.ai/library/<name>/<tag>, and every blob verbatim at
artifact/blobs/sha256-<hex>. Each blob is re-read, re-hashed and compared with its digest and its
qualified identity while it is copied. The output is created exclusively; a refusal after that
leaves an incomplete gzip member without its trailer, and it is never reported as built.

The trader.ollama-model-bundle.v1 manifest describes the pinned registry manifest and blobs. It has
no platform, binary or CLI-tree keys: the weights are data, and the config's architecture is
DATA only. It records the candidate model-store layout of install-ai-tools.sh (the OLLAMA_MODELS
root /data/ollama/models at line 981, manifests/registry.ollama.ai/library/<name>/<tag> at line
998, blobs/sha256-<hex> at line 1022) with installed_layout_measured false, and NO
brain.cli.tree.v1 digest: brain plan 3.1 puts the store at /data/ollama/models, owned by
ai-local with mode 0700, not in the root-owned IMAGE CLI tree that
deploy/router/brain_root_policy.py measures. The store contract stays open
(MODEL_STORE_CONTRACT_OPEN).

Identity: tar_sha256, the SHA256 of the uncompressed stream hashed while it is written, is the
encoder-independent identity of the bundle; bundle_sha256 identifies only this gzip file.
Nothing is run, installed, loaded or downloaded, and no signature is verified: the registry
manifest is unsigned and the pin is the only authority. The provider value is
trader_domain.brain_catalog ProviderId.OLLAMA, written as a literal because this tool is
stdlib-only.
"""

import argparse
import hashlib
import json
import math
import os
import re
import stat
import struct
import tarfile
import zlib
from collections.abc import Generator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import BinaryIO, Final, NoReturn

BUNDLE_FORMAT: Final = "trader.ollama-model-bundle.v1"
ARTIFACT_FORMAT: Final = "ollama-registry-v2"
QUALIFICATION: Final = "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN"
OPEN_REASON: Final = "MODEL_STORE_CONTRACT_OPEN"
STATUS_BUILT: Final = "BUNDLE_BUILT_RUNTIME_OPEN"
# The value of trader_domain.brain_catalog ProviderId.OLLAMA (brain_catalog.py line 48).
PROVIDER: Final = "ollama"
QWEN_MODEL: Final = "qwen3.5:2b-q4_K_M"
GEMMA_MODEL: Final = "gemma4:e4b"
GEMMA_FROM: Final = "gemma4-validation-20260929:e4b-imatrix-attention-q6-q8-draft2"
DISTILLED_REPOSITORY: Final = "mradermacher/DeepSeek-V4-Pro-Qwen3.5-4B-GGUF"
DISTILLED_MODEL: Final = f"hf.co/{DISTILLED_REPOSITORY}:Q4_K_M"
MODELS: Final = ("llama3.2:3b", GEMMA_MODEL, DISTILLED_MODEL)
REGISTRY: Final = "registry.ollama.ai"
NAMESPACE: Final = "library"
MANIFEST_MEMBER: Final = "manifest.json"
ARTIFACT_DIRECTORY: Final = "artifact"
# install-ai-tools.sh lines 981, 998 and 1022 name the store root and its layout; brain plan
# 3.1 names its owner and mode. Candidate DATA, never a measured installation.
MODEL_STORE_VARIABLE: Final = "OLLAMA_MODELS"
MODEL_STORE_ROOT: Final = "/data/ollama/models"
MODEL_STORE_OWNER: Final = "ai-local"
MODEL_STORE_MODE: Final = "0700"

MANIFEST_SCHEMA_VERSION: Final = 2
MANIFEST_MEDIA_TYPE: Final = "application/vnd.docker.distribution.manifest.v2+json"
CONFIG_MEDIA_TYPE: Final = "application/vnd.docker.container.image.v1+json"
MODEL_MEDIA_TYPE: Final = "application/vnd.ollama.image.model"
PROJECTOR_MEDIA_TYPE: Final = "application/vnd.ollama.image.projector"
DRAFT_MEDIA_TYPE: Final = "application/vnd.ollama.image.draft"
TEMPLATE_MEDIA_TYPE: Final = "application/vnd.ollama.image.template"
LICENSE_MEDIA_TYPE: Final = "application/vnd.ollama.image.license"
PARAMS_MEDIA_TYPE: Final = "application/vnd.ollama.image.params"
LAYER_MEDIA_TYPES: Final = frozenset(
    {MODEL_MEDIA_TYPE, TEMPLATE_MEDIA_TYPE, LICENSE_MEDIA_TYPE, PARAMS_MEDIA_TYPE}
)
JSON_MEDIA_TYPES: Final = frozenset({CONFIG_MEDIA_TYPE, PARAMS_MEDIA_TYPE})
MANIFEST_KEYS: Final = frozenset({"schemaVersion", "mediaType", "config", "layers"})
DESCRIPTOR_KEYS: Final = frozenset({"mediaType", "digest", "size"})
MAX_LAYERS: Final = 16
MAX_MANIFEST_BYTES: Final = 64 * 1024
MAX_JSON_BLOB_BYTES: Final = 64 * 1024
# The USTAR size field holds 11 octal digits.
MAX_BLOB_BYTES: Final = 8**11 - 1
MAX_JSON_INTEGER_DIGITS: Final = 19
MAX_JSON_INTEGER: Final = 2**63 - 1
MODEL_FORMAT: Final = "gguf"
ROOTFS_TYPE: Final = "layers"
GGUF_MAGIC: Final = b"GGUF"
GGUF_VERSION: Final = 3
# Magic, uint32 version, uint64 tensor count and uint64 metadata KV count, little-endian.
GGUF_HEADER: Final = struct.Struct("<4sIQQ")
CHUNK_BYTES: Final = 1024 * 1024
MEMBER_MODE: Final = 0o644
TAR_END_BLOCKS: Final = 2
GZIP_LEVEL: Final = 9
# RFC 1952 member header: magic, deflate, no flags or name, MTIME 0, XFL 2 (level 9), OS 255.
GZIP_HEADER: Final = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
GZIP_SIZE_MASK: Final = 0xFFFFFFFF
_OPEN_FLAGS: Final[int] = (
    os.O_RDONLY
    | getattr(os, "O_BINARY", 0)
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_NONBLOCK", 0)
    | getattr(os, "O_CLOEXEC", 0)
)
_SHA256_HEX: Final = re.compile(r"[0-9a-f]{64}")
_DIGEST: Final = re.compile(r"sha256:([0-9a-f]{64})")
_MODEL_TEXT: Final = re.compile(r"([a-z0-9][a-z0-9._-]{0,63}):([a-z0-9][a-z0-9._-]{0,63})")

type Identity = tuple[int, int, int, int, int]


class QualificationError(ValueError):
    """Fixed diagnostic with no untrusted path, manifest, blob or account data."""


@dataclass(frozen=True, slots=True)
class ModelPin:
    """One approved Ollama registry model: its manifest pin and the config facts it must state."""

    model: str
    provider: str
    source_url: str
    manifest_bytes: int
    manifest_sha256: str
    licence: str
    model_family: str
    file_type: str


PINS: Final[Mapping[str, ModelPin]] = MappingProxyType(
    {
        # PROVENANCE.json local-model row (VERIFIED, 2026-11-12): the registry manifest of the
        # tag, 1005 bytes without a trailing LF. Family and file type are its config facts; the
        # licence label is DATA.
        "llama3.2:3b": ModelPin(
            model="llama3.2:3b",
            provider="ollama",
            source_url="https://registry.ollama.ai/v2/library/llama3.2/manifests/3b",
            manifest_bytes=1005,
            manifest_sha256="a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72",
            licence="Meta Llama 3.2 Community License",
            model_family="llama",
            file_type="Q4_K_M",
        ),
        # Public metadata discovery 2026-12-01: exact original GGUF child. The three
        # large GGUF blobs remain unqualified until their bytes are actually streamed.
        GEMMA_MODEL: ModelPin(
            model=GEMMA_MODEL,
            provider="ollama",
            source_url="https://registry.ollama.ai/v2/library/gemma4/manifests/e4b",
            manifest_bytes=1552,
            manifest_sha256="dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c",
            licence="Apache-2.0",
            model_family="gemma4",
            file_type="Q4_K_M",
        ),
        # The approved GGUF distribution at 3b746d1e binds the model and projector LFS IDs.
        # Q4_K_M is its published tag; its original registry config declares file_type unknown.
        DISTILLED_MODEL: ModelPin(
            model=DISTILLED_MODEL,
            provider="ollama",
            source_url=f"https://huggingface.co/v2/{DISTILLED_REPOSITORY}/manifests/Q4_K_M",
            manifest_bytes=863,
            manifest_sha256="97774855e4614551cafba03a44076b4982f17a0eaa1da866e944597bfb62d331",
            licence="Apache-2.0",
            model_family="qwen35",
            file_type="unknown",
        ),
    }
)


@dataclass(frozen=True, slots=True)
class Blob:
    """One descriptor of the vendor manifest: media type, SHA256 hex digits and exact size."""

    media_type: str
    sha256: str
    size: int

    @property
    def file_name(self) -> str:
        """The blob's file name in the vendor blob directory and in the model store."""
        return f"sha256-{self.sha256}"


@dataclass(frozen=True, slots=True)
class _Codes:
    """The closed refusal codes of one custody read."""

    missing: str
    not_regular: str
    size: str
    changed: str


@dataclass(frozen=True, slots=True)
class _JsonCodes:
    """The closed refusal codes of one strict JSON document."""

    invalid: str
    duplicate: str
    non_finite: str
    integer: str
    kind: str


@dataclass(frozen=True, slots=True)
class _Qualified:
    """What qualification measured: each blob's identity, the config facts and the GGUF DATA."""

    identities: Mapping[str, Identity]
    config: Mapping[str, str | None]
    gguf: Mapping[str, int]
    projector: Mapping[str, int] | None = None
    draft: Mapping[str, int] | None = None


_MANIFEST_CUSTODY: Final = _Codes(
    "MANIFEST_MISSING", "MANIFEST_NOT_REGULAR", "MANIFEST_PIN", "MANIFEST_CHANGED"
)
_BLOB_CUSTODY: Final = _Codes("BLOB_MISSING", "BLOB_NOT_REGULAR", "BLOB_SIZE", "BLOB_CHANGED")
_MANIFEST_JSON: Final = _JsonCodes(
    "MANIFEST_JSON",
    "MANIFEST_DUPLICATE_KEY",
    "MANIFEST_NON_FINITE",
    "MANIFEST_INTEGER",
    "MANIFEST_SCHEMA",
)
_CONFIG_JSON: Final = _JsonCodes(
    "CONFIG_JSON", "CONFIG_DUPLICATE_KEY", "CONFIG_NON_FINITE", "CONFIG_INTEGER", "CONFIG_TYPE"
)
_PARAMS_JSON: Final = _JsonCodes(
    "PARAMS_JSON", "PARAMS_DUPLICATE_KEY", "PARAMS_NON_FINITE", "PARAMS_INTEGER", "PARAMS_TYPE"
)


def _parts(model: str) -> tuple[str, str]:
    """The registry name and tag of a model reference such as llama3.2:3b."""
    if model == QWEN_MODEL:
        return "qwen3.5", "2b-q4_K_M"
    if model == DISTILLED_MODEL:
        return DISTILLED_REPOSITORY, "Q4_K_M"
    match = _MODEL_TEXT.fullmatch(model)
    if match is None:
        raise QualificationError("PIN_TABLE")
    return match.group(1), match.group(2)


def _source_url(name: str, tag: str) -> str:
    if name == DISTILLED_REPOSITORY:
        return f"https://huggingface.co/v2/{name}/manifests/{tag}"
    return f"https://{REGISTRY}/v2/{NAMESPACE}/{name}/manifests/{tag}"


def _store_manifest(name: str, tag: str) -> str:
    if name == DISTILLED_REPOSITORY:
        return f"manifests/hf.co/{name}/{tag}"
    return f"manifests/{REGISTRY}/{NAMESPACE}/{name}/{tag}"


def _store_blob(blob: Blob) -> str:
    return f"blobs/{blob.file_name}"


def _member(store_path: str) -> str:
    return f"{ARTIFACT_DIRECTORY}/{store_path}"


def _row(model: str) -> ModelPin:
    """Return the fixed row of one model, read from the closed table at call time."""
    if model not in MODELS:
        raise QualificationError("MODEL_UNKNOWN")
    table = PINS
    if set(table) != set(MODELS):
        raise QualificationError("PIN_TABLE")
    row = table[model]
    name, tag = _parts(model)
    if (
        type(row) is not ModelPin
        or row.model != model
        or row.provider != PROVIDER
        or row.source_url != _source_url(name, tag)
        or type(row.manifest_bytes) is not int
        or not 0 < row.manifest_bytes <= MAX_MANIFEST_BYTES
        or _SHA256_HEX.fullmatch(row.manifest_sha256) is None
        or not row.licence
        or not row.model_family
        or not row.file_type
    ):
        raise QualificationError("PIN_TABLE")
    return row


def _identity(info: os.stat_result) -> Identity:
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns)


def _observe(path: Path, size: int, codes: _Codes) -> os.stat_result:
    """lstat one input: present, a regular file (a final symlink is not followed), exactly
    ``size`` bytes long."""
    try:
        before = path.lstat()
    except FileNotFoundError as exc:
        raise QualificationError(codes.missing) from exc
    if not stat.S_ISREG(before.st_mode):
        raise QualificationError(codes.not_regular)
    if before.st_size != size:
        raise QualificationError(codes.size)
    return before


def _chunks(path: Path, before: os.stat_result, codes: _Codes) -> Generator[bytes]:
    """Yield the exact bytes of the file ``before`` observed, at most CHUNK_BYTES per read.

    The descriptor must name that observation when it is opened and after the last read, the
    file must end at its observed size, and the path must still name it afterwards. ctime is
    compared only between observations of the same retained descriptor.
    """
    descriptor = os.open(path, _OPEN_FLAGS)
    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode) or _identity(opened) != _identity(before):
            raise QualificationError(codes.changed)
        remaining = before.st_size
        while remaining:
            chunk = os.read(descriptor, min(CHUNK_BYTES, remaining))
            if not chunk:
                raise QualificationError(codes.changed)
            remaining -= len(chunk)
            yield chunk
        after = os.fstat(descriptor)
        if (
            os.read(descriptor, 1)
            or _identity(after) != _identity(before)
            or after.st_ctime_ns != opened.st_ctime_ns
            or _identity(path.lstat()) != _identity(before)
        ):
            raise QualificationError(codes.changed)
    finally:
        os.close(descriptor)


class _StrictJson:
    """json.loads hooks that refuse what the default decoder accepts silently."""

    def __init__(self, codes: _JsonCodes) -> None:
        self._codes = codes

    def pairs(self, items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in items:
            if key in result:
                raise QualificationError(self._codes.duplicate)
            result[key] = value
        return result

    def constant(self, _name: str) -> NoReturn:
        raise QualificationError(self._codes.non_finite)

    def real(self, text: str) -> float:
        value = float(text)
        if not math.isfinite(value):
            raise QualificationError(self._codes.non_finite)
        return value

    def integer(self, text: str) -> int:
        if len(text.lstrip("-")) > MAX_JSON_INTEGER_DIGITS:
            raise QualificationError(self._codes.integer)
        value = int(text)
        if abs(value) > MAX_JSON_INTEGER:
            raise QualificationError(self._codes.integer)
        return value


def _strict_json(content: bytes, codes: _JsonCodes) -> dict[str, object]:
    """Decode one UTF-8 JSON object strictly; any other top-level value is refused."""
    hooks = _StrictJson(codes)
    try:
        value: object = json.loads(
            content.decode("utf-8"),
            object_pairs_hook=hooks.pairs,
            parse_constant=hooks.constant,
            parse_float=hooks.real,
            parse_int=hooks.integer,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise QualificationError(codes.invalid) from exc
    if type(value) is not dict:
        raise QualificationError(codes.kind)
    return value


def _vendor_manifest(path: Path, row: ModelPin) -> bytes:
    """One custody snapshot of the vendor manifest, equal to the pin before any parsing."""
    before = _observe(path, row.manifest_bytes, _MANIFEST_CUSTODY)
    with closing(_chunks(path, before, _MANIFEST_CUSTODY)) as chunks:
        content = b"".join(chunks)
    if hashlib.sha256(content).hexdigest() != row.manifest_sha256:
        raise QualificationError("MANIFEST_PIN")
    return content


def _descriptor(value: object) -> Blob:
    if type(value) is not dict or set(value) != DESCRIPTOR_KEYS:
        raise QualificationError("MANIFEST_SCHEMA")
    media_type, digest, size = value["mediaType"], value["digest"], value["size"]
    if type(media_type) is not str:
        raise QualificationError("MANIFEST_SCHEMA")
    match = _DIGEST.fullmatch(digest) if type(digest) is str else None
    if match is None:
        raise QualificationError("MANIFEST_DIGEST")
    if type(size) is not int or not 0 < size <= MAX_BLOB_BYTES:
        raise QualificationError("MANIFEST_SIZE")
    return Blob(media_type, match.group(1), size)


def _layers(value: object, *, distilled: bool) -> tuple[Blob, ...]:
    if type(value) is not list or not 0 < len(value) <= MAX_LAYERS:
        raise QualificationError("MANIFEST_LAYER_COUNT")
    layers = tuple(_descriptor(item) for item in value)
    if distilled:
        if tuple(layer.media_type for layer in layers) != (
            MODEL_MEDIA_TYPE,
            TEMPLATE_MEDIA_TYPE,
            PROJECTOR_MEDIA_TYPE,
            PARAMS_MEDIA_TYPE,
        ):
            raise QualificationError("DISTILLED_LAYER_LAYOUT")
        return layers
    if any(layer.media_type not in LAYER_MEDIA_TYPES for layer in layers):
        raise QualificationError("MANIFEST_LAYER_TYPE")
    kinds = [layer.media_type for layer in layers]
    if kinds.count(MODEL_MEDIA_TYPE) != 1 or kinds.count(PARAMS_MEDIA_TYPE) != 1:
        raise QualificationError("MANIFEST_LAYER_COUNT")
    return layers


def _parse_manifest(content: bytes, *, distilled: bool = False) -> tuple[Blob, ...]:
    """Return the config descriptor followed by the layers, in manifest order."""
    data = _strict_json(content, _MANIFEST_JSON)
    version = data.get("schemaVersion")
    if (
        set(data) != MANIFEST_KEYS
        or type(version) is not int
        or version != MANIFEST_SCHEMA_VERSION
        or data["mediaType"] != MANIFEST_MEDIA_TYPE
    ):
        raise QualificationError("MANIFEST_SCHEMA")
    config = _descriptor(data["config"])
    if config.media_type != CONFIG_MEDIA_TYPE:
        raise QualificationError("MANIFEST_CONFIG")
    blobs = (config, *_layers(data["layers"], distilled=distilled))
    digests = [blob.sha256 for blob in blobs]
    if len(set(digests)) != len(digests):
        raise QualificationError("MANIFEST_DIGEST_DUPLICATE")
    return blobs


def _qwen_manifest(content: bytes) -> tuple[Blob, ...]:
    """Parse only the approved Qwen manifest shape; keep its original bytes in the bundle."""
    data = _strict_json(content, _MANIFEST_JSON)
    if (
        set(data) != {"schemaVersion", "mediaType", "config", "layers", "runner", "format"}
        or type(data.get("schemaVersion")) is not int
        or data["schemaVersion"] != MANIFEST_SCHEMA_VERSION
        or data.get("mediaType") != MANIFEST_MEDIA_TYPE
        or data["runner"] != "llamacpp"
        or data["format"] != "gguf"
    ):
        raise QualificationError("MANIFEST_SCHEMA")
    qwen_config = _descriptor(data["config"])
    if qwen_config.media_type != CONFIG_MEDIA_TYPE:
        raise QualificationError("MANIFEST_CONFIG")
    layers = data["layers"]
    kinds = (
        PROJECTOR_MEDIA_TYPE,
        MODEL_MEDIA_TYPE,
        TEMPLATE_MEDIA_TYPE,
        LICENSE_MEDIA_TYPE,
        PARAMS_MEDIA_TYPE,
    )
    if type(layers) is not list or len(layers) != len(kinds):
        raise QualificationError("MANIFEST_LAYER_COUNT")
    blobs = [qwen_config]
    for value, kind in zip(layers, kinds, strict=True):
        source = "mmproj.gguf" if kind == PROJECTOR_MEDIA_TYPE else "model.gguf"
        has_source = kind in {PROJECTOR_MEDIA_TYPE, MODEL_MEDIA_TYPE}
        keys = DESCRIPTOR_KEYS | {"from"} if has_source else DESCRIPTOR_KEYS
        if type(value) is not dict or set(value) != keys or value.get("mediaType") != kind:
            raise QualificationError("MANIFEST_SCHEMA")
        if has_source and value["from"] != source:
            raise QualificationError("MANIFEST_SCHEMA")
        # Validate the descriptor fields without re-encoding or changing the pinned manifest.
        blob = _descriptor(
            {"mediaType": value["mediaType"], "digest": value["digest"], "size": value["size"]}
        )
        blobs.append(blob)
    digests = [blob.sha256 for blob in blobs]
    if len(digests) != len(set(digests)):
        raise QualificationError("MANIFEST_DIGEST_DUPLICATE")
    return tuple(blobs)


def _gemma_manifest(content: bytes) -> tuple[Blob, ...]:
    """Only the selected original six-layer llamacpp/GGUF child, never the MLX index."""
    data = _strict_json(content, _MANIFEST_JSON)
    if (
        set(data) != {"schemaVersion", "mediaType", "config", "layers", "runner", "format"}
        or type(data.get("schemaVersion")) is not int
        or data["schemaVersion"] != MANIFEST_SCHEMA_VERSION
        or data.get("mediaType") != MANIFEST_MEDIA_TYPE
        or data["runner"] != "llamacpp"
        or data["format"] != "gguf"
    ):
        raise QualificationError("MANIFEST_SCHEMA")
    config = _descriptor(data["config"])
    if config.media_type != CONFIG_MEDIA_TYPE:
        raise QualificationError("MANIFEST_CONFIG")
    kinds = (
        MODEL_MEDIA_TYPE,
        PROJECTOR_MEDIA_TYPE,
        DRAFT_MEDIA_TYPE,
        TEMPLATE_MEDIA_TYPE,
        LICENSE_MEDIA_TYPE,
        PARAMS_MEDIA_TYPE,
    )
    layers = data["layers"]
    if type(layers) is not list or len(layers) != len(kinds):
        raise QualificationError("MANIFEST_LAYER_COUNT")
    blobs = [config]
    for value, kind in zip(layers, kinds, strict=True):
        keys = DESCRIPTOR_KEYS if kind == PARAMS_MEDIA_TYPE else DESCRIPTOR_KEYS | {"from"}
        if (
            type(value) is not dict
            or set(value) != keys
            or value.get("mediaType") != kind
            or (kind != PARAMS_MEDIA_TYPE and value["from"] != GEMMA_FROM)
        ):
            raise QualificationError("MANIFEST_SCHEMA")
        blobs.append(_descriptor({key: value[key] for key in DESCRIPTOR_KEYS}))
    digests = [blob.sha256 for blob in blobs]
    if len(digests) != len(set(digests)):
        raise QualificationError("MANIFEST_DIGEST_DUPLICATE")
    return tuple(blobs)


def _model_manifest(content: bytes, row: ModelPin) -> tuple[Blob, ...]:
    if row.model == GEMMA_MODEL:
        return _gemma_manifest(content)
    if row.model == QWEN_MODEL:
        return _qwen_manifest(content)
    return _parse_manifest(content, distilled=row.model == DISTILLED_MODEL)


def _blobs_directory(path: Path) -> None:
    """The blob directory is a real directory; it is checked, never listed."""
    try:
        info = path.lstat()
    except FileNotFoundError as exc:
        raise QualificationError("BLOBS_DIR") from exc
    if not stat.S_ISDIR(info.st_mode):
        raise QualificationError("BLOBS_DIR")


def _retained(blob: Blob) -> int:
    """How many leading bytes the content check of a blob keeps, bounded before any read."""
    if blob.media_type in {MODEL_MEDIA_TYPE, PROJECTOR_MEDIA_TYPE, DRAFT_MEDIA_TYPE}:
        return GGUF_HEADER.size
    if blob.media_type in JSON_MEDIA_TYPES:
        if blob.size > MAX_JSON_BLOB_BYTES:
            raise QualificationError("JSON_BLOB_SIZE")
        return blob.size
    return 0


def _qualify_blob(path: Path, blob: Blob) -> tuple[Identity, bytes]:
    """Stream one named blob under custody; return its identity and its retained head."""
    keep = _retained(blob)
    before = _observe(path, blob.size, _BLOB_CUSTODY)
    digest = hashlib.sha256()
    head = bytearray()
    with closing(_chunks(path, before, _BLOB_CUSTODY)) as chunks:
        for chunk in chunks:
            digest.update(chunk)
            if len(head) < keep:
                head += chunk[: keep - len(head)]
    if digest.hexdigest() != blob.sha256:
        raise QualificationError("BLOB_DIGEST")
    return _identity(before), bytes(head)


def _data_text(value: object) -> str | None:
    """A config text recorded as DATA only: kept when it is a string, otherwise null."""
    return value if type(value) is str else None


def _distilled_config_facts(
    config: dict[str, object], layers: tuple[Blob, ...]
) -> dict[str, str | None]:
    # The pinned registry orders the template before the projector in its manifest,
    # and the projector before the template in its config diff_ids.
    model, template, projector, params = layers
    if config != {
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
            "diff_ids": [f"sha256:{blob.sha256}" for blob in (model, projector, template, params)],
        },
    }:
        raise QualificationError("DISTILLED_CONFIG_FACTS")
    return {
        "model_format": "gguf",
        "model_family": "qwen35",
        "file_type": "unknown",
        "architecture": "amd64",
        "os": "linux",
    }


def _config_facts(content: bytes, layers: tuple[Blob, ...], row: ModelPin) -> dict[str, str | None]:
    config = _strict_json(content, _CONFIG_JSON)
    if row.model == GEMMA_MODEL:
        if config != {
            "model_format": "gguf",
            "model_family": "gemma4",
            "model_families": ["gemma4"],
            "model_type": "7.5B",
            "file_type": "Q4_K_M",
            "renderer": "gemma4",
            "parser": "gemma4",
            "requires": "0.30.9",
            "draft": {"model_format": "gguf", "architecture": "gemma4-assistant"},
        }:
            raise QualificationError("GEMMA_CONFIG_FACTS")
        return {
            "model_format": "gguf",
            "model_family": "gemma4",
            "file_type": "Q4_K_M",
            "architecture": None,
            "os": None,
        }
    if row.model == DISTILLED_MODEL:
        return _distilled_config_facts(config, layers)
    if row.model == QWEN_MODEL:
        if (
            set(config)
            != {
                "model_format",
                "model_family",
                "model_families",
                "model_type",
                "file_type",
                "renderer",
                "parser",
                "requires",
            }
            or config["model_format"] != "gguf"
            or config["model_family"] != "qwen35"
            or config["model_families"] != ["qwen35"]
            or config["model_type"] != "1.9B"
            or config["file_type"] != "Q4_K_M"
            or config["renderer"] != "qwen3.5"
            or config["parser"] != "qwen3.5"
            or config["requires"] != "0.30.0"
        ):
            raise QualificationError("QWEN_CONFIG_FACTS")
        return {
            "model_format": "gguf",
            "model_family": "qwen35",
            "file_type": "Q4_K_M",
            "architecture": None,
            "os": None,
        }
    if (
        config.get("model_format") != MODEL_FORMAT
        or config.get("model_family") != row.model_family
        or config.get("file_type") != row.file_type
    ):
        raise QualificationError("CONFIG_FACTS")
    rootfs = config.get("rootfs")
    diff_ids = [f"sha256:{layer.sha256}" for layer in layers]
    if (
        type(rootfs) is not dict
        or rootfs.get("type") != ROOTFS_TYPE
        or rootfs.get("diff_ids") != diff_ids
    ):
        raise QualificationError("CONFIG_DIFF_IDS")
    return {
        "model_format": MODEL_FORMAT,
        "model_family": row.model_family,
        "file_type": row.file_type,
        "architecture": _data_text(config.get("architecture")),
        "os": _data_text(config.get("os")),
    }


def _gguf(head: bytes) -> dict[str, int]:
    if len(head) < GGUF_HEADER.size:
        raise QualificationError("GGUF_HEADER")
    magic, version, tensors, values = GGUF_HEADER.unpack(head)
    if magic != GGUF_MAGIC:
        raise QualificationError("GGUF_MAGIC")
    if version != GGUF_VERSION:
        raise QualificationError("GGUF_VERSION")
    return {"version": version, "tensor_count": tensors, "kv_count": values}


def _qualify(blobs_dir: Path, blobs: tuple[Blob, ...], row: ModelPin) -> _Qualified:
    """Qualify every named blob; the config first, the 2 GB model layer by streaming."""
    _blobs_directory(blobs_dir)
    # Every named blob is present, regular and of its size before the first long read starts.
    for blob in blobs:
        _retained(blob)
        _observe(blobs_dir / blob.file_name, blob.size, _BLOB_CUSTODY)
    config, layers = blobs[0], blobs[1:]
    identities: dict[str, Identity] = {}
    identities[config.sha256], head = _qualify_blob(blobs_dir / config.file_name, config)
    facts = _config_facts(head, layers, row)
    heads: dict[str, bytes] = {}
    for layer in layers:
        identity, heads[layer.sha256] = _qualify_blob(blobs_dir / layer.file_name, layer)
        identities[layer.sha256] = identity
    (model,) = [layer for layer in layers if layer.media_type == MODEL_MEDIA_TYPE]
    (params,) = [layer for layer in layers if layer.media_type == PARAMS_MEDIA_TYPE]
    gguf = _gguf(heads[model.sha256])
    _strict_json(heads[params.sha256], _PARAMS_JSON)
    projectors = [layer for layer in layers if layer.media_type == PROJECTOR_MEDIA_TYPE]
    projector = _gguf(heads[projectors[0].sha256]) if projectors else None
    drafts = [layer for layer in layers if layer.media_type == DRAFT_MEDIA_TYPE]
    draft = _gguf(heads[drafts[0].sha256]) if drafts else None
    return _Qualified(
        MappingProxyType(identities),
        MappingProxyType(facts),
        MappingProxyType(gguf),
        MappingProxyType(projector) if projector is not None else None,
        MappingProxyType(draft) if draft is not None else None,
    )


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
        + b"\n"
    )


def _bundle_manifest(
    row: ModelPin, vendor: bytes, blobs: tuple[Blob, ...], qualified: _Qualified
) -> dict[str, object]:
    name, tag = _parts(row.model)
    result: dict[str, object] = {
        "format": BUNDLE_FORMAT,
        "provider": row.provider,
        "version": tag,
        "model": row.model,
        "licence": row.licence,
        "source_url": row.source_url,
        "artifact_path": _member(_store_manifest(name, tag)),
        "artifact_format": ARTIFACT_FORMAT,
        "artifact_bytes": len(vendor),
        "artifact_sha256": hashlib.sha256(vendor).hexdigest(),
        "blobs": [
            {
                "path": _member(_store_blob(blob)),
                "bytes": blob.size,
                "sha256": blob.sha256,
                "mediaType": blob.media_type,
            }
            for blob in blobs
        ],
        "config_facts": dict(qualified.config),
        "gguf": dict(qualified.gguf),
        "candidate_model_store": {
            "variable": MODEL_STORE_VARIABLE,
            "root": MODEL_STORE_ROOT,
            "owner": MODEL_STORE_OWNER,
            "mode": MODEL_STORE_MODE,
            "manifest": _store_manifest(name, tag),
            "blobs": [_store_blob(blob) for blob in blobs],
        },
        "installed_layout_measured": False,
        "open_reason": OPEN_REASON,
        "qualification": QUALIFICATION,
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "loaded": False,
    }
    if qualified.projector is not None:
        result["projector_gguf"] = dict(qualified.projector)
    if qualified.draft is not None:
        result["draft_gguf"] = dict(qualified.draft)
    return result


class _TarSink:
    """One canonical USTAR stream, hashed and counted as written, deflated into one gzip member.

    Only finish() writes the end blocks, the record fill and the gzip trailer, so a refused
    build leaves no complete gzip member behind.
    """

    def __init__(self, stream: BinaryIO) -> None:
        self._stream = stream
        self._tar = hashlib.sha256()
        self._tar_bytes = 0
        self._crc = 0
        self._deflate = zlib.compressobj(
            level=GZIP_LEVEL,
            method=zlib.DEFLATED,
            wbits=-zlib.MAX_WBITS,
            memLevel=zlib.DEF_MEM_LEVEL,
            strategy=zlib.Z_DEFAULT_STRATEGY,
        )
        self._bundle = hashlib.sha256()
        self._bundle_bytes = 0
        self._emit(GZIP_HEADER)

    def _emit(self, data: bytes) -> None:
        self._stream.write(data)
        self._bundle.update(data)
        self._bundle_bytes += len(data)

    def write(self, data: bytes) -> None:
        """Add uncompressed tar bytes: hash, count and deflate them."""
        self._tar.update(data)
        self._tar_bytes += len(data)
        self._crc = zlib.crc32(data, self._crc)
        self._emit(self._deflate.compress(data))

    def header(self, name: str, size: int) -> None:
        """The fixed USTAR header of one regular member."""
        entry = tarfile.TarInfo(name)
        entry.type = tarfile.REGTYPE
        entry.size = size
        entry.mode = MEMBER_MODE
        entry.mtime = 0
        entry.uid = 0
        entry.gid = 0
        entry.uname = ""
        entry.gname = ""
        self.write(entry.tobuf(tarfile.USTAR_FORMAT, "utf-8", "strict"))

    def pad(self, size: int) -> None:
        """Zero padding of a member of ``size`` bytes up to its 512-byte block."""
        self.write(bytes(-size % tarfile.BLOCKSIZE))

    def member(self, name: str, payload: bytes) -> None:
        self.header(name, len(payload))
        self.write(payload)
        self.pad(len(payload))

    def finish(self) -> dict[str, object]:
        """End the archive like tarfile does, then close the one gzip member."""
        self.write(bytes(tarfile.BLOCKSIZE * TAR_END_BLOCKS))
        self.write(bytes(-self._tar_bytes % tarfile.RECORDSIZE))
        self._emit(self._deflate.flush(zlib.Z_FINISH))
        self._emit(struct.pack("<II", self._crc, self._tar_bytes & GZIP_SIZE_MASK))
        return {
            "tar_bytes": self._tar_bytes,
            "tar_sha256": self._tar.hexdigest(),
            "bundle_bytes": self._bundle_bytes,
            "bundle_sha256": self._bundle.hexdigest(),
        }


def _copy_blob(sink: _TarSink, name: str, path: Path, blob: Blob, identity: Identity) -> None:
    """Copy one qualified blob verbatim into the stream, re-hashing it on the way."""
    before = _observe(path, blob.size, _BLOB_CUSTODY)
    if _identity(before) != identity:
        raise QualificationError("BLOB_CHANGED")
    digest = hashlib.sha256()
    sink.header(name, blob.size)
    with closing(_chunks(path, before, _BLOB_CUSTODY)) as chunks:
        for chunk in chunks:
            digest.update(chunk)
            sink.write(chunk)
    if digest.hexdigest() != blob.sha256:
        raise QualificationError("COPY_DIGEST")
    sink.pad(blob.size)


def _stream_members(
    stream: BinaryIO,
    members: Sequence[tuple[str, bytes | Blob]],
    blobs_dir: Path,
    identities: Mapping[str, Identity],
) -> dict[str, object]:
    sink = _TarSink(stream)
    for name, payload in sorted(members, key=lambda member: member[0]):
        if isinstance(payload, Blob):
            path = blobs_dir / payload.file_name
            _copy_blob(sink, name, path, payload, identities[payload.sha256])
        else:
            sink.member(name, payload)
    written = sink.finish()
    stream.flush()
    os.fsync(stream.fileno())
    return written


def _write(
    output: Path,
    members: Sequence[tuple[str, bytes | Blob]],
    blobs_dir: Path,
    identities: Mapping[str, Identity],
) -> dict[str, object]:
    # Exclusive creation preserves any existing file, symlink or directory. A refusal after
    # this point leaves an incomplete gzip member for inspection, never a reported build.
    try:
        with output.open("xb") as stream:
            return _stream_members(stream, members, blobs_dir, identities)
    except FileExistsError as exc:
        raise QualificationError("OUTPUT_EXISTS") from exc


def build_bundle(model: str, manifest: Path, blobs_dir: Path, output: Path) -> dict[str, object]:
    """Qualify one pinned model from its manifest and blobs, then exclusively create one bundle."""
    row = _row(model)
    vendor = _vendor_manifest(manifest, row)
    blobs = _model_manifest(vendor, row)
    qualified = _qualify(blobs_dir, blobs, row)
    bundle_manifest = _bundle_manifest(row, vendor, blobs, qualified)
    name, tag = _parts(row.model)
    members: list[tuple[str, bytes | Blob]] = [
        (MANIFEST_MEMBER, _canonical(bundle_manifest)),
        (_member(_store_manifest(name, tag)), vendor),
    ]
    members.extend((_member(_store_blob(blob)), blob) for blob in blobs)
    written = _write(output, members, blobs_dir, qualified.identities)
    return {
        "status": STATUS_BUILT,
        "format": BUNDLE_FORMAT,
        "provider": row.provider,
        "model": row.model,
        "version": tag,
        **written,
        "artifact_sha256": bundle_manifest["artifact_sha256"],
        "blob_count": len(blobs),
        "blob_bytes": sum(blob.size for blob in blobs),
        "installed_layout_measured": False,
        "open_reason": OPEN_REASON,
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "loaded": False,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="one of: " + ", ".join(MODELS))
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--blobs-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = build_bundle(args.model, args.manifest, args.blobs_dir, args.output)
    except (QualificationError, ValueError, OSError) as exc:
        reason = str(exc) if isinstance(exc, QualificationError) else "INPUT_INVALID"
        print(json.dumps({"status": "REFUSED", "reason": reason}))
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
