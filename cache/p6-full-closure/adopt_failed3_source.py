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
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/failed3-local-repair"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(base / "READY.json") == "b19667436e29c551a843b348888acb4a13c80ccd15b6053ba51c8bd6f314fd0b"
ready = json.loads((base / "READY.json").read_text(encoding="utf-8"))
assert all(sha(base / name) == pin for name, pin in ready["artifacts"].items())
assert all(sha(repo / name) == value["sha256"] for name, value in ready["source"].items())
assert set(subprocess.check_output(["git", "diff", "--name-only"], cwd=repo, text=True).splitlines()) == set(ready["source"])
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=repo, text=True).strip()
proofs = {}
for name, item in ready["scope_proof"]["files"].items():
    old_bytes = subprocess.check_output(["git", "show", "HEAD:" + name], cwd=repo)
    assert hashlib.sha256(old_bytes).hexdigest() == ready["source"][name]["preimage"]
    old = ast.parse(old_bytes.decode("utf-8"))
    new = ast.parse((repo / name).read_text(encoding="utf-8"))
    fn_name = item["only_changed_old_function"]
    old_fn = next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == fn_name)
    new_fn = next(n for n in new.body if isinstance(n, ast.FunctionDef) and n.name == fn_name)
    assert ast.dump(old_fn.args) == ast.dump(new_fn.args)
    assert [ast.dump(n) for n in old_fn.decorator_list] == [ast.dump(n) for n in new_fn.decorator_list]
    restored = copy.deepcopy(new)
    restored.body = [n for n in restored.body if not isinstance(n, ast.FunctionDef) or n.name not in item["added_helpers"]]
    index = next(i for i, n in enumerate(restored.body) if isinstance(n, ast.FunctionDef) and n.name == fn_name)
    restored.body[index] = copy.deepcopy(old_fn)
    assert ast.dump(restored) == ast.dump(old)
    old_asserts = [ast.dump(n) for n in ast.walk(old_fn) if isinstance(n, ast.Assert)]
    new_asserts = [ast.dump(n) for n in ast.walk(new_fn) if isinstance(n, ast.Assert)]
    for assertion in old_asserts:
        assert assertion in new_asserts
        new_asserts.remove(assertion)
    proofs[name] = {"whole_old_module_AST_held_except_exact_named_function_and_added_helper": True, "all_old_asserts_signature_decorators_held": True}
proof = {
    "state": "ROOT_FAILED3_ADOPTED_STATIC_NATIVE_UNRUN",
    "READY_sha256": sha(base / "READY.json"), "source": ready["source"], "proofs": proofs,
    "actual_input_callpath_bridge": "Read complete diff and live producer methods. Barrier selects existing ignoreTERM program for two consumers, then actual timer/tick drives KILL; shared program/native helpers unchanged. DATA Clock is per native_owner instance; only failed cold test advances to existing due point. Image adds a pure definition with local imports; only failed case calls it, existing native_owner/_ready/_complete observe/accept/reap actual native children. No module/class defaults/shared fixture or passed test callpath/input changes. Actual _installation_retry formula and APPLICATION_GRACE25/fixturecleanup120s unchanged; no product expectation/guard override. Prior61 retain independent actual source-input scope, not fresh64 or wholeGREEN.",
    "Root_observer": "Qualified exact2e6 source30f3961d/log14e73 on unchanged production/untraced authored control remains separate; source+Root bounded IR21 review40e86d65 CLOSED. Three fixture test bodies are not imported/executed by that standalone control, no Root repeat.",
    "next": "Freeze committed source; run failed3 only, require actual3PASS and exact alltracked/ZIP/image identity; preserve original64RED31d456a5.",
    "phase_or_merge_ready": False,
}
p = base / "ROOT-source-input-review.json"
assert not p.exists()
p.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
proof_sha = sha(p)
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] += f" Failed3 repair READYb1966743/staticGREEN adopted THIScommit: barrierb2b149fd/cold993c03e3/image14eb123b, ROOTsource/inputreview{proof_sha[:8]}. Exactly3 named functions+one imagehelper changed; alloldasserts/decorators/signatures/sharedfixture/othermodule AST held. Actual per-instance Clock/owned native producer callpaths support prior61 reuse, notjustunchangedAST; no global/provider/prod changes. NEXT frozen failed3 only. Same-batch bounded IR21 closure40e86d65 verifies source+newDATA18/context1+actualRoot30f, no target/daemon/group/P0/whole6 acceptance."
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 CLOCK ephemeral observer lifetime |"))
lines[at] = f"| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / Coreauthor / win-naji; PR48 DRAFT | IR21 bounded source+x86Root CLOSED40e86d65 on2e6/Root30f/log14e7; fullguards/cleanup held. Actual64 RED31d456a5=61P3F retained. Failed3 local repair READYb1966743/staticGREEN adopted THIScommit (b2b1/993c/14eb), ROOTinputreview{proof_sha[:8]}, alloldassert/sharedfixtures held; prior61 validscope only, notfresh64. NEXT frozenfailed3; group/daemon/target/P0/SIZE/gates/merge/release/whole6 OPEN. |"
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي"))
lines[at] = "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. أُغلق خلل هوية /proc ضمن المصدر وشاهد Root الحقيقي ومراجعتهما، وبقية القبول متبقية. إصلاح الحالات الثلاثة القديمة محفوظ وفحوص المصدر سليمة، وإعادة الحالات الثلاثة وحدها هي التالية؛ نتائج61 السابقة محفوظة ولا ندّعي64 نجاحًا جديدة. مخزن الميثاق وSI9 من الخامسة والربط التشغيلي والبوابات والإصدار والنشر والقبول الكامل متبقية."
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", *ready["source"], "docs/HANDOFF.md"],
    ["git", "commit", "-m", "test(p6): qualify consumer cleanup and installation inputs in failed cases"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(json.dumps({"review_sha256": proof_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
