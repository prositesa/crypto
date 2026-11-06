import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p5-native-order-machine"
Q = ROOT / ".cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2"
BASE = "c4601f2e9aca07c202f03bc6922437314741bb1b"
NAME = "tests/architecture/test_tripwires.py"
def git(*args):
    return subprocess.check_output(["git", *args], cwd=WORK, encoding="utf-8").strip()
assert git("rev-parse", "HEAD") == BASE
assert git("diff", "--name-only") == NAME
old = ast.parse(git("show", BASE + ":" + NAME))
new = ast.parse((WORK / NAME).read_text(encoding="utf-8"))
def named(tree):
    return {node.name: ast.dump(node, include_attributes=False) for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
before, after = named(old), named(new)
assert {name for name in before if before[name] != after.get(name)} == {"_assert_e8_face_context"}
assert set(after) - set(before) == {"test_e2_native_gate_data_import_cannot_admit_other_helpers_or_aliases"}
def allowed(tree):
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_assert_e8_face_context")
    return ast.literal_eval(next(n.value for n in function.body if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "allowed" for t in n.targets)))
assert allowed(old) == allowed(new)
checks = []
for args in (["ruff", "check", NAME], ["ruff", "format", "--check", NAME], ["mypy", "--strict", NAME]):
    done = subprocess.run([str(ROOT / ".venv/Scripts/python.exe"), "-I", "-B", "-m", *args],
        cwd=WORK, capture_output=True, encoding="utf-8")
    checks.append({"tool": args[0], "exit": done.returncode, "stdout": done.stdout, "stderr": done.stderr})
    (Q / "E8_NARROW_BOUNDARY_STATIC.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
    assert done.returncode == 0
proof = {
    "status": "NARROW_E8_NATIVE_DATA_CONTRACT_SOURCE_ONLY_NATIVE_UNRUN",
    "base": BASE, "path": NAME, "sha256": hashlib.sha256((WORK / NAME).read_bytes()).hexdigest(),
    "effective_plan": "P5a370 E2 native order lifecycle + effective AMENDMENT5 keyless E8 face; no new third-party dependency, signing, HTTP or amend import. Exact existing NativeGateData owner observes the same channel and adds no permission.",
    "contract": "Original allowed-module set stays byte-equivalent. A separate exception admits exactly one top-level absolute from-import of only NativeGateData with no alias. Extra classes, helpers, star, aliases, duplicate and local imports remain refused. Original public seven methods, exact domain builder and all amend/context restrictions remain.",
    "preservation": {"old_named_nodes": len(before), "only_changed_old_node": "_assert_e8_face_context", "all_other_original_nodes_exact": True},
    "new_mutation_cases": 6, "production_source_unchanged": True,
    "next": "First failed E8 two plus six new guard mutations only. Separate real HYG2 source defect remains held under UID on PR130. No Root peer/whole gate before required failures qualify. Nonauthor delta review before final acceptance.",
}
(Q / "E8_NARROW_BOUNDARY_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
path = WORK / "docs/HANDOFF.md"
original = path.read_text(encoding="utf-8")
lines = original.splitlines()
text = (
    "Original current run c4601f2e9 is RED1399PASS3FAIL (fa69be99), preserved unchanged. "
    "Root now corrected only E8's architecture contract for the existing NativeGateData type: exactly one top-level absolute import, no alias or other helper. "
    "The original allowed-module set, all public methods/builders/amend guards and every other old named test/helper remain exact. "
    "Six new mutations cover star, alias, sibling helper, wrong type, duplicate and local import. Production source is unchanged. "
    "Host Ruff/format/strict mypy pass on the whole changed file. "
    "Next: failed E8 two plus new six only; do not replay the other1399 passes. "
    "UID separately fixes actual HYG2 lifetime ownership on PR130; Root peer and whole acceptance remain held. "
    "Evidence: source-ready-v2/E8_NARROW_BOUNDARY_PROOF.json."
)
for prefix, value in (
    ("- **P5 native E2 persisted order machine CURRENT", "- **P5 native E2 persisted order machine CURRENT (Root01a187fc / UID parent cleanup repair / win-naji; PR134 DRAFT):** " + text),
    ("| P5 native E2 persisted order machine |", "| P5 native E2 persisted order machine | Root01a187fc / UID parent cleanup repair / win-naji; PR134 DRAFT | Original1399PASS3FAIL retained. Narrow E8 exact-type contract and six mutations drafted/staticGREEN; native8 next. HYG2 source fix on PR130 and Root peer remain held. |"),
):
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1
    lines[found[0]] = value
mark = lines.index("## ملخص للمستخدم (Arabic summary for the user)")
end = next(i for i in range(mark + 1, len(lines)) if lines[i].startswith("## "))
lines[mark + 1:end] = [line for line in lines[mark + 1:end] if not line.startswith("- ROOT ")]
lines.insert(mark + 2, "- ROOT جرى تضييق فحص الربط على النوع المطلوب فقط، مع ست حالات تمنع توسيعه لمساعدات ثانية. الفحص المكتبي اجتاز، وفحص الحالتين المتأثرتين والست الجديدة هو التالي؛ إصلاح ملكية الإغلاق مستمر منفصلًا.")
assert path.read_text(encoding="utf-8") == original
path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
for args in (["git", "diff", "--check"], ["git", "add", NAME, "docs/HANDOFF.md"],
    ["git", "commit", "-m", "test: pin E8 native DATA import to the one existing owner type"],
    ["git", "push", "origin", "codex/p5-native-order-machine"]):
    subprocess.run(args, cwd=WORK, check=True)
head = git("rev-parse", "HEAD")
assert git("ls-remote", "origin", "refs/heads/codex/p5-native-order-machine").split()[0] == head
(Q / "E8_NARROW_BOUNDARY_COMMIT.json").write_text(json.dumps({"head": head, "proof": proof}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"head": head, "production_source_unchanged": True}), flush=True)
