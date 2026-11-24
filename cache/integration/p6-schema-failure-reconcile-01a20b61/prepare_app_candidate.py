"""CACHE-only observer-wait correction from exact retained source; no product imports."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
O = Path(__file__).resolve().parent / "app-public-observers-v1"
H = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
P = "tests/unit/service/test_app.py"
N = "test_native_default_public_reads_survive_missing_execution_without_effect_authority"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def source(path: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(R), "show", H + ":" + path])


before = source(P)
text = before.decode("utf-8")
replacements = (
    (
        "                await asyncio.wait_for(safety_requested.wait(), timeout=5)",
        "                await asyncio.wait_for(\n"
        "                    safety_requested.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000\n"
        "                )",
    ),
    (
        "                await asyncio.wait_for(execution_created.wait(), timeout=5)",
        "                await asyncio.wait_for(\n"
        "                    execution_created.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000\n"
        "                )",
    ),
)
candidate = text
for old, new in replacements:
    assert candidate.count(old) == 1
    candidate = candidate.replace(old, new, 1)
inverse = candidate
for old, new in reversed(replacements):
    assert inverse.count(new) == 1
    inverse = inverse.replace(new, old, 1)
assert inverse.encode() == before
old_tree, new_tree = ast.parse(before), ast.parse(candidate)
old_function = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == N)
new_function = next(n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == N)
old_assertions = [ast.dump(n, include_attributes=False) for n in ast.walk(old_function) if isinstance(n, ast.Assert)]
new_assertions = [ast.dump(n, include_attributes=False) for n in ast.walk(new_function) if isinstance(n, ast.Assert)]
assert old_assertions == new_assertions
assert ast.dump(ast.Module(body=[n for n in old_tree.body if n is not old_function], type_ignores=[])) == ast.dump(ast.Module(body=[n for n in new_tree.body if n is not new_function], type_ignores=[]))
O.mkdir(exist_ok=False)
destination = O / "source" / P
destination.parent.mkdir(parents=True)
destination.write_bytes(candidate.encode())
patch = "".join(difflib.unified_diff(text.splitlines(True), candidate.splitlines(True), fromfile="a/" + P, tofile="b/" + P)).encode()
(O / "PUBLIC_OBSERVER_FUNCTIONAL_WAIT.patch").write_bytes(patch)
rows = []
for line in (C / ".cache/integration/receipts/P6-DEFAULT-H3-4C23-B-20261124.stdout.txt").read_text(encoding="utf-8", errors="replace").splitlines():
    if line.startswith("LINUX-GATE-FAILURE-PROGRESS "):
        record = json.loads(line.split(" ", 1)[1])
        if record["id"].startswith(P + "::" + N + "["):
            rows.append(record)
assert len(rows) == 3
(O / "ORIGINAL-FAILURE-PROGRESS.json").write_bytes((json.dumps(rows, indent=2, sort_keys=True) + "\n").encode())
source_paths = (
    "src/trader/sys/service/app.py",
    "src/trader/sys/service/execution_bootstrap.py",
    "src/trader/sys/service/admin_composition.py",
    "src/trader/config/keys.py",
)
proof = {
    "status": "CACHE_TEST_OBSERVER_PROPOSAL_FULL_TRACE_PENDING_RUNTIME_UNRUN",
    "head": H, "path": P, "test": N,
    "before_sha256": sha(before), "after_sha256": sha(candidate.encode()), "patch_sha256": sha(patch),
    "whole_module_raw_inverse_exact": True,
    "every_other_definition_AST_held": True,
    "all_original_assertion_ASTs_held_in_order": True,
    "original_assertions": len(old_assertions),
    "production_source_pins": {p: sha(source(p)) for p in source_paths},
    "source_facts": [
        "app.start_owned starts actual CoreServer before independent PAPER initialization.",
        "app.start_owned awaits bootstrap.start_paper before _start_execution reaches require_execution_safety/create.",
        "bootstrap original startup deadline uses exec.report_wait_ms, default8000ms, unchanged by this test's journal wait setting.",
        "This test's original public HTTP503/stream-refused DATA cannot publish PAPER readiness.",
        "The two observer event waits use5000ms, shorter than the real8000ms retained startup wait preceding them.",
        "pending_cancel only cancels after public assertions; earlier wait timeout reaches finally before cancellation and explains possible secondary DID NOT RAISE.",
    ],
    "not_yet_measured": "Full terminal traceback needed to confirm each actual primary await line; source ordering proves the bounded mismatch, not exact elapsed time.",
    "repair": "Replace only two observer5000ms waits with the registered FUNCTIONAL_JOURNAL_WAIT_MS/1000 test wait. Keep every original assertion, current Safety barrier, effect refusal, cancellation and resource reaping schedule.",
    "unchanged": ["all production sources", "original PAPER startup deadline", "real clocks", "Safety behavior", "actual Root broker and OS identity", "public availability/effect-authority assertions", "all cleanup and cancellation assertions"],
    "runtime": "UNRUN; no tests, Docker, native or SSH performed by helper",
}
(O / "SOURCE-PROOF.json").write_bytes((json.dumps(proof, indent=2, sort_keys=True) + "\n").encode())
static_script = (Path(__file__).resolve().parent / "check_static.py").read_text(encoding="utf-8")
static_script = static_script.replace("P = 'tests/unit/service/test_admin_composition.py'", "P = 'tests/unit/service/test_app.py'")
(O / "check_static.py").write_text(static_script, encoding="utf-8", newline="\n")
print(json.dumps({k: proof[k] for k in ("status", "after_sha256", "patch_sha256", "original_assertions")}))
