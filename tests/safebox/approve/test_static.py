"""Static checks of the safe-box page (task SI8).

Owner document: .cache/si-design/PLAN.md task SI8 ("a static test: no file under approve/ names
/run/trader-sbox"; Must NOT: load third-party assets, show a secret, show AI prose on an approval
card), 4.8 (frozen static assets: plain Arabic HTML, no framework, RTL, phone first; sbweb
forwards to sbox only over web.sock) and 4.13 step 2.
"""

import ast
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
    assets = sorted(STATIC.iterdir())
    assert [path.name for path in assets] == ["app.css", "app.js", "index.html", "pair.html"]
    for path in assets:
        text = path.read_text(encoding="utf-8")
        assert EXTERNAL.search(text) is None, path.name
        assert "<iframe" not in text
        assert "localStorage" not in text
        assert "indexedDB" not in text
        assert "crypto.subtle" not in text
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


def test_the_renderer_names_no_ai_prose_field() -> None:
    tree = ast.parse((APPROVE / "web.py").read_text(encoding="utf-8"))
    strings = {
        node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
    }  # fmt: skip
    for field in ("summary", "note", "notes", "recommendation", "banner", "prose"):
        assert field not in strings, field
    assert "التوصية" not in (APPROVE / "web.py").read_text(encoding="utf-8")
