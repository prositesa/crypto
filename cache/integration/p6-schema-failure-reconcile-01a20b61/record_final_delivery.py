"""Byte-verified actual finite source delivery, not runtime or review acceptance."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

O = Path(__file__).resolve().parent
R = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-service-observers-01a20b61")
B = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
PARENT = "4414f5bd957408c2dc318419b9b8a657ae5a423d"


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(R), *args])


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


head = git("rev-parse", "HEAD").decode().strip()
assert head.startswith("b32b1b1b0d")
assert git("status", "--porcelain=v1") == b""
assert git("rev-parse", "origin/codex/p6-service-observers-01a20b61").decode().strip() == head
production_path = "src/trader/sys/service/selfcheck.py"
expected = {
    "tests/unit/service/test_admin_composition.py": "b909e2f2aadbbc3726a22118e0fb0a809bf7dcb346ad0e386c21efc874703607",
    "tests/unit/service/test_app.py": "803d781ba3c541b3fe9c638fa0c66582ff0bf72aa7015c19069d312abfc6c153",
    production_path: "2e9a6874d66cb74ac46f587d12b3a7a2e8bb416ded5423468cdfa68e4ef29ee8",
    "tests/unit/service/test_production_execution_inputs.py": "bc2ed7b53d6701b96351f1dae0a3ab04c47c83afaa0cd89f85d3381f59ef3bc7",
    "tests/unit/service/test_operating_reader.py": "7a59477c03e7f1662f4b18e043ddb64fa16255458dfdfe96d82c0e37fe3ec03a",
}
for path, digest in expected.items():
    raw = (R / path).read_bytes()
    assert raw == git("show", head + ":" + path) and sha(raw) == digest
changed = git("diff", "--name-only", B, head).decode().splitlines()
assert set(changed) == set(expected) | {"docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
assert git("diff", "--name-only", B, head, "--", "src").decode().splitlines() == [production_path]
direct = "tests/unit/service/test_selfcheck.py"
assert git("show", B + ":" + direct) == git("show", head + ":" + direct) == (R / direct).read_bytes()
residual = json.loads((O / "residual-v2/SOURCE-PROOF.json").read_bytes())
static = json.loads((O / "actual-residual-static/STATIC.json").read_bytes())
app_static = json.loads((O / "actual-app-static/STATIC.json").read_bytes())
assert static["status"] == app_static["status"] == "GREEN"
out = O / "final-source-delivery"
out.mkdir(exist_ok=False)
row = {
    "status": "ACTUAL_CLEAN_PUSHED_FINITE_SOURCE_READY_FOR_SAME_REVIEW_RUNTIME_UNRUN",
    "head": head, "base": B, "predecessor": PARENT,
    "branch": "codex/p6-service-observers-01a20b61", "worktree": str(R),
    "claim_original": "f8935b4e31c7f287ea80596f20fb4297e336de7c",
    "claim_new_scope": "79c68e499df7544cfed30ac926866133571be6b5",
    "Root_postclaim_sync": {"session": 51383, "result": "TERMINAL_LOCK_HELD", "exit": 1, "lock_preserved": True},
    "own_extra_sync": {"session": 57206, "exit": 0, "up": 3990, "down": 0, "conflicts": 0,
                       "local_deletion_refusals": 127205, "router_drift": 5,
                       "refusals_preserved": True, "no_complete_mirror_claim": True},
    "source_sha256": expected, "changed_paths": changed,
    "direct_selfcheck_test_byteheld_sha256": sha((R / direct).read_bytes()),
    "all_other_production_paths_byteheld": True,
    "residual_raw_inverse_AST_scope_proof": residual,
    "actual_residual_static": static, "actual_app_static": app_static,
    "terminal_evidence_sha256": sha((O / "residual-v1/TERMINAL-CAUSES.json").read_bytes()),
    "app_terminal_confirmation_sha256": sha((O / "actual-adoption/APP-TERMINAL-TRACE-CONFIRMATION.json").read_bytes()),
    "review": {"required": "SAME_ROOT_INTEGRATED_REVIEW", "production_scope": [production_path], "status": "PENDING", "test_only_no_new_reviewer": True},
    "runtime": "UNRUN; Root prescribes one actual failed subset only after source review; no helper Docker/DIAG/native/SSH/product import",
    "selectors_renamed": {
        "tests/unit/service/test_admin_composition.py::test_release_schema_audit_failure_withdraws_the_actual_native_admin_lifetime": "tests/unit/service/test_admin_composition.py::test_schema_metadata_keeps_financial_integrity_at_the_actual_order_read",
        "tests/unit/service/test_operating_reader.py::test_the_module_reaches_no_store_brain_vault_or_socket": "tests/unit/service/test_operating_reader.py::test_operating_reader_reaches_no_brain_vault_or_socket",
    },
    "custody": "RETURN_TO_ROOT_ALL_FINITE_HELPER_PATHS; no helper source writer remains; branch/worktree retained clean for Root consumption",
    "phase_release_deploy": "OPEN_NOT_ACCEPTED",
}
(out / "SOURCE-DELIVERY.json").write_bytes((json.dumps(row, sort_keys=True, indent=2) + "\n").encode())
(out / "SOURCE-TRAIN.patch").write_bytes(git("diff", B, head, "--", *expected))
(out / "LAST-SOURCE.patch").write_bytes(git("diff", PARENT, head, "--", *expected))
(out / "SELF_CHECK_SOURCE.patch").write_bytes(git("diff", B, head, "--", production_path))
(out / "COMMITTED.patch").write_bytes(git("diff", B, head))
selected = [out / name for name in ("SOURCE-DELIVERY.json", "SOURCE-TRAIN.patch", "LAST-SOURCE.patch", "SELF_CHECK_SOURCE.patch", "COMMITTED.patch")]
selected += [O / "residual-v2/SOURCE-PROOF.json", O / "residual-v2/STATIC.json", O / "residual-v1/TERMINAL-CAUSES.json", O / "actual-residual-static/STATIC.json", O / "actual-app-static/STATIC.json", O / "actual-adoption/APP-TERMINAL-TRACE-CONFIRMATION.json", O / "v2/SOURCE-PROOF.json", O / "app-public-observers-v1/SOURCE-PROOF.json"]
archive = out / "ACTUAL_SOURCE.zip"
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as z:
    for path in selected:
        z.write(path, str(path.relative_to(O)).replace("\\", "/"))
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist())) == len(selected)
    for path in selected:
        assert z.read(str(path.relative_to(O)).replace("\\", "/")) == path.read_bytes()
receipt = {"head": head, "delivery_sha256": sha((out / "SOURCE-DELIVERY.json").read_bytes()), "zip_sha256": sha(archive.read_bytes()), "members": len(selected), "CRC_all_bytes_verified": True, "runtime": "UNRUN", "review": "PENDING_SAME_REVIEW"}
(out / "PACKAGE-PROOF.json").write_bytes((json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode())
print(json.dumps(receipt))
