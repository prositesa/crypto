import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p6-image-input-identity"
OUT = ROOT / ".cache/p6-full-closure/image-input-identity-20261106"
BASE = "86942b6a438f59957621b4fbab28b88ec83d1c5f"
SCOPE = ["scripts/container_checks.py", "tests/unit/deploy/test_container_checks.py"]

def git(*args):
    return subprocess.check_output(["git", *args], cwd=WORK, encoding="utf-8").strip()

assert git("rev-parse", "HEAD") == BASE
assert set(git("diff", "--name-only").splitlines()) == set(SCOPE)
old = ast.parse(git("show", BASE + ":" + SCOPE[1]))
new = ast.parse((WORK / SCOPE[1]).read_text(encoding="utf-8"))
def nodes(tree):
    return {n.name: ast.dump(n, include_attributes=False) for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
before, after = nodes(old), nodes(new)
assert all(after.get(name) == value for name, value in before.items())
for node in ast.walk(new):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
        arg = node.args[0]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            assert "request" not in [part.strip() for part in arg.value.split(",")]
        elif isinstance(arg, (ast.Tuple, ast.List)):
            assert all(not isinstance(item, ast.Constant) or item.value != "request" for item in arg.elts)
paths = {name: hashlib.sha256((WORK / name).read_bytes()).hexdigest() for name in SCOPE}
evidence = {
    "status": "PARTIAL_SOURCE_CHECKPOINT_NOT_NATIVE_IMAGE_OR_PHASE_ACCEPTANCE",
    "base": BASE, "paths": paths, "original_test_nodes_exact": len(before),
    "new_test_functions": sorted(name for name in after.keys() - before.keys() if name.startswith("test_")),
    "host_static": "Ruff, format and strict mypy passed on both files.",
    "implementation": "Current run now requires V2. Captured Git source and actual B10 context are compared byte for byte. All twenty router inputs, wrapper aliases and seven SafeBox artifacts join the native regular-file census. Legacy V1 receipts remain explicitly scoped.",
    "pending": "First new/affected native unit run, actual retained ARM-wheel context smoke, independent integrated review, current dependency qualification, native ARM IMAGE, full gates and merge/deployment.",
    "dependency": "PR135 adds safebox_state.py: its later reviewed source requires a normal dependency merge and qualification; current twenty/twenty-eight context is not acceptance of that future input.",
}
(OUT / "V2_SOURCE_CHECKPOINT.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
path = WORK / "docs/HANDOFF.md"
original = path.read_text(encoding="utf-8")
lines = original.splitlines()
text = (
    "Source checkpoint after 86942b6a is PARTIAL and not ready for acceptance. "
    "Current IMAGE runs now require a V2 manifest. The checker captures the actual Git archive, "
    "recomputes the existing B10 context and checks every context byte. Its native census includes "
    "twenty router COPY targets and aliases plus seven SafeBox artifacts. Historical V1 reports remain readable. "
    "Ruff, format and strict mypy pass on both owned files. All old named test nodes are unchanged. "
    "No new tests or IMAGE run have executed on this checkpoint. "
    "Next: first new/affected unit run and an actual retained ARM-wheel context check, then independent review. "
    "PR135 changes the context to twenty-one router inputs; qualify that dependency after its review. "
    "Full gates, native ARM IMAGE, merge and deployment remain open. "
    "Evidence: .cache/p6-full-closure/image-input-identity-20261106/V2_SOURCE_CHECKPOINT.json."
)
replacements = {
    "- **P6 full image input identity CURRENT": "- **P6 full image input identity CURRENT (Root01a187fc / win-naji; Finding31):** " + text,
    "| P6 full image input identity |": "| P6 full image input identity | Root01a187fc / win-naji | Partial V2 source checkpoint. Static checks pass; first affected unit tests and actual context verification are next. Review, ARM IMAGE, gates and deployment are open. See current Now and V2_SOURCE_CHECKPOINT.json. |",
}
for prefix, value in replacements.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1, prefix
    lines[found[0]] = value
index = lines.index("## ملخص للمستخدم (Arabic summary for the user)")
end = next(i for i in range(index + 1, len(lines)) if lines[i].startswith("## "))
lines[index + 1:end] = [
    line for line in lines[index + 1:end] if not line.startswith("- ROOT ")
]
lines.insert(index + 2, "- ROOT فحص صورة النشر صار يتحقق من ملفات البناء وحزم الخزنة كاملة في الكود. الفحص المكتبي اجتاز، وتجربة الملفات الفعلية والاختبارات والمراجعة هي الخطوة التالية. ٥ و٦ ما زالتا مفتوحتين.")
assert path.read_text(encoding="utf-8") == original
assert git("rev-parse", "HEAD") == BASE
path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
for args in (
    ["git", "diff", "--check"],
    ["git", "add", *SCOPE, "docs/HANDOFF.md"],
    ["git", "commit", "-m", "WIP: bind IMAGE controls to captured build context and all SafeBox artifacts"],
    ["git", "push", "origin", "codex/p6-image-input-identity"],
):
    subprocess.run(args, cwd=WORK, check=True)
head = git("rev-parse", "HEAD")
assert git("ls-remote", "origin", "refs/heads/codex/p6-image-input-identity").split()[0] == head
(OUT / "V2_SOURCE_COMMIT.json").write_text(json.dumps({"head": head, "checkpoint": paths}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"head": head, "status": "WIP_COMMITTED_PUSH_VERIFIED"}), flush=True)
