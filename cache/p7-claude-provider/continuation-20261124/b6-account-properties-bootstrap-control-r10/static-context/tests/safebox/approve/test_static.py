"""Static checks of the safe-box page (task SI8).

Owner document: .cache/si-design/PLAN.md task SI8 ("a static test: no file under approve/ names
/run/trader-sbox"; Must NOT: load third-party assets, show a secret, show AI prose on an approval
card), 4.8 (frozen static assets: plain Arabic HTML, no framework, RTL, phone first; sbweb
forwards to sbox only over web.sock) and 4.13 step 2.
"""

import ast
import fnmatch
import re
from pathlib import Path

from trader_safebox.approve import web

APPROVE = Path(web.__file__).parent
STATIC = APPROVE / "static"
VPS_LINK = "/run/" + "trader-sbox"  # spelled in two parts so this file does not name it
EXTERNAL = re.compile(r"(?i)(?:https?:)?//[a-z0-9.\-\[\]]|@import|url\(\s*['\"]?(?!data:)[a-z]")


def test_no_file_under_approve_names_the_vps_link_folder() -> None:
    files = [
        path for path in APPROVE.rglob("*") if path.is_file() and "__pycache__" not in path.parts
    ]
    assert {path.name for path in files} >= {
        "web.py", "pairing.py", "views.py", "index.html", "pair.html", "app.css", "app.js",
    }  # fmt: skip
    for path in files:
        assert VPS_LINK not in path.read_text(encoding="utf-8"), path
    assert web.WEB_SOCK.startswith("/run/sbox-local/")


def test_the_static_assets_load_nothing_from_anywhere_else() -> None:
    # static/ is a regular package like every data directory under src (tests/unit/scaffold/
    # test_layout.py): its __init__.py is a docstring and nothing else, and it is held to every
    # check below as well. Its bytecode cache (written when tests/safebox/frozen imports every
    # safe-box module) is not a shipped file.
    assets = sorted(path for path in STATIC.iterdir() if path.name != "__pycache__")
    assert [path.name for path in assets] == [
        "__init__.py", "app.css", "app.js", "index.html", "pair.html",
    ]  # fmt: skip
    marker = ast.parse((STATIC / "__init__.py").read_text(encoding="utf-8"))
    assert len(marker.body) == 1
    assert isinstance(marker.body[0], ast.Expr)
    assert isinstance(marker.body[0].value, ast.Constant)
    assert isinstance(marker.body[0].value.value, str)
    for path in assets:
        text = path.read_text(encoding="utf-8")
        assert EXTERNAL.search(text) is None, path.name
        assert "<iframe" not in text
        # no stored key or token (4.4, U7): WebCrypto is used only for the ephemeral seal below
        for storage in ("localStorage", "sessionStorage", "indexedDB", "caches.", "openDatabase"):
            assert storage not in text, (path.name, storage)
        assert 'type="password"' not in text  # MV-M06
    for page in ("index.html", "pair.html"):
        text = (STATIC / page).read_text(encoding="utf-8")
        assert '<html lang="ar" dir="rtl">' in text
        assert 'name="viewport" content="width=device-width, initial-scale=1"' in text
        sources = re.findall(r'(?:src|href)="([^"]*)"', text)
        assert sources == ["/static/app.css", "/static/app.js"], page
        assert "<script>" not in text  # no inline script (CSP script-src 'self')
        assert " style=" not in text  # no inline style (CSP style-src 'self')
        assert "{{csrf}}" in text


def test_the_pairing_page_has_no_phrase_slot_and_no_secret() -> None:
    pair = (STATIC / "pair.html").read_text(encoding="utf-8")
    assert "{{phrase}}" not in pair
    assert "{{sections}}" not in pair
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    assert index.index("{{phrase}}") < index.index("{{sections}}")  # the phrase heads the page
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "document.cookie" not in script  # the cookies are HttpOnly; no script reads them


