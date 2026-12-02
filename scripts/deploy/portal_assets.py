"""Pure frozen-source package map for the release wheel; no build, I/O or runtime imports.

Legacy snapshots keep their exact original package bytes. A PortalBundle consumer requires
its complete held frontend manifest and payloads; these are staged only in the temporary source
tree and compared byte-for-byte by the original wheel qualifier. Git/Snapshot identity is not
changed and no frontend build, repository fallback or installed global package is consulted.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Final, cast

from deploy.router import release_manifest as rm

if TYPE_CHECKING:
    from collections.abc import Mapping

_FRONT: Final = "frontend/portal/"
_DIST: Final = _FRONT + "dist/"
_MANIFEST: Final = "assets.manifest.json"
_PACKAGE: Final = "trader_dash/static/portal/"
_CONSUMER: Final = "src/trader_dash/portal_bundle.py"
_OUTPUT: Final = re.compile(
    r"(?:assets/[A-Za-z0-9_.-]+\.(?:js|css)|"
    r"fonts/[a-z][a-z0-9-]{0,63}-[0-9a-f]{64}\.(?:ttf|woff2)|"
    r"licenses/[A-Za-z0-9_.-]+|index\.html|THIRD-PARTY-NOTICES\.txt)"
)


def _object(value: object) -> dict[str, object]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise rm.BundleError("portal manifest object refused")
    return cast("dict[str, object]", value)


def _text(value: object, maximum: int = 512) -> str:
    if type(value) is not str or not 0 < len(value) <= maximum:
        raise rm.BundleError("portal manifest text refused")
    return value


def _rows(value: object) -> list[object]:
    if type(value) is not list or not 0 < len(value) < rm.MAX_MEMBERS:
        raise rm.BundleError("portal manifest rows refused")
    return cast("list[object]", value)


def _path(value: object) -> str:
    name = _text(value, rm.MAX_ZIP_NAME)
    rm.zip_path(name)
    if name.endswith("/"):
        raise rm.BundleError("portal manifest file path refused")
    return name


def _pinned(files: Mapping[str, bytes], name: str, digest: object, size: object = None) -> bytes:
    if type(digest) is not str or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise rm.BundleError("portal manifest digest refused")
    content = files.get(name)
    if type(content) is not bytes or not 0 < len(content) <= rm.MAX_MEMBER:
        raise rm.BundleError("portal frozen payload missing or oversized")
    if rm.digest(content) != digest:
        raise rm.BundleError("portal frozen payload digest differs")
    if size is not None and (
        type(size) is not int or not 0 < size <= rm.MAX_MEMBER or len(content) != size
    ):
        raise rm.BundleError("portal frozen payload size differs")
    return content


def _source_provenance(value: object, files: Mapping[str, bytes]) -> dict[str, bytes]:
    sources = _object(value)
    if not sources or len(sources) >= rm.MAX_MEMBERS:
        raise rm.BundleError("portal source inventory refused")
    public: dict[str, bytes] = {}
    for raw, digest in sources.items():
        name = _path(raw)
        if name.startswith(("dist/", "node_modules/")):
            raise rm.BundleError("portal source inventory path refused")
        content = _pinned(files, _FRONT + name, digest)
        if name.startswith("public/"):
            public[name.removeprefix("public/")] = content
    for name in files:
        if name.startswith((_FRONT + "src/", _FRONT + "public/")) and (
            name.removeprefix(_FRONT) not in sources
        ):
            raise rm.BundleError("portal source absent from held manifest")
    return public


def _font_provenance(value: object, files: Mapping[str, bytes]) -> None:
    fonts = _object(value)
    if set(fonts) != {"schema", "source", "conversion", "families"} or (
        type(fonts["schema"]) is not int or fonts["schema"] != 1 or fonts["conversion"] != "NONE"
    ):
        raise rm.BundleError("portal font provenance refused")
    _text(fonts["source"])
    held_fonts = files.get(_FRONT + "font-sources.json")
    if held_fonts is None or fonts != rm.json_object(held_fonts, rm.MAX_LOCK):
        raise rm.BundleError("portal font provenance differs from source")
    for family_value in _rows(fonts["families"]):
        family = _object(family_value)
        licence = _object(family.get("licence"))
        licence_path = _path(licence.get("path"))
        if not licence_path.startswith("public/licenses/"):
            raise rm.BundleError("portal font licence path refused")
        _pinned(
            files,
            _FRONT + licence_path,
            licence.get("sha256"),
            rm.integer(licence.get("bytes"), 1, rm.MAX_MEMBER),
        )
        for font in _rows(family.get("files")):
            row = _object(font)
            name = _path(row.get("path"))
            if not name.startswith("public/fonts/"):
                raise rm.BundleError("portal native font path refused")
            _pinned(
                files,
                _FRONT + name,
                row.get("sha256"),
                rm.integer(row.get("bytes"), 1, rm.MAX_MEMBER),
            )


def _dependency_provenance(value: object) -> None:
    dependencies: set[str] = set()
    for row_value in _rows(value):
        row = _object(row_value)
        if set(row) != {"package", "version", "integrity", "license", "buildOnly", "optional"}:
            raise rm.BundleError("portal dependency schema refused")
        name = _text(row["package"])
        if (
            name in dependencies
            or type(row["buildOnly"]) is not bool
            or type(row["optional"]) is not bool
        ):
            raise rm.BundleError("portal dependency identity refused")
        dependencies.add(name)
        _text(row["version"])
        _text(row["integrity"], 1024)
        _text(row["license"])


def _manifest(data: bytes) -> dict[str, object]:
    manifest = rm.json_object(data, rm.MAX_MANIFEST)
    if set(manifest) != {
        "schema",
        "owner",
        "framework",
        "manifestSelfExcluded",
        "build",
        "sources",
        "fonts",
        "dependencies",
        "files",
    } or (
        type(manifest["schema"]) is not int
        or manifest["schema"] != 1
        or manifest["owner"] != "crypto-private-portal"
        or manifest["manifestSelfExcluded"] is not True
    ):
        raise rm.BundleError("portal manifest owner or schema refused")
    _text(manifest["framework"])
    build = _object(manifest["build"])
    if set(build) != {"node", "esbuild", "mode"} or build["mode"] != "production":
        raise rm.BundleError("portal build provenance refused")
    _text(build["node"])
    _text(build["esbuild"])
    _dependency_provenance(manifest["dependencies"])
    return manifest


def _payloads(
    manifest: dict[str, object], data: bytes, files: Mapping[str, bytes]
) -> dict[str, bytes]:
    payloads: dict[str, bytes] = {_MANIFEST: data}
    total = len(data)
    for value in _rows(manifest["files"]):
        row = _object(value)
        if set(row) != {"path", "sha256", "bytes", "cache"}:
            raise rm.BundleError("portal payload schema refused")
        name = _path(row["path"])
        if _OUTPUT.fullmatch(name) is None or name in payloads:
            raise rm.BundleError("portal output path or duplicate refused")
        cache = (
            "public, max-age=31536000, immutable"
            if name.startswith(("assets/", "fonts/"))
            else "no-cache"
        )
        if row["cache"] != cache:
            raise rm.BundleError("portal cache provenance refused")
        content = _pinned(
            files, _DIST + name, row["sha256"], rm.integer(row["bytes"], 1, rm.MAX_MEMBER)
        )
        total += len(content)
        if total > rm.MAX_MEMBER:
            raise rm.BundleError("portal payload total refused")
        payloads[name] = content
    return payloads


def project_package_files(files: Mapping[str, bytes]) -> dict[str, bytes]:
    """Exact existing src package map plus validated P17 generated package resources."""
    packages: dict[str, bytes] = {}
    for path, content in files.items():
        if path.startswith("src/"):
            package = path.removeprefix("src/")
            top = package.split("/")[0]
            if top == "trader" or top.startswith("trader_"):
                packages[package] = content
    if _CONSUMER not in files:
        return packages
    data = files.get(_DIST + _MANIFEST)
    if data is None:
        raise rm.BundleError("portal consumer requires its held frontend manifest")
    manifest = _manifest(data)
    public = _source_provenance(manifest["sources"], files)
    _font_provenance(manifest["fonts"], files)
    payloads = _payloads(manifest, data, files)
    if (
        not {"index.html", "THIRD-PARTY-NOTICES.txt", "licenses/lightweight-charts.NOTICE"}
        <= payloads.keys()
    ):
        raise rm.BundleError("portal required document or licence absent")
    if any(payloads.get(name) != content for name, content in public.items()):
        raise rm.BundleError("portal public/font/licence payload absent or changed")
    if {name.removeprefix(_DIST) for name in files if name.startswith(_DIST)} != payloads.keys():
        raise rm.BundleError("portal undeclared frozen output refused")
    if any(name.startswith(_PACKAGE) for name in packages):
        raise rm.BundleError("portal staged source collision refused")
    packages.update((_PACKAGE + name, content) for name, content in payloads.items())
    return packages
