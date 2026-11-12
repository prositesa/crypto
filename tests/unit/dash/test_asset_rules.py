"""The FN2 static-asset rules and the asset manifest verifier (src/trader_dash/asset_rules.py).

Every check is a function of the module under test, so the same check runs on the real module
(it must pass) and on a mutant of its source (it must fail): a rule or a boundary that no check
can see would leave its mutant green (AGENTS.md lessons 51 and 81). The fixtures are small
synthetic byte strings; nothing is built, downloaded or read outside ``tmp_path``.
"""

# The package marker tests/unit/dash/__init__.py belongs to slice r1c of the same lane. Remove
# this line when that file is on the lane (ruff RUF100 then reports it as unused).
# ruff: noqa: INP001

import hashlib
import json
import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from trader_dash import asset_rules

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

SOURCE = Path(asset_rules.__file__).read_text(encoding="utf-8")

NAMESPACES = (
    "http://www.w3.org/2000/svg",
    "http://www.w3.org/1999/xlink",
    "http://www.w3.org/1999/xhtml",
    "http://www.w3.org/1998/Math/MathML",
    "http://www.w3.org/XML/1998/namespace",
    "http://www.w3.org/2000/xmlns/",
)

CLEAN_BUNDLE: dict[str, bytes] = {
    "shell.html": (
        b'<!doctype html>\n<html lang="ar" dir="rtl">\n<head>\n<meta charset="utf-8">\n'
        b'<meta name="color-scheme" content="light">\n<title>portal</title>\n'
        b'<link rel="stylesheet" href="assets/shell.css">\n</head>\n<body>\n'
        b'<div id="root" class="online"></div>\n'
        b'<select><option value="on">onward</option></select>\n'
        b'<input type="text" name="pairing_code">\n'
        b'<script type="module" src="assets/app.js"></script>\n</body>\n</html>\n'
    ),
    "assets/app.js": (
        b'const ns="http://www.w3.org/2000/svg";function evaluate(x){return x}\n'
        b"setTimeout(()=>evaluate(1),10);setInterval(tick,1000);\n"
        b'const t=turn.completed,https=1;el.textContent="https";\n'
    ),
    "assets/shell.css": b'.a{background:url("img/logo.svg");color:#111}\n',
    "assets/logo.svg": (
        b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        b'viewBox="0 0 1 1"><path d="M0 0h1v1z"/></svg>\n'
    ),
    "assets/ar.json": '{"title": "لوحة التحكم", "evaluate": "تقييم"}\n'.encode(),
    "assets/font.woff2": b"wOF2\xff\xfe https://example.com eval(",
    "assets/NOTICE.txt": b"MIT License\n",
}


@dataclass(frozen=True, slots=True)
class Case:
    """One asset and the exact set of rules it must break (empty: a false-positive control)."""

    label: str
    name: str
    data: bytes
    rules: frozenset[str]


def _bad(label: str, rule: str, name: str, text: str) -> Case:
    return Case(label, name, text.encode(), frozenset({rule}))


def _ok(label: str, name: str, text: str) -> Case:
    return Case(label, name, text.encode(), frozenset())