def test_the_seal_is_vault_intake_s_webcrypto_v1_with_ephemeral_keys_only() -> None:
    """app.js seals exactly as vault/intake.py opens (its docstring's WebCrypto v1), with a
    non-extractable ephemeral key, and sends only the envelope; the plaintext never reaches a
    POST (MV-M01). tests/safebox/approve/test_page.py opens the same envelope format in the box."""
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    seal = script[script.index("function seal(") : script.index("function clearFields(")]
    for fixed in (
        'var curve = { name: "ECDH", namedCurve: "P-256" };',
        'subtle.importKey("raw", raw, curve, false, [])',
        'subtle.generateKey(curve, false, ["deriveBits"])',  # non-extractable, never stored
        '{ name: "ECDH", public: keys[0] }, mine.privateKey, 256',
        '{ name: "HKDF", hash: "SHA-256", salt: ENC.encode(offer.intakeId),',
        'info: ENC.encode("trader-venue-key-v1|" + offer.venue + "|" + offer.purpose) }',
        '{ name: "AES-GCM", length: 256 }, false, ["encrypt"]',
        "window.crypto.getRandomValues(new Uint8Array(12))",
        "{ intake_id: offer.intakeId, purpose: offer.purpose, v: 1, venue: offer.venue }",
        '{ name: "AES-GCM", iv: iv, additionalData: aad, tagLength: 128 }',
        'if (shown !== offer.fingerprint) { throw new Error("FINGERPRINT"); }',
    ):
        assert fixed in seal, fixed
    envelope = seal[seal.index("return JSON.stringify({") :]
    keys = re.findall(r"^\s+([a-z_]+): ", envelope, re.MULTILINE)
    assert keys == sorted(keys) == [
        "ciphertext", "ephemeral_public_key", "intake_id", "iv", "purpose", "v", "venue",
    ]  # fmt: skip
    sender = script[script.index("function sealAndSend(") :]
    sender = sender[: sender.index("\n  }\n")]
    (posted,) = re.findall(r"act\(form\.dataset\.verb, (\{[^}]*\})\)", sender)
    assert posted == "{ envelope: envelope, intake_id: offer.intakeId, v: form.dataset.v }"
    assert "clearFields(form)" in sender
    assert "!window.crypto || !window.crypto.subtle" in sender  # refuses and shows the shell path
    assert "trader-vault venue connect" in sender


def test_the_renderer_names_no_ai_prose_field() -> None:
    tree = ast.parse((APPROVE / "web.py").read_text(encoding="utf-8"))
    strings = {
        node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
    }  # fmt: skip
    for field in ("summary", "note", "notes", "recommendation", "banner", "prose"):
        assert field not in strings, field
    assert "التوصية" not in (APPROVE / "web.py").read_text(encoding="utf-8")


def test_every_static_asset_ships_in_the_package_data() -> None:
    """Page() reads its frozen assets at construction, so a wheel or image build that leaves one
    out would stop sbweb at start (SI8 review): each file under approve/static is listed by name
    in pyproject's [tool.setuptools.package-data] for trader_safebox. The package marker
    __init__.py is no asset: it ships as the module of the package trader_safebox.approve.static,
    which [tool.setuptools.packages.find] includes."""
    import tomllib  # noqa: PLC0415 - only this test reads the project file

    root = Path(__file__).resolve().parents[3]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    listed = set(project["tool"]["setuptools"]["package-data"]["trader_safebox"])
    static = root / "src" / "trader_safebox" / "approve" / "static"
    files = [path for path in static.iterdir() if path.is_file()]
    shipped = {f"approve/static/{path.name}" for path in files if path.name != "__init__.py"}
    assert shipped
    assert shipped <= listed, sorted(shipped - listed)
    assert "__init__.py" in {path.name for path in files}
    found = project["tool"]["setuptools"]["packages"]["find"]
    assert found["where"] == ["src"]
    assert any(
        fnmatch.fnmatchcase("trader_safebox.approve.static", pattern)
        for pattern in found["include"]
    )
