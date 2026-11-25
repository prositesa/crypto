"""Publish only metadata for the unadopted device-setup proposal."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess

AREA = Path(__file__).parent
ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61")
prepared = json.loads((AREA / "PREPARED.json").read_bytes())
assert subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"]).decode().strip() == prepared["base"]
assert not subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain"])

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def funcs(raw):
    return {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(raw).body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}

fixture = "tests/unit/service/default_ca_native_controls.py"
before = (ROOT / fixture).read_bytes()
after = (AREA / "source" / fixture).read_bytes()
old, new = funcs(before), funcs(after)
held = [name for name in old if name != "run_controls"]
assert all(old[name] == new[name] for name in held)
graph = "tests/unit/service/trade_portal_native_controls.py"
old_graph = (ROOT / graph).read_bytes()
new_graph = (AREA / "source" / graph).read_bytes()
inverse_graph = new_graph.replace(b"open_portal_devices", b"create_portal_devices")
assert inverse_graph == old_graph
assert len(list(n for n in ast.walk(ast.parse(old_graph)) if isinstance(n, ast.Assert))) == len(list(n for n in ast.walk(ast.parse(new_graph)) if isinstance(n, ast.Assert)))
report = {
    "status": "SOURCE_PROVEN_SETUP_DEFECT_CACHE_CORRECTION_RUNTIME_UNRUN",
    "source_base": prepared["base"],
    "actual_native_failure": {"first": "PortalTlsError: PORTAL_TLS_DEADLINE", "archive": "0a3339a384809073fb0701f05dcbf48d8f9bf5f4b29801d7de8bc7d12f36aca4", "child_root_cause": "UNKNOWN; no arbitrary backend logs were read"},
    "defect_proof": [
        "linux_trade_portal_control.run creates fresh empty /data/portal, then calls default_layout.run before the Graph role loop.",
        "default_ca_native_controls.owner_role directly constructs kernel.Supervisor and calls bind_portal_tls/listen/serve; it bypasses IMAGE.run_services and its sole _portal_device_inputs call.",
        "defaultCa.portal_role calls create_app; _Runtime.lifespan opens existing portal devices; no earlier selected path creates devices.lock/devices.json.",
        "The existing production _portal_device_inputs initializes via create_portal_devices only inside IMAGE.run_services; it requires an actual active_release/cwd, unavailable to this staging-only case.",
        "Current Graph portal_role creates custody only after the DefaultCA stage, which cannot reach listener startup with fresh absent device files."
    ],
    "correction": [
        "One fixed private --portal-init entry before the first issuer/owner invokes the same original create_portal_devices(SystemClock()) context manager as production IMAGE initialization.",
        "Original ServiceSpec portal wrapper enforces actual UID/GID1002, group1004, NNP and zero capabilities; _native_leaf_profile checks them in the initializer.",
        "Initializer uses original Kernel _fork_exec incoming=None, track_pidfd=True and existing OwnedChild.join; no KeyPayload.pipe, CSR, key or leaf FD enters it.",
        "Initializer runs exactly once; both DefaultCA restart and later Graph open the retained custody. Graph import/call changes create to open; no state reset/unlink or missing-state fallback.",
        "Existing original outer RoleChildren/180s/FD and prefix owners retain uncertain child custody and own reverse cleanup. No new controller, Root route or acceptance gate."
    ],
    "ordinary_control": {"new": "test_fresh_default_then_restart_and_graph_open_same_durable_custody", "meaning": "Actual ordinary-UID original DeviceCustody API: absent existing open refuses, one initialization, two later open/close cycles preserve records/revision/CSRF/inode; duplicate create refuses without changing state", "native_UID_authority_or_actual_failure_cause_claim": False,
                         "reuse_existing": ["tests/unit/dash/test_devices.py::test_restart_retains_device_csrf_and_consumed_original_code", "tests/unit/dash/test_devices.py::test_restart_refuses_unsafe_or_incomplete_existing_custody_without_reinitializing"]},
    "source_guards": {"all_old_default_functions_classes_except_run_controls_AST_exact": held, "OwnedChild__launch_clock_budgets_TLS_and_profile_AST_exact": True, "Graph_whole_inverse_exact_after_two_name_replacements": True, "Graph_all_assertions_held": True, "IMAGE_product_device_implementation_and_all_deadlines_unchanged": True},
    "custody": {"tracked_edits": False, "writer_lease": "NOT_REQUESTED_YET; requires Root claim before adoption", "native_target": "test HELD; no SSH/runtime/test or cleanup executed"},
    "rows": prepared["rows"],
    "static": {"AST5": "GREEN", "Ruff_logical_filename_context5": "GREEN", "format5": "GREEN", "Mypy_real_path_Linux_runtime": "UNRUN; required after adoption", "report_sha256": sha((AREA / "CACHE_STATIC.json").read_bytes())},
    "history": ["First stale-head preparation refused before output/source; Root moved docs-only79358 to88c13, verified exact2doc delta.", "First absolute-shadow Ruff check used incorrect per-file context and showed178errors; no GREEN credit. Logical filename stdin fixed context; one new type-only import error corrected, final5checks GREEN.", "Initial unused test key-pipe initializer design rejected by Root before adoption; final source uses incoming=None and old _launch AST is exact."],
    "patch_sha256": sha((AREA / "DEVICE_SETUP_SOURCE.patch").read_bytes()),
}
raw = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()
(AREA / "SOURCE_PACKET.json").write_bytes(raw)
print(json.dumps({"path": str(AREA / "SOURCE_PACKET.json"), "sha256": sha(raw), "patch_sha256": report["patch_sha256"], "paths": len(prepared["rows"]), "static": report["static"]}))
