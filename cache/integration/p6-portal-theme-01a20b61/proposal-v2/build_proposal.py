"""Prepare a cache-only theme-continuity patch; no product import or execution."""

import ast
import difflib
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-theme-01a20b61/proposal-v2"
BASE = "5284c8f038ff469b2bb88ed15a385cbc4ca0495d"
OUT = ROOT / "prepared"
OUT.mkdir(exist_ok=False)
ENVIRONMENT = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
NAMES = (
    "src/trader_dash/static/app.css",
    "src/trader_dash/static/index.html",
    "src/trader_dash/static/PROVENANCE.json",
    "src/trader_dash/assets.py",
    "src/trader_dash/app.py",
    "tests/unit/dash/test_http_static.py",
)
HELD = ("src/trader_dash/static/app.js", "tests/architecture/test_tripwires.py", "tests/architecture/rules/scope_portal.py")


def git(*arguments):
    return subprocess.run(["git", "-C", str(REPO), *arguments], env=ENVIRONMENT, capture_output=True, check=True).stdout


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


before = {}
for name in (*NAMES, *HELD):
    expected = git("show", BASE + ":" + name)
    actual = (REPO / name).read_bytes()
    if actual != expected:
        raise RuntimeError("Preserve active source: input differs from exact5284: " + name)
    before[name] = actual
    saved = ROOT / "before" / name
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(actual)

decision = git("show", BASE + ":docs/spec/readme-answers.md").decode("utf-8")
start = decision.index("## 2026-11-08 - Retain the selected design in the React portal")
end = decision.index("\n## ", start + 4)
decision_excerpt = decision[start:end]
(ROOT / "decision.txt").write_text(decision_excerpt, encoding="utf-8", newline="\n")

css_name, html_name, provenance_name, assets_name, app_name, test_name = NAMES
css = before[css_name].decode("utf-8")
marker = "/* The early read-only Trade workspace, with all fonts and graphics kept local. */"
if css.count(marker) != 1:
    raise RuntimeError("Expected one exact owned Trade palette section")
prefix, section = css.split(marker, 1)
old_panel = ".trade-panel { --trade-bg:#101815; --trade-surface:#18221d; --trade-line:#2c3932; --trade-muted:#9aa99e; color:#e5eee7; background:var(--trade-bg); border:1px solid var(--trade-line); border-radius:16px; padding:24px; margin-block:28px; }"
new_panel = ".trade-panel { --trade-positive:#287a6f; color:var(--ink); background:var(--surface); border:1px solid var(--line); border-radius:16px; padding:24px; margin-block:28px; }"
if section.count(old_panel) != 1:
    raise RuntimeError("Exact forced-dark panel palette changed")
section = section.replace(old_panel, new_panel + '\n:root[data-theme="dark"] .trade-panel { --trade-positive:var(--focus); }', 1)
for old, new in {
    "var(--trade-bg)": "var(--surface)",
    "var(--trade-surface)": "var(--surface)",
    "var(--trade-line)": "var(--line)",
    "var(--trade-muted)": "var(--muted)",
    "#f0f5ef": "var(--ink)",
    "#d8e2d9": "var(--ink)",
    "#1d2b22": "var(--surface)",
    "#3b4a40": "var(--line)",
    "#23362b": "var(--soft)",
    "#bcd4c0": "var(--muted)",
    "#385342": "var(--line)",
    "#dce8de": "var(--ink)",
    "#101a14": "var(--surface)",
    "#35463a": "var(--line)",
    "#b6c8b9": "var(--muted)",
    "#314a39": "var(--line)",
    "#15231a": "var(--soft)",
    "#a8b9ab": "var(--muted)",
    "#24332a": "var(--line)",
    "#d9e7dc": "var(--ink)",
    "#243b2d": "var(--soft)",
    "#2c3b32": "var(--line)",
    "#a6c7aa": "var(--focus)",
    "#efa49a": "var(--danger)",
    "#a2d4ad": "var(--trade-positive)",
    "#d3dfd4": "var(--ink)",
}.items():
    section = section.replace(old, new)
if re.findall(r"#[0-9a-fA-F]{3,8}\b", section) != ["#287a6f"] or re.search(r"--trade-(?:bg|surface|line|muted)", section):
    raise RuntimeError("A forced Trade palette remains")
after_css = (prefix + marker + section).encode("utf-8")


def neutralize_palette(text):
    text = text.replace(':root[data-theme="dark"] .trade-panel { --trade-positive:var(--focus); }\n', "")
    text = re.sub(r"--trade-(?:bg|surface|line|muted|positive):#[0-9a-fA-F]+;\s*", "", text)
    return re.sub(r"#[0-9a-fA-F]{3,8}\b|var\(--[a-z-]+\)", "PALETTE", text)


if neutralize_palette(css) != neutralize_palette(after_css.decode("utf-8")):
    raise RuntimeError("A selector, layout, disabled state or nonpalette declaration changed")
if not after_css.startswith(prefix.encode("utf-8")):
    raise RuntimeError("Original light/dark roots or earlier design CSS changed")

