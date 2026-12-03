"""The actual checked-out production bundle retains its manifest's exact bytes.

This catches Git text normalization of upstream notices as well as mismatched
generated assets. It does not execute or accept the browser application.
"""

import hashlib
import json
import re
from pathlib import Path

from tests.conftest import PROJECT_ROOT

_OUTPUT = re.compile(
    r"(?:assets/[A-Za-z0-9_.-]+\.(?:js|css)|"
    r"fonts/[a-z][a-z0-9-]{0,63}-[0-9a-f]{64}\.(?:ttf|woff2)|"
    r"licenses/[A-Za-z0-9_.-]+|"
    r"index\.html|THIRD-PARTY-NOTICES\.txt)"
)


def _owned(root: Path, name: str) -> Path:
    assert _OUTPUT.fullmatch(name), "a manifest output stays in the static bundle"
    target = root / name
    assert not any(part.is_symlink() for part in (target, *target.parents))
    assert target.resolve().is_relative_to(root.resolve())
    return target


def test_checked_out_production_payloads_match_their_exact_byte_manifest() -> None:
    root = PROJECT_ROOT / "frontend" / "portal" / "dist"
    manifest = json.loads((root / "assets.manifest.json").read_bytes())
    assert manifest["schema"] == 1
    assert manifest["owner"] == "crypto-private-portal"
    assert manifest["manifestSelfExcluded"] is True
    seen: set[str] = set()
    for entry in manifest["files"]:
        name = entry["path"]
        assert name not in seen, "one declaration per bundled asset"
        seen.add(name)
        body = _owned(root, name).read_bytes()
        assert len(body) == entry["bytes"], name
        assert hashlib.sha256(body).hexdigest() == entry["sha256"], name
    assert {"index.html", "licenses/lightweight-charts.NOTICE"} <= seen
    assert any(name.startswith("assets/") and name.endswith(".js") for name in seen)
    assert any(name.startswith("assets/") and name.endswith(".css") for name in seen)
