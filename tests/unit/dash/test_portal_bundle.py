"""Exact P17 public release bytes through original Linux loader and HTTP owner.

The fixture stages public frozen payloads into a temporary installed-package
layout. It uses the real loader, security/custody/Core fixture and ASGI owner;
it does not supply a fake asset owner or API response. Ordinary-UID DATA does
not qualify native shipping, TLS, browser rendering or first-load latency.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_http_reads as reads
from tests.unit.dash import test_http_static as static
from tests.unit.dash.test_app import resource_runtime
from tests.unit.dash.test_assets import _fd_state
from trader_dash import app, assets, portal_bundle
from trader_domain import portal_security as policy

if TYPE_CHECKING:
    from starlette.types import Message

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="actual Linux package/HTTP mechanics"
)
_MANIFEST_SHA = "2a59e97a977b46694fc4c16fbece92617a5e0aeac9dd3fe307c043de18f92ced"
_PAYLOAD_COUNT = 26
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1_000


def _dist() -> Path:
    return Path(__file__).resolve().parents[3] / "frontend" / "portal" / "dist"


@pytest.fixture
def installed_bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stage public/private source bytes; only package-location DATA changes."""
    original = Path(assets.__file__).parent / "static"
    package = tmp_path / "installed-package-DATA" / "trader_dash"
    legacy = package / "static"
    for spec in assets._SPECS:
        target = legacy.joinpath(*spec.relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(original.joinpath(*spec.relative).read_bytes())
    bundle = legacy / "portal"
    bundle.mkdir()
    for spec in portal_bundle._SPECS:
        target = bundle.joinpath(*spec.relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_dist().joinpath(*spec.relative).read_bytes())
    private = package / "private"
    private.mkdir()
    library = (original.parent / "private" / "library.json").read_bytes()
    assert sha256(library).hexdigest() == (
        "23f95d4a744fa8839a221fd29596273d1b7efdb6828008f60a23d01f13036c3f"
    )
    (private / "library.json").write_bytes(library)
    monkeypatch.setattr(assets, "__file__", str(package / "assets.py"))
    return bundle


def _expected_kind(path: str) -> policy.ResponseKind:
    return (
        policy.ResponseKind.HASHED_STATIC
        if path.startswith(("assets/", "fonts/"))
        else policy.ResponseKind.SHELL
    )


def _exact(reply: reads.Result, spec: assets._Spec, method: str = "GET") -> None:
    expected = _dist().joinpath(*spec.relative).read_bytes()
    assert sha256(expected).hexdigest() == spec.sha256
    assert len(expected) == spec.size
    assert reply.status == 200
    assert reply.body == (b"" if method == "HEAD" else expected)
    headers = {
        name.lower().encode("ascii"): value.encode("ascii")
        for name, value in policy.response_headers(spec.kind)
    }
    headers[b"content-type"] = spec.media_type.encode("ascii")
    headers[b"content-length"] = str(spec.size).encode("ascii")
    assert reply.headers == headers
    assert b"set-cookie" not in reply.headers
    assert not any(name.startswith(b"access-control-") for name in reply.headers)
    assert b"strict-transport-security" not in reply.headers


def test_catalog_is_exact_frozen_manifest_including_manifest_and_every_local_font() -> None:
    raw = (_dist() / "assets.manifest.json").read_bytes()
    assert sha256(raw).hexdigest() == _MANIFEST_SHA == portal_bundle.BUNDLE_MANIFEST_SHA256
    assert len(raw) == portal_bundle.BUNDLE_MANIFEST_BYTES
    manifest = json.loads(raw)
    expected = {row["path"]: (row["sha256"], row["bytes"]) for row in manifest["files"]}
    assert len(expected) == _PAYLOAD_COUNT
    expected["assets.manifest.json"] = (_MANIFEST_SHA, len(raw))
    actual = {"/".join(spec.relative): (spec.sha256, spec.size) for spec in portal_bundle._SPECS}
    assert actual == expected
    assert len(portal_bundle.PORTAL_ROUTES) == len(actual)
    for spec in portal_bundle._SPECS:
        path = "/".join(spec.relative)
        assert spec.route == ("/portal/" if path == "index.html" else "/portal/" + path)
        assert spec.kind is _expected_kind(path)
        if path.startswith("fonts/"):
            assert spec.sha256 in path
            assert spec.media_type == "font/ttf"


def test_original_loader_loads_both_installed_catalogs_and_retires_all_fds(
    installed_bundle: Path,
) -> None:
    assert installed_bundle.is_dir()
    before = _fd_state()
    legacy = assets.PortalAssets()
    owner = portal_bundle.PortalBundle()
    assert _fd_state() == before
    assert legacy.select("/") is not None
    assert legacy.select("/portal/") is None
    assert owner.select("/") is None
    for spec in portal_bundle._SPECS:
        selected = owner.select(spec.route)
        assert selected is not None
        assert selected is owner.select(spec.route)
        assert selected.body == _dist().joinpath(*spec.relative).read_bytes()
        assert (selected.sha256, selected.size, selected.media_type, selected.kind) == (
            spec.sha256,
            spec.size,
            spec.media_type,
            spec.kind,
        )
    for path in ("/portal", "/portal/index.html", "/portal/../index.html", "/portal/unknown"):
        assert owner.select(path) is None
    with pytest.raises(assets.PortalAssetsHeldError, match=r"^PORTAL_ASSETS_HELD$"):
        owner.select(None)  # type: ignore[arg-type]


@pytest.mark.parametrize("failure", ["missing", "changed", "symlink", "hardlink"])
def test_bad_installed_payload_refuses_without_fd_leak_and_preserves_legacy(
    installed_bundle: Path, failure: str
) -> None:
    target = installed_bundle / "index.html"
    if failure == "missing":
        target.unlink()
    elif failure == "changed":
        raw = target.read_bytes()
        target.write_bytes(b"!" + raw[1:])
    elif failure == "symlink":
        target.unlink()
        target.symlink_to(_dist() / "index.html")
    else:
        os.link(target, installed_bundle / "other-name.html")
    before = _fd_state()
    with pytest.raises(assets.PortalAssetsHeldError, match=r"^PORTAL_ASSETS_HELD$"):
        portal_bundle.PortalBundle()
    assert _fd_state() == before
    assert assets.PortalAssets().select("/") is not None


def test_selected_payload_is_immutable_after_disk_change(installed_bundle: Path) -> None:
    owner = portal_bundle.PortalBundle()
    selected = owner.select("/portal/")
    assert selected is not None
    original = selected.body
    (installed_bundle / "index.html").write_bytes(b"replacement-public-DATA")
    assert owner.select("/portal/") is selected
    assert selected.body == original


@pytest.mark.parametrize("parts", [("..",), ("/outside",), ("static/portal",), ("",), ()])
def test_package_root_parameter_refuses_path_escape_before_open(parts: tuple[str, ...]) -> None:
    before = _fd_state()
    with pytest.raises(assets.PortalAssetsHeldError, match=r"^PORTAL_ASSETS_HELD$"):
        assets._load(portal_bundle._SPECS, packaged_parts=parts)
    assert _fd_state() == before


def test_actual_http_owner_serves_all_exact_release_bytes_and_headers_without_pairing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, installed_bundle: Path
) -> None:
    assert installed_bundle.is_dir()

    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            http = static.owner(value)
            assert http._portal_assets is None
            before, fds = value.observation(), _fd_state()
            for method in ("GET", "HEAD"):
                for spec in portal_bundle._SPECS:
                    reply = await static.probe(
                        value.application, static.Probe(target=spec.route, method=method)
                    )
                    _exact(reply, spec, method)
            assert type(static.owner(value)._portal_assets) is portal_bundle.PortalBundle
            assert (value.observation(), _fd_state(), http._busy) == (before, fds, False)
            static.exact_asset(await static.probe(value.application), "/", "GET")

    asyncio.run(run())


