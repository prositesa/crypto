"""Private metadata from the real installed Linux loader, not a runtime cache.

Temporary installed package paths are DATA. These controls do not qualify
production UID ownership, shipping, browser rendering or native startup.
"""

from __future__ import annotations

import json
import os
import sys
from hashlib import sha256
from pathlib import Path

import pytest

from tests.unit.dash.test_assets import _fd_state
from trader_dash import assets, portal_library
from trader_domain.portal_library import LibraryCard, LibraryFilters, LibraryQuery

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual Linux installed asset")


def install_library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stage exact product bytes using the original package-location fixture seam."""
    source = Path(assets.__file__).parent
    package = tmp_path / "installed-library-DATA" / "trader_dash"
    for spec in assets._SPECS:
        target = package.joinpath("static", *spec.relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.joinpath("static", *spec.relative).read_bytes())
    private = package / "private" / "library.json"
    private.parent.mkdir()
    private.write_bytes((source / "private" / "library.json").read_bytes())
    monkeypatch.setattr(assets, "__file__", str(package / "assets.py"))
    return private


@pytest.fixture
def installed_library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return install_library(tmp_path, monkeypatch)


def test_installed_private_metadata_is_retained_losslessly_after_one_load(
    installed_library: Path,
) -> None:
    raw = installed_library.read_bytes()
    original = json.loads(raw)
    before = _fd_state()
    owner = portal_library.PortalLibrary()
    assert _fd_state() == before
    assert owner.version == sha256(raw).hexdigest() == portal_library.LIBRARY_SHA256
    assert len(raw) == portal_library.LIBRARY_BYTES
    source = min(original["cards"], key=lambda row: row["id"])
    query = LibraryQuery(resource="cards", filters=LibraryFilters(id=source["id"]), limit=1)
    page = owner.query(query)
    row = page.rows[0]
    assert isinstance(row, LibraryCard)
    assert row.model_dump(mode="json", by_alias=True) == source
    assert json.loads(row.details_json)["id"] == row.id
    assert json.loads(row.canon_details_json)["home"] == row.canon.home
    assert row.runtime_citations.status == "MISSING"
    assert row.runtime_citations.discussion_ids is None
    assert row.runtime_citations.trial_ids is None
    installed_library.unlink()
    assert owner.query(query) == page
    assert _fd_state() == before
    assert assets.PortalAssets().select("/private/library.json") is None


@pytest.mark.parametrize("failure", ["missing", "changed", "symlink", "hardlink"])
def test_private_asset_integrity_and_fd_retirement(installed_library: Path, failure: str) -> None:
    if failure == "missing":
        installed_library.unlink()
    elif failure == "changed":
        raw = installed_library.read_bytes()
        installed_library.write_bytes(b"!" + raw[1:])
    elif failure == "symlink":
        target = installed_library.with_name("outside-DATA.json")
        installed_library.rename(target)
        installed_library.symlink_to(target)
    else:
        os.link(installed_library, installed_library.with_name("other-DATA.json"))
    before = _fd_state()
    with pytest.raises(assets.PortalAssetsHeldError, match=r"^PORTAL_ASSETS_HELD$"):
        portal_library.PortalLibrary()
    assert _fd_state() == before
    assert assets.PortalAssets().select("/") is not None
