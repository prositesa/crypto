"""Cache-only narrow correction of two wrongly historical deployment headers."""
import difflib
import hashlib
import json
from pathlib import Path

BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/windows-runtime-doc-audit/secondary-reconciliation-proposal")
OUT = BASE / "v3"
OUT.mkdir(exist_ok=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


names = ["docs/SECURITY.md", "docs/DEPLOYMENT_DESKTOP.md", "docs/GLOSSARY.md"]
marker = b"**Historical platform record (Windows-specific mechanism/evidence only; non-platform requirements remain subject to RULES-PRECEDENCE and later amendments)** "
records = []
patches = []
narrow = []
for name in names:
    original = (BASE / "originals" / name).read_bytes()
    prior = (BASE / "v2/candidate" / name).read_bytes()
    candidate = prior
    if name.endswith("DEPLOYMENT_DESKTOP.md"):
        boundary = prior.index(b"Current container and custody scope (2026-10-25)")
        header, remainder = prior[:boundary], prior[boundary:]
        assert header.count(marker) == 2
        header = header.replace(marker, b"")
        original_header = b"".join(original.splitlines(keepends=True)[:17])
        assert header == original_header
        candidate = header + remainder
        assert candidate[boundary - 2 * len(marker):] == remainder
        narrow.append("docs/DEPLOYMENT_DESKTOP.md: remove only the two historical markers before original header lines 12 and 15; original first 17 lines byte exact")
    target = OUT / "candidate" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(candidate)
    records.append({"path": name, "original_sha256": sha(original), "v2_sha256": sha(prior), "candidate_sha256": sha(candidate), "changed_from_v2": prior != candidate})
    patches.extend(difflib.unified_diff(original.decode().splitlines(True), candidate.decode().splitlines(True), fromfile="a/" + name, tofile="b/" + name))
    if prior != candidate:
        narrow_patch = "".join(difflib.unified_diff(prior.decode().splitlines(True), candidate.decode().splitlines(True), fromfile="v2/" + name, tofile="v3/" + name))
        (OUT / "header-correction-only.patch").write_bytes(narrow_patch.encode())

(OUT / "secondary-runtime-v3.patch").write_bytes("".join(patches).encode())
receipt = {
    "status": "FROZEN_V3_ONLY_TWO_CURRENT_HEADER_MARKERS_REMOVED_ROOT_APPLY_PENDING",
    "v2_receipt_sha256": sha((BASE / "v2/source-ready.json").read_bytes()),
    "source_pins": records,
    "only_delta_from_v2": narrow,
    "DEPLOYMENT_original_header_first_17_lines_byte_exact": True,
    "SECURITY_and_GLOSSARY_exact_v2": True,
    "all_v2_policy_corrections_and_protected_sections_preserved": True,
    "originals_v1_v2_retained": True,
    "patches": {name: sha((OUT / name).read_bytes()) for name in ["header-correction-only.patch", "secondary-runtime-v3.patch"]},
    "tracked_edits_tests_imports_native_Git": 0,
    "NEXT": "ROOT applies only the three sealed v3 candidates in the claimed worktree, records publication state; backend and native implementation readiness remain OPEN."
}
(OUT / "source-ready.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(OUT / "source-ready.json"), "sha256": sha((OUT / "source-ready.json").read_bytes()), "source_pins": records, "patches": receipt["patches"]}, indent=2))
