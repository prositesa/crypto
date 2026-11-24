"""Preserve first static contrast refusal and prepare the closest passing shade."""

import json
from pathlib import Path

PARENT = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p6-portal-theme-01a20b61")
ROOT = PARENT / "proposal-v2"
ROOT.mkdir(exist_ok=False)

def luminance(channels):
    normalized = [value / 255 for value in channels]
    linear = [value / 12.92 if value <= 0.04045 else ((value + .055) / 1.055) ** 2.4 for value in normalized]
    return sum(value * weight for value, weight in zip(linear, (.2126, .7152, .0722), strict=True))

def contrast(first, second):
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + .05) / (low + .05)

original = (41, 125, 113)
soft = (240, 242, 237)
for step in range(10_001):
    factor = 1 - step / 10_000
    candidate = tuple(round(value * factor) for value in original)
    if contrast(candidate, soft) >= 4.5:
        break
else:
    raise RuntimeError("Finite uniform-darkening comparison did not find a shade")
shade = "#" + "".join(f"{value:02x}" for value in candidate)
derivation = {"method": "First passing uniform RGB darkening sampled at0.0001 from unchanged existing light --focus; rounded to8bit channels", "focus_before": "#297d71", "positive_light": shade, "factor": factor, "sample_step": step, "rgb_delta": [new - old for new, old in zip(candidate, original, strict=True)], "contrast_on_soft_unrounded": contrast(candidate, soft), "contrast_on_surface_unrounded": contrast(candidate, (255, 255, 255)), "dark_positive": "var(--focus)", "negative_both": "var(--danger)", "root_tokens_changed": False}
(ROOT / "shade-derivation.json").write_text(json.dumps(derivation, indent=2) + "\n", encoding="utf-8")
source = (PARENT / "proposal-v1/build_proposal.py").read_text(encoding="utf-8")
source = source.replace('proposal-v1"', 'proposal-v2"', 1)
source = source.replace('new_panel = ".trade-panel { color:', f'new_panel = ".trade-panel {{ --trade-positive:{shade}; color:', 1)
source = source.replace('section = section.replace(old_panel, new_panel, 1)', 'section = section.replace(old_panel, new_panel + \'\\n:root[data-theme="dark"] .trade-panel { --trade-positive:var(--focus); }\', 1)', 1)
source = source.replace('"#a2d4ad": "var(--focus)"', '"#a2d4ad": "var(--trade-positive)"', 1)
source = source.replace('if re.search(r"#[0-9a-fA-F]{3,8}\\b|--trade-", section):', f'if re.findall(r"#[0-9a-fA-F]{{3,8}}\\b", section) != ["{shade}"] or re.search(r"--trade-(?:bg|surface|line|muted)", section):', 1)
source = source.replace('text = re.sub(r"--trade-(?:bg|surface|line|muted):#[0-9a-fA-F]+;\\s*", "", text)', 'text = text.replace(\':root[data-theme="dark"] .trade-panel { --trade-positive:var(--focus); }\\n\', "")\n    text = re.sub(r"--trade-(?:bg|surface|line|muted|positive):#[0-9a-fA-F]+;\\s*", "", text)', 1)
source = source.replace('"up_and_chart": tokens["--focus"],', f'"up_text": "{shade}" if theme == "light_default" else tokens["--focus"],\n        "chart_line": tokens["--focus"],', 1)
source = source.replace('("main_text", "secondary_text", "up_and_chart", "down")', '("main_text", "secondary_text", "up_text", "down")', 1)
source = source.replace('"new_palette_colors": []', f'"new_palette_colors": ["{shade}"], "semantic_shade_derivation": json.loads((ROOT / "shade-derivation.json").read_text(encoding="utf-8")), "additional_palette_only_selector": \':root[data-theme="dark"] .trade-panel\'', 1)
source = source.replace('"layout_and_selector_projection_unchanged": True', '"original_layout_and_selector_projection_unchanged": True', 1)
source = source.replace('"layout selectors/properties and responsive rules"', '"all original layout selectors/properties and responsive rules; one additional palette-only dark semantic-variable override"', 1)
(ROOT / "build_proposal.py").write_text(source, encoding="utf-8", newline="\n")
(PARENT / "proposal-v1/refusal.json").write_text(json.dumps({"status": "PARTIAL_CACHE_PREPARATION_STATIC_CONTRAST_REFUSED_NO_READY_MANIFEST", "source_writes": False, "cause": "Existing light --focus on selected --soft4.367 below our small-text comparison threshold4.5", "resolution": "Parent directs closest local derived positive shade only; dark semantic positive uses existing --focus and global tokens remain unchanged", "successor": "../proposal-v2"}, indent=2) + "\n", encoding="utf-8")
print(json.dumps(derivation))
