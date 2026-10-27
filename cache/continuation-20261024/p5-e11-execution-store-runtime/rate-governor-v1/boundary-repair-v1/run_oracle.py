from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

root = Path("C:/Users/NSDAA/CRYPTO")
archive = Path(sys.argv[1]).resolve()
label, leg, tree = sys.argv[2:5]
tree = Path(tree).resolve()
evidence = root / ".cache/continuation-20261024/p5-e11-execution-store-runtime/rate-governor-v1/boundary-repair-v1/oracle-v1"
assert archive.is_relative_to(root / ".cache/continuation-20261024")
assert tree.is_relative_to(root)
assert label.replace("-", "").isalnum() and leg in ("A", "B", "tools")
manifest = json.loads((archive / "manifest.json").read_text(encoding="utf-8"))
ready = json.loads((evidence / "ready.json").read_text(encoding="utf-8"))
proof = json.loads((root / ".cache/continuation-20261024/p5-e11-execution-store-runtime/service-binding-v1/first-repair-v1/source-proof.json").read_text(encoding="utf-8"))
source = archive / "source"
pins = manifest["files"]
selectors = json.loads((evidence / "first-selectors.json").read_text(encoding="utf-8"))
assert len(selectors) == 5
assert (ready["new_candidates"], ready["affected_selectors"]) == (13, 4)
assert ready["native_runs"] == 0 and selectors == ready["selectors"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def matches():
    return all((source / name).is_file() and sha(source / name) == digest for name, digest in pins.items())


def verify_node(selection):
    name, separator, suffix = selection.partition("::")
    target = source / name
    assert not selection.startswith("-") and target.is_file(), selection
    if target.suffix != ".py":
        assert not separator
        return
    parsed = ast.parse(target.read_text(encoding="utf-8"))
    if separator:
        container = parsed
        for part in suffix.split("[", 1)[0].split("::"):
            assert isinstance(container, (ast.Module, ast.ClassDef)), selection
            found = [node for node in container.body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == part]
            assert len(found) == 1, selection
            container = found[0]


assert matches()
assert all((tree / name).is_file() and sha(tree / name) == digest for name, digest in pins.items())
assert all(sha(source / name) == digest for name, digest in ready["pins"].items())
assert all(sha(source / name) == digest for name, digest in proof["held_files"].items() if name not in {"docs/spec/readme-answers.md", "src/trader_domain/risk_book.py", "src/trader_domain/risk_verdict.py", "src/trader/adapters/binance/budget.py", "src/trader/adapters/base/transport/ratelimit.py"})
assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tree, text=True).strip() == manifest["head"]
assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=tree, text=True).strip()
for target in (source / "tests").rglob("*.py"):
    for node in ast.walk(ast.parse(target.read_text(encoding="utf-8"))):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute) or decorator.func.attr != "parametrize":
                continue
            names = decorator.args[0] if decorator.args else next((item.value for item in decorator.keywords if item.arg == "argnames"), None)
            if isinstance(names, ast.Constant) and isinstance(names.value, str):
                values = [item.strip() for item in names.value.split(",")]
            elif isinstance(names, (ast.List, ast.Tuple)):
                values = [item.value for item in names.elts if isinstance(item, ast.Constant)]
            else:
                continue
            assert "request" not in values, (str(target), node.name)
for selection in selectors:
    verify_node(selection)
out = archive / label
assert not out.exists(), str(out)
out.mkdir()
if leg == "tools":
    command = [sys.executable, "-I", str(source / "scripts/linux_gate.py"), "tool", "all", "--label", label]
else:
    command = [sys.executable, "-I", str(source / "scripts/linux_gate.py"), "pytest", "--leg", leg, "--label", label, "--", *selectors]
selection = {"head": manifest["head"], "archive_sha256": manifest["archive_sha256"], "files": len(pins), "leg": leg, "expected_cases": ready["expected_cases"] if leg != "tools" else None, "selectors": selectors, "argv": command, "literal_nodes_preflighted": True, "reserved_request_absent": True, "autoretry": False}
(out / "selection.json").write_text(json.dumps(selection, indent=2) + "\n", encoding="utf-8")
log = out / "run.log"
print(json.dumps({"source": manifest["head"], "files": len(pins), "leg": leg, "expected_cases": selection["expected_cases"]}), flush=True)
with log.open("w", encoding="utf-8") as handle:
    completed = subprocess.run(command, cwd=source, stdout=handle, stderr=subprocess.STDOUT)
unchanged = matches()
result = {"head": manifest["head"], "archive_sha256": manifest["archive_sha256"], "exit": completed.returncode, "source_unchanged": unchanged, "actual_worktree_matched_at_start": True, "files": len(pins), "leg": leg, "log_sha256": sha(log), "autoretry": False}
result["acceptance_exit"] = completed.returncode if unchanged else 1
(out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps(result), flush=True)
print(log.read_text(encoding="utf-8")[-12000:], flush=True)
raise SystemExit(result["acceptance_exit"])
