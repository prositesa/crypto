from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/fixture3-genuine-repair"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(base / "READY.json") == "8650b3638bad53ea781c534f3d4f84cbb4b9886f9e710a69009197faba02fd3b"
ready = json.loads((base / "READY.json").read_text(encoding="utf-8"))
assert all(sha(base / name) == pin for name, pin in ready["artifacts"].items())
assert all(sha(repo / name) == value["sha256"] for name, value in ready["source"].items())
assert set(subprocess.check_output(["git", "diff", "--name-only"], cwd=repo, text=True).splitlines()) == set(ready["source"])
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=repo, text=True).strip()
allowed = {
    "test_brain_account_homes.py": {"test_clock_metadata_never_enters_uid_lease_sweep_or_cli_and_retires_no_launch"},
    "test_brain_account_composition.py": {"test_production_factory_uses_one_probe_and_same_loaded_home_types_lazily"},
    "test_brain_helper_barrier.py": {"barrier_owner", "_fixture_child", "test_old_child_ack_is_not_new_owned_generation"},
}
class StripImports(ast.NodeTransformer):
    def visit_Import(self, node):
        return None
    def visit_ImportFrom(self, node):
        return None
proofs = {}
for name, pins in ready["source"].items():
    old_bytes = subprocess.check_output(["git", "show", "HEAD:" + name], cwd=repo)
    assert hashlib.sha256(old_bytes).hexdigest() == pins["preimage"]
    old = ast.parse(old_bytes.decode("utf-8"))
    new = ast.parse((repo / name).read_text(encoding="utf-8"))
    old_defs = {node.name: node for node in old.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    known = allowed[Path(name).name]
    restored = copy.deepcopy(new)
    body = []
    for node in restored.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            if node.name not in old_defs:
                continue
            if node.name in known:
                previous = old_defs[node.name]
                assert ast.dump(node.args) == ast.dump(previous.args)
                assert [ast.dump(n) for n in node.decorator_list] == [ast.dump(n) for n in previous.decorator_list]
                node = copy.deepcopy(previous)
        body.append(node)
    restored.body = body
    assert ast.dump(StripImports().visit(restored)) == ast.dump(StripImports().visit(copy.deepcopy(old))), name
    old_asserts = [ast.dump(n) for n in ast.walk(old) if isinstance(n, ast.Assert)]
    new_asserts = [ast.dump(n) for n in ast.walk(new) if isinstance(n, ast.Assert)]
    missing = list(old_asserts)
    for assertion in new_asserts:
        if assertion in missing:
            missing.remove(assertion)
    expected_missing = [ast.dump(ast.parse("assert worker.phase is helper._WorkerPhase.NO_LAUNCH").body[0])] if Path(name).name == "test_brain_account_homes.py" else []
    assert missing == expected_missing, (name, missing)
    proofs[name] = {"sha256": pins["sha256"], "whole_old_AST_held_outside_claimed_definitions_imports": True, "all_old_signature_decorators_held": True, "old_assertions_missing": missing}
assert sha(repo / "deploy/router/supervisor.py") == "ed092982bec018a29bde526e90c1447018a54c1fdc6293b54466951ed648c74d"
review = {
    "state": "ROOT_FIXTURE3_STATIC_ADOPTED_NATIVE_UNRUN",
    "READY_sha256": sha(base / "READY.json"), "proofs": proofs,
    "actual_review": "Read complete3-file diff. Helper only real _start_helper and actual sole _reap; exact native pidfd/owned unreaped-child signaling and bounded cleanup. No numerical reused-FD cleanup of old generation. Home explicit DATA metadata pump on real SEQPACKET, owned finite joins/failure propagation, public13/request/forbidden side-effect assertions held. Factory injected RuntimePolicy byte acquisition only and static Any view after actual unchanged type assertion; no fake native async producer or production override.",
    "selectors": {"count": 36, "cases": 45},
    "phase_or_merge_ready": False,
}
review_path = base / "ROOT-adoption-review.json"
assert not review_path.exists()
review_path.write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8", newline="\n")
review_sha = sha(review_path)
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] = lines[at].replace("all production still frozen until static adoption", "fixture3 READY8650b363/staticGREEN now adopted THIScommit, Root review" + review_sha[:8] + "; native45 UNRUN")
lines[at] = lines[at].replace("RESERVED, NOT RELEASED until fixture3 static adoption commit", "source repair RELEASED after THIS fixture3 adoption commit")
lines[at] += " Fixture3 adoption changes only claimed3 tests (Home13b2/composition496e/barrier81ae), old assertions held except approved obsolete private phase; proof stops and first static failures preserved. Source3 commit is only UNQUAL test candidate. ROOT now may implement reserved IR21 Probe/pin/invariant4, while these3 tests stay frozen; new coherent qualification will retain originalREDs."
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 CLOCK ephemeral observer lifetime |"))
lines[at] = f"| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / Coreauthor / win-naji; PR48 DRAFT | Fixture3 READY8650b363 static adopted THIScommit, Rootreview{review_sha[:8]}, exact3 tests13b2/496e/81ae; native45 UNRUN. IR20 causal1 priorPASS4c6b44f2; changedbroker/context5PASSd2e78adc. IR21 diagnosticb89ce68c confirms PRE root nlink-only mismatch; qualifiedfalse/no Rootstamp. Root source4 claim5274c6a4 now RELEASED after this adoption, preserves all structural/peer/domain/UID/source/cleanup guards. NEXT coherent source fix and direct20+transitive23+1+causal1/newinvariants/context/nativeRoot; fulltarget/P0/gates/release/whole6 OPEN. |"
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي"))
lines[at] = "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. حُفظ إصلاح مدخلات الاختبارات الثلاثة وفحوص المصدر سليمة، وفحص الحالات المتأثرة باقٍ. الخطوة التالية تصحيح هوية دليل /proc بعد تحديد العدّاد المتغيّر، ثم فحص المصدر المتماسك وشاهد Root الحقيقي. مخزن الميثاق وSI9 من الخامسة متبقيان؛ الربط التشغيلي والبوابات والإصدار والنشر والقبول الكامل باقية."
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", *ready["source"], "docs/HANDOFF.md"],
    ["git", "commit", "-m", "test(p6): bind CLOCK and helper fixtures to genuine lifecycle producers"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(json.dumps({"review_sha256": review_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
