"""Exact frozen Core4-function measurement, no source/HANDOFF edits or imports."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-core4-functions6-v1"
P = B / "root-fixture1-failed1-orchestration-v1/pregate"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha((P / "RESULT.json").read_bytes()) == "2bda6a7b4556d21da7616de167c5b9f8aac36804a503acfade598f51e5e7c408"
pg = json.loads((P / "RESULT.json").read_bytes())
assert pg["exit"] == 0 and pg["head"] == "6022deb708bd66cd6e354048e1de45047edcab47"
name = "tests/unit/service/test_brain_current_status.py"
raw = (Path(pg["worktree"]) / name).read_bytes()
assert sha(raw) == "9afe2d9a2d9ba37ec95f2573a72f45b0299504ac0cc12a850c969d21726b01fb"
helper = R / "_wf/codex-01a187fc/run_startup_vertical_healthy6_checked_20261113.py"
helper_raw = helper.read_bytes()
assert sha(helper_raw) == "1051081e6ff89eee04b395658c15af4deb437bb03d35b81ac450a9bbfc5a335f"
definitions = [node for node in ast.parse(helper_raw.decode("utf-8")).body if isinstance(node, ast.FunctionDef) and node.name in {"literal_names", "census"}]
assert len(definitions) == 2
namespace = {"ast": ast, "sha": sha}
exec(compile(ast.Module(body=definitions, type_ignores=[]), "<pinned-pure-Core-AST-census>", "exec"), namespace)
rows = {row["selector"]: row for row in namespace["census"](name, raw)}
functions = ["test_no_effective_human_activation_never_publishes_or_constructs_signin",
             "test_changed_actual_owner_refuses_before_substituted_operation_then_restores_healthy",
             "test_genuine_current_receipt_is_held_by_old_timer_then_real_signin_gets_one_probe",
             "test_unpublished_hold_reconnects_retain_only_latest_notification_per_provider"]
selectors = [name + "::" + function for function in functions]
assert [rows[selector]["literal_cases"] for selector in selectors] == [1, 3, 1, 1]
old_healthy = json.loads((B / "root-pin-repair-healthy6-orchestration-v1/healthy6/SELECTORS.json").read_bytes())
assert not set(selectors) & set(old_healthy) and sha(helper.read_bytes()) == sha(helper_raw)
assert not E.exists()
E.mkdir()
(E / "SELECTORS.json").write_bytes((json.dumps(selectors, indent=2) + "\n").encode("utf-8"))
proof = {"head": pg["head"], "tree": pg["tree"], "source_sha256": sha(raw), "selected": [rows[s] for s in selectors],
         "function_count": 4, "literal_cases": 6, "old_healthy6_not_selected": True, "no_reserved_literal_request": True,
         "pregate_sha256": sha((P / "RESULT.json").read_bytes()), "helper_sha256": sha(helper_raw),
         "selectors_sha256": sha((E / "SELECTORS.json").read_bytes()),
         "scope": "Bounded trace retrieval from unchanged baseline; provisional F mapping is not actual cause; no cure or rerun of interrupted243."}
(E / "PREFLIGHT.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"function_count": 4, "literal_cases": 6, "selectors_sha256": proof["selectors_sha256"],
                  "preflight_sha256": sha((E / "PREFLIGHT.json").read_bytes())}))
