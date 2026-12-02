"""Build and verify the explicit public model packet, separately from clean source.

No download, cache discovery, credentials or inference happens here. Gate callers
must carry the returned packet hash as a substantive input and mount extracted
assets read only. This packet does not attest runtime wheels or an installed UID.
"""

import argparse
import hashlib
import json
import os
import stat
import tarfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import IO

CHUNK = 1024 * 1024
SHA256_HEX_LENGTH = hashlib.sha256().digest_size * 2
ASSET_MODE = 0o444


@dataclass(frozen=True, slots=True)
class AssetFile:
    name: str
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class AssetProfile:
    name: str
    repository: str
    revision: str
    files: tuple[AssetFile, ...]

    def record(self) -> dict[str, object]:
        return {
            "format": "lab.asset-packet.v1",
            "profile": self.name,
            "repository": self.repository,
            "revision": self.revision,
            "files": [[item.name, item.size, item.sha256] for item in self.files],
        }


FINBERT = AssetProfile(
    "finbert-minilm-718ce047",
    "9mark9/finbert-minilm-sentiment",
    "718ce0478e246fea2f5246ffb8b357fa2ff5072d",
    (
        AssetFile(
            "config.json", 874, "976b19d93da6e6de515241e450f9baf363a5c1c8906812cacf51606653d5dd47"
        ),
        AssetFile(
            "model.safetensors",
            133467916,
            "7e0b45b861181390accea195bcf1f97ff5a2a9c3a0afde63b923cee29007f006",
        ),
        AssetFile(
            "tokenizer.json",
            711659,
            "c3bbeac7c7669ec478d44bac871031a47b39935533558d252d5b7699e7d4d457",
        ),
        AssetFile(
            "tokenizer_config.json",
            350,
            "b11380122f79e6ca63b0dba8be8ba337aa17394f3f3e9532221f0de944e66b28",
        ),
        AssetFile(
            "LICENSE", 1071, "8335841a4a17bea254caa05233e90cd38edad0c6ee9bb6a2031637918468b876"
        ),
        AssetFile(
            "README.md", 17683, "ca671ec3371c4a5eefb61a1630cb65abb41322fee55d0da097dd443ad7f69418"
        ),
    ),
)


CHRONOS = AssetProfile(
    "chronos-bolt-small-772f3d25",
    "amazon/chronos-bolt-small",
    "772f3d25d38aec6d914c8949dab4462e2d46f5d8",
    (
        AssetFile(
            "config.json",
            1121,
            "9ca0ebbe049ccebacb0546361e8aa728f0cf104cd18d1838d78d296aa317bd21",
        ),
        AssetFile(
            "model.safetensors",
            190888824,
            "06a6a19bbe74bc10a9cd193bd4bf2bf638ae07f7e0d51653ae7ab8ea968a21dd",
        ),
        AssetFile(
            "README.md",
            8662,
            "e7a41f030a7250d67a01200512dd9fb8619d3c708f9e68ef18bc620521979219",
        ),
    ),
)
PROFILES = {profile.name: profile for profile in (FINBERT, CHRONOS)}


def _metadata(profile: AssetProfile) -> bytes:
    names = [item.name for item in profile.files]
    if not names or len(set(names)) != len(names) or "packet.json" in names:
        raise ValueError("packet needs unique explicit assets")
    for item in profile.files:
        if (
            not item.name
            or Path(item.name).name != item.name
            or item.name in {".", ".."}
            or ":" in item.name
            or "/" in item.name
            or "\\" in item.name
            or "\0" in item.name
            or type(item.size) is not int
            or item.size < 0
            or len(item.sha256) != SHA256_HEX_LENGTH
            or any(c not in "0123456789abcdef" for c in item.sha256)
        ):
            raise ValueError("invalid explicit asset record")
    return (json.dumps(profile.record(), sort_keys=True, separators=(",", ":")) + "\n").encode()


def _digest(stream: IO[bytes], size: int) -> str:
    digest = hashlib.sha256()
    remaining = size
    while remaining:
        block = stream.read(min(CHUNK, remaining))
        if not block:
            raise ValueError("asset is truncated")
        digest.update(block)
        remaining -= len(block)
    if stream.read(1):
        raise ValueError("asset exceeds its explicit byte bound")
    return digest.hexdigest()


