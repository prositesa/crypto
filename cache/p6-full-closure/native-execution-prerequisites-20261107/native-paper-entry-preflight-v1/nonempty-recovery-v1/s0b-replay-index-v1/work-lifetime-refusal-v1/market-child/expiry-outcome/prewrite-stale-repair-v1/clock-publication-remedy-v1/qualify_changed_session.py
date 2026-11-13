from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

E = Path(__file__).parent
W = Path(r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
V = Path(r"C:/Users/NSDAA/CRYPTO/.venv/Scripts")

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write(name, value):
    (E / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")

def context():
    paths = sorted(p for root in ("src", "tests", "scripts") for p in (W / root).rglob("*.py"))
    paths += [W / name for name in ("pyproject.toml", "requirements.lock", "requirements-dev.lock")]
    return {p.relative_to(W).as_posix(): sha(p) for p in paths}

mapping = json.loads((E / sys.argv[1]).read_text(encoding="utf-8"))
label = sys.argv[2]
rows = mapping["files"]
for row in rows:
    assert sha(E / row["candidate"]) == row["sha256"], row["candidate"]
    tree = ast.parse((E / row["candidate"]).read_text(encoding="utf-8"))
    compile(tree, row["logical"], "exec", dont_inherit=True)
    if row["logical"].startswith("tests/"):
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize" and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                assert "request" not in node.args[0].value.replace(" ", "").split(","), "reserved parameter name"
static = []
for row in rows:
    if row.get("reuse_static"):
        static.append({"logical": row["logical"], "sha256": row["sha256"], "reuse_static": row["reuse_static"]})
        continue
    data = (E / row["candidate"]).read_bytes()
    for action, args in (("check", ["check", "--output-format", "json"]), ("format_check", ["format", "--check"])):
        argv = [str(V / "ruff.exe"), *args, "--config", str(W / "pyproject.toml"), "--stdin-filename", row["logical"], "-"]
        done = subprocess.run(argv, cwd=W, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        record = {"logical": row["logical"], "sha256": row["sha256"], "action": action, "exit": done.returncode, "stdout": done.stdout.decode("utf-8", errors="strict"), "stderr": done.stderr.decode("utf-8", errors="strict")}
        static.append(record)
        write(label + "_STATIC.json", static)
        if done.returncode:
            raise SystemExit(done.returncode)
argv = [str(V / "python.exe"), "-I", "-B", "-m", "mypy", "--no-incremental", "--cache-dir", str(E / "mypy-cache")]
for row in rows:
    argv += ["--shadow-file", str(W / row["logical"]), str(E / row["candidate"])]
argv += [str(W / row["logical"]) for row in rows]
before = {row["candidate"]: sha(E / row["candidate"]) for row in rows}
inputs = context()
write(label + "_START.json", {"argv": argv, "cwd": str(W), "mapping": sys.argv[1], "candidate_before": before, "context_before": inputs})
with (E / (label + ".stdout.log")).open("wb") as out, (E / (label + ".stderr.log")).open("wb") as err:
    done = subprocess.run(argv, cwd=W, stdout=out, stderr=err)
after = {row["candidate"]: sha(E / row["candidate"]) for row in rows}
following = context()
qualified = before == after and inputs == following
result = {"exit": done.returncode, "identity_qualified": qualified, "candidate_after": after, "context_after": following, "stdout": (E / (label + ".stdout.log")).read_text(encoding="utf-8"), "stderr": (E / (label + ".stderr.log")).read_text(encoding="utf-8"), "runtime": "UNRUN"}
write(label + "_RESULT.json", result)
print(json.dumps({key: result[key] for key in ("exit", "identity_qualified", "stdout", "stderr", "runtime")}))
raise SystemExit(done.returncode if qualified else 97)
