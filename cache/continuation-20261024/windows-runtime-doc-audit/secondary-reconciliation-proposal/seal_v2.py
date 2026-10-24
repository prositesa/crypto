"""Narrow ROOT review corrections; preserve frozen v1 and originals unchanged."""
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/continuation-20261024/windows-runtime-doc-audit/secondary-reconciliation-proposal"
OUT = BASE / "v2"
FILES = ("docs/SECURITY.md", "docs/DEPLOYMENT_DESKTOP.md", "docs/GLOSSARY.md")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


old = {p: (BASE / "candidate" / p).read_bytes() for p in FILES}
current = {p: b.decode("utf-8") for p, b in old.items()}
marker_old = "portable provider/security requirements remain in force"
marker_new = "non-platform requirements remain subject to RULES-PRECEDENCE and later amendments"
counts = {p: text.count(marker_old) for p, text in current.items()}
current = {p: text.replace(marker_old, marker_new) for p, text in current.items()}
s = "docs/SECURITY.md"
sc_old = "| SC-RV-03 | Pipe DACL and remote-client rejection from Python | VP-09 (the ADMIN pipe DACL still excludes remote clients at every level) |"
sc_new = "| SC-RV-03 | Historical Windows pipe-DACL/remote-client target (retired); current native Linux endpoint/peer-identity rejection must be proved under the approved SO_PEERCRED/profile contract | Native Linux endpoint/peer-identity negative evidence required; old Windows VP-09 observations do not qualify it |"
if current[s].count(sc_old) != 1:
    raise ValueError("SC-RV-03 exact row not unique")
current[s] = current[s].replace(sc_old, sc_new, 1)
g = "docs/GLOSSARY.md"
assumption_old = "One user, CCR2116 Linux runtime with separate approved containers, Python 3.14.6 native runtime; old Windows 11 Pro laptop machine facts are historical development evidence only."
assumption_new = "One user, CCR2116 Linux runtime with separate approved containers and the hash-pinned native Python runtime from the current Linux locks. The old Windows 11 Pro laptop/Python 3.14.6 inventory is historical development evidence only; it is not a Linux gate pin or runtime-version assertion."
if current[g].count(assumption_old) != 1:
    raise ValueError("A-01 exact assumption not unique")
current[g] = current[g].replace(assumption_old, assumption_new, 1)
new = {p: text.encode("utf-8") for p, text in current.items()}
OUT.mkdir(parents=True, exist_ok=True)
for p, raw in new.items():
    dest = OUT / "candidate" / p
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
tiny = "".join("".join(difflib.unified_diff(old[p].decode().splitlines(keepends=True), new[p].decode().splitlines(keepends=True), fromfile="a/" + p, tofile="b/" + p)) for p in FILES)
full = "".join("".join(difflib.unified_diff((BASE / "originals" / p).read_text(encoding="utf-8").splitlines(keepends=True), new[p].decode().splitlines(keepends=True), fromfile="a/" + p, tofile="b/" + p)) for p in FILES)
(OUT / "review-corrections-only.patch").write_text(tiny, encoding="utf-8")
(OUT / "secondary-runtime-v2.patch").write_text(full, encoding="utf-8")
protected = {}
for first, last in (("### 1.6 Invariants", "### 1.7 Promotion"), ("### 2.12 Reason codes", "### 2.13 Id formats"), ("### 2.13 Id formats", "### 2.14 Configuration"), ("## 3. Tool catalogue", "## 4. Document map")):
    original = (BASE / "originals" / g).read_text(encoding="utf-8")
    a = original[original.index(first):original.index(last)]
    z = current[g][current[g].index(first):current[g].index(last)]
    protected[first] = {"byte_exact": a == z, "sha256": sha(a.encode())}
result = {
    "status": "FROZEN_V2_THREE_DOCS_REVIEW_CORRECTIONS_ONLY_ROOT_APPLY_PENDING",
    "original_v1_receipt": {"path": str(BASE / "source-ready.json"), "sha256": sha((BASE / "source-ready.json").read_bytes())},
    "source_pins": {p: {"original": sha((BASE / "originals" / p).read_bytes()), "v1": sha(old[p]), "candidate": sha(new[p])} for p in FILES},
    "marker_counts": counts,
    "exact_only_corrections": [
        {"before": marker_old, "after": marker_new},
        {"before": sc_old, "after": sc_new},
        {"before": assumption_old, "after": assumption_new},
    ],
    "v1_and_originals_retained": True,
    "candidate_root": str(OUT / "candidate"),
    "patches": {n: {"path": str(OUT / n), "sha256": sha((OUT / n).read_bytes())} for n in ("review-corrections-only.patch", "secondary-runtime-v2.patch")},
    "GLOSSARY_protected_sections": protected,
    "purpose": "Do not revive superseded non-platform rules through history labels; make retired pipe-DACL probe explicitly historical/native Linux proof open; don't turn old Windows/Python3.14.6 inventory into current Linux gate/runtime evidence.",
    "tracked_edits_tests_imports_native_Git": 0,
    "NEXT": "ROOT review these exact three corrections and apply v2 candidates only in the released worktree; update current HANDOFF evidence/state in same commit. No new functional run or new backend acceptance.",
}
path = OUT / "source-ready.json"
path.write_text(json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(path), "sha256": sha(path.read_bytes()), "pins": result["source_pins"], "patches": result["patches"], "marker_counts": counts, "protected_all_exact": all(x["byte_exact"] for x in protected.values())}))