def _svg(body: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg">{body}</svg>'


CASES: tuple[Case, ...] = (
    # --- EXTERNAL_URL -------------------------------------------------------------------------
    _bad("url-https-js", "EXTERNAL_URL", "app.js", 'fetch("https://example.com/x")'),
    _bad("url-http-js", "EXTERNAL_URL", "app.js", "const u='http://example.com'"),
    _bad("url-upper-scheme", "EXTERNAL_URL", "app.js", 'const u="HTTPS://EXAMPLE.COM"'),
    _bad("url-wss-js", "EXTERNAL_URL", "app.js", 'new WebSocket("wss://example.com/ws")'),
    _bad("url-css-import", "EXTERNAL_URL", "shell.css", "@import url(https://fonts.example/c);"),
    _bad("url-html-link", "EXTERNAL_URL", "shell.html", '<a href="https://example.com">x</a>'),
    _bad("url-json", "EXTERNAL_URL", "en.json", '{"help": "see http://example.com"}'),
    _bad("url-relative-html", "EXTERNAL_URL", "shell.html", '<img src="//cdn.example/x.png">'),
    _bad("url-relative-css", "EXTERNAL_URL", "shell.css", ".a{background:url(//cdn.example/x)}"),
    _bad("url-relative-js", "EXTERNAL_URL", "app.js", 'img.src="//cdn.example/x.png"'),
    # the allowed namespace is only ever the WHOLE address (lesson 51)
    _bad("ns-prefix-svg", "EXTERNAL_URL", "logo.svg", '<svg xmlns="http://www.w3.org/2000/svgx"/>'),
    _bad(
        "ns-prefix-host",
        "EXTERNAL_URL",
        "app.js",
        'const u="http://www.w3.org/2000/svg.evil.example/a"',
    ),
    _bad(
        "ns-prefix-path", "EXTERNAL_URL", "app.js", 'const u="http://www.w3.org/2000/svg/../../x"'
    ),
    _bad("ns-https", "EXTERNAL_URL", "app.js", 'const u="https://www.w3.org/2000/svg"'),
    _bad("ns-case", "EXTERNAL_URL", "app.js", 'const u="http://WWW.W3.ORG/2000/svg"'),
    *(
        _ok(f"ns-exact-{index}", "app.js", f"const u=\"{ns}\",v='{ns}';")
        for index, ns in enumerate(NAMESPACES)
    ),
    _ok("ns-exact-svg", "logo.svg", _svg('<path d="M0 0"/>')),
    _ok("url-word-https", "app.js", 'const https=1,http="http:",s="https:/",t="https"'),
    _ok("url-longer-scheme", "app.js", 'const s="view-source+https://",t=xhttp'),
    _ok("url-local", "shell.html", '<img src="assets/x.png"><a href="/api/state">x</a>'),
    _ok(
        "url-local-css",
        "shell.css",
        '.a{background:url("img/x.png")}.b{background:url(/img/y.png)}',
    ),
    _ok("url-js-comment", "app.js", "const a=1;// a comment\nconst b=a/2//2\n"),
    _ok("url-binary-not-scanned", "logo.png", "ÿ https://example.com eval("),
    # markup attributes are read decoded, as the browser reads them
    _bad(
        "url-entity-colon",
        "EXTERNAL_URL",
        "shell.html",
        '<img src="https&#58;//evil.example/x.png">',
    ),
    _bad(
        "url-entity-slashes", "EXTERNAL_URL", "shell.html", '<img src="&#47;&#47;evil.example/x">'
    ),
    _bad(
        "url-entity-svg-href",
        "EXTERNAL_URL",
        "logo.svg",
        _svg('<image href="&#x68;ttps://evil.example/i.png"/>'),
    ),
    _bad("url-entity-tab", "EXTERNAL_URL", "shell.html", '<img src="ht&#9;tps://evil.example/x">'),
    _bad("url-backslash-relative", "EXTERNAL_URL", "shell.html", '<img src="/\\evil.example/x">'),
    _ok("url-entity-local", "shell.html", '<img src="assets&#47;x.png" alt="a &amp; b">'),
    # --- UNSAFE_HTML_SINK ---------------------------------------------------------------------
    _bad("sink-innerhtml", "UNSAFE_HTML_SINK", "app.js", "el.innerHTML=x"),
    _bad("sink-outerhtml", "UNSAFE_HTML_SINK", "app.js", "el.outerHTML=x"),
    _bad("sink-adjacent", "UNSAFE_HTML_SINK", "app.js", 'el.insertAdjacentHTML("beforeend",x)'),
    _bad("sink-react", "UNSAFE_HTML_SINK", "app.js", "h(p,{dangerouslySetInnerHTML:{__html:x}})"),
    _bad("sink-bracket", "UNSAFE_HTML_SINK", "app.js", 'el["innerHTML"]=x'),
    _bad("sink-write", "UNSAFE_HTML_SINK", "app.js", "document.write(x)"),
    _bad("sink-writeln", "UNSAFE_HTML_SINK", "app.js", "document . writeln (x)"),
    _ok("sink-longer-words", "app.js", "const innerHTMLx=1,myinnerHTML=2,$outerHTML=3"),
    _ok("sink-other-writers", "app.js", "document.writer(x);mydocument.write(x);doc.write(x)"),
    # --- DYNAMIC_CODE -------------------------------------------------------------------------
    _bad("code-eval", "DYNAMIC_CODE", "app.js", "eval(x)"),
    _bad("code-indirect-eval", "DYNAMIC_CODE", "app.js", "(0,eval)(x)"),
    _bad("code-window-eval", "DYNAMIC_CODE", "app.js", "window.eval (x)"),
    _bad("code-new-function", "DYNAMIC_CODE", "app.js", 'const f=new Function("return 1")'),
    _bad("code-new-function-ref", "DYNAMIC_CODE", "app.js", "const F=new  Function;"),
    _bad("code-function-call", "DYNAMIC_CODE", "app.js", 'const g=Function("return this")()'),
    _bad("code-timeout-string", "DYNAMIC_CODE", "app.js", 'setTimeout("go()",5)'),
    _bad("code-interval-string", "DYNAMIC_CODE", "app.js", "setInterval ( 'go()',5)"),
    _bad("code-timeout-template", "DYNAMIC_CODE", "app.js", "setTimeout(`go()`,5)"),
    _ok("code-evaluate", "app.js", "evaluate(x);medieval(x);o.evaluation=1;$eval(x);_eval(x)"),
    _ok(
        "code-function-words", "app.js", "isFunction(x);newFunction(x);o.Function(x);function f(){}"
    ),
    _ok(
        "code-timeout-callable",
        "app.js",
        "setTimeout(go,5);setInterval(()=>go(),5);resetTimeout('a')",
    ),
    # --- EVENT_HANDLER_ATTRIBUTE --------------------------------------------------------------
    _bad(
        "handler-onclick", "EVENT_HANDLER_ATTRIBUTE", "shell.html", "<button onclick=go>x</button>"
    ),
    _bad("handler-upper", "EVENT_HANDLER_ATTRIBUTE", "shell.html", "<body ONLOAD = 'go()'>"),
    _bad("handler-svg", "EVENT_HANDLER_ATTRIBUTE", "logo.svg", _svg('<a onfocus="go()"/>')),
    _ok("handler-words", "shell.html", '<option value="on" class="onward">online</option>'),
    _ok("handler-react-prop", "app.js", "h(button,{onClick:go,onChange(e){go(e)}})"),
    # --- INLINE_SCRIPT ------------------------------------------------------------------------
    _bad("script-inline", "INLINE_SCRIPT", "shell.html", "<script>go()</script>"),
    _bad("script-inline-empty", "INLINE_SCRIPT", "shell.html", '<script type="module"></script>'),
    _bad("script-src-with-body", "INLINE_SCRIPT", "shell.html", '<script src="a.js">go()</script>'),
    _bad(
        "script-javascript-href",
        "INLINE_SCRIPT",
        "shell.html",
        '<a href=" Java\tScript:go()">x</a>',
    ),
    _bad("script-svg", "INLINE_SCRIPT", "logo.svg", _svg('<script src="a.js"></script>')),
    _ok("script-external", "shell.html", '<script type="module" src="assets/app.js"></script>\n'),
    _ok("script-word", "shell.html", '<p class="script">javascript: the word, as text</p>'),
    # --- INLINE_STYLE -------------------------------------------------------------------------
    _bad("style-attribute", "INLINE_STYLE", "shell.html", '<p style="color:red">x</p>'),
    _bad("style-element", "INLINE_STYLE", "shell.html", "<style>.a{color:red}</style>"),
    _bad("style-svg-attribute", "INLINE_STYLE", "logo.svg", _svg('<path style="fill:red"/>')),
    _ok(
        "style-link",
        "shell.html",
        '<link rel="stylesheet" href="assets/shell.css"><p class="style">x</p>',
    ),
    _ok("style-react-prop", "app.js", "h(p,{className:style.a})"),
    # --- PASSWORD_FIELD -----------------------------------------------------------------------
    _bad("password-type", "PASSWORD_FIELD", "shell.html", '<input type="password">'),
    _bad("password-type-bare", "PASSWORD_FIELD", "shell.html", "<input TYPE = Password>"),
    _bad(
        "password-name", "PASSWORD_FIELD", "shell.html", '<input type="text" name="user_password2">'
    ),
    _bad("password-js-type", "PASSWORD_FIELD", "app.js", 'h(input,{type:"password"})'),
    _bad("password-js-name", "PASSWORD_FIELD", "app.js", "h(input,{name:'new-password'})"),
    _bad("password-entity-type", "PASSWORD_FIELD", "shell.html", '<input type="pass&#119;ord">'),
    _bad("password-entity-name", "PASSWORD_FIELD", "shell.html", '<input name="pass&#119;ord">'),
    _ok("password-other-fields", "shell.html", '<input type="text" name="pairing_code">'),
    _ok(
        "password-longer-words",
        "app.js",
        'o={prototype:"password",type:"passwordless",filename:"password"}',
    ),
    # --- SOURCE_MAP ---------------------------------------------------------------------------
    _bad("map-js", "SOURCE_MAP", "app.js", "const a=1;\n//# sourceMappingURL=app.js.map\n"),
    _bad(
        "map-css",
        "SOURCE_MAP",
        "shell.css",
        ".a{color:#111}\n/*# sourceMappingURL=shell.css.map */",
    ),
    _bad("map-legacy", "SOURCE_MAP", "app.js", "//@ sourceMappingURL=app.js.map"),
    _bad("map-file", "SOURCE_MAP", "assets/app.js.map", '{"version": 3}'),
    _ok("map-word", "app.js", 'const key="sourceMappingURL";'),
    # --- DEMO_DATASET -------------------------------------------------------------------------
    _bad("demo-camel", "DEMO_DATASET", "app.js", "const demoData=[1,2]"),
    _bad("demo-json", "DEMO_DATASET", "en.json", '{"demo_dataset": []}'),
    _bad("demo-attribute", "DEMO_DATASET", "shell.html", '<p data-demo="1">x</p>'),
    _bad("demo-mode", "DEMO_DATASET", "app.js", "if(DEMO_MODE){go()}"),
    _bad("demo-notice", "DEMO_DATASET", "shell.html", "<p>مثال متحرك لتوضيح الشكل فقط</p>"),
    _ok("demo-words", "app.js", "demonstrate(democracy);const demoDatabase=1,randemodata=2"),
    # --- NOT_UTF8 / UNKNOWN_ASSET_TYPE --------------------------------------------------------
    Case("utf8-invalid", "app.js", b"const a=1;\xff\xfe", frozenset({"NOT_UTF8"})),
    Case("utf8-binary-not-decoded", "font.woff2", b"wOF2\xff\xfe", frozenset()),
    _bad("type-mjs", "UNKNOWN_ASSET_TYPE", "app.mjs", "const a=1"),
    _bad("type-upper-suffix", "UNKNOWN_ASSET_TYPE", "app.JS", "const a=1"),
    _bad("type-no-suffix", "UNKNOWN_ASSET_TYPE", "README", "text"),
)
CASE_BY_LABEL = {case.label: case for case in CASES}
ALL_RULES = frozenset(rule.value for rule in asset_rules.AssetRule)


def check_case(module: types.ModuleType, label: str) -> None:
    case = CASE_BY_LABEL[label]
    findings = module.scan_asset(case.name, case.data)
    assert {finding.rule.value for finding in findings} == set(case.rules), (label, findings)
    assert all(finding.name == case.name and finding.line >= 1 for finding in findings)


def check_clean_bundle(module: types.ModuleType) -> None:
    assert module.scan_assets(CLEAN_BUNDLE) == ()
    for name, data in CLEAN_BUNDLE.items():
        assert module.scan_asset(name, data) == (), name


@pytest.mark.parametrize("label", sorted(CASE_BY_LABEL))
def test_asset_case_breaks_exactly_its_rules(label: str) -> None:
    check_case(asset_rules, label)


def test_case_labels_are_unique_and_every_rule_has_a_failing_fixture_and_a_control() -> None:
    assert len(CASE_BY_LABEL) == len(CASES)
    assert {rule for case in CASES for rule in case.rules} == ALL_RULES
    assert sum(1 for case in CASES if not case.rules) >= len(ALL_RULES)


def test_clean_bundle_has_no_finding() -> None:
    check_clean_bundle(asset_rules)


def test_rule_enum_is_closed() -> None:
    assert {
        "EXTERNAL_URL",
        "UNSAFE_HTML_SINK",
        "DYNAMIC_CODE",
        "EVENT_HANDLER_ATTRIBUTE",
        "INLINE_SCRIPT",
        "INLINE_STYLE",
        "PASSWORD_FIELD",
        "SOURCE_MAP",
        "DEMO_DATASET",
        "NOT_UTF8",
        "UNKNOWN_ASSET_TYPE",
    } == ALL_RULES
    allowed = {
        f"{asset_rules.NAMESPACE_SCHEME}://{name}" for name in asset_rules.ALLOWED_NAMESPACE_NAMES
    }
    assert allowed == set(NAMESPACES)


def test_finding_names_the_line_and_a_bounded_detail() -> None:
    data = ("const a=1;\nconst b=2;\nel.innerHTML=" + "x" * 500 + ";\n").encode()
    (finding,) = asset_rules.scan_asset("assets/app.js", data)
    assert (finding.name, finding.line, finding.rule) == (
        "assets/app.js",
        3,
        asset_rules.AssetRule.UNSAFE_HTML_SINK,
    )
    assert finding.detail == "innerHTML"
    (url,) = asset_rules.scan_asset(
        "app.js", ('\n"https://example.com/' + "a" * 500 + '"').encode()
    )
    assert url.line == 2
    assert len(url.detail) == asset_rules.MAX_DETAIL_LENGTH


def test_scan_assets_orders_by_name_and_skips_the_manifest_file() -> None:
    files = {
        "b.js": b"eval(x)",
        "a.js": b"el.innerHTML=x",
        asset_rules.MANIFEST_NAME: b'{"note": "https://example.com"}',
    }
    assert [(f.name, f.rule.value) for f in asset_rules.scan_assets(files)] == [
        ("a.js", "UNSAFE_HTML_SINK"),
        ("b.js", "DYNAMIC_CODE"),
    ]


# The two plan mutations of FN2 (PLAN.md line 911), applied to the clean bundle itself.
@pytest.mark.parametrize(
    ("name", "addition", "rule"),
    [
        ("assets/shell.css", b"\n.b{background:url(https://cdn.example/b.png)}\n", "EXTERNAL_URL"),
        ("assets/app.js", b"\nroot.innerHTML=state.html;\n", "UNSAFE_HTML_SINK"),
    ],
)
def test_plan_mutation_of_a_clean_asset_is_found(name: str, addition: bytes, rule: str) -> None:
    bundle = dict(CLEAN_BUNDLE)
    bundle[name] += addition
    findings = asset_rules.scan_assets(bundle)
    assert [(finding.name, finding.rule.value) for finding in findings] == [(name, rule)]


# --- the asset manifest -------------------------------------------------------------------------

PROJECT = "PROJECT"
ENTRY_SUFFIX = ".html"


class FixtureError(RuntimeError):
    """A fixture precondition failed: never an AssertionError, so it cannot count as a kill."""


def _require(condition: bool, what: str) -> None:
    if not condition:
        raise FixtureError(what)


def _hashed_bundle(module: types.ModuleType) -> dict[str, bytes]:
    """The clean bundle with every asset but the entry document under its content-hashed name.

    Which name stays fixed is this fixture's own expectation (the entry documents, ``.html``), not
    the module's ``is_cacheable``, so a module that hashes the entry document as well disagrees
    with the files in ``verify_manifest`` instead of agreeing with itself.
    """
    return {
        (name if name.endswith(ENTRY_SUFFIX) else module.hashed_name(name, data)): data
        for name, data in CLEAN_BUNDLE.items()
    }


def _manifest_of(module: types.ModuleType, files: dict[str, bytes]) -> object:
    licence = module.Licence(PROJECT)
    return module.AssetManifest(
        assets=tuple(module.entry_for(name, files[name], licence) for name in sorted(files))
    )


def _write_tree(root: Path, files: dict[str, bytes]) -> None:
    for name, data in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def _verify_tree(module: types.ModuleType, root: Path) -> list[tuple[str, str]]:
    """Read the tree and its manifest back from disk and return (path, rule) of every finding."""
    files = module.load_tree(root)
    manifest = module.parse_manifest(files[module.MANIFEST_NAME])
    return [
        (finding.path, finding.rule.value) for finding in module.verify_manifest(files, manifest)
    ]


def _clean_tree(module: types.ModuleType, root: Path) -> dict[str, bytes]:
    files = _hashed_bundle(module)
    _write_tree(root, files)
    (root / module.MANIFEST_NAME).write_bytes(module.render_manifest(_manifest_of(module, files)))
    return files


def _leaf(files: dict[str, bytes], suffix: str) -> str:
    (name,) = (name for name in files if name.endswith(suffix))
    return name


def check_manifest_clean(module: types.ModuleType, root: Path) -> None:
    files = _clean_tree(module, root)
    _require("shell.html" in files and len(files) == len(CLEAN_BUNDLE), "one name per clean asset")
    assert _verify_tree(module, root) == []


def check_manifest_missing_leaf(module: types.ModuleType, root: Path) -> None:
    leaf = _leaf(_clean_tree(module, root), ".css")
    (root / leaf).unlink()
    assert _verify_tree(module, root) == [(leaf, "MISSING_FILE")]


def check_manifest_extra_leaf(module: types.ModuleType, root: Path) -> None:
    _clean_tree(module, root)
    (root / "assets" / "extra.js").write_bytes(b"const a=1;\n")
    assert _verify_tree(module, root) == [("assets/extra.js", "EXTRA_FILE")]


def check_manifest_substituted_leaf(module: types.ModuleType, root: Path) -> None:
    files = _clean_tree(module, root)
    leaf = _leaf(files, ".js")
    swapped = files[leaf].replace(b"evaluate(1)", b"evaluate(2)")
    _require(swapped != files[leaf] and len(swapped) == len(files[leaf]), "same size, other bytes")
    (root / leaf).write_bytes(swapped)
    assert _verify_tree(module, root) == [(leaf, "SHA256_MISMATCH")]


def check_manifest_resized_leaf(module: types.ModuleType, root: Path) -> None:
    files = _clean_tree(module, root)
    leaf = _leaf(files, ".json")
    (root / leaf).write_bytes(files[leaf] + b"\n")
    assert _verify_tree(module, root) == [(leaf, "SHA256_MISMATCH"), (leaf, "SIZE_MISMATCH")]


def check_manifest_wrong_size_row(module: types.ModuleType, root: Path) -> None:
    files = _clean_tree(module, root)
    leaf = _leaf(files, ".svg")
    document = json.loads((root / module.MANIFEST_NAME).read_text(encoding="utf-8"))
    (row,) = (row for row in document["assets"] if row["path"] == leaf)
    row["size"] += 1
    (root / module.MANIFEST_NAME).write_text(json.dumps(document), encoding="utf-8")
    assert _verify_tree(module, root) == [(leaf, "SIZE_MISMATCH")]


def check_manifest_unhashed_name(module: types.ModuleType, root: Path) -> None:
    files = dict(CLEAN_BUNDLE)
    _write_tree(root, files)
    (root / module.MANIFEST_NAME).write_bytes(module.render_manifest(_manifest_of(module, files)))
    assert _verify_tree(module, root) == [
        (name, "NAME_NOT_CONTENT_HASHED") for name in sorted(files) if name != "shell.html"
    ]


def check_manifest_foreign_hash_in_name(module: types.ModuleType, root: Path) -> None:
    files = _hashed_bundle(module)
    leaf = _leaf(files, ".css")
    renamed = module.hashed_name("assets/shell.css", b"other bytes")
    _require(renamed != leaf, "the foreign hash differs from the file's own")
    files[renamed] = files.pop(leaf)
    _write_tree(root, files)
    (root / module.MANIFEST_NAME).write_bytes(module.render_manifest(_manifest_of(module, files)))
    assert _verify_tree(module, root) == [(renamed, "NAME_NOT_CONTENT_HASHED")]


MANIFEST_CHECKS: "dict[str, Callable[[types.ModuleType, Path], None]]" = {
    "clean": check_manifest_clean,
    "missing-leaf": check_manifest_missing_leaf,
    "extra-leaf": check_manifest_extra_leaf,
    "substituted-leaf": check_manifest_substituted_leaf,
    "resized-leaf": check_manifest_resized_leaf,
    "wrong-size-row": check_manifest_wrong_size_row,
    "unhashed-name": check_manifest_unhashed_name,
    "foreign-hash-in-name": check_manifest_foreign_hash_in_name,
}


@pytest.mark.parametrize("label", sorted(MANIFEST_CHECKS))
def test_manifest_equals_the_files(label: str, tmp_path: Path) -> None:
    MANIFEST_CHECKS[label](asset_rules, tmp_path)


def test_manifest_rule_and_licence_sets_are_closed() -> None:
    assert {rule.value for rule in asset_rules.ManifestRule} == {
        "MISSING_FILE",
        "EXTRA_FILE",
        "SIZE_MISMATCH",
        "SHA256_MISMATCH",
        "NAME_NOT_CONTENT_HASHED",
    }
    assert {licence.value for licence in asset_rules.Licence} == {
        "PROJECT",
        "MIT",
        "Apache-2.0",
        "OFL-1.1",
    }


def test_hashed_name_embeds_the_first_hex_digits_of_the_sha256() -> None:
    data = b"const a=1;\n"
    digest = hashlib.sha256(data).hexdigest()
    assert asset_rules.sha256_hex(data) == digest
    assert asset_rules.HASH_NAME_HEX == 16
    assert asset_rules.hashed_name("assets/app.js", data) == f"assets/app.{digest[:16]}.js"
    assert asset_rules.hashed_name("a.min.js", data) == f"a.min.{digest[:16]}.js"
    for unusable in ("README", "../app.js", "/app.js", "a//b.js", ".hidden.js", "a\\b.js", ""):
        with pytest.raises(asset_rules.AssetManifestError):
            asset_rules.hashed_name(unusable, data)


def test_manifest_round_trips_through_its_canonical_bytes(tmp_path: Path) -> None:
    files = _clean_tree(asset_rules, tmp_path)
    data = (tmp_path / asset_rules.MANIFEST_NAME).read_bytes()
    manifest = asset_rules.parse_manifest(data)
    assert asset_rules.render_manifest(manifest) == data
    assert [entry.path for entry in manifest.assets] == sorted(files)
    document = json.loads(data.decode("utf-8"))
    assert list(document) == ["format", "assets"]
    assert all(list(row) == ["path", "sha256", "size", "licence"] for row in document["assets"])


SHA = "0" * 64


def _row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {"path": "shell.html", "sha256": SHA, "size": 1, "licence": "MIT"}
    row.update(changes)
    return row


def _document(*rows: dict[str, object]) -> str:
    return json.dumps({"format": 1, "assets": list(rows)})


VALID_ROW_TEXT = json.dumps(_row())
BAD_MANIFESTS: dict[str, str | bytes] = {
    "not-utf8": b"\xff\xfe",
    "not-json": "{",
    "top-is-a-list": "[]",
    "format-missing": json.dumps({"assets": []}),
    "format-other": json.dumps({"format": 2, "assets": []}),
    "format-bool": json.dumps({"format": True, "assets": []}),
    "extra-top-key": json.dumps({"format": 1, "assets": [], "note": "x"}),
    "top-key-order": json.dumps({"assets": [], "format": 1}),
    "assets-not-a-list": json.dumps({"format": 1, "assets": {}}),
    "row-not-an-object": json.dumps({"format": 1, "assets": ["shell.html"]}),
    "row-missing-licence": _document({"path": "shell.html", "sha256": SHA, "size": 1}),
    "row-extra-key": _document(_row(url="x")),
    "row-duplicate-key": '{"format": 1, "assets": [' + VALID_ROW_TEXT[:-1] + ', "size": 2}]}',
    "licence-outside-set": _document(_row(licence="GPL-3.0")),
    "licence-wrong-case": _document(_row(licence="mit")),
    "licence-not-a-string": _document(_row(licence=None)),
    "sha256-short": _document(_row(sha256="0" * 63)),
    "sha256-upper": _document(_row(sha256="A" * 64)),
    "sha256-not-a-string": _document(_row(sha256=0)),
    "size-negative": _document(_row(size=-1)),
    "size-float": _document(_row(size=1.0)),
    "size-bool": _document(_row(size=True)),
    "size-string": _document(_row(size="1")),
    "size-nan": '{"format": 1, "assets": ['
    + VALID_ROW_TEXT.replace('"size": 1', '"size": NaN')
    + "]}",
    "path-parent": _document(_row(path="../shell.html")),
    "path-absolute": _document(_row(path="/shell.html")),
    "path-backslash": _document(_row(path="assets\\shell.html")),
    "path-empty-segment": _document(_row(path="assets//shell.html")),
    "path-hidden": _document(_row(path=".shell.html")),
    "path-space": _document(_row(path="shell page.html")),
    "path-too-long": _document(_row(path="a" * 201)),
    "path-not-a-string": _document(_row(path=1)),
    "path-is-the-manifest": _document(_row(path="assets.lock.json")),
    "rows-duplicate": _document(_row(), _row()),
    "rows-unsorted": _document(_row(path="b.html"), _row(path="a.html")),
    "rows-differ-by-case": _document(_row(path="A.html"), _row(path="a.html")),
}


def check_bad_manifest(module: types.ModuleType, label: str) -> None:
    text = BAD_MANIFESTS[label]
    data = text if isinstance(text, bytes) else text.encode()
    try:
        module.parse_manifest(data)
    except module.AssetManifestError:
        return
    raise AssertionError(f"{label}: the manifest was accepted")


@pytest.mark.parametrize("label", sorted(BAD_MANIFESTS))
def test_manifest_schema_refuses(label: str) -> None:
    check_bad_manifest(asset_rules, label)


def test_manifest_schema_accepts_the_valid_control_rows() -> None:
    manifest = asset_rules.parse_manifest(
        _document(
            _row(path="a.html"), _row(path="assets/b.html", licence="OFL-1.1", size=0)
        ).encode()
    )
    assert [(entry.path, entry.licence.value, entry.size) for entry in manifest.assets] == [
        ("a.html", "MIT", 1),
        ("assets/b.html", "OFL-1.1", 0),
    ]
    assert asset_rules.parse_manifest(b'{"format": 1, "assets": []}').assets == ()


def test_model_refuses_what_the_parser_refuses() -> None:
    mit = asset_rules.Licence.MIT
    good = asset_rules.AssetEntry(path="a.html", sha256=SHA, size=1, licence=mit)
    bad_rows: list[dict[str, object]] = [
        {"path": "../a.html"},
        {"sha256": "0" * 63},
        {"size": -1},
        {"size": True},
        {"licence": "MIT"},
    ]
    for changes in bad_rows:
        fields: dict[str, object] = {"path": "a.html", "sha256": SHA, "size": 1, "licence": mit}
        fields.update(changes)
        with pytest.raises(asset_rules.AssetManifestError):
            asset_rules.AssetEntry(**fields)  # type: ignore[arg-type]
    with pytest.raises(asset_rules.AssetManifestError):
        asset_rules.AssetManifest(assets=(good, good))
    with pytest.raises(asset_rules.AssetManifestError):
        asset_rules.AssetManifest(assets=[good])  # type: ignore[arg-type]


def test_verify_ignores_only_the_manifest_file_at_the_root() -> None:
    manifest = asset_rules.AssetManifest(assets=())
    name = asset_rules.MANIFEST_NAME
    assert asset_rules.verify_manifest({name: b"{}"}, manifest) == ()
    (finding,) = asset_rules.verify_manifest({f"assets/{name}": b"{}"}, manifest)
    assert (finding.path, finding.rule) == (f"assets/{name}", asset_rules.ManifestRule.EXTRA_FILE)


if sys.platform != "win32":

    def test_load_tree_refuses_a_symbolic_link(tmp_path: Path) -> None:
        _clean_tree(asset_rules, tmp_path)
        (tmp_path / "assets" / "link.js").symlink_to(tmp_path / "shell.html")
        with pytest.raises(asset_rules.AssetManifestError):
            asset_rules.load_tree(tmp_path)


# --- reviewed findings of third-party files -----------------------------------------------------

# A vendor chunk shaped like React DOM's production build (an @license header with an address,
# innerHTML handling and an error text that names an address) and its licence notice.
VENDOR_FILES: dict[str, bytes] = {
    "assets/vendor.js": (
        b"/*! @license UI (Apache-2.0) https://www.apache.org/licenses/LICENSE-2.0 */\n"
        b'function s(a,b){if("innerHTML"in a)a.innerHTML=b}'
        b'function m(a){return"https://errors.example/"+a}\n'
    ),
    "assets/NOTICE-vendor.txt": b"Apache License, Version 2.0\nhttp://www.apache.org/licenses/\n",
}
THIRD_PARTY = "Apache-2.0"
VENDOR_FINDINGS = 4
REASON = "third-party text: the address is never fetched and the markup is the framework's own"


@dataclass(frozen=True, slots=True)
class VendorTree:
    """The hashed clean bundle plus the hashed vendor files, and the manifest of the tree."""

    files: dict[str, bytes]
    manifest: object
    chunk: str
    notice: str


def _vendor_tree(
    module: types.ModuleType, *, licence: str = THIRD_PARTY, listed: bool = True
) -> VendorTree:
    files = _hashed_bundle(module)
    vendor = {module.hashed_name(name, data): data for name, data in VENDOR_FILES.items()}
    files.update(vendor)
    rows = [
        module.entry_for(name, files[name], module.Licence(licence if name in vendor else PROJECT))
        for name in sorted(files)
        if listed or name not in vendor
    ]
    manifest = module.AssetManifest(assets=tuple(rows))
    return VendorTree(files, manifest, _leaf(vendor, ".js"), _leaf(vendor, ".txt"))


def _allowances_for(
    module: types.ModuleType, files: dict[str, bytes], findings: "Iterable[Any]"
) -> tuple[object, ...]:
    """One reviewed row per finding, bound to the current bytes of its file."""
    rows = (
        module.AssetAllowance(
            path=finding.name,
            sha256=module.sha256_hex(files[finding.name]),
            line=finding.line,
            rule=finding.rule,
            detail=finding.detail,
            reason=REASON,
        )
        for finding in findings
    )
    return tuple(sorted(rows))


def check_allowance_covers_vendor(module: types.ModuleType) -> None:
    tree = _vendor_tree(module)
    findings = module.scan_assets(tree.files)
    assert [(f.name, f.line, f.rule.value, f.detail) for f in findings] == [
        (tree.notice, 2, "EXTERNAL_URL", "http://www.apache.org/licenses/"),
        (tree.chunk, 1, "EXTERNAL_URL", "https://www.apache.org/licenses/LICENSE-2.0"),
        (tree.chunk, 2, "EXTERNAL_URL", "https://errors.example/"),
        (tree.chunk, 2, "UNSAFE_HTML_SINK", "innerHTML"),
    ]
    rows = _allowances_for(module, tree.files, findings)
    assert module.apply_allowances(findings, tree.files, tree.manifest, rows) == ((), ())
    assert module.verify_manifest(tree.files, tree.manifest) == ()


def check_allowance_changed_bytes(module: types.ModuleType) -> None:
    tree = _vendor_tree(module)
    rows = _allowances_for(module, tree.files, module.scan_assets(tree.files))
    tree.files[tree.chunk] += b";\n"
    findings = module.scan_assets(tree.files)
    remaining, problems = module.apply_allowances(findings, tree.files, tree.manifest, rows)
    assert [(f.name, f.line) for f in remaining] == [
        (tree.chunk, 1),
        (tree.chunk, 2),
        (tree.chunk, 2),
    ]
    assert [(p.allowance.path, p.rule.value) for p in problems] == [
        (tree.chunk, "STALE_ALLOWANCE")
    ] * 3


def check_allowance_missing_file(module: types.ModuleType) -> None:
    tree = _vendor_tree(module)
    rows = _allowances_for(module, tree.files, module.scan_assets(tree.files))
    del tree.files[tree.notice]
    findings = module.scan_assets(tree.files)
    remaining, problems = module.apply_allowances(findings, tree.files, tree.manifest, rows)
    assert remaining == ()
    assert [(p.allowance.path, p.rule.value) for p in problems] == [
        (tree.notice, "STALE_ALLOWANCE")
    ]


def check_allowance_project_file(module: types.ModuleType) -> None:
    tree = _vendor_tree(module, licence=PROJECT)
    findings = module.scan_assets(tree.files)
    _require(len(findings) == VENDOR_FINDINGS, "the vendor files have their four findings")
    rows = _allowances_for(module, tree.files, findings)
    remaining, problems = module.apply_allowances(findings, tree.files, tree.manifest, rows)
    assert remaining == findings
    assert [p.rule.value for p in problems] == ["NOT_THIRD_PARTY"] * VENDOR_FINDINGS


def check_allowance_unlisted_file(module: types.ModuleType) -> None:
    tree = _vendor_tree(module, listed=False)
    findings = module.scan_assets(tree.files)
    _require(len(findings) == VENDOR_FINDINGS, "the vendor files have their four findings")
    rows = _allowances_for(module, tree.files, findings)
    remaining, problems = module.apply_allowances(findings, tree.files, tree.manifest, rows)
    assert remaining == findings
    assert [p.rule.value for p in problems] == ["NOT_THIRD_PARTY"] * VENDOR_FINDINGS


def check_allowance_finding_gone(module: types.ModuleType) -> None:
    tree = _vendor_tree(module)
    findings = module.scan_assets(tree.files)
    gone = module.AssetAllowance(
        path=tree.chunk,
        sha256=module.sha256_hex(tree.files[tree.chunk]),
        line=3,
        rule=module.AssetRule("UNSAFE_HTML_SINK"),
        detail="innerHTML",
        reason=REASON,
    )
    rows = tuple(sorted((*_allowances_for(module, tree.files, findings), gone)))
    remaining, problems = module.apply_allowances(findings, tree.files, tree.manifest, rows)
    assert remaining == ()
    assert [(p.allowance, p.rule.value) for p in problems] == [(gone, "STALE_ALLOWANCE")]


def check_allowance_exact_row(module: types.ModuleType) -> None:
    tree = _vendor_tree(module)
    findings = module.scan_assets(tree.files)
    header = [f for f in findings if f.name == tree.chunk and f.line == 1]
    _require(len(header) == 1, "the vendor chunk has one finding on its header line")
    rows = _allowances_for(module, tree.files, header)
    remaining, problems = module.apply_allowances(findings, tree.files, tree.manifest, rows)
    assert problems == ()
    assert [(f.name, f.line, f.rule.value) for f in remaining] == [
        (tree.notice, 2, "EXTERNAL_URL"),
        (tree.chunk, 2, "EXTERNAL_URL"),
        (tree.chunk, 2, "UNSAFE_HTML_SINK"),
    ]


ALLOWANCE_CHECKS: "dict[str, Callable[[types.ModuleType], None]]" = {
    "covers-vendor": check_allowance_covers_vendor,
    "changed-bytes": check_allowance_changed_bytes,
    "missing-file": check_allowance_missing_file,
    "project-file": check_allowance_project_file,
    "unlisted-file": check_allowance_unlisted_file,
    "finding-gone": check_allowance_finding_gone,
    "exact-row": check_allowance_exact_row,
}


@pytest.mark.parametrize("label", sorted(ALLOWANCE_CHECKS))
def test_allowance_covers_only_its_exact_reviewed_finding(label: str) -> None:
    ALLOWANCE_CHECKS[label](asset_rules)


ALLOWANCE_FIELDS: dict[str, object] = {
    "path": "assets/vendor.js",
    "sha256": SHA,
    "line": 1,
    "rule": "EXTERNAL_URL",
    "detail": "https://errors.example/",
    "reason": REASON,
}
BAD_ALLOWANCE_ROWS: dict[str, dict[str, object]] = {
    "rule-dynamic-code": {"rule": "DYNAMIC_CODE"},
    "rule-source-map": {"rule": "SOURCE_MAP"},
    "rule-inline-script": {"rule": "INLINE_SCRIPT"},
    "rule-password-field": {"rule": "PASSWORD_FIELD"},
    "line-zero": {"line": 0},
    "line-bool": {"line": True},
    "line-string": {"line": "1"},
    "sha256-upper": {"sha256": "A" * 64},
    "sha256-short": {"sha256": "0" * 63},
    "path-parent": {"path": "../vendor.js"},
    "path-is-the-manifest": {"path": "assets.lock.json"},
    "detail-empty": {"detail": ""},
    "detail-not-a-finding-detail": {"detail": "a  b"},
    "detail-too-long": {"detail": "x" * 81},
    "reason-blank": {"reason": " "},
    "reason-missing": {"reason": None},
}


def _allowance_row(module: types.ModuleType, changes: "Mapping[str, object]") -> object:
    fields = {**ALLOWANCE_FIELDS, **changes}
    fields["rule"] = module.AssetRule(fields["rule"])
    return module.AssetAllowance(**fields)


def check_bad_allowance_row(module: types.ModuleType, label: str) -> None:
    try:
        _allowance_row(module, BAD_ALLOWANCE_ROWS[label])
    except module.AssetManifestError:
        return
    raise AssertionError(f"{label}: the allowance row was accepted")


def check_bad_allowance_table(module: types.ModuleType, label: str) -> None:
    first = _allowance_row(module, {"line": 1})
    second = _allowance_row(module, {"line": 2})
    tables: dict[str, object] = {
        "rows-duplicate": (first, first),
        "rows-unsorted": (second, first),
        "rows-not-a-tuple": [first],
        "row-not-an-allowance": ("assets/vendor.js",),
    }
    empty = module.AssetManifest(assets=())
    try:
        module.apply_allowances((), {}, empty, tables[label])
    except module.AssetManifestError:
        return
    raise AssertionError(f"{label}: the allowance table was accepted")


BAD_ALLOWANCE_TABLES = (
    "rows-duplicate",
    "rows-unsorted",
    "rows-not-a-tuple",
    "row-not-an-allowance",
)


@pytest.mark.parametrize("label", sorted(BAD_ALLOWANCE_ROWS))
def test_allowance_row_refuses(label: str) -> None:
    check_bad_allowance_row(asset_rules, label)


@pytest.mark.parametrize("label", BAD_ALLOWANCE_TABLES)
def test_allowance_table_refuses(label: str) -> None:
    check_bad_allowance_table(asset_rules, label)


def test_allowance_schema_accepts_the_valid_control_rows() -> None:
    url = _allowance_row(asset_rules, {})
    sink = _allowance_row(asset_rules, {"rule": "UNSAFE_HTML_SINK", "detail": "innerHTML"})
    assert isinstance(url, asset_rules.AssetAllowance)
    assert isinstance(sink, asset_rules.AssetAllowance)
    assert (url.rule, sink.rule) == (
        asset_rules.AssetRule.EXTERNAL_URL,
        asset_rules.AssetRule.UNSAFE_HTML_SINK,
    )
    # a valid table is accepted; its rows name no file here, so each one is reported stale
    empty = asset_rules.AssetManifest(assets=())
    remaining, problems = asset_rules.apply_allowances((), {}, empty, (url, sink))
    assert remaining == ()
    assert [(p.allowance, p.rule) for p in problems] == [
        (url, asset_rules.AllowanceRule.STALE_ALLOWANCE),
        (sink, asset_rules.AllowanceRule.STALE_ALLOWANCE),
    ]
    # the rule must be the enum member itself, not its text
    text_rule = {**ALLOWANCE_FIELDS, "rule": "EXTERNAL_URL"}
    with pytest.raises(asset_rules.AssetManifestError):
        asset_rules.AssetAllowance(**text_rule)  # type: ignore[arg-type]


def test_allowance_sets_are_closed_and_the_reviewed_table_is_empty() -> None:
    assert {rule.value for rule in asset_rules.ALLOWABLE_RULES} == {
        "EXTERNAL_URL",
        "UNSAFE_HTML_SINK",
    }
    assert {rule.value for rule in asset_rules.AllowanceRule} == {
        "STALE_ALLOWANCE",
        "NOT_THIRD_PARTY",
    }
    # Rows are added in a reviewed commit together with the vendor file they name; this pin
    # changes with them.
    assert asset_rules.THIRD_PARTY_ALLOWANCES == ()
    files = _hashed_bundle(asset_rules)
    manifest = _manifest_of(asset_rules, files)
    assert isinstance(manifest, asset_rules.AssetManifest)
    findings = asset_rules.scan_assets(files)
    assert asset_rules.apply_allowances(
        findings, files, manifest, asset_rules.THIRD_PARTY_ALLOWANCES
    ) == ((), ())


# --- mutants: every rule and boundary above is seen by a named check ----------------------------


@dataclass(frozen=True, slots=True)
class Mutant:
    """One change of the module source and the check that must turn RED on it."""

    label: str
    old: str
    new: str
    red: str  # a CASES label, "bundle", "manifest:<label>" or "schema:<label>"


def _drop_row(row: str) -> tuple[str, str]:
    return (f"    ({row}),\n", "")


MUTANTS: tuple[Mutant, ...] = (
    Mutant("url-rule-off", "if not _is_allowed_address(token):", "if False:", "url-https-js"),
    Mutant(
        "url-namespace-as-prefix",
        "and name in ALLOWED_NAMESPACE_NAMES",
        "and any(name.startswith(ns) for ns in ALLOWED_NAMESPACE_NAMES)",
        "ns-prefix-svg",
    ),
    Mutant(
        "url-namespace-as-substring",
        "and name in ALLOWED_NAMESPACE_NAMES",
        "and any(ns in name for ns in ALLOWED_NAMESPACE_NAMES)",
        "ns-prefix-host",
    ),
    Mutant(
        "url-namespace-any-case",
        "and name in ALLOWED_NAMESPACE_NAMES",
        "and name.lower() in {ns.lower() for ns in ALLOWED_NAMESPACE_NAMES}",
        "ns-case",
    ),
    Mutant(
        "url-namespace-any-scheme",
        "return scheme == NAMESPACE_SCHEME and name in",
        "return name in",
        "ns-https",
    ),
    Mutant(
        "url-no-namespace",
        "return scheme == NAMESPACE_SCHEME and name in ALLOWED_NAMESPACE_NAMES",
        "return False",
        "bundle",
    ),
    Mutant("url-token-stops-early", "://[^\\s\\\"'`<>()\\\\]*", "://[\\w.]*", "ns-exact-0"),
    Mutant(
        "url-no-left-boundary",
        "(?i)(?<![a-z0-9+.\\-])(?:https?",
        "(?i)(?:https?",
        "url-longer-scheme",
    ),
    Mutant("url-http-only", "(?:https?|wss?|ftp)://", "(?:https?)://", "url-wss-js"),
    Mutant(
        "url-relative-off",
        *_drop_row("AssetRule.EXTERNAL_URL, _PROTOCOL_RELATIVE_RE"),
        "url-relative-css",
    ),
    Mutant("sink-off", *_drop_row("AssetRule.UNSAFE_HTML_SINK, _HTML_SINK_RE"), "sink-innerhtml"),
    Mutant("sink-no-react", "|dangerouslySetInnerHTML)", ")", "sink-react"),
    Mutant(
        "sink-no-boundary",
        "(?:innerHTML|outerHTML|insertAdjacentHTML|dangerouslySetInnerHTML)(?![\\w$])",
        "(?:innerHTML|outerHTML|insertAdjacentHTML|dangerouslySetInnerHTML)",
        "sink-longer-words",
    ),
    Mutant("write-off", *_drop_row("AssetRule.UNSAFE_HTML_SINK, _DOCUMENT_WRITE_RE"), "sink-write"),
    Mutant("eval-off", *_drop_row("AssetRule.DYNAMIC_CODE, _EVAL_RE"), "code-eval"),
    Mutant("eval-no-boundary", 'r"(?<![\\w$])eval(?![\\w$])"', 'r"eval"', "code-evaluate"),
    Mutant(
        "eval-call-only",
        'r"(?<![\\w$])eval(?![\\w$])"',
        'r"(?<![\\w$])eval\\("',
        "code-indirect-eval",
    ),
    Mutant(
        "new-function-off",
        *_drop_row("AssetRule.DYNAMIC_CODE, _NEW_FUNCTION_RE"),
        "code-new-function-ref",
    ),
    Mutant(
        "function-call-off",
        *_drop_row("AssetRule.DYNAMIC_CODE, _FUNCTION_CALL_RE"),
        "code-function-call",
    ),
    Mutant(
        "function-call-no-boundary",
        'r"(?<![\\w$.])Function\\s*\\("',
        'r"Function\\s*\\("',
        "code-function-words",
    ),
    Mutant(
        "timer-off", *_drop_row("AssetRule.DYNAMIC_CODE, _STRING_TIMER_RE"), "code-timeout-string"
    ),
    Mutant(
        "timer-any-argument",
        "set(?:Timeout|Interval)\\s*\\(\\s*[\\\"'`]",
        "set(?:Timeout|Interval)\\s*\\(",
        "code-timeout-callable",
    ),
    Mutant("handler-off", 'if attribute.startswith("on"):', "if False:", "handler-onclick"),
    Mutant(
        "handler-in-values",
        'if attribute.startswith("on"):',
        'if attribute.startswith("on") or (value or "").startswith("on"):',
        "handler-words",
    ),
    Mutant("script-inline-off", "if not external:", "if False:", "script-inline"),
    Mutant(
        "script-body-off",
        "if self._external_script_open and data.strip():",
        "if False:",
        "script-src-with-body",
    ),
    Mutant(
        "script-javascript-off",
        'if address.startswith("javascript:"):',
        "if False:",
        "script-javascript-href",
    ),
    Mutant(
        "script-svg-src-trusted",
        'self._kind is AssetKind.HTML and "src" in names',
        '"src" in names',
        "script-svg",
    ),
    Mutant(
        "script-external-refused",
        'self._kind is AssetKind.HTML and "src" in names',
        "False",
        "script-external",
    ),
    Mutant("style-attribute-off", 'if attribute == "style":', "if False:", "style-attribute"),
    Mutant("style-element-off", 'if tag == "style":', "if False:", "style-element"),
    # the decoded attribute value of HTML and SVG
    Mutant(
        "markup-url-raw-only",
        'for url in _URL_RE.finditer(_URL_NOISE_RE.sub("", value)):',
        "for url in ():",
        "url-entity-colon",
    ),
    Mutant(
        "markup-url-tab-kept",
        '_URL_RE.finditer(_URL_NOISE_RE.sub("", value))',
        "_URL_RE.finditer(value)",
        "url-entity-tab",
    ),
    Mutant(
        "markup-relative-off",
        "if _RELATIVE_START_RE.match(address):",
        "if False:",
        "url-entity-slashes",
    ),
    Mutant(
        "markup-relative-slash-only",
        r'r"[\\/]{2}"',
        r'r"/{2}"',
        "url-backslash-relative",
    ),
    Mutant(
        "markup-password-type-off",
        'if attribute == "type" and address == "password":',
        "if False:",
        "password-entity-type",
    ),
    Mutant(
        "markup-password-name-off",
        'if attribute == "name" and "password" in address:',
        "if False:",
        "password-entity-name",
    ),
    Mutant(
        "markup-rules-html-only",
        "_MARKUP_KINDS: Final = frozenset({AssetKind.HTML, AssetKind.SVG})",
        "_MARKUP_KINDS: Final = frozenset({AssetKind.HTML})",
        "handler-svg",
    ),
    # The raw password rows: markup attributes are also read decoded (below), so their named
    # fixtures are script assets, which only the raw scan reads.
    Mutant(
        "password-type-off",
        *_drop_row("AssetRule.PASSWORD_FIELD, _PASSWORD_TYPE_RE"),
        "password-js-type",
    ),
    Mutant(
        "password-name-off",
        *_drop_row("AssetRule.PASSWORD_FIELD, _PASSWORD_NAME_RE"),
        "password-js-name",
    ),
    Mutant(
        "password-type-no-boundary",
        "(?i)(?<![\\w$\\-])type\\s*",
        "(?i)type\\s*",
        "password-longer-words",
    ),
    Mutant("map-off", *_drop_row("AssetRule.SOURCE_MAP, _SOURCE_MAP_RE"), "map-js"),
    Mutant("map-any-mention", '"[#@]\\s*sourceMappingURL\\s*="', '"sourceMappingURL"', "map-word"),
    Mutant(
        "map-file-off",
        "if PurePosixPath(name).suffix == SOURCE_MAP_SUFFIX:",
        "if False:",
        "map-file",
    ),
    Mutant("demo-off", *_drop_row("AssetRule.DEMO_DATASET, _DEMO_RE"), "demo-camel"),
    Mutant("demo-no-notice", "(?![a-z0-9])|مثال متحرك", "(?![a-z0-9])", "demo-notice"),
    Mutant("demo-no-boundary", "|data-demo)(?![a-z0-9])", "|data-demo)", "demo-words"),
    Mutant(
        "utf8-lenient",
        'text = data.decode("utf-8")',
        'text = data.decode("utf-8", "replace")',
        "utf8-invalid",
    ),
    Mutant(
        "binary-scanned", "if kind is AssetKind.BINARY:", "if False:", "utf8-binary-not-decoded"
    ),
    Mutant("unknown-type-accepted", "if kind is None:", "if False:", "type-mjs"),
    Mutant(
        "suffix-any-case",
        "KIND_BY_SUFFIX.get(PurePosixPath(name).suffix)",
        "KIND_BY_SUFFIX.get(PurePosixPath(name).suffix.lower())",
        "type-upper-suffix",
    ),
    # the manifest
    Mutant(
        "missing-off",
        'add(entry.path, ManifestRule.MISSING_FILE, "a manifest row without its file")',
        "pass",
        "manifest:missing-leaf",
    ),
    Mutant("extra-off", "if path not in listed:", "if False:", "manifest:extra-leaf"),
    Mutant("size-off", "if len(data) != entry.size:", "if False:", "manifest:wrong-size-row"),
    Mutant("sha256-off", "if actual != entry.sha256:", "if False:", "manifest:substituted-leaf"),
    Mutant(
        "name-hash-off", "if is_cacheable(entry.path) and", "if False and", "manifest:unhashed-name"
    ),
    Mutant(
        "name-hash-any-digest",
        "_embedded_digest(entry.path) != entry.sha256[:HASH_NAME_HEX]",
        "_embedded_digest(entry.path) is None",
        "manifest:foreign-hash-in-name",
    ),
    Mutant(
        "entry-document-hashed",
        "return PurePosixPath(path).suffix not in UNCACHED_SUFFIXES",
        "return True",
        "manifest:clean",
    ),
    Mutant("duplicate-key-accepted", "if key in result:", "if False:", "schema:row-duplicate-key"),
    Mutant(
        "row-order-free",
        "if previous is not None and entry.path <= previous:",
        "if False:",
        "schema:rows-unsorted",
    ),
    Mutant(
        "case-collision-accepted",
        "if entry.path.casefold() in folded:",
        "if False:",
        "schema:rows-differ-by-case",
    ),
    Mutant(
        "format-free",
        'if type(top["format"]) is not int or top["format"] != MANIFEST_FORMAT:',
        "if False:",
        "schema:format-other",
    ),
    Mutant(
        "keys-free",
        "if not isinstance(value, dict) or tuple(value) != keys:",
        "if not isinstance(value, dict):",
        "schema:row-extra-key",
    ),
    Mutant(
        "size-any-sign",
        "if type(size) is not int or size < 0:",
        "if type(size) is not int:",
        "schema:size-negative",
    ),
    Mutant(
        "sha256-any-text",
        "if not isinstance(sha256, str) or not _SHA256_RE.fullmatch(sha256):",
        "if False:",
        "schema:sha256-upper",
    ),
    Mutant(
        "manifest-lists-itself",
        "    if path == MANIFEST_NAME:\n",
        "    if False:\n",
        "schema:path-is-the-manifest",
    ),
    # the reviewed third-party allowance
    Mutant(
        "allowance-covers-nothing",
        "covered.add((row.path, row.line, row.rule, row.detail))",
        "pass",
        "allowance:covers-vendor",
    ),
    Mutant(
        "allowance-bytes-free",
        "if data is None or sha256_hex(data) != row.sha256:",
        "if data is None:",
        "allowance:changed-bytes",
    ),
    Mutant(
        "allowance-stale-covers",
        "!= row.sha256:\n        return AllowanceRule.STALE_ALLOWANCE\n",
        "!= row.sha256:\n        return None\n",
        "allowance:missing-file",
    ),
    Mutant(
        "allowance-licence-free",
        "if licences.get(row.path, Licence.PROJECT) is Licence.PROJECT:",
        "if False:",
        "allowance:project-file",
    ),
    Mutant(
        "allowance-unlisted-is-third-party",
        "licences.get(row.path, Licence.PROJECT)",
        "licences.get(row.path, Licence.MIT)",
        "allowance:unlisted-file",
    ),
    Mutant(
        "allowance-any-finding",
        "return None if key in present else AllowanceRule.STALE_ALLOWANCE",
        "return None",
        "allowance:finding-gone",
    ),
    Mutant(
        "allowance-same-rule-covers",
        "if (finding.name, finding.line, finding.rule, finding.detail) not in covered",
        "if (finding.name, finding.rule) not in {(key[0], key[2]) for key in covered}",
        "allowance:exact-row",
    ),
    Mutant(
        "allowance-any-rule",
        "if not isinstance(rule, AssetRule) or rule not in ALLOWABLE_RULES:",
        "if not isinstance(rule, AssetRule):",
        "allowance-row:rule-dynamic-code",
    ),
    Mutant(
        "allowance-any-line",
        "if type(line) is not int or line < 1:",
        "if type(line) is not int:",
        "allowance-row:line-zero",
    ),
    Mutant(
        "allowance-any-detail",
        "if not isinstance(detail, str) or not detail or detail != _detail(detail):",
        "if not isinstance(detail, str) or not detail:",
        "allowance-row:detail-not-a-finding-detail",
    ),
    Mutant(
        "allowance-any-reason",
        "if not isinstance(reason, str) or not reason.strip():",
        "if not isinstance(reason, str):",
        "allowance-row:reason-blank",
    ),
    Mutant(
        "allowance-any-digest",
        "if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):",
        "if not isinstance(digest, str):",
        "allowance-row:sha256-upper",
    ),
    Mutant(
        "allowance-duplicates-accepted",
        "if previous is not None and key <= previous:",
        "if previous is not None and key < previous:",
        "allowance-table:rows-duplicate",
    ),
)


def _load_mutant(mutant: Mutant) -> types.ModuleType:
    # A FixtureError, never an AssertionError: a drifted anchor must not pass as a killed mutant.
    _require(SOURCE.count(mutant.old) == 1, f"{mutant.label}: the mutated text must occur once")
    module = types.ModuleType(f"asset_rules_mutant_{mutant.label.replace('-', '_')}")
    code = compile(SOURCE.replace(mutant.old, mutant.new), f"{module.__name__}.py", "exec")
    exec(code, module.__dict__)  # noqa: S102 - the module's own source with one mutated line
    return module


def _run_named_check(module: types.ModuleType, red: str, root: Path) -> None:
    kind, _, label = red.partition(":")
    if kind == "manifest":
        MANIFEST_CHECKS[label](module, root)
    elif kind == "schema":
        check_bad_manifest(module, label)
    elif kind == "allowance":
        ALLOWANCE_CHECKS[label](module)
    elif kind == "allowance-row":
        check_bad_allowance_row(module, label)
    elif kind == "allowance-table":
        check_bad_allowance_table(module, label)
    elif red == "bundle":
        check_clean_bundle(module)
    else:
        check_case(module, red)


@pytest.mark.parametrize("mutant", MUTANTS, ids=[mutant.label for mutant in MUTANTS])
def test_mutant_turns_its_named_check_red(mutant: Mutant, tmp_path: Path) -> None:
    real, mutated = tmp_path / "real", tmp_path / "mutant"
    real.mkdir()
    mutated.mkdir()
    _run_named_check(asset_rules, mutant.red, real)
    module = _load_mutant(mutant)
    with pytest.raises(AssertionError):
        _run_named_check(module, mutant.red, mutated)


def test_mutant_labels_are_unique_and_cover_every_rule() -> None:
    assert len({mutant.label for mutant in MUTANTS}) == len(MUTANTS)
    red_rules = {
        rule
        for mutant in MUTANTS
        if mutant.red in CASE_BY_LABEL
        for rule in CASE_BY_LABEL[mutant.red].rules
    }
    assert red_rules == ALL_RULES
    red_manifest = {
        mutant.red.partition(":")[2] for mutant in MUTANTS if mutant.red.startswith("manifest:")
    }
    assert red_manifest >= {
        "missing-leaf",
        "extra-leaf",
        "substituted-leaf",
        "wrong-size-row",
        "unhashed-name",
    }
    red_allowance = {
        mutant.red.partition(":")[2] for mutant in MUTANTS if mutant.red.startswith("allowance:")
    }
    assert red_allowance == set(ALLOWANCE_CHECKS)
    red_kinds = {mutant.red.partition(":")[0] for mutant in MUTANTS if ":" in mutant.red}
    assert red_kinds == {"manifest", "schema", "allowance", "allowance-row", "allowance-table"}
