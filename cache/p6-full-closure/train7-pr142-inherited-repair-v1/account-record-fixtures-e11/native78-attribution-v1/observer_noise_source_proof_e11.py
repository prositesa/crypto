"""Narrow measured diagnostic noise correction; no product imports/runs."""
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-private-vault-migration-source"
Q = Path(__file__).resolve().parent
BASE = "3b4bf09ff9fbe01a345848ddfd4907bfe3489a72"
TEST = "tests/unit/service/test_brain_account_status.py"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def git(*args):
    return subprocess.run(["git", *args], cwd=W, check=True, capture_output=True).stdout


def dump(n):
    return ast.dump(n, include_attributes=False)


old = ast.parse(git("show", BASE + ":" + TEST).decode("utf-8"))
current = ast.parse((W / TEST).read_text(encoding="utf-8"))
target = ast.parse('label == "operation.need" and event != "exception"', mode="eval").body
hits = [n for n in ast.walk(current) if isinstance(n, ast.If) and dump(n.test) == dump(target)]
assert len(hits) == 1
assert len(hits[0].body) == 1 and isinstance(hits[0].body[0], ast.Return)
assert dump(hits[0].body[0].value) == dump(ast.Name(id="observe", ctx=ast.Load()))


class RemoveOnlyFilter(ast.NodeTransformer):
    def visit_If(self, n):
        if dump(n.test) == dump(target):
            return None
        return self.generic_visit(n)


assert dump(RemoveOnlyFilter().visit(deepcopy(current))) == dump(old)
lesson = (
    "  (60) Keep causal diagnostics bounded by meaningful events, not hot helper successes. For a\n"
    "  frequently called assertion helper, collect its exceptions only and retain the trace callback so\n"
    "  later exceptions remain visible. Keep the original fixed CodeObjects, outer phase events,\n"
    "  guard/budget/data and event cap unchanged. Overflow means UNKNOWN, never a guessed cause; preserve\n"
    "  that run and repeat only the corrected diagnostic, reusing unchanged passing cases.\n"
)
agents = (W / "AGENTS.md").read_bytes()
assert agents.decode("utf-8").count(lesson) == 1
assert agents.replace(lesson.encode("utf-8"), b"", 1) == git("show", BASE + ":AGENTS.md")
unchanged = {}
for p in ("tests/integration/brain/test_core_runner_loopback.py", "tests/unit/brain/test_invocation_runtime.py", "tests/unit/brain/test_admin.py"):
    b = (W / p).read_bytes()
    assert b == git("show", BASE + ":" + p)
    unchanged[p] = sha(b)
assert not git("diff", BASE, "--", "src", "scripts", "deploy", "pyproject.toml", "requirements.txt").strip()
assert set(git("diff", "--name-only", BASE).decode("utf-8").splitlines()) <= {TEST, "AGENTS.md", "docs/HANDOFF.md"}
map_path = Q / "DIAGNOSTIC_FIXED_CODE_SOURCE_MAP_E11.json"
assert sha(map_path.read_bytes()) == "547338a13f5e54eb811a82c48d1e758758cc15cd39b9d8f27443e7adeac04ef9"
observation = json.loads((Q / "HISTORICAL_3B4B_OVERFLOW_OBSERVATION_E11.json").read_text(encoding="utf-8"))
assert observation["overflow_unknown"] and len(observation["events"]) == 512
assert sum(e["phase"] == "operation.need" for e in observation["events"]) == 464
record = {
    "status": "NARROW_OBSERVER_SOURCE_PREPARATION_ONLY_STATIC_AND_CURRENT_PG_NEXT", "before": BASE,
    "test_sha256": sha((W / TEST).read_bytes()), "test_whole_module_inverse_ast_exact": True,
    "only_test_delta": "One fixed-label filter skips operation.need call/return logging while returning original trace callback; original helper exceptions remain visible.",
    "all_product_scripts_deploy_dependencies_unchanged": True, "other_passed_case_files_byteexact": unchanged,
    "all_old_cases_and_assertions_and_other_observer_logic": "EXACT by whole-module inverse",
    "fixed_original13_code_map_sha256": sha(map_path.read_bytes()), "outer12_phase_events": "UNCHANGED",
    "event_cap": 512, "overflow_means_unknown": True, "privacy": "No locals/arguments/exception-instance/messages/path/bytes or source/guard replacement; unchanged actual original invocation once.",
    "lesson60_sha256": sha(lesson.encode("utf-8")), "AGENTS_inverse_bytes_exact_after_only_lesson60": True,
    "original_native_result": "Official frozen3b4b actual4PASS/diagnostic1FAIL clean/CID0; capped observation UNKNOWN, never cause evidence. No repeat4/73/385.",
    "native_after": "UNRUN; currentPG/Rootsingle-deltaACK then ONLY diagnostic after a Root job terminal/free slot; four slots currently busy.",
}
p = Q / "OBSERVER_NOISE_SOURCE_PROOF_E11.json"
p.write_bytes((json.dumps(record, indent=2) + "\n").encode("utf-8"))
print("PROOF", sha(p.read_bytes()))
print("MODULE_INVERSE_EXACT; product and4passedbodies exact; helper464of512 measured")