@pytest.mark.parametrize(
    ("options", "status"),
    [
        (static.Probe(target="/portal/", headers=((b"host", b"127.0.0.1"),)), 400),
        (static.Probe(target="/portal/", client="127.0.0.1"), 403),
        (static.Probe(target="/portal/", method="POST"), 405),
        (static.Probe(target="/portal/?ignored=1"), 400),
        (static.Probe(target="/portal/", body=b"not-empty"), 400),
    ],
)
def test_existing_admission_refuses_before_bundle_loading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, options: static.Probe, status: int
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            before = _fd_state()
            reply = await static.probe(value.application, options)
            assert reply.status == status
            assert reply.headers[b"cache-control"] == b"no-store"
            assert static.owner(value)._portal_assets is None
            assert _fd_state() == before

    asyncio.run(run())


def test_missing_release_is_503_but_legacy_root_stays_available(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, installed_bundle: Path
) -> None:
    shutil.rmtree(installed_bundle)

    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            http = static.owner(value)
            before, fds = value.observation(), _fd_state()
            reply = await static.probe(value.application, static.Probe(target="/portal/"))
            assert reply.status == 503
            assert reply.headers[b"cache-control"] == b"no-store"
            assert http._portal_assets is None
            assert not http._closed
            static.exact_asset(await static.probe(value.application), "/", "GET")
            assert (value.observation(), _fd_state()) == (before, fds)

    asyncio.run(run())


def test_portal_body_retires_through_original_runtime_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, installed_bundle: Path
) -> None:
    assert installed_bundle.is_dir()

    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            runtime = resource_runtime(value)
            entered, release = asyncio.Event(), asyncio.Event()
            attempted: list[str] = []

            async def hold(message: Message) -> None:
                attempted.append(message["type"])
                if message["type"] == "http.response.start":
                    entered.set()
                    await release.wait()

            pending = asyncio.create_task(
                static.probe(
                    app._framework(runtime), static.Probe(target="/portal/"), delivery=hold
                )
            )
            try:
                async with asyncio.timeout(_WAIT_S):
                    await entered.wait()
                    assert len(runtime._static_operations) == 1
                    await runtime.close()
                    results = await asyncio.gather(pending, return_exceptions=True)
                assert isinstance(results[0], asyncio.CancelledError)
                assert attempted == ["http.response.start"]
                assert not runtime._static_operations
                assert value.native.client._closed
                assert value.custody._closed
            finally:
                release.set()
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
                await runtime.close()

    asyncio.run(run())