def _require_regular_descriptor(descriptor: int) -> None:
    if not stat.S_ISREG(os.fstat(descriptor).st_mode):
        raise ValueError("asset descriptor is not regular")


def _regular(path: Path) -> IO[bytes]:
    # Validate before reading. No directory traversal or adjacent-file discovery.
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("asset must be a regular non-symlink file")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        _require_regular_descriptor(descriptor)
        return os.fdopen(descriptor, "rb")
    except BaseException:
        os.close(descriptor)
        raise


def _header(name: str, size: int) -> tarfile.TarInfo:
    header = tarfile.TarInfo(name)
    header.size, header.mode = size, ASSET_MODE
    header.uid = header.gid = header.mtime = 0
    return header


def verify_packet(packet: Path, profile: AssetProfile = FINBERT) -> dict[str, object]:
    """Validate every member and return the identity of the actual complete tar."""
    metadata = _metadata(profile)
    expected = (
        AssetFile("packet.json", len(metadata), hashlib.sha256(metadata).hexdigest()),
        *profile.files,
    )
    payload = sum(512 + ((item.size + 511) // 512) * 512 for item in expected)
    packet_size = ((payload + 1024 + 10239) // 10240) * 10240
    with _regular(packet) as source:
        if os.fstat(source.fileno()).st_size != packet_size:
            raise ValueError("packet byte size differs from its bounded profile")
        with tarfile.open(fileobj=source, mode="r:") as archive:
            for item in expected:
                member = archive.next()
                if member is None or (
                    member.name != item.name
                    or not member.isreg()
                    or member.size != item.size
                    or member.mode != ASSET_MODE
                    or member.uid != 0
                    or member.gid != 0
                    or member.mtime != 0
                    or member.pax_headers
                ):
                    raise ValueError("packet member differs from its explicit profile")
                body = archive.extractfile(member)
                if body is None:
                    raise ValueError("packet member has no payload")
                with body:
                    if _digest(body, item.size) != item.sha256:
                        raise ValueError("packet member SHA256 differs from its explicit profile")
            if archive.next() is not None:
                raise ValueError("packet has an undeclared member")
        source.seek(0)
        digest = _digest(source, packet_size)
    return {
        "profile": profile.name,
        "sha256": digest,
        "bytes": packet_size,
        "files": len(profile.files),
    }


def build_packet(source: Path, output: Path, profile: AssetProfile = FINBERT) -> dict[str, object]:
    """Publish a verified exclusive packet; retain a failed staging file for diagnosis."""
    metadata = _metadata(profile)
    staged = output.with_name(output.name + ".part")
    # Both paths are caller-owned explicit outputs. Neither is replaced or removed.
    if output.exists():
        raise FileExistsError(output)
    with staged.open("xb") as target:
        with tarfile.open(fileobj=target, mode="w:", format=tarfile.USTAR_FORMAT) as archive:
            archive.addfile(_header("packet.json", len(metadata)), BytesIO(metadata))
            for item in profile.files:
                with _regular(source / item.name) as body:
                    if (
                        os.fstat(body.fileno()).st_size != item.size
                        or _digest(body, item.size) != item.sha256
                    ):
                        raise ValueError("source asset differs from its explicit pin")
                    body.seek(0)
                    archive.addfile(_header(item.name, item.size), body)
        target.flush()
        os.fsync(target.fileno())
    result = verify_packet(staged, profile)  # detects changes during the second read, too
    os.link(staged, output)  # atomic no-replace publication, on the same filesystem
    staged.unlink()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("build", "verify"))
    parser.add_argument("--profile", choices=tuple(PROFILES), default=FINBERT.name)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--packet", type=Path, required=True)
    args = parser.parse_args()
    profile = PROFILES[args.profile]
    if args.operation == "build":
        if args.source is None:
            parser.error("build requires --source")
        result = build_packet(args.source, args.packet, profile)
    else:
        if args.source is not None:
            parser.error("verify does not read an asset source directory")
        result = verify_packet(args.packet, profile)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
