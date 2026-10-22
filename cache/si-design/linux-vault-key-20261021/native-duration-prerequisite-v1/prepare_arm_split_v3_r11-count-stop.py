"""Prepare metadata-only v3. Never execute a duration/product/container command."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
old_path = HERE / "arm_split_host_r11_v2.py"
assert sha(old_path) == "34873b6b5f257d1836b726aa013f28e80741909becf8b7c7d3effc51fd3b6c71"
old = old_path.read_text(encoding="utf-8")
anchor = ' vv=[m.group(1).decode("utf-8") for m in re.finditer(rb"^(tests/[^\\r\\n]+?::[^\\r\\n]+?) PASSED(?: \\[\\s*\\d+%\\])?\\r?$",stdout,re.MULTILINE)]'
assert old.count(anchor) == 1
replacement = (' vv=[]\n'
    ' try:\n'
    '  ' + anchor.lstrip() + '\n'
    ' except Exception as vv_error:\n'
    '  metadata_errors.append("vv-"+type(vv_error).__name__)')
new = old.replace(anchor, replacement)
assert new.count("arm_split_host_r11_v2.py") == 1
assert new.count("arm-split-plan-r11-v2.json") == 2
new = new.replace("arm_split_host_r11_v2.py", "arm_split_host_r11_v3.py").replace("arm-split-plan-r11-v2.json", "arm-split-plan-r11-v3.json")
assert new.replace("arm_split_host_r11_v3.py", "arm_split_host_r11_v2.py").replace("arm-split-plan-r11-v3.json", "arm-split-plan-r11-v2.json").replace(replacement, anchor) == old
ast.parse(new)
host = HERE / "arm_split_host_r11_v3.py"
assert not host.exists()
host.write_bytes(new.encode())
diff = HERE / "arm-split-host-v2-v3-only.diff"
assert not diff.exists()
diff.write_bytes("".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), fromfile=old_path.name, tofile=host.name)).encode())
plan = json.loads((HERE / "arm-split-plan-r11-v2.json").read_bytes())
plan["host_runner_sha256"] = sha(host)
plan["host_runner_path"] = host.name
plan["root_review_v3_correction"] = "VV UTF8 decoding now joins ordinary metadata errors as an explicit RED receipt/terminal rather than escaping. Raw stdout retained; no source/config/selector/time-limit changes."
plan_path = HERE / "arm-split-plan-r11-v3.json"
assert not plan_path.exists()
plan_path.write_bytes((json.dumps(plan, indent=2) + "\n").encode())
proof = {
    "status": "V3_PREPARED_ONLY_NO_EXECUTION_OR_FRESH_ACTUAL_FREEZE",
    "host_sha256": sha(host),
    "inner_byteexact_v1_sha256": sha(HERE / "arm_split_inner_r11_v1.py"),
    "plan_sha256": sha(plan_path),
    "v2_host_sha256_preserved": sha(old_path),
    "v2_plan_sha256_preserved": sha(HERE / "arm-split-plan-r11-v2.json"),
    "exact_inverse": "Restore versioned host/plan names, remove one try/except around otherwise exact vv decoding list and its empty initialization. Inversion restores whole v2 text exactly.",
    "source_config_selectors_IDsets_timeouts_images_unchanged": True,
    "actual_guard_captured": False,
    "functional_import_collection_or_container_runs": 0,
    "diff_sha256": sha(diff),
    "builder_sha256": sha(Path(__file__)),
}
proof_path = HERE / "arm-split-harness-preparation-r11-v3.json"
assert not proof_path.exists()
proof_path.write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps({"host": sha(host), "plan": sha(plan_path), "proof": sha(proof_path)}))