old_css_sha = digest(before[css_name])
new_css_sha = digest(after_css)
html = before[html_name]
old_href = ("/static/app." + old_css_sha + ".css").encode()
new_href = ("/static/app." + new_css_sha + ".css").encode()
if html.count(old_href) != 1:
    raise RuntimeError("Expected only one installed CSS route in the existing shell")
after_html = html.replace(old_href, new_href, 1)
if after_html.replace(new_href, old_href, 1) != html:
    raise RuntimeError("Shell changed beyond its exact content-addressed CSS href")


class ShellShape(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.events = []

    def handle_starttag(self, tag, attrs):
        self.events.append(("start", tag, tuple((key, "CSS_ROUTE" if key == "href" and value in {old_href.decode(), new_href.decode()} else value) for key, value in attrs)))

    def handle_endtag(self, tag):
        self.events.append(("end", tag))

    def handle_data(self, data):
        self.events.append(("data", data))

    def handle_decl(self, decl):
        self.events.append(("decl", decl))


old_shape, new_shape = ShellShape(), ShellShape()
old_shape.feed(html.decode("utf-8"))
new_shape.feed(after_html.decode("utf-8"))
if old_shape.events != new_shape.events:
    raise RuntimeError("DOM, labels, disabled controls or trading semantics changed")

provenance = json.loads(before[provenance_name].decode("utf-8"))
for name, raw in (("index.html", after_html), ("app.css", after_css)):
    provenance["assets"][name]["sha256"] = digest(raw)
    provenance["assets"][name]["bytes"] = len(raw)
after_provenance = (json.dumps(provenance, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
old_provenance_sha = digest(before[provenance_name])
new_provenance_sha = digest(after_provenance)
old_html_sha = digest(html)
new_html_sha = digest(after_html)
assets = before[assets_name].decode("utf-8")
for old, new in ((old_css_sha, new_css_sha), (old_provenance_sha, new_provenance_sha), (old_html_sha, new_html_sha)):
    if old not in assets:
        raise RuntimeError("Actual asset catalog pin missing: " + old)
    assets = assets.replace(old, new)
for relative, old_size, new_size in (("app.css", len(before[css_name]), len(after_css)), ("PROVENANCE.json", len(before[provenance_name]), len(after_provenance)), ("index.html", len(html), len(after_html))):
    pattern = r'(\("' + re.escape(relative) + r'",\),\s*"[^"]+",\s*"[0-9a-f]{64}",\s*)' + str(old_size) + r"(,)"
    assets, count = re.subn(pattern, lambda match: match.group(1) + str(new_size) + match.group(2), assets)
    if count != 1:
        raise RuntimeError("Expected exactly one actual catalog row size: " + relative)
app = before[app_name].decode("utf-8")
test = before[test_name].decode("utf-8")
for old, new in ((old_css_sha, new_css_sha), (old_provenance_sha, new_provenance_sha)):
    if app.count(old) != 1 or test.count(old) != 1:
        raise RuntimeError("Expected one live route in each actual consumer")
    app = app.replace(old, new, 1)
    test = test.replace(old, new, 1)

payload = {css_name: after_css, html_name: after_html, provenance_name: after_provenance, assets_name: assets.encode("utf-8"), app_name: app.encode("utf-8"), test_name: test.encode("utf-8")}
for name, raw in payload.items():
    if name.endswith(".py"):
        ast.parse(raw)
    if b"\r" in raw:
        raise RuntimeError("Generated source must retain physical LF")
    target = OUT / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    if any(old.encode() in raw for old in (old_css_sha, old_provenance_sha, old_html_sha)):
        raise RuntimeError("A stale actual input pin remains in prepared consumer: " + name)


def luminance(color):
    rgb = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in rgb]
    return sum(value * weight for value, weight in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))


def contrast(first, second):
    brighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return round((brighter + 0.05) / (darker + 0.05), 3)


themes = {}
for theme, selector in (("light_default", ":root"), ("dark_optional", ':root[data-theme="dark"]')):
    block = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", prefix)
    if block is None:
        raise RuntimeError("Original theme root unavailable")
    tokens = dict(re.findall(r"(--[a-z-]+):\s*(#[0-9a-fA-F]{6})\s*;", block.group(1)))
    values = {
        "panel_surface": tokens["--surface"],
        "main_text": tokens["--ink"],
        "secondary_text": tokens["--muted"],
        "selected_and_notice_surface": tokens["--soft"],
        "border_and_grid": tokens["--line"],
        "up_text": "#287a6f" if theme == "light_default" else tokens["--focus"],
        "chart_line": tokens["--focus"],
        "down": tokens["--danger"],
    }
    ratios = {
        f"{role}_on_{background}": contrast(values[role], values[background])
        for role in ("main_text", "secondary_text", "up_text", "down")
        for background in ("panel_surface", "selected_and_notice_surface")
    }
    if min(ratios.values()) < 4.5:
        raise RuntimeError("The actual existing token pair loses small-text legibility")
    themes[theme] = {"tokens": tokens, "trade_values_after": values, "text_contrast_ratios": ratios}
comparison = {"kind": "STATIC_SRGB_MATH_ONLY_NOT_BROWSER_OR_ACCESSIBILITY_ACCEPTANCE", "before_for_both_themes": {"panel_surface": "#101815", "box_surface": "#18221d", "main_text": "#e5eee7", "up": "#a2d4ad", "down": "#efa49a", "local_forced_palette": True}, "after": themes, "new_palette_colors": ["#287a6f"], "semantic_shade_derivation": json.loads((ROOT / "shade-derivation.json").read_text(encoding="utf-8")), "additional_palette_only_selector": ':root[data-theme="dark"] .trade-panel', "original_layout_and_selector_projection_unchanged": True, "css_prefix_before_trade_byte_held": True, "dom_except_required_css_hash_href_byte_held": True, "javascript_api_disabled_controls_held": True, "contrast_formula": "sRGB channel linearization, luminance0.2126R+0.7152G+0.0722B, (Lhigh+0.05)/(Llow+0.05)", "limitation": "Only declared theme token pairs are evaluated; browser computed styles, rendering, keyboard/mobile and unified actual Core/Hub/Portal acceptance remain unrun."}
(ROOT / "color-comparison.json").write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")

parts = []
files = []
for name in NAMES:
    raw = payload[name]
    parts.append(f"diff --git a/{name} b/{name}\n")
    parts.extend(difflib.unified_diff(before[name].decode("utf-8").splitlines(keepends=True), raw.decode("utf-8").splitlines(keepends=True), fromfile="a/" + name, tofile="b/" + name))
    files.append({"path": name, "before_sha256": digest(before[name]), "after_sha256": digest(raw), "before_bytes": len(before[name]), "after_bytes": len(raw)})
patch = "".join(parts).encode("utf-8")
(ROOT / "theme-continuity.patch").write_bytes(patch)
archive = ROOT / "theme-continuity.zip"
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as saved:
    for name, raw in payload.items():
        saved.writestr(name, raw)
with zipfile.ZipFile(archive) as saved:
    if saved.testzip() is not None or len(set(saved.namelist())) != len(NAMES) or any(saved.read(name) != raw for name, raw in payload.items()):
        raise RuntimeError("Prepared archive readback/CRC mismatch")
for name, raw in before.items():
    if (REPO / name).read_bytes() != raw:
        raise RuntimeError("Source moved during cache preparation: " + name)
manifest = {"status": "IMMUTABLE_CACHE_ONLY_PROPOSAL_RUNTIME_UNRUN_NO_TRACKED_WRITES", "owner": "/root/p6_trade_server_controls/portal_theme_cache; session01a20b61 win-naji", "base": BASE, "decision": "PORTAL-DESIGN-CONTINUITY-20261108", "decision_excerpt_sha256": digest(decision_excerpt.encode("utf-8")), "files": files, "planned_additional_lease_paths": list(NAMES), "held_inputs": {name: digest(raw) for name, raw in before.items() if name in HELD}, "preimage_css_sha256": old_css_sha, "new_css_sha256": new_css_sha, "new_shell_sha256": new_html_sha, "new_provenance_sha256": new_provenance_sha, "patch_sha256": digest(patch), "archive_sha256": digest(archive.read_bytes()), "archive_readback_crc_verified": True, "color_comparison_sha256": digest((ROOT / "color-comparison.json").read_bytes()), "source_static": "Python consumers parsed only; no product imports/tests/render. Parent should run actual changed-file Ruff/mypy and official affected scope after adoption.", "hash_consumers": {"CSS": ["installed shell href", "assets.py catalog route/hash/size", "app.py exact static route", "test_http_static.py expected exact routes", "PROVENANCE.json CSS row"], "SHELL": ["assets.py catalog hash/size", "PROVENANCE.json index row"], "PROVENANCE": ["assets.py catalog route/hash/size", "app.py exact route", "test_http_static.py expected route"]}, "untouched": ["all original CSS before Trade section including both theme roots", "all original layout selectors/properties and responsive rules; one additional palette-only dark semantic-variable override", "JS/API/DOM semantics/disabled order and LIVE controls", "font bytes/metadata", "P5 and Portal architecture guards", "source working tree"], "remaining": ["Parent finishes current B/A boundary before source adoption", "Additional path claim/commit/normal sync", "Fresh source pin and hash-consumer verification at adoption", "Official static/affected Linux checks for changed inputs", "Unified actual Core/Hub/Portal browser/role acceptance"], "linux_jobs": 0, "native_jobs": 0, "windows_product_tests": False, "browser_render": False}
(ROOT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"manifest_sha256": digest((ROOT / "MANIFEST.json").read_bytes()), "patch_sha256": manifest["patch_sha256"], "archive_sha256": manifest["archive_sha256"], "files": files, "minimum_declared_text_contrast": {theme: min(row["text_contrast_ratios"].values()) for theme, row in themes.items()}}))
