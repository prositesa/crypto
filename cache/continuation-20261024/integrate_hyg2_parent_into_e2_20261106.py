import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p5-native-order-machine"
Q = ROOT / ".cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2"
OURS = "28e627314c584604d08f9975ee280bdc56998202"
PARENT = "c20b0053de2330c00c3c17d6b870d33850fac953"
BASE = "b603c9b563a8500a5a66a11056daab0ad65d49c0"
NAME = "tests/unit/service/test_app.py"
def git(*args):
    return subprocess.check_output(["git", *args], cwd=WORK, encoding="utf-8").strip()
def blob(head, name):
    return subprocess.check_output(["git", "show", head + ":" + name], cwd=WORK).decode("utf-8")
def nodes(text):
    return {n.name: n for n in ast.parse(text).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
def dump(node):
    return ast.dump(node, include_attributes=False)
assert git("rev-parse", "HEAD") == OURS and not git("status", "--porcelain")
old, left, right = blob(BASE, NAME), blob(OURS, NAME), blob(PARENT, NAME)
b, a, c = nodes(old), nodes(left), nodes(right)
assert all(name in a and dump(node) == dump(a[name]) for name, node in b.items()), "E2 changed an old parent node"
expected = {name: dump(node) for name, node in c.items()}
for name, node in a.items():
    if name not in b:
        assert name not in c or dump(node) == dump(c[name])
        expected[name] = dump(node)
out = Q / "hyg2-parent-integration"
out.mkdir(exist_ok=False)
for label, content in (("base", old), ("ours", left), ("parent", right)):
    (out / ("test_app." + label + ".py")).write_text(content, encoding="utf-8")
done = subprocess.run(["git", "merge", "--no-commit", PARENT], cwd=WORK, capture_output=True, encoding="utf-8")
(out / "MERGE.json").write_text(json.dumps({"exit": done.returncode, "stdout": done.stdout, "stderr": done.stderr}, indent=2) + "\n", encoding="utf-8")
assert done.returncode in (0, 1)
conflicts = set(git("diff", "--name-only", "--diff-filter=U").splitlines())
assert conflicts <= {"docs/HANDOFF.md", NAME}, conflicts
stages = {}
for name in conflicts:
    rows = {}
    for stage in (1, 2, 3):
        data = subprocess.check_output(["git", "show", f":{stage}:{name}"], cwd=WORK)
        path = out / (Path(name).name + f".stage{stage}")
        path.write_bytes(data)
        rows[str(stage)] = hashlib.sha256(data).hexdigest()
    stages[name] = rows
if NAME in conflicts:
    # Preserve the exact repaired parent, then add only the E2-only nodes/imports.
    existing_imports = {dump(n) for n in ast.parse(right).body if isinstance(n, (ast.Import, ast.ImportFrom))}
    added_imports = [n for n in ast.parse(left).body if isinstance(n, (ast.Import, ast.ImportFrom)) and dump(n) not in existing_imports]
    right_lines = right.splitlines(keepends=True)
    last_import = max(n.end_lineno for n in ast.parse(right).body if isinstance(n, (ast.Import, ast.ImportFrom)))
    left_lines = left.splitlines(keepends=True)
    right_lines[last_import:last_import] = [
        "".join(left_lines[n.lineno - 1:n.end_lineno]) for n in added_imports
    ]
    merged = "".join(right_lines).rstrip() + "\n"
    for name, node in a.items():
        if name not in c:
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)]) if not isinstance(node, ast.ClassDef) else min([node.lineno, *(d.lineno for d in node.decorator_list)])
            merged += "\n\n" + "".join(left_lines[start - 1:node.end_lineno]).rstrip() + "\n"
    # Other top-level statements must already be retained, not silently lost.
    parent_other = {dump(n) for n in ast.parse(right).body if not isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    assert all(dump(n) in parent_other for n in ast.parse(left).body
        if not isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
    (WORK / NAME).write_text(merged, encoding="utf-8", newline="\n")
assert {name: dump(node) for name, node in nodes((WORK / NAME).read_text(encoding="utf-8")).items()} == expected
app = "src/trader/sys/service/app.py"
assert (WORK / app).read_bytes() == subprocess.check_output(["git", "show", PARENT + ":" + app], cwd=WORK)
assert hashlib.sha256((WORK / app).read_bytes()).hexdigest() == "f3f19147a287a78924d529698910cecc7e2637cdbe66b04e8cbb851bb22fb2db"
path = WORK / "docs/HANDOFF.md"
latest = path.read_bytes()
canonical = (ROOT / "docs/HANDOFF.md").read_text(encoding="utf-8")
lines = canonical.splitlines()
text = (
    "Root integrated the reviewed HYG2 parent c20b0053d into active PR134. App code is exact8158665df; whole test_app retains all repaired-parent nodes and every E2-only node/import. "
    "Only HANDOFF and test_app conflicted; all three stages are preserved. Other E2 production pins remain unchanged. "
    "Original current RED1399PASS3FAIL remains preserved. Failed E8 two plus new6 pass8 (821aa01e); parent App5+HYG1 pass6 (0502e292), both source reviews closed. "
    "These are separate qualified remedies, not a fresh whole architecture pass. "
    "Next: qualify the integrated node/input union, freeze one pristine current source and rebind the fixed five-case Root peer driver. "
    "No Root peer, whole gate, production factory or phase acceptance yet. Evidence: source-ready-v2/hyg2-parent-integration."
)
for prefix, value in (
    ("- **P5 native E2 persisted order machine CURRENT", "- **P5 native E2 persisted order machine CURRENT (Root01a187fc / win-naji; PR134 DRAFT):** " + text),
    ("| P5 native E2 persisted order machine |", "| P5 native E2 persisted order machine | Root01a187fc / win-naji; PR134 DRAFT | HYG2 repaired parent integrated; exact parent App and E2 test union preserved. Separate native8/native6 remedies pass; pristine-source binding and first Root peer5 are next. No full acceptance. |"),
):
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1
    lines[found[0]] = value
mark = lines.index("## ملخص للمستخدم (Arabic summary for the user)")
end = next(i for i in range(mark + 1, len(lines)) if lines[i].startswith("## "))
lines[mark + 1:end] = [line for line in lines[mark + 1:end] if not line.startswith("- ROOT ")]
lines.insert(mark + 2, "- ROOT جُمعت تصحيحات الإغلاق وربط الأوامر في نفس النسخة مع حفظ اختبارات الطرفين. نجاح الثماني والست محفوظ؛ فحص الاتصال الفعلي ذو الحالات الخمس هو التالي بعد تثبيت هوية النسخة.")
assert path.read_bytes() == latest
path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
checks = []
for args in (["ruff", "format", "--check", NAME, app], ["ruff", "check", NAME, app], ["mypy", "--strict", NAME, app]):
    checked = subprocess.run([str(ROOT / ".venv/Scripts/python.exe"), "-I", "-B", "-m", *args],
        cwd=WORK, capture_output=True, encoding="utf-8")
    checks.append({"tool": args, "exit": checked.returncode, "stdout": checked.stdout, "stderr": checked.stderr})
    (out / "STATIC.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
    assert checked.returncode == 0, checks[-1]
subprocess.run(["git", "add", "docs/HANDOFF.md", NAME], cwd=WORK, check=True)
assert not git("diff", "--name-only", "--diff-filter=U")
subprocess.run(["git", "diff", "--cached", "--check"], cwd=WORK, check=True)
record = {
    "status": "PARENT_INTEGRATED_SOURCE_AND_NAMED_TEST_UNION_PROVED_NO_NEW_NATIVE",
    "ours": OURS, "parent": PARENT, "base": BASE, "stages": stages,
    "app_source_exact_parent": True, "all_repaired_parent_and_E2_nodes_exact": True,
    "expected_named_nodes": len(expected),
    "other_E2_source_changed": [name for name in git("diff", "--name-only", OURS, "--").splitlines()
        if name not in {"docs/HANDOFF.md", NAME, app}],
    "next": "Pristine freeze + independent driver literal rebind/full input qualification before Root peer5.",
}
assert record["other_E2_source_changed"] == []
(out / "PROOF.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
subprocess.run(["git", "commit", "-m", "Merge reviewed HYG2 parent while preserving E2 startup and cleanup tests"], cwd=WORK, check=True)
subprocess.run(["git", "push", "origin", "codex/p5-native-order-machine"], cwd=WORK, check=True)
head = git("rev-parse", "HEAD")
assert git("ls-remote", "origin", "refs/heads/codex/p5-native-order-machine").split()[0] == head
(out / "COMMIT.json").write_text(json.dumps({"head": head, "proof": record}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"head": head, "nodes": len(expected), "app_source": "f3f19147", "state": record["status"]}), flush=True)
