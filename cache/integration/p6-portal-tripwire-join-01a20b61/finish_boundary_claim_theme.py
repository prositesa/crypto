"""Record the completed exact B/A boundary, then claim the separately authorized CSS slice."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
THEME = CANON / ".cache/integration/p6-portal-theme-01a20b61"
OUT = THEME / "adoption-01"
OUT.mkdir(exist_ok=False)
HEAD = "eab8824041f6229f58a12516f8a3b146b465ef70"
environment = dict(os.environ)
environment["GIT_OPTIONAL_LOCKS"] = "0"

def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], env=environment, capture_output=True, check=True).stdout

if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
    raise RuntimeError("Preserve current source; exact clean completed boundary required")
jobs = {}
for label, status in (("PRE-P6PORTAL-0963-B", "RED"), ("PRE-P6PORTAL-5284-B", "RED"), ("PRE-P6PORTAL-EAB-B", "GREEN"), ("PRE-P6PORTAL-EAB-A", "GREEN")):
    data = json.loads((CANON / ".cache/integration/qualifications" / label / "result.json").read_text(encoding="utf-8"))
    if data["status"] != status or data["identity"] != "PROVEN_CLEAN_AND_UNCHANGED" or not data["worktree_removed"]:
        raise RuntimeError("Actual terminal/identity/cleanup evidence refused")
    archive = Path(data["archive"])
    if hashlib.sha256(archive.read_bytes()).hexdigest() != data["archive_sha256"]:
        raise RuntimeError("Archive SHA mismatch")
    with zipfile.ZipFile(archive) as saved:
        if saved.testzip() is not None or len(saved.namelist()) != len(set(saved.namelist())):
            raise RuntimeError("Archive CRC/census mismatch")
    jobs[label] = {key: data[key] for key in ("head", "base", "leg", "status", "identity", "required", "archive_sha256", "worktree_removed")}
if jobs["PRE-P6PORTAL-EAB-B"]["head"] != HEAD or jobs["PRE-P6PORTAL-EAB-A"]["head"] != HEAD:
    raise RuntimeError("B/A source heads differ")
src_tree = git("rev-parse", HEAD + ":src").decode().strip()
if src_tree != git("rev-parse", "5284c8f038ff469b2bb88ed15a385cbc4ca0495d:src").decode().strip():
    raise RuntimeError("Bounded old Green reuse source identity changed")
review = CANON / ".cache/integration/p6-portal-default-01a20b61/independent-review-5284.json"
if hashlib.sha256(review.read_bytes()).hexdigest() != "9a8dc23ecc56a026c2ebe0986536c98efea89ea8fb4cf12029933df4d34f064e":
    raise RuntimeError("Independent one-literal source review changed")
boundary = {"status": "BOUNDED_B421_A434_GREEN_NOT_PHASE_ACCEPTANCE", "head": HEAD, "src_tree_equal_to_5284": src_tree, "jobs": jobs, "old_broad_job_stays_red": "2903PASS/1FAIL", "reuse": "All src bytes/modes and other test inputs unchanged; only aggregate expectation repaired; source independent review CLOSED0 reused by exact src identity", "review_sha256": "9a8dc23ecc56a026c2ebe0986536c98efea89ea8fb4cf12029933df4d34f064e", "native_jobs": 0, "default_hub_runtime_accepted": False, "all11_phase6_exits": "OPEN_REQUIRES_FINAL_COHERENT_ACCEPTANCE"}
target = ROOT / "BOUNDARY-EAB.json"
if target.exists():
    raise RuntimeError("Preserve immutable prior boundary")

manifest_path = THEME / "proposal-v2/MANIFEST.json"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
if hashlib.sha256(manifest_path.read_bytes()).hexdigest() != "024feef06b8577c11d9615593d40e8ae21feb24108cee03c96f668ab09d5494b":
    raise RuntimeError("Theme proposal changed")
inputs = {"status": "CLAIM_ONLY_THEME_SOURCE_UNCHANGED", "base_head": HEAD, "proposal_base": manifest["base"], "proposal_sha256": "024feef06b8577c11d9615593d40e8ae21feb24108cee03c96f668ab09d5494b", "decision": manifest["decision"], "files": []}
for row in manifest["files"]:
    raw = (REPO / row["path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != row["before_sha256"]:
        raise RuntimeError("Fresh actual theme before pin differs: " + row["path"])
    saved = OUT / "before" / row["path"]
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(raw)
    inputs["files"].append({"path": row["path"], "sha256": row["before_sha256"], "bytes": len(raw)})
inputs["held_current_tripwire_sha256"] = hashlib.sha256((REPO / "tests/architecture/test_tripwires.py").read_bytes()).hexdigest()
inputs["held_tripwire_manifest_difference"] = "Known exact aggregate14->15 repair; old proposal held input adb2dbea superseded by current34fe8dc9, no theme change to this file permitted"
inputs["mypy_known_baseline"] = "Actual Core public2 three-family parameter/five-family codec gap; strict3 baseline and proposal both RED1, never waive"

handoff = REPO / "docs/HANDOFF.md"
before_hf = handoff.read_bytes()
newline = b"\r\n" if b"\r\n" in before_hf else b"\n"
lines = before_hf.splitlines(keepends=True)
matched = [index for index, line in enumerate(lines) if line.startswith(b"- **P6-PORTAL MEASURED REPAIR01a20b61-20261124:")]
if len(matched) != 1:
    raise RuntimeError("Expected owned boundary row")
lines[matched[0]] = b"- **P6-PORTAL BOUNDARY EAB01a20b61-20261124:** source eab8824041 official changed-test B421 GREEN against5284 (archive92f14b0a) and required file-I/O A434 GREEN against16732 on tripwires/H3/server (archivebec11692); both clean unchanged identity/byte archives/owned frozen removed. Old broad5284 job remains RED2903PASS/1FAIL (archive19e7377a), its unchanged-source Green inputs reused only through exact src-tree19926289 and one repaired aggregate assertion; original0963 RED53/four groups stays1ef3bcf5. Independent source review CLOSED0 artifact9a8dc23e covers the sole server UTF8 literal; actual source bytes unchanged through eab. Canonical BOUNDARY-EAB.json and all-src-reuse-proof preserve exact scope/receipts. Native0, Portal Docker slot released. Current P5 guard presence/absence union, real default/Hub/allowed-UID/whole-phase acceptance and all11 exits remain OPEN." + newline
claim = b"- **P6-PORTAL-THEME-CLAIM01a20b61-20261124:** after recorded EAB B/A boundary, Root explicitly delegates narrow PORTAL-DESIGN-CONTINUITY-20261108 repair to p6_trade_server_controls / Codex01a20b61 / win-naji on existing claude/p6-portal. Owned only src/trader_dash/static/app.css, index.html (stylesheet hash href only), PROVENANCE.json, assets.py/app.py (actual hash literals/size only) and tests/unit/dash/test_http_static.py exact hash expectations, plus HANDOFF/ledger. Use measured existing surface/ink/line/muted/soft/focus/danger tokens, local closest light-positive shade#287a6f and optional-dark focus, no layout/JS/API/DOM-control or P5 guard edit. Source claim commit/normal sync precede exact six-file cache proposal024feef0 adoption; fresh six before pins match currenteab, current tripwire34fe8dc9 stays held. Contrast math only light>=4.54/dark>=6.48, no UI acceptance. Known strictMypy baseline Core public2 union3/5 RED1 is preserved; no suppression or refusal bypass, unified runtime/UI remains pending public2 ownership. Before inputs canonical p6-portal-theme-01a20b61/adoption-01."
lines.insert(matched[0] + 2, claim + newline + newline)
ledger = REPO / "docs/spec/mistakes-ledger.md"
ledger_before = ledger.read_bytes()
entry = b"\nMeasured completion of the aggregate repair: exact eab8824041 changed-test B421 GREEN/archive92f14b0a and original-source I/O A434 GREEN/archivebec11692, both official clean unchanged/byte-verified/owned cleanup. Preserve original broad5284 RED2903PASS/1FAIL and its archive19e7377a; all src bytes/modes equal src-tree19926289, so only its unaffected Green evidence is reused. No old RED job is relabelled Green, no default/whole-phase acceptance follows. Boundary evidence is immutable BOUNDARY-EAB.json before the separately claimed theme inputs change.\n"
target.write_text(json.dumps(boundary, indent=2) + "\n", encoding="utf-8")
(OUT / "claim-inputs.json").write_text(json.dumps(inputs, indent=2) + "\n", encoding="utf-8")
handoff.write_bytes(b"".join(lines))
ledger.write_bytes(ledger_before + (entry.replace(b"\n", b"\r\n") if b"\r\n" in ledger_before else entry))
print(json.dumps({"boundary_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "theme_claim_inputs_sha256": hashlib.sha256((OUT / "claim-inputs.json").read_bytes()).hexdigest(), "source_unchanged": True, "css_adopted": False}))
