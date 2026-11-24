"""Adopt the reused exact P7 repair hunks and one required-source consumer literal."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
P5 = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO")
ROOT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-four-repair-20261124/p7-adoption"
manifest_path = ROOT / "READY.json"
if hashlib.sha256(manifest_path.read_bytes()).hexdigest() != "6d414d839eeb10e81eff3b7ae4abc610937bc78cf4096dfe69f90dd81c9b7f63":
    raise RuntimeError("Static ready source changed")
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True, timeout=60).stdout


if git(REPO, "rev-parse", "HEAD").decode().strip() != manifest["claim_head"] or git(REPO, "status", "--porcelain"):
    raise RuntimeError("VERSION source changed after claim/static proof")
paths = list(manifest["rows"])
if git(P5, "status", "--porcelain", "--", *paths):
    raise RuntimeError("Fresh P5 changes must be preserved")
for path, row in manifest["rows"].items():
    if hashlib.sha256((REPO / path).read_bytes()).hexdigest() != row["before_sha256"] or hashlib.sha256((ROOT / "candidate" / path).read_bytes()).hexdigest() != row["candidate_sha256"]:
        raise RuntimeError("Current before/candidate source moved")
before_control = (REPO / "scripts/linux_si9_root_control.py").read_text(encoding="utf-8")
after_control = (ROOT / "candidate/scripts/linux_si9_root_control.py").read_text(encoding="utf-8")
line = '    "brain_cli_install.py": 0o644,\n'
if after_control.count(line) != 1 or after_control.replace(line, "", 1) != before_control:
    raise RuntimeError("Control DATA row inverse is not byte-exact")
before_functions = [ast.dump(node, include_attributes=False) for node in ast.parse(before_control).body if isinstance(node, ast.FunctionDef | ast.ClassDef)]
after_functions = [ast.dump(node, include_attributes=False) for node in ast.parse(after_control).body if isinstance(node, ast.FunctionDef | ast.ClassDef)]
if before_functions != after_functions:
    raise RuntimeError("Existing native control functions/classes changed")
gate_before = hashlib.sha256((REPO / "scripts/linux_gate.py").read_bytes()).hexdigest()
patches = [str(ROOT / "patches" / (path.replace("/", "__") + ".patch")) for path in paths]
git(REPO, "apply", "--check", *patches)
git(REPO, "apply", *patches)
for path, row in manifest["rows"].items():
    if hashlib.sha256((REPO / path).read_bytes()).hexdigest() != row["candidate_sha256"]:
        raise RuntimeError("Applied bytes differ from actual static candidate")
if hashlib.sha256((REPO / "scripts/linux_gate.py").read_bytes()).hexdigest() != gate_before:
    raise RuntimeError("The native gate source moved outside this repair")
proof = {"status": "ADOPTED_SOURCE_UNCOMMITTED_STATIC_GREEN_REVIEW_AND_LINUX_UNRUN", "claim_head": manifest["claim_head"], "p7_original_manifest_sha256": manifest["p7_manifest_sha256"], "p7_original_patch_sha256": manifest["p7_patch_sha256"], "rows": manifest["rows"], "p7_exact_files": sum(row["p7_byte_exact"] for row in manifest["rows"].values()), "control_function_class_count_exactly_held": len(before_functions), "control_data_row_inverse_byte_exact": True, "gate_source_sha256_held": gate_before, "old_original3_preconditions_held": True, "p7_execution_owner": True, "our_jobs_launched": 0, "native_jobs": 0, "P6_native_target": "test"}
(ROOT / "adoption-proof.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
handoff = REPO / "docs/HANDOFF.md"
before = handoff.read_bytes()
source = before.decode()
title = "# HANDOFF: current work\n\n"
if source.count(title) != 1 or "P6-NATIVE55-REPAIR5-P7-ADOPTED-20261124" in source:
    raise RuntimeError("Unexpected current HANDOFF state")
entry = "- **P6-NATIVE55-REPAIR5-P7-ADOPTED-20261124:** reused P7 exact measured repair packet79b54ea3/manifest465676f7 after original A1167PASS/4FAIL and B2620PASS/4FAIL, both clean unchanged/byte archives dd9ebfff/9d3c2784/owned freezes removed. Four files adopt supplied bytes exactly; fifth adds only its omitted independent ROLE_REQUIRED_SOURCE literal for deploy/router/brain_cli_install.py. Actual courier library now contains IMAGE's real installer0644; all original16 mode rows and108 native top-level functions/classes byte-semantic-held, one row inverse byte-exact. Helper exception binds exact uncollected native boot helper to actual pytest discovery patterns, absence of router-only policy names and direct AST skip calls; actual skip allowset/marked equality/constructor oracle remain unchanged. Four reviewed9ada source pins move with exact inverse lineage; every other4+20 row and S2/S3/caps/parent/UID/cleanup assertion stays held, no new scripts/linux_gate.py edit. Ruff/format5+strictMypy5 GREEN, new reviewed current-source Linux qualification/mutations remain UNRUN; source review requested through the same integrated reviewer. Claim5186 normal sync LOCK_HELD preserved before writes. P7 owns changed-input execution only; P6 owns source repair, no duplicate9ada jobs. Current P6 native target test(.3), P7test2/P5test3/max2; no native here and legacy55 installer alone grants no actual Root CLI/default/phase acceptance. Canonical native55-four-repair-20261124/p7-adoption READY6d414d83 and adoption-proof bind exact adopted inputs. Earlier parallel cache proposal b370 is explicitly SUPERSEDED_UNADOPTED, never tracked.\n\n"
if handoff.read_bytes() != before:
    raise RuntimeError("Concurrent HANDOFF edit")
handoff.write_bytes(source.replace(title, title + entry, 1).encode())
ledger = REPO / "docs/spec/mistakes-ledger.md"
before = ledger.read_bytes()
title = "### Native55 IMAGE row, source-pin consumers and marker construction must describe current inputs (Phase6,2026-11-24)"
if title in before.decode():
    raise RuntimeError("Preserve existing measured repair lesson")
entry = "\n\n" + title + "\n\nOfficial source9ada/basea47 produced the same4 failures in A1167PASS/B2620PASS (clean unchanged, byte archives dd9ebfff/9d3c2784, owned frozen cleanup). One was a genuine producer omission: Dockerfile's current brain_cli_install.py0644 was absent from the installed-role courier library DATA. The original actual-Dockerfile equality oracle caught it. Add that one row and update its independently literal required-source consumer together; the supplied P7 repair had not yet updated that second consumer, caught by static AST equality before adoption. Three failures were actual test-contract drift: raw marker substring counting misclassified the explicitly uncollected native boot observation helper, while one router_main and three retirement segment literals still named old source. Reuse P7's bounded collection/AST exception and exact reviewed9ada pin/inverse proofs; do not expand the real skip allowset or remove ownership/caps/parent/cleanup checks. All16 prior library rows and108 top-level native functions/classes are held; the one source row has a byte-exact inverse, and the actual native gate source is unchanged. Ruff/format5 and strictMypy5 GREEN; runtime/review/mutation acceptance remains pending. Rule: actual IMAGE/courier rows, derived source-pack names and every independent direct consumer move in the same commit; source-pin changes require exact reviewed-delta lineage rather than a blind refresh. Reuse an existing supplied repair packet before adopting a parallel proposal; superseded cache stays explicitly unadopted.\n"
if ledger.read_bytes() != before:
    raise RuntimeError("Concurrent ledger edit")
ledger.write_bytes(before + entry.encode())
print(json.dumps({"status": proof["status"], "proof_sha256": hashlib.sha256((ROOT / "adoption-proof.json").read_bytes()).hexdigest(), "p7_exact_files": proof["p7_exact_files"]}))
