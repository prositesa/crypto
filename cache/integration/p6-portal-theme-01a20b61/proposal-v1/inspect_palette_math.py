"""Pure development color arithmetic; never import product or tests."""

import json
from pathlib import Path
import re

root = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p6-portal-theme-01a20b61/proposal-v1")
text = (root / "before/src/trader_dash/static/app.css").read_text(encoding="utf-8")

def luminance(color):
    rgb = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in rgb]
    return sum(value * weight for value, weight in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))

def contrast(first, second):
    brighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return round((brighter + 0.05) / (darker + 0.05), 3)

result = {}
for theme, selector in (("light_default", ":root"), ("dark_optional", ':root[data-theme="dark"]')):
    block = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", text)
    tokens = dict(re.findall(r"(--[a-z-]+):\s*(#[0-9a-fA-F]{6})\s*;", block.group(1)))
    result[theme] = {f"{role}_on_{background}": contrast(tokens[role], tokens[background]) for role in ("--ink", "--muted", "--focus", "--danger") for background in ("--surface", "--soft")}
(root / "first-palette-math.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result))
