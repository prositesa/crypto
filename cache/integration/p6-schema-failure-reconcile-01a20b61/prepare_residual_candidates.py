"""Prepare three finite residual candidates without tracked writes or product imports."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-service-observers-01a20b61"
O = Path(__file__).resolve().parent / "residual-v1"
H = "4c2399027f0b965601146b8a547e6bbeddbb40fd"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def original(path: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(R), "show", H + ":" + path])


O.mkdir(exist_ok=False)
rows = []
paths = (
    "src/trader/sys/service/selfcheck.py",
    "tests/unit/service/test_production_execution_inputs.py",
    "tests/unit/service/test_operating_reader.py",
)
selfcheck = original(paths[0]).decode()
removed_import = "from trader_domain.health_wire import READ_ONLY_VERBS, CoreHealth\n"
removed_checks = '''        if READ_ONLY_VERBS != ("health", "market.snapshot", "market.subscribe"):
            return False
        if set(CoreHealth.model_fields) != {
            "ts_utc_ns",
            "ts_mono_ns",
            "service_state",
            "store_state",
            "vault_state",
            "preflight_state",
            "non_flat",
            "last_protect_verified_ns",
        }:
            return False
'''
assert selfcheck.count(removed_import) == selfcheck.count(removed_checks) == 1
new_selfcheck = selfcheck.replace(removed_import, "", 1).replace(removed_checks, "", 1)
assert new_selfcheck.replace("from trader.config.settings import Settings\n", "from trader.config.settings import Settings\n" + removed_import, 1).replace("        return _vault_metadata(vault_directory)\n", removed_checks + "        return _vault_metadata(vault_directory)\n", 1) == selfcheck
old_tree, new_tree = ast.parse(selfcheck), ast.parse(new_selfcheck)
old_fn = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == "check")
new_fn = next(n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == "check")
original_if = old_fn.body[1].body
remaining_if = new_fn.body[1].body
assert len(original_if) == 4 and len(remaining_if) == 2
assert ast.dump(remaining_if[0]) == ast.dump(original_if[0])
assert ast.dump(remaining_if[1]) == ast.dump(original_if[3])
old_other = [n for n in old_tree.body if n is not old_fn and not (isinstance(n, ast.ImportFrom) and n.module == "trader_domain.health_wire")]
new_other = [n for n in new_tree.body if n is not new_fn]
assert ast.dump(ast.Module(body=old_other, type_ignores=[])) == ast.dump(ast.Module(body=new_other, type_ignores=[]))

pending = original(paths[1]).decode()
pending_old = "            await asyncio.wait_for(observed.wait(), timeout=5)"
pending_new = "            await asyncio.wait_for(\n                observed.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000\n            )"
assert pending.count(pending_old) == 1
new_pending = pending.replace(pending_old, pending_new, 1)
assert new_pending.replace(pending_new, pending_old, 1) == pending
old_asserts = [ast.dump(n) for n in ast.walk(ast.parse(pending)) if isinstance(n, ast.Assert)]
assert old_asserts == [ast.dump(n) for n in ast.walk(ast.parse(new_pending)) if isinstance(n, ast.Assert)]

operating = original(paths[2]).decode()
inventory_start = operating.index("    # P5 S1 added the Store health reads;")
inventory = operating[inventory_start:]
assert inventory.endswith("    }\n")
new_boundary = '''    # The operating read composition may use Store ports. Keep the real forbidden
    # dependencies explicit rather than authenticating the complete own-code inventory.
    forbidden = ("socket", "trader_brain", "trader.admin.vault", "trader.sys.brain")
    assert not {
        module
        for module in imported
        if any(module == prefix or module.startswith(prefix + ".") for prefix in forbidden)
    }
'''
new_operating = operating[:inventory_start] + new_boundary
assert new_operating.replace(new_boundary, inventory, 1) == operating
operating_name = "test_the_module_reaches_no_store_brain_vault_or_socket"
operating_new_name = "test_operating_reader_reaches_no_brain_vault_or_socket"
assert new_operating.count("def " + operating_name + "(") == 1
new_operating = new_operating.replace("def " + operating_name + "(", "def " + operating_new_name + "(", 1)
assert new_operating.replace(new_boundary, inventory, 1).replace("def " + operating_new_name + "(", "def " + operating_name + "(", 1) == operating
old_op_tree, new_op_tree = ast.parse(operating), ast.parse(new_operating)
old_op_fn = next(n for n in old_op_tree.body if isinstance(n, ast.FunctionDef) and n.name == operating_name)
new_op_fn = next(n for n in new_op_tree.body if isinstance(n, ast.FunctionDef) and n.name == operating_new_name)
assert ast.dump(ast.Module(body=[n for n in old_op_tree.body if n is not old_op_fn], type_ignores=[])) == ast.dump(ast.Module(body=[n for n in new_op_tree.body if n is not new_op_fn], type_ignores=[]))
assert [ast.dump(n) for n in old_op_fn.body[:2]] == [ast.dump(n) for n in new_op_fn.body[:2]]

for path, after in zip(paths, (new_selfcheck, new_pending, new_operating), strict=True):
    before = original(path)
    destination = O / "source" / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(after.encode())
    patch = "".join(difflib.unified_diff(before.decode().splitlines(True), after.splitlines(True), fromfile="a/" + path, tofile="b/" + path)).encode()
    name = Path(path).stem + ".patch"
    (O / name).write_bytes(patch)
    rows.append({"path": path, "before_sha256": sha(before), "after_sha256": sha(after.encode()), "patch": name, "patch_sha256": sha(patch)})
static = {
    "status": "CACHE_RESIDUAL_CANDIDATES_RUNTIME_UNRUN", "base": H,
    "Root_claim": "79c68e499df7544cfed30ac926866133571be6b5",
    "paths": rows,
    "source_proof": {"selfcheck_only_two_runtime_owncensus_ifs_and_import_removed": True,
                     "selfcheck_bootstrap_socket_if_and_vault_call_AST_exact": True,
                     "selfcheck_other_definitions_AST_exact": True,
                     "selfcheck_direct_tests_byteheld": sha(original("tests/unit/service/test_selfcheck.py")),
                     "pending_whole_module_inverse_exact_and_all_asserts_in_order": True,
                     "pending_only_observed_wait_changed": True,
                     "pending_original_hub_factory_and_nosocket_claims_held": True,
                     "operating_only_one_obsolete_inventory_test_changed": True,
                     "operating_import_extraction_AST_and_all_behavior_tests_held": True,
                     "all_whole_module_raw_inverses_exact": True},
    "runtime": "UNRUN; Source selfcheck needs same integrated review and Root-owned actual failed subset",
}
(O / "SOURCE-PROOF.json").write_bytes((json.dumps(static, indent=2, sort_keys=True) + "\n").encode())
print(json.dumps({"paths": rows, "source_proof_sha256": sha((O / "SOURCE-PROOF.json").read_bytes())}))
