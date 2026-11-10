import ast
import hashlib
import importlib
import json
import subprocess
import sys
from pathlib import Path

w = Path.cwd()
q = Path(chr(92) * 2 + "?" + chr(92) + str(Path(__file__).parent))
base = "1152f1128eb72c89386b805f06a1854b7f5bc1a5"
file = "src/trader/marketdata/__init__.py"
old = subprocess.check_output(["git", "show", base + ":" + file]).decode("utf-8-sig")
now = Path(file).read_text(encoding="utf-8")
before_tree, after_tree = ast.parse(old), ast.parse(now)
for name in ["_paper_read_declare", "_paper_read_require"]:
    node = next(x for x in after_tree.body if isinstance(x, ast.FunctionDef) and x.name == name)
    assignment = next(x for x in node.body if isinstance(x, ast.Assign)
                      and isinstance(x.targets[0], ast.Name) and x.targets[0].id == "absent")
    assert ast.unparse(assignment.value) == "context[3][3]"
    assignment.value = ast.Call(func=ast.Name(id="object", ctx=ast.Load()), args=[], keywords=[])
assert ast.dump(before_tree, include_attributes=False) == ast.dump(after_tree, include_attributes=False)
assert subprocess.check_output(["git", "diff", "--name-only", base, "--", "src", "tests"], text=True).splitlines() == [file]
result = {
    "status": "SOURCE_TWO_ASSIGNMENT_REPAIR_STATIC_HOST_ONLY",
    "base": base, "claim": "5b9bc6a45", "lease": "8bb3d6076",
    "inverse": "Entire original module AST exact after reverting ONLY two absent assignments",
    "other_source_and_tests_exact_base": True,
    "old_review": "a889 HISTORICAL_REFUTED missed sentinel; actual native COLLECTION RED preserved",
    "checks": {}, "source_sha256": hashlib.sha256(Path(file).read_bytes()).hexdigest(),
    "limits": ["All41 native cases UNRUN; no PG/native by author",
               "Windows3.14.6 supported original pure marketdata import only; no fcntl/platform substitution",
               "No ABI/guard/classdict length/MRO/method/closure/default/registry changes"],
    "prep": "Format-check RED from line endings after write; formatter normalized only parent file, Git diff remains2/2. Earlier mypy GREEN not counted as passing that format check.",
}
files = ["src/trader/marketdata/__init__.py", "src/trader/marketdata/universe.py",
         "src/trader/marketdata/session.py", "src/trader/sys/service/paper_service.py",
         "src/trader/sys/service/execution_bootstrap.py", "src/trader/sys/service/app.py",
         "tests/unit/service/test_default_paper_bootstrap.py"]
py = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
for label, args in [("MRC", ["ruff", "check"]), ("MRF", ["ruff", "format", "--check"]),
                    ("MMY", ["mypy", "--strict"])]:
    run = subprocess.run([py, "-m", *args, *files], capture_output=True, text=True, encoding="utf-8")
    log = q / (label + ".log")
    log.write_text(run.stdout + run.stderr, encoding="utf-8")
    result["checks"][label] = {"exit": run.returncode, "sha256": hashlib.sha256(log.read_bytes()).hexdigest()}
    if run.returncode:
        raise SystemExit(run.returncode)
# Original pure closure, fresh process with -I -B, no Store/Linux-only imports.
tracked = [f for f in subprocess.check_output(["git", "ls-files"], text=True).splitlines()
           if f.startswith(("src/trader/marketdata/", "src/trader_domain/"))]
def identities():
    return {f: hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in tracked}
before = identities()
sys.path.insert(0, str(w / "src"))
session = importlib.import_module("trader.marketdata.session")
parent = importlib.import_module("trader.marketdata")
universe = importlib.import_module("trader.marketdata.universe")
u = parent._require_native_paper_universe_read_origin()
h = parent._require_native_paper_hub_read_origin()
assert u[6] is universe._NATIVE_PAPER_UNIVERSE_READ_COMPLETION
assert h[6] is session._NATIVE_PAPER_HUB_READ_COMPLETION
assert type(u) is parent._NativePaperReadOrigin and type(h) is parent._NativePaperReadOrigin
after = identities()
assert before == after
result["host"] = {"python": sys.version, "actual_original_import_returned": True,
                  "actual_issued_origins_returned": True, "source_before": before,
                  "source_after": after, "source_held": True, "fake_platform": False}
scope = json.loads((q / "UNHEAD.json").read_text(encoding="utf-8"))
result["selectors"] = scope["selectors"]
result["cases"] = scope["native_case_count"]
assert result["cases"] == 41
out = q / "MFIX.json"
out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(out)
print(hashlib.sha256(out.read_bytes()).hexdigest())
print("TWO assignments only; current7 staticGREEN; supported original HOST import+origins RETURN;154 source hashes held; native41UNRUN")
