"""Record the actual source theme repair and unchanged inherited Mypy refusal."""

import hashlib
import json
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-theme-01a20b61/adoption-01"
delivery = ROOT / "SOURCE-DELIVERY.json"
if hashlib.sha256(delivery.read_bytes()).hexdigest() != "044019a8751f8246cba48ce062a4b047bd51cf98feb44227275000c94722503b":
    raise RuntimeError("Source delivery identity changed")
static = json.loads((ROOT / "static-first/proof.json").read_text(encoding="utf-8"))
if not static["same_exact_known_public2_baseline_error"] or [row["exit"] for row in static["reports"]] != [0, 0, 1]:
    raise RuntimeError("Preserve unexpected actual static state")
for name, digest in static["actual_source_files"].items():
    if hashlib.sha256((REPO / name).read_bytes()).hexdigest() != digest:
        raise RuntimeError("Source changed since actual static proof: " + name)
held = {"tests/architecture/test_tripwires.py": "34fe8dc9723561a4dc82bda6bcda17a068fb69ce5d54ecfb13480d8f9527ca70", "tests/architecture/rules/scope_portal.py": "415a6806171582cdbacc8424472128ed146f34d0b3bcee918b315d2056d14616", "src/trader_dash/static/app.js": "d7e06bcc2cabe36e9b82ccd92ed0dd2de613767d17dda2201b3e0370e6e9c065"}
for name, digest in held.items():
    if hashlib.sha256((REPO / name).read_bytes()).hexdigest() != digest:
        raise RuntimeError("A held source changed: " + name)
handoff = REPO / "docs/HANDOFF.md"
raw = handoff.read_bytes()
newline = b"\r\n" if b"\r\n" in raw else b"\n"
lines = raw.splitlines(keepends=True)
matched = [index for index, line in enumerate(lines) if line.startswith(b"- **P6-PORTAL-THEME-CLAIM01a20b61-20261124:")]
if len(matched) != 1:
    raise RuntimeError("Expected one owned theme claim row")
lines[matched[0]] = b"- **P6-PORTAL-THEME SOURCE WIP01a20b61-20261124:** after EAB bounded B421/A434 recording and claim642ebe55/normal sync attempt11023 (LOCK_HELD preserved), exact six-path proposal024feef0 adopted: forced dark Trade palette removed in favor of current light/default and optional-dark tokens; local light-positive#287a6f is the closest measured focus shade (soft4.5396/surface5.1175), dark uses focus/down uses existing danger. CSS82274458, shell8c5dd32f/provenance98a4578e/catalog/routes/test hashes updated together; layout/JS/API/DOM controls, CSS prefix and current tripwire34fe8dc9/scope415a6806/P5 guards held. Full six-file Git inverse and actual before/after pins verified, custody returned from completed cache helper. Actual Ruff/format3 GREEN, strictMypy3 RED1 SAME before/after Core public2 union3/5 at service/server.py484; no Core change or suppression. This source is WIP and unqualified, official full pre-gate next and any refusal will be preserved. Source/static delivery044019a8/71e3d8fe canonical p6-portal-theme-01a20b61/adoption-01; UI/render/real Hub/allowed-role acceptance remains pending actual unified source/public2. Earlier EAB source evidence applies only to its recorded pre-theme inputs, never upgraded to this CSS head." + newline
ledger = REPO / "docs/spec/mistakes-ledger.md"
ledger_before = ledger.read_bytes()
entry = b"\n### Trade panel forced the dark palette into the default light portal (2026-11-24)\n\nActual app.css's final Trade block used fixed dark surfaces and light text despite PORTAL-DESIGN-CONTINUITY-20261108 and the existing default-light root tokens. Exact six-path repair reuses surface/ink/line/muted/soft/focus/danger, leaving geometry, CSS prefix, JS, API and control DOM unchanged; dark remains optional. A local positive shade#287a6f is the closest uniform98-percent focus shade, measured4.5396 on soft and5.1175 on surface, while optional-dark uses its existing focus; negative uses existing danger. CSS/shell/provenance catalog, routes and actual hash expectations move together; all six Git inverses and file hashes verify. Ruff/format3 pass. Strict Mypy remains RED1 on the exact same inherited Core public2 three-family request/five-family codec annotation at service/server.py484 in baseline and variant; do not widen that held owner interface, suppress it or claim CSS runtime acceptance. Official pre-gate and unified runtime/UI acceptance remain pending. Rule: extend an established themed panel with its current semantic variables, preserve its layout and state controls, and update every actual asset-hash consumer in the same source commit; color math is development evidence, not rendered UI acceptance.\n"
if b"### Trade panel forced the dark palette into the default light portal (2026-11-24)" in ledger_before:
    raise RuntimeError("Preserve existing measured lesson")
handoff.write_bytes(b"".join(lines))
ledger.write_bytes(ledger_before + (entry.replace(b"\n", b"\r\n") if b"\r\n" in ledger_before else entry))
print("Theme source WIP and exact inherited refusal recorded; no readiness upgrade")
