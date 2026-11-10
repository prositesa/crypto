import hashlib
import json
import subprocess
from pathlib import Path

b = Path(__file__).parent
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1")
git = lambda *args: subprocess.check_output(["git", "-C", str(w), *args])
head = "bcfdeb5b693ce5e25fe0ed7d8bd30f6b1b6510b3"
assert git("rev-parse", "HEAD").decode().strip() == head
assert git("status", "--porcelain=v1", "--untracked-files=all") == b""
home = b / "UID_FROZEN_bcfdeb5b6"
home.mkdir(exist_ok=False)
rows = {}
for name in ("scripts/linux_gate.py", "scripts/linux_si9_root_control.py", "tests/unit/deploy/test_si9_route_b_controls.py", "tests/unit/scaffold/test_linux_gate_router.py", "tests/fixtures/vault/linux_vault_v1.json"):
    raw = git("show", head + ":" + name)
    assert raw == (w / name).read_bytes()
    target = home / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as output:
        output.write(raw)
    rows[name] = {"sha256": hashlib.sha256(raw).hexdigest(), "blob": git("rev-parse", head + ":" + name).decode().strip(), "path": str(target)}
tables = (b / "UID_FROZEN_6377513f9/NATIVE_TABLES.json").read_bytes()
(home / "NATIVE_TABLES.json").write_bytes(tables)
proof = b / "UID_RETIRE_NAMES_EXACT_SOURCE_PROOF.json"
result = {"format": "uid.si9b.retire-names-fixed-freeze.v1", "status": "SOURCE_FIXED_NATIVE_FAILED1_PENDING",
          "head": head, "tree": git("rev-parse", "HEAD^{tree}").decode().strip(), "branch": "claude/p6-si9-routeb", "files": rows,
          "source_archive": str(home), "archive_not_checkout": True,
          "base": "6377513f9cfb01ed9f6e9f0861bfb78b6c4af045", "base_packet": str(b / "UID_ROUTE_B_FINAL_SOURCE_PACKET.json"),
          "changed_paths": git("diff", "--name-only", "6377513f9", head).decode().splitlines(),
          "inverse": {"path": str(proof), "sha256": hashlib.sha256(proof.read_bytes()).hexdigest()},
          "native_oracle": {"ast_sha256": "da70b272791527374912b3661323a2d2b118e1e801da5c1c1b6d73d0451660f5", "assertions": 135},
          "tables": {"path": str(home / "NATIVE_TABLES.json"), "sha256": hashlib.sha256(tables).hexdigest(), "byte_exact_637": True, "final_count": 14},
          "statics": "Ruff/format/mypy2 GREEN; not author PG/native",
          "HOST": "ONLY unchanged original failed FakeOs subject returned; no tests/conftest imports",
          "failed_selector": "tests/unit/deploy/test_si9_route_b_controls.py::test_retire_refuses_a_same_shape_replacement_before_any_effect_and_keeps_it",
          "payloads_assertions_unchanged": True, "guard_calls_order_unchanged": True,
          "retained_actual": {"label": "DIAG-SI9B-DELTA17-6377513F-ARM-A", "outcome": "60PASS1FAIL/CLEAN", "Root_result": "5f75457b", "actual_child6_file1": "PASS", "old_review_miss": "c9b9 canonical diagnostic output"},
          "next": "Root ONLY failed1 then current affected61-path x86 A/B; no60 replay, no oldfb91 input reuse. E11 exact KIT source/pin rebind plus separate U1-config-ID fix; UID readonly KIT review resumes.",
          "driver": {"path": str(b / "si9b_judge.py"), "sha256": hashlib.sha256((b / "si9b_judge.py").read_bytes()).hexdigest(), "algorithm_unchanged": True, "old_two_pass_and9mutants": "Source637 modeled DATA only retained, not rerun/current native"},
          "ready": False, "native_acceptance": False}
target = b / "UID_RETIRE_NAMES_FIXED_FROZEN.json"
with target.open("x", encoding="utf-8") as output:
    output.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
assert git("status", "--porcelain=v1", "--untracked-files=all") == b""
print(target)
print(hashlib.sha256(target.read_bytes()).hexdigest())
print(head, result["tree"])
print(json.dumps(rows, indent=2))
