from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/installed-projection-v1/router-clock-domain/ir13-guard"
claim = json.loads((base / "production-repair-ownership.json").read_text(encoding="utf-8"))
assert json.loads((base / "baseline-causal-proof.json").read_text(encoding="utf-8"))["causal_preconditions_all_observed"]
proof = {}
for name, pin in claim["before"].items():
    path = repo / name
    before = path.read_bytes()
    assert hashlib.sha256(before).hexdigest() == pin
    source = before.decode("utf-8")
    old = 'namespaces = open_at(process, "ns", flags)'
    assert source.count(old) == 1
    after = source.replace(old, 'namespaces = open_at(process, "ns", flags | os.O_PATH)')
    old_tree = ast.parse(source)
    new_tree = ast.parse(after)
    expected = copy.deepcopy(old_tree)
    domain = next(node for node in expected.body if isinstance(node, ast.FunctionDef) and node.name == "_clock_domain")
    statements = [node for node in ast.walk(domain) if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "namespaces"]
    assert len(statements) == 1
    call = statements[0].value
    assert isinstance(call, ast.Call) and isinstance(call.args[2], ast.Name) and call.args[2].id == "flags"
    call.args[2] = ast.BinOp(left=call.args[2], op=ast.BitOr(), right=ast.Attribute(value=ast.Name(id="os", ctx=ast.Load()), attr="O_PATH", ctx=ast.Load()))
    assert ast.dump(expected, include_attributes=False) == ast.dump(new_tree, include_attributes=False)
    path.write_text(after, encoding="utf-8", newline="\n")
    proof[name] = {"before": pin, "after": hashlib.sha256(path.read_bytes()).hexdigest(), "entire_AST_exact_after_only_adding_ns_O_PATH": True}
test = repo / "tests/unit/service/test_brain_guarded_clock.py"
assert hashlib.sha256(test.read_bytes()).hexdigest() == "34ea79a798c3e1bee77435555f32cf8183b39220ee807bd74990e9d86127702e"
venv = root / ".venv/Scripts/python.exe"
checks = []
for args in (["ruff", "check", *proof], ["ruff", "format", "--check", *proof], ["mypy", "--strict", *proof]):
    completed = subprocess.run([str(venv), "-I", "-m", *args], cwd=repo, capture_output=True, encoding="utf-8", check=False)
    checks.append({"argv": args, "exit": completed.returncode, "stdout": completed.stdout, "stderr": completed.stderr})
    (base / "repair-static.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8", newline="\n")
    assert completed.returncode == 0, checks[-1]
(base / "repair-source.json").write_text(json.dumps({"owner": "ROOT", "source": proof, "test_sha256": hashlib.sha256(test.read_bytes()).hexdigest(), "only_change": "actual namespace directory adds O_PATH; unchanged openat2/fstatfs/mount/path/clock/protection checks; no fallback", "native": "UNRUN", "original_RED": "15fc85dd6a80dee26d051e6356b3b0e9d9f695b344c70bd11261243cfe16e74a"}, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] += " IR13minimalproduction2 nowadopted " + json.dumps({name: value["after"] for name, value in proof.items()}, separators=(",", ":")) + "; ASTwholemodule exact afterONLY namespace-open flags|O_PATH, alltest/protection/otherguards unchanged, strictstaticGREEN. Actualfailedguard1+directaffectednativeparity/context next; nativeUNRUN notIR13closed."
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 IR13 guarded Core clock |"))
lines[i] = "| P6 IR13 guarded Core clock | ROOT01a187fc / win-naji | Actualbaseline4f231/1950/ZIP743a B1FAIL15fc85dd preservedqualifiedfalse withallrealguard/EACCESpreconditions. Minimal2source namespace-open flags|O_PATH nowadopted, entiremoduleASTotherwiseexact; strictstaticGREEN/test34ea byteexact. Repairnativefailed1+directaffectedparity/contextnext, IR13stillOPEN until actualqualification/review; no protection/fallback/guard relaxation/targetclaim. |"
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i] = "- 2026-10-30 (ROOT الحالي): إصلاحO_PATHمحفوظ وفحوصه المصدرية ناجحة بعد شاهد الفشل الحقيقي؛ التالي إعادة الشاهد نفسه وحالتي تشغيل متأثرتين فقط. فريق الحسابات يكمل الربط الفعلي بثلاثة مسارات منفصلة؛ السادسة كاملة مفتوحة."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (["git", "add", *proof, "docs/HANDOFF.md"], ["git", "commit", "-m", "fix(p6): keep protected Core namespace measurement search-only"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(command, cwd=repo, check=True)
print(json.dumps(proof), flush=True)
