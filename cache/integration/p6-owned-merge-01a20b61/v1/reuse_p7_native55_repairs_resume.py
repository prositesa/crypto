"""Reuse the original five-file P7 packet and complete its one omitted independent consumer row."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
P7 = CANON / ".cache/p7-claude-provider/continuation-20261124/native55-execution/repair-9ada"
PARENT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-four-repair-20261124"
OUT = PARENT / "p7-adoption"
if not OUT.is_dir():
    raise RuntimeError("Expected the preserved partial P7 preparation")
manifest_path = P7 / "repair-manifest.json"
patch_path = P7 / "native55-9ada-measured-repair.full-index.patch"
if hashlib.sha256(manifest_path.read_bytes()).hexdigest() != "465676f751099093b17cbc3e9b554e484deaae1c89a9fe80e998eda2c22ff99a" or hashlib.sha256(patch_path.read_bytes()).hexdigest() != "79b54ea3132d3c474f9d682d328bc10d360f298b41ed1e46bbb2a21a62e3eb68":
    raise RuntimeError("P7 packet changed")

def write_exact(target, content):
    if target.exists():
        if target.read_bytes() != content:
            raise RuntimeError("Partial cache content differs; preserve it")
    else:
        target.write_bytes(content)


manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], check=True, capture_output=True).stdout.decode().strip()
status = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], check=True, capture_output=True).stdout
if head != "5186fb1c2cd41263ee914e0a17bd2435bfbba4a3" or status:
    raise RuntimeError("Expected clean claimed VERSION source")
for proof in manifest["proofs"]:
    if hashlib.sha256(Path(proof["path"]).read_bytes()).hexdigest() != proof["sha256"]:
        raise RuntimeError("P7 inverse/input proof changed")
rows = {}
for row in manifest["files"]:
    path = row["path"]
    before = (REPO / path).read_bytes()
    candidate = Path(row["candidate_file"]).read_bytes()
    if hashlib.sha256(before).hexdigest() != row["base_sha256"] or hashlib.sha256(candidate).hexdigest() != row["candidate_sha256"]:
        raise RuntimeError("Actual P7/current before images differ")
    supplied = candidate
    if path == "tests/unit/scaffold/test_linux_si9_root_control.py":
        source = candidate.decode()
        anchor = '                "deploy/router/brain_clock_probe.py",\n'
        if source.count(anchor) != 1 or '                "deploy/router/brain_cli_install.py",\n' in source:
            raise RuntimeError("Expected the exact one missing independent required-source literal")
        source = source.replace(anchor, '                "deploy/router/brain_cli_install.py",\n' + anchor, 1)
        candidate = source.encode()
        if candidate.replace(b'                "deploy/router/brain_cli_install.py",\n', b"", 1) != supplied:
            raise RuntimeError("P7 consumer extension inverse differs")
    ast.parse(candidate)
    for kind, content in (("before", before), ("candidate", candidate), ("p7-supplied", supplied)):
        target = OUT / kind / path
        target.parent.mkdir(parents=True, exist_ok=True)
        write_exact(target, content)
    patch = "".join(difflib.unified_diff(before.decode().splitlines(True), candidate.decode().splitlines(True), fromfile="a/" + path, tofile="b/" + path)).encode()
    target = OUT / "patches" / (path.replace("/", "__") + ".patch")
    target.parent.mkdir(parents=True, exist_ok=True)
    write_exact(target, patch)
    rows[path] = {"before_sha256": hashlib.sha256(before).hexdigest(), "candidate_sha256": hashlib.sha256(candidate).hexdigest(), "p7_supplied_sha256": hashlib.sha256(supplied).hexdigest(), "p7_byte_exact": candidate == supplied, "patch_sha256": hashlib.sha256(patch).hexdigest()}
required_name = "ROLE_REQUIRED_SOURCE"
production = ast.parse((OUT / "candidate/scripts/linux_si9_root_control.py").read_bytes())
assignments = {node.targets[0].id: node.value for node in production.body if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)}
modes = ast.literal_eval(assignments["ROLE_LIBRARY_MODES"])
required = assignments[required_name]
if not isinstance(required, ast.Call) or not isinstance(required.args[0], ast.Set):
    raise RuntimeError("Actual derived required-source declaration changed shape")
actual = {node.value for node in required.args[0].elts if isinstance(node, ast.Constant) and isinstance(node.value, str)} | {"deploy/router/" + name for name in modes}
tests = ast.parse((OUT / "candidate/tests/unit/scaffold/test_linux_si9_root_control.py").read_bytes())
compares = [node for node in ast.walk(tests) if isinstance(node, ast.Compare) and len(node.comparators) == 1 and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq) and ast.unparse(node.comparators[0]) == "control.ROLE_REQUIRED_SOURCE"]
if len(compares) != 1 or not isinstance(compares[0].left, ast.Call):
    raise RuntimeError("Actual independent required-source oracle changed shape")
expected = ast.literal_eval(compares[0].left.args[0])
if actual != expected or modes.get("brain_cli_install.py") != 0o644:
    raise RuntimeError("Actual IMAGE/courier/independent source contract still differs")
record = {"status": "REUSED_P7_FIVE_FILE_CACHE_STATIC_PENDING_ADOPTION_UNRUN", "claim_head": head, "source": manifest["source"], "p7_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(), "p7_patch_sha256": hashlib.sha256(patch_path.read_bytes()).hexdigest(), "p7_proofs": manifest["proofs"], "rows": rows, "reuse": "Four files exactly supplied P7 bytes; fifth adds only the missing independent ROLE_REQUIRED_SOURCE expected literal. Original P7 packet/proofs untouched; no duplicate implementation adopted.", "helper_exception": "Reuse exact P7 conditional exception: actual pytest configured discovery patterns must exclude this exact helper; ROUTER_ONLY/on_router_target text and direct AST pytest skip/skipif calls forbidden. Actual helper unchanged and contains direct native LINUX_GATE_TARGET equality assertion; actual skip allowset, marked equality and constructor oracle unchanged. This is constrained semantic/collection evidence, not an unconditional path waiver.", "extra_consumer_cause": "P7's new MODE row automatically extends ROLE_REQUIRED_SOURCE; its independent exact expected-source set omitted the new filename. One static literal completes the same direct consumer contract before runtime.", "actual_required_source_matches_independent_literal": True, "own_parallel_cache_preparation": "Earlier preparation.json b3702576 is superseded/unadopted; neither its generic AST-scanner alternative nor any of its other candidate source bytes is adopted", "windows_product_tests_run": False}
(OUT / "preparation.json").write_bytes((json.dumps(record, indent=2) + "\n").encode())
superseded = {"status": "SUPERSEDED_UNADOPTED_CACHE_ONLY", "reason": "P7's independently prepared exact repair packet became available before any tracked source write; reuse its work through p7-adoption instead of a second repair", "original_manifest_sha256": hashlib.sha256((PARENT / "preparation.json").read_bytes()).hexdigest(), "replacement_manifest": str(OUT / "preparation.json"), "original_source_candidates_never_adopted": True}
(PARENT / "SUPERSEDED.json").write_bytes((json.dumps(superseded, indent=2) + "\n").encode())
print(json.dumps({"preparation_sha256": hashlib.sha256((OUT / "preparation.json").read_bytes()).hexdigest(), "p7_exact_files": sum(row["p7_byte_exact"] for row in rows.values()), "actual_required_source_equal": actual == expected}))
