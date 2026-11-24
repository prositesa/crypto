"""Compare a few nearby shades as development math, not UI acceptance."""

import json
from pathlib import Path

def luminance(color):
    channels = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
    return sum(value * weight for value, weight in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))

def ratio(color, background):
    high, low = sorted((luminance(color), luminance(background)), reverse=True)
    return round((high + .05) / (low + .05), 3)

values = {shade: {"on_surface": ratio(shade, "#ffffff"), "on_soft": ratio(shade, "#f0f2ed")} for shade in ("#297d71", "#287b6f", "#287a6e", "#27796d")}
root = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p6-portal-theme-01a20b61/proposal-v1")
(root / "shade-options.json").write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
print(json.dumps(values))
